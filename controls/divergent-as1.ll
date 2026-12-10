; RUN: llc -mtriple=amdgpu10.30 -global-isel=0 < %s | FileCheck %s
; RUN: llc -mtriple=amdgpu10.30 -global-isel=1 -global-isel-abort=1 < %s | FileCheck %s

; The same align 4 promise describes the total address. Here lane ID
; participates in the GEP, making the ordinary AS1 load divergent.
; CHECK-LABEL: divergent_as1:
; CHECK: global_load_dword
; CHECK: global_store_dword
define amdgpu_kernel void @divergent_as1(ptr addrspace(1) %base, ptr addrspace(1) %out) {
  %id = call i32 @llvm.amdgcn.workitem.id.x()
  %i = zext i32 %id to i64
  %lane = getelementptr inbounds i32, ptr addrspace(1) %base, i64 %i
  %p = getelementptr inbounds i8, ptr addrspace(1) %lane, i64 2
  %v = load i32, ptr addrspace(1) %p, align 4
  %dst = getelementptr inbounds i32, ptr addrspace(1) %out, i64 %i
  store i32 %v, ptr addrspace(1) %dst, align 4
  ret void
}

declare i32 @llvm.amdgcn.workitem.id.x()
