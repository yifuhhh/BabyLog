#!/usr/bin/env python3
"""P10' 修正: 槽位用全局列排序 rank (相邻列错开), 而非本网焊盘 rank"""
P = '/Users/huangyifu/Documents/Projects/BabyLog/PCB/gen_babylog.py'
src = open(P).read()

OLD = '''        _slots = {}
        if net != "GND":
            for _k, _pc in enumerate(sorted({p["cx"] for p in allpads
                    if p["ref"] == "FPC1" and p["net"] == net and
                    not p["thru"]})):
                _slots[round(_pc, 2)] = (17.5, 18.5, 19.25)[_k % 3]
'''
NEW = '''        # 全局列排序 rank 定槽: 相邻 0.5 列槽位差 >= 0.75, 同槽列
        # 间距 >= 1.0 (> 0.802 过孔环), 互不封死 (log22 教训: 按本网
        # 焊盘 rank 则单桩网全 rank0 全挤 17.5, 相邻列同 y 互封).
        if not globals().get("_FPC_SLOT"):
            _fc_all = sorted({p["cx"] for p in allpads
                              if p["ref"] == "FPC1" and p["net"] != "GND"
                              and p["net"] not in (None, "NC")
                              and not p["thru"]})
            globals()["_FPC_SLOT"] = {round(_c, 2):
                                      (17.5, 18.5, 19.25)[_k % 3]
                                      for _k, _c in enumerate(_fc_all)}
        _slots = ({round(p["cx"], 2): _FPC_SLOT[round(p["cx"], 2)]
                   for p in allpads
                   if p["ref"] == "FPC1" and p["net"] == net and
                   not p["thru"] and round(p["cx"], 2) in _FPC_SLOT}
                  if net != "GND" else {})
'''
assert src.count(OLD) == 1, "锚点不唯一: %d" % src.count(OLD)
src = src.replace(OLD, NEW)
import ast
ast.parse(src)
open(P, 'w').write(src)
print("槽位全局 rank 写入成功")
