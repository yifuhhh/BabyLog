import sys
sys.path.insert(0, '/Users/huangyifu/Documents/Projects/BabyLog/PCB')
src = open('gen_babylog.py').read()
HOOK = '''
    if True:
        import pickle, math
        from collections import deque
        dumps = pickle.load(open('dbg/route_fail_dumps.pkl','rb'))
        final = pickle.load(open('dbg/route_final_placed.pkl','rb'))
        allpads, net2pads = build_pads()
        bodies = body_obstacles()
        st = None
        for x in dumps:
            if x[0]=="EPD_SCK" and isinstance(x[1], list) and len(x[2])==1661:
                st = x[2]; break
        print("SCK 现场 placed=%d (final=%d)" % (len(st), len(final)))
        net = "EPD_SCK"; w, clr = 0.15, 0.1
        pl = st + RESERVED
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
        pad = [p for p in allpads if p["ref"]=="U4" and p["pin"]=="20"][0]
        cx, cy = pad["cx"], pad["cy"]
        print("U4.20 pad=(%.2f,%.2f)" % (cx,cy))
        # dog_scan 逐格失败原因 (真实逻辑)
        i0, j0 = gix(cx), giy(cy)
        print("i0=%d j0=%d cell=(%.3f,%.3f)" % (i0, j0, cellx(i0), celly(j0)))
        reasons = {}
        for d in range(2, 31):
            for k in (0,-1,1,-2,2,-3,3,-4,4):
                ci = i0 + 1*d  # sx=+1, ax=1
                cj = j0 + k
                gx, gy = cellx(ci), celly(cj)
                if g2[ci*NYG+cj]:
                    reasons.setdefault("g2封", []).append((d,k)); continue
                if vmap[ci*NYG+cj]:
                    reasons.setdefault("vmap封", []).append((d,k)); continue
                if not seg_pts_clear(cx, cy, gx, gy, net, w, clr, allpads, pl,
                                     skip_d=max(pad["hw"],pad["hh"])+0.05, bodies=bodies):
                    reasons.setdefault("seg不清", []).append((d,k)); continue
                reasons.setdefault("OK", []).append((d,k))
        for r, v in reasons.items():
            print("  %s: %d 格 %s" % (r, len(v), v[:5]))
        # astar hist=None 全程可达?
        s = (455, 80) if not g1[455*NYG+80] else None
        # FPC1.5 口: 用 find_entry 真实取
        fpc = [p for p in allpads if p["ref"]=="FPC1" and p["pin"]=="5"][0]
        e2 = find_entry(fpc, net, w, clr, allpads, pl, bodies, g1, g2, vmap)
        print("FPC1.5 入口: %s" % (e2,))
        if s and e2:
            r = astar(g1, g2, s, (gix(e2[0]), giy(e2[1])), net=net, hist=None, vmask=vmap)
            print("SCK s=(455,80)->FPC口 hist=None: %s" % ("OK len=%d" % len(r) if r else "FAIL"))
            r2 = astar(g1, g2, s, (gix(e2[0]), giy(e2[1])), net=net, hist=None, vmask=vmap, slay=2)
            print("SCK slay=2: %s" % ("OK len=%d" % len(r2) if r2 else "FAIL"))
        return
'''
old = '    for it in range(MAX_ITER):\n        if it:'
assert src.count(old) == 1
src = src.replace(old, HOOK + old)
exec(compile(src, 'gen_babylog.py', 'exec'))
