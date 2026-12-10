import hashlib
import json
import os
from pathlib import Path
import shlex
import subprocess
import sys

arm, commit = sys.argv[1:]
matrix = json.loads(Path('matrix-final.json').read_text())
assert arm in ('baseline', 'patched')
assert commit == matrix['base' if arm == 'baseline' else 'head']
src = Path('src')
new_tests = ('smrd-unaligned-offset-parts.ll', 'smrd-widened-f16-offset.ll')
assert subprocess.check_output(['git', '-C', src, 'rev-parse', 'HEAD'], text=True).strip() == commit
assert not subprocess.check_output(['git', '-C', src, 'status', '--porcelain', '--untracked-files=no'])
logs = Path('results') / arm
logs.mkdir()
tools = Path('build/bin').resolve()
env = {**os.environ, 'PATH': str(tools) + ':' + os.environ['PATH']}
assert subprocess.check_output([tools / 'llvm-config', '--assertion-mode'], text=True).strip() == 'ON'


def digest(path):
    with Path(path).open('rb') as f:
        return hashlib.file_digest(f, 'sha256').hexdigest()


identity = {tool: {'sha256': digest(tools / tool),
                   'version': subprocess.check_output([tools / tool, '--version'], text=True)}
            for tool in ('llc', 'FileCheck', 'llvm-config')}
identity.update(source=commit, tree=subprocess.check_output(
    ['git', '-C', src, 'rev-parse', 'HEAD^{tree}'], text=True).strip(),
    assertions='ON', full_diff_sha256=matrix['full_diff_sha256'],
    increment_sha256=matrix['increment_sha256'])
(logs / 'identity.json').write_text(json.dumps(identity, indent=2) + '\n')
summary = []
for entry in matrix['entries']:
    name = entry['name']
    if name == 'GlobalISel/inst-select-load-smrd.mir' and entry['commit'] != commit:
        continue
    if 'controller_path' in entry:
        fixture = Path(entry['controller_path'])
    else:
        relative = 'llvm/test/CodeGen/AMDGPU/' + name
        fixture = src / relative
        if name in new_tests and arm == 'baseline':
            fixture = logs / name
            fixture.write_bytes(subprocess.check_output(['git', '-C', src, 'show',
                                                        matrix['head'] + ':' + relative]))
        assert subprocess.check_output(['git', 'hash-object', fixture], text=True).strip() == entry['git_blob']
    assert digest(fixture) == entry['sha256'], name
    for n, run in enumerate(entry['runs'], 1):
        left, right = run.replace('%s', shlex.quote(str(fixture))).split('| FileCheck ', 1)
        stem = name.replace('/', '_') + '-' + str(n)
        asm = logs / (stem + '.out')
        with asm.open('wb') as stdout, (logs / (stem + '.err')).open('wb') as stderr:
            llc = subprocess.run(['bash', '-c', left], env=env, stdout=stdout, stderr=stderr, timeout=300)
        with asm.open('rb') as stdin, (logs / (stem + '.check')).open('wb') as stderr:
            ck = subprocess.run([tools / 'FileCheck', *shlex.split(right)],
                                stdin=stdin, stderr=stderr, timeout=60)
        expected_negative = arm == 'baseline' and (
            name == new_tests[0] or (name == new_tests[1] and n != 8))
        summary.append(dict(name=name, run=run, log=stem, llc=llc.returncode, check=ck.returncode,
                            expected_check=1 if expected_negative else 0,
                            input_sha256=entry['sha256'], output_sha256=digest(asm)))
(logs / 'results.json').write_text(json.dumps(summary, indent=2) + '\n')
assert len(summary) == 84
print(arm, len(summary), 'directives;', sum(r['llc'] == 0 for r in summary), 'llc successes;',
      sum(r['check'] == 0 for r in summary), 'FileCheck successes')
