"""Bind the test-only revision to both parents, both diff histories and the tool producer."""
from pathlib import Path
import hashlib
import json
import subprocess

m=json.loads(Path('matrix-final.json').read_text())
def git(*args):
    return subprocess.check_output(['git','-C','src',*args])
def sha(data):
    return hashlib.sha256(data).hexdigest()
first=json.loads(Path('matrix.json').read_text())['head']
git('checkout','--detach',first)
git('apply','--index','../round2.diff')
tree=git('write-tree','--missing-ok').decode().strip()
head=git('hash-object','-w','-t','commit','../round2.commit').decode().strip()
assert head==m['head'] and tree==git('rev-parse',head+'^{tree}').decode().strip()
assert git('rev-parse',head+'^').decode().strip()==first
opts=['--binary','--full-index','--no-renames','--no-color','--no-ext-diff','--no-textconv']
for base,wanted in [(m['base'],m['full_diff_sha256']),(m['start'],m['increment_sha256']),(first,m['round2_sha256'])]:
    assert sha(git('diff',*opts,base,head))==wanted
paths=git('diff','--name-only',first,head).decode().splitlines()
assert paths and all(p.startswith('llvm/test/CodeGen/AMDGPU/') for p in paths), paths
git('checkout','--detach',head)
assert not git('status','--porcelain','--untracked-files=no')
summary=dict(head=head,tree=tree,producer=first,producer_tree=git('rev-parse',first+'^{tree}').decode().strip(),
             changed_paths=paths,diff_sha256={k:m[k] for k in ['full_diff_sha256','increment_sha256','round2_sha256']})
Path('results/final-source.json').write_text(json.dumps(summary,indent=2)+'\n')
git('checkout','--detach',m['base'])
