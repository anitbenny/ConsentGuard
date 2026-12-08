"""Read complete, traceable evidence before generating governance claims."""
import ast
import csv
import hashlib
import json
import xml.etree.ElementTree as ET
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def read_json(path):
    return json.loads(path.read_text(encoding="utf-8"))


def read_csv(path):
    with path.open(newline="", encoding="utf-8") as stream:
        rows = list(csv.DictReader(stream))
    if not rows:
        raise ValueError(f"Empty evidence: {path}")
    return rows


def sha256(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def validate_test_reference(root, reference):
    file, function = reference.split("::")
    path = (root / file).resolve()
    if not path.is_relative_to((root / "tests").resolve()) or not path.is_file():
        raise ValueError(f"Unknown test: {reference}")
    tree = ast.parse(path.read_text(encoding="utf-8"))
    if not any(isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)) and node.name == function for node in ast.walk(tree)):
        raise ValueError(f"Unknown test: {reference}")


def test_result(xml_path, reference):
    file, function = reference.split("::")
    classname = file.replace("/", ".").removesuffix(".py")
    cases = [case for case in ET.parse(xml_path).iter("testcase")
             if case.get("classname") == classname and case.get("name", "").split("[")[0] == function]
    if not cases:
        raise ValueError(f"No executed test evidence: {reference}")
    failed = sum(case.find("failure") is not None or case.find("error") is not None for case in cases)
    skipped = sum(case.find("skipped") is not None for case in cases)
    passed = len(cases) - failed - skipped
    outcome = "FAIL" if failed else "INCOMPLETE" if skipped else "PASS"
    return f"{outcome} (passed={passed}, failed={failed}, skipped={skipped})"


test_result.__test__ = False


def campaign(root, kind):
    directory = root / "runs" / f"{kind}_full"
    completion = read_json(directory / "complete.json")
    manifest = read_json(directory / "manifest.json")
    if manifest["kind"] != kind:
        raise ValueError("Wrong campaign kind")
    columns = ("design", "prop", "ttl", "cond") if kind == "propagation" else ("fail", "ttl")

    def key(row):
        return tuple(float(row[c]) if c == "ttl" else row[c] for c in columns)

    expected = {key(config) for config in manifest["configurations"]}
    if len(expected) != len(manifest["configurations"]):
        raise ValueError("Duplicate campaign configurations")
    raw, seen, counts = [], set(), Counter()
    paths = sorted(directory.glob(f"{kind}_stack_*.csv"))
    if not paths:
        raise FileNotFoundError(f"Missing raw CSVs: {directory}")
    for path in paths:
        for row in read_csv(path):
            config = key(row)
            identity = (config, int(row["rep"]))
            if config not in expected or identity in seen or not 0 <= identity[1] < manifest["reps"]:
                raise ValueError("Unexpected or duplicate campaign repetition")
            window = 120 if kind == "propagation" and row["cond"] == "offline20" else manifest["window"]
            if float(row["window_s"]) != window:
                raise ValueError("Wrong campaign observation window")
            raw_path = (root / row["raw_file"]).resolve()
            if not raw_path.is_relative_to((root / "runs").resolve()) or sha256(raw_path) != row["raw_sha256"]:
                raise ValueError("Raw evidence hash mismatch")
            seen.add(identity)
            counts[config] += 1
            raw.append(row)
    requested = len(expected) * manifest["reps"]
    if any(counts[k] != manifest["reps"] for k in expected) or len(raw) != requested:
        raise ValueError("Incomplete campaign")
    if completion["completed"] != len(raw) or completion["requested"] != requested:
        raise ValueError("Completion record disagrees with raw evidence")
    summaries = read_csv(root / "reports" / f"{kind}_summary.csv")
    if len(summaries) != len(expected) or {key(row) for row in summaries} != expected:
        raise ValueError("Summary does not cover the complete campaign")
    if any(int(row["n"]) != counts[key(row)] for row in summaries):
        raise ValueError("Summary counts disagree with raw evidence")
    return {"manifest": manifest, "raw": raw, "summary": summaries, "paths": paths}


def load_evidence(root=ROOT, xml_path=None):
    # Completion guards come first: never build governance claims from smoke files.
    propagation = campaign(root, "propagation")
    outage = campaign(root, "outage")
    attacks = read_csv(root / "reports" / "attack_matrix.csv")
    keys = {(row["design"], row["attack_id"]) for row in attacks}
    if keys != {(d, f"A{i}") for d in ("b1", "b2", "h") for i in range(1, 15)} or len(keys) != len(attacks):
        raise ValueError("Incomplete or duplicate attack evidence")
    if any(row["result"] == "ERROR" for row in attacks):
        raise ValueError("Unresolved attack harness errors")
    decision = read_json(root / "reports" / "decision.json")
    ease = read_json(root / "reports" / "ease_of_withdrawal.json")
    tests = (xml_path or root / "runs" / "phase9-tests.xml").resolve()
    ET.parse(tests)
    return {"propagation": propagation, "outage": outage, "attacks": attacks,
            "decision": decision, "ease": ease, "tests": tests,
            "legal": read_json(root / "runs" / "legal" / "verified.json")}
