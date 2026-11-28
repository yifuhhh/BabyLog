#!/usr/bin/env python3
"""失败现场梳区解剖: 谁封了 SDA 的 L1 车道"""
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
        net, s, g, pl = [d for d in astar_fails if d[0] == "EPD_SDA"][-1]
        print("常数: HW=%s C_AX=%s C_OFF=%s C_DIAG=%s VIA=%s" %
              (HW, C_AX, C_OFF, C_DIAG, VIA_COST))
        print("SDA 末次快照 %d 段, 梳区外网铜 (x -7..7, y 25..40):" % len(pl))
        for (x1, y1, x2, y2, ww, lay, nnet) in pl:
            if nnet == "EPD_SDA":
                continue
            lox, hix = sorted((x1, x2)); loy, hiy = sorted((y1, y2))
            if lox > 7 or hix < -7 or loy > 40 or hiy < 25:
                continue
            print("  %-9s L%d w%.2f (%.2f,%.2f)-(%.2f,%.2f)"
                  % (nnet, lay, ww, x1, y1, x2, y2))
        print("\\nL1 车道行占用 (y 26.0..28.4, 0.125 步, x -7..7 被封格数/总格数):")
        for yy in [26.0 + 0.125 * k for k in range(19)]:
            cnt = tot = 0
            for xx in [-7.0 + 0.125 * k for k in range(113)]:
                tot += 1
                for (x1, y1, x2, y2, ww, lay, nnet) in pl:
                    if nnet == "EPD_SDA" or lay != 1:
                        continue
                    if (min(x1,x2)-ww/2-0.22 <= xx <= max(x1,x2)+ww/2+0.22
                            and min(y1,y2)-ww/2-0.22 <= yy <= max(y1,y2)+ww/2+0.22):
                        cnt += 1
                        break
            bar = "#" * int(cnt * 40 / tot)
            print("  y=%.2f  %3d/%3d %s" % (yy, cnt, tot, bar))
        return
'''
old = '    for it in range(MAX_ITER):\n        if it:'
assert src.count(old) == 1
src = src.replace(old, HOOK + old)
exec(compile(src, 'gen_babylog.py', 'exec'))
