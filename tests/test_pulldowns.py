import copy
import json
from pathlib import Path
import unittest

from codesign_agent.planner import build_plan, PlanningError
from codesign_agent.spec import validate

ROOT = Path(__file__).resolve().parents[1]


def example():
    return json.loads((ROOT / "examples/behavior/logic-output-4-codesign/hardware.json").read_text(encoding="utf-8"))


class PulldownTests(unittest.TestCase):
    def test_four_declared_resistors_are_present_in_full_plan_and_contract(self):
        data = example()
        original = copy.deepcopy(data)
        plan = build_plan(data)
        self.assertEqual(data, original)
        self.assertEqual(len(plan["parts"]), 13)
        self.assertEqual(len(plan["nets"]), 10)
        self.assertEqual(plan["contract"]["components"], data["components"])
        self.assertEqual(plan["supply"]["capacity_ma"], 600)
        for i in range(1, 5):
            self.assertEqual(set(plan["nets"]["OUT_" + str(i)]),
                             {"U1." + str(i + 3), "J2." + str(i), "R" + str(i + 2) + ".1"})
            self.assertIn("R" + str(i + 2) + ".2", plan["nets"]["GND"])

    def test_locked_resistors_preserved_and_codesign_not_silently_accepted(self):
        data = example()
        data["workflow"]["locked_components"] = ["pulldown_1"]
        self.assertEqual(build_plan(data)["contract"]["workflow"], data["workflow"])
        data = json.loads((ROOT / "examples/behavior/logic-output-4-codesign/design.json").read_text(encoding="utf-8"))
        with self.assertRaisesRegex(PlanningError, "UNSUPPORTED_MODE"):
            build_plan(data)

    def test_wrong_value_and_missing_current_budget_block(self):
        for key, value in (("pd_model", "SOME-OTHER-10K"), ("pd_budget_ma", 0)):
            data = example()
            next(f for f in data["facts"] if f["id"] == key)["value"] = value
            with self.assertRaisesRegex(PlanningError, "UNSUPPORTED_TOPOLOGY"):
                build_plan(data)

    def test_missing_or_crossed_ground_and_extra_parts_block(self):
        for mutation in ("ground_pin", "wrong_pin_number", "extra_component"):
            data = example()
            if mutation == "ground_pin":
                next(p for p in data["pins"] if p["id"] == "controller_gnd")["name"] = "1"
            elif mutation == "wrong_pin_number":
                next(p for p in data["pins"] if p["id"] == "pulldown_1_sig")["name"] = "9"
            else:
                component = copy.deepcopy(data["components"][-1])
                component["id"] = "unexpected"
                data["components"].append(component)
            self.assertEqual(validate(data)["status"], "spec_checks_passed")
            with self.assertRaisesRegex(PlanningError, "UNSUPPORTED_TOPOLOGY"):
                build_plan(data)


if __name__ == "__main__":
    unittest.main()
