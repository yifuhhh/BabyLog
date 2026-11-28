
# P9: 北缘高速否决 (rim 仅 2.4mm 高, 9 逃逸网+东行电源网穿行互堵, log19
#     VCOM/PREVGH 入口每轮必败, 3V3_EPD pops 600k 超限, 11 失败).
#     改为: 全引脚回南梳口, P7 禁带底边 19.5 -> 17.0 下延:
#     - 列走廊纵深 +2.5mm, 水平穿越全部压到 y<17 开阔区
#     - 暂存区 1.75mm -> 3mm+, 7 东行车道 + 5 南行 + 2 西行自然错层
#     - 所有俯冲 (x>10.95) 均在禁带东侧, 车道在上俯冲向上, 交叉拓扑归零
SRC = "/Users/huangyifu/Documents/Projects/BabyLog/PCB/gen_babylog.py"
src = open(SRC).read()

def rep(old, new, cnt=1):
    assert src.count(old) == cnt, "anchor not unique/found: %r (count=%d)" % (
        old[:60], src.count(old))
    return src.replace(old, new, cnt)

# ---- A) 北缘逃逸停用: FPC_NORTH 置空 (保留管线, 分支不触发) ----
src = rep(
"""# P8: 北缘逃逸引脚 (焊盘顶 38.45 至板边 42 是空闲顶边走廊):
# 东行网(VSH/VSL/VCOM/PREVGH/PREVGL/GDR/RESE_N)目标全在东北,
# NRES 目标在西北, 3V3_EPD p19 目标在东侧 L2/Q5 — 全部无需过南梳口,
# 梳口只留 U4 南行网 (SDA/SCK/NCS/NDC/BUSY) + 3V3_EPD p1 西行, 交叉拓扑归零.
FPC_NORTH = (8, 11, 12, 13, 14, 15, 16, 17, 19)
""",
"""# P8 试验北缘逃逸, log19 证伪: 顶边走廊仅 2.4mm 高, 逃逸网互堵
# (VCOM/PREVGH 入口必败, 3V3_EPD 600k pops). P9 停用: 置空元组,
# find_entry 北缘分支与预扇出跳过逻辑保留但不触发, 全引脚回南梳口.
FPC_NORTH = ()
""")

# ---- B) P7 禁带底边下延 19.5 -> 17.0 (暂存区加高, 穿越压到开阔区) ----
src = rep(
"""        # P7: 梳区私有列走廊. 整个梳区 (y FPC_STUB_TY-0.5..38.5, x±7)
        # 对所有网禁行; 尾网仅豁免自有列 x±0.36 (逃逸必经). 北向目标
        # (R22/Q10) 绕行梳外, 杜绝任何走线横贯梳区挡别网扫描线.
        if net == "GND":
            lo, hi = 27.3, 30.2
        else:
            lo, hi = FPC_STUB_TY - 0.5, 38.5
""",
"""        # P7: 梳区私有列走廊. 梳区 (x±7) 对所有网禁行; 尾网仅豁免自有列
        # x±0.36 (逃逸必经). 北向目标 (R22/Q10) 绕行梳外, 杜绝任何走线
        # 横贯梳区挡别网扫描线.
        # P9: 禁带底边 19.5 -> 17.0: 列走廊纵深 +2.5mm, 一切水平穿越
        # 被压到 y<17 开阔区, 车道错层空间 1.75mm -> 3mm+开阔场,
        # 根治 log18 梳口 (y18..19.4) 7 东行网互封扫描线的死局.
        if net == "GND":
            lo, hi = 27.3, 30.2
        else:
            lo, hi = 17.0, 38.5
""")

# ---- C) bump 豁免带同步下延 ----
src = rep(
"""                   FPC_STUB_TY - 0.5 <= celly(jj) <= 38.5:
""",
"""                   17.0 <= celly(jj) <= 38.5:
""")

import ast
ast.parse(src)
open(SRC, "w").write(src)
print("P9 patch applied OK")
