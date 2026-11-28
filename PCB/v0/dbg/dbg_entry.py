#!/usr/bin/env python3
"""逃逸失败现场重建: 逐格诊断 find_entry FPC 扫描为何全灭 + 外网铜占用清单"""
import sys
sys.path.insert(0, '/Users/huangyifu/Documents/Projects/BabyLog/PCB')
src = open('gen_babylog.py').read()
HOOK = '''
    if True:
        import pickle
        dumps = pickle.load(open('dbg/route_fail_dumps.pkl','rb'))
        esc = [d for d in dumps if len(d) == 3]
        print("逃逸失败转储 %d 条" % len(esc))
        for d in esc[:40]:
            print("   %s pads=%s placed段=%d" % (d[0], d[1], len(d[2])))

        def rebuild_g(net, w, clr, pl):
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
            return g1, g2, vmap

        def diag_scan(pad, net, w, clr, pl, g1, g2):
            """复刻 find_entry FPC 分支, 逐格诊断"""
            from math import hypot
            cx, cy = pad["cx"], pad["cy"]
            t_own = max(pad["hw"], pad["hh"]) + 0.05
            min_d = cy - FPC_STUB_TY + 0.25
            max_d = min_d + 1.75
            print("  扫描参数: cx=%.2f min_d=%.2f max_d=%.2f (y %.2f..%.2f)"
                  % (cx, min_d, max_d, cy - max_d, cy - min_d))
            tried = set()
            for step in range(1, int(max_d / 0.05) + 2):
                d = step * 0.05
                if d < min_d or d > max_d:
                    continue
                x, y = cx, cy - d
                if abs(y) > 41.4:
                    break
                i, j = gix(x), giy(y)
                if (i, j) in tried or not (0 <= i < NXG and 0 <= j < NYG):
                    continue
                tried.add((i, j))
                gx, gy = cellx(i), celly(j)
                ok_seg = seg_pts_clear(cx, cy, gx, gy, net, w, clr,
                                       allpads, pl, skip_d=t_own, bodies=bodies)
                gl1, gl2 = g1[i*NYG+j], g2[i*NYG+j]
                print("    cell (%.3f, %.3f): seg_clear=%s g1=%d g2=%d"
                      % (gx, gy, ok_seg, gl1, gl2))
                if not ok_seg:
                    # 找最近的外网阻挡者
                    best = None
                    for s in pl:
                        if s[6] == net or s[6] in PLANE_NETS:
                            continue
                        x1, y1, x2, y2 = s[0], s[1], s[2], s[3]
                        vx, vy = x2-x1, y2-y1
                        L2 = vx*vx + vy*vy
                        if L2 < 1e-12:
                            continue
                        # 沿扫描线采样找最近点
                        for k in range(int((cy-y)/0.1)+1):
                            sx = cx
                            sy = cy - k*0.1
                            if sy < y:
                                break
                            t = max(0.0, min(1.0, ((sx-x1)*vx+(sy-y1)*vy)/L2))
                            dd = hypot(sx-x1-t*vx, sy-y1-t*vy)
                            lim = s[4]/2.0 + w/2.0 + clr if len(s) > 4 else 0.5
                            if dd < lim and (best is None or dd < best[0]):
                                best = (dd, s[6],
                                        (round(x1,2),round(y1,2)),
                                        (round(x2,2),round(y2,2)),
                                        s[5])
                    if best:
                        print("      阻挡: %s 距%.3f seg=%s->%s L%s"
                              % (best[1], best[0], best[2], best[3], best[4]))

        for nm in ("EPD_SDA", "EPD_SCK"):
            ents = [d for d in esc if d[0] == nm]
            if not ents:
                print("\\n%s: 无逃逸转储" % nm); continue
            net, plist, pl = ents[-1]
            pl = pl + RESERVED
            w, clr = NET_SPEC.get(net, (0.2, 0.152))
            ref, pin = plist[0]
            pad = [p for p in allpads if p["ref"] == ref and str(p["pin"]) == str(pin)][0]
            g1, g2, vmap = rebuild_g(net, w, clr, pl)
            print("\\n== %s %s.%s 桩尖=(%.2f,%.2f)" % (nm, ref, pin,
                  pad["cx"], FPC_STUB_TY))
            diag_scan(pad, net, w, clr, pl, g1, g2)
            # 扫描带附近外网铜清单
            lo_x, hi_x, lo_y, hi_y = pad["cx"]-1.2, pad["cx"]+1.2, 16.5, 22.5
            print("  区域 [%.1f,%.1f]x[%.1f,%.1f] 外网铜:"
                  % (lo_x, hi_x, lo_y, hi_y))
            seen = {}
            for s in pl:
                if s[6] == net:
                    continue
                for (px, py) in ((s[0],s[1]), (s[2],s[3]),
                                 ((s[0]+s[2])/2, (s[1]+s[3])/2)):
                    if lo_x <= px <= hi_x and lo_y <= py <= hi_y:
                        seen.setdefault(s[6], []).append(
                            ((round(s[0],2),round(s[1],2)),
                             (round(s[2],2),round(s[3],2)), s[5]))
                        break
            for n2, segs in sorted(seen.items()):
                print("    %s: %d 段 %s" % (n2, len(segs), segs[:3]))
        import sys as _s, os
        _s.stdout.flush()
        os._exit(0)
'''
H = '    for it in range(MAX_ITER):\n        if it:'
assert src.count(H) == 1
src = src.replace(H, HOOK + "\n" + H)
open('dbg/_gen_dbg_entry.py', 'w').write(src)
import subprocess
import os as _os
r = subprocess.run([sys.executable, 'dbg/_gen_dbg_entry.py'],
                   capture_output=True, text=True,
                   cwd='/Users/huangyifu/Documents/Projects/BabyLog/PCB',
                   env=dict(_os.environ, PYTHONPATH='/Users/huangyifu/Documents/Projects/BabyLog/PCB'))
print(r.stdout[-9000:])
print("STDERR:", r.stderr[-1500:])
