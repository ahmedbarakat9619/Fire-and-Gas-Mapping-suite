"""Steps 7-10: Detect3D interface, FGS effectiveness, justification register, report."""
from __future__ import annotations

import os
import tempfile

from PySide6.QtCore import QSize, QUrl, Qt
from PySide6.QtGui import QBrush, QColor, QDesktopServices
from PySide6.QtWidgets import (QApplication, QCheckBox, QComboBox, QDialog, QDialogButtonBox, QDoubleSpinBox,
                               QFileDialog, QFormLayout, QGroupBox, QHBoxLayout, QHeaderView, QInputDialog,
                               QLabel, QLineEdit, QListWidget, QListWidgetItem, QMessageBox, QPlainTextEdit, QProgressDialog, QPushButton,
                               QTableWidget, QTableWidgetItem, QTabWidget, QTextBrowser, QVBoxLayout, QWidget)

from ..core import d3d_native as N
from ..core import detect3d as D3
from ..core import refdata as R
from ..core.coverage import achieved, compute, scenario_coverage
from ..core.design_basis import all_decisions
from ..core.effectiveness import case_coverage, evaluate
from ..core.integrity import results_for, stale
from ..core.isa_check import scenario_result, scenario_state
from ..core.model import Detect3DResult, EffectivenessCase, Scenario, UserDecision
from ..core.ranking import HAZARD_AR, HAZARDS, rank_zone
from ..core.report import build_report, export_register_xlsx, verdict
from . import helptext as H
from .base import VERDICT_AR, VERDICT_COLOR, Page
from .pages_b import _ro
from .widgets import Col, DataTable, Kpi, card

HZ_CHOICES = {"fire": "الحريق", "gas": "الغاز القابل للاشتعال", "toxic": "الغاز السام"}


class MappingDialog(QDialog):
    """Map file columns to suite fields, with preview."""

    def __init__(self, parent, hdr, rows, fields, title, extra: QWidget | None = None):
        super().__init__(parent)
        self.setWindowTitle(title)
        self.resize(900, 600)
        v = QVBoxLayout(self)
        v.addWidget(QLabel("طابق أعمدة الملف مع حقول البرنامج (تم التخمين تلقائياً — راجع وعدّل):"))
        guess = D3.guess_mapping(hdr, fields)
        form = QFormLayout()
        self.cbs = {}
        for key, default in fields:
            cb = QComboBox()
            cb.addItem("— غير موجود —", None)
            for i, h in enumerate(hdr):
                cb.addItem(f"{h}", i)
            if key in guess:
                cb.setCurrentIndex(cb.findData(guess[key]))
            self.cbs[key] = cb
            form.addRow(f"{default}  ({key})", cb)
        hb = QHBoxLayout()
        fw = QWidget()
        fw.setLayout(form)
        hb.addWidget(fw, 1)
        prev = QTableWidget(min(len(rows), 8), len(hdr))
        prev.setHorizontalHeaderLabels(hdr)
        prev.setLayoutDirection(Qt.LeftToRight)
        for r, row in enumerate(rows[:8]):
            for c, val in enumerate(row[:len(hdr)]):
                prev.setItem(r, c, QTableWidgetItem(str(val)))
        hb.addWidget(prev, 2)
        v.addLayout(hb)
        if extra:
            v.addWidget(extra)
        bb = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        bb.accepted.connect(self.accept)
        bb.rejected.connect(self.reject)
        v.addWidget(bb)

    def mapping(self) -> dict:
        return {k: cb.currentData() for k, cb in self.cbs.items() if cb.currentData() is not None}


def _pick_table(parent, path):
    sheet = None
    names = D3.sheet_names(path)
    if len(names) > 1:
        sheet, ok = QInputDialog.getItem(parent, "اختر الورقة", "Sheet:", names, 0, False)
        if not ok:
            return None, None
    return D3.read_table(path, sheet)


class NativeImportDialog(QDialog):
    """Review a native Detect3D import before it changes the study."""

    def __init__(self, parent, project, summ):
        super().__init__(parent)
        self.project, self.summ = project, summ
        self.setWindowTitle("مراجعة استيراد ملفات Detect3D")
        self.resize(980, 680)
        v = QVBoxLayout(self)
        kinds = {"flame_layout": "توزيع كواشف اللهب", "gas_layout": "توزيع كواشف الغاز",
                 "flame_coverage": "تغطية الحريق", "gas_coverage": "تغطية الغاز", "targets": "نتائج الأهداف",
                 "unknown": "غير معروف ✘"}
        head = (f"<b>إصدار Detect3D:</b> {N.version_str(summ.version) or 'غير محدد'} "
                f"(الـ Azimuth: {'عكس عقارب الساعة من الشرق' if N.azimuth_convention(summ.version) == 'ccw_east' else 'مع عقارب الساعة من الشمال'}) — "
                f"<b>المشروع في Detect3D:</b> {summ.project_name or '-'}<br>"
                + "<br>".join(f"• {f} ← {kinds.get(k, k)} {('v' + ver) if ver else ''}" for f, k, ver in summ.files))
        lb = QLabel(head)
        lb.setWordWrap(True)
        v.addWidget(lb)
        tabs = QTabWidget()
        # detectors
        dt = QTableWidget(len(summ.detectors), 7)
        dt.setHorizontalHeaderLabels(["الاسم", "النوع", "X", "Y", "Z", "Pan° (البرنامج) / النهاية", "Tilt° / إنذار"])
        have = {d.tag for d in project.detectors}
        for i, d in enumerate(summ.detectors):
            extra = (f"{d.pan_deg:.1f}" if d.kind == "flame" else
                     f"→ ({d.x2:g}, {d.y2:g}, {d.z2:g})" if d.kind == "opgd" else "-")
            alarm = (f"{d.tilt_deg:.1f}" if d.kind == "flame" else
                     f"{d.alarm_low:g}/{d.alarm_high:g} {d.alarm_unit}" if d.alarm_high is not None else "-")
            bg = None if (not project.detectors or d.tag in have) else "#fff3bf"
            for j, val in enumerate((d.tag, R.DETECTOR_KIND_AR.get(d.kind, d.kind), f"{d.x:g}", f"{d.y:g}", f"{d.z:g}",
                                     extra, alarm)):
                dt.setItem(i, j, _ro(val, bg=bg))
        dt.horizontalHeader().setSectionResizeMode(QHeaderView.Stretch)
        w1 = QWidget()
        l1 = QVBoxLayout(w1)
        l1.addWidget(dt)
        hl = QHBoxLayout()
        hl.addWidget(QLabel("طريقة تحديث الكواشف:"))
        self.mode = QComboBox()
        self.mode.addItem("دمج: تحديث نفس الاسم وإضافة الجديد", "merge")
        self.mode.addItem("استبدال كواشف نفس النوع بالموجود في الملفات", "replace")
        hl.addWidget(self.mode)
        hl.addStretch()
        l1.addLayout(hl)
        tabs.addTab(w1, f"الكواشف ({len(summ.detectors)})")
        # coverage + zone mapping
        ct = QTableWidget(len(summ.coverage), 6)
        ct.setHorizontalHeaderLabels(["منطقة Detect3D", "الخطر", "صف الدرجة", "≥1ooN", "≥2ooN", "منطقة الدراسة"])
        self.zcb = {}
        for i, (r, zid, _) in enumerate(summ.coverage):
            for j, val in enumerate((r.zone, HZ_CHOICES.get(r.hazard, r.hazard), r.grade or "إجمالي المنطقة",
                                     "-" if r.ge1 is None else f"{r.ge1:.1%}", "-" if r.ge2 is None else f"{r.ge2:.1%}")):
                ct.setItem(i, j, _ro(val))
            cb = QComboBox()
            cb.addItem("— اختر —", "")
            for z in project.zones:
                cb.addItem(z.name, z.id)
            cb.setCurrentIndex(max(cb.findData(zid), 0))
            ct.setCellWidget(i, 5, cb)
            self.zcb[(r.hazard, r.zone)] = cb
        ct.horizontalHeader().setSectionResizeMode(QHeaderView.Stretch)
        tabs.addTab(ct, f"التغطية ({len(summ.coverage)})")
        # targets
        tt = QTableWidget(len(summ.targets), 3)
        tt.setHorizontalHeaderLabels(["الهدف", "مرئي من", "غير مرئي من"])
        for i, t in enumerate(summ.targets):
            for j, val in enumerate((t.name, ", ".join(t.seen_by) or "-", ", ".join(t.not_seen_by) or "-")):
                tt.setItem(i, j, _ro(val, bg=None if t.n_seen else VERDICT_COLOR["FAIL"]))
        tt.horizontalHeader().setSectionResizeMode(QHeaderView.Stretch)
        seen, tot = N.targets_summary(summ.targets)
        tabs.addTab(tt, f"الأهداف ({seen}/{tot})")
        v.addWidget(tabs)
        if summ.warnings:
            wl = QLabel("⚠ " + "<br>⚠ ".join(summ.warnings))
            wl.setWordWrap(True)
            wl.setStyleSheet("background:#fff3bf; padding:6px; border-radius:6px; color:#7a4b00;")
            v.addWidget(wl)
        bb = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        bb.button(QDialogButtonBox.Ok).setText("تطبيق على الدراسة")
        bb.accepted.connect(self.accept)
        bb.rejected.connect(self.reject)
        v.addWidget(bb)

    def zone_choice(self) -> dict:
        return {k: cb.currentData() for k, cb in self.zcb.items() if cb.currentData()}


class Detect3DPage(Page):
    title = "8. الربط مع Detect3D (تصدير ← تحليل 3D ← استيراد ← مقارنة)"
    ref = "EGPC §8.5 (الخطوات 3-9)، §9.2 ؛ ISA §4.6.8، §5.2-5.3"
    help_html = H.DETECT3D

    def build(self):
        s = lambda: self.project.d3d_settings
        g = QGroupBox("① تحويل الإحداثيات والاصطلاحات (البرنامج ← Detect3D / إحداثيات المصنع)")
        f = QFormLayout(g)
        self.sp = {}
        for k, lbl, lo, hi in (("dx", "إزاحة X (Easting origin)", -1e7, 1e7), ("dy", "إزاحة Y (Northing origin)", -1e7, 1e7),
                               ("dz", "إزاحة Z (منسوب)", -1e4, 1e4), ("rot_deg", "دوران شبكة المصنع (°)", -360, 360)):
            w = QDoubleSpinBox()
            w.setRange(lo, hi)
            w.setDecimals(3)
            w.valueChanged.connect(lambda v_, kk=k: (s().__setitem__(kk, v_), self.dirty()))
            self.sp[k] = w
            f.addRow(lbl, w)
        self.unit = QComboBox()
        self.unit.addItem("متر (m)", 1.0)
        self.unit.addItem("ملليمتر (mm)", 1000.0)
        self.unit.currentIndexChanged.connect(lambda _i: (s().__setitem__("scale", self.unit.currentData()), self.dirty()))
        f.addRow("وحدة Detect3D", self.unit)
        self.ver = QLineEdit()
        self.ver.setPlaceholderText("مثال: 2.54 — يُقرأ تلقائياً من Cover Sheet عند الاستيراد")
        self.ver.textChanged.connect(self._ver_changed)
        f.addRow("إصدار Detect3D", self.ver)
        self.ver_lbl = QLabel()
        self.ver_lbl.setWordWrap(True)
        f.addRow(self.ver_lbl)
        self.manual = QCheckBox("تحديد اصطلاح الزوايا يدوياً (بدل الاعتماد على الإصدار)")
        self.manual.toggled.connect(self._manual_toggled)
        f.addRow(self.manual)
        self.ang = QComboBox()
        self.ang.addItem("عكس عقارب الساعة من الشرق (+X)", "ccw_east")
        self.ang.addItem("اتجاه بوصلة: مع عقارب الساعة من الشمال", "cw_north")
        self.ang.currentIndexChanged.connect(lambda _i: (s().__setitem__("angle", self.ang.currentData()), self.dirty()))
        f.addRow("اصطلاح Azimuth", self.ang)
        self.tilt = QComboBox()
        self.tilt.addItem("سالب = لأسفل", "neg_down")
        self.tilt.addItem("موجب = لأسفل (Declination)", "pos_down")
        self.tilt.currentIndexChanged.connect(lambda _i: (s().__setitem__("tilt", self.tilt.currentData()), self.dirty()))
        f.addRow("اصطلاح Elevation/Tilt", self.tilt)
        self.hdr_btn = QPushButton("✎ تعديل أسماء أعمدة جدول الكواشف لتطابق قالب Detect3D")
        self.hdr_btn.clicked.connect(self._edit_headers)
        f.addRow(self.hdr_btn)
        self.body.addWidget(g)

        g2 = QGroupBox("② التصدير إلى Detect3D")
        h2 = QHBoxLayout(g2)
        b1 = QPushButton("📤 ملف التسليم Excel (Detectors + Zones + Geometry + Set-up + قالب النتائج)")
        b1.setObjectName("primary")
        b1.clicked.connect(self._export)
        b2 = QPushButton("📄 قائمة الكواشف CSV")
        b2.clicked.connect(self._export_csv)
        b2b = QPushButton("📐 توزيع الكواشف DXF بإحداثيات الرسمة الأصلية (PASTEORIG)")
        b2b.clicked.connect(self._export_cad)
        h2.addWidget(b1)
        h2.addWidget(b2)
        h2.addWidget(b2b)
        h2.addStretch()
        self.body.addWidget(g2)

        g3 = QGroupBox("③ الاستيراد من Detect3D")
        h3 = QHBoxLayout(g3)
        b0 = QPushButton("📥 ملفات Detect3D الأصلية (Layout / Coverage / Targets)")
        b0.setObjectName("primary")
        b0.setToolTip("اختر ملفات Excel المصدّرة من Detect3D كما هي: Flame/Gas Detector Layout، "
                      "Flame/Gas Detector Coverage، Target Results")
        b0.clicked.connect(self._import_native)
        h3.addWidget(b0)
        b3 = QPushButton("📥 جدول كواشف عام (Excel/CSV)")
        b3.clicked.connect(self._import_dets)
        b4 = QPushButton("📥 جدول تغطية عام (Excel/CSV)")
        b4.clicked.connect(self._import_cov)
        b5 = QPushButton("🖼 إضافة صور خرائط Detect3D للتقرير")
        b5.clicked.connect(self._add_imgs)
        for b in (b3, b4, b5):
            h3.addWidget(b)
        h3.addStretch()
        self.body.addWidget(g3)
        self.imgs = QListWidget()
        self.imgs.setMaximumHeight(80)
        self.body.addWidget(self.imgs)

        f4, v4 = card("④ نتائج Detect3D (يمكن إدخالها يدوياً أيضاً — النسب ككسور 0-1)")
        zch = lambda: {z.id: z.name for z in self.project.zones}
        self.rt = DataTable([
            Col("zone_id", "المنطقة", "choice", zch, width=80), Col("hazard", "الخطر", "choice", HZ_CHOICES, width=150),
            Col("method", "الطريقة", "choice", {"geographic": "Geographic", "scenario": "Scenario"}, width=100),
            Col("cov_0", "0 كاشف", "optfloat", width=70), Col("cov_1", "1 كاشف", "optfloat", width=70),
            Col("cov_2plus", "2+ كاشف", "optfloat", width=70), Col("source_file", "المصدر", width=150),
        ], factory=lambda: Detect3DResult(zone_id=self.project.zones[0].id if self.project.zones else ""),
            add_label="➕ إدخال يدوي", height=180)
        self.rt.changed.connect(lambda: (self.dirty(), self._compare()))
        v4.addWidget(self.rt)
        self.body.addWidget(f4)

        f4b, v4b = card("نتائج الأهداف (Targets) — هل يرى كاشف واحد على الأقل كل هدف؟")
        self.tt = QTableWidget(0, 4)
        self.tt.setHorizontalHeaderLabels(["الهدف", "النوع", "مرئي من", "النتيجة"])
        self.tt.horizontalHeader().setSectionResizeMode(QHeaderView.Stretch)
        self.tt.setMinimumHeight(150)
        v4b.addWidget(self.tt)
        self.t_sum = QLabel()
        v4b.addWidget(self.t_sum)
        self.body.addWidget(f4b)

        f5, v5 = card("⑤ المقارنة بالأهداف (التحقق — ISA Step 8 / EGPC §8.5 step 7)")
        self.ct = QTableWidget(0, 9)
        self.ct.setHorizontalHeaderLabels(["المنطقة", "الخطر", "المصدر", "1ooN", "2ooN", "المقاس عليه", "الهدف",
                                           "الحد الأدنى", "النتيجة"])
        self.ct.horizontalHeader().setSectionResizeMode(QHeaderView.Stretch)
        self.ct.setMinimumHeight(200)
        v5.addWidget(self.ct)
        b = QPushButton("↻ احسب أيضاً التغطية المبدئية من المحرك الداخلي للمقارنة")
        b.clicked.connect(lambda: self._compare(True))
        v5.addWidget(b)
        self.advice = QLabel()
        self.advice.setWordWrap(True)
        v5.addWidget(self.advice)
        self.body.addWidget(f5)

    def refresh(self):
        s = self.project.d3d_settings
        for k, w in self.sp.items():
            w.blockSignals(True)
            w.setValue(float(s.get(k, 0.0)))
            w.blockSignals(False)
        for cb, key, dflt in ((self.unit, "scale", 1.0), (self.ang, "angle", "ccw_east"), (self.tilt, "tilt", "neg_down")):
            cb.blockSignals(True)
            cb.setCurrentIndex(max(cb.findData(s.get(key, dflt)), 0))
            cb.blockSignals(False)
        self.ver.blockSignals(True)
        self.ver.setText(s.get("d3d_version", ""))
        self.ver.blockSignals(False)
        self.manual.blockSignals(True)
        self.manual.setChecked(bool(s.get("angle_manual")) or not s.get("d3d_version"))
        self.manual.blockSignals(False)
        self._upd_ver()
        self.rt.bind(self.project.d3d_results)
        self._targets()
        self.imgs.clear()
        for p in s.get("images", []):
            self.imgs.addItem(p)
        self._compare()

    # ------------------------------------------------------------ version / angle convention
    def _ver_changed(self, t):
        st = self.project.d3d_settings
        if t.strip():
            st["d3d_version"] = t.strip()
        else:
            st.pop("d3d_version", None)
        self.dirty()
        self._upd_ver()

    def _manual_toggled(self, on):
        st = self.project.d3d_settings
        if on:
            st["angle_manual"] = True
            st["angle"], st["tilt"] = self.ang.currentData(), self.tilt.currentData()
        else:
            st.pop("angle_manual", None)
        self.dirty()
        self._upd_ver()

    def _upd_ver(self):
        st = self.project.d3d_settings
        t = D3.Transform.from_settings(st)
        auto = bool(st.get("d3d_version")) and not st.get("angle_manual")
        for cb in (self.ang, self.tilt):
            cb.setEnabled(not auto)
        if auto:
            for cb, v in ((self.ang, t.angle), (self.tilt, t.tilt)):
                cb.blockSignals(True)
                cb.setCurrentIndex(max(cb.findData(v), 0))
                cb.blockSignals(False)
            txt = ("عكس عقارب الساعة من الشرق (+X)" if t.angle == "ccw_east" else "مع عقارب الساعة من الشمال")
            self.ver_lbl.setText(f"✔ Detect3D {st['d3d_version']}: الـ Azimuth {txt}، والـ Declination موجب = لأسفل "
                                 "(Detect3D أقل من 2.60: من الشرق عكس عقارب الساعة — 2.60 وأحدث: من الشمال مع عقارب الساعة).")
            self.ver_lbl.setStyleSheet("color:#2e933c;")
        else:
            self.ver_lbl.setText("الاصطلاح محدد يدوياً من القائمتين التاليتين." if st.get("d3d_version") else
                                 "⚠ الإصدار غير محدد: حدده أو استورد ملف Detect3D ليُضبط اتجاه الزوايا تلقائياً.")
            self.ver_lbl.setStyleSheet("color:#b35c00;")

    # ------------------------------------------------------------ native Detect3D exports
    def _import_native(self):
        paths, _ = QFileDialog.getOpenFileNames(self, "ملفات Detect3D المصدّرة", "", "Excel (*.xlsx *.xlsm)")
        if not paths:
            return
        try:
            summ = N.scan(paths, self.project)
        except Exception as e:  # noqa: BLE001
            QMessageBox.critical(self, "خطأ", f"تعذر قراءة الملفات:\n{e}")
            return
        dlg = NativeImportDialog(self, self.project, summ)
        if dlg.exec() != QDialog.Accepted:
            return
        counts = N.apply(self.project, summ, dlg.zone_choice(), dlg.mode.currentData())
        self.dirty()
        self.refresh()
        QMessageBox.information(self, "تم الاستيراد",
                                f"كواشف: {counts['detectors']} — نتائج تغطية: {counts['coverage']} — أهداف: {counts['targets']}"
                                + (f"\nإصدار Detect3D: {N.version_str(summ.version)}" if summ.version else ""))

    def _targets(self):
        ts = self.project.d3d_targets
        self.tt.setRowCount(len(ts))
        for i, t in enumerate(ts):
            ok = t.n_seen > 0
            self.tt.setItem(i, 0, _ro(t.name, bold=True))
            self.tt.setItem(i, 1, _ro("لهب" if t.family == "flame" else "غاز"))
            self.tt.setItem(i, 2, _ro(", ".join(t.seen_by) or "-"))
            self.tt.setItem(i, 3, _ro("مرئي ✔" if ok else "غير مرئي ✘", bg=VERDICT_COLOR["PASS" if ok else "FAIL"],
                                      bold=True))
        seen, tot = N.targets_summary(ts)
        self.t_sum.setText(f"الأهداف المرئية: {seen}/{tot}" if tot else "لم يتم استيراد نتائج أهداف.")

    def _edit_headers(self):
        hd = D3.headers(self.project, D3.DET_FIELDS)
        txt = "\n".join(f"{k}={v}" for k, v in hd.items())
        dlg = QDialog(self)
        dlg.setWindowTitle("أسماء الأعمدة (key=Header)")
        v = QVBoxLayout(dlg)
        te = QPlainTextEdit(txt)
        te.setLayoutDirection(Qt.LeftToRight)
        v.addWidget(te)
        bb = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        bb.accepted.connect(dlg.accept)
        bb.rejected.connect(dlg.reject)
        v.addWidget(bb)
        dlg.resize(420, 520)
        if dlg.exec() == QDialog.Accepted:
            m = {}
            for line in te.toPlainText().splitlines():
                if "=" in line:
                    k, h = line.split("=", 1)
                    m[k.strip()] = h.strip()
            self.project.d3d_settings["headers"] = m
            self.dirty()

    def _export(self):
        path, _ = QFileDialog.getSaveFileName(self, "ملف التسليم لـ Detect3D",
                                              f"{self.project.info.doc_no or 'FG'}_Detect3D_Handover.xlsx",
                                              "Excel (*.xlsx)")
        if path:
            D3.export_handover(self.project, path)
            QMessageBox.information(self, "تم", f"تم حفظ ملف التسليم:\n{path}\n\nاتبع ورقة 'Detect3D set-up' داخل الملف.")

    def _export_cad(self):
        from ..core import cad_export as CX
        path, _ = QFileDialog.getSaveFileName(self, "DXF توزيع الكواشف",
                                              f"{self.project.info.doc_no or 'FG'}_Detectors.dxf", "DXF (*.dxf)")
        if not path:
            return
        try:
            r = CX.export_detectors(self.project, path)
        except Exception as e:  # noqa: BLE001
            QMessageBox.critical(self, "خطأ", str(e))
            return
        note = ("بإحداثيات ووحدات الرسمة الأصلية (" + r["units"] + "). في AutoCAD: افتح الملف، انسخ الكل، ثم في الرسمة "
                "الأصلية استخدم PASTEORIG.") if self.project.cad else \
            "لا توجد رسمة CAD في المشروع: الإحداثيات بالمتر المحلي (حدد الرسمة ونقطة الأصل في الخطوة 3)."
        QMessageBox.information(self, "تم", f"{path}\n\n{note}")

    def _export_csv(self):
        path, _ = QFileDialog.getSaveFileName(self, "CSV", "detectors.csv", "CSV (*.csv)")
        if path:
            D3.export_detectors_csv(self.project, path)

    def _import_dets(self):
        path, _ = QFileDialog.getOpenFileName(self, "توزيع الكواشف من Detect3D", "", "Excel/CSV (*.xlsx *.xlsm *.csv *.txt)")
        if not path:
            return
        hdr, rows = _pick_table(self, path)
        if not hdr:
            return
        mode = QComboBox()
        mode.addItem("استبدال كل الكواشف الحالية", "replace")
        mode.addItem("دمج: تحديث الكواشف بنفس الـ Tag وإضافة الجديد", "merge")
        box = QWidget()
        hl = QHBoxLayout(box)
        hl.addWidget(QLabel("طريقة الاستيراد:"))
        hl.addWidget(mode)
        dlg = MappingDialog(self, hdr, rows, D3.DET_FIELDS, "مطابقة أعمدة الكواشف", box)
        if dlg.exec() != QDialog.Accepted:
            return
        dets = D3.import_detectors(self.project, rows, dlg.mapping())
        if mode.currentData() == "replace":
            self.project.detectors[:] = dets
        else:
            idx = {d.tag: i for i, d in enumerate(self.project.detectors)}
            for d in dets:
                if d.tag in idx:
                    old = self.project.detectors[idx[d.tag]]
                    d.id, d.zone_id = old.id, d.zone_id or old.zone_id
                    self.project.detectors[idx[d.tag]] = d
                else:
                    self.project.detectors.append(d)
        self.dirty()
        QMessageBox.information(self, "تم", f"تم استيراد {len(dets)} كاشف.")

    def _import_cov(self):
        path, _ = QFileDialog.getOpenFileName(self, "نتائج التغطية من Detect3D", "", "Excel/CSV (*.xlsx *.xlsm *.csv *.txt)")
        if not path:
            return
        hdr, rows = _pick_table(self, path)
        if not hdr:
            return
        box = QWidget()
        hl = QHBoxLayout(box)
        hz = QComboBox()
        for k, v in HZ_CHOICES.items():
            hz.addItem(v, k)
        me = QComboBox()
        me.addItem("Geographic / Volumetric", "geographic")
        me.addItem("Scenario-based", "scenario")
        hl.addWidget(QLabel("الخطر الافتراضي (إن لم يوجد عمود):"))
        hl.addWidget(hz)
        hl.addWidget(QLabel("الطريقة:"))
        hl.addWidget(me)
        dlg = MappingDialog(self, hdr, rows, D3.COV_FIELDS, "مطابقة أعمدة نتائج التغطية", box)
        if dlg.exec() != QDialog.Accepted:
            return
        res = D3.import_coverage(self.project, rows, dlg.mapping(), hz.currentData(), path, me.currentData())
        if not res:
            QMessageBox.warning(self, "تنبيه", "لم يتم التعرف على أي صف — تأكد أن أسماء المناطق في الملف تطابق "
                                               "أسماء المناطق في البرنامج.")
            return
        self.project.d3d_results.extend(res)
        self.dirty()
        self.refresh()

    def _add_imgs(self):
        paths, _ = QFileDialog.getOpenFileNames(self, "صور Detect3D", "", "Images (*.png *.jpg *.jpeg *.bmp)")
        if paths:
            self.project.d3d_settings.setdefault("images", []).extend(paths)
            self.dirty()
            self.refresh()

    def _compare(self, with_builtin=False):
        p = self.project
        ph = p.philosophy
        rows = []
        for z in p.zones:
            zr = rank_zone(p, z)
            for hz in HAZARDS:
                r = zr[hz]
                if r.grade == "N/A":
                    continue
                vot = ph.target_voting()
                for x in [x for x in p.d3d_results if x.zone_id == z.id and x.hazard == hz]:
                    one, two = x.one_oo_n(), x.cov_2plus
                    val = two if vot.startswith("2") else one
                    src = f"Detect3D {x.d3d_version}".strip() + (f" — {x.d3d_zone}" if x.d3d_zone else f" ({x.method})")
                    old = stale(p, x)
                    rows.append((z.name, HAZARD_AR[hz], src + (" - قديمة: التوزيع اتغير بعدها" if old else ""), one, two, vot, r.target,
                                 r.min_acceptable, "-" if old else verdict(val, r.target, r.min_acceptable, r.strict)))
                if with_builtin:
                    c = compute(p, z, hz)
                    val = achieved(p, c)
                    rows.append((z.name, HAZARD_AR[hz], "المحرك الداخلي (مبدئي)", c.cov_1oon, c.cov_2oon, vot,
                                 r.target, r.min_acceptable, "-" if scenario_state(p, z, hz) else verdict(val, r.target, r.min_acceptable, r.strict)))
        t = self.ct
        t.setRowCount(len(rows))
        fails = 0
        for i, row in enumerate(rows):
            for j, val in enumerate(row):
                if j in (3, 4, 6, 7):
                    txt = "-" if val is None else f"{val:.1%}"
                elif j == 8:
                    txt = VERDICT_AR.get(val, val)
                else:
                    txt = str(val)
                t.setItem(i, j, _ro(txt, bg=VERDICT_COLOR.get(row[8]) if j == 8 else None, bold=j == 8))
            fails += row[8] == "FAIL"
        if not rows:
            self.advice.setText("لا توجد نتائج بعد. صدّر ملف التسليم، شغّل التحليل في Detect3D، ثم استورد جدول التغطية.")
        elif fails:
            self.advice.setText(f"✘ {fails} حالة غير مطابقة: عدّل التوزيع (إضافة/إعادة توجيه/نقل كواشف) في الخطوة 7 "
                                "أو في Detect3D ثم أعد التحليل — ISA Figure 2: الخطوات 7-10 تكرارية. "
                                "للمنشآت القائمة: الترتيب تعديل الزاوية ← تحريك بسيط ← إضافة (EGPC §7.2).")
        elif any(q[8] == "-" for q in rows):
            self.advice.setText("مفيش حكم لسه لبعض الحالات: النتيجة قديمة، أو الدراسة بتتحكم بالسيناريوهات.")
        else:
            self.advice.setText("✔ كل المناطق المحللة تحقق الأهداف.")


class EffectivenessPage(Page):
    title = "9. فعالية نظام F&G وتغطية السيناريوهات"
    ref = "ISA-TR84.00.07 §4.6.9-4.6.11، Table 4، Figures 1/3، Annex C، Annex D.2-D.3 ؛ ISA-TR84.00.02"
    help_html = H.EFFECT

    def build(self):
        tabs = QTabWidget()
        w1 = QWidget()
        v1 = QVBoxLayout(w1)
        zch = lambda: {z.id: z.name for z in self.project.zones}
        self.et = DataTable([
            Col("zone_id", "المنطقة", "choice", zch, width=70), Col("hazard", "الخطر", "choice", HZ_CHOICES, width=130),
            Col("function_type", "نوع الوظيفة", "choice", {"mitigative": "تخفيفية", "preventive": "وقائية"}, width=90),
            Col("unmitigated_freq", "التكرار قبل (/سنة)", "float", width=110),
            Col("tolerable_freq", "التكرار المقبول", "float", width=100),
            Col("use_mapping_coverage", "تغطية من الـ Mapping؟", "bool", width=120),
            Col("coverage", "تغطية يدوية", "float", width=80),
            Col("sensor_ldu", "λDU حساس (/س)", "float", width=95), Col("sensor_ti_h", "TI حساس (س)", "float", width=85),
            Col("logic_pfd", "PFD المنطق", "float", width=80),
            Col("final_ldu", "λDU عنصر نهائي", "float", width=100), Col("final_ti_h", "TI نهائي (س)", "float", width=85),
            Col("mitigation_eff", "فعالية الإجراء", "float", width=90), Col("mitigation_basis", "أساس الفعالية", width=260),
        ], factory=lambda: EffectivenessCase(zone_id=self.project.zones[0].id if self.project.zones else ""),
            add_label="➕ وظيفة F&G", height=200)
        self.et.changed.connect(lambda: (self.dirty(), self._calc()))
        self.et.table.itemSelectionChanged.connect(self._calc)
        v1.addWidget(self.et)
        hb = QHBoxLayout()
        hb.addWidget(QLabel("معمارية الحساسات:"))
        self.arch = QComboBox()
        for a in ("1oo1", "1oo2", "2oo2", "2oo3"):
            self.arch.addItem(a)
        self.arch.currentIndexChanged.connect(self._calc)
        hb.addWidget(self.arch)
        hb.addWidget(QLabel("  (ISA §4.6.9: التصويت الفعلي يحدده عدد الكواشف التي ترى نفس الخطر)"))
        hb.addStretch()
        v1.addLayout(hb)
        kp = QHBoxLayout()
        self.kc, self.ka, self.km, self.ke, self.kr, self.kv = (Kpi("التغطية"), Kpi("الإتاحية 1-PFD"),
                                                                Kpi("فعالية الإجراء"), Kpi("فعالية النظام"),
                                                                Kpi("RRF المحقق / المطلوب"), Kpi("النتيجة"))
        for k in (self.kc, self.ka, self.km, self.ke, self.kr, self.kv):
            kp.addWidget(k)
        v1.addLayout(kp)
        self.tree = QTextBrowser()
        self.tree.setMinimumHeight(220)
        v1.addWidget(self.tree)
        tabs.addTab(w1, "فعالية الوظيفة (Event tree)")

        w2 = QWidget()
        v2 = QVBoxLayout(w2)
        self.st = DataTable([
            Col("zone_id", "المنطقة", "choice", zch, width=80), Col("name", "السيناريو", width=240),
            Col("frequency", "التكرار (/سنة)", "float", width=100), Col("weight", "الاحتمال الشرطي", "float", width=110),
            Col("detected_1oon", "مكتشف 1ooN", "bool", width=90), Col("detected_2oon", "مكتشف 2ooN", "bool", width=90),
        ], factory=lambda: Scenario(zone_id=self.project.zones[0].id if self.project.zones else ""),
            add_label="➕ سيناريو", height=320)
        self.st.changed.connect(lambda: (self.dirty(), self._scen()))
        v2.addWidget(self.st)
        b = QPushButton("🧭 توليد 16 اتجاه رياح لسيناريو (أدخل احتمالات وردة الرياح بعدها)")
        b.clicked.connect(self._wind)
        v2.addWidget(b)
        self.sres = QLabel()
        self.sres.setWordWrap(True)
        self.sres.setStyleSheet("font-size:12pt; color:#1f3864; padding:6px;")
        v2.addWidget(self.sres)
        tabs.addTab(w2, "تغطية السيناريوهات (ISA B.4 / D.3)")
        self.body.addWidget(tabs)

    def refresh(self):
        self.et.bind(self.project.effectiveness)
        self.st.bind(self.project.scenarios)
        if self.project.effectiveness:
            self.et.table.selectRow(0)
        self._calc()
        self._scen()

    def _cov_for(self, c):
        p = self.project
        z = p.zone(c.zone_id)
        if not z or not c.use_mapping_coverage:
            return None, "يدوي"
        src = "السيناريوهات" if scenario_result(p, z, c.hazard) else "Detect3D" if results_for(p, z.id, c.hazard) else "السيناريوهات" if scenario_state(p, z, c.hazard) else "المحرك الداخلي"
        return case_coverage(p, c), src

    def _calc(self):
        c = self.et.current_obj() or (self.project.effectiveness[0] if self.project.effectiveness else None)
        if not c:
            self.tree.setHtml("<p dir='rtl'>أضف وظيفة F&amp;G لحساب الفعالية.</p>")
            return
        cov, src = self._cov_for(c)
        er = evaluate(c, cov, self.arch.currentText())
        self.kc.set("؟" if er.meets is None else f"{er.coverage:.1%}")
        self.kc.l.setText(f"التغطية ({src})")
        self.ka.set(f"{er.availability:.2%}")
        self.km.set(f"{er.mitigation:.0%}")
        self.ke.set("؟" if er.meets is None else f"{er.effectiveness:.1%}")
        self.kr.set(f"{'؟' if er.meets is None else format(er.rrf, '.1f')} / {er.required_rrf:.1f}")
        self.kv.set({"PASS": "مطابق ✔", "FAIL": "غير مطابق ✘"}.get(er.result, "مفيش حكم: " + (er.todo[0][1] if er.todo else "")), {"PASS": "#2e933c", "FAIL": "#d7263d"}.get(er.result, "#b7791f"))
        if er.meets is None:
            self.tree.setHtml(f"<p dir='rtl'>{er.todo[0][1] if er.todo else ''}</p>")
            return
        rows = "".join(f"<tr><td>{b[0]}</td><td>{b[1]:.4f}</td><td>{b[1] * er.unmitigated:.2e}</td>"
                       f"<td style='color:{'#2e933c' if b[2] == 'Mitigated' else '#d7263d'}'>{b[2]}</td></tr>"
                       for b in er.branches)
        notes = "".join(f"<li>{n}</li>" for n in er.notes)
        self.tree.setHtml(
            f"<div dir='ltr'><h3 style='color:#1f3864'>Event tree (ISA Figure 1)</h3>"
            f"<p>PFDavg = sensor {er.pfd_sensor:.2e} + logic {er.pfd_logic:.2e} + final {er.pfd_final:.2e} = "
            f"<b>{er.pfd_total:.2e}</b></p>"
            f"<p>E = {er.coverage:.3f} × {er.availability:.4f} × {er.mitigation:.2f} = <b>{er.effectiveness:.4f}</b>; "
            f"mitigated frequency = {er.unmitigated:.2e} × (1 − E) = <b>{er.mitigated_freq:.2e}</b> /yr "
            f"(tolerable {c.tolerable_freq:.2e})</p>"
            f"<table border='1' cellpadding='4' style='border-collapse:collapse'><tr><th>Branch</th><th>Probability</th>"
            f"<th>Frequency /yr</th><th>Outcome</th></tr>{rows}</table><ul>{notes}</ul></div>")

    def _scen(self):
        out = []
        for z in self.project.zones:
            sc = [s for s in self.project.scenarios if s.zone_id == z.id]
            if sc:
                a, b = scenario_coverage(sc, "1ooN"), scenario_coverage(sc, "2ooN")
                out.append(f"{z.name}: تغطية السيناريوهات 1ooN = <b>{a:.1%}</b> — 2ooN = <b>{b:.1%}</b> "
                           f"({len(sc)} سيناريو)")
        self.sres.setText("<br>".join(out) or "لا توجد سيناريوهات.")

    def _wind(self):
        if not self.project.zones:
            return
        name, ok = QInputDialog.getText(self, "اسم السيناريو", "مثال: C-104 seal failure 12 mm")
        if not ok or not name:
            return
        zones = [z.name for z in self.project.zones]
        zn, ok = QInputDialog.getItem(self, "المنطقة", "المنطقة:", zones, 0, False)
        if not ok:
            return
        zid = self.project.zones[zones.index(zn)].id
        for d in ("N", "NNE", "NE", "ENE", "E", "ESE", "SE", "SSE", "S", "SSW", "SW", "WSW", "W", "WNW", "NW", "NNW"):
            self.project.scenarios.append(Scenario(zone_id=zid, name=f"{name}, wind {d}", frequency=1e-3,
                                                   weight=1 / 16))
        self.dirty()
        self.refresh()


class JustifyPage(Page):
    title = "10. سجل المبررات والافتراضات"
    ref = "EGPC §9.2 (بند 9: List of approved assumptions) ؛ ISA §4.6.11"
    help_html = H.JUSTIFY

    def build(self):
        f, v = card("القرارات المولدة تلقائياً من المراجع")
        self.at = QTableWidget(0, 5)
        self.at.setHorizontalHeaderLabels(["المنطقة", "الموضوع", "القرار", "المبرر", "المرجع"])
        self.at.setColumnWidth(0, 70)
        self.at.setColumnWidth(1, 200)
        self.at.setColumnWidth(2, 180)
        self.at.setColumnWidth(3, 560)
        self.at.horizontalHeader().setStretchLastSection(True)
        self.at.setWordWrap(True)
        self.at.setMinimumHeight(300)
        v.addWidget(self.at)
        self.body.addWidget(f)
        f2, v2 = card("قرارات هندسية إضافية (تظهر في التقرير كما تُكتب — يُفضل بالإنجليزية)")
        self.ut = DataTable([Col("zone", "المنطقة", width=70), Col("topic", "الموضوع", width=180),
                             Col("choice", "القرار", width=170), Col("why", "المبرر", width=420),
                             Col("ref", "المرجع", width=140)], factory=UserDecision, add_label="➕ قرار", height=180)
        self.ut.changed.connect(self.dirty)
        v2.addWidget(self.ut)
        self.body.addWidget(f2)
        f3, v3 = card("افتراضات المشروع (سطر لكل افتراض)")
        self.asm = QPlainTextEdit()
        self.asm.setMinimumHeight(110)
        self.asm.textChanged.connect(self._asm)
        v3.addWidget(self.asm)
        self.body.addWidget(f3)

    def _asm(self):
        self.project.assumptions[:] = [l.strip() for l in self.asm.toPlainText().splitlines() if l.strip()]
        self.dirty()

    def refresh(self):
        decs = [d for d in all_decisions(self.project)]
        auto = decs[:len(decs) - len(self.project.decisions)]
        self.at.setRowCount(len(auto))
        for i, d in enumerate(auto):
            for j, val in enumerate((d.zone or "الكل", d.topic, d.choice, d.why_ar, d.ref)):
                self.at.setItem(i, j, _ro(val))
        self.at.resizeRowsToContents()
        self.ut.bind(self.project.decisions)
        self.asm.blockSignals(True)
        self.asm.setPlainText("\n".join(self.project.assumptions))
        self.asm.blockSignals(False)


class ReportPage(Page):
    title = "11. التقرير ومخرجات الدراسة"
    ref = "EGPC §9.2 (11 بند) ؛ ISA §4.6.11"
    help_html = H.REPORT

    def build(self):
        f, v = card("جاهزية التقرير")
        self.chk = QTextBrowser()
        self.chk.setMinimumHeight(220)
        v.addWidget(self.chk)
        self.body.addWidget(f)
        f2, v2 = card("إنشاء التقرير")
        self.c_maps = QCheckBox("إضافة خرائط التغطية من المحرك الداخلي (مبدئية)")
        self.c_maps.setChecked(True)
        self.c_imgs = QCheckBox("إضافة صور Detect3D المستوردة")
        self.c_imgs.setChecked(True)
        v2.addWidget(self.c_maps)
        v2.addWidget(self.c_imgs)
        hb = QHBoxLayout()
        b = QPushButton("📝 إنشاء تقرير Word")
        b.setObjectName("primary")
        b.clicked.connect(self._report)
        b2 = QPushButton("📊 تصدير سجل Excel (الأهداف + المبررات + الكواشف)")
        b2.clicked.connect(self._xlsx)
        hb.addWidget(b)
        hb.addWidget(b2)
        hb.addStretch()
        v2.addLayout(hb)
        self.body.addWidget(f2)

        f3, v3 = card("تقرير على قالب الشركة (Word) — وصف وتفسير فني للنتائج فقط")
        lab = QLabel("اختر أي تقرير Word للشركة كقالب: يتم الاحتفاظ بالغلاف وجدول بيانات الوثيقة وإطار الصفحة والـ "
                     "Header والتنسيقات وترقيم العناوين، ويُحذف المحتوى القديم ولوجوهات الشركات الأخرى التي تختارها، "
                     "وتُستبدل نصوص الغلاف بجدول البحث/الاستبدال. الفهرس وقوائم الأشكال والجداول حقول Word حقيقية "
                     "(وتُحسب أرقام الصفحات تلقائياً إذا كان LibreOffice مثبتاً).")
        lab.setWordWrap(True)
        v3.addWidget(lab)
        hb3 = QHBoxLayout()
        bt = QPushButton("📂 اختيار القالب")
        bt.clicked.connect(self._pick_template)
        self.tpl_lbl = QLabel("-")
        self.tpl_lbl.setWordWrap(True)
        hb3.addWidget(bt)
        hb3.addWidget(self.tpl_lbl, 1)
        v3.addLayout(hb3)
        tabs = QTabWidget()
        self.map_t = QTableWidget(0, 2)
        self.map_t.setHorizontalHeaderLabels(["النص في القالب", "النص الجديد"])
        self.map_t.horizontalHeader().setSectionResizeMode(QHeaderView.Stretch)
        self.map_t.setMinimumHeight(220)
        mw = QWidget()
        ml = QVBoxLayout(mw)
        ml.addWidget(self.map_t)
        hbm = QHBoxLayout()
        b_add = QPushButton("➕ إضافة نص من القالب")
        b_add.clicked.connect(self._add_mapping)
        b_del = QPushButton("🗑 حذف الصف")
        b_del.clicked.connect(lambda: self.map_t.removeRow(self.map_t.currentRow()) if self.map_t.currentRow() >= 0
                              else None)
        hbm.addWidget(b_add)
        hbm.addWidget(b_del)
        hbm.addStretch()
        ml.addLayout(hbm)
        tabs.addTab(mw, "استبدال نصوص الغلاف والـ Header")
        self.img_list = QListWidget()
        self.img_list.setIconSize(QSize(96, 48))
        tabs.addTab(self.img_list, "صور الـ Header (أزل علامة اللوجوهات المطلوب حذفها)")
        ow = QWidget()
        of = QFormLayout(ow)
        hbc = QHBoxLayout()
        self.cover_lbl = QLabel("صورة الغلاف: بدون تغيير")
        bc = QPushButton("🖼 اختيار صورة للغلاف")
        bc.clicked.connect(self._pick_cover)
        hbc.addWidget(self.cover_lbl, 1)
        hbc.addWidget(bc)
        of.addRow(hbc)
        self.offset = QDoubleSpinBox()
        self.offset.setDecimals(0)
        self.offset.setRange(0, 10)
        self.offset.setValue(1)
        of.addRow("صفحات قبل الصفحة رقم 1 (مثلاً الغلاف)", self.offset)
        self.c_screen = QCheckBox("إضافة خرائط التغطية من المحرك الداخلي (عادة لا — Detect3D هو المرجع)")
        of.addRow(self.c_screen)
        tabs.addTab(ow, "خيارات")
        v3.addWidget(tabs)
        bb = QPushButton("📝 إنشاء التقرير على القالب")
        bb.setObjectName("accent")
        bb.clicked.connect(self._report_template)
        v3.addWidget(bb)
        self.body.addWidget(f3)
        self.body.addStretch()

    # ------------------------------------------------------------------ company template
    def _tpl_settings(self) -> dict:
        return self.project.d3d_settings.setdefault("report_template", {})

    def _pick_template(self):
        path, _ = QFileDialog.getOpenFileName(self, "قالب Word", "", "Word (*.docx)")
        if not path:
            return
        from ..core import report_template as RT
        try:
            info = RT.inspect(path)
        except Exception as e:  # noqa: BLE001
            QMessageBox.critical(self, "خطأ", f"تعذر قراءة القالب:\n{e}")
            return
        st = self._tpl_settings()
        st.clear()
        st.update(path=path, mapping=[list(r) for r in RT.suggest_mapping(info, self.project)],
                  remove=[], cover="", offset=1)
        self.dirty()
        self._load_template(info)

    def _load_template(self, info=None):
        from PySide6.QtGui import QIcon, QPixmap

        from ..core import report_template as RT
        st = self._tpl_settings()
        path = st.get("path", "")
        if not path or not os.path.exists(path):
            self.tpl_lbl.setText("لم يتم اختيار قالب.")
            return
        info = info or RT.inspect(path)
        self._tpl_info = info
        fm = info.styles
        self.tpl_lbl.setText(f"{path}\nتنسيقات تم التعرف عليها: " + "، ".join(
            k for k, v in (("عنوان 1", fm.get("h1")), ("عنوان 2", fm.get("h2")), ("نص", fm.get("body")),
                           ("نقاط", fm.get("bullet")), ("تسمية أشكال/جداول", fm.get("caption")),
                           ("جدول", fm.get("table_style"))) if v) + ("، فهرس" if info.has_toc else ""))
        self.map_t.setRowCount(0)
        for a, b in st.get("mapping", []):
            r = self.map_t.rowCount()
            self.map_t.insertRow(r)
            self.map_t.setItem(r, 0, QTableWidgetItem(a))
            self.map_t.setItem(r, 1, QTableWidgetItem(b))
        self.img_list.clear()
        tmp = tempfile.mkdtemp(prefix="fgs_hdr_")
        removed = {(p_, i) for p_, i in st.get("remove", [])}
        seen_tgt = {}
        for h in info.header_images:
            label = f"{os.path.basename(h.part)} — {h.name}" + (f" ({os.path.basename(h.target)})" if h.target else
                                                                 " (شكل / إطار)")
            it = QListWidgetItem(label)
            it.setData(Qt.UserRole, (h.part, h.index))
            it.setFlags(it.flags() | Qt.ItemIsUserCheckable)
            it.setCheckState(Qt.Unchecked if (h.part, h.index) in removed else Qt.Checked)
            if h.target and os.path.splitext(h.target)[1].lower() in (".png", ".jpg", ".jpeg", ".gif", ".bmp"):
                f = seen_tgt.get(h.target) or RT.extract_media(path, h.target, tmp)
                seen_tgt[h.target] = f
                if f:
                    it.setIcon(QIcon(QPixmap(f)))
            self.img_list.addItem(it)
        self.cover_lbl.setText(f"صورة الغلاف: {st.get('cover') or 'بدون تغيير'}")
        self.offset.setValue(float(st.get("offset", 1)))

    def _add_mapping(self):
        info = getattr(self, "_tpl_info", None)
        if not info:
            return
        t, ok = QInputDialog.getItem(self, "نص من القالب", "اختر النص:", info.texts, 0, False)
        if ok and t:
            r = self.map_t.rowCount()
            self.map_t.insertRow(r)
            self.map_t.setItem(r, 0, QTableWidgetItem(t))
            self.map_t.setItem(r, 1, QTableWidgetItem(""))

    def _pick_cover(self):
        path, _ = QFileDialog.getOpenFileName(self, "صورة الغلاف", "", "Images (*.png *.jpg *.jpeg)")
        if path:
            self._tpl_settings()["cover"] = path
            self.cover_lbl.setText(f"صورة الغلاف: {path}")
            self.dirty()

    def _collect_template(self):
        st = self._tpl_settings()
        st["mapping"] = [[self.map_t.item(r, 0).text() if self.map_t.item(r, 0) else "",
                          self.map_t.item(r, 1).text() if self.map_t.item(r, 1) else ""]
                         for r in range(self.map_t.rowCount())]
        st["remove"] = [list(self.img_list.item(i).data(Qt.UserRole)) for i in range(self.img_list.count())
                        if self.img_list.item(i).checkState() != Qt.Checked]
        st["offset"] = int(self.offset.value())
        return st

    def _report_template(self):
        from ..core import report_content as RC, report_template as RT
        st = self._collect_template()
        if not st.get("path") or not os.path.exists(st["path"]):
            QMessageBox.warning(self, "تنبيه", "اختر قالب Word أولاً.")
            return
        p = self.project
        out, _ = QFileDialog.getSaveFileName(self, "حفظ التقرير", f"{p.info.doc_no or 'FG_Mapping'}_Report.docx",
                                             "Word (*.docx)")
        if not out:
            return
        imgs = p.d3d_settings.get("images", []) if self.c_imgs.isChecked() else []
        pd = QProgressDialog("جاري إنشاء التقرير على القالب (قد يستغرق دقيقة لحساب أرقام الصفحات)...", None, 0, 100,
                             self)
        pd.setWindowModality(Qt.WindowModal)
        pd.setMinimumDuration(0)
        pd.setValue(5)
        QApplication.processEvents()
        try:
            opt = RT.TemplateOptions(mapping=[tuple(m) for m in st["mapping"] if m[0]],
                                     remove_header_images=[tuple(x) for x in st["remove"]],
                                     cover_image=st.get("cover", ""), page_offset=st["offset"])
            r = RT.build(st["path"], RC.blocks(p, imgs, self.c_screen.isChecked()), out, opt,
                         progress=lambda v: (pd.setValue(v), QApplication.processEvents()))
        except PermissionError:
            pd.close()
            QMessageBox.critical(self, "خطأ", "الملف مفتوح في برنامج آخر — أغلقه وحاول مرة أخرى.")
            return
        except Exception as e:  # noqa: BLE001
            pd.close()
            QMessageBox.critical(self, "خطأ", str(e))
            return
        pd.close()
        self.dirty()
        msg = (f"تم: {r['headings']} عنوان، {r['figures']} شكل، {r['tables']} جدول.\n"
               + ("أرقام صفحات الفهرس محسوبة." if r.get("pages_resolved") else
                  "أرقام صفحات الفهرس: افتح الملف في Word واضغط تحديث الحقول (F9) — LibreOffice غير مثبت."))
        if QMessageBox.question(self, "تم", f"{out}\n\n{msg}\n\nفتح الملف؟") == QMessageBox.Yes:
            QDesktopServices.openUrl(QUrl.fromLocalFile(out))

    def refresh(self):
        self._load_template()
        p = self.project
        items = []

        def add(ok, txt):
            items.append(f"<li style='color:{'#2e933c' if ok else '#b35c00'}'>{'✔' if ok else '⚠'} {txt}</li>")
        miss = [k for k, _, _ in R.REQUIRED_INPUTS
                if not p.info.inputs_available.get(k)]
        add(not miss, f"المدخلات EGPC §9.1: {12 - len(miss)}/12 متوفرة")
        add(bool(p.zones), f"مناطق الـ Mapping: {len(p.zones)}")
        add(all(e.zone_id for e in p.equipment) and bool(p.equipment), f"المعدات: {len(p.equipment)} (كلها مرتبطة بمنطقة؟)")
        add(bool(p.detectors), f"الكواشف: {len(p.detectors)}")
        need = 0
        for z in p.zones:
            zr = rank_zone(p, z)
            for hz in HAZARDS:
                if zr[hz].grade == "N/A":
                    continue
                need += 1
                has_d3 = any(x.zone_id == z.id and x.hazard == hz for x in p.d3d_results)
                add(has_d3, f"{z.name} / {HAZARD_AR[hz]}: الدرجة {zr[hz].grade} — "
                            + ("نتائج Detect3D مستوردة" if has_d3 else "لا توجد نتائج Detect3D بعد (سيُستخدم المحرك الداخلي فقط)"))
        add(bool(p.info.prepared_by), "اسم المُعد")
        self.chk.setHtml("<div dir='rtl'><ul>" + "".join(items) + "</ul></div>")

    def _report(self):
        p = self.project
        path, _ = QFileDialog.getSaveFileName(self, "حفظ التقرير", f"{p.info.doc_no or 'FG_Mapping'}_Report.docx",
                                              "Word (*.docx)")
        if not path:
            return
        pd = QProgressDialog("جاري إنشاء التقرير وخرائط التغطية...", None, 0, 100, self)
        pd.setWindowModality(Qt.WindowModal)
        pd.setMinimumDuration(0)

        def prog(v):
            pd.setValue(v)
            QApplication.processEvents()
        try:
            imgs = p.d3d_settings.get("images", []) if self.c_imgs.isChecked() else []
            build_report(p, path, self.c_maps.isChecked(), imgs, prog)
        except PermissionError:
            pd.close()
            QMessageBox.critical(self, "خطأ", "الملف مفتوح في برنامج آخر — أغلقه وحاول مرة أخرى.")
            return
        pd.close()
        if QMessageBox.question(self, "تم", f"تم إنشاء التقرير:\n{path}\n\nفتح الملف؟") == QMessageBox.Yes:
            QDesktopServices.openUrl(QUrl.fromLocalFile(path))

    def _xlsx(self):
        path, _ = QFileDialog.getSaveFileName(self, "سجل Excel", "FG_Mapping_Register.xlsx", "Excel (*.xlsx)")
        if path:
            export_register_xlsx(self.project, path)
            QMessageBox.information(self, "تم", path)
