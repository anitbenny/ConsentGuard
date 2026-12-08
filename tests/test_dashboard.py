import json
import re
import socket

import pytest
from fastapi.testclient import TestClient

from dashboard.app import create_app


@pytest.fixture
def browser():
    with TestClient(create_app(stack_id=171)) as client:
        root = client.get('/')
        assert root.status_code == 200
        csrf = re.search(r'name="csrf-token" content="([^"]+)"', root.text).group(1)
        client.headers['X-CSRF-Token'] = csrf
        yield client


def start(client, **options):
    response = client.post('/api/lab/start', json={'design': 'h', 'ttl': 0, 'propagation': 'push', 'fail_mode': 'closed', **options})
    assert response.status_code == 200, response.text
    return response.json()


def grant(client, purpose, pid='P001'):
    notices = client.get('/api/notices').json()['notices']
    notice = next(n for n in notices if n['purpose'] == purpose)
    response = client.post('/api/consent/give', json=dict(pid=pid, purpose=purpose,
                           notice_version=notice['version'], agree=True))
    assert response.status_code == 200, response.text
    assert response.json()['receipt']['verified'] is True
    return response.json()


def access(client, purpose='delivery', pid='P001'):
    response = client.post('/api/access', json=dict(pid=pid, purpose=purpose))
    assert response.status_code == 200, response.text
    return response.json()


def test_browser_shell_and_request_boundary(browser):
    page = browser.get('/')
    assert 'ConsentGuard' in page.text
    assert "frame-ancestors 'none'" in page.headers['Content-Security-Policy']
    script = browser.get('/assets/app.js')
    assert script.status_code == 200
    assert script.headers['Content-Type'].split(';')[0] in {'text/javascript', 'application/javascript'}
    assert browser.post('/api/lab/start', json={}, headers={'X-CSRF-Token': 'wrong'}).status_code == 403
    assert browser.post('/api/lab/start', json={}, headers={'Origin': 'https://untrusted.example'}).status_code == 403
    assert browser.get('/', headers={'Host': 'untrusted.example'}).status_code == 400
    assert browser.get('/api/evidence/files/not-allowed').status_code == 404


def test_actions_need_a_lab_and_strict_synthetic_inputs(browser):
    assert browser.get('/api/state').json()['lab'] is None
    assert browser.post('/api/access', json={'pid': 'P001', 'purpose': 'delivery'}).status_code == 409
    assert browser.post('/api/access', json={'pid': 'real-person', 'purpose': 'delivery'}).status_code == 422
    assert browser.post('/api/consent/give', json={'pid': 'P001', 'purpose': 'analytics', 'notice_version': 3, 'agree': False}).status_code == 422
    assert browser.post('/api/access', json={'pid': 'P001', 'purpose': 'delivery', 'token': 'injected'}).status_code == 422


@pytest.mark.slow
def test_real_consent_withdrawal_is_independent_and_audited(browser):
    lab = start(browser)
    assert access(browser)['status'] == 401
    for purpose in ('delivery', 'analytics', 'order_status'):
        grant(browser, purpose)
        assert access(browser, purpose)['status'] == 200
    withdrawal = browser.post('/api/consent/withdraw', json={'pid': 'P001', 'purpose': 'analytics'})
    assert withdrawal.status_code == 200
    assert access(browser, 'analytics')['reason'] == 'revoked'
    assert access(browser, 'delivery')['status'] == 200
    assert access(browser, 'order_status')['status'] == 200
    state = browser.get('/api/state?pid=P001').json()
    audit = browser.get('/api/audit?pid=P001').json()['rows']
    assert any(r['decision'] == 'deny' and r['reason'] == 'revoked' for r in audit)
    assert any(r['decision'] == 'allow' and r['purpose'] == 'delivery' for r in audit)
    assert state['consents']['analytics']['state'] == 'withdrawn'
    exported = browser.get('/api/export').json()
    assert exported['run_dir'] == lab['run_dir']
    encoded = json.dumps(exported)
    assert 'Bearer ' not in encoded and 'processor_tokens' not in encoded and 'sid_hash' not in encoded
    assert exported['actions'] and 'fields' not in exported['actions'][-1]


@pytest.mark.slow
def test_live_attack_controls_and_replay_use_real_requests(browser):
    start(browser)
    grant(browser, 'delivery')
    grant(browser, 'order_status')
    for attack, reason in [('wrong_recipient', 'aud'), ('wrong_subject', 'subject'),
                           ('tampered_request', 'pop'), ('field_escalation', 'fields'),
                           ('stolen_token', 'pop'), ('replay', 'replay')]:
        response = browser.post('/api/attack', json={'pid': 'P001', 'attack': attack})
        assert response.status_code == 200, response.text
        observed = response.json()
        assert observed['status'] == 403 and observed['reason'] == reason
        assert observed['target_verified'] is True


@pytest.mark.slow
def test_cached_flag_baseline_releases_stored_out_of_scope_field(browser):
    start(browser, design='b1')
    grant(browser, 'delivery')
    observed = browser.post('/api/attack', json={'pid': 'P001', 'attack': 'field_escalation'}).json()
    assert observed['status'] == 200 and observed['outcome'] == 'SUCCEEDED'
    assert 'order_status' in observed['data']['fields']


@pytest.mark.slow
def test_owned_issuer_outage_fails_closed_and_recovers(browser):
    start(browser)
    grant(browser, 'delivery')
    assert access(browser)['status'] == 200
    assert browser.post('/api/service', json={'action': 'stop'}).status_code == 200
    denied = access(browser)
    assert denied['status'] == 403 and denied['reason'] == 'cm_down'
    assert browser.post('/api/service', json={'action': 'restore'}).status_code == 200
    assert access(browser)['status'] == 200


def test_evidence_fails_explicitly_when_historical_runs_missing(tmp_path):
    from dashboard.evidence import historical_summary
    with pytest.raises((FileNotFoundError, ValueError)):
        historical_summary(tmp_path)


def test_browser_verification_refuses_an_existing_listener():
    from experiments.dashboard_browser import require_available_ports
    with socket.socket() as listener:
        listener.bind(('127.0.0.1', 0))
        listener.listen()
        with pytest.raises(OSError):
            require_available_ports([listener.getsockname()[1]])
