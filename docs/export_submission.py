"""
Export formatted PDF and DOCX reports with embedded images, assemble /submission,
and package submission.zip for Sutradhara-Bot.
"""

from pathlib import Path
import re
import shutil
import sys
import zipfile
import html

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import matplotlib.patches as patches
from PIL import Image as PILImage

from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
from reportlab.lib.units import mm
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.platypus import (
    SimpleDocTemplate,
    Paragraph,
    Spacer,
    Table,
    TableStyle,
    Image as RLImage,
    KeepTogether,
)

import docx
from docx.shared import Inches, Pt, RGBColor
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.enum.table import WD_TABLE_ALIGNMENT
from docx.oxml import OxmlElement, parse_xml
from docx.oxml.ns import nsdecls, qn

ROOT = Path(__file__).resolve().parents[1]
DOCS_DIR = ROOT / "docs"
CAD_RENDERS = ROOT / "cad" / "renders"
SIM_OUT = ROOT / "sim" / "outputs"
ELEC_DIR = ROOT / "electronics"
SUBMISSION_DIR = ROOT / "submission"
SUBMISSION_RENDERS = SUBMISSION_DIR / "renders"
ZIP_PATH = ROOT / "submission.zip"

sys.path.insert(0, str(ELEC_DIR))
from generate_schematics import build_draw_commands


# ---------------------------------------------------------------------------
# 0. Render high-res schematic_preview.png for embedding in PDF/DOCX
# ---------------------------------------------------------------------------
def render_schematic_png(out_png: Path):
    boxes, lines, texts = build_draw_commands()
    W, H = 1600.0, 1120.0
    fig, ax = plt.subplots(figsize=(16, 11.2), dpi=140)
    ax.set_xlim(0, W)
    ax.set_ylim(H, 0)
    ax.axis("off")
    fig.patch.set_facecolor("#ffffff")

    for x, y, w, h, title, fill, stroke, lpins, rpins in boxes:
        rect = patches.FancyBboxPatch(
            (x, y), w, h, boxstyle="round,pad=0,rounding_size=6",
            facecolor=fill, edgecolor=stroke, linewidth=1.6, zorder=2
        )
        ax.add_patch(rect)
        for li, tline in enumerate(title.split("\n")):
            ax.text(
                x + w / 2, y + 18 + li * 14, tline,
                ha="center", va="center",
                fontsize=9.2 if li == 0 else 8.2,
                fontweight="bold" if li == 0 else "normal",
                color="#0f172a", zorder=4
            )
        for idx, (pname, pcol) in enumerate(lpins):
            py = y + 56 if len(lpins) == 1 else y + 56 + idx * (h - 76) / (len(lpins) - 1)
            ax.plot(x, py, "o", color=pcol, ms=4.5, zorder=5)
            ax.text(x + 8, py, pname, ha="left", va="center", fontsize=7.6, family="monospace", color=pcol, zorder=5)
        for idx, (pname, pcol) in enumerate(rpins):
            py = y + 56 if len(rpins) == 1 else y + 56 + idx * (h - 76) / (len(rpins) - 1)
            ax.plot(x + w, py, "o", color=pcol, ms=4.5, zorder=5)
            ax.text(x + w - 8, py, pname, ha="right", va="center", fontsize=7.6, family="monospace", color=pcol, zorder=5)

    for pts, col, width, lbl, lpos in lines:
        xs = [p[0] for p in pts]
        ys = [p[1] for p in pts]
        ax.plot(xs, ys, color=col, lw=width * 0.85, zorder=3)
        if lbl and lpos:
            ax.text(lpos[0], lpos[1], lbl, fontsize=7.5, color="#334155", zorder=4)

    for x, y, txt, size, bold, col, anchor in texts:
        ha = {"start": "left", "middle": "center", "end": "right"}.get(anchor, "left")
        ax.text(x, y, txt, ha=ha, va="baseline", fontsize=size * 0.78,
                fontweight="bold" if bold else "normal", color=col, zorder=4)

    plt.tight_layout(pad=0.2)
    plt.savefig(out_png, dpi=140)
    plt.close(fig)
    print(f"Rendered {out_png.name}")


# ---------------------------------------------------------------------------
# 1. Register Unicode TrueType Fonts for ReportLab
# ---------------------------------------------------------------------------
def register_fonts():
    ttf_dir = Path(matplotlib.__file__).resolve().parent / "mpl-data" / "fonts" / "ttf"
    pdfmetrics.registerFont(TTFont("DV", str(ttf_dir / "DejaVuSans.ttf")))
    pdfmetrics.registerFont(TTFont("DV-Bold", str(ttf_dir / "DejaVuSans-Bold.ttf")))
    pdfmetrics.registerFont(TTFont("DV-Italic", str(ttf_dir / "DejaVuSans-Oblique.ttf")))
    pdfmetrics.registerFont(TTFont("DV-BoldItalic", str(ttf_dir / "DejaVuSans-BoldOblique.ttf")))
    pdfmetrics.registerFont(TTFont("DVMono", str(ttf_dir / "DejaVuSansMono.ttf")))
    pdfmetrics.registerFontFamily(
        "DV", normal="DV", bold="DV-Bold", italic="DV-Italic", boldItalic="DV-BoldItalic"
    )


# ---------------------------------------------------------------------------
# 2. Inline Markdown Cleaner & Rich Tokenizers
# ---------------------------------------------------------------------------
def normalize_math_tokens(txt: str) -> str:
    txt = txt.replace("$\\rightarrow$", "→").replace(r"\rightarrow", "→")
    txt = txt.replace("`<=`", "<=").replace("`>=`", ">=")
    return txt


def _extract_code_tokens(txt: str) -> tuple[str, list[str]]:
    """Replace `code` spans with placeholders so bold/italic wrapping code works."""
    codes: list[str] = []

    def _repl(m: re.Match) -> str:
        idx = len(codes)
        codes.append(m.group(1))
        return f"\x00CODE{idx}\x00"

    return re.sub(r"`([^`]+)`", _repl, txt), codes


def md_to_rl_xml(txt: str, code_color: str = "#0f172a") -> str:
    """Convert inline markdown (**bold**, *italic*, `code`) into ReportLab XML."""
    txt = normalize_math_tokens(txt)
    tokenized, codes = _extract_code_tokens(txt)
    s = html.escape(tokenized)
    # Match **...** allowing nested *italic* ending in ***; then *italic*
    s = re.sub(r"\*\*(.+?)\*\*(?!\*)", r"<b>\1</b>", s)
    s = re.sub(r"\*([^*]+?)\*", r"<i>\1</i>", s)
    for idx, code_txt in enumerate(codes):
        escaped_code = html.escape(code_txt)
        s = s.replace(
            f"\x00CODE{idx}\x00",
            f'<font face="DVMono" size="8.2" color="{code_color}">{escaped_code}</font>',
        )
    return s


def _emit_docx_leaf_runs(
    para,
    txt: str,
    codes: list[str],
    base_size: float,
    base_color,
    bold: bool,
    italic: bool,
):
    parts = re.split(r"(\x00CODE\d+\x00)", txt)
    for part in parts:
        if not part:
            continue
        m_code = re.fullmatch(r"\x00CODE(\d+)\x00", part)
        if m_code:
            r = para.add_run(codes[int(m_code.group(1))])
            r.font.name = "Consolas"
            r.font.size = Pt(base_size - 0.8)
            r.bold = bold
            r.italic = italic
            r.font.color.rgb = base_color if base_color else RGBColor(0x0F, 0x17, 0x2A)
        else:
            r = para.add_run(part)
            r.font.size = Pt(base_size)
            r.bold = bold
            r.italic = italic
            if base_color:
                r.font.color.rgb = base_color


def _emit_docx_md_recursive(
    para,
    txt: str,
    codes: list[str],
    base_size: float,
    base_color,
    bold: bool,
    italic: bool,
):
    pat_bold = re.compile(r"\*\*(.+?)\*\*(?!\*)")
    pat_ital = re.compile(r"\*([^*]+?)\*")
    m_b = pat_bold.search(txt)
    m_i = pat_ital.search(txt)
    # Pick earliest outermost delimiter
    if m_b and (not m_i or m_b.start() <= m_i.start()):
        if m_b.start() > 0:
            _emit_docx_md_recursive(para, txt[:m_b.start()], codes, base_size, base_color, bold, italic)
        _emit_docx_md_recursive(para, m_b.group(1), codes, base_size, base_color, True, italic)
        if m_b.end() < len(txt):
            _emit_docx_md_recursive(para, txt[m_b.end():], codes, base_size, base_color, bold, italic)
    elif m_i:
        if m_i.start() > 0:
            _emit_docx_md_recursive(para, txt[:m_i.start()], codes, base_size, base_color, bold, italic)
        _emit_docx_md_recursive(para, m_i.group(1), codes, base_size, base_color, bold, True)
        if m_i.end() < len(txt):
            _emit_docx_md_recursive(para, txt[m_i.end():], codes, base_size, base_color, bold, italic)
    else:
        _emit_docx_leaf_runs(para, txt, codes, base_size, base_color, bold, italic)


def add_inline_md_runs(para, txt: str, base_size: float = 10.5, base_color=None, force_bold: bool = False):
    """Populate a python-docx Paragraph with bold/italic/code runs."""
    txt = normalize_math_tokens(txt)
    tokenized, codes = _extract_code_tokens(txt)
    _emit_docx_md_recursive(para, tokenized, codes, base_size, base_color, force_bold, False)


# ---------------------------------------------------------------------------
# 3. Markdown Block Parser + Image Insertion Points
# ---------------------------------------------------------------------------
def parse_markdown_blocks(md_text: str) -> list[dict]:
    lines = md_text.splitlines()
    blocks = []
    i = 0
    while i < len(lines):
        line = lines[i]
        s = line.strip()
        if not s:
            i += 1
            continue
        if s == "---":
            blocks.append({"type": "hr"})
            i += 1
            continue
        if s.startswith("### "):
            blocks.append({"type": "h3", "text": s[4:].strip()})
            i += 1
            continue
        if s.startswith("## "):
            blocks.append({"type": "h2", "text": s[3:].strip()})
            i += 1
            continue
        if s.startswith("# "):
            blocks.append({"type": "h1", "text": s[2:].strip()})
            i += 1
            continue
        # Table
        if s.startswith("|") and i + 1 < len(lines) and lines[i + 1].strip().startswith("|") and "---" in lines[i + 1]:
            rows = []
            while i < len(lines) and lines[i].strip().startswith("|"):
                row_str = lines[i].strip().strip("|")
                cells = [c.strip() for c in row_str.split("|")]
                rows.append(cells)
                i += 1
            # Remove alignment row (index 1)
            header = rows[0]
            body = rows[2:] if len(rows) > 2 else []
            blocks.append({"type": "table", "header": header, "rows": body})
            continue
        # Blockquote / Admonition
        if s.startswith(">"):
            q_lines = []
            while i < len(lines) and lines[i].strip().startswith(">"):
                ql = lines[i].strip()[1:].strip()
                if ql.startswith("[!IMPORTANT]"):
                    ql = "**IMPORTANT:** " + ql[len("[!IMPORTANT]"):].strip()
                elif ql.startswith("[!NOTE]"):
                    ql = "**NOTE:** " + ql[len("[!NOTE]"):].strip()
                if ql:
                    q_lines.append(ql)
                i += 1
            blocks.append({"type": "quote", "text": " ".join(q_lines)})
            continue
        # Bullet / Checkbox / Numbered list
        if re.match(r"^(-|\*|\d+\.)\s+", s):
            items = []
            ordered = bool(re.match(r"^\d+\.\s+", s))
            while i < len(lines):
                cur = lines[i].strip()
                if not cur:
                    break
                m_ul = re.match(r"^[-*]\s+(.*)$", cur)
                m_ol = re.match(r"^(\d+)\.\s+(.*)$", cur)
                if m_ul:
                    txt = m_ul.group(1)
                    if txt.startswith("[ ] "):
                        txt = "☐  " + txt[4:]
                    items.append((None, txt))
                    i += 1
                elif m_ol:
                    items.append((m_ol.group(1), m_ol.group(2)))
                    i += 1
                elif lines[i].startswith("  ") and items:
                    # Continuation line
                    prev_num, prev_txt = items[-1]
                    items[-1] = (prev_num, prev_txt + " " + cur)
                    i += 1
                else:
                    break
            blocks.append({"type": "list", "ordered": ordered, "items": items})
            continue
        # Paragraph
        p_lines = [s]
        i += 1
        while i < len(lines):
            nxt = lines[i].strip()
            if not nxt or nxt.startswith(("#", "|", ">", "---")) or re.match(r"^(-|\*|\d+\.)\s+", nxt):
                break
            p_lines.append(nxt)
            i += 1
        blocks.append({"type": "para", "text": " ".join(p_lines)})
    return blocks


def inject_figures(blocks: list[dict], fig_map: dict[str, list[tuple[Path, str]]]) -> list[dict]:
    """Insert figures cleanly at the end of matching H2 sections (before next H2)."""
    out = []
    cur_h2 = None
    used = set()
    for b in blocks:
        if b["type"] == "h2":
            if cur_h2:
                for key, figs in fig_map.items():
                    if key in cur_h2 and key not in used:
                        used.add(key)
                        for fpath, cap in figs:
                            out.append({"type": "image", "path": fpath, "caption": cap})
            cur_h2 = b["text"]
        out.append(b)
    if cur_h2:
        for key, figs in fig_map.items():
            if key in cur_h2 and key not in used:
                used.add(key)
                for fpath, cap in figs:
                    out.append({"type": "image", "path": fpath, "caption": cap})
    return out


# ---------------------------------------------------------------------------
# 4. PDF Exporter (ReportLab Platypus)
# ---------------------------------------------------------------------------
def build_pdf(blocks: list[dict], out_pdf: Path, doc_title: str):
    styles = getSampleStyleSheet()
    st_h1 = ParagraphStyle("H1", fontName="DV-Bold", fontSize=18, leading=23, textColor=colors.HexColor("#0f172a"), spaceBefore=4, spaceAfter=8, keepWithNext=True)
    st_h2 = ParagraphStyle("H2", fontName="DV-Bold", fontSize=13, leading=16.5, textColor=colors.HexColor("#1e3a8a"), spaceBefore=9, spaceAfter=4, keepWithNext=True)
    st_h3 = ParagraphStyle("H3", fontName="DV-Bold", fontSize=10.8, leading=14, textColor=colors.HexColor("#334155"), spaceBefore=7, spaceAfter=3, keepWithNext=True)
    st_body = ParagraphStyle("Body", fontName="DV", fontSize=9.3, leading=13.2, textColor=colors.HexColor("#1e293b"), spaceAfter=4.5)
    st_list = ParagraphStyle("List", fontName="DV", fontSize=9.1, leading=12.8, leftIndent=14, firstLineIndent=-10, textColor=colors.HexColor("#1e293b"), spaceAfter=2.5)
    st_quote = ParagraphStyle("Quote", fontName="DV", fontSize=8.9, leading=12.5, textColor=colors.HexColor("#334155"))
    st_cap = ParagraphStyle("Caption", fontName="DV-Italic", fontSize=8.2, leading=10.8, alignment=1, textColor=colors.HexColor("#475569"), spaceAfter=5)
    st_th = ParagraphStyle("TH", fontName="DV-Bold", fontSize=8.0, leading=10.2, textColor=colors.white)
    st_td = ParagraphStyle("TD", fontName="DV", fontSize=7.8, leading=10.0, textColor=colors.HexColor("#1e293b"))

    usable_w = A4[0] - 32 * mm
    story = []

    for b in blocks:
        t = b["type"]
        if t == "h1":
            story.append(Paragraph(md_to_rl_xml(b["text"]), st_h1))
        elif t == "h2":
            story.append(Paragraph(md_to_rl_xml(b["text"]), st_h2))
        elif t == "h3":
            story.append(Paragraph(md_to_rl_xml(b["text"]), st_h3))
        elif t == "hr":
            story.append(Spacer(1, 4))
        elif t == "para":
            story.append(Paragraph(md_to_rl_xml(b["text"]), st_body))
        elif t == "quote":
            q_tbl = Table([[Paragraph(md_to_rl_xml(b["text"]), st_quote)]], colWidths=[usable_w])
            q_tbl.setStyle(TableStyle([
                ("BACKGROUND", (0, 0), (-1, -1), colors.HexColor("#fef9c3")),
                ("LINEBEFORE", (0, 0), (0, -1), 3.0, colors.HexColor("#d97706")),
                ("TOPPADDING", (0, 0), (-1, -1), 6),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 6),
                ("LEFTPADDING", (0, 0), (-1, -1), 10),
                ("RIGHTPADDING", (0, 0), (-1, -1), 8),
            ]))
            story.append(q_tbl)
            story.append(Spacer(1, 5))
        elif t == "list":
            for num, txt in b["items"]:
                prefix = f"<b>{num}.</b> " if b["ordered"] and num else "•  "
                if txt.startswith("☐"):
                    prefix = ""
                story.append(Paragraph(prefix + md_to_rl_xml(txt), st_list))
            story.append(Spacer(1, 3))
        elif t == "table":
            ncols = len(b["header"])
            # Proportional column widths from stripped string lengths & longest unbroken token
            def _clean_len(s: str) -> int:
                return len(re.sub(r"[`*]", "", s))

            lens = [
                max(
                    [_clean_len(r[c]) if c < len(r) else 8 for r in ([b["header"]] + b["rows"])]
                    + [10]
                )
                for c in range(ncols)
            ]
            lens = [min(l, 40) for l in lens]
            tot = sum(lens)
            col_w = [usable_w * (l / tot) for l in lens]

            data = [[Paragraph(md_to_rl_xml(c, code_color="#ffffff"), st_th) for c in b["header"]]]
            for r in b["rows"]:
                padded = r + [""] * (ncols - len(r))
                data.append([Paragraph(md_to_rl_xml(c), st_td) for c in padded[:ncols]])

            tbl = Table(data, colWidths=col_w, repeatRows=1)
            tbl.setStyle(TableStyle([
                ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#1e293b")),
                ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, colors.HexColor("#f8fafc")]),
                ("GRID", (0, 0), (-1, -1), 0.4, colors.HexColor("#cbd5e1")),
                ("VALIGN", (0, 0), (-1, -1), "TOP"),
                ("TOPPADDING", (0, 0), (-1, -1), 4),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 4),
                ("LEFTPADDING", (0, 0), (-1, -1), 5),
                ("RIGHTPADDING", (0, 0), (-1, -1), 5),
            ]))
            story.append(tbl)
            story.append(Spacer(1, 6))
        elif t == "image":
            img_p = b["path"]
            with PILImage.open(img_p) as im:
                iw, ih = im.size
            max_w = usable_w * 0.94
            max_h = 95 * mm
            scale = min(max_w / iw, max_h / ih)
            rl_img = RLImage(str(img_p), width=iw * scale, height=ih * scale)
            cap_p = Paragraph(f"<i>Figure: {html.escape(b['caption'])}</i>", st_cap)
            story.append(KeepTogether([Spacer(1, 4), rl_img, Spacer(1, 2), cap_p]))

    def draw_header_footer(canvas, doc):
        canvas.saveState()
        canvas.setFont("DV", 7.8)
        canvas.setFillColor(colors.HexColor("#64748b"))
        canvas.drawString(16 * mm, A4[1] - 11 * mm, f"Sutradhara-Bot | {doc_title}")
        canvas.drawRightString(A4[0] - 16 * mm, 10 * mm, f"Page {doc.page}")
        canvas.restoreState()

    pdf = SimpleDocTemplate(
        str(out_pdf), pagesize=A4,
        leftMargin=16 * mm, rightMargin=16 * mm, topMargin=16 * mm, bottomMargin=16 * mm,
        title=doc_title
    )
    pdf.build(story, onFirstPage=draw_header_footer, onLaterPages=draw_header_footer)
    print(f"Generated {out_pdf.name}")


# ---------------------------------------------------------------------------
# 5. DOCX Exporter (python-docx)
# ---------------------------------------------------------------------------
def set_cell_shading(cell, hex_color: str):
    tcPr = cell._tc.get_or_add_tcPr()
    shd = parse_xml(f'<w:shd {nsdecls("w")} w:fill="{hex_color}"/>')
    tcPr.append(shd)


def set_cell_margins(cell, top=60, bottom=60, left=90, right=90):
    tcPr = cell._tc.get_or_add_tcPr()
    tcMar = OxmlElement("w:tcMar")
    for m, val in [("top", top), ("bottom", bottom), ("left", left), ("right", right)]:
        node = OxmlElement(f"w:{m}")
        node.set(qn("w:w"), str(val))
        node.set(qn("w:type"), "dxa")
        tcMar.append(node)
    tcPr.append(tcMar)


def build_docx(blocks: list[dict], out_docx: Path, doc_title: str):
    d = docx.Document()
    for sec in d.sections:
        sec.top_margin = Inches(0.7)
        sec.bottom_margin = Inches(0.7)
        sec.left_margin = Inches(0.75)
        sec.right_margin = Inches(0.75)
        hdr = sec.header.paragraphs[0]
        hdr.alignment = WD_ALIGN_PARAGRAPH.RIGHT
        r = hdr.add_run(f"Sutradhara-Bot  |  {doc_title}")
        r.font.size = Pt(8.5)
        r.font.color.rgb = RGBColor(0x64, 0x74, 0x8B)

    normal_style = d.styles["Normal"]
    normal_style.font.name = "Calibri"
    normal_style.font.size = Pt(10.5)

    for b in blocks:
        t = b["type"]
        if t == "h1":
            p = d.add_heading("", level=1)
            r = p.add_run(b["text"])
            r.font.size = Pt(18)
            r.font.bold = True
            r.font.color.rgb = RGBColor(0x0F, 0x17, 0x2A)
        elif t == "h2":
            p = d.add_heading("", level=2)
            p.paragraph_format.keep_with_next = True
            r = p.add_run(b["text"])
            r.font.size = Pt(13.5)
            r.font.bold = True
            r.font.color.rgb = RGBColor(0x1E, 0x3A, 0x8A)
        elif t == "h3":
            p = d.add_heading("", level=3)
            p.paragraph_format.keep_with_next = True
            r = p.add_run(b["text"])
            r.font.size = Pt(11.5)
            r.font.bold = True
            r.font.color.rgb = RGBColor(0x33, 0x41, 0x55)
        elif t == "hr":
            p = d.add_paragraph()
            p.paragraph_format.space_after = Pt(4)
        elif t == "para":
            p = d.add_paragraph()
            p.paragraph_format.space_after = Pt(5)
            add_inline_md_runs(p, b["text"], base_size=10.5)
        elif t == "quote":
            tbl = d.add_table(rows=1, cols=1)
            tbl.alignment = WD_TABLE_ALIGNMENT.CENTER
            cell = tbl.cell(0, 0)
            set_cell_shading(cell, "FEF9C3")
            set_cell_margins(cell, 90, 90, 140, 120)
            p = cell.paragraphs[0]
            p.paragraph_format.space_after = Pt(0)
            add_inline_md_runs(p, b["text"], base_size=9.5, base_color=RGBColor(0x33, 0x41, 0x55))
            d.add_paragraph().paragraph_format.space_after = Pt(3)
        elif t == "list":
            for num, txt in b["items"]:
                p = d.add_paragraph()
                p.paragraph_format.left_indent = Inches(0.25)
                p.paragraph_format.first_line_indent = Inches(-0.15)
                p.paragraph_format.space_after = Pt(2.5)
                if b["ordered"] and num:
                    r_n = p.add_run(f"{num}. ")
                    r_n.bold = True
                    r_n.font.size = Pt(10.0)
                elif not txt.startswith("☐"):
                    r_b = p.add_run("•  ")
                    r_b.font.size = Pt(10.0)
                add_inline_md_runs(p, txt, base_size=10.0)
        elif t == "table":
            ncols = len(b["header"])
            tbl = d.add_table(rows=1 + len(b["rows"]), cols=ncols)
            tbl.style = "Table Grid"
            tbl.alignment = WD_TABLE_ALIGNMENT.CENTER
            for ci, htxt in enumerate(b["header"]):
                cell = tbl.cell(0, ci)
                set_cell_shading(cell, "1E293B")
                set_cell_margins(cell, 65, 65, 80, 80)
                p = cell.paragraphs[0]
                p.paragraph_format.space_after = Pt(0)
                add_inline_md_runs(p, htxt, base_size=9.0, base_color=RGBColor(0xFF, 0xFF, 0xFF), force_bold=True)
            for ri, row in enumerate(b["rows"]):
                bg = "F8FAFC" if ri % 2 == 1 else "FFFFFF"
                padded = row + [""] * (ncols - len(row))
                for ci, ctxt in enumerate(padded[:ncols]):
                    cell = tbl.cell(ri + 1, ci)
                    set_cell_shading(cell, bg)
                    set_cell_margins(cell, 55, 55, 80, 80)
                    p = cell.paragraphs[0]
                    p.paragraph_format.space_after = Pt(0)
                    add_inline_md_runs(p, ctxt, base_size=8.8)
            d.add_paragraph().paragraph_format.space_after = Pt(4)
        elif t == "image":
            p_img = d.add_paragraph()
            p_img.alignment = WD_ALIGN_PARAGRAPH.CENTER
            p_img.paragraph_format.keep_with_next = True
            with PILImage.open(b["path"]) as im:
                iw, ih = im.size
            w_in = min(6.3, 4.2 * (iw / ih)) if ih > iw else 6.3
            p_img.add_run().add_picture(str(b["path"]), width=Inches(w_in))

            p_cap = d.add_paragraph()
            p_cap.alignment = WD_ALIGN_PARAGRAPH.CENTER
            p_cap.paragraph_format.space_after = Pt(8)
            rc = p_cap.add_run(f"Figure: {b['caption']}")
            rc.italic = True
            rc.font.size = Pt(9.0)
            rc.font.color.rgb = RGBColor(0x47, 0x55, 0x69)

    d.save(str(out_docx))
    print(f"Generated {out_docx.name}")


# ---------------------------------------------------------------------------
# 6. Main Packaging Workflow
# ---------------------------------------------------------------------------
def main():
    register_fonts()
    if SUBMISSION_DIR.exists():
        shutil.rmtree(SUBMISSION_DIR)
    SUBMISSION_RENDERS.mkdir(parents=True, exist_ok=True)

    # Generate schematic preview PNG for embedding
    schematic_png = SUBMISSION_RENDERS / "schematic_preview.png"
    render_schematic_png(schematic_png)

    # Copy all CAD renders, simulation plots, and GIFs into /submission/renders
    render_sources = [
        CAD_RENDERS / "top.png",
        CAD_RENDERS / "front.png",
        CAD_RENDERS / "side.png",
        CAD_RENDERS / "isometric.png",
        CAD_RENDERS / "exploded.png",
        CAD_RENDERS / "kicker_animation.gif",
        SIM_OUT / "layout_envelope_check.png",
        SIM_OUT / "kicker_cycle_analysis.png",
        SIM_OUT / "vyuha_formations_trajectories.png",
        SIM_OUT / "vyuha_state_timeline.png",
        SIM_OUT / "vyuha_match_sim.gif",
    ]
    for src in render_sources:
        shutil.copy2(src, SUBMISSION_RENDERS / src.name)

    # Copy schematic PDF, BOM CSV, and full_assembly STEP into /submission
    shutil.copy2(ELEC_DIR / "schematic.pdf", SUBMISSION_DIR / "schematic.pdf")
    shutil.copy2(DOCS_DIR / "bom_inr.csv", SUBMISSION_DIR / "bom_inr.csv")
    shutil.copy2(ROOT / "cad" / "step" / "full_assembly.step", SUBMISSION_DIR / "full_assembly.step")

    # Document configs with targeted figures embedded in matching sections
    doc_specs = [
        (
            DOCS_DIR / "design_report.md",
            "design_report",
            "Engineering Design Report",
            {
                "Mechanical & CAD": [
                    (SIM_OUT / "layout_envelope_check.png", "Top-down omni wheel layout (60/180/300 deg) and vertical stack clearance check."),
                    (CAD_RENDERS / "isometric.png", "CadQuery 3D isometric assembly view (translucent outer shell)."),
                    (CAD_RENDERS / "exploded.png", "CadQuery 3D exploded assembly showing all decks and kicker linkage."),
                ],
                "Yantra Kicker": [
                    (SIM_OUT / "kicker_cycle_analysis.png", "Constant-torque snail-cam kinematics, torque margin (>=2.09x), pressure & transmission angles, and cycle overlay."),
                ],
                "Electronics & Wiring": [
                    (schematic_png, "Complete wiring schematic and power distribution tree (ESP32-WROOM-32 + 2x TB6612FNG)."),
                ],
                "Firmware & Multi-Robot": [
                    (SIM_OUT / "vyuha_formations_trajectories.png", "2D Vyuha formation simulation: Garuda, Chakra, Kurma, and 2-robot fallback."),
                    (SIM_OUT / "vyuha_state_timeline.png", "Vyuha formation/role timeline showing hysteresis and lost-comm failsafe."),
                ],
            },
        ),
        (
            DOCS_DIR / "iks_chapter.md",
            "iks_chapter",
            "IKS Chapter: Yantra-Bija & Vyuha Foundations",
            {
                "Samarāṅgaṇasūtradhāra": [
                    (CAD_RENDERS / "isometric.png", "Sutradhara-Bot mechanical realization of the five Yantra-Bijas."),
                    (SIM_OUT / "kicker_cycle_analysis.png", "Controlled constraint (niyama) of spring and kinetic energy in the snail-cam yantra kicker."),
                ],
                "Vyūha": [
                    (SIM_OUT / "vyuha_formations_trajectories.png", "Modern multi-robot translation of Garuda, Kurma, and Chakra vyuhas."),
                ],
            },
        ),
        (
            DOCS_DIR / "assembly_and_test_guide.md",
            "assembly_and_test_guide",
            "Assembly, Wiring & Test Guide",
            {
                "Mechanical Assembly": [
                    (CAD_RENDERS / "exploded.png", "Exploded 3D stack assembly order along the four M3 structural pillars."),
                    (CAD_RENDERS / "top.png", "Top orthographic view showing unobstructed 50 mm white disc and BOOT access."),
                    (CAD_RENDERS / "front.png", "Front orthographic view showing 13 mm ball pocket and OpenMV viewport."),
                    (CAD_RENDERS / "side.png", "Side orthographic view showing 55 mm carry handle clearance and rear switch access."),
                ],
                "Wiring Verification": [
                    (schematic_png, "Complete pin-labelled wiring schematic and power tree reference."),
                ],
                "Bench & Field Test": [
                    (SIM_OUT / "vyuha_state_timeline.png", "Expected Vyuha state transitions during multi-robot and fallback tests."),
                ],
            },
        ),
    ]

    for md_path, stem, title, fig_map in doc_specs:
        md_text = md_path.read_text(encoding="utf-8")
        blocks = inject_figures(parse_markdown_blocks(md_text), fig_map)
        build_pdf(blocks, SUBMISSION_DIR / f"{stem}.pdf", title)
        build_docx(blocks, SUBMISSION_DIR / f"{stem}.docx", title)

    # Create submission.zip containing submission/...
    if ZIP_PATH.exists():
        ZIP_PATH.unlink()
    with zipfile.ZipFile(ZIP_PATH, "w", compression=zipfile.ZIP_DEFLATED) as zf:
        for fp in sorted(SUBMISSION_DIR.rglob("*")):
            if fp.is_file():
                arcname = fp.relative_to(ROOT)
                zf.write(fp, arcname)

    print(f"\nCreated submission folder: {SUBMISSION_DIR}")
    print(f"Created zip archive      : {ZIP_PATH} ({ZIP_PATH.stat().st_size / (1024*1024):.2f} MB)")


if __name__ == "__main__":
    main()
