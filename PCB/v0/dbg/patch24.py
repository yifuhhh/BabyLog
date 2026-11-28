#!/usr/bin/env python3
"""P11: L1 车道条带禁走线, 恢复 P10 全面禁孔 (槽位表废弃)
根因: 0.5 列距下邻列下行走线 vmap 环 0.577 必封本列槽位窗 (0.5<0.577),
槽位怎么排都无解. P11 改为: 条带 y15..17.05 x±7 禁 L1 (防车道墙),
仅豁免本列 ±0.125 穿越; 下行全程 L1 纯走线无需带内过孔; 邻列平行
L1 下行线距 0.5 > 0.3 环互不封. L2 车道/北场开放."""
P = '/Users/huangyifu/Documents/Projects/BabyLog/PCB/gen_babylog.py'
src = open(P).read()

# ---- 1. lane_keepout 函数 (插在 tail_keepout 定义后) ----
OLD1 = """    # U4 南缘逃逸条带专属: 仅 EPD 网可用. VBAT_SW x=13 竖干线曾封死
    # pin18-21 全部狗骨逃逸格 (含过孔掩膜环), 条带永久保护南向逃逸.
    U4_ESC_NETS = {"EPD_NDC", "EPD_NCS", "EPD_SCK", "EPD_SDA"}"""
NEW1 = """    # P11: 车道条带 L1 禁走线. log23 破案: 0.5 列距下, 邻列走廊
    # 下行走线 (合法, 在自己 ±0.36 走廊内) 的 vmap 环 0.577 必封本列
    # 槽位窗 (0.5<0.577) -> 槽位方案数学无解; 且 L1 车道墙 (placed
    # 横贯走线 + 0.3 环) 封死 L1 入口 -> 全网只能 L2 抵达而 glay=1
    # 拒收 = 600k 爆炸. 改为: 条带 y15..17.05 对所有网禁 L1, 仅豁免
    # 本列 ±0.125 纵向穿越; 车道横移全走 L2 (北场开放), 列内 L1
    # 纯走线下行至桩端, 无需带内过孔 -> P10 恢复全面禁孔.
    def lane_keepout(g, net):
        cols = ([p["cx"] for p in allpads
                 if p["ref"] == "FPC1" and p["net"] == net and
                 not p["thru"]]
                if (net in TAIL_NETS and net != "GND") else [])
        for ii in range(gix(-7.0), gix(7.0) + 1):
            if any(abs(cellx(ii) - c) <= 0.125 for c in cols):
                continue
            base = ii * NYG
            for jj in range(giy(15.0), giy(17.05) + 1):
                g[base + jj] = 1
    # U4 南缘逃逸条带专属: 仅 EPD 网可用. VBAT_SW x=13 竖干线曾封死
    # pin18-21 全部狗骨逃逸格 (含过孔掩膜环), 条带永久保护南向逃逸.
    U4_ESC_NETS = {"EPD_NDC", "EPD_NCS", "EPD_SCK", "EPD_SDA"}"""
assert src.count(OLD1) == 1, "锚点1: %d" % src.count(OLD1)
src = src.replace(OLD1, NEW1)

# ---- 2. route_net 应用 lane_keepout 到 g1 ----
OLD2 = """        g1, g2 = build_grid(net, w, clr, allpads, bodies)
        tail_keepout(g1, net)
        tail_keepout(g2, net)"""
NEW2 = """        g1, g2 = build_grid(net, w, clr, allpads, bodies)
        tail_keepout(g1, net)
        tail_keepout(g2, net)
        lane_keepout(g1, net)"""
assert src.count(OLD2) == 1, "锚点2: %d" % src.count(OLD2)
src = src.replace(OLD2, NEW2)

# ---- 3. P10' 槽位机械 -> P10'' 全面禁孔 ----
i0 = src.find("        # P10': 禁带内禁孔, 仅豁免本网梳齿列心槽位三格.")
i1 = src.find("        for _vi in range(gix(-7.0), gix(7.0) + 1):", i0)
assert 0 < i0 < i1
i2 = src.find("            vmap[_vb + _vj] = 1", i1) + len("            vmap[_vb + _vj] = 1")
assert i2 > i1
NEW3 = """        # P11: 梳带全面禁孔. lane_keepout 已开 L1 纯走线下行通道
        # (本列 ±0.125 穿越豁免), 带内过孔不再必要; 槽位窗方案废弃
        # (0.5 列距 + 0.577 走线环数学无解, 见 lane_keepout 注释).
        for _vi in range(gix(-7.0), gix(7.0) + 1):
            _vb = _vi * NYG
            for _vj in range(giy(17.0), giy(38.5) + 1):
                vmap[_vb + _vj] = 1"""
src = src[:i0] + NEW3 + src[i2:]

import ast
ast.parse(src)
open(P, 'w').write(src)
print("P11 写入完成")
