from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]


def run_json(fixture: str) -> dict:
    result = subprocess.run(
        [sys.executable, str(ROOT / "depmap.py"), str(ROOT / "fixtures" / fixture), "--json"],
        cwd=ROOT,
        text=True,
        capture_output=True,
        check=True,
    )
    return json.loads(result.stdout)


def main() -> int:
    risky = run_json("sample-risky")
    assert risky["node_count"] >= 10, risky
    assert risky["finding_count"] >= 3, risky
    assert risky["risk_score"] >= 60, risky
    assert "left-pad" in risky["duplicate_groups"], risky
    assert any(f["category"] == "install-script" for f in risky["findings"]), risky

    clean = run_json("sample-clean")
    assert clean["finding_count"] == 0, clean
    assert clean["classification"] == "NO_OBVIOUS_GRAPH_RISK", clean

    complex_report = run_json("sample-complex")
    assert complex_report["node_count"] >= 8, complex_report
    assert "schema-walker" in complex_report["duplicate_groups"], complex_report
    assert any(f["category"] == "install-script" for f in complex_report["findings"]), complex_report

    empty = run_json("sample-empty")
    assert empty["node_count"] == 0, empty
    assert empty["finding_count"] == 0, empty

    malformed = subprocess.run(
        [sys.executable, str(ROOT / "depmap.py"), str(ROOT / "fixtures" / "sample-malformed"), "--json"],
        cwd=ROOT,
        text=True,
        capture_output=True,
    )
    assert malformed.returncode == 2, malformed.stdout + malformed.stderr
    assert "Malformed JSON" in malformed.stdout, malformed.stdout

    print("Smoke and fixture tests passed")
    print(f"Risky findings: {risky['finding_count']}")
    print(f"Complex findings: {complex_report['finding_count']}")
    print("Covered fixtures: risky, clean, complex, empty, malformed")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
