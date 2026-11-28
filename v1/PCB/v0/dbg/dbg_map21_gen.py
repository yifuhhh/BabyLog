#!/usr/bin/env python3
"""嘴区二维地图 + 前沿点 + VSL 口袋解剖"""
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

        ents = [d for d in astar_fails if d[0] == "EPD_SCK"]
        net, s, g, pl = ents[0]
        g1, g2, vmap = rebuild(net, s, g, pl, True)
        r = astar(g1, g2, s, g, net=net, slay=2, hist=None, vmask=vmap, glay=1)
        print("SCK slay=2 glay=1 P10 ->", "OK" if r else "FAIL",
              "frontier=", (round(cellx(ASTAR_FRONTIER[0]),2),
                            round(celly(ASTAR_FRONTIER[1]),2)) if ASTAR_FRONTIER else None)
        print("\\n嘴区地图 (x -6.5..0.5, y 13.5..21) 行=y; . =全自由, 1=g1封, 2=g2封, B=双封, v=vmap封(格自由), *=格封+vmap封")
        print("     " + "".join(("%x" % (xx*10 % 16)) for xx in range(-52, 5)))
        for yy in [21.0 - t*0.25 for t in range(31)]:
            i0, j = gix(-6.5), giy(yy)
            row = ""
            for ii in range(i0, i0+58):
                idx = ii*NYG + j
                a, b, v = g1[idx], g2[idx], vmap[idx]
                if a and b: c = "B"
                elif a: c = "1"
                elif b: c = "2"
                elif v: c = "v"
                else: c = "."
                row += c
            print("y%6.2f %s" % (yy, row))
        print("\\n快照 pl 段清单 (176 段内前 30):")
        for seg in pl[:30]:
            print("   net=%-10s L%d (%.2f,%.2f)->(%.2f,%.2f) w=%.2f" % (
                seg[0], seg[1], seg[2], seg[3], seg[4], seg[5], seg[6] if len(seg)>6 else -1))
        vsl = [d for d in astar_fails if d[0] == "VSL"]
        if vsl:
            vn, vs, vg, vpl = vsl[0]
            print("\\nVSL 首条: s=%s(%.2f,%.2f) g=%s(%.2f,%.2f) 段=%d" % (
                vs, cellx(vs[0]), celly(vs[1]), vg, cellx(vg[0]), celly(vg[1]), len(vpl)))
            pads_s = [p for p in allpads if abs(p[0]+3.75)<4 and 14<p[1]<22]
            print("  嘴区焊盘:", [(round(p[0],2), round(p[1],2), p[3]) for p in pads_s][:12])
        import sys as _s
        _s.exit(0)

'''
i = src.find('    for it in range(MAX_ITER):\n        if it:')
assert i > 0
open('dbg/dbg_map21.py', 'w').write(src[:i] + HOOK + src[i:])
print('written')
