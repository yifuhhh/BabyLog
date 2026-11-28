# BabyLog v3 原理图修订与 ERC 复验

**随附 KiCad 工程已通过默认电气规则检查（ERC），0 个错误、0 个警告。** 解压整个工程包，打开 `BabyLog-v3.kicad_pro` 即可复查。EasyEDA 原生工程和 KiCad 工程都保留了 NOTE4 样例的 168 个位号和 113 个网络。159 个位号已有封装，另有 9 个位号在转 PCB 前需要确认。[KiCad 工程包](../BabyLog-v3-KiCad.zip) · [EasyEDA Pro 工程](../BabyLog-v3.epro2) · [电路图 PDF](../BabyLog-v3.pdf)

## 电气修正

| 原检查发现 | 本次修改及验证 |
|---|---|
| 功能模块页有 9 个导线自由端 | 将 NFC_FD、NFC_PWR、KEY_ENTER、KEY_PGUP、KEY_ESP32_EN、PA_CTRL、MIC_P、OUT_P、OUT_N 的端口锚点移到导线末端。原来的 684 段导线全部保留，自由端告警降至 0。 |
| 芯片引脚类型和电源驱动不完整 | 按器件引脚和实际接法标注全部 494 个器件引脚。为电池与 USB 输入、降压电感、磁珠、二极管及受控电源开关等 10 个供电边界记录供电路径。KiCad 使用 9 个有物理依据的电源标记，直接供电的 U4.23（GPIO21）则在板级符号中标为电源输出。 |
| RTC_INT 的开漏输出需要上拉 | 保留 U7.3 开漏输出和 U4.5 输入，在图上注明 GPIO5 的片内上拉。KiCad 的等效上拉连接到 3V3；它是固件配置的模型，不占 PCB 焊盘，也不计入 BOM。 |
| KiCad 导入丢失 12 个 NC 标记，库定义与图中缓存不一致 | 在随附工程恢复这 12 个原生的有意未连接标记，同步工程符号库与图纸内的符号定义，并修正导入造成的图纸上下翻转。工程保留默认 ERC 规则，无新增规则豁免。 |

GPIO5 的上拉由 NOTE4 参考固件在 RTC 驱动初始化时启用；若更换固件，需要保留这项配置。[NOTE4 RTC 驱动](https://github.com/itopinion/zectrix-note4-epd-demo/blob/ca285c98ed0641f86780edb1f5ec77b0335fe649/components/zectrix_board/rtc_pcf8563.cc#L48)

## 选型与封装

| 位号 | 修订选型 |
|---|---|
| R42 | 按原 BOM 的首选阻值 100 Ω 选用 C25076（0402、1%）。原料号 C11702 对应备选的 1 kΩ。[器件资料](https://www.lcsc.com/product-detail/Chip-Resistor-Surface-Mount-UniOhm_100R-1000-1_C25076.html) |
| L1、L3 | 共用 2.2 µH 的 MPN3015S2R2MT（C52024133），按原厂推荐焊盘绘制。饱和电流额定值 4.0 A，温升电流额定值 2.0 A；选型针对默认 1.5 A 充电及 1.2 A 降压配置，更高充电电流需重新评估。[制造商数据表](https://datasheet.lcsc.com/datasheet/pdf/754106889b2df69fafe5439fee7bf1b6.pdf?productCode=C52024133) |
| U2 | 已将 ETA3427S2F 对应到 C22384465 和 SOT-23-5 封装。[器件资料](https://www.lcsc.com/product-image/C22384465.html) |
| J3 和 9 个不贴装位 | J3 采用 1×6、2.00 mm 间距、1.00 mm 成品孔的调试接口。9 个不贴装位沿用相邻已装器件系列的焊盘作为新版设计选择，均保持不贴装。 |

**待确认的 9 个位号**可从器件属性中的 `PCB hold` 查到原因。USB1 需要核对合并的 VBUS/GND 焊脚与原符号独立触点的映射，工程已清空其待定采购料号。FPC1 需要确认接触面；SW1、SW2、SW3 需要确认固定脚、开关触点和高度；MIC1 需要确认声孔和焊盘；L2 需要确定具体器件；AC0 需要天线铜形与调谐资料。U6 保留参考图上的 0 号连接以便对照；若采用 NXP 的 XQFN8，中心金属不可焊，不可把该连接映射成中心焊盘。[NXP 数据手册 §7.1.1](https://www.nxp.com/docs/en/data-sheet/NT3H2111_2211.pdf) · [逐位号选型和封装清单](device-audit.csv)

封装来源含 **嘉立创EDA/EasyEDA官方库（JLCEDA/EasyEDA Official Library）**。对已绑定的 24 种封装独立核对了两种 EDA 文件的 150 个物理焊盘，检查编号、形状、尺寸、位置、方向及 J3 钻孔。当前结果覆盖原理图和封装数据；PCB 布线、天线谐振与实板温升另行验证。[嘉立创EDA](https://lceda.cn/) · [EasyEDA](https://easyeda.com/)

## EasyEDA 原生 DRC（2026-11-27）

首次在 EasyEDA Pro 桌面端执行原理图 DRC，得到 56 项：9 项致命（缺封装）、2 项错误（92 个网络标识没有名称）、45 项警告（40 根单网络导线 + 5 批器件标准化建议）。[首次执行原始日志](EasyEDA-DRC-2026-11-27.txt)

**根因**：KiCad 导入器为全部 92 个电源/地网络标志只写入 `Global Net Name` 属性，没有写 EasyEDA 电气识别所需的 `Name` 属性，导致标志在 EasyEDA 中电气上无效。由此派生两类报告：标志本身报"网络标识没有名称"（92 个，电源页 53 + 功能模块页 39）；失去标志后仅剩 1 个元件引脚的网络报"单网络导线"（40 根，电源页 25 + 功能模块页 15，R1、R2、C4、Q6、U6、U4 等接 GND/3V3 的支路）。

**修复**：为 92 个标志实例补写 `Name` 属性（值等于各自的 `Global Net Name`，属性设为不可见，图面外观与 KiCad 版一致）。修复按 EasyEDA 工程源格式直接编辑 `.epro2` 内的记录流完成，只新增这 92 条属性记录，不动任何导线、元件与符号几何。修复后文件的 SHA-256 为 `956f6aa69515b9704c05cf3c80be62dba5bde307d1a5d6f96ff49e2c375c150b`。

**离线复核**：按 EasyEDA 电气语义（无 `Name` 的标志引脚视为无效）对修复前后文件各做连通性分析。修复前：25 + 15 = 40 个网络仅含 1 个有效元件引脚，与 DRC 的 40 根单网络警告逐项吻合；修复后：两页 121 + 137 个网络均无单有效引脚网络，92 个标志全部携带有效 `Name`。

**保留项**：

- 9 项缺封装致命错误按 `PCB hold` 保留，待物理确认后在 EasyEDA 中绑定（原因见上节"选型与封装"与 [device-audit.csv](device-audit.csv)）。
- 5 批器件标准化警告为 KiCad 导入属性与立创商城编号不匹配的建议性提示，不影响电气或封装数据，保留不改；如需消除可在 EasyEDA 库中逐个重新匹配器件。

修复后的工程需在 EasyEDA 中关闭旧工程重新打开并重跑 DRC 验证：预期"网络标识没有名称"与"单网络导线"两类报告全部消除，剩余 9 项缺封装与 5 批标准化建议。

## 复现与对照

| 检查输入 | 实测结果 |
|---|---|
| 随附 KiCad 工程 | KiCad 9.0.8 与 10.99.0 默认 ERC 都为 0 错误、0 警告。最终交付包在新目录解压后再次通过。导出网表中 482 个已接引脚、12 个 NC、113 个网络与样例逐脚匹配。[交付包 ERC 原始报告](KiCad-ERC.json) |
| 修订版 .epro2 直接导入 KiCad 10.99，接入配套封装库 | 原生输入已消除 9 个自由端。导入器仍不能完整传递引脚类型、供电模型及实例 NC，也会产生库缓存差异。这种直接导入方式有 50 个错误、625 个警告；随附 KiCad 工程补全了上述数据。[直接导入对照报告](KiCad-direct-import-ERC.json) |
| 三个单独的故障副本 | 断开 L2.2 后检出未连接引脚；将 U3.2 改为输出后检出与 U4.22 的输出冲突；移除 GPIO5 片内上拉模型后检出输入未驱动。三次都返回违规退出码 5。 |

在解压后的工程目录中运行：

```sh
kicad-cli sch erc --severity-all --exit-code-violations --format json -o ERC.json BabyLog-v3.kicad_sch
```

首次复核的 EasyEDA 工程 SHA-256 为 `ac3f589523eef47e3a8b201bc364d9840f4ce1d0c49a3e2f57a55aea6f789de8`。2026-11-27 晚补做 EasyEDA 原生 DRC 并修复网络标志缺失（见上节），修复后工程 SHA-256 为 `956f6aa69515b9704c05cf3c80be62dba5bde307d1a5d6f96ff49e2c375c150b`。
