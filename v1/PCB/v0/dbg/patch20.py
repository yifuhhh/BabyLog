#!/usr/bin/env python3
"""P10 -> P10': 禁带禁孔仅豁免本网列心槽位三格"""
P = '/Users/huangyifu/Documents/Projects/BabyLog/PCB/gen_babylog.py'
src = open(P).read()

OLD = '''        # P10: 禁带内全面禁孔. log20 破案: 逃逸必败网扫描线全部在
        # y~19.6 被邻网 L1->L2 过孔封死 -- 过孔偏移 0.25 落在列间中线
        # (±0.36 豁免 > 0.25 半距), 距邻列扫描线 0.25 < 过孔所需 0.4,
        # 先布网永久封死后布网, 谈判死锁. 禁带禁孔后路线被迫 L1 自有
        # 列直下 y<17 开阔区换层, 列间过孔整类冲突归零.
        for _vi in range(gix(-7.0), gix(7.0) + 1):
            _vb = _vi * NYG
            for _vj in range(giy(17.0), giy(38.5) + 1):
                vmap[_vb + _vj] = 1
'''
NEW = '''        # P10': 禁带内禁孔, 仅豁免本网梳齿列心槽位三格. log21 破案:
        # 嘴区唯一进出 = L2 走廊 (y16.6..17 L1 车道墙 + 梳区全宽禁
        # 行), glay=1 要求 L1 入口, P10 连列心也禁 => 走廊无孔可换层
        # = 结构性密封 (SCK 600k pops 爆炸 / VSL L1 口袋 875 格).
        # 列心过孔距邻列扫描线 0.5, 距邻列入口(y19.75) >= 0.625, 均
        # 在 0.577 审计环外; 相邻列槽位错开 >= 0.75, 过孔封锁环互不
        # 叠加, 绕行侧格恒存在. 列心 y>19.5 与 ±0.25 走廊格 (log20
        # 元凶位, 距邻列 0.25 < 0.4) 维持全禁.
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
'''
assert src.count(OLD) == 1, "锚点不唯一: %d" % src.count(OLD)
src = src.replace(OLD, NEW)
import ast
ast.parse(src)
open(P, 'w').write(src)
print("P10' 写入成功")
