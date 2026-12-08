"""Independently rehearse the real browser demo and record a browser-only fallback."""
import base64
import json
import os
import re
import subprocess
import sys
import time
from pathlib import Path

import httpx

from common.procutil import kill_tree, spawn
from config import ROOT
from experiments.dashboard_browser import require_available_ports
from experiments.evidence import atomic_json, file_hash


def main():
    directory = ROOT / 'runs/demo_review' / str(time.time_ns())
    directory.mkdir(parents=True)
    atomic_json(ROOT / 'runs/demo_review/latest.json', {'directory': directory.relative_to(ROOT).as_posix()})
    require_available_ports([8787, 9241])
    edge = Path(os.environ['PROGRAMFILES(X86)']) / 'Microsoft/Edge/Application/msedge.exe'
    children = []
    record = dict(started_at=time.time(), source_sha256={
        p.relative_to(ROOT).as_posix(): file_hash(p)
        for p in [*ROOT.joinpath('dashboard').rglob('*.py'), *ROOT.joinpath('dashboard/static').glob('*'),
                  ROOT / 'experiments/demo_review.py', ROOT / 'experiments/demo_review.mjs'] if p.is_file()})
    try:
        children.append(spawn([sys.executable, '-m', 'dashboard'], dict(os.environ), directory / 'dashboard.log', ROOT))
        children.append(spawn([str(edge), '--headless=new', '--no-first-run', '--no-default-browser-check',
                               '--disable-background-networking', '--disable-extensions', '--disable-sync',
                               '--remote-debugging-address=127.0.0.1', '--remote-debugging-port=9241',
                               '--user-data-dir='+str(directory / 'profile'), 'about:blank'],
                              dict(os.environ), directory / 'browser.log', ROOT))
        with httpx.Client(trust_env=False, timeout=1) as client:
            for url in ['http://127.0.0.1:8787', 'http://127.0.0.1:9241/json/list']:
                deadline = time.monotonic() + 30
                while True:
                    try:
                        client.get(url).raise_for_status()
                        break
                    except httpx.HTTPError:
                        if time.monotonic() > deadline:
                            raise
                        time.sleep(.2)
        result = subprocess.run(['node', 'experiments/demo_review.mjs', 'http://127.0.0.1:8787',
                                 'http://127.0.0.1:9241'], cwd=ROOT, capture_output=True, text=True,
                                encoding='utf-8', timeout=600)
        (directory / 'driver.stderr.log').write_text(result.stderr, encoding='utf-8')
        captured = json.loads(result.stdout)
        images = {}
        for name, encoded in captured.pop('screenshots', {}).items():
            path = directory / (name + '.png')
            path.write_bytes(base64.b64decode(encoded, validate=True))
            images[name] = dict(path=path.relative_to(ROOT).as_posix(), sha256=file_hash(path))
        video = captured.pop('video', None)
        if video:
            path = directory / 'ConsentGuard_browser_demo.webm'
            path.write_bytes(base64.b64decode(video, validate=True))
            captured['video'] = dict(path=path.relative_to(ROOT).as_posix(), sha256=file_hash(path), bytes=path.stat().st_size)
        record.update(captured, screenshots=images, driver_exit_code=result.returncode)
    finally:
        for child in reversed(children):
            kill_tree(child)
        record.update(finished_at=time.time(), owned_processes_stopped=all(p.poll() is not None for p in children))
        atomic_json(directory / 'result.json', record)
    print(json.dumps({k: v for k, v in record.items() if k not in {'source_sha256', 'exported_session', 'checks'}}, indent=2))
    if not record.get('passed'):
        raise SystemExit(1)


if __name__ == '__main__':
    main()
