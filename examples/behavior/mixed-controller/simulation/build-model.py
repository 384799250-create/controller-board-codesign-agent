"""Compile a project-local custom chip using an explicitly located WASI SDK.

Does not download/install tools, replace sources, or publish a model. Uses the
flags of Wokwi's official CLI compiler; new output directories only.
"""
import argparse
import hashlib
import json
from pathlib import Path
import shutil
import subprocess

HERE = Path(__file__).resolve().parent


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--wasi-sdk', type=Path, required=True)
    p.add_argument('--output', type=Path, required=True)
    args = p.parse_args()
    sdk = args.wasi_sdk.resolve(); out = args.output.resolve()
    clang = sdk / 'bin' / ('clang.exe' if (sdk/'bin/clang.exe').exists() else 'clang')
    if not clang.is_file(): raise ValueError('No clang in supplied WASI SDK')
    out.mkdir(parents=True, exist_ok=False)
    target = out / 'uart-fixture.chip.wasm'
    command = [str(clang),'--target=wasm32-wasi','--sysroot='+str(sdk/'share/wasi-sysroot'),
        '-nostartfiles','-Wl,--no-entry','-Wl,--import-memory','-Wl,--export-table',
        '-I'+str(HERE),'-O2','-o',str(target),str(HERE/'uart-fixture.chip.c')]
    result = subprocess.run(command, capture_output=True, encoding='utf-8')
    (out/'compile.stdout.txt').write_text(result.stdout,encoding='utf-8')
    (out/'compile.stderr.txt').write_text(result.stderr,encoding='utf-8')
    record = {'command':command,'exit_code':result.returncode,
        'compiler':subprocess.check_output([str(clang),'--version'],text=True),
        'sdk_version':(sdk/'VERSION').read_text(encoding='utf-8'),
        'source_sha256':{name:hashlib.sha256((HERE/name).read_bytes()).hexdigest()
                         for name in ['uart-fixture.chip.c','uart-fixture.chip.json','wokwi-api.h']},
        'output_sha256':hashlib.sha256(target.read_bytes()).hexdigest() if target.is_file() else None,
        'runtime':'build only; not a Wokwi run or user acceptance'}
    (out/'model-build.json').write_text(json.dumps(record,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    if result.returncode: raise SystemExit(result.returncode)
    shutil.copyfile(HERE/'uart-fixture.chip.json',out/'uart-fixture.chip.json')
    print(json.dumps(record,ensure_ascii=False))


if __name__=='__main__':main()
