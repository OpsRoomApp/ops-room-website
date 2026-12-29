===== orc_integrity_file @ 285bd3b50 (GhidraScript)  

undefined2 * orc_integrity_file(LPCWSTR param_1,undefined4 *param_2)

{
  byte bVar1;
  NTSTATUS NVar2;
  BOOL BVar3;
  HANDLE hFile;
  undefined2 *puVar4;
  PUCHAR pbInput;
  byte *pbVar5;
  BCRYPT_HASH_HANDLE *phHash;
  ulonglong uVar6;
  bool bVar7;
  DWORD local_5c;
  BCRYPT_ALG_HANDLE local_58;
  BCRYPT_HASH_HANDLE local_50;
  byte local_48 [32];
  byte local_28 [8];
  
                    /* 0x3b50  3  orc_integrity_file */
  if (param_1 == (LPCWSTR)0x0) {
    return (undefined2 *)0xffffffff;
  }
  hFile = CreateFileW(param_1,0x80000000,7,(LPSECURITY_ATTRIBUTES)0x0,3,0x80,(HANDLE)0x0);
  if (hFile == (HANDLE)0xffffffffffffffff) {
    return (undefined2 *)0xfffffffe;
  }
  local_58 = (BCRYPT_ALG_HANDLE)0x0;
  local_50 = (BCRYPT_HASH_HANDLE)0x0;
  NVar2 = BCryptOpenAlgorithmProvider(&local_58,L"SHA256",(LPCWSTR)0x0,0);
  if (NVar2 == 0) {
    phHash = &local_50;
    uVar6 = 0;
    NVar2 = BCryptCreateHash(local_58,phHash,(PUCHAR)0x0,0,(PUCHAR)0x0,0,0);
    if (NVar2 == 0) {
      pbInput = (PUCHAR)FUN_285bf8550(0x10000,phHash,uVar6);
      *pbInput = '\0';
      memset(pbInput + 1,0,0xffff);
      local_5c = 0;
      do {
        BVar3 = ReadFile(hFile,pbInput,0x10000,&local_5c,(LPOVERLAPPED)0x0);
        if ((BVar3 == 0) || (local_5c == 0)) {
          NVar2 = BCryptFinishHash(local_50,local_48,0x20,0);
          bVar7 = NVar2 == 0;
          goto LAB_285bd3d6c;
        }
        NVar2 = BCryptHashData(local_50,pbInput,local_5c,0);
      } while (NVar2 == 0);
      bVar7 = false;
LAB_285bd3d6c:
      free(pbInput);
      goto LAB_285bd3bd4;
    }
  }
  bVar7 = false;
LAB_285bd3bd4:
  if (local_50 != (BCRYPT_HASH_HANDLE)0x0) {
    BCryptDestroyHash(local_50);
  }
  if (local_58 != (BCRYPT_ALG_HANDLE)0x0) {
    BCryptCloseAlgorithmProvider(local_58,0);
  }
  CloseHandle(hFile);
  if (bVar7) {
    pbVar5 = local_48;
    puVar4 = &DAT_285c0e020;
    do {
      bVar1 = *pbVar5;
      pbVar5 = pbVar5 + 1;
      *puVar4 = CONCAT11("0123456789abcdef"[bVar1 & 0xf],"0123456789abcdef"[bVar1 >> 4]);
      puVar4 = puVar4 + 1;
    } while (local_28 != pbVar5);
    DAT_285c0e060 = 0;
    if (param_2 != (undefined4 *)0x0) {
      *param_2 = 0x40;
    }
    puVar4 = &DAT_285c0e020;
  }
  else {
    puVar4 = (undefined2 *)0xfffffffd;
  }
  return puVar4;
}

 (GhidraScript)  
===== orc_integrity_match @ 285bd4010 (GhidraScript)  

ulonglong orc_integrity_match(LPCWSTR param_1,char *param_2)

{
  int iVar1;
  ulonglong uVar2;
  char local_58 [80];
  
                    /* 0x4010  4  orc_integrity_match */
  uVar2 = 0;
  if (param_2 != (char *)0x0) {
    local_58[0] = '\0';
    local_58[1] = '\0';
    local_58[2] = '\0';
    local_58[3] = '\0';
    local_58[4] = '\0';
    local_58[5] = '\0';
    local_58[6] = '\0';
    local_58[7] = '\0';
    local_58[8] = '\0';
    local_58[9] = '\0';
    local_58[10] = '\0';
    local_58[0xb] = '\0';
    local_58[0xc] = '\0';
    local_58[0xd] = '\0';
    local_58[0xe] = '\0';
    local_58[0xf] = '\0';
    local_58[0x10] = '\0';
    local_58[0x11] = '\0';
    local_58[0x12] = '\0';
    local_58[0x13] = '\0';
    local_58[0x14] = '\0';
    local_58[0x15] = '\0';
    local_58[0x16] = '\0';
    local_58[0x17] = '\0';
    local_58[0x18] = '\0';
    local_58[0x19] = '\0';
    local_58[0x1a] = '\0';
    local_58[0x1b] = '\0';
    local_58[0x1c] = '\0';
    local_58[0x1d] = '\0';
    local_58[0x1e] = '\0';
    local_58[0x1f] = '\0';
    local_58[0x20] = '\0';
    local_58[0x21] = '\0';
    local_58[0x22] = '\0';
    local_58[0x23] = '\0';
    local_58[0x24] = '\0';
    local_58[0x25] = '\0';
    local_58[0x26] = '\0';
    local_58[0x27] = '\0';
    local_58[0x28] = '\0';
    local_58[0x29] = '\0';
    local_58[0x2a] = '\0';
    local_58[0x2b] = '\0';
    local_58[0x2c] = '\0';
    local_58[0x2d] = '\0';
    local_58[0x2e] = '\0';
    local_58[0x2f] = '\0';
    local_58[0x30] = '\0';
    local_58[0x31] = '\0';
    local_58[0x32] = '\0';
    local_58[0x33] = '\0';
    local_58[0x34] = '\0';
    local_58[0x35] = '\0';
    local_58[0x36] = '\0';
    local_58[0x37] = '\0';
    local_58[0x38] = '\0';
    local_58[0x39] = '\0';
    local_58[0x3a] = '\0';
    local_58[0x3b] = '\0';
    local_58[0x3c] = '\0';
    local_58[0x3d] = '\0';
    local_58[0x3e] = '\0';
    local_58[0x3f] = '\0';
    local_58[0x40] = 0;
    uVar2 = orc_hash_file(param_1,(undefined2 *)local_58,0x41);
    if ((int)uVar2 != 0) {
      iVar1 = _stricmp(local_58,param_2);
      return (ulonglong)(iVar1 == 0);
    }
  }
  return uVar2;
}

 (GhidraScript)  
===== orc_hash_file @ 285bd3dc0 (GhidraScript)  

undefined8 orc_hash_file(LPCWSTR param_1,undefined2 *param_2,int param_3)

{
  byte bVar1;
  NTSTATUS NVar2;
  BOOL BVar3;
  HANDLE hFile;
  PUCHAR pbInput;
  byte *pbVar4;
  BCRYPT_HASH_HANDLE *phHash;
  ulonglong uVar5;
  undefined2 *puVar6;
  bool bVar7;
  DWORD local_5c;
  BCRYPT_ALG_HANDLE local_58;
  BCRYPT_HASH_HANDLE local_50;
  byte local_48 [32];
  byte local_28 [8];
  
                    /* 0x3dc0  1  orc_hash_file */
  bVar7 = (param_2 == (undefined2 *)0x0 || param_3 < 0x41) || param_1 == (LPCWSTR)0x0;
  if ((param_2 != (undefined2 *)0x0 && param_3 >= 0x41) && param_1 != (LPCWSTR)0x0) {
    hFile = CreateFileW(param_1,0x80000000,7,(LPSECURITY_ATTRIBUTES)0x0,3,0x80,(HANDLE)0x0);
    if (hFile != (HANDLE)0xffffffffffffffff) {
      local_58 = (BCRYPT_ALG_HANDLE)0x0;
      local_50 = (BCRYPT_HASH_HANDLE)0x0;
      NVar2 = BCryptOpenAlgorithmProvider(&local_58,L"SHA256",(LPCWSTR)0x0,0);
      if (NVar2 == 0) {
        phHash = &local_50;
        uVar5 = 0;
        NVar2 = BCryptCreateHash(local_58,phHash,(PUCHAR)0x0,0,(PUCHAR)0x0,0,0);
        if (NVar2 == 0) {
          pbInput = (PUCHAR)FUN_285bf8550(0x10000,phHash,uVar5);
          *pbInput = '\0';
          memset(pbInput + 1,0,0xffff);
          local_5c = 0;
          do {
            BVar3 = ReadFile(hFile,pbInput,0x10000,&local_5c,(LPOVERLAPPED)0x0);
            if ((BVar3 == 0) || (local_5c == 0)) {
              NVar2 = BCryptFinishHash(local_50,local_48,0x20,0);
              bVar7 = NVar2 == 0;
              break;
            }
            NVar2 = BCryptHashData(local_50,pbInput,local_5c,0);
          } while (NVar2 == 0);
          free(pbInput);
        }
      }
      if (local_50 != (BCRYPT_HASH_HANDLE)0x0) {
        BCryptDestroyHash(local_50);
      }
      if (local_58 != (BCRYPT_ALG_HANDLE)0x0) {
        BCryptCloseAlgorithmProvider(local_58,0);
      }
      CloseHandle(hFile);
      if (bVar7) {
        pbVar4 = local_48;
        puVar6 = param_2;
        do {
          bVar1 = *pbVar4;
          pbVar4 = pbVar4 + 1;
          *puVar6 = CONCAT11("0123456789abcdef"[bVar1 & 0xf],"0123456789abcdef"[bVar1 >> 4]);
          puVar6 = puVar6 + 1;
        } while (pbVar4 != local_28);
        *(undefined1 *)(param_2 + 0x20) = 0;
        return 1;
      }
    }
  }
  return 0;
}

 (GhidraScript)  
===== orc_sign_der @ 285bd34e0 (GhidraScript)  
