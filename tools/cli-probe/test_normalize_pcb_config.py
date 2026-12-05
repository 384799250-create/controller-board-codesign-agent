import importlib.util
import json
from pathlib import Path
import unittest


MODULE_PATH = Path(__file__).with_name("normalize-pcb-config.py")
SPEC = importlib.util.spec_from_file_location("normalize_pcb_config", MODULE_PATH)
REPAIR = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(REPAIR)
ROOT = Path(__file__).resolve().parents[2]
FIXTURE = ROOT / "artifacts/cli-probe/repair/PCB2.before.epcb2"


class RepairTests(unittest.TestCase):
    def setUp(self):
        self.original = FIXTURE.read_bytes()

    def run_repair(self, data):
        return REPAIR.normalize(data, client_version=REPAIR.SUPPORTED_CLIENT, preference_config="")

    def test_exact_additions_preserve_all_electrical_and_library_records(self):
        repaired, audit = self.run_repair(self.original)
        self.assertEqual(audit["change_count"], 5)
        before, after = self.original.splitlines(keepends=True), repaired.splitlines(keepends=True)
        self.assertEqual(len(before), len(after))
        expected = {change["line"] - 1: change for change in audit["changes"]}
        for index, (old, new) in enumerate(zip(before, after)):
            if index not in expected:
                self.assertEqual(old, new)
                continue
            old_header, old_body = old.decode().split("||", 1)
            new_header, new_body = new.decode().split("||", 1)
            self.assertEqual(old_header, new_header)
            old_payload = json.loads(old_body.rstrip("\r\n").removesuffix("|"))
            new_payload = json.loads(new_body.rstrip("\r\n").removesuffix("|"))
            del new_payload[expected[index]["field"]]
            self.assertEqual(old_payload, new_payload)

    def test_idempotent_and_explicit_hidden_partition_is_retained(self):
        repaired, audit = self.run_repair(self.original)
        again, second = self.run_repair(repaired)
        self.assertEqual(again, repaired)
        self.assertEqual(second["change_count"], 0)
        partition = next(c for c in audit["changes"] if c["id"] == '["PRIMITIVE","PARTITION",0]')
        self.assertFalse(partition["value"])

    def test_unknown_versions_and_sparse_records_are_rejected(self):
        with self.assertRaises(ValueError):
            REPAIR.normalize(self.original, client_version="4.1.127", preference_config="")
        changed_version = self.original.replace(b'"editVersion":"4.1.126"', b'"editVersion":"4.1.125"')
        with self.assertRaises(ValueError):
            self.run_repair(changed_version)
        unknown_record = self.original.replace(b'PRIMITIVE\\\",\\\"DRC', b'PRIMITIVE\\\",\\\"UNKNOWN')
        self.assertNotEqual(unknown_record, self.original)
        with self.assertRaises(ValueError):
            self.run_repair(unknown_record)


if __name__ == "__main__":
    unittest.main()
