"""Repeatable real-service idle probe, separate from consent campaigns.

The schedule is deterministic; occurrence of a natural socket-close race is not.
Each pair gets a fresh StatusClient, retaining its pool only between its two fetches.
"""
import csv
import inspect
import json
import os
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from importlib.metadata import version

import httpx
import uvicorn

from common.crypto_utils import load_or_create_sk
from common.locking import exclusive_lock
from config import ROOT
from docs.report_sources import read_json
from experiments.evidence import atomic_json, file_hash, source_hashes
from experiments.keepalive_support import verify_preserved
from experiments.stack import Stack
from pep.diagnostics import fetch_failure_detail
from pep.status_client import StatusClient

DIRECTORY = ROOT / 'runs' / 'keepalive_repro'
CSV = ROOT / 'runs' / 'keepalive_repro.csv'


def protocol():
    limits = inspect.signature(httpx.Client).parameters['limits'].default
    return dict(kind='real_consent_service_idle_probe', reps=200,
                idle_seconds=[1, 4.5, 5.0, 5.5, 8], expiries=[limits.keepalive_expiry, 2.0],
                workers=10, retry_count=0, timeout_s=1.0,
                server_keepalive_timeout_s=inspect.signature(uvicorn.Config).parameters['timeout_keep_alive'].default,
                max_connections=limits.max_connections, max_keepalive_connections=limits.max_keepalive_connections,
                versions={p: version(p) for p in ('httpx', 'httpcore', 'uvicorn', 'fastapi')},
                pair_pool='new client per pair; same pool for both fetches; no ACK or cached get',
                concurrency='one serial worker per expiry/idle combination, sharing one consent service',
                endpoint='/status/{list_id}', method='StatusClient._fetch(time.time())',
                source_sha256={**source_hashes(), 'experiments/keepalive_repro.py': file_hash(ROOT / 'experiments/keepalive_repro.py')})


def probe_pair(client, idle_s, *, sleep=time.sleep, clock=time.perf_counter):
    streams, connects = {}, {'first': 0, 'second': 0}
    phase = 'first'

    def trace(event, info):
        if event == 'connection.connect_tcp.started':
            connects[phase] += 1

    def request_hook(request):
        request.extensions['trace'] = trace

    def response_hook(response):
        streams[phase] = response.extensions.get('network_stream')

    client.client.event_hooks = {'request': [request_hook], 'response': [response_hook]}
    result = {'started_at': time.time()}
    for phase in ('first', 'second'):
        if phase == 'second':
            idle_start = clock()
            sleep(idle_s)
            result['actual_idle_s'] = clock() - idle_start
        started = clock()
        try:
            client._fetch(time.time())  # Real signed fetch; never TTL-cache or ACK traffic.
        except (httpx.HTTPError, OSError) as exc:
            result[phase + '_exception_type'] = type(exc).__name__
            result[phase + '_detail'] = fetch_failure_detail(exc)
        else:
            result[phase + '_exception_type'] = ''
            result[phase + '_detail'] = {}
        result[phase + '_elapsed_s'] = clock() - started
    result.update(eligible=not result['first_exception_type'],
                  connection_reused=(streams['first'] is streams['second'])
                  if streams.get('first') is not None and streams.get('second') is not None else None,
                  first_connects=connects['first'], second_connects=connects['second'], finished_at=time.time())
    return result


def validate_rows(rows, manifest):
    seen = set()
    for row in rows:
        key = (float(row['expiry_s']), float(row['idle_s']), int(row['rep']))
        if key[0] not in manifest['expiries'] or key[1] not in manifest['idle_seconds'] or not 0 <= key[2] < manifest['reps']:
            raise ValueError('Unexpected probe configuration/repetition')
        if key in seen:
            raise ValueError('duplicate probe repetition')
        seen.add(key)
    return seen


def saved_rows():
    if not CSV.exists():
        return []
    with CSV.open(encoding='utf-8', newline='') as stream:
        rows = list(csv.DictReader(stream))
    for row in rows:
        raw = (ROOT / row['raw_file']).resolve()
        if not raw.is_relative_to(DIRECTORY) or file_hash(raw) != row['raw_sha256']:
            raise ValueError('Probe raw evidence differs from checkpoint')
        body = read_json(raw)
        for key in ('expiry_s', 'idle_s', 'rep'):
            if float(row[key]) != float(body[key]):
                raise ValueError('Probe checkpoint identity disagrees with raw pair')
    return rows


def preserve():
    path = DIRECTORY / 'before.json'
    if path.exists():
        return read_json(path)
    previous = read_json(ROOT / 'runs' / 'keepalive_variant' / 'before.json')
    names = set(previous['protected_inputs'])
    names.update(read_json(ROOT / 'runs' / 'keepalive_variant' / 'results.json')['inputs'])
    names.update(p.relative_to(ROOT).as_posix() for p in (ROOT / 'runs' / 'keepalive_variant').glob('*') if p.is_file())
    names.update(['runs/rerun_keepalive_push.csv', 'runs/rerun_keepalive_poll.csv', 'reports/keepalive_variant.md'])
    before = dict(protected_inputs={n: file_hash(ROOT / n) for n in sorted(names)},
                  document_snapshots={'SPEC.md': file_hash(ROOT / 'SPEC.md')})
    atomic_json(path, before)
    return before


def run():
    DIRECTORY.mkdir(parents=True, exist_ok=True)
    with exclusive_lock(DIRECTORY / 'probe.lock'):
        manifest = protocol()
        if manifest['expiries'][0] != 5.0 or manifest['server_keepalive_timeout_s'] != 5:
            raise ValueError('Runtime defaults differ from the requested hypothesis')
        if any(k.startswith('UVICORN_') for k in os.environ):
            raise ValueError('Remove Uvicorn environment overrides before this controlled probe')
        path = DIRECTORY / 'manifest.json'
        if path.exists() and read_json(path) != manifest:
            raise ValueError('Probe source/protocol changed; existing rows cannot be relabeled')
        atomic_json(path, manifest)
        before = preserve()
        verify_preserved(before)
        rows = saved_rows()
        completed = validate_rows(rows, manifest)
        requested = len(manifest['expiries']) * len(manifest['idle_seconds']) * manifest['reps']
        if len(completed) == requested:
            print('All requested probe pairs already completed; original CSV left unchanged.', flush=True)
            return
        lock = threading.Lock()
        stack = Stack(150)
        stack.run_dir.mkdir(parents=True)
        try:
            stack.start_consent()
            public = load_or_create_sk(stack.run_dir / 'cs_key.bin').public_key()
            atomic_json(DIRECTORY / 'service.json', dict(run_dir=stack.run_dir.relative_to(ROOT).as_posix(),
                        port=stack.settings.consent_port, pid=stack.processes['consent'].pid,
                        server_keepalive_timeout_s=manifest['server_keepalive_timeout_s'], started_at=time.time()))

            def worker(expiry, idle):
                config = f'expiry_{expiry}_idle_{idle}'
                for rep in range(manifest['reps']):
                    if (expiry, idle, rep) in completed:
                        continue
                    options = {} if expiry == manifest['expiries'][0] else {'keepalive_expiry': expiry}
                    client = StatusClient(stack.consent_url, public, DIRECTORY / (config + '.db'), **options)
                    try:
                        pool = client.client._transport._pool
                        effective = dict(keepalive_expiry_s=pool._keepalive_expiry,
                                         max_connections=pool._max_connections,
                                         max_keepalive_connections=pool._max_keepalive_connections,
                                         timeout=client.client.timeout.as_dict())
                        if effective['keepalive_expiry_s'] != expiry:
                            raise ValueError('Effective pool expiry differs')
                        pair = probe_pair(client, idle)
                    finally:
                        client.close()
                    pair.update(expiry_s=expiry, idle_s=idle, rep=rep, effective=effective,
                                service_run_dir=stack.run_dir.relative_to(ROOT).as_posix())
                    raw = DIRECTORY / 'pairs' / config / f'{rep}.json'
                    with lock:
                        # Uncheckpointed orphan pairs from an interrupted attempt are retained separately.
                        if raw.exists():
                            raw.rename(raw.with_name(f'{rep}.interrupted_{time.time_ns()}.json'))
                        atomic_json(raw, pair)
                        row = {k: pair[k] for k in ('expiry_s', 'idle_s', 'rep', 'eligible', 'actual_idle_s',
                               'first_exception_type', 'second_exception_type', 'connection_reused', 'first_connects', 'second_connects')}
                        row.update(raw_file=raw.relative_to(ROOT).as_posix(), raw_sha256=file_hash(raw))
                        new = not CSV.exists()
                        with CSV.open('a', newline='', encoding='utf-8') as stream:
                            writer = csv.DictWriter(stream, fieldnames=list(row))
                            if new:
                                writer.writeheader()
                            writer.writerow(row)
                            stream.flush()
                            os.fsync(stream.fileno())
                        completed.add((expiry, idle, rep))
                        atomic_json(DIRECTORY / 'status.json', dict(completed=len(completed), requested=requested, checked_at=time.time()))
                    if (rep + 1) % 20 == 0:
                        print(f'{config}: {rep + 1}/{manifest["reps"]}; total={len(completed)}/{requested}', flush=True)

            with ThreadPoolExecutor(max_workers=manifest['workers']) as executor:
                futures = [executor.submit(worker, expiry, idle) for expiry in manifest['expiries'] for idle in manifest['idle_seconds']]
                for future in futures:
                    future.result()
        finally:
            stack.stop()
            atomic_json(DIRECTORY / 'cleanup.json', dict(owned_services_stopped=all(p.poll() is not None for p in stack.processes.values()), checked_at=time.time()))
        verify_preserved(before)
        final = validate_rows(saved_rows(), manifest)
        if len(final) != requested:
            raise ValueError('Incomplete probe')
        atomic_json(DIRECTORY / 'complete.json', dict(completed=len(final), requested=requested, csv_sha256=file_hash(CSV), finished_at=time.time()))
        print(f'Probe complete: {len(final)} pairs. Historical evidence unchanged; consent service stopped.', flush=True)


if __name__ == '__main__':
    run()
