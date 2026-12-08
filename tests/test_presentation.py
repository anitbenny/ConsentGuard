import hashlib

import pytest

from docs.build_presentation import verify_sources


def test_presentation_refuses_changed_or_missing_source(tmp_path):
    source = tmp_path / 'observation.json'
    source.write_text('{"false_denials": 2}', encoding='utf-8')
    ledger = {'observation.json': hashlib.sha256(source.read_bytes()).hexdigest()}
    verify_sources(tmp_path, ledger)
    source.write_text('{"false_denials": 0}', encoding='utf-8')
    with pytest.raises(ValueError, match='Evidence changed'):
        verify_sources(tmp_path, ledger)
    source.unlink()
    with pytest.raises(FileNotFoundError):
        verify_sources(tmp_path, ledger)


@pytest.mark.parametrize('name', ['../outside.json', '/outside.json'])
def test_presentation_refuses_sources_outside_project(tmp_path, name):
    with pytest.raises(ValueError, match='outside project'):
        verify_sources(tmp_path, {name: 'not-a-digest'})
