# BabyLog PCB（嘉立创EDA专业版工程）

## 文件说明

| 文件 | 说明 |
|------|------|
| `BabyLog.epro` | **成品工程文件**，直接用嘉立创EDA专业版打开 |
| `BabyLog.epru` | 工程记录文件（.epro 的内部成员，单独也可用 文件→导入 打开） |
| `gen_babylog.py` | 生成器脚本，`python3 gen_babylog.py` 重新生成上述文件 |
| `pcb_raw.py` | 从真实嘉立创EDA工程提取的层叠/规则记录（供生成器引用） |

## 如何打开

1. 打开 Chrome 网页版嘉立创EDA专业版（`嘉立创EDA(专业版).app`）
2. 菜单 **文件 → 打开 → 项目**，选择 `BabyLog.epro`
3. 工程含 3 页原理图 + 1 个 PCB

## 设计概览

- **板子**：88 × 68 mm，4 层（Top / GND / 3V3 / Bottom），内电层已铺铜
- **主控**：U4 = ESP32-S3-WROOM-1-N16R8
- **电源**：USB-C（TP4056 充电 + 软开关机电路 SY8088 稳压）
- **显示**：J=FPC1，24 pin 0.5mm，适配 **4.2 寸电子墨水屏**（含 GDR/RESE 高压电荷泵：PREVGH/PREVGL/VCOM 由 3V3_EPD 升压产生）
- **NFC**：U6 + 板载天线 ANT1
- **RTC**：U7 PCF8563 + 纽扣电池（J4）二极管或门供电
- **音频**：U3 ES8311 codec + U5 NS4160 功放 + 麦克风 MIC1 / 喇叭 J2
- **按键**：SW6 开机、SW2/4/5 功能键、SW3 复位(EN)
- **无温湿度传感器**（按需求删除）

原理图分 3 页：电源 / 核心 / 音频+墨水屏。PCB 已完成全部 109 个元件的布局（无重叠），**未布线**——打开后先 DRC，再手工或自动布线。

**DRC 状态**：原理图 DRC 已全清（0 致命 / 0 错误 / 0 警告）。图框采用"特殊器件"模式（占位封装 FR-A3 + 不转 PCB + 不进 BOM），NC 引脚已放置非连接标志。

## ⚠️ 打开后必须核对的项

1. **FPC1 引脚顺序**：4.2 寸屏（SSD1683/GDEW042T2 等）各家的 FPC 引脚定义不同，务必对照你选定屏的 datasheet 核对 24 pin 顺序（尤其 VSH/VSL/VCOM/PREVGH/PREVGL/GDR/RESE_N）。
2. **电荷泵**：L2/Q10/D4/D5/D6/C25/C26/C27 的拓扑参考了常见 SSD1683 驱动原理图，MOS 与二极管方向、电感量(68µH)请再核对一次。
3. **封装为近似值**：USB-C 16P、滑动开关 SW1、FPC 座、WROOM-1 天线区是按常见规格画的，投板前用立创商城选定具体型号并核对焊盘。
4. **WROOM-1 天线区**：模块顶部天线区域禁止铺铜，布线时避开。
5. **ES8311**：DVDD 在原理图中接到了 AVDD_3V3（3.3V）。部分应用要求 DVDD=1.8V，若需要请加 LDO。
6. **QFN-20（U3）1 脚方向**：布局时确认丝印圆点与实际芯片对齐。
7. **LED_G=IO41**、J3 UART 使用 IO3，与原 Circuit.pdf 一致；若固件改动请同步修改网络。

## 重新生成

```bash
cd /Users/huangyifu/Documents/Projects/BabyLog/PCB
python3 gen_babylog.py
```

修改网络表/布局/封装请直接编辑 `gen_babylog.py` 中的 `INSTS` / `PCB_POS` / `FPS` 数据表。
