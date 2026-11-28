#!/usr/bin/env python3
"""梳齿延长可行性: 查 x -7..7, y 20..33 区域的元件布局"""
import sys
sys.path.insert(0, '/Users/huangyifu/Documents/Projects/BabyLog/PCB')
src = open('gen_babylog.py').read()
HOOK = '''
    if True:
        allpads, net2pads = build_pads()
        bodies = body_obstacles()
        print("== 区域元件 (x -24..24, y 6..34): 焊盘 ==")
        seen = {}
        for p in allpads:
            if -24 <= p["cx"] <= 24 and 6 <= p["cy"] <= 34:
                seen.setdefault(p["ref"], []).append(
                    (p["pin"], round(p["cx"],2), round(p["cy"],2)))
        for ref, pins in sorted(seen.items()):
            print("  %s: %s" % (ref, pins))
        print("== 区域器件体 ==")
        for (x1, y1, x2, y2, tag) in bodies:
            lox, hix = sorted((x1, x2)); loy, hiy = sorted((y1, y2))
            if lox < 24 and hix > -24 and loy < 34 and hiy > 6:
                print("  %s (%.2f,%.2f)-(%.2f,%.2f)" % (tag, x1, y1, x2, y2))
        print("== FPC 桩参数 ==")
        import re
        for kw in ("FPC_STUB", "FPC24", "fpc"):
            for m in re.finditer(kw + r"\\w*", src):
                pass
        return
'''
old = '    for it in range(MAX_ITER):\n        if it:'
assert src.count(old) == 1
src = src.replace(old, HOOK + old)
exec(compile(src, 'gen_babylog.py', 'exec'))
