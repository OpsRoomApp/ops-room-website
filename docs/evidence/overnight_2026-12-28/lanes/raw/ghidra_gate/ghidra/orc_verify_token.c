===== orc_verify_token @ 285bd40b0 (GhidraScript)  

undefined4
orc_verify_token(char *param_1,char *param_2,undefined1 (*param_3) [16],char *param_4,char *param_5,
                longlong param_6,char *param_7,void *param_8,int param_9,longlong param_10)

{
  char *pcVar1;
  bool bVar2;
  char cVar3;
  int iVar4;
  size_t sVar5;
  size_t sVar6;
  void *pvVar7;
  longlong lVar8;
  longlong lVar9;
  ulonglong uVar10;
  undefined7 extraout_var;
  size_t *psVar11;
  longlong *plVar12;
  ulonglong *puVar13;
  ulonglong uVar14;
  char *pcVar15;
  ulonglong uVar16;
  undefined1 (*pauVar17) [16];
  undefined1 (*pauVar18) [16];
  char *pcVar19;
  size_t *_Src;
  undefined8 uVar20;
  undefined1 *puVar21;
  char *pcVar22;
  undefined8 *puVar23;
  ulonglong uVar24;
  ulonglong *puVar25;
  ulonglong uVar26;
  size_t sVar27;
  ulonglong local_3c0;
  char *local_378;
  char *local_370;
  undefined1 (*local_368) [16];
  longlong local_360;
  void *local_348;
  void *local_340;
  size_t *local_328;
  size_t local_320;
  size_t local_318 [2];
  size_t *local_308;
  size_t local_300;
  size_t local_2f8 [2];
  ulonglong *local_2e8;
  size_t local_2e0;
  ulonglong local_2d8 [2];
  ulonglong *local_2c8;
  ulonglong local_2c0;
  ulonglong local_2b8 [2];
  ulonglong *local_2a8;
  ulonglong local_2a0;
  ulonglong local_298 [2];
  undefined1 (*local_288) [16];
  ulonglong local_280;
  ulonglong local_278 [2];
  ulonglong *local_268;
  ulonglong local_260;
  ulonglong local_258 [2];
  char ****local_248;
  ulonglong local_240;
  undefined1 local_238 [16];
  char ****local_228;
  ulonglong local_220;
  undefined1 local_218 [16];
  char ****local_208;
  ulonglong local_200;
  undefined1 local_1f8 [16];
  char ****local_1e8;
  undefined8 local_1e0;
  undefined1 local_1d8 [16];
  char ****local_1c8;
  undefined8 local_1c0;
  undefined1 local_1b8 [16];
  undefined1 (*local_1a8) [16];
  ulonglong local_1a0;
  ulonglong local_198 [2];
  void *local_188;
  undefined8 local_180;
  longlong local_168 [4];
  longlong local_148 [4];
  longlong local_128 [4];
  longlong local_108 [4];
  longlong local_e8 [4];
  ulonglong *local_c8;
  ulonglong local_c0;
  ulonglong local_b8 [2];
  undefined1 (*local_a8) [16];
  undefined8 local_a0;
  undefined8 local_98;
  undefined1 (*local_88) [16];
  ulonglong local_80;
  undefined8 local_78;
  undefined1 (*local_68) [16];
  ulonglong local_60;
  ulonglong local_58 [3];
  
                    /* 0x40b0  8  orc_verify_token */
  if ((((param_1 == (char *)0x0) || (param_2 == (char *)0x0)) ||
      (pcVar19 = (char *)CONCAT71((int7)((ulonglong)param_2 >> 8),param_8 == (void *)0x0),
      param_3 == (undefined1 (*) [16])0x0 || param_8 == (void *)0x0)) || (param_9 < 1)) {
    return 0;
  }
  local_328 = local_318;
  sVar5 = strlen(param_1);
  if (sVar5 < 0x10) {
    if (sVar5 == 1) {
      local_318[0] = CONCAT71(local_318[0]._1_7_,*param_1);
    }
    else if (sVar5 != 0) {
      psVar11 = local_318;
      goto LAB_285bd4236;
    }
    psVar11 = local_318;
    param_1 = pcVar19;
  }
  else {
    psVar11 = (size_t *)FUN_285bf8550(sVar5 + 1,pcVar19,sVar5);
    local_328 = psVar11;
    local_318[0] = sVar5;
LAB_285bd4236:
    memcpy(psVar11,param_1,sVar5);
    psVar11 = local_328;
  }
  *(undefined1 *)((longlong)psVar11 + sVar5) = 0;
  local_308 = local_2f8;
  local_320 = sVar5;
  sVar6 = strlen(param_2);
  if (sVar6 < 0x10) {
    if (sVar6 == 1) {
      local_2f8[0] = CONCAT71(local_2f8[0]._1_7_,*param_2);
    }
    else if (sVar6 != 0) {
      psVar11 = local_2f8;
      goto LAB_285bd4c1c;
    }
    psVar11 = local_2f8;
  }
  else {
    psVar11 = (size_t *)FUN_285bf8550(sVar6 + 1,param_1,sVar5);
    local_308 = psVar11;
    local_2f8[0] = sVar6;
LAB_285bd4c1c:
    sVar5 = sVar6;
    memcpy(psVar11,param_2,sVar6);
    psVar11 = local_308;
  }
  sVar27 = local_320;
  _Src = local_328;
  *(undefined1 *)((longlong)psVar11 + sVar6) = 0;
  local_2e8 = local_2d8;
  local_2d8[0] = local_2d8[0] & 0xffffffffffffff00;
  local_2e0 = 0;
  uVar24 = local_320 + 1;
  local_300 = sVar6;
  if (uVar24 < 0x10) {
    if (local_320 != 0) goto LAB_285bd429c;
LAB_285bd432a:
    *(undefined1 *)((longlong)local_2e8 + sVar27) = 0x2e;
  }
  else {
    if (uVar24 == 0x7fffffffffffffff) {
                    /* WARNING: Subroutine does not return */
      FUN_285bf8d90("basic_string::_M_create",local_328,sVar5);
    }
    if (uVar24 < 0x1e) {
      local_2e8 = (ulonglong *)FUN_285bf8550(0x1f,local_328,sVar5);
      *(undefined1 *)local_2e8 = 0;
      local_2d8[0] = 0x1e;
LAB_285bd429c:
      if (sVar27 == 1) {
        *(char *)local_2e8 = (char)*_Src;
        *(undefined1 *)((longlong)local_2e8 + 1) = 0;
        goto LAB_285bd432a;
      }
    }
    else {
      local_2e8 = (ulonglong *)FUN_285bf8550(local_320 + 2,local_328,sVar5);
      *(undefined1 *)local_2e8 = 0;
      local_2d8[0] = uVar24;
    }
    sVar5 = sVar27;
    memcpy(local_2e8,_Src,sVar27);
    puVar25 = local_2e8;
    *(undefined1 *)((longlong)local_2e8 + sVar27) = 0;
    local_2e0 = sVar27;
    if (local_2e8 == local_2d8) {
      if (uVar24 != 0x10) goto LAB_285bd432a;
      uVar26 = 0x1e;
      sVar6 = 0x1f;
    }
    else {
      if (uVar24 <= local_2d8[0]) goto LAB_285bd432a;
      uVar26 = local_2d8[0] * 2;
      if (uVar24 < uVar26) {
        sVar6 = uVar26 + 1;
        if (0x7ffffffffffffffe < uVar26) {
          sVar6 = 0x7fffffffffffffff;
          uVar26 = 0x7ffffffffffffffe;
        }
      }
      else {
        sVar6 = sVar27 + 2;
        uVar26 = uVar24;
      }
    }
    pvVar7 = (void *)FUN_285bf8550(sVar6,_Src,sVar5);
    puVar13 = memcpy(pvVar7,puVar25,sVar27);
    *(undefined1 *)((longlong)puVar13 + sVar27) = 0x2e;
    if (puVar25 != local_2d8) {
      free(puVar25);
    }
    local_2e8 = puVar13;
    local_2d8[0] = uVar26;
  }
  puVar25 = local_2e8;
  sVar5 = local_300;
  psVar11 = local_308;
  *(undefined1 *)((longlong)local_2e8 + sVar27 + 1) = 0;
  local_2e0 = uVar24;
  if (local_300 < 0x1001) {
    uVar26 = uVar24;
    if (local_300 <= uVar24) {
      uVar26 = local_300;
    }
    if ((uVar26 == 0) || (iVar4 = memcmp(local_308,local_2e8,uVar26), iVar4 != 0))
    goto LAB_285bd4b70;
    local_3c0._0_4_ = 0;
    if (-0x80000001 < (longlong)(uVar26 - uVar24)) {
      if (((int)(uVar26 - uVar24) == 0) && (sVar5 != 0)) {
        pvVar7 = memchr(psVar11,0x2e,sVar5);
        if (pvVar7 != (void *)0x0) {
          lVar8 = (longlong)pvVar7 - (longlong)psVar11;
          uVar24 = lVar8 + 1;
          if (uVar24 < sVar5) {
            uVar20 = 0x2e;
            sVar6 = sVar5 - uVar24;
            sVar27 = sVar6;
            pvVar7 = memchr((void *)((longlong)psVar11 + uVar24),0x2e,sVar6);
            if (pvVar7 != (void *)0x0) {
              lVar9 = (longlong)pvVar7 - (longlong)psVar11;
              if ((lVar8 != -1) && (lVar9 != -1)) {
                uVar26 = lVar9 + 1;
                if (uVar26 < sVar5) {
                  sVar27 = sVar5 - uVar26;
                  uVar20 = 0x2e;
                  pvVar7 = memchr((void *)((longlong)psVar11 + uVar26),0x2e,sVar27);
                  if ((pvVar7 != (void *)0x0) && ((longlong)pvVar7 - (longlong)psVar11 != -1))
                  goto LAB_285bd4b72;
                }
                local_2c8 = local_2b8;
                uVar10 = (lVar9 - lVar8) - 1;
                if (uVar10 <= sVar6) {
                  sVar6 = uVar10;
                }
                if (sVar6 < 0x10) {
                  if (sVar6 == 1) {
                    local_2b8[0] = CONCAT71(local_2b8[0]._1_7_,
                                            *(undefined1 *)((longlong)psVar11 + uVar24));
                  }
                  else if (sVar6 != 0) {
                    goto LAB_285bd4e37;
                  }
                }
                else {
                  if (0x7ffffffffffffffe < sVar6) {
                    /* WARNING: Subroutine does not return */
                    FUN_285bf8d90("basic_string::_M_create",uVar20,sVar27);
                  }
                  local_2c8 = (ulonglong *)FUN_285bf8550(sVar6 + 1,uVar20,sVar27);
                  local_2b8[0] = sVar6;
LAB_285bd4e37:
                  sVar27 = sVar6;
                  memcpy(local_2c8,(undefined1 *)((longlong)psVar11 + uVar24),sVar6);
                }
                *(undefined1 *)((longlong)local_2c8 + sVar6) = 0;
                local_2c0 = sVar6;
                if (local_300 < uVar26) {
                    /* WARNING: Subroutine does not return */
                  FUN_285bf8e30("%s: __pos (which is %zu) > this->size() (which is %zu)",0x285bfb25a
                                ,uVar26,local_300);
                }
                uVar24 = local_300 - uVar26;
                local_2a8 = local_298;
                puVar21 = (undefined1 *)((longlong)local_308 + uVar26);
                if (uVar24 < 0x10) {
                  if (uVar24 == 1) {
                    local_298[0] = CONCAT71(local_298[0]._1_7_,*puVar21);
                  }
                  else if (uVar24 != 0) {
                    goto LAB_285bd4ea3;
                  }
                }
                else {
                  if (0x7ffffffffffffffe < uVar24) {
                    /* WARNING: Subroutine does not return */
                    FUN_285bf8d90("basic_string::_M_create",puVar21,sVar27);
                  }
                  local_2a8 = (ulonglong *)FUN_285bf8550(uVar24 + 1,puVar21,sVar27);
                  local_298[0] = uVar24;
LAB_285bd4ea3:
                  memcpy(local_2a8,puVar21,uVar24);
                }
                *(undefined1 *)((longlong)local_2a8 + uVar24) = 0;
                local_2a0 = uVar24;
                FUN_285bd13f0(&local_368,(char *)local_2a8,uVar24);
                uVar26 = local_2c0;
                FUN_285bd13f0(&local_348,(char *)local_2c8,local_2c0);
                uVar24 = local_58[0];
                sVar5 = local_320;
                psVar11 = local_328;
                if ((local_360 - (longlong)local_368 == 0x40) && (local_340 != local_348)) {
                  local_58[0] = local_58[0] & 0xffffffffffffff00;
                  local_68 = (undefined1 (*) [16])local_58;
                  local_60 = 0;
                  uVar10 = local_320 + 1;
                  if (uVar10 < 0x10) {
                    if (local_320 != 0) {
                      if (local_320 != 1) goto LAB_285bd4f0f;
                      local_58[0] = CONCAT71((int7)(uVar24 >> 8),(char)*local_328) &
                                    0xffffffffffff00ff;
                    }
LAB_285bd461e:
                    *(undefined1 *)((longlong)*local_68 + sVar5) = 10;
                  }
                  else {
                    if (uVar10 == 0x7fffffffffffffff) {
                    /* WARNING: Subroutine does not return */
                      FUN_285bf8d90("basic_string::_M_create",local_328,uVar26);
                    }
                    if (uVar10 < 0x1e) {
                      local_68 = (undefined1 (*) [16])FUN_285bf8550(0x1f,local_328,uVar26);
                      (*local_68)[0] = 0;
                      local_58[0] = 0x1e;
                    }
                    else {
                      local_68 = (undefined1 (*) [16])FUN_285bf8550(local_320 + 2,local_328,uVar26);
                      (*local_68)[0] = 0;
                      local_58[0] = uVar10;
                    }
LAB_285bd4f0f:
                    uVar26 = sVar5;
                    memcpy(local_68,psVar11,sVar5);
                    pauVar17 = local_68;
                    *(undefined1 *)((longlong)*local_68 + sVar5) = 0;
                    local_60 = sVar5;
                    if (local_68 == (undefined1 (*) [16])local_58) {
                      if (uVar10 != 0x10) goto LAB_285bd461e;
                      uVar24 = 0x1e;
LAB_285bd538b:
                      sVar6 = uVar24 + 1;
                    }
                    else {
                      if (uVar10 <= local_58[0]) goto LAB_285bd461e;
                      uVar24 = local_58[0] * 2;
                      if (uVar10 < uVar24) {
                        if (uVar24 < 0x7fffffffffffffff) goto LAB_285bd538b;
                        sVar6 = 0x7fffffffffffffff;
                        uVar24 = 0x7ffffffffffffffe;
                      }
                      else {
                        sVar6 = sVar5 + 2;
                        uVar24 = uVar10;
                      }
                    }
                    pvVar7 = (void *)FUN_285bf8550(sVar6,psVar11,uVar26);
                    uVar26 = sVar5;
                    pauVar18 = memcpy(pvVar7,pauVar17,sVar5);
                    *(undefined1 *)((longlong)*pauVar18 + sVar5) = 10;
                    if (pauVar17 != (undefined1 (*) [16])local_58) {
                      free(pauVar17);
                    }
                    local_68 = pauVar18;
                    local_58[0] = uVar24;
                  }
                  pauVar17 = local_68;
                  uVar14 = local_2c0;
                  puVar25 = local_2c8;
                  *(undefined1 *)((longlong)*local_68 + sVar5 + 1) = 0;
                  local_60 = uVar10;
                  uVar24 = 0x7ffffffffffffffe - uVar10;
                  if (uVar24 < local_2c0) {
                    /* WARNING: Subroutine does not return */
                    FUN_285bf8d90("basic_string::append",uVar24,uVar26);
                  }
                  uVar16 = local_2c0 + uVar10;
                  if (local_68 == (undefined1 (*) [16])local_58) {
                    if (uVar16 < 0x10) goto LAB_285bd4688;
                    if (0x7ffffffffffffffe < uVar16) goto LAB_285bd6498;
                    if (0x1d < uVar16) goto LAB_285bd5334;
                    local_3c0 = 0x1e;
LAB_285bd52df:
                    sVar5 = local_3c0 + 1;
LAB_285bd51a3:
                    pauVar18 = (undefined1 (*) [16])FUN_285bf8550(sVar5,uVar24,uVar26);
                    if (uVar10 == 1) {
                      (*pauVar18)[0] = (char)*(ulonglong *)*pauVar17;
                      if (uVar14 != 0 && puVar25 != (ulonglong *)0x0) {
                        puVar21 = (undefined1 *)((longlong)*pauVar18 + 1);
                        if (uVar14 != 1) goto LAB_285bd5226;
                        *(char *)((longlong)*pauVar18 + 1) = (char)*puVar25;
                      }
                    }
                    else {
                      memcpy(pauVar18,pauVar17,uVar10);
                      if (uVar14 != 0 && puVar25 != (ulonglong *)0x0) {
                        puVar21 = (undefined1 *)((longlong)*pauVar18 + uVar10);
                        if (uVar14 == 1) {
                          *puVar21 = (char)*puVar25;
                        }
                        else {
LAB_285bd5226:
                          memcpy(puVar21,puVar25,uVar14);
                        }
                      }
                    }
                    if (pauVar17 != (undefined1 (*) [16])local_58) {
                      free(pauVar17);
                    }
                    local_68 = pauVar18;
                    local_58[0] = local_3c0;
                  }
                  else {
                    if (local_58[0] < uVar16) {
                      uVar24 = local_58[0];
                      if (0x7ffffffffffffffe < uVar16) {
LAB_285bd6498:
                    /* WARNING: Subroutine does not return */
                        FUN_285bf8d90("basic_string::_M_create",uVar24,uVar26);
                      }
                      uVar24 = local_58[0] * 2;
                      if (uVar16 < uVar24) {
                        local_3c0 = uVar24;
                        if (uVar24 < 0x7fffffffffffffff) goto LAB_285bd52df;
                        sVar5 = 0x7fffffffffffffff;
                        local_3c0 = 0x7ffffffffffffffe;
                      }
                      else {
LAB_285bd5334:
                        sVar5 = uVar16 + 1;
                        local_3c0 = uVar16;
                      }
                      goto LAB_285bd51a3;
                    }
LAB_285bd4688:
                    if (local_2c0 != 0) {
                      puVar21 = (undefined1 *)((longlong)*local_68 + uVar10);
                      if (local_2c0 == 1) {
                        *puVar21 = (char)*local_2c8;
                      }
                      else {
                        memcpy(puVar21,local_2c8,local_2c0);
                      }
                    }
                  }
                  *(undefined1 *)((longlong)*local_68 + uVar16) = 0;
                  local_288 = (undefined1 (*) [16])local_278;
                  if (local_68 == (undefined1 (*) [16])local_58) {
                    pauVar17 = (undefined1 (*) [16])local_58;
                    puVar25 = local_278;
                    for (uVar24 = (ulonglong)((int)uVar16 + 1); uVar24 != 0; uVar24 = uVar24 - 1) {
                      *(char *)puVar25 = (char)*(ulonglong *)*pauVar17;
                      pauVar17 = (undefined1 (*) [16])((longlong)*pauVar17 + 1);
                      puVar25 = (ulonglong *)((longlong)puVar25 + 1);
                    }
                  }
                  else {
                    local_288 = local_68;
                    local_278[0] = local_58[0];
                  }
                  pauVar17 = local_288;
                  local_280 = uVar16;
                  bVar2 = FUN_285bdd840(local_368,local_288,uVar16,param_3);
                  if ((int)CONCAT71(extraout_var,bVar2) == 0) {
                    local_3c0._0_4_ = 0;
                    if (local_288 == (undefined1 (*) [16])local_278) {
                      local_3c0._0_4_ = 0;
                      goto LAB_285bd4d7b;
                    }
LAB_285bd4d66:
                    free(local_288);
                    goto LAB_285bd4d7b;
                  }
                  local_268 = local_258;
                  local_260 = 0;
                  uVar24 = (longlong)local_340 - (longlong)local_348;
                  if (0xf < uVar24) {
                    if (0x7ffffffffffffffe < uVar24) {
                    /* WARNING: Subroutine does not return */
                      FUN_285bf8d90("basic_string::_M_create",pauVar17,(ulonglong)local_258);
                    }
                    local_268 = (ulonglong *)FUN_285bf8550(uVar24 + 1,pauVar17,(ulonglong)local_258)
                    ;
                    local_258[0] = uVar24;
                  }
                  lVar8 = 0;
                  do {
                    *(undefined1 *)((longlong)local_268 + lVar8) =
                         *(undefined1 *)((longlong)local_348 + lVar8);
                    lVar8 = lVar8 + 1;
                  } while ((longlong)local_340 - (longlong)local_348 != lVar8);
                  *(undefined1 *)((longlong)local_268 + uVar24) = 0;
                  local_248 = (char ****)local_238;
                  local_228 = (char ****)local_218;
                  local_208 = (char ****)local_1f8;
                  local_1e8 = (char ****)local_1d8;
                  local_1c8 = (char ****)local_1b8;
                  local_238[0] = 0;
                  local_218[0] = 0;
                  local_240 = 0;
                  local_220 = 0;
                  local_1f8[0] = 0;
                  local_200 = 0;
                  local_1d8[0] = 0;
                  local_1e0 = 0;
                  local_1b8[0] = 0;
                  local_1c0 = 0;
                  local_260 = uVar24;
                  uVar20 = FUN_285bd2870(&local_268,(char *****)&DAT_285bfb2a7,&local_248);
                  if (((char)uVar20 == '\0') ||
                     (uVar20 = FUN_285bd2870(&local_268,(char *****)&DAT_285bfb2ab,&local_208),
                     (char)uVar20 == '\0')) {
LAB_285bd5021:
                    local_3c0._0_4_ = 0;
                  }
                  else {
                    local_378 = (char *)0x0;
                    local_370 = (char *)0x0;
                    cVar3 = FUN_285bd2220((longlong *)&local_268,"exp",&local_378);
                    pcVar19 = local_378;
                    if ((cVar3 == '\0') || ((longlong)local_378 <= param_6)) goto LAB_285bd5021;
                    cVar3 = FUN_285bd2220((longlong *)&local_268,"seat",&local_370);
                    pcVar1 = local_370;
                    if ((cVar3 == '\0') || ((longlong)local_370 < 1)) goto LAB_285bd5021;
                    uVar20 = FUN_285bf7c00(&local_328,"ORP1");
                    if ((char)uVar20 != '\0') {
                      uVar20 = FUN_285bf7c00(&local_248,"grant");
                      if ((((char)uVar20 != '\0') &&
                          (uVar20 = FUN_285bd2870(&local_268,(char *****)&DAT_285bfb2c3,&local_228),
                          (char)uVar20 != '\0')) &&
                         (uVar20 = FUN_285bf7c00(&local_228,"pro"), (char)uVar20 != '\0'))
                      goto LAB_285bd49a8;
                      goto LAB_285bd5021;
                    }
                    uVar20 = FUN_285bf7c00(&local_328,"ORC1");
                    if (((char)uVar20 == '\0') ||
                       ((uVar20 = FUN_285bf7c00(&local_248,"attest"), (char)uVar20 == '\0' &&
                        (uVar20 = FUN_285bf7c00(&local_248,"challenge"), (char)uVar20 == '\0'))))
                    goto LAB_285bd5021;
LAB_285bd49a8:
                    if ((param_4 != (char *)0x0) && (*param_4 != '\0')) {
                      uVar20 = FUN_285bd2870(&local_268,(char *****)&DAT_285bfb2e2,&local_1e8);
                      if (((char)uVar20 == '\0') ||
                         (uVar20 = FUN_285bf7c00(&local_1e8,param_4), (char)uVar20 == '\0'))
                      goto LAB_285bd5021;
                    }
                    if ((param_5 != (char *)0x0) && (*param_5 != '\0')) {
                      uVar20 = FUN_285bd2870(&local_268,(char *****)&DAT_285bfb2e7,&local_1c8);
                      if (((char)uVar20 == '\0') ||
                         (uVar20 = FUN_285bf7c00(&local_1c8,param_5), (char)uVar20 == '\0'))
                      goto LAB_285bd5021;
                    }
                    uVar24 = local_260;
                    puVar25 = local_268;
                    if ((param_7 != (char *)0x0) && (*param_7 != '\0')) {
                      if (local_260 != 0) {
                        puVar13 = local_268;
                        uVar26 = local_260;
LAB_285bd543a:
                        if ((6 < uVar26) &&
                           (pvVar7 = memchr(puVar13,0x22,uVar26 - 6), pvVar7 != (void *)0x0)) {
                          iVar4 = memcmp(pvVar7,"\"flags\"",7);
                          if (iVar4 != 0) goto code_r0x000285bd547f;
                          uVar26 = (longlong)pvVar7 - (longlong)puVar25;
                          if ((((uVar26 != 0xffffffffffffffff) && (uVar26 < uVar24)) &&
                              (pcVar15 = memchr(pvVar7,0x5b,uVar24 - uVar26), pcVar15 != (char *)0x0
                              )) && ((uVar26 = (longlong)pcVar15 - (longlong)puVar25,
                                     uVar26 != 0xffffffffffffffff && (uVar26 < uVar24)))) {
                            pcVar22 = (char *)0x5d;
                            uVar10 = uVar24 - uVar26;
                            pvVar7 = memchr(pcVar15,0x5d,uVar10);
                            if ((pvVar7 != (void *)0x0) &&
                               ((longlong)pvVar7 - (longlong)puVar25 != -1)) {
                              local_c8 = local_b8;
                              uVar16 = (((longlong)pvVar7 - (longlong)puVar25) - uVar26) + 1;
                              uVar14 = uVar24 - uVar26;
                              if (uVar16 <= uVar24 - uVar26) {
                                uVar14 = uVar16;
                              }
                              if (uVar14 < 0x10) {
                                if (uVar14 == 1) {
                                  local_b8[0] = CONCAT71(local_b8[0]._1_7_,*pcVar15);
                                }
                                else if (uVar14 != 0) {
                                  goto LAB_285bd609b;
                                }
                              }
                              else {
                                if (0x7ffffffffffffffe < uVar14) {
                    /* WARNING: Subroutine does not return */
                                  FUN_285bf8d90("basic_string::_M_create",pcVar22,uVar10);
                                }
                                local_c8 = (ulonglong *)FUN_285bf8550(uVar14 + 1,pcVar22,uVar10);
                                local_b8[0] = uVar14;
LAB_285bd609b:
                                uVar10 = uVar14;
                                memcpy(local_c8,pcVar15,uVar14);
                                pcVar22 = pcVar15;
                              }
                              *(undefined1 *)((longlong)local_c8 + uVar14) = 0;
                              local_98 = CONCAT62(local_98._2_6_,0x22);
                              local_a0 = 1;
                              local_c0 = uVar14;
                              local_a8 = (undefined1 (*) [16])&local_98;
                              sVar5 = strlen(param_7);
                              pauVar17 = local_a8;
                              uVar24 = sVar5 + 1;
                              if (0xf < uVar24) {
                                if (uVar24 < 0x1e) {
                                  uVar26 = 0x1e;
                                  sVar6 = 0x1f;
                                }
                                else {
                                  sVar6 = sVar5 + 2;
                                  uVar26 = uVar24;
                                }
                                pauVar17 = (undefined1 (*) [16])FUN_285bf8550(sVar6,pcVar22,uVar10);
                                (*pauVar17)[0] = 0x22;
                                uVar10 = sVar5;
                                memcpy((void *)((longlong)*pauVar17 + 1),param_7,sVar5);
                                *(undefined1 *)((longlong)*pauVar17 + sVar5 + 1) = 0;
                                local_80 = uVar24;
                                local_98 = uVar26 & 0xffffffffffffff00;
                                local_a0 = 0;
                                local_78 = uVar26;
                                local_88 = pauVar17;
                                local_a8 = (undefined1 (*) [16])&local_98;
                                if (uVar24 == 0x7ffffffffffffffe) {
                    /* WARNING: Subroutine does not return */
                                  FUN_285bf8d90("basic_string::append",param_7,uVar10);
                                }
                                goto LAB_285bd5ca9;
                              }
                              if (sVar5 != 0) {
                                if (sVar5 == 1) {
                                  local_98._0_2_ = CONCAT11(*param_7,(undefined1)local_98);
                                }
                                else {
                                  pcVar15 = (char *)((longlong)&local_98 + 1);
                                  for (uVar26 = sVar5 & 0xffffffff; uVar26 != 0; uVar26 = uVar26 - 1
                                      ) {
                                    *pcVar15 = *param_7;
                                    param_7 = param_7 + 1;
                                    pcVar15 = pcVar15 + 1;
                                  }
                                }
                              }
                              *(undefined1 *)((longlong)local_58 + (sVar5 - 0x3f)) = 0;
                              uVar26 = local_98;
                              local_88 = (undefined1 (*) [16])&local_78;
                              if (local_a8 == (undefined1 (*) [16])&local_98) {
                                pauVar17 = (undefined1 (*) [16])&local_98;
                                pauVar18 = (undefined1 (*) [16])&local_78;
                                for (uVar26 = (ulonglong)((int)sVar5 + 2); uVar26 != 0;
                                    uVar26 = uVar26 - 1) {
                                  (*pauVar18)[0] = (char)*(ulonglong *)*pauVar17;
                                  pauVar17 = (undefined1 (*) [16])((longlong)*pauVar17 + 1);
                                  pauVar18 = (undefined1 (*) [16])((longlong)*pauVar18 + 1);
                                }
                                local_a0 = 0;
                                local_80 = uVar24;
                                local_98 = local_98 & 0xffffffffffffff00;
LAB_285bd5f7f:
                                local_a0 = 0;
                                pauVar17 = (undefined1 (*) [16])&local_78;
                                if (sVar5 + 2 == 0x10) {
                                  uVar26 = 0x1e;
LAB_285bd60b3:
                                  sVar6 = uVar26 + 1;
LAB_285bd5fec:
                                  local_a0 = 0;
                                  pauVar18 = (undefined1 (*) [16])
                                             FUN_285bf8550(sVar6,pcVar22,uVar10);
                                  memcpy(pauVar18,pauVar17,uVar24);
                                  *(undefined1 *)((longlong)*pauVar18 + sVar5 + 1) = 0x22;
                                  if (pauVar17 != (undefined1 (*) [16])&local_78) {
                                    free(pauVar17);
                                  }
                                  *(undefined1 *)((longlong)*pauVar18 + sVar5 + 2) = 0;
                                  local_88 = pauVar18;
                                  local_78 = uVar26;
                                  goto LAB_285bd5cf4;
                                }
                                *(undefined1 *)((longlong)local_58 + (sVar5 - 0x1f)) = 0x22;
                                *(undefined1 *)((longlong)*local_88 + sVar5 + 2) = 0;
                                local_68 = (undefined1 (*) [16])local_58;
                                if (local_88 != pauVar17) goto LAB_285bd5cf4;
LAB_285bd5fb8:
                                local_a0 = 0;
                                puVar23 = &local_78;
                                pauVar17 = (undefined1 (*) [16])local_58;
                                for (uVar24 = (ulonglong)((int)sVar5 + 3);
                                    local_68 = (undefined1 (*) [16])local_58, uVar24 != 0;
                                    uVar24 = uVar24 - 1) {
                                  (*pauVar17)[0] = *(undefined1 *)puVar23;
                                  puVar23 = (undefined8 *)((longlong)puVar23 + 1);
                                  pauVar17 = (undefined1 (*) [16])((longlong)*pauVar17 + 1);
                                }
                              }
                              else {
                                local_88 = local_a8;
                                local_80 = uVar24;
                                local_98 = local_98 & 0xffffffffffffff00;
                                local_78 = uVar26;
                                local_a8 = (undefined1 (*) [16])&local_98;
                                local_a0 = 0;
                                param_7 = pcVar22;
LAB_285bd5ca9:
                                local_a0 = 0;
                                uVar26 = sVar5 + 2;
                                pcVar22 = param_7;
                                local_a8 = (undefined1 (*) [16])&local_98;
                                local_88 = pauVar17;
                                local_80 = uVar24;
                                if (pauVar17 == (undefined1 (*) [16])&local_78) goto LAB_285bd5f7f;
                                if (local_78 < uVar26) {
                                  uVar14 = local_78 * 2;
                                  if (uVar26 < uVar14) {
                                    uVar26 = uVar14;
                                    if (0x7ffffffffffffffe < uVar14) {
                                      sVar6 = 0x7fffffffffffffff;
                                      uVar26 = 0x7ffffffffffffffe;
                                      goto LAB_285bd5fec;
                                    }
                                    goto LAB_285bd60b3;
                                  }
                                  sVar6 = sVar5 + 3;
                                  goto LAB_285bd5fec;
                                }
                                *(undefined1 *)((longlong)*pauVar17 + sVar5 + 1) = 0x22;
                                *(undefined1 *)((longlong)*pauVar17 + sVar5 + 2) = 0;
                                local_68 = (undefined1 (*) [16])local_58;
                                if (pauVar17 == (undefined1 (*) [16])&local_78) goto LAB_285bd5fb8;
LAB_285bd5cf4:
                                local_68 = local_88;
                                local_58[0] = local_78;
                              }
                              pauVar17 = local_68;
                              uVar24 = local_c0;
                              puVar25 = local_c8;
                              uVar26 = sVar5 + 2;
                              local_60 = uVar26;
                              local_88 = (undefined1 (*) [16])&local_78;
                              local_78 = local_78 & 0xffffffffffffff00;
                              local_80 = 0;
                              if (local_c0 == 0) {
LAB_285bd5f46:
                                lVar8 = -1;
                              }
                              else {
                                uVar10 = *(ulonglong *)*local_68;
                                uVar14 = local_c0;
                                puVar13 = local_c8;
                                while( true ) {
                                  if (((uVar14 < uVar26) ||
                                      (sVar5 = (1 - uVar26) + uVar14, sVar5 == 0)) ||
                                     (pvVar7 = memchr(puVar13,(int)(char)uVar10,sVar5),
                                     pvVar7 == (void *)0x0)) goto LAB_285bd5f46;
                                  iVar4 = memcmp(pvVar7,pauVar17,uVar26);
                                  if (iVar4 == 0) break;
                                  puVar13 = (ulonglong *)((longlong)pvVar7 + 1);
                                  uVar14 = (longlong)puVar25 + (uVar24 - (longlong)puVar13);
                                }
                                lVar8 = (longlong)pvVar7 - (longlong)puVar25;
                              }
                              if (pauVar17 != (undefined1 (*) [16])local_58) {
                                free(pauVar17);
                              }
                              if (local_88 != (undefined1 (*) [16])&local_78) {
                                free(local_88);
                              }
                              if (local_a8 != (undefined1 (*) [16])&local_98) {
                                free(local_a8);
                              }
                              if (local_c8 != local_b8) {
                                free(local_c8);
                              }
                              if (lVar8 != -1) goto LAB_285bd49ef;
                              local_3c0._0_4_ = 0;
                              goto LAB_285bd5029;
                            }
                          }
                        }
                      }
                      goto LAB_285bd5021;
                    }
LAB_285bd49ef:
                    if (param_10 != 0) {
                      FUN_285bd1ec0((longlong *)&local_68,"OPSROOM-ORP1-FEATURE\n",
                                    (undefined1 *)local_2c8,local_2c0);
                      FUN_285bd1340(local_68,(int)local_60,param_10);
                      FUN_285bf45b0(&local_68);
                    }
                    uVar24 = local_260;
                    puVar25 = local_268;
                    local_1a8 = (undefined1 (*) [16])local_198;
                    local_58[0] = CONCAT26(local_58[0]._6_2_,0x7367616c6622);
                    local_198[0] = local_198[0] & 0xffffffffffffff00;
                    local_1a0 = 0;
                    local_a0 = 7;
                    local_78 = 0x227367616c6622;
                    local_98 = 0x227367616c6622;
                    local_a8 = (undefined1 (*) [16])&local_98;
                    if (local_260 != 0) {
                      puVar13 = local_268;
                      uVar26 = local_260;
                      while (6 < uVar26) {
                        pvVar7 = memchr(puVar13,0x22,uVar26 - 6);
                        if (pvVar7 == (void *)0x0) break;
                        iVar4 = memcmp(pvVar7,(undefined1 (*) [16])&local_98,7);
                        if (iVar4 == 0) {
                          if ((longlong)pvVar7 - (longlong)puVar25 == -1) break;
                          uVar26 = ((longlong)pvVar7 - (longlong)puVar25) + 7;
                          if ((uVar26 < uVar24) &&
                             (puVar13 = memchr((void *)((longlong)puVar25 + uVar26),0x5b,
                                               uVar24 - uVar26), puVar13 != (ulonglong *)0x0)) {
                            uVar10 = (longlong)puVar13 - (longlong)puVar25;
                            if (uVar10 == 0xffffffffffffffff) {
                              uVar26 = 0;
                              puVar13 = puVar25;
                            }
                            else {
                              uVar26 = uVar10;
                              if (uVar24 <= uVar10) break;
                            }
                          }
                          else {
                            uVar26 = 0;
                            uVar10 = 0xffffffffffffffff;
                            puVar13 = puVar25;
                          }
                          uVar26 = uVar24 - uVar26;
                          pvVar7 = memchr(puVar13,0x5d,uVar26);
                          if (((pvVar7 != (void *)0x0) && (uVar10 != 0xffffffffffffffff)) &&
                             ((longlong)pvVar7 - (longlong)puVar25 != -1)) {
                            uVar14 = (((longlong)pvVar7 - (longlong)puVar25) - uVar10) + 1;
                            if (uVar24 < uVar10) {
                    /* WARNING: Subroutine does not return */
                              FUN_285bf8e30("%s: __pos (which is %zu) > this->size() (which is %zu)"
                                            ,0x285bfb25a,uVar10,uVar24);
                            }
                            puVar21 = (undefined1 *)((longlong)puVar25 + uVar10);
                            uVar16 = uVar24 - uVar10;
                            if (uVar14 < uVar24 - uVar10) {
                              uVar16 = uVar14;
                            }
                            local_68 = (undefined1 (*) [16])local_58;
                            if (uVar16 < 0x10) {
                              if (uVar16 == 1) {
                                local_58[0] = CONCAT71(local_58[0]._1_7_,*puVar21);
                              }
                              else if (uVar16 != 0) {
                                goto LAB_285bd5a88;
                              }
                            }
                            else {
                              if (0x7ffffffffffffffe < uVar16) {
                    /* WARNING: Subroutine does not return */
                                FUN_285bf8d90("basic_string::_M_create",puVar21,uVar26);
                              }
                              local_68 = (undefined1 (*) [16])
                                         FUN_285bf8550(uVar16 + 1,puVar21,uVar26);
                              local_58[0] = uVar16;
LAB_285bd5a88:
                              memcpy(local_68,puVar21,uVar16);
                            }
                            uVar24 = local_198[0];
                            pauVar17 = local_1a8;
                            *(undefined1 *)((longlong)*local_68 + uVar16) = 0;
                            local_60 = uVar16;
                            if (local_1a8 == (undefined1 (*) [16])local_198) {
                              if (local_68 == (undefined1 (*) [16])local_58) goto LAB_285bd5a41;
LAB_285bd5a34:
                              local_198[0] = local_58[0];
                              local_1a8 = local_68;
                              local_68 = (undefined1 (*) [16])local_58;
                            }
                            else if (local_68 == (undefined1 (*) [16])local_58) {
LAB_285bd5a41:
                              if (uVar16 != 0) {
                                if (uVar16 == 1) {
                                  (*local_1a8)[0] = (undefined1)local_58[0];
                                }
                                else {
                                  memcpy(local_1a8,(undefined1 (*) [16])local_58,uVar16);
                                }
                              }
                              *(undefined1 *)((longlong)*local_1a8 + local_60) = 0;
                            }
                            else {
                              local_1a8 = local_68;
                              local_198[0] = local_58[0];
                              if (pauVar17 == (undefined1 (*) [16])0x0) goto LAB_285bd5a34;
                              local_68 = pauVar17;
                              local_58[0] = uVar24;
                            }
                            local_1a0 = local_60;
                            (*local_68)[0] = 0;
                            if (local_68 != (undefined1 (*) [16])local_58) {
                              free(local_68);
                            }
                            if (local_a8 != (undefined1 (*) [16])&local_98) {
                              free(local_a8);
                            }
                            goto LAB_285bd552b;
                          }
                          break;
                        }
                        puVar13 = (ulonglong *)((longlong)pvVar7 + 1);
                        uVar26 = (longlong)puVar25 + (uVar24 - (longlong)puVar13);
                      }
                    }
                    if (((undefined1 (*) [16])&DAT_285bfb309 < local_1a8) ||
                       ((undefined *)((longlong)*local_1a8 + local_1a0) < &DAT_285bfb309)) {
                      *(undefined2 *)*local_1a8 = 0x5d5b;
                    }
                    else {
                      FUN_285bf5040(&local_1a8,*local_1a8,local_1a0,&DAT_285bfb309,2,0);
                    }
                    *(undefined1 *)((longlong)*local_1a8 + 2) = 0;
                    local_1a0 = 2;
LAB_285bd552b:
                    FUN_285bd1ec0(local_e8,"{\"ok\":true,\"typ\":\"",(undefined1 *)local_248,
                                  local_240);
                    plVar12 = (longlong *)FUN_285bf5820(local_e8,"\",\"lid\":\"");
                    FUN_285bf6c70((longlong *)&local_c8,plVar12);
                    plVar12 = (longlong *)
                              FUN_285bf5870((longlong *)&local_c8,(undefined1 *)local_208,local_200)
                    ;
                    FUN_285bf6c70((longlong *)&local_a8,plVar12);
                    plVar12 = (longlong *)FUN_285bf5820((longlong *)&local_a8,"\",\"plan\":\"");
                    FUN_285bf6c70((longlong *)&local_88,plVar12);
                    plVar12 = (longlong *)
                              FUN_285bf5870((longlong *)&local_88,(undefined1 *)local_228,local_220)
                    ;
                    FUN_285bf6c70((longlong *)&local_68,plVar12);
                    plVar12 = (longlong *)FUN_285bf5820((longlong *)&local_68,"\",\"seat\":");
                    FUN_285bf6c70((longlong *)&local_188,plVar12);
                    FUN_285bf45b0(&local_68);
                    FUN_285bf45b0(&local_88);
                    FUN_285bf45b0(&local_a8);
                    FUN_285bf45b0(&local_c8);
                    FUN_285bf45b0(local_e8);
                    FUN_285bf7880(local_128,(ulonglong)pcVar19);
                    FUN_285bf7880(local_168,(ulonglong)pcVar1);
                    plVar12 = (longlong *)FUN_285bf5820(local_168,",\"exp\":");
                    FUN_285bf6c70(local_148,plVar12);
                    FUN_285bf7c60(local_108,local_148,local_128);
                    plVar12 = (longlong *)FUN_285bf5820(local_108,",\"flags\":");
                    FUN_285bf6c70(local_e8,plVar12);
                    plVar12 = (longlong *)FUN_285bf5870(local_e8,*local_1a8,local_1a0);
                    FUN_285bf6c70((longlong *)&local_c8,plVar12);
                    plVar12 = (longlong *)FUN_285bf5820((longlong *)&local_c8,",\"claims\":\"");
                    FUN_285bf6c70((longlong *)&local_a8,plVar12);
                    plVar12 = (longlong *)
                              FUN_285bf5870((longlong *)&local_a8,(undefined1 *)local_2c8,local_2c0)
                    ;
                    FUN_285bf6c70((longlong *)&local_88,plVar12);
                    plVar12 = (longlong *)FUN_285bf5820((longlong *)&local_88,"\"}");
                    FUN_285bf6c70((longlong *)&local_68,plVar12);
                    FUN_285bf5870((longlong *)&local_188,*local_68,local_60);
                    FUN_285bf45b0(&local_68);
                    FUN_285bf45b0(&local_88);
                    FUN_285bf45b0(&local_a8);
                    FUN_285bf45b0(&local_c8);
                    FUN_285bf45b0(local_e8);
                    FUN_285bf45b0(local_108);
                    FUN_285bf45b0(local_148);
                    FUN_285bf45b0(local_168);
                    FUN_285bf45b0(local_128);
                    if (param_9 <= (int)local_180) {
                      local_180._0_4_ = param_9 + -1;
                    }
                    memcpy(param_8,local_188,(longlong)(int)local_180);
                    *(undefined1 *)((longlong)param_8 + (longlong)(int)local_180) = 0;
                    FUN_285bf45b0(&local_188);
                    FUN_285bf45b0(&local_1a8);
                    local_3c0._0_4_ = 1;
                  }
LAB_285bd5029:
                  if (local_1c8 != (char ****)local_1b8) {
                    free(local_1c8);
                  }
                  if (local_1e8 != (char ****)local_1d8) {
                    free(local_1e8);
                  }
                  if (local_208 != (char ****)local_1f8) {
                    free(local_208);
                  }
                  if (local_228 != (char ****)local_218) {
                    free(local_228);
                  }
                  if (local_248 != (char ****)local_238) {
                    free(local_248);
                  }
                  if (local_268 != local_258) {
                    free(local_268);
                  }
                  if (local_288 != (undefined1 (*) [16])local_278) goto LAB_285bd4d66;
LAB_285bd4d80:
                  free(local_348);
                }
                else {
LAB_285bd4d7b:
                  if (local_348 != (void *)0x0) goto LAB_285bd4d80;
                }
                if (local_368 != (undefined1 (*) [16])0x0) {
                  free(local_368);
                }
                if (local_2a8 != local_298) {
                  free(local_2a8);
                }
                if (local_2c8 != local_2b8) {
                  free(local_2c8);
                }
                puVar25 = local_2e8;
              }
            }
          }
        }
      }
      goto LAB_285bd4b72;
    }
  }
  else {
LAB_285bd4b70:
    local_3c0._0_4_ = 0;
LAB_285bd4b72:
    if (puVar25 == local_2d8) goto LAB_285bd4b93;
  }
  free(puVar25);
LAB_285bd4b93:
  if (local_308 != local_2f8) {
    free(local_308);
  }
  if (local_328 != local_318) {
    free(local_328);
  }
  return (undefined4)local_3c0;
code_r0x000285bd547f:
  puVar13 = (ulonglong *)((longlong)pvVar7 + 1);
  uVar26 = (longlong)puVar25 + (uVar24 - (longlong)puVar13);
  goto LAB_285bd543a;
}

 (GhidraScript)  
