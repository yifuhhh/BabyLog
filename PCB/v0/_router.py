
# ============================================================
#  PCB 自动布线器 (网格 0.25mm, 双层 A* + 内电层缝合孔)
# ============================================================
import heapq

GRID = 0.25
NXG, NYG = 365, 337          # x: -45.5 + i*0.25, y: -42.0 + j*0.25
def cellx(i):
    return -45.5 + i * GRID
def celly(j):
    return -42.0 + j * GRID
def gix(x):
    return int(round((x + 45.5) / GRID))
def giy(y):
    return int(round((y + 42.0) / GRID))

# 天线禁布区 (mm: x1,y1,x2,y2)
KZ1 = (-17.75, -33.5, -12.75, -14.5)     # 模块边缘外 5mm
KZ2 = (-12.75, -31.0, -10.1, -17.0)      # WROOM 天线带
KZ_CH = (-14.35, -42.0, -12.85, -33.5)   # 内电层开槽通道(仅内层)
FPC_TAIL = (-9.2, 38.5, 9.2, 42.0)       # FPC 软排线翻折区(顶层禁件禁线)
BATT_RECT = (-25.3, -13.8, 25.3, 20.8)   # 电池投影区(禁器件, 铜可走)
# 内电层多边形 (GND/3V3 平面, 天线区开槽, 通道到南边缘)
PLANE_NOTCH = [(-45.5, -42), (-14.35, -42), (-14.35, -33.5), (-17.75, -33.5),
               (-17.75, -14.5), (-10.1, -14.5), (-10.1, -17), (-12.75, -17),
               (-12.75, -31), (-10.1, -31), (-10.1, -33.5), (-12.85, -33.5),
               (-12.85, -42), (45.5, -42), (45.5, 42), (-45.5, 42)]

# 网络线宽/线距 (mm)
NET_SPEC = {
    "VBAT": (0.8, 0.25), "VBAT_SW": (0.8, 0.25), "SW_BUCK": (0.8, 0.25),
    "VIN": (0.5, 0.2), "VBUS": (0.5, 0.2), "AVDD_3V3": (0.5, 0.2),
    "3V3_EPD": (0.5, 0.2), "SW_EPD": (0.5, 0.2), "RESE_N": (0.5, 0.2),
    "GDR": (0.3, 0.2), "N_PMP": (0.3, 0.2), "PREVGH": (0.3, 0.2),
    "PREVGL": (0.3, 0.2), "VSH": (0.3, 0.2), "VSL": (0.3, 0.2),
    "VCOM": (0.3, 0.2), "NFC_PWR": (0.3, 0.2), "PWR_RTC": (0.3, 0.2),
    "SPK_P": (0.5, 0.25), "SPK_N": (0.5, 0.25), "PA_INP": (0.3, 0.2),
    "PA_INN": (0.3, 0.2), "AC_P": (0.3, 0.2), "AC_N": (0.3, 0.2),
    "PWR_ON": (0.3, 0.2),
}
PLANE_NETS = ("GND", "3V3")

def _rot(x, y, ang):
    a = int(ang) % 360
    if a == 0:
        return x, y
    if a == 90:
        return -y, x
    if a == 180:
        return -x, -y
    if a == 270:
        return y, -x
    raise ValueError("angle %r" % ang)

def build_pads():
    """全部焊盘清单: [dict(ref,pin,net,cx,cy,hw,hh,thru,fp)] 与 net->{pads}"""
    allpads, net2pads = [], {}
    for inst in INSTS:
        ref = inst["ref"]
        x, y, ang = PCB_POS[ref]
        fpname = DEV_FP[inst["dev"]]
        spec = FPS[fpname]
        thru = spec[3]
        for p in spec[0]:
            num = str(p[0])
            net = inst["nets"].get(num, "")
            if net in ("", "NC"):
                continue
            rx, ry = _rot(p[1], p[2], ang)
            cx, cy = x + rx, y + ry
            if thru:
                r = p[3] / 2.0
                hw = hh = r
            else:
                a = int(ang) % 360
                w, h = (p[3], p[4]) if a in (0, 180) else (p[4], p[3])
                hw, hh = w / 2.0, h / 2.0
            pad = dict(ref=ref, pin=num, net=net, cx=cx, cy=cy,
                        hw=hw, hh=hh, thru=thru, fp=fpname,
                        icx=x, icy=y)
            allpads.append(pad)
            net2pads.setdefault(net, []).append(pad)
    return allpads, net2pads

# 顶层本体障碍 (连接器外壳压线区): (x1,y1,x2,y2)
def body_obstacles():
    R = []
    def add(ref, w, h, margin=0.1):
        if ref not in PCB_POS:
            return
        x, y, ang = PCB_POS[ref]
        a = int(ang) % 360
        if a in (90, 270):
            w, h = h, w
        R.append((x - w / 2 - margin, y - h / 2 - margin,
                 x + w / 2 + margin, y + h / 2 + margin))
    add("FPC1", 15.0, 5.0)
    add("MIC1", 5.0, 5.0)
    add("USB1", 9.2, 8.0)
    add("SW1", 8.2, 5.2)
    return R

# 焊盘逃逸方向
def esc_dirs(pad):
    fp = pad["fp"]
    if fp == "FPC24F":
        return [(0.0, -1.0)]
    if fp == "WROOM1":
        dy = -1.0 if pad["cy"] < pad["icy"] else 1.0
        return [(0.0, dy), (-0.7 * (1 if pad["cx"] < 0 else -1), dy),
                (0.0, -dy), (0.7 * (1 if pad["cx"] < 0 else -1), -dy)]
    # 默认: 远离元件中心, 8 方向按夹角排序
    dx, dy = pad["cx"] - pad["icx"], pad["cy"] - pad["icy"]
    n = (dx * dx + dy * dy) ** 0.5
    if n < 1e-6:
        return [(1.0, 0.0)]
    ux, uy = dx / n, dy / n
    dirs = []
    import math
    for k in range(8):
        a = k * math.pi / 4
        vx, vy = math.cos(a), math.sin(a)
        d = -(vx * ux + vy * uy)
        heapq.heappush(dirs, (d, vx, vy))
    out = []
    while dirs:
        _, vx, vy = heapq.heappop(dirs)
        out.append((vx, vy))
    return out

def in_rect(x, y, r, grow=0.0):
    return (r[0] - grow <= x <= r[2] + grow and r[1] - grow <= y <= r[3] + grow)

def build_grid(net, w, clr, allpads, bodies):
    """静态障碍栅格: 返回 (g1, g2) bytearray, 1=禁行"""
    grow = w / 2.0 + clr + 0.06
    g1 = bytearray(NXG * NYG)
    g2 = bytearray(NXG * NYG)
    def mark(g, x1, y1, x2, y2):
        i1, i2 = max(0, gix(x1)), min(NXG - 1, gix(x2))
        j1, j2 = max(0, giy(y1)), min(NYG - 1, giy(y2))
        for i in range(i1, i2 + 1):
            base = i * NYG
            g[base + j1:base + j2 + 1] = b"\x01" * (j2 - j1 + 1)
    # 板边内缩 0.5
    mark(g1, -45.5, -45.5, -45.0, 45.0)
    mark(g1, 45.0, -45.5, 45.5, 45.5)
    mark(g1, -45.5, -45.5, 45.5, -41.5)
    mark(g1, -45.5, 41.5, 45.5, 45.5)
    mark(g2, -45.5, -45.5, -45.0, 45.0)
    mark(g2, 45.0, -45.5, 45.5, 45.5)
    mark(g2, -45.5, -45.5, 45.5, -41.5)
    mark(g2, -45.5, 41.5, 45.5, 45.5)
    for r in (KZ1, KZ2):
        mark(g1, r[0], r[1], r[2], r[3])
        mark(g2, r[0], r[1], r[2], r[3])
    mark(g1, FPC_TAIL[0], FPC_TAIL[1], FPC_TAIL[2], FPC_TAIL[3])
    for b in bodies:
        mark(g1, b[0], b[1], b[2], b[3])
    for p in allpads:
        if p["net"] == net and p["thru"]:
            continue               # 同网 THT 焊盘可通行
        x1, y1 = p["cx"] - p["hw"] - grow, p["cy"] - p["hh"] - grow
        x2, y2 = p["cx"] + p["hw"] + grow, p["cy"] + p["hh"] + grow
        mark(g1, x1, y1, x2, y2)
        if p["thru"] or p["net"] != net:
            mark(g2, x1, y1, x2, y2)
    return g1, g2

def apply_placed(g, placed, w_cur, clr):
    """已布线段/过孔叠加为障碍"""
    for (x1, y1, x2, y2, wl, lay) in placed:
        if lay == 2:
            continue
        r = wl / 2.0 + w_cur / 2.0 + clr + 0.05
        i1, i2 = max(0, gix(min(x1, x2) - r)), min(NXG - 1, gix(max(x1, x2) + r))
        j1, j2 = max(0, giy(min(y1, y2) - r)), min(NYG - 1, giy(max(y1, y2) + r))
        for i in range(i1, i2 + 1):
            cx_ = cellx(i)
            base = i * NYG
            for j in range(j1, j2 + 1):
                cy_ = celly(j)
                # 点到线段距离
                vx, vy = x2 - x1, y2 - y1
                L2 = vx * vx + vy * vy
                if L2 < 1e-12:
                    d2 = (cx_ - x1) ** 2 + (cy_ - y1) ** 2
                else:
                    t = max(0.0, min(1.0, ((cx_ - x1) * vx + (cy_ - y1) * vy) / L2))
                    d2 = (cx_ - x1 - t * vx) ** 2 + (cy_ - y1 - t * vy) ** 2
                if d2 <= r * r:
                    g[base + j] = 1

def seg_clear(x1, y1, x2, y2, r, g, allpads, net, bodies):
    """线段 (x1,y1)-(x2,y2) 半宽 r 是否无障碍"""
    n = max(1, int(((x2 - x1) ** 2 + (y2 - y1) ** 2) ** 0.5 / 0.125))
    for k in range(n + 1):
        t = k / n
        x, y = x1 + (x2 - x1) * t, y1 + (y2 - y1) * t
        i, j = gix(x), giy(y)
        if not (0 <= i < NXG and 0 <= j < NYG):
            return False
        if g[i * NYG + j]:
            return False
    return True

def find_entry(pad, g1, allpads, bodies):
    """SMD 焊盘逃逸: 返回 (ex, ey) 网格中心点, 或 None"""
    cx, cy = pad["cx"], pad["cy"]
    for (dx, dy) in esc_dirs(pad):
        for step in range(2, 40):
            d = step * 0.125
            x, y = cx + dx * d, cy + dy * d
            if abs(x) > 44.9 or abs(y) > 41.4:
                break
            i, j = gix(x), giy(y)
            if not (0 <= i < NXG and 0 <= j < NYG):
                break
            if not g1[i * NYG + j]:
                return cellx(i), celly(j)
    return None

ASTAR_DIRS = [(1, 0, 1.0), (-1, 0, 1.0), (0, 1, 1.0), (0, -1, 1.0),
              (1, 1, 1.414), (1, -1, 1.414), (-1, 1, 1.414), (-1, -1, 1.414)]

def astar(g1, g2, start, goal):
    """start/goal=(i,j). 返回路径 [(x,y,layer)] 或 None"""
    h0 = ((start[0] - goal[0]) ** 2 + (start[1] - goal[1]) ** 2) ** 0.5
    heap = [(h0, 0.0, start[0], start[1], 0)]
    best = {(start[0], start[1], 0): 0.0}
    came = {}
    pops = 0
    while heap:
        f, cost, i, j, l = heapq.heappop(heap)
        if (i, j) == goal:
            path = [(i, j, l)]
            while (i, j, l) in came:
                i, j, l = came[(i, j, l)]
                path.append((i, j, l))
            path.reverse()
            return [(cellx(a), celly(b), c + 1) for (a, b, c) in path]
        pops += 1
        if pops > 260000:
            return None
        if best.get((i, j, l), 1e18) < cost - 1e-9:
            continue
        for (di, dj, w) in ASTAR_DIRS:
            ni, nj = i + di, j + dj
            if not (0 <= ni < NXG and 0 <= nj < NYG):
                continue
            grid = g1 if l == 0 else g2
            if grid[ni * NYG + nj]:
                continue
            nc = cost + w
            key = (ni, nj, l)
            if nc < best.get(key, 1e18) - 1e-9:
                best[key] = nc
                came[key] = (i, j, l)
                h = ((ni - goal[0]) ** 2 + (nj - goal[1]) ** 2) ** 0.5
                heapq.heappush(heap, (nc + h, nc, ni, nj, l))
        # 换层 (过孔)
        other = g1 if l == 1 else g2
        if not other[i * NYG + j]:
            nc = cost + 25.0
            key = (i, j, 1 - l)
            if nc < best.get(key, 1e18) - 1e-9:
                best[key] = nc
                came[key] = (i, j, l)
                heapq.heappush(heap, (nc + ((i - goal[0]) ** 2 + (j - goal[1]) ** 2) ** 0.5,
                                      nc, i, j, 1 - l))
    return None

def path_to_segments(path, w, net, out_lines, out_vias, placed, clr):
    """路径 -> LINE/VIA 记录; 追加到 placed"""
    # 去掉共线中间点 (分层处理)
    pts = [path[0]]
    for k in range(1, len(path) - 1):
        px, py, pl = pts[-1]
        x, y, l = path[k]
        nx, ny, nl = path[k + 1]
        if pl == l == nl and abs((y - py) * (nx - x) - (x - px) * (ny - y)) < 1e-9:
            continue
        pts.append(path[k])
    pts.append(path[-1])
    for k in range(len(pts) - 1):
        x1, y1, l1 = pts[k]
        x2, y2, l2 = pts[k + 1]
        if l1 != l2:
            out_vias.append((net, x1, y1))
            placed.append((x1, y1, x1, y1, 0.6, 1))
            placed.append((x1, y1, x1, y1, 0.6, 2))
            continue
        out_lines.append((net, l1, x1, y1, x2, y2, w))
        placed.append((x1, y1, x2, y2, w, l1))

def stitch_vias(net, pads, g1, g2, allpads, bodies, out_lines, out_vias, placed, clr):
    """GND/3V3 SMD 焊盘: 短 stub + 缝合过孔到内电层"""
    okc, failc = 0, 0
    for pad in pads:
        if pad["thru"]:
            continue                    # THT 直通内电层
        if pad["fp"] == "WROOM1" and abs(pad["cy"] - pad["icy"]) < 3:
            pass                          # 模块中部焊盘也照常处理
        w = 0.3
        cx, cy = pad["cx"], pad["cy"]
        placed_ok = False
        for (dx, dy) in esc_dirs(pad):
            for d in (0.9, 1.15, 1.4, 1.7, 2.1):
                x, y = cx + dx * d, cy + dy * d
                if abs(x) > 44.8 or abs(y) > 41.3:
                    continue
                if in_rect(x, y, KZ1, 0.45) or in_rect(x, y, KZ2, 0.45):
                    continue
                if in_rect(x, y, KZ_CH, 0.45):
                    continue
                # 过孔焊盘与本体/禁布区检查
                i, j = gix(x), giy(y)
                if not (0 <= i < NXG and 0 <= j < NYG):
                    continue
                # 过孔盘 0.6 -> 用半宽 0.3+0.15 间隙检查两层
                vr = 0.45
                bad = False
                for p2 in allpads:
                    if p2["net"] == net:
                        continue
                    if abs(p2["cx"] - x) < p2["hw"] + vr and abs(p2["cy"] - y) < p2["hh"] + vr:
                        bad = True
                        break
                if bad:
                    continue
                for b in bodies:
                    if in_rect(x, y, b, vr):
                        bad = True
                        break
                if bad:
                    continue
                if in_rect(x, y, FPC_TAIL, vr):
                    continue
                # stub 与过孔位置均需在已布线障碍外 (对同网不检查)
                if not seg_clear(cx, cy, x, y, 0.15, g1, allpads, net, bodies):
                    continue
                # 过孔盘占位检查(用栅格: 已含异网焊盘, 未含已布线)
                clash = False
                for (px1, py1, px2, py2, wl, lay) in placed:
                    if lay == 2:
                        continue
                    r = wl / 2.0 + 0.45
                    vx, vy = px2 - px1, py2 - py1
                    L2 = vx * vx + vy * vy
                    if L2 < 1e-12:
                        d2 = (x - px1) ** 2 + (y - py1) ** 2
                    else:
                        t = max(0.0, min(1.0, ((x - px1) * vx + (y - py1) * vy) / L2))
                        d2 = (x - px1 - t * vx) ** 2 + (y - py1 - t * vy) ** 2
                    if d2 <= r * r:
                        clash = True
                        break
                if clash:
                    continue
                out_lines.append((net, 1, cx, cy, x, y, w))
                out_vias.append((net, x, y))
                placed.append((cx, cy, x, y, w, 1))
                placed.append((x, y, x, y, 0.6, 1))
                placed.append((x, y, x, y, 0.6, 2))
                okc += 1
                placed_ok = True
                break
            if placed_ok:
                break
        if not placed_ok:
            failc += 1
            print("  [缝合孔失败] %s.%s (%s) @(%.1f,%.1f)" %
                  (pad["ref"], pad["pin"], net, pad["cx"], pad["cy"]))
    return okc, failc

def route_all():
    allpads, net2pads = build_pads()
    bodies = body_obstacles()
    out_lines = []   # (net, layerId 1/2, x1,y1,x2,y2, w)
    out_vias = []    # (net, x, y)
    placed = []       # (x1,y1,x2,y2,w,layer 1/2)
    stats = {}
    # ---- 1. 内电层缝合 ----
    for pnet in PLANE_NETS:
        pads = net2pads.get(pnet, [])
        g1, g2 = build_grid(pnet, 0.3, 0.15, allpads, bodies)
        okc, failc = stitch_vias(pnet, pads, g1, g2, allpads, bodies,
                                 out_lines, out_vias, placed, 0.15)
        stats[pnet] = (okc, failc)
        print("缝合孔 %s: %d ok / %d 失败" % (pnet, okc, failc))
    # ---- 2. 信号/电源网 ----
    nets = [n for n in net2pads if n not in PLANE_NETS]
    def order_key(n):
        w, clr = NET_SPEC.get(n, (0.2, 0.2))
        return (-w, -len(net2pads[n]), n)
    nets.sort(key=order_key)
    nfail = 0
    for net in nets:
        pads = net2pads[net]
        if len(pads) < 2:
            continue
        w, clr = NET_SPEC.get(net, (0.2, 0.2))
        g1, g2 = build_grid(net, w, clr, allpads, bodies)
        apply_placed(g1, placed, w, clr)
        apply_placed(g2, placed, w, clr)
        # 焊盘起点: SMD=逃逸点, THT=中心
        entries = []
        for pad in pads:
            if pad["thru"]:
                entries.append((pad, (gix(pad["cx"]), giy(pad["cy"])), None))
            else:
                e = find_entry(pad, g1, allpads, bodies)
                entries.append((pad, (gix(e[0]), giy(e[1"])) if e else None, None))
        # 链式最近邻
        unvisited = [k for k in range(len(pads)) if entries[k][1] is not None]
        skipped = len(pads) - len(unvisited)
        if skipped:
            print("  [逃逸失败] %s: %d 焊盘" % (net, skipped))
            nfail += skipped
        if len(unvisited) < 2:
            continue
        # 起点: THT 优先 (免过孔)
        cur = min(unvisited, key=lambda k: -pads[k]["thru"])
        chain = [cur]
        unvisited.remove(cur)
        while unvisited:
            si, sj = entries[cur][1]
            nk = min(unvisited, key=lambda k: (entries[k][1][0] - si) ** 2 +
                     (entries[k][1][1] - sj) ** 2)
            gi, gj = entries[nk][1]
            path = astar(g1, g2, (si, sj), (gi, gj))
            if path is None:
                print("  [布线失败] %s: %s.%s -> %s.%s" %
                      (net, pads[cur]["ref"], pads[cur]["pin"],
                       pads[nk]["ref"], pads[nk]["pin"]))
                nfail += 1
            else:
                # 首尾接焊盘中心 stub
                full = [(pads[cur]["cx"], pads[cur]["cy"], 1)] + path + \
                       [(pads[nk]["cx"], pads[nk]["cy"], path[-1][2])]
                path_to_segments(full, w, net, out_lines, out_vias, placed, clr)
            chain.append(nk)
            cur = nk
            unvisited.remove(nk)
    print("信号网 %d 个, 失败 %d" % (len(nets), nfail))
    stats["nfail"] = nfail
    stats["lines"] = len(out_lines)
    stats["vias"] = len(out_vias)
    return out_lines, out_vias, stats
