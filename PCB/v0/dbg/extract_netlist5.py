# v5: 旋转GND旗标 / 任意方向旗标杆 / 桩长1.5-24 / 旗标零桩排除 / navy refdes / 黑色引脚名(允许体内REF_RE)
# 词色实证: navy=0x000080 refdes, gray=0x999999 DNP, black=0x000000 引脚名/号, blue=0x0000FF 网络标
import re
import json
from collections import defaultdict

import fitz

from extract_netlist3 import (PDF, pdist, seg_pt_dist, DSU, extract_page,
                              find_gnd_flags, REF_RE)

OUT = '/Users/huangyifu/Documents/Projects/BabyLog/PCB/dbg/ref_netlist5.json'
TRUST_RE = re.compile(r'^(USB|FPC|U|J|MIC|SW|BT|ANT)')
NAVY, GRAY, BLACK, BLUE = 0x000080, 0x999999, 0x000000, 0x0000FF


def bbox_seg_dist(wa, wb, a, b):
    pts = [wa, wb, (wb[0], wa[1]), (wa[0], wb[1]),
           ((wa[0] + wb[0]) / 2, wa[1]), ((wa[0] + wb[0]) / 2, wb[1]),
           (wa[0], (wa[1] + wb[1]) / 2), (wb[0], (wa[1] + wb[1]) / 2)]
    return min(seg_pt_dist(p, a, b) for p in pts)


def bbox_rect_dist(wa, wb, r):
    (x0, y0), (x1, y1) = r
    dx = max(x0 - wb[0], 0, wa[0] - x1)
    dy = max(y0 - wb[1], 0, wa[1] - y1)
    return (dx * dx + dy * dy) ** 0.5


def corner_dist(wa, wb, r):
    """词bbox四角到矩形上两角的最近距离 (体refdes tie-break)."""
    (x0, y0), (x1, y1) = r
    ws = [wa, wb, (wb[0], wa[1]), (wa[0], wb[1])]
    return min(min(pdist(p, (x0, y0)) for p in ws),
               min(pdist(p, (x1, y0)) for p in ws))


def word_color_map(page):
    """返回 (text, a, b) -> 颜色int 的查询函数."""
    spans = []
    for blk in page.get_text('dict')['blocks']:
        for ln in blk.get('lines', []):
            for sp in ln['spans']:
                t = sp['text'].strip()
                if not t:
                    continue
                bb = sp['bbox']
                spans.append((t, ((bb[0] + bb[2]) / 2, (bb[1] + bb[3]) / 2),
                              sp['color']))

    def color_of(w, a, b):
        wc = ((a[0] + b[0]) / 2, (a[1] + b[1]) / 2)
        best, bd = None, 3.0
        for t, sc, col in spans:
            if t == w:
                d = pdist(sc, wc)
                if d < bd:
                    best, bd = col, d
        return best
    return color_of


def find_gnd_flags_v(red_lines):
    """旋转90° GND 旗标: 4 根递减竖线, 电气点 = 14.4 竖线中心."""
    bars = []
    for p1, p2 in red_lines:
        if abs(p1[0] - p2[0]) > 0.01:
            continue
        bars.append((p1[0], (p1[1] + p2[1]) / 2, round(pdist(p1, p2), 1)))
    flags = []
    for x, cy, L in bars:
        if abs(L - 14.4) > 0.4:
            continue
        near = [b for b in bars if abs(b[1] - cy) < 1.0 and 0.5 < abs(b[0] - x) < 8.5]
        lens = [b[2] for b in near]
        if any(abs(l - 10.1) < 0.6 for l in lens) and \
           any(abs(l - 5.8) < 0.6 for l in lens) and \
           any(abs(l - 1.4) < 0.5 for l in lens):
            flags.append((round(x, 2), round(cy, 2)))
    return flags


def main():
    doc = fitz.open(PDF)
    all_pins = []
    for pno in range(len(doc)):
        pg = extract_page(doc[pno])
        words, wires = pg['words'], pg['wires']
        junctions, anchors = pg['junctions'], pg['anchors']
        color_of = word_color_map(doc[pno])
        gnd_flags = find_gnd_flags(pg['red_hlines']) + \
            find_gnd_flags_v(pg['red_lines'])
        # 旗标电气点处的零桩 = 幻影, 排除
        zeros = [z for z in pg['red2_zeros']
                 if all(pdist(z, f) > 2.2 for f in gnd_flags)]

        # ---- 旗标 (电源旗标横杠7.2+蓝色文字; GND 旗标4线) ; 桩长 1.5-24 ----
        leads = [(a, b) for a, b in pg['red2_lines'] if 1.5 < pdist(a, b) < 24]
        bars = []
        for p1, p2 in pg['red_hlines']:
            if abs(round(pdist(p1, p2), 1) - 7.2) < 0.2:
                bars.append(((p1[0] + p2[0]) / 2, p1[1]))
        pwr_flags = []
        flag_lead_idx = set()
        flag_stems = []          # (a, b, 电气点) 端点并入 dsu
        for cx, y in bars:
            # 旗标杆链: RED/RED2 线段端点贴杠, 沿链延伸到最远端 = 电气点
            cur = (cx, y)
            used_segs = set()
            attach = None
            for _ in range(4):
                best, bd = None, 1.5
                for i, (a, b) in enumerate(leads):
                    if i in flag_lead_idx or i in used_segs:
                        continue
                    d = min(pdist(a, cur), pdist(b, cur))
                    if d < bd:
                        best, bd = (a, b, i, 'lead'), d
                for a, b in pg['red_lines']:
                    if (a, b) in used_segs:
                        continue
                    d = min(pdist(a, cur), pdist(b, cur))
                    if d < bd:
                        best, bd = (a, b, None, 'red'), d
                if best is None:
                    break
                a, b, i, src = best
                used_segs.add((a, b) if src == 'red' else i)
                cur = b if pdist(a, cur) < pdist(b, cur) else a
                attach = cur
                if i is not None:
                    flag_lead_idx.add(i)
            if attach is None:
                continue
            txt, td = None, 1e9
            for w, wa, wb in words:
                wcx, wcy = (wa[0] + wb[0]) / 2, (wa[1] + wb[1]) / 2
                d = pdist((wcx, wcy), (cx, y))
                if d < td and d < 13 and len(w) > 1 and color_of(w, wa, wb) == BLUE:
                    txt, td = w, d
            if txt:
                pwr_flags.append((txt, attach))
                flag_stems.append(((cx, y), attach))
        # GND 旗标杆 (任意方向): 端点贴旗标点的桩 = 旗标杆, 不算引脚
        for fx, fy in gnd_flags:
            for i, (a, b) in enumerate(leads):
                if i in flag_lead_idx:
                    continue
                if min(pdist(a, (fx, fy)), pdist(b, (fx, fy))) < 1.5:
                    flag_lead_idx.add(i)
                    flag_stems.append(((fx, fy),
                                       a if pdist(b, (fx, fy)) < pdist(a, (fx, fy)) else b))

        dsu = DSU()
        for a, b in wires:
            dsu.add(a)
            dsu.add(b)
            dsu.union(a, b)
        extras = list(junctions) + list(anchors) + list(zeros) + \
            [p for _n, p in pwr_flags] + list(gnd_flags)
        for p in extras:
            dsu.add(p)
        weps = sorted({p for a, b in wires for p in (a, b)})
        for a, b in wires:
            for e in weps:
                if e not in (a, b) and seg_pt_dist(e, a, b) < 0.5:
                    dsu.union(e, a)
        for e in extras:
            for a, b in wires:
                if seg_pt_dist(e, a, b) < 2.0:
                    dsu.union(e, a)
        # 旗标杆两端 + 旗标点并入 (旗标经桩连到导线); GND 旗标的 RED 桩同并 (任意方向)
        for p1, p2 in flag_stems:
            dsu.add(p1)
            dsu.add(p2)
            dsu.union(p1, p2)
        for fx, fy in gnd_flags:
            for a, b in pg['red_lines']:
                if min(pdist(a, (fx, fy)), pdist(b, (fx, fy))) < 1.5:
                    dsu.add(a)
                    dsu.add(b)
                    dsu.union(a, b)
                    dsu.union(a, (fx, fy))

        cluster_pts = list(dsu.p.keys())

        def hit_of(pt, tol=1.2):
            best, bd = None, tol
            for p in cluster_pts:
                d = pdist(pt, p)
                if d < bd:
                    best, bd = p, d
            return best

        # ---- 引脚桩 (旗标杆排除; 3.6 残余短桩必为漏检旗标杆, 丢弃) ----
        pin_leads = []
        n_dropped = 0
        for i, (a, b) in enumerate(leads):
            if i in flag_lead_idx:
                continue
            if pdist(a, b) < 4.5:
                n_dropped += 1
                continue
            ha, hb = hit_of(a), hit_of(b)
            if ha and not hb:
                pin_leads.append((a, b, ha))
            elif hb and not ha:
                pin_leads.append((b, a, hb))
            elif ha and hb:
                dsu.union(ha, hb)
                pin_leads.append((a, b, ha))
            else:
                pin_leads.append((a, b, None))

        ref_words = []
        for w, a, b in words:
            if REF_RE.match(w) and a[1] > 12 and color_of(w, a, b) == NAVY:
                ref_words.append((w, a, b))

        # ---- 体矩形: 词 bbox 距离≤9, tie-break 上角距离 ----
        bodies = []
        for r in pg['rects']:
            (x0, y0), (x1, y1) = r
            if not (4 < x1 - x0 < 400 and 4 < y1 - y0 < 400):
                continue
            cands = []
            for w, wa, wb in ref_words:
                d = bbox_rect_dist(wa, wb, r)
                if d <= 9:
                    cands.append((d, corner_dist(wa, wb, r), w))
            bodies.append((r, min(cands)[2] if cands else None))

        def body_of(inner):
            for (r, ref) in bodies:
                (x0, y0), (x1, y1) = r
                on_v = (abs(inner[0] - x0) < 2.2 or abs(inner[0] - x1) < 2.2) \
                    and y0 - 2.2 <= inner[1] <= y1 + 2.2
                on_h = (abs(inner[1] - y0) < 2.2 or abs(inner[1] - y1) < 2.2) \
                    and x0 - 2.2 <= inner[0] <= x1 + 2.2
                if on_v or on_h:
                    return ref, r
            return None, None

        assigned = []      # dict(page,ref,outer,inner,hit,cands,pin,trusted,body_rect)
        pending = []
        for outer, inner, hit in pin_leads:
            ref, br = body_of(inner)
            if ref:
                assigned.append(dict(ref=ref, outer=outer, inner=inner,
                                     hit=hit, cands=[], pin=None,
                                     trusted=bool(TRUST_RE.match(ref)),
                                     body_rect=br))
            else:
                pending.append((outer, inner, hit))

        for z in zeros:
            zb, bd, zr = None, 20.0, None
            for (r, ref) in bodies:
                if ref is None:
                    continue
                (x0, y0), (x1, y1) = r
                dx = max(x0 - z[0], 0, z[0] - x1)
                dy = max(y0 - z[1], 0, z[1] - y1)
                d = (dx * dx + dy * dy) ** 0.5
                if d < bd:
                    zb, bd, zr = ref, d, r
            if zb:
                assigned.append(dict(ref=zb, outer=z, inner=z, hit=hit_of(z),
                                     cands=[], pin=None,
                                     trusted=bool(TRUST_RE.match(zb)),
                                     body_rect=zr))

        # ---- 无源件共线面对配对 ----
        def stub_span(s):
            a, b = s[0], s[1]
            if abs(a[1] - b[1]) < 0.05:
                return 'h', (min(a[0], b[0]), max(a[0], b[0])), a[1]
            return 'v', (min(a[1], b[1]), max(a[1], b[1])), a[0]

        spans = [stub_span(s[:2]) for s in pending]
        cand_pairs = []
        for i in range(len(pending)):
            for j in range(i + 1, len(pending)):
                ai, si, ci = spans[i]
                aj, sj, cj = spans[j]
                if ai != aj or abs(ci - cj) > 0.6:
                    continue
                (l1, r1), (l2, r2) = si, sj
                gap = l2 - r1 if r1 < l2 else (l1 - r2 if r2 < l1 else None)
                if gap is None or not (1.5 < gap < 26):
                    continue
                if pending[i][2] is not None and pending[i][2] == pending[j][2]:
                    continue
                cand_pairs.append((gap, i, j))
        used, pair_of = set(), {}
        for gap, i, j in sorted(cand_pairs):
            if i in used or j in used:
                continue
            used.update((i, j))
            pair_of[i], pair_of[j] = j, i

        for i in sorted(pair_of):
            if pair_of.get(i) < i:
                continue
            j = pair_of[i]
            outer_i, inner_i, hit_i = pending[i]
            outer_j, inner_j, hit_j = pending[j]
            mid = ((inner_i[0] + inner_j[0]) / 2, (inner_i[1] + inner_j[1]) / 2)
            best, bd = None, 1e9
            for w, wa, wb in ref_words:
                wcx, wcy = (wa[0] + wb[0]) / 2, (wa[1] + wb[1]) / 2
                d = pdist((wcx, wcy), mid)
                if d < bd and d < 42:
                    best, bd = w, d
            for outer, inner, hit in ((outer_i, inner_i, hit_i),
                                      (outer_j, inner_j, hit_j)):
                assigned.append(dict(ref=best, outer=outer, inner=inner,
                                     hit=hit, cands=[], pin=None,
                                     trusted=False, body_rect=None))
        leftovers = [k for k in range(len(pending)) if k not in pair_of]
        lgroups = []
        for k in leftovers:
            outer, inner, hit = pending[k]
            placed = False
            for g in lgroups:
                if any(pdist(inner, q) < 17.0 for q in g['inner']):
                    g['outer'].append(outer)
                    g['inner'].append(inner)
                    g['hits'].append(hit)
                    placed = True
                    break
            if not placed:
                lgroups.append(dict(outer=[outer], inner=[inner], hits=[hit]))
        for g in lgroups:
            cx = sum(p[0] for p in g['inner']) / len(g['inner'])
            cy = sum(p[1] for p in g['inner']) / len(g['inner'])
            best, bd = None, 1e9
            for w, wa, wb in ref_words:
                wcx, wcy = (wa[0] + wb[0]) / 2, (wa[1] + wb[1]) / 2
                d = pdist((wcx, wcy), (cx, cy))
                if d < bd and d < 42:
                    best, bd = w, d
            for outer, inner, hit in zip(g['outer'], g['inner'], g['hits']):
                assigned.append(dict(ref=best, outer=outer, inner=inner,
                                     hit=hit, cands=[], pin=None,
                                     trusted=False, body_rect=None))

        # ---- 引脚号 (黑色数字词, bbox 到桩 ≤7.5, 每器件去重) ----
        digit_words = []
        for w, a, b in words:
            if re.fullmatch(r'[AB]?\d+', w) and len(w) <= 4 and a[1] > 12 \
                    and color_of(w, a, b) == BLACK:
                digit_words.append((w, a, b))

        for rec in assigned:
            if not (rec['ref'] and rec['trusted']):
                continue
            tolm = 14.0 if rec['outer'] == rec['inner'] else 7.5
            cands = []
            for w, wa, wb in digit_words:
                d = bbox_seg_dist(wa, wb, rec['outer'], rec['inner'])
                if d < tolm:
                    cands.append((d, w))
            rec['cands'] = sorted(cands)

        groups = defaultdict(list)
        for idx, rec in enumerate(assigned):
            if rec['ref'] and rec['trusted']:
                groups[rec['ref']].append(idx)
        for ref, idxs in groups.items():
            pool = []
            for idx in idxs:
                for d, w in assigned[idx]['cands']:
                    pool.append((d, w, idx))
            pool.sort()
            got, used_digits = {}, set()
            for d, w, idx in pool:
                if idx in got or w in used_digits:
                    continue
                got[idx] = w
                used_digits.add(w)
            for idx in idxs:
                if idx in got:
                    assigned[idx]['pin'] = got[idx]

        # ---- 非信任器件自动编号 + 二极管极性 ----
        nongroups = defaultdict(list)
        for idx, rec in enumerate(assigned):
            if rec['ref'] and not rec['trusted']:
                nongroups[rec['ref']].append(idx)
        bar_lines = []
        for a, b in pg['red_lines']:
            if abs(pdist(a, b) - 7.2) > 0.3:
                continue
            mid = ((a[0] + b[0]) / 2, (a[1] + b[1]) / 2)
            if any(pdist(mid, (bx, by)) < 3 for bx, by in bars):
                continue
            bar_lines.append(mid)

        for ref, idxs in nongroups.items():
            idxs.sort(key=lambda i: (assigned[i]['inner'][1], assigned[i]['inner'][0]))
            for n, idx in enumerate(idxs, 1):
                assigned[idx]['pin'] = n
            if ref and (ref[0] == 'D' or ref.startswith('LED')):
                if len(idxs) == 2:
                    p_a, p_b = assigned[idxs[0]], assigned[idxs[1]]
                    mid_a = ((p_a['outer'][0] + p_a['inner'][0]) / 2,
                             (p_a['outer'][1] + p_a['inner'][1]) / 2)
                    mid_b = ((p_b['outer'][0] + p_b['inner'][0]) / 2,
                             (p_b['outer'][1] + p_b['inner'][1]) / 2)
                    da = min((pdist(mid_a, q) for q in bar_lines), default=1e9)
                    db = min((pdist(mid_b, q) for q in bar_lines), default=1e9)
                    k_idx = idxs[0] if da <= db else idxs[1]
                    a_idx = idxs[1] if da <= db else idxs[0]
                    assigned[k_idx]['pin'] = 'K'
                    assigned[a_idx]['pin'] = 'A'

        # ---- 网络命名 ----
        names = {}
        for fx, fy in gnd_flags:
            names[dsu.find((fx, fy))] = 'GND'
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
                    best, bd = (w, wa, wb), d
            if best and color_of(*best) == BLUE:
                names[dsu.find(anc)] = best[0]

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

        for rec in assigned:
            net = net_of(rec['hit'])
            if net is None and rec['hit'] is None:
                for xm in pg['xmarks']:
                    if pdist(xm, rec['outer']) < 6:
                        net = 'NC'
                        break
            all_pins.append({
                'page': pno, 'ref': rec['ref'], 'pin': rec['pin'],
                'net': net, 'outer': list(rec['outer']),
                'inner': list(rec['inner'])})
        print(f'p{pno}: GND旗标 {len(gnd_flags)} (旋转 '
              f'{len(find_gnd_flags_v(pg["red_lines"]))}), 电源旗标 {len(pwr_flags)}, '
              f'桩 {len(leads)} (旗标 {len(flag_lead_idx)}, 丢弃短桩 {n_dropped}), '
              f'引脚桩 {len(pin_leads)}, 零桩 {len(zeros)}')

    # ---- 引脚名: 黑色词, 距内端24同行, 或在体矩形内 (允许体内 REF_RE 如 LED1/LED2) ----
    doc2 = fitz.open(PDF)
    pin_names = defaultdict(dict)
    for pno in range(len(doc2)):
        pg = extract_page(doc2[pno])
        words = pg['words']
        color_of = word_color_map(doc2[pno])
        for p in all_pins:
            if p['page'] != pno or p['ref'] is None:
                continue
            if not TRUST_RE.match(p['ref']):
                continue
            ix, iy = p['inner']
            best, bd = None, 1e9
            for w, a, b in words:
                if color_of(w, a, b) != BLACK or len(w) < 2:
                    continue
                if re.fullmatch(r'[AB]?\d+', w):
                    continue
                cx, cy = (a[0] + b[0]) / 2, (a[1] + b[1]) / 2
                d = pdist((cx, cy), (ix, iy))
                if d < bd and d < 24 and abs(cy - iy) < 8:
                    best, bd = w, d
            if best:
                pin_names[p['ref']][str(p['pin'])] = best

    json.dump({'pins': all_pins,
               'pin_names': {k: v for k, v in pin_names.items()}},
              open(OUT, 'w'), ensure_ascii=False, indent=1)

    byref = defaultdict(list)
    for p in all_pins:
        byref[p['ref']].append(p)
    print('引脚桩:', len(all_pins), ' 器件数:', len(byref))
    EXPECT = {'U1': 9, 'U2': 5, 'U3': 21, 'U4': 41, 'U5': 8, 'U6': 9,
              'U7': 8, 'USB1': 20, 'FPC1': 26, 'J1': 4, 'J2': 4, 'J3': 6,
              'MIC1': 4, 'X1': 2, 'L1': 2, 'L2': 2, 'L3': 2, 'FB1': 2,
              'LED1': 2}
    for q in range(1, 10):
        EXPECT['Q%d' % q] = 3
    for d in range(1, 11):
        EXPECT['D%d' % d] = 2
    for s in range(1, 5):
        EXPECT['SW%d' % s] = 2
    for ref in sorted(byref, key=str):
        ps = byref[ref]
        nets = sorted(set(str(p['net']) for p in ps))
        nums = sorted(set(str(p['pin']) for p in ps))
        flag = ''
        if ref in EXPECT and len(ps) != EXPECT[ref]:
            flag = f'  <<期望{EXPECT[ref]}引>>'
        print('%-6s %2d引 pnums=%s nets=%s%s' %
              (ref, len(ps), nums, nets, flag))


if __name__ == '__main__':
    main()
