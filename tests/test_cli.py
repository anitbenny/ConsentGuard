import pytest
from consentguard_cli import flow, GIVE_STEPS, WITHDRAW_STEPS
from experiments.stack import Stack


def test_cli_rejects_paths_as_principal_before_writing(settings):
    with pytest.raises(ValueError, match="synthetic principal"):
        flow(settings, "../../outside", "analytics", "give")
    assert not (settings.run_dir / "cli").exists()


@pytest.mark.slow
def test_cli_consent_and_withdrawal_steps():
    with Stack(96) as stack:
        given = flow(stack.settings, "P001", "analytics", "give", emit=lambda line: None)
        withdrawn = flow(stack.settings, "P001", "analytics", "withdraw", emit=lambda line: None)
        assert given["steps"] == len(GIVE_STEPS)
        assert withdrawn["steps"] == len(WITHDRAW_STEPS) <= given["steps"]
