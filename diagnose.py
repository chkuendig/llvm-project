"""Retain all executable llc RUN outputs for the failed files, and isolated regeneration suggestions."""
import json
import os
from pathlib import Path
import re
import shlex
import shutil
import subprocess
import sys

arm=sys.argv[1]
out=Path('results')/(arm+'-diagnosis')
out.mkdir()
root=Path('src/llvm/test/CodeGen/AMDGPU')
tools=Path('build/bin').resolve()
env={**os.environ,'PATH':str(tools)+':'+os.environ['PATH']}
names=json.loads(Path('results/patched-lit/summary.json').read_text())['unexpected']
named='amdgcn-load-offset-from-reg.ll'
rows=[]
for name in sorted(set([*names,named])):
    src=root/name
    dest=out/name.replace('/','__')
    dest.mkdir()
    shutil.copy2(src,dest/('original'+src.suffix))
    if name==named:
        aligned=dest/'aligned.ll'
        prev='  %v2 = zext i32 %offset to i64'
        assert src.read_text().count(prev)==2
        aligned.write_text(src.read_text().replace(prev,'  %aligned = and i32 %offset, -4\n  %v2 = zext i32 %aligned to i64'))
    runs=re.findall(r'^[;#/]\s*RUN:\s*(.+)$',src.read_text(),re.M)
    for i,run in enumerate(runs,1):
        if not run.startswith('llc ') or '| FileCheck ' not in run:
            rows.append(dict(name=name,run=i,skipped=run))
            continue
        cmd,ck=run.replace('%s',shlex.quote(str(src.resolve()))).split('| FileCheck ',1)
        # Baseline/patch probes in the ordinary full assembler pipeline as well as post-isel MIR.
        for kind,command in [('run',cmd), *([('assembly',cmd.replace('-stop-after=finalize-isel',''))] if name==named else []),
                             *([('aligned-mir',cmd.replace(str(src.resolve()),str(aligned.resolve())))] if name==named else [])]:
            if any(s in command for s in ('%t','%{','\\')):
                rows.append(dict(name=name,run=i,skipped=command))
                continue
            stem=dest/(str(i)+'-'+kind)
            asm=Path(str(stem)+'.out')
            with asm.open('wb') as f, Path(str(stem)+'.err').open('wb') as e:
                rc=subprocess.run(['bash','-o','pipefail','-c',command],env=env,stdout=f,stderr=e,timeout=300).returncode
            check=None
            if kind=='run':
                with asm.open('rb') as f,Path(str(stem)+'.check').open('wb') as e:
                    check=subprocess.run(['bash','-o','pipefail','-c','FileCheck '+ck],env=env,stdin=f,stdout=e,stderr=e).returncode
            rows.append(dict(name=name,run=i,kind=kind,llc=rc,check=check,command=command,check_args=ck))
    if arm=='patched':
        first=src.read_text().splitlines()[0]
        match=re.search(r'utils/(update_(?:llc|mir)_test_checks\.py)',first)
        if match:
            tmp=dest/'generated'/src.name
            tmp.parent.mkdir()
            shutil.copy2(src,tmp)
            cmd=[sys.executable,str(Path('src/llvm/utils')/match[1]),'--llc-binary',str(tools/'llc'),str(tmp)]
            with (dest/'generation.log').open('wb') as f:
                rc=subprocess.run(cmd,env=env,stdout=f,stderr=subprocess.STDOUT,timeout=900).returncode
            rows.append(dict(name=name,generation=rc,command=cmd))
(out/'commands.json').write_text(json.dumps(rows,indent=2)+'\n')
