"""Build an offline presentation and rehearsal guide from verified experiment files."""
import html
import json

from config import ROOT
from dashboard.evidence import historical_summary
from docs.build_dashboard import section
from docs.report_sources import read_json
from experiments.evidence import atomic_json, file_hash
from experiments.validate_dashboard import verified_browser, verify_validation


def verify_sources(root, ledger):
    root = root.resolve()
    for name, expected in ledger.items():
        path = (root / name).resolve()
        if not path.is_relative_to(root):
            raise ValueError('Evidence outside project: ' + name)
        if file_hash(path) != expected:
            raise ValueError('Evidence changed: ' + name)


def table(headers, rows):
    def cells(tag, values):
        return ''.join(f'<{tag}>{html.escape(str(value))}</{tag}>' for value in values)
    return '<table><thead><tr>' + cells('th', headers) + '</tr></thead><tbody>' + ''.join(
        '<tr>' + cells('td', row) + '</tr>' for row in rows) + '</tbody></table>'


def build():
    validation_path, validation = verify_validation()
    browser_path, browser = verified_browser()
    ledger = {}
    for name in ('reports/report_sources.json', 'reports/dashboard_sources.json'):
        recorded = read_json(ROOT / name)
        verify_sources(ROOT, recorded)
        ledger.update(recorded)
        ledger[name] = file_hash(ROOT / name)
    historical = historical_summary()
    decision = read_json(ROOT / 'reports/decision.json')
    chosen = decision['chosen']
    normal = [r for r in historical['propagation']['rows'] if r['cond'] == 'normal'
              and (r['design'] != 'h' or float(r['ttl']) == chosen['ttl'])]
    results = table(['Design', 'Mode', 'TTL s', 'Trials', 'Last grant median s', 'Median CI', 'Censored', 'False denials'],
                    [(r['design'].upper(), r['prop'], r['ttl'], r['n'], f"{float(r['settled_s_median']):.3f}",
                      f"[{float(r['settled_s_ci_low']):.3f}, {float(r['settled_s_ci_high']):.3f}]",
                      r['censored'], r['false_denials']) for r in normal])
    tests = validation['tests']
    checks = len(browser['checks'])
    counts = (f"{historical['propagation']['configurations']} propagation configurations × "
              f"{historical['propagation']['reps']} repetitions = {historical['propagation']['trials']} completed trials")
    attacks = {(r['design'], r['attack_id']): r['result'] for r in historical['attacks']}
    slides = [
        ('ConsentGuard', '<p class="lead">Can a customer withdraw analytics while delivery keeps working?</p>'
         '<p>A consent enforcement and revocation prototype aligned to DPDP obligations.</p>'
         '<p class="badge">Live browser application · real local services · synthetic records</p>'
         '<p>Contribution: purpose-specific enforcement, signed revocation, adversarial evaluation and a measured privacy–availability decision.</p>'),
        ('The system behind the screen', '<div class="flow"><article><h2>Customer</h2><p>Reviews notice<br>Chooses each purpose</p></article>'
         '<span>→</span><article><h2>Consent service</h2><p>Signs receipts and scoped tokens<br>Publishes signed revocation</p></article>'
         '<span>→</span><article><h2>Processors</h2><p>Delivery and analytics<br>Check before decrypting</p></article></div>'
         '<p>The fiduciary seals synthetic records for each processor. The agent is limited to order status.</p>'
         '<p class="callout">Payload-blind means the consent service does not handle customer payloads. Its pseudonymous consent metadata can still be personal data.</p>'),
        ('What the hardened gate verifies', '<div class="columns"><article><h2>Permission</h2><p>Issuer and signature, recipient, validity, subject, purpose and requested fields.</p></article>'
         '<article><h2>Use of permission</h2><p>Holder proof binds the exact request. Nonces reject replay. Signed revocation and persisted versions reject stale rollback.</p></article></div>'
         '<p>A signed token alone is insufficient: it can be misused, replayed or remain valid after consent is withdrawn.</p>'
         '<p>Status is adapted from W3C Bitstring Status List v1.0. Participating processors must use the gate.</p>'),
        ('Switch to the live application', '<img class="screenshot" src="../reports/dashboard_live-desktop.png" alt="Actual browser evaluation after selective withdrawal">'
         '<p>Review → give consent → permitted access → attack boundaries → withdraw analytics → request again.</p>'
         '<p>Show the signed receipt, actual denial reasons and processor Decision trail. Export the session.</p>'),
        ('Experimental method', f'<p class="lead">{counts}</p>'
         f"<p>Separate outage campaign: {historical['outage']['configurations']} configurations × {historical['outage']['reps']} repetitions = {historical['outage']['trials']} completed trials.</p>"
         '<p>Compare the proposed H design with B1 cached flags and B2 signed tokens with periodic refresh. Conditions: normal operation, dropped notifications and a processor outage.</p>'
         '<p>Separate processes, resumable raw rows, source hashes, actual request timestamps and bootstrap intervals. Parallel stacks and local scheduling limit generalisation.</p>'
         '<p class="callout">First denial is not settlement. Use the last successful request and retain censored observations and late grants.</p>'),
        ('Observed normal-condition results', results +
         '<p>Selected normal-condition rows; H uses the TTL chosen by the separate outage policy rule. Baselines retain their own cache semantics. This selection is not a claim that configurations are identical.</p>'
         '<p>Intervals are bootstrap intervals for the median; displayed values are rounded by this script. A censored observation is not proven cessation.</p>'
         '<p class="source">Source: original raw campaign CSV/JSON, reports/propagation_summary.csv. Complete conditions and charts are in Research evidence and REPORT.md.</p>'),
        ('The privacy–availability decision', '<div class="columns"><img class="chart" src="../reports/outage_tradeoff.png" alt="Measured outage trade-off">'
         f"<article><h2>Measured policy</h2><p>Fail {chosen['fail']}; TTL {chosen['ttl']:g} s; decision branch {decision['branch']}.</p>"
         f"<p>Observed post-withdrawal grants: median {chosen['analytics_grants_after_withdrawal_median']:g}, maximum {chosen['analytics_grants_after_withdrawal_max']:g}.</p>"
         f"<p>Legitimate delivery denials during outage: median {chosen['delivery_denied_median']:g}, CI [{chosen['delivery_denied_ci_low']:g}, {chosen['delivery_denied_ci_high']:g}].</p>"
         '<p>Fail closed protects freshness while sacrificing availability. These finite lab results do not establish a future bound or legally reasonable time.</p></article></div>'
         '<p class="source">Source: runs/outage_full; reports/decision.json. Withdrawal during outage uses a documented synthetic stopped-store write.</p>'),
        ('The finding we must keep visible', f"<p class=\"warning\">Original zero-false-denial criterion: NOT MET. Original normal-condition H denials: {historical['original_false_denials']}.</p>"
         '<p>Processor audits show cm_down while delivery consent remained valid. This is a genuine fail-closed availability cost; the historical exception subtype was not retained.</p>'
         f"<p>Separate idle probe: {historical['keepalive']['pairs']} completed pairs; exception types {html.escape(json.dumps(historical['keepalive']['exception_types'], sort_keys=True))}.</p>"
         '<p>A shorter client keep-alive was measured as a separate variant. Results support investigation of the idle boundary; they do not prove the cause of an earlier request.</p>'
         '<p class="callout">Do not pool variants, erase original failures or claim that a finite absence of failures guarantees future reliability. Timing overruns remain reported.</p>'),
        ('Evidence beyond the user interface', f"<p>Historical attack observations: {len(historical['attacks'])}. B1 A12: {attacks['b1', 'A12']}; B1 A9: {attacks['b1', 'A9']}.</p>"
         '<div class="columns"><article><h2>Technical evidence</h2><p>Reasons for denials, control attribution, signed receipt history, orphan audit and selected-canary inspection.</p></article>'
         '<article><h2>Governance evidence</h2><p>Risk register, control mapping, named lab roles and an executed incident drill with detection, containment and recovery.</p></article></div>'
         '<p>A baseline attack succeeding is an expected weakness demonstrated honestly. A different control blocking an attack is flagged, not credited to the targeted control.</p>'
         '<p>Legal mapping is educational; this is not a registered Consent Manager or a legal certification.</p>'),
        ('Validation, limits and contribution', f"<p class=\"lead\">Full pytest: {tests['tests']} passed; {tests['failures']} failures; {tests['errors']} errors; {tests['skipped']} skipped. Browser checks: {checks} passed.</p>"
         '<p>Real consent/processor integration, signed-request attacks, independent withdrawal, outage recovery, desktop/mobile rendering and evidence preservation are tested.</p>'
         '<p>Limits: simulated login, loopback network, shared local operator, synthetic records and finite observation windows. No production identity, delegation, key rotation or deletion verification.</p>'
         '<p class="callout">The contribution is a working enforcement system and reproducible evaluation of its security and availability costs. Honest negative findings are part of that evaluation.</p>'),
    ]
    css = '''@page{size:A4 landscape;margin:0}*{box-sizing:border-box}html{scroll-snap-type:y mandatory}body{margin:0;background:#e8efef;color:#183c40;font:clamp(16px,1.65vw,26px)/1.45 "Segoe UI",sans-serif}.slide{min-height:100vh;scroll-snap-align:start;padding:4vh 5vw 3vh;display:flex;flex-direction:column;gap:1.3vh;border-bottom:1px solid #b6cdcb;background:#f8fbfa}.slide:nth-child(even){background:#edf5f3}h1{font-size:clamp(32px,3.7vw,60px);line-height:1.1;margin:.3em 0;color:#113a3e}h2{font-size:1.1em;margin:.3em 0}.eyebrow,.source,footer{font-size:.65em;letter-spacing:.02em}.eyebrow{color:#497878;text-transform:uppercase}p{margin:.5em 0}.lead{font-size:1.4em;line-height:1.3}.badge,.callout{background:#dceee8;padding:.7em;border-left:5px solid #247b67}.warning{background:#ffecd1;border-left:5px solid #b65b13;padding:.8em;color:#733e12}.columns,.flow{display:flex;gap:2vw;align-items:center}.columns>*{width:50%;min-width:0}.flow article{background:white;padding:1em;flex:1}.flow span{font-size:1.8em}table{font-size:.66em;width:100%;border-collapse:collapse;background:white}th,td{text-align:left;padding:.65em;border-bottom:1px solid #c4d7d1}th{background:#185b54;color:white}img{object-fit:contain;max-width:100%;min-height:0}.chart{max-height:52vh}.screenshot{height:53vh;align-self:center;border:1px solid #c1d7d2}footer{margin-top:auto;display:flex;justify-content:space-between;gap:1em;color:#527371}a{color:inherit}@media(max-width:700px){.columns,.flow{flex-direction:column}.columns>*{width:100%}.slide{min-height:100vh;padding:4vw}.chart{max-height:38vh}table{font-size:.6em}}@media print{html{scroll-snap-type:none}body{font-size:13pt}.slide{height:210mm;min-height:0;page-break-after:always;padding:12mm 15mm;gap:2mm;border:0;overflow:hidden}h1{font-size:30pt}.lead{font-size:20pt}.chart{max-height:110mm}.screenshot{height:108mm}footer{font-size:8pt}.slide:last-child{page-break-after:auto}.nav{display:none}}'''
    pages = []
    for index, (title, body) in enumerate(slides, start=1):
        target = index + 1 if index < len(slides) else 1
        pages.append(f'<section class="slide" id="slide-{index}"><div class="eyebrow">ConsentGuard · evaluation presentation</div>'
                     f'<h1>{html.escape(title)}</h1>{body}<footer><span>Verified local evidence · synthetic data · original NOT MET retained</span>'
                     f'<span>{index} / {len(slides)} <a class="nav" href="#slide-{target}">Next →</a></span></footer></section>')
    deck = '<!doctype html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>ConsentGuard evaluation presentation</title><style>' + css + '</style></head><body>' + ''.join(pages) + '</body></html>'
    (ROOT / 'docs/PRESENTATION.html').write_text(deck, encoding='utf-8')
    guide = f'''# Present and submit ConsentGuard

## Current readiness

The specified prototype, browser application, experiments, reports and governance evidence are implemented.
This is no longer a terminal-only demonstration. The original zero-false-denial requirement remains **NOT MET**;
do not describe every acceptance requirement as passed. Departmental formatting, supervisor approval and marks
cannot be verified without the department's rubric. No human rehearsal duration is claimed.

Current whole-suite evidence: {tests}. Actual browser checks passed: {checks}.
Sources: `{validation['xml']}` and `{browser_path.relative_to(ROOT).as_posix()}`.
{counts}. Completed separate outage trials: {historical['outage']['trials']}.
Separate keep-alive probe pairs: {historical['keepalive']['pairs']}. Original H false denials: {historical['original_false_denials']}.
These are historical observations, not counters from a new live session. The Research evidence view labels its
earlier backend test record as historical; this guide cites the latest complete suite.

## Prepare before the evaluation

- Use this working laptop with its existing `.venv` and preserved `runs/`. A Git clone alone omits ignored raw
  evidence and will explicitly report missing historical data. Keep a backup of the workspace on your own secure storage.
- Read REPORT.md, docs/ASSUMPTIONS.md, reports/acceptance.md and docs/legal_sources.md. Legal-source review in the
  project is archived evidence; recheck current official instruments before making legal claims.
- Close earlier ConsentGuard demo terminals cleanly. Do not run campaigns or the full suite during the presentation.
- Rehearse the browser sequence below yourself with a stopwatch. The specification's short-demo target is a plan,
  not evidence that your spoken presentation has already been timed.
- Open docs/PRESENTATION.html in Edge. It is an offline slide deck. Use its Next links or Page Down; browser
  fullscreen helps. Browser Print, landscape, can produce a PDF. Charts and screenshots use local reports/ files.
- Keep REPORT.md, reports/acceptance.md and reports/dashboard_validation.md available as evidence tabs.
  Screenshots are a fallback and must be described as recorded, never presented as live.

## Start the application

Open PowerShell in the project folder and run:

```powershell
Set-Location E:\\consentguard
.\\.venv\\Scripts\\python.exe -m dashboard --open-browser
```

Keep that terminal running. If the browser does not open, visit http://127.0.0.1:8787.
You do not need another terminal, a run ID or manual `give`/`withdraw` commands for this browser demonstration.
The virtual environment is selected by the executable path; activation is optional.

Say: “ConsentGuard turns a customer's purpose-specific permission into an access decision at the processor.
The question is whether analytics can stop after withdrawal while delivery continues.”

## Demonstrate consent and independent withdrawal

| Action in the browser | What to show and explain |
|---|---|
| Open **Live consent lab**, keep customer **P001** | This is a seeded synthetic customer; login is simulated. |
| Expand **Lab configuration** | Use **H · hardened design**, **Fetch status on every request**, **Push notifications**, **Fail closed**. These are functional-demo settings, not the selected cached outage policy. |
| Click **Begin walkthrough** | It starts the owned local services if necessary and opens notices. Show the separate purposes and initially unchecked boxes. |
| Read the notices, check each purpose, click **Give selected consent** | Delivery permits address, analytics permits order history, and agent access permits order status. Each creates a separate consent event. |
| Open **View receipt** on a purpose card, then close it | Point out the notice hash, event hash and verified signature. This is evidence tied to the reviewed notice, not simply a database toggle. |
| Click **Request permitted data** | Check each purpose card's actual last access. They should allow the intended fields. The large response panel shows the last request, so read all cards. |
| Click **Run boundary checks** | Show the journal/audit reasons: wrong recipient `aud`, wrong customer `subject`, modified request `pop`. A failed request is a working control only when the actual reason supports that claim. |
| Click **Withdraw analytics** | Explain that withdrawal changes the analytics consent, rather than removing every permission for this person. |
| Click **Observe access again** | Analytics should show `revoked`; delivery and order status should remain allowed. The walkthrough completes only when the actual results meet this condition. |
| Inspect **Decision trail**, then **Export session** | Show processor decisions and reasons read from the actual audit databases. The export retains decisions and verified receipts without bearer tokens or holder private keys. |

Explain: the browser sends real signed requests to local service processes. The consent service holds metadata;
processors hold the encrypted synthetic payloads and enforce access before decrypting. Request duration is not
settled enforcement time. A single denial does not prove permanent cessation.

## Demonstrate attacks and failure handling

Keep the existing H session. In **Attack lab**, click **Run attack** on **Replay the same request** and on
**Ask for an extra field**. Replay first makes a legitimate request, then sends the same signed request again; H
should report `replay`. Field escalation requests stored `order_status` using delivery scope; H should report
`fields`. Inspect each actual result and targeted-control attribution.

In the same view, use **Stop consent service**. Return to **Live consent lab** and click **Request data** on
**Delivery**. With fetch-on-every-request H, expect `cm_down`: its valid consent is still recorded, but the
processor cannot obtain fresh revocation status. Return to **Attack lab**, click **Restore consent service**,
then request delivery again. It should be allowed. This demonstrates the availability cost of fail closed.
The action only stops the service owned by this lab.

If time permits, compare a fresh **B1 · cached consent flag** session. Finish the old session, choose B1 and
start the live lab. Give delivery consent explicitly, then run the same field-escalation attack. Data released
outside scope is an attack **SUCCEEDED**, not a security pass. Baselines retain their own cache policies.
Restore H for another selective-withdrawal walkthrough; every new session has its own preserved run directory.

## Explain the measured research

Open **Research evidence**; the saved evidence loads automatically. **Verify saved evidence** refreshes it.
This reads saved results and verifies raw hashes; it does not rerun the campaigns.

- Explain H versus the cached-flag and signed-token baselines. Show normal, dropped-notification and processor-offline conditions.
- Show the last-success chart, uncertainty intervals and censored observations. First denial alone can hide later access.
- Show the privacy–availability table and declared decision rule. The measured choice is fail `{chosen['fail']}`
  with TTL `{chosen['ttl']:g}` seconds; it is a lab policy decision, not a legal standard.
- State the original normal-condition H finding plainly: {historical['original_false_denials']} `cm_down` false denials,
  criterion **NOT MET**. The historical exception subtype is unknown. Subsequent diagnostic campaigns and the
  keep-alive probe are separate evidence and do not repair the original result by substitution.
- Open the risk register and incident drill. Explain the service owner, security lead, incident lead and DPO lab
  responsibilities. Notification in the drill is a local internal record; no external report was sent.
- Finish in **How it works**. Explain the trust boundaries and future work: production identity, key rotation,
  delegation, deletion verification and processors that bypass enforcement.

## Finish and verify

Click **Finish session**. Press **Ctrl+C** in the launch terminal. This stops the dashboard and its remaining
owned services; unique run files remain available. Do not delete evidence to reset a demonstration.

Before evaluation day, optional automated checks are:

```powershell
.\\.venv\\Scripts\\python.exe -m pytest -q -m "not slow" -p no:cacheprovider
.\\.venv\\Scripts\\python.exe -m experiments.dashboard_browser
.\\.venv\\Scripts\\python.exe -m experiments.validate_dashboard
```

Stop a manually running dashboard before automated browser QA uses its port. The last command runs the whole
suite in fresh, byte-verified source/run storage. It takes substantially longer than a live demonstration.
Historical root smoke directories are immutable; use this launcher for full validation after source changes.

## Submission checklist

- [ ] Confirm your department's required dissertation template, references, declaration, supervisor sign-off,
  presentation format, source-code delivery and any video requirements. The project cannot infer these.
- [ ] Supply the Python source, dashboard assets, requirements.lock.txt, README.md, SPEC.md and build rules.
- [ ] Supply REPORT.md, reports/, docs/, PROGRESS.md and this slide deck/guide. Export a PDF if your department requires it.
- [ ] Provide a controlled evidence handover if the examiner needs to verify historical raw runs. Raw `runs/`
  files are ignored by Git; a source-only archive will not reproduce the historical evidence view.
- [ ] Keep raw evidence backed up. `runs/` also contains lab signing keys, tokens and local browser profiles;
  do not upload that entire directory publicly. Use a private institutional handover or a reviewed, sanitised
  evidence export, and identify any omitted files. Session export is not a replacement for campaign raw data.
- [ ] Keep the original **NOT MET** finding and all separate variants visible. Do not describe the project as
  production-ready, a registered Consent Manager, proven deletion, or guaranteed legally compliant.
- [ ] Rehearse the actual browser sequence and explain the code and findings in your own words. Passing tests
  and a polished interface cannot guarantee a grade or replace your defence of the work.

The older root ConsentGuard_Demo_Guide.md is user-provided historical material. Prefer this browser sequence
and docs/EVALUATION.md; do not mix its manual-stack run IDs into the dashboard workflow.
'''
    (ROOT / 'docs/PRESENTATION_GUIDE.md').write_text(guide, encoding='utf-8')
    for name in (validation_path.relative_to(ROOT).as_posix(), validation['xml'], browser_path.relative_to(ROOT).as_posix(),
                 'reports/decision.json', 'docs/build_presentation.py', 'tests/test_presentation.py'):
        ledger[name] = file_hash(ROOT / name)
    for name in ('reports/dashboard_live-desktop.png', 'reports/outage_tradeoff.png'):
        ledger[name] = file_hash(ROOT / name)
    verify_sources(ROOT, ledger)
    result = dict(kind='presentation_readiness_audit', tests=tests, browser_checks=checks,
                  validation=validation_path.relative_to(ROOT).as_posix(), browser=browser_path.relative_to(ROOT).as_posix(),
                  slide_count=len(slides), original_criterion='NOT MET', original_data_preserved=True,
                  inputs=ledger, outputs={name: file_hash(ROOT / name) for name in ('docs/PRESENTATION.html', 'docs/PRESENTATION_GUIDE.md')},
                  unverified=['departmental_rubric', 'supervisor_approval', 'human_timed_rehearsal'])
    atomic_json(ROOT / 'runs/presentation/results.json', result)
    atomic_json(ROOT / 'reports/presentation_sources.json', ledger)
    section(ROOT / 'PROGRESS.md', 'presentation-readiness',
            '## Presentation and submission-readiness audit\n\n'
            '- [x] Verified tested source, browser proof and protected evidence. Added docs/build_presentation.py, '
            'provenance regressions, an offline slide deck and a detailed browser rehearsal/submission guide.\n\n'
            f'Full suite={tests}; browser checks={checks}; slides={len(slides)}. '
            f"Sources: `{validation['xml']}`, `{result['browser']}` and `runs/presentation/results.json`. "
            'New provenance tests failed before implementation, then passed without weakening an assertion. '
            'Historical measurements and user edits were preserved.\n\n'
            'Assumptions: browser/loopback evaluation, synthetic data and simulated identity. Anything not done: '
            'departmental template/rubric approval, a human timed rehearsal and legal certification. The original '
            'zero-false-denial requirement remains NOT MET; no guaranteed grade or all-criteria-pass claim is made.')
    section(ROOT / 'docs/EVALUATION.md', 'presentation-guide-link',
            '## Detailed rehearsal and submission materials\n\n'
            'Use [the complete click-by-click presentation guide](PRESENTATION_GUIDE.md) and '
            '[the offline slide deck](PRESENTATION.html). The guide explains expected results, '
            'what to say, cleanup, evidence handover and the unverified departmental submission requirements.')
    summary = ('## Presentation-readiness verification\n\n'
               'The browser application, report and historical evidence were checked against the project specification. '
               'An offline slide deck and a detailed browser rehearsal/submission guide are provided. '
               f"Latest whole-suite result={tests}; existing real-browser checks verified={checks}. "
               f"Source: `{validation['xml']}`; `runs/presentation/results.json` records the input hashes. "
               'Earlier sections retain their historical phase-specific test counts. The original zero-false-denial '
               'criterion remains **NOT MET**. Departmental formatting, supervisor approval and a human timed '
               'rehearsal are not verified; no grade or all-criteria-pass claim is made.\n')
    for name in ('README.md', 'REPORT.md', 'reports/acceptance.md'):
        section(ROOT / name, 'presentation-readiness', summary)
    print(json.dumps({k: v for k, v in result.items() if k not in ('inputs', 'outputs')}, indent=2))
    return result


if __name__ == '__main__':
    build()
