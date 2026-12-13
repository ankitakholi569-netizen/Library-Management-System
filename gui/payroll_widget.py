"""
Payroll Widget — Automated Staff Payroll Processing & Pay Slip Export.
Course: BBAT104 - Total Quality Management.
Demonstrates TQM Principle: Error Reduction, Standardized Calculations & Audit Compliance.
"""

from datetime import date, datetime
from pathlib import Path
from PySide6.QtWidgets import (
    QWidget,
    QVBoxLayout,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QTableWidget,
    QTableWidgetItem,
    QHeaderView,
    QComboBox,
    QSpinBox,
    QMessageBox,
    QFrame,
    QGridLayout,
    QAbstractItemView,
    QDialog,
    QTextEdit,
)
from PySide6.QtCore import Qt, QUrl
from PySide6.QtGui import QDesktopServices
from services.payroll_service import (
    generate_all_staff_payrolls,
    get_all_payrolls,
    get_payroll_by_id,
    update_payroll_status,
)
from services.report_service import generate_payslip_pdf, generate_quality_audit_excel
from services.logger_service import get_logger

logger = get_logger("gui.payroll")


class PaySlipPreviewDialog(QDialog):
    """Displays the exact generated Pay Slip(s) with one-click PDF opening."""

    def __init__(self, slip_entries: list, parent=None):
        super().__init__(parent)
        self.slip_entries = slip_entries
        self.setWindowTitle("Executive Pay Slip — Preview & Export")
        self.setMinimumSize(580, 440)
        self._build_ui()

    def _build_ui(self):
        lay = QVBoxLayout(self)
        lay.setContentsMargins(20, 18, 20, 18)
        lay.setSpacing(12)

        hdr = QLabel(f"📄 Generated Pay Slip ({len(self.slip_entries)} record{'s' if len(self.slip_entries) != 1 else ''})")
        hdr.setStyleSheet("font-size:17px;font-weight:800;color:#0F172A;")
        lay.addWidget(hdr)

        preview = QTextEdit()
        preview.setReadOnly(True)
        preview.setStyleSheet("background:#F8FAFC;border:1px solid #CBD5E1;border-radius:8px;padding:10px;font-size:13px;")
        html_blocks = []
        for entry in self.slip_entries:
            p = entry["payroll"]
            pdf_path = entry["pdf_path"]
            reg_amt = p.get("regular_amount") or round(p["total_regular_hours"] * p["hourly_rate"], 2)
            ot_amt = p.get("overtime_amount") or round(p["total_overtime_hours"] * p["hourly_rate"] * 1.5, 2)
            html_blocks.append(f"""
                <div style="border:1px solid #E2E8F0;background:#FFFFFF;border-radius:8px;padding:12px;margin-bottom:10px;">
                    <h3 style="margin:0 0 6px 0;color:#1E3A8A;">Pay Slip #{p['id']:04d} — {p['staff_name']}</h3>
                    <p style="margin:2px 0;color:#475569;"><b>Role:</b> {p['role']} &nbsp;|&nbsp; <b>Period:</b> {p['period']} &nbsp;|&nbsp; <b>Status:</b> {p['status']}</p>
                    <table width="100%" cellspacing="4" style="margin-top:8px;border-collapse:collapse;">
                        <tr><td>Regular Shift ({p['total_regular_hours']:.1f} hrs @ Rs. {p['hourly_rate']:.2f}/hr)</td><td align="right"><b>Rs. {reg_amt:,.2f}</b></td></tr>
                        <tr><td>Overtime Shift ({p['total_overtime_hours']:.1f} hrs @ 1.5x)</td><td align="right"><b>Rs. {ot_amt:,.2f}</b></td></tr>
                        <tr><td>Gross Earnings</td><td align="right"><b>Rs. {p['gross_salary']:,.2f}</b></td></tr>
                        <tr><td style="color:#DC2626;">Statutory Deductions</td><td align="right" style="color:#DC2626;"><b>- Rs. {p['deductions']:,.2f}</b></td></tr>
                        <tr style="background:#EFF6FF;"><td style="color:#1E3A8A;"><b>NET SALARY DISBURSED</b></td><td align="right" style="color:#1E3A8A;"><b>Rs. {p['net_salary']:,.2f}</b></td></tr>
                    </table>
                    <p style="margin:8px 0 0 0;font-size:11px;color:#059669;"><b>Saved PDF:</b> {pdf_path}</p>
                </div>
            """)
        preview.setHtml("".join(html_blocks))
        lay.addWidget(preview)

        btns = QHBoxLayout()
        btns.addStretch()
        if self.slip_entries:
            first_path = self.slip_entries[0]["pdf_path"]
            open_btn = QPushButton("📂 Open PDF File")
            open_btn.setStyleSheet("background-color:#2563EB;color:#FFFFFF;font-weight:700;padding:8px 16px;border-radius:6px;border:none;")
            open_btn.clicked.connect(lambda: QDesktopServices.openUrl(QUrl.fromLocalFile(str(Path(first_path).resolve()))))
            btns.addWidget(open_btn)

        close_btn = QPushButton("Close")
        close_btn.setStyleSheet("padding:8px 16px;border-radius:6px;")
        close_btn.clicked.connect(self.accept)
        btns.addWidget(close_btn)
        lay.addLayout(btns)


class PayrollWidget(QWidget):
    """
    Automated Monthly Payroll Engine & Pay Slip Generator.
    """

    def __init__(self, parent=None):
        super().__init__(parent)
        self._setup_ui()
        self.refresh_data()

    def _setup_ui(self):
        layout = QVBoxLayout(self)
        layout.setContentsMargins(24, 20, 24, 20)
        layout.setSpacing(16)

        # Header Row
        header = QHBoxLayout()
        title_box = QVBoxLayout()
        title = QLabel("Automated Staff Payroll Engine")
        title.setStyleSheet("font-size: 22px; font-weight: 800; color: #0F172A;")
        sub = QLabel("Automated shift aggregation, overtime multipliers, statutory deductions & ReportLab PDF pay slips")
        sub.setStyleSheet("font-size: 13px; color: #64748B;")
        title_box.addWidget(title)
        title_box.addWidget(sub)
        header.addLayout(title_box)
        header.addStretch()

        # Month / Year Selectors
        self.month_combo = QComboBox()
        for m in range(1, 13):
            self.month_combo.addItem(datetime(2000, m, 1).strftime("%B"), m)
        self.month_combo.setCurrentIndex(date.today().month - 1)

        self.year_spin = QSpinBox()
        self.year_spin.setRange(2020, 2035)
        self.year_spin.setValue(date.today().year)

        self.calc_btn = QPushButton("⚡ Automate Payroll Calculation")
        self.calc_btn.setStyleSheet("""
            QPushButton {
                background-color: #2563EB;
                color: #FFFFFF;
                font-weight: 700;
                padding: 9px 18px;
                border-radius: 6px;
                border: none;
            }
            QPushButton:hover { background-color: #1D4ED8; }
        """)
        self.calc_btn.clicked.connect(self._run_automated_payroll)

        header.addWidget(QLabel("Period:"))
        header.addWidget(self.month_combo)
        header.addWidget(self.year_spin)
        header.addWidget(self.calc_btn)
        layout.addLayout(header)

        # Summary Metric Cards Row
        summary_grid = QGridLayout()
        summary_grid.setSpacing(12)

        self.card_gross = self._create_mini_card("Total Gross Payroll", "Rs. 0.00", "#2563EB")
        self.card_net = self._create_mini_card("Total Net Salary", "Rs. 0.00", "#10B981")
        self.card_deductions = self._create_mini_card("Total Statutory Deductions", "Rs. 0.00", "#EF4444")
        self.card_ot = self._create_mini_card("Total Overtime Hours", "0.0 hrs", "#F59E0B")

        summary_grid.addWidget(self.card_gross, 0, 0)
        summary_grid.addWidget(self.card_net, 0, 1)
        summary_grid.addWidget(self.card_deductions, 0, 2)
        summary_grid.addWidget(self.card_ot, 0, 3)
        layout.addLayout(summary_grid)

        # Action Toolbar & Table
        action_row = QHBoxLayout()
        table_label = QLabel("Staff Payroll Disbursal Ledger")
        table_label.setStyleSheet("font-size: 15px; font-weight: 700; color: #0F172A;")
        action_row.addWidget(table_label)
        action_row.addStretch()

        self.export_excel_btn = QPushButton("📊 Export Quality Audit Excel")
        self.export_excel_btn.setStyleSheet("background-color: #FFFFFF; color: #0F172A; border: 1px solid #CBD5E1; padding: 6px 14px; border-radius: 6px; font-weight: 600;")
        self.export_excel_btn.clicked.connect(self._export_excel_audit)
        action_row.addWidget(self.export_excel_btn)
        layout.addLayout(action_row)

        # Payroll Table
        self.payroll_table = QTableWidget()
        self.payroll_table.setColumnCount(10)
        self.payroll_table.setHorizontalHeaderLabels([
            "ID", "Staff Full Name", "Role", "Period", "Regular Hours", "OT Hours",
            "Gross Pay (INR)", "Deductions (5%)", "Net Salary (INR)", "Status"
        ])
        self.payroll_table.horizontalHeader().setSectionResizeMode(QHeaderView.Stretch)
        self.payroll_table.horizontalHeader().setSectionResizeMode(0, QHeaderView.ResizeToContents)
        self.payroll_table.verticalHeader().setVisible(False)
        self.payroll_table.setSelectionBehavior(QAbstractItemView.SelectRows)
        self.payroll_table.setSelectionMode(QAbstractItemView.ExtendedSelection)
        self.payroll_table.setEditTriggers(QAbstractItemView.NoEditTriggers)
        self.payroll_table.setAlternatingRowColors(True)
        layout.addWidget(self.payroll_table)

        # Bottom Actions Bar
        bottom_row = QHBoxLayout()
        bottom_row.addStretch()

        self.generate_pdf_btn = QPushButton("📄 Generate Selected Slip")
        self.generate_pdf_btn.setStyleSheet("background-color: #0F172A; color: #FFFFFF; font-weight: 600; padding: 8px 18px; border-radius: 6px;")
        self.generate_pdf_btn.setToolTip("Generate, preview, and export official PDF pay slip(s) for selected record(s)")
        self.generate_pdf_btn.clicked.connect(self._generate_selected_pdf)

        self.approve_btn = QPushButton("✓ Mark Payroll Approved")
        self.approve_btn.setStyleSheet("background-color: #10B981; color: #FFFFFF; font-weight: 600; padding: 8px 18px; border-radius: 6px;")
        self.approve_btn.clicked.connect(self._approve_selected_payroll)

        bottom_row.addWidget(self.generate_pdf_btn)
        bottom_row.addWidget(self.approve_btn)
        layout.addLayout(bottom_row)

    def _create_mini_card(self, title: str, value: str, accent: str) -> QFrame:
        card = QFrame()
        card.setObjectName("cardFrame")
        card.setStyleSheet(f"""
            QFrame#cardFrame {{
                background-color: #FFFFFF;
                border: 1px solid #E2E8F0;
                border-left: 4px solid {accent};
                border-radius: 8px;
                padding: 10px;
            }}
        """)
        c_layout = QVBoxLayout(card)
        c_layout.setContentsMargins(10, 8, 10, 8)
        c_layout.setSpacing(2)

        t_lbl = QLabel(title.upper())
        t_lbl.setStyleSheet("color: #64748B; font-size: 10px; font-weight: 700;")
        v_lbl = QLabel(value)
        v_lbl.setObjectName("valueLabel")
        v_lbl.setStyleSheet("color: #0F172A; font-size: 20px; font-weight: 800;")

        c_layout.addWidget(t_lbl)
        c_layout.addWidget(v_lbl)
        return card

    def refresh_data(self):
        """Loads all payroll records and updates summary cards."""
        payrolls = get_all_payrolls()
        self.payroll_table.setRowCount(len(payrolls))

        total_gross = sum(p["gross_salary"] for p in payrolls)
        total_net = sum(p["net_salary"] for p in payrolls)
        total_ded = sum(p["deductions"] for p in payrolls)
        total_ot = sum(p["total_overtime_hours"] for p in payrolls)

        # Update cards
        self.card_gross.findChild(QLabel, "valueLabel").setText(f"Rs. {total_gross:,.2f}")
        self.card_net.findChild(QLabel, "valueLabel").setText(f"Rs. {total_net:,.2f}")
        self.card_deductions.findChild(QLabel, "valueLabel").setText(f"Rs. {total_ded:,.2f}")
        self.card_ot.findChild(QLabel, "valueLabel").setText(f"{total_ot:.1f} hrs")

        for row, p in enumerate(payrolls):
            self.payroll_table.setItem(row, 0, QTableWidgetItem(str(p["id"])))
            self.payroll_table.setItem(row, 1, QTableWidgetItem(p["staff_name"]))
            self.payroll_table.setItem(row, 2, QTableWidgetItem(p["role"]))
            self.payroll_table.setItem(row, 3, QTableWidgetItem(p["period"]))
            self.payroll_table.setItem(row, 4, QTableWidgetItem(f"{p['total_regular_hours']:.1f}"))
            self.payroll_table.setItem(row, 5, QTableWidgetItem(f"{p['total_overtime_hours']:.1f}"))
            self.payroll_table.setItem(row, 6, QTableWidgetItem(f"Rs. {p['gross_salary']:,.2f}"))
            self.payroll_table.setItem(row, 7, QTableWidgetItem(f"Rs. {p['deductions']:,.2f}"))
            self.payroll_table.setItem(row, 8, QTableWidgetItem(f"Rs. {p['net_salary']:,.2f}"))

            status_item = QTableWidgetItem(p["status"])
            if p["status"] == "Approved":
                status_item.setForeground(Qt.darkGreen)
            elif p["status"] == "Processed":
                status_item.setForeground(Qt.darkBlue)
            self.payroll_table.setItem(row, 9, status_item)

        if payrolls and self.payroll_table.currentRow() < 0:
            self.payroll_table.selectRow(0)

    def _run_automated_payroll(self):
        month = self.month_combo.currentData()
        year = self.year_spin.value()

        count, records = generate_all_staff_payrolls(month, year)
        self.refresh_data()
        QMessageBox.information(
            self,
            "TQM Automated Payroll",
            f"Automated payroll processed successfully for {count} staff members ({datetime(year, month, 1).strftime('%B %Y')}).",
        )

    def _get_selected_row(self) -> int:
        selected = self.payroll_table.currentRow()
        if selected < 0:
            QMessageBox.warning(self, "Selection Required", "Please select a staff payroll record from the table.")
            return -1
        return selected

    def _get_target_rows(self) -> list[int]:
        """Returns selected row indices, or falls back to current/first visible record if table has rows."""
        sel_model = self.payroll_table.selectionModel()
        rows = sorted({idx.row() for idx in sel_model.selectedRows()}) if sel_model else []
        if not rows and self.payroll_table.currentRow() >= 0:
            rows = [self.payroll_table.currentRow()]
        if not rows and self.payroll_table.rowCount() > 0:
            rows = [0]
        return rows

    def _generate_selected_pdf(self):
        rows = self._get_target_rows()
        if not rows:
            QMessageBox.warning(self, "No Records", "No payroll records are available to generate a pay slip.")
            return

        slip_entries = []
        try:
            for row in rows:
                id_item = self.payroll_table.item(row, 0)
                if not id_item:
                    continue
                payroll_id = int(id_item.text())
                p = get_payroll_by_id(payroll_id)
                if not p:
                    continue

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
                )
                slip_entries.append({"payroll": p, "pdf_path": pdf_path})

            if not slip_entries:
                QMessageBox.warning(self, "Record Not Found", "Could not locate selected payroll record(s) in database.")
                return

            dlg = PaySlipPreviewDialog(slip_entries, parent=self)
            dlg.exec()
        except Exception as exc:
            QMessageBox.critical(self, "Export Error", f"Failed to generate pay slip PDF: {exc}")

    def _approve_selected_payroll(self):
        row = self._get_selected_row()
        if row < 0:
            return

        payroll_id = int(self.payroll_table.item(row, 0).text())
        update_payroll_status(payroll_id, "Approved")
        self.refresh_data()
        QMessageBox.information(self, "Status Updated", f"Payroll #{payroll_id} status changed to 'Approved'.")

    def _export_excel_audit(self):
        try:
            path = generate_quality_audit_excel()
            msg = QMessageBox(self)
            msg.setWindowTitle("Quality Audit Excel Exported")
            msg.setIcon(QMessageBox.Information)
            msg.setText(
                f"Complete TQM Quality Audit & Payroll Disbursal workbook exported successfully:\n\n{path}"
            )
            open_btn = msg.addButton("Open Excel File", QMessageBox.ActionRole)
            msg.addButton(QMessageBox.Ok)
            msg.exec()
            if msg.clickedButton() == open_btn:
                QDesktopServices.openUrl(QUrl.fromLocalFile(str(Path(path).resolve())))
        except Exception as exc:
            QMessageBox.critical(self, "Export Error", f"Failed to export Excel audit: {exc}")
