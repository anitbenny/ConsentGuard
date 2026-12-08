"""Generate the browser evaluation guide and phase record from saved verification evidence."""
import json
import shutil

from config import ROOT
from dashboard.evidence import historical_summary
from docs.record_hardening import append_once
from docs.report_sources import read_json
from experiments.evidence import atomic_json, file_hash
from experiments.validate_dashboard import DIRECTORY, verified_browser, verify_validation


def section(path, name, content, before=None):
    start, end = '<!-- '+name+':start -->', '<!-- '+name+':end -->'
    current = path.read_text(encoding='utf-8')
    if start in current:
        first, rest = current.split(start, 1)
        _, last = rest.split(end, 1)
        current = first.rstrip() + '\n\n' + last.lstrip()
    block = start + '\n\n' + content.rstrip() + '\n\n' + end + '\n'
    if before and before in current:
        first, last = current.split(before, 1)
        current = first.rstrip() + '\n\n' + block + '\n' + before + last
    else:
        current = current.rstrip() + '\n\n' + block
    path.write_text(current, encoding='utf-8')


def build():
    validation_path, validation = verify_validation()
    browser_path, browser = verified_browser()
    historical = historical_summary()
    tests, checks = validation['tests'], len(browser['checks'])
    images = {}
    for name in ('live-desktop', 'attack-desktop', 'research-desktop', 'live-mobile'):
        source = ROOT / browser['screenshots'][name]['path']
        target = ROOT / 'reports' / ('dashboard_' + name + '.png')
        shutil.copy2(source, target)
        images[name] = target.relative_to(ROOT).as_posix()
    result = dict(kind='browser_evaluation_phase', validation=validation_path.relative_to(ROOT).as_posix(),
                  tests=tests, browser_result=browser_path.relative_to(ROOT).as_posix(), browser_checks=checks,
                  base_url=browser['base_url'], screenshots=images,
                  source_sha256={name: digest for name, digest in validation['source_sha256'].items()
                                 if name.startswith(('dashboard/', 'experiments/dashboard_', 'experiments/validate_dashboard', 'tests/test_dashboard', 'docs/build_dashboard'))},
                  original_data_preserved=True, original_criterion='NOT MET')
    inputs = [validation_path, ROOT / validation['xml'], browser_path, DIRECTORY / 'before.json',
              ROOT / 'runs/keepalive_repro/results.json', ROOT / 'reports/report_sources.json']
    inputs.extend(ROOT / item['path'] for item in browser['screenshots'].values())
    result['inputs'] = {p.relative_to(ROOT).as_posix(): file_hash(p) for p in inputs}
    atomic_json(DIRECTORY / 'results.json', result)
    summary = (
        '## Browser evaluation application\n\n'
        'The project now includes a local browser interface connected to the real consent and processor services. '
        'The operator can review notices, give independent consents, request decrypted permitted fields, withdraw '
        'analytics, observe delivery and agent access continuing, inspect signed receipts, run attacks, stop and '
        'restore the owned consent service, read processor audits and export a session. The live interface and '
        'historical evidence are clearly separated.\n\n'
        f"Current browser-phase full-suite result={tests}; browser checks passed={checks}. "
        f"Sources: `{validation['xml']}` and `{browser_path.relative_to(ROOT).as_posix()}`. "
        'Earlier report sections retain their historical validation versions. The new suite runs in a byte-verified '
        'source snapshot with fresh test storage. It does not replace any original campaign or keep-alive result.\n\n'
        '![Live browser evaluation after selective withdrawal]('+images['live-desktop']+')\n\n'
        'The browser steps use actual signed requests. Replay setup requests are counted separately in the live '
        'journal; wrong-subject audit rows remain visible with their actual record subject. An attack is labelled '
        'as establishing its target only when the actual denial reason matches that control and the replay setup '
        'was allowed. A successful attack on a baseline is displayed as an attack success. No data is pre-granted '
        'when a lab starts. Consent boxes are unchecked until the operator explicitly agrees.\n\n'
        'The terminal command starts the local web application; all demonstration interactions can then be made '
        'in the browser. Default live H uses fetch-on-every-request behavior for a clear functional demonstration; '
        'cache, propagation, design and failure policy can be selected for a fresh session. These interactions are '
        'demonstration observations, not additional campaign repetitions or proof of permanent settlement.\n\n'
        'Security boundary: loopback binding, allowed-host checks, same-origin mutation checks, a per-process CSRF '
        'token, a restrictive content security policy, strict synthetic inputs and allowlisted evidence downloads. '
        'Bearer tokens, holder private keys and administrator credentials remain server-side. This interface uses '
        'simulated authentication and shared local operator state; it is not a production multi-user portal.\n\n'
        'All protected historical input hashes match. The original zero-false-denial criterion remains **NOT MET**. '
        'No historical exception is retrospectively reclassified. The application does not implement deletion '
        'verification, production identity, signing-key rotation or a registered Consent Manager.\n\n'
        'Implementation checks found and fixed an empty-Authorization-header adapter bug and a Windows MIME '
        'mapping that served JavaScript as plain text. The MIME regression was observed failing before its fix. '
        'A UI refresh race was corrected so controls remain busy until displayed state catches up. The browser '
        'QA launcher refuses occupied app/debugger ports before it can operate another session. '
        'Existing tests and acceptance criteria were not weakened.\n'
    )
    section(ROOT / 'REPORT.md', 'browser-evaluation', summary)
    section(ROOT / 'reports/acceptance.md', 'browser-evaluation',
            '## Browser interface validation\n\n'
            f"Current complete suite: {tests}; real-browser checks passed: {checks}. "
            f"Sources: `{validation['xml']}`; `{browser_path.relative_to(ROOT).as_posix()}`. "
            'The browser verifies real consent, receipt signatures, independent withdrawal, attacks, outage/recovery, '
            'historical chart loading, desktop/mobile layout and evidence export. Original experiment records remain '
            'byte-preserved and separate. The original zero-false-denial criterion remains **NOT MET**.\n')
    guide = f'''# Demonstrate ConsentGuard in the browser

Start from PowerShell in the project folder:

```powershell
.\\.venv\\Scripts\\python.exe -m dashboard --open-browser
```

Open {browser['base_url']} if the browser does not open automatically. The command starts the web application;
the **Start live lab** button starts its owned consent, delivery and analytics services. Authentication is simulated.
Use synthetic records only. No consent is granted automatically.

## Present the customer story

- Explain that delivery, analytics and order status have independent permissions.
- Click **Begin walkthrough**. Read the live notices and explicitly check each purpose before giving consent.
- Open **View receipt** to show the signed event hash, notice hash and verified signature.
- Continue the walkthrough to request permitted data and show successful processor responses.
- Run the boundary checks. Explain the actual audience, subject and request-binding denial reasons.
- Withdraw analytics. Request each purpose again: analytics is denied after revocation is learned, while delivery
  and order status remain independently usable. Read each card's last access result.
- Inspect **Decision trail** and export the session evidence. Exported evidence contains decisions and receipts,
  not bearer tokens or holder keys.

![Live evaluation application](../{images['live-desktop']})

## Show the engineering depth

In **Attack lab**, run replay, stolen-token and field-escalation checks. A field request targets data actually
stored at the processor. The result distinguishes the attacked control from an unrelated blocking control.
The replay attack first makes a legitimate request, then repeats the exact signed request.

Use **Lab configuration** to start a fresh baseline or H session. Each session has a new evidence directory.
Previously exported and recorded session files remain in place. In the cached-flag baseline, a stored field
outside a delivery token's scope can be released; this is displayed as an attack success.

In H with fresh-status enforcement, stop the consent service and request permitted delivery data. Explain
the actual fail-closed denial. Restore the service and request again to show recovery. Cached and fail-open
configurations can behave differently; describe the result you observe.

## Show the research separately

**Research evidence** verifies original raw hashes before displaying saved results. Recorded propagation
configurations={historical['propagation']['configurations']}; repetitions each={historical['propagation']['reps']};
completed propagation trials={historical['propagation']['trials']}; completed outage trials={historical['outage']['trials']};
separate keep-alive pairs={historical['keepalive']['pairs']}. These are historical measurements, not live counters.

The original normal-condition false-denial criterion remains **NOT MET**. The original false denials remain
{historical['original_false_denials']}. Explain the fail-closed availability cost without claiming that later
diagnostics prove the cause of historical exceptions. Settled enforcement uses the last successful request,
not the first denial. A finite demonstration cannot prove permanent cessation or deletion of earlier copies.

## Validation and cleanup

Current full-suite result: {tests}. Real-browser checks passed: {checks}.
Sources: `{validation['xml']}` and `{browser_path.relative_to(ROOT).as_posix()}`.

```powershell
.\\.venv\\Scripts\\python.exe -m pytest -q -m "not slow" -p no:cacheprovider
.\\.venv\\Scripts\\python.exe -m experiments.dashboard_browser
.\\.venv\\Scripts\\python.exe -m experiments.validate_dashboard
```

The browser QA helper uses installed Edge and Node, creates an owned project-local browser profile, and stops
its processes. Stop a manually started dashboard before running browser QA on the same port. The full-suite
launcher uses fresh source/run storage and preserves historical validation files. `--artifacts-only` rebuilds
the browser documents after a successful current full validation. Run it only with the saved raw evidence available.

Finish the live lab with **Finish session**. Press **Ctrl+C** in the dashboard terminal to stop the web application
and any remaining services it owns. Each session's `dashboard_actions.jsonl` and processor databases are kept
in its printed run directory. The application does not overwrite `runs/final_demo.json` or campaign rows.
'''
    (ROOT / 'docs/EVALUATION.md').write_text(guide, encoding='utf-8')
    readme = f'''# ConsentGuard

A local consent enforcement and revocation prototype aligned to DPDP obligations, with a live browser
evaluation application and preserved experimental evidence. The payload-blind consent service signs consent
records and revocation status; participating processors enforce permissions before releasing synthetic data.

## Run the browser application

From PowerShell in the project directory:

```powershell
.\\.venv\\Scripts\\python.exe -m dashboard --open-browser
```

Open {browser['base_url']}. Click **Start live lab** or **Begin walkthrough**. Review notices, grant separate
permissions, request data, try attacks, withdraw analytics and observe delivery continuing. The browser shows
actual processor responses, receipt verification and audit records. **Finish session** stops the owned lab;
**Ctrl+C** stops the web application and its remaining owned services.

![ConsentGuard browser evaluation](./{images['live-desktop']})

- **Live consent lab:** customer selection, purpose-specific consent, data requests, receipts, withdrawal and audit export.
- **Attack lab:** real unauthorized requests, targeted-control attribution, and controlled issuer outage/recovery.
- **Research evidence:** preserved campaign results, charts, original acceptance findings and governance evidence.
- **How it works:** architecture, security controls, threat boundaries and viva explanations.

[Browser evaluation guide](docs/EVALUATION.md) · [Project report](REPORT.md) ·
[Acceptance evidence](reports/acceptance.md) · [Project understanding](docs/PROJECT_UNDERSTANDING.md) ·
[Assumptions](docs/ASSUMPTIONS.md) · [Progress](PROGRESS.md)

## Setup

The existing workspace already contains the virtual environment. For a new environment, use the tested lock:

```powershell
py -3.12 -m venv .venv
.\\.venv\\Scripts\\python.exe -m pip install -r requirements.lock.txt
```

The application uses the existing Python dependencies and local HTML, CSS and JavaScript. Node and installed
Microsoft Edge are needed only for the optional automated browser QA helper. A fresh code checkout can operate
the live lab, but lacks the ignored raw campaigns; missing historical evidence is reported explicitly, without
substitute results. The validation/report builder requires the preserved experiment files.

## Verify

```powershell
.\\.venv\\Scripts\\python.exe -m pytest -q -m "not slow" -p no:cacheprovider
.\\.venv\\Scripts\\python.exe -m experiments.dashboard_browser
.\\.venv\\Scripts\\python.exe -m experiments.validate_dashboard
```

Stop a manually started dashboard before automated browser QA uses the same port. Full validation runs the whole
suite in a byte-verified source snapshot with fresh test storage, preserving immutable historical smoke records.
Current full-suite result={tests}; real-browser checks passed={checks}. Source: `{validation['xml']}` and
`{browser_path.relative_to(ROOT).as_posix()}`. Use `--artifacts-only` on the dashboard validator for document regeneration
after a successful current validation. Earlier phase-specific validators remain historical workflows and should
not overwrite their preserved validation families.

## Evidence and interpretation

Original propagation: configurations={historical['propagation']['configurations']}, repetitions each={historical['propagation']['reps']},
trials={historical['propagation']['trials']}. Original outage trials={historical['outage']['trials']}. Separate keep-alive
probe pairs={historical['keepalive']['pairs']}. Sources: original manifests, raw CSV/JSON files and read-only summaries.
The original zero-false-denial criterion remains **NOT MET**, with original false denials={historical['original_false_denials']}.
Current demonstrations and subsequent variants are separate; they do not replace or pool with those observations.

- `runs/stack_*`: unique service stores and interactive session journals; local keys are kept here and ignored by Git.
- `runs/propagation_full`, `runs/outage_full`: original immutable campaigns and completion records.
- `runs/hardening`, `runs/keepalive_variant`, `runs/keepalive_repro`: separately versioned diagnostics and probes.
- `runs/dashboard_browser`, `runs/dashboard_validation`: actual browser checks, screenshots and full-suite validation.
- `reports/`: generated measurements, acceptance findings, charts, audit and evidence provenance.
- `docs/`: design understanding, governance, risk, incident drill and browser evaluation guide.

## Boundaries

Synthetic data, simulated authentication, shared local operator state and loopback traffic make this an educational
prototype. The local interface uses host/origin checks, CSRF protection and a restrictive content security policy;
it is not a production multi-user portal. No deployment-grade identity, key rotation, delegation or deletion
verification is claimed. A processor bypassing its enforcement gate can retain copies. Status is adapted from
W3C Bitstring Status List v1.0. Settled enforcement concerns the last successful request in the observed window;
measurements provide evidence of technically achievable propagation and do not define legally reasonable time.
'''
    (ROOT / 'README.md').write_text(readme, encoding='utf-8')
    assumptions = (
        'The user expanded the project from a terminal-oriented prototype to a browser-based evaluation application. '
        'The optional dashboard in SPEC is implemented using the existing local FastAPI stack and buildless assets. '
        'The Sites skill was used for local interface design and verification; no hosted deployment was requested. '
        'The dashboard owns a separate stack, uses real consent/processor APIs, retains holder tokens server-side, '
        'and never edits an original campaign row or historical validation record. Default interactive H fetches '
        'status on each request; cached/push/poll and baseline options are separate live configurations. '
        'Interactive results are not treated as new campaign repetitions.\n\n'
        f"Complete suite={tests}; real-browser checks passed={checks}. Sources: `{validation['xml']}` and "
        f"`{browser_path.relative_to(ROOT).as_posix()}`. The new tests first failed because the dashboard did not exist. "
        'A later genuine adapter error in the no-token path, a Windows JavaScript MIME error and a UI refresh '
        'race were fixed. Browser QA also refuses occupied ports before opening or stopping a session, '
        'with a failing MIME regression retained. No existing test was weakened. The browser checks include '
        'desktop/mobile layouts and actual consent, attack, outage/recovery and preserved-evidence flows.\n\n'
        'Limitations: shared local operator, simulated login, synthetic payloads, no verified erasure or production '
        'identity. A denied request is not proof of permanent settlement. A block by a different control is flagged. '
        'The original zero-false-denial criterion remains NOT MET. The pre-existing SPEC edit and user demo guide '
        'are preserved, as are the original report measurements. The new evaluation guide is docs/EVALUATION.md.'
    )
    append_once(ROOT / 'docs/ASSUMPTIONS.md', '## Browser evaluation interface', assumptions)
    append_once(ROOT / 'PROGRESS.md', '## Browser evaluation application execution record',
                '- [x] Browser evaluation application implemented and verified. Files added: dashboard application, '
                'controller, evidence reader and static assets; real-service dashboard tests; browser QA and isolated '
                'full-validation launchers; generated evaluation guide, screenshots, source ledger and phase summary. '
                'Updated README, REPORT, acceptance evidence, assumptions and progress.\n\n' + assumptions + '\n\n'
                'Anything not done: production deployment, production authentication, signing-key rotation, '
                'delegation and deletion verification remain outside this phase. No grade or legal certification is claimed.')
    sources = dict(result['inputs'])
    sources.update({name: file_hash(ROOT / name) for name in result['source_sha256']})
    sources.update({name: file_hash(ROOT / name) for name in images.values()})
    atomic_json(ROOT / 'reports/dashboard_sources.json', sources)
    (ROOT / 'reports/dashboard_validation.md').write_text(
        '# Browser evaluation validation\n\n' + summary.replace('(reports/', '('), encoding='utf-8')
    verify_validation()
    print(json.dumps(dict(tests=tests, browser_checks=checks, historical_data_preserved=True), indent=2))
    return result


if __name__ == '__main__':
    build()
