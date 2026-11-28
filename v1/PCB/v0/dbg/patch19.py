#!/usr/bin/env python3
"""P10: 禁带内全面禁孔.
log20 破案: 每个逃逸必败网 (NCS/NRES/VCOM/PREVGH/GDR/PREVGL) 的扫描线
都在 y19.75 被封, 封锁者全是西侧邻网的 L1->L2 转换过孔, 且都偏移
+0.25mm 落在列间中线 (±0.36 豁免 > 0.5 间距/2). 过孔封禁半径 0.4 >
列间距 0.5 所需间隙 0.4635-0.25=... 直接算: 邻列扫描线距过孔中心仅
0.25mm, 而过孔需 0.3+0.1=0.4 -> 永久封死. 先布网不会让位 (它自身
成功), 谈判死锁.
修复: vmap 对禁带 (x±7, y17..38.5) 无豁免全面禁孔. 路线被迫 L1 自有
列直下到 y<17 开阔区再换层, 列间过孔整类冲突归零. 扫描线 (y18..37.7)
全程只见邻列 ±0.5 的走线 (间隙 0.175 << 0.5), 永不被封.
已知带内过孔 7 个 (GDR/NDC/BUSY/3V3_EPD x2/PREVGH/RESE_N) 全部需
下移, 拓扑可行 (列直下 + 开阔区过孔).
"""
import ast

P = '/Users/huangyifu/Documents/Projects/BabyLog/PCB/gen_babylog.py'
src = open(P).read()

OLD = "        u4_strip_keepout(vmap, net)\n        for _c in VFORBID.get(net, ()):"
NEW = """        u4_strip_keepout(vmap, net)
        # P10: 禁带内全面禁孔. log20 破案: 逃逸必败网扫描线全部在
        # y~19.6 被邻网 L1->L2 过孔封死 -- 过孔偏移 0.25 落在列间中线
        # (±0.36 豁免 > 0.25 半距), 距邻列扫描线 0.25 < 过孔所需 0.4,
        # 先布网永久封死后布网, 谈判死锁. 禁带禁孔后路线被迫 L1 自有
        # 列直下 y<17 开阔区换层, 列间过孔整类冲突归零.
        for _vi in range(gix(-7.0), gix(7.0) + 1):
            _vb = _vi * NYG
            for _vj in range(giy(17.0), giy(38.5) + 1):
                vmap[_vb + _vj] = 1
        for _c in VFORBID.get(net, ()):"""

assert src.count(OLD) == 1, "P10 锚点不唯一: %d" % src.count(OLD)
src = src.replace(OLD, NEW)
ast.parse(src)
open(P, 'w').write(src)
print("P10 已写入, 语法 OK")
