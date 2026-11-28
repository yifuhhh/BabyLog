#!/usr/bin/env python3
"""从 Circuit.pdf 矢量图形精确提取 ZecTrix_Note4 网表 (v2).

几何约定 (实证):
- GRN (0,0.53,0) 线段 = 导线; 结点处导线被拆分, 端点重合
- 红填充 3.6 圆 = 结点; 灰填充 2.9 圆 = 网络标签锚点(文字在旁)
- GND 旗标: 3 根递减横线 (14.4@y / 5.76@y+4.32 / 1.44@y+6.48), 顶线中心=电气点
- 电源旗标: 文字+横杠(7.2)+竖引脚桩, 桩远端=电气点 (旗标桩不算元件引脚)
- RED2 (0.53,0,0) 短线 = 引脚桩, 外端=电气连接点
- RED (0.63,0,0) 矩形 = IC/连接器/电阻/电容符号体
- 引脚桩内端落在体边 -> 属于该体; 分立件按内端 17pt 聚簇再配 refdes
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


def extract_page(page):
    words = [(w[4], (w[0], w[1]), (w[2], w[3])) for w in page.get_text('words')]
    wires, red_hlines, red2_lines, red_lines = [], [], [], []
    junctions, anchors, rects = [], [], []
    for d in page.get_drawings():
        if d['type'] == 'f' and d['fill'] is not None:
            r = d['rect']
            w, h = round(r.width, 1), round(r.height, 1)
            if w == 3.6 and h == 3.6:
                junctions.append((round((r.x0 + r.x1) / 2, 2),
                                  round((r.y0 + r.y1) / 2, 2)))
            elif w == 2.9 and h == 2.9:
                anchors.append((round((r.x0 + r.x1) / 2, 2),
                                round((r.y0 + r.y1) / 2, 2)))
            continue
        for it in d['items']:
            if it[0] == 'l':
                p1, p2 = (round(it[1].x, 2), round(it[1].y, 2)), \
                         (round(it[2].x, 2), round(it[2].y, 2))
                if is_green(d['color']):
                    wires.append((p1, p2))
                elif is_red2(d['color']):
                    red2_lines.append((p1, p2))
                elif is_red(d['color']):
                    if abs(p1[1] - p2[1]) < 0.01:
                        red_hlines.append((p1, p2))
                    red_lines.append((p1, p2))
            elif it[0] == 're':
                rects.append(((round(it[1].x0, 2), round(it[1].y0, 2)),
                              (round(it[1].x1, 2), round(it[1].y1, 2))))
    return dict(words=words, wires=wires, red_hlines=red_hlines,
                red2_lines=red2_lines, red_lines=red_lines,
                junctions=junctions, anchors=anchors, rects=rects)


def find_gnd_flags(red_hlines):
    by_yx = defaultdict(list)
    for p1, p2 in red_hlines:
        L = round(pdist(p1, p2), 1)
        by_yx[(round(p1[1], 1), L)].append((p1[0] + p2[0]) / 2)
    flags = []
    for (y, L), cxs in by_yx.items():
        if L != 14.4:
            continue
        for cx in cxs:
            ok5 = ok1 = False
            for (y2, L2), cxs2 in by_yx.items():
                if L2 == 5.76 and abs(y2 - (y + 4.32)) < 0.5:
                    ok5 = any(abs(c - cx) < 1.0 for c in cxs2) or ok5
                if L2 == 1.44 and abs(y2 - (y + 6.48)) < 0.5:
                    ok1 = any(abs(c - cx) < 1.0 for c in cxs2) or ok1
            if ok5 and ok1:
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
            flag_lead_idx.add(i)
            # 旗标名: 杠附近 13pt 内的非 refdes 文本
            txt, td = None, 1e9
            for w, wa, wb in words:
                wcx = (wa[0] + wb[0]) / 2
                d = pdist((wcx, (wa[1] + wb[1]) / 2), (cx, y))
                if d < td and d < 13 and not REF_RE.match(w) and len(w) > 1:
                    txt, td = w, d
            if txt:
                pwr_flags.append((txt, attach))

        dsu = DSU()
        for a, b in wires:
            dsu.add(a)
            dsu.add(b)
        for p in junctions + anchors:
            dsu.add(p)
        for _n, p in pwr_flags:
            dsu.add(p)
        for cx, y in gnd_flags:
            dsu.add((cx, y))
        # 导线端点互粘 (<0.6) + 端点粘到导线段中点 (<0.5, 防未拆分 T 接)
        for a, b in wires:
            dsu.union(a, b)
        weps = sorted({p for a, b in wires for p in (a, b)})
        for a, b in wires:
            for e in weps:
                if e == a or e == b:
                    continue
                if seg_pt_dist(e, a, b) < 0.5:
                    dsu.union(e, a)
        extras = list(junctions) + list(anchors) + \
            [p for _n, p in pwr_flags] + [(cx, y) for cx, y in gnd_flags]
        for e in extras:
            for a, b in wires:
                if seg_pt_dist(e, a, b) < 2.0:
                    dsu.union(e, a)
        # 旗标点也互粘 (旗标桩端可能正对另一簇点)
        for e in extras:
            for e2 in extras:
                if e is not e2 and pdist(e, e2) < 1.0:
                    dsu.union(e, e2)

        cluster_pts = list(dsu.p.keys())

        def hit_of(pt, tol=1.2):
            for p in cluster_pts:
                if pdist(pt, p) < tol:
                    return p
            return None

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
                pin_leads.append((a, b, ha))
                if ha != hb:
                    pin_leads.append((b, a, hb))

        # 网络命名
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
            if best and not REF_RE.match(best):
                names[dsu.find(anc)] = best

        # refdes 候选
        ref_words = []
        for w, a, b in words:
            if REF_RE.match(w) and a[1] > 12 and not (a[0] > 850 and a[1] > 770):
                ref_words.append((w, (a[0] + b[0]) / 2, (a[1] + b[1]) / 2))

        # 体矩形: 引脚桩内端贴体边 -> 属于该体; 体名 = 体内唯一 refdes
        bodies = []
        for r in pg['rects']:
            (x0, y0), (x1, y1) = r
            if not (4 < x1 - x0 < 400 and 4 < y1 - y0 < 400):
                continue
            inside = [w for w, cx, cy in ref_words
                      if x0 - 2 <= cx <= x1 + 2 and y0 - 2 <= cy <= y1 + 2]
            if len(set(inside)) == 1:
                bodies.append((r, inside[0]))

        assigned = []      # (ref, outer, inner, hit)
        pending = []
        for outer, inner, hit in pin_leads:
            found = None
            for (r, ref) in bodies:
                (x0, y0), (x1, y1) = r
                on_v = (abs(inner[0] - x0) < 2.0 or abs(inner[0] - x1) < 2.0) \
                    and y0 - 2.0 <= inner[1] <= y1 + 2.0
                on_h = (abs(inner[1] - y0) < 2.0 or abs(inner[1] - y1) < 2.0) \
                    and x0 - 2.0 <= inner[0] <= x1 + 2.0
                if on_v or on_h:
                    found = ref
                    break
            if found:
                assigned.append((found, outer, inner, hit))
            else:
                pending.append((outer, inner, hit))

        # 分立件: 内端 17pt 聚簇 -> 簇心配最近 refdes
        groups = []
        for outer, inner, hit in pending:
            placed = False
            for g in groups:
                if any(pdist(inner, g['inner'][j]) < 17.0
                       for j in range(len(g['inner']))):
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
            for outer, hit in zip(g['outer'], g['hits']):
                assigned.append((best, outer, g['inner'][0], hit))

        for ref, outer, inner, hit in assigned:
            all_pins.append({
                'page': pno, 'ref': ref,
                'net': names.get(dsu.find(hit)),
                'outer': list(outer), 'inner': list(inner)})

    json.dump({'pins': all_pins}, open(OUT, 'w'), ensure_ascii=False, indent=1)
    print('引脚桩:', len(all_pins))
    byref = defaultdict(list)
    for p in all_pins:
        byref[p['ref']].append(p['net'])
    bad = {r: v for r, v in byref.items()
           if r is None or v.count(None) > 0 or len(v) not in (2, 3, 4)}
    print('器件数:', len(byref))
    print('可疑器件(引脚数异常/缺网络):')
    for r in sorted(bad, key=str):
        print('  %-6s %d引 nets=%s' % (r, len(byref[r]), byref[r]))
    ok = {r: v for r, v in byref.items() if r not in bad}
    print('正常器件:', len(ok))


if __name__ == '__main__':
    main()
