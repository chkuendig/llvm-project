import collections
import hashlib
import json
from pathlib import Path
import subprocess
import sys

def read(path):
    return json.loads(Path(path).read_text())
def digest(path):
    with Path(path).open('rb') as f: return hashlib.file_digest(f,'sha256').hexdigest()
def git(*args):
    return subprocess.check_output(['git','-C','src',*args],text=True).strip()
m=read('matrix-final.json')
cfg=read('diagnosis/patched-config/identity.json')
assert cfg['source']==read('results/final-source.json')['producer']
if sys.argv[1]=='restore':
    bins={n:digest(Path('build/bin')/n) for n in cfg['used_sha256']}
    assert bins==cfg['used_sha256']
    for n,src in [('llvm-lit','build/bin/llvm-lit'),('lit.site.cfg.py','build/test/lit.site.cfg.py')]:
        assert digest(src)==digest(Path('diagnosis/patched-config')/n)
    sub=Path('results/tool-transfer.json')
    sub.write_text(json.dumps(dict(producer=cfg['source'],consumer=m['head'],binaries=bins,
        lit_driver=digest('build/bin/llvm-lit'),site=digest('build/test/lit.site.cfg.py'),
        targets=subprocess.check_output(['build/bin/llvm-config','--targets-built'],text=True).strip(),
        assertions=subprocess.check_output(['build/bin/llvm-config','--assertion-mode'],text=True).strip()),indent=2)+'\n')
    sys.exit()
assert git('rev-parse','HEAD')==m['head'] and not git('status','--porcelain','--untracked-files=no')
a,b=map(read,['diagnosis/patched-lit/summary.json','results/final-lit/summary.json'])
assert a['discovery']==b['discovery'] and a['unsupported']==b['unsupported']
def names(path):
    return {l.strip() for l in Path(path).read_text().splitlines() if l.strip().startswith('LLVM :: ')}
assert names('diagnosis/patched-lit/show-tests.txt')==names('results/final-lit/show-tests.txt')
def features(path):
    return {k.strip() for l in Path(path).read_text().splitlines() if 'Available Features:' in l for k in l.split('Available Features:',1)[1].strip().split()}
features_a,features_b=map(features,['diagnosis/patched-lit/show-suites.txt','results/final-lit/show-suites.txt'])
assert features_a==features_b and {'asserts','amdgpu-registered-target'}<=features_b, (features_a,features_b)
reported={}
for arm in ['baseline','patched']:
    old_identity=read(f'diagnosis/{arm}-config/identity.json')['used_sha256']
    new_identity=read(f'results/{arm}/identity.json')
    assert all(new_identity[t]['sha256']==old_identity[t] for t in ('llc','FileCheck','llvm-config'))
    rows=read(f'results/{arm}/results.json')
    fns=read(f'results/{arm}/functions/results.json')
    bad=[r['log'] for r in rows if r['llc'] or r['check']!=r['expected_check']]
    bad += [r['function'] for r in fns if not r['data_load'] or r['check']!=r['expected_check']]
    assert not bad,bad
    reported[arm]=dict(llc=len(rows),checks_pass=sum(r['check']==0 for r in rows),
                       checks_expected_negative=sum(r['check']==1 for r in rows),
                       function_checks=len(fns),function_pass=sum(r['check']==0 for r in fns))
expected=set(read('expected-final-unexpected.json'))
assert set(b['unexpected'])==expected, b['unexpected']
Path('results/validation.json').write_text(json.dumps(dict(
    source=m['head'],tree=git('rev-parse','HEAD^{tree}'),full_suite=b['counts'],
    discovery=b['discovery'],unexpected=b['unexpected'],available_features=sorted(features_b),
    focused=reported), indent=2)+'\n')
print(b['counts'],reported)
