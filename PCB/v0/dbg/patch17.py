
# P8: 清除遗留预置铜 + FPC 北缘逃逸 (东行网走顶边高速, 梳口只留南行网)
SRC = "/Users/huangyifu/Documents/Projects/BabyLog/PCB/gen_babylog.py"
src = open(SRC).read()

def rep(old, new, cnt=1):
    assert src.count(old) == cnt, "anchor not unique/found: %r (count=%d)" % (
        old[:60], src.count(old))
    return src.replace(old, new, cnt)

# ---- A) FPC_NORTH 定义 (紧随 FPC_STUB_TY) ----
src = rep(
"""FPC_STUB_TY = 20.0      # P6: 桩尖延至开阔区, 每网私有列走廊直达, 梳口车道死锁根除
""",
"""FPC_STUB_TY = 20.0      # P6: 桩尖延至开阔区, 每网私有列走廊直达, 梳口车道死锁根除
# P8: 北缘逃逸引脚 (焊盘顶 38.45 至板边 42 是空闲顶边走廊):
# 东行网(VSH/VSL/VCOM/PREVGH/PREVGL/GDR/RESE_N)目标全在东北,
# NRES 目标在西北, 3V3_EPD p19 目标在东侧 L2/Q5 — 全部无需过南梳口,
# 梳口只留 U4 南行网 (SDA/SCK/NCS/NDC/BUSY) + 3V3_EPD p1 西行, 交叉拓扑归零.
FPC_NORTH = (8, 11, 12, 13, 14, 15, 16, 17, 19)
""")

# ---- B) 清除三块遗留 RESERVED (每列预留段/RESE_N 通道/NRES 走廊) ----
# 行切片法: 注释有折行, 逐字符锚点太脆
lines = src.split("\n")
i0 = next(k for k, ln in enumerate(lines)
         if "FPC 每引脚逃逸柱永久预订" in ln)
i1 = next(k for k, ln in enumerate(lines)
         if '"EPD_NRES")]' in ln and k > i0)
assert i1 - i0 == 24, "RESERVED 段行数异常: %d" % (i1 - i0)
new_b = """    # P8: 清除 log14 时代的梳区遗留预置铜 (每列预留段 / RESE_N 通道 / NRES 走廊).
    # 预置铜是静态障碍: 不参与路由谈判, rip 不清, keepout 不管. P6 桩尖下移到
    # y=19.75 后, NRES 西行街 (y=27.5) 横切全部扫描线, 是 log17/18 逃逸失败真凶;
    # 每列预留段 (28.25..31.7) 同样毒化梳区. 东行网已改走北缘高速 (FPC_NORTH),
    # 梳区完全交给 P7 keepout + 预扇出桩, 不再需要任何预置铜.
    RESERVED = []""".split("\n")
lines[i0:i1 + 1] = new_b
src = "\n".join(lines)

# ---- C) find_entry 北缘分支 ----
src = rep(
"""    if pad["fp"] == "FPC24F":
        # 预扇出长桩: 入口必须越过桩末端 (避免落入拥挤带口袋)
        min_d = cy - FPC_STUB_TY + 0.25
""",
"""    if pad["fp"] == "FPC24F" and int(pad["pin"]) in FPC_NORTH:
        # P8 北缘逃逸: 北向越过焊盘顶 (38.45), 顶边走廊 38.6..40.7 无梳齿无桩;
        # 先到者走低 (38.65), 后到者叠高, 谈判自然形成按东行深度错开的车队
        tried = set()
        for step in range(1, int(3.0 / 0.05) + 2):
            d = step * 0.05
            if d < 0.85:
                continue
            if d > 3.0:
                break
            x, y = cx, cy + d
            if y > 41.4:
                break
            i, j = gix(x), giy(y)
            if (i, j) in tried or not (0 <= i < NXG and 0 <= j < NYG):
                continue
            tried.add((i, j))
            gx, gy = cellx(i), celly(j)
            if not seg_pts_clear(cx, cy, gx, gy, net, w, clr, allpads, placed,
                                 skip_d=t_own, bodies=bodies):
                continue
            if g1 is not None and g1[i * NYG + j] and g2[i * NYG + j]:
                continue    # 入口格点双层数据均禁行 -> 封口袋, 弃
            return (gx, gy, False)
        return None
    if pad["fp"] == "FPC24F":
        # 预扇出长桩: 入口必须越过桩末端 (避免落入拥挤带口袋)
        min_d = cy - FPC_STUB_TY + 0.25
""")

# ---- D) 预扇出: GND/北缘引脚不占梳齿 ----
src = rep(
"""        if pad["net"] not in net2pads or pad["net"] == "NC":
            continue
        cx, cy = pad["cx"], pad["cy"]
        ty = FPC_STUB_TY
""",
"""        if pad["net"] not in net2pads or pad["net"] == "NC":
            continue
        if pad["net"] in PLANE_NETS or int(pad["pin"]) in FPC_NORTH:
            continue    # GND 靠铺铜+缝合; 北缘引脚不占梳齿
        cx, cy = pad["cx"], pad["cy"]
        ty = FPC_STUB_TY
""")

# ---- E) fail_pts: 北缘引脚无南桩尖 ----
src = rep(
"""            if p["fp"] == "FPC24F":
                fail_pts.append((p["cx"], FPC_STUB_TY - 0.3))
""",
"""            if p["fp"] == "FPC24F" and int(p["pin"]) not in FPC_NORTH:
                fail_pts.append((p["cx"], FPC_STUB_TY - 0.3))
""")

import ast
ast.parse(src)
open(SRC, "w").write(src)
print("P8 patch applied OK")
