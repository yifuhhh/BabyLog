#!/usr/bin/env python3
"""P12: BABYLOG_NO_ROUTE=1 时跳过全部布线 (FPC 桩/3V3 预缝合/信号布线/
内电层缝合全跳), 输出纯布局 PCB, 交由嘉立创EDA专业版内置自动布线."""
P = '/Users/huangyifu/Documents/Projects/BabyLog/PCB/gen_babylog.py'
src = open(P).read()

OLD = '''    print("== PCB 布线 ==")
    routes = route_all()
    pcb_doc, pcb_meta = emit_pcb(ctx, fps, devices, board_doc.uuid, routes)'''
NEW = '''    if os.environ.get("BABYLOG_NO_ROUTE"):
        print("== PCB 布线跳过 (BABYLOG_NO_ROUTE=1, 交由 EasyEDA 自动布线) ==")
        routes = None
    else:
        print("== PCB 布线 ==")
        routes = route_all()
    pcb_doc, pcb_meta = emit_pcb(ctx, fps, devices, board_doc.uuid, routes)'''

assert src.count(OLD) == 1, "anchor not unique: %d" % src.count(OLD)
src = src.replace(OLD, NEW)

import ast
ast.parse(src)
open(P, 'w').write(src)
print("patch25_noroute: OK")
