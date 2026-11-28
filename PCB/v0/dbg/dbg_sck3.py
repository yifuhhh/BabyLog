import sys
sys.path.insert(0, '/Users/huangyifu/Documents/Projects/BabyLog/PCB')
src = open('gen_babylog.py').read()
HOOK = '''
    if True:
        import pickle, math
        dumps = pickle.load(open('dbg/route_fail_dumps.pkl','rb'))
        allpads, net2pads = build_pads()
        bodies = body_obstacles()
        # 取最后两个 SCK 超时现场
        sck = [d for d in dumps if d[0]=="EPD_SCK" and isinstance(d[1], tuple)]
        sda = [d for d in dumps if d[0]=="EPD_SDA" and isinstance(d[1], tuple)]
        print("SCK 超时现场 %d 个, SDA %d 个" % (len(sck), len(sda)))
        def probe(net, st, si, sj, gi, gj, slay):
            w, clr = 0.15, 0.1
            pl = st + RESERVED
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
            r = astar(g1, g2, (si, sj), (gi, gj), net=net, hist=None,
                      vmask=vmap, slay=slay)
            tag = "slay=%s" % slay
            if r:
                print("  %s %s: OK len=%d" % (net, tag, len(r)))
            else:
                fr = ASTAR_FRONTIER
                print("  %s %s: FAIL 卡点=(%.3f,%.3f)" %
                      (net, tag, cellx(fr[0]), celly(fr[1])))
        for d in (sck[-1], sck[len(sck)//2], sda[-1]):
            net, s, g, st = d
            print("%s 现场 placed=%d s=%s g=%s" % (net, len(st), s, g))
            probe(net, st, s[0], s[1], g[0], g[1], 2)
            probe(net, st, s[0], s[1], g[0], g[1], 0)
        return
'''
old = '    for it in range(MAX_ITER):\n        if it:'
assert src.count(old) == 1
src = src.replace(old, HOOK + old)
exec(compile(src, 'gen_babylog.py', 'exec'))
