import httpx
import pytest

from experiments.keepalive_repro import probe_pair, protocol, validate_rows


def test_requested_protocol_is_exact():
    manifest = protocol()
    assert manifest['reps'] == 200
    assert manifest['idle_seconds'] == [1, 4.5, 5.0, 5.5, 8]
    assert manifest['expiries'] == [5.0, 2.0]
    assert manifest['workers'] == 10
    assert manifest['retry_count'] == 0


@pytest.mark.parametrize('error', [httpx.RemoteProtocolError, httpx.ReadError, httpx.ReadTimeout])
def test_pair_captures_actual_second_fetch_exception_without_retry(error):
    class Client:
        def __init__(self):
            self.client = httpx.Client()
            self.calls = 0

        def _fetch(self, now):
            self.calls += 1
            if self.calls == 2:
                raise error('secret-token-should-not-be-saved')

    client = Client()
    sleeps = []
    try:
        result = probe_pair(client, 4.5, sleep=sleeps.append)
    finally:
        client.client.close()
    assert client.calls == 2 and sleeps == [4.5]
    assert result['first_exception_type'] == ''
    assert result['second_exception_type'] == error.__name__
    assert 'secret-token' not in str(result)
    assert result['eligible'] is True


def test_failed_prime_is_recorded_as_ineligible_not_a_reuse_failure():
    class Client:
        client = httpx.Client()

        def _fetch(self, now):
            raise httpx.ConnectError('secret')

    client = Client()
    try:
        result = probe_pair(client, 1, sleep=lambda _: None)
    finally:
        client.client.close()
    assert result['eligible'] is False
    assert result['first_exception_type'] == result['second_exception_type'] == 'ConnectError'


def test_resume_rejects_duplicates_and_wrong_protocol():
    manifest = protocol()
    row = dict(expiry_s=5.0, idle_s=1, rep=0)
    assert validate_rows([row], manifest) == {(5.0, 1.0, 0)}
    with pytest.raises(ValueError, match='duplicate'):
        validate_rows([row, row], manifest)
    with pytest.raises(ValueError, match='Unexpected'):
        validate_rows([dict(row, rep=manifest['reps'])], manifest)


def test_summary_keeps_failed_primes_and_other_exceptions_separate():
    from experiments.keepalive_repro_report import summarize

    common = dict(actual_idle_s=5.1, first_connects=1, second_connects=1, connection_reused=None)
    pairs = [dict(common, eligible=True, first_exception_type='', second_exception_type='RemoteProtocolError'),
             dict(common, eligible=False, first_exception_type='ConnectError', second_exception_type='ReadError'),
             dict(common, eligible=True, first_exception_type='', second_exception_type='ReadTimeout')]
    result = summarize(pairs, 5.0, 5.0)
    assert result['pairs'] == 3 and result['eligible'] == 2 and result['first_errors'] == 1
    assert result['remote_protocol_errors'] == result['read_errors'] == result['other_errors'] == 1
    assert result['eligible_second_exception_types'] == {'RemoteProtocolError': 1, 'ReadTimeout': 1}


@pytest.mark.slow
def test_probe_fetches_signed_status_and_observes_same_connection(tmp_path):
    from common.crypto_utils import load_or_create_sk
    from experiments.stack import Stack
    from pep.status_client import StatusClient

    stack = Stack(151)
    stack.run_dir.mkdir(parents=True)
    try:
        stack.start_consent()
        public = load_or_create_sk(stack.run_dir / 'cs_key.bin').public_key()
        client = StatusClient(stack.consent_url, public, tmp_path / 'probe.db')
        try:
            result = probe_pair(client, 0.02)
        finally:
            client.close()
        assert result['eligible'] and not result['second_exception_type']
        assert result['connection_reused'] is True
        assert result['actual_idle_s'] >= 0.02
        assert result['first_connects'] == 1 and result['second_connects'] == 0
    finally:
        stack.stop()
