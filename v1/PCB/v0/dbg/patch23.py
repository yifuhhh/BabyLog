#!/usr/bin/env python3
"""W 加权 A* 兜底:
1) astar 加 wgt 参数 (heap 键 h*wgt)
2) route_net 第三次兜底 hist=None wgt=2.5
3) pops 上限还原 600k/300k (W=1 尝试保持便宜)"""
P = '/Users/huangyifu/Documents/Projects/BabyLog/PCB/gen_babylog.py'
src = open(P).read()

# 1. 还原 pops 上限
OLD1 = "        if pops > (1200000 if glay is not None else 600000):"
NEW1 = "        if pops > (600000 if glay is not None else 300000):"
assert src.count(OLD1) == 1
src = src.replace(OLD1, NEW1)

# 2. astar 签名加 wgt
OLD2 = """def astar(g1, g2, start, goal, allow=None, dbg=None, pen=None, net=None,
          slay=0, hist=None, vmask=None, glay=None):"""
NEW2 = """def astar(g1, g2, start, goal, allow=None, dbg=None, pen=None, net=None,
          slay=0, hist=None, vmask=None, glay=None, wgt=1.0):"""
assert src.count(OLD2) == 1
src = src.replace(OLD2, NEW2)

# 3. 初始种子键乘 wgt
OLD3 = """    if slay != 2:
        best[(start[0], start[1], 0)] = 0.0
        heapq.heappush(heap, (h0, 0.0, start[0], start[1], 0))
    if slay != 1 and not g2[start[0] * NYG + start[1]] and not (
            vmask is not None and vmask[start[0] * NYG + start[1]]):
        # 自动模式: L1 起点被占时允许自 L2 出发 (入口处补过孔)
        best[(start[0], start[1], 1)] = VIA_COST
        heapq.heappush(heap, (h0 + VIA_COST, VIA_COST, start[0], start[1], 1))"""
NEW3 = """    if slay != 2:
        best[(start[0], start[1], 0)] = 0.0
        heapq.heappush(heap, (h0 * wgt, 0.0, start[0], start[1], 0))
    if slay != 1 and not g2[start[0] * NYG + start[1]] and not (
            vmask is not None and vmask[start[0] * NYG + start[1]]):
        # 自动模式: L1 起点被占时允许自 L2 出发 (入口处补过孔)
        best[(start[0], start[1], 1)] = VIA_COST
        heapq.heappush(heap, (VIA_COST + h0 * wgt, VIA_COST,
                               start[0], start[1], 1))"""
assert src.count(OLD3) == 1
src = src.replace(OLD3, NEW3)

# 4. 邻格扩展键乘 wgt
OLD4 = "                heapq.heappush(heap, (nc + h, nc, ni, nj, l))"
NEW4 = "                heapq.heappush(heap, (nc + h * wgt, nc, ni, nj, l))"
assert src.count(OLD4) == 1
src = src.replace(OLD4, NEW4)

# 5. 换层扩展键乘 wgt
OLD5 = """                heapq.heappush(heap, (nc + HW * 0.125 * ((i - goal[0]) ** 2 + (j - goal[1]) ** 2) ** 0.5,
                                      nc, i, j, 1 - l))"""
NEW5 = """                heapq.heappush(heap, (nc + HW * 0.125 * ((i - goal[0]) ** 2 + (j - goal[1]) ** 2) ** 0.5 * wgt,
                                      nc, i, j, 1 - l))"""
assert src.count(OLD5) == 1
src = src.replace(OLD5, NEW5)

# 6. route_net 第三兜底: W=2.5
OLD6 = """            if path is None:
                # HIST 兜底: 几何可达必须布通 (谈判交给迭代/拆线/审计)
                path = astar(g1, g2, (si, sj), (gi, gj), net=net,
                             slay=slay, hist=None, vmask=vmap, glay=gb)"""
NEW6 = """            if path is None:
                # HIST 兜底: 几何可达必须布通 (谈判交给迭代/拆线/审计)
                path = astar(g1, g2, (si, sj), (gi, gj), net=net,
                             slay=slay, hist=None, vmask=vmap, glay=gb)
            if path is None:
                # W 加权兜底: 大口袋 (808k 状态) 下 W=1 预算耗尽,
                # wgt=2.5 漏斗式优先逼近目标, 拿 2.5x 次优路径
                path = astar(g1, g2, (si, sj), (gi, gj), net=net,
                             slay=slay, hist=None, vmask=vmap, glay=gb,
                             wgt=2.5)"""
assert src.count(OLD6) == 1
src = src.replace(OLD6, NEW6)

import ast as A
A.parse(src)
open(P, 'w').write(src)
print("W 加权兜底写入完成")
