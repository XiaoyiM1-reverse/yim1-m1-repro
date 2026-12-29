
/* 3055f0:orig_call */

void orig_call(undefined4 param_1,undefined4 param_2)

{
  undefined4 *unaff_r4;
  uint in_lr;
  
                    /* WARNING: Could not recover jumptable at 0x003055f8. Too many branches */
                    /* WARNING: Treating indirect jump as call */
  (*(code *)(in_lr & 0xfffffffc))(*unaff_r4,param_2,1);
  return;
}


/* 26c40:work_post */

undefined1 * work_post(int param_1)

{
  undefined4 uVar1;
  undefined4 *puVar2;
  undefined1 uVar3;
  undefined4 uStack_214;
  undefined1 auStack_210 [516];
  int iStack_c;
  
  uVar3 = param_1 == 0;
  if ((bool)uVar3) {
    puVar2 = (undefined4 *)(undefined1 *)0x3;
  }
  else {
    uStack_214 = 0x15;
    iStack_c = param_1;
    uVar1 = func_0x0018db50(auStack_210);
    func_0x00350910(uVar1,uRam00026d50);
    func_0x00198e8c();
    func_0x0035098c();
    puVar2 = &uStack_214;
    if ((bool)uVar3) {
      uVar1 = func_0x00126d64(*puRam00026d54,&uStack_214,0x20c);
      func_0x002fdcd8(uVar1,uRam00026d50);
      func_0x00198d04();
      puVar2 = &uStack_214;
    }
  }
  return (undefined1 *)puVar2;
}


/* f06a0:file_open */

uint file_open(void)

{
  undefined4 uVar1;
  uint uVar2;
  int unaff_r4;
  undefined4 *unaff_r5;
  int unaff_r7;
  char in_OV;
  char cVar3;
  undefined1 uVar4;
  bool bVar5;
  uint uStack_40;
  undefined1 auStack_20 [12];
  
  func_0x000f0960();
  func_0x003568d8();
  func_0x003708b0();
  func_0x0018df10();
  func_0x00326e70();
  func_0x0018df10();
  func_0x00326de4();
  func_0x0018df10();
  func_0x000ef898();
  cVar3 = unaff_r7 < 0;
  uVar4 = unaff_r7 == 0;
  if (!(bool)uVar4) {
    func_0x0018db50(auStack_20);
  }
  func_0x000f38c0();
  uVar1 = func_0x00311b44();
  func_0x00314878(uVar1,&stack0xffffffd8);
  uVar1 = func_0x003f1c28();
  if (!(bool)uVar4 && cVar3 == in_OV) {
    *unaff_r5 = uVar1;
  }
  bVar5 = unaff_r4 == 2 || unaff_r4 == 4;
  if (unaff_r4 == 2 || unaff_r4 == 4) {
    bVar5 = uStack_40 == 1;
  }
  if (bVar5) {
    uVar2 = 0;
  }
  else {
    uVar2 = uStack_40 & 0xff;
  }
  return uVar2;
}


/* 1ac28:file_size */

undefined4 file_size(void)

{
  undefined4 unaff_r4;
  undefined1 in_ZR;
  undefined8 uVar1;
  undefined4 uStack_1c;
  undefined1 auStack_14 [8];
  
  func_0x0030d8a0();
  if (!(bool)in_ZR) {
    func_0x0030f9fc();
    uVar1 = func_0x0018df10();
    func_0x0011b9b4((int)uVar1,(int)((ulonglong)uVar1 >> 0x20),auStack_14);
    func_0x00315590();
    func_0x003f1c1c();
    if ((bool)in_ZR) {
      unaff_r4 = uStack_1c;
    }
  }
  return unaff_r4;
}


/* 1ac60:file_read */

undefined8 file_read(undefined4 param_1,int param_2,int param_3)

{
  undefined4 uVar1;
  undefined1 in_ZR;
  
  uVar1 = 0xffffffff;
  func_0x0001b130();
  if (!(bool)in_ZR) {
    in_ZR = param_3 == 0;
  }
  if (!(bool)in_ZR) {
    func_0x00150b40();
    func_0x0018df10();
    func_0x003f1734();
    func_0x00314f9c();
    if (param_2 == 0) {
      uVar1 = 0;
    }
  }
  return CONCAT44(param_2,uVar1);
}


/* 1abf0:file_close */

undefined8 file_close(int param_1,undefined4 param_2,undefined4 param_3)

{
  undefined4 extraout_r1;
  undefined4 uVar1;
  undefined1 uVar2;
  undefined8 uVar3;
  undefined4 uStack_14;
  undefined4 uStack_10;
  
  uVar2 = param_1 == 0;
  uVar1 = 0xffffffff;
  uStack_14 = param_2;
  if (!(bool)uVar2) {
    uStack_10 = param_3;
    func_0x00150b40();
    func_0x0018df10();
    uVar3 = func_0x00109f20();
    func_0x003123c0((int)uVar3,(int)((ulonglong)uVar3 >> 0x20),&uStack_14);
    func_0x00314bd8();
    func_0x003516d0();
    if ((bool)uVar2) {
      uVar1 = extraout_r1;
    }
  }
  return CONCAT44(uStack_14,uVar1);
}


/* 2c9c:dcache_clean */

uint dcache_clean(uint param_1,uint param_2)

{
  int iVar1;
  
  param_1 = param_1 >> 5;
  iVar1 = (param_2 >> 5) - param_1;
  if (param_1 <= param_2 >> 5) {
    param_1 = param_1 << 5;
    iVar1 = iVar1 + 1;
    do {
      coproc_moveto_Invalidate_Data_Cache_by_MVA(param_1);
      param_1 = param_1 + 0x20;
      iVar1 = iVar1 + -1;
    } while (iVar1 != 0);
  }
  return param_1;
}


/* 2ce8:dcache_drop */

uint dcache_drop(uint param_1,uint param_2)

{
  int iVar1;
  
  param_1 = param_1 >> 5;
  iVar1 = (param_2 >> 5) - param_1;
  if (param_1 <= param_2 >> 5) {
    param_1 = param_1 << 5;
    iVar1 = iVar1 + 1;
    do {
      coproc_moveto_Invalidate_Entire_Data_by_MVA(param_1);
      param_1 = param_1 + 0x20;
      iVar1 = iVar1 + -1;
    } while (iVar1 != 0);
  }
  return param_1;
}


/* 2d40:icache_flush */

int icache_flush(void)

{
  uint in_cpsr;
  
  coproc_moveto_Invalidate_Entire_Instruction(0);
  return (uint)(byte)(((int)in_cpsr < 0) << 4 | ((in_cpsr >> 0x1e & 1) != 0) << 3 |
                      ((in_cpsr >> 0x1d & 1) != 0) << 2 | ((in_cpsr >> 0x1c & 1) != 0) << 1 |
                     (in_cpsr >> 0x1b & 1) != 0) << 0x1b;
}


/* 91b864:loader_v */

void loader_v(undefined4 param_1,undefined4 param_2,undefined4 param_3,undefined4 param_4)

{
  undefined4 *unaff_r4;
  uint in_lr;
  
  hook_tick();
                    /* WARNING: Could not recover jumptable at 0x003055f8. Too many branches */
                    /* WARNING: Treating indirect jump as call */
  (*(code *)(in_lr & 0xfffffffc))(*unaff_r4,param_2,1,param_4);
  return;
}


/* 91b884:hook_tick */

void hook_tick(void)

{
  uint *puVar1;
  int iVar2;
  uint uVar3;
  uint uVar4;
  undefined4 uStack_14;
  
  puVar1 = puRam0091b930;
  uStack_14 = 0;
  uVar3 = *puRam0091b930;
  if (*piRam0091b934 != 0) {
    return;
  }
  if ((int)uVar3 < 0) {
    return;
  }
  uVar4 = 0;
  if (*piRam0091b938 == 1) {
    iVar2 = ready();
    if (iVar2 == 0 || uVar3 == 4) {
      return;
    }
    if (uVar3 < 0x100) {
      if (2 < uVar3) {
        return;
      }
      uVar4 = 4;
      *puVar1 = uVar3 + 0x80000001;
      iVar2 = work_post(uRam0091b93c,&uStack_14,4);
      if (iVar2 == 0) {
        return;
      }
      if ((*puVar1 & 0xff) < 3) {
        uVar4 = *puVar1 & 0xff | 0x2000;
      }
    }
    else {
      uVar4 = uVar3 - 0x100;
    }
  }
  *puVar1 = uVar4;
  return;
}


/* 91b940:ready */

bool ready(void)

{
  bool bVar1;
  int *piVar2;
  
  bVar1 = false;
  piVar2 = piRam0091b980;
  if (piRam0091b980[1] == 1) {
    piVar2 = (int *)*piRam0091b980;
  }
  if (piRam0091b980[1] == 1 && piVar2 == (int *)0x1) {
    if (*piRam0091b984 == 1) {
      bVar1 = *pcRam0091b988 == '\0';
    }
    return bVar1;
  }
  return false;
}


/* 91b98c:plus_load */

void plus_load(void)

{
  int *piVar1;
  uint *puVar2;
  uint uVar3;
  undefined4 uVar4;
  int iVar5;
  uint uVar6;
  uint uVar7;
  int *piVar8;
  uint uVar9;
  int iVar10;
  bool bVar11;
  undefined4 uStack_34;
  undefined4 uStack_30;
  undefined4 uStack_2c;
  uint uStack_28;
  
  puVar2 = puRam0091bb8c;
  piVar1 = piRam0091bb88;
  if (*piRam0091bb88 != 0) {
    return;
  }
  if (*puRam0091bb8c < 0x80000000) {
    return;
  }
  iVar5 = ready();
  if (iVar5 != 0) {
    uStack_2c = 0;
    uStack_28 = 0;
    uStack_30 = 0;
    uStack_34 = 0;
    iVar5 = file_open(&uStack_34,uRam0091bb90,0);
    if (iVar5 == 0) {
      uVar6 = file_size(&uStack_34);
      uVar3 = uRam0091bb94;
      if ((uVar6 - 0x40 < 0xfcfc1) && ((uVar6 & 3) == 0)) {
        uVar9 = uVar6 + uRam0091bb94;
        iVar10 = uVar9 - 1;
        dcache_clean(uRam0091bb94,iVar10);
        iVar5 = file_read(&uStack_34,piRam0091bb98,uVar6);
        uVar7 = file_close(&uStack_34);
        uVar4 = uRam0091bbac;
        if (iVar5 == 0) {
          uVar7 = uStack_28;
        }
        if (iVar5 != 0 || uVar7 != uVar6) goto LAB_0091ba5c;
        iVar5 = *piRam0091bb98;
        bVar11 = iVar5 == iRam0091bb9c;
        if (bVar11) {
          iVar5 = piRam0091bb98[1];
        }
        if (bVar11 && iVar5 == 1) {
          uVar7 = piRam0091bb98[2];
          bVar11 = uVar7 == uVar6;
          if (bVar11) {
            uVar7 = piRam0091bb98[3];
          }
          if ((((bVar11 && uVar7 == uVar3) && (uVar3 + 0x20 <= (uint)piRam0091bb98[4])) &&
              ((uint)piRam0091bb98[4] < uVar9)) &&
             ((((piRam0091bb98[4] & 3U) == 0 && (piRam0091bb98[6] == iRam0091bba0)) &&
              (*(int *)((piRam0091bb98[4] + 0x1ffffffcU & 0x1fffffff) + 0x40000000) == iRam0091bba4)
              ))) {
            uVar6 = uVar6 >> 2;
            iVar5 = 0;
            piVar8 = piRam0091bb98;
            do {
              uVar6 = uVar6 - 1;
              iVar5 = *piVar8 + iVar5;
              piVar8 = piVar8 + 1;
            } while (uVar6 != 0);
            if (iVar5 == 0) {
              *piVar1 = 1;
              *puVar2 = 4;
              *puRam0091bba8 = uVar4;
              dcache_drop(0x26288,0x2628b);
              dcache_drop(uVar3,iVar10);
              icache_flush();
              (*(code *)piRam0091bb98[4])();
              return;
            }
          }
        }
      }
      else {
        file_close(&uStack_34);
      }
      *puVar2 = 4;
      return;
    }
  }
LAB_0091ba5c:
  uVar6 = 4;
  if ((*puVar2 & 0xff) < 3) {
    uVar6 = *puVar2 & 0xff | 0x2000;
  }
  *puVar2 = uVar6;
  return;
}


/* 191bb4:clock_ms */

void clock_ms(undefined4 param_1,undefined4 param_2,undefined4 param_3)

{
  undefined4 uStack_c;
  undefined4 uStack_8;
  
  uStack_c = param_2;
  uStack_8 = param_3;
  clock_snapshot(&uStack_c);
  clock_scale(uStack_8,uStack_c,1000);
  return;
}


/* 191bd4:clock_us */

void clock_us(undefined4 param_1,undefined4 param_2,undefined4 param_3)

{
  undefined4 uStack_c;
  undefined4 uStack_8;
  
  uStack_c = param_2;
  uStack_8 = param_3;
  clock_snapshot(&uStack_c);
  clock_scale(uStack_8,uStack_c,uRam00191d90);
  return;
}


/* 191a20:clock_scale */

int clock_scale(undefined4 param_1,undefined4 param_2,int param_3)

{
  int iVar1;
  int unaff_r4;
  int unaff_r6;
  bool bVar2;
  
  func_0x003ffde8();
  if ((param_3 != iRam00191d90) && (bVar2 = param_3 == 1000, !bVar2)) {
    iVar1 = func_0x00191dcc(iRam00191d90,uRam00191d9c);
    if (bVar2) goto LAB_00191a84;
    func_0x0018e7b4(param_3,iVar1 * 100);
  }
  unaff_r4 = func_0x0018e7b4();
LAB_00191a84:
  return param_3 * unaff_r6 + unaff_r4;
}


/* 191a8c:clock_snapshot */

undefined8 clock_snapshot(undefined4 param_1,undefined4 param_2)

{
  int *extraout_r1;
  int *piVar1;
  int *unaff_r4;
  int iVar2;
  undefined1 uVar3;
  bool bVar4;
  undefined4 uStack_14;
  undefined4 uStack_10;
  
  uStack_14 = param_1;
  uStack_10 = param_2;
  func_0x00191de4();
  func_0x000057b0(5);
  iVar2 = *piRam00191da0;
  func_0x00005714(5,(int)&uStack_14 + 3);
  func_0x00191dd8();
  func_0x000057b0();
  piVar1 = piRam00191d9c;
  bVar4 = uStack_14._3_1_ != '\0';
  uVar3 = uStack_14._3_1_ == '\x01';
  if ((bool)uVar3) {
    unaff_r4[1] = iVar2 + 1;
    func_0x00191dfc(*piVar1 + *unaff_r4);
    if (bVar4) {
      return CONCAT44(uStack_10,uStack_14);
    }
  }
  else {
    func_0x00191dfc(*unaff_r4);
    piVar1 = extraout_r1;
    if (bVar4) {
      piVar1 = piRam00191da0;
    }
    unaff_r4[1] = iVar2;
    if (bVar4) {
      uVar3 = iVar2 == *piVar1;
    }
    if ((bool)uVar3) {
      return CONCAT44(uStack_10,uStack_14);
    }
  }
  clock_snapshot();
  return CONCAT44(uStack_10,uStack_14);
}


/* 26ca4:sync_file_job */

int sync_file_job(void)

{
  undefined4 uVar1;
  int iVar2;
  char in_NG;
  undefined1 in_ZR;
  char in_OV;
  undefined1 uVar3;
  undefined4 uStack_218;
  undefined1 auStack_214 [516];
  int iStack_10;
  
  iStack_10 = func_0x002fdcf4();
  if (!(bool)in_ZR) {
    uStack_218 = 0x16;
    func_0x00118374();
    if (!(bool)in_ZR && in_NG == in_OV) {
      func_0x0018db50(auStack_214);
    }
    func_0x00026dc4();
    func_0x001958c8();
    func_0x003be3c4();
    uVar1 = func_0x001957ac();
    func_0x00350910(uVar1,uRam00026d50);
    iVar2 = func_0x00198e8c();
    uVar3 = iVar2 == 0;
    if ((bool)uVar3) {
      uVar1 = func_0x00126d64(*puRam00026d54,&uStack_218,0x20c);
      func_0x00395e58(uVar1,uRam00026d50);
      func_0x00198d04();
    }
    uVar1 = func_0x00026da8();
    iStack_10 = func_0x0001ee0c(uVar1,2);
    if (!(bool)uVar3) {
      if (iStack_10 == -0x32) {
        iStack_10 = 4;
      }
      else {
        iStack_10 = 1;
      }
    }
  }
  return iStack_10;
}


/* 315560:file_seek */

void file_seek(int param_1,int param_2,undefined4 param_3)

{
  if (param_2 == 0) {
    *(undefined4 *)(param_1 + 8) = 0;
  }
  func_0x003153d8(param_1,*(undefined4 *)(param_1 + 4),*(undefined4 *)(param_1 + 8),param_2,param_3)
  ;
  return;
}


/* 261d0:main_loop */

/* WARNING: Removing unreachable block (ram,0x0002629c) */

void main_loop(void)

{
  undefined4 uVar1;
  undefined4 uVar2;
  char in_NG;
  undefined1 in_ZR;
  char in_OV;
  undefined1 uVar3;
  uint uStack_2c;
  undefined4 uStack_28;
  undefined4 uStack_24;
  undefined4 uStack_20;
  undefined4 uStack_1c;
  undefined4 uStack_18;
  undefined4 uStack_c;
  
  func_0x00028570(0);
  func_0x00028a94(0);
  func_0x00026acc();
  func_0x000252f4();
  uVar1 = func_0x0014de70();
  if ((bool)in_ZR) {
    func_0x00126c40(100,0x1c);
    uVar1 = func_0x000266d8();
    if ((bool)in_ZR) {
      do {
                    /* WARNING: Do nothing block with infinite loop */
      } while( true );
    }
  }
  uVar3 = 0;
  uVar2 = 0x20;
  uVar1 = func_0x0018698c(uVar1,uRam00026630);
  func_0x00033f1c(uVar1,uRam00025b90);
  if ((bool)uVar3 || in_NG != in_OV) {
    uStack_28 = func_0x0011b9d8();
    uStack_20 = uRam00025b94;
    uStack_1c = 0x13;
    uStack_18 = 0x800;
    uStack_24 = uVar2;
    uStack_c = uStack_28;
    uVar1 = func_0x00002eac(&uStack_28);
    func_0x00350900(uVar1,uRam00025b90);
    if ((bool)uVar3 || in_NG != in_OV) {
      do {
                    /* WARNING: Do nothing block with infinite loop */
      } while( true );
    }
    func_0x00395e64();
    func_0x0000312c();
  }
  func_0x0010a02c(4);
  do {
    loader_v(100,0xffffffff);
    func_0x00195974();
    uVar3 = true;
    func_0x00033b58();
    if (!(bool)uVar3) {
      do {
        func_0x002f6f5c();
        func_0x002fe84c();
        func_0x000f0a04();
        func_0x00195b38();
        uVar3 = (uStack_2c & 0x100) == 0;
      } while (!(bool)uVar3);
      func_0x000b49e0();
    }
    func_0x000ee9ec();
    if (!(bool)uVar3) {
      func_0x00021438();
    }
  } while( true );
}

