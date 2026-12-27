# -*- coding: utf-8 -*-
"""Build the Project 2606 player manual as a dark, terminal-styled DOCX."""
from pathlib import Path
import re

from docx import Document
from docx.enum.section import WD_SECTION
from docx.enum.table import WD_ALIGN_VERTICAL, WD_TABLE_ALIGNMENT
from docx.enum.text import WD_ALIGN_PARAGRAPH, WD_TAB_ALIGNMENT
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Cm, Pt, RGBColor
from docx.enum.style import WD_STYLE_TYPE

BASE = Path(__file__).resolve().parent
SHOTS = BASE / "tools" / "shots"
OUT = BASE / "Project 2606 游戏指南.docx"

BG = "0A0D12"
PANEL = "10151C"
PANEL_HI = "1B2230"
CARD = "18202C"
LINE = "2E333D"
LINE_SOFT = "232B37"
TEXT = "E8E6E0"
BODY = "C7CFDC"
DIM = "8C97AA"
MUTED = "5E6673"
ACCENT = "7DA1DE"
ACCENT_HI = "ABC2EC"
CYAN = "86BECD"
GREEN = "82B89D"
AMBER = "D8B270"
ROSE = "DA8A93"
ENEMY = "DA786E"
NUKE = "FFE060"

BODY_FONT = "Microsoft YaHei"
MONO_FONT = "Consolas"
USABLE_W = 17.0


# ---------------------------------------------------------------------------
# low-level helpers
# ---------------------------------------------------------------------------
def shade(cell, color):
    tcPr = cell._tc.get_or_add_tcPr()
    for old in tcPr.findall(qn("w:shd")):
        tcPr.remove(old)
    shd = OxmlElement("w:shd")
    shd.set(qn("w:val"), "clear")
    shd.set(qn("w:color"), "auto")
    shd.set(qn("w:fill"), color)
    tcPr.append(shd)


def set_run_font(run, size=None, color=None, bold=False, font=BODY_FONT,
                 east=None, italic=False, mono=False):
    font = MONO_FONT if mono else font
    if size is not None:
        run.font.size = Pt(size)
    if color is not None:
        run.font.color.rgb = RGBColor.from_string(color)
    run.bold = bold
    run.italic = italic
    rPr = run._element.get_or_add_rPr()
    rFonts = rPr.get_or_add_rFonts()
    rFonts.set(qn("w:ascii"), font)
    rFonts.set(qn("w:hAnsi"), font)
    rFonts.set(qn("w:eastAsia"), east or BODY_FONT)
    rFonts.set(qn("w:cs"), font)


def add_rich(p, text, size=10.5, color=BODY, bold=False, mono=False,
             font=BODY_FONT, italic=False):
    """Add text with **bold** and `code` inline markup."""
    parts = re.split(r"(\*\*.+?\*\*|`.+?`)", text)
    for part in parts:
        if not part:
            continue
        if part.startswith("**") and part.endswith("**"):
            r = p.add_run(part[2:-2])
            set_run_font(r, size=size, color=color, bold=True, font=font,
                         italic=italic, mono=mono)
        elif part.startswith("`") and part.endswith("`"):
            r = p.add_run(part[1:-1])
            set_run_font(r, size=size - 0.3, color=ACCENT_HI, bold=bold,
                         italic=italic, mono=True)
        else:
            r = p.add_run(part)
            set_run_font(r, size=size, color=color, bold=bold, font=font,
                         italic=italic, mono=mono)
    return p


def border(p, side="bottom", color=ACCENT, sz=8, space=4):
    pPr = p._p.get_or_add_pPr()
    pBdr = pPr.find(qn("w:pBdr"))
    if pBdr is None:
        pBdr = OxmlElement("w:pBdr")
        pPr.insert_element_before(
            pBdr,
            "w:shd", "w:tabs", "w:suppressAutoHyphens", "w:kinsoku",
            "w:wordWrap", "w:overflowPunct", "w:topLinePunct",
            "w:autoSpaceDE", "w:autoSpaceDN", "w:bidi", "w:adjustRightInd",
            "w:snapToGrid", "w:spacing", "w:ind", "w:contextualSpacing",
            "w:mirrorIndents", "w:suppressOverlap", "w:jc", "w:textDirection",
            "w:textAlignment", "w:textboxTightWrap", "w:outlineLvl",
            "w:divId", "w:cnfStyle", "w:rPr", "w:sectPr", "w:pPrChange",
        )
    el = OxmlElement("w:" + side)
    el.set(qn("w:val"), "single")
    el.set(qn("w:sz"), str(sz))
    el.set(qn("w:space"), str(space))
    el.set(qn("w:color"), color)
    pBdr.append(el)


def set_char_spacing(run, twips):
    rPr = run._element.get_or_add_rPr()
    sp = OxmlElement("w:spacing")
    sp.set(qn("w:val"), str(twips))
    rPr.append(sp)


def no_split(table):
    for row in table.rows:
        trPr = row._tr.get_or_add_trPr()
        if trPr.find(qn("w:cantSplit")) is None:
            el = OxmlElement("w:cantSplit")
            el.set(qn("w:val"), "true")
            trPr.append(el)


def style_table(table, border_color=LINE, sz=4, margins=True):
    tbl = table._tbl
    tblPr = tbl.tblPr
    borders = OxmlElement("w:tblBorders")
    for edge in ("top", "left", "bottom", "right", "insideH", "insideV"):
        el = OxmlElement("w:" + edge)
        el.set(qn("w:val"), "single")
        el.set(qn("w:sz"), str(sz))
        el.set(qn("w:space"), "0")
        el.set(qn("w:color"), border_color)
        borders.append(el)
    tblPr.append(borders)
    layout = OxmlElement("w:tblLayout")
    layout.set(qn("w:type"), "fixed")
    tblPr.append(layout)
    if margins:
        mar = OxmlElement("w:tblCellMar")
        for edge, w in (("top", 70), ("left", 110), ("bottom", 70), ("right", 110)):
            el = OxmlElement("w:" + edge)
            el.set(qn("w:w"), str(w))
            el.set(qn("w:type"), "dxa")
            mar.append(el)
        tblPr.append(mar)
    table.alignment = WD_TABLE_ALIGNMENT.CENTER
    no_split(table)


def cell_margins(cell, top=0.08, left=0.11, bottom=0.08, right=0.11):
    tcPr = cell._tc.get_or_add_tcPr()
    mar = OxmlElement("w:tcMar")
    for edge, val in (("top", top), ("left", left), ("bottom", bottom), ("right", right)):
        el = OxmlElement("w:" + edge)
        el.set(qn("w:w"), str(int(val * 567)))
        el.set(qn("w:type"), "dxa")
        mar.append(el)
    tcPr.append(mar)


def cell_border(cell, **edges):
    tcPr = cell._tc.get_or_add_tcPr()
    borders = tcPr.find(qn("w:tcBorders"))
    if borders is None:
        borders = OxmlElement("w:tcBorders")
        tcPr.append(borders)
    for edge, spec in edges.items():
        el = OxmlElement("w:" + edge)
        el.set(qn("w:val"), spec.get("val", "single"))
        el.set(qn("w:sz"), str(spec.get("sz", 4)))
        el.set(qn("w:space"), "0")
        el.set(qn("w:color"), spec.get("color", LINE))
        borders.append(el)


def write_cell(cell, text, size=8.8, color=BODY, bold=False, mono=False,
               align=None, space_after=0.0, line=1.15):
    cell.vertical_alignment = WD_ALIGN_VERTICAL.CENTER
    p = cell.paragraphs[0]
    p.paragraph_format.space_before = Pt(0)
    p.paragraph_format.space_after = Pt(space_after)
    p.paragraph_format.line_spacing = line
    if align is not None:
        p.alignment = align
    add_rich(p, str(text), size=size, color=color, bold=bold, mono=mono)
    return p


def add_table(headers, rows, widths, header=True, size=8.8, first_col_mono=False,
              center_cols=(), header_bg=PANEL_HI, first_col_color=None,
              last_col_align=None):
    ncols = len(widths)
    nrows = len(rows) + (1 if header else 0)
    table = doc.add_table(rows=nrows, cols=ncols)
    table.autofit = False
    style_table(table)
    for i, w in enumerate(widths):
        table.columns[i].width = Cm(w)
        for c in table.columns[i].cells:
            c.width = Cm(w)
    r = 0
    if header:
        row = table.rows[0]
        trPr = row._tr.get_or_add_trPr()
        hdr = OxmlElement("w:tblHeader")
        hdr.set(qn("w:val"), "true")
        trPr.append(hdr)
        for j, h in enumerate(headers):
            c = row.cells[j]
            shade(c, header_bg)
            align = WD_ALIGN_PARAGRAPH.CENTER if j in center_cols else None
            write_cell(c, h, size=8.4, color=ACCENT_HI, bold=True, align=align)
        r = 1
    for i, vals in enumerate(rows):
        row = table.rows[r + i]
        for j, v in enumerate(vals):
            c = row.cells[j]
            shade(c, PANEL if (i % 2 == 0) else "0E131A")
            align = WD_ALIGN_PARAGRAPH.CENTER if j in center_cols else None
            if j == len(vals) - 1 and last_col_align is not None:
                align = last_col_align
            mono = first_col_mono and j == 0
            color = first_col_color if (j == 0 and first_col_color) else BODY
            write_cell(c, v, size=size, color=color, mono=mono, bold=(j == 0 and mono), align=align)
    return table


def spacer(points=4):
    p = doc.add_paragraph()
    p.paragraph_format.space_before = Pt(0)
    p.paragraph_format.space_after = Pt(0)
    p.paragraph_format.line_spacing = 1.0
    r = p.add_run("")
    set_run_font(r, size=points, color=BODY)
    return p


def para(text, size=10.5, color=BODY, bold=False, align=None, space_after=5,
         space_before=0, left_indent=None, line=1.35, mono=False):
    p = doc.add_paragraph()
    p.paragraph_format.space_before = Pt(space_before)
    p.paragraph_format.space_after = Pt(space_after)
    p.paragraph_format.line_spacing = line
    if left_indent is not None:
        p.paragraph_format.left_indent = Cm(left_indent)
    if align is not None:
        p.alignment = align
    add_rich(p, text, size=size, color=color, bold=bold, mono=mono)
    return p


def bullet(text, size=10.5, color=BODY, level=0):
    p = doc.add_paragraph()
    p.paragraph_format.left_indent = Cm(0.55 + 0.55 * level)
    p.paragraph_format.first_line_indent = Cm(-0.35)
    p.paragraph_format.space_after = Pt(3)
    p.paragraph_format.line_spacing = 1.32
    mark = p.add_run("▸ " if level == 0 else "· ")
    set_run_font(mark, size=size - 0.5, color=ACCENT, bold=True)
    add_rich(p, text, size=size, color=color)
    return p


def numbered(num, text, size=10.5):
    p = doc.add_paragraph()
    p.paragraph_format.left_indent = Cm(0.85)
    p.paragraph_format.first_line_indent = Cm(-0.85)
    p.paragraph_format.space_after = Pt(4)
    p.paragraph_format.line_spacing = 1.32
    mark = p.add_run(f"{num:02d}  ")
    set_run_font(mark, size=size, color=ACCENT, bold=True, mono=True)
    add_rich(p, text, size=size, color=BODY)
    return p


def kicker(text, page_break=False, color=ACCENT):
    p = doc.add_paragraph()
    p.paragraph_format.space_before = Pt(2)
    p.paragraph_format.space_after = Pt(2)
    p.paragraph_format.page_break_before = page_break
    p.paragraph_format.keep_with_next = True
    r = p.add_run(text)
    set_run_font(r, size=8.0, color=color, bold=True, mono=True)
    set_char_spacing(r, 24)
    return p


def h1(text, sub=None, num=None, english=None):
    if num is not None:
        kicker(f"{num:02d} // {english}", page_break=True)
    p = doc.add_paragraph()
    p.paragraph_format.space_before = Pt(0)
    p.paragraph_format.space_after = Pt(3)
    p.paragraph_format.keep_with_next = True
    r = p.add_run(text)
    set_run_font(r, size=23, color=TEXT, bold=True, east=BODY_FONT)
    border(p, "bottom", ACCENT, 8, 6)
    if sub:
        q = doc.add_paragraph()
        q.paragraph_format.space_before = Pt(2)
        q.paragraph_format.space_after = Pt(10)
        q.paragraph_format.keep_with_next = True
        add_rich(q, sub, size=9.5, color=DIM)
    return p


def h2(text, color=ACCENT_HI):
    p = doc.add_paragraph()
    p.paragraph_format.space_before = Pt(10)
    p.paragraph_format.space_after = Pt(4)
    p.paragraph_format.keep_with_next = True
    p.paragraph_format.left_indent = Cm(0.26)
    border(p, "left", ACCENT, 16, 8)
    r = p.add_run(text)
    set_run_font(r, size=12.5, color=color, bold=True)
    return p


def h3(text):
    p = doc.add_paragraph()
    p.paragraph_format.space_before = Pt(6)
    p.paragraph_format.space_after = Pt(2)
    p.paragraph_format.keep_with_next = True
    r = p.add_run(text)
    set_run_font(r, size=10.5, color=ACCENT, bold=True, mono=True)
    return p


def callout(title, body, accent=ACCENT, bg="111B26"):
    table = doc.add_table(rows=1, cols=1)
    table.autofit = False
    table.alignment = WD_TABLE_ALIGNMENT.CENTER
    no_split(table)
    cell = table.cell(0, 0)
    cell.width = Cm(USABLE_W)
    shade(cell, bg)
    cell_margins(cell, 0.16, 0.24, 0.16, 0.22)
    cell_border(cell, left={"sz": 18, "color": accent},
                top={"sz": 2, "color": LINE_SOFT}, bottom={"sz": 2, "color": LINE_SOFT},
                right={"sz": 2, "color": LINE_SOFT})
    p1 = cell.paragraphs[0]
    p1.paragraph_format.space_after = Pt(3)
    p1.paragraph_format.line_spacing = 1.1
    r = p1.add_run(title)
    set_run_font(r, size=8.0, color=accent, bold=True, mono=True)
    set_char_spacing(r, 12)
    p2 = cell.add_paragraph()
    p2.paragraph_format.space_after = Pt(0)
    p2.paragraph_format.line_spacing = 1.32
    add_rich(p2, body, size=9.5, color=BODY)
    spacer(5)
    return table


def code_block(text):
    table = doc.add_table(rows=1, cols=1)
    table.autofit = False
    table.alignment = WD_TABLE_ALIGNMENT.CENTER
    no_split(table)
    cell = table.cell(0, 0)
    cell.width = Cm(USABLE_W)
    shade(cell, BG)
    cell_margins(cell, 0.16, 0.24, 0.16, 0.24)
    cell_border(cell,
                left={"sz": 8, "color": ACCENT},
                top={"sz": 4, "color": LINE}, bottom={"sz": 4, "color": LINE},
                right={"sz": 4, "color": LINE})
    p = cell.paragraphs[0]
    p.paragraph_format.space_after = Pt(0)
    p.paragraph_format.line_spacing = 1.15
    r = p.add_run(text)
    set_run_font(r, size=8.8, color=ACCENT_HI, mono=True)
    spacer(5)


def figure(path, caption, width=16.4, caption_align=WD_ALIGN_PARAGRAPH.CENTER):
    path = Path(path)
    table = doc.add_table(rows=1, cols=1)
    table.autofit = False
    table.alignment = WD_TABLE_ALIGNMENT.CENTER
    no_split(table)
    cell = table.cell(0, 0)
    cell.width = Cm(width + 0.32)
    shade(cell, "0D1218")
    cell_margins(cell, 0.12, 0.12, 0.12, 0.12)
    cell_border(cell, top={"sz": 4, "color": LINE}, bottom={"sz": 4, "color": LINE},
                left={"sz": 4, "color": LINE}, right={"sz": 4, "color": LINE})
    p = cell.paragraphs[0]
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    p.paragraph_format.space_after = Pt(0)
    p.paragraph_format.line_spacing = 1.0
    run = p.add_run()
    run.add_picture(str(path), width=Cm(width))
    cap = doc.add_paragraph()
    cap.alignment = caption_align
    cap.paragraph_format.space_before = Pt(3)
    cap.paragraph_format.space_after = Pt(8)
    cap.paragraph_format.line_spacing = 1.15
    r = cap.add_run("FIG.  ")
    set_run_font(r, size=7.5, color=ACCENT, bold=True, mono=True)
    add_rich(cap, caption, size=8.0, color=DIM)
    return table


def figure_grid(items, cols=2, cell_width=8.2, image_width=7.8):
    rows = (len(items) + cols - 1) // cols
    table = doc.add_table(rows=rows, cols=cols)
    table.autofit = False
    table.alignment = WD_TABLE_ALIGNMENT.CENTER
    style_table(table, LINE_SOFT, 4)
    no_split(table)
    for i, (path, cap) in enumerate(items):
        cell = table.cell(i // cols, i % cols)
        cell.width = Cm(cell_width)
        shade(cell, "0D1218")
        p = cell.paragraphs[0]
        p.alignment = WD_ALIGN_PARAGRAPH.CENTER
        p.paragraph_format.space_after = Pt(2)
        p.paragraph_format.line_spacing = 1.0
        p.add_run().add_picture(str(path), width=Cm(image_width))
        q = cell.add_paragraph()
        q.alignment = WD_ALIGN_PARAGRAPH.CENTER
        q.paragraph_format.space_after = Pt(3)
        q.paragraph_format.line_spacing = 1.1
        r = q.add_run("FIG.  ")
        set_run_font(r, size=7, color=ACCENT, bold=True, mono=True)
        add_rich(q, cap, size=7.5, color=DIM)
    return table


def color_swatch_table():
    rows = [
        (BG, "深空底", "#0A0D12", "整页背景、世界层最底层"),
        (PANEL, "面板底", "#10151C", "HUD 与列表容器"),
        (PANEL_HI, "卡片 / 选中底", "#1B2230", "卡片、选中行、标题底"),
        (LINE, "细线", "#2E333D", "1px 边框、分隔、表格线"),
        (TEXT, "正文白", "#E8E6E0", "标题、正文、重要数值"),
        (ACCENT, "雾蓝", "#7DA1DE", "主强调、总控、选中"),
        (ACCENT_HI, "高亮雾蓝", "#ABC2EC", "标题、悬停、焦点"),
        (CYAN, "信息青", "#86BECD", "雷达、信息、冷却"),
        (GREEN, "正常绿", "#82B89D", "增益、正常、成功"),
        (AMBER, "警告琥珀", "#D8B270", "G、警告、待处理"),
        (ROSE, "危险玫瑰", "#DA8A93", "警报、危险、过载"),
        (ENEMY, "敌方暖色", "#DA786E", "敌方、敌方火力、威胁"),
        (NUKE, "核警告黄", "#FFE060", "核弹尾迹、核告警"),
    ]
    table = doc.add_table(rows=len(rows) + 1, cols=4)
    table.autofit = False
    style_table(table)
    widths = [1.2, 3.0, 2.4, 10.4]
    for i, w in enumerate(widths):
        table.columns[i].width = Cm(w)
        for c in table.columns[i].cells:
            c.width = Cm(w)
    headers = ["色板", "角色", "HEX", "在终端中的用法"]
    for j, h in enumerate(headers):
        c = table.rows[0].cells[j]
        shade(c, PANEL_HI)
        write_cell(c, h, size=8.4, color=ACCENT_HI, bold=True,
                   align=WD_ALIGN_PARAGRAPH.CENTER if j == 0 else None)
    for i, (hexv, name, code, use) in enumerate(rows):
        row = table.rows[i + 1]
        row.cells[0].width = Cm(1.2)
        shade(row.cells[0], hexv)
        write_cell(row.cells[0], "", size=8)
        shade(row.cells[1], PANEL if i % 2 == 0 else "0E131A")
        shade(row.cells[2], PANEL if i % 2 == 0 else "0E131A")
        shade(row.cells[3], PANEL if i % 2 == 0 else "0E131A")
        write_cell(row.cells[1], name, size=8.8, color=TEXT)
        write_cell(row.cells[2], code, size=8.8, color=ACCENT_HI, mono=True)
        write_cell(row.cells[3], use, size=8.8, color=BODY)
    return table


def page_number_field(paragraph):
    run = paragraph.add_run()
    set_run_font(run, size=7.5, color=ACCENT_HI, mono=True)
    fld_begin = OxmlElement("w:fldChar")
    fld_begin.set(qn("w:fldCharType"), "begin")
    instr = OxmlElement("w:instrText")
    instr.set(qn("xml:space"), "preserve")
    instr.text = " PAGE "
    fld_sep = OxmlElement("w:fldChar")
    fld_sep.set(qn("w:fldCharType"), "separate")
    txt = OxmlElement("w:t")
    txt.text = "1"
    fld_end = OxmlElement("w:fldChar")
    fld_end.set(qn("w:fldCharType"), "end")
    run._r.append(fld_begin)
    run._r.append(instr)
    run._r.append(fld_sep)
    run._r.append(txt)
    run._r.append(fld_end)


# ---------------------------------------------------------------------------
# document setup
# ---------------------------------------------------------------------------
doc = Document()
section = doc.sections[0]
section.page_width = Cm(21.0)
section.page_height = Cm(29.7)
section.top_margin = Cm(1.7)
section.bottom_margin = Cm(1.7)
section.left_margin = Cm(2.0)
section.right_margin = Cm(2.0)
section.header_distance = Cm(0.8)
section.footer_distance = Cm(0.75)
section.different_first_page_header_footer = True

# page background
bg = OxmlElement("w:background")
bg.set(qn("w:color"), BG)
doc.element.insert(0, bg)
settings = doc.settings.element
dbs = OxmlElement("w:displayBackgroundShape")
settings.append(dbs)

# document properties
doc.core_properties.title = "Project 2606 · 勘探母舰 总控接管手册"
doc.core_properties.subject = "玩法、机制与视觉风格手册"
doc.core_properties.author = "Project 2606"
doc.core_properties.keywords = "Project 2606, 勘探母舰, 总控核心, 接管手册, 殖民地, 核战争"

# Normal style
normal = doc.styles["Normal"]
normal.font.name = BODY_FONT
normal.font.size = Pt(10.5)
normal.font.color.rgb = RGBColor.from_string(BODY)
normal.paragraph_format.line_spacing = 1.35
normal.paragraph_format.space_after = Pt(4)
normal.element.get_or_add_rPr().get_or_add_rFonts().set(qn("w:eastAsia"), BODY_FONT)

# header / footer
header = section.header
hp = header.paragraphs[0]
hp.text = ""
hp.paragraph_format.space_after = Pt(0)
hp.paragraph_format.tab_stops.add_tab_stop(Cm(USABLE_W), WD_TAB_ALIGNMENT.RIGHT)
r = hp.add_run("PROJECT 2606 // CONTROL CORE MANUAL")
set_run_font(r, size=7.2, color=ACCENT, bold=True, mono=True)
set_char_spacing(r, 14)
r = hp.add_run("\tBOOT · CONTROL · DECRYPT")
set_run_font(r, size=7.0, color=DIM, mono=True)
set_char_spacing(r, 10)
border(hp, "bottom", LINE, 4, 3)

footer = section.footer
fp = footer.paragraphs[0]
fp.text = ""
fp.paragraph_format.space_before = Pt(0)
fp.paragraph_format.tab_stops.add_tab_stop(Cm(USABLE_W), WD_TAB_ALIGNMENT.RIGHT)
r = fp.add_run("C4ISR // 2606")
set_run_font(r, size=7.0, color=DIM, mono=True)
r = fp.add_run("\tPAGE  ")
set_run_font(r, size=7.0, color=DIM, mono=True)
page_number_field(fp)

# make first-page header/footer genuinely empty
section.first_page_header.paragraphs[0].text = ""
section.first_page_footer.paragraphs[0].text = ""


# ---------------------------------------------------------------------------
# cover
# ---------------------------------------------------------------------------
spacer(26)
p = doc.add_paragraph()
p.paragraph_format.space_after = Pt(4)
r = p.add_run("C4ISR // CONTROL CORE PROTOCOL // 2606")
set_run_font(r, size=8.0, color=ACCENT, bold=True, mono=True)
set_char_spacing(r, 26)
border(p, "bottom", ACCENT, 10, 7)

p = doc.add_paragraph()
p.paragraph_format.space_before = Pt(14)
p.paragraph_format.space_after = Pt(0)
p.paragraph_format.line_spacing = 0.95
r = p.add_run("PROJECT 2606")
set_run_font(r, size=38, color=ACCENT_HI, bold=True, font="Bahnschrift", east=BODY_FONT)
set_char_spacing(r, 20)

p = doc.add_paragraph()
p.paragraph_format.space_before = Pt(0)
p.paragraph_format.space_after = Pt(8)
p.paragraph_format.line_spacing = 1.0
r = p.add_run("勘探母舰")
set_run_font(r, size=30, color=TEXT, bold=True)

p = doc.add_paragraph()
p.paragraph_format.space_before = Pt(0)
p.paragraph_format.space_after = Pt(4)
r = p.add_run("首次接管手册")
set_run_font(r, size=15, color=TEXT, bold=True)
r = p.add_run("    FIRST BOOT PROTOCOL")
set_run_font(r, size=9.5, color=DIM, mono=True)
set_char_spacing(r, 10)

p = doc.add_paragraph()
p.paragraph_format.space_before = Pt(0)
p.paragraph_format.space_after = Pt(3)
border(p, "bottom", LINE, 4, 2)

p = doc.add_paragraph()
p.paragraph_format.space_before = Pt(4)
p.paragraph_format.space_after = Pt(12)
p.paragraph_format.line_spacing = 1.35
r = p.add_run("总控核心已上线。舰体、舰载机、殖民网络与核武库，\n现已归入你的权限。")
set_run_font(r, size=11.5, color=ACCENT_HI)

figure(SHOTS / "07_ship_zoom.png", "母舰近景：冷色舰体、暖色敌方目标、雷达环与射程读数。", width=15.7)

# cover metadata
meta = [
    ("版本", "Ver 0.1"),
    ("构建", "2026.12"),
    ("平台", "Windows · Python 3.12 · pygame 2.6.1"),
    ("权限", "初次上线的总控核心"),
]
t = doc.add_table(rows=2, cols=4)
t.autofit = False
t.alignment = WD_TABLE_ALIGNMENT.CENTER
style_table(t, LINE_SOFT, 4)
for i, w in enumerate([3.0, 2.7, 6.7, 4.6]):
    t.columns[i].width = Cm(w)
    for c in t.columns[i].cells:
        c.width = Cm(w)
for j, (k, v) in enumerate(meta):
    c1 = t.cell(0, j)
    c2 = t.cell(1, j)
    shade(c1, PANEL_HI)
    shade(c2, PANEL)
    write_cell(c1, k, size=7.2, color=ACCENT, bold=True, mono=True,
               align=WD_ALIGN_PARAGRAPH.CENTER)
    write_cell(c2, v, size=7.6, color=BODY, align=WD_ALIGN_PARAGRAPH.CENTER)

spacer(6)
p = doc.add_paragraph()
p.alignment = WD_ALIGN_PARAGRAPH.CENTER
p.paragraph_format.space_before = Pt(0)
p.paragraph_format.space_after = Pt(0)
r = p.add_run("BOOT  //  CONTROL  //  DECRYPT")
set_run_font(r, size=7.4, color=MUTED, mono=True)
set_char_spacing(r, 32)


# ---------------------------------------------------------------------------
# contents
# ---------------------------------------------------------------------------
kicker("CONTENTS // 目录", page_break=True)
p = doc.add_paragraph()
p.paragraph_format.space_before = Pt(0)
p.paragraph_format.space_after = Pt(8)
r = p.add_run("接管路径")
set_run_font(r, size=23, color=TEXT, bold=True)
border(p, "bottom", ACCENT, 8, 6)

para("本手册由 C4ISR 遗留终端生成，面向初次上线的勘探母舰总控核心。它不是舰员操作说明：舰上不再保留人类指挥席，舰体、LPC、殖民网络与核武库的最高权限均归你。00–06 章是首次接管的最小规程；其余章节是压力升高后逐步开放的子系统档案与运维规范。", size=10, color=DIM)

chapters = [
    ("00", "总控首次上线", "启动 · 首次上线执行 6 项动作", 3),
    ("01", "冷启动与接管", "启动 · 上线目标与第一座殖民地", 4),
    ("02", "舰载终端与态势层", "基础 · 键位、HUD 与面板阅读", 6),
    ("03", "舰体作战规程", "基础 · 移动、武器与幅能", 9),
    ("04", "战区导演与敌对编队", "扩展 · 威胁等级、阶段与随机事件", 12),
    ("05", "舰体装配与 LPC", "基础 · OP、船插与 LPC 编队", 15),
    ("06", "生产终端与 G 结算", "基础 · 订单、价格与库存", 17),
    ("07", "殖民网络：勘探与建设", "基础 · 选址、设施与施工", 19),
    ("08", "殖民网络：人口与航线", "扩展 · 供需、物流与防线", 22),
    ("09", "核指挥链与核冬天", "扩展 · 核阶段、NC3 与核冬天", 26),
    ("10", "档案、遗迹与遗留日志", "档案 · 解锁、遗迹与世界观", 29),
    ("11", "事故报告与存续", "复盘 · 事故报告与存续指令", 30),
    ("12", "2606 终端视觉规范", "规范 · 色彩、字体、形状与地图", 32),
    ("13", "附录", "速查 · 控制台、术语与边界条件", 36),
]
t = doc.add_table(rows=len(chapters), cols=3)
t.autofit = False
t.alignment = WD_TABLE_ALIGNMENT.CENTER
style_table(t, LINE_SOFT, 2)
for i, w in enumerate([1.7, 14.1, 1.2]):
    t.columns[i].width = Cm(w)
    for c in t.columns[i].cells:
        c.width = Cm(w)
for i, (num, title, desc, page) in enumerate(chapters):
    row = t.rows[i]
    c1, c2, c3 = row.cells
    shade(c1, PANEL_HI)
    shade(c2, PANEL if i % 2 == 0 else "0E131A")
    shade(c3, PANEL if i % 2 == 0 else "0E131A")
    c1.paragraphs[0].alignment = WD_ALIGN_PARAGRAPH.CENTER
    c1.vertical_alignment = WD_ALIGN_VERTICAL.CENTER
    p1 = c1.paragraphs[0]
    p1.paragraph_format.space_after = Pt(0)
    p1.paragraph_format.line_spacing = 1.0
    r = p1.add_run(num)
    set_run_font(r, size=13, color=ACCENT, bold=True, mono=True)
    c2.vertical_alignment = WD_ALIGN_VERTICAL.CENTER
    p2 = c2.paragraphs[0]
    p2.paragraph_format.space_after = Pt(0)
    p2.paragraph_format.line_spacing = 1.1
    r = p2.add_run(title)
    set_run_font(r, size=10, color=TEXT, bold=True)
    r = p2.add_run("   " + desc)
    set_run_font(r, size=8.6, color=DIM)
    c3.vertical_alignment = WD_ALIGN_VERTICAL.CENTER
    p3 = c3.paragraphs[0]
    p3.paragraph_format.space_after = Pt(0)
    p3.alignment = WD_ALIGN_PARAGRAPH.CENTER
    r = p3.add_run(str(page))
    set_run_font(r, size=8.2, color=ACCENT, mono=True)

spacer(8)
callout("BOOT ORDER // 调阅顺序", "首次上线：执行 00，然后按 01 → 02 → 03 → 06 → 07 完成接管。星区出现猎杀队、殖民地缺料、核预警时，再调用 04、08、09。12 为 2606 终端视觉规范，供后续扩展界面时参照。")

spacer(6)
para("本手册对应 2026-12 公开构建；数值随版本调整，以终端详情面板与 `README.md` 为准。截图取自当前构建的 1280×720 终端画面，默认“雾蓝”主题。", size=8.5, color=MUTED, align=WD_ALIGN_PARAGRAPH.LEFT)


# ---------------------------------------------------------------------------
# 00 first steps
# ---------------------------------------------------------------------------
h1("总控首次上线", "接管舰体、LPC 与殖民网络", num=0, english="FIRST BOOT")

callout("CONTROL AUTHORITY // 权限确认", "你不是舰员，也不是辅助程序。你是 Project 2606 勘探母舰的总控核心：舰体、舰载机、殖民网络与核武库的最高权限均归你；每一座殖民地、每一条航线、每一次发射，都由你的指令生效。", accent=CYAN)

para("首次上线不必读取全部章节。按以下六项完成接管：先确保本核心在线，再建立第一座殖民地；其余子系统随威胁出现逐步开放。")

h2("首次上线：执行这 6 项动作")
numbered(1, "从停泊区退出，确认舰体控制。`WASD / 方向键` 机动，滚轮调整尺度；优先脱离敌对接触，HULL 不得归零。")
numbered(2, "读取态势：左上 `HULL / SHIELD`，右上 `TRACKS`，右侧 `THREAT`。首次上线只监控这三处。")
numbered(3, "驶入 280m 范围内的待定建设地址（虚线圈与准星），保持静止 4.5 秒完成扫描。")
numbered(4, "按 `C` 打开殖民网络，选中已扫描地址，在 780m 范围内消耗 900 G 建立第一座殖民地。")
numbered(5, "按 `E` 打开生产终端，为舰体排入 1–2 项低成本强化或武器；再按 `TAB` 打开装配界面完成挂载。")
numbered(6, "返回殖民网络界面，依次建设矿业、农业、太空港，启动第一批人口与物资循环。")

h2("上线后 30 分钟")
add_table(
    ["时间", "执行目标"],
    [
        ("0–5 min", "完成舰体机动、炮塔瞄准与开火；空格冻结时间。"),
        ("5–15 min", "完成地址扫描并建立第一座殖民地；启动矿业、农业与太空港。"),
        ("15–30 min", "完成第一批生产订单并装配；升级一次开发等级；开始监控舰队与威胁条。"),
    ],
    [3.0, 14.0],
    first_col_mono=True,
    first_col_color=ACCENT_HI,
)

para("操作键位总表见 2.1。", size=9.5)

callout("暂缓解析 // DEFERRED SYSTEMS", "暂缓解析：幅能（默认关闭）、核战争与 NC3、AESA 相控阵、空间站细节、殖民地姿态（C5 至 C1）、旗舰级目标模块、行政区边界。保持总控在线，先让第一座殖民地获得矿与粮。", accent=GREEN)


# ---------------------------------------------------------------------------
# 01 quick start
# ---------------------------------------------------------------------------
h1("冷启动与接管", "从上线到第一座殖民地", num=1, english="BOOT")

para("Project 2606 不存在预设撤离点。你接管一艘勘探母舰，在敌意持续升高的星区中维持舰体在线、扩展殖民网络，并从遗留档案中还原 2606 工程的记录。以下只确认三项：终端如何启动、本次运行的接管目标、首次上线后一小时的动作顺序。")

callout("ONE RUN, ONE LOOP // 单次运行循环", "探索并扫描建设地址 → 排产装备与升级 → 建立并供给殖民地 → 抵御更高阶段的围剿与核威胁 → 在事故报告中留下本次运行的记录。舰体结构归零即总控离线，系统生成事故报告并终止本次运行；读档不会将后期状态回退到初始强度，威胁、热度与阶段均保留。")

h2("1.1 启动终端")
bullet("宿主环境：Python 3.12 与 pygame 2.6.1；引导程序：`Project 2606 ver.0.1.py`。")
bullet("终端首次启动会自检依赖，缺失时从清华镜像补齐；离线或受限环境可设置 `SKIP_DEPS_CHECK=1` 跳过自检。")
bullet("标准输出在启动时重配置为 UTF-8，避免中文 Windows 控制台因特殊符号中断。")
bullet("`resource/` 资源目录必须与主程序保持相对位置；`resource/sounds` 提供音效，`resource/graphics` 提供舰船、武器、船插与商品图标。")

code_block("python \"Project 2606 ver.0.1.py\"\n\n# 离线跳过依赖检测\n$env:SKIP_DEPS_CHECK = \"1\"")

add_table(
    ["文件", "作用"],
    [
        ("savegame_v10.json", "本次运行状态：总控核心、殖民地、威胁、阶段、核状态等。"),
        ("archive.json", "档案解锁与已读状态，独立于单次运行快照。"),
        ("ui_settings.json", "音量、主题、UI 缩放、减弱动效等终端设置。"),
        ("crash.log", "异常终止时写入：时间、状态快照、traceback 与最近 250 行日志。"),
    ],
    [4.4, 12.6],
)

h2("1.2 接管目标")
para("星区没有预设撤离条件。系统以在线时长、接触清除数、控制资源与峰值威胁评估单次运行，但核心目标始终是让舰体、殖民网络与工业体系在持续升高的压力下保持运转。接管权限可拆为三项相互供给的支柱：")

add_table(
    ["支柱", "总控权限", "失序后果"],
    [
        ("战斗", "控制舰体机动与炮塔转向；用 LPC 与武器火力集中攻击首要目标。", "舰体结构归零，本次运行终止并生成事故报告。"),
        ("建设", "勘探地址、部署殖民地、铺设产业链、修交通与防御，让殖民网络反哺 G 与物资。", "殖民地缺料、停摆、被围剿，甚至失守降级。"),
        ("解密", "遭遇单位、排产、建造、触发事件、拾取遗迹，解锁档案与遗留文本。", "不会直接导致离线，但会错过敌方弱点、机制线索与 2606 工程记录。"),
    ],
    [2.6, 9.5, 4.9],
)

h2("1.3 首次接管流程")
numbered(1, "**读取态势**：屏幕中央为舰体与雷达环；左上读取 HULL / SHIELD / FLUX，左侧读取武器栏，右侧读取接触列表、威胁条与阶段。先确认接近目标与舰体朝向。")
numbered(2, "**搜索建设地址**：地图上带虚线圆与准星的位置为待定建设地址。将舰体驶入 280m 内并保持静止，4.5 秒后完成扫描；扫描完成后才显示星球特性。")
numbered(3, "**部署第一座殖民地**：按 `C` 打开殖民网络；选中已扫描地址，在 780m 内消耗 900 G 建立。初始状态不设殖民地，星区只生成若干待定地址。")
numbered(4, "**铺设基础产业**：优先矿业、农业与太空港；居住区随人口自动升级。开发等级决定设施槽位数量（2 / 4 / 6 / 8 / 12），扩建前先提升开发等级。")
numbered(5, "**补充火力**：按 `E` 打开生产终端下单，订单立即扣除 G、进入生产队列，计时结束后生效；按 `TAB` 进入装配，将武器、船插与 LPC 挂载至母舰。")
numbered(6, "**接管升级后的压力**：P1 封锁、P2 猎杀、P3 合围、P4 战区按时间推进；后期还将面对敌方基地、武库舰与核交换。保持舰体机动、优先拆除高价值目标，确保殖民网络不断粮断料。")

callout("FIRST HOUR // 初始部署节奏", "保持在线 → 扫描地址 → 建立 1 座殖民地 → 矿业 / 农业 / 太空港 → 升级主武器与存续船插 → 再考虑空间站、巡逻队指挥部与核设施。G 紧张时不要同时开启三条队列：生产、施工与围剿编队会同时抽干结算点。", accent=GREEN)


# ---------------------------------------------------------------------------
# 02 controls & interface
# ---------------------------------------------------------------------------
h1("舰载终端与态势层", "键位、HUD 与面板阅读", num=2, english="TERMINAL")

para("HUD 是总控核心的态势层，不是装饰。它把舰体状态置于左上、武器栏置于左侧、接触置于右上、阶段置于右侧、操作提示置于底部。中央战场保持低遮挡；所有面板使用同一套 1px 终端外壳，采用“列表 / 卡片 + 详情 + 滚动”的层级。总控核心应按区域读取状态，而不是逐项检索全部数字。")

h2("2.1 键位")
add_table(
    ["按键", "功能"],
    [
        ("WASD / 方向键", "移动 / 转向。惯性模式下有推力、漂移与转向延迟；直控模式（界面标注：普通街机）为即时移动。"),
        ("空格", "暂停。暂停中按 `O` 打开设置。"),
        ("O", "设置（仅在暂停界面内可用）。"),
        ("I", "背包（INVENTORY）。查看武器、船插、舰载机等；右键或 Delete 可回收。"),
        ("E", "生产终端。面板内 `Q/E` 切大类、`Z/C` 切小类。"),
        ("U", "网络信息（事件日志）。`←→` 切标签，滚轮滚动。"),
        ("H", "核预警核查，核实疑似核发射。"),
        ("TAB", "装配。生产终端内也可按 TAB 跳转。"),
        ("C", "殖民地。先看网络列表，再进入具体建设界面。"),
        ("T", "放飞舰载机编队。"),
        ("R / G", "热诱弹 / 核弹文字选项。`1-9` 或滚轮选择，鼠标指向目标，长按 `ENTER` / `空格` 确认。"),
        ("滚轮", "缩放地图。"),
        ("F1 / ~", "调试控制台。"),
        ("ESC", "关闭面板 / 返回上一层 / 主菜单。"),
    ],
    [3.2, 13.8],
    first_col_mono=True,
    first_col_color=ACCENT_HI,
)

h2("2.2 读 HUD")
add_table(
    ["区域", "内容", "读法"],
    [
        ("左上 VESSEL", "HULL / SHIELD / FLUX / SPD · HDG · OP / 状态灯", "先看盾与结构，再看航向、速度和 OP；幅能默认关闭。"),
        ("左侧 ARMAMENT", "当前武器与射程 / 伤害 / 冷却", "射程内自动开火；炮塔需要转向，换目标前先看这里。"),
        ("右上 TRACKS", "接触列表：型号 / 方位 / 距离 / 结构条", "识别高价值目标：航母、预警机、武库舰、旗舰级目标模块。"),
        ("右上 THREAT / SECTOR", "威胁条、阶段 P0–P4、压力 / 预算", "预算吃满时当轮投放终止；预算越满，下一轮编成越强。"),
        ("右下 NUCLEAR / SOOT", "核阶段、警戒、SOOT 与核冬天档位", "N2 有限核战及以上才是真核战；SOOT 到阈值会压暗世界。"),
        ("左下 RANGEFINDER", "目标的射程、伤害、冷却与命中率", "换目标时先看这里，别对着超射程目标空等。"),
        ("底部", "操作提示、缩放、时间", "面板打开后提示会随上下文切换；右下通知不会盖住底栏。"),
    ],
    [3.5, 7.2, 6.3],
)

h2("2.3 面板与列表")
para("设置、生产、装配、殖民网络、背包、档案库与网络信息均采用“列表 / 卡片 + 详情 + 滚动”的阅读方式：左侧选择条目，右侧显示说明与操作。列表支持滚轮滚动，长列表自动生成滚动条；总控核心无需逐一记忆按键，按面板上下文读取提示行。")
bullet("**生产终端**：6 个大类（装备 / 实弹 / 能量 / 导弹 / 战机 / 后勤），大类下再分小类；卡片显示 `价格 G · 生产秒数`，右侧显示生产队列与当前订单进度。")
bullet("**殖民地**：打开先是网络单列列表（人口 / 增长 / 产出 / 结构 / 特质 / 状态），点开才是建设界面；设施过长会自动滚动，右键可管理 AI 核心、殖民地道具与总督。")
bullet("**网络信息**：`U` 打开，按标签分类（核战 / 殖民地 / 战斗 / 装备 / 档案 / 系统 / 其他），左侧事件列表、右侧最新提示与事件详情。")
bullet("**档案库**：顶部分类标签 + 卡片网格 + 详情页；卡片有“未解锁 / 未读 / 已读”三态。")

h2("2.4 目标识别与设置")
para("`TID` 是目标识别开关。开启后，识别范围内的单位会在右上角显示名称、距离与速度；范围外仅显示 `UNKNOWN`。不得将“无型号回传”误判为“无接触”。")
add_table(
    ["设置项", "可选值", "说明"],
    [
        ("主音量", "0–100%", "影响全部音效。"),
        ("减弱动效", "开 / 关", "关闭震屏、主菜单扫描光带、粒子减半；晕动或低配机器建议开启。"),
        ("界面主题", "雾蓝 / 琥珀 / 紫罗兰", "只更换强调色与高亮色，不改布局；默认雾蓝最接近本手册的视觉。"),
        ("UI 缩放", "100% / 115% / 130%", "放大字号与控件；130% 下部分面板可能偏挤。"),
    ],
    [3.6, 5.6, 7.8],
)
para("设置写入 `ui_settings.json`，不会随存档丢失。")

figure(SHOTS / "01_combat.png", "战斗 HUD：左上舰体状态、左侧武器栏、右上接触列表、右侧威胁、底部操作提示。")

callout("READ THE RING // 雷达缓存", "雷达环上的 `RNG` 为搜索半径，`SCAN` 为接触刷新周期。雷达只绘制最近一次扫描得到的位置；接触移动后，光点会停留在旧坐标。右键识别与武器索敌仍使用真实坐标。光点静止不代表接触已经停火或停止机动。", accent=CYAN)


# ---------------------------------------------------------------------------
# 03 ship & combat
# ---------------------------------------------------------------------------
h1("舰体作战规程", "移动、武器与幅能", num=3, english="COMBAT")

para("作战原则只有一条：在射程内，以匹配的伤害类型命中正确目标；炮塔转向与幅能决定持续输出上限。勘探母舰不是固定炮台，而是需要持续机动、控制交战角度的火力平台。")

h2("3.1 移动：惯性模式与直控模式")
para("设置中可切换两种移动模式。**母舰惯性**保留推力、漂移与转向延迟，转向后舰体会沿原方向滑行；**直控模式（界面标注：普通街机）**为即时移动。惯性模式要求提前量，直控模式适合首次上线或专注殖民网络建设。")
bullet("`T` 放飞舰载机编队以提供额外火力与制空；`R` 热诱弹用于摆脱导弹锁定。")
bullet("保持机动不等于无序规避：沿射程边缘机动，让炮塔保持稳定解算，优于频繁穿越敌方编队。")

h2("3.2 主武器：重型冲击波")
para("母舰自带武器为**重型冲击波**：射程 540，冷却 1.15 秒，伤害 ×1.75，溅射 46，仅在射程内开火；弹药视觉为曳光弹加炮口粒子，**不产生幅能**。它提供稳定基础输出，但不应单独处理高甲目标。")

h2("3.3 炮塔转向存在延迟")
para("主体武器与每门弹道武器均有独立瞄准角；目标改变方向后，炮塔需要重新转向，对准后才开火。转速由武器射速、口径、后坐与质量推算：重炮慢，轻武器快。炮塔朝向仅由目标世界方向决定，不随母舰朝向改变；画面上只显示一条方向指示线。")

callout("AIMING // 换目标会损失持续输出", "频繁切换目标会使炮塔反复转向，纸面射速无法兑现。先集中火力攻击单一目标，待炮口稳定、护盾破裂后再切换。多目标接战时，优先顺序通常为：预警机 → 航母 / 武库舰 → 高爆火力 → 普通护航单位。", accent=AMBER)

h2("3.4 武器体系")
add_table(
    ["类型", "伤害逻辑", "典型用途"],
    [
        ("实弹 · 动能", "对护盾效率高，破盾后迅速转火。", "先手破盾、压制轻型目标。"),
        ("实弹 · 高爆", "对装甲效率高，破甲后伤害更实。", "拆重甲、旗舰级目标模块与空间站。"),
        ("能量", "均衡，适合持续输出；部分会带来幅能压力。", "通用主炮、稳定压血。"),
        ("导弹", "制导 / 齐射 / 独立机制，不产生幅能；弹药有限。", "爆发、点杀、远程压制。"),
        ("舰载机", "独立编队，按角色自动接战；整备与弹药受限制。", "制空、护航、轰炸与支援。"),
    ],
    [3.4, 8.2, 5.4],
)
para("实弹 / 能量 / 导弹武器共 30 余种，按“伤 · 速 · 距 · 效”标注。动能破盾、高爆炸甲、能量均衡、破片清杂；导弹不产生幅能。")

h2("3.5 三种独立机制的导弹")
add_table(
    ["型号", "机制", "使用提示"],
    [
        ("萨博特", "助推段 0.4s 后解体为 4 枚动能穿透体，命中附带 1s EMP 瘫痪。", "对护盾与电子设备都有价值；近距离释放更容易让子弹头全部命中。"),
        ("飓风", "空中 MIRV，一发火箭分裂成 3 枚独立弹头。", "适合覆盖中等距离的多个目标；注意弹头散布。"),
        ("九头蛇", "左右错位出膛，6 枚子弹头归向目标。", "子弹头带轻度归向，散布不会导致整组脱靶；打大目标很稳。"),
    ],
    [2.6, 9.4, 5.0],
    first_col_mono=True,
    first_col_color=ACCENT_HI,
)

h2("3.6 幅能（Flux，可选，默认关闭）")
para("幅能是可选资源约束：上限 100、耗散 10/s、开火后 0.5 秒延迟、满值过载 2.5 秒。过载期间无法开火、移速 −50%，屏幕出现红框。护盾吸收伤害的 10% 转为幅能；船插可改上限、耗散与产生倍率。暂停界面按 `O` 可在本次运行内开关。")
callout("FLUX // 未启用时无需计算", "若设置中未启用幅能，总控无需为“开火是否导致幅能满值”分配算力。启用后，它限制长时间连续压枪：完成一轮射击后暂停半秒，让幅能消散，优于打到过载。", accent=CYAN)


# ---------------------------------------------------------------------------
# 04 enemies & director
# ---------------------------------------------------------------------------
h1("战区导演与敌对编队", "威胁等级、阶段与随机事件", num=4, english="DIRECTOR")

para("敌对编队的投放不随接战次数线性增长。系统通过威胁等级、战区导演与阶段机控制压力：威胁决定掉落与精英比例；导演决定当轮投放战力；阶段决定敌方可用战术。理解这三层，才能解释“为何猎杀队会突然锁定本核心”。")

h2("4.1 威胁等级 0–5")
bullet("威胁等级按在线时长、近期击毁热度与场上敌数累积，**只升不降**。")
bullet("威胁影响编队生成率、掉落倍率与精英出率；等级越高，精英与高价值掉落概率越大。")
bullet("击毁 `AWACS` 预警机仍可执行斩首，使威胁 −1；这是少数能将威胁回压的手段。")

h2("4.2 战区导演：按战力预算投放")
para("敌方按“战力预算”生成：预算 = 时间项 + 本舰战力 × 0.15，并随阶段上浮（1.0 → 1.35）。场上战力达到预算上限时，当轮停止投放；本舰战力提升会直接转化为更多、更重的敌方编成。")
bullet("总控舰体 30 秒内损失 ≥ 20% 结构时，导演会放松 60 秒（预算 ×0.5），避免连续压制导致离线。")
bullet("HUD 右侧 `SECTOR` 行显示当前阶段与“压力 / 预算”。压力接近预算时，下一轮编成通常更强或更密。")
bullet("等级、热度与阶段写入运行快照；读档不会将后期运行回退到初始强度。")

h2("4.3 阶段机 P0–P4")
add_table(
    ["阶段", "起始时间", "新增压力"],
    [
        ("P0 遭遇", "初始", "基础编队与随机接触；完成首次接管。"),
        ("P1 封锁", "240s", "敌方侦测 +10%；压力开始上升。"),
        ("P2 猎杀", "480s", "每 150s 一支猎杀队直扑总控舰体；封锁带出现。"),
        ("P3 合围", "840s", "殖民地可被两路同时围剿；每 240s 投放截击无人机群；旗舰级目标可拆模块出现。"),
        ("P4 战区", "1200s", "预算上浮 35%；猎杀队加入 S300 与密集阵；高强度后期。"),
    ],
    [2.9, 2.4, 11.7],
    first_col_mono=True,
    first_col_color=ACCENT_HI,
)

h2("4.4 封锁带、无人机群、猎杀队与旗舰模块")
bullet("**封锁带**（P2 起）：每 360 秒在“总控舰体 → 最近殖民地”的必经航路上投放一条 2×S300 + 1×密集阵的火线，探测 900m，存在 120 秒后撤离。通过该航路必须先拆除，或绕行。")
bullet("**截击无人机群**（P3 起）：每 240 秒投放一个无人机巢 + 1 架 UAV。UAV 绕舰体盘旋并攻击；巢被摧毁后 UAV 无处回收，自行返航——优先拆除巢体。")
bullet("**猎杀队**：P2 起 2 个战斗单位；P3 增加 1 个精英指挥单位；P4 增加 S300 与密集阵各 1 台。全体带有总控舰体的位置情报。")
bullet("**旗舰可拆模块**（P3 起）：旗舰级目标挂载 2 个模块，每个提供 10% 减伤（最低承伤 55%）；拆光模块后，旗舰才回到常规承伤。优先拆除模块。")
bullet("**围剿编队规模**随本舰战力增长（每 180 战力 +1 台，最多 +2）；P3 起同一轮可同时围剿两座殖民地。")

h2("4.5 敌方航母战斗群与电子战")
para("航母甲板 10、重建 10 秒/架、放飞间隔 6 秒，采用整队放飞而非逐架放飞：侦察机 1 / 战斗机 3 / 攻击机 2 / 电子战机 1，按态势选机种（体系缺情报先补侦察机，总控舰体 LPC 出击时优先制空，近距偏向攻击机）。一个波次在母舰前方楔形展开、共享巡航环，保持编队而非散兵。")
bullet("**电子战机**在 900m 内每架削减 38% 雷达锁定距离，并在 RWR 上制造虚警。")
bullet("电子战机退到 520m 外盘旋；优先打掉它，雷达与锁定会舒服很多。")

h2("4.6 态势感知欺骗（SA 开启时）")
para("SA 是态势感知欺骗机制；启用后，雷达回传不再是确定解：")
bullet("**精度椭圆**：航迹从圆形改为椭圆；电子战机在 800m 内时误差 ×2，情报质量 < 0.5 再 ×1.6。")
bullet("**幽灵航迹**：电子战机会注入朝错误方向移动的假目标（1.2–1.8s 后消失，标 `GHOST`）。")
bullet("**反辐射**：持续开火或雷达锁定会累积 `EMCON`；达到 80% 时，最近的 S300 / 炮兵 / 密集阵 / 自行火炮会朝辐射源打一发导弹，并在 RWR 上告警（冷却 5s）。")

h2("4.7 雷达与相控阵")
para("基础雷达搜索半径 1500m，大于最小缩放（0.55×）时屏幕半对角线约 1334m；屏幕外的隐形目标也能被雷达锁定并在雷达环上显示。生产终端“雷达增强”每级 +150m（5 级）。")
bullet("**接触缓存（非实时）**：雷达环只绘制最近一次扫描到的敌方位置，机械扫描线扫过目标方位时才刷新；下方显示 `SCAN x.xs`。相控阵按更快的整圈周期全量刷新。")
bullet("**雷达转速升级**：生产终端“后勤”新增“雷达转速”（价格 15，成长 1.5，5 级），每级旋转速度 +30%；满 5 级进化为 `AESA` 相控阵雷达：旋转速度再 ×2，隐形目标只要在搜索范围内就立即全向锁定，雷达环变为青色多波束样式并标注 `RNG xxxxm · SCAN xx · AESA`。")

h2("4.8 随机事件")
para("每 60–100 秒在总控 520–900m 内投放一枚事件信标（同时最多 2 枚，55s 后消失）。靠近信标即结算，五类事件均会解锁“事件”档案并写入本次运行记录。")
add_table(
    ["事件", "结算内容"],
    [
        ("补给空投", "G + 25% 维修。"),
        ("求救信号", "伏击 + 260 G。"),
        ("空间异常", "随机传送 + 战利品。"),
        ("商人船", "白拿一件未拥有的船插。"),
        ("敌方内讧", "低结构敌军 + 战利品。"),
    ],
    [3.4, 13.6],
    first_col_mono=True,
    first_col_color=AMBER,
)

callout("DIRECTOR // 何时脱离接触", "导演会在总控舰体 30 秒内损失 ≥ 20% 结构时放松 60 秒，但不会撤回已生成的猎杀队与封锁带。看到 `SECTOR P3/P4`、压力逼近预算、屏幕外出现大面积接触时，先脱离接触、清理追兵，再返回处理殖民地。强行接战只会让结构损失与围剿同时发生。", accent=ROSE)


# ---------------------------------------------------------------------------
# 05 refit & fighters
# ---------------------------------------------------------------------------
h1("舰体装配与 LPC", "OP、船插与 LPC 编队", num=5, english="REFIT")

para("装配界面是母舰的构筑层。OP 限制单舰可挂载的武器与船插；槽位限制武器类型；船插改变舰体属性或机制。LPC 为独立编队，不占武器槽，但占用机库、整备时间与指挥带宽。")

h2("5.1 OP 与槽位")
para("每艘母舰有固定 OP 预算与若干槽位（中弹道 / 小弹道 / 中能量 / 中混合 / 中战机 / 中导弹等，随装配与船插变化）。武器、船插均消耗 OP；装卸后属性即时重算。装配界面左侧为槽位与已装船插，中间为库存与可装列表，右侧为详情与冲突提示。")
bullet("武器可无限生产，但库存有限；生产终端显示 `库存 xN`。")
bullet("船插可装卸；装船插会直接改变属性、槽位或机制（例如“改装机库”会额外生成一条 LPC 机库槽）。")
bullet("背包中右键或 Delete 可回收武器 / 船插，返还 40% 基础价；装备中的船插需先卸下。")

h2("5.2 16 个船插")
para("船插按作用可以粗分为四组（具体数值以终端详情为准）：")
add_table(
    ["方向", "船插"],
    [
        ("存续", "强化隔舱、重型装甲、防爆门、太阳屏蔽"),
        ("护盾 / 幅能", "稳定护盾、安全过载阀、通量线圈、通量分配器、抗通量导管、不稳定注入器"),
        ("机动 / 武器", "副推进器、高精度传感器、扩容弹匣、点防御 AI、装甲武器架"),
        ("航空", "改装机库"),
    ],
    [3.2, 13.8],
    first_col_mono=True,
    first_col_color=ACCENT_HI,
)
callout("HANGAR MOD // 改装机库", "“改装机库”会额外生成一条 LPC 机库槽；卸下时只回收它自身增加的那条，若槽内仍有战机则退回库存。它是将母舰由炮舰改为轻型航母的关键船插。", accent=GREEN)

h2("5.3 舰载机 LPC（16 种）")
add_table(
    ["类别", "机种", "角色"],
    [
        ("拦截机", "黄蜂", "优先咬敌机，争夺制空。"),
        ("战斗机", "短剑、阔剑、钩爪、疣猪", "通用制空与护航。"),
        ("轰炸机", "食人鱼、镰状剑、长弓、闪光、眼镜蛇、匕首、堕落、三叉戟", "对舰 / 对地 heavy 打击，优先打大目标。"),
        ("支援机", "探矿无人机、希腊剑、希腊矛", "随航提供支援。"),
    ],
    [2.4, 9.7, 4.9],
    first_col_mono=True,
    first_col_color=ACCENT_HI,
)

h2("5.4 放飞与整备")
para("装配 LPC 后按 `T` 放飞编队；整备约 20 秒，受“整备加速”影响。弹药耗尽后自动返航回收。舰载机强化与整备加速现已并入 LPC 规程。")
bullet("航母为可选旗舰，并非巡逻舰队必需配置：仅当建立最高指挥部且工业完备度 ≥ 60% 时，巡逻舰队才有 45% 概率编入 1 艘航母。")
bullet("空间站也能挂舰载机：轨道站 1 个机库、作战空间站 2 个、星际堡垒 3 个，每 16 秒放一波、滞空 45 秒。")

figure(SHOTS / "03_refit.png", "装配界面：槽位、库存、船插与 OP 预算；右侧会提示槽位兼容性与当前选中项。")

callout("BUILD // 三种装配取向", "炮舰：主武器 + 点防御 + 存续船插，适合正面推进。航母：改装机库 + 战斗机 / 轰炸机 + 整备加速，让 LPC 先行接战。游击：副推进器 + 高精度传感器 + 导弹，适合侧翼机动与点杀高价值目标。先确定取向，再将 OP 投入其最短板。", accent=CYAN)


# ---------------------------------------------------------------------------
# 06 economy
# ---------------------------------------------------------------------------
h1("生产终端与 G 结算", "订单、价格与库存", num=6, english="ECONOMY")

para("G（星区通用结算点）是殖民网络与舰体共用的唯一硬通货。来源包括击毁、殖民地税收与贸易、事件奖励、开采舰回收；去向包括生产订单、殖民地建设与升级、核设施装填。经济系统的任务不是囤积，而是将 G 转换为可继续产出 G 的舰体与产业能力。")

h2("6.1 生产终端")
para("按 `E` 打开。生产终端分为 6 个大类：装备 / 实弹 / 能量 / 导弹 / 战机 / 后勤；大类下再分小类（小 / 中 / 大，拦截 / 战斗 / 轰炸 / 支援）。界面为 2 列卡片 + 右侧详情，卡片显示 `价格 G · 生产秒数`，右侧显示生产队列与当前订单进度。")
bullet("**排产订单**：立即扣除 G，效果在队列计时结束后生效，不存在即时到货。")
bullet("队列顺序生产；已下单等级计入成长价与生产上限，不能通过连续下单绕过限制。")
bullet("`TAB` 或点右上“前往装配”可直接进装配界面；关闭后回到生产终端。")
bullet("近战武器（剑 / 刀 / 镰刀及其校准件）已从生产终端、升级与装配序列中移除；旧运行快照中的近战武器与槽位将在读档时自动清理。")

h2("6.2 经济倍率")
add_table(
    ["项目", "倍率", "含义"],
    [
        ("基础物价", "×1.60", "武器 / 船插 / LPC / 扩容等基础价格。"),
        ("装备 → 强化", "×3.00", "强化类升级在基础物价上再乘 3.00，合计约为旧版强化价格的 6 倍。"),
        ("殖民地建造 / 升级 / 开发", "×0.45", "殖民地相关费用整体打折，鼓励把G投到产业。"),
    ],
    [5.4, 2.4, 9.2],
)
para("生产与施工时间由 `SHOP_PRODUCTION` 与 `COLONY_CONSTRUCTION` 统一配置。总体原则：新装备生产低于强化成本，殖民地建设低于装备生产；先铺产业，再由产业供给装备。")

h2("6.3 背包与回收")
para("按 `I` 打开背包（INVENTORY），含“船插”页；武器 / 船插可右键或 Delete 回收，返还 40% 基础价。装备中的船插需先卸下。AI 核心与殖民地道具不可回收，只能安装 / 卸下并退回库存。")
callout("SELL // 回收率 40%", "售出仅返还 40% 基础价。不要为切换构筑频繁拆卖；应优先回收：永远用不上的低阶武器、与当前构筑冲突的船插、占用库存的重复 LPC。", accent=AMBER)

figure(SHOTS / "05_shop_mods.png", "生产终端：卡片价格、生产秒数、右侧订单进度与队列。")

callout("QUEUE // 订单不等于战力", "订单会立即扣除 G，效果需等计时结束。排队期间战力不变是正常状态；若即将接战，先确认右侧队列剩余时间，不要把 G 全部押在 30 秒后的升级上。", accent=ROSE)


# ---------------------------------------------------------------------------
# 07 colonies: exploration & construction
# ---------------------------------------------------------------------------
h1("殖民网络：勘探与建设", "选址、设施与施工", num=7, english="COLONY / BUILD")

para("殖民网络是本次运行中期的重心：人口、产业、航运与防御由同一套指令链维系。它把敌方的随机接触升级为有明确目标的围剿。本章规定如何发现、部署与升级殖民地；下一章规定如何维持其运转。")

h2("7.1 从地址到殖民地")
bullet("初始不部署任何殖民地。星区只生成若干**待定建设地址**，每个地址携带 1–4 条星球特性。")
bullet("将舰体驶入地址 280m 内并保持静止，扫描持续 4.5 秒；完成后才揭示特性。之后可在列表中确认是否消耗 900 G 建立殖民地（需在 780m 内）。")
bullet("候选地址持续生成：星区常驻一批待定地址（基础 4 处，每座殖民地 +1，上限 12 处）；殖民地建成或站点被清空后约 6 秒自动补位。")
bullet("新地址以已建殖民地重心为基准，基础距离 1000–1850m；每增加一座殖民地整体外推 120m，并保持 760m 最小间距。")
bullet("地址名耗尽一轮后自动追加编号（如“阿刻戎-2”），因此殖民网络可以无限扩展。")

h2("7.2 16 种星球特性")
para("正面 / 负面特性同时作用于人口、产业产出、造价、流通度与围剿频率。勘探前不显示特性；“先扫描、再决定”是硬性流程，不得见地即建。")
add_table(
    ["", "", "", ""],
    [
        ("肥沃土壤", "富集矿脉", "稀有矿藏", "温和气候"),
        ("宜居生态", "远古废墟", "航道要冲", "有机质富集"),
        ("恒星辐照带", "远古星门", "地质活跃", "严酷环境"),
        ("辐射残留", "矿物贫瘠", "海盗巢穴", "偏远星域"),
    ],
    [4.25, 4.25, 4.25, 4.25],
    header=False,
    size=9.5,
    center_cols=(0, 1, 2, 3),
)

h2("7.3 10 个产业")
add_table(
    ["设施", "作用", "升级 / 分支"],
    [
        ("居住区及基础设施", "人口容纳与自动升级；不能手动用资源建造或升级。", "人口跨 320 / 980 自动升到 II / III。"),
        ("矿业", "产矿石 / 稀有矿石 / 有机物 / 挥发物；每级矿业 +4 艘开采舰。", "受星球特性与重型机械库存影响。"),
        ("太空港", "物流、贸易与航线的关键节点。", "→ 星系际物流中心。"),
        ("冶炼厂", "矿石 → 金属；稀有矿石 → 稀有金属。", "两条线分别开工，两种都够时同时产。"),
        ("重工业", "金属 + 稀有金属 + 有机物 + 挥发物 → 补给 / 重型机械 / 重武器 / 药物。", "→ 轨道工业。"),
        ("轻工业", "金属 + 有机物 → 日用品 / 奢侈品。", "—"),
        ("农业", "食物 / 有机物；受星球特性与核冬天影响。", "—"),
        ("燃料生产", "挥发物 + 有机物 → 燃料。", "—"),
        ("巡逻队指挥部", "独立编成巡逻护卫队，保护本殖民地与航线。", "→ 军事基地 → 最高指挥部。"),
        ("空间站", "弹幕要塞：炮台硬点、主炮、机库与近防。", "轨道站 → 作战空间站 → 星际堡垒。"),
    ],
    [3.3, 9.2, 4.5],
    first_col_mono=True,
    first_col_color=ACCENT_HI,
)

h2("7.4 施工队列与供给槽位")
para("设施新建 / 升级与开发等级提升均先扣除资源并进入该殖民地施工队列，按序计时；完成后等级才生效。施工中的设施保持原等级（新设施不提前占用产出 / 槽位），施工详情与按钮显示目标等级与剩余秒数。")
bullet("新建设施数量受开发等级限制：2 / 4 / 6 / 8 / 12 座；升级已有设施不受限。扩建前必须先提升开发等级。")
bullet("已下单但未建成的新设施会预留供给槽位；失守 / 重建 / 控制台直接设置等级时会清空对应施工任务。")
bullet("生产与施工的计时都由各自队列负责；`time` 调试指令向前跳时间时，也会同步推进队列。")

h2("7.5 设施管理")
para("右键设施行打开管理菜单，可安装 / 卸下 AI 核心（伽马 / 贝塔 / 阿尔法 / 欧米伽）、殖民地道具，以及任命 / 卸下殖民地总督。安装与拆卸均将对应物品退回库存。")
bullet("AI 核心与殖民地道具不可回收，只能管理；总督提供全局或本地加成。")
bullet("每座殖民地各自保有人口、库存、设施、巡逻队与围剿目标；开发程度 / 设施上限按座独立计算。")
bullet("殖民地姿态可在自动 / C5–C1 间手动覆盖（详见第 9 章）；列表与详情显示姿态徽标。")

h2("7.6 围剿与失守")
para("建成空间站或巡逻队指挥部后，敌方会定期组织编队直扑殖民地：首次约 220 秒，之后每 170–280 秒，规模随开发程度 3–7 个单位。敌方索敌严格分级：**总控舰体 > 巡逻舰 > 空间站**，同级取最近。")
bullet("只要掌握总控舰体情报就优先锁定总控；总控舰体脱离探测或未被发现时，才转向巡逻队，最后处理要塞。")
bullet("空间站被击毁后仍需重建殖民地；殖民地本体结构归零不会原地恢复满值。")
bullet("失守后果：开发等级 −1、随机 1 座非居住设施降 1 级、人口 −25%、施工队列清空，重建费涨到 1.8 倍。")

figure(SHOTS / "04_colony.png", "殖民地详情：人口 / 净产出 / 流通度 / 结构；左侧设施列表，右侧库存、产出构成、交通与防御、星球特性。")

callout("BUILD ORDER // 先产业，后防御", "初始最划算的顺序通常为：矿业 → 农业 → 太空港 → 冶炼 / 轻工业 → 巡逻队指挥部 → 空间站。空间站与指挥部会把敌方由“路过接触”升级为“专门围剿”；在产业链未跑通前先行部署，容易陷入“防御建成却无以为继”的循环。", accent=GREEN)


# ---------------------------------------------------------------------------
# 08 colonies: population, industry, trade
# ---------------------------------------------------------------------------
h1("殖民网络：人口、产业与航线", "供需、物流与防线", num=8, english="COLONY / LOGISTICS")

para("殖民地不是“部署即产钱”的建筑，而是依赖原料、人口、流通度与防御共同维护的机器。它每 30 秒结算一次；缺料减产，缺粮掉人口，缺防御遭围剿。以下拆解最易被忽略的链路。")

h2("8.1 人口与生活水平")
bullet("人口增长受交通流通度、星球环境、其他殖民地分流 / 吸引、食物与日用品 / 奢侈品 / 药物供应、生活水平、附近战事影响。")
bullet("敌方在防区附近时增长 ×0.60，交战中 ×0.35——仍能缓慢增长，不会仅因战事被压成负增长；详情页会列出“影响因素”。")
bullet("人口无上限：可随供给与流通度持续增长，只有缺粮、缺日用品、生活水平过低等负面因素才会令增长转为下降（UI 显示“无限”）。")
bullet("人口每 30 秒消耗食物、日用品、奢侈品、药物；日用品 / 奢侈品 / 药物的满足度按 50% / 30% / 20% 加权成生活水平。")
bullet("生活水平越高，正向增长（出生 + 迁入）越快，负向减少（自然减员 + 迁出）越慢；生活水平不足会拖累全部工业产出（归零时 −25%）。")
bullet("人口减少只来自迁出；人员损失仅在殖民地本体遭到实际攻击时发生；全域只剩一座殖民地时不会迁出。")

h2("8.2 14 种殖民地物品")
add_table(
    ["", "", "", ""],
    [
        ("矿石", "稀有矿石", "有机物", "日用品"),
        ("燃料", "食物", "重型机械", "重武器"),
        ("挥发物", "金属", "稀有金属", "药物"),
        ("补给", "奢侈品", "", ""),
    ],
    [4.25, 4.25, 4.25, 4.25],
    header=False,
    size=9.5,
    center_cols=(0, 1, 2, 3),
)

h2("8.3 生产配方")
para("生产每 30 秒结算，缺料按缺口比例减产并在 UI 标“缺料 / 停产”；库存与配方均在设施详情中列明。")
add_table(
    ["设施", "投入", "产出"],
    [
        ("矿业", "—", "矿石 / 稀有矿石 / 有机物 / 挥发物"),
        ("农业", "—", "食物 / 有机物"),
        ("燃料生产", "挥发物 + 有机物", "燃料"),
        ("冶炼厂", "矿石；或稀有矿石", "金属；或稀有金属（两条线分别开工）"),
        ("轻工业", "金属 + 有机物", "日用品 / 奢侈品"),
        ("重工业", "金属 + 稀有金属 + 有机物 + 挥发物", "补给 / 重型机械 / 重武器 / 药物"),
    ],
    [3.2, 7.4, 6.4],
    first_col_mono=True,
    first_col_color=ACCENT_HI,
)

h2("8.4 库存加成与自卫炮台")
bullet("**重型机械库存**：每单位令其他工业效率 +1%（上限 +50%），重工业自身不吃此加成。")
bullet("**重武器库存**：每单位令巡逻队、空间站、殖民地本体的伤害与攻速 +1%（上限 +50%），不随开火消耗。")
bullet("**城区自卫炮台**：每座殖民地本体自带保底武装。基础 2 座，每级开发 +1 座，每 2000 人口 +1 座，单座殖民地上限 10 座；540m 基础射程，每级开发 +45m；伤害与射速受重武器库存加成；不占设施槽、不消耗补给，优先射击射程内最近目标。")

h2("8.5 后勤、维护费与停摆")
bullet("巡逻队指挥部及其升级、空间站每 30 秒消耗补给与重型机械；巡逻舰队按在编舰船数量另耗燃料。")
bullet("后勤不足会降低战备，直接拖慢 / 削弱巡逻队、空间站与殖民地本体的开火，缺料还会暂停补充新巡逻编队。")
bullet("殖民地在每 30 秒结算时按已建设施收维护费（每座 0.4 G）。G 不足时先欠缴，连续 2 次欠缴将停摆（不产出、不抽税）；补缴后自动恢复。")

h2("8.6 交通网络与流通度")
para("殖民地两两之间按距离与设施解锁：**公路**（近距离）、**铁路**（需要冶炼 / 重工业）、**商船航线**（需要太空港）。每条链路有独立流通度，距离越远越低。")
bullet("基础流通度按 `1 - 距离 / 6000m` 衰减，再乘公路 / 铁路 / 航线的种类系数与太空港加成；可达性取各链路有效流通度的加权均值。")
bullet("它直接决定人口增长、贸易税、进口补给与围剿后的恢复速度——离得越远的殖民地越难维系。")
bullet("**封锁**：敌方停留在航线附近（520m）会把该链路的 `blocked` 值推向 1，有效流通度掉到原来的 35% 左右；敌方离开后逐渐恢复。")
bullet("商船为实体单位（每航线 1–2 艘，上限 64 艘），在地图上按航线往返、到港时按目的港缺口搬货并抽税；商船进入敌方 460m 内会持续受损，被击沉后约 26 秒在航线起点重生。")

h2("8.7 自动供需进出口")
para("每座殖民地每轮先按自身需求自动进口——需求来自下一轮产业配方投入、人口口粮与巡逻舰队燃料；进口目标为 `需求 × 1.10`。供应方只出口超过自身 `需求 × 1.10` 与库存 5% 保留线之后的余量，因此进口项为真实缺口，出口项为真实余量。")
bullet("库存面板上的 `↓` 表示本轮进口、`↑` 表示出口、`↕` 表示同轮双向。")
bullet("进出口受链路流通度、封锁与贸易加成影响；没有手动配额，先修路、再保航线。")

h2("8.8 巡逻舰队与开采舰")
bullet("**巡逻队总部各自成军**：基础 2 艘 + 每级 1 艘，上限 6 艘；舰队总量存在全局上限，各总部按殖民地数均分配额，新增殖民地不会挤占前沿舰队配额。")
bullet("舰队生成计时器 4–8 天（1 天 = 1.5 秒，即 6–12 秒一支编队）；总部 I / II / III 每次分别同时组建 1 / 2 / 3 支。HUD 显示 `巡逻队 5/6 [小2 中2 大1]`。")
bullet("编队先选旗舰（航母 > 巡洋 > 驱逐 > 护卫），护航舰挂在旗舰周围的分层环形阵位；平时沿殖民地外圈巡逻，发现威胁时主动前出，无近身威胁时转为护航本殖民地航线上被锁定的商船。")
bullet("**开采舰**：每座殖民地基础 4 艘，每级矿业 +4 艘，单座上限 20 艘。它们飞出殖民地领空（半径 +260m）回收掉落资源，拖回后按价值折算 G（每点约 1.2 G）；离得越远拖得越慢，超出 1400m 不再处理；有护盾与结构，损失后逐步补充。")
bullet("**战损补充**：巡逻舰被击沉会把组建计时器压到 1.5 天内，下一批编制按总部模板补回缺口。")

h2("8.9 围剿、索敌与空间站")
para("巡逻队、空间站、围剿与敌方索敌均按“最近 / 最高价值殖民地”分别处理；围剿编队规模按该殖民地设施价值换算的战力决定。P3 起同一轮可同时围剿两座殖民地。")
bullet("**索敌分级**：总控舰体 > 巡逻舰 > 空间站，同级取最近；所以总控舰体退守家园时看到的是“总控舰体前出 + 巡逻队封堵 + 要塞后方倾泻弹幕”的分层防御。")
bullet("**空间站**：三级轨道站 / 作战空间站 / 星际堡垒；炮台硬点 8 / 12 / 16 座，主炮 1 / 2 / 3 门；弹幕炮台抽样速射武器，重武器与导弹均交由主炮。")
bullet("**结算顺序**：护盾 → 装甲减伤 → 结构；装甲走 `伤害² / (伤害 + 装甲)` 曲线，小口径弹幕几乎打不动要塞，只有高爆 / 破甲重弹才能有效击穿。")
bullet("**脱离接触 5 秒后自修**：结构 16/s、护盾 16/s；敌方撤退即为要塞恢复窗口。")
bullet("**机库**：轨道站 1 / 作战空间站 2 / 星际堡垒 3 个机库，每 16 秒放一波、滞空 45 秒；舰载机走“起飞 → 巡航 → 攻击 → 脱离 → 返航”状态机。")

figure(SHOTS.parent.parent / "tools" / "shots" / "final_territory_overview.png", "殖民地总图：环城街道、九宫格街块、产业园区与不规则行政区色块；人口与产业等级会让城区与园区同步扩张。", width=16.4)

callout("LOGISTICS // 先让链跑通", "殖民地的瓶颈很少是“产量不够”，更多是“原料未到”或“产品运不出去”。净产出下降时，按此顺序核查：缺料 / 停产 → 后勤不足 → 维护费欠缴 → 航线被封锁 → 人口生活水平下降。修一条路、补一艘商船，通常比多建一座工厂更快恢复。", accent=CYAN)


# ---------------------------------------------------------------------------
# 09 nuclear war
# ---------------------------------------------------------------------------
h1("核指挥链与核冬天", "核阶段、NC3 与核冬天", num=9, english="NUCLEAR")

para("核战争是独立于战区阶段 P0–P4 的状态机，拥有 N0–N4 阶段、警戒值 5→0、双方姿态与核冬天后果。它不是“按一下按钮”的即时胜负，而是一段会改变经济、人口、航线与视觉的长期状态。")

h2("9.1 核阶段 N0–N4")
add_table(
    ["阶段", "名称", "敌方核预算倍率", "敌方冷却倍率", "局势"],
    [
        ("N0", "常规", "0.5", "1.35", "常规冲突；武库舰只待命。"),
        ("N1", "危机", "0.8", "1.10", "核对峙与预警；尚未进入实质核战。"),
        ("N2", "有限核战", "1.2", "1.00", "武库舰可装订齐射；核交换成为现实。"),
        ("N3", "战略交换", "1.5", "0.80", "高强度核互射。"),
        ("N4", "核冬天", "0.6", "1.50", "核弹减少，但环境后果主导。"),
    ],
    [1.2, 2.4, 3.6, 3.2, 6.6],
    first_col_mono=True,
    first_col_color=AMBER,
    center_cols=(0, 2, 3),
)
para("警戒值 5→0，数值越小越危险；它会调整敌方核冷却倍率与稳定度惩罚。总控核心首次使用核武器后，警戒上限变为 2；敌方首次使用后，上限变为 3。武库舰在 N0 常规 / N1 危机阶段只待命，不会发射核弹；只有进入 N2 有限核战及以上，或已激活无限制核协议后才齐射。")

h2("9.2 使用核弹（G）")
para("按 `G` 后左侧武器栏原地替换为纯文字核弹选项（母舰库存 / 殖民地发射井、数量、目标坐标、飞行时间与半径），不弹全屏面板，也不暂停当前时间流。`1-9` 或滚轮选择，鼠标指向目标，长按 `ENTER` / `空格` 0.9 秒确认；发射成功、再按 `G` 或 `ESC` 后恢复武器列表。")
bullet("**来源**：母舰库存、殖民地发射井、移动发射车。")
bullet("**核预警核查**：`H` 核实疑似核发射；敌方有 12% 的假警概率，间隔约 120–200 秒；不得对每次警报直接作出发射决策。")
bullet("**拦截**：战略弹基础拦截率 35%，诱饵减半，每弹最多 3 次拦截尝试；战术级保持可靠。")

h2("9.3 自动核反击、移动发射车与 NC3")
para("殖民地建有战略发射井时，核战期间每 26 秒自动选择最近的敌方基地实施核反击（消耗井内弹头；井内弹头按时间与 G 重新装填）。移动发射车车库会刷新多辆绕城机动的发射车，可发射一枚战略核弹，150 秒 / 300 G 重新装填。")
para("核指挥链（NC3）由殖民地现建设施推导：巡逻队指挥部是**指挥节点**，太空港 / 军事基地是**通信节点**，地面防御 / 军事基地是**早期预警**，备用指挥所可顶替指挥与通信。")
add_table(
    ["状态", "触发条件", "后果"],
    [
        ("正常指挥", "指挥节点可用", "自动核反击按 26 秒节拍执行。"),
        ("AUTONOMOUS", "指挥节点全部失效", "发射井在 8–15 秒后自主发射并带目标散布；HUD 的 NUKE 行标出。"),
        ("通信中断", "通信节点全部失效", "自动反击间隔 ×1.6。"),
        ("早期预警失效", "早期预警节点全部失效", "敌方核预警 ×0.72，留给总控核心的反应时间更短。"),
    ],
    [3.3, 5.6, 8.1],
    first_col_mono=True,
    first_col_color=ACCENT_HI,
)

h2("9.4 辐射区与核冬天")
para("辐射区不再只是持续结构损失。污染覆盖殖民地会使工业效率最多 −45%、人口增长最多 −35%；覆盖航线会使流通度进入封锁、依赖进口的产业减产；商船卸货被阻断并在污染区内持续受损，巡逻舰也会受辐射伤害；殖民地污染超过阈值时暂停补充新编队与回港修理。")
para("`SOOT` 达到首档阈值后，世界层叠加随污染程度加重的灰霾与压暗（HUD 保持清晰）；农业 / 人口 / 收入倍率继续按档位生效。")
add_table(
    ["SOOT 档位", "无", "低", "中", "高", "极高"],
    [
        ("阈值", "0", "25", "50", "75", "95"),
        ("农业倍率", "1.00", "0.90", "0.75", "0.60", "0.50"),
        ("人口增长倍率", "1.00", "0.80", "0.65", "0.45", "0.20"),
        ("收入倍率", "1.00", "0.95", "0.85", "0.72", "0.60"),
    ],
    [4.2, 2.56, 2.56, 2.56, 2.56, 2.56],
    first_col_mono=True,
    first_col_color=AMBER,
    center_cols=(1, 2, 3, 4, 5),
)

h2("9.5 敌方基地、武库舰与姿态")
para("每次运行在星区深处生成 3 个类似殖民地的固定敌方基地，设施群包括发射井 / 核工厂 / 机库 / 炮台 / 雷达，有领地圈、结构条、自卫炮与名称。进入核战阶段（N2+）后会主动使用发射井向总控所属殖民地投送核弹，并派出核坦协同装甲集群直扑殖民地。")
bullet("**敌方武库舰**：每次运行至少一艘驻留基地后方，敌方航母战斗群也会编入一艘；保持防区外距离进行远程核齐射，被贴近时向后脱离，不会前出接战。")
bullet("**基地网络**：3 座基地分为 L0 核心 / L1 区域 / L2 前线；L0 被毁触发敌方死手延迟报复，L1 转入 `AUTONOMOUS`（核投送间隔 ×1.5、不再组织核坦协同），L2 失授权停止核投送；存活 L0 / L1 决定敌核预算上限（0.5 + 0.25×L0 + 0.25×L1）。")
bullet("**敌方姿态** P5 常规 → P4 警戒 → P3 核准备 → P2 有限核战 → P1 全面核战，决定可用核战术池、预算倍率与冷却倍率，并显示在 HUD 的 NUCLEAR 行。")
bullet("**殖民地姿态** C5 和平 → C4 民防警戒 → C3 战时管制 → C2 核战生存 → C1 核冬天，自动随核阶段 / 辐射 / 核命中 / SOOT 升级；越往下工业、人口增长与贸易越差，但核爆人口损失更小。殖民地界面按 `P` 可在“自动 / C5..C1”间手动覆盖。")

add_table(
    ["殖民地姿态", "名称", "工业", "人口增长", "贸易", "核爆民防减免"],
    [
        ("C5", "和平", "1.00", "1.00", "1.00", "0%"),
        ("C4", "民防警戒", "0.97", "0.98", "0.95", "10%"),
        ("C3", "战时管制", "0.92", "0.93", "0.88", "20%"),
        ("C2", "核战生存", "0.82", "0.84", "0.74", "35%"),
        ("C1", "核冬天", "0.70", "0.70", "0.60", "45%"),
    ],
    [2.6, 3.8, 2.0, 2.6, 2.0, 4.0],
    first_col_mono=True,
    first_col_color=ACCENT_HI,
    center_cols=(0, 2, 3, 4, 5),
)

figure(SHOTS / "02_nuke.png", "核战画面：核弹尾迹、辐射区、敌方编队与 HUD 的 NUCLEAR / SOOT 行；核爆会把整个世界的色调压暗。")

callout("NUCLEAR // 先保指挥链", "核战中最致命的并非单枚核弹，而是指挥链断裂后的 AUTONOMOUS 与冷却缩短。分散建设指挥 / 通信 / 早期预警节点，保留备用指挥所；在敌方死手触发前优先拆除 L0 与移动发射车。核冬天一旦进入高挡，农业与人口会长期下滑，提前建民防掩体、战略储备库与封闭农业。", accent=ROSE)


# ---------------------------------------------------------------------------
# 10 archive, events & exploration
# ---------------------------------------------------------------------------
h1("档案、遗迹与遗留日志", "解锁、遗迹与世界观", num=10, english="ARCHIVE")

para("档案库是 2606 工程的第二层记录。它不只是图鉴：武器描述、单位背景、世界观长文与文件会解释机制、给出战术暗示，也把 2606 工程从一组数值还原为有历史的世界。")

h2("10.1 档案库结构")
para("档案库 8 个分类：**单位 / 武器 / 船插 / 战机 / 设施 / 事件 / 世界观 / 文件**。遭遇、生产入库、建造、触发事件、拾取时解锁；解锁时右上角单独一行弹出“新档案”提示。")
bullet("**世界观**分类是底图，默认全开、随时可读。")
bullet("卡片显示 `ENEMY-003` 这类档案编号；详情页可 `U` 标记未读、`TAB` 跳转关联档案（事件 ↔ 单位），并显示首次解锁时间。")
bullet("进度持久化在 `archive.json`，不随单次运行快照丢失。")
bullet("**描述两层**：`resource/data/weapon_desc.json`（武器）与 `resource/data/lore_desc.json`（单位 / 船插 / 战机，按档案 eid 索引）提供数值区之后的风味段落；缺失时静默降级为只显示数值。")
bullet("舰船与战机条目采用《远行星号》官方中文图鉴原文（舰船类追加一段“封锁序列无人化改造”），其余单位描述由项目自撰；世界观长文是 `resource/data/LORE/*.txt`（14 篇，头部 `TITLE/CODE/CATEGORY` + `---` 分正文）。")

h2("10.2 遗迹与文件")
para("星区会随机生成遗迹；靠近并保持静止 6 秒，获得 `resource/data/LOGS` 中的文件。遗迹是“文件”分类的主要来源，也是世界观长文的入口。看到遗迹时，先确认周围没有追兵再停：6 秒不动在后期足够让一队猎杀者贴近。")

h2("10.3 随机事件与记录")
para("五类事件信标（补给空投 / 求救信号 / 空间异常 / 商人船 / 敌方内讧）都会解锁“事件”档案并写入本次运行记录。网络信息 `U` 会把触发过的提示按标签分类，便于回看触发记录。")
para("档案也是作战参考：武器描述说明伤害类型与适用场景，单位描述暗示战术角色。遭遇无法处理的敌方时，先查档案——弱点、优先目标、是否存在模块或巢穴，通常已记载在内。")


# ---------------------------------------------------------------------------
# 11 death & survival advice
# ---------------------------------------------------------------------------
h1("事故报告与存续", "事故报告与节奏控制", num=11, english="DEBRIEF")

para("本次运行没有胜利画面，只有一份事故报告。它既是对离线原因的解释，也是下一次接管的路线图——报告中的峰值威胁、击毁构成与离线原因，比“在线时长”更有价值。")

h2("11.1 事故报告 S1")
add_table(
    ["区域", "内容"],
    [
        ("顶部", "在线时长 / 击毁 / 资源 / 峰值威胁。"),
        ("战果明细", "单位 / 旗舰 / 舰船 / 航空器（按击毁分类统计）。"),
        ("右列", "槽位 / OP（带分段条）/ HullMod / 档案解锁。"),
        ("判词与离线原因", "离线原因显示末端伤害类型 + 来源单位；黑匣子读取最后一条运行时快照。"),
        ("核战统计", "核阶段、我方 / 敌方核爆次数、SOOT 与核冬天档位、幸存殖民地数、母舰核库存 / 存活发射井 / 移动发射车数量。"),
    ],
    [3.6, 13.4],
)

h2("11.2 存续建议")
numbered(1, "**保持机动**：贴着射程边缘绕行，用 `Q` 脱离、`F` 承受爆发；频繁换目标会让持续输出打折。")
numbered(2, "**优先拆除高价值目标**：预警机（威胁 −1）、旗舰模块、无人机巢、电子战机、武库舰；它们比普通护航单位更能改变战局。")
numbered(3, "**殖民地选址看特性**：肥沃土壤、温和气候、富集矿脉能省下大量补给；偏远 / 海盗 / 矿物贫瘠会拖慢成长。")
numbered(4, "**避免三条战线同时消耗 G**：生产队列、施工队列、核设施装填会同时扣 G；先让一条链跑通。")
numbered(5, "**核战前先保指挥链**：分散指挥 / 通信 / 早期预警节点，保留备用指挥所；建发射井、民防掩体与战略储备库。")
numbered(6, "**读取日志**：`U` 网络信息按标签记录事件；`H` 核查核预警；`SCAN` 与 `TID` 用于判断接触是真实回波还是诱饵。")

h2("11.3 常见失误")
bullet("**只看结构，不看威胁条**：威胁只升不降，击毁越多、精英越多；必要时用 AWACS 斩首来压级。")
bullet("**把殖民地当作无成本收入源**：它每 30 秒消耗维护费、补给与重型机械；断供会停摆、减产，甚至失守。")
bullet("**在产业链未跑通前部署空间站**：空间站会招来围剿；先有产业，再有要塞。")
bullet("**忽略航线封锁**：敌方停在航线 520m 内就能让流通度掉到 35%，依赖进口的产业会跟着停产。")
bullet("**无节制使用核弹**：首次使用会把警戒上限压到 2，敌方反应更快；SOOT 与核冬天会长期压低收入与人口。")

callout("DEBRIEF // 每次事故都应转为情报", "若离线原因显示“不知道哪来的伤害”，先在事故报告里看末端伤害类型与来源单位，再查对应档案；若死因是“殖民地突然没钱”，检查维护费、欠缴与后勤；若死因是“突然核战”，核对 NUCLEAR / SOOT 与敌方基地网络。每次离线都应让下一次接管更清楚：优先拆什么、建什么、留什么。", accent=AMBER)


# ---------------------------------------------------------------------------
# 12 art style
# ---------------------------------------------------------------------------
h1("2606 终端视觉规范", "色彩、字体、形状与地图", num=12, english="VISUAL LANGUAGE")

para("Project 2606 的视觉并非“太空歌剧”，而是**冷色终端 × 深空战术态势图**：界面像一套 C4ISR 终端，世界像一张实时战术地图。所有元素都在服务同一个问题——“本舰在哪、还剩多少、谁在锁定、能做什么”。理解这套语言，其优先级高于单一配色值。")

h2("12.1 视觉定位")
para("整体参考 dsh-TUI 的“雾蓝”终端风格：低饱和冷色背景、柔雾蓝强调、暖灰正文；1px 细边框、四角刻度、等宽数据字、扫描线与暗角。世界层单独做泛光，界面层保持克制；总控舰体是冷色线稿剪影，敌方是暖色符号——混战中不看文字也能分清敌我。")
bullet("**终端感**：方角、细线、列表 + 详情、等宽编号、四角刻度；不用圆角、不用重阴影。")
bullet("**态势感**：雷达环、方位刻度、射程读数、接触列表、威胁条与阶段行；信息按“现在 / 下一波 / 长期”分层。")
bullet("**叙事感**：档案卡、事故报告、核警告、旧式 CRT 扫描线；让界面像从一艘旧式侦察舰上截获的终端。")

h2("12.2 色彩系统")
para("默认“雾蓝”主题的语义色如下。主题切换（琥珀 / 紫罗兰）只改强调色与高亮色，不改布局；语义关系保持不变。")
color_swatch_table()
para("使用原则：一屏最多一个主强调色，状态色不超过两个；同一色相靠亮度分 4–5 级，而不是增加新颜色。冷色用于总控舰体、信息与正常流程；暖色只留给敌方、危险、G 与核警告。")

h2("12.3 字体与字号")
para("中文使用 **Microsoft YaHei**，ASCII 标签与数值使用 **Consolas**。中文负责阅读，等宽字负责“读数”：按键、编号、坐标、冷却、阶段、HEX 与英文眉标。标题可加字距，正文不加。")
add_table(
    ["层级", "字体", "字号（参考）", "用法"],
    [
        ("大标题", "Microsoft YaHei", "22–30pt", "章标题、封面标题，字重高、字距略开。"),
        ("小标题", "Microsoft YaHei", "12–14pt", "节标题，左侧竖线或底色条。"),
        ("正文", "Microsoft YaHei", "10–11pt", "说明文字，行距 1.3–1.4。"),
        ("数据 / 标签", "Consolas", "7–9pt", "编号、按键、HEX、SCAN、HULL、SECTOR、PAGE。"),
        ("注释", "Microsoft YaHei", "8–9pt", "图注、脚注、次要说明，使用 DIM 灰。"),
    ],
    [2.8, 4.6, 3.2, 6.4],
)

h2("12.4 形状与布局")
bullet("**1px 直角**：按钮、卡片、面板全部方角；选中态用填充 + 边框 + 左侧标记，不只靠颜色。")
bullet("**四角刻度**：面板四角保留短刻度线，作为系列记忆点；标题栏与列表共用同一种外壳。")
bullet("**敌方形状语法**：圆形 / 三角 / 菱形 / 方框区分舰级与角色，暖色描边；总控舰体与友军使用冷色线稿剪影。")
bullet("**数据密度**：HUD 左侧状态、左侧武器、右上接触、右侧阶段、底部提示；中央战场不被常驻面板覆盖。")
bullet("**列表 + 详情**：生产、装配、殖民网络、档案、库存、设置同构；选条目看右侧，不叠加多层弹窗。")
bullet("**标签避让**：世界标签会在右 / 左 / 上 / 下四个方向寻找空位，避开 HUD 保留区与其他标签；识别范围外的单位只显示 `UNKNOWN`。")

h2("12.5 世界与殖民地地图")
para("殖民地地图采用俯视平面总图：中心是带环城街道、九宫格街块、窗灯与广场的城区；外围按已建设施各占一个扇区，每个园区有自己的切角地坪、门房与门灯，并用行业色区分。")
bullet("**农业**：成片条田 + 谷仓筒仓 + 灌溉渠；**矿业**：阶梯矿坑 + 排土场 + 井架 + 选矿厂 + 运矿轨道；**冶炼**：高炉烟囱 + 管廊 + 储罐 + 进料带。")
bullet("**重工业**：装配大厅 + 龙门吊 + 干船坞 + 钢材堆场与铁轨；**轻工业**：仓库群 + 装卸月台 + 集装箱堆场；**太空港**：跑道 + 平移道 + 停机坪 + 塔台 + 货运站。")
bullet("**燃料生产**：罐区围堰 + 管廊 + 冷却塔 + 火炬；**巡逻队指挥部**：营房、机库与停机坪；**空间站**是弹幕要塞，独立于城区。")
bullet("园区尺度随人口放大；产业等级让园区体型与形态同时升级（基准尺寸约每级 +9%，并增加泊位 / 罐组 / 烟囱 / 船坞舰体 / 集装箱堆 / 雷达阵地等）。")
bullet("行政区是**不规则透明色块**：按殖民地半径加权的 Voronoi 分区，相邻两区共用边界；城市肌理会按行政区多边形裁剪，所以两座殖民地相邻时沿同一条折线贴合，不会互相覆盖。")

figure(SHOTS / "04_colony.png", "殖民地详情与地图语言：左列设施、右列库存与产出、底部交通与防御；圆环城市与产业园区用形状与行业色区分。", width=16.0)

h2("12.6 动效与滤镜")
bullet("**扫描线与暗角**：全局 CRT 滤镜，`scanlines_alpha` 约 22；关闭 CRT 时连扫描线与暗角一并跳过。")
bullet("**世界泛光**：只作用于世界层；HUD 保持清晰，避免“整屏发光”导致读数困难。")
bullet("**核冬天**：`SOOT` 达到阈值后，世界层叠加灰霾与压暗，HUD 不变暗；弹道与核尾迹用暖黄，核爆随机三选一音效。")
bullet("**警报**：过载红框、核预警、殖民地受袭用高亮但短暂；通知从右下角淡入淡出，不压底部提示栏。")
bullet("**减弱动效**：关闭震屏、主菜单扫描光带，粒子减半；不影响机制与读数。")

h2("12.7 资产与资源")
para("`resource/graphics` 提供舰船（ships）、武器（weapons）、船插（hullmods）、商品（cargo）、产业（industries）与市场图标；`resource/sounds` 提供 UI、告警、武器、护盾、爆炸、核爆与发射井序列音效。世界中大量单位与殖民地外景由程序化绘制（线框、几何符号、切角地坪、园区），贴图只做识别与质感补充。")
bullet("**图标风格**：舰船 / 船插 / 商品图标尺寸小、对比高、边缘清晰；不把写实照片直接塞进 20px 缩略图。")
bullet("**音效风格**：UI 用短促点击；武器按实弹 / 能量 / 导弹区分；核爆与发射井序列使用更长的环境尾巴。")
bullet("**主题**：雾蓝 / 琥珀 / 紫罗兰三套只换强调色；任何新主题都必须保持同样的语义关系。")

h2("12.8 风格守则")
numbered(1, "冷色界面，暖色敌方；总控舰体与友军永远保持可辨认的冷色线稿。")
numbered(2, "一屏一个主强调色，状态色不超过两个；状态不只靠颜色，还要有形状或位置。")
numbered(3, "线框优先：1px、方角、四角刻度；圆角、重阴影、写实照片都不是这套语言的主角。")
numbered(4, "数据用等宽，中文用雅黑；英文眉标可加字距，正文不加。")
numbered(5, "形状先于文字：雷达环、三角形、菱形、方框先在远处传达角色，再用文字补足。")
numbered(6, "动效服务信息：泛光只给世界层，警报短促，核冬天压暗世界不压暗 HUD。")
numbered(7, "地图是平面总图：城区、园区、行政区、航线都要有“俯视规划图”的秩序感。")
numbered(8, "新增内容沿用既有行业色、图例与档案编号体系，不引入第二套视觉语言。")

figure_grid([
    (SHOTS / "01_combat.png", "战斗 HUD"),
    (SHOTS / "04_colony.png", "殖民地详情"),
    (SHOTS / "05_shop_mods.png", "生产终端"),
    (SHOTS / "03_refit.png", "装配界面"),
], cols=4, cell_width=4.12, image_width=3.9)




# ---------------------------------------------------------------------------
# 13 appendix
# ---------------------------------------------------------------------------
h1("附录", "控制台、术语与已知限制", num=13, english="APPENDIX")

h2("13.1 调试控制台（F1 / ~）")
para("控制台按功能分为七组；输入 `help` 查看分组总览，`help <命令>` 查看单条用法。`Tab` 按上下文补全，`↑↓` 历史，`PgUp/PgDn` 或滚轮滚动，`Ctrl+L` 清屏，`Enter` 执行，`F1/ESC` 关闭。面板顶部显示时间、阶段、威胁、敌方、击毁、G 与结构。")
add_table(
    ["组", "常用命令", "用途"],
    [
        ("系统", "status / stats / save / load / new / pause / clear", "查看状态、存读档、初始化新运行、暂停与清屏。"),
        ("总控", "gold / hp / shield / heal / invuln / god / ohk / speed / damage", "调试资源、结构、无敌、秒杀与速度。"),
        ("世界", "time / threat / phase / hunt / spawn / troop / csg / sortie / elite / awacs / boss / kill / nuke / event / raid", "跳时间、改阶段 / 威胁、投放单位与事件。"),
        ("生产", "production / construct / finish", "查看队列、完成 / 清空 / 调速、免费加单。"),
        ("殖民地", "colony / colonies / pop / facility / items / research / unlock", "查看殖民地、改人口、建设施、解锁档案。"),
        ("装配", "weapon / hullmod / lpc / fit", "发放与装配武器 / 船插 / 舰载机。"),
        ("界面", "open / theme / scale / crt / volume / zoom / list", "开面板、切主题 / 缩放 / CRT / 音量。"),
    ],
    [1.7, 10.7, 4.6],
    first_col_mono=True,
    first_col_color=ACCENT_HI,
)
para("计时 / 雷达相关：`production list|finish [数量]|clear|speed <倍率>|add <商品> [数量]`；`construct list|finish|clear|speed|start <设施> [殖民地序号]`；`finish [production|construction|all] [数量]`；`radar status|contacts|refresh|speed <倍率>`。")

h2("13.2 阶段与时间速查")
add_table(
    ["系统", "节点", "内容"],
    [
        ("战区阶段", "240s / 480s / 840s / 1200s", "P1 封锁 / P2 猎杀 / P3 合围 / P4 战区。"),
        ("猎杀队", "P2 起每 150s", "2 人起，P3 + 精英指挥，P4 + S300 与密集阵。"),
        ("封锁带", "P2 起每 360s", "航路上 2×S300 + 1×密集阵，存在 120s。"),
        ("无人机群", "P3 起每 240s", "无人机巢 + 1 架 UAV；先打巢。"),
        ("核阶段", "N0–N4", "常规 / 危机 / 有限核战 / 战略交换 / 核冬天。"),
        ("核警戒", "5 → 0", "数值越低越危险；首次核使用会压低上限。"),
        ("SOOT", "25 / 50 / 75 / 95", "核冬天档位阈值；影响农业、人口与收入。"),
        ("殖民地围剿", "首次约 220s，之后 170–280s", "规模随开发程度 3–7 单位；P3 起可两路同时。"),
    ],
    [3.2, 6.2, 7.6],
    first_col_mono=True,
    first_col_color=ACCENT_HI,
)

h2("13.3 术语表")
add_table(
    ["术语", "含义"],
    [
        ("C4ISR", "指挥、控制、通信、计算机、情报、监视与侦察；本作界面的视觉母题。"),
        ("HULL / SHIELD", "结构 / 护盾；护盾先吸收伤害，结构归零即总控离线。"),
        ("FLUX", "幅能；可选资源约束，默认关闭。"),
        ("OP", "装配点数；武器、船插与舰载机消耗的预算。"),
        ("LPC", "舰载机（Launchable Craft）；装配后按 T 放飞。"),
        ("HullMod", "船插；改变母舰属性、槽位或机制。"),
        ("CSG", "敌方航母战斗群。"),
        ("AWACS", "预警机；击毁可让威胁等级 −1。"),
        ("S300 / 密集阵", "远程防空与近防系统；封锁带与猎杀队的常见组成。"),
        ("NC3", "核指挥、控制与通信；由殖民地设施推导。"),
        ("AUTONOMOUS", "指挥节点失效后的自主发射模式。"),
        ("AESA", "相控阵雷达；雷达转速满级后的全向即时锁定。"),
        ("RWR", "雷达告警接收机；显示锁定与导弹告警。"),
        ("EMCON", "电磁辐射控制；持续开火 / 锁定会累积，80% 触发反辐射。"),
        ("SOOT", "核冬天烟尘值；25/50/75/95 分档。"),
        ("TID", "目标识别；开启后显示识别范围内单位型号。"),
    ],
    [3.6, 13.4],
    first_col_mono=True,
    first_col_color=ACCENT_HI,
)

h2("13.4 已知限制")
bullet("初始固定生成 4 个待定建设地址，暂不支持扫描新星系 / 多星球；地址数量可在 `COLONY_SITE_CFG[\"count\"]` 调整。")
bullet("巡逻舰队战损后按编队模板整体重建，不是逐舰补充；空间站被击毁后仍需重建殖民地。")
bullet("贸易在已连成链路的殖民地之间按“需求 ×1.10”自动进口、按“需求 ×1.10 与 5% 库存保留线”出口余量，目前没有手动设置进出口配额。")
bullet("档案库的实时缩略图仍缺（图标读静态资源）；随机事件共 5 种，靠近即结算，没有对话选择分支。")
bullet("回收功能仅在背包界面；AI 核心与殖民地道具不可回收；UI 缩放只改字号、不改布局，130% 下面板可能偏挤。")

h2("13.5 版本与反馈")
para("本手册对应 2026-12 的公开构建。终端仍在持续迭代：数值、界面与机制均可能变化；如与手册不一致，以终端内详情面板、`README.md` 与 `docs/` 下的设计文档为准。")
para("项目地址：`https://github.com/CNOceanCat/Project-2606`", size=9, color=ACCENT_HI, mono=True)
para("BOOT // CONTROL // DECRYPT // 2606", size=9, color=ACCENT, bold=True, mono=True, align=WD_ALIGN_PARAGRAPH.CENTER)


# ---------------------------------------------------------------------------
# save
# ---------------------------------------------------------------------------
doc.save(OUT)
print(f"saved: {OUT}")
print(f"paragraphs: {len(doc.paragraphs)}, tables: {len(doc.tables)}, sections: {len(doc.sections)}")
