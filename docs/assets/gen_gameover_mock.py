# -*- coding: utf-8 -*-
"""结算画面设计稿生成器（不参与游戏运行）。

用法：python docs/assets/gen_gameover_mock.py
输出：docs/assets/ui_gameover_mock.png
底图取 docs/assets/p0/hud_combat.png（冻结的战场），按设计稿压暗后叠加报告面板。
"""
import os

from PIL import Image, ImageDraw, ImageEnhance, ImageFont

OUT = os.path.dirname(os.path.abspath(__file__))
W, H = 1280, 720

BASE = (10, 13, 18)
SURF1 = (16, 21, 28)
SURF2 = (22, 28, 37)
LINE1 = (35, 43, 56)
LINE2 = (51, 61, 77)
TEXT1 = (232, 230, 224)
TEXT2 = (185, 192, 203)
TEXT3 = (141, 149, 166)
TEXT4 = (98, 107, 122)
ACCENT = (125, 161, 222)
ACCENT_HI = (171, 194, 236)
WARN = (216, 178, 112)
DANGER = (218, 138, 147)

CJK = "C:/Windows/Fonts/msyh.ttc"
CJKB = "C:/Windows/Fonts/msyhbd.ttc"
MONO = "C:/Windows/Fonts/consola.ttf"
MONOB = "C:/Windows/Fonts/consolab.ttf"


def ft(size, mono=False, bold=False):
    if mono:
        return ImageFont.truetype(MONOB if bold else MONO, size)
    return ImageFont.truetype(CJKB if bold else CJK, size)


def tx(d, xy, s, size=13, color=TEXT1, mono=False, bold=False, anchor="la"):
    d.text(xy, s, font=ft(size, mono, bold), fill=color, anchor=anchor)


def seq(d, xy, parts, baseline=True):
    """混排：parts = [(文本, 字号, 颜色, 等宽?)]，中文走雅黑、ASCII 走 Consolas。"""
    x, y = xy
    for text, size, color, mono in parts:
        f = ft(size, mono)
        d.text((x, y), text, font=f, fill=color, anchor="ls" if baseline else "la")
        x += f.getlength(text)
    return x


def hl(d, x0, x1, y, color=LINE2):
    d.line([(x0, y), (x1, y)], fill=color)


def ticks(d, box, color, L=8):
    x0, y0, x1, y1 = box
    for (px, py, sx, sy) in ((x0, y0, 1, 1), (x1, y0, -1, 1), (x0, y1, 1, -1), (x1, y1, -1, -1)):
        d.line([(px, py), (px + sx * L, py)], fill=color, width=2)
        d.line([(px, py), (px, py + sy * L)], fill=color, width=2)


def button(d, box, label, kind="secondary"):
    x0, y0, x1, y1 = box
    if kind == "primary":
        d.rectangle(box, fill=ACCENT)
        tx(d, ((x0 + x1) // 2, (y0 + y1) // 2 + 5), label, 14, BASE, anchor="mm")
    else:
        d.rectangle(box, fill=SURF2, outline=LINE2)
        tx(d, ((x0 + x1) // 2, (y0 + y1) // 2 + 5), label, 14, TEXT2, anchor="mm")


def kpi(d, box, cn, en, value, unit="", color=TEXT1):
    x0, y0, x1, y1 = box
    d.rectangle(box, fill=SURF2, outline=LINE1)
    seq(d, (x0 + 14, y0 + 20), [(cn, 11, TEXT3, False), ("  " + en, 10, TEXT4, True)])
    tw = ft(28, mono=True, bold=True).getlength(value)
    tx(d, (x0 + 14, y0 + 62), value, 28, color, mono=True, bold=True, anchor="ls")
    if unit:
        tx(d, (x0 + 22 + tw, y0 + 62), unit, 11, TEXT3, mono=True, anchor="ls")


def row(d, y, label, value, x0=152, xr=640, vcol=TEXT1):
    tx(d, (x0, y + 14), label, 13, TEXT3)
    tx(d, (xr, y + 14), value, 13, vcol, mono=True, anchor="rs")
    hl(d, x0, xr, y + 20, LINE1)


def main():
    img = Image.open(os.path.join(OUT, "p0", "hud_combat.png")).convert("RGB").resize((W, H))
    img = ImageEnhance.Brightness(img).enhance(0.42)
    img = Image.blend(img, Image.new("RGB", (W, H), (0, 0, 0)), 0.55)
    d = ImageDraw.Draw(img)

    # ---- 面板 ----
    panel = (128, 80, 1152, 640)
    d.rectangle(panel, fill=SURF1)
    d.rectangle(panel, outline=LINE2)
    ticks(d, panel, ACCENT_HI)

    # 眉标
    tx(d, (152, 111), "事故报告  //  INCIDENT REPORT", 15, TEXT1, anchor="ls")
    tx(d, (1128, 111), "T+12:34", 12, ACCENT_HI, mono=True, anchor="rs")
    hl(d, 128, 1152, 136, LINE2)

    # 502 主标题
    tx(d, (150, 226), "502", 56, DANGER, mono=True, bold=True, anchor="ls")
    tx(d, (266, 226), "BadGateway", 22, DANGER, mono=True, bold=True, anchor="ls")
    tx(d, (152, 258), "信 号 丢 失", 20, TEXT1, anchor="ls")
    tx(d, (152, 280), "舰体结构失效 · 航行记录已销毁", 12, TEXT3, anchor="ls")
    tx(d, (1128, 256), "SIGNAL  LOST", 12, TEXT3, mono=True, anchor="rs")
    hl(d, 152, 1128, 292, LINE1)

    # KPI
    kpi(d, (152, 306, 387, 378), "存活时间", "SURVIVAL", "12:34")
    kpi(d, (399, 306, 634, 378), "击杀", "KILLS", "218")
    kpi(d, (646, 306, 881, 378), "资源", "RESOURCES", "9 420", "G", WARN)
    kpi(d, (893, 306, 1128, 378), "峰值威胁", "THREAT", "4", "/5", WARN)

    # 左：战果明细
    tx(d, (152, 412), "战果明细", 13, TEXT1, anchor="ls")
    row(d, 426, "单位", "186")
    row(d, 446, "旗舰", "2")
    row(d, 466, "舰船", "24")
    row(d, 486, "航空器", "8")

    # 右：舰队与档案
    tx(d, (664, 412), "舰队与档案", 13, TEXT1, anchor="ls")
    tx(d, (664, 440), "槽位", 13, TEXT3, anchor="ls")
    tx(d, (1128, 440), "5 / 7", 13, TEXT1, mono=True, anchor="rs")
    tx(d, (664, 462), "OP", 13, TEXT3, anchor="ls")
    tx(d, (1128, 462), "61 / 80", 13, TEXT1, mono=True, anchor="rs")
    for i in range(13):
        c = ACCENT if i < 10 else LINE1
        d.rectangle([790 + i * 20, 468, 790 + i * 20 + 16, 476], fill=c)
    tx(d, (664, 484), "HullMod", 13, TEXT3, anchor="ls")
    tx(d, (1128, 484), "4", 13, TEXT1, mono=True, anchor="rs")
    tx(d, (664, 506), "档案解锁", 13, TEXT3, anchor="ls")
    tx(d, (1128, 506), "24 / 60", 13, TEXT1, mono=True, anchor="rs")

    # 黑匣子
    hl(d, 152, 1128, 522, LINE1)
    seq(d, (152, 544), [("黑匣子", 11, TEXT3, False), ("  /  BLACK BOX", 11, TEXT4, True)])
    seq(d, (152, 564), [("[12:31]  ", 12, TEXT3, True),
                        ("THREAT 4  //  S300 锁定 · 来袭 2", 12, TEXT2, False)])
    seq(d, (152, 582), [("[12:34]  ", 12, DANGER, True),
                        ("HULL 0  //  信号中断", 12, DANGER, False)])

    # 页脚
    hl(d, 128, 1152, 592, LINE2)
    tx(d, (152, 620), "// 自动存档已删除 · 本局不可续玩", 12, DANGER, anchor="ls")
    button(d, (800, 598, 968, 634), "返回主菜单  [M]", "secondary")
    button(d, (980, 598, 1148, 634), "重新出航  [R]", "primary")

    tx(d, (16, 668), "panel 1024x560 · 眉标 56 / 主体 460 / 页脚 44 · 内边距 24 · 4px 栅格",
       10, TEXT4)
    img.save(os.path.join(OUT, "ui_gameover_mock.png"))
    print("[gameover-mock] ok ->", OUT)


if __name__ == "__main__":
    main()
