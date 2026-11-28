# ZECTRIX NOTE4 开发套件（PCB V1.0）BOM 与阻容参数推导说明

修订原理图将 R42 的首选 100 Ω 对应到 C25076，L1/L3 改选 C52024133，U2 对应 C22384465。USB1 的参考料号仍需核对触点与焊盘。原 CSV 和 Excel 保留 NOTE4 参考 BOM；修订版的采购料号与封装见[逐位号清单](../Schematics/DRC/device-audit.csv)。

本目录基于本地原理图 `Circuit.pdf`（`ZecTrix_Note4_V1.0`，更新日期 `2026-03-13`）、[ZECTRIX NOTE4 开发套件开发指南](https://wiki.zectrix.com/zh/software/note4-development-guide)、实物丝印核验及各芯片官方 Datasheet 整理生成。

## 文件清单

- `ZecTrix_Note4_V1.0_BOM.xlsx`：6 工作表 Excel BOM（汇总统计、168 项完整明细、**阻容电感参数推断专表**、按推荐值合并的采购 BOM、整机外设与结构件、GPIO 引脚映射）
- `ZecTrix_Note4_V1.0_BOM.csv`：含推荐阻容值与置信度的完整 168 项 CSV 清单

## 关键阻容与电感参数推导汇总（按模块）

| 模块 | 核心 IC / 规范 | 关键推荐值 | 权威来源 |
| --- | --- | --- | --- |
| **充电管理** | `U1` = IP2332 | `R22=2.4kΩ`（1.5A 默认）、`R21=10kΩ`（无 NTC）、`C13/C15=10μF/16V`、`L1=2.2μH (>3.5A)`、`C12/R25/C17/R28/C21=DNP` | [IP2332 数据手册 V1.00](http://www.szkfx.com/Uploads/product_pdf/1718104791_30056.pdf) |
| **3.3V 降压** | `U2` = ETA3427S2F | `R32=3.09MΩ (1%)`、`R33=1MΩ (1%)`、`C26/C28=10μF`、`C27/C30=0.1μF`、`C32=22pF`、`C29=DNP`、`L3=2.2μH` | [ETA3427S2F 数据手册](https://uploadcdn.oneyac.com/attachments/files/brand_pdf/eta/6E/C2/ETA3427S2F.pdf) |
| **ESP32-S3 / USB / 按键** | `U4` = ESP32-S3 N16R8 | `R1/R2=5.1kΩ`（USB-C）、`R17/R18=22Ω`、`R39=10kΩ + C52=1μF`（EN 复位）、`R47=499Ω`、`C43/C44=10μF+0.1μF`、`C6=0.1μF`（ADC）、`R4/R8=100kΩ/100kΩ`、`R45/R46=4.7kΩ` | [ESP32-S3 硬件设计指南](https://docs.espressif.com/projects/esp-hardware-design-guidelines/en/latest/esp32s3/schematic-checklist.html) |
| **音频 CODEC** | `U3` = ES8311 | `C35/C38/C39=1μF`（VMID/ADCVREF/DACVREF）、`C37/C42=0.1μF`、`C36=10μF`、`C33/C34/C40/C41=1μF`、`R34=10kΩ` | [ES8311 用户指南](https://files.waveshare.com/wiki/common/ES8311.user.Guide.pdf) |
| **扬声器功放** | `U5` = NS4150B | `C48/C49=10μF+1μF`、`C47=1μF`、`R40/R43=20kΩ`（Av=300k/Rin）、`C50/C51=0.1μF`、`R41/R44=0Ω 或磁珠`、`C56/C57=1nF`、`R38=100kΩ` | [NS4150B 用户手册](https://dl.espressif.com/dl/schematics/NS4150B.pdf) |
| **墨水屏升压** | `FPC1` (SSD2683) | `C14/C18/C19/C20/C22/C24/C25=1μF/25V~50V`、`C11/C16=1μF/10V`、`C23=4.7~10μF`、`R30=0.47Ω 或 2.2Ω (1%)`、`R29=10kΩ`、`L2=47μH` | [4.2" EPD 规格书参考](https://www.laskakit.cz/user/related_files/gdey042t81.pdf) |
| **NFC / RTC** | `U6` = NT3H2111/2211<br>`U7` = PCF8563 | `C66=10~47pF C0G（需按 PCB 天线实测调谐至 13.56MHz）`、`C65=DNP`、`C71=0.1μF`、`R52=10kΩ`；`C67/C69=12pF`、`C68/C70=1μF+0.1μF` | [NT3H2111/2211](https://www.mouser.com/pdfdocs/NT3H2111_2211.pdf) / [PCF8563](https://www.nxp.com/docs/en/data-sheet/PCF8563.pdf) |

## 打样前重点实测复核项

1. **`R30`（墨水屏 RESE）**：不同批次 SSD/UC 墨水屏驱动 IC 常见为 `0.47 Ω` 或 `2.2 Ω`，建议打样前对照实际采购的 4.2 寸 SSD2683 屏规格书确认。
2. **`C66`（NFC 谐振电容）**：受 PCB 板载线圈 `AC0` 实际电感量与外壳贴合影响，建议用 VNA 实测 13.56 MHz 谐振峰微调（`C65` 为预留并联微调位）。
3. **`R4 / R8`（电池 ADC 分压）**：若固件按 1:1 分压系数换算则用 `100 kΩ / 100 kΩ`；若参考固件中已写死其他分压比，需与固件 `ADC_BAT` 系数保持一致。
4. **`R40 / R43`（NS4150B 增益电阻）**：`Av = 300 kΩ / Rin`，默认推荐 `20 kΩ`（15 倍），可根据实际扬声器音量与失真度在 `10 kΩ–30 kΩ` 间微调。
