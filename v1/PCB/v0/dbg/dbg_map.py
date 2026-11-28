import sys
sys.path.insert(0, '/Users/huangyifu/Documents/Projects/BabyLog/PCB')
src = open('gen_babylog.py').read()
HOOK = '''
    if True:
        import pickle
        dumps = pickle.load(open('dbg/route_fail_dumps.pkl','rb'))
        allpads, net2pads = build_pads()
        bodies = body_obstacles()
        sck = [d for d in dumps if d[0]=="EPD_SCK" and isinstance(d[1], tuple)]
        net, s, g, st = sck[-1]
        w, clr = 0.15, 0.1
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
        # 谁占走廊: x -12..+8, y 26..33.2
        print("走廊占用者 (盒 x[-12,8] y[26,33.2]):")
        occ = []
        for (x1,y1,x2,y2,ww,lay,nnet) in pl:
            if nnet == net: continue
            lox, hix = min(x1,x2)-ww/2, max(x1,x2)+ww/2
            loy, hiy = min(y1,y2)-ww/2, max(y1,y2)+ww/2
            if hix < -12 or lox > 8 or hiy < 26 or loy > 33.2: continue
            occ.append((nnet, lay, round(lox,2), round(hix,2), round(loy,2), round(hiy,2)))
        for o in sorted(occ, key=lambda t:(t[1], t[0])):
            print("  net=%s L%s x[%.2f,%.2f] y[%.2f,%.2f]" % o)
        # ASCII 图: 行 y=33.2..26 (0.4 步), 列 x=-12..8 (0.5 步)
        print("双层封锁图 (字符: .=通 #=L1封 %=L2封 *=双封 ^=过孔封) 框[y 33.2..26]")
        hdr = "     " + "".join("%d" % (int(abs(x))%10) for x in [c*0.5-12 for c in range(41)])
        print(hdr)
        for yy in [33.2 - r*0.4 for r in range(19)]:
            row = []
            for c in range(41):
                xx = c*0.5 - 12
                i, j = gix(xx), giy(yy)
                idx = i*NYG + j
                b1, b2, bv = g1[idx], g2[idx], vmap[idx]
                ch = "."
                if b1 and b2: ch = "*"
                elif b1: ch = "#"
                elif b2: ch = "%"
                if bv: ch = "^"
                row.append(ch)
            print("y%5.1f %s" % (yy, "".join(row)))
        return
'''
old = '    for it in range(MAX_ITER):\n        if it:'
assert src.count(old) == 1
src = src.replace(old, HOOK + old)
exec(compile(src, 'gen_babylog.py', 'exec'))
