"""Expose F7's scale-failure, AS6 and wide-load cases without extending PR scope."""
import hashlib
import json
from pathlib import Path
import re
import subprocess
import sys

arm=sys.argv[1]
dest=Path('results') / (arm+'-f7')
dest.mkdir()
m=json.loads(Path('matrix-final.json').read_text())
endtoend='llvm/test/CodeGen/AMDGPU/smrd-unaligned-offset-parts.ll'
fixture=dest/'final-unaligned.ll'
fixture.write_bytes(subprocess.check_output(['git','-C','src','show',m['head']+':'+endtoend]))
cases=[('gfx1250',fixture,'amdgpu12.50',['unknown_soffset','unaligned_soffset_and_imm','aligned_soffset_and_imm']),
       ('as6-wide',Path('controls/constant32-wide.ll'),'amdgpu9.00-amd-amdpal',['constant32_unknown','wide_unknown'])]
records=[]
for tag,src,triple,functions in cases:
    for selector in ['0','1']:
        stem=dest/(tag+'-'+selector)
        cmd=['build/bin/llc','-mtriple='+triple,'-global-isel='+selector,
             *(['-global-isel-abort=1'] if selector=='1' else []),str(src),'-o','-']
        with Path(str(stem)+'.err').open('wb') as err:
            data=subprocess.check_output(cmd,stderr=err)
        Path(str(stem)+'.s').write_bytes(data)
        for name in functions:
            body=re.search('^'+name+r':[^\n]*\n(.*?)^\.Lfunc_end',data.decode(),re.M|re.S)
            assert body, (name,cmd)
            lines=[s.strip() for s in body[1].splitlines() if s.startswith('\t')]
            loads=[s for s in lines if re.match(r's_load_(?:b32|b64|dwordx2|dword) ',s)]
            records.append(dict(name=name,selector=selector,command=cmd,sha256=hashlib.sha256(src.read_bytes()).hexdigest(),
                                source=m['base' if arm=='baseline' else 'head'],instructions=lines,scalar_loads=loads))
(dest/'records.json').write_text(json.dumps(records,indent=2)+'\n')
