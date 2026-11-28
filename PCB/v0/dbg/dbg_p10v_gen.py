#!/usr/bin/env python3
"""P10' 验证探针: SCK/VSL/GDR/3V3 四网复活检查"""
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
            # P10' (与 gen 一致)
            _slots = {}
            if net != "GND":
                for _k, _pc in enumerate(sorted({p["cx"] for p in allpads
                        if p["ref"] == "FPC1" and p["net"] == net and
                        not p["thru"]})):
                    _slots[round(_pc, 2)] = (17.5, 18.5, 19.25)[_k % 3]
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

        ok = 0
        for nm in ("EPD_SCK", "VSL", "GDR", "3V3_EPD", "EPD_SDA", "VCOM"):
            ents = [d for d in astar_fails if d[0] == nm]
            if not ents:
                print("%-9s 无转储" % nm); continue
            net, s, g, pl = ents[0]
            g1, g2, vmap = rebuild(net, s, g, pl)
            # 真机参数: WROOM 起点 slay=2; FPC 目标 glay=1; 其余 slay=0/glay=None
            pads = net2pads[net]
            sp = [p for p in pads if abs(p["cx"]-cellx(s[0])) < 0.3 and
                  abs(p["cy"]-celly(s[1])) < 0.3]
            gp = [p for p in pads if abs(p["cx"]-cellx(g[0])) < 1.0 and
                  abs(p["cy"]-celly(g[1])) < 1.0]
            sl = 2 if (sp and sp[0]["fp"] == "WROOM1") else 0
            gl = 1 if (gp and gp[0]["fp"] == "FPC24F") else None
            r = astar(g1, g2, s, g, net=net, slay=sl, hist=None,
                      vmask=vmap, glay=gl)
            tag = "OK " if r else "FAIL"
            if r: ok += 1
            print("%-9s slay=%d glay=%s -> %s %s" % (nm, sl, gl, tag,
                  psum(r) if r else ""))
        print("\\n复活 %d/6" % ok)
        import sys as _s
        _s.exit(0)

'''
i = src.find('    for it in range(MAX_ITER):\n        if it:')
assert i > 0
open('dbg/dbg_p10v.py', 'w').write(src[:i] + HOOK + src[i:])
print('written')
