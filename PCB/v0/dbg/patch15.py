#!/usr/bin/env python3
"""P2+P3+P4+P5: 梳口合法性重构补丁
P2  apply_placed 过孔环对齐审计 (0.452+w/2+0.05, 消 0.5<0.527 边缘漏检)
P5  astar glay: FPC 梳口目标强制 L1 到达 (口区过孔结构性非法)
P3  route_net 逃逸失败即网失败 (杀假收敛: log14 NRES 丢 FPC1.8 连接)
P4  主循环后终局全量过孔复审 + 重布 (杀时序盲区: 邻网后布引入新违例)
"""
import ast, sys

PATH = '/Users/huangyifu/Documents/Projects/BabyLog/PCB/gen_babylog.py'
src = open(PATH).read()
orig = src

def rep(old, new, n=1):
    global src
    assert src.count(old) == n, "锚点 %r 出现 %d 次" % (old[:60], src.count(old))
    src = src.replace(old, new)

# ---- P2: apply_placed 过孔环对齐审计 ----
rep("""        r = wl / 2.0 + w_cur / 2.0 + clr + 0.05
""",
"""        r = wl / 2.0 + w_cur / 2.0 + clr + 0.05
        if x1 == x2 and y1 == y2:
            # 过孔(0.6盘) vs 走线: 审计规则 0.452+w/2, 搜格环必须 >= 该值
            # (原 0.525 允许 0.526 侧距 -> 审计 0.527 漏检振荡)
            r = max(r, 0.452 + w_cur / 2.0 + 0.05)
""")

# ---- P5a: astar 签名加 glay ----
rep("""def astar(g1, g2, start, goal, allow=None, dbg=None, pen=None, net=None,
          slay=0, hist=None, vmask=None):
""",
"""def astar(g1, g2, start, goal, allow=None, dbg=None, pen=None, net=None,
          slay=0, hist=None, vmask=None, glay=None):
""")

# ---- P5b: 目标接受: glay=1 时仅 L1 到达 ----
rep("""        if (i, j) == goal:
            if l == 0 or vmask is None or not vmask[i * NYG + j]:
""",
"""        if (i, j) == goal:
            # glay=1: 目标过孔结构性非法(如 FPC 梳口 0.5 列距), 仅收 L1
            if l == 0 or (glay is None and
                          (vmask is None or not vmask[i * NYG + j])):
""")

# ---- P5d: glay 搜索加深 pops 上限 (绕走廊门代价高) ----
rep("""        if pops > 300000:
""",
"""        if pops > (600000 if glay is not None else 300000):
""")

# ---- P5c: route_net 配对环: 目标侧 FPC 强制 glay=1 ----
rep("""            ea = entries[a][2]
            slay = 2 if (pads[a]["fp"] == "WROOM1" or
                         (ea is not None and ea[2])) else 0
            path = astar(g1, g2, (si, sj), (gi, gj), dbg=net,
                         net=net, slay=slay, hist=HIST, vmask=vmap)
""",
"""            ea = entries[a][2]
            slay = 2 if (pads[a]["fp"] == "WROOM1" or
                         (ea is not None and ea[2])) else 0
            gb = 1 if pads[b]["fp"] == "FPC24F" else None
            path = astar(g1, g2, (si, sj), (gi, gj), dbg=net,
                         net=net, slay=slay, hist=HIST, vmask=vmap, glay=gb)
""")
rep("""                path = astar(g1, g2, (si, sj), (gi, gj), net=net,
                             slay=slay, hist=None, vmask=vmap)
""",
"""                path = astar(g1, g2, (si, sj), (gi, gj), net=net,
                             slay=slay, hist=None, vmask=vmap, glay=gb)
""")

# ---- P3: 逃逸失败 -> 网失败 (杀假收敛) ----
rep("""        ok = True
        for a, b in zip(idxs, idxs[1:]):
""",
"""        ok = not fail_pts    # 逃逸失败即网失败: 假收敛会漏焊盘连接
        for a, b in zip(idxs, idxs[1:]):
""")

# ---- P4: 终局全量过孔复审 ----
rep("""    nfail = len(pend)
    print("信号网 %d 个, 失败 %d" % (len(nets), nfail))
""",
"""    # ---- 1b. 终局全量过孔复审 ----
    # 路由时审计只看当时 placed; 邻网后布/重布可引入新违例(时序盲区):
    # log14 终态 NCS 过孔(-3.25,32.0) 距 NDC 桩 0.5<0.527 即漏网.
    # 只审 placed(真实铜), RESERVED 是路由辅助不参与审计.
    for _ap in range(3):
        badn = [n for n in done if net_via_viol(n, placed, allpads)]
        if not badn:
            break
        print("终审轮 %d: 过孔违例网 %s" % (_ap + 1, ",".join(badn)))
        for n in badn:
            rip_net(n)
            done.pop(n, None)
        for n in badn:
            ok2, _f2 = route_net(n)
            done[n] = ok2
        pend = [n for n in nets
                if not done.get(n) and len(net2pads[n]) >= 2]
    badn = [n for n in done if net_via_viol(n, placed, allpads)]
    if badn:
        print("终审残留过孔违例: %s" % ",".join(badn))
    nfail = len(pend)
    print("信号网 %d 个, 失败 %d" % (len(nets), nfail))
""")

ast.parse(src)
assert src != orig
open(PATH, 'w').write(src)
print("补丁写入完成, 语法 OK")
