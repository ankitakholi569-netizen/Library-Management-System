"""
Student Issued Books Dashboard (FR-01) & Faculty Subject Library Portal (FR-02).
Course: BBAT104 - Total Quality Management.

Strict Role Separation & UI Decluttering:
- Student Dashboard: Strictly shows currently issued books for the logged-in
  student, exact days remaining until due date (or overdue countdown), and
  Fine Slip view/download when a book is overdue. Zero catalog CRUD controls.
- Faculty Library Dashboard: Dedicated subject-tailored book browser with full
  book details inspector panel. Zero catalog CRUD controls.
"""

from pathlib import Path
from PySide6.QtWidgets import (
    QWidget,
    QVBoxLayout,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QPushButton,
    QTableWidget,
    QTableWidgetItem,
    QHeaderView,
    QFrame,
    QComboBox,
    QCheckBox,
    QSpinBox,
    QMessageBox,
    QAbstractItemView,
    QDialog,
    QTextEdit,
    QSplitter,
    QFormLayout,
)
from PySide6.QtCore import Qt, QUrl
from PySide6.QtGui import QColor, QFont, QDesktopServices

from services.search_service import faculty_research_search
from services.library_service import (
    get_book_categories,
    get_student_issued_books,
    get_loan_fine_slip_data,
    get_book_by_id,
)
from services.report_service import generate_fine_slip_pdf
from services.role_service import get_faculty_subjects


# ==============================================================================
# FINE SLIP PREVIEW & PDF DOWNLOAD DIALOG (Student)
# ==============================================================================
class FineSlipPreviewDialog(QDialog):
    """Displays the overdue fine slip details and allows one-click PDF download."""

    def __init__(self, loan_id: int, parent=None):
        super().__init__(parent)
        self.loan_id = loan_id
        self.slip = get_loan_fine_slip_data(loan_id)
        self.saved_pdf_path = None
        self.setWindowTitle(f"Overdue Fine Slip — Loan #{loan_id}")
        self.setMinimumSize(520, 420)
        self._build_ui()

    def _build_ui(self):
        lay = QVBoxLayout(self)
        lay.setContentsMargins(20, 18, 20, 18)
        lay.setSpacing(12)

        title = QLabel(f"📄 Overdue Fine Slip — Loan #{self.loan_id}")
        title.setStyleSheet("font-size:18px;font-weight:800;color:#991B1B;")
        lay.addWidget(title)

        viewer = QTextEdit()
        viewer.setReadOnly(True)
        viewer.setStyleSheet("background:#FFF7F7;border:1px solid #FECACA;border-radius:8px;padding:10px;font-size:13px;")

        if self.slip:
            s = self.slip
            status_badge = "PAID" if s["fine_paid"] else "UNPAID — DUE AT COUNTER"
            viewer.setHtml(f"""
                <div style="font-family:'Segoe UI', sans-serif;">
                    <p style="margin:2px 0;"><b>Student:</b> {s['member_name']} ({s['member_usn']})</p>
                    <p style="margin:2px 0;"><b>Department:</b> {s['member_department']} &nbsp;|&nbsp; <b>Generated:</b> {s['generated_on']}</p>
                    <hr style="border:none;border-top:1px solid #FECACA;margin:10px 0;"/>
                    <table width="100%" cellspacing="6">
                        <tr><td><b>Book Title:</b></td><td>{s['book_title']}</td></tr>
                        <tr><td><b>Author / ISBN:</b></td><td>{s['book_author']} ({s['isbn']})</td></tr>
                        <tr><td><b>Issued Date:</b></td><td>{s['borrow_date']}</td></tr>
                        <tr><td><b>Due Date:</b></td><td>{s['due_date']}</td></tr>
                        <tr><td><b>Days Overdue:</b></td><td style="color:#DC2626;"><b>{s['overdue_days']} day(s)</b></td></tr>
                        <tr><td><b>Daily Fine Rate:</b></td><td>INR {s['fine_rate_per_day']:.2f} / day</td></tr>
                        <tr style="background:#FEE2E2;">
                            <td style="color:#991B1B;"><b>TOTAL FINE PAYABLE:</b></td>
                            <td style="color:#991B1B;"><b>INR {s['fine_amount']:.2f} ({status_badge})</b></td>
                        </tr>
                    </table>
                </div>
            """)
        else:
            viewer.setPlainText("Fine slip details unavailable for this loan record.")
        lay.addWidget(viewer)

        self.status_lbl = QLabel("")
        self.status_lbl.setStyleSheet("font-size:11px;color:#059669;font-weight:600;")
        lay.addWidget(self.status_lbl)

        btns = QHBoxLayout()
        btns.addStretch()

        dl_btn = QPushButton("⬇️ Download PDF Fine Slip")
        dl_btn.setStyleSheet("background-color:#DC2626;color:#FFFFFF;font-weight:700;padding:8px 16px;border-radius:6px;border:none;")
        dl_btn.clicked.connect(self._download_pdf)
        btns.addWidget(dl_btn)

        close_btn = QPushButton("Close")
        close_btn.setStyleSheet("padding:8px 16px;border-radius:6px;")
        close_btn.clicked.connect(self.accept)
        btns.addWidget(close_btn)
        lay.addLayout(btns)

    def _download_pdf(self):
        ok, path, msg = generate_fine_slip_pdf(self.loan_id)
        if ok and path:
            self.saved_pdf_path = path
            self.status_lbl.setText(f"Saved PDF: {path}")
            QDesktopServices.openUrl(QUrl.fromLocalFile(str(Path(path).resolve())))
        else:
            QMessageBox.warning(self, "Download Failed", msg)


# ==============================================================================
# 1. STUDENT DASHBOARD WIDGET (Strictly Issued Books, Days Remaining & Fine Slip)
# ==============================================================================
class StudentKioskWidget(QWidget):
    """
    Student Library Dashboard.
    Strictly displays:
      - Currently issued books for the logged-in student
      - Exact number of days remaining until return due date (and overdue status)
      - Fine slip view/download when a book is overdue
    Contains zero catalog management, issue, scan, export, edit, delete, or defect controls.
    """

    COLS = [
        "Loan #", "Book Title", "Author", "ISBN",
        "Issued Date", "Due Date", "Days Remaining / Status", "Fine (INR)", "Fine Slip"
    ]

    def __init__(self, current_user=None, parent=None):
        super().__init__(parent)
        self.current_user = current_user or {}
        self._setup_ui()
        self.refresh_data()

    def _setup_ui(self):
        layout = QVBoxLayout(self)
        layout.setContentsMargins(24, 20, 24, 20)
        layout.setSpacing(14)

        # Header Banner
        header = QHBoxLayout()
        title_box = QVBoxLayout()
        title_box.setSpacing(2)
        title = QLabel("🎓 My Issued Books & Due Dates")
        title.setStyleSheet("font-size: 22px; font-weight: 800; color: #0F172A;")
        self.student_sub = QLabel("Currently issued textbooks, exact return countdown, and overdue fine slips")
        self.student_sub.setStyleSheet("font-size: 13px; color: #64748B;")
        title_box.addWidget(title)
        title_box.addWidget(self.student_sub)
        header.addLayout(title_box)
        header.addStretch()

        self.identity_badge = QLabel("Student Account")
        self.identity_badge.setStyleSheet(
            "background-color: #EFF6FF; color: #1D4ED8; font-weight: 700; "
            "padding: 6px 14px; border-radius: 6px; border: 1px solid #BFDBFE; font-size: 12px;"
        )
        header.addWidget(self.identity_badge)
        layout.addLayout(header)

        # Summary KPI Cards
        kpi_row = QHBoxLayout()
        kpi_row.setSpacing(12)
        self.card_issued = self._make_kpi_card("Issued Books", "0", "#2563EB")
        self.card_due_soon = self._make_kpi_card("Due Soon (<= 3 Days)", "0", "#F59E0B")
        self.card_overdue = self._make_kpi_card("Overdue Books", "0", "#EF4444")
        self.card_fine = self._make_kpi_card("Total Fine Due", "INR 0.00", "#DC2626")
        kpi_row.addWidget(self.card_issued)
        kpi_row.addWidget(self.card_due_soon)
        kpi_row.addWidget(self.card_overdue)
        kpi_row.addWidget(self.card_fine)
        layout.addLayout(kpi_row)

        # Empty State Banner (hidden when books exist)
        self.empty_banner = QLabel("📚 You currently have no books issued to your account.")
        self.empty_banner.setAlignment(Qt.AlignCenter)
        self.empty_banner.setStyleSheet(
            "background-color: #F8FAFC; color: #64748B; font-size: 14px; font-weight: 600; "
            "padding: 28px; border: 1px dashed #CBD5E1; border-radius: 10px;"
        )
        self.empty_banner.setVisible(False)
        layout.addWidget(self.empty_banner)

        # Issued Books Table
        self.table = QTableWidget()
        self.table.setColumnCount(len(self.COLS))
        self.table.setHorizontalHeaderLabels(self.COLS)
        self.table.horizontalHeader().setSectionResizeMode(QHeaderView.Stretch)
        self.table.horizontalHeader().setSectionResizeMode(0, QHeaderView.ResizeToContents)
        self.table.verticalHeader().setVisible(False)
        self.table.setSelectionBehavior(QAbstractItemView.SelectRows)
        self.table.setEditTriggers(QAbstractItemView.NoEditTriggers)
        self.table.setAlternatingRowColors(True)
        layout.addWidget(self.table)

    def _make_kpi_card(self, title: str, val: str, accent: str) -> QFrame:
        card = QFrame()
        card.setStyleSheet(
            f"QFrame {{ background:#FFFFFF; border:1px solid #E2E8F0; border-left:4px solid {accent}; "
            f"border-radius:8px; padding:10px 14px; }}"
        )
        lay = QVBoxLayout(card)
        lay.setContentsMargins(4, 2, 4, 2)
        lay.setSpacing(2)
        t = QLabel(title.upper())
        t.setStyleSheet("font-size:10px;font-weight:700;color:#64748B;letter-spacing:0.5px;")
        v = QLabel(val)
        v.setStyleSheet("font-size:20px;font-weight:800;color:#0F172A;")
        lay.addWidget(t)
        lay.addWidget(v)
        card._val_lbl = v
        return card

    def refresh_search(self):
        """Backward-compatible alias for refresh_data."""
        self.refresh_data()

    def refresh_data(self):
        payload = get_student_issued_books(user_info=self.current_user)
        member = payload.get("member")
        issued = payload.get("issued_books", [])
        summary = payload.get("summary", {})

        if member:
            self.identity_badge.setText(f"{member['name']} • {member['usn']} ({member['department']})")
            self.student_sub.setText(
                f"Active library borrowings for {member['name']} ({member['usn']}) • 14-day return policy (INR 5/day overdue fine)"
            )
        else:
            self.identity_badge.setText(self.current_user.get("full_name", "Student Account"))

        self.card_issued._val_lbl.setText(str(summary.get("total_issued", 0)))
        self.card_due_soon._val_lbl.setText(str(summary.get("due_soon_count", 0)))
        self.card_overdue._val_lbl.setText(str(summary.get("overdue_count", 0)))
        self.card_fine._val_lbl.setText(f"INR {summary.get('total_fine', 0.0):.2f}")

        if not issued:
            self.empty_banner.setVisible(True)
            self.table.setRowCount(0)
            return

        self.empty_banner.setVisible(False)
        self.table.setRowCount(len(issued))

        for row, item in enumerate(issued):
            def _it(txt, align=Qt.AlignLeft):
                cell = QTableWidgetItem(str(txt))
                cell.setTextAlignment(align | Qt.AlignVCenter)
                cell.setFlags(cell.flags() & ~Qt.ItemIsEditable)
                return cell

            self.table.setItem(row, 0, _it(f"#{item['loan_id']}", Qt.AlignCenter))
            self.table.setItem(row, 1, _it(item["book_title"]))
            self.table.setItem(row, 2, _it(item["book_author"]))
            self.table.setItem(row, 3, _it(item["isbn"]))
            self.table.setItem(row, 4, _it(item["borrow_date"], Qt.AlignCenter))
            self.table.setItem(row, 5, _it(item["due_date"], Qt.AlignCenter))

            days_item = _it(item["days_label"], Qt.AlignCenter)
            days_item.setFont(QFont("Segoe UI", 10, QFont.Bold))
            if item["is_overdue"]:
                days_item.setBackground(QColor("#FEE2E2"))
                days_item.setForeground(QColor("#991B1B"))
            elif item["days_remaining"] <= 3:
                days_item.setBackground(QColor("#FEF3C7"))
                days_item.setForeground(QColor("#92400E"))
            else:
                days_item.setBackground(QColor("#D1FAE5"))
                days_item.setForeground(QColor("#065F46"))
            self.table.setItem(row, 6, days_item)

            fine_val = float(item.get("fine_amount", 0.0))
            fine_item = _it(f"INR {fine_val:.2f}", Qt.AlignRight)
            if fine_val > 0:
                fine_item.setForeground(QColor("#DC2626"))
                fine_item.setFont(QFont("Segoe UI", 10, QFont.Bold))
            self.table.setItem(row, 7, fine_item)

            if item["is_overdue"] or fine_val > 0:
                slip_btn = QPushButton("📄 View / Download Slip")
                slip_btn.setStyleSheet(
                    "background-color:#DC2626;color:#FFFFFF;font-weight:700;padding:5px 10px;"
                    "border-radius:5px;border:none;font-size:11px;"
                )
                slip_btn.setToolTip("Preview overdue fine calculation and download PDF fine slip")
                lid = item["loan_id"]
                slip_btn.clicked.connect(lambda checked=False, loan_id=lid: self._open_fine_slip(loan_id))
                self.table.setCellWidget(row, 8, slip_btn)
            else:
                ok_lbl = QLabel("✓ On Time")
                ok_lbl.setAlignment(Qt.AlignCenter)
                ok_lbl.setStyleSheet("color:#059669;font-weight:700;font-size:11px;")
                self.table.setCellWidget(row, 8, ok_lbl)

    def _open_fine_slip(self, loan_id: int):
        dlg = FineSlipPreviewDialog(loan_id=loan_id, parent=self)
        dlg.exec()


StudentDashboardWidget = StudentKioskWidget


# ==============================================================================
# 2. FACULTY LIBRARY DASHBOARD WIDGET (FR-02 Subject-Tailored Catalog & Details)
# ==============================================================================
class FacultyResearchWidget(QWidget):
    """
    Dedicated Faculty Library Dashboard.
    Allows faculty members to browse books and view full book details
    filtered/tailored to their academic subject(s).
    Contains zero catalog management, issue, scan, export, edit, delete, or defect controls.
    """

    def __init__(self, current_user=None, parent=None):
        super().__init__(parent)
        self.current_user = current_user or {}
        self.client_id = self.current_user.get("username", "faculty_default")
        self.faculty_dept = self.current_user.get("department", "Mechanical Engineering")
        self.my_subjects = get_faculty_subjects(self.faculty_dept)
        self._results_cache = []
        self._setup_ui()
        self.refresh_data()

    def _setup_ui(self):
        layout = QVBoxLayout(self)
        layout.setContentsMargins(24, 20, 24, 20)
        layout.setSpacing(14)

        # Header Banner
        header = QHBoxLayout()
        title_box = QVBoxLayout()
        title_box.setSpacing(2)
        title = QLabel("🔬 Faculty Library & Subject Catalog")
        title.setStyleSheet("font-size: 22px; font-weight: 800; color: #0F172A;")
        sub = QLabel(
            f"Tailored academic collection for {self.faculty_dept} • Subjects: {', '.join(self.my_subjects)}"
        )
        sub.setStyleSheet("font-size: 13px; color: #64748B;")
        title_box.addWidget(title)
        title_box.addWidget(sub)
        header.addLayout(title_box)
        header.addStretch()

        self.subject_badge = QLabel(f"🏛️ Dept: {self.faculty_dept}")
        self.subject_badge.setStyleSheet(
            "background-color: #EDE9FE; color: #5B21B6; font-weight: 700; "
            "padding: 6px 14px; border-radius: 6px; border: 1px solid #DDD6FE; font-size: 12px;"
        )
        header.addWidget(self.subject_badge)
        layout.addLayout(header)

        # Subject-Tailored Filter Card
        filter_card = QFrame()
        filter_card.setStyleSheet("background-color: #FFFFFF; border: 1px solid #E2E8F0; border-radius: 10px; padding: 12px;")
        f_layout = QVBoxLayout(filter_card)
        f_layout.setSpacing(10)

        # Row 1: Search + Subject Selector + Sort
        r1 = QHBoxLayout()
        self.search_input = QLineEdit()
        self.search_input.setPlaceholderText("🔍 Search title, author, ISBN, or DOI...")
        self.search_input.setStyleSheet("padding: 8px 12px; border: 1.5px solid #CBD5E1; border-radius: 6px; font-size: 13px;")
        self.search_input.textChanged.connect(self.refresh_search)
        r1.addWidget(self.search_input, 3)

        self.category_combo = QComboBox()
        self.category_combo.addItem(f"🎯 My Subjects ({', '.join(self.my_subjects[:2])})", "__MY_SUBJECTS__")
        self.category_combo.addItem("All Subjects", "")
        for cat in get_book_categories():
            self.category_combo.addItem(cat, cat)
        self.category_combo.currentIndexChanged.connect(self.refresh_search)
        r1.addWidget(self.category_combo, 2)

        self.sort_combo = QComboBox()
        self.sort_combo.addItem("⭐ Highest Citations", "citations")
        self.sort_combo.addItem("📅 Newest Edition", "year_desc")
        self.sort_combo.addItem("🔤 Title (A-Z)", "title")
        self.sort_combo.currentIndexChanged.connect(self.refresh_search)
        r1.addWidget(self.sort_combo, 2)
        f_layout.addLayout(r1)

        # Row 2: Quick Subject Pills + Peer Reviewed + Year Range
        r2 = QHBoxLayout()
        r2.addWidget(QLabel("Min Year:"))
        self.min_year = QSpinBox()
        self.min_year.setRange(1950, 2030)
        self.min_year.setValue(1990)
        self.min_year.valueChanged.connect(self.refresh_search)
        r2.addWidget(self.min_year)

        r2.addWidget(QLabel("Max Year:"))
        self.max_year = QSpinBox()
        self.max_year.setRange(1950, 2030)
        self.max_year.setValue(2026)
        self.max_year.valueChanged.connect(self.refresh_search)
        r2.addWidget(self.max_year)

        self.peer_reviewed_cb = QCheckBox("Peer-Reviewed Only")
        self.peer_reviewed_cb.setStyleSheet("font-weight: 600; color: #334155;")
        self.peer_reviewed_cb.stateChanged.connect(self.refresh_search)
        r2.addWidget(self.peer_reviewed_cb)

        self.avail_only_cb = QCheckBox("Available on Shelf Only")
        self.avail_only_cb.setStyleSheet("font-weight: 600; color: #334155;")
        self.avail_only_cb.stateChanged.connect(self.refresh_search)
        r2.addWidget(self.avail_only_cb)

        r2.addStretch()
        self.reset_btn = QPushButton("Reset Filters")
        self.reset_btn.setStyleSheet("padding: 5px 12px; background-color: #E2E8F0; border-radius: 6px; font-weight: 600;")
        self.reset_btn.clicked.connect(self._reset_filters)
        r2.addWidget(self.reset_btn)
        f_layout.addLayout(r2)
        layout.addWidget(filter_card)

        # Splitter: Left Book Catalog Table | Right Full Book Details Panel
        splitter = QSplitter(Qt.Horizontal)

        self.table = QTableWidget()
        self.table.setColumnCount(7)
        self.table.setHorizontalHeaderLabels([
            "Book Title", "Author(s)", "Subject", "Year", "Citations", "Available", "Shelf"
        ])
        self.table.horizontalHeader().setSectionResizeMode(QHeaderView.Stretch)
        self.table.horizontalHeader().setSectionResizeMode(3, QHeaderView.ResizeToContents)
        self.table.horizontalHeader().setSectionResizeMode(4, QHeaderView.ResizeToContents)
        self.table.verticalHeader().setVisible(False)
        self.table.setSelectionBehavior(QAbstractItemView.SelectRows)
        self.table.setSelectionMode(QAbstractItemView.SingleSelection)
        self.table.setEditTriggers(QAbstractItemView.NoEditTriggers)
        self.table.setAlternatingRowColors(True)
        self.table.currentItemChanged.connect(self._on_book_selected)
        splitter.addWidget(self.table)

        # Full Book Details Card
        self.detail_card = QFrame()
        self.detail_card.setMinimumWidth(330)
        self.detail_card.setStyleSheet(
            "QFrame { background:#FFFFFF; border:1px solid #CBD5E1; border-radius:10px; padding:14px; }"
        )
        d_lay = QVBoxLayout(self.detail_card)
        d_lay.setSpacing(10)

        d_hdr = QLabel("📖 Full Book Details")
        d_hdr.setStyleSheet("font-size:16px;font-weight:800;color:#0F172A;border:none;padding:0;")
        d_lay.addWidget(d_hdr)

        self.detail_viewer = QTextEdit()
        self.detail_viewer.setReadOnly(True)
        self.detail_viewer.setStyleSheet("border:none;background:#F8FAFC;border-radius:8px;padding:10px;font-size:13px;")
        self.detail_viewer.setHtml("<p style='color:#64748B;'>Select a book from the subject list to inspect complete bibliographic & shelf details.</p>")
        d_lay.addWidget(self.detail_viewer)

        splitter.addWidget(self.detail_card)
        splitter.setSizes([720, 360])
        layout.addWidget(splitter, 1)

    def _reset_filters(self):
        self.search_input.clear()
        self.category_combo.setCurrentIndex(0)
        self.sort_combo.setCurrentIndex(0)
        self.min_year.setValue(1990)
        self.max_year.setValue(2026)
        self.peer_reviewed_cb.setChecked(False)
        self.avail_only_cb.setChecked(False)
        self.refresh_search()

    def refresh_data(self):
        self.refresh_search()

    def refresh_search(self):
        query = self.search_input.text().strip()
        cat_data = self.category_combo.currentData()
        sort_by = self.sort_combo.currentData() or "citations"
        min_y = self.min_year.value()
        max_y = self.max_year.value()
        peer_only = self.peer_reviewed_cb.isChecked()
        avail_only = self.avail_only_cb.isChecked()

        # Pass None to backend when filtering across multiple "My Subjects" or "All Subjects"
        backend_cat = cat_data if (cat_data and cat_data != "__MY_SUBJECTS__") else None

        data = faculty_research_search(
            query=query,
            category=backend_cat,
            min_year=min_y,
            max_year=max_y,
            peer_reviewed_only=peer_only,
            sort_by=sort_by,
            client_id=self.client_id,
        )

        if not data.get("success"):
            if data.get("rate_limit_breach"):
                QMessageBox.warning(self, "Rate Limit Notice", data.get("error", "Rate limit exceeded."))
            return

        results = data.get("results", [])
        if cat_data == "__MY_SUBJECTS__":
            allowed_lower = {s.lower() for s in self.my_subjects}
            results = [b for b in results if str(b.get("category", "")).lower() in allowed_lower]
        if avail_only:
            results = [b for b in results if b.get("available_copies", 0) > 0]

        self._results_cache = results
        self.table.setRowCount(len(results))

        for row, b in enumerate(results):
            def _it(val, align=Qt.AlignLeft):
                item = QTableWidgetItem(str(val))
                item.setTextAlignment(align | Qt.AlignVCenter)
                item.setFlags(item.flags() & ~Qt.ItemIsEditable)
                return item

            self.table.setItem(row, 0, _it(b.get("title", "")))
            self.table.setItem(row, 1, _it(b.get("author", "")))
            self.table.setItem(row, 2, _it(b.get("category", "")))
            self.table.setItem(row, 3, _it(b.get("year", ""), Qt.AlignCenter))

            cit_item = _it(f"⭐ {b.get('citation_count', 0):,}", Qt.AlignCenter)
            cit_item.setForeground(QColor("#1D4ED8"))
            self.table.setItem(row, 4, cit_item)

            avail = b.get("available_copies", 0)
            total = b.get("total_copies", 0)
            avail_item = _it(f"{avail} / {total}", Qt.AlignCenter)
            avail_item.setForeground(QColor("#059669") if avail > 0 else QColor("#DC2626"))
            self.table.setItem(row, 5, avail_item)
            self.table.setItem(row, 6, _it(b.get("shelf_location", "")))

        if results:
            self.table.selectRow(0)
            self._show_book_details(results[0])
        else:
            self.detail_viewer.setHtml("<p style='color:#64748B;'>No books match your current subject filters.</p>")

    def _on_book_selected(self, current, _prev):
        if not current:
            return
        row = current.row()
        if 0 <= row < len(self._results_cache):
            self._show_book_details(self._results_cache[row])

    def _show_book_details(self, b: dict):
        avail = b.get("available_copies", 0)
        total = b.get("total_copies", 0)
        avail_badge = (
            f"<span style='color:#059669;font-weight:bold;'>Available ({avail} of {total} copies)</span>"
            if avail > 0
            else f"<span style='color:#DC2626;font-weight:bold;'>Checked Out (0 of {total} copies)</span>"
        )
        peer_str = "Verified Peer-Reviewed" if b.get("is_peer_reviewed") else "Standard Textbook / Reference"
        quality_str = "Flagged for Inspection" if b.get("defect_flag") else "Inspected OK"
        self.detail_viewer.setHtml(f"""
            <div style="font-family:'Segoe UI', sans-serif; color:#0F172A;">
                <h3 style="margin:0 0 4px 0;color:#1E3A8A;">{b.get('title', '')}</h3>
                <p style="margin:0 0 10px 0;color:#475569;">by <b>{b.get('author', '')}</b></p>
                <hr style="border:none;border-top:1px solid #CBD5E1;margin:8px 0;"/>
                <table width="100%" cellspacing="6">
                    <tr><td><b>Subject:</b></td><td>{b.get('category', '')}</td></tr>
                    <tr><td><b>Edition:</b></td><td>{b.get('edition', '1st Edition')}</td></tr>
                    <tr><td><b>Publication Year:</b></td><td>{b.get('year', '')}</td></tr>
                    <tr><td><b>ISBN:</b></td><td><code>{b.get('isbn', '')}</code></td></tr>
                    <tr><td><b>DOI / Identifier:</b></td><td><code>{b.get('doi', 'N/A')}</code></td></tr>
                    <tr><td><b>Peer Review:</b></td><td>{peer_str}</td></tr>
                    <tr><td><b>Citations:</b></td><td>⭐ {b.get('citation_count', 0):,}</td></tr>
                    <tr><td><b>Shelf Location:</b></td><td><b>{b.get('shelf_location', '')}</b></td></tr>
                    <tr><td><b>Availability:</b></td><td>{avail_badge}</td></tr>
                    <tr><td><b>Physical Condition:</b></td><td>{quality_str}</td></tr>
                </table>
            </div>
        """)


FacultyDashboardWidget = FacultyResearchWidget
