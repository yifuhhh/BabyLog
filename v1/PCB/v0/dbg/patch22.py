#!/usr/bin/env python3
"""pops 上限 600k→1.2M (glay) / 300k→600k: 大口袋预算型失败修复
(EPD_NCS 空板口袋 808k 状态路径存在但 600k 耗尽; 真密封口袋小, 堆排空快不受影响)"""
P = '/Users/huangyifu/Documents/Projects/BabyLog/PCB/gen_babylog.py'
src = open(P).read()
OLD = "        if pops > (600000 if glay is not None else 300000):"
NEW = "        if pops > (1200000 if glay is not None else 600000):"
assert src.count(OLD) == 1, "锚点数: %d" % src.count(OLD)
src = src.replace(OLD, NEW)
import ast
ast.parse(src)
open(P, 'w').write(src)
print("pops 上限已提升")
