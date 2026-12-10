"""Check each generated function independently against both emitted assemblies."""
import json
import re
import shlex
import subprocess
import sys
from pathlib import Path

arm = sys.argv[1]
logs = Path('results') / arm
rows = json.loads((logs / 'results.json').read_text())
out = logs / 'functions'
out.mkdir()
cases = []
regressions = {'unaligned_soffset_and_imm', 'unknown_soffset', 'unaligned_imm'}
for row in rows:
    if row['name'] not in ('smrd-unaligned-offset-parts.ll', 'smrd-widened-f16-offset.ll'):
        continue
    fixture = (logs if arm == 'baseline' else Path('src/llvm/test/CodeGen/AMDGPU')) / row['name']
    asm = logs / (row['log'] + '.out')
    flags = [arg for arg in shlex.split(row['run'].split('| FileCheck ')[1]) if arg != '%s']
    for match in re.finditer(r'^define [^\n]*?@([\w.]+)\([^\n]*\n(.*?)^}', fixture.read_text(), re.M | re.S):
        name = match[1]
        checks = out / (name + '.checks')
        checks.write_text(match[2])
        directives = set(re.findall(r'^; ([\w-]+?)-LABEL: ' + re.escape(name) + ':$', match[2], re.M))
        active = {p for f in flags for p in f.split('=', 1)[1].split(',')}
        assert directives & active, (name, flags)
        expected_negative = arm == 'baseline' and (name in regressions or
            (name == 'widen_f16_load_with_unaligned_imm_offset' and row['expected_check'] == 1))
        fn = re.search(r'^' + re.escape(name) + r':[^\n]*\n(.*?)^\.Lfunc_end', asm.read_text(), re.M | re.S)
        assert fn, (name, row['log'])
        with (out / (row['log'] + '-' + name + '.err')).open('wb') as err:
            ck = subprocess.run(['build/bin/FileCheck', *flags, '--allow-unused-prefixes', checks],
                                input=fn[0].encode(), stderr=err, timeout=60)
        loads = re.findall(r'^\s*(s_(?:buffer_)?load_\w+ [^\n]+)', fn[1], re.M)
        cases.append(dict(arm=arm, run=row['log'], function=name, check=ck.returncode,
                          expected_check=1 if expected_negative else 0,
                          data_load=loads[-1] if loads else None))
(out / 'results.json').write_text(json.dumps(cases, indent=2) + '\n')
assert len(cases) == 56
