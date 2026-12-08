# ConsentGuard

ConsentGuard demonstrates purpose-specific consent enforcement and withdrawal using a synthetic shop.
A customer can withdraw analytics consent while delivery and order-status permissions remain active.
The browser dashboard sends real requests to local services and displays their access decisions.

![ConsentGuard live dashboard](reports/dashboard_live-desktop.png)

## Install

Clone the private repository while signed into an authorised GitHub account:

```powershell
git clone https://github.com/anitbenny/ConsentGuard.git
Set-Location ConsentGuard
```

Use Python 3.12 and Git. From PowerShell in the cloned project folder:

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.lock.txt
.\.venv\Scripts\python.exe -m zipfile -e datasets/historical_evidence.zip .
.\.venv\Scripts\python.exe -m dashboard --open-browser
```

Open http://127.0.0.1:8787 if the browser does not open. Keep the terminal running.
Activation of the virtual environment is optional when using the executable path shown above.
On macOS/Linux, create the environment with `python3.12 -m venv .venv` and use
`.venv/bin/python` in place of the Windows executable. The release is verified on Windows;
other platforms are not claimed as tested.

Dependencies are pinned in `requirements.lock.txt`; `requirements.txt` records the broader dependency ranges.
The live dashboard needs neither Node nor a database server. Node and Microsoft Edge are used only by
the optional browser automation helpers.

## Demonstrate the project

- Click **Start live lab** or **Begin walkthrough**.
- Review each notice and explicitly grant delivery, analytics and order-status consent.
- Request each permitted field and inspect its signed receipt and processor decision.
- Open **Attack lab** to try replay, a stolen token or a request outside the token's field scope.
- Withdraw analytics, then request again. Analytics is denied once withdrawal is learned;
  separately authorised delivery and order status continue.
- With H fetching fresh status for each request, stop the consent service in the dashboard.
  A legitimate delivery request fails closed. Restore the service and demonstrate recovery.
- Inspect the **Decision trail** and export the session evidence.
- Click **Finish session**, then press **Ctrl+C** in the terminal to stop the dashboard and its owned services.

The lab supports B1 (cached consent flags), B2 (signed tokens with periodic status refresh)
and H (holder proof, request binding, replay protection and revocation freshness checks).
The interactive default and the recorded campaign configurations are separate.

For a terminal-only demonstration:

```powershell
.\.venv\Scripts\python.exe demo.py
```

## Test

Fast checks:

```powershell
.\.venv\Scripts\python.exe -m pytest -q -m "not slow" -p no:cacheprovider
```

The complete suite starts real local services and includes full observation windows:

```powershell
.\.venv\Scripts\python.exe -m pytest -q -p no:cacheprovider
```

Run the full suite from a separate fresh checkout/copy. Integration tests create synthetic stores and
experiment outputs, including generated attack tables; they must not overwrite a preserved research workspace.
Stop live labs and other test runs first to avoid service-port conflicts. Keep validation outputs separate
from original campaign evidence. Tests are not substitutes for campaign repetitions.

## Folders

| Path | Purpose |
|---|---|
| `consent_service/` | Notices, consent events, signed receipts/tokens and signed revocation status |
| `pep/` | Baseline and hardened authorisation checks, status cache and replay protection |
| `proc/` | Delivery and analytics services that check permission before decrypting data |
| `fiduciary/` | Synthetic encrypted-data seeder |
| `agent/` | Order-status client with a restricted token |
| `common/` | Cryptography, signed requests, storage and owned-process cleanup |
| `dashboard/` | Local web application and static browser assets |
| `experiments/` | Stack launcher, measurement harnesses, campaign runners and diagnostics |
| `tests/` | Unit, security and integration tests |
| `datasets/` | Compressed, allowlisted historical measurements; excludes keys and databases |
| `docs/` | Design assumptions, policies, risk and incident records; evidence-building helpers |
| `reports/` | Published historical summaries, charts and acceptance findings |
| `config.py` | Environment-driven loopback stack configuration |
| `consentguard_cli.py` | Command-line give/withdraw consent flow |
| `demo.py` | Automated demonstration using real services |

## Release verification

The clean source export passed the full application suite: **111 tests**,
with 0 failures, 0 errors and 0 skips.
The historical evidence bundle was also restored and loaded successfully in a separate fresh copy.
Dependency checks found no broken requirements or differences from the lock file.
See [the release verification record](reports/release_validation.json) for source and evidence hashes.

## Historical evidence and known findings

Published summaries record 720 original propagation trials across
24 configurations with 30 repetitions each,
and 180 separate outage trials. These counts were computed from the preserved manifests
and raw experiment rows when preparing this release.

The original zero-false-denial requirement remains **NOT MET**: H denied
2 legitimate normal-condition delivery requests among
70,340 delivery requests. Separate hardening, shorter keep-alive and idle-probe
results do not replace or pool with the original observations. The keep-alive race is a supported hypothesis,
not a proven cause of the historical denials.

[Engineering report](REPORT.md) · [Acceptance findings](reports/acceptance.md) ·
[Attack matrix](reports/attack_matrix.md) · [Design assumptions](docs/ASSUMPTIONS.md) ·
[Requirements](SPEC.md)

`runs/` is deliberately absent from Git. Local run stores can contain private signing keys, tokens,
SQLite databases and browser profiles. The application generates fresh runtime files locally.
`datasets/historical_evidence.zip` contains only the allowlisted synthetic measurement inputs needed by
**Research evidence**, with an accompanying file-hash manifest. The setup command restores these into
`runs/` in a fresh clone. The dashboard verifies the campaign and probe hashes before showing results.
If the bundle has not been restored, the historical view reports unavailable evidence without substitute results;
the live consent, attack and outage/recovery demonstrations still work.

Restore the bundle only in a fresh clone; do not extract it over an existing research workspace.
For testing, use another fresh checkout **without restoring the historical bundle**, so integration-test
outputs cannot overwrite original measurements. Broader research-report links can refer to private archival
files beyond this minimal bundle. Historical document builders require that broader archive and must not
be run merely to start the application. See [the bundle notes](datasets/README.md).

## Scope and limitations

This is a local consent enforcement and revocation prototype aligned to DPDP obligations.
The consent service is payload-blind: it stores consent metadata rather than customer payloads.
Processors must use the enforcement gate; a compromised processor can bypass it or retain plaintext copies.
Status is adapted from W3C Bitstring Status List v1.0, rather than a conforming Verifiable Credential envelope.

Authentication and customer data are simulated. Services use loopback networking and share a local operator.
No production identity system, key rotation, delegation, deletion verification or legal certification is claimed.
Settled enforcement means the last successful request in an observed window, not the first denial.
The measurements provide evidence of technically achievable propagation; they do not define legally reasonable time.

Local run stores, virtual environments, caches, logs, browser profiles, report-editing assets,
document backups and development handovers are excluded from the source distribution.
