"""Recheck both actual PCB studies and the separately built firmware, entirely offline."""

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT))

from codesign_agent.circuit import receipt, verify
from codesign_agent.devkit_firmware import profile, verify_build
from codesign_agent.logic_image import verify_merged
from codesign_agent.native_revision import reviewed_controller_plan
from codesign_agent.production import need, read_json, sha

A = ROOT / "artifacts/behavior/2026-12-13-pcb-electrical"
E = ROOT / "examples/behavior"
CONTROLLER = E / "native-revision/ready/project"
TEMP = E / "devkit-temperature/ready/project"


def firmware(project, study):
    b = study["basis"]
    image = project / "firmware-merged.bin"
    if "i2c" in b:
        hw = project / "hardware"
        plan = profile(
            read_json(project / "design.json"),
            read_json(hw / "exports/netlist.enet"),
            read_json(hw / "pcb/release/netlist.enet"),
        )
        bus = b["i2c"]
        need(
            plan == [bus[k] for k in ("sda", "scl", "address", "frequency_hz")],
            "Mismatched temperature firmware",
        )
        info = verify_build(plan, project / "firmware-source", project / "build-proof", merged=image)
        clock = read_json(A / "sources.json")["espidf"]
        cfg = project / "build-proof/compiled/sdkconfig.resolved.txt"
        need(
            clock["application"] == info["merged_sha256"] == sha(image)
            and clock["firmware_source"] == sha(project / "firmware-source/src/main.c")
            and clock["sdkconfig"] == sha(cfg)
            and clock["bus_hz"] == plan[-1]
            and "CONFIG_XTAL_FREQ=40" in cfg.read_text(encoding="utf-8").splitlines(),
            "Different clock evidence",
        )
        return {"sha256": sha(image), "i2c_profile": plan, "xtal_mhz": 40}
    plan = reviewed_controller_plan(read_json(project / "design.json"))
    outputs = []
    for row in sorted(plan["assignments"], key=lambda a: int(a["header_pin"])):
        nets = b["nets"][row["net"]]
        need(
            "U1." + row["module_pin"] in nets and "J2." + row["header_pin"] in nets,
            "Unreviewed GPIO binding",
        )
        outputs.append(row["gpio"])
    proof = verify_merged((project / "firmware.elf").read_bytes(), image.read_bytes(), outputs)
    merged = read_json(project / "merge-map.json")
    need(
        proof.items() <= merged.items() and sha(image) == merged["merged_sha256"],
        "Different controller firmware",
    )
    return {"sha256": sha(image), "outputs": outputs}


def replay():
    hashes = read_json(A / "SHA256.json")["files_sha256"]
    need(all(sha(A / k) == v for k, v in hashes.items()), "Archived electrical study changed")
    results = {}
    for tag, project, path in (("en", CONTROLLER, "board-test"), ("kit", TEMP, "hardware")):
        report = verify(project / path / "pcb-test-manifest.json", project / "design.json", A / tag)
        need(
            report["tool"]["executable_sha256"] == read_json(A / "sources.json")["tool"]["sha256"],
            "Wrong ngspice binary record",
        )
        results[tag] = {
            **receipt(report, replay=True),
            "firmware": firmware(project, report),
            "samples": sum(c["samples"] for c in report["cases"]),
            "max_error_mv": max(max(c["max_error_v"].values()) for c in report["cases"]) * 1000,
        }
    return results


if __name__ == "__main__":
    print(json.dumps(replay(), ensure_ascii=False, indent=2))
