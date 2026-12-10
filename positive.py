"""Find the smallest IR proof that retains both intended SGPR+immediate positives."""
import hashlib,json,re,subprocess
from pathlib import Path
out=Path('results')
out.mkdir()
source=Path('controls/original-offset.ll').read_text()
expected=Path('controls/original-offset.sha256').read_text().strip()
assert hashlib.sha256(source.encode()).hexdigest()==expected
before='  %v1 = getelementptr i8, ptr addrspace(4) %base, i64 16\n  %v2 = zext i32 %offset to i64\n  %v3 = getelementptr i8, ptr addrspace(4) %v1, i64 %v2'
assert source.count(before)==2
old=before.replace('  %v2 = zext i32 %offset to i64','  %aligned = shl i32 %offset, 2\n  %v2 = zext i32 %aligned to i64')
reordered='  %aligned = shl i32 %offset, 2\n  %v2 = zext i32 %aligned to i64\n  %v1 = getelementptr inbounds i8, ptr addrspace(4) %base, i64 %v2\n  %v3 = getelementptr inbounds i8, ptr addrspace(4) %v1, i64 16'
shapes={'shift':old,'shift-gep-order':reordered,'nuw-shift':old.replace('shl i32','shl nuw i32')}
results=[]
for arm in ['baseline','patched']:
    tools=Path('bin')/arm
    llc=tools/'llc'
    sha=hashlib.sha256(llc.read_bytes()).hexdigest()
    assert sha=={'baseline':'576a6bb2865f125395597f6ac63eb07f0c52dc0b958fd54fbbe2a4c9f07d54dd','patched':'ac13828e4d63495d38863c222945b395c1510b80ea5d801facf3659d508fd2ba'}[arm]
    for name,body in shapes.items():
        fixture=out/(name+'.ll')
        fixture.write_text(source.replace(before,body))
        for selector,prefix in [('0','SDAG'),('1','GISEL')]:
            path=out/(arm+'-'+name+'-'+prefix+'.mir')
            cmd=[str(llc),'-mtriple=amdgpu9.00','-global-isel='+selector,'-stop-after=finalize-isel','-o','-',str(fixture)]
            with path.open('wb') as f:subprocess.run(cmd,stdout=f,check=True)
            code=path.read_text()
            defs={}
            for n in ['test_sgpr_plus_imm_offset','test_sgpr_plus_imm_offset_x2']:
                section=re.search('^name:[ ]*'+n+r'\s*\n.*?^body:\s*\|[^\n]*\n(.*?)^\.\.\.',code,re.M|re.S)[1]
                defs[n]=next(l.strip() for l in section.splitlines() if 'S_LOAD_DWORD' in l)
            with path.open('rb') as data,(out/(path.stem+'.check')).open('wb') as err:
                ck=subprocess.run([tools/'FileCheck','controls/llpc.check','--check-prefixes=GCN,'+prefix],stdin=data,stderr=err)
            results.append(dict(arm=arm,selector=prefix,shape=name,compiler=sha,command=cmd,loads=defs,llpc_check=ck.returncode,output_sha256=hashlib.sha256(path.read_bytes()).hexdigest()))
(out/'results.json').write_text(json.dumps(results,indent=2)+'\n')
print([(r['arm'],r['shape'],r['selector'],list(r['loads'].values())[0],r['llpc_check']) for r in results],flush=True)
assert any(all('SGPR_IMM' in v for a in results if a['arm']=='patched' and a['shape']==n for v in a['loads'].values()) for n in shapes)
