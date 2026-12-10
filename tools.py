"""Build the tools named by AMDGPU RUN lines and by lit's configuration."""
import hashlib
import json
import re
import shutil
import subprocess
import sys
from pathlib import Path

arm = sys.argv[1]
out = Path('results') / (arm + '-config')
out.mkdir(parents=True, exist_ok=True)
root = Path('src/llvm/test/CodeGen/AMDGPU')
cmake_list = Path('src/llvm/test/CMakeLists.txt').read_text()
possible = set(re.findall(r'^  ([\w.-]+)$', cmake_list, re.M))
targets = subprocess.check_output(['ninja', '-C', 'build', '-t', 'targets', 'all'], text=True)
available = {line.split(':', 1)[0] for line in targets.splitlines()}
used = {'FileCheck', 'llc', 'llvm-config', 'llvm-symbolizer', 'llvm-readobj', 'count',
        'split-file', 'not', 'opt', 'llvm-mc', 'llvm-objdump', 'llvm-as', 'llvm-dis'}
tokens = set()
for file in root.rglob('*'):
    if file.is_file():
        for line in file.read_text(errors='replace').splitlines():
            if 'RUN:' in line:
                tokens.update(re.findall(r'(?<![\w-])([\w][\w.-]*)(?![\w-])', line.split('RUN:', 1)[1]))
used.update(tokens & possible & available)
used.update(name for name in tokens & available if name.startswith('llvm-'))
used.update(tokens & {'obj2yaml', 'yaml2obj', 'bugpoint', 'dsymutil', 'verify-uselistorder'})
used = sorted(used)
(out / 'targets.json').write_text(json.dumps(used, indent=2))
print('Suite tool targets:', *used, flush=True)
subprocess.run(['ninja', '-C', 'build', '-j3', *used], check=True)
pin = Path('prior') / arm
expected = {'baseline': '576a6bb2865f125395597f6ac63eb07f0c52dc0b958fd54fbbe2a4c9f07d54dd',
            'patched': 'ac13828e4d63495d38863c222945b395c1510b80ea5d801facf3659d508fd2ba'}
def digest(p):
    with p.open('rb') as f:
        return hashlib.file_digest(f, 'sha256').hexdigest()
assert digest(pin / 'llc') == expected[arm]
assert digest(pin / 'FileCheck') == '98b8e8797d70d5a1539cd9366c45773b64f27c6c04bc775923c28d4f1e0fab07'
built = Path('build/bin')
fresh = {n: digest(built / n) for n in ('llc', 'llvm-config', 'FileCheck')}
for n in fresh:
    shutil.copy2(pin / n, built / n)
assert subprocess.check_output([built/'llvm-config', '--targets-built'], text=True).strip() == 'AMDGPU'
assert subprocess.check_output([built/'llvm-config', '--assertion-mode'], text=True).strip() == 'ON'
def git(arg):
    return subprocess.check_output(['git', '-C', 'src', 'rev-parse', arg], text=True).strip()
identity = dict(source=git('HEAD'), tree=git('HEAD^{tree}'), config='Release AMDGPU assertions ON',
                fresh_sha256=fresh, used_sha256={n:digest(built/n) for n in used},
                prior_three_run=48489818178)
(out/'identity.json').write_text(json.dumps(identity, indent=2)+'\n')
for f in ['build/CMakeCache.txt','build/test/lit.site.cfg.py','build/bin/llvm-lit']:
    shutil.copy2(f, out)
cfg = subprocess.check_output([built/'llvm-config', '--version','--assertion-mode','--targets-built',
                               '--build-mode','--host-target'], text=True)
(out/'llvm-config.txt').write_text(cfg + subprocess.check_output([built/'llc','--version'], text=True))
if arm == 'patched':
    bundle = [str(built/n) for n in used] + ['build/bin/llvm-lit','build/test/lit.site.cfg.py']
    # llvm-lit and site config resolve their source and build roots relative to the runner workspace.
    subprocess.run(['tar','--dereference','-czf','patched-lit-tools.tar.gz',*bundle],check=True)
