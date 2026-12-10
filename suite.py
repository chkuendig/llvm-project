"""Run native llvm-lit discovery and execution. Keep exact results including unsupported cases."""
import collections
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys

arm = sys.argv[1]
root = Path('src/llvm/test/CodeGen/AMDGPU')
out = Path('results') / (arm + '-lit')
out.mkdir(parents=True, exist_ok=True)
lit = [sys.executable, 'build/bin/llvm-lit']
assert subprocess.run(['git','-C','src','diff','--quiet','HEAD','--']).returncode == 0
head = subprocess.check_output(['git','-C','src','rev-parse','HEAD'], text=True).strip()
ls_tree = subprocess.check_output(['git','-C','src','ls-tree','-r',head,'llvm/test/CodeGen/AMDGPU'])
(out/'test-inputs.git-tree').write_bytes(ls_tree)
paths = [root]
if arm == 'baseline':
    paths = [root/n for n in json.loads(Path('results/patched-lit/summary.json').read_text())['unexpected']]
    assert all(p.is_file() for p in paths)
if not paths:
    print('No diagnostic baseline subset to run')
    sys.exit(0)
for flag in ['--show-suites','--show-tests','--show-used-features']:
    with (out / (flag[2:]+'.txt')).open('w') as f:
        subprocess.run([*lit,flag,*paths],stdout=f,stderr=subprocess.STDOUT,check=True)
discovered = [s.strip() for s in (out/'show-tests.txt').read_text().splitlines() if s.strip().startswith('LLVM :: ')]
assert len(discovered) == len(set(discovered)) and discovered
cmd = [*lit,'-j','3','-v','--timeout=300','--order=lexical','-o',str(out/'results.json'),*map(str,paths)]
print(arm,len(discovered),'tests',flush=True)
with (out/'lit.log').open('w') as log:
    run = subprocess.run(cmd,stdout=log,stderr=subprocess.STDOUT)
data = json.loads((out/'results.json').read_text())
rows = data['tests']
assert set(discovered) == {t['name'] for t in rows} and len(rows)==len(discovered)
def relative(row):
    return row['name'].split(' :: CodeGen/AMDGPU/',1)[1]
counts = collections.Counter(t['code'] for t in rows)
unexpected = [relative(t) for t in rows if t['code'] not in ('PASS','XFAIL','UNSUPPORTED')]
unsupported = {relative(t):t.get('output','') for t in rows if t['code']=='UNSUPPORTED'}
summary = dict(source=head, inputs_tree_sha256=hashlib.sha256(ls_tree).hexdigest(),
               discovery=len(discovered),counts=counts,unexpected=sorted(unexpected),
               unsupported=unsupported,returncode=run.returncode,command=cmd,
               elapsed=data.get('elapsed'), environment={k:v for k,v in os.environ.items()
                   if k in ('ImageVersion','ImageOS','RUNNER_OS','RUNNER_ARCH','GITHUB_RUN_ID','GITHUB_SHA')})
(out/'summary.json').write_text(json.dumps(summary,indent=2)+'\n')
print(arm,counts,'unexpected:',sorted(unexpected),flush=True)
