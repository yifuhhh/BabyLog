#!/usr/bin/env python3
"""log20 终局解剖: 对每个逃逸必败网, 找入口扫描线上第一个封锁点及最近异网铜"""
import sys
sys.path.insert(0, '/Users/huangyifu/Documents/Projects/BabyLog/PCB')
src = open('gen_babylog.py').read()
HOOK = '''
    if True:
        import pickle
        dumps = pickle.load(open('dbg/route_fail_dumps.pkl','rb'))
        allpads, net2pads = build_pads()
        bodies = body_obstacles()
        esc = [d for d in dumps if len(d) == 3]
        w, clr = 0.15, 0.1

        def col_block(net, pl):
            """该网全部 FPC 焊盘列的扫描线封锁点 + 最近异网铜"""
            pl2 = pl + RESERVED
            g1, g2 = build_grid(net, w, clr, allpads, bodies)
            tail_keepout(g1, net); tail_keepout(g2, net)
            apply_placed(g1, pl2, w, clr, net, 1)
            apply_placed(g2, pl2, w, clr, net, 2)
            out = []
            for pad in net2pads[net]:
                if pad["fp"] != "FPC24F":
                    continue
                cx, cy = pad["cx"], pad["cy"]
                # 复现 find_entry 扫描: y 19.75..18.0
                first_bad = None
                for step in range(1, int(19.7/0.05)+2):
                    d = step * 0.05
                    if d < 17.95 or d > 19.7:
                        continue
                    y = cy - d
                    if not seg_pts_clear(cx, cy, cx, y, net, w, clr,
                                         allpads, pl2, skip_d=0.8,
                                         bodies=bodies):
                        first_bad = y
                        break
                if first_bad is None:
                    out.append((pad["ref"], pad["pin"], "扫描线通", None))
                    continue
                # 找封锁点附近 0.6mm 内异网铜
                blk = []
                for (x1,y1,x2,y2,ww,lay,nnet) in pl2:
                    if nnet == net:
                        continue
                    # 线段到点 距离
                    vx, vy = x2-x1, y2-y1
                    L2 = vx*vx + vy*vy
                    if L2 < 1e-12:
                        d2 = (cx-x1)**2 + (first_bad-y1)**2
                    else:
                        t = max(0.0, min(1.0, ((cx-x1)*vx+(first_bad-y1)*vy)/L2))
                        d2 = (cx-x1-t*vx)**2 + (first_bad-y1-t*vy)**2
                    if d2 < 0.6**2:
                        blk.append((nnet, lay, round(x1,2), round(y1,2),
                                    round(x2,2), round(y2,2), round(ww,2)))
                # 也查异网焊盘
                for p2 in allpads:
                    if p2["net"] == net:
                        continue
                    dx, dy = p2["cx"]-cx, p2["cy"]-first_bad
                    rr = max(p2["hw"], p2["hh"]) + 0.25
                    if dx*dx + dy*dy < rr*rr:
                        blk.append((p2["net"], 0, p2["ref"], p2["pin"],
                                    round(p2["cx"],2), round(p2["cy"],2),
                                    round(max(p2["hw"],p2["hh"]),2)))
                out.append((pad["ref"], pad["pin"],
                            "封@y%.2f" % first_bad, blk[:4]))
            return out

        seen = {}
        for d in esc:
            seen[d[0]] = d   # 每网取最末次
        for net in ("EPD_NCS", "VCOM", "PREVGH", "EPD_NRES", "PREVGL", "GDR"):
            if net not in seen:
                print("\\n%s: 无逃逸转储" % net); continue
            _, pads, pl = seen[net]
            print("\\n== %s (末次逃逸失败, 快照%d段)" % (net, len(pl)))
            for r in col_block(net, pl):
                print("  %s.%s %s" % (r[0], r[1], r[2]))
                for b in (r[3] or []):
                    print("      异网: %s L%s (%s,%s)->(%s,%s) w%s" % b)
        import sys as _s
        _s.exit(0)

'''
i = src.find('    for it in range(MAX_ITER):\n        if it:')
assert i > 0
out = src[:i] + HOOK + src[i:]
open('dbg/dbg_run_fin.py', 'w').write(out)
print('written')
