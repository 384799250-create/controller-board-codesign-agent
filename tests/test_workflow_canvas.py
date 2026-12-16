"""Layout sidecars must never update design or acceptance evidence."""

import json
import re
import shutil
import threading
import unittest
from concurrent.futures import ThreadPoolExecutor
from copy import deepcopy
from http.client import HTTPConnection
from pathlib import Path
from tempfile import TemporaryDirectory

from codesign_agent.workflow import Store
from codesign_agent.workflow_canvas import board, save_layout, validate_layout, view
from codesign_agent.workflow_web import server


class CanvasTests(unittest.TestCase):
    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name) / "flow"
        shutil.copytree(
            Path(__file__).resolve().parents[1] / "examples/workflow-project/ready",
            self.root,
        )
        self.store = Store(self.root)
        self.layout = {
            "positions": {"pcb": {"x": 0, "y": 0}, "n-1": {"x": -1.5, "y": 100}},
            "viewport": {"x": 500, "y": -200, "zoom": 0.9},
            "notes": [{"id": "n-1", "title": "核对引脚"}],
            "links": [{"id": "l-1", "source": "pcb", "target": "n-1", "draft": True}],
            "groups": [
                {
                    "id": "g-1",
                    "title": "待办",
                    "members": ["pcb", "n-1"],
                    "collapsed": False,
                }
            ],
        }
        self.body = {"mode": "flow", "revision": 1, "serial": 0, "layout": self.layout}

    def test_independent_servers_cannot_overwrite_same_serial(self):
        def write(_):
            try:
                return save_layout(Store(self.root), self.body)["serial"]
            except ValueError as exc:
                self.assertIn("Revision conflict", str(exc))
                return 0

        with ThreadPoolExecutor(4) as pool:
            self.assertEqual(sum(pool.map(write, range(4))), 1)
        self.assertEqual(
            view(self.store, None)["layouts"]["flow"]["layout"], self.layout
        )

    def test_invalid_layout(self):
        for key, bad in [
            ("positions", {"a": {"x": 1, "y": 1e100}}),
            ("viewport", {"x": True, "y": 0, "zoom": 1}),
            ("viewport", {"x": 0, "y": float("nan"), "zoom": 1}),
            ("links", [dict(self.layout["links"][0], target=[])]),
            ("links", [dict(self.layout["links"][0], draft=False)]),
            ("links", self.layout["links"] + [dict(self.layout["links"][0], id="l-2")]),
            ("groups", [dict(self.layout["groups"][0], members=["pcb", {}])]),
            (
                "groups",
                self.layout["groups"] + [dict(self.layout["groups"][0], id="g-2")],
            ),
            ("notes", [{"id": "n-1", "title": " "}]),
            ("approval", "passed"),
        ]:
            with self.subTest(key=key), self.assertRaises(ValueError):
                validate_layout(dict(self.layout, **{key: bad}))

    def test_stale_board_and_unrelated_assembly_are_not_shown(self):
        pcb = {
            "pcb_uuid": "abc",
            "source_files_sha256": {"pcb_native": "v1"},
            "status": "pcb_connectivity_checks_passed",
            "pcb_test_version": "0.1",
            "native_consistency": {
                "networks": {"EN": ["J1.1", "U1.3"]},
                "physical_pads": 2,
                "outline_mm": [5, 6],
            },
        }
        basis = {
            "pcb_uuid": "abc",
            "source_files_sha256": {"pcb_native": "v2"},
            "nets": pcb["native_consistency"]["networks"],
            "parts": {"U1": {"lcsc": "C2913201"}},
        }

        def row(key, doc):
            path = self.root / (key + ".json")
            path.write_text(json.dumps(doc), encoding="utf-8")
            return {"id": key, "status": "completed", "evidence": [{"path": path.name}]}

        active = row("pcb", pcb)

        def project():
            return board(
                {
                    "stages": [
                        active,
                        dict(row("assembly", {"basis": basis}), assembly={"parts": 1}),
                    ]
                },
                self.root,
            )

        self.assertEqual(project()["parts"], {})
        basis.update(source_files_sha256=pcb["source_files_sha256"])
        self.assertEqual(project()["parts"], basis["parts"])
        basis["nets"] = {}
        self.assertEqual(project()["parts"], {})
        active["status"] = "stale"
        self.assertIsNone(project())

    def test_http_layout_does_not_change_revision_or_approve(self):
        before = deepcopy(self.store.view())
        with server(self.root, 0) as httpd:
            thread = threading.Thread(target=httpd.serve_forever, daemon=True)
            thread.start()
            conn = HTTPConnection("127.0.0.1", httpd.server_port, timeout=10)

            def request(path, body=None, headers=None):
                conn.request(
                    "GET" if body is None else "POST", path, body, headers or {}
                )
                resp = conn.getresponse()
                return resp.status, resp.read()

            try:
                token = re.search(
                    rb'name="workflow-token" content="([^"]+)"', request("/")[1]
                )[1].decode()
                headers = {
                    "Origin": f"http://127.0.0.1:{httpd.server_port}",
                    "X-Workflow-Token": token,
                }

                def post(**changes):
                    return request(
                        "/api/layout", json.dumps(dict(self.body, **changes)), headers
                    )[0]

                self.assertEqual(request("/api/layout", json.dumps(self.body))[0], 403)
                self.assertEqual(post(mode="../"), 400)
                self.assertEqual(post(), 200)
                self.assertEqual(post(), 409)
                self.assertEqual(self.store.view(), before)
                self.store.change(
                    {
                        "base_revision": 1,
                        "stage": "circuit",
                        "areas": ["pins"],
                        "configuration": None,
                        "note": "复核",
                    }
                )
                self.assertEqual(post(serial=1), 409)
                old = json.loads(request("/api/studio?revision=1")[1])
                self.assertEqual(old["layouts"]["flow"]["layout"], self.layout)
                self.assertEqual(old["layouts"]["hardware"]["serial"], 0)
                new = json.loads(request("/api/studio")[1])
                self.assertIsNone(new["board"])
                self.assertEqual(
                    new["state"]["event"]["execution"], "pending_host_execution"
                )
                self.assertIsNone(new["layouts"]["flow"]["layout"])
            finally:
                conn.close()
                httpd.shutdown()
                thread.join()
