# -*- coding: utf-8 -*-
"""UI 设计大纲配图生成器（不参与游戏运行）。python docs/assets/gen_ui_layout.py"""
import math
import os
from PIL import Image, ImageDraw, ImageFont

OUT = os.path.dirname(os.path.abspath(__file__))

BASE = (10, 13, 18)
SURF1 = (16, 21, 28)
SURF2 = (22, 28, 37)
SURF3 = (29, 37, 50)
SURF4 = (42, 52, 68)
LINE1 = (35, 43, 56)
LINE2 = (51, 61, 77)
TEXT1 = (232, 230, 224)
TEXT2 = (185, 192, 203)
TEXT3 = (141, 149, 166)
TEXT4 = (98, 107, 122)
ACCENT = (125, 161, 222)
ACCENT_HI = (171, 194, 236)
OK = (130, 184, 157)
WARN = (216, 178, 112)
DANGER = (218, 138, 147)

MONOB = "C:/Windows/Fonts/consolab.ttf"
MONO = "C:/Windows/Fonts/consola.ttf"
CJK = "C:/Windows/Fonts/msyh.ttc"
CJKB = "C:/Windows/Fonts/msyhbd.ttc"


def ft(size, mono=False, bold=False):
    if mono:
        return ImageFont.truetype(MONOB if bold else MONO, size)
    return ImageFont.truetype(CJKB if bold else CJK, size)


def tx(d, xy, s, size=13, color=TEXT1, mono=False, bold=False, anchor="la"):
    d.text(xy, s, font=ft(size, mono, bold), fill=color, anchor=anchor)


def hl(d, x0, x1, y, color=LINE2, width=1):
    d.line([(x0, y), (x1, y)], fill=color, width=width)


def dashed(d, p0, p1, color=ACCENT, dash=6, gap=5):
    x0, y0 = p0
    x1, y1 = p1
    ln = math.hypot(x1 - x0, y1 - y0)
    if ln < 1:
        return
    ux, uy = (x1 - x0) / ln, (y1 - y0) / ln
    t = 0.0
    while t < ln:
        b = min(ln, t + dash)
        d.line([(x0 + ux * t, y0 + uy * t), (x0 + ux * b, y0 + uy * b)], fill=color)
        t = b + gap


def dashed_rect(d, box, color=ACCENT):
    x0, y0, x1, y1 = box
    dashed(d, (x0, y0), (x1, y0), color)
    dashed(d, (x1, y0), (x1, y1), color)
    dashed(d, (x1, y1), (x0, y1), color)
    dashed(d, (x0, y1), (x0, y0), color)


def ticks(d, box, color=ACCENT_HI, L=8):
    x0, y0, x1, y1 = box
    for (px, py, sx, sy) in ((x0, y0, 1, 1), (x1, y0, -1, 1), (x0, y1, 1, -1), (x1, y1, -1, -1)):
        d.line([(px, py), (px + sx * L, py)], fill=color, width=2)
        d.line([(px, py), (px, py + sy * L)], fill=color, width=2)


def zone(d, box, tag, name, color=ACCENT, fill=None, note=""):
    x0, y0, x1, y1 = box
    if fill:
        d.rectangle(box, fill=fill)
    d.rectangle(box, outline=color, width=1)
    ticks(d, box, color)
    tx(d, (x0 + 8, y0 + 5), tag, 10, ACCENT_HI, mono=True, bold=True)
    tx(d, (x0 + 24, y0 + 5), name, 12, TEXT1)
    if note:
        tx(d, (x0 + 8, y1 - 18), note, 10, TEXT3)


def hud_layout():
    W, H, LH = 1280, 720, 64
    img = Image.new("RGB", (W, H + LH), BASE)
    d = ImageDraw.Draw(img)
    for i in range(12):
        x = 16 + i * 105
        d.rectangle([x, 0, x + 93, H], fill=(14, 18, 25))
    for y in range(0, H, 24):
        hl(d, 0, W, y, (17, 22, 30))

    zone(d, (16, 8, 1264, 40), "A", "状态栏 · 时间 / 警报 / 接触数", fill=SURF1)
    tx(d, (1232, 17), "T+00:00    CONTACTS 016", 11, ACCENT_HI, mono=True, anchor="ra")
    zone(d, (16, 48, 319, 252), "B1", "舰体状态", note="HULL / SHIELD / FLUX + SPD·HDG·OP")
    zone(d, (16, 260, 319, 560), "B2", "武器与编队", note="最多 8 行，超出折叠 +N")
    zone(d, (16, 568, 319, 676), "B3", "告警栈", note="殖民地 / 链路 / EMP / 漂移")
    zone(d, (961, 48, 1264, 300), "C1", "接触列表 TRACKS", note="6 行 + 计数 / TID 状态")
    zone(d, (961, 308, 1264, 420), "C2", "威胁等级", note="5 段条 + 语义标签")
    zone(d, (961, 428, 1264, 560), "C3", "主动技能", note="按键胶囊 + 冷却弧")
    zone(d, (961, 568, 1264, 676), "C4", "事件流 EVENT LOG", note="滚动 3 行，新条目高亮")
    zone(d, (331, 48, 949, 676), "E", "战场 PLAYFIELD", color=LINE2,
         note="不被 UI 覆盖；仅准星 / 距离环 / 世界标签")

    cx, cy, R = 640, 362, 200
    d.ellipse([cx - R, cy - R, cx + R, cy + R], outline=(60, 76, 100))
    d.ellipse([cx - R // 2, cy - R // 2, cx + R // 2, cy + R // 2], outline=(48, 60, 80))
    for k in range(8):
        a = -math.pi / 2 + k * math.pi / 4
        r2 = R - (10 if k % 2 == 0 else 6)
        d.line([(cx + math.cos(a) * r2, cy + math.sin(a) * r2),
                (cx + math.cos(a) * R, cy + math.sin(a) * R)], fill=(70, 88, 116))
    d.line([(cx - R, cy), (cx + R, cy)], fill=(40, 50, 66))
    d.line([(cx, cy - R), (cx, cy + R)], fill=(40, 50, 66))
    tx(d, (cx, cy + R + 12), "RANGE RING  R = clamp(180 x zoom, 120, 240)", 10,
       TEXT3, mono=True, anchor="ma")

    zone(d, (16, 684, 1264, 712), "D", "操作提示 · 缩放 · 自动存档", fill=SURF1)

    dashed_rect(d, (150, 92, 1130, 656))
    d.rectangle([486, 84, 794, 101], fill=BASE)
    tx(d, (640, 86), "F · 模态面板层（6 屏共用外壳）", 11, ACCENT_HI, anchor="ma")

    hl(d, 0, W, H, LINE1)
    tx(d, (16, H + 12), "12 栏栅格   margin 16 · gutter 12 · col 93", 11, TEXT2)
    tx(d, (16, H + 32), "安全区 inset 16；A/D 常驻，B/C 为 HUD 塔，E 为战场", 11, TEXT3)
    tx(d, (W - 16, H + 12), "逻辑分辨率 1280 x 720", 11, TEXT3, anchor="ra")
    img.save(os.path.join(OUT, "ui_hud_layout.png"))


def panel_anatomy():
    W, H = 1280, 480
    img = Image.new("RGB", (W, H), BASE)
    d = ImageDraw.Draw(img)
    box = (40, 30, 1240, 410)
    d.rectangle(box, fill=SURF1)
    d.rectangle(box, outline=LINE2)
    ticks(d, box)

    tx(d, (56, 44), "生产终端  //  SHOP", 15, TEXT1)
    tx(d, (1160, 46), "12 480 G", 13, WARN, mono=True, anchor="ra")
    d.rectangle([1180, 40, 1204, 64], outline=ACCENT)
    tx(d, (1192, 52), "X", 13, ACCENT, mono=True, anchor="mm")
    hl(d, 40, 1240, 74, LINE2)

    d.rectangle([56, 90, 236, 366], fill=SURF2)
    for i, name in enumerate(["装备", "实弹", "能量", "导弹", "战机", "近战", "后勤"]):
        y = 96 + i * 38
        sel = (i == 1)
        if sel:
            d.rectangle([56, y, 236, y + 34], fill=SURF4)
            d.rectangle([56, y, 59, y + 34], fill=ACCENT)
        tx(d, (72, y + 8), name, 13, TEXT1 if sel else TEXT3)
        tx(d, (228, y + 9), "%02d" % (3 + i * 2), 11, ACCENT_HI if sel else TEXT3,
           mono=True, anchor="ra")

    for r in range(3):
        for c in range(2):
            x0 = 252 + c * 328
            y0 = 90 + r * 96
            sel = (r == 0 and c == 0)
            d.rectangle([x0, y0, x0 + 316, y0 + 84], fill=SURF4 if sel else SURF2,
                        outline=ACCENT if sel else LINE1)
            if sel:
                d.rectangle([x0, y0, x0 + 3, y0 + 84], fill=ACCENT)
            d.rectangle([x0 + 12, y0 + 14, x0 + 52, y0 + 54], outline=LINE2)
            tx(d, (x0 + 62, y0 + 12), "轻型轨道炮", 13, TEXT1)
            tx(d, (x0 + 62, y0 + 33), "动能 · 远程狙击", 11, TEXT3)
            tx(d, (x0 + 62, y0 + 56), "880", 12, WARN, mono=True)
            tx(d, (x0 + 112, y0 + 58), "OP 8", 11, TEXT3, mono=True)
            tx(d, (x0 + 304, y0 + 58), "库存 x2", 11, TEXT3, anchor="ra")

    d.rectangle([916, 90, 1224, 366], fill=SURF2, outline=LINE1)
    tx(d, (932, 102), "轻型轨道炮", 15, TEXT1)
    tx(d, (932, 126), "BALLISTIC · LARGE", 10, TEXT3, mono=True)
    for i, (k, v) in enumerate([("伤害", "55"), ("射程", "880"), ("间隔", "1.60s"), ("幅能", "18")]):
        yy = 152 + i * 26
        tx(d, (932, yy), k, 12, TEXT3)
        tx(d, (1208, yy), v, 12, TEXT1, mono=True, anchor="ra")
    hl(d, 932, 1208, 264, LINE1)
    tx(d, (932, 276), "肩射 · 持续 · 狙击 · 高效", 11, TEXT2)
    d.rectangle([932, 318, 1208, 354], outline=ACCENT)
    tx(d, (1070, 336), "前 往 装 配", 13, ACCENT, anchor="mm")

    hl(d, 40, 1240, 374, LINE2)
    tx(d, (640, 386), "← → 选择分类   Q / E 切换   Enter 购买   TAB 装配   ESC 关闭",
       11, TEXT3, anchor="ma")

    tx(d, (56, 418), "① 眉标 44px：标题 + 元信息 + 关闭热区 24x24", 11, ACCENT)
    tx(d, (56, 438), "② 主体：类别栏 180 ｜ 卡片区 2 列 x 316 ｜ 详情 308；内边距 16 / 间距 12", 11, ACCENT)
    tx(d, (56, 458), "③ 页脚 32px：单行键位提示，居中；不承载状态", 11, ACCENT)
    img.save(os.path.join(OUT, "ui_panel_anatomy.png"))


def states():
    W, H = 1280, 480
    img = Image.new("RGB", (W, H), BASE)
    d = ImageDraw.Draw(img)

    tx(d, (40, 28), "列表行 / 卡片", 15, TEXT1)
    tx(d, (40, 52), "颜色 + 形状 + 位置三重编码，不得只靠色相", 11, TEXT3)
    rows = [
        ("普通", TEXT1, SURF1, LINE1, None),
        ("悬停 hover", TEXT1, SURF3, ACCENT, None),
        ("选中 selected", TEXT1, SURF4, ACCENT, "rail"),
        ("键盘焦点 focus", TEXT1, SURF1, ACCENT_HI, "outline"),
        ("禁用 disabled", TEXT4, SURF1, LINE1, None),
        ("危险 danger", DANGER, SURF1, DANGER, None),
    ]
    y = 76
    for name, tcol, bg, bd, extra in rows:
        d.rectangle([40, y, 540, y + 40], fill=bg, outline=bd)
        if extra == "rail":
            d.rectangle([40, y, 43, y + 40], fill=ACCENT)
        if extra == "outline":
            d.rectangle([41, y + 1, 539, y + 39], outline=ACCENT_HI)
        d.rectangle([54, y + 9, 76, y + 31], outline=LINE2)
        tx(d, (88, y + 10), "轻型轨道炮", 13, tcol)
        tx(d, (360, y + 12), "880 m", 11, tcol if tcol != TEXT1 else TEXT3, mono=True)
        tx(d, (470, y + 12), "x2", 11, TEXT3, mono=True)
        tx(d, (552, y + 13), name, 10, TEXT3)
        y += 48

    bx = 680
    tx(d, (bx, 28), "按钮", 15, TEXT1)
    d.rectangle([bx, 56, bx + 200, 96], fill=SURF4, outline=ACCENT)
    tx(d, (bx + 100, 76), "购 买", 14, ACCENT_HI, anchor="mm")
    tx(d, (bx + 216, 66), "primary 实心：本屏唯一主操作", 11, TEXT3)
    d.rectangle([bx, 108, bx + 200, 148], outline=ACCENT)
    tx(d, (bx + 100, 128), "前往装配", 14, ACCENT, anchor="mm")
    tx(d, (bx + 216, 118), "secondary 描边：次级动作", 11, TEXT3)
    d.rectangle([bx, 160, bx + 200, 200], outline=LINE1)
    tx(d, (bx + 100, 180), "资源不足", 14, TEXT4, anchor="mm")
    tx(d, (bx + 216, 170), "disabled：降级文本 + 无悬停音", 11, TEXT3)

    tx(d, (bx, 224), "分类标签 / 状态提示", 15, TEXT1)
    tabs = [("单位", True), ("武器", False), ("船插", False), ("战机", False), ("文件", False)]
    t_ = bx
    for name, sel in tabs:
        if sel:
            d.rectangle([t_, 252, t_ + 78, 280], fill=ACCENT)
            tx(d, (t_ + 39, 266), name, 11, BASE, anchor="mm")
        else:
            d.rectangle([t_, 252, t_ + 78, 280], outline=LINE2)
            tx(d, (t_ + 39, 266), name, 11, TEXT3, anchor="mm")
        t_ += 86

    for i, (label, col) in enumerate([("已读", OK), ("未读", WARN), ("未解锁", TEXT3)]):
        yy = 300 + i * 30
        d.ellipse([bx, yy + 4, bx + 8, yy + 12], outline=col)
        tx(d, (bx + 16, yy), label, 11, col)
    d.rectangle([bx + 160, 296, bx + 560, 336], fill=SURF2, outline=ACCENT)
    tx(d, (bx + 172, 306), "// 已研发 轻型轨道炮", 11, ACCENT_HI)
    tx(d, (bx + 172, 320), "toast：单行、自动消退、可叠 3 条", 10, TEXT3)
    img.save(os.path.join(OUT, "ui_states.png"))


if __name__ == "__main__":
    hud_layout()
    panel_anatomy()
    states()
    print("[ui-mock] ok ->", OUT)
