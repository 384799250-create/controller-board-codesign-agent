"""Run a pinned EDA recipe with real readback and per-step execution evidence."""

import base64
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import shutil
import subprocess
import time
import uuid

from .planner import build_plan
from .interfaces import verify_uart_export
from .runtime_match import cache_file, load_cache, resolved_plan, store_verified_cache


class EdaError(RuntimeError):
    pass


class Client:
    def __init__(self, executable, evidence):
        self.executable = str(Path(executable).resolve(strict=True))
        self.evidence = evidence
        self.evidence.mkdir(parents=True, exist_ok=True)
        self.counter = 0

    def call(self, name, args, *, timeout=110):
        self.counter += 1
        prefix = self.evidence / f"{self.counter:03d}-{name}"
        command = [self.executable, *args]
        prefix.with_suffix(".command.json").write_text(json.dumps({"command":command,
            "started_at":datetime.now(timezone.utc).isoformat()},ensure_ascii=False,indent=2)+"\n",encoding="utf-8")
        try:
            completed = subprocess.run(command, capture_output=True, timeout=timeout)
        except subprocess.TimeoutExpired as error:
            raise EdaError("CLI process timed out; execution state may be unknown. Do not blindly repeat writes.") from error
        raw = completed.stdout.decode("utf-8-sig", errors="replace")
        prefix.with_suffix(".json").write_text(raw, encoding="utf-8")
        if completed.stderr:
            prefix.with_suffix(".stderr.txt").write_bytes(completed.stderr)
        try:
            response = json.loads(raw)
        except ValueError as error:
            raise EdaError(f"CLI did not return a JSON envelope for {name}; see evidence") from error
        if completed.returncode != 0 or response.get("ok") is not True:
            raise EdaError(f"CLI {name}: " + json.dumps(response.get("error", {}),ensure_ascii=False))
        return response.get("value")

    def invoke(self, name, session, *, code=None, code_file=None, args=None):
        command = ["invoke", "--session", session, "--ext-uuid", "eda", "--timeout", "90000"]
        command.extend(["--code-file", str(code_file).replace("\\", "/")] if code_file else ["--code", code])
        if args is not None:
            command.extend(["--args", json.dumps(args, ensure_ascii=False, separators=(",", ":"))])
        return self.call(name, command)

    def wait(self, session, path):
        deadline = time.monotonic() + 45
        while True:
            ready = self.invoke("wait-project", session,
                code="return await eda.dmt_Project.waitForReady(__CLI__.args.path,5000);", args={"path":path})
            if ready is True:
                return
            if time.monotonic() >= deadline:
                raise EdaError("Project did not become ready during bounded read-only polling")
            time.sleep(0.3)


def _same_nets(actual, expected):
    return set(actual) == set(expected) and all(sorted(actual[key]) == sorted(expected[key]) for key in expected)


def generate(data, executable, output, *, selection=None, cache_dir=None):
    # Complete spec and supported-recipe gates before starting any editor call.
    plan = build_plan(data)
    if selection is not None:
        from .selection import check_selection_for_spec
        check_selection_for_spec(data,selection)
        plan["selection"] = selection
    output = Path(output).resolve()
    output.mkdir(parents=True, exist_ok=False)
    (output / "plan.json").write_text(json.dumps(plan,ensure_ascii=False,indent=2)+"\n",encoding="utf-8")
    snapshot = (json.dumps(data,ensure_ascii=False,indent=2)+"\n").encode("utf-8")
    (output / "input.json").write_bytes(snapshot)
    client = None
    js_root = Path(__file__).with_name("eda")
    sessions = []
    expansion = plan["recipe"] == "devkitc-lm75b-v1"
    if not expansion:
        module_request=plan['module_request']
        cache_path=cache_file(Path(cache_dir) if cache_dir is not None else Path.cwd()/'work/eda-module-cache',module_request,plan['tested_cli'])
    report = {"status":"running", "recipe":plan["recipe"], "input_sha256":hashlib.sha256(snapshot).hexdigest(), "checks":{
        "spec_consistency":"passed", "part_support":"passed_for_recipe", "library_identity":"not_run",
        "runtime_match":"not_run", "eda":"not_run", "schematic_drc":"not_run", "format":"not_run", "reopen":"not_run",
        "pcb":"not_run", "firmware_build":"not_run", "hardware_test":"not_run"}, "limits":plan["limits"]}
    try:
        client = Client(executable, output / "evidence")
        doctor = client.call("doctor-before", ["doctor"])
        if doctor["connected"] and doctor["versionMatch"] is not True:
            raise EdaError("CLI and editor bridge versions differ")
        opened = client.call("open", ["open", "--headless", "true"])
        session = opened["sessionId"]
        sessions.append(session)
        doctor = client.call("doctor", ["doctor"])
        if doctor["bridgeVersion"] != plan["tested_cli"] or doctor["versionMatch"] is not True:
            raise EdaError("Unsupported CLI/editor bridge version; revalidate recipe before upgrading")
        mode = client.call("mode", ["mode", "query"])
        if mode["mode"] not in ("HALF_OFFLINE", "OFFLINE"):
            raise EdaError("Recipe requires a local folder project mode; mode was not changed")
        # Query the installed client's exact method signatures, not online examples.
        methods = {
            "SYS_Environment":["getEditorCurrentVersion"], "SYS_FileSystem":["getProjectsPaths"],
            "LIB_Device":["get","searchByProperties","search"], "LIB_Symbol":["getGeometry"],
            "LIB_Footprint":["getGeometry"],
            "DMT_Project":["createProject","openProject","waitForReady"],
            "DMT_Schematic":["createSchematic","getSchematicInfo"],
            "DMT_EditorControl":["openDocument","waitForDocumentReady"],
            "SCH_SourcePrimitiveComponent":["add","get","updateAttribute"], "SCH_SourcePin":["getGeometry","setNoConnect"],
            "SCH_SourcePrimitiveWire":["add"], "SCH_SourceDocument":["waitForPersistReady"],
            "SCH_SourcePrimitiveText":["add"],
            "SCH_Document":["waitForAllDocsConsistent"], "SCH_Netlist":["getNetlist"], "SCH_Drc":["check"],
            "SCH_ManufactureData":["getNetlistFile","getBomFile","getPngFile"],
        }
        for klass, names in methods.items():
            for method in names:
                client.call("doc-"+klass+"-"+method,["doc","api","--class-name",klass,"--method-name",method])
        for klass in ("ILIB_DevicePropertiesForSearch", "ISCH_SourcePrimitiveComponentAddOptions", "ISCH_SourcePrimitiveComponentUpdateAttributeOptions", "ISCH_SourcePrimitiveWireAddOptions", "ISCH_SourcePinNoConnectOptions", "ISCH_SourcePrimitiveTextAddOptions"):
            client.call("doc-"+klass,["doc","api","--class-name",klass])
        if not expansion:
            cached,cache_state=load_cache(cache_path,module_request,plan['tested_cli'])
            report['cache']={'read':cache_state,'write':'not_run','path':str(cache_path)}
            resolver=output/'evidence/resolve-operation.js'
            resolver.write_text('const request = '+json.dumps(module_request,ensure_ascii=False)+';\nconst cached = '+json.dumps(cached,ensure_ascii=False)+';\n'
                +(js_root/'library.js').read_text(encoding='utf-8')+'\n'+(js_root/'resolve.js').read_text(encoding='utf-8'),encoding='utf-8')
            report['checks']['runtime_match']='failed'
            match=client.invoke('resolve-module',session,code_file=resolver)
            (output/'resolution-report.json').write_text(json.dumps(match,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
            plan=resolved_plan(plan,match)
            report['checks']['runtime_match']='passed'
            report['module_match']=plan['module_match']
            report['cache']['live_validation']=match['audit']['cache']
            (output/'resolved-plan.json').write_text(json.dumps(plan,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
            (output/'module-configuration.json').write_text(json.dumps(plan['module_configuration'],ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
        else:
            report["checks"]["runtime_match"] = "pinned_expansion_no_module_search"
        project_name = "Codesign-" + data["project"]["id"][:40] + "-" + uuid.uuid4().hex[:10]
        operation = output / "evidence/operation.js"
        operation.write_text("const plan = " + json.dumps(plan,ensure_ascii=False) + ";\nconst projectName = "
            + json.dumps(project_name) + ";\n" + (js_root/"library.js").read_text(encoding="utf-8")
            + "\n" + (js_root/"generate.js").read_text(encoding="utf-8"),encoding="utf-8")
        report["checks"].update(library_identity="not_verified", eda="not_verified", schematic_drc="not_verified")
        runtime = client.invoke("generate", session, code_file=operation)
        if runtime["projectName"] != project_name or not _same_nets(runtime["actualNets"],plan["nets"]):
            raise EdaError("Returned project identity or netlist differs from plan")
        if runtime["drc"] or runtime["strictGate"] is not True:
            raise EdaError("Schematic DRC not clean")
        report["checks"].update(library_identity="passed", eda="passed", schematic_drc="passed")
        project_dir = None
        for root in runtime["roots"]:
            candidate = Path(root) / project_name
            if candidate.is_dir():
                project_dir = candidate.resolve()
                if project_dir.parent != Path(root).resolve():
                    raise EdaError("Project path escaped reported project root")
                break
        if project_dir is None:
            raise EdaError("Generated project did not appear on disk under reported roots")
        manifests = list(project_dir.glob("*.eprj3"))
        if len(manifests) != 1:
            raise EdaError("Expected exactly one generated folder-project manifest")
        source = project_dir / "sch" / runtime["schematicName"] / (runtime["pageName"]+".esch2")
        report["checks"]["format"] = "failed"
        fmt = client.call("format", ["format","validate","--file",source.as_posix(),"--max-problems","20"])
        if fmt.get("ok") is not True:
            raise EdaError("Strict file-format validation failed; inspect nested format result")
        report["checks"]["format"] = "passed_with_warnings" if fmt["summary"]["warning"] else "passed"
        report["format_summary"] = fmt["summary"]
        export_dir = output/"exports"
        export_dir.mkdir()
        for key, export in runtime["exports"].items():
            payload = base64.b64decode(export["b64"],validate=True)
            if len(payload) != export["size"] or not payload:
                raise EdaError("Returned export size mismatch")
            suffix = ".csv" if key == "bom" else ".enet" if key == "netlist" else ".zip" if export["name"].endswith(".zip") else ".png"
            (export_dir/(key+suffix)).write_bytes(payload)
        export = json.loads((export_dir / "netlist.enet").read_text(encoding="utf-8-sig"))
        if expansion:
            from .native_revision import verify_export
            from .revise import check_tables
            identities = verify_export(export, plan)
            (export_dir / "bom-utf8.tsv").write_bytes((export_dir / "bom.csv").read_bytes().decode("utf-16").encode("utf-8-sig"))
            check_tables(export_dir, identities)
            report.update(purchased=plan["purchased"], i2c=plan["i2c"], parts=identities)
        else:
            verify_uart_export(plan["uart"], export)
            report["checks"]["uart_export"] = "passed"
        report["output_caption"] = plan["output_caption"]
        client.call("close-generated",["session","close","--session",session,"--destroy","true"])
        sessions.remove(session)
        report["checks"]["reopen"] = "failed"
        reopened = client.call("reopen",["open","--path",manifests[0].as_posix(),"--headless","true"])
        session = reopened["sessionId"]
        sessions.append(session)
        client.wait(session,manifests[0].as_posix())
        verified = client.invoke("verify-reopened",session,code_file=js_root/"reopen.js",args={"pageId":runtime["pageId"]})
        identities = {p["designator"]:(p["lcsc_id"],p["manufacturer_part"]) for p in verified["partIdentities"]}
        expected_identities = {p["designator"]:(p["lcsc_id"],p["expected"]["manufacturer_part"]) for p in plan["parts"]}
        if (not _same_nets(verified["actualNets"],plan["nets"]) or verified["componentCount"] != len(plan["parts"])
                or identities != expected_identities or verified["drc"] or verified["passed"] is not True):
            raise EdaError("Reopened project failed netlist/component/DRC verification")
        report["checks"]["reopen"] = "passed"
        client.call("close-reopened",["session","close","--session",session,"--destroy","true"])
        sessions.remove(session)
        if plan["output_caption"] not in source.read_text(encoding="utf-8-sig"):
            raise EdaError("Saved schematic is missing the planned interface caption")
        if expansion:
            from .native_revision import document
            from .devkit_board import sheet_identity
            sheet_identity(document(source, "SCH_PAGE", runtime["pageId"]), plan)
            report["checks"]["saved_assembly_annotations"] = "passed"
        report["checks"]["saved_output_caption"] = "passed"
        shutil.copytree(project_dir,output/"project")
        report.update(status="schematic_verified",project_path=str(project_dir),manifest=manifests[0].name,
                      page_id=runtime["pageId"],schematic_name=runtime["schematicName"],
                      actual_nets=runtime["actualNets"],unused_pins=runtime["noConnect"],
                      part_count=len(plan["parts"]),cli_version=doctor["bridgeVersion"],mode=mode["mode"])
        if not expansion:
            try:
                store_verified_cache(cache_path,module_request,match['expected'],plan['tested_cli'],report)
                report['cache']['write']='saved_after_verification'
            except OSError as error:
                report['cache'].update(write='failed',error=str(error))
        return report
    except Exception as error:
        report.update(status="failed",error=str(error))
        if isinstance(error, EdaError):
            raise
        raise EdaError(str(error)) from error
    finally:
        cleanup_errors=[]
        for session in sessions:
            try:
                client.call("cleanup-session",["session","close","--session",session,"--destroy","true"])
            except Exception as error:
                cleanup_errors.append(str(error))
        report["session_cleanup"] = "passed" if not cleanup_errors else "failed"
        if cleanup_errors:
            report.update(status="failed",cleanup_errors=cleanup_errors)
        (output/"generation-report.json").write_text(json.dumps(report,ensure_ascii=False,indent=2)+"\n",encoding="utf-8")
        if cleanup_errors:
            raise EdaError("Could not close owned CLI sessions; inspect generation report")
