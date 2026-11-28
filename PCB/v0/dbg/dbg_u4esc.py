import sys, os
sys.path.insert(0, '/Users/huangyifu/Documents/Projects/BabyLog/PCB')
import pickle, math
src = open('gen_babylog.py').read()
HOOK = '''
    if True:
        import pickle, math
        dumps = pickle.load(open(os.path.join(os.path.dirname(os.path.abspath("gen_babylog.py")), "dbg", "route_fail_dumps.pkl"), "rb"))
        allpads, net2pads = build_pads()
        bodies = body_obstacles()
        def spec(net):
            w, clr = NET_SPEC.get(net, (0.2, 0.152))
            if any(p["fp"] in FINE_FP for p in net2pads[net]):
                w, clr = min(w, 0.15), 0.1
            return w, clr
        def mk(net, pl_state):
            w, clr = spec(net)
            pl = list(pl_state) + list(RESERVED)
            g1, g2 = build_grid(net, w, clr, allpads, bodies)
            tail_keepout(g1, net); tail_keepout(g2, net)
            apply_placed(g1, pl, w, clr, net, 1)
            apply_placed(g2, pl, w, clr, net, 2)
            v1, v2 = build_grid(net, 0.6, 0.152, allpads, bodies)
            vmap = bytearray(len(v1))
            for k in range(len(v1)):
                if v1[k] or v2[k]: vmap[k] = 1
            apply_placed(vmap, pl, 0.6, 0.152, net, 1)
            apply_placed(vmap, pl, 0.6, 0.152, net, 2)
            return g1, g2, vmap, w, clr
        # 取 placed=1661 SCK 现场与 placed=1645 SDA 现场
        for want_net, want_n in (("EPD_SCK", 1661), ("EPD_SDA", 1645)):
            st = None
            for x in dumps:
                if x[0]==want_net and isinstance(x[1], list) and len(x[2])==want_n:
                    st = x[2]; break
            if st is None:
                print("%s placed=%d 未找到" % (want_net, want_n)); continue
            g1, g2, vmap, w, clr = mk(want_net, st)
            pin = "20" if want_net=="EPD_SCK" else "21"
            pad = [p for p in allpads if p["ref"]=="U4" and p["pin"]==pin][0]
            cx, cy = pad["cx"], pad["cy"]
            print("\\n== %s U4.%s pad=(%.2f,%.2f) placed=%d ==" % (want_net, pin, cx, cy, len(st)))
            # 东向扫描带: d 0.25..3.75, k -0.5..0.5
            for di in range(2, 31):
                gx = cx + di*0.125
                freecells = []
                for kj in range(-4, 5):
                    gy = cy + kj*0.125
                    i, j = gix(gx), giy(gy)
                    if g2[i*NYG+j] or vmap[i*NYG+j]: continue
                    if seg_pts_clear(cx, cy, gx, gy, want_net, w, clr, allpads, st+RESERVED,
                                     skip_d=max(pad["hw"],pad["hh"])+0.05, bodies=bodies):
                        freecells.append((gx, gy))
                if freecells:
                    print("  逃逸格 d=%d (%.3f): %s" % (di, gx, freecells[:3]))
                    break
            else:
                print("  30格内无自由逃逸格!")
                # 逐格标注封锁者
                shown = 0
                for di in range(2, 24):
                    gx = cx + di*0.125
                    for kj in (-2,0,2):
                        gy = cy + kj*0.125
                        i, j = gix(gx), giy(gy)
                        if not (g2[i*NYG+j] or vmap[i*NYG+j]): continue
                        best = None
                        for s in st + RESERVED:
                            x1,y1,x2,y2,sw,sl,sn = s
                            if sn == want_net: continue
                            dx, dy = x2-x1, y2-y1
                            L2 = dx*dx+dy*dy
                            if L2 < 1e-12: d2 = (gx-x1)**2+(gy-y1)**2
                            else:
                                t = max(0, min(1, ((gx-x1)*dx+(gy-y1)*dy)/L2))
                                d2 = (gx-x1-t*dx)**2+(gy-y1-t*dy)**2
                            r = sw/2 + 0.3 + 0.152
                            if d2 < r*r and (best is None or d2 < best[0]):
                                best = (d2, sn, sl, (x1,y1,x2,y2))
                        # 焊盘场
                        for p in allpads:
                            if p["net"] == want_net or p["net"] in ("NC",): continue
                            dx, dy = abs(gx-p["cx"]), abs(gy-p["cy"])
                            d2 = max(0, dx-p["hw"])**2 + max(0, dy-p["hh"])**2
                            if d2 < 0.3*0.3 and (best is None or d2 < best[0]):
                                best = (d2, "PAD:%s.%s(%s)" % (p["ref"],p["pin"],p["net"]), 0, ())
                        if best and shown < 10:
                            print("    (%.2f,%.2f) <- %s L%s @%.2f %s" % (gx, gy, best[1], best[2], math.sqrt(best[0]), best[3]))
                            shown += 1
        return
'''
old = '    for it in range(MAX_ITER):\n        if it:'
assert src.count(old) == 1
src = src.replace(old, HOOK + old)
exec(compile(src, 'gen_babylog.py', 'exec'))
