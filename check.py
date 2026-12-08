import hashlib
import json
import os
from pathlib import Path
import shlex
import subprocess
import sys

arm, commit = sys.argv[1:]
matrix = json.loads(Path('matrix.json').read_text())
assert commit == matrix['base' if arm == 'baseline' else 'head']
src = Path('src')
assert subprocess.check_output(['git', '-C', src, 'rev-parse', 'HEAD'], text=True).strip() == commit
logs = Path('results') / arm
logs.mkdir(parents=True)
tools = Path('build/bin').resolve()
assert subprocess.check_output([tools / 'llvm-config', '--assertion-mode'], text=True).strip() == 'ON'
env = {**os.environ, 'PATH': str(tools) + ':' + os.environ['PATH']}
summary = []
for entry in matrix['entries']:
    name = entry['name']
    if name.endswith('inst-select-load-smrd.mir') and entry['commit'] != commit:
        continue
    relative = 'llvm/test/CodeGen/AMDGPU/' + name
    fixture = src / relative
    if not fixture.exists():
        assert arm == 'baseline' and name in ('smrd-unaligned-offset-parts.ll', 'smrd-widened-f16-offset.ll')
        fixture = logs / name
        fixture.write_bytes(subprocess.check_output(['git', '-C', src, 'show', matrix['head'] + ':' + relative]))
    assert hashlib.sha256(fixture.read_bytes()).hexdigest() == entry['sha256'], name
    for n, run in enumerate(entry['runs']):
        left, right = run.replace('%s', shlex.quote(str(fixture))).split('| FileCheck ', 1)
        stem = name.replace('/', '_') + '-' + str(n+1)
        asm = logs / (stem + '.out')
        with asm.open('wb') as stdout, (logs / (stem + '.err')).open('wb') as stderr:
            llc = subprocess.run(['bash', '-c', left], env=env, stdout=stdout, stderr=stderr, timeout=300)
        with asm.open('rb') as stdin, (logs / (stem + '.check')).open('wb') as stderr:
            check = subprocess.run(['FileCheck'] + shlex.split(right), env=env, stdin=stdin, stderr=stderr)
        summary.append(dict(name=name, run=run, log=stem, llc=llc.returncode, check=check.returncode))
(logs / 'results.json').write_text(json.dumps(summary, indent=2))
assert len(summary) == 82
