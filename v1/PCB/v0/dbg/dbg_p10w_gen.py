#!/usr/bin/env python3
"""P10'' 全局槽位复活探针: 3V3 双臂 + VSL/VCOM/PREVGL/RESE_N"""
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
        _fc_all = sorted({p["cx"] for p in allpads
                          if p["ref"] == "FPC1" and p["net"] != "GND"
                          and p["net"] not in (None, "NC") and not p["thru"]})
        _FS = {round(c, 2): (17.5, 18.5, 19.25)[k % 3]
               for k, c in enumerate(_fc_all)}
        print("槽位表:", sorted(_FS.items()))

        def rebuild(net, s, g, pl):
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

        def psum(r):
            if not r:
                return "FAIL"
            vias = [(round(r[k][0],2), round(r[k][1],2)) for k in range(1, len(r))
                    if r[k][2] != r[k-1][2]]
            return "len=%d 过孔=%s 尾层=L%d" % (len(r), vias, r[-1][2])

        for nm in ("3V3_EPD", "VSL", "VCOM", "PREVGL", "RESE_N"):
            ents = [d for d in astar_fails if d[0] == nm]
            if not ents:
                print("%-9s 无转储" % nm); continue
            net, s, g, pl = ents[0]
            print("\\n%s 首条: s=(%.2f,%.2f) g=(%.2f,%.2f) 段=%d" % (
                nm, cellx(s[0]), celly(s[1]), cellx(g[0]), celly(g[1]), len(pl)))
            g1, g2, vmap = rebuild(net, s, g, pl)
            for sl, gl in ((0, None), (0, 1), (2, 1)):
                r = astar(g1, g2, s, g, net=nm, slay=sl, hist=None,
                          vmask=vmap, glay=gl)
                print("  slay=%d glay=%s -> %s" % (sl, gl, psum(r) if r else "FAIL"))
        import sys as _s
        _s.exit(0)

'''
i = src.find('    for it in range(MAX_ITER):\n        if it:')
assert i > 0
open('dbg/dbg_p10w.py', 'w').write(src[:i] + HOOK + src[i:])
print('written')
