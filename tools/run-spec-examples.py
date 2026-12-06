"""Execute the offline checker against declared success and failure fixtures."""

import argparse
import json
import os
from pathlib import Path
import platform
import subprocess
import sys
import tempfile


ROOT = Path(__file__).resolve().parents[1]


def run_all(output):
    output.mkdir(parents=True, exist_ok=False)
    expected = json.loads((ROOT / "examples/specs/expected.json").read_text(encoding="utf-8"))
    results = []
    for case in expected:
        source = ROOT / "examples/specs" / case["file"]
        case_output = output / source.stem
        args = [sys.executable, "-m", "codesign_agent", "validate", str(source), "--output", str(case_output)]
        completed = subprocess.run(args, cwd=ROOT, capture_output=True, text=True, encoding="utf-8",
                                   env={**os.environ, "PYTHONIOENCODING": "utf-8"})
        if completed.stderr:
            (output / (source.stem + "-stderr.txt")).write_text(completed.stderr, encoding="utf-8")
        report = json.loads((case_output / "report.json").read_text(encoding="utf-8"))
        codes = sorted({finding["code"] for finding in report["findings"]})
        should_export = case["status"] == "spec_checks_passed"
        contracts = (case_output / "design-contract.json").exists()
        interfaces = (case_output / "interfaces.csv").exists()
        matched = (completed.returncode == case["exit_code"] and report["status"] == case["status"]
                   and codes == sorted(case["codes"]) and contracts == should_export and interfaces == should_export)
        results.append({"file": case["file"], "command": args, "exit_code": completed.returncode,
                        "status": report["status"], "codes": codes, "input_sha256": report["input_sha256"],
                        "design_contract_written": contracts, "interfaces_written": interfaces,
                        "expected_behavior_observed": matched})
    summary = {"python": platform.python_version(), "cases": results,
               "all_expected_behaviors_observed": all(case["expected_behavior_observed"] for case in results),
               "scope": "specification_checker_only; no EDA, firmware, model or hardware execution"}
    (output / "summary.json").write_text(json.dumps(summary,ensure_ascii=False,indent=2)+'\n',encoding="utf-8")
    print(json.dumps(summary,ensure_ascii=False,indent=2))
    return 0 if summary["all_expected_behaviors_observed"] else 1


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, help="New evidence directory (never overwrites existing output)")
    args = parser.parse_args()
    try:
        if args.output is not None:
            return run_all(args.output.resolve())
        with tempfile.TemporaryDirectory(prefix="codesign-spec-") as temporary:
            return run_all(Path(temporary) / "evidence")
    except (OSError, ValueError) as error:
        print("Example verification failed: " + str(error), file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
