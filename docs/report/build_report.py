#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Build the course practice report for 中国城市空气质量时空大数据分析.

Usage:
    python docs/report/build_report.py
The cover template is read from the course template (Downloads by default).
Outputs the DOCX next to the project root; convert with LibreOffice to PDF.
"""
from __future__ import annotations

import json
import os
import re
import sys
from pathlib import Path

from docx import Document
from docx.enum.section import WD_SECTION
from docx.enum.style import WD_STYLE_TYPE
from docx.enum.table import WD_ALIGN_VERTICAL, WD_TABLE_ALIGNMENT
from docx.enum.text import WD_ALIGN_PARAGRAPH, WD_TAB_ALIGNMENT, WD_TAB_LEADER
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Cm, Pt, RGBColor

ROOT = Path(__file__).resolve().parents[2]
HERE = Path(__file__).resolve().parent
ASSETS = HERE / "assets"
COVER = Path(os.environ.get("REPORT_COVER", r"C:\Users\hp\Downloads\大数据应用综合实习II 报告封面.docx"))
OUT = ROOT / "实践报告-李嘉雨-202325330112.docx"
PAGES_FILE = HERE / "pages.json"
HEADINGS_FILE = HERE / "headings.json"

INK = "1F2B27"
BODY = "202421"
MUTED = "6E746D"
ACCENT = "9B6A2F"
GOLD = "C08A4A"
LINE = "D9D2C5"
PALE = "F5F1E8"
PALE2 = "FBF9F4"
DARK = "23352F"
WHITE = "FFFFFF"

BODY_EA = "宋体"
HEAD_EA = "微软雅黑"
LATIN = "Times New Roman"

FIG_NO = re.compile(r"^图\s")


def C(hexstr):
    return RGBColor.from_string(hexstr)


# ---------------------------------------------------------------------------
# low-level XML helpers
# ---------------------------------------------------------------------------
PPR_ORDER = [
    "pStyle", "keepNext", "keepLines", "pageBreakBefore", "framePr", "widowControl",
    "numPr", "suppressLineNumbers", "pBdr", "shd", "tabs", "suppressAutoHyphens",
    "kinsoku", "wordWrap", "overflowPunct", "topLinePunct", "autoSpaceDE",
    "autoSpaceDN", "bidi", "adjustRightInd", "snapToGrid", "spacing", "ind",
    "contextualSpacing", "mirrorIndents", "suppressOverlap", "jc", "textDirection",
    "textAlignment", "textboxTightWrap", "outlineLvl", "divId", "cnfStyle", "rPr",
    "sectPr", "pPrChange",
]
TBLPR_ORDER = [
    "tblStyle", "tblpPr", "tblOverlap", "bidiVisual", "tblStyleRowBandSize",
    "tblStyleColBandSize", "tblW", "jc", "tblCellSpacing", "tblInd", "tblBorders",
    "shd", "tblLayout", "tblCellMar", "tblLook", "tblCaption", "tblDescription",
]
TRPR_ORDER = [
    "cnfStyle", "divId", "gridBefore", "gridAfter", "wBefore", "wAfter",
    "cantSplit", "trHeight", "tblHeader", "tblCellSpacing", "jc", "hidden",
]
TCPR_ORDER = [
    "cnfStyle", "tcW", "gridSpan", "hMerge", "vMerge", "tcBorders", "shd", "noWrap",
    "tcMar", "textDirection", "tcFitText", "vAlign", "hideMark", "headers",
    "cellIns", "cellDel", "cellMerge", "tcPrChange",
]


def _lname(el):
    return el.tag.split("}")[-1]


def sort_children(el, order):
    if el is None:
        return
    pos = {n: i for i, n in enumerate(order)}
    kids = list(el)
    kids.sort(key=lambda c: pos.get(_lname(c), len(order) + 1))
    for c in kids:
        el.remove(c)
        el.append(c)


def normalize_document_xml(doc):
    """Put property children into schema order (Word is stricter than LibreOffice)."""
    roots = [doc.element.body]
    for sec in doc.sections:
        for part in (sec.header, sec.footer):
            try:
                roots.append(part._element)
            except Exception:
                pass
    for root in roots:
        for tag, order in (("w:pPr", PPR_ORDER), ("w:rPr", [
            "rStyle", "rFonts", "b", "bCs", "i", "iCs", "caps", "smallCaps", "strike",
            "dstrike", "outline", "shadow", "emboss", "imprint", "noProof", "snapToGrid",
            "vanish", "webHidden", "color", "spacing", "w", "kern", "position", "sz",
            "szCs", "highlight", "u", "effect", "bdr", "shd", "fitText", "vertAlign",
            "rtl", "cs", "em", "lang", "eastAsianLayout", "specVanish", "oMath",
        ]), ("w:tblPr", TBLPR_ORDER), ("w:trPr", TRPR_ORDER), ("w:tcPr", TCPR_ORDER)):
            for el in root.iter(qn(tag)):
                sort_children(el, order)


def set_run_font(run, ea=BODY_EA, ascii_=LATIN, size=None, bold=None,
                 italic=None, color=None):
    run.font.name = ascii_
    rPr = run._element.get_or_add_rPr()
    rFonts = rPr.find(qn("w:rFonts"))
    if rFonts is None:
        rFonts = OxmlElement("w:rFonts")
        rPr.insert(0, rFonts)
    rFonts.set(qn("w:ascii"), ascii_)
    rFonts.set(qn("w:hAnsi"), ascii_)
    rFonts.set(qn("w:eastAsia"), ea)
    rFonts.set(qn("w:cs"), ascii_)
    if size is not None:
        run.font.size = Pt(size)
    if bold is not None:
        run.bold = bold
    if italic is not None:
        run.italic = italic
    if color is not None:
        run.font.color.rgb = C(color)
    return run


def shade_cell(cell, fill):
    tcPr = cell._tc.get_or_add_tcPr()
    for old in tcPr.findall(qn("w:shd")):
        tcPr.remove(old)
    shd = OxmlElement("w:shd")
    shd.set(qn("w:val"), "clear")
    shd.set(qn("w:color"), "auto")
    shd.set(qn("w:fill"), fill)
    tcPr.append(shd)


def cell_margins(cell, top=50, bottom=50, left=90, right=90):
    tcPr = cell._tc.get_or_add_tcPr()
    for old in tcPr.findall(qn("w:tcMar")):
        tcPr.remove(old)
    mar = OxmlElement("w:tcMar")
    for side, val in (("top", top), ("left", left), ("bottom", bottom), ("right", right)):
        e = OxmlElement(f"w:{side}")
        e.set(qn("w:w"), str(val))
        e.set(qn("w:type"), "dxa")
        mar.append(e)
    tcPr.append(mar)


def set_table_borders(table, top="B9B0A1", bottom="B9B0A1", inside="DAD3C6",
                      header="C8A77A", sz_outer=10, sz_inside=4):
    tblPr = table._tbl.tblPr
    for old in tblPr.findall(qn("w:tblBorders")):
        tblPr.remove(old)
    b = OxmlElement("w:tblBorders")
    for side, color, sz in (("top", top, sz_outer), ("left", "auto", 0),
                            ("bottom", bottom, sz_outer), ("right", "auto", 0),
                            ("insideH", inside, sz_inside), ("insideV", "auto", 0)):
        e = OxmlElement(f"w:{side}")
        if sz == 0:
            e.set(qn("w:val"), "nil")
        else:
            e.set(qn("w:val"), "single")
            e.set(qn("w:sz"), str(sz))
            e.set(qn("w:space"), "0")
            e.set(qn("w:color"), color)
        b.append(e)
    tblPr.append(b)


def set_table_cell_margins(table, top=55, bottom=55, left=90, right=90):
    tblPr = table._tbl.tblPr
    for old in tblPr.findall(qn("w:tblCellMar")):
        tblPr.remove(old)
    mar = OxmlElement("w:tblCellMar")
    for side, val in (("top", top), ("left", left), ("bottom", bottom), ("right", right)):
        e = OxmlElement(f"w:{side}")
        e.set(qn("w:w"), str(val))
        e.set(qn("w:type"), "dxa")
        mar.append(e)
    tblPr.append(mar)


def set_table_width(table, widths_cm):
    tblPr = table._tbl.tblPr
    for old in tblPr.findall(qn("w:tblW")):
        tblPr.remove(old)
    tw = OxmlElement("w:tblW")
    tw.set(qn("w:w"), str(int(sum(widths_cm) * 567)))
    tw.set(qn("w:type"), "dxa")
    tblPr.append(tw)


def row_cant_split(row):
    trPr = row._tr.get_or_add_trPr()
    el = OxmlElement("w:cantSplit")
    trPr.append(el)


def row_header(row):
    trPr = row._tr.get_or_add_trPr()
    el = OxmlElement("w:tblHeader")
    trPr.append(el)


def keep_table_with_next(table):
    rows = list(table.rows)
    for r in rows[:-1]:
        for cell in r.cells:
            for p in cell.paragraphs:
                p.paragraph_format.keep_with_next = True


def add_page_field(par, size=8.5, color=MUTED):
    run = par.add_run()
    set_run_font(run, ea=HEAD_EA, size=size, color=color)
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


def add_numpages_field(par, size=8.5, color=MUTED):
    run = par.add_run()
    set_run_font(run, ea=HEAD_EA, size=size, color=color)
    for typ, val in (("begin", None), ("instr", " NUMPAGES "), ("separate", None),
                     ("text", "1"), ("end", None)):
        if typ in ("begin", "separate", "end"):
            e = OxmlElement("w:fldChar")
            e.set(qn("w:fldCharType"), typ)
            run._r.append(e)
        elif typ == "instr":
            e = OxmlElement("w:instrText")
            e.set(qn("xml:space"), "preserve")
            e.text = val
            run._r.append(e)
        else:
            e = OxmlElement("w:t")
            e.text = val
            run._r.append(e)


def add_par_border(par, edge="bottom", color=LINE, sz=4, space=4):
    pPr = par._p.get_or_add_pPr()
    pBdr = pPr.find(qn("w:pBdr"))
    if pBdr is None:
        pBdr = OxmlElement("w:pBdr")
        pPr.append(pBdr)
    e = OxmlElement(f"w:{edge}")
    e.set(qn("w:val"), "single")
    e.set(qn("w:sz"), str(sz))
    e.set(qn("w:space"), str(space))
    e.set(qn("w:color"), color)
    pBdr.append(e)


# ---------------------------------------------------------------------------
# report builder
# ---------------------------------------------------------------------------
class Report:
    def __init__(self, pages=None):
        self.doc = Document(str(COVER))
        self.pages = pages or {}
        self.headings = []           # toc entries: (level, text)
        self.chapter = 0
        self.fig_n = 0
        self.tab_n = 0
        self._setup_cover()
        self._setup_body_styles()

    # ---------------- cover ----------------
    def _setup_cover(self):
        d = self.doc
        ps = d.paragraphs
        # Title block
        p5 = ps[5]
        p5.alignment = WD_ALIGN_PARAGRAPH.CENTER
        p5.paragraph_format.space_before = Pt(16)
        p5.paragraph_format.space_after = Pt(6)
        r = p5.add_run("中国城市空气质量时空大数据分析")
        set_run_font(r, ea=HEAD_EA, ascii_="Calibri", size=20, bold=True, color=INK)
        p6 = ps[6]
        p6.alignment = WD_ALIGN_PARAGRAPH.CENTER
        p6.paragraph_format.space_after = Pt(8)
        r = p6.add_run("——基于 5.44 亿条观测的建模、评估与“岚序”值班台")
        set_run_font(r, ea=BODY_EA, size=11.5, color=MUTED)
        p8 = ps[8]
        p8.alignment = WD_ALIGN_PARAGRAPH.CENTER
        r = p8.add_run("2027 年 1 月")
        set_run_font(r, ea=BODY_EA, size=12, color=MUTED)
        for idx, text in ((9, "姓名　李嘉雨"), (10, "学号　202325330112")):
            p = ps[idx]
            for rr in list(p.runs):
                rr._element.getparent().remove(rr._element)
            r = p.add_run(text)
            set_run_font(r, ea=BODY_EA, size=14, color=BODY)

    # ---------------- body setup ----------------
    def _setup_body_styles(self):
        d = self.doc
        sec = d.add_section(WD_SECTION.NEW_PAGE)
        sec.page_width = Cm(21.0)
        sec.page_height = Cm(29.7)
        sec.left_margin = Cm(1.9)
        sec.right_margin = Cm(1.9)
        sec.top_margin = Cm(1.75)
        sec.bottom_margin = Cm(1.5)
        sec.header_distance = Cm(0.82)
        sec.footer_distance = Cm(0.72)
        self.sec = sec
        self.text_width = 21.0 - 3.8  # 17.2 cm
        # The course cover template turns on a line grid (docGrid type=lines,
        # 15.6 pt pitch).  With 1.5 line spacing every body line would snap to
        # two grid rows (~31 pt), almost doubling the page count.  We keep the
        # template's pages and margins, but switch the body section to free
        # line spacing so 1.5 really means 1.5 x font size.
        grid = sec._sectPr.find(qn("w:docGrid"))
        if grid is not None:
            grid.set(qn("w:type"), "none")

        st = d.styles["Normal"]
        st.font.name = LATIN
        st.font.size = Pt(10.0)
        rPr = st.element.get_or_add_rPr()
        rFonts = rPr.find(qn("w:rFonts"))
        if rFonts is None:
            rFonts = OxmlElement("w:rFonts")
            rPr.insert(0, rFonts)
        rFonts.set(qn("w:ascii"), LATIN)
        rFonts.set(qn("w:hAnsi"), LATIN)
        rFonts.set(qn("w:eastAsia"), BODY_EA)
        st.paragraph_format.line_spacing = 1.16
        st.paragraph_format.space_before = Pt(0)
        st.paragraph_format.space_after = Pt(2)
        st.paragraph_format.alignment = WD_ALIGN_PARAGRAPH.JUSTIFY

        for name, size, before, after in (("Heading 1", 15.2, 0, 6),
                                          ("Heading 2", 10.9, 7, 2.2),
                                          ("Heading 3", 10.0, 4.5, 1.8)):
            try:
                h = d.styles[name]
            except KeyError:
                # The course cover template only carries the styles it uses.
                # Add the missing built-in heading style on the fly.
                h = d.styles.add_style(name, WD_STYLE_TYPE.PARAGRAPH)
                h.base_style = d.styles["Normal"]
            h.font.name = HEAD_EA
            h.font.size = Pt(size)
            h.font.bold = True
            h.font.color.rgb = C(INK)
            hr = h.element.get_or_add_rPr()
            rf = hr.find(qn("w:rFonts"))
            if rf is None:
                rf = OxmlElement("w:rFonts")
                hr.insert(0, rf)
            rf.set(qn("w:ascii"), "Calibri")
            rf.set(qn("w:hAnsi"), "Calibri")
            rf.set(qn("w:eastAsia"), HEAD_EA)
            h.paragraph_format.space_before = Pt(before)
            h.paragraph_format.space_after = Pt(after)
            h.paragraph_format.keep_with_next = True
            h.paragraph_format.line_spacing = 1.25
            h.paragraph_format.alignment = WD_ALIGN_PARAGRAPH.LEFT

        # running header / footer (not linked with the cover section)
        sec.header.is_linked_to_previous = False
        sec.footer.is_linked_to_previous = False
        hp = sec.header.paragraphs[0]
        hp.text = ""
        hp.paragraph_format.tab_stops.add_tab_stop(Cm(17.2), WD_TAB_ALIGNMENT.RIGHT)
        hp.paragraph_format.space_after = Pt(2)
        r = hp.add_run("大数据应用综合实习 II · 实践报告")
        set_run_font(r, ea=HEAD_EA, size=8, color="8B8F87")
        r = hp.add_run("\t中国城市空气质量时空大数据分析")
        set_run_font(r, ea=HEAD_EA, size=8, color="8B8F87")
        add_par_border(hp, "bottom", LINE, 4, 2)
        fp = sec.footer.paragraphs[0]
        fp.text = ""
        fp.paragraph_format.tab_stops.add_tab_stop(Cm(17.2), WD_TAB_ALIGNMENT.RIGHT)
        fp.paragraph_format.space_before = Pt(0)
        r = fp.add_run("李嘉雨 · 202325330112")
        set_run_font(r, ea=HEAD_EA, size=8, color="8B8F87")
        r = fp.add_run("\t第 ")
        set_run_font(r, ea=HEAD_EA, size=8, color="8B8F87")
        add_page_field(fp, 8.5, "4F5852")
        r = fp.add_run(" 页 / 共 ")
        set_run_font(r, ea=HEAD_EA, size=8, color="8B8F87")
        add_numpages_field(fp, 8.5, "4F5852")
        r = fp.add_run(" 页")
        set_run_font(r, ea=HEAD_EA, size=8, color="8B8F87")
        add_par_border(fp, "top", LINE, 4, 5)

    # ---------------- rich text ----------------
    @staticmethod
    def _rich(par, text, size=12, color=BODY, bold=False, italic=False,
              ea=BODY_EA, ascii_=LATIN):
        """Add runs, supporting **bold** and `code`."""
        parts = re.split(r"(\*\*.+?\*\*|`[^`]+`)", text)
        for tok in parts:
            if not tok:
                continue
            if tok.startswith("**") and tok.endswith("**"):
                r = par.add_run(tok[2:-2])
                set_run_font(r, ea=ea, ascii_=ascii_, size=size, bold=True,
                             italic=italic, color=color)
            elif tok.startswith("`") and tok.endswith("`"):
                r = par.add_run(tok[1:-1])
                set_run_font(r, ea="微软雅黑", ascii_="Consolas", size=size - 0.6,
                             bold=False, italic=False, color="77491A")
            else:
                r = par.add_run(tok)
                set_run_font(r, ea=ea, ascii_=ascii_, size=size, bold=bold,
                             italic=italic, color=color)
        return par

    # ---------------- block helpers ----------------
    def body(self, text, indent=True, size=10.0, color=BODY, bold=False,
             after=2.5, before=0, align=WD_ALIGN_PARAGRAPH.JUSTIFY,
             keep_next=False):
        p = self.doc.add_paragraph()
        pf = p.paragraph_format
        pf.alignment = align
        pf.line_spacing = 1.16
        pf.space_before = Pt(before)
        pf.space_after = Pt(after)
        if indent:
            pf.first_line_indent = Cm(0.85)
        pf.keep_with_next = keep_next
        self._rich(p, text, size=size, color=color, bold=bold)
        return p

    def bullets(self, items, size=9.75, after=1.2):
        for it in items:
            p = self.doc.add_paragraph()
            pf = p.paragraph_format
            pf.alignment = WD_ALIGN_PARAGRAPH.JUSTIFY
            pf.line_spacing = 1.14
            pf.left_indent = Cm(0.76)
            pf.first_line_indent = Cm(-0.42)
            pf.space_before = Pt(0)
            pf.space_after = Pt(after)
            r = p.add_run("•  ")
            set_run_font(r, ea=HEAD_EA, size=size, bold=True, color=ACCENT)
            self._rich(p, it, size=size)

    def lead(self, text):
        """A quiet, warm callout at the beginning of each chapter."""
        t = self.doc.add_table(rows=1, cols=1)
        t.alignment = WD_TABLE_ALIGNMENT.CENTER
        t.autofit = False
        cell = t.cell(0, 0)
        cell.width = Cm(17.2)
        shade_cell(cell, PALE2)
        cell_margins(cell, 85, 85, 170, 130)
        tcPr = cell._tc.get_or_add_tcPr()
        borders = OxmlElement("w:tcBorders")
        for side, color, sz, val in (("left", GOLD, 24, "single"), ("top", "ffffff", 0, "nil"),
                                     ("bottom", "ffffff", 0, "nil"), ("right", "ffffff", 0, "nil")):
            e = OxmlElement(f"w:{side}")
            e.set(qn("w:val"), val)
            e.set(qn("w:sz"), str(sz))
            e.set(qn("w:space"), "0")
            e.set(qn("w:color"), color)
            borders.append(e)
        tcPr.append(borders)
        p = cell.paragraphs[0]
        pf = p.paragraph_format
        pf.line_spacing = 1.25
        pf.space_before = Pt(0)
        pf.space_after = Pt(0)
        pf.alignment = WD_ALIGN_PARAGRAPH.JUSTIFY
        r = p.add_run("导读　")
        set_run_font(r, ea=HEAD_EA, size=8.5, bold=True, color=ACCENT)
        self._rich(p, text, size=9.5, color="47524C")
        self._spacer(4)

    def _spacer(self, pts=6):
        p = self.doc.add_paragraph()
        p.paragraph_format.space_before = Pt(0)
        p.paragraph_format.space_after = Pt(0)
        p.paragraph_format.line_spacing = 1.0
        r = p.add_run("")
        set_run_font(r, size=1)
        p.paragraph_format.line_spacing = Pt(pts)
        return p

    def h1(self, title, kicker=None, toc=True):
        self.chapter += 1
        self.fig_n = 0
        self.tab_n = 0
        kicker = kicker or f"CHAPTER {self.chapter:02d}"
        p = self.doc.add_paragraph(style="Heading 1")
        pf = p.paragraph_format
        # Compact report: chapters 2–7 flow on from the previous page (a
        # 26–28 page target leaves no room for seven half-empty chapter-end
        # pages); chapter 1, chapter 8 and chapter 9 still open a fresh page.
        fresh = self.chapter == 1
        pf.page_break_before = fresh
        pf.space_before = Pt(0 if fresh else 15)
        pf.space_after = Pt(5)
        pf.keep_with_next = True
        pf.line_spacing = 1.15
        r = p.add_run(kicker)
        set_run_font(r, ea=HEAD_EA, ascii_="Calibri", size=8.5, bold=True, color=GOLD)
        r.add_break()
        r2 = p.add_run(title)
        set_run_font(r2, ea=HEAD_EA, ascii_="Calibri", size=15.2, bold=True, color=INK)
        add_par_border(p, "bottom", "E3D9C8", 6, 7)
        if toc:
            self.headings.append({"level": 1, "text": title})
        return p

    def h1_special(self, title, kicker, toc=True, fresh=True):
        """Unnumbered back-matter heading (references, appendix)."""
        self.fig_n = 0
        self.tab_n = 0
        p = self.doc.add_paragraph(style="Heading 1")
        pf = p.paragraph_format
        pf.page_break_before = fresh
        pf.space_before = Pt(0 if fresh else 15)
        pf.space_after = Pt(6)
        pf.keep_with_next = True
        pf.line_spacing = 1.15
        r = p.add_run(kicker)
        set_run_font(r, ea=HEAD_EA, ascii_="Calibri", size=8.5, bold=True, color=GOLD)
        r.add_break()
        r2 = p.add_run(title)
        set_run_font(r2, ea=HEAD_EA, ascii_="Calibri", size=16, bold=True, color=INK)
        add_par_border(p, "bottom", "E3D9C8", 6, 7)
        if toc:
            self.headings.append({"level": 1, "text": title})
        return p

    def h2(self, text):
        p = self.doc.add_paragraph(style="Heading 2")
        pf = p.paragraph_format
        pf.space_before = Pt(7)
        pf.space_after = Pt(2.2)
        pf.keep_with_next = True
        pf.line_spacing = 1.2
        r = p.add_run(text)
        set_run_font(r, ea=HEAD_EA, ascii_="Calibri", size=10.9, bold=True, color=INK)
        self.headings.append({"level": 2, "text": text})
        return p

    def h3(self, text):
        p = self.doc.add_paragraph(style="Heading 3")
        pf = p.paragraph_format
        pf.space_before = Pt(5)
        pf.space_after = Pt(2)
        pf.keep_with_next = True
        pf.line_spacing = 1.2
        r = p.add_run(text)
        set_run_font(r, ea=HEAD_EA, ascii_="Calibri", size=10.2, bold=True, color="35453E")
        return p

    def fig(self, name, caption, source="", width=15.2):
        self.fig_n += 1
        width = round(width * 0.82, 2)
        num = f"{self.chapter}-{self.fig_n}" if self.chapter else str(self.fig_n)
        p = self.doc.add_paragraph()
        pf = p.paragraph_format
        pf.alignment = WD_ALIGN_PARAGRAPH.CENTER
        pf.space_before = Pt(4)
        pf.space_after = Pt(2)
        pf.line_spacing = 1.0
        pf.keep_with_next = True
        r = p.add_run()
        r.add_picture(str(ASSETS / name), width=Cm(width))
        cp = self.doc.add_paragraph()
        cpf = cp.paragraph_format
        cpf.alignment = WD_ALIGN_PARAGRAPH.CENTER
        cpf.space_before = Pt(0)
        cpf.space_after = Pt(4)
        cpf.line_spacing = 1.25
        r = cp.add_run(f"图 {num}　")
        set_run_font(r, ea=HEAD_EA, ascii_="Calibri", size=8.5, bold=True, color=ACCENT)
        r = cp.add_run(caption)
        set_run_font(r, ea=HEAD_EA, ascii_="Calibri", size=8.7, color="3D4641")
        if source:
            r = cp.add_run("　" + source)
            set_run_font(r, ea=HEAD_EA, ascii_="Calibri", size=7.8, color="7F867F")
        return cp

    def table(self, caption, headers, rows, widths, aligns=None, source="",
              font=8.0, header_font=7.8, first_col_bold=False):
        self.tab_n += 1
        num = f"{self.chapter}-{self.tab_n}" if self.chapter else str(self.tab_n)
        # caption
        cp = self.doc.add_paragraph()
        cpf = cp.paragraph_format
        cpf.alignment = WD_ALIGN_PARAGRAPH.LEFT
        cpf.space_before = Pt(4)
        cpf.space_after = Pt(2)
        cpf.line_spacing = 1.1
        cpf.keep_with_next = True
        r = cp.add_run(f"表 {num}　")
        set_run_font(r, ea=HEAD_EA, ascii_="Calibri", size=8.4, bold=True, color=ACCENT)
        r = cp.add_run(caption)
        set_run_font(r, ea=HEAD_EA, ascii_="Calibri", size=8.5, color="303A35")

        ncol = len(headers)
        t = self.doc.add_table(rows=1 + len(rows), cols=ncol)
        t.alignment = WD_TABLE_ALIGNMENT.CENTER
        t.autofit = False
        t.allow_autofit = False
        set_table_width(t, widths)
        set_table_borders(t)
        set_table_cell_margins(t)

        aligns = aligns or ["left"] + ["center"] * (ncol - 1)

        def fill_cell(cell, text, header=False, i=0, j=0):
            cell.width = Cm(widths[j])
            cell.vertical_alignment = WD_ALIGN_VERTICAL.CENTER
            p = cell.paragraphs[0]
            pf = p.paragraph_format
            pf.space_before = Pt(0)
            pf.space_after = Pt(0)
            pf.line_spacing = 1.1
            pf.alignment = {"left": WD_ALIGN_PARAGRAPH.LEFT, "center": WD_ALIGN_PARAGRAPH.CENTER,
                            "right": WD_ALIGN_PARAGRAPH.RIGHT}[aligns[j]]
            r = p.add_run(str(text))
            if header:
                set_run_font(r, ea=HEAD_EA, ascii_="Calibri", size=header_font, bold=True, color=WHITE)
            else:
                set_run_font(r, ea=HEAD_EA if (first_col_bold and j == 0) else BODY_EA,
                             ascii_=LATIN, size=font, bold=(first_col_bold and j == 0) or None,
                             color=BODY if not (first_col_bold and j == 0) else INK)

        # header row
        hr = t.rows[0]
        row_header(hr)
        for j, h in enumerate(headers):
            c = hr.cells[j]
            fill_cell(c, h, True)
            shade_cell(c, DARK)

        for i, row in enumerate(rows, start=1):
            tr = t.rows[i]
            row_cant_split(tr)
            for j, val in enumerate(row):
                c = tr.cells[j]
                fill_cell(c, val)
                if i % 2 == 0:
                    shade_cell(c, "F8F5EE")

        # 小表保持整块；长表允许跨页，表头随首行重复，避免留下半页空白。
        if len(rows) <= 5:
            keep_table_with_next(t)
        else:
            for c in hr.cells:
                for p in c.paragraphs:
                    p.paragraph_format.keep_with_next = True

        if source:
            sp = self.doc.add_paragraph()
            spf = sp.paragraph_format
            spf.alignment = WD_ALIGN_PARAGRAPH.LEFT
            spf.space_before = Pt(2)
            spf.space_after = Pt(5)
            spf.line_spacing = 1.2
            r = sp.add_run("数据来源：" + source)
            set_run_font(r, ea=HEAD_EA, ascii_="Calibri", size=7.6, color="7F867F")
        else:
            self._spacer(4)
        return t

    def formula(self, text, num):
        p = self.doc.add_paragraph()
        pf = p.paragraph_format
        pf.alignment = WD_ALIGN_PARAGRAPH.CENTER
        pf.space_before = Pt(3)
        pf.space_after = Pt(3)
        pf.line_spacing = 1.25
        r = p.add_run(text)
        set_run_font(r, ea=BODY_EA, ascii_="Cambria Math", size=11.5, italic=False, color=INK)
        r2 = p.add_run("　　（" + num + "）")
        set_run_font(r2, ea=HEAD_EA, size=9, color=MUTED)
        return p

    def code_block(self, text, size=8.2):
        t = self.doc.add_table(rows=1, cols=1)
        t.alignment = WD_TABLE_ALIGNMENT.CENTER
        t.autofit = False
        c = t.cell(0, 0)
        c.width = Cm(17.2)
        shade_cell(c, "F5F2EB")
        cell_margins(c, 80, 80, 130, 110)
        tcPr = c._tc.get_or_add_tcPr()
        b = OxmlElement("w:tcBorders")
        for side, color, sz, val in (("left", GOLD, 16, "single"), ("top", "ffffff", 0, "nil"),
                                     ("bottom", "ffffff", 0, "nil"), ("right", "ffffff", 0, "nil")):
            e = OxmlElement(f"w:{side}")
            e.set(qn("w:val"), val)
            e.set(qn("w:sz"), str(sz))
            e.set(qn("w:space"), "0")
            e.set(qn("w:color"), color)
            b.append(e)
        tcPr.append(b)
        lines = text.split("\n")
        p = c.paragraphs[0]
        pf = p.paragraph_format
        pf.space_before = Pt(0)
        pf.space_after = Pt(0)
        pf.line_spacing = 1.12
        pf.alignment = WD_ALIGN_PARAGRAPH.LEFT
        for i, line in enumerate(lines):
            r = p.add_run(line)
            set_run_font(r, ea="微软雅黑", ascii_="Consolas", size=size, color="35433C")
            if i < len(lines) - 1:
                r.add_break()
        self._spacer(6)
        return t

    def toc_title(self):
        p = self.doc.add_paragraph()
        pf = p.paragraph_format
        pf.page_break_before = True
        pf.space_before = Pt(0)
        pf.space_after = Pt(2)
        r = p.add_run("CONTENTS")
        set_run_font(r, ea=HEAD_EA, ascii_="Calibri", size=8.5, bold=True, color=GOLD)
        p2 = self.doc.add_paragraph()
        p2.paragraph_format.space_before = Pt(0)
        p2.paragraph_format.space_after = Pt(2)
        r = p2.add_run("目　录")
        set_run_font(r, ea=HEAD_EA, ascii_="Calibri", size=24, bold=True, color=INK)
        add_par_border(p2, "bottom", "E3D9C8", 6, 8)
        p3 = self.doc.add_paragraph()
        p3.paragraph_format.space_before = Pt(4)
        p3.paragraph_format.space_after = Pt(12)
        r = p3.add_run("中国城市空气质量时空大数据分析　｜　实践报告")
        set_run_font(r, ea=HEAD_EA, ascii_="Calibri", size=9, color=MUTED)

    def toc_entries(self):
        """Two-column static TOC with dot leaders; page numbers come from pages.json."""
        items = list(self.headings)
        half = (len(items) + 1) // 2
        left, right = items[:half], items[half:]
        rows = max(len(left), len(right))
        tbl = self.doc.add_table(rows=rows, cols=2)
        tbl.alignment = WD_TABLE_ALIGNMENT.CENTER
        tbl.autofit = False
        set_table_width(tbl, [8.5, 8.5])
        set_table_cell_margins(tbl, 0, 0, 0, 0)
        for ri in range(rows):
            for ci, group in ((0, left), (1, right)):
                cell = tbl.cell(ri, ci)
                cell.width = Cm(8.5)
                cell.vertical_alignment = WD_ALIGN_VERTICAL.TOP
                p = cell.paragraphs[0]
                pf = p.paragraph_format
                pf.space_before = Pt(2.2 if ri == 0 else 0)
                pf.space_after = Pt(0)
                pf.line_spacing = 0.98
                pf.tab_stops.add_tab_stop(Cm(8.3), WD_TAB_ALIGNMENT.RIGHT, WD_TAB_LEADER.DOTS)
                if ri >= len(group):
                    continue
                item = group[ri]
                lvl, text = item["level"], item["text"]
                if lvl == 2:
                    pf.left_indent = Cm(0.45)
                r = p.add_run(text)
                if lvl == 1:
                    set_run_font(r, ea=HEAD_EA, ascii_="Calibri", size=8.8, bold=True, color=INK)
                else:
                    set_run_font(r, ea=HEAD_EA, ascii_="Calibri", size=7.9, color="424B46")
                page = str(self.pages.get(text, "—"))
                r = p.add_run("\t" + page)
                set_run_font(r, ea=HEAD_EA, ascii_="Calibri", size=7.9 if lvl == 2 else 8.4,
                             bold=(lvl == 1), color=ACCENT if lvl == 1 else "4B554F")

    # ---------------- front matter ----------------
    def abstract(self):
        p = self.doc.add_paragraph()
        p.paragraph_format.space_before = Pt(2)
        p.paragraph_format.space_after = Pt(4)
        r = p.add_run("实践报告 · 摘要")
        set_run_font(r, ea=HEAD_EA, ascii_="Calibri", size=8.5, bold=True, color=GOLD)
        p = self.doc.add_paragraph()
        p.paragraph_format.space_before = Pt(0)
        p.paragraph_format.space_after = Pt(2)
        p.paragraph_format.line_spacing = 1.2
        r = p.add_run("中国城市空气质量时空大数据分析")
        set_run_font(r, ea=HEAD_EA, ascii_="Calibri", size=19, bold=True, color=INK)
        p = self.doc.add_paragraph()
        p.paragraph_format.space_before = Pt(0)
        p.paragraph_format.space_after = Pt(8)
        p.paragraph_format.line_spacing = 1.2
        r = p.add_run("——从 5.44 亿条观测到可复现的建模评估与“岚序”值班台")
        set_run_font(r, ea=HEAD_EA, ascii_="Calibri", size=10.5, color=MUTED)
        add_par_border(p, "bottom", "E3D9C8", 6, 8)

        self.abstract_text = [
            "本文以 2014-05-13 至 2026-12-11 全国 391 个城市的逐小时空气质量公开数据为对象，围绕“数据可信—分析可解释—结论可落地”构建端到端分析链路。清洗后的城市—小时—指标长表共 5.44 亿行，原始有效值占 90.73%；经 4,567 个日分区落盘与 DuckDB 查询底座，支撑覆盖度画像、质量检验、缺测插补、24 小时 PM2.5 预测和政策双重差分（DID）评估，并落地为面向值班人员的“岚序”交互系统。",
            "主要发现如下：① 源站 AQI 与 1 小时浓度自洽（8,707 个城市-小时一致率 100%），与 24 小时浓度仅 63.5% 自洽，说明源站 AQI 是实时口径，日均 AQI 需由 24 小时浓度重算。② 覆盖并非稳定的“每年 375 城”：2024、2025 年有效值占比降至 81.5%、80.0%，且 O3_24h 在 2024 年后完全缺失，跨年比较须先控制口径与样本。③ 随机掩蔽 10% 的 PM2.5 插补中，线性插值 RMSE 最低（6.33 μg/m³），邻域与混合方法为 21.64 μg/m³；LightGBM 的 24 小时预测 RMSE 26.64 μg/m³，较持续性基线 30.09 降低 11.5%（skill 0.115），但高值低估明显，个别城市不及基线。④ 武汉封控的主 DID 估计为 −6.01 μg/m³（bootstrap 95% CI [−7.36, −4.50]），但 497 次安慰剂检验 p=0.644；同比 DID 在不同基年/对齐方式下从 −11.12 变为 +21.19 μg/m³，6 组中无一组显著。据此，本文不把该估计解释为封控的净因果效应。",
        ]
        for tx in self.abstract_text:
            self.body(tx, size=10.2, after=2.4)
        self._spacer(4)
        self.stat_band([
            ("5.44 亿行", "全量城市—小时—指标观测"),
            ("90.73%", "原始有效值占比"),
            ("26.64", "24h 预测 RMSE / μg·m⁻³"),
            ("592 / 72", "前端 / 后端正向测试"),
        ])
        p = self.doc.add_paragraph()
        pf = p.paragraph_format
        pf.space_before = Pt(3)
        pf.space_after = Pt(0)
        pf.line_spacing = 1.4
        pf.alignment = WD_ALIGN_PARAGRAPH.JUSTIFY
        r = p.add_run("关键词　")
        set_run_font(r, ea=HEAD_EA, ascii_="Calibri", size=9.2, bold=True, color=ACCENT)
        r = p.add_run("空气质量；时空大数据；数据质量；缺测插补；LightGBM；双重差分；可复现系统")
        set_run_font(r, ea=HEAD_EA, ascii_="Calibri", size=9.2, color="3F4944")
        p = self.doc.add_paragraph()
        pf = p.paragraph_format
        pf.space_before = Pt(1)
        pf.space_after = Pt(0)
        pf.line_spacing = 1.4
        r = p.add_run("代码与复现　")
        set_run_font(r, ea=HEAD_EA, ascii_="Calibri", size=8.5, bold=True, color=ACCENT)
        r = p.add_run("https://github.com/here-forever/china-air-quality-bigdata")
        set_run_font(r, ea=HEAD_EA, ascii_="Calibri", size=8.5, color="3F4944")

    def stat_band(self, items):
        t = self.doc.add_table(rows=1, cols=len(items))
        t.alignment = WD_TABLE_ALIGNMENT.CENTER
        t.autofit = False
        set_table_width(t, [4.3] * len(items))
        # no borders; subtle separators only
        tblPr = t._tbl.tblPr
        b = OxmlElement("w:tblBorders")
        for side in ("top", "left", "bottom", "right", "insideV"):
            e = OxmlElement(f"w:{side}")
            if side == "insideV":
                e.set(qn("w:val"), "single"); e.set(qn("w:sz"), "6"); e.set(qn("w:color"), "E3D9C8")
            else:
                e.set(qn("w:val"), "single"); e.set(qn("w:sz"), "10"); e.set(qn("w:color"), "EDE5D7")
            b.append(e)
        e = OxmlElement("w:insideH"); e.set(qn("w:val"), "nil"); b.append(e)
        tblPr.append(b)
        set_table_cell_margins(t, 90, 85, 130, 100)
        for i, (val, lab) in enumerate(items):
            c = t.cell(0, i)
            c.width = Cm(4.3)
            c.vertical_alignment = WD_ALIGN_VERTICAL.CENTER
            shade_cell(c, "FBF9F4" if i % 2 == 0 else "F5F1E8")
            p = c.paragraphs[0]
            p.paragraph_format.space_before = Pt(0)
            p.paragraph_format.space_after = Pt(0)
            p.paragraph_format.line_spacing = 1.12
            p.paragraph_format.alignment = WD_ALIGN_PARAGRAPH.CENTER
            r = p.add_run(val)
            set_run_font(r, ea=HEAD_EA, ascii_="Calibri", size=16, bold=True, color=INK)
            r.add_break()
            r2 = p.add_run(lab)
            set_run_font(r2, ea=HEAD_EA, ascii_="Calibri", size=7.8, color=MUTED)
        self._spacer(4)

    # ---------------- save ----------------
    def save(self):
        normalize_document_xml(self.doc)
        cp = self.doc.core_properties
        cp.title = "中国城市空气质量时空大数据分析：实践报告"
        cp.author = "李嘉雨"
        cp.subject = "大数据应用综合实习 II 实践报告"
        cp.keywords = "空气质量; 时空大数据; 数据质量; 缺测插补; LightGBM; DID; 岚序"
        cp.comments = "代码仓库：https://github.com/here-forever/china-air-quality-bigdata"
        self.doc.save(str(OUT))
        HEADINGS_FILE.write_text(json.dumps(self.headings, ensure_ascii=False, indent=2), encoding="utf-8")
        print(f"saved {OUT} | {len(self.headings)} toc entries | {len(self.pages)} page numbers")


# ==== CONTENT PART 2 ====

def content(r: Report):
    # ------------------------------------------------------------------
    # 1  引言与问题定义
    # ------------------------------------------------------------------
    r.h1("第 1 章　引言与问题定义", "CHAPTER 01　研究设计")
    r.lead("对一个数据实践而言，最难的部分往往不是把模型跑通，而是说明数据能回答什么、不能回答什么。本章交代选题背景、六个研究问题、主要工作与全文组织。")
    r.h2("1.1　研究背景与选题")
    r.body("自《大气污染防治行动计划》实施以来，我国城市空气质量监测网络逐步实现常态化发布，六项污染物的小时浓度成为公众与研究界共同可用的基础设施[1]。2018 年《打赢蓝天保卫战三年行动计划》进一步把 PM2.5 浓度下降作为约束性目标[2]，空气质量改善从“偶发事件”变成了需要年复一年跟进的长周期任务。既有研究指出，2013—2017 年 PM2.5 的改善主要来自末端治理与能源、产业结构调整[6]；2020 年初的疫情封控又被广泛视为观察交通与生产活动变化的一次自然实验[7,8]。这些工作提示我们：数据本身不足以构成结论，口径、样本与识别假设决定了结论能走多远。")
    r.body("本实践选择“全国城市空气质量”作为对象，原因有三。其一，数据粒度细、跨度长：2014 年 5 月至 2026 年 12 月积累了 5.44 亿行城市—小时—指标观测，足以支撑多种方法的同台比较。其二，指标口径复杂：实时 AQI、24 小时 AQI、24 小时滑动均值与六项污染物并存，天然适合做数据质量与口径审查。其三，空气质量与公众生活直接相关，分析结果可以落到面向值班人员的研判工具上，而不只是停在图表截图里。需要预先说明边界：本文使用公开的城市级小时数据，不含站点坐标、气象条件、人口暴露与政策强度信息，因此结论保持在城市日尺度与公开数据能够支持的范围内。")
    r.h2("1.2　研究问题与分析框架")
    r.body("本文围绕“质量—描述—补全—预测—因果—应用”的阶梯展开，具体分为六个问题（表 1-1）。前一层的结论决定后一层是否值得做：如果 AQI 口径不可靠，后续的趋势和预测就会建立在错误的因变量上；如果覆盖度在年份间发生系统变化，跨年比较就需要先控制样本。")
    r.table(
        "研究问题、方法与对应的主要证据",
        ["编号", "研究问题", "核心方法", "主要证据"],
        [
            ["Q1", "源站 AQI 是何种口径？能否与日均浓度混用？", "按 HJ 633 规则反推；8,707 个城市-小时比对", "1 小时一致率 100%；24 小时口径 63.5%"],
            ["Q2", "十二年数据能否直接跨年比较？", "覆盖度画像；城市-日可用阈值；指标完整率", "有效值 90.73%；2024/2025 降至 81.5%/80.0%；O3_24h 2024 年后缺失"],
            ["Q3", "缺测如何补、能补到什么程度？", "随机掩蔽 10% 的 PM2.5，五种方法对比", "interp RMSE 6.33；spatial/hybrid 21.64；误差高度依赖城市"],
            ["Q4", "能否提前 24 小时预测 PM2.5？", "LightGBM 直接 24h 预测，时间切分，对比持续性基线", "RMSE 26.64 vs 30.09；skill 0.115；高值低估"],
            ["Q5", "封控期间的空气质量变化能否识别为净效应？", "武汉 DID、城市 bootstrap、安慰剂、同比 DID 敏感性", "主 DID −6.01；安慰剂 p=0.644；同比 6 组 0 组显著"],
            ["Q6", "分析如何变成可被值班使用的工作流？", "“岚序”单页系统 + 研判—简报—签发—台账闭环 + 自动化 QA", "9 套 Playwright、592 项检查；后端 72 项测试"],
        ],
        widths=[1.05, 4.55, 5.15, 5.45],
        aligns=["center", "left", "left", "left"],
        source="作者根据本文第 3—8 章结果整理。",
        font=8.4,
    )
    r.body("这六个问题共享一条方法原则：**先检验数据，再做复杂模型；先设定可证伪的评价，再解释结果。**网络图与更高的 R² 不是目标，能在口径审查之后仍然成立的结论才是。")
    r.h2("1.3　主要工作与贡献")
    r.body("本实践的贡献可以概括为五个方面。")
    r.bullets([
        "**一条可重复跑的数据管道。** 从按日抓取、manifest 校验，到宽表转长表、按年/月分区的 Parquet 与 DuckDB 查询底座，再到画像、质量、插补、预测、DID 与 Web 服务，全链路由 `config/settings.yaml` 驱动；换一台机器，按附录 A 的命令即可从公开源重建。",
        "**一份不回避问题的质量画像。** 报告没有只截取 2015—2018 年的高覆盖区间，而是把 2014 年开局缺测、2022 年后的有效值下滑、O3_24h 的整列消失都摆在同一张图上，并说明它们如何改变“能不能比、和谁比”的结论。",
        "**三个各自设定了基线并能被反驳的分析。** 插补对比五种方法并区分“双向插值仅供基准、生产只用历史”；预测对比持续性基线并按城市拆解；政策评估同时报告主 DID、安慰剂与同比 DID 的基年敏感性，最终拒绝了把点估计包装成因果故事的诱惑。",
        "**一个把分析变成工作流的系统。** “岚序”把全国快照、城市详情、24 小时预测、研判简报、签发台账与 13 年城市档案放进同一个值班界面，离线可启动、接口可测试、错误可复现。",
        "**一套面向交付的验证资产。** 592 项前端断言与 72 项后端测试覆盖桌面、移动、键盘、减弱动效、拖拽缩放与持久化；测试记录不仅证明“能跑”，也留下了我们修过哪些问题的证据。",
    ])
    r.h2("1.4　报告组织结构")
    r.body("第 2 章介绍数据来源、全量资产与五层管道；第 3 章回答“数据长什么样”；第 4 章给出质量规则并厘清 AQI 口径；第 5—7 章分别完成缺测插补、24 小时预测与政策 DID；第 8 章介绍“岚序”系统及工程验证；第 9 章总结结论、局限与反思。附录 A 给出复现步骤，附录 B 按课程要求说明 AI 使用情况与比例。")

    # ------------------------------------------------------------------
    # 2  数据来源与数据管道
    # ------------------------------------------------------------------
    r.h1("第 2 章　数据来源与数据管道", "CHAPTER 02　数据底座")
    r.lead("本章交代数据从哪里来、如何组织、规模有多大，以及在真实下载与清洗中遇到的几个工程陷阱。理解这些细节，是后续任何比较能够成立的前提。")
    r.h2("2.1　数据来源与数据边界")
    r.body("数据来自中国空气质量在线监测分析平台公开的全国城市历史空气质量数据镜像[5]。源站按日提供 CSV：每一行是一个“日期 × 小时”，每一列是一个城市，单元格内用 `type` 区分污染物或统计量。原始时间覆盖 2014-05-13 至 2026-12-11，共 4,596 个日历日；字段包含 AQI、PM2.5、PM10、SO2、NO2、CO、O3 及对应的 24 小时均值或 8 小时滑动值，共 15 个指标。")
    r.body("这种“城市级、小时级”的数据具有三个重要边界。第一，它是**城市整体**的监测结果，没有站点信息，不能用来讨论街道尺度的暴露差异，也不能直接套用站点的空间相关模型。第二，它没有气象协变量，无法区分“排放减少”与“有利于扩散的天气”，这直接限制了第 7 章的因果解释强度。第三，城市集合并非固定不变：十二年里共出现 391 个城市标签，最新一年是 375 个，某些年份的退出、进入会改变均值。**任何“全国平均”的跨年比较，都必须同时说明城市样本。**")
    r.h2("2.2　数据资产规模")
    r.body("全量数据在 2026-12-12 完成落盘，规模与质量概况见表 2-1。这里的“有效”指非空且通过物理边界检查的数值；“可用”是另一个更严格的口径，要求一个城市-日至少有 18 个有效小时。二者在后文的覆盖度分析中会反复出现。")
    r.table(
        "全量数据资产总览（2014-05-13 至 2026-12-11）",
        ["项目", "数值", "说明"],
        [
            ["观测时段", "2014-05-13 — 2026-12-11", "2026 年为不完整年，截至 12 月 11 日"],
            ["日历日 / 日分区", "4,596 / 4,567", "缺 29 个日期：16 天源站 404，13 天源站仅 15—90 行"],
            ["长表行数", "543,714,004", "城市 × 小时 × 指标；一行一个标量"],
            ["应有值 / 有效值", "599,295,456 / 543,714,004", "有效值占比 90.73%"],
            ["城市", "391 个（曾出现）；375 个（2026 年）", "城市口径随年份变化，见 §3.1"],
            ["城市-日 / 可用城市-日", "1,693,433 / 1,572,023", "可用 = 当日有效小时 ≥ 18；占 92.8%"],
            ["ODS / DWD", "0.56 GB / 667 MB", "4,567 个 .csv.gz；Parquet zstd，按年、月分区"],
            ["DuckDB 查询底座", "1.57 GB", "obs 5.44 亿行；daily 2,344 万行；cover 169 万行"],
        ],
        widths=[3.1, 5.0, 8.1],
        aligns=["left", "left", "left"],
        source="results/tables/profile_by_year.csv；data/build_report；docs/数据说明.md。",
        font=8.6,
    )
    r.h2("2.3　分层数据管道")
    r.body("整条链路按“ODS → DWD → 查询底座 → 分析层 → 服务与交互”五层组织（图 2-1）。分层的意义不只是目录整齐：每一层只做一件事，并用可检查的产物衔接下一层，出问题时可以定位到具体一层，而不必重跑全部流程。")
    r.fig("fig_pipeline.jpg", "“岚序”数据工程的五层管道、两道质量闸门与可复现证据", "作者自绘；数字来自本次全量实测。", width=16.0)
    r.bullets([
        "**原始层 ODS。** `scripts/01_download.py` 按日期下载 CSV，检查表头与行数，gzip 落盘并写入 manifest（URL、HTTP 状态、字节数、sha256、尝试次数）。下载遵循退避重试与并发上限，最终 4,567 个分区成功、29 个日期被明确记录为缺失，而不是静默跳过。",
        "**清洗层 DWD。** `scripts/02_build.py` 把宽表 melt 成长表，统一日期与类型字段，按年/月写 Parquet（zstd）。这一步把“有 360 列、命名随年份变化”的原始文件变成稳定的六列模式，查询端不再关心原始列顺序。",
        "**查询底座。** `scripts/build_service.py` 把全量分区登记为 DuckDB 视图，并派生 daily 与 cover 两张小表；DuckDB 直接扫描 Parquet，单城十二年序列查询约 40 ms，避免把 5.44 亿行读进内存。",
        "**分析层。** 06—13 号脚本分别产出画像、质量、插补、预测、DID、趋势与 13 张静态图、24 张结果表；随机种子与参数均写入配置，重跑结果一致。",
        "**服务与交互。** FastAPI 读取 DuckDB 与 SQLite，向上提供 30 多个接口；“岚序”页面通过 API 取数，初始化仅需本地静态资源，脱离外网亦可打开。",
    ])
    r.h2("2.4　关键工程问题与处理")
    r.body("真实数据的难点通常不在算法，而在这些容易被忽略的细节。以下四个问题都在本实践中真实出现并留下了处理记录。")
    r.bullets([
        "**日期整数陷阱。** 分区文件中的 `date` 是 `20200123` 这样的整数；直接 `pd.to_datetime` 会被当成纳秒时间戳，得到 1970 年。全部入口统一走 `parse.ts_of` 或显式 `format=\"%Y%m%d\"`，并在 DWD 层把日期规范成 `YYYY-MM-DD`，此后分析层不再依赖原始整数。",
        "**整日缺失与“少行日”。** 2014 年开局阶段有 16 天返回 404、13 天只有 15—90 行；这些日期在流程中没有被伪造为 0，而是留空并记录在 manifest 中。分区数 4,567 不等于日历天数 4,596，任何按“年天数 × 城市数”计算的理论分母都要先扣除它们。",
        "**城市口径漂移。** 2014—2019 年每年 367 城、2020 年 368 城、2021—2026 年 375 城；2021 年有 23 个新城市标签出现，同时 16 个此前的标签消失。政策、统计口径与行政区划调整都可能造成这种变化。报告在跨年比较时保留城市清单，趋势图则额外采用“城市-年有效小时 ≥ 2,000”的共同规则（见 §3.4）。",
        "**幂等与可复现。** 下载按日检查已有文件，构表按分区覆盖，分析脚本以固定种子写结果；`config/settings.yaml` 是阈值、路径、随机种子的唯一来源。数据库与模型文件可由脚本重建，仓库只保留轻量产物。",
    ])
    r.h2("2.5　合规、许可与风险控制")
    r.body("原始数据为公开的环境监测数据，仅用于课程实践与学术分析，所有图表与结论均注明来源，不用于商业转售或对外发布排名。下载速率被控制在礼貌范围，失败重试使用指数退避；原始 CSV 中包含的仅是城市级聚合值，没有个人身份信息[5]。")
    r.body("工程上还需要区分事实与观点：所有统计表均可回链接到脚本、配置与运行日期；报告中的范围值均来自结果文件，不由正文反推。对第三方素材，地图底图采用 NASA Blue Marble（公有领域，署名见页面），Inter 与 Noto Sans SC 字体按 SIL OFL 许可本地托管；不引用未经核实的文献、不保留来源不明的截图。AI 工具的使用在附录 B 中单列说明。")

    # ------------------------------------------------------------------
    # 3  数据画像
    # ------------------------------------------------------------------
    r.h1("第 3 章　数据画像：覆盖、口径与十二年趋势", "CHAPTER 03　描述性证据")
    r.lead("本章先回答“数据能否支撑跨年比较”，再描述全国与区域的长期趋势。结论将直接约束后文：为什么主分析选择 PM2.5 与 AQI、为什么必须控制年度样本、哪些指标不能用来讲长期故事。")
    r.h2("3.1　城市覆盖的时间变化")
    r.body("从城市数量看，2014—2019 年每年恰好 367 个城市；2020 年变为 368 个；2021—2026 年稳定在 375 个。2021 年的变化最剧烈：有 23 个新城市标签进入，同时 16 个旧标签退出（如临夏、克州、凉山、博尔塔拉等州级或县级单位）。这通常与行政口径调整或监测单位变更有关，但在数据表中只表现为“某年出现/消失”，没有随附说明。")
    r.body("若直接把各年所有城市算平均，2021 年之后的分母发生了变化，趋势差异会混入样本结构差异。因此本文在所有全国趋势图上都同时标注参与统计的城市数，并在关键的插补、预测、DID 任务中锁定具体城市清单。**“全国平均”不是一个可以脱离样本单独引用的数字。**")
    r.h2("3.2　分年有效性与可用性")
    r.body("表 3-1 抽取九个有代表性的年份展示覆盖变化（完整 13 年见 `results/tables/profile_by_year.csv`）。两个比率需要分开读：`valid_ratio` 以“日历天数 × 该年城市数 × 24 × 15”为分母，刻画全部应有单元格中有效值的比例；`usable_ratio` 则只看“城市-日是否至少 18 个有效小时”，它更接近实际可用于日均统计的样本。")
    r.table(
        "分年覆盖与可用性（选取 2014—2026 年的十个年份）",
        ["年份", "天数", "城市数", "有效值占比", "可用城市-日占比"],
        [
            ["2014", "223", "367", "50.19%", "51.28%"],
            ["2015", "364", "367", "98.53%", "98.58%"],
            ["2018", "356", "367", "98.33%", "98.16%"],
            ["2020", "366", "368", "98.14%", "98.25%"],
            ["2021", "365", "375", "97.94%", "98.00%"],
            ["2022", "365", "375", "90.72%", "90.71%"],
            ["2023", "365", "375", "89.30%", "90.89%"],
            ["2024", "366", "375", "81.47%", "91.14%"],
            ["2025", "364", "375", "80.00%", "89.20%"],
            ["2026", "343", "375", "84.28%", "88.77%"],
        ],
        widths=[1.5, 1.6, 2.0, 3.3, 4.2],
        aligns=["center"] * 5,
        source="results/tables/profile_by_year.csv；2026 年截至 12 月 11 日。",
        font=8.8,
    )
    r.body("三个事实值得强调。**第一，2014 年不可比。** 该年从 5 月 13 日开始，只有 223 天进入样本，有效值占比 50.19%，因此 2014 年的年度值与“降幅”必须视为低基数、低覆盖的起点。**第二，2026 年不完整。** 343 天的数据决定了它只适合描述“截至 12 月 11 日”的水平，不能当作全年值。**第三，2022 年后有效值下滑明显。** 2024、2025 年有效值占比只有 81.47% 与 80.00%，但可用城市-日占比仍有 91.14% 与 89.20%——说明缺失并不均匀，大量城市-日仍有 ≥18 个小时可用，只是整天或整块的缺失增多了。只看一个比率，很容易得出相反的故事。")
    r.fig("fig_valid_ratio_by_year.jpg", "各年有效值占比与全国 PM2.5 走势的样本警示", "results/figures/fig_valid_ratio_by_year.png；分母为当年应有单元格。", width=14.6)
    r.body("图 3-1 的柱子提醒我们：2015—2021 年的高覆盖（普遍 97% 以上）与 2022 年后的下滑形成了结构性断点。后文所有涉及 2022—2026 年的比较，都会在表注中写明这一背景；插补和预测章节则明确把样本锁定在覆盖较完整的时段。")
    r.h2("3.3　指标完整率的年代变化")
    r.body("15 个指标并不“同寿”。图 3-2 是各指标逐年有效率的矩阵：颜色越浅，缺口越大。常规六项污染物（PM2.5、PM10、SO2、NO2、CO）以及 AQI 在 2015 年后普遍高于 95%，AQI 在 2016 年后接近 100%；真正异常的是臭氧相关字段：`O3_24h` 在 2024—2026 年几乎整列为空，`O3_8h` 在 2024 年后也降到约 60%—65%，且 `O3_8h_24h` 同步偏低。")
    r.fig("fig_type_coverage.jpg", "15 个指标的逐年有效率：常规污染物稳定，O3_24h 在 2024 年后缺失", "results/figures/fig_type_coverage.png；有效单元格 / 应有单元格。", width=11.6)
    r.body("这一发现直接改变了分析计划：第一，不用 `O3_24h` 讲跨年趋势，避免把“字段不再发布”误读为“臭氧问题消失”；第二，主分析锚定在覆盖最稳定的 PM2.5 与 AQI 上；第三，任何对 2022 年后数据的结论都必须附带覆盖度说明。缺失不是 0——这是我们对待所有指标的一贯规则，也体现在下一章的质量规则中。")
    r.h2("3.4　全国与区域长期趋势")
    r.body("在控制样本的前提下，全国 PM2.5 年均浓度由 2014 年的 54.7 μg/m³ 降至 2026 年的 26.7 μg/m³，累计下降 51.2%；中位数从 53.8 降至 25.7，趋势与均值一致，说明下降并非由少数城市拉动。按同样口径，AQI 年均从 81.9 降至 48.7（−40.5%）。下降最快的阶段是 2014—2018 年，2023 年出现短暂反弹（均值 31.9，较 2022 年高约 1.5），2024—2026 年重新回落。")
    r.fig("fig_trend_national.jpg", "全国城市 PM2.5 年均浓度（2014—2026）：均值与中位数同向下降，2023 年短暂反弹", "results/figures/fig_trend_national.png；入选规则见 §3.4；2026 年为部分年度。", width=14.8)
    r.body("为降低“城市集合变化”的干扰，`scripts/09_trends.py` 要求每个城市-年至少有 2,000 个有效小时，再计算城市均值；入选城市数从 2014 年的 189 增加到 2026 年的 334。这意味着图中的“全国均值”与表 3-1 的全样本比率并非同一分母，二者不可混用；图上也同时给出了中位数作为对极端值更稳健的对照。")
    r.table(
        "重点区域 PM2.5 年均浓度变化（2014 与 2026）",
        ["区域（城市数）", "2014", "2026", "变化", "特征"],
        [
            ["全国（样本城市）", "54.7", "26.7", "−51.2%", "基准线，按城市简单平均"],
            ["京津冀及周边（30）", "80.6", "35.7", "−55.7%", "降幅最大，但绝对值仍最高"],
            ["汾渭平原（14）", "56.8", "33.7", "−40.7%", "降幅最小，2022 年附近有平台期"],
            ["长三角（37）", "56.1", "29.9", "−46.7%", "2018 年后持续下行"],
            ["成渝（17）", "54.1", "29.6", "−45.3%", "2020 年后趋于平稳"],
            ["珠三角（9）", "37.3", "19.0", "−49.1%", "起点与终点均为最低"],
        ],
        widths=[3.5, 1.4, 1.4, 1.7, 8.2],
        aligns=["left", "center", "center", "center", "left"],
        source="results/figures/fig_trend_regions.png 与 README 结果摘要；区域均值为城市等权近似，不是官方区域均值；单位 μg/m³。",
        font=8.6,
    )
    r.fig("fig_trend_regions.jpg", "重点区域 PM2.5 十年变化：最重污染区域降幅最大，但绝对值仍高于全国", "results/figures/fig_trend_regions.png；城市等权近似，2026 年为部分年度。", width=14.8)
    r.body("区域图呈现两个稳定的结构特征：其一，京津冀及周边始终最高，2026 年仍有 35.7 μg/m³，是全国均值的 1.34 倍；珠三角始终最低（19.0），这与南北扩散条件、产业结构差异的常识一致。其二，“污染越重降得越多”大体成立（京津冀 −55.7%），但并非线性——汾渭平原的降幅最小，且在 2022 年前后出现平台。区域均值按城市简单平均，未按人口或面积加权，不应与生态环境部门发布的加权区域均值直接比较。")
    r.h2("3.5　城市异质性与改善分布")
    r.body("全国均值掩盖了城市层面的巨大差异。`trend_city_year.csv` 收录了 8,890 条城市-年记录；图 3-3 列出了 2014→2026 年 PM2.5 下降幅度最大的 20 个城市，其中保定从 118 降至 39 μg/m³，北京从 78 降至 27，南京从 69 降至 25，石家庄从 103 降至 38，济南从 81 降至 32。可以看到，改善最突出的城市多为此前污染最重的北方城市。")
    r.fig("fig_trend_drop.jpg", "PM2.5 下降幅度最大的 20 个城市（2014→2026）", "results/figures/fig_trend_drop.png；数字为单位 μg/m³ 的 2014 与 2026 城市均值。", width=11.2)
    r.body("这一分布有三点解读限制：降幅是相对变化，基数越高的城市越容易“看起来改善更多”，不能据此判断治理力度；图示只展示“改善最好”的一端，并不等于其余城市没有改善；城市均值受当年覆盖度与城市集合影响，个别值有跳动。因此本文把图 3-3 当作**描述性排序**，不把它用于因果归因。")
    r.h2("3.6　本章小结")
    r.bullets([
        "**覆盖是变化的。** 城市数从 367 增至 375，2014 年只有半年、2026 年只有 343 天；2022 年后有效值占比显著下滑，2024—2025 年降至 81.47%/80.00%。",
        "**指标不同寿。** 常规六项与 AQI 覆盖稳定，O3_24h 在 2024 年后整列缺失；长期比较需要避开这些字段。",
        "**趋势向下但有结构性差异。** 全国 PM2.5 从 54.7 降至 26.7（−51.2%），2023 年短暂反弹；京津冀等重污染区域降幅最大却仍最高。",
        "**异质性是下一层的入口。** 城市层面的差距为插补、预测和 DID 设定了不同的难度，也提醒我们不要用“全国平均”替代对局部数据机制的追问。",
    ])

    # ------------------------------------------------------------------
    # 4  质量检验与 AQI 口径
    # ------------------------------------------------------------------
    r.h1("第 4 章　质量检验与 AQI 口径", "CHAPTER 04　先信数据，再谈结论")
    r.lead("在做任何趋势、预测或因果推断之前，必须先回答两个看似基础的问题：这些数是不是合理的？源站给出的 AQI 到底是哪一个口径？本章用一个可复现的对照实验回答第二个问题，并给出可配置的质量规则。")
    r.h2("4.1　质量规则体系")
    r.body("数据质量不是“删掉异常值”这么简单，而是要区分**明确的错误**、**可疑的观测**与**真实的极端事件**。本实践把规则集中定义在 `config/settings.yaml` 的 `quality` 段，由 `src/airq/quality.py` 实现（表 4-1）。规则的产出是“标记 + 原因”，而不是悄悄删除；分析脚本可以按需过滤，但不会失去原始观测。")
    r.table(
        "六类质量规则、阈值与处理方式",
        ["规则", "阈值", "判断依据", "处理方式"],
        [
            ["城市-日可用", "有效小时 ≥ 18（75%）", "少于 18 小时难以代表全天", "不进入日均统计；可单独作为缺口"],
            ["物理边界", "PM2.5 ≤ 1000、PM10 ≤ 2000、SO2 ≤ 2000、NO2 ≤ 1000、O3 ≤ 1000、CO ≤ 50、AQI ≤ 500（下限均为 0）", "超出即不可能", "标记 `range` 并剔除"],
            ["统计异常", "城市内 IQR 稳健 z > 6，且偏离中位幅度 > 25%", "单纯 z 分数会误杀真实重污染日", "标记 `robust_zscore`，供复核"],
            ["卡住序列", "同一城市同一指标连续 ≥ 12 小时数值完全不变", "仪器卡死或传输故障的典型形态", "标记，整段不用于趋势与预测"],
            ["AQI 自洽", "反算 AQI 与源站差 ≤ 10", "检验源站 AQI 是否可信", "超出标记 `aqi_mismatch`"],
            ["24 小时列缺测", "逐小时缺测 > 4 小时时，置空 24h 列", "源站滑动均值在缺测时仍可能有数", "不直接使用源站的 `_24h` 列"],
        ],
        widths=[2.4, 4.6, 4.4, 4.5],
        aligns=["left", "left", "left", "left"],
        font=8.2,
    )
    r.body("阈值可以调整，但每一条都写明了理由。例如“物理边界”负责绝对错误，“统计异常”负责相对离群；如果把后者直接当错误剔除，一次真实的沙尘暴就会被当成数据错误。CO 的单位是 mg/m³，其余浓度是 μg/m³，规则表与正文都分别标注，避免量纲混淆。")
    r.h2("4.2　AQI 口径的反推实验")
    r.body("源站同时提供逐小时浓度、24 小时滑动均值（如 `PM2.5_24h`）与一个名为 `AQI` 的列。问题在于：`AQI` 是“当前小时的实时 AQI”，还是“用 24 小时滑动均值算出的 AQI”？两种口径都合理，但含义完全不同——前者会剧烈跳动，后者反映一日水平。如果混用，例如把逐小时 AQI 简单平均当作“日均 AQI”，数学上就是错的。")
    r.body("我们按《环境空气质量指数（AQI）技术规定》HJ 633—2012[1] 的公式（式 4-1）对 2019 年 12 月至 2020 年 3 月的 8,707 个城市-小时做了反算：分别用 1 小时浓度表和 24 小时浓度表计算 IAQI，取最大值得到 AQI，再与源站 `AQI` 比较（容差 ±10）。")
    r.formula("IAQI = (IAQI_hi − IAQI_lo) / (BP_hi − BP_lo) × (C − BP_lo) + IAQI_lo", "4-1")
    r.body("其中 BP 为浓度限值分段点，IAQI 取 0、50、100、150、200、300、400、500；AQI 取各污染物 IAQI 的最大值；浓度超过最高分段点时按最高分段封顶并在报告注明。两种口径的结果形成鲜明对照（表 4-2）：**1 小时实时口径的 8,707 个点全部自洽（100%），24 小时口径只有 5,529 个点落在容差内（63.5%）。**")
    r.table(
        "源站 AQI 与两种反算口径的比对（2019-12 至 2020-03）",
        ["反算口径", "比较城市-小时数", "自洽数（|差| ≤ 10）", "自洽率", "结论"],
        [
            ["1 小时实时 AQI", "8,707", "8,707", "100.00%", "源站 AQI 是逐小时实时口径"],
            ["24 小时滑动 AQI", "8,707", "5,529", "63.50%", "与源站不一致，不能视为同一指标"],
        ],
        widths=[2.9, 2.4, 3.1, 1.7, 5.8],
        aligns=["left", "center", "center", "center", "left"],
        source="results/tables/quality_aqi_check.csv；容差 ±10；样本区间 2019-12 至 2020-03。",
        font=8.8,
    )
    r.body("这个实验的直接影响是：**需要“日均 AQI”时，必须先用有效小时浓度求日均，再按 24 小时表重算，而不是对小时 AQI 取平均。** 对 `PM2.5_24h` 这类源站滑动列，也要先检查缺测——当逐小时缺测超过 4 小时就置空，不能把源站尚未完成的滑动均值当成全天值。后续章节的“AQI”一律指按日均浓度重算的日均 AQI；逐小时 AQI 只在第 8 章的实时界面中使用。")
    r.h2("4.3　首要污染物与 AQI 的诠释")
    r.body("AQI 不是“综合污染指数”，而是各污染物分指数的最大值。2020-06-01 的有效样本中，首要污染物构成大致是 PM10 61.3%、O3 26.7%、PM2.5 11.6%、NO2 0.5%：这说明春末夏初的 AQI 高值很多来自颗粒物（尤其是粗颗粒），冬季则更多由 PM2.5 主导。因此不能把 AQI 的上升直接解释为 PM2.5 的上升，也不能只看 AQI 而忽略单因子浓度。")
    r.body("基于这一点，主分析选择以 PM2.5 作为趋势、插补、预测和 DID 的核心指标：它覆盖最稳定、健康证据最充分，也最容易与 PM10、AQI 形成交叉校验。AQI 用于主题背景与每日体验，但在因果推断中不承担“剂量”角色。第二章表 2-1 中的“AQI”与“PM2.5”口径已在图注、表注中分别注明，避免读者把它们混为一谈。")
    r.h2("4.4　单日扫描示例与规则权衡")
    r.body("为了确认规则真的能抓住问题，我们选取 2020-06-01 做了一次单日扫描：这一天共标记 386 个统计异常（`robust_zscore`），既有和田地区 00 时 AQI 271 这样的明显高值，也有河池 64、荣成 54 这样的边缘点——它们是否“错误”需要结合天气与周边判断，因此只作标记不做删除。另有 4 个城市-日完全不可用（三沙、招远、瓦房店、蓬莱，有效值均为 0），反映整点批量缺失；卡住序列检查没有发现 ≥12 小时不变的情况。")
    r.body("这些数字说明规则存在两难：阈值太严，会把真实的沙尘或烟花污染删掉；阈值太松，又会把故障数据带进模型。我们的取舍是**对物理边界严格、对统计异常温和**，并在展示时区分“源站有效”与“本研究可用”。这种处理也解释了为什么不同报告中的“样本量”可能略有差别：那通常不是数据不同，而是口径不同。")
    r.h2("4.5　本章小结")
    r.bullets([
        "**源站 AQI 是 1 小时实时口径**：1 小时表反算 100% 自洽，24 小时表只有 63.5%；日均 AQI 必须由日均浓度重算。",
        "**质量规则应有理由、可配置、留下痕迹**：物理边界与统计异常分开处理，删除不是默认动作。",
        "**AQI 不是单一污染物**：首要污染物以 PM10 为主，不能把 AQI 的变化直接归结为 PM2.5；主分析锚定 PM2.5。",
        "**单日扫描证明规则可用也提醒边界**：386 个统计异常、4 个完全不可用日；这些是后续样本筛选与敏感性讨论的依据。",
    ])

    # ------------------------------------------------------------------
    # 5  缺测插补
    # ------------------------------------------------------------------
    r.h1("第 5 章　缺测：从“均值猜”到可用上界", "CHAPTER 05　缺测插补")
    r.lead("数据缺失不是附录里的一句“已处理”，而是会改变结论形状的机制。本章对比五种补法，回答两个问题：在随机缺测下插补能做到多好？这种“好”在真实缺失面前还剩多少？")
    r.h2("5.1　缺失机制与基准设计")
    r.body("第三章已经说明，缺失不是均匀随机的（MNAR）：2014 年开局大量缺失、2022 年后有效值占比下滑、部分县级市时有时无、整点批量缺失。这样的缺失下，“用平均值补”会把均值拉向填补值，压缩方差与极值；用未来值补则会制造前视偏差。因此我们把插补评估分成三步。")
    r.bullets([
        "**先画掩蔽。** 从覆盖较完整的 PM2.5 城市-小时矩阵（104,633 个有效单元格）中随机掩蔽 10%，用剩余 90% 训练，在掩蔽位置评价。这种做法衡量的是随机缺失（MCAR/MAR）下的上界，而不是真实长缺口的性能。",
        "**五种方法同台。** 持续性（沿用上一小时）、时间线性插值、季节朴素（前一日同一时刻）、空间邻居（相关性最高的 5 个城市加权）、先空间再时间的混合法。所有方法使用同一掩蔽、同一评分脚本。",
        "**再用真实缺口校验。** 按缺口长度分层（≤3h、3—24h、>24h）检查误差如何恶化；这一步提醒读者，随机掩蔽下的 RMSE 不能外推到整日缺失。",
    ])
    r.h2("5.2　五种方法的结果")
    r.body("五种方法在掩蔽点上的误差见表 5-1 与图 5-1。`prev` 的覆盖略低（0.9996），因为序列开头的缺失无法用“上一个时刻”填补；其余四种方法覆盖为 1.0。**时间线性插值（interp）取得最低 RMSE 6.33、MAE 3.10、MAPE 9.17%；持续性 RMSE 10.23 排第二；季节朴素最差（38.74），空间法与其后的混合法同为 21.64。**")
    r.table(
        "PM2.5 随机掩蔽 10% 的五种插补方法对比（n≈104,633）",
        ["方法", "思路", "样本数", "RMSE", "MAE", "MAPE", "覆盖"],
        [
            ["prev", "上一有效值前向填充", "104,596", "10.23", "5.38", "14.75%", "99.96%"],
            ["interp", "按时间线性插值", "104,633", "6.33", "3.10", "9.17%", "100%"],
            ["seasonal_naive", "前一日同一时刻", "104,633", "38.74", "23.31", "75.63%", "100%"],
            ["spatial", "相关最高的 5 城加权", "104,633", "21.64", "12.57", "39.44%", "100%"],
            ["hybrid", "空间补齐后再时间插值", "104,633", "21.64", "12.57", "39.44%", "100%"],
        ],
        widths=[1.9, 4.1, 1.6, 1.4, 1.4, 1.5, 1.3],
        aligns=["left", "left", "center", "center", "center", "center", "center"],
        source="results/tables/impute_benchmark.csv；掩蔽比例 10%，随机种子 42；RMSE/MAE 单位 μg/m³。",
        font=8.4,
    )
    r.fig("fig_impute_rmse.jpg", "五种 PM2.5 插补方法的 RMSE：时间线性插值最低（6.33），季节朴素最高（38.74）", "results/figures/fig_impute_rmse.png；数值越小越好；随机掩蔽 10%。", width=14.2)
    r.body("这个结果初看有些反直觉：空间法不是应该更好吗？原因在于空间相关性在短时尺度上远弱于时间自相关——相邻城市间一次污染过程的峰值与路径可以相差数小时；用 5 个只按月相关挑选的邻居，在小时尺度上并不能准确重建单城的小时变化。于是“空间 + 时间”的混合法也退回到空间法（因为空间已经填满，没有留给时间插值的位置），两者数值完全相同。这一负结果提示我们：**方法的名字不决定效果，数据的时间尺度决定。**")
    r.body("季节朴素之所以特别差，是因为它用“昨日同时刻”来猜今天，无法跟上连续几小时的变化，在波动大的城市尤其明显。interp 的优势来自小时序列的强自相关，但它的隐含假设是“缺失段内没有突变”；一旦缺口跨越一个污染峰值，线性插值会把峰值抹平。")
    r.h2("5.3　误差在城市间的差异")
    r.body("按城市汇总，`impute_by_city.csv` 覆盖 200 个城市；误差最大的城市集中在新疆、甘肃与部分东北城市。和田地区的 `hybrid` RMSE 为 54.73 μg/m³，而全场最好的线性插值为 10.94；五家渠为 36.85/7.44，喀什为 33.01/8.27，克州为 29.46/12.83，绥化为 26.96/6.59。也就是说，对高浓度、长缺口的城市，空间法不仅没有帮忙，还可能把邻城的污染水平“搬”过来，造成更大的局部误差。")
    r.body("这一异质性决定了生产策略：**常规基线仅使用时间插值与前向填充，空间法只在明确标注为“研究性对比”的场合使用，不把邻城值冒充本站观测。** 对于长缺口，我们宁可在图谱和预测中留空、让用户看到“缺测”，也不制造看似完整的序列。缺失本身也是信息。")
    r.h2("5.4　从研究到生产：只用过去的信息")
    r.body("在线的 `gap_fill_series` 与我们的评估方法有一个关键区别：它只允许使用过去的信息（前向填充、时间插值向前，不向未来看），以避免把未来值带入特征。对预测任务而言，如果拿测试期的真实值去补历史缺口，等于提前知道了答案。因此离线基准中“interp 最好”的结论不能直接搬到在线特征——这是我们在设计特征时坚持的边界，也是预测章节（第 6 章）采用严格时间切分的原因。")
    r.h2("5.5　本章小结")
    r.bullets([
        "**随机掩蔽结果：** 时间线性插值最好（RMSE 6.33），持续性次之（10.23），空间法与混合法（21.64）反而更差，季节朴素（38.74）不可用。",
        "**随机缺失的上界不等于真实缺失：** 真实的长缺口、整日缺失与空间异质性会让误差显著升高；高污染城市尤其明显。",
        "**生产使用更保守：** 只用过去信息的插补，长缺口宁可留空；空间法只作研究性对比，不能把邻居值当作实测。",
        "**一条经验：** 在小时尺度上，“时间近”比“空间近”更可靠；方法选择应服从数据的时间自相关结构，而不是直觉。",
    ])

    # ------------------------------------------------------------------
    # 6  24 小时预测
    # ------------------------------------------------------------------
    r.h1("第 6 章　24 小时 PM2.5 预测：能否赢过“照抄上一小时”", "CHAPTER 06　预测模型")
    r.lead("“预测空气”听起来很宏大，但一个诚实的预测研究首先要回答：它比“把现在的值原样外推”更好吗？好多少？在哪些城市更好？本章用严格的时序切分与分城市误差，给出一个不夸张的答案。")
    r.h2("6.1　任务定义与评价协议")
    r.body("预测任务设定为：给定截至 t 时刻的观测与派生特征，直接预测 t+24 小时的 PM2.5 浓度（单位 μg/m³）。只做单步 24 小时预测，不做递归多步外推，是为了避免误差累积掩盖模型的真实能力；选择 24 小时，是因为它恰好对应“今天值班，为明天准备”的使用场景。")
    r.body("数据为 200 个城市、2,928 小时的 PM2.5 小时序列（观测率 99.42%）。训练集与测试集按时间严格切分：训练样本 436,800 条，测试样本 139,200 条，中间不随机打乱；同一时刻的样本只出现在一个集合中，防止“今天测、明天训”的泄漏。评价指标包括 RMSE、MAE、MAPE、R²；基线为持续性模型（用 t 时刻的值作为 t+24 的预测）。")
    r.body("我们没有单独留验证集做超参数搜索，而是采用一组事先确定的保守参数（LightGBM 的小叶子数、较浅深度与早停），将测试集留到最后一次性评估。这一取舍牺牲了调参上限，但降低了“在测试集上调出来”的风险；所有特征与标签的构造见 `src/airq/features.py` 与 `scripts/07_predict.py`。")
    r.h2("6.2　模型与特征")
    r.body("模型采用 LightGBM[9]——一种梯度提升决策树实现，擅长处理表格数据中的非线性与交互，且训练与推理成本低，适合在单机上复现。特征共 15 个，主要分为四组：")
    r.bullets([
        "**时间上下文**：滞后 1、6、12、24 小时的 PM2.5，24 小时滚动均值；它们提供了“现在处于什么水平、最近在上升还是下降”。",
        "**周期信息**：`doy_sin`、`doy_cos`（一年中的日序正弦/余弦）与星期几；捕捉季节与周内规律。",
        "**全国背景**：同一时刻全国城市均值，用于区分“区域性重污染过程”与“本地异常”。",
        "**城市属性**（交叉特征）：城市历史均值与原始数值的比值等，由特征管线统一生成；城市标签不直接作为独热特征，以避免对特定城市过拟合。",
    ])
    r.body("特征重要性（`predict_importance.csv`）显示：`doy_sin`（3,624）最高，其次是 `lag24`（2,875）、`roll24`（2,347）、`lag12`（2,043）、`lag1`（2,017）、`doy_cos`（1,970）、`nat_mean`（1,830）。季节周期与 24 小时前同刻的水平贡献最大，说明模型主要学到的是“季节 + 日周期 + 持续性”，而不是深层的动力学。这一解释与后面的误差结构一致。")
    r.h2("6.3　整体结果：赢了基线，但优势有限")
    r.body("表 6-1 是第一版 LightGBM（15 特征、预测 24 小时）与持续性基线的整体对比。**模型的 RMSE 为 26.64，基线 30.09，下降约 3.45 μg/m³，相对技能分数 skill = 1 − 26.64/30.09 = 0.115；MAE 从 17.38 降到 15.24，MAPE 从 74.9% 降到 71.8%，R² 从 −0.024 提升到 0.197。**")
    r.table(
        "整体预测指标（测试集，n=139,200，200 城 × 30 天 × 24 小时）",
        ["模型", "RMSE (μg/m³)", "MAE (μg/m³)", "MAPE", "R²"],
        [["LightGBM（15 特征）", "26.64", "15.24", "71.76%", "0.197"], ["持续性（lag 1）", "30.09", "17.38", "74.86%", "−0.024"]],
        widths=[4.4, 3.0, 2.9, 2.2, 1.8],
        aligns=["left", "center", "center", "center", "center"],
        source="results/tables/predict_metrics.csv；测试集为最后 30 天。",
        font=9,
    )
    r.fig("fig_predict_scatter.jpg", "预测值 vs 实际值（测试集抽样）：低浓度区沿 y=x 较紧，高值端系统性偏低", "results/figures/fig_predict_scatter.png；虚线为 y=x。", width=10.4)
    r.body("散点图（图 6-1）显示，模型在 0—80 μg/m³ 的低浓度区表现尚可，但高浓度端（>150）几乎全部落在 y=x 下方，即**漏报高值**。R² 0.197 也说明模型只能解释约 20% 的方差，其余来自未观测的气象、局地源与随机过程。这个结果不应被包装成“准确预测”，它更像是一个可用的早期提示：在大多数平常的日子里比“照抄今天”略好，但对重污染峰值缺乏预警力。")
    r.h2("6.4　哪些城市更难预测")
    r.body("整体指标会掩盖区域差异。表 6-2 列出 20 个代表城市中误差最高与最低的几类：喀什地区 RMSE 186.03、甚至比持续性基线（167.69）还差（skill −0.109）；吐鲁番地区 119.74（基线 159.81，skill 0.25）；阿克苏地区 107.72（几乎持平）；西双版纳 49.75（skill −0.16）；而北京 33.19（skill 0.195）、太原 34.57（0.231）、阿拉善盟 32.51（0.264）等表现较稳健。")
    r.table(
        "代表城市的分城市预测误差（节选 8 城）",
        ["城市", "城市 RMSE", "持续性 RMSE", "skill", "备注"],
        [
            ["喀什地区", "186.03", "167.69", "−0.109", "高值与突变，模型不及基线"],
            ["吐鲁番地区", "119.74", "159.81", "0.251", "误差大但相对基线改善"],
            ["阿克苏地区", "107.72", "108.93", "0.011", "几乎与基线持平"],
            ["西双版纳州", "49.75", "42.88", "−0.160", "低值区，波动难捕捉"],
            ["北京", "33.19", "—", "0.195", "中等水平，相对改善"],
            ["太原", "34.57", "—", "0.231", "相对改善较好"],
            ["阿拉善盟", "32.51", "—", "0.264", "相对改善最好之一"],
            ["安阳", "40.91", "45.42", "0.099", "略优于基线"],
        ],
        widths=[2.2, 2.0, 2.2, 1.4, 7.6],
        aligns=["left", "center", "center", "center", "left"],
        source="results/tables/predict_by_city.csv（20 个代表城市）；“—”表示该表未收录持续性基线列。",
        font=8.6,
    )
    r.body("这些差异不是模型“学得不好”的偶然，而是数据生成过程的差异：新疆部分城市的 PM2.5 受沙尘过程主导，浓度可在数小时内从几十跳到数百，且本地监测站点稀疏；西双版纳在两个年份的分布差异大，训练分布无法覆盖。由此得到一个实践建议：**分城市报告误差，并允许模型在“长期不如基线”的城市自动退回持续性预测。** 岚序的系统也据此展示预测的置信边界与免责声明，而不把 24 小时预测当作官方预报。")
    r.h2("6.5　与在线模型的差异")
    r.body("第 5 章的离线基准与本章的离线模型回答的是“在严格时间切分下能做到什么”；线上系统使用的是 2024-01-01 至 2025-12-31 训练的 LightGBM 模型（260 城，训练 4,049,882 条、测试 326,105 条），指标为 RMSE 30.51 vs 持续性 35.86、skill 0.149、R² 0.208，模型文件 0.87 MB。之所以与本章的 26.64 不同，是因为训练窗口、城市数（260 vs 200）与测试期不同；**两者不可直接比较，也不应在页面上混写。** 我们在 API 文档与系统“数据与方法”弹窗里分别注明了两套口径。")
    r.h2("6.6　局限与改进方向")
    r.bullets([
        "**没有气象变量。** 风、湿度、边界层高度与降水是 PM2.5 日变化的关键驱动；缺了这些，高值端漏报几乎不可避免。下一步应接入公开气象再分析数据（如 ERA5），并对齐城市与时刻。",
        "**单步预测不等于轨迹。** 24 小时一步预测的误差不会累积，但若做未来 72 小时，需要递归或多输出模型，误差与不确定性都会显著上升。",
        "**概率预报比点预报更合适。** 对值班人员而言，“明天 08—12 时超过 100 的概率是 40%”比一个 75 μg/m³ 的点值更有决策价值；我们目前没有做校准的概率区间，这是明确的缺口。",
        "**特征仍偏“近期值”。** 重要性靠前的是日序与滞后，而不是“气象—排放”机制；若无法获取外部协变量，至少应加入节假日、重大活动与区域传输的指示变量，但要避免用未来信息。",
    ])
    r.h2("6.7　本章小结")
    r.bullets([
        "在严格时序切分与 200 城测试集上，LightGBM 的 RMSE 26.64 优于持续性 30.09，skill=0.115，但 R² 仅 0.197；它赢过“照抄上一小时”，但不足以支撑高浓度预警。",
        "误差在区域间极不均衡：新疆若干城市 RMSE 超过 100，部分甚至不如持续性；分城市报告与回退基线是上线前的必要设计。",
        "线下研究模型（200 城、26.64）与线上服务模型（260 城、30.51）因窗口不同不可直接比较；所有报告与界面必须注明训练口径。",
    ])

# ==== CONTENT PART 4 ====

def _collect_headings():
    """Run the content once without TOC so the two-pass TOC sees every heading."""
    probe = Report({})
    content(probe)
    from content_part4 import add_chapters_7_to_9, add_references, add_appendices
    add_chapters_7_to_9(probe)
    add_references(probe)
    add_appendices(probe)
    return probe.headings


def build(pages=None):
    """Build the complete DOCX with a TOC whose page numbers come from pages.json."""
    from content_part4 import add_chapters_7_to_9, add_references, add_appendices
    pages = pages or {}
    headings = _collect_headings()
    r = Report(pages)
    r.headings = list(headings)
    r.abstract()
    r.toc_title()
    r.toc_entries()
    r.headings = []
    content(r)
    add_chapters_7_to_9(r)
    add_references(r)
    add_appendices(r)
    r.save()
    return r


def main():
    pages = {}
    if PAGES_FILE.exists():
        try:
            pages = json.loads(PAGES_FILE.read_text(encoding="utf-8"))
        except Exception as exc:  # noqa: BLE001
            print(f"warning: pages.json unreadable ({exc}); TOC will show dashes")
    build(pages)


if __name__ == "__main__":
    main()
