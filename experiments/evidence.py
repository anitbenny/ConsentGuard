"""Durable evidence writing and source provenance for experimental campaigns."""
import hashlib
import json
import os
from config import ROOT


def atomic_json(path, value):
    path.parent.mkdir(parents=True, exist_ok=True)
    temp = path.with_name(path.name + ".tmp")
    with temp.open("w", encoding="utf-8") as stream:
        json.dump(value, stream, indent=2, allow_nan=False)
        stream.flush()
        os.fsync(stream.fileno())
    temp.replace(path)


def file_hash(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def source_hashes(kind="propagation"):
    files = [ROOT / "config.py"]
    for directory in ("common", "consent_service", "pep", "proc", "fiduciary"):
        files.extend((ROOT / directory).glob("*.py"))
    names = ["stack.py", "bootstrap.py", "evidence.py", "run_propagation.py"]
    names += ["propagation.py", "matrix.py"] if kind == "propagation" else ["outage.py", "run_outage.py"]
    files.extend(ROOT / "experiments" / name for name in names)
    return {p.relative_to(ROOT).as_posix(): file_hash(p) for p in sorted(files)}
