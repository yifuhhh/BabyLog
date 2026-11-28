import sys
sys.path.insert(0, '/Users/huangyifu/Documents/Projects/BabyLog/PCB')
src = open('gen_babylog.py').read()
HOOK = '''
    if True:
        import pickle, math
        final = pickle.load(open('dbg/route_final_placed.pkl','rb'))
        allpads, net2pads = build_pads()
        bodies = body_obstacles()
        pl = final + RESERVED
        print("final placed=%d (含RESERVED=%d)" % (len(final), len(RESERVED)))
        def probe(net, upin, fpin):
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
            upad = [p for p in allpads if p["ref"]=="U4" and p["pin"]==upin][0]
            fpc = [p for p in allpads if p["ref"]=="FPC1" and p["pin"]==fpin][0]
            e1 = find_entry(upad, net, w, clr, allpads, pl, bodies, g1, g2, vmap)
            e2 = find_entry(fpc, net, w, clr, allpads, pl, bodies, g1, g2, vmap)
            print("%s: U4.%s 入口=%s  FPC1.%s 口=%s" % (net, upin, e1, fpin, e2))
            if not (e1 and e2):
                return
            s = (gix(e1[0]), giy(e1[1])); g = (gix(e2[0]), giy(e2[1]))
            r = astar(g1, g2, s, g, net=net, hist=None, vmask=vmap, dbg=net)
            if r:
                print("  hist=None 旅程 OK len=%d" % len(r))
            else:
                fr = ASTAR_FRONTIER
                print("  hist=None 旅程 FAIL, 卡点=(%.3f,%.3f) L%s" %
                      (cellx(fr[0]), celly(fr[1]), "?"))
                # 卡点周边封锁解剖 (3mm 半径内谁占格)
                import collections
                who = collections.Counter()
                for (x1,y1,x2,y2,ww,lay,nnet) in pl:
                    if nnet == net: continue
                    lox, hix = min(x1,x2)-ww/2-0.3, max(x1,x2)+ww/2+0.3
                    loy, hiy = min(y1,y2)-ww/2-0.3, max(y1,y2)+ww/2+0.3
                    if lox <= cellx(fr[0]) <= hix and loy <= celly(fr[1]) <= hiy:
                        who[nnet] += 1
                print("  卡点 3mm 邻域占用: %s" % dict(who.most_common(6)))
        probe("EPD_SCK", "20", "5")
        probe("EPD_SDA", "21", "3")
        probe("EPD_NCS", "19", "6")   # 已收敛对照
        probe("EPD_NDC", "18", "7")  # 已收敛对照
        return
'''
old = '    for it in range(MAX_ITER):\n        if it:'
assert src.count(old) == 1
src = src.replace(old, HOOK + old)
exec(compile(src, 'gen_babylog.py', 'exec'))
