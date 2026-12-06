"""Data export in PDF, CSV and DOCX.

Callers are responsible for permission checks and audit logging; this module
only renders the sections it is given.
"""

import csv
import io
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path

from docx import Document
from fpdf import FPDF

FONT_DIR = Path(__file__).resolve().parent.parent / "assets" / "fonts"


@dataclass
class Row:
    date: datetime | None
    kind: str
    title: str
    content: str
    shared: str = ""


@dataclass
class Section:
    heading: str
    rows: list[Row] = field(default_factory=list)
    note: str | None = None


@dataclass
class ExportDoc:
    title: str
    subtitle: str
    generated_at: datetime
    sections: list[Section]
    footer: str


def _date(d: datetime | None) -> str:
    return d.strftime("%Y-%m-%d %H:%M UTC") if d else ""


def to_csv(doc: ExportDoc) -> bytes:
    buf = io.StringIO()
    w = csv.writer(buf)
    w.writerow(["section", "date", "type", "title", "content", "shared"])
    for s in doc.sections:
        for r in s.rows:
            w.writerow([s.heading, _date(r.date), r.kind, r.title, r.content, r.shared])
    # UTF-8 BOM so spreadsheet apps open Hindi text correctly.
    return ("﻿" + buf.getvalue()).encode("utf-8")


def to_docx(doc: ExportDoc) -> bytes:
    d = Document()
    d.add_heading(doc.title, 0)
    d.add_paragraph(doc.subtitle)
    d.add_paragraph(f"Generated {_date(doc.generated_at)}")
    for s in doc.sections:
        d.add_heading(s.heading, level=1)
        if s.note:
            d.add_paragraph(s.note).italic = True
        if not s.rows:
            d.add_paragraph("Nothing to include.")
        for r in s.rows:
            meta = " · ".join(x for x in (_date(r.date), r.kind, r.shared) if x)
            if r.title:
                d.add_heading(r.title, level=2)
            p = d.add_paragraph()
            p.add_run(meta).italic = True
            if r.content:
                d.add_paragraph(r.content)
    d.add_paragraph(doc.footer)
    out = io.BytesIO()
    d.save(out)
    return out.getvalue()


class _PDF(FPDF):
    footer_text = ""

    def footer(self):
        self.set_y(-12)
        self.set_font("noto", size=8)
        self.set_text_color(120, 110, 100)
        self.cell(0, 6, f"{self.footer_text}  ·  {self.page_no()}", align="C")


def to_pdf(doc: ExportDoc) -> bytes:
    pdf = _PDF()
    pdf.footer_text = doc.footer
    pdf.add_font("noto", "", str(FONT_DIR / "NotoSans-Regular.ttf"))
    pdf.add_font("noto", "B", str(FONT_DIR / "NotoSans-Bold.ttf"))
    pdf.add_font("deva", "", str(FONT_DIR / "NotoSansDevanagari-Regular.ttf"))
    pdf.add_font("deva", "B", str(FONT_DIR / "NotoSansDevanagari-Bold.ttf"))
    pdf.set_fallback_fonts(["deva"], exact_match=False)
    pdf.set_text_shaping(True)
    pdf.set_auto_page_break(True, margin=18)
    pdf.add_page()
    pdf.set_text_color(60, 50, 45)
    pdf.set_font("noto", "B", 18)
    pdf.multi_cell(0, 9, doc.title, new_x="LMARGIN", new_y="NEXT")
    pdf.set_font("noto", "", 10)
    pdf.multi_cell(0, 6, doc.subtitle, new_x="LMARGIN", new_y="NEXT")
    pdf.multi_cell(0, 6, f"Generated {_date(doc.generated_at)}", new_x="LMARGIN", new_y="NEXT")
    for s in doc.sections:
        pdf.ln(4)
        pdf.set_font("noto", "B", 14)
        pdf.multi_cell(0, 8, s.heading, new_x="LMARGIN", new_y="NEXT")
        if s.note:
            pdf.set_font("noto", "", 9)
            pdf.multi_cell(0, 5, s.note, new_x="LMARGIN", new_y="NEXT")
        if not s.rows:
            pdf.set_font("noto", "", 10)
            pdf.multi_cell(0, 6, "Nothing to include.", new_x="LMARGIN", new_y="NEXT")
        for r in s.rows:
            pdf.ln(2)
            if r.title:
                pdf.set_font("noto", "B", 11)
                pdf.multi_cell(0, 6, r.title, new_x="LMARGIN", new_y="NEXT")
            pdf.set_font("noto", "", 8)
            pdf.multi_cell(
                0, 5, " · ".join(x for x in (_date(r.date), r.kind, r.shared) if x), new_x="LMARGIN", new_y="NEXT"
            )
            if r.content:
                for paragraph in r.content.splitlines() or [""]:
                    pdf.set_font("noto", "", 10)
                    pdf.multi_cell(0, 5.5, paragraph or " ", new_x="LMARGIN", new_y="NEXT")
    return bytes(pdf.output())


RENDERERS = {
    "pdf": (to_pdf, "application/pdf"),
    "csv": (to_csv, "text/csv; charset=utf-8"),
    "docx": (to_docx, "application/vnd.openxmlformats-officedocument.wordprocessingml.document"),
}
