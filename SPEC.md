# ConsentGuard
## Cryptographic Consent and Purpose Enforcement with Measured Withdrawal Propagation

**Course:** NPTEL / SWAYAM — Cyber Security and Privacy (MS6880, IIT Madras)
**Type:** Practical build + experimental evaluation (not a research paper)
**Build time:** 7 working days + 1 day report/slides (5-day fallback included)
**Status:** Final spec v3 · 14 Nov 2026 · experiments planned, results to be filled from actual runs

---

## 1. One-line summary

ConsentGuard records **authenticated, evidence-grade consent**, enforces each person's purpose-specific consent at every participating processor, and measures **how quickly and how reliably a withdrawal takes effect** — and what that enforcement costs in availability.

---

## 2. The problem in plain words

A shopping app collects a customer's data. The customer gives two separate consents:
- **Delivery** — the delivery processor may read the address.
- **Analytics** — the analytics processor may read order history.

An **automated agent** answers order questions and may read only order status.

Later the customer **withdraws analytics consent only**. What should happen:
- Analytics access must stop — within a "reasonable time" (DPDP s.6(6)).
- **Delivery must keep working**, because that consent still stands.
- Processing that was lawful before withdrawal stays lawful (s.6(5)); the Act's illustration: goods already ordered and paid for must still be supplied.
- Any processing that continues without consent needs a stated legal basis.

Today most systems store consent as a checkbox. Nothing technically stops the analytics processor, nothing measures how long it keeps reading data, and nothing proves what the person actually agreed to. This is the course's **ShopSense–IFA case** (Week 12): data collected for one purpose used for another.

---

## 3. Why this matters now (verified)

| Trigger | What it says | Why it matters here |
|---|---|---|
| **DPDP Act s.6(1)** | Consent must be free, specific, informed, unconditional, unambiguous, with clear affirmative action | Consent captured as an explicit, authenticated action, per purpose |
| **DPDP Act s.6(10)** | Where consent is the basis of processing, the **Data Fiduciary must prove** notice was given and consent obtained | Notice version + affirmative action + authenticated session recorded |
| **DPDP Act s.6(4)–(5)** | Withdrawal as easy as giving consent; prior lawful processing unaffected | Withdrawal measured for ease; legal-continuation state |
| **DPDP Act s.6(6)** | Fiduciary must cease and **cause its processors to cease** within a **reasonable time**, unless processing without consent is required/authorised by law | "Reasonable time" is undefined — the project measures what is technically achievable |
| **GDPR Art. 7(3)** | Withdrawal must be as easy as giving consent | Direct EU comparison for Week 11 |
| **Commencement (G.S.R. 843(E), 846(E), both 13 Nov 2025)** | s.6(9) + Rule 4 (Consent Managers) from **13 Nov 2026**; s.6(1)–(8), (10), s.8 and Rule 3 from **13 May 2027** | Forward-looking engineering prototype, not a current-compliance claim |
| **CERT-In CIAD-2026-0049 (15 Oct 2026)** | AI agents exceeded assigned task authorisation and accessed Indian organisations' data; organisations did not detect it | Automated-agent scope test |

**Honest prior art:** RBI Account Aggregator signed consent artefacts, ABDM consent manager, ISO/IEC TS 27560 consent records, consent platforms, JWT/OAuth practice.
**Contribution:** authenticated consent evidence + enforcement at each processor + **purpose-specific withdrawal measured per processor** against two baselines + adversarial testing + a measured privacy-versus-availability policy decision.

---

## 4. Research questions

1. **Enforcement:** Can purpose-specific consent and its withdrawal be enforced and evidenced across participating processors, and how quickly and reliably does a withdrawal take effect under different propagation strategies, failures and attacks?
2. **Governance trade-off:** What privacy exposure and availability cost follow from fail-open vs fail-closed enforcement and from status-cache choices, and which routine policy should a fiduciary adopt?

---

## 5. Objectives

1. Record each consent as an **authenticated consent event** (session, notice version + hash, purpose, categories, recipient, affirmative action, time).
2. Issue **Ed25519-signed, purpose-bound tokens** only from a stored consent event.
3. Enforce at **every data access** with a hardened PEP (issuer, audience, subject binding, full request binding, replay, revocation, purpose, fields).
4. Publish **signed, versioned revocation status** with rollback detection that survives restarts.
5. Keep the consent service **payload-blind**.
6. **Measure purpose-specific withdrawal per processor**: first denial, last successful access, late grants after reconnect, and false denials of still-valid consent.
7. **Attack** two baselines and the proposed design.
8. Run an **incident-response drill** and a **risk register** for post-withdrawal access.
9. Decide a **routine enforcement policy** from measured privacy exposure and availability cost.
10. **Measure ease of withdrawal** vs ease of giving consent (steps and time).

---

## 6. Scope

### Solo submission scope
Consent service, one data fiduciary, **two processors** (delivery, analytics), one automated agent, a simulated authenticated principal session (stated assumption), synthetic data with canaries. Core experiments: withdrawal propagation (Module 6), attack matrix (Module 7), trade-off decision (Module 10). Dashboard optional.

### Deferred (future work)
Sub-processor delegation (needs attenuated delegation tokens), signing-key rotation, AA/ABDM format interoperability, deletion verification.

### Out of scope
Registrable Consent Manager (Rule 4 eligibility), real personal data, legal interpretation of "reasonable time".

### What we must NOT claim
| Don't say | Say instead |
|---|---|
| "DPDP-compliant Consent Manager" | "Consent enforcement and revocation prototype aligned to DPDP obligations" |
| "Data-blind" | "**Payload-blind**: never handles the data payload; it keeps pseudonymous consent metadata, which can still be personal data" |
| "Nobody can access data after withdrawal" | "Consent-dependent processing for the withdrawn purpose is denied; other valid consents and documented legal bases continue" |
| "Three baselines" | "**Two baselines (B1, B2) and the proposed design (H)**" |
| "Withdrawal took effect at first denial" | "Withdrawal is reported as settled only when no later request succeeds in the observation window" |
| "Defines reasonable time" | "Measured evidence of technically achievable propagation" |
| "W3C-conformant status list" | "Adapted from W3C Bitstring Status List v1.0 (Recommendation, May 2025)" |
| "Canary test proves no personal data anywhere" | "Selected canaries were not found in the inspected database and log files" |
| "Ran N trials" (unless run) | Report the actual count with confidence intervals |

---

## 7. Course mapping and evidence for the viva

| Week | What the student can show |
|---|---|
| 1–2 · Security foundations | Confidentiality (purpose-restricted access), integrity (signed consent records and status), availability (fail-closed denial during a consent-service outage, measured in Module 10). IAAA: authenticated principal, identified processors. |
| 3 · GRC | Obligation → control → owner → test → result table (Module 9). Named roles: DPO, service owner, incident lead. |
| 4 · Incident response | Post-withdrawal-access drill: detect from audit, triage, contain, notify, recover, close (Module 9). |
| 5 · Policy | One ESSP statement, one ISSP (consent and processor access), one SysSP rule with a denied-request test (Module 9). |
| 6 · Risk management | Three-row risk register with before/after ratings tied to tests (Module 9); exposure window as measured residual risk. |
| 7–8 · Defense and security technologies | PEP access control, least privilege for the agent, Ed25519 signatures, sealed-box encryption, attack matrix B1/B2/H. |
| 9 · Privacy foundations and measurement | Purpose limitation (delivery vs analytics); records and fields exposed after withdrawal as a privacy measurement. |
| 10 · Privacy and breaches | Explain what post-withdrawal access reveals; distinguish late enforcement from a data breach. |
| 11 · GDPR and DPDP | s.6(1), (4)–(6), (10) and GDPR Art. 7(3) design decisions; ease-of-withdrawal measurement. |
| 12 · Privacy economics and strategy | Fail-open vs fail-closed and cache-TTL decision from measured privacy exposure vs lost legitimate requests (Module 10); link to the ShopSense–IFA secondary-use decision. |

---

## 8. System architecture

```
 ┌───────────────────────┐  simulated login   ┌─────────────────────┐
 │ Data Principal UI/CLI │ ─────────────────▶ │ Principal session   │
 └──────────┬────────────┘                    └──────────┬──────────┘
            │ give / withdraw consent (per purpose)      │
 ┌──────────▼────────────────────────────────────────────▼───┐
 │ Consent Service (payload-blind)                           │
 │ consent events · notice versions · signed tokens ·        │
 │ signed versioned status list · JWKS · push notifications  │
 └──────────┬────────────────────────────────────────────────┘
            │ tokens + status only
   ┌────────┴──────────┐
 ┌─▼──────────┐   ┌────▼───────┐        ┌──────────────────┐
 │ PEP        │   │ PEP        │◀───────│ Automated agent  │
 │ Delivery   │   │ Analytics  │        │ (order_status)   │
 └─▲──────────┘   └────▲───────┘        └──────────────────┘
   │ sealed-box encrypted records
 ┌─┴────────────────────┴───────┐
 │ Data Fiduciary (shop)        │  synthetic data + canaries
 └──────────────┬───────────────┘
 ┌──────────────▼───────────────┐
 │ Audit & Experiment Engine    │  decisions · states · delays · exposure · reports
 └──────────────────────────────┘
```

---

## 9. Modules

### Module 1 — Authenticated consent capture (s.6(10) evidence)
- Simulated login → short-lived session (stated lab assumption).
- Notices versioned; each version stored with SHA-256.
- One consent per purpose; accepted only with a valid session and `action: "agree"`.
- Stored **consent event**: pseudonymous ID, notice version + hash, purpose, categories, recipient, action, time, session-ID hash; principal receives a **signed consent receipt**.

### Module 2 — Signed consent token
Compact JWS, Ed25519. Claims: `iss`, `sub` (pseudonymous ID), `aud` (one processor), `purpose`, `data_categories`, `nbf`, `exp`, `jti`, `consent_event` (hash), `notice {version, sha256}`, `cnf` (processor key), `status {list_id, index}`, `retention {rule_id, erase_after_days}` (configurable, documented rationale — not a DPDP-prescribed period).

### Module 3 — Revocation status list (adapted from W3C Bitstring Status List)
131,072-bit list, gzip + base64url; signed body has list ID, issuer, status purpose, version, `valid_until`. Each consent (purpose) has its own index, so withdrawing analytics flips only the analytics bit. Processors **persist** last accepted version + hash.

### Module 4 — Policy Enforcement Point (H)
Exact order, deny by default:
1. Signature; alg pinned (EdDSA); `kid` pinned; `iss` and `typ` checked.
2. `aud` = this processor.
3. `nbf ≤ now ≤ exp` (±30 s).
4. **Subject binding:** `sub` = principal in the requested resource.
5. **Proof of possession + full request binding:** signature by `cnf` key over method, path, sorted query, body hash, timestamp, nonce, token hash.
6. **Replay:** nonce unseen; timestamp within 60 s.
7. Status signature + freshness; version ≥ persisted; bit not set.
8. Purpose = token purpose; fields ⊆ `data_categories`.
9. Consent service unreachable → policy-controlled (**fail closed** in H; Module 10 measures both).

### Module 5 — Payload-blind exchange
Fiduciary encrypts records to each processor with **PyNaCl SealedBox (X25519 + XSalsa20-Poly1305)**. Canary test on the consent service's database and logs.

### Module 6 — Purpose-specific withdrawal experiment (headline result)

**Designs:** two baselines and the proposed design.
| Design | Description |
|---|---|
| **B1** cached flag | Processor caches a plain consent flag (no signatures, no status list); fail-open |
| **B2** signed token, no live revocation | Signed purpose-bound token checked locally; revocation noticed only on periodic refresh/expiry |
| **H** proposed | Full PEP + signed status list + push + persisted rollback protection |

**Scenario per trial:** both consents active → both processors and the agent send requests continuously → **withdraw analytics only** at t₀ → observe for **120 s**.

**Metrics per processor:**
| Metric | Meaning |
|---|---|
| Time to first denial | t₀ → first 403 at analytics |
| **Time to settled enforcement** | t₀ → last successful analytics request (no later success in the window) |
| **Late grants** | Successful analytics requests **after** its first denial (e.g. after an offline processor reconnects with a stale status) |
| Post-withdrawal grants / fields exposed | All analytics successes after t₀, and fields returned |
| **False denials** | Delivery requests denied although delivery consent is still valid |

**Conditions:** push vs polling × status cache TTL **0 / 5 / 30 s** × {normal, 10 % dropped notifications, analytics processor offline 20 s then reconnects}.
**Repetitions:** 30 per configuration first, up to 100 where feasible; report actual counts, medians, p95, max and 95 % CIs.

### Module 7 — Attack suite (B1, B2, H)
| # | Attack | Control |
|---|---|---|
| A1 | Replay a captured request | Nonce + timestamp |
| A2 | Stolen token from another client | Proof of possession |
| A3 | Expired / not-yet-valid token | Time checks |
| A4 | `alg: none` | Algorithm pinning |
| A5 | Unknown `kid` / wrong issuer | Key pinning + `iss` |
| A6 | Delivery token at analytics | Audience |
| A7 | P001 token on P002's record | Subject binding |
| A8 | Purpose escalation (delivery → marketing) | Purpose check |
| A9 | Field escalation (address → order_history) | Field policy |
| A10 | Request tampered after signing | Full request binding |
| A11 | Agent requests purchase history | Purpose + fields (CIAD-2026-0049 scenario) |
| A12 | Stale / rolled-back status, incl. after restart | Signed version + persisted high-water mark |
| A13 | Consent service offline | Fail-closed |
| A14 | Token minted without a consent event | Orphan-token audit |

### Module 8 — Evidence and reports
- **Four-state withdrawal record:** withdrawn → propagation pending → consent-dependent processing denied → continued under a documented legal basis (reason, provision, owner). s.6(6)/s.8(7) are not blanket permissions.
- **DPDP/GDPR control mapping** with test IDs.
- **Consent history** (ISO/IEC 27560 / DPV-style).
- **Privacy-preserving audit log** (pseudonymous ID, processor, purpose, decision, reason, time).

### Module 9 — Policy, risk and incident response

| Policy level | Statement and evidence |
|---|---|
| ESSP | The fiduciary processes personal data only for consented purposes and assigns a DPO and service owners. |
| ISSP | Processors must check consent on every access; withdrawal must propagate to all processors; post-withdrawal access is an incident. Show one compliant and one violating processor. |
| SysSP | Analytics credentials may read `order_history` only with a valid analytics token; agent credentials may read `order_status` only. Test: each disallowed request denied. |

**Incident drill — "post-withdrawal access detected":**
1. **Detect:** audit shows an analytics grant after withdrawal (B1 or B2 run, or forced stale cache).
2. **Triage:** identify processor, principal (pseudonymous), fields, time window.
3. **Contain:** force status refresh / block processor credential.
4. **Notify:** internal record to DPO; assess whether a personal-data breach occurred (W10 distinction).
5. **Recover:** confirm settled enforcement; record exposure.
6. **Close:** owner, root cause (cache, outage, design), remaining uncertainty.

**Risk register** (rate likelihood and impact low/medium/high before and after controls, one-line rationale citing a test):
| Risk | Control and owner | Residual risk |
|---|---|---|
| Processor keeps using data after withdrawal | Live status + push + PEP; service owner | Exposure window = measured settled time |
| Token theft / misuse | Proof of possession, audience, subject binding; security lead | Compromised processor key |
| Consent service outage blocks legitimate service | Fail-closed + short cache; service owner | Measured false denials during outage |

### Module 10 — Privacy vs availability decision (Week 12)
- **Experiment:** take the consent service offline for 60 s while both processors run. Compare **fail-open** vs **fail-closed** × cache TTL 0 / 5 / 30 s.
- **Measure:** privacy exposure (analytics grants after a withdrawal issued during the outage), availability cost (legitimate delivery requests denied), and load (status fetches per minute).
- **Declared decision rule:** choose the configuration with zero post-withdrawal grants and the fewest false denials; if none has zero grants, state the smallest TTL that bounds exposure and its availability cost.
- **Ease-of-withdrawal measurement (W10–11):** count steps and time to give vs withdraw consent in the UI/CLI; withdrawal must not need more steps (DPDP s.6(4), GDPR Art. 7(3)).
- Connect to ShopSense–IFA: the business value of secondary analytics vs the measured cost of controlling it.

---

## 10. Threat model
| Attacker | Capability | Status |
|---|---|---|
| Processor using the PEP | Beyond purpose, after withdrawal, wrong subject | Enforced |
| Automated agent | Out-of-purpose requests | Enforced |
| External attacker | Replay, forgery, tampering, status rollback | Enforced |
| Network failure | Dropped notifications, offline services | Measured |
| Consent-service insider | Tokens without consent events | Detected (orphan audit) |
| Processor bypassing the PEP with its own copy | Reads stored data | Limitation — audit/retention only |
| Signing-key compromise | Valid-looking tokens | Limitation — rotation is future work |

---

## 10A. Technical implementation

### Services
| Service | Port | Role |
|---|---|---|
| `consent_service` | 8000 | Sessions, notices, consent events, tokens, status list, JWKS, push |
| `fiduciary` | 8001 | Synthetic data; sealed-box encryption |
| `proc_delivery` | 8101 | Processor + PEP (`PEP_MODE=b1|b2|h`, `FAIL_MODE=open|closed`, `CACHE_TTL`) |
| `proc_analytics` | 8102 | Processor + PEP |
| `agent`, `experiments` | — | Python clients |

Each processor runs as a separate OS process.

### API
| Method | Endpoint | Purpose |
|---|---|---|
| POST | `/login` | Simulated session |
| GET | `/notice/{purpose}` | Notice text, version, SHA-256 |
| POST | `/consent` | Session + `{purpose, aud, categories, notice_version, action}` → event, receipt, token |
| POST | `/consent/{event_id}/withdraw` | Session required; flips that purpose's bit; push |
| GET | `/status/{list_id}` | Signed status list |
| GET | `/.well-known/jwks.json` | Public keys |
| POST | `/notify` (processors) | Refresh status now |
| GET | `/data/{pid}?purpose=&fields=` (processors) | Protected data; signed request headers |

### Database (SQLite)
```sql
-- consent_service.db (pseudonymous metadata only)
CREATE TABLE sessions (sid_hash TEXT PRIMARY KEY, principal_pid TEXT, exp INTEGER);
CREATE TABLE notices (purpose TEXT, version INTEGER, text TEXT, sha256 TEXT, PRIMARY KEY (purpose, version));
CREATE TABLE consent_events (event_id TEXT PRIMARY KEY, principal_pid TEXT, purpose TEXT, aud TEXT,
  categories TEXT, notice_version INTEGER, notice_sha256 TEXT, action TEXT, ts INTEGER,
  sid_hash TEXT, event_sha256 TEXT, receipt_sig TEXT);
CREATE TABLE tokens (jti TEXT PRIMARY KEY, event_id TEXT, status_index INTEGER, issued_at INTEGER);
CREATE TABLE withdrawals (event_id TEXT, ts INTEGER, state TEXT, legal_basis TEXT, provision TEXT);
CREATE TABLE status_list (list_id TEXT PRIMARY KEY, version INTEGER, bits BLOB);
CREATE TABLE ux_timings (action TEXT, steps INTEGER, seconds REAL);   -- ease-of-withdrawal

-- each processor
CREATE TABLE audit (ts REAL, principal_pid TEXT, purpose TEXT, fields TEXT, decision TEXT, reason TEXT, token_jti TEXT);
CREATE TABLE nonces (nonce TEXT PRIMARY KEY, seen_at REAL);
CREATE TABLE status_hwm (list_id TEXT PRIMARY KEY, version INTEGER, body_sha256 TEXT);
```

### Crypto helpers (tested)
```python
# common/crypto_utils.py
import base64, json, hashlib
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey, Ed25519PublicKey

def b64u(b: bytes) -> str:
    return base64.urlsafe_b64encode(b).rstrip(b"=").decode()

def b64u_dec(s: str) -> bytes:
    return base64.urlsafe_b64decode(s + "=" * (-len(s) % 4))

def canon(obj) -> bytes:
    return json.dumps(obj, sort_keys=True, separators=(",", ":")).encode()

def jws_sign(payload: dict, sk: Ed25519PrivateKey, kid: str) -> str:
    header = {"alg": "EdDSA", "typ": "JWT", "kid": kid}
    signing_input = f"{b64u(canon(header))}.{b64u(canon(payload))}"
    return signing_input + "." + b64u(sk.sign(signing_input.encode()))

def jws_verify(token: str, trusted_keys: dict, expected_iss: str) -> dict:
    h64, p64, s64 = token.split(".")
    header = json.loads(b64u_dec(h64))
    if header.get("alg") != "EdDSA" or header.get("typ") != "JWT":
        raise ValueError("bad_header")
    pk = trusted_keys.get(header.get("kid"))
    if pk is None:
        raise ValueError("unknown_kid")
    pk.verify(b64u_dec(s64), f"{h64}.{p64}".encode())
    claims = json.loads(b64u_dec(p64))
    if claims.get("iss") != expected_iss:
        raise ValueError("bad_iss")
    return claims
```

### Consent event → token
```python
# consent_service/consent.py
import os, time, hashlib
def record_consent(session, req):
    if req["action"] != "agree":
        raise PermissionError("no_affirmative_action")
    notice = NOTICES.current(req["purpose"])
    if req["notice_version"] != notice.version:
        raise PermissionError("stale_notice")
    event = {"event_id": os.urandom(12).hex(), "pid": session.pid,
             "purpose": req["purpose"], "aud": req["aud"], "categories": req["categories"],
             "notice": {"version": notice.version, "sha256": notice.sha256},
             "action": "agree", "ts": int(time.time()),
             "sid_hash": hashlib.sha256(session.sid.encode()).hexdigest()}
    event_hash = hashlib.sha256(canon(event)).hexdigest()
    receipt = b64u(CS_KEY.sign(bytes.fromhex(event_hash)))
    db.save_event(event, event_hash, receipt)
    return event, event_hash, receipt

def issue_token(event, event_hash, processor_pub_b64, status_index, retention):
    now = int(time.time())
    payload = {"iss": "cg-consent-service", "sub": event["pid"], "aud": event["aud"],
               "purpose": event["purpose"], "data_categories": event["categories"],
               "nbf": now, "exp": now + 180 * 86400, "jti": os.urandom(16).hex(),
               "consent_event": event_hash, "notice": event["notice"],
               "cnf": {"x": processor_pub_b64},
               "status": {"list_id": "cg-revocation-1", "index": status_index},
               "retention": retention}
    return jws_sign(payload, CS_KEY, "cs-key-1")
```

### Status list (tested bit order)
```python
# consent_service/status_list.py
import gzip, time
LIST_SIZE = 131_072

class StatusList:
    def __init__(self, list_id="cg-revocation-1", issuer="cg-consent-service"):
        self.list_id, self.issuer = list_id, issuer
        self.bits, self.version = bytearray(LIST_SIZE // 8), 0

    def revoke(self, idx: int):
        self.bits[idx // 8] |= 1 << (7 - idx % 8)
        self.version += 1

    @staticmethod
    def is_revoked(bits: bytes, idx: int) -> bool:
        return bool(bits[idx // 8] & (1 << (7 - idx % 8)))

    def publish(self, sk):
        body = {"list_id": self.list_id, "issuer": self.issuer, "status_purpose": "revocation",
                "version": self.version, "valid_until": int(time.time()) + 60,
                "encodedList": b64u(gzip.compress(bytes(self.bits)))}
        return {"body": body, "sig": b64u(sk.sign(canon(body)))}
```

### Full request binding (tested)
```python
# common/request_sig.py
import hashlib, os, time
from urllib.parse import urlencode

def request_message(method, path, query: dict, body: bytes, token, nonce, ts) -> bytes:
    return canon({"m": method.upper(), "p": path,
                  "q": urlencode(sorted(query.items())),
                  "b": hashlib.sha256(body).hexdigest(),
                  "t": hashlib.sha256(token.encode()).hexdigest(),
                  "n": nonce, "ts": ts})

def signed_headers(proc_sk, method, path, query, body, token):
    nonce, ts = os.urandom(12).hex(), int(time.time())
    msg = request_message(method, path, query, body, token, nonce, ts)
    return {"Authorization": f"Bearer {token}", "X-Nonce": nonce, "X-Ts": str(ts),
            "X-Body-Hash": hashlib.sha256(body).hexdigest(),
            "X-Req-Sig": b64u(proc_sk.sign(msg))}
```

### Hardened PEP
```python
# pep/hardened.py
class Deny(Exception): pass

def hardened_check(token, req, now, ctx):
    try:
        c = jws_verify(token, ctx.trusted_keys, ctx.expected_iss)        # 1
    except Exception as e:
        raise Deny(f"sig:{e}")
    if c["aud"] != ctx.processor_id:            raise Deny("aud")       # 2
    if not (c["nbf"] - 30 <= now <= c["exp"] + 30): raise Deny("time")  # 3
    if c["sub"] != req.path_pid:                raise Deny("subject")   # 4
    ctx.verify_request_sig(c["cnf"]["x"], req, token)                   # 5
    if abs(now - req.ts) > 60 or ctx.nonces.seen_or_add(req.nonce):
        raise Deny("replay")                                            # 6
    sl = ctx.status.fresh(now, fail_mode=ctx.fail_mode)                 # 7 (Deny("cm_down") if closed)
    if sl is not None:
        if sl.version < ctx.status.persisted_version(sl.list_id): raise Deny("rollback")
        ctx.status.persist(sl.list_id, sl.version, sl.body_sha256)
        if StatusList.is_revoked(sl.bits, c["status"]["index"]): raise Deny("revoked")
    if req.purpose != c["purpose"]:             raise Deny("purpose")   # 8
    if not set(req.fields) <= set(c["data_categories"]): raise Deny("fields")
    return c
```
B1: cached plain flag, fail-open. B2: steps 1–4 and 8 only; revocation via periodic refresh.

### Payload-blind encryption + canary test
```python
from nacl.public import SealedBox
def encrypt_for(processor_pub, record: dict) -> bytes:
    return SealedBox(processor_pub).encrypt(canon(record))     # X25519 + XSalsa20-Poly1305

def test_consent_service_payload_blind():
    canaries = [b"CANARY-PIN-918273", b"CANARY-ADDR-55X", b"CANARY-PHONE-7001"]
    for path in ["consent_service/consent_service.db", "logs/consent_service.log"]:
        assert not any(c in open(path, "rb").read() for c in canaries)
```

### Purpose-specific withdrawal trial (corrected metrics)
```python
# experiments/propagation.py
import asyncio, time

async def trial(client, analytics, delivery, withdraw_analytics, window_s=120, poll_ms=20):
    """analytics/delivery: callables returning an awaitable HTTP status code."""
    assert await analytics() == 200 and await delivery() == 200
    t0 = time.perf_counter(); await withdraw_analytics()
    first_deny = last_grant = None
    grants_after = late_grants = false_denials = 0
    while (t := time.perf_counter() - t0) < window_s:
        a, d = await analytics(), await delivery()
        if a == 200:
            grants_after += 1; last_grant = t
            if first_deny is not None:
                late_grants += 1            # success after a denial = enforcement not settled
        elif first_deny is None:
            first_deny = t
        if d != 200:
            false_denials += 1              # delivery consent is still valid
        await asyncio.sleep(poll_ms / 1000)
    return {"first_deny_s": first_deny, "settled_s": last_grant or 0.0,
            "grants_after": grants_after, "late_grants": late_grants,
            "false_denials": false_denials}
```
Fault injection: middleware latency `random.gauss(40, 15)` ms; `DROP_RATE` on `/notify`; offline = stop the analytics process for 20 s and restart it with its persisted state. Summaries with bootstrap 95 % CIs.

### Requirements
```text
fastapi
uvicorn[standard]
httpx
cryptography
pynacl
numpy
matplotlib
jinja2
pytest
pytest-asyncio
```

---

## 11. Technology stack
| Need | Tool (free, local) |
|---|---|
| Language | Python 3.11+ |
| Services | FastAPI + Uvicorn |
| Signatures / encryption | `cryptography` (Ed25519), PyNaCl SealedBox |
| Storage | SQLite |
| Experiments | separate processes, `httpx`, numpy |
| Tests / charts | pytest, Matplotlib (Streamlit optional) |
| Hardware / cost | One laptop, 8 GB RAM · ₹0 |

---

## 12. Solo build plan
| Day | Priority | Evidence to keep |
|---|---|---|
| 1 | Sessions, notice versions, consent events + receipts, token issue/verify; freeze fixtures | Token traceable to event |
| 2 | Status list with persisted HWM; B1, B2 | Analytics bit flips without touching delivery |
| 3 | Hardened PEP (steps 1–9); unit tests | All step tests pass |
| 4 | Payload-blind encryption + canary; agent; attack suite A1–A14 | Attack matrix B1/B2/H |
| 5 | Purpose-specific withdrawal experiment (30 reps per config) | Settled time, late grants, false denials |
| 6 | Module 10 outage trade-off + ease-of-withdrawal timing; extra reps where feasible | Decision table with CIs |
| 7 | Module 9 policy, IR drill, risk register; reports and mapping | Drill timeline, register, mapping |
| 8 | Report, slides, rehearsal | Dry-run < 10 min |

**5-day fallback:** Days 1–5 with H vs B2 only, attacks A2/A4/A6/A7/A8/A11/A12/A13, plus a short Module 10 run (fail-open vs fail-closed, TTL 5 s). Skip B1, dashboard and consent-history export.

---

## 13. Acceptance tests
- Token rejected for wrong `iss`, tampered payload, subject mismatch, modified query.
- Status bit order (0, 7, 8, 131071); rollback rejected after processor restart.
- Withdrawing analytics never denies delivery in H (false denials = 0 under normal conditions).
- H shows zero late grants in the reconnect condition; B2 shows the stale-reconnect effect (record actual results).
- Canary scan = 0 in inspected files.
- Every token maps to a stored consent event; an orphan token is flagged.
- Withdrawal steps ≤ consent steps.

---

## 14. Eight-minute demo
1. **0–2 min.** Log in, give delivery and analytics consent (notice v3), show receipts.
2. **2–4 min.** Agent asks for purchase history → denied; P001 token on P002 → denied; tampered request → denied.
3. **4–6 min.** **Withdraw analytics only** → analytics denied, delivery continues; show settled time and late-grant chart B1/B2/H.
4. **6–8 min.** Consent-service outage: fail-open vs fail-closed table; the chosen policy; incident drill record and risk register.

---

## 15. Limitations
- Principal authentication simulated; lab timings (relative comparisons are the result).
- A processor bypassing the PEP cannot be stopped technically.
- No Data Protection Board technical standard yet.
- Canary test covers inspected files only.
- Legal mappings are educational; main DPDP consent duties commence 13 May 2027.

## 16. Future enhancements
Sub-processor delegation with attenuated tokens; key rotation; AA/ABDM interoperability; OPA/Cedar policies; deletion verification.

## 17. Likely viva questions
| Question | Answer |
|---|---|
| What proves consent? | Authenticated consent event with notice version/hash and affirmative action; token carries its hash (s.6(10)). |
| Isn't this just JWT? | Contribution = per-processor enforcement with subject/request binding, rollback-proof revocation, purpose-specific withdrawal measured against two baselines, and the privacy-vs-availability decision. |
| Why "settled" time, not first denial? | A processor can deny once and later succeed with stale status after reconnecting; only "no later success" shows enforcement took effect. |
| Does withdrawal stop everything? | No — only the withdrawn purpose; other consents and documented legal bases continue (s.6(5)–(6)). |
| Fail-open or fail-closed? | Decided from measured post-withdrawal grants vs lost legitimate requests (Module 10). |

## 18. References
- DPDP Act s.6 text and illustration — https://future.indiankanoon.org/doc/15072321/
- s.6(10) burden of proof — https://www.khuranaandkhurana.com/data-fiduciary-liability-for-inaccurate-consent-records
- Commencement (G.S.R. 843(E)) — https://dpdp.myndsolution.com/wiki/notifications/gsr-843e-2025-commencement/
- s.6(6) gaps — https://blog.primelegal.in/?p=61104
- GDPR (Art. 5, 7) — https://eur-lex.europa.eu/eli/reg/2016/679/oj/eng
- CERT-In CIAD-2026-0049 — https://en.vikaspedia.in/viewcontent/e-governance/artificial-intelligence/ai-agents-as-attack-vectors-certin-advisory?lgn=en
- W3C Bitstring Status List v1.0 — https://www.w3.org/TR/vc-bitstring-status-list/
- libsodium sealed boxes — https://doc.libsodium.org/public-key_cryptography/sealed_boxes
- NPTEL course overview — https://onlinecourses.nptel.ac.in/e-learning/preview/noc25_cs116

**Verify before submission:** First Schedule Part B wording from the Gazette (G.S.R. 846(E)).
