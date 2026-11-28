#!/usr/bin/env python3
"""P7: 梳区私有列走廊 (P6 梳齿延长的配套封区)
log17 破案: tail_keepout 对尾网全豁免 + 长桩缝隙可钻 (0.5 间距 - FINE 环
0.175*2 = 0.15 缝) -> NRES 从桩尖北上穿梳到 R22, 横线 y=27.5 横贯
x -11.5..-2.25, 切断西半区 SDA/SCK/NCS/NDC/3V3_EPD 全部逃逸扫描线
(扫描线 = 焊盘->入口直线, 贯穿整个梳区高度).

P7a tail_keepout: 梳区 (y FPC_STUB_TY-0.5..38.5, x±7) 对所有网禁行,
     尾网仅豁免自有列 x±0.36 (逃逸必经). 北向目标 (R22/Q10) 一律绕行.
     GND 带 27.3..30.2 保持原样 (缝合孔行为不变).
P7b bump 豁免带同步延长 (27.3 -> FPC_STUB_TY-0.5): 防失败热点毒化桩列.
"""
import ast, sys

PATH = '/Users/huangyifu/Documents/Projects/BabyLog/PCB/gen_babylog.py'
src = open(PATH).read()
orig = src

def rep(old, new, n=1):
    global src
    assert src.count(old) == n, "锚点 %r 出现 %d 次" % (old[:60], src.count(old))
    src = src.replace(old, new)

# ---- P7a: tail_keepout 私有列走廊 ----
rep("""    def tail_keepout(g, net):
        if net in TAIL_NETS and net != "GND":
            return
        y2b = 30.2 if net == "GND" else 38.5
        for ii in range(gix(-7.0), gix(7.0) + 1):
            base = ii * NYG
            for jj in range(giy(27.3), giy(y2b) + 1):
                g[base + jj] = 1
""",
"""    def tail_keepout(g, net):
        # P7: 梳区私有列走廊. 整个梳区 (y FPC_STUB_TY-0.5..38.5, x±7)
        # 对所有网禁行; 尾网仅豁免自有列 x±0.36 (逃逸必经). 北向目标
        # (R22/Q10) 绕行梳外, 杜绝任何走线横贯梳区挡别网扫描线.
        if net == "GND":
            lo, hi = 27.3, 30.2
        else:
            lo, hi = FPC_STUB_TY - 0.5, 38.5
        cols = ([p["cx"] for p in allpads
                 if p["ref"] == "FPC1" and p["net"] == net and
                 not p["thru"]]
                if (net in TAIL_NETS and net != "GND") else [])
        for ii in range(gix(-7.0), gix(7.0) + 1):
            if any(abs(cellx(ii) - c) <= 0.36 for c in cols):
                continue
            base = ii * NYG
            for jj in range(giy(lo), giy(hi) + 1):
                g[base + jj] = 1
""")

# ---- P7b: bump 豁免带延长 ----
rep("""                if -7.0 <= cellx(ii) <= 7.0 and 27.3 <= celly(jj) <= 38.5:
                    continue
""",
"""                if -7.0 <= cellx(ii) <= 7.0 and \\
                   FPC_STUB_TY - 0.5 <= celly(jj) <= 38.5:
                    continue
""")

assert src != orig
ast.parse(src)
open(PATH, 'w').write(src)
print("P7 补丁写入 OK: tail_keepout 私有列走廊 + bump 豁免带延长")
