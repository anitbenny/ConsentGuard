import json
from pathlib import Path
import pytest

from common.locking import exclusive_lock
from config import ROOT
from experiments.evidence import atomic_json, file_hash
from experiments.matrix import assign_configs, configurations, make_manifest, prepare_manifest, checkpoint_status, launch
from experiments.run_propagation import append_row, read_completed


def test_unique_balanced_queues():
    configs = configurations()
    queues = assign_configs(configs, 3, 60)
    flat = [json.dumps(c, sort_keys=True) for queue in queues for c in queue]
    assert len(flat) == len(set(flat)) == len(configs)
    loads = [sum(120 if c["cond"] == "offline20" else 60 for c in queue) for queue in queues]
    assert max(loads) - min(loads) <= 120


def test_manifest_refuses_incompatible_resume(tmp_path):
    manifest = make_manifest(configurations(), 3, 30, 60)
    prepare_manifest(tmp_path, manifest)
    prepare_manifest(tmp_path, manifest)
    with pytest.raises(ValueError, match="changed"):
        prepare_manifest(tmp_path, dict(manifest, reps=31))


def test_checkpoint_integrity_and_duplicate_detection(tmp_path):
    raw = tmp_path / "raw.json"
    atomic_json(raw, [{"status": 403}])
    config = dict(design="h", prop="push", ttl=0, cond="normal")
    row = dict(config, window_s=60, rep=0, raw_file=str(raw.relative_to(ROOT)), raw_sha256=file_hash(raw))
    out = tmp_path / "rows.csv"
    append_row(out, row)
    assert read_completed(out, config, 60) == {0}
    assert read_completed(out, config, 120) == set()
    raw.write_text("modified")
    with pytest.raises(ValueError, match="hash mismatch"):
        read_completed(out, config, 60)
    append_row(out, row)
    with pytest.raises(ValueError, match="Duplicate"):
        read_completed(out, config, 60, verify_raw=False)


def test_campaign_lock(tmp_path):
    with exclusive_lock(tmp_path / "campaign.lock"):
        with pytest.raises(RuntimeError, match="owns"):
            with exclusive_lock(tmp_path / "campaign.lock"):
                pass
    with exclusive_lock(tmp_path / "campaign.lock"):
        pass


@pytest.mark.slow
def test_live_multiworker_launch_and_resume(tmp_path):
    configs = [dict(design=mode, prop="push", ttl=0, cond="normal") for mode in ("h", "b1")]
    manifest = make_manifest(configs, 2, 1, 2, start_id=100)
    launch(tmp_path, manifest, poll_interval=0.2)
    first = checkpoint_status(tmp_path, manifest, verify_raw=True)
    assert first["completed"] == first["requested"]
    files = {path.name: path.read_bytes() for path in tmp_path.glob("*.csv")}
    launch(tmp_path, manifest, poll_interval=0.2)
    assert files == {path.name: path.read_bytes() for path in tmp_path.glob("*.csv")}
