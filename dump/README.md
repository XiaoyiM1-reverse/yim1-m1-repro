# 小蚁 M1 真机 NAND 全分区 Dump 备份

> 本备份长期保留在公开仓库 [XiaoyiM1-reverse/yim1-m1-repro](https://github.com/XiaoyiM1-reverse/yim1-m1-repro) 中，供小蚁 M1 固件逆向研究与真机恢复参考。

## 基本信息

- 压缩包：`dump/DUMP.zip`（**8,505,887 B / 8.11 MB**）
- SHA-256：`8E28E3B2F360CABDC829E6468D4D41B9593105B624EDC03B12DE52C0D223AB54`
- 探测日志：`dump/PROBE.LOG`
- 采集时固件版本：`fw_ver=3.2-f2`
- NAND 几何参数：`nand_blk_pages=64`，`nand_total_sec=0x0003E800`
- 汇总结果：`ok=14 bad=1 sec_done=210696 total_ms=38304`

## 压缩包内 16 个文件

| 文件名 | 原始大小 | 压缩后 | 驱动号 | 读取状态 | 说明 |
|---|---:|---:|---|---|---|
| `PTBL.BIN` | 4,096 B | 159 B | `0x00` | OK | 分区表（magic=`@PEI`, ver=1, count=13） |
| `IPL.BIN` | 131,072 B | 32,842 B | `0x64` | OK | 初始引导加载器 |
| `BOOT.BIN` | 524,288 B | 119,201 B | `0x66` | OK | Bootloader |
| `CAMADJ.BIN` | 262,144 B | 49,303 B | `0x67` | OK | 相机校准数据 |
| `CAMDEF.BIN` | 262,144 B | 502 B | `0x68` | **PARTIAL** | `ok=320 bad=192`（坏块 LBA `0x40`/`0x80`） |
| `FIRM.BIN` | 74,186,752 B | 8,252,167 B | `0x69` | OK | 主固件分区 |
| `DEBUG.BIN` | 10,485,760 B | 11,756 B | `0x6B` | OK | 全 `0xFF` |
| `USER.BIN` | 2,097,152 B | 2,523 B | `0x6C` | OK | 用户配置区 |
| `ARM926_1.BIN` | 2,097,152 B | 2,348 B | `0x71` | OK | 全 `0xFF` |
| `ARM926_2.BIN` | 2,097,152 B | 2,348 B | `0x72` | OK | 全 `0xFF` |
| `ARM9.BIN` | 2,097,152 B | 2,348 B | `0x73` | OK | 全 `0xFF` |
| `DATA0.BIN` | 10,485,760 B | 23,418 B | `0x75` | OK | 数据区 0 |
| `DATA1.BIN` | 1,048,576 B | 1,172 B | `0x76` | OK | 全 `0xFF` |
| `DATA2.BIN` | 1,048,576 B | 1,172 B | `0x77` | OK | 全 `0xFF` |
| `DATA3.BIN` | 1,048,576 B | 1,172 B | `0x78` | OK | 全 `0xFF` |
| `PROBE.LOG` | 7,875 B | 1,352 B | — | — | 分区探测与校验日志 |

注：`FIRM2`（`drv=0x74`）`sectors=0` 已跳过。
