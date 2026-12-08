"""Preservation and version guards shared by the separate keepalive experiment."""
import hashlib
import shutil
import subprocess

from config import ROOT
from docs.report_sources import read_json, read_csv
from experiments.evidence import atomic_json, file_hash, source_hashes


DIRECTORY = ROOT / "runs" / "keepalive_variant"


def measurement_sources():
    sources = source_hashes()
    for name in ("keepalive_support.py", "keepalive_processor.py", "keepalive_variant.py"):
        path = ROOT / "experiments" / name
        sources[path.relative_to(ROOT).as_posix()] = file_hash(path)
    return sources


def preserve_before():
    path = DIRECTORY / "before.json"
    if path.exists():
        return read_json(path)
    DIRECTORY.mkdir(parents=True, exist_ok=True)
    names = set()
    for kind in ("propagation", "outage"):
        directory = ROOT / "runs" / f"{kind}_full"
        names.update(p.relative_to(ROOT).as_posix() for p in directory.glob("*.json"))
        for csv in directory.glob("*.csv"):
            names.add(csv.relative_to(ROOT).as_posix())
            names.update(row["raw_file"].replace("\\", "/") for row in read_csv(csv))
    for record in ("runs/false_denial_investigation.json", "runs/hardening/results.json"):
        names.add(record)
        names.update(read_json(ROOT / record)["inputs"])
    names.update(["runs/hardening/manifest.json", "runs/hardening-tests.xml", "runs/final_demo.json",
                  "runs/final_commands.json", "runs/final_process_check.json", "runs/ir_drill.json",
                  "reports/hardening.md", "reports/h_false_denials.md", "reports/propagation_summary.csv",
                  "reports/outage_summary.csv", "reports/attack_matrix.csv", "reports/audit_log.csv"])
    protected = {name: file_hash(ROOT / name) for name in sorted(names)}
    documents = {}
    for name in ("REPORT.md", "reports/acceptance.md", "reports/report_sources.json", "SPEC.md",
                 "docs/ASSUMPTIONS.md", "docs/evidence_sources.json", "reports/hardening.md"):
        target = DIRECTORY / "before" / name
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(ROOT / name, target)
        documents[name] = file_hash(target)
    git = ["git", "-c", "safe.directory=" + ROOT.as_posix()]
    result = dict(protected_inputs=protected, document_snapshots=documents,
                  git_revision=subprocess.check_output([*git, "rev-parse", "HEAD"], cwd=ROOT, text=True).strip())
    atomic_json(path, result)
    return result


def verify_preserved(before):
    for name, digest in before["protected_inputs"].items():
        if file_hash(ROOT / name) != digest:
            raise ValueError(f"Preserved historical evidence changed: {name}")
    if file_hash(ROOT / "SPEC.md") != before["document_snapshots"]["SPEC.md"]:
        raise ValueError("Pre-existing SPEC.md edit changed")


def verify_archived_sources(manifest, revision):
    git = ["git", "-c", "safe.directory=" + ROOT.as_posix()]
    for name, digest in manifest["source_sha256"].items():
        content = subprocess.check_output([*git, "show", f"{revision}:{name}"], cwd=ROOT)
        if hashlib.sha256(content).hexdigest() != digest:
            raise ValueError(f"Historical source mismatch: {revision}:{name}")


def frozen_hardening():
    """Read historical results under their archived source, without re-executing new code on them."""
    result = read_json(ROOT / "runs" / "hardening" / "results.json")
    for name, digest in result["inputs"].items():
        if file_hash(ROOT / name) != digest:
            raise ValueError(f"Historical hardening input changed: {name}")
    verify_archived_sources(read_json(ROOT / "runs" / "hardening" / "manifest.json"), "964aca8")
    return result
