"""
Books Widget — Full CRUD for Library Book Catalog.
Course: BBAT104 — Total Quality Management.

Features:
  - Instant search bar with live filtering (title/author/ISBN/category)
  - Category + availability filter dropdowns
  - Sortable multi-column table with latency KPI display
  - Add Book / Edit Book dialogs with full validation
  - Delete with active-loan guard
  - TQM defect flag toggle
  - Export Catalog to Excel
"""

from PySide6.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QLabel, QPushButton,
    QTableWidget, QTableWidgetItem, QHeaderView, QLineEdit,
    QComboBox, QDialog, QFormLayout, QSpinBox, QCheckBox,
    QMessageBox, QFrame, QDialogButtonBox, QTextEdit, QAbstractItemView,
    QTabWidget, QMenu, QGridLayout,
)
from PySide6.QtCore import Qt, QTimer
from PySide6.QtGui import QColor, QFont, QAction

from services.library_service import (
    get_all_books, get_book_categories, add_book, update_book,
    delete_book, get_book_by_id, issue_book, return_book,
    mark_fine_paid, get_dashboard_kpis,
)
from services.search_service import search_books, search_loans
from services.logger_service import get_logger
from gui.issue_widget import IssueBookDialog

logger = get_logger("gui.books_widget")

# ── Shared style helpers ──────────────────────────────────────────────────────
_BTN_PRIMARY = "background-color:#2563EB;color:#fff;font-weight:700;padding:8px 16px;border-radius:6px;border:none;"
_BTN_SUCCESS = "background-color:#10B981;color:#fff;font-weight:700;padding:8px 16px;border-radius:6px;border:none;"
_BTN_DANGER  = "background-color:#EF4444;color:#fff;font-weight:700;padding:8px 14px;border-radius:6px;border:none;"
_BTN_DARK    = "background-color:#0F172A;color:#fff;font-weight:700;padding:8px 16px;border-radius:6px;border:none;"
_BTN_WARN    = "background-color:#F59E0B;color:#fff;font-weight:700;padding:8px 14px;border-radius:6px;border:none;"


# ══════════════════════════════════════════════════════════════════════════════
# ADD / EDIT BOOK DIALOG
# ══════════════════════════════════════════════════════════════════════════════
class BookDialog(QDialog):
    """Modal dialog for adding or editing a book record with strict field validation."""

    def __init__(self, book_data: dict = None, parent=None):
        super().__init__(parent)
        self.book_data = book_data  # None = add mode
        self.setWindowTitle("Add New Book" if not book_data else f"Edit Book — ID #{book_data['id']}")
        self.setMinimumWidth(520)
        self.setModal(True)
        self._build_ui()
        if book_data:
            self._populate(book_data)

    def _build_ui(self):
        layout = QVBoxLayout(self)
        layout.setContentsMargins(24, 20, 24, 20)
        layout.setSpacing(14)

        # Title
        mode_title = "Add New Book to Catalog" if not self.book_data else "Edit Book Record"
        title_lbl = QLabel(mode_title)
        title_lbl.setStyleSheet("font-size:18px;font-weight:800;color:#0F172A;")
        layout.addWidget(title_lbl)

        # Form
        form = QFormLayout()
        form.setLabelAlignment(Qt.AlignRight)
        form.setSpacing(10)

        self.f_title    = QLineEdit(); self.f_title.setPlaceholderText("e.g. Introduction to Algorithms")
        self.f_author   = QLineEdit(); self.f_author.setPlaceholderText("e.g. Cormen, Leiserson, Rivest")
        self.f_isbn     = QLineEdit(); self.f_isbn.setPlaceholderText("e.g. 978-0-262-03384-8")
        self.btn_autofill = QPushButton("🔍 Autofill ISBN")
        self.btn_autofill.setStyleSheet("background-color:#0284C7;color:white;font-weight:700;padding:6px 12px;border-radius:6px;border:none;")
        self.btn_autofill.clicked.connect(self._autofill_from_isbn)
        self.f_category = QComboBox()
        self.f_category.setEditable(True)
        cats = ["Computer Science", "Electronics", "Mathematics", "Mechanical Engineering",
                "Civil Engineering", "Management", "Science", "Artificial Intelligence", "General"]
        self.f_category.addItems(cats)

        self.f_year   = QSpinBox(); self.f_year.setRange(1000, 2100); self.f_year.setValue(2024)
        self.f_copies = QSpinBox(); self.f_copies.setRange(1, 9999);  self.f_copies.setValue(1)
        self.f_shelf  = QLineEdit(); self.f_shelf.setPlaceholderText("e.g. Aisle 1 - Rack A")
        self.f_shelf.setText("Aisle 1 - Rack A")
        self.f_defect = QCheckBox("Mark as defective (TQM inspection failed)")
        self.f_defect.setStyleSheet("color:#EF4444;font-weight:600;")
        self.f_notes  = QTextEdit(); self.f_notes.setPlaceholderText("Defect notes (required if marked defective)...")
        self.f_notes.setMaximumHeight(70)

        isbn_layout = QHBoxLayout()
        isbn_layout.addWidget(self.f_isbn, 1)
        isbn_layout.addWidget(self.btn_autofill)

        form.addRow("Title *",          self.f_title)
        form.addRow("Author(s) *",      self.f_author)
        form.addRow("ISBN *",           isbn_layout)
        form.addRow("Category *",       self.f_category)
        form.addRow("Year Published *", self.f_year)
        form.addRow("Total Copies *",   self.f_copies)
        form.addRow("Shelf Location *", self.f_shelf)
        form.addRow("",                 self.f_defect)
        form.addRow("Defect Notes",     self.f_notes)

        layout.addLayout(form)

        # Buttons
        btns = QDialogButtonBox(QDialogButtonBox.Save | QDialogButtonBox.Cancel)
        btns.button(QDialogButtonBox.Save).setStyleSheet(_BTN_PRIMARY)
        btns.button(QDialogButtonBox.Cancel).setStyleSheet("padding:8px 14px;border-radius:6px;")
        btns.accepted.connect(self._validate_and_accept)
        btns.rejected.connect(self.reject)
        layout.addWidget(btns)

    
    def _autofill_from_isbn(self):
        """Auto-fetches book metadata from OpenLibrary / Google Books API."""
        isbn = self.f_isbn.text().strip()
        if not isbn:
            QMessageBox.information(self, "ISBN Required", "Please enter an ISBN number first.")
            return

        self.btn_autofill.setText("Fetching...")
        self.btn_autofill.setEnabled(False)
        from services.isbn_service import fetch_isbn_metadata
        meta = fetch_isbn_metadata(isbn)
        self.btn_autofill.setText("🔍 Autofill ISBN")
        self.btn_autofill.setEnabled(True)

        if meta.get("found"):
            if meta.get("title"):
                self.f_title.setText(meta["title"])
            if meta.get("author"):
                self.f_author.setText(meta["author"])
            if meta.get("year"):
                self.f_year.setValue(int(meta["year"]))
            if meta.get("category"):
                idx = self.f_category.findText(meta["category"])
                if idx >= 0:
                    self.f_category.setCurrentIndex(idx)
                else:
                    self.f_category.setCurrentText(meta["category"])
            QMessageBox.information(
                self, "Autofill Success",
                f"Metadata retrieved via {meta.get('source')}:\n\n"
                f"Title: {meta.get('title')}\n"
                f"Author: {meta.get('author')}\n"
                f"Year: {meta.get('year')} ({meta.get('latency_ms', 0)}ms)"
            )
        else:
            QMessageBox.warning(self, "Not Found", meta.get("message", "ISBN metadata not found."))

    def _populate(self, d: dict):
        self.f_title.setText(d.get("title", ""))
        self.f_author.setText(d.get("author", ""))
        self.f_isbn.setText(d.get("isbn", ""))
        idx = self.f_category.findText(d.get("category", ""))
        if idx >= 0:
            self.f_category.setCurrentIndex(idx)
        else:
            self.f_category.setCurrentText(d.get("category", ""))
        self.f_year.setValue(d.get("year", 2024))
        self.f_copies.setValue(d.get("total_copies", 1))
        self.f_shelf.setText(d.get("shelf_location", "Aisle 1 - Rack A"))
        self.f_defect.setChecked(bool(d.get("defect_flag", False)))
        self.f_notes.setPlainText(d.get("defect_notes", ""))

    def _validate_and_accept(self):
        title = self.f_title.text().strip()
        author = self.f_author.text().strip()
        isbn = self.f_isbn.text().strip()
        category = self.f_category.currentText().strip()
        shelf = self.f_shelf.text().strip()

        if not title:
            QMessageBox.warning(self, "Validation Error", "Book title is required.")
            self.f_title.setFocus()
            return
        if len(title) < 2:
            QMessageBox.warning(self, "Validation Error", "Book title must be at least 2 characters long.")
            self.f_title.setFocus()
            return

        if not author:
            QMessageBox.warning(self, "Validation Error", "Author name is required.")
            self.f_author.setFocus()
            return
        if len(author) < 2:
            QMessageBox.warning(self, "Validation Error", "Author name must be at least 2 characters long.")
            self.f_author.setFocus()
            return

        if not isbn:
            QMessageBox.warning(self, "Validation Error", "ISBN is required.")
            self.f_isbn.setFocus()
            return
        if len(isbn) < 5:
            QMessageBox.warning(self, "Validation Error", "Valid ISBN is required (minimum 5 characters).")
            self.f_isbn.setFocus()
            return

        if not category:
            QMessageBox.warning(self, "Validation Error", "Category is required.")
            self.f_category.setFocus()
            return

        if not shelf:
            QMessageBox.warning(self, "Validation Error", "Shelf location is required.")
            self.f_shelf.setFocus()
            return

        if self.f_copies.value() < 1:
            QMessageBox.warning(self, "Validation Error", "Total copies must be at least 1.")
            self.f_copies.setFocus()
            return

        if self.f_defect.isChecked() and not self.f_notes.toPlainText().strip():
            QMessageBox.warning(self, "Validation Error", "Please provide defect notes explaining the inspection failure.")
            self.f_notes.setFocus()
            return

        self.accept()

    def get_data(self) -> dict:
        return {
            "title":          self.f_title.text().strip(),
            "author":         self.f_author.text().strip(),
            "isbn":           self.f_isbn.text().strip(),
            "category":       self.f_category.currentText().strip() or "General",
            "year":           self.f_year.value(),
            "total_copies":   self.f_copies.value(),
            "shelf_location": self.f_shelf.text().strip() or "Aisle 1 - Rack A",
            "defect_flag":    self.f_defect.isChecked(),
            "defect_notes":   self.f_notes.toPlainText().strip(),
        }


# ══════════════════════════════════════════════════════════════════════════════
# BOOKS WIDGET — MAIN VIEW
# ══════════════════════════════════════════════════════════════════════════════
class BooksWidget(QWidget):
    """
    Full CRUD Book Catalog panel with instant search, filters, sorting,
    defect tagging, and Excel export.
    """

    COLS = ["ID", "Title", "Author(s)", "Category", "ISBN", "Year",
            "Avail / Total", "Shelf Location", "Quality Status"]
    LOAN_COLS = ["Loan #", "Book Title", "Borrower", "USN", "Issued Date", "Due Date", "Status", "Fine (INR)"]

    def __init__(self, current_user: dict = None, parent=None):
        super().__init__(parent)
        self.current_user = current_user or {"username": "rahul_catalog", "role": "Catalog Manager"}
        self._books_cache: list = []
        self._search_timer = QTimer(self)
        self._search_timer.setSingleShot(True)
        self._search_timer.timeout.connect(self._do_search)
        self._loan_search_timer = QTimer(self)
        self._loan_search_timer.setSingleShot(True)
        self._loan_search_timer.timeout.connect(self._refresh_loans)
        self._setup_ui()
        self.refresh_data()

    def _setup_ui(self):
        root = QVBoxLayout(self)
        root.setContentsMargins(24, 20, 24, 16)
        root.setSpacing(14)

        # ── Header ────────────────────────────────────────────────────────────
        hdr = QHBoxLayout()
        tb = QVBoxLayout(); tb.setSpacing(2)
        t = QLabel("Catalog & Circulation Workspace")
        t.setStyleSheet("font-size:22px;font-weight:800;color:#0F172A;")
        s = QLabel("Unified textbook acquisition, inventory governance, and book issue/return circulation")
        s.setStyleSheet("font-size:13px;color:#64748B;")
        tb.addWidget(t); tb.addWidget(s)
        hdr.addLayout(tb); hdr.addStretch()

        # Primary Unified Action Bar (No Scan Overdue, Export Excel, or Refresh)
        self.add_btn = QPushButton("➕ Add New Book")
        self.add_btn.setStyleSheet(_BTN_SUCCESS)
        self.add_btn.setToolTip("Add a new book title to the library catalog")

        self.issue_btn = QPushButton("📖 Issue Book")
        self.issue_btn.setStyleSheet(_BTN_PRIMARY)
        self.issue_btn.setToolTip("Issue a book to a member (pre-selects highlighted row if chosen, or pick inside modal)")

        hdr.addWidget(self.add_btn)
        hdr.addWidget(self.issue_btn)
        root.addLayout(hdr)

        # ── Inventory & Circulation KPI Strip ─────────────────────────────────
        kpi_strip = QHBoxLayout(); kpi_strip.setSpacing(12)
        self.kpi_titles = self._make_kpi_pill("Catalog Titles", "0", "#2563EB")
        self.kpi_avail  = self._make_kpi_pill("Available Copies", "0", "#10B981")
        self.kpi_active = self._make_kpi_pill("Active Loans", "0", "#6366F1")
        self.kpi_over   = self._make_kpi_pill("Overdue Loans", "0", "#EF4444")
        kpi_strip.addWidget(self.kpi_titles)
        kpi_strip.addWidget(self.kpi_avail)
        kpi_strip.addWidget(self.kpi_active)
        kpi_strip.addWidget(self.kpi_over)
        root.addLayout(kpi_strip)

        # ── Unified Tabs ───────────────────────────────────────────────────────
        self.hub_tabs = QTabWidget()
        self.hub_tabs.setStyleSheet("""
            QTabWidget::pane { border: 1px solid #E2E8F0; border-radius: 10px; background: #FFFFFF; padding: 12px; }
            QTabBar::tab { padding: 9px 22px; font-weight: 700; font-size: 13px; color: #64748B; border-bottom: 2px solid transparent; }
            QTabBar::tab:selected { color: #2563EB; border-bottom: 2px solid #2563EB; }
        """)

        # 1. CATALOG TAB
        catalog_tab = QWidget()
        c_layout = QVBoxLayout(catalog_tab)
        c_layout.setContentsMargins(0, 6, 0, 0)
        c_layout.setSpacing(10)

        # Search + Filter bar + Grouped Manage Control
        fbar = QHBoxLayout(); fbar.setSpacing(10)
        self.search_box = QLineEdit()
        self.search_box.setPlaceholderText("🔍 Filter catalog by Title, Author, ISBN or Category...")
        self.search_box.setStyleSheet("padding:8px 12px;border-radius:6px;border:1.5px solid #E2E8F0;font-size:13px;")
        self.search_box.textChanged.connect(self._schedule_search)
        fbar.addWidget(self.search_box, 4)

        self.cat_combo = QComboBox()
        self.cat_combo.addItem("All Categories", "")
        self.cat_combo.currentIndexChanged.connect(self._do_search)
        fbar.addWidget(self.cat_combo, 2)

        self.avail_combo = QComboBox()
        self.avail_combo.addItems(["All Availability", "Available", "Unavailable"])
        self.avail_combo.currentIndexChanged.connect(self._do_search)
        fbar.addWidget(self.avail_combo, 2)

        # Grouped Action Control/Menu merging Edit, Delete, and Toggle Defect
        self.manage_btn = QPushButton("⚙️ Manage Selected ▾")
        self.manage_btn.setStyleSheet(
            "background-color:#0F172A;color:#FFFFFF;font-weight:700;padding:8px 16px;border-radius:6px;border:none;"
        )
        self.manage_btn.setToolTip("Edit details, toggle defect status, or delete the selected book")
        self.manage_menu = QMenu(self)
        self.manage_menu.setStyleSheet("""
            QMenu { background-color:#FFFFFF; border:1px solid #CBD5E1; border-radius:8px; padding:6px; }
            QMenu::item { padding:8px 18px; border-radius:4px; font-weight:600; color:#0F172A; }
            QMenu::item:selected { background-color:#EFF6FF; color:#2563EB; }
        """)
        act_edit = QAction("✏️  Edit Selected Book", self)
        act_defect = QAction("⚠️  Toggle Defect Status", self)
        act_delete = QAction("🗑️  Delete Selected Book", self)
        act_edit.triggered.connect(self._edit_selected)
        act_defect.triggered.connect(self._toggle_defect)
        act_delete.triggered.connect(self._delete_selected)
        self.manage_menu.addAction(act_edit)
        self.manage_menu.addAction(act_defect)
        self.manage_menu.addSeparator()
        self.manage_menu.addAction(act_delete)
        self.manage_btn.setMenu(self.manage_menu)
        fbar.addWidget(self.manage_btn)
        c_layout.addLayout(fbar)

        # Catalog Books Table
        self.table = QTableWidget()
        self.table.setColumnCount(len(self.COLS))
        self.table.setHorizontalHeaderLabels(self.COLS)
        self.table.horizontalHeader().setSectionResizeMode(QHeaderView.Stretch)
        self.table.horizontalHeader().setSectionResizeMode(0, QHeaderView.ResizeToContents)
        self.table.horizontalHeader().setSectionResizeMode(5, QHeaderView.ResizeToContents)
        self.table.verticalHeader().setVisible(False)
        self.table.setSelectionBehavior(QAbstractItemView.SelectRows)
        self.table.setSelectionMode(QAbstractItemView.SingleSelection)
        self.table.setEditTriggers(QAbstractItemView.NoEditTriggers)
        self.table.setAlternatingRowColors(True)
        self.table.setSortingEnabled(True)
        self.table.doubleClicked.connect(self._edit_selected)
        c_layout.addWidget(self.table)

        # Catalog Status Footer & Empty State
        self.catalog_empty_lbl = QLabel("📭 No books match your current search or filter criteria.")
        self.catalog_empty_lbl.setAlignment(Qt.AlignCenter)
        self.catalog_empty_lbl.setStyleSheet(
            "background:#F8FAFC;color:#64748B;font-size:13px;font-weight:600;"
            "padding:18px;border:1px dashed #CBD5E1;border-radius:8px;"
        )
        self.catalog_empty_lbl.setVisible(False)
        c_layout.addWidget(self.catalog_empty_lbl)

        bbar = QHBoxLayout(); bbar.setSpacing(10)
        self.count_lbl = QLabel("0 books")
        self.count_lbl.setStyleSheet("color:#64748B;font-size:12px;font-weight:600;")
        self.kpi_lbl = QLabel("Search: —")
        self.kpi_lbl.setStyleSheet("color:#64748B;font-size:12px;")
        bbar.addWidget(self.count_lbl)
        bbar.addStretch()
        bbar.addWidget(self.kpi_lbl)
        c_layout.addLayout(bbar)

        self.hub_tabs.addTab(catalog_tab, "📚 Book Catalog & Acquisition")

        # 2. CIRCULATION TAB
        loans_tab = QWidget()
        l_layout = QVBoxLayout(loans_tab)
        l_layout.setContentsMargins(0, 6, 0, 0)
        l_layout.setSpacing(10)

        # Circulation Search Bar
        lfbar = QHBoxLayout(); lfbar.setSpacing(10)
        self.loan_search_box = QLineEdit()
        self.loan_search_box.setPlaceholderText("🔍 Search active loans by book title, member name or USN...")
        self.loan_search_box.setStyleSheet("padding:8px 12px;border-radius:6px;border:1.5px solid #E2E8F0;font-size:13px;")
        self.loan_search_box.textChanged.connect(lambda: self._loan_search_timer.start(250))
        lfbar.addWidget(self.loan_search_box, 4)

        self.loan_status_combo = QComboBox()
        self.loan_status_combo.addItems(["All Loans", "Borrowed", "Overdue", "Returned"])
        self.loan_status_combo.currentIndexChanged.connect(self._refresh_loans)
        lfbar.addWidget(self.loan_status_combo, 2)
        l_layout.addLayout(lfbar)

        # Loans Table
        self.loans_table = QTableWidget()
        self.loans_table.setColumnCount(len(self.LOAN_COLS))
        self.loans_table.setHorizontalHeaderLabels(self.LOAN_COLS)
        self.loans_table.horizontalHeader().setSectionResizeMode(QHeaderView.Stretch)
        self.loans_table.horizontalHeader().setSectionResizeMode(0, QHeaderView.ResizeToContents)
        self.loans_table.verticalHeader().setVisible(False)
        self.loans_table.setSelectionBehavior(QAbstractItemView.SelectRows)
        self.loans_table.setSelectionMode(QAbstractItemView.SingleSelection)
        self.loans_table.setEditTriggers(QAbstractItemView.NoEditTriggers)
        self.loans_table.setAlternatingRowColors(True)
        self.loans_table.doubleClicked.connect(self._return_selected_loan)
        l_layout.addWidget(self.loans_table)

        # Loans Bottom Bar
        lbbar = QHBoxLayout(); lbbar.setSpacing(10)
        self.loans_count_lbl = QLabel("0 active circulation records")
        self.loans_count_lbl.setStyleSheet("color:#64748B;font-size:12px;font-weight:600;")
        lbbar.addWidget(self.loans_count_lbl)
        lbbar.addStretch()

        self.return_btn = QPushButton("↩️ Return Selected Book")
        self.return_btn.setStyleSheet(_BTN_SUCCESS)
        self.return_btn.setToolTip("Process return for the highlighted loan and calculate any overdue fine")
        self.pay_fine_btn = QPushButton("💳 Collect Fine")
        self.pay_fine_btn.setStyleSheet(_BTN_WARN)
        self.pay_fine_btn.setToolTip("Mark outstanding fine as paid for selected loan")

        lbbar.addWidget(self.return_btn)
        lbbar.addWidget(self.pay_fine_btn)
        l_layout.addLayout(lbbar)

        self.hub_tabs.addTab(loans_tab, "🔄 Active Loans & Returns")
        root.addWidget(self.hub_tabs)

        # Connections
        self.add_btn.clicked.connect(self._add_book)
        self.issue_btn.clicked.connect(self._unified_issue_workflow)
        self.return_btn.clicked.connect(self._return_selected_loan)
        self.pay_fine_btn.clicked.connect(self._pay_selected_fine)

    def _make_kpi_pill(self, label: str, val: str, accent: str) -> QFrame:
        card = QFrame()
        card.setStyleSheet(
            f"QFrame {{ background:#FFFFFF; border:1px solid #E2E8F0; border-left:4px solid {accent}; "
            f"border-radius:8px; padding:8px 12px; }}"
        )
        lay = QVBoxLayout(card)
        lay.setContentsMargins(6, 4, 6, 4)
        lay.setSpacing(2)
        tl = QLabel(label.upper())
        tl.setStyleSheet("color:#64748B;font-size:10px;font-weight:700;letter-spacing:0.5px;")
        vl = QLabel(val)
        vl.setStyleSheet("color:#0F172A;font-size:18px;font-weight:800;")
        lay.addWidget(tl)
        lay.addWidget(vl)
        card._val_lbl = vl
        return card

    # ── Data operations ───────────────────────────────────────────────────────

    def refresh_data(self):
        """Reload categories, KPI summary, books catalog, and active circulation loans."""
        cats = get_book_categories()
        cur = self.cat_combo.currentData()
        self.cat_combo.blockSignals(True)
        self.cat_combo.clear()
        self.cat_combo.addItem("All Categories", "")
        for c in cats:
            self.cat_combo.addItem(c, c)
        idx = self.cat_combo.findData(cur)
        self.cat_combo.setCurrentIndex(max(0, idx))
        self.cat_combo.blockSignals(False)

        kpis = get_dashboard_kpis()
        if hasattr(self, "kpi_titles"):
            self.kpi_titles._val_lbl.setText(str(kpis.get("total_books", 0)))
            self.kpi_avail._val_lbl.setText(str(kpis.get("available_copies", 0)))
            self.kpi_active._val_lbl.setText(str(kpis.get("active_loans", 0)))
            self.kpi_over._val_lbl.setText(str(kpis.get("overdue_loans", 0)))

        self._do_search()
        self._refresh_loans()

    def _schedule_search(self):
        self._search_timer.start(250)   # debounce 250 ms

    def _do_search(self):
        query    = self.search_box.text().strip()
        category = self.cat_combo.currentData() or ""
        avail_txt = self.avail_combo.currentText()
        availability = "" if avail_txt == "All Availability" else avail_txt

        result = search_books(
            query=query, category=category,
            availability=availability,
            sort_by="title", sort_dir="asc",
            page=1, page_size=500,
        )
        self._books_cache = result["results"]
        self._render_table(self._books_cache)
        if hasattr(self, "catalog_empty_lbl"):
            self.catalog_empty_lbl.setVisible(len(self._books_cache) == 0)

        ms = result["latency_ms"]
        sla = "OK" if result["sla_ok"] else "BREACH"
        color = "#10B981" if result["sla_ok"] else "#EF4444"
        self.kpi_lbl.setText(f"Search: {ms:.1f}ms ({sla})")
        self.kpi_lbl.setStyleSheet(f"color:{color};font-size:12px;font-weight:600;padding-left:8px;")
        self.count_lbl.setText(f"{result['total']} books")

    def _render_table(self, books: list):
        self.table.setSortingEnabled(False)
        self.table.setRowCount(len(books))
        GREEN = QColor("#D1FAE5"); RED = QColor("#FEE2E2"); YELLOW = QColor("#FEF9C3")
        for row, b in enumerate(books):
            def _item(text, align=Qt.AlignLeft):
                it = QTableWidgetItem(str(text))
                it.setTextAlignment(align | Qt.AlignVCenter)
                it.setFlags(it.flags() & ~Qt.ItemIsEditable)
                return it

            avail = b["available_copies"]
            total = b["total_copies"]
            self.table.setItem(row, 0, _item(b["id"], Qt.AlignCenter))
            self.table.setItem(row, 1, _item(b["title"]))
            self.table.setItem(row, 2, _item(b["author"]))
            self.table.setItem(row, 3, _item(b["category"]))
            self.table.setItem(row, 4, _item(b["isbn"]))
            self.table.setItem(row, 5, _item(b["year"], Qt.AlignCenter))
            copies_item = _item(f"{avail} / {total}", Qt.AlignCenter)
            if avail == 0:
                copies_item.setBackground(RED)
            elif avail < total:
                copies_item.setBackground(YELLOW)
            else:
                copies_item.setBackground(GREEN)
            self.table.setItem(row, 6, copies_item)
            self.table.setItem(row, 7, _item(b["shelf_location"]))

            if b["defect_flag"]:
                q_item = _item("DEFECT")
                q_item.setForeground(QColor("#EF4444"))
                q_item.setFont(QFont("Segoe UI", 11, QFont.Bold))
            else:
                q_item = _item("Inspected OK")
                q_item.setForeground(QColor("#10B981"))
            self.table.setItem(row, 8, q_item)

        self.table.setSortingEnabled(True)

    def _selected_book_id(self) -> int | None:
        row = self.table.currentRow()
        if row < 0:
            QMessageBox.warning(self, "No Selection", "Please select a book row first.")
            return None
        try:
            return int(self.table.item(row, 0).text())
        except Exception:
            return None

    # ── CRUD handlers ─────────────────────────────────────────────────────────

    def _add_book(self):
        dlg = BookDialog(parent=self)
        if dlg.exec() != QDialog.Accepted:
            return
        d = dlg.get_data()
        ok, book, msg = add_book(
            title=d["title"], author=d["author"], isbn=d["isbn"],
            category=d["category"], year=d["year"],
            total_copies=d["total_copies"], shelf_location=d["shelf_location"],
            processed_by=self.current_user.get("username", "admin"),
        )
        if ok:
            QMessageBox.information(self, "Book Added", msg)
            self.refresh_data()
        else:
            QMessageBox.critical(self, "Error", msg)

    def _edit_selected(self):
        book_id = self._selected_book_id()
        if book_id is None:
            return
        book_data = get_book_by_id(book_id)
        if not book_data:
            QMessageBox.critical(self, "Error", f"Book ID {book_id} not found.")
            return

        dlg = BookDialog(book_data=book_data, parent=self)
        if dlg.exec() != QDialog.Accepted:
            return
        d = dlg.get_data()
        ok, _, msg = update_book(
            book_id=book_id,
            title=d["title"], author=d["author"], isbn=d["isbn"],
            category=d["category"], year=d["year"],
            total_copies=d["total_copies"], shelf_location=d["shelf_location"],
            defect_flag=d["defect_flag"], defect_notes=d["defect_notes"],
            processed_by=self.current_user.get("username", "admin"),
        )
        if ok:
            QMessageBox.information(self, "Updated", msg)
            self.refresh_data()
        else:
            QMessageBox.critical(self, "Error", msg)

    def _delete_selected(self):
        book_id = self._selected_book_id()
        if book_id is None:
            return
        row = self.table.currentRow()
        title = self.table.item(row, 1).text() if self.table.item(row, 1) else f"Book #{book_id}"
        reply = QMessageBox.question(
            self, "Confirm Delete",
            f"Permanently delete '{title}' from the catalog?\n\nThis action cannot be undone.",
            QMessageBox.Yes | QMessageBox.No,
        )
        if reply != QMessageBox.Yes:
            return
        ok, msg = delete_book(book_id, processed_by=self.current_user.get("username", "admin"))
        if ok:
            QMessageBox.information(self, "Deleted", msg)
            self.refresh_data()
        else:
            QMessageBox.critical(self, "Cannot Delete", msg)

    def _toggle_defect(self):
        book_id = self._selected_book_id()
        if book_id is None:
            return
        book_data = get_book_by_id(book_id)
        if not book_data:
            return
        new_flag  = not book_data["defect_flag"]
        new_notes = "Flagged during TQM physical inspection" if new_flag else ""
        ok, _, msg = update_book(
            book_id=book_id, defect_flag=new_flag, defect_notes=new_notes,
            processed_by=self.current_user.get("username", "admin"),
        )
        if ok:
            status = "flagged as DEFECTIVE" if new_flag else "cleared (Inspected OK)"
            QMessageBox.information(self, "Quality Status", f"Book #{book_id} {status}.")
            self.refresh_data()
        else:
            QMessageBox.critical(self, "Error", msg)

    # ── Unified Circulation Operations ────────────────────────────────────────

    def _refresh_loans(self):
        """Loads and updates active/filtered loans in the circulation desk table."""
        if not hasattr(self, "loans_table"):
            return
        query = getattr(self, "loan_search_box", None)
        q_text = query.text().strip() if query else ""
        st_combo = getattr(self, "loan_status_combo", None)
        status = st_combo.currentText() if st_combo else "Borrowed"
        if status == "All Loans":
            status = ""

        loans_res = search_loans(query=q_text, status=status, page=1, page_size=200)
        loans = loans_res.get("results", [])
        self.loans_table.setSortingEnabled(False)
        self.loans_table.setRowCount(len(loans))
        for row, l in enumerate(loans):
            self.loans_table.setItem(row, 0, QTableWidgetItem(f"#{l['id']}"))
            self.loans_table.setItem(row, 1, QTableWidgetItem(str(l.get("book_title", ""))))
            self.loans_table.setItem(row, 2, QTableWidgetItem(str(l.get("member_name", ""))))
            self.loans_table.setItem(row, 3, QTableWidgetItem(str(l.get("member_usn", ""))))
            self.loans_table.setItem(row, 4, QTableWidgetItem(str(l.get("borrow_date", ""))))
            self.loans_table.setItem(row, 5, QTableWidgetItem(str(l.get("due_date", ""))))

            st_item = QTableWidgetItem(str(l.get("status", "")))
            if l.get("status") == "Overdue":
                st_item.setForeground(QColor("#EF4444"))
            elif l.get("status") == "Returned":
                st_item.setForeground(QColor("#10B981"))
            else:
                st_item.setForeground(QColor("#2563EB"))
            self.loans_table.setItem(row, 6, st_item)

            fine_val = float(l.get("fine_amount", 0.0))
            fine_item = QTableWidgetItem(f"INR {fine_val:.2f}")
            if fine_val > 0:
                fine_item.setForeground(QColor("#EF4444"))
            self.loans_table.setItem(row, 7, fine_item)

        if hasattr(self, "loans_count_lbl"):
            self.loans_count_lbl.setText(f"{len(loans)} circulation loan records")

    def _unified_issue_workflow(self):
        """
        Unified Issue Book workflow:
        If a book row is selected in the catalog table, pre-selects that book inside
        IssueBookDialog; otherwise opens IssueBookDialog to pick any available book.
        """
        preselected_book_id = None
        row = self.table.currentRow() if hasattr(self, "table") else -1
        if row >= 0 and self.table.item(row, 0):
            try:
                preselected_book_id = int(self.table.item(row, 0).text())
            except Exception:
                preselected_book_id = None
        self._issue_book_workflow(preselected_book_id=preselected_book_id)

    def _issue_book_workflow(self, preselected_book_id: int = None):
        """Unified Book Issuance dialog accessible directly from Catalog Hub."""
        dlg = IssueBookDialog(
            processed_by=self.current_user.get("username", "rahul_catalog"),
            parent=self,
        )
        if preselected_book_id is not None:
            if not dlg.preselect_book(preselected_book_id):
                book_d = get_book_by_id(preselected_book_id)
                if book_d and book_d.get("available_copies", 0) > 0:
                    dlg.selected_book_id = preselected_book_id
                    dlg.book_info_lbl.setText(
                        f"Pre-selected: {book_d['title']} by {book_d['author']} ({book_d['available_copies']} copies available)"
                    )
                    dlg.book_info_lbl.setStyleSheet("color:#2563EB;font-weight:600;font-size:12px;")

        if dlg.exec() != QDialog.Accepted:
            return

        ok, loan_d, msg = issue_book(
            book_id=dlg.selected_book_id,
            member_id=dlg.selected_member_id,
            processed_by=self.current_user.get("username", "rahul_catalog"),
        )
        if ok:
            QMessageBox.information(self, "Book Issued", msg)
            self.refresh_data()
            if hasattr(self, "hub_tabs"):
                self.hub_tabs.setCurrentIndex(1)
        else:
            QMessageBox.critical(self, "Issue Failed", msg)

    def _return_selected_loan(self):
        """Processes return for the selected active/overdue loan."""
        row = self.loans_table.currentRow()
        if row < 0:
            QMessageBox.warning(self, "Selection Required", "Please select a loan to process return.")
            return
        try:
            loan_id = int(self.loans_table.item(row, 0).text().replace("#", ""))
        except Exception:
            QMessageBox.warning(self, "Error", "Could not read loan ID from selection.")
            return

        reply = QMessageBox.question(
            self, "Confirm Return",
            f"Process return for Loan #{loan_id}?",
            QMessageBox.Yes | QMessageBox.No,
        )
        if reply != QMessageBox.Yes:
            return

        ok, _, msg = return_book(
            loan_id=loan_id,
            processed_by=self.current_user.get("username", "rahul_catalog"),
            fine_paid=True,
        )
        if ok:
            QMessageBox.information(self, "Return Processed", msg)
            self.refresh_data()
        else:
            QMessageBox.critical(self, "Return Failed", msg)

    def _pay_selected_fine(self):
        """Marks fine collected for the selected loan."""
        row = self.loans_table.currentRow()
        if row < 0:
            QMessageBox.warning(self, "Selection Required", "Please select a loan with outstanding fine.")
            return
        try:
            loan_id = int(self.loans_table.item(row, 0).text().replace("#", ""))
        except Exception:
            return

        ok, msg = mark_fine_paid(loan_id=loan_id, processed_by=self.current_user.get("username", "rahul_catalog"))
        if ok:
            QMessageBox.information(self, "Fine Collected", msg)
            self.refresh_data()
        else:
            QMessageBox.warning(self, "Fine Payment", msg)


# ══════════════════════════════════════════════════════════════════════════════
# CIRCULATION STAFF BOOK AVAILABILITY VIEW (Read-Only Shelf & Stock Lookup)
# ══════════════════════════════════════════════════════════════════════════════
class CirculationCatalogWidget(QWidget):
    """
    Clean, uncluttered read-only Book Availability & Shelf Locator view for Circulation Staff.
    Contains zero catalog management, editing, deletion, defect, export, or issue controls.
    """

    COLS = ["ID", "Title", "Author(s)", "Category", "ISBN", "Avail / Total", "Shelf Location", "Availability"]

    def __init__(self, current_user: dict = None, parent=None):
        super().__init__(parent)
        self.current_user = current_user or {}
        self._search_timer = QTimer(self)
        self._search_timer.setSingleShot(True)
        self._search_timer.timeout.connect(self._do_search)
        self._setup_ui()
        self.refresh_data()

    def _setup_ui(self):
        root = QVBoxLayout(self)
        root.setContentsMargins(24, 20, 24, 16)
        root.setSpacing(14)

        hdr = QHBoxLayout()
        tb = QVBoxLayout(); tb.setSpacing(2)
        t = QLabel("📚 Shelf Locator & Book Availability")
        t.setStyleSheet("font-size:22px;font-weight:800;color:#0F172A;")
        s = QLabel("Read-only circulation shelf directory for verifying book availability and rack locations")
        s.setStyleSheet("font-size:13px;color:#64748B;")
        tb.addWidget(t); tb.addWidget(s)
        hdr.addLayout(tb); hdr.addStretch()

        badge = QLabel("🔍 Read-Only Shelf Lookup")
        badge.setStyleSheet(
            "background-color:#EFF6FF;color:#1D4ED8;font-weight:700;padding:6px 12px;"
            "border-radius:6px;border:1px solid #BFDBFE;font-size:12px;"
        )
        hdr.addWidget(badge)
        root.addLayout(hdr)

        fbar = QHBoxLayout(); fbar.setSpacing(10)
        self.search_box = QLineEdit()
        self.search_box.setPlaceholderText("🔍 Search title, author, ISBN or shelf location...")
        self.search_box.setStyleSheet("padding:8px 12px;border-radius:6px;border:1.5px solid #E2E8F0;font-size:13px;")
        self.search_box.textChanged.connect(lambda: self._search_timer.start(250))
        fbar.addWidget(self.search_box, 4)

        self.cat_combo = QComboBox()
        self.cat_combo.addItem("All Categories", "")
        self.cat_combo.currentIndexChanged.connect(self._do_search)
        fbar.addWidget(self.cat_combo, 2)

        self.avail_combo = QComboBox()
        self.avail_combo.addItems(["All Availability", "Available", "Unavailable"])
        self.avail_combo.currentIndexChanged.connect(self._do_search)
        fbar.addWidget(self.avail_combo, 2)
        root.addLayout(fbar)

        self.table = QTableWidget()
        self.table.setColumnCount(len(self.COLS))
        self.table.setHorizontalHeaderLabels(self.COLS)
        self.table.horizontalHeader().setSectionResizeMode(QHeaderView.Stretch)
        self.table.horizontalHeader().setSectionResizeMode(0, QHeaderView.ResizeToContents)
        self.table.verticalHeader().setVisible(False)
        self.table.setSelectionBehavior(QAbstractItemView.SelectRows)
        self.table.setSelectionMode(QAbstractItemView.SingleSelection)
        self.table.setEditTriggers(QAbstractItemView.NoEditTriggers)
        self.table.setAlternatingRowColors(True)
        self.table.currentItemChanged.connect(self._on_book_selected)
        root.addWidget(self.table)

        self.quick_detail_lbl = QLabel("Select a book row to view quick shelf & availability summary.")
        self.quick_detail_lbl.setStyleSheet(
            "background:#F8FAFC;color:#334155;border:1px solid #E2E8F0;border-radius:8px;padding:8px 12px;font-size:12px;font-weight:600;"
        )
        root.addWidget(self.quick_detail_lbl)

        self.count_lbl = QLabel("0 books")
        self.count_lbl.setStyleSheet("color:#64748B;font-size:12px;font-weight:600;")
        root.addWidget(self.count_lbl)

    def _on_book_selected(self, current, _prev):
        if not current:
            return
        row = current.row()
        try:
            title = self.table.item(row, 1).text()
            isbn = self.table.item(row, 4).text()
            copies = self.table.item(row, 5).text()
            shelf = self.table.item(row, 6).text()
            status = self.table.item(row, 7).text()
            self.quick_detail_lbl.setText(
                f"📖 {title}  •  ISBN: {isbn}  •  Rack: {shelf}  •  Copies: {copies} ({status})"
            )
        except Exception:
            pass

    def refresh_data(self):
        cats = get_book_categories()
        cur = self.cat_combo.currentData()
        self.cat_combo.blockSignals(True)
        self.cat_combo.clear()
        self.cat_combo.addItem("All Categories", "")
        for c in cats:
            self.cat_combo.addItem(c, c)
        idx = self.cat_combo.findData(cur)
        self.cat_combo.setCurrentIndex(max(0, idx))
        self.cat_combo.blockSignals(False)
        self._do_search()

    def _do_search(self):
        query = self.search_box.text().strip()
        category = self.cat_combo.currentData() or ""
        avail_txt = self.avail_combo.currentText()
        availability = "" if avail_txt == "All Availability" else avail_txt

        res = search_books(query=query, category=category, availability=availability, page=1, page_size=500)
        books = res.get("results", [])
        self.table.setRowCount(len(books))
        for row, b in enumerate(books):
            def _it(val, align=Qt.AlignLeft):
                item = QTableWidgetItem(str(val))
                item.setTextAlignment(align | Qt.AlignVCenter)
                item.setFlags(item.flags() & ~Qt.ItemIsEditable)
                return item

            avail = b.get("available_copies", 0)
            total = b.get("total_copies", 0)
            self.table.setItem(row, 0, _it(b["id"], Qt.AlignCenter))
            self.table.setItem(row, 1, _it(b["title"]))
            self.table.setItem(row, 2, _it(b["author"]))
            self.table.setItem(row, 3, _it(b["category"]))
            self.table.setItem(row, 4, _it(b["isbn"]))
            self.table.setItem(row, 5, _it(f"{avail} / {total}", Qt.AlignCenter))
            self.table.setItem(row, 6, _it(b["shelf_location"]))
            st_item = _it("Available" if avail > 0 else "Checked Out", Qt.AlignCenter)
            st_item.setBackground(QColor("#D1FAE5") if avail > 0 else QColor("#FEE2E2"))
            st_item.setForeground(QColor("#065F46") if avail > 0 else QColor("#991B1B"))
            self.table.setItem(row, 7, st_item)

        self.count_lbl.setText(f"{res.get('total', 0)} catalog items • Read-only shelf availability")
