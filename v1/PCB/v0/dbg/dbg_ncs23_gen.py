#!/usr/bin/env python3
"""log23 EPD_NCS 空板失败解剖: 起终点+astar 行为+前沿"""
import sys
sys.path.insert(0, '/Users/huangyifu/Documents/Projects/BabyLog/PCB')
src = open('gen_babylog.py').read()
HOOK = '''
    if True:
        import pickle
        dumps = pickle.load(open('dbg/route_fail_dumps.pkl','rb'))
        allpads, net2pads = build_pads()
        bodies = body_obstacles()
        _fc_all = sorted({p["cx"] for p in allpads
                          if p["ref"] == "FPC1" and p["net"] != "GND"
                          and p["net"] not in (None, "NC") and not p["thru"]})
        _FS = {round(c, 2): (17.5, 18.5, 19.25)[k % 3]
               for k, c in enumerate(_fc_all)}

        def rebuild(net, s, g, pl):
            pl = pl + RESERVED
            g1, g2 = build_grid(net, 0.15, 0.1, allpads, bodies)
            tail_keepout(g1, net); tail_keepout(g2, net)
            u4_strip_keepout(g1, net); u4_strip_keepout(g2, net)
            apply_placed(g1, pl, 0.15, 0.1, net, 1)
            apply_placed(g2, pl, 0.15, 0.1, net, 2)
            v1, v2 = build_grid(net, 0.6, 0.152, allpads, bodies)
            vmap = bytearray(len(v1))
            for k in range(len(v1)):
                if v1[k] or v2[k]: vmap[k] = 1
            apply_placed(vmap, pl, 0.6, 0.152, net, 1)
            apply_placed(vmap, pl, 0.6, 0.152, net, 2)
            u4_strip_keepout(vmap, net)
            _slots = ({round(p["cx"], 2): _FS[round(p["cx"], 2)]
                       for p in allpads
                       if p["ref"] == "FPC1" and p["net"] == net and
                       not p["thru"] and round(p["cx"], 2) in _FS}
                      if net != "GND" else {})
            for _vi in range(gix(-7.0), gix(7.0) + 1):
                _vb = _vi * NYG
                _sy = _slots.get(round(cellx(_vi), 2))
                for _vj in range(giy(17.0), giy(38.5) + 1):
                    if _sy is not None and abs(_vj - giy(_sy)) <= 1:
                        continue
                    vmap[_vb + _vj] = 1
            return g1, g2, vmap

        ents = [d for d in dumps if d[0] == "EPD_NCS"]
        net, s, g, pl = ents[0]
        print("EPD_NCS 空板: s=(%.2f,%.2f) g=(%.2f,%.2f) 段=%d" % (
            cellx(s[0]), celly(s[1]), cellx(g[0]), celly(g[1]), len(pl)))
        g1, g2, vmap = rebuild(net, s, g, pl)
        for sl, gl, wg in ((0, None, 1.0), (2, 1, 1.0), (0, 1, 2.5)):
            r = astar(g1, g2, s, g, net=net, slay=sl, hist=None,
                      vmask=vmap, glay=gl, wgt=wg)
            if r:
                vias = [(round(r[k][0],2), round(r[k][1],2)) for k in range(1, len(r))
                        if r[k][2] != r[k-1][2]]
                print("  slay=%d glay=%s wgt=%.1f -> OK len=%d 过孔=%s" % (sl, gl, wg, len(r), vias))
            else:
                print("  slay=%d glay=%s wgt=%.1f -> FAIL" % (sl, gl, wg))
        # 前沿点: 距 g 最近的搜索单元
        import heapq
        fr = astar(g1, g2, s, g, net=net, slay=0, hist=None, vmask=vmap, glay=1)
        print("ASTAR_FRONTIER 报告见真机日志; 手工前沿扫描:")
        best, bd = None, 1e9
        for k in range(len(g1)):
            if g1[k] or g2[k]:
                continue
            dx = cellx(k % NYG) - cellx(g[0]); dy = celly(k // NYG) - celly(g[1])
            d2 = (k % NYG - g[0])**2 + (k // NYG - g[1])**2
            if d2 < bd:
                bd = d2; best = k
        print("  距 g 最近自由格: (%.2f,%.2f) L%d d=%.2f" % (
            cellx(best % NYG), celly(best // NYG),
            1 if not g1[best] else 2, bd**0.5 * 0.125))
        print("  g 网格(%d,%d) g1=%d g2=%d vmap=%d" % (
            g[0], g[1], g1[g[1]*NYG+g[0]], g2[g[1]*NYG+g[0]], vmap[g[1]*NYG+g[0]]))
        print("  s 网格(%d,%d) g1=%d g2=%d vmap=%d" % (
            s[0], s[1], g1[s[1]*NYG+s[0]], g2[s[1]*NYG+s[0]], vmap[s[1]*NYG+s[0]]))
        import sys as _s
        _s.exit(0)

'''
i = src.find('    for it in range(MAX_ITER):\n        if it:')
assert i > 0
open('dbg/dbg_ncs23.py', 'w').write(src[:i] + HOOK + src[i:])
print('written')
