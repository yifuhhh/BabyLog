#!/usr/bin/env python3
"""log21 SCK 精确复现: 真机参数 slay=2/glay=1/P10-vmap, 隔离哪个约束致死"""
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

        def rebuild(net, s, g, pl, p10=True):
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
            if p10:
                for _vi in range(gix(-7.0), gix(7.0) + 1):
                    _vb = _vi * NYG
                    for _vj in range(giy(17.0), giy(38.5) + 1):
                        vmap[_vb + _vj] = 1
            return g1, g2, vmap

        def psum(net, r):
            if not r:
                return "FAIL"
            vias = [(round(r[k][0],2), round(r[k][1],2)) for k in range(1, len(r))
                    if r[k][2] != r[k-1][2]]
            lay1 = sum(1 for p in r if p[2] == 1)
            return "len=%d L1段=%d 过孔=%s 尾层=L%d" % (len(r), lay1, vias, r[-1][2])

        ents = [d for d in astar_fails if d[0] == "EPD_SCK"]
        net, s, g, pl = ents[0]     # 最早一条 = 初次失败, 板近乎空
        print("== EPD_SCK 首条转储: s=%s g=%s 快照段数=%d" % (s, g, len(pl)))
        for tag, p10 in (("带P10禁孔", True), ("无P10禁孔", False)):
            g1, g2, vmap = rebuild(net, s, g, pl, p10)
            gi, gj = g
            print("  [%s] goal=(%.2f,%.2f) g1=%d g2=%d vmask=%d" % (
                tag, cellx(gi), celly(gj), g1[gi*NYG+gj],
                g2[gi*NYG+gj], vmap[gi*NYG+gj]))
            for sl, gl in ((2, 1), (0, 1), (2, None), (0, None)):
                r = astar(g1, g2, s, g, net=net, slay=sl, hist=None,
                          vmask=vmap, glay=gl)
                print("    slay=%s glay=%s -> %s" % (sl, gl, psum(net, r)))
        print("\\n  列走廊 L1/L2/vmask 状态 (x=-3.75 列, y 14..21):")
        g1, g2, vmap = rebuild(net, s, g, pl, True)
        for yy in [21.0 - r*0.5 for r in range(15)]:
            i, j = gix(-3.75), giy(yy)
            idx = i*NYG + j
            print("    y=%.2f g1=%d g2=%d vm=%d" % (
                yy, g1[idx], g2[idx], vmap[idx]))
        import sys as _s
        _s.exit(0)

'''
i = src.find('    for it in range(MAX_ITER):\n        if it:')
assert i > 0
open('dbg/dbg_sck21.py', 'w').write(src[:i] + HOOK + src[i:])
print('written')
