#!/usr/bin/env python3
"""VSL 口袋解剖 + y16.6 L1 墙来源鉴定"""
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
        for nm in ("VSL", "EPD_SCK", "GDR", "3V3_EPD"):
            ents = [d for d in astar_fails if d[0] == nm]
            if not ents:
                print("%s: 无转储" % nm); continue
            net, s, g, pl = ents[0]
            pads = net2pads[net]
            print("%s: s=%s(%.2f,%.2f) g=%s(%.2f,%.2f) 焊盘=%s" % (
                nm, s, cellx(s[0]), celly(s[1]), g, cellx(g[0]), celly(g[1]),
                [(p["ref"], p["pin"], round(p["cx"],2), round(p["cy"],2), p["fp"]) for p in pads]))
        print("\\nU7/U1 焊盘:")
        for p in allpads:
            if p["ref"] in ("U7", "U1"):
                print("   %s.%s %s (%.2f,%.2f) %s" % (p["ref"], p["pin"], p["net"],
                      p["cx"], p["cy"], p["fp"]))
        # L1 墙鉴定: y16.6..17 全宽 g1 封 - 逐项拆解
        net, s, g, pl = [d for d in astar_fails if d[0] == "EPD_SCK"][0]
        w, clr = 0.15, 0.1
        print("\\nL1 墙鉴定 (格 (-3.75,16.75) idx):")
        i, j = gix(-3.75), giy(16.75)
        idx = i * NYG + j
        g1b, g2b = build_grid(net, w, clr, allpads, bodies)
        print("  裸 build_grid:      g1=%d g2=%d" % (g1b[idx], g2b[idx]))
        g1c = bytearray(g1b); tail_keepout(g1c, net)
        print("  +tail_keepout:     g1=%d" % g1c[idx])
        g1d = bytearray(g1c); apply_placed(g1d, pl + RESERVED, w, clr, net, 1)
        print("  +placed/RESERVED:  g1=%d" % g1d[idx])
        g1e = bytearray(g1b); apply_placed(g1e, RESERVED, w, clr, net, 1)
        print("  仅 RESERVED:       g1=%d" % g1e[idx])
        g1f = bytearray(g1b); apply_placed(g1f, pl, w, clr, net, 1)
        print("  仅 placed:         g1=%d" % g1f[idx])
        # RESERVED 内容速览
        print("\\nRESERVED 段数=%d, 与嘴区(y14..20)相交的:" % len(RESERVED))
        for (x1, y1, x2, y2, wl, lay, pnet) in RESERVED:
            if 13 < min(y1, y2) and max(y1, y2) < 22 and -9 < x1 < 9:
                print("   %s L%d (%.2f,%.2f)->(%.2f,%.2f) w=%.2f" % (pnet, lay, x1, y1, x2, y2, wl))
        import sys as _s
        _s.exit(0)

'''
i = src.find('    for it in range(MAX_ITER):\n        if it:')
assert i > 0
open('dbg/dbg_vsl21.py', 'w').write(src[:i] + HOOK + src[i:])
print('written')
