#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
BabyLog PCB 生成器 — 直接生成嘉立创EDA专业版(V3) .epro 工程文件
运行: python3 gen_babylog.py
输出: BabyLog.epro (BabyLog.epru + project2.json 打包的 zip)

设计要点:
  - 参考 EpdAniyaBox / oshwhub esp32-ping-mu, 基于 BabyLog 原始原理图(Circuit.pdf)与 BOM
  - 无温湿度传感器; 支持 4.2寸电子墨水屏 (24pin FPC + 高压电荷泵)
  - ESP32-S3-WROOM-1-N16R8 主控
"""
import json, hashlib, zipfile, time, os, sys

NOW = int(time.time()*1000)
CLIENT = "6b8f2f1e4a9c5d70"          # 我的客户端ID(16hex)
USER   = "6b8f2f1e4a9c5d70"          # 用户ID

# ---------------- 记录发射器 ----------------
class Doc:
    """一个文档(以 DOCHEAD 开始, META 结束)"""
    def __init__(self, ctx, doc_type, uuid=None, user=None):
        self.ctx = ctx
        self.doc_type = doc_type
        self.uuid = uuid or ctx.uuid(doc_type)
        self.lines = []
        self.ticket = 0        # 文档内本地 ticket, 从1递增
        self.z = 0            # 文档内 zIndex 递增
        self._ec = 0          # 文档内元素 id 计数
        ctx.docheads.append((doc_type, self.uuid))
    def _tk(self):
        self.ticket += 1
        return self.ticket
    def _zi(self):
        self.z += 1
        return self.z
    def eid(self):
        self._ec += 1
        return "e%d" % self._ec
    def rec(self, rtype, rid, payload, ticket=None):
        outer = {"type": rtype}
        if ticket is None:
            outer["ticket"] = self._tk()
        else:
            outer["ticket"] = ticket
        if rid is not None:
            outer["id"] = rid
        self.lines.append(json.dumps(outer, ensure_ascii=False, separators=(',', ':')) + "||" +
                           json.dumps(payload, ensure_ascii=False, separators=(',', ':')) + "|")
    def dump(self):
        c = self.ctx
        head_ticket = c.next_ticket()
        self._head_ticket = head_ticket
        head = {"type": "DOCHEAD", "ticket": head_ticket}
        inner = {"docType": self.doc_type, "client": CLIENT, "uuid": self.uuid,
                 "updateTime": NOW, "version": str(NOW), "user": {"uuid": USER}}
        out = [json.dumps(head, separators=(',', ':')) + "||" +
               json.dumps(inner, separators=(',', ':')) + "|"]
        out += self.lines
        meta_ticket = c.next_ticket()
        return out, meta_ticket

class Ctx:
    def __init__(self):
        self.t = 100
        self.docheads = []
    def next_ticket(self):
        self.t += 1
        return self.t
    def uuid(self, name):
        return hashlib.sha1(("babylog:" + name).encode()).hexdigest()[:16]

# ---------------- 原理图符号构建 ----------------
# 旋转约定(屏幕坐标 y向下): pin 的 (x,y)=引脚外端点(接线点); length 指向本体;
# rotation: 0=+x, 180=-x, 270=+y(向下), 90=-y(向上)

def sym_attr(doc, part_id, parent_id, key, value, x=None, y=None, visible=False,
             key_visible=False, align=None, font_size=None, rotation=0):
    doc.rec("ATTR", doc.eid(), {
        "partId": part_id, "groupId": "", "locked": False, "zIndex": doc._zi(),
        "parentId": parent_id, "key": key, "value": value,
        "keyVisible": key_visible, "valueVisible": visible,
        "x": x, "y": y, "rotation": rotation, "color": None, "fillColor": None,
        "fontFamily": None, "fontSize": font_size, "strikeout": None, "underline": None,
        "italic": None, "fontWeight": None, "align": align, "version": "2.0"})

def sym_text(doc, part_id, x, y, value, font_size=15, align="LEFT_MIDDLE", family=None):
    doc.rec("TEXT", doc.eid(), {
        "partId": part_id, "groupId": "", "locked": False, "zIndex": doc._zi(),
        "x": x, "y": y, "rotation": 0, "value": value, "color": None, "fillColor": None,
        "fontFamily": family, "fontSize": font_size, "strikeout": None, "underline": False,
        "italic": False, "fontWeight": False, "align": align, "version": "2.0"})

def sym_rect(doc, part_id, x1, y1, x2, y2):
    doc.rec("RECT", doc.eid(), {
        "partId": part_id, "groupId": "", "locked": False, "zIndex": doc._zi(),
        "dotX1": x1, "dotY1": y1, "dotX2": x2, "dotY2": y2, "radiusX": 0, "radiusY": 0,
        "rotation": 0, "strokeColor": None, "strokeStyle": 0, "fillColor": None,
        "strokeWidth": None, "fillStyle": 0})

def sym_poly(doc, part_id, points, closed=False):
    doc.rec("POLY", doc.eid(), {
        "partId": part_id, "groupId": "", "locked": False, "zIndex": doc._zi(),
        "points": [{"x": p[0], "y": p[1]} for p in points], "closed": closed,
        "strokeColor": None, "strokeStyle": None, "fillColor": None,
        "strokeWidth": 1, "fillStyle": None})

def sym_pin(doc, part_id, pid, x, y, length, rotation, number, name, elec="BI"):
    """x,y = 引脚外端点; 返回端点"""
    doc.rec("PIN", pid, {
        "partId": part_id, "groupId": "", "locked": False, "zIndex": doc._zi(),
        "display": True, "x": x, "y": y, "length": length, "rotation": rotation,
        "color": None, "pinShape": "NONE"})
    # 引脚编号(外端, 可见)
    if rotation == 0:      # 本体在 +x 方向 → 端点在左
        num_x, num_align = x - 5, "RIGHT_MIDDLE"
    elif rotation == 180:
        num_x, num_align = x + 5, "LEFT_MIDDLE"
    elif rotation == 270:  # 本体在 +y(下方) → 端点在上
        num_x, num_align = x, "CENTER_BOTTOM"
    else:                  # 90
        num_x, num_align = x, "CENTER_TOP"
    sym_attr(doc, part_id, pid, "Pin Number", str(number), x=num_x, y=y,
             visible=True, align=num_align)
    sym_attr(doc, part_id, pid, "Pin Name", str(name), x=x, y=y, visible=False)
    sym_attr(doc, part_id, pid, "Pin Type", elec, x=x, y=y, visible=False)
    return (x, y)

def build_box_symbol(ctx, name, pins, pin_len=20, pitch=30, half_w=None, title=None,
                     extra_attrs=None):
    """
    通用方框符号. pins = [(num, pinname, side('L'/'R'), elec)]
    返回 (Doc, part_id, pin_endpoints={num:(x,y)})
    """
    doc = Doc(ctx, "SYMBOL", uuid=ctx.uuid("SYMBOL:" + name))
    part_id = "p" + doc.uuid[:8]
    left  = [p for p in pins if p[2] == 'L']
    right = [p for p in pins if p[2] == 'R']
    nl, nr = len(left), len(right)
    n = max(nl, nr)
    if half_w is None:
        maxname = max([len(p[1]) for p in pins] + [4])
        half_w = max(60, maxname * 12 + 30)
    half_h = (n - 1) * pitch / 2 + 20
    if n == 0:
        half_h = 20
    doc.rec("CANVAS", "CANVAS", {"originX": 0, "originY": 0})
    bbox = [-half_w - pin_len - 10, -half_h - 10, half_w + pin_len + 10, half_h + 10]
    doc.rec("PART", part_id, {"BBOX": bbox, "title": title or name})
    sym_attr(doc, part_id, "", "Symbol", name, visible=False)
    sym_attr(doc, part_id, "", "Name", name, visible=False)
    ends = {}
    # 本体矩形
    sym_rect(doc, part_id, -half_w, -half_h, half_w, half_h)
    for i, (num, pname, side, elec) in enumerate(left):
        y = -((nl - 1) * pitch) / 2 + i * pitch
        ep = sym_pin(doc, part_id, "pin%s" % str(num), -half_w - pin_len, y, pin_len, 0, num, pname, elec)
        ends[num] = ep
        sym_text(doc, part_id, -half_w + 8, y, pname, font_size=None, align="LEFT_MIDDLE")
    for i, (num, pname, side, elec) in enumerate(right):
        y = -((nr - 1) * pitch) / 2 + i * pitch
        ep = sym_pin(doc, part_id, "pin%s" % str(num), half_w + pin_len, y, pin_len, 180, num, pname, elec)
        ends[num] = ep
        sym_text(doc, part_id, half_w - 8, y, pname, font_size=None, align="RIGHT_MIDDLE")
    if extra_attrs:
        for (k, v, ax, ay, vis, align, fs) in extra_attrs:
            sym_attr(doc, part_id, "", k, v, x=ax, y=ay, visible=vis, align=align, font_size=fs)
    doc_meta = {"title": name, "description": "BabyLog " + name, "tags": [],
                "docType": 2, "source": doc.uuid + "|" + CLIENT}
    return doc, part_id, ends, doc_meta

def build_netflag_symbol(ctx, net_name, kind="GND"):
    """网络标志符号: kind='GND'(地, 本体在+y下方) 或 'PWR'(电源, 本体在-y上方)"""
    doc = Doc(ctx, "SYMBOL", uuid=ctx.uuid("SYMBOL:flag:" + net_name))
    part_id = "p" + doc.uuid[:8]
    doc.rec("CANVAS", "CANVAS", {"originX": 0, "originY": 0})
    if kind == "GND":
        bbox = [-12, 0, 12, 20]
        rot = 270
    else:
        bbox = [-14, -26, 14, 0]
        rot = 90
    doc.rec("PART", part_id, {"BBOX": bbox, "title": net_name})
    sym_attr(doc, part_id, "", "Symbol", net_name, visible=False)
    sym_attr(doc, part_id, "", "Global Net Name", net_name, x=0, y=-30 if kind != "GND" else 30,
             visible=True, align="CENTER_MIDDLE", font_size=10)
    sym_attr(doc, part_id, "", "Name", net_name, visible=False)
    sym_pin(doc, part_id, "pin1", 0, 0, 10, rot, 1, net_name, "IN")
    if kind == "GND":
        sym_poly(doc, part_id, [(-10, 10), (10, 10)])
        sym_poly(doc, part_id, [(-7, 13), (7, 13)])
        sym_poly(doc, part_id, [(-4, 16), (4, 16)])
        sym_poly(doc, part_id, [(-1, 19), (1, 19)])
    else:
        sym_poly(doc, part_id, [(-10, -10), (10, -10)])
        sym_poly(doc, part_id, [(-10, -13), (-10, -10)])
        sym_poly(doc, part_id, [(10, -13), (10, -10)])
        sym_rect(doc, part_id, -8, -19, 8, -13)
    meta = {"title": net_name, "description": "", "tags": [],
            "docType": 18, "source": doc.uuid + "|" + CLIENT}
    return doc, part_id, meta

# ---------------- A3 图框符号 ----------------
def build_frame_symbol(ctx):
    """自绘 A3 图框 (420x297mm => 4200x2970 单位), 普通docType2符号"""
    doc = Doc(ctx, "SYMBOL", uuid=ctx.uuid("SYMBOL:frame"))
    part_id = "pfram001"
    doc.rec("CANVAS", "CANVAS", {"originX": 0, "originY": 0})
    doc.rec("PART", part_id, {"BBOX": [0, 0, 4200, 2970], "title": "Frame A3"})
    sym_attr(doc, part_id, "", "Symbol", "Frame-A3", visible=False)
    sym_attr(doc, part_id, "", "Name", "Frame-A3", visible=False)
    # 外边框
    sym_rect(doc, part_id, 0, 0, 4200, 2970)
    sym_rect(doc, part_id, 100, 100, 4100, 2870)
    # 右下标题栏 (3100..4100, 2570..2870)
    sym_rect(doc, part_id, 3100, 2570, 4100, 2870)
    sym_rect(doc, part_id, 3100, 2770, 4100, 2870)   # 底部信息条
    sym_poly(doc, part_id, [(3100, 2670), (4100, 2670)])
    sym_poly(doc, part_id, [(3700, 2570), (3700, 2670)])
    sym_poly(doc, part_id, [(3500, 2670), (3500, 2770)])
    sym_poly(doc, part_id, [(3800, 2770), (3800, 2870)])
    sym_text(doc, part_id, 3120, 2620, "项目 Project", font_size=15, align="LEFT_MIDDLE")
    sym_text(doc, part_id, 3720, 2620, "版本 Version", font_size=15, align="LEFT_MIDDLE")
    sym_text(doc, part_id, 3120, 2720, "页面 Page", font_size=15, align="LEFT_MIDDLE")
    sym_text(doc, part_id, 3520, 2820, "日期 Date", font_size=15, align="LEFT_MIDDLE")
    # 可编辑属性槽(实例会覆盖值)
    sym_attr(doc, part_id, "", "@Project Name", "BabyLog", x=3120, y=2620, visible=True,
             align="LEFT_MIDDLE", font_size=20)
    sym_attr(doc, part_id, "", "Version", "V1.0", x=3720, y=2620, visible=True,
             align="LEFT_MIDDLE", font_size=15)
    sym_attr(doc, part_id, "", "@Page Name", "Page", x=3120, y=2720, visible=True,
             align="LEFT_MIDDLE", font_size=15)
    sym_attr(doc, part_id, "", "@Page No", "1", x=3420, y=2720, visible=True,
             align="LEFT_MIDDLE", font_size=15)
    sym_attr(doc, part_id, "", "@Update Date", "2025-01-01", x=3820, y=2820, visible=True,
             align="LEFT_MIDDLE", font_size=15)
    sym_attr(doc, part_id, "", "Company", "BabyLog", x=3120, y=2820, visible=True,
             align="LEFT_MIDDLE", font_size=15)
    sym_text(doc, part_id, 200, 250, "BabyLog", font_size=60, align="LEFT_MIDDLE")
    sym_text(doc, part_id, 200, 330, "婴儿看护记录仪 ESP32-S3 + 4.2inch E-Paper", font_size=30, align="LEFT_MIDDLE")
    meta = {"title": "Frame-A3", "description": "BabyLog A3 frame", "tags": [],
            "docType": 2, "source": doc.uuid + "|" + CLIENT}
    return doc, part_id, meta

# ---------------- PCB 封装构建 ----------------
MIL = 39.3701  # 1mm = 39.37mil

def fpmm(v):   # mm -> mil
    return round(v * MIL, 2)

# 封装需要的 LAYER 记录 (id -> layerType, layerName, use)
FP_LAYERS = [
    (1, "TOP", "Top Layer", True), (2, "BOTTOM", "Bottom Layer", True),
    (3, "TOP_SILK", "Top Silkscreen Layer", True), (4, "BOT_SILK", "Bottom Silkscreen Layer", True),
    (5, "TOP_SOLDER_MASK", "Top Solder Mask Layer", True), (6, "BOT_SOLDER_MASK", "Bottom Solder Mask Layer", True),
    (7, "TOP_PASTE_MASK", "Top Paste Mask Layer", True), (8, "BOT_PASTE_MASK", "Bottom Paste Mask Layer", True),
    (9, "TOP_ASSEMBLY", "Top Assembly Layer", True), (10, "BOT_ASSEMBLY", "Bottom Assembly Layer", True),
    (11, "OUTLINE", "Board Outline Layer", True), (12, "MULTI", "Multi-Layer", True),
    (13, "DOCUMENT", "Document Layer", True), (14, "MECHANICAL", "Mechanical Layer", True),
    (48, "COMPONENT_SHAPE", "Component Shape Layer", True),
    (49, "COMPONENT_MARKING", "Component Marking Layer", True),
    (50, "PIN_SOLDERING", "Pin Soldering Layer", True),
    (51, "PIN_FLOATING", "Pin Floating Layer", True),
    (52, "COMPONENT_MODEL", "Component Model Layer", True),
]

def build_footprint(ctx, name, pads, body_w, body_h, thru=False, extra_silk=None,
                    pin1_mark=True, pad_num_map=None):
    """
    pads = [(num, x_mm, y_mm, w_mm, h_mm)] SMD; THT 焊盘 (num,x,y,pad_d,hole_d)
    body_w/h = 丝印框尺寸(mm). 返回 (doc, pad_elem_ids{num:elemId}, meta)
    """
    doc = Doc(ctx, "FOOTPRINT", uuid=ctx.uuid("FOOTPRINT:" + name))
    doc.rec("CANVAS", "CANVAS", {"originX": 0, "originY": 0, "unit": "mm", "gridXSize": 10,
                                 "gridYSize": 10, "snapXSize": 0.5, "snapYSize": 0.5,
                                 "gridType": "NONE", "multiGridType": "NONE", "highlightValue": 0.5})
    for rid, inner in RAW_FP_LAYERS:
        if rid[1] in (17, 18, 19, 20):
            inner["use"] = False
        doc.rec("LAYER", rid, inner)
    for outer, inner in RAW_STACK:
        doc.rec("LAYER_PHYS", outer["id"], inner)
    doc.rec("ACTIVE_LAYER", "ACTIVE_LAYER", {"layerId": 1})
    pad_elem = {}
    # 丝印外框(本体)
    if body_w and body_h:
        hw, hh = fpmm(body_w) / 2, fpmm(body_h) / 2
        s = [(-hw, -hh), (hw, -hh), (hw, hh), (-hw, hh), (-hw, -hh)]
        doc.rec("ELE_PLACEHOLDER", doc.eid(), {"dataType": "POLY", "max": 1})
        doc.rec("POLY", doc.eid(), {
            "groupId": 0, "netName": "", "layerId": 3, "width": 7.874,
            "path": [s[0][0], s[0][1], "L", s[1][0], s[1][1], s[2][0], s[2][1],
                     s[3][0], s[3][1], s[4][0], s[4][1]],
            "locked": False, "zIndex": doc._zi(), "polyType": "NORMAL"})
        # 附加丝印 (TACT-RA 驱动杆折线): 坐标 mm, 开放折线
        if extra_silk:
            path = []
            for j, (ex, ey) in enumerate(extra_silk):
                if j == 0:
                    path += [fpmm(ex), fpmm(ey)]
                else:
                    path += ["L", fpmm(ex), fpmm(ey)]
            doc.rec("ELE_PLACEHOLDER", doc.eid(), {"dataType": "POLY", "max": 1})
            doc.rec("POLY", doc.eid(), {
                "groupId": 0, "netName": "", "layerId": 3, "width": 7.874,
                "path": path, "locked": False, "zIndex": doc._zi(),
                "polyType": "NORMAL"})
    # 器件外框( courtyard )
    if body_w and body_h:
        cw, ch = fpmm(body_w) / 2 + 15.75, fpmm(body_h) / 2 + 15.75
        doc.rec("ELE_PLACEHOLDER", doc.eid(), {"dataType": "POLY", "max": 1})
        doc.rec("POLY", doc.eid(), {
            "groupId": 0, "netName": "", "layerId": 48, "width": 2,
            "path": [-cw, -ch, "L", cw, -ch, cw, ch, -cw, ch, -cw, -ch],
            "locked": False, "zIndex": doc._zi(), "polyType": "NORMAL"})
    first_pad = pads[0] if pads else None
    zi = doc._zi()
    if pads:
        doc.rec("ELE_PLACEHOLDER", doc.eid(), {"dataType": "PAD", "max": len(pads)})
    for p in pads:
        if thru:
            num, x, y, pad_w, pad_h, hole_d = p
            cx, cy = fpmm(x), fpmm(y)
            pid = doc.eid()
            doc.rec("PAD", pid, {
                "groupId": 0, "netName": "", "layerId": 12, "num": str(num),
                "centerX": cx, "centerY": cy, "padAngle": 0,
                "hole": ["ROUND", fpmm(hole_d), fpmm(hole_d)],
                "defaultPad": {"padType": "ROUND", "width": fpmm(pad_w), "height": fpmm(pad_h), "radius": 0},
                "specialPad": [], "padOffsetX": 0, "padOffsetY": 0, "relativeAngle": None,
                "plated": True, "padType": "NORMAL", "topSolderExpansion": None,
                "bottomSolderExpansion": None, "topPasteExpansion": None,
                "bottomPasteExpansion": None, "locked": False, "zIndex": zi, "connectMode": None,
                "spokeSpace": None, "spokeWidth": None, "spokeAngle": None, "padLen": 0,
                "unusedInnerLayers": []})
        else:
            num, x, y, w, h = p
            cx, cy = fpmm(x), fpmm(y)
            pid = doc.eid()
            doc.rec("PAD", pid, {
                "groupId": 0, "netName": "", "layerId": 1, "num": str(num),
                "centerX": cx, "centerY": cy, "padAngle": 0, "hole": None,
                "defaultPad": {"padType": "RECT", "width": fpmm(w), "height": fpmm(h), "radius": 0},
                "specialPad": [], "padOffsetX": 0, "padOffsetY": 0, "relativeAngle": None,
                "plated": True, "padType": "NORMAL", "topSolderExpansion": None,
                "bottomSolderExpansion": None, "topPasteExpansion": None,
                "bottomPasteExpansion": None, "locked": False, "zIndex": zi, "connectMode": None,
                "spokeSpace": None, "spokeWidth": None, "spokeAngle": None, "padLen": 0,
                "unusedInnerLayers": []})
        pad_elem[str(num)] = pid
        zi += 1
    # 1号脚标记
    if pin1_mark and pads:
        doc.rec("ELE_PLACEHOLDER", doc.eid(), {"dataType": "FILL", "max": 1})
        p0 = pads[0]
        if thru:
            mx, my = fpmm(p0[1]) - fpmm(p0[3]) - 8, fpmm(p0[2])
        else:
            mx, my = fpmm(p0[1]) - fpmm(p0[3]) / 2 - 8, fpmm(p0[2])
        doc.rec("FILL", doc.ctx.uuid("mark"), {
            "groupId": 0, "netName": "", "layerId": 49, "width": 0.2, "fillStyle": "SOLID",
            "path": [["CIRCLE", mx, my, 2.361]], "locked": False, "zIndex": doc._zi(),
            "isBridgingCopper": False, "networkList": [], "refs": []})
    # 封装属性
    doc.rec("ELE_PLACEHOLDER", doc.eid(), {"dataType": "ATTR", "max": 3})
    doc.rec("ATTR", "pa1", {
        "groupId": 0, "parentId": "", "layerId": 3, "x": None, "y": None,
        "key": "Footprint", "value": name, "keyVisible": False, "valueVisible": False,
        "fontFamily": "default", "fontSize": 67.5, "strokeWidth": 6, "bold": False,
        "italic": False, "origin": "LEFT_BOTTOM", "angle": 0, "reverse": False,
        "expansion": 0, "mirror": False, "specialColor": None, "locked": False, "zIndex": doc._zi()})
    doc.rec("ATTR", "pa2", {
        "groupId": 0, "parentId": "", "layerId": 3, "x": None, "y": None,
        "key": "Designator", "value": "U?", "keyVisible": False, "valueVisible": False,
        "fontFamily": "default", "fontSize": 67.5, "strokeWidth": 6, "bold": False,
        "italic": False, "origin": "LEFT_BOTTOM", "angle": 0, "reverse": False,
        "expansion": 0, "mirror": False, "specialColor": None, "locked": False, "zIndex": doc._zi()})
    doc.rec("ATTR", "pa3", {
        "groupId": 0, "parentId": "", "layerId": 3, "x": None, "y": None,
        "key": "Device", "value": "", "keyVisible": False, "valueVisible": False,
        "fontFamily": "default", "fontSize": 67.5, "strokeWidth": 6, "bold": False,
        "italic": False, "origin": "LEFT_BOTTOM", "angle": 0, "reverse": False,
        "expansion": 0, "mirror": False, "specialColor": None, "locked": False, "zIndex": doc._zi()})
    meta = {"title": name, "description": "BabyLog " + name, "tags": [],
            "source": doc.uuid + "|" + CLIENT}
    return doc, pad_elem, meta

# ---------------- 器件(DEVICE) ----------------
def build_device(ctx, title, symbol_uuid, footprint_uuid=None, designator="U?",
                 name=None, extra=None, footprint_name=None):
    doc = Doc(ctx, "DEVICE", uuid=ctx.uuid("DEVICE:" + title))
    attrs = {}
    if extra is not None:   # netflag
        attrs.update({"Global Net Name": extra, "Name": extra, "Symbol": symbol_uuid,
                      "3D Model": "", "3D Model Title": "", "3D Model Transform": "",
                      "Description": ""})
        images = [""]
    else:
        attrs = {"Name": name or title, "Designator": designator,
                 "Footprint Name": footprint_name or "",
                 "Add into BOM": "yes", "Convert to PCB": "yes",
                 "Symbol": symbol_uuid, "Footprint": footprint_uuid or "",
                 "3D Model": "", "3D Model Title": "", "3D Model Transform": "",
                 "Description": ""}
        images = []
    meta = {"title": title, "tags": [], "source": doc.uuid + "|" + CLIENT,
            "images": images, "attributes": attrs}
    return doc, meta

# ============================================================
#  BabyLog 元件库: 符号 + 封装 + 器件
# ============================================================
# SYMBOLS: name -> (pins, 半宽) pins=[(num, name, side, elec)]
SYMS = {}
def symdef(name, pins, half_w=None):
    SYMS[name] = (pins, half_w)

symdef("RES",  [(1, "1", "L", "BI"), (2, "2", "R", "BI")], 30)
symdef("CAP",  [(1, "1", "L", "BI"), (2, "2", "R", "BI")], 30)
symdef("LED",  [(1, "A", "L", "BI"), (2, "K", "R", "BI")], 40)
symdef("DIODE",[(1, "A", "L", "BI"), (2, "K", "R", "BI")], 40)
symdef("IND",  [(1, "1", "L", "BI"), (2, "2", "R", "BI")], 40)
symdef("NMOS", [(1, "G", "L", "IN"), (2, "S", "R", "BI"), (3, "D", "R", "BI")], 50)
symdef("PMOS", [(1, "G", "L", "IN"), (2, "S", "R", "BI"), (3, "D", "R", "BI")], 50)
symdef("TACT", [(1, "1", "L", "BI"), (2, "2", "L", "BI"), (3, "3", "R", "BI"), (4, "4", "R", "BI")], 50)
symdef("SLIDE",[(1, "1", "L", "BI"), (3, "3", "L", "BI"), (2, "2", "R", "BI"), (4, "SH", "R", "PWR"), (5, "SH", "R", "PWR")], 60)
symdef("MIC",  [(1, "+", "L", "BI"), (2, "-", "R", "BI"), (3, "C1", "R", "PWR"), (4, "C2", "R", "PWR")], 50)
symdef("XTAL", [(1, "X1", "L", "BI"), (2, "X2", "R", "BI")], 50)

symdef("TP4056", [
    (1, "TEMP", "L", "BI"), (2, "PROG", "L", "BI"), (3, "GND", "L", "PWR"), (4, "VCC", "L", "PWR"),
    (5, "BAT", "R", "PWR"), (6, "STDBY", "R", "OC"), (7, "CHRG", "R", "OC"), (8, "EP", "R", "PWR")], 80)
symdef("SY8088", [
    (1, "VIN", "L", "PWR"), (2, "GND", "L", "PWR"), (3, "EN", "L", "IN"),
    (4, "FB", "R", "IN"), (5, "SW", "R", "OUT")], 80)
symdef("PCF8563", [
    (1, "OSCI", "L", "BI"), (2, "OSCO", "L", "BI"), (3, "INT", "L", "OC"), (4, "VSS", "L", "PWR"),
    (5, "SDA", "R", "BI"), (6, "SCL", "R", "IN"), (7, "CLKOUT", "R", "OUT"), (8, "VDD", "R", "PWR")], 80)
symdef("NFC", [
    (1, "VCC", "L", "PWR"), (2, "GND", "L", "PWR"), (3, "SDA", "L", "BI"), (4, "SCL", "L", "IN"),
    (5, "FD", "R", "OC"), (6, "VOUT", "R", "OUT"), (7, "LA", "R", "BI"), (8, "LB", "R", "BI")], 80)
symdef("ES8311", [
    (1, "CCLK", "L", "IN"), (2, "MCLK", "L", "IN"), (3, "PVDD", "L", "PWR"), (4, "DVDD", "L", "PWR"),
    (5, "DGND", "L", "PWR"), (6, "SCLK", "L", "IN"), (7, "ASDOUT", "L", "OUT"), (8, "LRCK", "L", "IN"),
    (9, "DSDIN", "L", "IN"), (10, "AGND", "L", "PWR"),
    (11, "AVDD", "R", "PWR"), (12, "OUTP", "R", "OUT"), (13, "OUTN", "R", "OUT"),
    (14, "DACVREF", "R", "OUT"), (15, "ADCVREF", "R", "OUT"), (16, "VMID", "R", "OUT"),
    (17, "MIC1N", "R", "IN"), (18, "MIC1P", "R", "IN"), (19, "CDATA", "R", "IN"), (20, "CE", "R", "IN")], 100)
symdef("PA", [
    (1, "CTRL", "L", "IN"), (2, "BYPASS", "L", "OUT"), (3, "INP", "L", "IN"), (4, "INN", "L", "IN"),
    (5, "VON", "R", "OUT"), (6, "VOP", "R", "OUT"), (7, "GND", "R", "PWR"), (8, "VCC", "R", "PWR")], 80)
symdef("WROOM1", [
    (1, "GND", "L", "PWR"), (2, "3V3", "L", "PWR"), (3, "EN", "L", "IN"), (4, "IO4", "L", "BI"),
    (5, "IO5", "L", "BI"), (6, "IO6", "L", "BI"), (7, "IO7", "L", "BI"), (8, "IO15", "L", "BI"),
    (9, "IO16", "L", "BI"), (10, "IO17", "L", "BI"), (11, "IO18", "L", "BI"), (12, "IO8", "L", "BI"),
    (13, "IO19", "L", "BI"), (14, "IO20", "L", "BI"), (15, "IO3", "L", "BI"), (16, "IO46", "L", "BI"),
    (17, "IO9", "L", "BI"), (18, "IO10", "L", "BI"), (19, "IO11", "L", "BI"), (20, "IO12", "L", "BI"),
    (21, "IO13", "L", "BI"),
    (22, "IO14", "R", "BI"), (23, "IO21", "R", "BI"), (24, "IO47", "R", "BI"), (25, "IO48", "R", "BI"),
    (26, "IO45", "R", "BI"), (27, "IO0", "R", "BI"), (28, "IO35", "R", "NC"), (29, "IO36", "R", "NC"),
    (30, "IO37", "R", "NC"), (31, "IO38", "R", "BI"), (32, "IO39", "R", "BI"), (33, "IO40", "R", "BI"),
    (34, "IO41", "R", "BI"), (35, "IO42", "R", "BI"), (36, "RXD0", "R", "BI"), (37, "TXD0", "R", "BI"),
    (38, "IO2", "R", "BI"), (39, "IO1", "R", "BI"), (40, "GND", "R", "PWR"), (41, "GND", "R", "PWR")], 110)
symdef("USBC16P", [
    (1, "A1/GND", "L", "PWR"), (2, "A4/VBUS", "L", "PWR"), (3, "A5/CC1", "L", "BI"),
    (4, "A6/D1+", "L", "BI"), (5, "A7/D1-", "L", "BI"), (6, "A8/SBU1", "L", "NC"),
    (7, "A9/VBUS", "L", "PWR"), (8, "B1/GND", "R", "PWR"), (9, "B4/VBUS", "R", "PWR"),
    (10, "B5/CC2", "R", "BI"), (11, "B6/D2+", "R", "BI"), (12, "B7/D2-", "R", "BI"),
    (13, "B8/SBU2", "R", "NC"), (14, "B9/VBUS", "R", "PWR"), (15, "B12/GND", "R", "PWR"),
    (16, "SH", "R", "PWR"), (17, "SH", "R", "PWR"), (18, "SH", "R", "PWR"), (19, "SH", "R", "PWR")], 110)
symdef("FPC24", [
    (1, "VCI", "L", "PWR"), (2, "GND", "L", "PWR"), (3, "SDA", "L", "BI"), (4, "GND", "L", "PWR"),
    (5, "SCK", "L", "IN"), (6, "NCS", "L", "IN"), (7, "NDC", "L", "IN"), (8, "NRES", "L", "IN"),
    (9, "BUSY", "L", "OUT"), (10, "AGND", "L", "PWR"), (11, "VSH", "R", "PWR"),
    (12, "VSL", "R", "PWR"), (13, "VCOM", "R", "PWR"), (14, "PREVGH", "R", "PWR"),
    (15, "PREVGL", "R", "PWR"), (16, "GDR", "R", "OUT"), (17, "RESE", "R", "IN"),
    (18, "AGND", "R", "PWR"), (19, "VCI", "R", "PWR"), (20, "NC", "R", "NC"),
    (21, "NC", "R", "NC"), (22, "NC", "R", "NC"), (23, "GND", "R", "PWR"), (24, "GND", "R", "PWR"),
    (25, "SH", "L", "NC"), (26, "SH", "L", "NC")], 120)
# 排针符号必须与封装焊盘数一致(DRC 检查引脚与焊盘对应)
symdef("HDR2", [(1, "1", "L", "BI"), (2, "2", "R", "BI")], 60)
symdef("HDR4", [(1, "1", "L", "BI"), (2, "2", "L", "BI"), (3, "3", "R", "BI"), (4, "4", "R", "BI")], 60)
symdef("HDR6", [(1, "1", "L", "BI"), (2, "2", "L", "BI"), (3, "3", "L", "BI"),
                (4, "4", "R", "BI"), (5, "5", "R", "BI"), (6, "6", "R", "BI")], 60)
symdef("MNT", [(1, "GND", "R", "PWR")], 40)

# FOOTPRINTS: name -> (pads, body_w, body_h, thru)
FPS = {}
def fpdef(name, pads, bw, bh, thru=False, extra_silk=None):
    FPS[name] = (pads, bw, bh, thru, extra_silk)

fpdef("R0402", [(1, -0.45, 0, 0.56, 0.62), (2, 0.45, 0, 0.56, 0.62)], 1.2, 0.7)
fpdef("R0603", [(1, -0.775, 0, 0.75, 0.9), (2, 0.775, 0, 0.75, 0.9)], 1.8, 1.0)
fpdef("C0402", [(1, -0.45, 0, 0.56, 0.62), (2, 0.45, 0, 0.56, 0.62)], 1.2, 0.7)
fpdef("C0603", [(1, -0.775, 0, 0.75, 0.9), (2, 0.775, 0, 0.75, 0.9)], 1.8, 1.0)
fpdef("C0805", [(1, -0.95, 0, 0.9, 1.3), (2, 0.95, 0, 0.9, 1.3)], 2.2, 1.6)
fpdef("LED0603", [(1, -0.775, 0, 0.75, 0.9), (2, 0.775, 0, 0.75, 0.9)], 1.8, 1.0)
fpdef("SOD323", [(1, -1.1, 0, 0.85, 0.9), (2, 1.1, 0, 0.85, 0.9)], 2.8, 1.6)
fpdef("SOT23",  [(1, -0.95, 0.475, 1.0, 0.65), (2, -0.95, -0.475, 1.0, 0.65),
                 (3, 0.95, 0, 1.0, 0.65)], 2.4, 3.0)
fpdef("SOT235", [(1, -1.25, 0.95, 1.1, 0.6), (2, -1.25, 0, 1.1, 0.6), (3, -1.25, -0.95, 1.1, 0.6),
                 (4, 1.25, -0.475, 1.1, 0.6), (5, 1.25, 0.475, 1.1, 0.6)], 3.1, 3.1)
fpdef("SOP8",   [(1, -2.6, 1.905, 1.6, 0.7), (2, -2.6, 0.635, 1.6, 0.7), (3, -2.6, -0.635, 1.6, 0.7),
                 (4, -2.6, -1.905, 1.6, 0.7), (5, 2.6, -1.905, 1.6, 0.7), (6, 2.6, -0.635, 1.6, 0.7),
                 (7, 2.6, 0.635, 1.6, 0.7), (8, 2.6, 1.905, 1.6, 0.7)], 5.2, 5.0)
fpdef("QFN20",  [(1, -1.325, 0.8, 0.6, 0.25), (2, -1.325, 0.4, 0.6, 0.25), (3, -1.325, 0.0, 0.6, 0.25),
                 (4, -1.325, -0.4, 0.6, 0.25), (5, -1.325, -0.8, 0.6, 0.25),
                 (6, -0.8, -1.325, 0.25, 0.6), (7, -0.4, -1.325, 0.25, 0.6), (8, 0.0, -1.325, 0.25, 0.6),
                 (9, 0.4, -1.325, 0.25, 0.6), (10, 0.8, -1.325, 0.25, 0.6),
                 (11, 1.325, -0.8, 0.6, 0.25), (12, 1.325, -0.4, 0.6, 0.25), (13, 1.325, 0.0, 0.6, 0.25),
                 (14, 1.325, 0.4, 0.6, 0.25), (15, 1.325, 0.8, 0.6, 0.25),
                 (16, 0.8, 1.325, 0.25, 0.6), (17, 0.4, 1.325, 0.25, 0.6), (18, 0.0, 1.325, 0.25, 0.6),
                 (19, -0.4, 1.325, 0.25, 0.6), (20, -0.8, 1.325, 0.25, 0.6)], 3.3, 3.3)
fpdef("IND4030",[(1, -1.5, 0, 1.3, 2.6), (2, 1.5, 0, 1.3, 2.6)], 5.0, 5.2)
fpdef("IND6030",[(1, -1.55, 0, 1.4, 3.0), (2, 1.55, 0, 1.4, 3.0)], 6.2, 6.2)
fpdef("TACT4P", [(1, -3.45, 2.4, 1.1, 1.2), (2, -3.45, -2.4, 1.1, 1.2),
                 (3, 3.45, 2.4, 1.1, 1.2), (4, 3.45, -2.4, 1.1, 1.2)], 7.0, 6.0)
fpdef("SLIDE_MSK", [(1, -2.0, 2.3, 0.9, 1.1), (2, 0.0, 2.3, 0.9, 1.1), (3, 2.0, 2.3, 0.9, 1.1),
                    (4, -3.6, -2.3, 1.2, 1.4), (5, 3.6, -2.3, 1.2, 1.4)], 8.2, 5.2)
fpdef("MIC4P",  [(1, 0, -1.05, 0.9, 0.9), (2, 1.05, 0, 0.9, 0.9),
                 (3, 0, 1.05, 0.9, 0.9), (4, -1.05, 0, 0.9, 0.9)], 5.0, 5.0)
fpdef("XTAL3215", [(1, -1.15, 0, 1.5, 1.5, 0.5), (2, 1.15, 0, 1.5, 1.5, 0.5)], 3.2, 1.5, True)
fpdef("USBC16", [(1, -1.5, -1.32, 0.3, 0.9), (2, -1.0, -1.32, 0.3, 0.9), (3, -0.5, -1.32, 0.3, 0.9),
                 (4, 0.0, -1.32, 0.3, 0.9), (5, 0.5, -1.32, 0.3, 0.9), (6, 1.0, -1.32, 0.3, 0.9),
                 (7, 1.5, -1.32, 0.3, 0.9),
                 (8, -1.75, 1.32, 0.3, 0.9), (9, -1.25, 1.32, 0.3, 0.9), (10, -0.75, 1.32, 0.3, 0.9),
                 (11, -0.25, 1.32, 0.3, 0.9), (12, 0.25, 1.32, 0.3, 0.9), (13, 0.75, 1.32, 0.3, 0.9),
                 (14, 1.25, 1.32, 0.3, 0.9), (15, 1.75, 1.32, 0.3, 0.9),
                 (16, -3.32, -1.0, 0.6, 1.0), (17, 3.32, -1.0, 0.6, 1.0),
                 (18, -3.32, 1.0, 0.6, 1.0), (19, 3.32, 1.0, 0.6, 1.0)], 9.2, 8.0)
fpdef("WROOM1", [], 18.0, 25.5)   # 焊盘单独生成
fpdef("FPC24F", [], 15.0, 5.0)    # 焊盘单独生成
fpdef("FR-A3", [], 8.0, 6.0)      # 图框占位封装: 无焊盘, 不转 PCB(仅满足 DRC 封装检查)
def wroom_pads():
    pads = []
    for i in range(21):   # 左列 1..21
        pads.append((i + 1, -7.72, 12.7 - i * 1.27, 1.0, 1.25))
    for i in range(19):   # 右列 22..40? 实际:22..41 = 20个: 22..41
        pads.append((22 + i, 7.72, 11.43 - i * 1.27, 1.0, 1.25))
    pads.append((41, 7.72, -12.7, 1.0, 1.25))
    return pads
FPS["WROOM1"] = (wroom_pads(), 18.0, 25.5, False)
def fpc24_pads():
    pads = []
    for i in range(24):
        pads.append((i + 1, -5.75 + i * 0.5, 1.7, 0.3, 1.5))
    pads.append((25, -6.6, -0.8, 0.8, 1.2))   # 定位焊盘(不接网络)
    pads.append((26, 6.6, -0.8, 0.8, 1.2))
    return pads
FPS["FPC24F"] = (fpc24_pads(), 15.0, 5.0, False)
fpdef("HDR1x2", [(1, -1.27, 0, 1.8, 1.8, 0.9), (2, 1.27, 0, 1.8, 1.8, 0.9)], 5.0, 2.6, True)
fpdef("HDR1x4", [(1, -1.905, 0, 1.8, 1.8, 0.9), (2, -0.635, 0, 1.8, 1.8, 0.9),
                 (3, 0.635, 0, 1.8, 1.8, 0.9), (4, 1.905, 0, 1.8, 1.8, 0.9)], 7.7, 2.6, True)
fpdef("HDR1x6", [(1, -3.175, 0, 1.8, 1.8, 0.9), (2, -1.905, 0, 1.8, 1.8, 0.9),
                 (3, -0.635, 0, 1.8, 1.8, 0.9), (4, 0.635, 0, 1.8, 1.8, 0.9),
                 (5, 1.905, 0, 1.8, 1.8, 0.9), (6, 3.175, 0, 1.8, 1.8, 0.9)], 10.3, 2.6, True)
fpdef("HDR2x2", [(1, -1.27, -1.27, 1.8, 1.8, 0.9), (2, 1.27, -1.27, 1.8, 1.8, 0.9),
                 (3, -1.27, 1.27, 1.8, 1.8, 0.9), (4, 1.27, 1.27, 1.8, 1.8, 0.9)], 5.0, 5.0, True)
# 侧按轻触开关 (驱动杆朝 +x, 引脚 1/2 朝内为信号, 3/4 朝外为 GND)
fpdef("TACT-RA", [(1, -3.25, -2.4, 1.2, 1.2), (2, -3.25, 2.4, 1.2, 1.2),
                  (3, 3.25, -2.4, 1.2, 1.2), (4, 3.25, 2.4, 1.2, 1.2)],
      8.2, 6.6, False, extra_silk=[(3.25, 0), (5.2, 0)])
# M2.5 安装孔: 孔 2.75, 焊环 5.0, 镀锡接 GND
fpdef("MH2P5", [(1, 0.0, 0.0, 5.0, 5.0, 2.75)], 5.5, 5.5, True)

# DEVICES: key -> (title, symbol, footprint, designator, name, bom名称)
DEVKEYS = [
    ("RES0402", "电阻 0402", "RES", "R0402", "R?"),
    ("RES0603", "电阻 0603", "RES", "R0603", "R?"),
    ("CAP0402", "电容 0402", "CAP", "C0402", "C?"),
    ("CAP0603", "电容 0603", "CAP", "C0603", "C?"),
    ("CAP0805", "电容 0805", "CAP", "C0805", "C?"),
    ("LED0603D", "LED 0603", "LED", "LED0603", "LED?"),
    ("DIODE_SOD323", "二极管 SOD-323", "DIODE", "SOD323", "D?"),
    ("NMOS_SOT23", "NMOS AO3400 SOT-23", "NMOS", "SOT23", "Q?"),
    ("PMOS_SOT23", "PMOS AO3401 SOT-23", "PMOS", "SOT23", "Q?"),
    ("IND4030", "功率电感 4030", "IND", "IND4030", "L?"),
    ("IND6030", "功率电感 6030", "IND", "IND6030", "L?"),
    ("TACT4P", "轻触开关 6x6", "TACT", "TACT4P", "SW?"),
    ("SLIDE_MSK", "拨动开关 MSK-12C02", "SLIDE", "SLIDE_MSK", "SW?"),
    ("MIC4P", "驻极体麦克风", "MIC", "MIC4P", "MK?"),
    ("XTAL3215", "32.768kHz 晶振", "XTAL", "XTAL3215", "X?"),
    ("TP4056", "TP4056 充电管理", "TP4056", "SOP8", "U?"),
    ("SY8088", "SY8088AA1AC 降压", "SY8088", "SOT235", "U?"),
    ("PCF8563", "PCF8563 RTC", "PCF8563", "SOP8", "U?"),
    ("NFC6699", "GT23SC6699 NFC", "NFC", "SOP8", "U?"),
    ("ES8311", "ES8311 音频编解码", "ES8311", "QFN20", "U?"),
    ("NS4160", "NS4160 D类功放", "PA", "SOP8", "U?"),
    ("WROOM1", "ESP32-S3-WROOM-1-N16R8", "WROOM1", "WROOM1", "U?"),
    ("USBC16", "USB-C 16P 母座", "USBC16P", "USBC16", "USB?"),
    ("FPC24", "FPC 24P 0.5mm 电子纸", "FPC24", "FPC24F", "FPC?"),
    ("HDR1x2", "排针 1x2", "HDR2", "HDR1x2", "J?"),
    ("HDR1x4", "排针 1x4", "HDR4", "HDR1x4", "J?"),
    ("HDR1x6", "排针 1x6", "HDR6", "HDR1x6", "J?"),
    ("HDR2x2", "排针 2x2", "HDR4", "HDR2x2", "J?"),
    ("TACTRA", "轻触开关 侧按", "TACT", "TACT-RA", "SW?"),
    ("MNT", "安装孔 M2.5", "MNT", "MH2P5", "MH?"),
]
DEV_FP = {k[0]: k[3] for k in DEVKEYS}

# ============================================================
#  BabyLog 网表 (设计核心数据)
# ============================================================
INSTS = []   # 每项: dict(ref, dev, val, page, x, y, nets{pinnum:net}, schw)
_gg = [0]
def gg():
    _gg[0] += 1
    return "gge%d" % _gg[0]

def I(ref, dev, val, page, x, y, nets):
    INSTS.append({"ref": ref, "dev": dev, "val": val, "page": page,
                  "x": x, "y": y, "nets": {str(k): v for k, v in nets.items()}})

def n2(a, b):
    return {1: a, 2: b}

def n3(a, b, c):
    return {1: a, 2: b, 3: c}

# ---------- 第1页: 电源 ----------
# USB-C
I("USB1", "USBC16", "TYPE-C-16P", 1, 600, 500, {
    1: "GND", 2: "VBUS", 3: "USB_CC1", 4: "USB_DP_RAW", 5: "USB_DN_RAW", 6: "NC",
    7: "VBUS", 8: "GND", 9: "VBUS", 10: "USB_CC2", 11: "USB_DP_RAW", 12: "USB_DN_RAW",
    13: "NC", 14: "VBUS", 15: "GND", 16: "GND", 17: "GND", 18: "GND", 19: "GND"})
I("R1", "RES0402", "22R", 1, 1500, 700, n2("USB_DP_RAW", "USB_DP"))
I("R2", "RES0402", "22R", 1, 1500, 900, n2("USB_DN_RAW", "USB_DN"))
I("R17", "RES0402", "5.1K", 1, 1500, 500, n2("USB_CC1", "GND"))
I("R18", "RES0402", "5.1K", 1, 1500, 300, n2("USB_CC2", "GND"))
I("C31", "CAP0805", "10uF", 1, 1900, 300, n2("VBUS", "GND"))
I("D1", "DIODE_SOD323", "RB751G", 1, 1900, 700, n2("VBUS", "VIN"))
# 充电
I("U1", "TP4056", "TP4056", 1, 600, 1500, {
    1: "NC", 2: "PROG", 3: "GND", 4: "VBUS", 5: "VBAT", 6: "STDBY_L", 7: "CHRG_L", 8: "GND"})
I("R24", "RES0402", "2.4K", 1, 1500, 1500, n2("PROG", "GND"))
I("R14", "RES0402", "100K", 1, 1500, 1700, n2("STDBY_L", "3V3"))
I("R15", "RES0402", "100K", 1, 1500, 1900, n2("CHRG_L", "3V3"))
I("R19", "RES0402", "1K", 1, 1500, 2100, n2("3V3", "LED_CHRG"))
I("LED2", "LED0603D", "红", 1, 1500, 2300, n2("LED_CHRG", "CHRG_L"))
I("R20", "RES0402", "1K", 1, 1900, 2100, n2("3V3", "LED_STDBY"))
I("LED3", "LED0603D", "绿", 1, 1900, 2300, n2("LED_STDBY", "STDBY_L"))
I("Q7", "NMOS_SOT23", "AO3400", 1, 2300, 1700, {1: "STDBY_L", 2: "GND", 3: "STDBY_H"})
I("R16", "RES0402", "100K", 1, 2300, 2000, n2("STDBY_H", "3V3"))
I("C30", "CAP0805", "10uF", 1, 600, 2100, n2("VBAT", "GND"))
I("J4", "HDR1x2", "电池 2P", 1, 600, 2500, n2("VBAT", "GND"))
# 软开关机
I("SW1", "SLIDE_MSK", "MSK-12C02", 1, 2300, 500, {1: "VBAT", 2: "VBAT_SW", 3: "NC", 4: "GND", 5: "GND"})
I("Q1", "PMOS_SOT23", "AO3401A", 1, 2900, 900, {1: "PWR_GATE", 2: "VBAT_SW", 3: "VIN"})
I("Q2", "NMOS_SOT23", "AO3400", 1, 2900, 1400, {1: "PWR_ON", 2: "GND", 3: "PWR_GATE"})
I("R27", "RES0402", "100K", 1, 3400, 900, n2("PWR_GATE", "VBAT_SW"))
I("R9", "RES0402", "100K", 1, 3400, 1400, n2("PWR_ON", "GND"))
I("SW6", "TACT4P", "POWER", 1, 3400, 400, {1: "PWR_ON", 2: "PWR_ON", 3: "VBAT_SW", 4: "VBAT_SW"})
# 降压 3V3
I("U2", "SY8088", "SY8088AA1AC", 1, 600, 3100, {
    1: "VIN", 2: "GND", 3: "VIN_EN", 4: "FB", 5: "SW_BUCK"})
I("R13", "RES0402", "100K", 1, 1300, 3100, n2("VIN_EN", "VIN"))
I("R11", "RES0402", "450K", 1, 1300, 3300, n2("3V3", "FB"))
I("R12", "RES0402", "100K", 1, 1300, 3500, n2("FB", "GND"))
I("L1", "IND4030", "2.2uH", 1, 1700, 3100, n2("SW_BUCK", "3V3"))
I("C1", "CAP0805", "10uF", 1, 1900, 3100, n2("VIN", "GND"))
I("C2", "CAP0805", "22uF", 1, 1900, 3300, n2("3V3", "GND"))
I("C3", "CAP0402", "100nF", 1, 1900, 3500, n2("3V3", "GND"))
I("R3", "RES0402", "1M", 1, 2300, 3100, n2("VBAT_SW", "ADC_BAT"))
I("R4", "RES0402", "1M", 1, 2300, 3300, n2("ADC_BAT", "GND"))
I("C4", "CAP0402", "100nF", 1, 2300, 3500, n2("ADC_BAT", "GND"))
# 三路电源开关: 音频/电子纸/NFC
I("Q3", "PMOS_SOT23", "AO3401A", 1, 2900, 2100, {1: "AVDD_GATE", 2: "3V3", 3: "AVDD_3V3"})
I("Q4", "NMOS_SOT23", "AO3400", 1, 2900, 2600, {1: "PA_PWR_EN", 2: "GND", 3: "AVDD_GATE"})
I("R23", "RES0402", "100K", 1, 3400, 2100, n2("AVDD_GATE", "3V3"))
I("R8", "RES0402", "100K", 1, 3400, 2600, n2("PA_PWR_EN", "GND"))
I("Q5", "PMOS_SOT23", "AO3401A", 1, 2900, 3100, {1: "EPD_GATE", 2: "3V3", 3: "3V3_EPD"})
I("Q6", "NMOS_SOT23", "AO3400", 1, 2900, 3600, {1: "EPD_PWR_EN", 2: "GND", 3: "EPD_GATE"})
I("R25", "RES0402", "100K", 1, 3400, 3100, n2("EPD_GATE", "3V3"))
I("R36", "RES0402", "100K", 1, 3400, 3600, n2("EPD_PWR_EN", "GND"))
I("Q8", "PMOS_SOT23", "AO3401A", 1, 3800, 2100, {1: "NFC_GATE", 2: "3V3", 3: "NFC_PWR"})
I("Q9", "NMOS_SOT23", "AO3400", 1, 3800, 2600, {1: "NFC_PWR_EN", 2: "GND", 3: "NFC_GATE"})
I("R26", "RES0402", "100K", 1, 3800, 2900, n2("NFC_GATE", "3V3"))
I("R35", "RES0402", "100K", 1, 3800, 3300, n2("NFC_PWR_EN", "GND"))
# 安装孔 (GND)
I("MH1", "MNT", "M2.5", 1, 600, 3850, {1: "GND"})
I("MH2", "MNT", "M2.5", 1, 800, 3850, {1: "GND"})
I("MH3", "MNT", "M2.5", 1, 1000, 3850, {1: "GND"})
I("MH4", "MNT", "M2.5", 1, 1200, 3850, {1: "GND"})

# ---------- 第2页: 核心与外设 ----------
WNET = {1: "GND", 2: "3V3", 3: "EN", 4: "ADC_BAT", 5: "RTC_INT", 6: "EPD_PWR_EN",
        7: "NFC_FD", 8: "I2S_SCLK", 9: "I2S_ASDOUT", 10: "PWR_ON", 11: "KEY_PGDN",
        12: "EPD_BUSY", 13: "USB_DN", 14: "USB_DP", 15: "UART_RX", 16: "PA_CTRL",
        17: "EPD_NRES", 18: "EPD_NDC", 19: "EPD_NCS", 20: "EPD_SCK", 21: "EPD_SDA",
        22: "I2S_MCLK", 23: "NFC_PWR_EN", 24: "I2C_SDA", 25: "I2C_SCL", 26: "I2S_DSDIN",
        27: "KEY_ENTER", 28: "NC", 29: "NC", 30: "NC", 31: "I2S_LRCK", 32: "KEY_PGUP",
        33: "UART_TX", 34: "LED_G", 35: "PA_PWR_EN", 36: "RXD0", 37: "TXD0",
        38: "CHRG_L", 39: "STDBY_H", 40: "GND", 41: "GND"}
I("U4", "WROOM1", "ESP32-S3-WROOM-1-N16R8", 2, 900, 1600, WNET)
# EN / 复位
I("R10", "RES0402", "10K", 2, 1800, 300, n2("EN", "3V3"))
I("C24", "CAP0603", "1uF", 2, 1800, 500, n2("EN", "GND"))
I("C32", "CAP0402", "100nF", 2, 2100, 450, n2("3V3", "GND"))
I("C33", "CAP0603", "10uF", 2, 2280, 450, n2("3V3", "GND"))
I("SW3", "TACT4P", "EN/复位", 2, 1800, 800, {1: "EN", 2: "EN", 3: "GND", 4: "GND"})
# 按键
I("SW2", "TACTRA", "UP", 2, 600, 2600, {1: "KEY_PGUP", 2: "KEY_PGUP", 3: "GND", 4: "GND"})
I("R30", "RES0402", "100K", 2, 600, 2900, n2("KEY_PGUP", "3V3"))
I("SW5", "TACTRA", "DOWN", 2, 1200, 2600, {1: "KEY_PGDN", 2: "KEY_PGDN", 3: "GND", 4: "GND"})
I("R31", "RES0402", "100K", 2, 1200, 2900, n2("KEY_PGDN", "3V3"))
I("SW4", "TACT4P", "ENTER", 2, 1800, 2600, {1: "KEY_ENTER", 2: "KEY_ENTER", 3: "GND", 4: "GND"})
I("R32", "RES0402", "100K", 2, 1800, 2900, n2("KEY_ENTER", "3V3"))
# LED / 调试口
I("R21", "RES0402", "1K", 2, 2400, 2600, n2("3V3", "LED_S"))
I("LED1", "LED0603D", "绿", 2, 2400, 2900, n2("LED_S", "LED_G"))
I("J1", "HDR1x4", "程序下载", 2, 2400, 300, {1: "VBUS", 2: "USB_DN", 3: "USB_DP", 4: "GND"})
I("J3", "HDR1x6", "UART", 2, 2900, 300, {1: "3V3", 2: "GND", 3: "UART_TX", 4: "UART_RX",
                                         5: "TXD0", 6: "RXD0"})
# RTC
I("U7", "PCF8563", "PCF8563T/5", 2, 3300, 500, {
    1: "OSCI", 2: "OSCO", 3: "RTC_INT", 4: "GND", 5: "I2C_SDA", 6: "I2C_SCL",
    7: "NC", 8: "PWR_RTC"})
I("X1", "XTAL3215", "32.768kHz", 2, 3300, 900, n2("OSCI", "OSCO"))
I("C6", "CAP0402", "15pF", 2, 3700, 700, n2("OSCI", "GND"))
I("C7", "CAP0402", "15pF", 2, 3700, 900, n2("OSCO", "GND"))
I("D2", "DIODE_SOD323", "1N4148W", 2, 3700, 1100, n2("VBAT", "PWR_RTC"))
I("D3", "DIODE_SOD323", "1N4148W", 2, 3700, 1300, n2("3V3", "PWR_RTC"))
I("C5", "CAP0402", "100nF", 2, 3700, 1500, n2("PWR_RTC", "GND"))
# I2C 上拉
I("R5", "RES0402", "4.7K", 2, 2500, 1500, n2("I2C_SDA", "3V3"))
I("R6", "RES0402", "4.7K", 2, 2900, 1500, n2("I2C_SCL", "3V3"))
# NFC
I("U6", "NFC6699", "GT23SC6699", 2, 3300, 1900, {
    1: "NFC_PWR", 2: "GND", 3: "I2C_SDA", 4: "I2C_SCL", 5: "NFC_FD",
    6: "NFC_VOUT", 7: "ANT_P", 8: "ANT_N"})
I("ANT1", "HDR1x2", "NFC天线", 2, 4000, 1900, n2("ANT_P", "ANT_N"))
I("C9", "CAP0402", "50pF", 2, 4000, 1400, n2("ANT_P", "GND"))
I("C10", "CAP0402", "50pF", 2, 4000, 1200, n2("ANT_N", "GND"))
I("C8", "CAP0402", "100nF", 2, 3700, 2200, n2("NFC_VOUT", "GND"))
I("C11", "CAP0402", "100nF", 2, 3700, 2400, n2("NFC_PWR", "GND"))
# ---------- 第3页: 音频 + 4.2寸墨水屏 ----------
I("U3", "ES8311", "ES8311", 3, 700, 1400, {
    1: "NC", 2: "I2S_MCLK", 3: "AVDD_3V3", 4: "AVDD_3V3", 5: "GND", 6: "I2S_SCLK",
    7: "I2S_ASDOUT", 8: "I2S_LRCK", 9: "I2S_DSDIN", 10: "GND", 11: "AVDD_3V3",
    12: "AC_P", 13: "AC_N", 14: "DACVREF", 15: "ADCVREF", 16: "VMID", 17: "MIC_N",
    18: "MIC_P", 19: "NC", 20: "3V3"})
I("C12", "CAP0402", "100nF", 3, 300, 400, n2("AVDD_3V3", "GND"))
I("C13", "CAP0402", "100nF", 3, 300, 600, n2("AVDD_3V3", "GND"))
I("C14", "CAP0603", "4.7uF", 3, 300, 800, n2("VMID", "GND"))
I("C15", "CAP0402", "100nF", 3, 300, 1000, n2("DACVREF", "GND"))
I("C16", "CAP0402", "100nF", 3, 300, 1200, n2("ADCVREF", "GND"))
I("MIC1", "MIC4P", "MIC", 3, 1900, 1400, {1: "MIC_P1", 2: "MIC_N1", 3: "GND", 4: "GND"})
I("R7", "RES0402", "2.2K", 3, 1900, 800, n2("AVDD_3V3", "MIC_P1"))
I("C17", "CAP0603", "1uF", 3, 2200, 1200, n2("MIC_P1", "MIC_P"))
I("C18", "CAP0603", "1uF", 3, 2200, 1600, n2("MIC_N1", "MIC_N"))
I("C19", "CAP0603", "1uF", 3, 1900, 1800, n2("AC_P", "PA_INP"))
I("C20", "CAP0603", "1uF", 3, 1900, 2000, n2("AC_N", "PA_INN"))
I("U5", "NS4160", "NS4160", 3, 700, 2500, {
    1: "PA_CTRL", 2: "BYPASS", 3: "PA_INP", 4: "PA_INN", 5: "SPK_N", 6: "SPK_P",
    7: "GND", 8: "AVDD_3V3"})
I("C21", "CAP0603", "1uF", 3, 1100, 2300, n2("BYPASS", "GND"))
I("C22", "CAP0402", "100nF", 3, 1100, 2500, n2("AVDD_3V3", "GND"))
I("C23", "CAP0805", "10uF", 3, 1100, 2700, n2("AVDD_3V3", "GND"))
I("J2", "HDR2x2", "喇叭 4P", 3, 1900, 2400, {1: "SPK_P", 2: "SPK_P", 3: "SPK_N", 4: "SPK_N"})
# 4.2寸墨水屏 FPC + 高压电荷泵
I("FPC1", "FPC24", "4.2inch E-Paper", 3, 2900, 1300, {
    1: "3V3_EPD", 2: "GND", 3: "EPD_SDA", 4: "GND", 5: "EPD_SCK", 6: "EPD_NCS",
    7: "EPD_NDC", 8: "EPD_NRES", 9: "EPD_BUSY", 10: "GND", 11: "VSH", 12: "VSL",
    13: "VCOM", 14: "PREVGH", 15: "PREVGL", 16: "GDR", 17: "RESE_N", 18: "GND",
    19: "3V3_EPD", 20: "NC", 21: "NC", 22: "NC", 23: "GND", 24: "GND",
    25: "NC", 26: "NC"})
I("R22", "RES0402", "10K", 3, 2700, 300, n2("EPD_NRES", "3V3_EPD"))
I("L2", "IND6030", "68uH", 3, 3400, 500, n2("3V3_EPD", "SW_EPD"))
I("Q10", "NMOS_SOT23", "AO3400", 3, 3400, 900, {1: "GDR", 2: "RESE_N", 3: "SW_EPD"})
I("R33", "RES0603", "1R", 3, 3400, 1300, n2("RESE_N", "GND"))
I("D4", "DIODE_SOD323", "RB751G", 3, 3700, 500, n2("SW_EPD", "PREVGH"))
I("C25", "CAP0805", "1uF/50V", 3, 3700, 700, n2("PREVGH", "GND"))
I("C26", "CAP0805", "1uF/50V", 3, 3700, 900, n2("SW_EPD", "N_PMP"))
I("D5", "DIODE_SOD323", "1N4148W", 3, 3700, 1100, n2("GND", "N_PMP"))
I("D6", "DIODE_SOD323", "1N4148W", 3, 3700, 1300, n2("N_PMP", "PREVGL"))
I("C27", "CAP0805", "1uF/50V", 3, 3700, 1500, n2("PREVGL", "GND"))
I("R28", "RES0402", "1M", 3, 3700, 1700, n2("PREVGL", "VCOM"))
I("R29", "RES0402", "100K", 3, 3700, 1900, n2("VCOM", "GND"))
I("C28", "CAP0402", "100nF", 3, 3700, 2100, n2("VSH", "GND"))
I("C29", "CAP0402", "100nF", 3, 3700, 2300, n2("VSL", "GND"))

# 网络标志(netflag)
FLAGS = ["GND", "3V3", "VBUS", "VBAT", "VIN", "AVDD_3V3", "3V3_EPD", "NFC_PWR", "PWR_RTC"]

# ============================================================
#  PCB 布局 (mm, 板中心为原点, 板 88x68mm)
# ============================================================
PCB_POS = {  # ref -> (x_mm, y_mm, angle_deg_CCW)
    # ---- 顶部: FPC + 电子纸电荷泵 ----
    "FPC1": (0, 36, 0), "R22": (-12.0, 26.6, 270), "L2": (12.5, 36, 0),
    "Q10": (18, 34, 90), "R33": (18, 37.8, 0), "D4": (22, 35.5, 90),
    "C25": (24.5, 38.5, 0), "D5": (26.5, 34, 90), "D6": (29, 34, 90),
    "C26": (31.5, 34, 0), "C27": (27.5, 38.5, 0), "R28": (31.5, 38.5, 90),
    "R29": (33.5, 38.5, 90), "C28": (34, 34, 90), "C29": (36.5, 34, 90),
    # ---- 底部裸条 (对外接口, 滑动开关钮朝上) ----
    "USB1": (-43.5, -24, 270), "J4": (-32.5, -38.2, 0), "J1": (-25.5, -38.2, 0),
    "SW1": (-16.6, -38.2, 0), "SW3": (-8.3, -38.2, 0), "SW4": (0, -38.2, 0),
    "SW6": (8.1, -38.2, 0), "MIC1": (15, -38.2, 90), "J3": (23.6, -38.2, 0),
    "LED2": (31.2, -38.2, 0), "LED3": (34.2, -38.2, 0), "LED1": (37.2, -38.2, 0),
    "R19": (31.2, -35.3, 90), "R20": (34.2, -35.3, 90), "R21": (37.2, -35.3, 90),
    # ---- ESP32-S3 模块 (天线朝 -x) ----
    "U4": (0, -24, 90),
    "R10": (14.4, -32.2, 90), "C24": (16.0, -32.2, 90),
    "C32": (17.6, -32.2, 90), "C33": (19.2, -32.2, 90),
    "R32": (16, -15.2, 90),
    # ---- RTC (左上) ----
    "U7": (-38, 30, 0), "X1": (-30.5, 31, 0), "C6": (-30.5, 28.5, 90),
    "C7": (-30.5, 33.5, 90), "D2": (-32.2, 27, 90), "D3": (-34, 31, 90),
    "C5": (-27, 31, 0), "R5": (-27, 26.5, 90), "R6": (-27, 28.5, 90),
    # ---- NFC (左中) ----
    "U6": (-38, 16, 0), "C8": (-31, 13, 90), "C11": (-31, 15, 90),
    "C9": (-31, 17, 90), "C10": (-31, 19, 90), "ANT1": (-43.8, 16, 90),
    "Q8": (-34.5, 21.5, 0), "Q9": (-34.5, 25, 0), "R26": (-38, 22, 90),
    "R35": (-38, 25, 90),
    # ---- 软开机 + 降压 (左) ----
    "Q1": (-42, -6, 90), "Q2": (-42, -2.5, 90), "R27": (-38.5, -6, 90),
    "R9": (-38.5, -2.5, 90), "U2": (-42, 1.5, 90), "R13": (-38.5, 1.5, 90),
    "L1": (-42, 7, 90), "C1": (-36, 2.5, 0), "C2": (-36, 5, 0),
    "C3": (-36, 7.2, 0), "R11": (-33.5, 5.2, 90), "R12": (-33.5, 7.2, 90),
    "R3": (-33.5, 1.0, 90), "R4": (-33.5, 2.9, 90), "C4": (-36, 9.2, 0),
    # ---- 充电 (左下) ----
    "U1": (-33, -24, 0), "R24": (-28.5, -24, 90), "C30": (-28.5, -27, 90),
    "R14": (-37.5, -21, 90), "R15": (-37.5, -19, 90), "R16": (-37.5, -16.5, 90),
    "Q7": (-37.5, -14, 90), "R17": (-38.6, -22.3, 90), "R18": (-38.6, -20.3, 90),
    "R1": (-33.5, -30.2, 90), "R2": (-33.5, -32.1, 90), "C31": (-30.5, -32.5, 0),
    "D1": (-28, -33, 90),
    # ---- 音频 (右) ----
    "U3": (30, 12, 0), "U5": (30, 3, 0), "J2": (39.5, -2, 0),
    "C12": (26.4, 16.5, 90), "C13": (28.2, 16.5, 90), "C14": (30, 16.5, 90),
    "C15": (31.8, 16.5, 90), "C16": (33.6, 16.5, 90), "R7": (26.5, 19, 90),
    "C17": (28.3, 19, 90), "C18": (30.1, 19, 90), "C21": (26.2, -5.5, 0),
    "C22": (26.2, -3.3, 0), "C23": (26.2, -1.1, 0), "C19": (34.5, 11.5, 0),
    "C20": (34.5, 13.5, 0), "R30": (34, 9, 90), "R31": (41.5, -14.5, 90),
    # ---- 电源开关链 (右列) ----
    "R25": (41.5, 31, 90), "Q5": (41.5, 27.5, 0), "Q6": (41.5, 24, 0),
    "R36": (37.8, 24, 90), "Q3": (41.5, 20, 0), "Q4": (41.5, 16.5, 0),
    "R23": (37.8, 20, 90), "R8": (37.8, 16.5, 90),
    # ---- 侧按按钮 (右缘, 驱动杆 +x) ----
    "SW2": (40, 9, 0), "SW5": (40, -9, 0),
    # ---- 安装孔 ----
    "MH1": (-42.5, 38.5, 0), "MH2": (42.5, 38.5, 0),
    "MH3": (42.5, -38.5, 0), "MH4": (-42.5, -38.5, 0),
}


# ============================================================
#  PCB 自动布线器 (网格 0.25mm, 双层 A* + 内电层缝合孔)
# ============================================================
import heapq

GRID = 0.125
NXG, NYG = 729, 673           # x: -45.5 + i*0.125, y: -42.0 + j*0.125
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

# 网络线宽/线距 (mm); 未列出的信号网默认 (0.2, 0.152)
NET_SPEC = {
    "VBAT": (0.8, 0.25), "VBAT_SW": (0.8, 0.25), "SW_BUCK": (0.8, 0.25),
    "VBUS": (0.3, 0.2), "SW_EPD": (0.5, 0.2),
    "SPK_P": (0.5, 0.25), "SPK_N": (0.5, 0.25),
}
FINE_FP = ("QFN20", "FPC24F", "USBC16")   # 细间距封装: 网宽钳到 0.15
FPC_STUB_TY = 20.0      # P6: 桩尖延至开阔区, 每网私有列走廊直达, 梳口车道死锁根除
# P8 试验北缘逃逸, log19 证伪: 顶边走廊仅 2.4mm 高, 逃逸网互堵
# (VCOM/PREVGH 入口必败, 3V3_EPD 600k pops). P9 停用: 置空元组,
# find_entry 北缘分支与预扇出跳过逻辑保留但不触发, 全引脚回南梳口.
FPC_NORTH = ()
ASTAR_FRONTIER = None  # astar 失败时距 goal 最近已达格点 (ripup 依据)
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
            if net == "":
                net = "NC"         # 无网络名物理焊盘 -> 视作 NC 障碍
            nc = net == "NC"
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
            if not nc:             # NC 焊盘仅作障碍, 不成网
                net2pads.setdefault(net, []).append(pad)
    return allpads, net2pads

# 顶层本体障碍: 无 (连接器外壳/模块体下方走线靠阻焊绝缘, JLC 惯例;
# 本体障碍会覆盖焊盘逃逸通道, 故不设)
def body_obstacles():
    # 模块屏蔽罩下方允许走线 (常规做法); 天线禁布区由 KZ1/KZ2 保障
    return []

# 焊盘逃逸方向
def esc_dirs(pad):
    fp = pad["fp"]
    if fp == "USBC16":
        # 板边安装: 先沿板边, 再斜向板内, 最后向板内
        dx0, dy0 = -pad["icx"], -pad["icy"]
        if abs(dx0) >= abs(dy0):
            ux, ex = (1.0 if dx0 > 0 else -1.0), 0.0
            uy = 0.0
            ey = 1.0
        else:
            uy, ey = (1.0 if dy0 > 0 else -1.0), 0.0
            ux = 0.0
            ex = 1.0
        return [(ex, ey), (-ex, -ey),
                (0.707 * (ux + ex), 0.707 * (uy + ey)),
                (0.707 * (ux - ex), 0.707 * (uy - ey)),
                (ux, uy)]
    if fp == "FPC24F":
        return [(0.0, -1.0), (0.707, -0.707), (-0.707, -0.707),
                (0.707, 0.0), (-0.707, 0.0)]
    if fp == "WROOM1":
        dy = -1.0 if pad["cy"] < pad["icy"] else 1.0
        return [(0.0, dy), (0.707, dy), (-0.707, dy), (0.0, -dy),
                (1.0, 0.0), (-1.0, 0.0)]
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
    grow = w / 2.0 + clr + 0.02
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
        if p["net"] == net:
            continue               # 同网焊盘 (SMD/THT) 均可通行
        x1, y1 = p["cx"] - p["hw"] - grow, p["cy"] - p["hh"] - grow
        x2, y2 = p["cx"] + p["hw"] + grow, p["cy"] + p["hh"] + grow
        mark(g1, x1, y1, x2, y2)
        if p["thru"]:
            mark(g2, x1, y1, x2, y2)
    return g1, g2

def apply_placed(g, placed, w_cur, clr, net, glay=1):
    """已布线段/过孔叠加为障碍 (同网跳过). glay: 本栅格对应层 1顶/2底"""
    for (x1, y1, x2, y2, wl, lay, pnet) in placed:
        if lay != glay or pnet == net:
            continue
        r = wl / 2.0 + w_cur / 2.0 + clr + 0.05
        if x1 == x2 and y1 == y2:
            # 过孔(0.6盘) vs 走线: 审计规则 0.452+w/2, 搜格环必须 >= 该值
            # (原 0.525 允许 0.526 侧距 -> 审计 0.527 漏检振荡)
            r = max(r, 0.452 + w_cur / 2.0 + 0.05)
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
                if d2 < r * r - 1e-9:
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

def pt_clear(x, y, net, w, clr, allpads, placed):
    """精确点间隙检查 (对异网焊盘/禁布区/已布线)"""
    if abs(x) > 44.9 or abs(y) > 41.4:
        return False
    m = w / 2.0 + clr
    for r in (KZ1, KZ2, FPC_TAIL):
        if in_rect(x, y, r, m):
            return False
    for p in allpads:
        if p["net"] == net:
            continue
        if abs(x - p["cx"]) < p["hw"] + m and abs(y - p["cy"]) < p["hh"] + m:
            return False
    for (x1, y1, x2, y2, wl, lay, pnet) in placed:
        if lay == 2 or pnet == net:
            continue
        vx, vy = x2 - x1, y2 - y1
        L2 = vx * vx + vy * vy
        if L2 < 1e-12:
            d2 = (x - x1) ** 2 + (y - y1) ** 2
        else:
            t = max(0.0, min(1.0, ((x - x1) * vx + (y - y1) * vy) / L2))
            d2 = (x - x1 - t * vx) ** 2 + (y - y1 - t * vy) ** 2
        if d2 < (wl / 2.0 + m) ** 2:
            return False
    return True

def seg_pts_clear(x1, y1, x2, y2, net, w, clr, allpads, placed,
                  skip_d=0.0, bodies=None):
    """精确线段间隙检查 (0.05mm 采样).
    skip_d: 起点附近位于自身焊盘铜内的采样长度, 无需对异网检查"""
    L = ((x2 - x1) ** 2 + (y2 - y1) ** 2) ** 0.5
    n = max(2, int(L / 0.05))
    for k in range(n + 1):
        d = k * L / n
        if d < skip_d:
            continue
        x, y = x1 + (x2 - x1) * k / n, y1 + (y2 - y1) * k / n
        if not pt_clear(x, y, net, w, clr, allpads, placed):
            return False
        if d < skip_d + 0.9:
            continue     # 自身焊盘出口 ~0.9mm 允许在本体边缘下方穿出
        for b in (bodies or ()):
            if in_rect(x, y, b, w / 2.0 + 0.15):
                return False
    return True

def find_entry(pad, net, w, clr, allpads, placed, bodies, g1=None, g2=None,
              vmap=None):
    """SMD 焊盘逃逸: FPC 走桩末扫描, 其余环形 BFS (可 L 形绕出密脚区)"""
    from collections import deque
    cx, cy = pad["cx"], pad["cy"]
    t_own = max(pad["hw"], pad["hh"]) + 0.05
    if pad["fp"] == "FPC24F" and int(pad["pin"]) in FPC_NORTH:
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
        max_d = min_d + 1.75
        tried = set()
        for step in range(1, int(max_d / 0.05) + 2):
            d = step * 0.05
            if d < min_d:
                continue
            if d > max_d:
                break
            x, y = cx, cy - d
            if abs(y) > 41.4:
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
    if pad["fp"] in ("WROOM1", "QFN20"):
        # 狗骨扇出: 沿外向轴就近找底层自由格, 立即过孔落底层走主干道
        def dog_scan():
            rx, ry, _ra = PCB_POS[pad["ref"]]
            ox, oy = cx - rx, cy - ry
            if pad["fp"] == "WROOM1":
                # 边缘焊盘沿封装边缘法向逃逸: 径向(max|ox|,|oy|)会把
                # U4 南缘 pin18-21 拐向东侧封锁区 (VBAT_SW 竖干线/R10/
                # 3V3 缝合孔), 南向则落在自家焊盘阴影内 (NCS/NDC 已验证)
                lx = -1 if int(pad["pin"]) <= 21 else 1
                ox, oy = _rot(lx, 0, _ra)
            ax = 1 if abs(ox) >= abs(oy) else 0
            ay = 0 if ax else 1
            sx = 1 if ox >= 0 else -1
            sy = 1 if oy >= 0 else -1
            i0, j0 = gix(cx), giy(cy)
            for d in range(2, 30):
                for k in (0, -1, 1, -2, 2, -3, 3, -4, 4):
                    ci = i0 + sx * ax * d + (k if ax == 0 else 0)
                    cj = j0 + sy * ay * d + (k if ay == 0 else 0)
                    if not (0 <= ci < NXG and 0 <= cj < NYG):
                        continue
                    if g2[ci * NYG + cj]:
                        continue
                    if vmap is not None and vmap[ci * NYG + cj]:
                        continue    # 过孔落点间隙不足
                    gx, gy = cellx(ci), celly(cj)
                    if seg_pts_clear(cx, cy, gx, gy, net, w, clr, allpads,
                                     placed, skip_d=t_own, bodies=bodies):
                        return (gx, gy)
            return None
        e = dog_scan()
        if e is not None:
            return (e[0], e[1], pad["fp"] == "WROOM1")
        # 狗骨锥被截断 -> 继续走通用环形 BFS
    # 通用 SMD: 焊盘矩形外环自由格点 BFS 逃逸
    px1, px2 = cx - pad["hw"], cx + pad["hw"]
    py1, py2 = cy - pad["hh"], cy + pad["hh"]
    i1, i2 = max(0, gix(px1 - 0.55)), min(NXG - 1, gix(px2 + 0.55))
    j1, j2 = max(0, giy(py1 - 0.55)), min(NYG - 1, giy(py2 + 0.55))
    ring = []
    for i in range(i1, i2 + 1):
        base = i * NYG
        for j in range(j1, j2 + 1):
            if px1 <= cellx(i) <= px2 and py1 <= celly(j) <= py2:
                continue
            if g1[base + j]:
                continue    # 入口是 L1 语义: 仅要求顶层自由 (L2 被占不致盲)
            ring.append(base + j)
    if not ring:
        return None
    dist = dict.fromkeys(ring, 0)
    dq = deque(ring)
    moves8 = ((1, 0), (-1, 0), (0, 1), (0, -1),
              (1, 1), (1, -1), (-1, 1), (-1, -1))
    while dq:
        c = dq.popleft()
        i, j = c // NYG, c % NYG
        d = dist[c]
        if d >= 4:
            gx, gy = cellx(i), celly(j)
            if px1 <= gx <= px2 and py1 <= gy <= py2:
                continue    # 焊盘矩形内格点=自身铜面口袋 (USB1.3 CC1 病灶)
            if seg_pts_clear(cx, cy, gx, gy, net, w, clr, allpads, placed,
                             skip_d=t_own, bodies=bodies):
                # WROOM1 astar 强制底层起步(slay=2): 入口必须 L2 可行且可落
                # 0.6 过孔, 否则 heap 空 pops=0 死局 (U4.3 EN 曾被 U4.2 压死)
                if pad["fp"] == "WROOM1":
                    if g2 is not None and g2[c]:
                        continue
                    if vmap is not None and vmap[c]:
                        continue
                return (gx, gy, False)
        if d >= 28:
            continue
        for di, dj in moves8:
            ni, nj = i + di, j + dj
            if not (0 <= ni < NXG and 0 <= nj < NYG):
                continue
            c2 = ni * NYG + nj
            if c2 in dist or g1[c2]:
                continue
            dist[c2] = d + 1
            dq.append(c2)
    # 狗骨兜底: 顶层口袋全封时, 就近找底层自由格落过孔逃逸
    if g2 is not None:
        i0, j0 = gix(cx), giy(cy)
        for d in range(2, 12):
            for (ux, uy) in ((0, -1), (0, 1), (-1, 0), (1, 0)):
                ci, cj = i0 + ux * d, j0 + uy * d
                if not (0 <= ci < NXG and 0 <= cj < NYG):
                    continue
                if g2[ci * NYG + cj]:
                    continue
                if vmap is not None and vmap[ci * NYG + cj]:
                    continue    # 过孔盘 (0.6) 双层间隙校验
                gx, gy = cellx(ci), celly(cj)
                if seg_pts_clear(cx, cy, gx, gy, net, w, clr, allpads,
                                 placed, skip_d=t_own, bodies=bodies):
                    return (gx, gy, True)
    return None


# 曼哈顿布线纪律: L1 横向廉价, L4 纵向廉价 (正交化减少封锁墙)
C_AX = 0.125          # 顺轴步进代价
C_OFF = 0.375         # 逆轴步进代价 (C_AX * 3)
C_DIAG = 0.575        # 对角 (双轴 + 抑制)
VIA_COST = 12.0       # 换层代价
HW = 3.0               # 加权 A*: 剪枝系数 (路径轻微次优换取速度)
ASTAR_MOVES = ((1, 0), (-1, 0), (0, 1), (0, -1),
               (1, 1), (1, -1), (-1, 1), (-1, -1))

def astar(g1, g2, start, goal, allow=None, dbg=None, pen=None, net=None,
          slay=0, hist=None, vmask=None, glay=None):
    global ASTAR_FRONTIER
    """start/goal=(i,j). 返回路径 [(x,y,layer)] 或 None; allow 格点视为可通行.
    pen: {cellidx: [(net, cost), ...]} 静态拥塞惩罚 (异网焊盘场)
    slay: 0=自动双层起点, 2=强制底层起点 (狗骨扇出)
    hist: {cellidx: cost} PathFinder 历史拥塞, 失败区加价促成协商绕行"""
    allow = allow or frozenset()
    h0 = HW * 0.125 * ((start[0] - goal[0]) ** 2 + (start[1] - goal[1]) ** 2) ** 0.5
    heap = []
    best = {}
    came = {}
    if slay != 2:
        best[(start[0], start[1], 0)] = 0.0
        heapq.heappush(heap, (h0, 0.0, start[0], start[1], 0))
    if slay != 1 and not g2[start[0] * NYG + start[1]] and not (
            vmask is not None and vmask[start[0] * NYG + start[1]]):
        # 自动模式: L1 起点被占时允许自 L2 出发 (入口处补过孔)
        best[(start[0], start[1], 1)] = VIA_COST
        heapq.heappush(heap, (h0 + VIA_COST, VIA_COST, start[0], start[1], 1))
    pops = 0
    besth = (h0, start)
    while heap:
        f, cost, i, j, l = heapq.heappop(heap)
        if (i, j) == goal:
            # glay=1: 目标过孔结构性非法(如 FPC 梳口 0.5 列距), 仅收 L1
            if l == 0 or (glay is None and
                          (vmask is None or not vmask[i * NYG + j])):
                path = [(i, j, l)]
                while (i, j, l) in came:
                    i, j, l = came[(i, j, l)]
                    path.append((i, j, l))
                path.reverse()
                return [(cellx(a), celly(b), c + 1) for (a, b, c) in path]
            continue    # 底层抵达但目标格过孔落点非法 -> 继续搜顶层抵达
        pops += 1
        if pops > (600000 if glay is not None else 300000):
            if dbg:
                print("    [astar %s] pops 超限 %d" % (dbg, pops))
            ASTAR_FRONTIER = besth[1]
            return None
        if best.get((i, j, l), 1e18) < cost - 1e-9:
            continue
        for (di, dj) in ASTAR_MOVES:
            ni, nj = i + di, j + dj
            if not (0 <= ni < NXG and 0 <= nj < NYG):
                continue
            grid = g1 if l == 0 else g2
            if grid[ni * NYG + nj] and (ni, nj, l) not in allow:
                continue
            if di and dj:
                mc = C_DIAG
            elif l == 0:
                mc = C_AX if di else C_OFF
            else:
                mc = C_OFF if di else C_AX
            if pen is not None:
                lst = pen.get(ni * NYG + nj)
                if lst:
                    for (pn_, wgt) in lst:
                        if pn_ != net:
                            mc += wgt
            if hist is not None:
                hv = hist.get(ni * NYG + nj)
                if hv:
                    mc += hv
            nc = cost + mc
            key = (ni, nj, l)
            if nc < best.get(key, 1e18) - 1e-9:
                best[key] = nc
                came[key] = (i, j, l)
                h = HW * 0.125 * ((ni - goal[0]) ** 2 + (nj - goal[1]) ** 2) ** 0.5
                if h < besth[0]:
                    besth = (h, (ni, nj))
                heapq.heappush(heap, (nc + h, nc, ni, nj, l))
        # 换层 (过孔): 过孔 0.6 盘双层存在, 须过孔掩膜间隙校验
        other = g1 if l == 1 else g2
        if not other[i * NYG + j] and not (
                vmask is not None and vmask[i * NYG + j]):
            nc = cost + VIA_COST
            key = (i, j, 1 - l)
            if nc < best.get(key, 1e18) - 1e-9:
                best[key] = nc
                came[key] = (i, j, l)
                heapq.heappush(heap, (nc + HW * 0.125 * ((i - goal[0]) ** 2 + (j - goal[1]) ** 2) ** 0.5,
                                      nc, i, j, 1 - l))
    ASTAR_FRONTIER = besth[1]
    if dbg:
        print("    [astar %s] 不可达 (pops=%d, start=%s goal=%s L1goal=%s L4goal=%s)"
              % (dbg, pops, start, goal,
                 g1[goal[0] * NYG + goal[1]], g2[goal[0] * NYG + goal[1]]))
    return None

def los_clear(x1, y1, x2, y2, g):
    """格点线视检查: 采样 0.0625mm"""
    n = max(1, int(((x2 - x1) ** 2 + (y2 - y1) ** 2) ** 0.5 / 0.0625))
    for k in range(n + 1):
        t = k / n
        i = gix(x1 + (x2 - x1) * t)
        j = giy(y1 + (y2 - y1) * t)
        if not (0 <= i < NXG and 0 <= j < NYG):
            return False
        if g[i * NYG + j]:
            return False
    return True

def smooth_path(path, g1, g2):
    """拉直路径 (同层 line-of-sight 跳线)"""
    if len(path) <= 2:
        return path
    out = [path[0]]
    i = 0
    while i < len(path) - 1:
        li = path[i][2]
        g = g1 if li == 1 else g2
        j_hi = i + 1
        for j in range(len(path) - 1, i + 1, -1):
            if path[j][2] != li:
                continue
            if los_clear(path[i][0], path[i][1], path[j][0], path[j][1], g):
                j_hi = j
                break
        out.append(path[j_hi])
        i = j_hi
    return out

def net_via_viol(net, placed, allpads):
    """本网过孔 vs 其他网铜 (双层走线/过孔/焊盘) 违例扫描
    过孔盘 0.6: 过孔-走线 0.452+w/2, 过孔-过孔 0.752, 过孔-焊盘 hw+0.452"""
    bad = []
    for (x1, y1, x2, y2, wl, lay, pnet) in placed:
        if pnet != net or x1 != x2 or y1 != y2:
            continue
        vx, vy = x1, y1
        hit = False
        for p in allpads:
            if p["net"] == net:
                continue
            if (abs(vx - p["cx"]) < p["hw"] + 0.452 and
                    abs(vy - p["cy"]) < p["hh"] + 0.452):
                bad.append((vx, vy, "pad %s.%s" % (p["ref"], p["pin"]), 0.0))
                hit = True
                break
        if hit:
            continue
        for (ox1, oy1, ox2, oy2, owl, olay, opnet) in placed:
            if opnet == net:
                continue
            L2 = (ox2 - ox1) ** 2 + (oy2 - oy1) ** 2
            if L2 < 1e-12:
                d = ((vx - ox1) ** 2 + (vy - oy1) ** 2) ** 0.5
                m = 0.752
            else:
                t = max(0.0, min(1.0, ((vx - ox1) * (ox2 - ox1) +
                                      (vy - oy1) * (oy2 - oy1)) / L2))
                d = ((vx - (ox1 + t * (ox2 - ox1))) ** 2 +
                     (vy - (oy1 + t * (oy2 - oy1))) ** 2) ** 0.5
                m = 0.452 + owl / 2.0
            if d < m:
                bad.append((vx, vy, opnet, d))
                break
    return bad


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
            placed.append((x1, y1, x1, y1, 0.6, 1, net))
            placed.append((x1, y1, x1, y1, 0.6, 2, net))
            continue
        out_lines.append((net, l1, x1, y1, x2, y2, w))
        placed.append((x1, y1, x2, y2, w, l1, net))

def stitch_vias(net, pads, g1, g2, allpads, bodies, out_lines, out_vias,
                placed, clr, reserved=()):
    """GND/3V3 SMD 焊盘: 短 stub + 缝合过孔到内电层"""
    okc, failc = 0, 0
    for pad in pads:
        if pad["thru"]:
            continue                    # THT 直通内电层
        w = 0.2
        cx, cy = pad["cx"], pad["cy"]
        placed_ok = False
        for (dx, dy) in esc_dirs(pad):
            for d in (0.9, 1.15, 1.4, 1.7, 2.1, 2.6, 3.2, 4.0, 5.0, 6.5):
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
                vr = 0.46
                bad = False
                for p2 in allpads:
                    if p2["net"] == net:
                        continue
                    if abs(p2["cx"] - x) < p2["hw"] + vr and abs(p2["cy"] - y) < p2["hh"] + vr:
                        bad = True
                        break
                if bad:
                    continue
                # 不得落入其他焊盘的逃逸走廊 (射线 2.5mm, 预留 0.5)
                bad = False
                for p2 in allpads:
                    if p2 is pad or p2["thru"]:
                        continue
                    if p2["net"] in PLANE_NETS and p2["net"] != net:
                        continue   # GND 孔不必避让 GND 走廊(铺铜兜底)
                    if abs(p2["cx"] - x) > 4.0 or abs(p2["cy"] - y) > 4.0:
                        continue
                    for (dx2, dy2) in esc_dirs(p2)[:3]:
                        ex2 = p2["cx"] + dx2 * 2.5
                        ey2 = p2["cy"] + dy2 * 2.5
                        vx, vy = ex2 - p2["cx"], ey2 - p2["cy"]
                        t = max(0.0, min(1.0, ((x - p2["cx"]) * vx +
                                               (y - p2["cy"]) * vy) / (vx * vx + vy * vy)))
                        d2 = (x - p2["cx"] - t * vx) ** 2 + (y - p2["cy"] - t * vy) ** 2
                        if d2 < 0.5 ** 2:
                            bad = True
                            break
                    if bad:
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
                # stub 精确间隙检查 (同网不检查); 起点 t_own 内在自身铜内
                t_own = pad["hw"] * abs(dx) + pad["hh"] * abs(dy)
                if not seg_pts_clear(cx, cy, x, y, net, 0.2, clr, allpads,
                                     list(placed) + list(reserved),
                                     skip_d=t_own, bodies=bodies):
                    continue
                # 过孔盘占位检查 (过孔穿两层: 所有层已布线均需避让)
                clash = False
                for (px1, py1, px2, py2, wl, lay, pnet) in list(placed) + list(reserved):
                    if pnet == net:
                        continue
                    r = 0.752 if (px1 == px2 and py1 == py2) \
                        else wl / 2.0 + 0.452
                    vx, vy = px2 - px1, py2 - py1
                    L2 = vx * vx + vy * vy
                    if L2 < 1e-12:
                        d2 = (x - px1) ** 2 + (y - py1) ** 2
                    else:
                        t = max(0.0, min(1.0, ((x - px1) * vx + (y - py1) * vy) / L2))
                        d2 = (x - px1 - t * vx) ** 2 + (y - py1 - t * vy) ** 2
                    if d2 < r * r - 1e-9:
                        clash = True
                        break
                if clash:
                    continue
                out_lines.append((net, 1, cx, cy, x, y, w))
                out_vias.append((net, x, y))
                placed.append((cx, cy, x, y, w, 1, net))
                placed.append((x, y, x, y, 0.6, 1, net))
                placed.append((x, y, x, y, 0.6, 2, net))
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

VFORBID = {}      # 审计违例格禁行表 {net: set(cellidx)}: 强制重试换路


def route_all():
    allpads, net2pads = build_pads()
    bodies = body_obstacles()
    # 静态拥塞图: 异网焊盘场邻域附加代价 -> 引导长线绕开密集焊盘区
    PEN = {}      # 已停用: PEN 软避让会让长线 pops 爆炸 (栅格已硬性隔离焊盘)
    HIST = {}
    for p in allpads:
        R = 0.9 + max(p["hw"], p["hh"])
        i1, i2 = max(0, gix(p["cx"] - R)), min(NXG - 1, gix(p["cx"] + R))
        j1, j2 = max(0, giy(p["cy"] - R)), min(NYG - 1, giy(p["cy"] + R))
        for ii in range(i1, i2 + 1):
            for jj in range(j1, j2 + 1):
                d = ((cellx(ii) - p["cx"]) ** 2 +
                     (celly(jj) - p["cy"]) ** 2) ** 0.5
                if d < R:
                    PEN.setdefault(ii * NYG + jj, []).append(
                        (p["net"], 0.5 * (R - d) / R))
    FAILDUMPS = []
    out_lines = []   # (net, layerId 1/2, x1,y1,x2,y2, w)
    out_vias = []    # (net, x, y)
    placed = []       # (x1,y1,x2,y2,w,layer 1/2)
    # P8: 清除 log14 时代的梳区遗留预置铜 (每列预留段 / RESE_N 通道 / NRES 走廊).
    # 预置铜是静态障碍: 不参与路由谈判, rip 不清, keepout 不管. P6 桩尖下移到
    # y=19.75 后, NRES 西行街 (y=27.5) 横切全部扫描线, 是 log17/18 逃逸失败真凶;
    # 每列预留段 (28.25..31.7) 同样毒化梳区. 东行网已改走北缘高速 (FPC_NORTH),
    # 梳区完全交给 P7 keepout + 预扇出桩, 不再需要任何预置铜.
    RESERVED = []
    # U3 扇出走廊: 0.4mm 间距引脚平行逃逸互封 (AC_N 东逃封死 DACVREF 等),
    # 为每引脚预留垂直/水平错开走廊, 保证逃逸; 走廊后由谈判完成路由
    U3_FAN = [
        # 右缘东逃 (错开长度)
        (31.32, 11.2, 32.0, 11.2, "AVDD_3V3"),
        (31.32, 11.6, 32.3, 11.6, "AC_P"),
        (31.32, 12.0, 32.6, 12.0, "AC_N"),
        (31.32, 12.4, 32.9, 12.4, "DACVREF"),
        (31.32, 12.8, 32.6, 12.8, "ADCVREF"),
        # 底缘南逃
        (29.2, 13.32, 29.2, 13.9, "3V3"),
        (30.0, 13.32, 30.0, 14.5, "MIC_P"),
        (30.4, 13.32, 30.4, 14.9, "MIC_N"),
        (30.8, 13.32, 30.8, 15.7, "VMID"),
        # 顶缘北逃
        (29.2, 10.68, 29.2, 10.0, "I2S_SCLK"),
        (29.6, 10.68, 29.6, 9.6, "I2S_ASDOUT"),
        (30.0, 10.68, 30.0, 9.2, "I2S_LRCK"),
        (30.4, 10.68, 30.4, 8.8, "I2S_DSDIN"),
        # 左缘西逃
        (28.68, 12.4, 27.9, 12.4, "I2S_MCLK"),
        (28.68, 12.0, 27.5, 12.0, "AVDD_3V3"),
        (28.68, 11.6, 27.1, 11.6, "AVDD_3V3"),
    ]
    for (ax, ay, bx, by, nname) in U3_FAN:
        RESERVED.append((ax, ay, bx, by, 0.15, 1, nname))
    # USB1 (Type-C) 双排预扇出道: 0.5mm 焊距下 L1 夹缝仅容一线, CC1 斜线/
    # CC2 zigzag 曾越道封死 VBUS/DP/DN 逃逸 (log34 迭代16 病灶). 每引脚
    # 一条专属东行道, 入 RESERVED (rip 不清, 不输出, 同网可通行)
    for (_bx, _by, _ex, _n) in (
            (-44.82, -23.00, -43.30, "VBUS"),
            (-44.82, -23.50, -43.30, "USB_CC1"),
            (-44.82, -24.00, -43.30, "USB_DP_RAW"),
            (-44.82, -24.50, -43.30, "USB_DN_RAW"),
            (-44.82, -25.50, -43.30, "VBUS"),
            (-42.18, -22.75, -41.00, "VBUS"),
            (-42.18, -23.25, -41.00, "USB_CC2"),
            (-42.18, -23.75, -41.00, "USB_DP_RAW"),
            (-42.18, -24.25, -41.00, "USB_DN_RAW"),
            (-42.18, -25.25, -41.00, "VBUS")):
        RESERVED.append((_bx, _by, _ex, _by, 0.15, 1, _n))
    def obs():
        return placed + RESERVED
    # FPC 尾部走廊专属: 非尾部网禁入 (防异网横穿封死梳口, 梳内过孔全非法)
    TAIL_NETS = set(p["net"] for p in allpads
                    if p["ref"] == "FPC1" and p["net"] not in (None, "NC"))
    def tail_keepout(g, net):
        # P7: 梳区私有列走廊. 梳区 (x±7) 对所有网禁行; 尾网仅豁免自有列
        # x±0.36 (逃逸必经). 北向目标 (R22/Q10) 绕行梳外, 杜绝任何走线
        # 横贯梳区挡别网扫描线.
        # P9: 禁带底边 19.5 -> 17.0: 列走廊纵深 +2.5mm, 一切水平穿越
        # 被压到 y<17 开阔区, 车道错层空间 1.75mm -> 3mm+开阔场,
        # 根治 log18 梳口 (y18..19.4) 7 东行网互封扫描线的死局.
        if net == "GND":
            lo, hi = 27.3, 30.2
        else:
            lo, hi = 17.0, 38.5
        cols = ([p["cx"] for p in allpads
                 if p["ref"] == "FPC1" and p["net"] == net and
                 not p["thru"]]
                if (net in TAIL_NETS and net != "GND") else [])
        for ii in range(gix(-7.0), gix(7.0) + 1):
            if any(abs(cellx(ii) - c) <= 0.36 for c in cols):
                continue
            base = ii * NYG
            for jj in range(giy(lo), giy(hi) + 1):
                g[base + jj] = 1
    # U4 南缘逃逸条带专属: 仅 EPD 网可用. VBAT_SW x=13 竖干线曾封死
    # pin18-21 全部狗骨逃逸格 (含过孔掩膜环), 条带永久保护南向逃逸.
    U4_ESC_NETS = {"EPD_NDC", "EPD_NCS", "EPD_SCK", "EPD_SDA"}
    def u4_strip_keepout(g, net):
        if net in U4_ESC_NETS:
            return
        for ii in range(gix(8.4), gix(13.5) + 1):
            base = ii * NYG
            for jj in range(giy(-32.6), giy(-31.0) + 1):
                g[base + jj] = 1
    # ---- 1. 信号/电源网 (先布, 缝合孔后放以免挡逃逸走廊) ----
    nets = [n for n in net2pads if n not in PLANE_NETS]
    def order_key(n):
        fine = any(p["fp"] in FINE_FP for p in net2pads[n])
        w, clr = NET_SPEC.get(n, (0.2, 0.152))
        return (0 if fine else 1, -w, -len(net2pads[n]), n)
    nets.sort(key=order_key)
    # FPC24F 预扇出: 每个焊盘向南平行短桩, 预留各自通道, 防止串行阻塞
    for pad in allpads:
        if pad["fp"] != "FPC24F" or pad["thru"]:
            continue
        if pad["net"] not in net2pads or pad["net"] == "NC":
            continue
        if pad["net"] in PLANE_NETS or int(pad["pin"]) in FPC_NORTH:
            continue    # GND 靠铺铜+缝合; 北缘引脚不占梳齿
        cx, cy = pad["cx"], pad["cy"]
        ty = FPC_STUB_TY
        if not seg_pts_clear(cx, cy, cx, ty, pad["net"], 0.15, 0.1,
                             allpads, obs(), skip_d=pad["hh"], bodies=bodies):
            ty = celly(giy(cy - 2.3))     # 回退: 短桩
        placed.append((cx, cy, cx, ty, 0.15, 1, pad["net"]))
    stats = {}
    # 3V3 预缝合: 此刻障碍最少, 保证全部连通 (小过孔不碍后续信号逃逸)
    g1, g2 = build_grid("3V3", 0.3, 0.15, allpads, bodies)
    tail_keepout(g1, "3V3")
    tail_keepout(g2, "3V3")
    u4_strip_keepout(g1, "3V3")
    u4_strip_keepout(g2, "3V3")
    okc, failc = stitch_vias("3V3", net2pads["3V3"], g1, g2, allpads,
                             bodies, out_lines, out_vias, placed, 0.15,
                             reserved=RESERVED)
    stats["3V3"] = (okc, failc)
    print("3V3 预缝合: %d ok / %d 失败" % (okc, failc))
    import math

    def rip_net(k):
        """拆除网络 k 的全部走线/过孔 (含预留桩)"""
        placed[:] = [s for s in placed if s[6] != k]
        out_lines[:] = [l for l in out_lines if l[0] != k]
        out_vias[:] = [v for v in out_vias if v[0] != k]

    def seg_pt_dist(px, py, s):
        x1, y1, x2, y2 = s[0], s[1], s[2], s[3]
        vx, vy = x2 - x1, y2 - y1
        L2 = vx * vx + vy * vy
        if L2 < 1e-12:
            return ((px - x1) ** 2 + (py - y1) ** 2) ** 0.5
        t = max(0.0, min(1.0, ((px - x1) * vx + (py - y1) * vy) / L2))
        return ((px - x1 - t * vx) ** 2 + (py - y1 - t * vy) ** 2) ** 0.5

    def find_blockers(fail_pts, me):
        """失败点 0.8mm 内的异网走线 (最近 3 个) -> 待拆除"""
        cand = {}
        for (px, py) in fail_pts:
            for s in placed:
                pn = s[6]
                if pn == me or pn in PLANE_NETS:
                    continue
                d = seg_pt_dist(px, py, s)
                if d < 1.0 and d < cand.get(pn, 9):
                    cand[pn] = d
        return [n for n, _ in sorted(cand.items(), key=lambda kv: kv[1])[:3]]

    def bump(x, y, r=2, wgt=0.6):
        """PathFinder: 失败热点附近历史拥塞加价 (轻量, 上限防病态)
        尾部专属走廊 (tail_keepout 区) 豁免: 尾部网必经, 加价只伤自身"""
        for ii in range(max(0, gix(x - r)), min(NXG - 1, gix(x + r)) + 1):
            for jj in range(max(0, giy(y - r)), min(NYG - 1, giy(y + r)) + 1):
                c = ii * NYG + jj
                if -7.0 <= cellx(ii) <= 7.0 and \
                   17.0 <= celly(jj) <= 38.5:
                    continue
                HIST[c] = min(HIST.get(c, 0.0) + wgt, 2.0)

    def route_net(net):
        """布一个网 (角度链). 返回 (全部成功?, 失败点列表)"""
        rip_net(net)                    # 清本网遗留, 防重试重复发射
        pads = net2pads[net]
        w, clr = NET_SPEC.get(net, (0.2, 0.152))
        if any(p["fp"] in FINE_FP for p in pads):
            w, clr = min(w, 0.15), 0.1
        g1, g2 = build_grid(net, w, clr, allpads, bodies)
        tail_keepout(g1, net)
        tail_keepout(g2, net)
        u4_strip_keepout(g1, net)
        u4_strip_keepout(g2, net)
        apply_placed(g1, obs(), w, clr, net, 1)
        apply_placed(g2, obs(), w, clr, net, 2)
        # 过孔掩膜: 0.6 盘双层间隙 (焊盘/禁布/板边/双层走线/异网过孔)
        v1, v2 = build_grid(net, 0.6, 0.152, allpads, bodies)
        vmap = bytearray(len(v1))
        for k in range(len(v1)):
            if v1[k] or v2[k]:
                vmap[k] = 1
        apply_placed(vmap, obs(), 0.6, 0.152, net, 1)
        apply_placed(vmap, obs(), 0.6, 0.152, net, 2)
        u4_strip_keepout(vmap, net)
        # P10': 禁带内禁孔, 仅豁免本网梳齿列心槽位三格. log21 破案:
        # 嘴区唯一进出 = L2 走廊 (y16.6..17 L1 车道墙 + 梳区全宽禁
        # 行), glay=1 要求 L1 入口, P10 连列心也禁 => 走廊无孔可换层
        # = 结构性密封 (SCK 600k pops 爆炸 / VSL L1 口袋 875 格).
        # 列心过孔距邻列扫描线 0.5, 距邻列入口(y19.75) >= 0.625, 均
        # 在 0.577 审计环外; 相邻列槽位错开 >= 0.75, 过孔封锁环互不
        # 叠加, 绕行侧格恒存在. 列心 y>19.5 与 ±0.25 走廊格 (log20
        # 元凶位, 距邻列 0.25 < 0.4) 维持全禁.
        # 全局列排序 rank 定槽: 相邻 0.5 列槽位差 >= 0.75, 同槽列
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
        for _vi in range(gix(-7.0), gix(7.0) + 1):
            _vb = _vi * NYG
            _sy = _slots.get(round(cellx(_vi), 2))
            for _vj in range(giy(17.0), giy(38.5) + 1):
                if _sy is not None and abs(_vj - giy(_sy)) <= 1:
                    continue
                vmap[_vb + _vj] = 1
        for _c in VFORBID.get(net, ()):
            vmap[_c] = 1
        entries = []
        for pad in pads:
            if pad["thru"]:
                entries.append((pad, (gix(pad["cx"]), giy(pad["cy"])), None))
            else:
                e = find_entry(pad, net, w, clr, allpads, obs(), bodies,
                               g1, g2, vmap)
                entries.append((pad, (gix(e[0]), giy(e[1])) if e else None, e))
        fail_pts = []
        bump_pts = []
        for (p, c, _) in entries:
            if c is not None:
                continue
            fail_pts.append((p["cx"], p["cy"]))
            bump_pts.append((p["cx"], p["cy"]))
            if not p["thru"]:
                for (ux, uy) in ((1, 0), (-1, 0), (0, 1), (0, -1),
                                 (0.71, 0.71), (0.71, -0.71),
                                 (-0.71, 0.71), (-0.71, -0.71)):
                    fail_pts.append((p["cx"] + ux * 0.65, p["cy"] + uy * 0.65))
            if p["fp"] == "FPC24F" and int(p["pin"]) not in FPC_NORTH:
                fail_pts.append((p["cx"], FPC_STUB_TY - 0.3))
        if fail_pts:
            print("  [逃逸失败] %s: %s" %
                  (net, ",".join("%s.%s" % (p["ref"], p["pin"])
                                 for (p, c, _) in entries if c is None)))
            FAILDUMPS.append((net, [(p["ref"], p["pin"]) for (p, c, _) in
                                    entries if c is None], list(placed)))
            for (fx, fy) in bump_pts:
                bump(fx, fy, r=1.5, wgt=0.8)
        idxs = [k for k in range(len(pads)) if entries[k][1] is not None]
        if len(idxs) < 2:
            return False, fail_pts
        # 环形焊盘链: 按绕质心夹角顺访, 减少环上折返
        cx0 = sum(pads[k]["cx"] for k in idxs) / len(idxs)
        cy0 = sum(pads[k]["cy"] for k in idxs) / len(idxs)
        def ang(k):
            return math.atan2(pads[k]["cy"] - cy0, pads[k]["cx"] - cx0)
        tht = [k for k in idxs if pads[k]["thru"]]
        if tht:
            a0 = ang(tht[0])
        else:
            a0 = ang(max(idxs, key=lambda k: (pads[k]["cx"] - cx0) ** 2 +
                         (pads[k]["cy"] - cy0) ** 2))
        idxs.sort(key=lambda k: (ang(k) - a0) % (2 * math.pi))
        ok = not fail_pts    # 逃逸失败即网失败: 假收敛会漏焊盘连接
        for a, b in zip(idxs, idxs[1:]):
            si, sj = entries[a][1]
            gi, gj = entries[b][1]
            ea = entries[a][2]
            slay = 2 if (pads[a]["fp"] == "WROOM1" or
                         (ea is not None and ea[2])) else 0
            gb = 1 if pads[b]["fp"] == "FPC24F" else None
            path = astar(g1, g2, (si, sj), (gi, gj), dbg=net,
                         net=net, slay=slay, hist=HIST, vmask=vmap, glay=gb)
            if path is None:
                # HIST 兜底: 几何可达必须布通 (谈判交给迭代/拆线/审计)
                path = astar(g1, g2, (si, sj), (gi, gj), net=net,
                             slay=slay, hist=None, vmask=vmap, glay=gb)
            if path is not None:
                path = smooth_path(path, g1, g2)
            if path is None:
                print("  [布线失败] %s: %s.%s -> %s.%s" %
                      (net, pads[a]["ref"], pads[a]["pin"],
                       pads[b]["ref"], pads[b]["pin"]))
                fail_pts += [(cellx(si), celly(sj)), (cellx(gi), celly(gj))]
                if ASTAR_FRONTIER is not None:
                    fail_pts.append((cellx(ASTAR_FRONTIER[0]),
                                     celly(ASTAR_FRONTIER[1])))
                FAILDUMPS.append((net, (si, sj), (gi, gj), list(placed)))
                if ASTAR_FRONTIER is not None:
                    bump(cellx(ASTAR_FRONTIER[0]),
                         celly(ASTAR_FRONTIER[1]), r=1.2)
                ok = False
                continue
            # 首尾接焊盘中心 (路径若自 L4 起/终, 补 L1 逃逸线+过孔)
            full = [(pads[a]["cx"], pads[a]["cy"], 1)]
            if path[0][2] == 2:
                full.append((path[0][0], path[0][1], 1))
            full += path
            if path[-1][2] == 2:
                full.append((path[-1][0], path[-1][1], 1))
            full.append((pads[b]["cx"], pads[b]["cy"],
                         path[-1][2] if path[-1][2] == 1 else 1))
            path_to_segments(full, w, net, out_lines, out_vias, placed, clr)
        if ok:
            badv = net_via_viol(net, placed, allpads)
            if badv:
                for (vx, vy) in ((b[0], b[1]) for b in badv):
                    bump(vx, vy, r=1.5, wgt=0.8)
                _fs = VFORBID.setdefault(net, set())
                _fs.update(gix(b[0]) * NYG + giy(b[1]) for b in badv)
                if len(_fs) > 80:
                    VFORBID[net] = set(sorted(_fs)[-80:])
                print("  [过孔违例] %s: %s" %
                      (net, "; ".join("(%.2f,%.2f)<%.3f %s" %
                        (b[0], b[1], b[3], b[2]) for b in badv)))
                rip_net(net)
                ok = False
                fail_pts += [(b[0], b[1]) for b in badv]
            else:
                VFORBID.pop(net, None)
        return ok, fail_pts

    MAX_ITER = 16
    def net_span(n):
        ps = net2pads[n]
        xs = [q["cx"] for q in ps]
        ys = [q["cy"] for q in ps]
        return ((max(xs) - min(xs)) ** 2 + (max(ys) - min(ys)) ** 2) ** 0.5
    nets.sort(key=net_span, reverse=True)
    done = {}
    pend = [n for n in nets if len(net2pads[n]) >= 2]

    if True:
        import pickle
        from collections import deque
        dumps = pickle.load(open('dbg/route_fail_dumps.pkl','rb'))
        allpads, net2pads = build_pads()
        bodies = body_obstacles()
        _fc_all = sorted({p["cx"] for p in allpads
                          if p["ref"] == "FPC1" and p["net"] != "GND"
                          and p["net"] not in (None, "NC") and not p["thru"]})
        _FS = {round(c, 2): (17.5, 18.5, 19.25)[k % 3]
               for k, c in enumerate(_fc_all)}
        net, s, g, pl = [x for x in dumps if x[0] == "EPD_NCS" and len(x)==4][0]
        pl = pl + RESERVED
        g1, g2 = build_grid(net, 0.15, 0.1, allpads, bodies)
        tail_keepout(g1, net); tail_keepout(g2, net)
        u4_strip_keepout(g1, net); u4_strip_keepout(g2, net)
        apply_placed(g1, pl, 0.15, 0.1, net, 1)
        apply_placed(g2, pl, 0.15, 0.1, net, 2)
        v1, v2 = build_grid(net, 0.6, 0.152, allpads, bodies)
        vmap = bytearray(len(v1))
        for k in range(len(v1)):
            if v1[k] or v2[k]: vmap[k] = 1
        apply_placed(vmap, pl, 0.6, 0.152, net, 1)
        apply_placed(vmap, pl, 0.6, 0.152, net, 2)
        u4_strip_keepout(vmap, net)
        _slots = ({round(p["cx"], 2): _FS[round(p["cx"], 2)]
                   for p in allpads
                   if p["ref"] == "FPC1" and p["net"] == net and
                   not p["thru"] and round(p["cx"], 2) in _FS}
                  if net != "GND" else {})
        for _vi in range(gix(-7.0), gix(7.0) + 1):
            _vb = _vi * NYG
            _sy = _slots.get(round(cellx(_vi), 2))
            for _vj in range(giy(17.0), giy(38.5) + 1):
                if _sy is not None and abs(_vj - giy(_sy)) <= 1:
                    continue
                vmap[_vb + _vj] = 1
        # 正向 BFS: s-L1 出发带 came, 目标 g-L1 (与 astar slay=0/glay=1 同构)
        si = s[0]*NYG + s[1]
        gi = g[0]*NYG + g[1]
        G = [g1, g2]
        print("s=(%.2f,%.2f) g1=%d g2=%d vmap=%d" % (
            cellx(s[0]), celly(s[1]), G[0][si], G[1][si], vmap[si]))
        print("g=(%.2f,%.2f) g1=%d g2=%d vmap=%d" % (
            cellx(g[0]), celly(g[1]), G[0][gi], G[1][gi], vmap[gi]))
        came = {}
        seen = set()
        startk = (si, 0)
        seen.add(startk)
        from collections import deque
        dq = deque([startk])
        found = None
        while dq:
            idx, lay = dq.popleft()
            if idx == gi and lay == 0:
                found = True
                break
            x, y = idx // NYG, idx % NYG
            for ddx, ddy in ((1,0),(-1,0),(0,1),(0,-1)):
                nx_, ny_ = x+ddx, y+ddy
                if not (0 <= nx_ < NXG and 0 <= ny_ < NYG): continue
                nidx = nx_*NYG + ny_
                if G[lay][nidx]: continue
                k = (nidx, lay)
                if k not in seen:
                    seen.add(k)
                    came[k] = (idx, lay)
                    dq.append(k)
            olay = 1 - lay
            if not G[olay][idx] and not vmap[idx]:
                k = (idx, olay)
                if k not in seen:
                    seen.add(k)
                    came[k] = (idx, lay)
                    dq.append(k)
        if not found:
            print("g-L1 不可达! 可达状态=%d" % len(seen))
            best, bd = None, 9e9
            for (idx, lay) in seen:
                d2 = (idx//NYG - g[0])**2 + (idx%NYG - g[1])**2
                if d2 < bd:
                    bd = d2; best = (idx, lay)
            print("距 g 最近可达: (%.2f,%.2f) L%d 距%.2f" % (
                cellx(best[0]//NYG), celly(best[0]%NYG), best[1]+1, bd**0.5*0.125))
        else:
            path = [(gi, 0)]
            while path[-1] != startk:
                path.append(came[path[-1]])
            path.reverse()
            print("路径长 %d 状态, 可达状态=%d" % (len(path), len(seen)))
            # 压缩打印: 拐点
            pts = [(cellx(idx//NYG), celly(idx%NYG), lay+1) for (idx, lay) in path]
            for k in range(1, len(pts)):
                if (k == len(pts)-1 or
                        (pts[k][0]-pts[k-1][0])*(pts[k+1][0]-pts[k][0]) +
                        (pts[k][1]-pts[k-1][1])*(pts[k+1][1]-pts[k][1]) != 0 or
                        pts[k][2] != pts[k-1][2]):
                    print("   (%.2f,%.2f) L%d" % pts[k])
        import sys as _s; _s.exit(0)
    for it in range(MAX_ITER):
        if it:    # 迭代间 HIST 衰减: 防饱和护城河锁死搜索前沿
            for k in HIST:
                HIST[k] = max(0.0, HIST[k] - 0.5)
        for net in nets:
            if len(net2pads[net]) < 2 or done.get(net):
                continue
            ok = False
            for attempt in range(4):
                ok, fails = route_net(net)
                if ok:
                    break
                blk = find_blockers(fails, net)
                if not blk:
                    break            # 静态密封 (焊盘/禁布), 拆线无益
                for b in blk:
                    rip_net(b)
                    done.pop(b, None)
            done[net] = ok
        pend = [n for n in nets
                if not done.get(n) and len(net2pads[n]) >= 2]
        print("迭代 %d/%d: 待布 %d%s" %
              (it + 1, MAX_ITER, len(pend),
               (" " + ",".join(pend)) if pend else ""))
        if not pend:
            break
    # ---- 1b. 终局全量过孔复审 ----
    # 路由时审计只看当时 placed; 邻网后布/重布可引入新违例(时序盲区):
    # log14 终态 NCS 过孔(-3.25,32.0) 距 NDC 桩 0.5<0.527 即漏网.
    # 只审 placed(真实铜), RESERVED 是路由辅助不参与审计.
    for _ap in range(3):
        badn = [n for n in done if net_via_viol(n, placed, allpads)]
        if not badn:
            break
        print("终审轮 %d: 过孔违例网 %s" % (_ap + 1, ",".join(badn)))
        for n in badn:
            rip_net(n)
            done.pop(n, None)
        for n in badn:
            ok2, _f2 = route_net(n)
            done[n] = ok2
        pend = [n for n in nets
                if not done.get(n) and len(net2pads[n]) >= 2]
    badn = [n for n in done if net_via_viol(n, placed, allpads)]
    if badn:
        print("终审残留过孔违例: %s" % ",".join(badn))
    nfail = len(pend)
    print("信号网 %d 个, 失败 %d" % (len(nets), nfail))
    import pickle
    _dd = os.path.join(os.path.dirname(os.path.abspath(__file__)), "dbg")
    os.makedirs(_dd, exist_ok=True)
    pickle.dump(FAILDUMPS, open(os.path.join(_dd, "route_fail_dumps.pkl"), "wb"))
    pickle.dump(list(placed), open(os.path.join(_dd, "route_final_placed.pkl"), "wb"))
    # ---- 2. 内电层缝合 (信号布完后) ----
    for pnet in PLANE_NETS:
        if pnet == "3V3":
            continue        # 已预缝合
        pads = net2pads.get(pnet, [])
        g1, g2 = build_grid(pnet, 0.3, 0.15, allpads, bodies)
        tail_keepout(g1, pnet)
        tail_keepout(g2, pnet)
        okc, failc = stitch_vias(pnet, pads, g1, g2, allpads, bodies,
                                 out_lines, out_vias, placed, 0.15,
                                 reserved=RESERVED)
        stats[pnet] = (okc, failc)
        print("缝合孔 %s: %d ok / %d 失败" % (pnet, okc, failc))
    stats["nfail"] = nfail
    stats["lines"] = len(out_lines)
    stats["vias"] = len(out_vias)
    return out_lines, out_vias, stats


# ============================================================
#  发射: 原理图页
# ============================================================
PAGE_SCALE = {1: 0.75, 2: 0.8, 3: 1.0}
PAGES = {1: "电源 Power", 2: "核心 Core", 3: "音频与墨水屏 Audio-EPaper"}

def sch_attr_rec(doc, parent, key, value, x, y, visible=True, align=None,
                 font_size=None, color=None):
    doc.rec("ATTR", doc.eid(), {
        "groupId": "", "locked": False, "zIndex": doc._zi(), "parentId": parent,
        "key": key, "value": value, "keyVisible": False, "valueVisible": visible,
        "x": x, "y": y, "rotation": 0, "color": color, "fillColor": None,
        "fontFamily": None, "fontSize": font_size, "strikeout": None,
        "underline": None, "italic": None, "fontWeight": None, "align": align,
        "version": "2.0"})

def emit_sch_page(ctx, page_no, devices, symbols, frame):
    """devices: devkey->(dev_uuid,sym_uuid,fp_uuid); symbols: name->(part_id, ends); frame 同devices里的Frame"""
    doc = Doc(ctx, "SCH_PAGE", uuid=ctx.uuid("SCHPAGE:%d" % page_no))
    doc.rec("CANVAS", "CANVAS", {"originX": 0, "originY": 0})
    sy = PAGE_SCALE[page_no]
    # 图框实例
    doc.rec("ELE_PLACEHOLDER", doc.eid(), {"dataType": "COMPONENT", "max": 2})
    fcid = doc.eid()
    doc.rec("COMPONENT", fcid, {"locked": False, "zIndex": 1, "partId": frame["part_id"],
                                "groupId": "", "x": 0, "y": 0, "rotation": 0, "isMirror": False,
                                "attrs": {}})
    today = time.strftime("%Y-%m-%d")
    now_t = time.strftime("%H:%M:%S")
    # 图框实例必须携带完整图框属性集 (Page Size/Border/Width/Height 等)——
    # 这是 DRC 识别"图框组件"的标记 (官方 viewer isBorderComponent 同逻辑:
    # 有 Page Size 或 Width+Border 即为图框), 缺失会被当作普通元件报
    # "缺少器件/封装属性"。属性集逐项对照参考工程 Sheet-Symbol_* 实例。
    fvals = {"Company": "BabyLog", "Drawed": "", "Reviewed": "",
             "Part Number": "", "Version": "V1.0", "Page Size": "A3",
             "@Project Name": "BabyLog", "@Page Name": PAGES[page_no],
             "@Page No": str(page_no), "@Page Count": "3",
             "@Update Date": today, "@Create Date": today,
             "@Schematic Name": "Schematic1_1", "Name": "",
             "@Create Time": now_t, "@Update Time": now_t,
             "@Board Name": "Board1_1",
             "Border": "1", "Width": 4200, "Height": 2970,
             "Region Start": "1", "X Region Count": "8", "Y Region Count": "6",
             "Blade Width": "10", "Color": "",
             "Title Block Position": "3", "Title Block": "1",
             "Device": frame["dev_uuid"], "Description": "",
             "Designator": "FR%d" % page_no}
    fvis = {"Company": True, "Version": True, "@Project Name": True,
            "@Page Name": True, "@Page No": True, "@Update Date": True}
    sch_attr_rec(doc, fcid, "Symbol", frame["sym_uuid"], None, None, visible=False)
    for k, v in fvals.items():
        sch_attr_rec(doc, fcid, k, v, None, None, visible=fvis.get(k, False))
    # 元件实例
    insts = [i for i in INSTS if i["page"] == page_no]
    doc.rec("ELE_PLACEHOLDER", doc.eid(), {"dataType": "COMPONENT", "max": len(insts) * 4})
    for inst in insts:
        dev_uuid, sym_uuid, fp_uuid = devices[inst["dev"]]
        part_id, ends, half_h = symbols[SYMS_NAME[inst["dev"]]]
        cid = doc.eid()
        inst["cid"] = cid
        ix, iy = inst["x"], inst["y"] * sy
        doc.rec("COMPONENT", cid, {"locked": False, "zIndex": doc._zi(),
                                   "partId": part_id, "groupId": "", "x": ix, "y": iy,
                                   "rotation": 0, "isMirror": False, "attrs": {}})
        sch_attr_rec(doc, cid, "Name", inst["val"], ix, iy + half_h + 50, visible=True,
                     align="CENTER_MIDDLE")
        sch_attr_rec(doc, cid, "Designator", inst["ref"], ix, iy - half_h - 50,
                     visible=True, align="CENTER_MIDDLE")
        sch_attr_rec(doc, cid, "Device", dev_uuid, None, None, visible=False)
        sch_attr_rec(doc, cid, "Reuse Block", "", None, None, visible=False)
        sch_attr_rec(doc, cid, "Group ID", "", None, None, visible=False)
        sch_attr_rec(doc, cid, "Channel ID", "", None, None, visible=False)
        sch_attr_rec(doc, cid, "Multi-Part Group", "", None, None, visible=False)
        sch_attr_rec(doc, cid, "Relevance", "[]", None, None, visible=False)
        sch_attr_rec(doc, cid, "Unique ID", inst["uid"], None, None, visible=False)
    # 连线: 每个引脚一段引出线 + 网络标志/标签
    nw = sum(len([1 for p in i["nets"].values() if p != "NC"]) for i in insts)
    doc.rec("ELE_PLACEHOLDER", doc.eid(), {"dataType": "WIRE", "max": nw * 2})
    nflag = 0
    nc_pins = []   # (元件实例id, 引脚号, 引脚绝对坐标)
    for inst in insts:
        part_id, ends, half_h = symbols[SYMS_NAME[inst["dev"]]]
        ix, iy = inst["x"], inst["y"] * sy
        for pin, net in sorted(inst["nets"].items(), key=lambda kv: int(kv[0])):
            if net == "NC":
                ep = ends[int(pin)]
                nc_pins.append((inst["cid"], pin, ix + ep[0], iy + ep[1]))
                continue
            ep = ends[int(pin)]
            ax, ay = ix + ep[0], iy + ep[1]
            left = ep[0] < 0
            bx = ax - 40 if left else ax + 40
            wid = doc.eid()
            doc.rec("WIRE", wid, {"groupId": "", "locked": False, "zIndex": doc._zi()})
            lid = hashlib.sha1(("babylog:line:%s:%d" % (doc.uuid, doc._ec)).encode()).hexdigest()[:16]
            doc.rec("LINE", lid, {"lineGroup": wid, "startX": ax, "startY": ay,
                                  "endX": bx, "endY": ay, "strokeColor": None,
                                  "strokeStyle": None, "fillColor": None,
                                  "strokeWidth": None, "fillStyle": None})
            if net in FLAG_DEVS:
                nflag += 1
                fid = doc.eid()
                doc.rec("COMPONENT", fid, {"locked": False, "zIndex": doc._zi(),
                                           "partId": FLAG_DEVS[net]["part_id"], "groupId": "",
                                           "x": bx, "y": ay, "rotation": 0, "isMirror": False,
                                           "attrs": {}})
                sch_attr_rec(doc, fid, "Symbol", FLAG_DEVS[net]["sym_uuid"], None, None,
                             visible=False)
                if net == "GND":
                    sch_attr_rec(doc, fid, "Global Net Name", None, None, ay + 15,
                                 visible=True, align="CENTER_MIDDLE")
                else:
                    sch_attr_rec(doc, fid, "Global Net Name", net, None, ay - 15,
                                 visible=True, align="CENTER_MIDDLE", color="#9900FF")
                    sch_attr_rec(doc, fid, "Name", net, None, None, visible=False)
                sch_attr_rec(doc, fid, "Device", FLAG_DEVS[net]["dev_uuid"], None, None,
                             visible=False)
            else:
                sch_attr_rec(doc, wid, "NET", net,
                             bx - 15 if left else bx + 15, ay - 25,
                             visible=True, align="LEFT_MIDDLE")
    # 非连接标志: 与真实 Pro 工程一致的 NO_CONNECT 属性(parentId=元件id-符号PIN记录id)
    for cid, pin, ax, ay in nc_pins:
        doc.rec("ATTR", doc.eid(), {
            "parentId": "%s-pin%s" % (cid, pin), "key": "NO_CONNECT",
            "x": ax, "y": ay, "value": "yes", "zIndex": doc._zi()})
    meta = {"title": PAGES[page_no], "schematic": ctx.uuid("SCH"), "source": "",
            "zIndex": page_no}
    return doc, meta, nflag

SYMS_NAME = {}   # devkey -> 符号名 (填充于 main)

# ============================================================
#  发射: PCB 文档
# ============================================================
BOARD_W_MIL = round(91 * MIL, 2)      # 3582.68
BOARD_H_MIL = round(84 * MIL, 2)       # 3307.09
POWER_NETS = {"GND", "3V3", "VBUS", "VBAT", "VBAT_SW", "VIN", "AVDD_3V3",
              "3V3_EPD", "NFC_PWR", "PWR_RTC", "PREVGH", "PREVGL"}

def pcb_attr(doc, aid, parent, key, value, x, y, visible, font_size, stroke, zi=None):
    doc.rec("ATTR", aid, {
        "partitionId": "", "groupId": 0, "parentId": parent, "layerId": 3,
        "x": x, "y": y, "key": key, "value": value, "keyVisible": False,
        "valueVisible": visible, "fontFamily": "default", "fontSize": font_size,
        "strokeWidth": stroke, "bold": False, "italic": False, "origin": "LEFT_BOTTOM",
        "angle": 0, "reverse": False, "expansion": 0, "mirror": False, "locked": False,
        "zIndex": zi})

def emit_pcb(ctx, fps, devices, board_uuid, routes=None):
    doc = Doc(ctx, "PCB")
    doc.rec("CANVAS", "CANVAS", {"originX": 0, "originY": 0, "unit": "mm",
                                 "gridXSize": 5, "gridYSize": 5, "snapXSize": 5,
                                 "snapYSize": 5, "altSnapXSize": 1, "altSnapYSize": 1,
                                 "gridType": "OUTLETS", "multiGridType": "NONE",
                                 "multiGridRatio": 5, "highlightValue": 0.5})
    # LAYER / LAYER_PHYS / 杂项 (从真实工程提取的记录, 逐条重新发ticket)
    for raw in RAW_LAYERS:
        outer, inner = raw[0], raw[1]
        lid = outer["id"][1]
        if lid in (17, 18, 19, 20):
            inner["use"] = False
        doc.rec("LAYER", outer["id"], inner)
    for outer, inner in RAW_STACK:
        doc.rec("LAYER_PHYS", outer["id"], inner)
    doc.rec("ACTIVE_LAYER", "ACTIVE_LAYER", {"layerId": 1})
    # NET
    allnets = set()
    for i in INSTS:
        for n in i["nets"].values():
            if n != "NC":
                allnets.add(n)
    nets = [""] + sorted(allnets)
    doc.rec("ELE_PLACEHOLDER", doc.eid(), {"dataType": "NET", "max": len(nets)})
    doc.rec("NET", ["NET", ""], {
        "netType": None, "specialColor": None, "retLine": True,
        "differentialName": None, "isPositiveNet": False,
        "equalLengthGroupName": None})
    for n in sorted(allnets):
        doc.rec("NET", ["NET", n], {
            "netType": "POWER" if n in POWER_NETS else None, "specialColor": None,
            "retLine": True, "differentialName": None, "isPositiveNet": False,
            "equalLengthGroupName": None})
    # 规则/模板等
    for outer, inner in RAW_MISC:
        doc.rec(outer["type"], outer["id"], inner)
    doc.rec("RULE_SELECTOR", ["RULE_SELECTOR", ["NET", ""]], {
        "ruleOrder": 4, "ruleKeyValue": {}, "copperValue": {"COPPER": "default"},
        "innerPlaneValue": {"PLANE": "default"}})
    # 元件
    for idx, inst in enumerate(INSTS):
        dev_uuid, sym_uuid, fp_uuid = devices[inst["dev"]]
        fpname = DEV_FP[inst["dev"]]
        spec = FPS[fpname]
        pads, bw, bh, thru = spec[0], spec[1], spec[2], spec[3]
        x, y, ang = PCB_POS[inst["ref"]]
        x, y = round(x * MIL, 2), round(y * MIL, 2)
        cid = "c%d" % (idx + 1)
        nrec = 1 + len(pads) + 3
        doc.rec("ELE_PLACEHOLDER", doc.eid(), {"dataType": "COMPONENT", "max": nrec})
        doc.rec("COMPONENT", cid, {
            "partitionId": "", "groupId": 0, "layerId": 1, "x": x, "y": y,
            "angle": ang, "attrs": {"Unique ID": inst["uid"], "Reuse Block": "",
                                    "Group ID": "", "Channel ID": ""},
            "locked": False, "zIndex": idx})
        pad_elem = fps[fpname]
        for p in pads:
            num = str(p[0])
            net = inst["nets"].get(num, "")
            if net == "NC":
                net = ""
            doc.rec("PAD_NET", ["PAD_NET", cid, num, pad_elem[num]],
                    {"partitionId": "", "padNet": net, "padLen": 0})
        dy = round(bh * MIL / 2 + 15, 2)
        pcb_attr(doc, cid + "-pa1", cid, "Footprint", fp_uuid, x, y, False, 45, 6)
        pcb_attr(doc, cid + "-pa2", cid, "Designator", inst["ref"], x, y - dy, True, 20, 4)
        pcb_attr(doc, cid + "-pa3", cid, "Device", dev_uuid, x, y, False, 45, 6)
    # 板框
    hw, hh = BOARD_W_MIL / 2, BOARD_H_MIL / 2
    doc.rec("ELE_PLACEHOLDER", doc.eid(), {"dataType": "POLY", "max": 4})
    segs = [(-hw, -hh, hw, -hh), (hw, -hh, hw, hh), (hw, hh, -hw, hh), (-hw, hh, -hw, -hh)]
    for (x1, y1, x2, y2) in segs:
        doc.rec("POLY", doc.eid(), {
            "partitionId": "", "groupId": 0, "netName": "", "layerId": 11, "width": 3.937,
            "path": [round(x1, 2), round(y1, 2), "L", round(x2, 2), round(y2, 2)],
            "locked": False, "zIndex": doc._zi(), "polyType": "BOARD_OUTLINE"})
    # 内电层 (GND/3V3, 天线区开槽多边形)
    doc.rec("ELE_PLACEHOLDER", doc.eid(), {"dataType": "FILL", "max": 2})
    fpath = []
    for (px, py) in PLANE_NOTCH:
        fpath += [round(px * MIL, 2), round(py * MIL, 2), "L"]
    fpath = fpath[:-1]   # 去掉最后一个 "L"
    for net, lid in (("GND", 15), ("3V3", 16)):
        doc.rec("FILL", doc.eid(), {
            "partitionId": "", "groupId": 0, "netName": net, "layerId": lid, "width": 0.2,
            "fillStyle": "SOLID",
            "path": [fpath],
            "locked": False, "zIndex": doc._zi(), "isBridgingCopper": False,
            "networkList": [], "refs": []})
    # 布线: LINE / VIA
    if routes:
        lines, vias = routes[0], routes[1]
        if lines:
            doc.rec("ELE_PLACEHOLDER", doc.eid(), {"dataType": "LINE", "max": len(lines)})
            for (net, lay, x1, y1, x2, y2, w) in lines:
                doc.rec("LINE", doc.eid(), {
                    "partitionId": "", "groupId": 0, "netName": net, "layerId": lay,
                    "startX": round(x1 * MIL, 2), "startY": round(y1 * MIL, 2),
                    "endX": round(x2 * MIL, 2), "endY": round(y2 * MIL, 2),
                    "width": round(w * MIL, 2), "locked": False, "zIndex": doc._zi()})
        if vias:
            doc.rec("ELE_PLACEHOLDER", doc.eid(), {"dataType": "VIA", "max": len(vias)})
            for (net, vx, vy) in vias:
                unused = [16] if net == "GND" else ([15] if net == "3V3" else [15, 16])
                doc.rec("VIA", doc.eid(), {
                    "groupId": 0, "netName": net, "ruleName": "",
                    "centerX": round(vx * MIL, 2), "centerY": round(vy * MIL, 2),
                    "holeDiameter": 11.811, "viaDiameter": 23.622, "viaType": "NORMAL",
                    "topSolderExpansion": None, "bottomSolderExpansion": None,
                    "locked": False, "zIndex": doc._zi(), "unusedInnerLayers": unused})
        # 天线禁布区 REGION (顶/底层)
        regions = []
        for r in (KZ1, KZ2):
            for lay in (1, 2):
                regions.append((r, lay))
        doc.rec("ELE_PLACEHOLDER", doc.eid(), {"dataType": "REGION", "max": len(regions)})
        for (r, lay) in regions:
            cx, cy = (r[0] + r[2]) / 2 * MIL, (r[1] + r[3]) / 2 * MIL
            w, h = (r[2] - r[0]) * MIL, (r[3] - r[1]) * MIL
            doc.rec("REGION", doc.eid(), {
                "partitionId": "", "groupId": 0, "layerId": lay, "width": 0.2,
                "prohibitType": ["COPPER"],
                "path": [["R", round(cx, 2), round(cy, 2), round(w, 2), round(h, 2), 0, 0]],
                "locked": False, "zIndex": doc._zi(), "name": None,
                "regionType": "PROHIBIT"})
        # 顶/底层 GND 铺铜 (整板, 内缩 8mil; EDA 中需点"应用所有铺铜")
        pours = [("POUR-GND-TOP", 1), ("POUR-GND-BOT", 2)]
        doc.rec("ELE_PLACEHOLDER", doc.eid(), {"dataType": "POUR", "max": len(pours)})
        for (pname, lay) in pours:
            doc.rec("POUR", doc.eid(), {
                "partitionId": "", "groupId": 0, "netName": "GND", "layerId": lay,
                "width": 0.2, "name": pname, "order": 0,
                "path": [["R", 0, 0, round(hw - 16, 2), round(hh - 16, 2), 0, 0]],
                "pourType": {"pourType": "SOLID", "fineness": 8},
                "keepIsland": False, "locked": False, "zIndex": doc._zi()})
    # 丝印文字
    silk_texts = [
        ("BabyLog V1.1", -35, 40.5, 50),
        ("4.2in E-Paper 91x84", 28, 40.9, 40),
        ("BAT 503450 3.7V", -8, 3, 60),
        ("HOME", -1.25, -34.9, 30),
        ("RST", -9.25, -34.9, 25),
        ("PWR", -17.15, -34.9, 25),
        ("ON", 7.45, -34.9, 25),
        ("PRG", -26.6, -34.6, 25),
        ("BAT", -33.35, -34.6, 25),
        ("UART", 22.5, -34.6, 25),
        ("MIC", 14.1, -34.6, 25),
        ("UP", 40.25, 13.6, 30),
        ("DN", 40.1, -13.5, 30),
        ("NFC ANT", -43.5, 10.6, 25),
    ]
    doc.rec("ELE_PLACEHOLDER", doc.eid(), {"dataType": "STRING", "max":
                                           len(silk_texts) + 1})
    for (txt, sx, sy, fs) in silk_texts:
        doc.rec("STRING", doc.eid(), {
            "partitionId": "", "groupId": 0, "layerId": 3, "x": round(sx * MIL, 2),
            "y": round(sy * MIL, 2), "text": txt, "fontFamily": "default",
            "fontSize": fs, "strokeWidth": 8, "bold": False, "italic": False,
            "origin": "LEFT_BOTTOM", "angle": 0, "reverse": False, "expansion": 0,
            "mirror": False, "specialColor": "#000000", "locked": False,
            "zIndex": doc._zi()})
    # 电池区丝印框 (开放矩形)
    doc.rec("ELE_PLACEHOLDER", doc.eid(), {"dataType": "POLY", "max": 1})
    bx1, by1, bx2, by2 = BATT_RECT
    bpath = [round(bx1 * MIL, 2), round(by1 * MIL, 2), "L", round(bx2 * MIL, 2),
             round(by1 * MIL, 2), "L", round(bx2 * MIL, 2), round(by2 * MIL, 2),
             "L", round(bx1 * MIL, 2), round(by2 * MIL, 2), "L",
             round(bx1 * MIL, 2), round(by1 * MIL, 2)]
    doc.rec("POLY", doc.eid(), {
        "partitionId": "", "groupId": 0, "netName": "", "layerId": 3, "width": 7.874,
        "path": bpath, "locked": False, "zIndex": doc._zi(), "polyType": "NORMAL"})
    meta = {"title": "PCB1", "parent": "", "source": "", "board": board_uuid, "zIndex": None}
    return doc, meta

# 原始记录加载 (pcb_raw.py 由提取脚本生成)
def load_raw():
    import pcb_raw
    def parse(lines):
        out = []
        for ln in lines:
            a, b = ln.split("||", 1)
            out.append((json.loads(a), json.loads(b.rstrip("\n|"))))
        return out
    globals()["RAW_LAYERS"] = parse(pcb_raw.LAYERS)
    globals()["RAW_STACK"] = parse(pcb_raw.STACK)
    globals()["RAW_MISC"] = parse(pcb_raw.MISC)
    globals()["RAW_FP_LAYERS"] = [(json.loads(a), json.loads(b))
                                  for (a, b) in pcb_raw.FP_LAYERS_RAW]

# ============================================================
#  主流程: 构建全部文档 -> 校验 -> 打包 .epro
# ============================================================
def main():
    ctx = Ctx()
    load_raw()

    # ---- 1. 封装 ----
    fps = {}     # name -> {padnum: elemId}
    fp_meta = {}
    for name, spec in FPS.items():
        pads = spec[0]
        doc, pad_elem, meta = build_footprint(ctx, name, pads, spec[1], spec[2],
                                             thru=spec[3],
                                             extra_silk=spec[4] if len(spec) > 4 else None)
        fps[name] = pad_elem
        fp_meta[name] = (doc, meta)

    # ---- 2. 符号 ----
    symbols = {}   # symname -> {"part_id","ends","half_h"}
    sym_docs = []
    for name, (pins, hw) in SYMS.items():
        doc, part_id, ends, meta = build_box_symbol(ctx, name, pins, half_w=hw)
        nl = len([p for p in pins if p[2] == "L"])
        nr = len([p for p in pins if p[2] == "R"])
        half_h = (max(nl, nr) - 1) * 15 + 20
        symbols[name] = (part_id, ends, half_h)
        sym_docs.append((doc, meta))
    # 网络标志符号
    flag_syms = {}
    for net in FLAGS:
        kind = "GND" if net == "GND" else "PWR"
        doc, part_id, meta = build_netflag_symbol(ctx, net, kind)
        flag_syms[net] = {"doc": doc, "part_id": part_id, "meta": meta,
                          "uuid": doc.uuid, "kind": kind}
    # 图框
    fdoc, fpart_id, fmeta = build_frame_symbol(ctx)

    # ---- 3. 器件 ----
    devices = {}   # devkey -> (dev_uuid, sym_uuid, fp_uuid)
    dev_docs = []
    global SYMS_NAME, DEV_FP, FLAG_DEVS
    DEV_FP = {}
    for (key, title, symname, fpname, desig) in DEVKEYS:
        sym_uuid = symbols_ctx_uuid(ctx, symname)
        fp_uuid = fps_uuid(ctx, fpname) if fpname else None
        doc, meta = build_device(ctx, title, sym_uuid, fp_uuid, designator=desig,
                                 name=title, footprint_name=fpname)
        devices[key] = (doc.uuid, sym_uuid, fp_uuid or "")
        dev_docs.append((doc, meta))
        SYMS_NAME[key] = symname
        DEV_FP[key] = fpname
    # 网络标志器件
    FLAG_DEVS = {}
    for net in FLAGS:
        fs = flag_syms[net]
        doc, meta = build_device(ctx, net, fs["uuid"], extra=net)
        FLAG_DEVS[net] = {"part_id": fs["part_id"], "sym_uuid": fs["uuid"],
                          "dev_uuid": doc.uuid, "kind": fs["kind"]}
        dev_docs.append((doc, meta))
    # 图框器件: 完全合法的"特殊器件"(同官方螺丝/安装孔模式)——
    # 带 Designator + 真实(空)封装, DRC 全项通过; Convert to PCB=no 不进 PCB,
    # Add into BOM=no 不进 BOM
    today = time.strftime("%Y-%m-%d")
    now_t = time.strftime("%H:%M:%S")
    fdev_doc = Doc(ctx, "DEVICE", uuid=ctx.uuid("DEVICE:Drawing-Symbol_A3"))
    fdev_attrs = {"Symbol": fdoc.uuid, "Name": "Frame-A3",
                  "Designator": "FR?", "Footprint Name": "FR-A3",
                  "Footprint": fps_uuid(ctx, "FR-A3"),
                  "Add into BOM": "no", "Convert to PCB": "no",
                  "Description": "A3 图框", "Company": "BabyLog", "Drawed": "",
                  "Reviewed": "", "Part Number": "", "Version": "V1.0",
                  "Page Size": "A3",
                  "@Project Name": "BabyLog", "@Page Count": "3",
                  "@Update Date": today, "@Create Date": today,
                  "@Schematic Name": "Schematic1_1", "@Page No": "",
                  "@Page Name": "", "@Create Time": now_t, "@Update Time": now_t,
                  "@Board Name": "Board1_1",
                  "Border": "1", "Width": "4200", "Height": "2970",
                  "Region Start": "1", "X Region Count": "8", "Y Region Count": "6",
                  "Blade Width": "10", "Color": "",
                  "Title Block Position": "3", "Title Block": "1"}
    fdev_meta = {"title": "Drawing-Symbol_A3", "tags": [], "images": [],
                 "source": fdev_doc.uuid + "|" + CLIENT,
                 "attributes": fdev_attrs}
    frame = {"part_id": fpart_id, "sym_uuid": fdoc.uuid, "dev_uuid": fdev_doc.uuid}

    # ---- 4. 分配 Unique ID ----
    for idx, inst in enumerate(INSTS):
        inst["uid"] = "gge%d" % (idx + 1)

    # ---- 5. 原理图页 ----
    page_docs = []
    for pno in (1, 2, 3):
        doc, meta, nf = emit_sch_page(ctx, pno, devices, symbols, frame)
        page_docs.append((doc, meta))
        print("  SCH_PAGE %d: %d 元件, %d 网络标志"
              % (pno, len([i for i in INSTS if i["page"] == pno]), nf))

    # ---- 6. SCH / BOARD / PCB / CONFIG ----
    sch_uuid = ctx.uuid("SCH")
    sch_doc = Doc(ctx, "SCH", uuid=sch_uuid)
    sch_meta = {"title": "Schematic1", "source": "", "board": ctx.uuid("BOARD"),
                "zIndex": None}
    board_doc = Doc(ctx, "BOARD")
    board_meta = {"title": "Board1", "zIndex": None}
    board_modify = {"updateTime": NOW}
    print("== PCB 布线 ==")
    routes = route_all()
    pcb_doc, pcb_meta = emit_pcb(ctx, fps, devices, board_doc.uuid, routes)
    cfg_doc = Doc(ctx, "CONFIG", uuid="CONFIG")
    cfg_doc.rec("UNIVERSAL", "UNIVERSAL", {
        "allowLibRename": True, "defaultNetName": True, "wireMultipleNet": True,
        "netFlagCrossLayerConnection": True, "netLabelCrossPageConnection": True,
        "busGenerateNetClass": True, "relevanceDisplayRow": "SINGLE",
        "relevanceBelongSchPage": "NAME", "relevanceLocation": "ZONE"})
    cfg_meta = {"defaultSheet": fdev_doc.uuid}

    # ---- 7. 组装 .epru ----
    lines = []
    def dump_normal(doc, meta):
        out, mt = doc.dump()
        lines.extend(out)
        lines.append('{"type":"META","ticket":%d,"id":"META"}||%s|'
                     % (mt, json.dumps(meta, ensure_ascii=False, separators=(',', ':'))))
    for name in FPS:
        dump_normal(fp_meta[name][0], fp_meta[name][1])
    for doc, meta in sym_docs:
        dump_normal(doc, meta)
    for net in FLAGS:
        dump_normal(flag_syms[net]["doc"], flag_syms[net]["meta"])
    dump_normal(fdoc, fmeta)
    for doc, meta in dev_docs:
        dump_normal(doc, meta)
    dump_normal(fdev_doc, fdev_meta)
    # BOARD: META 同ticket + META_MODIFY
    out, mt = board_doc.dump()
    lines.extend(out)
    lines.append('{"type":"META","ticket":%d,"id":"META"}||%s|'
                 % (board_doc_ticket(board_doc), json.dumps(board_meta, ensure_ascii=False, separators=(',', ':'))))
    lines.append('{"type":"META_MODIFY","ticket":%d,"id":"META_MODIFY"}||%s|'
                 % (board_doc_ticket(board_doc) + 1, json.dumps(board_modify, separators=(',', ':'))))
    dump_normal(sch_doc, sch_meta)
    for doc, meta in page_docs:
        dump_normal(doc, meta)
    dump_normal(pcb_doc, pcb_meta)
    dump_normal(cfg_doc, cfg_meta)

    epru = "\n".join(lines) + "\n"
    with open("BabyLog.epru", "w") as f:
        f.write(epru)
    # project2.json + zip
    pj = {"title": "BabyLog", "cbb_project": False, "editorVersion": "",
          "introduction": "婴儿看护记录仪: ESP32-S3 + 4.2寸墨水屏 + NFC + RTC + 音频",
          "description": "BabyLog - ESP32-S3-WROOM-1, 4.2inch e-paper, GT23SC6699 NFC, "
                         "PCF8563 RTC, ES8311 audio, TP4056 charging. 88x68mm 4-layer."}
    with zipfile.ZipFile("BabyLog.epro", "w", zipfile.ZIP_DEFLATED) as z:
        z.writestr("project2.json", json.dumps(pj, ensure_ascii=False, indent=2))
        z.writestr("BabyLog.epru", epru)
    print("写出: BabyLog.epru (%d 行), BabyLog.epro (%d 字节)"
          % (len(lines), os.path.getsize("BabyLog.epro")))
    validate(epru)

def symbols_ctx_uuid(ctx, name):
    return ctx.uuid("SYMBOL:" + name)

def fps_uuid(ctx, fpname):
    return ctx.uuid("FOOTPRINT:" + fpname)

def board_doc_ticket(doc):
    return doc._head_ticket   # DOCHEAD 的 ticket (BOARD: META 同ticket, META_MODIFY +1)

def validate(epru):
    ok = True
    # 1) 每行JSON有效
    nline = 0
    cur = None
    ids = set()
    dup = 0
    for line in epru.split("\n"):
        if not line:
            continue
        nline += 1
        try:
            a, b = line.split("||", 1)
            outer = json.loads(a)
            inner = json.loads(b.rstrip("|"))
        except Exception as e:
            print("JSON错误 行%d: %s" % (nline, e)); ok = False; continue
        if outer["type"] == "DOCHEAD":
            cur = inner["uuid"]; ids = set()
        elif "id" in outer:
            key = json.dumps(outer["id"])
            if key in ids:
                dup += 1
                print("ID重复: %s in %s" % (key, cur)); ok = False
            ids.add(key)
    print("校验: %d 行, ID重复 %d" % (nline, dup))
    # 2) 符号引脚覆盖网表
    for inst in INSTS:
        pins, hw = SYMS[SYMS_NAME[inst["dev"]]]
        defined = set(str(p[0]) for p in pins)
        for k in inst["nets"]:
            if k not in defined:
                print("符号缺脚: %s(%s) pin %s" % (inst["ref"], inst["dev"], k)); ok = False
        fp = DEV_FP[inst["dev"]]
        fpnums = set(str(p[0]) for p in FPS[fp][0])
        for k in inst["nets"]:
            if k not in fpnums:
                print("封装缺pad: %s(%s) pin %s" % (inst["ref"], fp, k)); ok = False
    # 3) PCB布局覆盖
    missing = [i["ref"] for i in INSTS if i["ref"] not in PCB_POS]
    if missing:
        print("PCB缺位置: %s" % missing); ok = False
    # 4) PCB 元件间距 (焊盘区近似)
    boxes = {}
    for inst in INSTS:
        fp = DEV_FP[inst["dev"]]
        bw, bh = FPS[fp][1], FPS[fp][2]
        x, y, a = PCB_POS[inst["ref"]]
        if a % 180 == 90:    # 旋转感知: 90/270 时外形宽高互换
            bw, bh = bh, bw
        boxes[inst["ref"]] = (x - bw / 2, y - bh / 2, x + bw / 2, y + bh / 2)
    refs = list(boxes)
    ov = 0
    for i in range(len(refs)):
        for j in range(i + 1, len(refs)):
            a, b = boxes[refs[i]], boxes[refs[j]]
            if a[0] < b[2] and b[0] < a[2] and a[1] < b[3] and b[1] < a[3]:
                ov += 1
                print("  丝印重叠: %s <-> %s" % (refs[i], refs[j]))
    print("PCB 元件数 %d, 丝印重叠 %d 处" % (len(refs), ov))
    print("校验结果:", "PASS" if ok else "FAIL")
    return ok

if __name__ == "__main__":
    main()
