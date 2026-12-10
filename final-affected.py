"""Re-run each ordinary llc/FileCheck RUN in the affected files with its final input."""
import hashlib
import json
import os
from pathlib import Path
import re
import shlex
import shutil
import subprocess

tools=Path('build/bin').resolve()
env={**os.environ,'PATH':str(tools)+':'+os.environ['PATH']}
out=Path('results/final-affected')
out.mkdir()
old=Path('diagnosis/patched-diagnosis')
affected=json.loads(Path('diagnosis/patched-lit/summary.json').read_text())['unexpected']
known=set(json.loads(Path('expected-final-unexpected.json').read_text()))
rows=[]
def digest(data):return hashlib.sha256(data).hexdigest()
def normalize(data):
    # The aligned preflight file had a temporary basename. Module IDs and file paths
    # carry no selection information; preserve the remaining bytes.
    return re.sub(rb'(?m)^((?:  )?; ModuleID = |(?:  )?source_filename = |\s*\.file\s+).+$',rb'\1<input>',data)
for name in affected:
    src=Path('src/llvm/test/CodeGen/AMDGPU')/name
    data=src.read_bytes()
    logdir=out/name.replace('/','__')
    logdir.mkdir()
    runs=re.findall(r'^[;#/]\s*RUN:\s*(.+)$',data.decode(),re.M)
    previous=old/logdir.name
    for i,run in enumerate(runs,1):
        if not run.startswith('llc ') or '| FileCheck ' not in run or any(x in run for x in ['%t','%{','\\']):
            rows.append(dict(name=name,run=i,native_lit_only=True,command=run))
            continue
        cmd,check=run.replace('%s',shlex.quote(str(src.resolve()))).split('| FileCheck ',1)
        asm=logdir/(str(i)+'.out')
        with asm.open('wb') as outasm,(logdir/(str(i)+'.stderr')).open('wb') as err:
            lc=subprocess.run(['bash','-o','pipefail','-c',cmd],env=env,stdout=outasm,stderr=err,timeout=300)
        with asm.open('rb') as f,(logdir/(str(i)+'.check')).open('wb') as err:
            ck=subprocess.run(['bash','-o','pipefail','-c','FileCheck '+check],env=env,stdin=f,stdout=err,stderr=err,timeout=60)
        oldprobe='shift' if name=='amdgcn-load-offset-from-reg.ll' else 'run'
        prior=(Path('positive')/('patched-shift-'+('SDAG' if i==1 else 'GISEL')+'.mir') if oldprobe=='shift' else previous/(str(i)+'-run.out'))
        same=None if not prior.is_file() else normalize(prior.read_bytes())==normalize(asm.read_bytes())
        rows.append(dict(name=name,run=i,command=run,llc=lc.returncode,check=ck.returncode,
                         file_sha256=digest(data),result_sha256=digest(asm.read_bytes()),
                         diagnosis_probe=oldprobe,same_normalized_output=same))
(out/'results.json').write_text(json.dumps(rows,indent=2)+'\n')
unexpected=[r for r in rows if 'llc' in r and r['name'] not in known and (r['llc'] or r['check'])]
assert not unexpected, unexpected
