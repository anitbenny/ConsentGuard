"""Deterministic real-browser regression for busy-state consent confirmation."""
import argparse
import base64
import json
import os
import re
import socket
import subprocess
import sys
import time
from pathlib import Path

import httpx

from common.procutil import kill_tree, spawn
from config import ROOT
from experiments.evidence import atomic_json, file_hash


def require_available_ports(ports):
    """Never mistake someone else's app/debugger for an owned child."""
    if len(ports) != len(set(ports)) or any(not 1024 <= port <= 65535 for port in ports):
        raise ValueError('Choose distinct valid application and debugger ports')
    for port in ports:
        with socket.socket() as probe:
            probe.bind(('127.0.0.1', port))


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--port', type=int, default=8787)
    parser.add_argument('--debug-port', type=int, default=9237)
    args = parser.parse_args()
    directory = ROOT / 'runs/demo_race' / str(time.time_ns())
    directory.mkdir(parents=True)
    base, debug = f'http://127.0.0.1:{args.port}', f'http://127.0.0.1:{args.debug_port}'
    browser_path = Path(os.environ.get('PROGRAMFILES(X86)', 'C:/Program Files (x86)')) / 'Microsoft/Edge/Application/msedge.exe'
    if not browser_path.is_file():
        raise FileNotFoundError('Installed Microsoft Edge is required for this optional browser check')
    require_available_ports([args.port, args.debug_port])
    children = []
    sources = [p for p in (ROOT / 'dashboard').rglob('*') if p.is_file() and p.suffix in {'.py', '.js', '.html', '.css', '.svg'}]
    sources.extend([ROOT / 'experiments/consent_dialog_regression.py', ROOT / 'experiments/consent_dialog_regression.mjs'])
    record = dict(base_url=base, started_at=time.time(), directory=directory.relative_to(ROOT).as_posix(),
                  source_sha256={p.relative_to(ROOT).as_posix(): file_hash(p) for p in sources})
    try:
        children.append(spawn([sys.executable, '-m', 'dashboard', '--port', str(args.port)], dict(os.environ), directory / 'dashboard.log', ROOT))
        deadline = time.monotonic() + 30
        with httpx.Client(trust_env=False, timeout=1) as client:
            while True:
                if children[0].poll() is not None:
                    raise RuntimeError('The owned dashboard exited before readiness')
                try:
                    if client.get(base).status_code == 200:
                        break
                except httpx.HTTPError:
                    pass
                if time.monotonic() > deadline:
                    raise RuntimeError('Dashboard readiness deadline exceeded')
                time.sleep(.2)
        children.append(spawn([str(browser_path), '--headless=new', '--no-first-run', '--no-default-browser-check',
                               '--disable-background-networking', '--disable-extensions', '--disable-sync', '--disable-breakpad',
                               '--disable-crash-reporter', '--hide-scrollbars', '--remote-debugging-address=127.0.0.1',
                               '--remote-debugging-port='+str(args.debug_port), '--user-data-dir='+str(directory / 'profile'),
                               'about:blank'], dict(os.environ), directory / 'browser.log', ROOT))
        deadline = time.monotonic() + 30
        with httpx.Client(trust_env=False, timeout=1) as client:
            while True:
                try:
                    if client.get(debug + '/json/list').status_code == 200:
                        break
                except httpx.HTTPError:
                    pass
                if time.monotonic() > deadline:
                    raise RuntimeError('Browser debugging readiness deadline exceeded')
                time.sleep(.2)
        completed = subprocess.run(['node', 'experiments/consent_dialog_regression.mjs', base, debug], cwd=ROOT,
                                   capture_output=True, text=True, encoding='utf-8', timeout=600)
        (directory / 'driver.stderr.log').write_text(completed.stderr, encoding='utf-8')
        result = json.loads(completed.stdout)
        screenshots = {}
        for name, encoded in result.pop('screenshots', {}).items():
            path = directory / (name + '.png')
            path.write_bytes(base64.b64decode(encoded, validate=True))
            screenshots[name] = dict(path=path.relative_to(ROOT).as_posix(), sha256=file_hash(path))
        result.update(screenshots=screenshots, exit_code=completed.returncode)
        record.update(result)
    finally:
        # Ask the application to close its lab before tearing down the owned process tree.
        try:
            with httpx.Client(trust_env=False, timeout=15) as client:
                html = client.get(base).text
                token = re.search(r'name="csrf-token" content="([^"]+)"', html).group(1)
                client.post(base + '/api/lab/stop', headers={'X-CSRF-Token': token}, json={}).raise_for_status()
        except (httpx.HTTPError, AttributeError):
            pass
        for child in reversed(children):
            kill_tree(child)
        record.update(finished_at=time.time(), owned_processes_stopped=all(p.poll() is not None for p in children))
        atomic_json(directory / 'result.json', record)
        atomic_json(ROOT / 'runs/demo_race/latest.json', {'result_file': (directory / 'result.json').relative_to(ROOT).as_posix()})
    print(json.dumps({k: v for k, v in record.items() if k not in {'exported_session', 'checks'}}, indent=2))
    print('Browser checks passed:', sum(c['passed'] for c in record.get('checks', [])))
    raise SystemExit(0 if record.get('passed') else 1)


if __name__ == '__main__':
    main()
