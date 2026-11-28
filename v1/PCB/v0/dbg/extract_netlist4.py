# v4: 修 pin_leads 丢桩 / 桩长过滤 / 体refdes bbox距离 / 无源件共线配对 / 引脚号 bbox 匹配+去重
import re
import json
from collections import defaultdict

import fitz

from extract_netlist3 import (PDF, pdist, seg_pt_dist, DSU, extract_page,
                              find_gnd_flags, REF_RE)

OUT = '/Users/huangyifu/Documents/Projects/BabyLog/PCB/dbg/ref_netlist4.json'
TRUST_RE = re.compile(r'^(USB|FPC|U|J|MIC|SW|BT|ANT)')


def bbox_seg_dist(wa, wb, a, b):
    """词 bbox 到线段 a-b 的近似距离."""
    pts = [wa, wb, (wb[0], wa[1]), (wa[0], wb[1]),
           ((wa[0] + wb[0]) / 2, wa[1]), ((wa[0] + wb[0]) / 2, wb[1]),
           (wa[0], (wa[1] + wb[1]) / 2), (wb[0], (wa[1] + wb[1]) / 2)]
    return min(seg_pt_dist(p, a, b) for p in pts)


def bbox_rect_dist(wa, wb, r):
    (x0, y0), (x1, y1) = r
    dx = max(x0 - wb[0], 0, wa[0] - x1)
    dy = max(y0 - wb[1], 0, wa[1] - y1)
    return (dx * dx + dy * dy) ** 0.5


def main():
    doc = fitz.open(PDF)
    all_pins = []
    for pno in range(len(doc)):
        pg = extract_page(doc[pno])
        words, wires = pg['words'], pg['wires']
        junctions, anchors = pg['junctions'], pg['anchors']
        zeros = list(pg['red2_zeros'])
        gnd_flags = find_gnd_flags(pg['red_hlines'])

        # ---- 电源旗标 (7.2 横杠 + 竖桩 + 文字) ----
        bars = []
        for p1, p2 in pg['red_hlines']:
            if abs(round(pdist(p1, p2), 1) - 7.2) < 0.2:
                bars.append(((p1[0] + p2[0]) / 2, p1[1]))
        pwr_flags = []
        flag_lead_idx = set()
        leads = [(a, b) for a, b in pg['red2_lines'] if 5 < pdist(a, b) < 24]
        for cx, y in bars:
            best, bd = None, 1e9
            for i, (a, b) in enumerate(leads):
                if abs(a[0] - b[0]) > 0.05:      # 竖直桩
                    continue
                if abs(a[0] - cx) > 1.0:
                    continue
                d = min(pdist(a, (cx, y)), pdist(b, (cx, y)))
                if d < bd:
                    best, bd = (a, b, i), d
            if best is None or bd > 6:
                continue
            a, b, i = best
            attach = a if a[1] > b[1] else b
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

        # GND 旗标的竖桩也不算引脚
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
        weps = sorted({p for a, b in wires for p in (a, b)})
        for a, b in wires:
            for e in weps:
                if e == a or e == b:
                    continue
                if seg_pt_dist(e, a, b) < 0.5:
                    dsu.union(e, a)
        for e in extras:
            for a, b in wires:
                if seg_pt_dist(e, a, b) < 2.0:
                    dsu.union(e, a)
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

        # ---- 引脚桩: 保留无导线命中的桩 ----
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
                dsu.union(ha, hb)
                pin_leads.append((a, b, ha))
            else:
                pin_leads.append((a, b, None))

        ref_words = []
        for w, a, b in words:
            if REF_RE.match(w) and a[1] > 12 and not (a[0] > 850 and a[1] > 770):
                ref_words.append((w, a, b))

        # ---- 体矩形: 词 bbox 到矩形距离最小者 (≤9) ----
        bodies = []
        for r in pg['rects']:
            (x0, y0), (x1, y1) = r
            if not (4 < x1 - x0 < 400 and 4 < y1 - y0 < 400):
                continue
            cands = []
            for w, wa, wb in ref_words:
                d = bbox_rect_dist(wa, wb, r)
                if d <= 9:
                    cands.append((d, w))
            bodies.append((r, min(cands)[1] if cands else None))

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

        assigned = []      # (ref, outer, inner, hit, pnum, trusted)
        pending = []
        for outer, inner, hit in pin_leads:
            ref = body_of(inner)
            if ref:
                assigned.append((ref, outer, inner, hit, None,
                                 bool(TRUST_RE.match(ref))))
            else:
                pending.append((outer, inner, hit))

        # 零长度点桩 -> 20pt 内最近带名体
        for z in zeros:
            zb, bd = None, 20.0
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
                assigned.append((zb, z, z, hit_of(z), None,
                                 bool(TRUST_RE.match(zb))))

        # ---- 无源件共线面对配对 ----
        def stub_span(s):
            a, b = s[0], s[1]
            if abs(a[1] - b[1]) < 0.05:      # 水平
                return 'h', (min(a[0], b[0]), max(a[0], b[0])), a[1]
            return 'v', (min(a[1], b[1]), max(a[1], b[1])), a[0]

        spans = [stub_span(s) for s in pending]
        cand_pairs = []
        for i in range(len(pending)):
            for j in range(i + 1, len(pending)):
                ai, si, ci = spans[i]
                aj, sj, cj = spans[j]
                if ai != aj:
                    continue
                if ai == 'h':
                    if abs(ci - cj) > 0.6:
                        continue
                    (l1, r1), (l2, r2) = si, sj
                else:
                    if abs(ci - cj) > 0.6:
                        continue
                    (l1, r1), (l2, r2) = si, sj
                if r1 < l2:
                    gap = l2 - r1
                elif r2 < l1:
                    gap = l1 - r2
                else:
                    continue
                if not (1.5 < gap < 26):
                    continue
                # 面对端若都命中同一簇 → 之间有导线, 不是同一符号
                hiti, hitj = pending[i][2], pending[j][2]
                if hiti is not None and hiti == hitj:
                    continue
                cand_pairs.append((gap, i, j))
        used = set()
        pair_of = {}
        for gap, i, j in sorted(cand_pairs):
            if i in used or j in used:
                continue
            used.add(i)
            used.add(j)
            pair_of[i] = j
            pair_of[j] = i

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
                assigned.append((best, outer, inner, hit, None, False))
        # 未配对桩回退: 17pt 聚簇, 簇心配最近 refdes (Q 栅极等)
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
                assigned.append((best, outer, inner, hit, None, False))

        # ---- 引脚号 (仅信任印字的部分): 词 bbox 到桩线段, 每器件去重 ----
        digit_words = []
        for w, a, b in words:
            if re.fullmatch(r'[AB]?\d+', w) and len(w) <= 4 and a[1] > 12:
                digit_words.append((w, a, b))

        # 每桩收集候选号 (按 bbox 距离排序)
        for idx, (ref, outer, inner, hit, pn, trusted) in enumerate(assigned):
            if not (ref and trusted):
                continue
            cands = []
            for w, wa, wb in digit_words:
                d = bbox_seg_dist(wa, wb, outer, inner)
                if d < 7.5:
                    cands.append((d, w))
            cands.sort()
            assigned[idx] = (ref, outer, inner, hit, cands, trusted)

        # 去重: 同号两桩认领 -> 距离近者胜
        groups = defaultdict(list)
        for idx, rec in enumerate(assigned):
            if rec[0] and rec[5]:
                groups[rec[0]].append(idx)
        for ref, idxs in groups.items():
            # 收集全部 (dist, digit, idx)
            pool = []
            for idx in idxs:
                for d, w in assigned[idx][4]:
                    pool.append((d, w, idx))
            pool.sort()
            got = {}
            used_digits = set()
            for d, w, idx in pool:
                if idx in got or w in used_digits:
                    continue
                got[idx] = w
                used_digits.add(w)
            for idx in idxs:
                cands = assigned[idx][4]
                assigned[idx] = (assigned[idx][0], assigned[idx][1],
                                  assigned[idx][2], assigned[idx][3],
                                  got.get(idx), assigned[idx][5])

        # ---- 非信任器件自动编号 + 二极管极性 ----
        nongroups = defaultdict(list)
        for idx, (ref, outer, inner, hit, pn, trusted) in enumerate(assigned):
            if ref and not trusted:
                nongroups[ref].append(idx)
        bar_lines = []      # 二极管 bar: RED 线段长 7.2 (任意方向)
        for a, b in pg['red_lines']:
            if abs(pdist(a, b) - 7.2) > 0.3:
                continue
            mid = ((a[0] + b[0]) / 2, (a[1] + b[1]) / 2)
            if any(pdist(mid, (bx, by)) < 3 for bx, by in bars):
                continue        # 电源旗标的横杠
            bar_lines.append(mid)

        for ref, idxs in nongroups.items():
            idxs.sort(key=lambda i: (assigned[i][2][1], assigned[i][2][0]))
            for n, idx in enumerate(idxs, 1):
                rec = assigned[idx]
                assigned[idx] = (rec[0], rec[1], rec[2], rec[3], n, rec[5])
            if ref and (ref[0] == 'D' or ref.startswith('LED')):
                # 阴极 = 距 bar 最近的引脚
                if len(idxs) == 2:
                    p_a, p_b = assigned[idxs[0]], assigned[idxs[1]]
                    mid_a = ((p_a[1][0] + p_a[2][0]) / 2,
                             (p_a[1][1] + p_a[2][1]) / 2)
                    mid_b = ((p_b[1][0] + p_b[2][0]) / 2,
                             (p_b[1][1] + p_b[2][1]) / 2)
                    da = min((pdist(mid_a, q) for q in bar_lines), default=1e9)
                    db = min((pdist(mid_b, q) for q in bar_lines), default=1e9)
                    k_idx = idxs[0] if da <= db else idxs[1]
                    a_idx = idxs[1] if da <= db else idxs[0]
                    for t, ix in ((2, k_idx), (1, a_idx)):
                        rec = assigned[ix]
                        assigned[ix] = (rec[0], rec[1], rec[2], rec[3],
                                        'K' if t == 2 else 'A', rec[5])

        # ---- 网络命名 ----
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

        for idx, (ref, outer, inner, hit, pn, trusted) in enumerate(assigned):
            net = net_of(hit)
            if net is None:
                if hit is None:
                    for xm in pg['xmarks']:
                        if pdist(xm, outer) < 6:
                            net = 'NC'
                            break
            all_pins.append({
                'page': pno, 'ref': ref, 'pin': pn, 'net': net,
                'outer': list(outer), 'inner': list(inner)})

    # ---- 引脚名: 体内距内端 24pt 的非数字非refdes词 ----
    doc2 = fitz.open(PDF)
    pin_names = defaultdict(dict)
    for pno in range(len(doc2)):
        pg = extract_page(doc2[pno])
        words = pg['words']
        for p in all_pins:
            if p['page'] != pno or p['ref'] is None:
                continue
            if not TRUST_RE.match(p['ref']):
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
                pin_names[p['ref']][str(p['pin'])] = best

    json.dump({'pins': all_pins,
               'pin_names': {k: v for k, v in pin_names.items()}},
              open(OUT, 'w'), ensure_ascii=False, indent=1)

    # ---- 报告 ----
    byref = defaultdict(list)
    for p in all_pins:
        byref[p['ref']].append(p)
    print('引脚桩:', len(all_pins), ' 器件数:', len(byref))
    EXPECT = {'U1': 9, 'U2': 5, 'U3': 20, 'U4': 41, 'U5': 8, 'U6': 9,
              'U7': 8, 'USB1': 20, 'FPC1': 26, 'J1': 4, 'J2': 4, 'J3': 6,
              'MIC1': 4, 'X1': 2, 'L1': 2, 'L2': 2, 'L3': 2, 'LED1': 2,
              'LED2': 2, 'ANT1': 6}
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
