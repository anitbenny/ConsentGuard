"""Derive the idle probe's table and single chart from immutable pair observations."""
import json
import statistics
from collections import Counter

import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt

from config import ROOT
from docs.report_sources import read_json
from experiments.build_report_tables import table, test_counts
from experiments.evidence import atomic_json, file_hash
from experiments.keepalive_repro import CSV, DIRECTORY, protocol, saved_rows, validate_rows
from experiments.keepalive_support import verify_preserved


def summarize(pairs, expiry, idle):
    first = Counter(p['first_exception_type'] for p in pairs if p['first_exception_type'])
    second = Counter(p['second_exception_type'] for p in pairs if p['second_exception_type'])
    eligible = [p for p in pairs if p['eligible']]
    eligible_errors = Counter(p['second_exception_type'] for p in eligible if p['second_exception_type'])
    actual = [p['actual_idle_s'] for p in pairs]
    return dict(expiry_s=expiry, idle_s=idle, pairs=len(pairs), eligible=len(eligible),
                first_errors=sum(first.values()), first_exception_types=dict(first), second_exception_types=dict(second),
                eligible_second_exception_types=dict(eligible_errors),
                remote_protocol_errors=second['RemoteProtocolError'], read_errors=second['ReadError'],
                other_errors=sum(n for k, n in second.items() if k not in {'RemoteProtocolError', 'ReadError'}),
                connection_reused=sum(p['connection_reused'] is True for p in pairs),
                first_connects=sum(p['first_connects'] for p in pairs), second_connects=sum(p['second_connects'] for p in pairs),
                actual_idle_min_s=min(actual), actual_idle_median_s=statistics.median(actual), actual_idle_max_s=max(actual))


def collect():
    manifest = read_json(DIRECTORY / 'manifest.json')
    if manifest != protocol():
        raise ValueError('Probe source/protocol differs from its saved manifest')
    verify_preserved(read_json(DIRECTORY / 'before.json'))
    rows = saved_rows()
    seen = validate_rows(rows, manifest)
    requested = len(manifest['expiries']) * len(manifest['idle_seconds']) * manifest['reps']
    complete = read_json(DIRECTORY / 'complete.json')
    if len(seen) != requested or complete['completed'] != requested or complete['requested'] != requested or complete['csv_sha256'] != file_hash(CSV):
        raise ValueError('Probe repetitions incomplete or CSV changed')
    if not read_json(DIRECTORY / 'cleanup.json')['owned_services_stopped']:
        raise ValueError('Probe consent service was not stopped')
    pairs, inputs, failures = [], {}, []
    for row in rows:
        raw = ROOT / row['raw_file']
        pair = read_json(raw)
        for name, value in pair.items():
            if name in row:
                expected = '' if value is None else str(value)
                if str(row[name]) != expected:
                    raise ValueError('Probe CSV disagrees with a raw pair: '+name)
        if pair['eligible'] != (not pair['first_exception_type']) or pair['actual_idle_s'] < pair['idle_s']:
            raise ValueError('Invalid prime eligibility or shortened idle interval')
        effective = pair['effective']
        if (effective['keepalive_expiry_s'] != pair['expiry_s'] or effective['max_connections'] != manifest['max_connections']
                or effective['max_keepalive_connections'] != manifest['max_keepalive_connections']
                or set(effective['timeout'].values()) != {manifest['timeout_s']}):
            raise ValueError('Probe transport settings differ')
        pairs.append(pair)
        if pair['first_exception_type'] or pair['second_exception_type']:
            failures.append(dict(raw_file=row['raw_file'], **{k: pair[k] for k in
                ('expiry_s', 'idle_s', 'rep', 'eligible', 'actual_idle_s', 'first_exception_type',
                 'second_exception_type', 'first_detail', 'second_detail', 'first_connects', 'second_connects')}))
        inputs[row['raw_file']] = file_hash(raw)
    for run_dir in {p['service_run_dir'] for p in pairs}:
        directory = (ROOT / run_dir).resolve()
        if not directory.is_relative_to(ROOT / 'runs' / 'stack_150'):
            raise ValueError('Unexpected probe service evidence directory')
        log = directory / 'consent.out.log'
        inputs[log.relative_to(ROOT).as_posix()] = file_hash(log)
    for path in (CSV, DIRECTORY / 'manifest.json', DIRECTORY / 'complete.json', DIRECTORY / 'before.json', DIRECTORY / 'cleanup.json', DIRECTORY / 'service.json'):
        inputs[path.relative_to(ROOT).as_posix()] = file_hash(path)
    summaries = []
    for expiry in manifest['expiries']:
        for idle in manifest['idle_seconds']:
            selected = [p for p in pairs if p['expiry_s'] == expiry and p['idle_s'] == idle]
            if len(selected) != manifest['reps']:
                raise ValueError('Missing probe configuration repetitions')
            summaries.append(summarize(selected, expiry, idle))
    return dict(manifest=manifest, summaries=summaries, inputs=inputs, failure_pairs=failures,
                longest_idle={k: max(pairs, key=lambda p: p['actual_idle_s'])[k]
                              for k in ('expiry_s', 'idle_s', 'rep', 'actual_idle_s')},
                total_pairs=len(pairs), total_fetch_attempts=len(pairs)*2,
                observed_fetch_exceptions=dict(Counter(p[phase+'_exception_type'] for p in pairs for phase in ('first', 'second') if p[phase+'_exception_type'])))


def build():
    result = collect()
    manifest, rows = result['manifest'], result['summaries']
    tests = test_counts(DIRECTORY / 'tests.xml')
    validation = read_json(DIRECTORY / 'validation_snapshot.json')
    if not tests['tests'] or tests['failures'] or tests['errors'] or tests['skipped'] or validation['exit_code'] or validation['tests_xml_sha256'] != file_hash(DIRECTORY / 'tests.xml'):
        raise ValueError('Full-suite validation is not green/current')
    if read_json(DIRECTORY / 'process_check.json')['owned_uvicorn']:
        raise ValueError('ConsentGuard services remain after validation')
    for name, digest in validation['source_sha256'].items():
        if name.endswith('.py') and file_hash(ROOT / name) != digest:
            raise ValueError('Python source changed after full validation: '+name)
    result['tests'] = tests
    result['validation_elapsed_s'] = validation['finished_at'] - validation['started_at']
    for path in (DIRECTORY / 'tests.xml', DIRECTORY / 'validation_snapshot.json', DIRECTORY / 'process_check.json', DIRECTORY / 'resume_check.json'):
        result['inputs'][path.relative_to(ROOT).as_posix()] = file_hash(path)
    resume = read_json(DIRECTORY / 'resume_check.json')
    if not resume['csv_unchanged'] or resume['csv_sha256'] != file_hash(CSV):
        raise ValueError('Completed probe CSV was changed after resume verification')
    fig, ax = plt.subplots(figsize=(9, 4.5))
    xs = list(range(len(manifest['idle_seconds'])))
    for i, expiry in enumerate(manifest['expiries']):
        selected = [r for r in rows if r['expiry_s'] == expiry]
        values = [r['remote_protocol_errors'] + r['read_errors'] for r in selected]
        positions = [x + (i - .5)*.35 for x in xs]
        bars = ax.bar(positions, values, width=.35, label=f'Client expiry {expiry:g} s', edgecolor='black')
        ax.bar_label(bars, padding=3)
    maximum = max(r['remote_protocol_errors'] + r['read_errors'] for r in rows)
    ax.set_ylim(0, max(1, maximum * 1.3))
    ax.set_xticks(xs, [f'{x:g}' for x in manifest['idle_seconds']])
    ax.set_xlabel('Requested idle interval (seconds)')
    ax.set_ylabel('Second-fetch RemoteProtocolError + ReadError (count)')
    ax.set_title(f'Real consent-service idle probe: {manifest["reps"]} pairs per bar')
    ax.legend()
    ax.grid(axis='y', alpha=.2)
    fig.tight_layout()
    chart = ROOT / 'reports' / 'keepalive_repro.png'
    fig.savefig(chart, dpi=160)
    plt.close(fig)
    columns = [('expiry_s', 'Client expiry s'), ('idle_s', 'Idle s'), ('pairs', 'Pairs'),
               ('first_errors', 'First-fetch errors'), ('remote_protocol_errors', 'Second RemoteProtocolError'),
               ('read_errors', 'Second ReadError'), ('other_errors', 'Second other errors'),
               ('connection_reused', 'Reused connection'), ('actual_idle_median_s', 'Actual idle median s'),
               ('actual_idle_max_s', 'Actual idle max s')]
    errors = sum(r['remote_protocol_errors'] + r['read_errors'] for r in rows)
    first_errors = sum(r['first_errors'] for r in rows)
    conclusion = ('The requested natural race was not reproduced in these observations. '
                  if errors == 0 else
                  'Transport failures were observed; their exception types alone do not prove that an idle-close race caused them. ')
    failure_text = 'Recorded error pairs: ' + ('; '.join(
        f"expiry={p['expiry_s']} s, idle={p['idle_s']} s, rep={p['rep']}, "
        f"actual idle={p['actual_idle_s']:.6f} s, first exception={p['first_exception_type'] or 'none'}, "
        f"second exception={p['second_exception_type'] or 'none'}, second TCP connects={p['second_connects']}, "
        f"cause types={p['second_detail'].get('cause_types', [])}, OS codes={p['second_detail'].get('os_error_codes', [])}, "
        f"safe message={p['second_detail'].get('message', 'none')}, "
        f"raw=`{p['raw_file']}`" for p in result['failure_pairs']) or 'none') + '.'
    boundary = [p for p in result['failure_pairs'] if p['eligible'] and p['expiry_s'] == manifest['expiries'][0]
                and p['idle_s'] == manifest['server_keepalive_timeout_s'] and p['second_connects'] == 0
                and p['second_exception_type'] in {'RemoteProtocolError', 'ReadError'}]
    if boundary:
        conclusion += (f"Default-expiry failures at the server idle boundary with a successful prime and no new TCP connect="
                       f"{len(boundary)}. This observed pattern supports a pooled-connection idle-close race; "
                       'the probe did not capture the exact socket-close interleaving. ')
    text = '\n\n'.join([
        '## Separate real-service keep-alive reproduction probe',
        'Source: `runs/keepalive_repro.csv`, its hashed raw pair files, and `runs/keepalive_repro/manifest.json`. '
        'This probe is separate from all consent campaigns and diagnostic reruns; no results are pooled or replaced. '
        'The original normal-condition zero-false-denial criterion remains **NOT MET**.',
        f"Completed pairs={result['total_pairs']}; fetch attempts={result['total_fetch_attempts']}; "
        f"repetitions per expiry/idle combination={manifest['reps']}. "
        f"Server keep-alive timeout={manifest['server_keepalive_timeout_s']} seconds. "
        f"Observed exception types across both fetches={json.dumps(result['observed_fetch_exceptions'], sort_keys=True)}.",
        table(rows, columns),
        '![Second-fetch transport errors by idle interval and client expiry](reports/keepalive_repro.png)',
        f"First-fetch errors={first_errors}; second-fetch RemoteProtocolError/ReadError total={errors}. "
        'The table counts all second-fetch exceptions. A failed prime is ineligible as connection-reuse evidence; '
        'eligible-only exception counts, both fetch phases, measured idle minima/maxima, TCP connect counts and '
        'safe diagnostics are retained in `runs/keepalive_repro/results.json` and raw pair files. '
        'Reused connection means identical network-stream objects observed by the HTTP response hooks; '
        'if either fetch fails before its response hook, reuse is unknown rather than inferred from an error. '
        'A response hook observes headers and does not establish successful body consumption.',
        failure_text,
        f"Longest observed idle={result['longest_idle']['actual_idle_s']:.6f} seconds at requested idle="
        f"{result['longest_idle']['idle_s']} seconds, client expiry={result['longest_idle']['expiry_s']} seconds, "
        f"rep={result['longest_idle']['rep']}. The reason for large wakeup/timing overruns was not established. "
        'Every row remains in its requested configuration; none is silently replaced or excluded. '
        'The chart groups by requested idle, while the table exposes actual timing maxima. '
        'These overruns limit how strictly a requested interval can be interpreted as an achieved interval.',
        f"Each pair creates a fresh processor StatusClient and closes it after the second fetch. Its "
        f"{manifest['method']} performs the real signed `{manifest['endpoint']}` fetch, avoiding cached get and "
        f"ACK traffic. The default-expiry branch omits the expiry argument; the variant supplies the requested expiry. "
        f"Both retain timeout={manifest['timeout_s']} seconds, connection limit={manifest['max_connections']}, "
        f"idle-connection limit={manifest['max_keepalive_connections']}, and retry count={manifest['retry_count']}. "
        f"There are {manifest['workers']} independent client workers, one serial worker per expiry/idle combination, "
        'sharing an otherwise idle local consent service. Targeted regression checks overlapped opening probe pairs; '
        'full-suite validation ran afterwards. Actual idle duration uses a monotonic clock; OS scheduling '
        'can overshoot the requested value. Every completed pair is flushed to an append-only CSV checkpoint. '
        'No processor enforcement request or withdrawal is performed, so these are transport errors, not measured false denials.',
        conclusion + 'The schedule is repeatable; socket-close interleavings are not deterministic. '
        'HTTPX may discard an expired or visibly closed connection before reuse, including at equal idle lifetimes. '
        'No socket-close fault, timeout change, shortened sleep or retry was injected to force an error. '
        'Without a captured failing interleaving, this probe cannot establish the cause of historical denials, '
        'prove the expiry variant eliminates them, or exclude other transport causes. '
        'These isolated pairs omit processor concurrency and notification traffic from campaigns; the comparison '
        'therefore addresses this specific idle schedule rather than every production timing pattern.',
        f"Full-suite result={tests}; recorded validation elapsed seconds={result['validation_elapsed_s']:.3f}. "
        'Source: `runs/keepalive_repro/tests.xml` and `validation_snapshot.json`. '
        'Full tests run afterwards in a verified fresh source snapshot so historical smoke data is preserved. '
        'The owned probe consent service was stopped and protected historical evidence hashes still match.'
    ]) + '\n'
    (ROOT / 'reports' / 'keepalive_repro.md').write_text(text.replace('(reports/keepalive_repro.png)', '(keepalive_repro.png)'), encoding='utf-8')
    atomic_json(DIRECTORY / 'results.json', result)
    return text


if __name__ == '__main__':
    build()
