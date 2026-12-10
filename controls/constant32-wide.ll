; The 32-bit constant address space adds byte offsets at i32 width.
define amdgpu_ps i32 @constant32_unknown(ptr addrspace(6) inreg %base, i32 inreg %idx) {
  %ptr = getelementptr i8, ptr addrspace(6) %base, i32 %idx
  %v = load i32, ptr addrspace(6) %ptr, align 4
  ret i32 %v
}

; A naturally aligned 64-bit result has the same component constraint.
define amdgpu_ps <2 x i32> @wide_unknown(ptr addrspace(4) inreg %base, i32 inreg %idx) {
  %ext = zext i32 %idx to i64
  %ptr = getelementptr i8, ptr addrspace(4) %base, i64 %ext
  %v = load <2 x i32>, ptr addrspace(4) %ptr, align 8
  ret <2 x i32> %v
}
