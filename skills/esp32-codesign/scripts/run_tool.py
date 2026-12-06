"""Invoke bundled or checkout tools without changing the caller's workspace."""

import json
import os
from pathlib import Path
import subprocess
import sys


def runtime_root():
    skill = Path(__file__).resolve().parents[1]
    for candidate in (skill / "runtime", skill.parents[1]):
        if (candidate / "codesign_agent" / "__main__.py").is_file():
            return candidate
    raise FileNotFoundError("Missing codesign_agent runtime; install the complete Skill bundle")


def main():
    try:
        root = runtime_root()
    except FileNotFoundError as error:
        print(str(error), file=sys.stderr)
        return 2
    if sys.argv[1:] == ["locate"]:
        print(json.dumps({"runtime": str(root), "docs": str(root / "docs"),
                          "examples": str(root / "examples")}, ensure_ascii=False, indent=2))
        return 0
    environment = os.environ.copy()
    environment["PYTHONIOENCODING"] = "utf-8"
    # Pin imports to this runtime even if the caller has a same-named module.
    launcher = ("import runpy,sys; sys.path.insert(0,sys.argv.pop(1)); "
                "runpy.run_module('codesign_agent',run_name='__main__')")
    return subprocess.run([sys.executable, "-c", launcher, str(root), *sys.argv[1:]],
                          env=environment).returncode


if __name__ == "__main__":
    raise SystemExit(main())
