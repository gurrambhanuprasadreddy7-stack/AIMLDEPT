"""Excel (.xlsx) and PDF report generators for attendance and placement analytics."""
from __future__ import annotations

import io
from typing import Any

from openpyxl import Workbook
from openpyxl.styles import Alignment, Font, PatternFill
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4, landscape
from reportlab.lib.styles import getSampleStyleSheet
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle


def generate_excel_report(
    title: str,
    headers: list[str],
    rows: list[list[Any]],
    summary_rows: list[list[Any]] | None = None,
) -> bytes:
    wb = Workbook()
    ws = wb.active
    ws.title = "Report"

    navy_fill = PatternFill(start_color="071A35", end_color="071A35", fill_type="solid")
    light_fill = PatternFill(start_color="EAF3FF", end_color="EAF3FF", fill_type="solid")
    title_font = Font(name="Calibri", size=14, bold=True, color="071A35")
    header_font = Font(name="Calibri", size=11, bold=True, color="FFFFFF")
    bold_font = Font(name="Calibri", size=11, bold=True, color="172033")

    ws.append(["VEMU INSTITUTE OF TECHNOLOGY — DEPARTMENT OF AI&ML"])
    ws["A1"].font = title_font
    ws.append([title])
    ws["A2"].font = bold_font
    ws.append([])

    ws.append(headers)
    header_row_idx = ws.max_row
    for col_idx in range(1, len(headers) + 1):
        cell = ws.cell(row=header_row_idx, column=col_idx)
        cell.fill = navy_fill
        cell.font = header_font
        cell.alignment = Alignment(horizontal="center", vertical="center")

    for r in rows:
        ws.append(r)

    if summary_rows:
        ws.append([])
        for sr in summary_rows:
            ws.append(sr)
            row_idx = ws.max_row
            for col_idx in range(1, max(len(sr), 1) + 1):
                cell = ws.cell(row=row_idx, column=col_idx)
                cell.fill = light_fill
                cell.font = bold_font

    for col in ws.columns:
        max_len = max((len(str(c.value or "")) for c in col), default=12)
        ws.column_dimensions[col[0].column_letter].width = min(max(max_len + 4, 14), 45)

    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()


def generate_pdf_report(
    title: str,
    subtitle: str,
    headers: list[str],
    rows: list[list[Any]],
) -> bytes:
    buf = io.BytesIO()
    doc = SimpleDocTemplate(buf, pagesize=landscape(A4), leftMargin=28, rightMargin=28, topMargin=28, bottomMargin=28)
    styles = getSampleStyleSheet()
    elements = [
        Paragraph("<b>VEMU INSTITUTE OF TECHNOLOGY — DEPARTMENT OF AI&amp;ML</b>", styles["Title"]),
        Paragraph(f"<b>{title}</b>", styles["Heading2"]),
        Paragraph(subtitle, styles["Normal"]),
        Spacer(1, 12),
    ]
    table_data = [headers] + [[str(c) for c in r] for r in rows]
    tbl = Table(table_data, repeatRows=1)
    tbl.setStyle(
        TableStyle(
            [
                ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#071A35")),
                ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
                ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
                ("FONTSIZE", (0, 0), (-1, -1), 9),
                ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, colors.HexColor("#F5F7FA")]),
                ("GRID", (0, 0), (-1, -1), 0.5, colors.HexColor("#D0D5DD")),
                ("LEFTPADDING", (0, 0), (-1, -1), 6),
                ("RIGHTPADDING", (0, 0), (-1, -1), 6),
                ("TOPPADDING", (0, 0), (-1, -1), 5),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 5),
            ]
        )
    )
    elements.append(tbl)
    doc.build(elements)
    return buf.getvalue()
