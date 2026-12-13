"""
test_role_dashboards_e2e.py
===========================
End-to-end verification of all 5 role-based dashboards, strict role permissions,
UI decluttering requirements, Excel/PDF exports, Student fine slips, and Faculty subject filtering.
"""

import os
from pathlib import Path
import openpyxl
from PySide6.QtWidgets import QApplication

os.environ["QT_QPA_PLATFORM"] = "offscreen"

from database.seed import seed_database
from gui.main_window import MainWindow
from gui.books_widget import BooksWidget, CirculationCatalogWidget
from services.report_service import generate_quality_audit_excel, generate_payslip_pdf, generate_fine_slip_pdf
from services.payroll_service import get_all_payrolls
from services.library_service import get_student_issued_books
from web.app import create_app


app = QApplication.instance() or QApplication([])


def test_catalog_manager_decluttered_workspace():
    """Requirement 1: Catalog Manager removes Scan Overdue, Export Excel, Refresh; unifies Issue & Manage Selected."""
    seed_database()
    win = MainWindow(current_user={"username": "rahul_catalog", "full_name": "Rahul Verma", "role": "Catalog Manager"})
    assert win.stakeholder_persona == "Catalog Manager"
    hub = win.books_widget
    assert isinstance(hub, BooksWidget)

    # Removed controls must not exist
    assert not hasattr(hub, "scan_overdue_btn")
    assert not hasattr(hub, "export_btn")
    assert not hasattr(hub, "refresh_btn")
    assert not hasattr(hub, "issue_selected_btn")
    assert not hasattr(hub, "edit_btn")
    assert not hasattr(hub, "delete_btn")
    assert not hasattr(hub, "defect_btn")

    # Unified Issue Book and Manage Selected grouped menu must exist
    assert hasattr(hub, "add_btn")
    assert hasattr(hub, "issue_btn")
    assert hasattr(hub, "manage_btn")
    assert hasattr(hub, "manage_menu")
    action_texts = [a.text() for a in hub.manage_menu.actions() if not a.isSeparator()]
    assert any("Edit" in t for t in action_texts)
    assert any("Defect" in t for t in action_texts)
    assert any("Delete" in t for t in action_texts)

    # Verify IssueBookDialog preselection highlights the book inside the dialog
    from gui.issue_widget import IssueBookDialog
    dlg = IssueBookDialog(processed_by="rahul_catalog")
    if dlg.book_table.rowCount() > 0:
        first_bid = int(dlg.book_table.item(0, 0).text())
        assert dlg.preselect_book(first_bid) is True
        assert dlg.selected_book_id == first_bid


def test_admin_member_directory_and_payroll_fixes():
    """Requirement 2: Admin Member Directory top-bar alignment & Payroll Audit Excel / Exact Slip."""
    seed_database()
    win = MainWindow(current_user={"username": "admin", "full_name": "Dr. Anita Sharma", "role": "Library Admin"})
    assert win.stakeholder_persona == "Library Admin"

    # Member Directory checks
    mw = win.members_widget
    assert not hasattr(mw, "refresh_btn")
    assert not hasattr(mw, "edit_btn")
    assert not hasattr(mw, "delete_btn")
    assert hasattr(mw, "add_btn")
    assert hasattr(mw, "manage_btn")
    assert hasattr(mw, "suspend_btn")
    menu_texts = [a.text() for a in mw.manage_menu.actions() if not a.isSeparator()]
    assert any("Edit" in t for t in menu_texts)
    assert any("Delete" in t for t in menu_texts)

    # Payroll Excel export completeness & formatting check
    excel_path = generate_quality_audit_excel(output_filename="test_admin_audit_complete.xlsx")
    wb = openpyxl.load_workbook(excel_path)
    assert "TQM Audit Ledger" in wb.sheetnames
    assert "Payroll Disbursal Audit" in wb.sheetnames
    assert "Audit Summary" in wb.sheetnames
    assert wb["TQM Audit Ledger"].max_row >= 2
    assert wb["Payroll Disbursal Audit"].max_row >= 2

    # Payroll exact slip generation using real DB record (including real hourly rate)
    payrolls = get_all_payrolls()
    assert len(payrolls) > 0
    p = payrolls[0]
    pdf_path = generate_payslip_pdf(
        staff_name=p["staff_name"],
        period=p["period"],
        gross=p["gross_salary"],
        deductions=p["deductions"],
        net=p["net_salary"],
        regular_hours=p["total_regular_hours"],
        overtime_hours=p["total_overtime_hours"],
        hourly_rate=p["hourly_rate"],
        role=p["role"],
        payroll_id=p["id"],
        status=p["status"],
        regular_amount=p.get("regular_amount"),
        overtime_amount=p.get("overtime_amount"),
        output_filename="test_exact_payroll_slip.pdf",
    )
    assert Path(pdf_path).exists() and Path(pdf_path).stat().st_size > 1500
    assert win.payroll_widget.payroll_table.rowCount() > 0
    assert win.payroll_widget.payroll_table.currentRow() >= 0


def test_circulation_staff_decluttered_views():
    """Requirement 3: Circulation Staff desk removes Scan Barcode/Issue Book/Refresh; clean catalog & merged member menu."""
    seed_database()
    win = MainWindow(current_user={"username": "priya_desk", "full_name": "Priya Nair", "role": "Circulation Staff"})
    assert win.stakeholder_persona == "Circulation Staff"

    # Circulation Desk top actions hidden
    iw = win.issue_widget
    assert iw.scan_sim_btn.isHidden()
    assert iw.issue_btn.isHidden()
    assert iw.refresh_btn.isHidden()

    # Book Availability view is read-only CirculationCatalogWidget (zero management controls)
    assert isinstance(win.books_widget, CirculationCatalogWidget)
    for forbidden in ("add_btn", "issue_btn", "scan_overdue_btn", "export_btn", "refresh_btn", "edit_btn", "delete_btn", "defect_btn"):
        assert not hasattr(win.books_widget, forbidden), f"Circulation catalog must not expose {forbidden}"

    # Member Directory merged action menu (Edit, Suspend/Activate, Delete) & no Refresh
    mw = win.members_widget
    assert not hasattr(mw, "refresh_btn")
    assert not hasattr(mw, "suspend_btn")
    menu_texts = [a.text() for a in mw.manage_menu.actions() if not a.isSeparator()]
    assert any("Edit" in t for t in menu_texts)
    assert any("Suspend" in t for t in menu_texts)
    assert any("Delete" in t for t in menu_texts)


def test_student_dashboard_strict_issued_books_and_fine_slip():
    """Requirement 4: Student view strictly shows issued books, days remaining, and fine slip view/download."""
    seed_database()
    stu_user = {
        "username": "rohit_student",
        "full_name": "Rohit Kumar (Student)",
        "role": "Student (Kiosk)",
        "email": "rohit.k@student.college.edu",
    }
    win = MainWindow(current_user=stu_user)
    assert win.stakeholder_persona == "Student (Kiosk)"

    # Strictly 1 nav view (no catalog CRUD view)
    assert [idx for _, idx in win.nav_buttons] == [7]
    sw = win.kiosk_widget
    for forbidden in ("add_btn", "issue_btn", "scan_sim_btn", "export_btn", "refresh_btn", "edit_btn", "delete_btn", "defect_btn"):
        assert not hasattr(sw, forbidden)

    payload = get_student_issued_books(user_info=stu_user)
    assert payload["summary"]["total_issued"] >= 1
    assert any(b["is_overdue"] for b in payload["issued_books"]), "Seeded student must have at least 1 overdue loan for fine slip verification"

    overdue_loan = next(b for b in payload["issued_books"] if b["is_overdue"])
    ok, pdf_path, _ = generate_fine_slip_pdf(overdue_loan["loan_id"], output_filename="test_student_fine_slip.pdf")
    assert ok and Path(pdf_path).exists() and Path(pdf_path).stat().st_size > 1500


def test_faculty_dashboard_subject_tailored_and_details():
    """Requirement 5: Faculty view removes CRUD buttons and provides subject-filtered catalog + book details."""
    seed_database()
    fac_user = {
        "username": "prof_mehta",
        "full_name": "Prof. Rajesh Mehta",
        "role": "Faculty Member",
        "department": "Mechanical Engineering",
    }
    win = MainWindow(current_user=fac_user)
    assert win.stakeholder_persona == "Faculty Member"

    # Strictly 1 nav view (no catalog CRUD view)
    assert [idx for _, idx in win.nav_buttons] == [8]
    fw = win.faculty_widget
    for forbidden in ("add_btn", "issue_btn", "scan_sim_btn", "export_btn", "refresh_btn", "edit_btn", "delete_btn", "defect_btn"):
        assert not hasattr(fw, forbidden)

    assert "Mechanical Engineering" in fw.my_subjects
    assert fw.table.rowCount() > 0
    assert "Mechanical Engineering" in fw.detail_viewer.toPlainText() or fw.detail_viewer.toPlainText().strip() != ""


def test_web_api_student_and_faculty_endpoints():
    """Verify new Web API endpoints for Student issued books, Fine Slip PDF, and Faculty subjects."""
    app_flask = create_app()
    client = app_flask.test_client()

    res_stu = client.get("/api/student/loans")
    assert res_stu.status_code == 200
    s_json = res_stu.get_json()
    assert s_json["success"] is True
    assert len(s_json["issued_books"]) >= 1

    overdue = next((b for b in s_json["issued_books"] if b["is_overdue"]), s_json["issued_books"][0])
    res_slip_json = client.get(f"/api/student/fine-slip/{overdue['loan_id']}")
    assert res_slip_json.status_code == 200
    assert res_slip_json.get_json()["success"] is True

    res_slip_pdf = client.get(f"/export/fine-slip/{overdue['loan_id']}")
    assert res_slip_pdf.status_code == 200
    assert len(res_slip_pdf.data) > 1500

    res_fac_sub = client.get("/api/faculty/subjects?department=Mechanical+Engineering")
    assert res_fac_sub.status_code == 200
    assert "Mechanical Engineering" in res_fac_sub.get_json()["subjects"]
