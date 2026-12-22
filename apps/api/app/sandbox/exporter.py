"""Sandbox & Rich Export Engine (CSV, XLSX, Executive PDF)."""

import csv
import re
import uuid
from datetime import datetime
from typing import Any

from fpdf import FPDF
from openpyxl import Workbook
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter

from app.core.config import settings


def _safe_slug(title: str) -> str:
    slug = re.sub(r"[^a-zA-Z0-9]+", "-", title.lower()).strip("-")
    return slug[:42] or "relatorio-henning"


def _latin1_safe(text: Any) -> str:
    """Safely encodes Portuguese accents and replaces unsupported symbols for core PDF fonts."""
    s = str(text if text is not None else "")
    replacements = {
        "—": "-",
        "–": "-",
        "•": "*",
        "“": '"',
        "”": '"',
        "’": "'",
        "→": "->",
        "≥": ">=",
        "≤": "<=",
    }
    for k, v in replacements.items():
        s = s.replace(k, v)
    return s.encode("latin-1", errors="replace").decode("latin-1")


def generate_csv_export(
    title: str,
    columns: list[dict[str, str]],
    rows: list[dict[str, Any]],
) -> dict[str, Any]:
    filename = f"{_safe_slug(title)}-{uuid.uuid4().hex[:6]}.csv"
    filepath = settings.exports_dir / filename

    col_keys = [c.get("key", "") for c in columns]
    col_labels = [c.get("label", c.get("key", "")) for c in columns]

    with filepath.open("w", encoding="utf-8-sig", newline="") as f:
        writer = csv.writer(f, delimiter=",")
        writer.writerow(col_labels)
        for row in rows:
            writer.writerow([row.get(k, "") for k in col_keys])

    return {
        "filename": filename,
        "format": "csv",
        "title": title,
        "size_bytes": filepath.stat().st_size,
        "rows_count": len(rows),
        "download_url": f"/api/exports/{filename}",
    }


def generate_xlsx_export(
    title: str,
    subtitle: str,
    columns: list[dict[str, str]],
    rows: list[dict[str, Any]],
    kpis: list[dict[str, str]] | None = None,
) -> dict[str, Any]:
    filename = f"{_safe_slug(title)}-{uuid.uuid4().hex[:6]}.xlsx"
    filepath = settings.exports_dir / filename

    wb = Workbook()
    ws = wb.active
    ws.title = "Dados E-commerce"

    header_fill = PatternFill(start_color="0B3D2E", end_color="0B3D2E", fill_type="solid")
    accent_fill = PatternFill(start_color="EBF2EE", end_color="EBF2EE", fill_type="solid")
    white_bold = Font(color="FFFFFF", bold=True, size=11)
    title_font = Font(color="0B3D2E", bold=True, size=14)

    ws["A1"] = title
    ws["A1"].font = title_font
    ws["A2"] = subtitle or f"Gerado pelo Ecossistema Henning em {datetime.now().strftime('%d/%m/%Y %H:%M')}"

    current_row = 4
    if kpis:
        for idx, kpi in enumerate(kpis[:6], start=1):
            cell_lbl = ws.cell(row=current_row, column=idx, value=kpi.get("label", ""))
            cell_lbl.fill = accent_fill
            cell_lbl.font = Font(color="0B3D2E", bold=True, size=9)
            cell_val = ws.cell(row=current_row + 1, column=idx, value=kpi.get("value", ""))
            cell_val.font = Font(bold=True, size=12)
        current_row += 3

    col_keys = [c.get("key", "") for c in columns]
    for col_idx, col in enumerate(columns, start=1):
        c = ws.cell(row=current_row, column=col_idx, value=col.get("label", col.get("key", "")))
        c.fill = header_fill
        c.font = white_bold
        c.alignment = Alignment(horizontal="left", vertical="center")

    for r_idx, row in enumerate(rows, start=current_row + 1):
        for col_idx, key in enumerate(col_keys, start=1):
            ws.cell(row=r_idx, column=col_idx, value=row.get(key, ""))

    for col_idx in range(1, max(len(columns), len(kpis or [])) + 1):
        col_letter = get_column_letter(col_idx)
        max_len = 14
        for cell in ws[col_letter]:
            if cell.value is not None:
                max_len = max(max_len, min(42, len(str(cell.value)) + 4))
        ws.column_dimensions[col_letter].width = max_len

    wb.save(filepath)
    return {
        "filename": filename,
        "format": "xlsx",
        "title": title,
        "size_bytes": filepath.stat().st_size,
        "rows_count": len(rows),
        "download_url": f"/api/exports/{filename}",
    }


def generate_pdf_report(
    title: str,
    subtitle: str,
    executive_summary: str,
    kpis: list[dict[str, str]] | None,
    columns: list[dict[str, str]] | None,
    rows: list[dict[str, Any]] | None,
    recommendations: list[str] | None,
) -> dict[str, Any]:
    filename = f"{_safe_slug(title)}-{uuid.uuid4().hex[:6]}.pdf"
    filepath = settings.exports_dir / filename

    pdf = FPDF(orientation="P", unit="mm", format="A4")
    pdf.set_auto_page_break(auto=True, margin=16)
    pdf.add_page()

    # Verde Amazonia executive header banner (#0B3D2E)
    pdf.set_fill_color(11, 61, 46)
    pdf.rect(0, 0, 210, 38, style="F")
    pdf.set_xy(14, 10)
    pdf.set_font("Helvetica", "B", 16)
    pdf.set_text_color(255, 255, 255)
    pdf.cell(0, 8, _latin1_safe(title)[:75], new_x="LMARGIN", new_y="NEXT")

    pdf.set_x(14)
    pdf.set_font("Helvetica", "", 10)
    pdf.set_text_color(167, 209, 127)
    sub = subtitle or f"Relatorio Executivo Henning AI • {datetime.now().strftime('%d/%m/%Y %H:%M')}"
    pdf.cell(0, 6, _latin1_safe(sub)[:95], new_x="LMARGIN", new_y="NEXT")

    pdf.set_y(46)
    pdf.set_text_color(11, 61, 46)

    # KPI grid
    if kpis:
        pdf.set_font("Helvetica", "B", 11)
        pdf.cell(0, 7, "Indicadores-Chave (KPIs)", new_x="LMARGIN", new_y="NEXT")
        pdf.ln(1)
        box_w = 43
        start_x = 14
        y0 = pdf.get_y()
        for idx, kpi in enumerate(kpis[:4]):
            x = start_x + idx * (box_w + 3)
            pdf.set_fill_color(235, 242, 238)
            pdf.rect(x, y0, box_w, 18, style="F")
            pdf.set_xy(x + 2.5, y0 + 2.5)
            pdf.set_font("Helvetica", "", 8)
            pdf.set_text_color(74, 99, 86)
            pdf.cell(box_w - 5, 4, _latin1_safe(kpi.get("label", ""))[:24])
            pdf.set_xy(x + 2.5, y0 + 8.5)
            pdf.set_font("Helvetica", "B", 11)
            pdf.set_text_color(11, 61, 46)
            pdf.cell(box_w - 5, 6, _latin1_safe(kpi.get("value", ""))[:18])
        pdf.set_y(y0 + 23)

    # Executive Summary
    if executive_summary:
        pdf.set_font("Helvetica", "B", 11)
        pdf.set_text_color(15, 23, 42)
        pdf.cell(0, 7, "Sintese Executiva", new_x="LMARGIN", new_y="NEXT")
        pdf.set_font("Helvetica", "", 9.5)
        pdf.set_text_color(51, 65, 85)
        pdf.multi_cell(0, 5.2, _latin1_safe(executive_summary))
        pdf.ln(3)

    # Data Table
    if columns and rows:
        pdf.set_font("Helvetica", "B", 11)
        pdf.set_text_color(15, 23, 42)
        pdf.cell(0, 7, "Detalhamento Analitico", new_x="LMARGIN", new_y="NEXT")
        cols = columns[:6]
        col_w = 182.0 / max(1, len(cols))

        pdf.set_fill_color(11, 61, 46)
        pdf.set_text_color(255, 255, 255)
        pdf.set_font("Helvetica", "B", 8.5)
        for c in cols:
            pdf.cell(col_w, 7, _latin1_safe(c.get("label", c.get("key", "")))[:22], border=0, fill=True)
        pdf.ln()

        pdf.set_font("Helvetica", "", 8.2)
        pdf.set_text_color(30, 41, 59)
        for idx, r in enumerate(rows[:35]):
            fill = idx % 2 == 1
            if fill:
                pdf.set_fill_color(248, 250, 252)
            for c in cols:
                val = _latin1_safe(r.get(c.get("key", ""), ""))[:24]
                pdf.cell(col_w, 6.2, val, border=0, fill=fill)
            pdf.ln()
        pdf.ln(4)

    # Actionable Recommendations
    if recommendations:
        pdf.set_font("Helvetica", "B", 11)
        pdf.set_text_color(15, 23, 42)
        pdf.cell(0, 7, "Plano de Acao Recomendado", new_x="LMARGIN", new_y="NEXT")
        pdf.set_font("Helvetica", "", 9.5)
        pdf.set_text_color(51, 65, 85)
        for rec in recommendations[:8]:
            pdf.multi_cell(0, 5.2, _latin1_safe(f"* {rec}"))
            pdf.ln(1)

    pdf.output(str(filepath))
    return {
        "filename": filename,
        "format": "pdf",
        "title": title,
        "size_bytes": filepath.stat().st_size,
        "rows_count": len(rows or []),
        "download_url": f"/api/exports/{filename}",
    }
