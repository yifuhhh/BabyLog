#!/usr/bin/env python3
"""SDA/SCK 失败现场重建: glay=None vs glay=1 对比, 找 600k 超限根因"""
import sys
sys.path.insert(0, '/Users/huangyifu/Documents/Projects/BabyLog/PCB')
src = open('gen_babylog.py').read()
HOOK = '''
    if True:
        import pickle
        dumps = pickle.load(open('dbg/route_fail_dumps.pkl','rb'))
        allpads, net2pads = build_pads()
        bodies = body_obstacles()
        astar_fails = [d for d in dumps if len(d) == 4]
        print("astar 失败转储 %d 条" % len(astar_fails))

        def rebuild(net, s, g, pl):
            pl = pl + RESERVED
            w, clr = 0.15, 0.1
            g1, g2 = build_grid(net, w, clr, allpads, bodies)
            tail_keepout(g1, net); tail_keepout(g2, net)
            u4_strip_keepout(g1, net); u4_strip_keepout(g2, net)
            apply_placed(g1, pl, w, clr, net, 1)
            apply_placed(g2, pl, w, clr, net, 2)
            v1, v2 = build_grid(net, 0.6, 0.152, allpads, bodies)
            vmap = bytearray(len(v1))
            for k in range(len(v1)):
                if v1[k] or v2[k]: vmap[k] = 1
            apply_placed(vmap, pl, 0.6, 0.152, net, 1)
            apply_placed(vmap, pl, 0.6, 0.152, net, 2)
            u4_strip_keepout(vmap, net)
            return g1, g2, vmap

        def psum(net, r):
            if not r:
                return "FAIL"
            vias = [(round(x,2), round(y,2)) for k in range(1, len(r))
                    if r[k][2] != r[k-1][2]]
            lay1 = sum(1 for p in r if p[2] == 1)
            comb = [(round(p[0],2), round(p[1],2)) for p in r
                    if -7 <= p[0] <= 7 and 26 <= p[1] <= 39.5]
            return "len=%d L1段=%d 过孔=%s 尾层=L%d 梳区=%d点 %s" % (
                len(r), lay1, vias, r[-1][2], len(comb),
                comb[:6])

        for nm in ("EPD_SCK", "VSL", "3V3_EPD"):
            ents = [d for d in astar_fails if d[0] == nm]
            if not ents:
                print("%s: 无 astar 转储" % nm); continue
            net, s, g, pl = ents[-1]
            g1, g2, vmap = rebuild(net, s, g, pl)
            gi, gj = g
            print("\\n== %s 转储%d条 取末条: s=%s g=%s" % (nm, len(ents), s, g))
            print("   goal=(%.2f,%.2f) g1=%d g2=%d vmask=%d 快照段数=%d"
                  % (cellx(gi), celly(gj), g1[gi*NYG+gj],
                     g2[gi*NYG+gj], vmap[gi*NYG+gj], len(pl)))
            for gl, tag in ((None, "glay=None"), (1, "glay=1")):
                r = astar(g1, g2, s, g, net=net, hist=None, vmask=vmap,
                          glay=gl, dbg="%s/%s" % (nm, tag))
                print("   [%s] %s" % (tag, psum(nm, r)))
                if r is None:
                    print("      卡点=(%.2f,%.2f)" %
                          (cellx(ASTAR_FRONTIER[0]), celly(ASTAR_FRONTIER[1])))
        return
'''
old = '    for it in range(MAX_ITER):\n        if it:'
assert src.count(old) == 1
src = src.replace(old, HOOK + old)
exec(compile(src, 'gen_babylog.py', 'exec'))
