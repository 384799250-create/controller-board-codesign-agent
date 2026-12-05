"""Normalize known sparse PCB configuration records from JLCEDA 4.1.126.

Only use on closed, local project copies. This is a version-bound project
compatibility repair, not a patch to the EDA application or a general validator.
"""

import argparse
import hashlib
import json
from pathlib import Path


SUPPORTED_CLIENT = "4.1.126.e878aa07"
SUPPORTED_EDIT_VERSION = "4.1.126"
KNOWN_COLOR_OVERRIDES = {"DRC", "PROHIBITEDREGION", "BOARDSHAPE", "PARTITION"}


def normalize(data: bytes, *, client_version: str, preference_config: str):
    if client_version != SUPPORTED_CLIENT:
        raise ValueError("Unsupported client version; revalidate the repair before use")
    if not isinstance(preference_config, str):
        raise ValueError("An explicit preference source string is required")
    bom = b"\xef\xbb\xbf" if data.startswith(b"\xef\xbb\xbf") else b""
    rows = data[len(bom):].decode("utf-8").splitlines(keepends=True)
    records = []
    current_doc = None
    doc_versions = {}
    displays = {}
    for index, row in enumerate(rows):
        header_text, delimiter, tail = row.partition("||")
        if not delimiter:
            if row.strip():
                raise ValueError(f"Missing record delimiter at line {index + 1}")
            continue
        body = tail.rstrip("\r\n")
        header = json.loads(header_text)
        # BLOB and tombstone records can have non-JSON or empty payloads.
        # Their bytes are retained without interpreting unrelated formats.
        if header.get("type") not in ("DOCHEAD", "PRIMITIVE", "PREFERENCE"):
            continue
        payload = json.loads(body.removesuffix("|"))
        if header.get("type") == "DOCHEAD":
            current_doc = (payload.get("docType"), payload.get("uuid"))
            doc_versions[current_doc] = payload.get("editVersion")
        records.append((index, header_text, header, payload, current_doc))
        if current_doc and current_doc[0] == "PCB" and header.get("type") == "PRIMITIVE":
            key = tuple(json.loads(header["id"]))
            if isinstance(payload.get("display"), bool):
                displays[(current_doc, key)] = payload["display"]

    if not any(doc and doc[0] == "PCB" for doc in doc_versions):
        raise ValueError("No PCB document found")
    for doc, version in doc_versions.items():
        if doc and doc[0] == "PCB" and version != SUPPORTED_EDIT_VERSION:
            raise ValueError("Unsupported PCB editVersion; no output produced")

    changes = []
    for index, header_text, header, payload, doc in records:
        if not doc or doc[0] != "PCB":
            continue
        addition = None
        source = None
        if header.get("type") == "PREFERENCE" and header.get("id") == "PREFERENCE":
            if "preferenceConfig" not in payload:
                if not payload:
                    raise ValueError("Refusing to modify an empty preference tombstone")
                addition = ("preferenceConfig", preference_config)
                source = "explicit caller-supplied preference source"
        elif header.get("type") == "PRIMITIVE" and "display" not in payload:
            key = tuple(json.loads(header["id"]))
            if (len(key) != 3 or key[0] != "PRIMITIVE" or key[1] not in KNOWN_COLOR_OVERRIDES
                    or key[2] != 0 or set(payload) != {"color"}):
                raise ValueError("Unrecognized sparse display record; refusing to guess")
            source_key = key[:2]
            if (doc, source_key) not in displays:
                source_key = ("PRIMITIVE", "ALL", 0)
            if (doc, source_key) not in displays:
                raise ValueError("No existing display default; refusing to guess")
            addition = ("display", displays[(doc, source_key)])
            source = list(source_key)
        if addition is None:
            continue
        field, value = addition
        modified = dict(payload)
        modified[field] = value
        # Every other record and the existing header/ticket remain byte-identical.
        newline = "\r\n" if rows[index].endswith("\r\n") else "\n" if rows[index].endswith("\n") else ""
        terminator = "|" if rows[index].rstrip("\r\n").endswith("|") else ""
        rows[index] = header_text + "||" + json.dumps(modified, ensure_ascii=False, separators=(",", ":")) + terminator + newline
        changes.append({"line": index + 1, "document": doc[1], "id": header["id"],
                        "field": field, "value": value, "source": source})
    output = bom + "".join(rows).encode("utf-8")
    audit = {"client_version": client_version,
             "input_sha256": hashlib.sha256(data).hexdigest(),
             "output_sha256": hashlib.sha256(output).hexdigest(),
             "change_count": len(changes), "changes": changes}
    return output, audit


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--client-version", required=True)
    parser.add_argument("--preference-config", required=True,
                        help="Existing named preference source, or empty string for an explicitly unnamed source")
    args = parser.parse_args()
    audit_path = args.output.with_name(args.output.name + ".repair.json")
    if args.input.resolve() == args.output.resolve():
        parser.error("In-place editing is not supported; choose a fresh project copy")
    if args.output.exists() or audit_path.exists():
        parser.error("Output or audit already exists; refusing to overwrite")
    try:
        result, audit = normalize(args.input.read_bytes(), client_version=args.client_version,
                                  preference_config=args.preference_config)
        args.output.parent.mkdir(parents=True, exist_ok=True)
        with args.output.open("xb") as handle:
            handle.write(result)
        with audit_path.open("x", encoding="utf-8") as handle:
            json.dump(audit, handle, ensure_ascii=False, indent=2)
            handle.write("\n")
    except (ValueError, OSError) as error:
        parser.exit(1, f"Repair failed: {error}\n")
    print(json.dumps(audit, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
