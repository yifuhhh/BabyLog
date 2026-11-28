#!/usr/bin/env python3
"""从 Circuit.pdf 矢量图形精确提取 ZecTrix_Note4 网表 (v3).

几何约定 (实证):
- GRN (0,0.53,0) 线段 = 导线; 结点处导线被拆分, 端点重合
- 红填充 3.6 圆 = 结点; 灰填充 2.9 圆 = 网络标签锚点(文字在旁)
- GND 旗标: 4 根递减横线 14.4/10.1/5.8/1.4 @2.16 间距(方向任意), 电气点=14.4 线处
- 电源旗标: 文字+横杠(7.2)+竖引脚桩, 桩远端=电气点 (旗标桩不算元件引脚)
- RED2 (0.53,0,0) 短线 = 引脚桩, 外端=电气连接点; 零长度 RED2 = 点桩(FPC 机械脚)
- RED (0.63,0,0) 矩形 = 符号体; refdes 可在体内或正上方
- 引脚号: 桩线段 7.5pt 内的 [AB]?d+ 文本 (零长度桩 14pt)
- 黑色交叉线 = NC 标记
"""
import json
import re
from collections import defaultdict

try:
    import pymupdf as fitz
except ImportError:
    import fitz

PDF = '/Users/huangyifu/Documents/Projects/BabyLog/BOM/Circuit.pdf'
OUT = '/Users/huangyifu/Documents/Projects/BabyLog/PCB/dbg/ref_netlist.json'
REF_RE = re.compile(r'^(USB|FPC|FB|LED|MIC|SW|U|R|C|L|D|Q|J|X|ANT|BT)(\d+)$')


def pdist(a, b):
    return ((a[0] - b[0]) ** 2 + (a[1] - b[1]) ** 2) ** 0.5


def seg_pt_dist(p, a, b):
    vx, vy = b[0] - a[0], b[1] - a[1]
    L2 = vx * vx + vy * vy
    if L2 < 1e-9:
        return pdist(p, a)
    t = max(0.0, min(1.0, ((p[0] - a[0]) * vx + (p[1] - a[1]) * vy) / L2))
    return pdist(p, (a[0] + t * vx, a[1] + t * vy))


class DSU:
    def __init__(self):
        self.p = {}

    def find(self, x):
        r = x
        while self.p.get(r, r) != r:
            r = self.p[r]
        while self.p.get(x, x) != x:
            self.p[x], x = r, self.p[x]
        return r

    def union(self, a, b):
        ra, rb = self.find(a), self.find(b)
        if ra != rb:
            self.p[ra] = rb

    def add(self, p):
        self.p.setdefault(p, p)


def is_green(c):
    return c is not None and c[0] < 0.1 and c[1] > 0.4 and c[2] < 0.1


def is_red2(c):
    return c is not None and abs(c[0] - 0.53) < 0.02 and c[1] < 0.05 and c[2] < 0.05


def is_red(c):
    return c is not None and abs(c[0] - 0.63) < 0.02 and c[1] < 0.05 and c[2] < 0.05


def is_black(c):
    return c is not None and c[0] < 0.1 and c[1] < 0.1 and c[2] < 0.1


def extract_page(page):
    words = [(w[4], (w[0], w[1]), (w[2], w[3])) for w in page.get_text('words')]
    wires, red_hlines, red_lines = [], [], []
    red2_lines, red2_zeros = [], []
    junctions, anchors, rects = [], [], []
    xmarks = []
    for d in page.get_drawings():
        if d.get('fill') is not None:
            r = d['rect']
            w, h = round(r.width, 1), round(r.height, 1)
            f = d['fill']
            if w == 3.6 and h == 3.6 and abs(f[0] - 0.8) < 0.1 and f[1] < 0.1:
                junctions.append((round((r.x0 + r.x1) / 2, 2),
                                  round((r.y0 + r.y1) / 2, 2)))
                continue
            if w == 2.9 and h == 2.9 and abs(f[0] - 0.6) < 0.1:
                anchors.append((round((r.x0 + r.x1) / 2, 2),
                                round((r.y0 + r.y1) / 2, 2)))
                continue
        for it in d['items']:
            if it[0] == 'l':
                p1, p2 = (round(it[1].x, 2), round(it[1].y, 2)), \
                         (round(it[2].x, 2), round(it[2].y, 2))
                L = pdist(p1, p2)
                if is_green(d['color']):
                    wires.append((p1, p2))
                elif is_red2(d['color']):
                    if L < 0.5:
                        red2_zeros.append(p1)
                    else:
                        red2_lines.append((p1, p2))
                elif is_red(d['color']):
                    if abs(p1[1] - p2[1]) < 0.01:
                        red_hlines.append((p1, p2))
                    red_lines.append((p1, p2))
                elif is_black(d['color']) and 4.0 < L < 12.0 and \
                        abs(abs(p1[0] - p2[0]) - abs(p1[1] - p2[1])) < 1.5:
                    xmarks.append(((p1[0] + p2[0]) / 2, (p1[1] + p2[1]) / 2))
            elif it[0] == 're':
                if is_red(d['color']):
                    rects.append(((round(it[1].x0, 2), round(it[1].y0, 2)),
                                  (round(it[1].x1, 2), round(it[1].y1, 2))))
    return dict(words=words, wires=wires, red_hlines=red_hlines,
                red2_lines=red2_lines, red2_zeros=red2_zeros,
                red_lines=red_lines, junctions=junctions, anchors=anchors,
                rects=rects, xmarks=xmarks)


def find_gnd_flags(red_hlines):
    """4 根递减横线 14.4/10.1/5.8/1.4, 电气点 = 14.4 线处 (方向任意)."""
    bars = []
    for p1, p2 in red_hlines:
        bars.append(((p1[0] + p2[0]) / 2, p1[1], round(pdist(p1, p2), 1)))
    flags = []
    for cx, y, L in bars:
        if abs(L - 14.4) > 0.4:
            continue
        near = [b for b in bars if abs(b[0] - cx) < 1.0 and 0.5 < abs(b[1] - y) < 8.5]
        lens = [b[2] for b in near]
        if any(abs(l - 10.1) < 0.6 for l in lens) and \
           any(abs(l - 5.8) < 0.6 for l in lens) and \
           any(abs(l - 1.4) < 0.5 for l in lens):
            flags.append((round(cx, 2), round(y, 2)))
    return flags


def main():
    doc = fitz.open(PDF)
    all_pins = []
    for pno in range(len(doc)):
        pg = extract_page(doc[pno])
        words, wires = pg['words'], pg['wires']
        junctions, anchors = pg['junctions'], pg['anchors']
        leads = list(pg['red2_lines'])
        zeros = list(pg['red2_zeros'])
        gnd_flags = find_gnd_flags(pg['red_hlines'])

        # 电源旗标: 横杠 7.2 + 竖直 RED2 桩 (x 贴杠中心)
        bars = []
        for p1, p2 in pg['red_hlines']:
            if abs(round(pdist(p1, p2), 1) - 7.2) < 0.2:
                bars.append(((p1[0] + p2[0]) / 2, p1[1]))
        pwr_flags = []
        flag_lead_idx = set()
        for cx, y in bars:
            best, bd = None, 1e9
            for i, (a, b) in enumerate(leads):
                if abs(a[0] - b[0]) > 0.05:      # 竖直
                    continue
                if abs(a[0] - cx) > 1.0:
                    continue
                d = min(pdist(a, (cx, y)), pdist(b, (cx, y)))
                if d < bd:
                    best, bd = (a, b, i), d
            if best is None or bd > 6:
                continue
            a, b, i = best
            attach = a if a[1] > b[1] else b      # 远离杠的端点
            txt, td = None, 1e9
            for w, wa, wb in words:
                wcx = (wa[0] + wb[0]) / 2
                d = pdist((wcx, (wa[1] + wb[1]) / 2), (cx, y))
                if d < td and d < 13 and not REF_RE.match(w) and len(w) > 1 \
                        and not re.fullmatch(r'[AB]?\d+', w):
                    txt, td = w, d
            if txt:
                pwr_flags.append((txt, attach))
                flag_lead_idx.add(i)

        # GND 旗标的 RED/RED2 竖桩也不算元件引脚
        for cx, y in gnd_flags:
            for i, (a, b) in enumerate(leads):
                if abs(a[0] - b[0]) < 0.05 and abs(a[0] - cx) < 1.2 and \
                        min(pdist(a, (cx, y)), pdist(b, (cx, y))) < 1.5:
                    flag_lead_idx.add(i)

        dsu = DSU()
        for a, b in wires:
            dsu.add(a)
            dsu.add(b)
            dsu.union(a, b)
        extras = list(junctions) + list(anchors) + list(zeros) + \
            [p for _n, p in pwr_flags] + [(cx, y) for cx, y in gnd_flags]
        for p in extras:
            dsu.add(p)
        # 导线端点粘到别的导线段中点 (<0.5, 防未拆分 T 接)
        weps = sorted({p for a, b in wires for p in (a, b)})
        for a, b in wires:
            for e in weps:
                if e == a or e == b:
                    continue
                if seg_pt_dist(e, a, b) < 0.5:
                    dsu.union(e, a)
        # 旗标点/结点/锚点 粘到导线
        for e in extras:
            for a, b in wires:
                if seg_pt_dist(e, a, b) < 2.0:
                    dsu.union(e, a)
        # GND 旗标: RED 竖桩的另一端也并入 (旗标经 RED 桩连到引脚)
        for cx, y in gnd_flags:
            for a, b in pg['red_lines']:
                if abs(a[0] - b[0]) < 0.05 and abs(a[0] - cx) < 1.2:
                    if pdist(a, (cx, y)) < 1.5 or pdist(b, (cx, y)) < 1.5:
                        dsu.add(a)
                        dsu.add(b)
                        dsu.union(a, b)
                        dsu.union(a, (cx, y))

        cluster_pts = list(dsu.p.keys())

        def hit_of(pt, tol=1.2):
            best, bd = None, tol
            for p in cluster_pts:
                d = pdist(pt, p)
                if d < bd:
                    best, bd = p, d
            return best

        # 引脚桩 (排除旗标桩)
        pin_leads = []
        for i, (a, b) in enumerate(leads):
            if i in flag_lead_idx:
                continue
            ha, hb = hit_of(a), hit_of(b)
            if ha and not hb:
                pin_leads.append((a, b, ha))
            elif hb and not ha:
                pin_leads.append((b, a, hb))
            elif ha and hb:
                dsu.union(ha, hb)      # 双端都命中: 是连接, 计 1 引脚
                pin_leads.append((a, b, ha))

        # refdes 候选
        ref_words = []
        for w, a, b in words:
            if REF_RE.match(w) and a[1] > 12 and not (a[0] > 850 and a[1] > 770):
                ref_words.append((w, (a[0] + b[0]) / 2, (a[1] + b[1]) / 2))

        # 体矩形: refdes 在扩展矩形内 (允许体正上方 14pt), 最近矩形中心者胜
        bodies = []
        for r in pg['rects']:
            (x0, y0), (x1, y1) = r
            if not (4 < x1 - x0 < 400 and 4 < y1 - y0 < 400):
                continue
            cands = [(w, cx, cy) for w, cx, cy in ref_words
                     if x0 - 4 <= cx <= x1 + 4 and y0 - 14 <= cy <= y1 + 6]
            if cands:
                rcx, rcy = (x0 + x1) / 2, (y0 + y1) / 2
                w, cx, cy = min(cands, key=lambda c: pdist((c[1], c[2]), (rcx, rcy)))
                bodies.append((r, w))
            else:
                bodies.append((r, None))

        def body_of(inner):
            for (r, ref) in bodies:
                (x0, y0), (x1, y1) = r
                on_v = (abs(inner[0] - x0) < 2.2 or abs(inner[0] - x1) < 2.2) \
                    and y0 - 2.2 <= inner[1] <= y1 + 2.2
                on_h = (abs(inner[1] - y0) < 2.2 or abs(inner[1] - y1) < 2.2) \
                    and x0 - 2.2 <= inner[0] <= x1 + 2.2
                if on_v or on_h:
                    return ref
            return None

        # 引脚号候选文本
        digit_words = []
        for w, a, b in words:
            if re.fullmatch(r'[AB]?\d+', w) and len(w) <= 4 and a[1] > 12:
                digit_words.append((w, (a[0] + b[0]) / 2, (a[1] + b[1]) / 2))

        def pin_number(outer, inner, tolm=7.5):
            best, bd = None, 1e9
            for w, cx, cy in digit_words:
                d = seg_pt_dist((cx, cy), outer, inner)
                if d < tolm and d < bd:
                    best, bd = w, d
            return best

        # 体归属 + 引脚号 + 引脚名
        assigned = []      # (ref, outer, inner, hit, pnum)
        pending = []
        for outer, inner, hit in pin_leads:
            ref = body_of(inner)
            if ref:
                pn = pin_number(outer, inner)
                assigned.append((ref, outer, inner, hit, pn))
            else:
                pending.append((outer, inner, hit))

        # 零长度点桩: 20pt 内有体 -> 该体引脚; 否则仅作簇点
        for z in zeros:
            zb = None
            bd = 20.0
            for (r, ref) in bodies:
                if ref is None:
                    continue
                (x0, y0), (x1, y1) = r
                dx = max(x0 - z[0], 0, z[0] - x1)
                dy = max(y0 - z[1], 0, z[1] - y1)
                d = (dx * dx + dy * dy) ** 0.5
                if d < bd:
                    zb, bd = ref, d
            if zb:
                hit = hit_of(z)
                pn = pin_number(z, z, tolm=14.0)
                assigned.append((zb, z, z, hit, pn))

        # 分立件: 内端 17pt 聚簇 -> 簇心配最近 refdes
        groups = []
        for outer, inner, hit in pending:
            placed = False
            for g in groups:
                if any(pdist(inner, q) < 17.0 for q in g['inner']):
                    g['outer'].append(outer)
                    g['inner'].append(inner)
                    g['hits'].append(hit)
                    placed = True
                    break
            if not placed:
                groups.append(dict(outer=[outer], inner=[inner], hits=[hit]))
        for g in groups:
            cx = sum(p[0] for p in g['inner']) / len(g['inner'])
            cy = sum(p[1] for p in g['inner']) / len(g['inner'])
            best, bd = None, 1e9
            for w, wx, wy in ref_words:
                d = pdist((cx, cy), (wx, wy))
                if d < bd and d < 42:
                    best, bd = w, d
            for outer, inner, hit in zip(g['outer'], g['inner'], g['hits']):
                pn = pin_number(outer, inner)
                assigned.append((best, outer, inner, hit, pn))

        # 网络命名: 标签锚点文字
        names = {}
        for cx, y in gnd_flags:
            names[dsu.find((cx, y))] = 'GND'
        for n, p in pwr_flags:
            names[dsu.find(p)] = n
        for anc in anchors:
            best, bd = None, 1e9
            for w, wa, wb in words:
                dx = 0 if wa[0] - 1.5 <= anc[0] <= wb[0] + 1.5 else \
                    min(abs(anc[0] - wa[0]), abs(anc[0] - wb[0]))
                dy = 0 if wa[1] - 1.5 <= anc[1] <= wb[1] + 1.5 else \
                    min(abs(anc[1] - wa[1]), abs(anc[1] - wb[1]))
                d = (dx * dx + dy * dy) ** 0.5
                if d < bd and d < 6:
                    best, bd = w, d
            if best and not REF_RE.match(best) and not re.fullmatch(r'[AB]?\d+', best):
                names[dsu.find(anc)] = best

        # NC 标记
        nc_centers = []
        for xm in pg['xmarks']:
            nc_centers.append(xm)

        # 无名网络自动命名
        auto_idx = [0]

        def net_of(hit):
            if hit is None:
                return None
            r = dsu.find(hit)
            if r in names:
                return names[r]
            auto_idx[0] += 1
            names[r] = 'N$%d' % auto_idx[0]
            return names[r]

        for ref, outer, inner, hit, pn in assigned:
            net = net_of(hit)
            if net is None or (net.startswith('N$') and hit is not None):
                # 检查是否 NC: 外端无导线簇, 且附近有 X 标记
                if hit is None or pdist(hit, outer) > 1.21 and not hit_of(outer, 1.2):
                    for xm in nc_centers:
                        if pdist(xm, outer) < 6:
                            net = 'NC'
                            break
            all_pins.append({
                'page': pno, 'ref': ref, 'pin': pn, 'net': net,
                'outer': list(outer), 'inner': list(inner)})

    # 引脚名 (体内文本, 距内端 22pt 内非数字非 refdes) — 单独补查
    doc2 = fitz.open(PDF)
    pin_names = defaultdict(dict)
    for pno in range(len(doc2)):
        pg = extract_page(doc2[pno])
        words = pg['words']
        for p in all_pins:
            if p['page'] != pno or p['ref'] is None:
                continue
            ix, iy = p['inner']
            best, bd = None, 24.0
            for w, a, b in words:
                if REF_RE.match(w) or re.fullmatch(r'[AB]?\d+', w) or len(w) < 2:
                    continue
                cx, cy = (a[0] + b[0]) / 2, (a[1] + b[1]) / 2
                d = pdist((cx, cy), (ix, iy))
                if d < bd and abs(cy - iy) < 8:
                    best, bd = w, d
            if best:
                pin_names[p['ref']][p['pin']] = best

    json.dump({'pins': all_pins, 'pin_names': {k: v for k, v in pin_names.items()}},
              open(OUT, 'w'), ensure_ascii=False, indent=1)

    # 报告
    byref = defaultdict(list)
    for p in all_pins:
        byref[p['ref']].append(p)
    print('引脚桩:', len(all_pins), ' 器件数:', len(byref))
    EXPECT = {'U1': 9, 'U2': 5, 'U3': 20, 'U4': 48, 'U5': 8, 'U6': 9, 'U7': 8,
              'USB1': 16, 'FPC1': 26, 'J1': 4, 'J2': 4, 'J3': 6, 'X1': 2,
              'MIC1': 2}
    for ref in sorted(byref, key=str):
        ps = byref[ref]
        nets = [p['net'] for p in ps]
        nums = [p['pin'] for p in ps]
        flag = ''
        if ref in EXPECT and len(ps) != EXPECT[ref]:
            flag = f'  <<期望{EXPECT[ref]}引>>'
        print('%-6s %2d引 pnums=%s nets=%s%s' %
              (ref, len(ps), nums, sorted(set(str(n) for n in nets)), flag))


if __name__ == '__main__':
    main()
