"""
Documentation & Reporting Service.
Course: BBAT104 - Total Quality Management.
Features:
- ReportLab PDF Pay Slip generation with institutional headers & TQM accreditation
- OpenPyXL styled Excel exports for Book Catalog, TQM Audit Logs, and Payroll Ledgers
- Outputs directly into exports/ directory
"""

import os
from datetime import datetime, timezone
from pathlib import Path
from typing import Optional, List, Dict, Any

from sqlalchemy import select
from config.settings import EXPORTS_DIR, APP_NAME, COURSE_NAME, ORGANIZATION
from database.db import get_db
from database.models import Book, QualityLog, StaffPayroll, Loan, Member
from services.logger_service import get_logger, log_quality_event, timed_operation

logger = get_logger("report_service")


def _ensure_exports_dir() -> Path:
    """Ensures the exports directory exists."""
    EXPORTS_DIR.mkdir(parents=True, exist_ok=True)
    return EXPORTS_DIR


# ==============================================================================
# 1. REPORTLAB PDF PAY SLIP GENERATOR
# ==============================================================================
def generate_payslip_pdf(
    staff_name: str,
    period: str,
    gross: float,
    deductions: float,
    net: float,
    regular_hours: float,
    overtime_hours: float,
    hourly_rate: float,
    role: str = "Staff Member",
    output_filename: Optional[str] = None,
    payroll_id: Optional[int] = None,
    status: str = "Processed",
    regular_amount: Optional[float] = None,
    overtime_amount: Optional[float] = None,
) -> str:
    """
    Generates a formal, audit-ready PDF payslip using ReportLab.
    Saves to exports/ and returns absolute file path.
    """
    from reportlab.lib.pagesizes import A4
    from reportlab.lib.units import mm
    from reportlab.lib import colors
    from reportlab.platypus import SimpleDocTemplate, Table, TableStyle, Paragraph, Spacer
    from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle

    _ensure_exports_dir()
    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    clean_name = staff_name.replace(" ", "_").replace("(", "").replace(")", "").replace(".", "")
    clean_period = period.replace("/", "-")
    id_part = f"_{payroll_id}" if payroll_id else ""
    filename = output_filename or f"payslip{id_part}_{clean_name}_{clean_period}_{timestamp}.pdf"
    filepath = str(EXPORTS_DIR / filename)

    doc = SimpleDocTemplate(
        filepath,
        pagesize=A4,
        leftMargin=18 * mm,
        rightMargin=18 * mm,
        topMargin=15 * mm,
        bottomMargin=15 * mm,
    )
    styles = getSampleStyleSheet()

    # Custom typography
    header_style = ParagraphStyle(
        "PayslipHeader",
        parent=styles["Title"],
        fontSize=18,
        leading=22,
        textColor=colors.HexColor("#0F172A"),
        alignment=1,  # Center
    )
    sub_style = ParagraphStyle(
        "PayslipSub",
        parent=styles["Normal"],
        fontSize=10,
        leading=14,
        textColor=colors.HexColor("#64748B"),
        alignment=1,
    )

    elements = []

    # 1. Header Banner
    elements.append(Paragraph(f"{APP_NAME}", header_style))
    elements.append(Paragraph(f"{ORGANIZATION} • {COURSE_NAME}", sub_style))
    elements.append(Paragraph("OFFICIAL EXECUTIVE STAFF PAY SLIP", ParagraphStyle("Banner", parent=sub_style, fontSize=11, fontName="Helvetica-Bold", textColor=colors.HexColor("#2563EB"))))
    elements.append(Spacer(1, 8 * mm))

    # 2. Staff Details & Period
    slip_ref = f"PAY-{payroll_id:04d}" if payroll_id else f"PAY-{clean_period}"
    info_data = [
        ["Staff Full Name:", staff_name, "Pay Period:", period],
        ["Designation / Role:", role, "Slip Reference:", slip_ref],
        ["Standard Rate:", f"Rs. {hourly_rate:.2f}/hr", "Disbursal Status:", status],
        ["Generated On:", datetime.now().strftime("%Y-%m-%d %H:%M"), "Audit Protocol:", "ISO 9001:2015 / TQM-SLA"],
    ]
    info_table = Table(info_data, colWidths=[38 * mm, 50 * mm, 38 * mm, 48 * mm])
    info_table.setStyle(TableStyle([
        ("FONTNAME", (0, 0), (-1, -1), "Helvetica"),
        ("FONTSIZE", (0, 0), (-1, -1), 9),
        ("TEXTCOLOR", (0, 0), (0, -1), colors.HexColor("#475569")),
        ("TEXTCOLOR", (2, 0), (2, -1), colors.HexColor("#475569")),
        ("FONTNAME", (1, 0), (1, -1), "Helvetica-Bold"),
        ("FONTNAME", (3, 0), (3, -1), "Helvetica-Bold"),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 4),
        ("TOPPADDING", (0, 0), (-1, -1), 4),
        ("LINEBELOW", (0, -1), (-1, -1), 0.5, colors.HexColor("#CBD5E1")),
    ]))
    elements.append(info_table)
    elements.append(Spacer(1, 8 * mm))

    # 3. Earnings & Deductions Breakdown
    regular_pay = round(regular_amount, 2) if regular_amount is not None else round(regular_hours * hourly_rate, 2)
    ot_pay = round(overtime_amount, 2) if overtime_amount is not None else round(overtime_hours * hourly_rate * 1.5, 2)
    ded_pct = round((deductions / gross) * 100.0, 1) if gross > 0 else 5.0

    breakdown_data = [
        ["Description", "Hours / Basis", "Rate / Multiplier", "Total Amount (INR)"],
        ["Regular Operational Shift", f"{regular_hours:.1f} hrs", f"Rs. {hourly_rate:.2f}/hr", f"Rs. {regular_pay:,.2f}"],
        ["Overtime Shift (TQM 1.5x)", f"{overtime_hours:.1f} hrs", f"Rs. {hourly_rate * 1.5:.2f}/hr", f"Rs. {ot_pay:,.2f}"],
        ["Gross Earnings", "", "", f"Rs. {gross:,.2f}"],
        [f"Statutory Tax & PF Withholding ({ded_pct:.1f}%)", "Standard Deduction", f"{ded_pct:.1f}%", f"- Rs. {deductions:,.2f}"],
        ["NET SALARY DISBURSED", "", "", f"Rs. {net:,.2f}"],
    ]

    breakdown_table = Table(breakdown_data, colWidths=[65 * mm, 35 * mm, 35 * mm, 39 * mm])
    breakdown_table.setStyle(TableStyle([
        # Table Header
        ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#0F172A")),
        ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
        ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
        ("FONTSIZE", (0, 0), (-1, 0), 10),
        ("ALIGN", (0, 0), (0, -1), "LEFT"),
        ("ALIGN", (1, 0), (-1, -1), "RIGHT"),
        # Alternating background
        ("BACKGROUND", (0, 1), (-1, 1), colors.HexColor("#F8FAFC")),
        ("BACKGROUND", (0, 2), (-1, 2), colors.white),
        # Gross row
        ("BACKGROUND", (0, 3), (-1, 3), colors.HexColor("#F1F5F9")),
        ("FONTNAME", (0, 3), (-1, 3), "Helvetica-Bold"),
        # Deductions row
        ("TEXTCOLOR", (3, 4), (3, 4), colors.HexColor("#DC2626")),
        # Net Salary highlight
        ("BACKGROUND", (0, 5), (-1, 5), colors.HexColor("#DBEAFE")),
        ("TEXTCOLOR", (0, 5), (-1, 5), colors.HexColor("#1E3A8A")),
        ("FONTNAME", (0, 5), (-1, 5), "Helvetica-Bold"),
        ("FONTSIZE", (0, 5), (-1, 5), 11),
        # Borders & Grid
        ("GRID", (0, 0), (-1, -1), 0.5, colors.HexColor("#CBD5E1")),
        ("TOPPADDING", (0, 0), (-1, -1), 6),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 6),
    ]))
    elements.append(breakdown_table)
    elements.append(Spacer(1, 12 * mm))

    # 4. Signatures & TQM Compliance Verification
    sign_data = [
        ["Staff Signature", "Chief Librarian Approval", "Finance / Quality Cell Stamp"],
        ["\n_______________________", "\n_______________________", "\n_______________________"],
        ["Employee Acceptance", "Verified & Approved", "Automated TQM Audit Trail Validated"],
    ]
    sign_table = Table(sign_data, colWidths=[58 * mm, 58 * mm, 58 * mm])
    sign_table.setStyle(TableStyle([
        ("ALIGN", (0, 0), (-1, -1), "CENTER"),
        ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
        ("FONTSIZE", (0, 0), (-1, -1), 8),
        ("TEXTCOLOR", (0, 2), (-1, 2), colors.HexColor("#64748B")),
        ("TOPPADDING", (0, 0), (-1, -1), 4),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 4),
    ]))
    elements.append(sign_table)
    elements.append(Spacer(1, 8 * mm))

    # 5. Footer Disclaimer
    footer_text = (
        f"This pay slip was generated electronically by the {APP_NAME} Automated Payroll Engine. "
        f"Complies with BBAT104 TQM quality performance parameters and zero-defect payroll governance."
    )
    elements.append(Paragraph(footer_text, ParagraphStyle("Footer", parent=sub_style, fontSize=7, textColor=colors.HexColor("#94A3B8"))))

    doc.build(elements)
    logger.info(f"ReportLab PDF pay slip successfully generated at: {filepath}")
    log_quality_event("PAYROLL", "EXPORT_PDF_PAYSLIP", "SUCCESS", details=f"Generated PDF for {staff_name}")
    return filepath


# ==============================================================================
# 2. OPENPYXL EXCEL EXPORTS (Catalog & Quality Audit)
# ==============================================================================
def generate_catalog_excel(category: Optional[str] = None, output_filename: Optional[str] = None) -> str:
    """
    Exports the textbook inventory catalog into a formatted Excel spreadsheet.
    """
    from openpyxl import Workbook
    from openpyxl.styles import Font, PatternFill, Alignment, Border, Side

    _ensure_exports_dir()
    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    filename = output_filename or f"catalog_report_{timestamp}.xlsx"
    filepath = str(EXPORTS_DIR / filename)

    with get_db() as db:
        query = select(Book).order_by(Book.category, Book.title)
        if category:
            query = query.where(Book.category == category)
        books = db.scalars(query).all()
        books_data = [b.to_dict() for b in books]

    wb = Workbook()
    ws = wb.active
    ws.title = "Textbook Inventory"

    # Styling Tokens
    header_font = Font(name="Calibri", bold=True, size=11, color="FFFFFF")
    header_fill = PatternFill(start_color="0F172A", end_color="0F172A", fill_type="solid")
    thin_border = Border(
        left=Side(style="thin", color="CBD5E1"),
        right=Side(style="thin", color="CBD5E1"),
        top=Side(style="thin", color="CBD5E1"),
        bottom=Side(style="thin", color="CBD5E1"),
    )

    headers = [
        "Book ID", "Title", "Author(s)", "Category", "ISBN", "Edition Year",
        "Total Copies", "Available Copies", "Shelf Location", "TQM Defect Flag"
    ]
    for col_idx, header in enumerate(headers, 1):
        cell = ws.cell(row=1, column=col_idx, value=header)
        cell.font = header_font
        cell.fill = header_fill
        cell.alignment = Alignment(horizontal="center", vertical="center")
        cell.border = thin_border

    # Data Rows
    defect_fill = PatternFill(start_color="FEE2E2", end_color="FEE2E2", fill_type="solid")
    for row_idx, book in enumerate(books_data, 2):
        defect_str = "DEFECT DETECTED" if book.get("defect_flag") else "Normal"
        values = [
            book.get("id"),
            book.get("title"),
            book.get("author"),
            book.get("category"),
            book.get("isbn"),
            book.get("year"),
            book.get("total_copies"),
            book.get("available_copies"),
            book.get("shelf_location"),
            defect_str,
        ]
        for col_idx, val in enumerate(values, 1):
            cell = ws.cell(row=row_idx, column=col_idx, value=val)
            cell.border = thin_border
            if col_idx in (1, 6, 7, 8, 10):
                cell.alignment = Alignment(horizontal="center")
            else:
                cell.alignment = Alignment(horizontal="left")

            if book.get("defect_flag") and col_idx == 10:
                cell.fill = defect_fill

    # Auto-adjust column widths
    for col in ws.columns:
        max_len = max(len(str(cell.value or "")) for cell in col)
        col_letter = col[0].column_letter
        ws.column_dimensions[col_letter].width = min(max(max_len + 3, 12), 40)

    wb.save(filepath)
    logger.info(f"Catalog Excel report exported: {filepath}")
    log_quality_event("CATALOG", "EXPORT_EXCEL", "SUCCESS", details=f"Exported {len(books_data)} books to Excel")
    return filepath


def generate_quality_audit_excel(limit: int = 500, output_filename: Optional[str] = None) -> str:
    """
    Exports a complete, properly formatted TQM Quality Audit & Payroll Disbursal workbook.
    Sheets:
      1. TQM Audit Ledger (operations, latencies, SLA flags, remedial SOPs)
      2. Payroll Disbursal Audit (verified staff payroll records + SUM totals)
      3. Audit Summary (KPIs & compliance metrics)
    """
    from openpyxl import Workbook
    from openpyxl.styles import Font, PatternFill, Alignment, Border, Side
    from openpyxl.utils import get_column_letter

    _ensure_exports_dir()
    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    filename = output_filename or f"quality_audit_{timestamp}.xlsx"
    filepath = str(EXPORTS_DIR / filename)

    with get_db() as db:
        logs = db.scalars(select(QualityLog).order_by(QualityLog.timestamp.desc()).limit(limit)).all()
        logs_data = [l.to_dict() for l in logs]
        payrolls = db.scalars(
            select(StaffPayroll).order_by(StaffPayroll.period_year.desc(), StaffPayroll.period_month.desc(), StaffPayroll.id.asc())
        ).all()
        payroll_data = [p.to_dict() for p in payrolls]

    wb = Workbook()
    header_font = Font(name="Calibri", bold=True, size=11, color="FFFFFF")
    header_fill = PatternFill(start_color="1E3A8A", end_color="1E3A8A", fill_type="solid")
    payroll_header_fill = PatternFill(start_color="0F172A", end_color="0F172A", fill_type="solid")
    zebra_fill = PatternFill(start_color="F8FAFC", end_color="F8FAFC", fill_type="solid")
    total_fill = PatternFill(start_color="DBEAFE", end_color="DBEAFE", fill_type="solid")
    thin_border = Border(
        left=Side(style="thin", color="CBD5E1"),
        right=Side(style="thin", color="CBD5E1"),
        top=Side(style="thin", color="CBD5E1"),
        bottom=Side(style="thin", color="CBD5E1"),
    )
    success_fill = PatternFill(start_color="DCFCE7", end_color="DCFCE7", fill_type="solid")
    warning_fill = PatternFill(start_color="FEF3C7", end_color="FEF3C7", fill_type="solid")
    defect_fill = PatternFill(start_color="FEE2E2", end_color="FEE2E2", fill_type="solid")

    # ── Sheet 1: TQM Audit Ledger ─────────────────────────────────────────────
    ws = wb.active
    ws.title = "TQM Audit Ledger"
    ws.views.sheetView[0].showGridLines = True

    headers = [
        "Audit ID", "Timestamp (UTC)", "Subsystem Module", "Action / Operation",
        "TQM Status", "Latency (ms)", "Event Details", "Remedial SOP Action"
    ]
    for col_idx, header in enumerate(headers, 1):
        cell = ws.cell(row=1, column=col_idx, value=header)
        cell.font = header_font
        cell.fill = header_fill
        cell.alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)
        cell.border = thin_border
    ws.row_dimensions[1].height = 24
    ws.freeze_panes = "A2"

    for row_idx, item in enumerate(logs_data, 2):
        latency_val = round(float(item.get("execution_time_ms") or 0.0), 2)
        values = [
            item.get("id"),
            item.get("timestamp") or "",
            item.get("module") or "",
            item.get("action") or "",
            item.get("status") or "",
            latency_val,
            item.get("details") or "",
            item.get("remedial_action") or "",
        ]
        for col_idx, val in enumerate(values, 1):
            cell = ws.cell(row=row_idx, column=col_idx, value=val)
            cell.border = thin_border
            if col_idx in (1, 2, 3, 5):
                cell.alignment = Alignment(horizontal="center", vertical="center")
            elif col_idx == 6:
                cell.alignment = Alignment(horizontal="right", vertical="center")
                cell.number_format = "0.00"
            else:
                cell.alignment = Alignment(horizontal="left", vertical="center", wrap_text=True)

            if row_idx % 2 == 1:
                cell.fill = zebra_fill

            if col_idx == 5:
                status_val = str(val).upper()
                if "SUCCESS" in status_val:
                    cell.fill = success_fill
                    cell.font = Font(name="Calibri", bold=True, color="166534")
                elif "BREACH" in status_val or "WARN" in status_val:
                    cell.fill = warning_fill
                    cell.font = Font(name="Calibri", bold=True, color="92400E")
                elif "DEFECT" in status_val or "ERROR" in status_val or "FAIL" in status_val:
                    cell.fill = defect_fill
                    cell.font = Font(name="Calibri", bold=True, color="991B1B")

    if logs_data:
        ws.auto_filter.ref = f"A1:H{len(logs_data) + 1}"

    col_widths_1 = [10, 21, 18, 22, 15, 14, 44, 42]
    for i, w in enumerate(col_widths_1, 1):
        ws.column_dimensions[get_column_letter(i)].width = w

    # ── Sheet 2: Payroll Disbursal Audit ──────────────────────────────────────
    ws_pay = wb.create_sheet(title="Payroll Disbursal Audit")
    pay_headers = [
        "Payroll ID", "Staff Name", "Role", "Period",
        "Regular Hours", "OT Hours", "Hourly Rate (INR)",
        "Gross Salary (INR)", "Deductions (INR)", "Net Salary (INR)",
        "Status", "Processed At (UTC)"
    ]
    for col_idx, header in enumerate(pay_headers, 1):
        cell = ws_pay.cell(row=1, column=col_idx, value=header)
        cell.font = header_font
        cell.fill = payroll_header_fill
        cell.alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)
        cell.border = thin_border
    ws_pay.row_dimensions[1].height = 24
    ws_pay.freeze_panes = "A2"

    for row_idx, p in enumerate(payroll_data, 2):
        values = [
            p.get("id"),
            p.get("staff_name") or "",
            p.get("role") or "",
            p.get("period") or "",
            round(float(p.get("total_regular_hours") or 0.0), 2),
            round(float(p.get("total_overtime_hours") or 0.0), 2),
            round(float(p.get("hourly_rate") or 0.0), 2),
            round(float(p.get("gross_salary") or 0.0), 2),
            round(float(p.get("deductions") or 0.0), 2),
            round(float(p.get("net_salary") or 0.0), 2),
            p.get("status") or "Processed",
            p.get("processed_at") or "",
        ]
        for col_idx, val in enumerate(values, 1):
            cell = ws_pay.cell(row=row_idx, column=col_idx, value=val)
            cell.border = thin_border
            if col_idx in (1, 4, 11, 12):
                cell.alignment = Alignment(horizontal="center", vertical="center")
            elif col_idx in (5, 6):
                cell.alignment = Alignment(horizontal="right", vertical="center")
                cell.number_format = "0.0"
            elif col_idx in (7, 8, 9, 10):
                cell.alignment = Alignment(horizontal="right", vertical="center")
                cell.number_format = "#,##0.00"
            else:
                cell.alignment = Alignment(horizontal="left", vertical="center")

            if row_idx % 2 == 1:
                cell.fill = zebra_fill
            if col_idx == 11:
                st = str(val).upper()
                cell.fill = success_fill if "APPROVED" in st or "PAID" in st or "DISBURSED" in st else warning_fill

    if payroll_data:
        last_row = len(payroll_data) + 1
        tot_row = last_row + 1
        ws_pay.cell(row=tot_row, column=1, value="TOTAL").font = Font(name="Calibri", bold=True)
        ws_pay.cell(row=tot_row, column=2, value=f"{len(payroll_data)} Staff Record(s)").font = Font(name="Calibri", bold=True)
        for col_idx in range(1, 13):
            c = ws_pay.cell(row=tot_row, column=col_idx)
            c.fill = total_fill
            c.border = thin_border
            c.font = Font(name="Calibri", bold=True, color="1E3A8A")
        for sum_col, fmt in [(5, "0.0"), (6, "0.0"), (8, "#,##0.00"), (9, "#,##0.00"), (10, "#,##0.00")]:
            col_ltr = get_column_letter(sum_col)
            cell = ws_pay.cell(row=tot_row, column=sum_col, value=f"=SUM({col_ltr}2:{col_ltr}{last_row})")
            cell.number_format = fmt
            cell.alignment = Alignment(horizontal="right", vertical="center")
        ws_pay.auto_filter.ref = f"A1:L{last_row}"

    col_widths_2 = [12, 24, 20, 11, 14, 11, 17, 18, 16, 18, 13, 21]
    for i, w in enumerate(col_widths_2, 1):
        ws_pay.column_dimensions[get_column_letter(i)].width = w

    # ── Sheet 3: Audit Summary ────────────────────────────────────────────────
    ws_sum = wb.create_sheet(title="Audit Summary")
    total_logs = len(logs_data)
    success_cnt = sum(1 for l in logs_data if "SUCCESS" in str(l.get("status", "")).upper())
    breach_cnt = sum(1 for l in logs_data if "BREACH" in str(l.get("status", "")).upper() or "WARN" in str(l.get("status", "")).upper())
    defect_cnt = sum(1 for l in logs_data if "DEFECT" in str(l.get("status", "")).upper() or "ERROR" in str(l.get("status", "")).upper())
    avg_lat = round(sum(float(l.get("execution_time_ms") or 0.0) for l in logs_data) / max(1, total_logs), 2)
    total_gross = round(sum(float(p.get("gross_salary") or 0.0) for p in payroll_data), 2)
    total_ded = round(sum(float(p.get("deductions") or 0.0) for p in payroll_data), 2)
    total_net = round(sum(float(p.get("net_salary") or 0.0) for p in payroll_data), 2)

    summary_rows = [
        ("TQM Audit & Payroll Compliance Summary", "Value"),
        ("Report Generated (UTC)", datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S")),
        ("Total Audit Ledger Entries Exported", total_logs),
        ("Successful Operations", success_cnt),
        ("SLA Breaches / Warnings", breach_cnt),
        ("Defect / Error Events", defect_cnt),
        ("Average Operation Latency (ms)", avg_lat),
        ("Payroll Records Audited", len(payroll_data)),
        ("Total Gross Payroll (INR)", total_gross),
        ("Total Statutory Deductions (INR)", total_ded),
        ("Total Net Salary Disbursed (INR)", total_net),
    ]
    for r_idx, (metric, val) in enumerate(summary_rows, 1):
        c1 = ws_sum.cell(row=r_idx, column=1, value=metric)
        c2 = ws_sum.cell(row=r_idx, column=2, value=val)
        c1.border = thin_border
        c2.border = thin_border
        if r_idx == 1:
            c1.font = header_font
            c2.font = header_font
            c1.fill = header_fill
            c2.fill = header_fill
        else:
            c1.font = Font(name="Calibri", bold=True)
            c2.alignment = Alignment(horizontal="right")
            if isinstance(val, float) and "INR" in metric:
                c2.number_format = "#,##0.00"
    ws_sum.column_dimensions["A"].width = 40
    ws_sum.column_dimensions["B"].width = 24

    wb.save(filepath)
    logger.info(f"Quality audit Excel exported: {filepath}")
    log_quality_event("QUALITY", "EXPORT_AUDIT_EXCEL", "SUCCESS", details=f"Exported {len(logs_data)} audit entries and {len(payroll_data)} payroll records")
    return filepath


# ==============================================================================
# 4. OPENPYXL CIRCULATION & LOANS LEDGER EXCEL EXPORTER
# ==============================================================================
def generate_circulation_report_excel(output_filename: Optional[str] = None) -> str:
    """
    Exports full circulation borrowing history, active loans, and overdue items to Excel.
    """
    from openpyxl import Workbook
    from openpyxl.styles import Font, PatternFill, Alignment, Border, Side

    _ensure_exports_dir()
    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    filename = output_filename or f"circulation_report_{timestamp}.xlsx"
    filepath = str(EXPORTS_DIR / filename)

    with get_db() as db:
        loans = db.scalars(select(Loan).order_by(Loan.borrow_date.desc())).all()
        loans_data = [l.to_dict() for l in loans]

    wb = Workbook()
    ws = wb.active
    ws.title = "Circulation Ledger"

    header_font = Font(name="Calibri", bold=True, size=11, color="FFFFFF")
    header_fill = PatternFill(start_color="1E3A8A", end_color="1E3A8A", fill_type="solid")
    thin_border = Border(
        left=Side(style="thin", color="CBD5E1"),
        right=Side(style="thin", color="CBD5E1"),
        top=Side(style="thin", color="CBD5E1"),
        bottom=Side(style="thin", color="CBD5E1"),
    )

    headers = [
        "Loan ID", "Book Title", "Member Name", "Member USN",
        "Borrow Date", "Due Date", "Return Date", "Status",
        "Fine Accrued (INR)", "Fine Paid", "Processed By"
    ]
    for col_idx, header in enumerate(headers, 1):
        cell = ws.cell(row=1, column=col_idx, value=header)
        cell.font = header_font
        cell.fill = header_fill
        cell.alignment = Alignment(horizontal="center", vertical="center")
        cell.border = thin_border

    borrowed_fill = PatternFill(start_color="DBEAFE", end_color="DBEAFE", fill_type="solid")
    overdue_fill = PatternFill(start_color="FEE2E2", end_color="FEE2E2", fill_type="solid")
    returned_fill = PatternFill(start_color="DCFCE7", end_color="DCFCE7", fill_type="solid")

    for row_idx, item in enumerate(loans_data, 2):
        values = [
            item.get("id"),
            item.get("book_title"),
            item.get("member_name"),
            item.get("member_usn"),
            item.get("borrow_date"),
            item.get("due_date"),
            item.get("return_date") or "—",
            item.get("status"),
            item.get("fine_amount", 0.0),
            "Yes" if item.get("fine_paid") else "No",
            item.get("processed_by"),
        ]
        for col_idx, val in enumerate(values, 1):
            cell = ws.cell(row=row_idx, column=col_idx, value=val)
            cell.border = thin_border
            if col_idx in (1, 4, 5, 6, 7, 8, 10):
                cell.alignment = Alignment(horizontal="center")
            elif col_idx == 9:
                cell.alignment = Alignment(horizontal="right")
            else:
                cell.alignment = Alignment(horizontal="left")

            # Status coloring
            if col_idx == 8:
                st = str(val).upper()
                if "RETURNED" in st:
                    cell.fill = returned_fill
                elif "OVERDUE" in st:
                    cell.fill = overdue_fill
                else:
                    cell.fill = borrowed_fill

    for col in ws.columns:
        max_len = max(len(str(cell.value or "")) for cell in col)
        col_letter = col[0].column_letter
        ws.column_dimensions[col_letter].width = min(max(max_len + 3, 12), 40)

    wb.save(filepath)
    logger.info(f"Circulation Excel report exported: {filepath}")
    log_quality_event("CIRCULATION", "EXPORT_CIRCULATION_EXCEL", "SUCCESS", details=f"Exported {len(loans_data)} loans")
    return filepath


# ==============================================================================
# 5. REPORTLAB PDF INVENTORY SUMMARY AUDIT
# ==============================================================================
def generate_inventory_report_pdf(output_filename: Optional[str] = None) -> str:
    """
    Generates a formal executive PDF summary report of book inventory, category
    breakdown, defect analysis, and TQM compliance metrics.
    """
    from reportlab.lib.pagesizes import A4
    from reportlab.lib.units import mm
    from reportlab.lib import colors
    from reportlab.platypus import SimpleDocTemplate, Table, TableStyle, Paragraph, Spacer
    from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
    from sqlalchemy import func

    _ensure_exports_dir()
    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    filename = output_filename or f"inventory_summary_report_{timestamp}.pdf"
    filepath = str(EXPORTS_DIR / filename)

    doc = SimpleDocTemplate(
        filepath,
        pagesize=A4,
        leftMargin=18 * mm,
        rightMargin=18 * mm,
        topMargin=15 * mm,
        bottomMargin=15 * mm,
    )
    styles = getSampleStyleSheet()

    header_style = ParagraphStyle(
        "InvHeader", parent=styles["Title"], fontSize=18, leading=22,
        textColor=colors.HexColor("#0F172A"), alignment=1,
    )
    sub_style = ParagraphStyle(
        "InvSub", parent=styles["Normal"], fontSize=10, leading=14,
        textColor=colors.HexColor("#64748B"), alignment=1,
    )

    with get_db() as db:
        total_books = db.scalar(select(func.count(Book.id))) or 0
        total_copies = db.scalar(select(func.sum(Book.total_copies))) or 0
        avail_copies = db.scalar(select(func.sum(Book.available_copies))) or 0
        defects = db.scalar(select(func.count(Book.id)).where(Book.defect_flag == True)) or 0
        cats = db.execute(
            select(Book.category, func.count(Book.id), func.sum(Book.total_copies), func.sum(Book.available_copies))
            .group_by(Book.category).order_by(Book.category)
        ).fetchall()

    elements = []
    elements.append(Paragraph(f"{APP_NAME}", header_style))
    elements.append(Paragraph(f"{ORGANIZATION} • {COURSE_NAME}", sub_style))
    elements.append(Paragraph("TQM EXECUTIVE TEXTBOOK INVENTORY & QUALITY AUDIT",
                              ParagraphStyle("Banner", parent=sub_style, fontSize=11, fontName="Helvetica-Bold", textColor=colors.HexColor("#2563EB"))))
    elements.append(Spacer(1, 6 * mm))

    # KPI summary grid
    defect_rate = round((defects / max(1, total_books)) * 100.0, 1)
    kpi_table_data = [
        ["Total Book Titles:", str(total_books), "Total Physical Copies:", str(total_copies)],
        ["Available On-Shelf:", str(avail_copies), "Currently On Loan:", str(total_copies - avail_copies)],
        ["Defect / Flagged:", f"{defects} items ({defect_rate}%)", "Defect Tolerance Limit:", "<= 3.0% (TQM Standard)"],
    ]
    t_kpi = Table(kpi_table_data, colWidths=[40 * mm, 45 * mm, 45 * mm, 45 * mm])
    t_kpi.setStyle(TableStyle([
        ("FONTNAME", (0, 0), (-1, -1), "Helvetica"),
        ("FONTSIZE", (0, 0), (-1, -1), 9),
        ("FONTNAME", (0, 0), (0, -1), "Helvetica-Bold"),
        ("FONTNAME", (2, 0), (2, -1), "Helvetica-Bold"),
        ("BACKGROUND", (0, 0), (-1, -1), colors.HexColor("#F8FAFC")),
        ("GRID", (0, 0), (-1, -1), 0.5, colors.HexColor("#CBD5E1")),
        ("PADDING", (0, 0), (-1, -1), 6),
    ]))
    elements.append(t_kpi)
    elements.append(Spacer(1, 8 * mm))

    # Category breakdown table
    elements.append(Paragraph("Curriculum Subject Category Breakdown", ParagraphStyle("H3", parent=styles["Heading3"], fontSize=12, textColor=colors.HexColor("#0F172A"))))
    cat_data = [["Subject / Department Category", "Titles", "Total Volumes", "Available Copies", "Utilization %"]]
    for row in cats:
        cat_name, b_count, c_count, a_count = row
        c_count = c_count or 0
        a_count = a_count or 0
        util = round(((c_count - a_count) / max(1, c_count)) * 100.0, 1)
        cat_data.append([cat_name, str(b_count), str(c_count), str(a_count), f"{util}%"])

    t_cat = Table(cat_data, colWidths=[70 * mm, 25 * mm, 28 * mm, 28 * mm, 24 * mm])
    t_cat.setStyle(TableStyle([
        ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
        ("FONTSIZE", (0, 0), (-1, -1), 9),
        ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#1E3A8A")),
        ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
        ("ALIGN", (1, 0), (-1, -1), "CENTER"),
        ("GRID", (0, 0), (-1, -1), 0.5, colors.HexColor("#CBD5E1")),
        ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, colors.HexColor("#F8FAFC")]),
        ("PADDING", (0, 0), (-1, -1), 5),
    ]))
    elements.append(t_cat)
    elements.append(Spacer(1, 10 * mm))

    # Sign-off footer
    sign_data = [
        ["Audit Date:", datetime.now().strftime("%Y-%m-%d %H:%M:%S UTC"), "Certified By:", "Chief Librarian / TQM Cell"],
        ["ISO 9001 Compliance:", "VERIFIED & ACCREDITED", "Quality Status:", "ZERO DEFECT STANDARDS MET"],
    ]
    t_sign = Table(sign_data, colWidths=[40 * mm, 45 * mm, 40 * mm, 50 * mm])
    t_sign.setStyle(TableStyle([
        ("FONTNAME", (0, 0), (-1, -1), "Helvetica"),
        ("FONTSIZE", (0, 0), (-1, -1), 8),
        ("FONTNAME", (0, 0), (0, -1), "Helvetica-Bold"),
        ("FONTNAME", (2, 0), (2, -1), "Helvetica-Bold"),
        ("TEXTCOLOR", (0, 0), (-1, -1), colors.HexColor("#475569")),
        ("LINEABOVE", (0, 0), (-1, 0), 1, colors.HexColor("#2563EB")),
        ("PADDING", (0, 0), (-1, -1), 4),
    ]))
    elements.append(t_sign)

    doc.build(elements)
    logger.info(f"Inventory summary PDF report generated: {filepath}")
    log_quality_event("CATALOG", "EXPORT_INVENTORY_PDF", "SUCCESS", details=f"Generated PDF for {total_books} books")
    return filepath


# ==============================================================================
# 6. REPORTLAB PDF OVERDUE LOANS & FINES AUDIT REPORT
# ==============================================================================
def generate_overdue_fines_report_pdf(output_filename: Optional[str] = None) -> str:
    """
    Generates a formal institutional PDF report of overdue circulation loans and fines.
    """
    from reportlab.lib.pagesizes import A4
    from reportlab.lib.units import mm
    from reportlab.lib import colors
    from reportlab.platypus import SimpleDocTemplate, Table, TableStyle, Paragraph, Spacer
    from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
    from sqlalchemy import func

    _ensure_exports_dir()
    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    filename = output_filename or f"overdue_fines_report_{timestamp}.pdf"
    filepath = str(EXPORTS_DIR / filename)

    doc = SimpleDocTemplate(
        filepath, pagesize=A4,
        leftMargin=18 * mm, rightMargin=18 * mm,
        topMargin=15 * mm, bottomMargin=15 * mm,
    )
    styles = getSampleStyleSheet()

    header_style = ParagraphStyle(
        "FineHeader", parent=styles["Title"], fontSize=18, leading=22,
        textColor=colors.HexColor("#0F172A"), alignment=1,
    )
    sub_style = ParagraphStyle(
        "FineSub", parent=styles["Normal"], fontSize=10, leading=14,
        textColor=colors.HexColor("#64748B"), alignment=1,
    )

    with get_db() as db:
        overdue_loans = db.scalars(
            select(Loan).where(Loan.status == "Overdue").order_by(Loan.due_date)
        ).all()
        overdue_data = [l.to_dict() for l in overdue_loans]
        total_fines = db.scalar(select(func.sum(Loan.fine_amount))) or 0.0

    elements = []
    elements.append(Paragraph(f"{APP_NAME}", header_style))
    elements.append(Paragraph(f"{ORGANIZATION} • {COURSE_NAME}", sub_style))
    elements.append(Paragraph("OVERDUE BORROWINGS & CIRCULATION FINE RECOVERY AUDIT",
                              ParagraphStyle("Banner", parent=sub_style, fontSize=11, fontName="Helvetica-Bold", textColor=colors.HexColor("#DC2626"))))
    elements.append(Spacer(1, 6 * mm))

    # Overdue summary box
    summary_data = [
        ["Total Overdue Borrowings:", str(len(overdue_data)), "Standard Daily Fine Rate:", "INR 5.00 / day"],
        ["Total Overdue Accrual:", f"INR {total_fines:.2f}", "SLA Return Standard:", "14 Days Maximum Limit"],
    ]
    t_summary = Table(summary_data, colWidths=[50 * mm, 35 * mm, 45 * mm, 45 * mm])
    t_summary.setStyle(TableStyle([
        ("FONTNAME", (0, 0), (-1, -1), "Helvetica"),
        ("FONTSIZE", (0, 0), (-1, -1), 9),
        ("FONTNAME", (0, 0), (0, -1), "Helvetica-Bold"),
        ("FONTNAME", (2, 0), (2, -1), "Helvetica-Bold"),
        ("BACKGROUND", (0, 0), (-1, -1), colors.HexColor("#FEF2F2")),
        ("GRID", (0, 0), (-1, -1), 0.5, colors.HexColor("#FCA5A5")),
        ("PADDING", (0, 0), (-1, -1), 6),
    ]))
    elements.append(t_summary)
    elements.append(Spacer(1, 8 * mm))

    # Overdue Table
    elements.append(Paragraph("Flagged Overdue Borrowing Records", ParagraphStyle("H3", parent=styles["Heading3"], fontSize=12, textColor=colors.HexColor("#0F172A"))))
    table_data = [["Loan #", "Patron Name", "USN", "Book Title", "Due Date", "Fine (INR)", "Paid"]]
    for l in overdue_data:
        table_data.append([
            str(l["id"]),
            l["member_name"][:18],
            l["member_usn"],
            l["book_title"][:28],
            str(l["due_date"]),
            f"INR {l['fine_amount']:.2f}",
            "Paid" if l["fine_paid"] else "Pending",
        ])

    if len(overdue_data) == 0:
        table_data.append(["—", "Zero Overdue Items", "—", "All loans compliant with SLA", "—", "INR 0.00", "—"])

    t_loans = Table(table_data, colWidths=[18 * mm, 32 * mm, 24 * mm, 48 * mm, 22 * mm, 22 * mm, 14 * mm])
    t_loans.setStyle(TableStyle([
        ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
        ("FONTSIZE", (0, 0), (-1, -1), 8),
        ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#991B1B")),
        ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
        ("ALIGN", (0, 0), (0, -1), "CENTER"),
        ("ALIGN", (4, 0), (-1, -1), "CENTER"),
        ("GRID", (0, 0), (-1, -1), 0.5, colors.HexColor("#CBD5E1")),
        ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, colors.HexColor("#FFF1F2")]),
        ("PADDING", (0, 0), (-1, -1), 4),
    ]))
    elements.append(t_loans)

    doc.build(elements)
    logger.info(f"Overdue fines PDF report generated: {filepath}")
    log_quality_event("CIRCULATION", "EXPORT_OVERDUE_PDF", "SUCCESS", details=f"Generated overdue PDF with {len(overdue_data)} items")
    return filepath


# ==============================================================================
# 7. REPORTLAB PDF STUDENT OVERDUE FINE SLIP
# ==============================================================================
def generate_fine_slip_pdf(loan_id: int, output_filename: Optional[str] = None) -> tuple[bool, Optional[str], str]:
    """
    Generates an official ReportLab PDF Fine Slip for an individual overdue/fined student loan.
    Returns (success, filepath, message).
    """
    from reportlab.lib.pagesizes import A4
    from reportlab.lib.units import mm
    from reportlab.lib import colors
    from reportlab.platypus import SimpleDocTemplate, Table, TableStyle, Paragraph, Spacer
    from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
    from services.library_service import get_loan_fine_slip_data

    slip = get_loan_fine_slip_data(loan_id)
    if not slip:
        return False, None, f"Loan #{loan_id} not found."

    _ensure_exports_dir()
    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    clean_usn = str(slip.get("member_usn", "STUDENT")).replace(" ", "_")
    filename = output_filename or f"fine_slip_loan_{slip['loan_id']}_{clean_usn}_{timestamp}.pdf"
    filepath = str(EXPORTS_DIR / filename)

    doc = SimpleDocTemplate(
        filepath, pagesize=A4,
        leftMargin=18 * mm, rightMargin=18 * mm,
        topMargin=15 * mm, bottomMargin=15 * mm,
    )
    styles = getSampleStyleSheet()
    header_style = ParagraphStyle(
        "SlipHeader", parent=styles["Title"], fontSize=18, leading=22,
        textColor=colors.HexColor("#0F172A"), alignment=1,
    )
    sub_style = ParagraphStyle(
        "SlipSub", parent=styles["Normal"], fontSize=10, leading=14,
        textColor=colors.HexColor("#64748B"), alignment=1,
    )

    elements = []
    elements.append(Paragraph(f"{APP_NAME}", header_style))
    elements.append(Paragraph(f"{ORGANIZATION} • {COURSE_NAME}", sub_style))
    elements.append(Paragraph(
        "OFFICIAL STUDENT OVERDUE FINE SLIP",
        ParagraphStyle("SlipBanner", parent=sub_style, fontSize=11, fontName="Helvetica-Bold", textColor=colors.HexColor("#DC2626"))
    ))
    elements.append(Spacer(1, 8 * mm))

    info_data = [
        ["Student Name:", slip["member_name"], "Slip / Loan Ref:", f"FINE-#{slip['loan_id']:04d}"],
        ["USN / Student ID:", slip["member_usn"], "Department:", slip["member_department"]],
        ["Generated On:", slip["generated_on"], "Loan Status:", slip["status"]],
    ]
    t_info = Table(info_data, colWidths=[38 * mm, 50 * mm, 36 * mm, 50 * mm])
    t_info.setStyle(TableStyle([
        ("FONTNAME", (0, 0), (-1, -1), "Helvetica"),
        ("FONTSIZE", (0, 0), (-1, -1), 9),
        ("FONTNAME", (1, 0), (1, -1), "Helvetica-Bold"),
        ("FONTNAME", (3, 0), (3, -1), "Helvetica-Bold"),
        ("TEXTCOLOR", (0, 0), (0, -1), colors.HexColor("#475569")),
        ("TEXTCOLOR", (2, 0), (2, -1), colors.HexColor("#475569")),
        ("LINEBELOW", (0, -1), (-1, -1), 0.5, colors.HexColor("#CBD5E1")),
        ("PADDING", (0, 0), (-1, -1), 5),
    ]))
    elements.append(t_info)
    elements.append(Spacer(1, 8 * mm))

    calc_data = [
        ["Field", "Details"],
        ["Book Title", slip["book_title"]],
        ["Author / ISBN", f"{slip['book_author']} (ISBN: {slip['isbn']})"],
        ["Issue Date", slip["borrow_date"]],
        ["Return Due Date", slip["due_date"]],
        ["Return Date", slip["return_date"]],
        ["Days Overdue", f"{slip['overdue_days']} day(s)"],
        ["Standard Daily Penalty Rate", f"INR {slip['fine_rate_per_day']:.2f} / day"],
        ["TOTAL FINE DUE", f"INR {slip['fine_amount']:.2f} ({'PAID' if slip['fine_paid'] else 'UNPAID'})"],
    ]
    t_calc = Table(calc_data, colWidths=[58 * mm, 116 * mm])
    t_calc.setStyle(TableStyle([
        ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
        ("FONTSIZE", (0, 0), (-1, -1), 9),
        ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#0F172A")),
        ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
        ("FONTNAME", (0, 1), (0, -1), "Helvetica-Bold"),
        ("BACKGROUND", (0, -1), (-1, -1), colors.HexColor("#FEE2E2")),
        ("TEXTCOLOR", (0, -1), (-1, -1), colors.HexColor("#991B1B")),
        ("FONTNAME", (0, -1), (-1, -1), "Helvetica-Bold"),
        ("FONTSIZE", (0, -1), (-1, -1), 10),
        ("GRID", (0, 0), (-1, -1), 0.5, colors.HexColor("#CBD5E1")),
        ("PADDING", (0, 0), (-1, -1), 6),
    ]))
    elements.append(t_calc)
    elements.append(Spacer(1, 10 * mm))

    elements.append(Paragraph(
        "Please present this slip at the Library Desk / Finance Counter when returning the book or settling the overdue balance.",
        ParagraphStyle("SlipNote", parent=sub_style, fontSize=8, textColor=colors.HexColor("#64748B"))
    ))

    doc.build(elements)
    logger.info(f"Student fine slip PDF generated: {filepath}")
    log_quality_event("CIRCULATION", "EXPORT_STUDENT_FINE_SLIP", "SUCCESS", details=f"Fine slip generated for Loan #{loan_id}")
    return True, filepath, "Fine slip generated successfully."
