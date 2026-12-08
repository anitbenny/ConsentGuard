# Decisions and discrepancies

- The handover's stated total does not match its enumerated combinations. The
  user explicitly selected the enumerated matrix with the prescribed repetitions.
  Campaign counts and durations are computed in its manifest; no extra cases are invented.
- The supplied port formula is retained. Consent ports end in 0, delivery in 1,
  analytics in 2; stack IDs therefore do not collide within the valid port range.
- The fiduciary is a local seeding library/CLI, not a fourth HTTP service.
- `cnf` identifies the client presenting the token, not the processor server.
- Gzip encoding must use `mtime=0`. Otherwise publishing identical bits later
  changes the compressed bytes and incorrectly looks like a same-version fork.
- Consent creation and withdrawal are SQLite transactions. Status bits, version,
  token allocation, and withdrawal evidence must not diverge after a crash.
- Registration, notifications, and acknowledgements use per-processor random
  secrets; admin operations require a separate random secret. Registration URLs
  are fixed to configured loopback processor addresses. No empty admin bypass.
- Status acknowledgement records a loaded version; a legal-basis annotation does
  not itself authorize data access or revive a revoked token.
- Service state initializes in lifespan, not at module import. Settings are read
  at call time. All runtime data remains below the workspace.
- New stack runs get unique directories; restarting a service reuses its directory.
  No recursive deletion of existing evidence is needed to start an experiment.
- Simulated authentication accepts only seeded synthetic principal identifiers.
  Retention is a configurable lab policy, not a statutory period.
- Campaign manifests, completed checkpoints and raw observations are the sources
  for experimental claims. No numerical research conclusions are inferred from
  unit tests or a short demonstration.
- The runner treats a trial without a policy denial, or with a successful or
  unavailable final observation, as censored. It never reports a service outage
  as successful revocation. Different observation windows have separate resume
  identities and summary groups.
- Revised attacks use existing stored fields outside the presented token's scope.
  A missing-field response is now a harness failure. B1 status rollback is
  NOT_APPLICABLE because B1 never consumes a status list. Denial attribution
  distinguishes the targeted control from other checks that stopped a request.
- Campaign queues balance observation time across isolated workers. Product-order
  round-robin assignment would put all longer offline conditions in one queue.
  This scheduling adjustment changes neither configurations nor observations.
- Test hooks require both TEST_HOOKS and an admin secret. Their route paths return
  404 when disabled. They must never be enabled in a non-lab deployment.
- Transient consent-status fetch failures can occur during concurrent local runs.
  The raw observations retain the resulting cm_down denials; they are not silently
  removed or called proof that a revocation was learned. Generated diagnostics
  distinguish denial reasons and separately retain agent availability effects.
- Legal references and corrections were checked against archived official texts.
  Commencement dates are calendar calculations from the printed Gazette date;
  the operative publication-based wording controls. See legal_sources.md.
- The propagation campaign can be interrupted by an unsuccessful withdrawal API
  response. Such an attempt is not a completed trial. Failure logs, service audit
  stores and checkpoint snapshots are retained under runs/; resumes keep completed
  rows and rerun only missing repetitions in fresh stacks with the same source
  manifest. The interruption ledger supplies the actual counts and failure traces.
- A service startup failure also interrupts the campaign before a trial can be
  completed. Archived worker-log segments distinguish startup failures from
  withdrawal-response timeouts. Resuming does not erase either kind of failure.
  Propagation summaries describe completed trials; excluding interrupted attempts
  from those distributions can bias their latency and availability estimates.
  The interruption ledger must therefore accompany the completed-trial results.
- Withdrawal issued during outage is simulated by writing the revocation directly
  into the stopped consent store. The helper verifies a stored token/event mapping
  and atomically writes bits, version, withdrawal and state transitions. This is
  a fault-injection mechanism, not a usable withdrawal channel for a real outage.
- Outage exposure uses client send time after the offline transaction commits.
  Its timestamp and actual fault timings are preserved. Status-fetch counts remove
  warm-up traffic and add counters from before stop and after restart; the brief
  gap between the last counter read and process termination can omit fetches.
  Rates use the prescribed observation duration; actual elapsed overruns are logged.
- The outage campaign also preserves service-restart failures and an intentional
  user-requested pause. Resuming keeps completed CSV rows, but interrupted attempts
  are excluded from completed-trial summaries. Inspect its interruption archives
  and pause record alongside the resulting distributions.
- The normal-condition H delivery false denials were traced to matching processor
  audit entries with reason cm_down and unwithdrawn delivery consent. Their exact
  configurations, CSV repetition indices, raw observation indices and audit rowids
  are generated in reports/h_false_denials.md. The response/audit agreement rules
  out a false-denial counting error for these cases. They are retained as a real
  fail-closed availability cost, and the original acceptance target remains unmet.
  The historical HTTP/OS exception subtype was not recorded, so neither a timeout
  nor host load is an established root cause. Existing response reason capture was
  sufficient; enforcement and measurement sources were unchanged and no campaign
  repetitions were replaced. Separate diagnostic failure injections verify policy
  behavior and are not campaign results.

## Diagnostic hardening phase

The user authorized a separate diagnostic rerun of only the originally affected H configurations. The saved manifest declares configurations=2, repetitions each=30, window seconds=60, default retry count=0. The original campaign CSVs, raw observations and historical investigation are not replaced. Frozen historical source bytes are verified against their Git revision; current source differences are explicit. Targeted regression checks overlapped the diagnostic campaign; final full pytest ran afterwards. The diagnostic workers do not reproduce identical historical host load, so results are not paired.

Separate trials=60; delivery false denials=2; cm_down categories={'connection_interrupted': 3, 'transport_or_os_error': 2, 'connection_reset': 1}; exception types={'RemoteProtocolError': 3, 'ReadError': 3}. Original false denials=2 remain in the original acceptance result, which is NOT MET. Remote disconnect, reset, timeout and busy-service explanations are distinguished by evidence; HTTP service unavailable alone does not prove busy, and a remote protocol disconnect alone does not prove a TCP reset. Historical exception subtypes remain unavailable. A one-retry variant is conditional on a fetch timeout in the normal-condition diagnostic run; controlled stopped-service tests are not normal-condition campaign observations.

Audit detail stores exception type and a safe message with cause types and numeric status/OS codes. Messages use an allowlist rather than logging arbitrary exception text, preventing credentials, URLs, tokens, response bodies and file paths from leaking. Public error codes remain unchanged. Legacy audit databases gain a default-empty detail column without rewriting historical rows. AGENTS.md now copies the handover section rules verbatim; this does not reconstruct missing early workflow history.

Initial main-workspace full-suite result={'tests': 86, 'failures': 1, 'errors': 0, 'skipped': 0}. Its immutable-manifest guard correctly refused the historical fixed outage-smoke directory under changed source bytes. The failed validation record is archived. The unchanged full suite was rerun in a byte-verified fresh source snapshot (runs/hardening_validation/1795328475664763100) with isolated run storage. Original smoke/campaign rows, test assertions and the guard were preserved. Extra full-duration outage smoke trials remain integration-test evidence and are excluded from all original campaign counts.

## Separate keep-alive expiry variant

The user requested a separate experiment testing an idle-connection lifetime race. The named variant uses status-client keepalive_expiry=2.0 seconds below the unchanged server timeout=5 seconds. Default-client expiry=5.0 seconds remains unchanged outside that processor entrypoint. Actual pool settings are recorded inside both variant processor processes. Other connection limits, status timeout, enforcement, cache TTL and retry policy remain unchanged. A live connection regression confirms that an expired idle connection is replaced.

Separate configurations=2; repetitions each=30; window seconds=60; completed trials=60; delivery false denials by mode={'push': 0, 'poll': 0}; cm_down exception types by mode={'push': {}, 'poll': {}}. CSV files use the rerun_keepalive prefix. No original campaign, diagnostic, validation, or smoke input was overwritten. Original hashes and pre-task document snapshots are saved under runs/keepalive_variant. The original NOT MET acceptance result remains visible, with no pooling or replacement of measurements.

The comparison is historical and unpaired; host load, scheduling and independent run timing are confounders. A targeted regression overlapped the opening trials; the full suite ran afterwards. A finite run cannot prove causality or zero future failures. No packet trace establishes the exact peer/host close mechanism. Historical exception subtypes not captured at the time remain unknown.

The new processor regression initially assumed asynchronous push was instantaneous at a nonzero TTL. That assertion was incorrect for the measured design; its enforcement check now fetches on each request, while the full variant campaign measures the requested TTL and propagation behavior. Existing tests and acceptance criteria were not weakened; failed and green targeted evidence is retained. Full-suite result={'tests': 92, 'failures': 0, 'errors': 0, 'skipped': 0}; snapshot=runs/keepalive_variant/validation/1795331792106909200. Validation writes only new keepalive evidence, preserving the historical test/experiment records. The outage integration test's recorded elapsed seconds=4634.143; nominal windows are configuration values, not a claim about total validation elapsed time. The reason for that overrun was not established; its observations are not used as variant performance evidence.

## Separate real-service idle probe

The user requested a deterministic reproduction of a hypothesized idle-close race. The implemented protocol has a repeatable schedule, not a guarantee of reproducing a natural OS/socket interleaving. No server fault is injected and the ordinary processor defaults remain unchanged. Requested idle intervals seconds=[1, 4.5, 5.0, 5.5, 8]; client expiry settings seconds=[5.0, 2.0]; repetitions per combination=200; completed pairs=2000; observed exception types across both fetches={'RemoteProtocolError': 2, 'ReadError': 5}. Source: runs/keepalive_repro/results.json and its hashed pair inputs.

Each pair uses a new StatusClient, retaining the pool between exactly two real signed status fetches. The fetch method bypasses TTL cache and ACK traffic; first-fetch failures are recorded as ineligible for reuse analysis. There are 10 simultaneous configuration workers, each serial within its own repetitions, sharing one consent service. This reduces total elapsed time without shortening any requested idle. The measured monotonic idle time and TCP connect/response stream observations are retained. Targeted regressions overlapped opening probe pairs; full-suite validation ran only afterwards. Longest observed idle={'expiry_s': 5.0, 'idle_s': 8, 'rep': 162, 'actual_idle_s': 829.7252606999973}; its overrun mechanism is not established. Actual timing maxima are displayed; no overrun row is silently discarded or replaced. Concurrency, isolated pair pools and omitted processor/notification traffic limit comparison to campaign behavior. No packet-level cause is inferred from an exception type or from a finite absence of errors.

All campaign, diagnostic and earlier expiry-variant inputs are byte-preserved and are not pooled with this probe. The original NOT MET acceptance criterion stays visible. New targeted tests first failed because the probe module did not exist, then passed without changing their assertions. Full-suite result={'tests': 100, 'failures': 0, 'errors': 0, 'skipped': 0}; elapsed seconds=510.061. Its fresh source snapshot and independent smoke storage preserve historical validation data. All owned probe services were stopped.

## Browser evaluation interface

The user expanded the project from a terminal-oriented prototype to a browser-based evaluation application. The optional dashboard in SPEC is implemented using the existing local FastAPI stack and buildless assets. The Sites skill was used for local interface design and verification; no hosted deployment was requested. The dashboard owns a separate stack, uses real consent/processor APIs, retains holder tokens server-side, and never edits an original campaign row or historical validation record. Default interactive H fetches status on each request; cached/push/poll and baseline options are separate live configurations. Interactive results are not treated as new campaign repetitions.

Complete suite={'tests': 108, 'failures': 0, 'errors': 0, 'skipped': 0}; real-browser checks passed=20. Sources: `runs/dashboard_validation/1795516406678451600/tests.xml` and `runs/dashboard_browser/1795516271096804900/result.json`. The new tests first failed because the dashboard did not exist. A later genuine adapter error in the no-token path, a Windows JavaScript MIME error and a UI refresh race were fixed. Browser QA also refuses occupied ports before opening or stopping a session, with a failing MIME regression retained. No existing test was weakened. The browser checks include desktop/mobile layouts and actual consent, attack, outage/recovery and preserved-evidence flows.

Limitations: shared local operator, simulated login, synthetic payloads, no verified erasure or production identity. A denied request is not proof of permanent settlement. A block by a different control is flagged. The original zero-false-denial criterion remains NOT MET. The pre-existing SPEC edit and user demo guide are preserved, as are the original report measurements. The new evaluation guide is docs/EVALUATION.md.
