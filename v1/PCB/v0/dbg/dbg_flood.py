import sys
sys.path.insert(0, '/Users/huangyifu/Documents/Projects/BabyLog/PCB')
src = open('gen_babylog.py').read()
HOOK = '''
    if True:
        import pickle
        from collections import deque
        dumps = pickle.load(open('dbg/route_fail_dumps.pkl','rb'))
        allpads, net2pads = build_pads()
        bodies = body_obstacles()
        def scene(netname, tup=True):
            ds = [d for d in dumps if d[0]==netname and isinstance(d[1], tuple)]
            return ds[-1]
        def grids(net, st):
            w, clr = 0.15, 0.1
            pl = st + RESERVED
            g1, g2 = build_grid(net, w, clr, allpads, bodies)
            tail_keepout(g1, net); tail_keepout(g2, net)
            u4_strip_keepout(g1, net); u4_strip_keepout(g2, net)
            apply_placed(g1, pl, w, clr, net, 1)
            apply_placed(g2, pl, w, clr, net, 2)
            return g1, g2, pl
        for nnet, upin in (("EPD_SCK","20"), ("EPD_SDA","21")):
            d = scene(nnet)
            net, s, g, st = d
            g1, g2, pl = grids(net, st)
            # L2 从目标口漫灌 (目标口格自身)
            gi, gj = g
            seen = set([(gi, gj)])
            dq = deque([(gi, gj)])
            while dq:
                i, j = dq.popleft()
                for di, dj in ((1,0),(-1,0),(0,1),(0,-1)):
                    ni, nj = i+di, j+dj
                    if not (0 <= ni < NXG and 0 <= nj < NYG): continue
                    if (ni, nj) in seen: continue
                    if g2[ni*NYG+nj]: continue
                    seen.add((ni, nj)); dq.append((ni, nj))
            ys = [celly(j) for (i, j) in seen]
            xs = [cellx(i) for (i, j) in seen]
            print("%s L2 漫灌: %d 格, y范围[%.2f,%.2f] x范围[%.2f,%.2f]" %
                  (net, len(seen), min(ys), max(ys), min(xs), max(xs)))
            # 最南可达格
            south = sorted(seen, key=lambda c: celly(c[1]))[:5]
            print("  最南格: %s" % [(round(cellx(i),2), round(celly(j),2)) for (i,j) in south])
        return
'''
old = '    for it in range(MAX_ITER):\n        if it:'
assert src.count(old) == 1
src = src.replace(old, HOOK + old)
exec(compile(src, 'gen_babylog.py', 'exec'))
