"""Full-suite validation and artifact generation for the browser phase, preserving older runs."""
import argparse
import os
import shutil
import subprocess
import sys
import time

from common.procutil import kill_tree, spawn
from config import ROOT
from docs.report_sources import read_json
from experiments.build_report_tables import test_counts
from experiments.evidence import atomic_json, file_hash
from experiments.keepalive_support import verify_preserved

DIRECTORY = ROOT / 'runs/dashboard_validation'


def preservation():
    path = DIRECTORY / 'before.json'
    if path.exists():
        return read_json(path)
    previous = read_json(ROOT / 'runs/keepalive_repro/before.json')
    names = set(previous['protected_inputs'])
    names.update(read_json(ROOT / 'runs/keepalive_repro/results.json')['inputs'])
    names.update(['runs/keepalive_repro/results.json', 'runs/keepalive_repro/full_pytest.log'])
    if (ROOT / 'ConsentGuard_Demo_Guide.md').exists():
        names.add('ConsentGuard_Demo_Guide.md')
    record = dict(protected_inputs={name: file_hash(ROOT / name) for name in sorted(names)},
                  document_snapshots={'SPEC.md': file_hash(ROOT / 'SPEC.md')})
    atomic_json(path, record)
    return record


def verified_browser():
    path = ROOT / read_json(ROOT / 'runs/dashboard_browser/latest.json')['result_file']
    record = read_json(path)
    if not record.get('passed') or not record.get('owned_processes_stopped') or not record.get('checks') or any(not check['passed'] for check in record['checks']):
        raise ValueError('Complete the real browser checks before full validation')
    for name, digest in record['source_sha256'].items():
        if file_hash(ROOT / name) != digest:
            raise ValueError('Browser-tested source changed: ' + name)
    for screenshot in record['screenshots'].values():
        if file_hash(ROOT / screenshot['path']) != screenshot['sha256']:
            raise ValueError('Browser screenshot changed')
    return path, record


def run_full():
    verified_browser()
    before = preservation()
    verify_preserved(before)
    directory = DIRECTORY / str(time.time_ns())
    snapshot = directory / 'source'
    snapshot.mkdir(parents=True)
    names = subprocess.check_output(['git', '-c', 'safe.directory='+ROOT.as_posix(), 'ls-files',
                                     '--cached', '--others', '--exclude-standard', '-z'], cwd=ROOT).decode().split('\0')
    hashes = {}
    for name in sorted(set(filter(None, names))):
        source = (ROOT / name).resolve()
        if not source.is_relative_to(ROOT) or not source.is_file() or source.relative_to(ROOT).parts[0] in {'runs', 'logs', '.venv', '.git'}:
            continue
        target = snapshot / source.relative_to(ROOT)
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(source, target)
        hashes[name] = file_hash(source)
        if file_hash(target) != hashes[name]:
            raise ValueError('Source snapshot differs')
    xml, log = directory / 'tests.xml', directory / 'pytest.log'
    arguments = [sys.executable, '-m', 'pytest', '-q', '-p', 'no:cacheprovider', '--junitxml='+str(xml)]
    record = dict(started_at=time.time(), source_snapshot=snapshot.relative_to(ROOT).as_posix(),
                  source_sha256=hashes, arguments=arguments, xml=xml.relative_to(ROOT).as_posix(),
                  log=log.relative_to(ROOT).as_posix())
    metadata = directory / 'validation.json'
    atomic_json(metadata, record)
    atomic_json(DIRECTORY / 'latest.json', {'validation': metadata.relative_to(ROOT).as_posix()})
    child = spawn(arguments, dict(os.environ), log, snapshot)
    print('Full pytest started; log=' + log.relative_to(ROOT).as_posix(), flush=True)
    try:
        while child.poll() is None:
            time.sleep(10)
        code = child.returncode
    finally:
        kill_tree(child)
    record.update(finished_at=time.time(), exit_code=code)
    if xml.exists():
        record.update(tests=test_counts(xml), xml_sha256=file_hash(xml))
    atomic_json(metadata, record)
    verify_preserved(before)
    print(log.read_text(encoding='utf-8', errors='replace')[-6500:], flush=True)
    if code:
        raise RuntimeError('Dashboard full suite failed; evidence retained')


def verify_validation():
    path = ROOT / read_json(DIRECTORY / 'latest.json')['validation']
    record = read_json(path)
    if record.get('exit_code') != 0 or record['xml_sha256'] != file_hash(ROOT / record['xml']):
        raise ValueError('No successful full-suite dashboard validation')
    counts = test_counts(ROOT / record['xml'])
    if not counts['tests'] or counts['errors'] or counts['failures'] or counts['skipped']:
        raise ValueError('Dashboard suite is not fully green')
    for name, digest in record['source_sha256'].items():
        if name.endswith(('.py', '.js', '.mjs', '.html', '.css', '.svg')) and file_hash(ROOT / name) != digest:
            raise ValueError('Tested application source changed: ' + name)
    verify_preserved(read_json(DIRECTORY / 'before.json'))
    return path, record


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--artifacts-only', action='store_true')
    args = parser.parse_args()
    DIRECTORY.mkdir(parents=True, exist_ok=True)
    if not args.artifacts_only:
        run_full()
    verify_validation()
    from docs.build_dashboard import build
    build()
    print('Dashboard full validation, documentation and preservation checks completed.', flush=True)


if __name__ == '__main__':
    main()
