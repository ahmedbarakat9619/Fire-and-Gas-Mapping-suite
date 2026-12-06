"""Step 3: CAD drawing -> local frame (and, in later tabs, piping, leak sources and the 3D model)."""
from __future__ import annotations

import os

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (QApplication, QComboBox, QDoubleSpinBox, QFileDialog, QFormLayout, QGridLayout,
                               QGroupBox, QHBoxLayout, QLabel, QListWidget, QListWidgetItem, QMessageBox, QPushButton,
                               QTabWidget, QVBoxLayout, QWidget)
from matplotlib.backends.backend_qtagg import FigureCanvasQTAgg, NavigationToolbar2QT
from matplotlib.figure import Figure
from matplotlib.widgets import RectangleSelector

from ..core import cad as C
from . import helptext as H
from .base import Page


class CadPage(Page):
    title = "3. الرسمة CAD ← نموذج جاهز لـ Detect3D"
    ref = "EGPC §9.1 (Plot plan، نموذج 3D) ؛ ISA §5.1-5.2 ؛ خطوات A-D من مسار العمل"
    help_html = H.CAD

    def build(self):
        self.doc = None
        self.info = None
        self.mode = None  # None | "origin"
        self.tabs = QTabWidget()
        self.body.addWidget(self.tabs)
        self.tabs.addTab(self._build_drawing_tab(), "① الرسمة: الحدود ونقطة الأصل والوحدات")

    # ------------------------------------------------------------------ tab 1: drawing
    def _build_drawing_tab(self) -> QWidget:
        w = QWidget()
        v = QVBoxLayout(w)
        hb = QHBoxLayout()
        b = QPushButton("📂 فتح رسمة DXF")
        b.setObjectName("primary")
        b.clicked.connect(self._open)
        hb.addWidget(b)
        self.src = QLabel("لم يتم تحميل رسمة. (ملفات DWG: احفظها من AutoCAD بصيغة DXF أولاً — SAVEAS ← AutoCAD 2018 DXF)")
        self.src.setWordWrap(True)
        hb.addWidget(self.src, 1)
        v.addLayout(hb)

        top = QHBoxLayout()
        g = QGroupBox("الإعدادات")
        f = QFormLayout(g)
        self.units = QComboBox()
        for u, lbl in (("mm", "ملليمتر mm"), ("m", "متر m"), ("cm", "سنتيمتر cm"), ("ft", "قدم ft"), ("in", "بوصة in")):
            self.units.addItem(lbl, u)
        self.units.currentIndexChanged.connect(self._changed)
        f.addRow("وحدات الرسمة", self.units)
        self.units_why = QLabel()
        self.units_why.setWordWrap(True)
        f.addRow(self.units_why)
        self.win = {}
        grid = QGridLayout()
        for i, k in enumerate(("x0", "y0", "x1", "y1")):
            s = QDoubleSpinBox()
            s.setRange(-1e9, 1e9)
            s.setDecimals(1)
            s.valueChanged.connect(self._changed)
            self.win[k] = s
            grid.addWidget(QLabel(k.upper()), i // 2, (i % 2) * 2)
            grid.addWidget(s, i // 2, (i % 2) * 2 + 1)
        f.addRow("حدود الموقع (بوحدات الرسمة)", QWidget())
        f.addRow(grid)
        self.org = {}
        for k, lbl in (("origin_x", "نقطة الأصل X"), ("origin_y", "نقطة الأصل Y"), ("rot_deg", "دوران الرسمة (°)")):
            s = QDoubleSpinBox()
            s.setRange(-1e9, 1e9)
            s.setDecimals(3)
            s.valueChanged.connect(self._changed)
            self.org[k] = s
            f.addRow(lbl, s)
        hb2 = QHBoxLayout()
        b_win = QPushButton("⬚ حدد الموقع بالسحب على الرسمة")
        b_win.setCheckable(True)
        b_win.toggled.connect(self._toggle_window)
        self.b_win = b_win
        b_org = QPushButton("⊕ اختر نقطة الأصل بالنقر")
        b_org.setCheckable(True)
        b_org.toggled.connect(lambda on: setattr(self, "mode", "origin" if on else None))
        self.b_org = b_org
        hb2.addWidget(b_win)
        hb2.addWidget(b_org)
        f.addRow(hb2)
        top.addWidget(g, 1)
        g2 = QGroupBox("الطبقات (أزل علامة الطبقات التي لا تريدها: نصوص، أبعاد، رسومات قديمة...)")
        v2 = QVBoxLayout(g2)
        self.layers = QListWidget()
        self.layers.itemChanged.connect(self._changed)
        v2.addWidget(self.layers)
        top.addWidget(g2, 1)
        v.addLayout(top)

        self.fig = Figure(figsize=(8, 6), dpi=90)
        self.canvas = FigureCanvasQTAgg(self.fig)
        self.canvas.setMinimumHeight(520)
        self.canvas.setLayoutDirection(Qt.LeftToRight)
        self.canvas.mpl_connect("button_press_event", self._click)
        tb = NavigationToolbar2QT(self.canvas, w)
        tb.setLayoutDirection(Qt.LeftToRight)
        v.addWidget(tb)
        v.addWidget(self.canvas)
        self.ax = self.fig.add_subplot(121)
        self.ax2 = self.fig.add_subplot(122)
        self.sel = None

        hb3 = QHBoxLayout()
        b_apply = QPushButton("✔ اعتماد الإعدادات للدراسة")
        b_apply.setObjectName("accent")
        b_apply.clicked.connect(self._apply)
        b_out = QPushButton("💾 تصدير DXF نظيف بالإحداثيات المحلية (للـ Detect3D)")
        b_out.clicked.connect(self._export)
        hb3.addWidget(b_apply)
        hb3.addWidget(b_out)
        hb3.addStretch()
        v.addLayout(hb3)
        self.status = QLabel()
        self.status.setWordWrap(True)
        v.addWidget(self.status)
        return w

    # ------------------------------------------------------------------ actions
    def _settings(self) -> C.CadSettings:
        st = C.CadSettings.from_dict(self.project.cad)
        st.units = self.units.currentData()
        x0, y0, x1, y1 = (self.win[k].value() for k in ("x0", "y0", "x1", "y1"))
        st.window = [x0, y0, x1, y1] if (x1 - x0) and (y1 - y0) else []
        st.origin_x, st.origin_y, st.rot_deg = (self.org[k].value() for k in ("origin_x", "origin_y", "rot_deg"))
        st.skip_layers = [self.layers.item(i).data(Qt.UserRole) for i in range(self.layers.count())
                          if self.layers.item(i).checkState() != Qt.Checked]
        return st

    def _open(self):
        path, _ = QFileDialog.getOpenFileName(self, "رسمة DXF", "", "DXF (*.dxf);;DWG (*.dwg)")
        if not path:
            return
        try:
            QApplication.setOverrideCursor(Qt.WaitCursor)
            doc = C.read(path)
            info = C.inspect(doc)
        except Exception as e:  # noqa: BLE001
            QApplication.restoreOverrideCursor()
            QMessageBox.critical(self, "تعذر فتح الرسمة", str(e))
            return
        QApplication.restoreOverrideCursor()
        st = C.CadSettings(source=path, units=info.suggested_units,
                           window=[info.extmin[0], info.extmin[1], info.extmax[0], info.extmax[1]],
                           origin_x=info.extmin[0], origin_y=info.extmin[1],
                           skip_layers=[l for l in info.layers if l.lower() in ("defpoints",)])
        self.project.cad = st.to_dict()
        self.doc, self.info = doc, info
        self.dirty()
        self.refresh()

    def _toggle_window(self, on):
        if on:
            self.b_org.setChecked(False)
            self.sel = RectangleSelector(self.ax, self._on_select, useblit=False, interactive=False,
                                         button=[1], minspanx=5, minspany=5, spancoords="pixels")
        elif self.sel:
            self.sel.set_active(False)
            self.sel = None

    def _on_select(self, e1, e2):
        for k, v_ in zip(("x0", "y0", "x1", "y1"), (min(e1.xdata, e2.xdata), min(e1.ydata, e2.ydata),
                                                    max(e1.xdata, e2.xdata), max(e1.ydata, e2.ydata))):
            self.win[k].blockSignals(True)
            self.win[k].setValue(v_)
            self.win[k].blockSignals(False)
        self.b_win.setChecked(False)
        self._changed()

    def _click(self, ev):
        if self.mode != "origin" or ev.inaxes is not self.ax or ev.button != 1:
            return
        for k, v_ in (("origin_x", ev.xdata), ("origin_y", ev.ydata)):
            self.org[k].blockSignals(True)
            self.org[k].setValue(round(v_, 1))
            self.org[k].blockSignals(False)
        self.b_org.setChecked(False)
        self._changed()

    def _changed(self, *_):
        if getattr(self, "_loading", False):
            return
        self.project.cad = {**self.project.cad, **self._settings().to_dict()}
        self.dirty()
        self._draw()

    def _apply(self):
        st = self._settings()
        self.project.cad = st.to_dict()
        self.dirty()
        self.status.setText("✔ تم اعتماد الإعدادات: كل الإحداثيات في الدراسة بالمتر من نقطة الأصل المختارة، "
                            "وكل التصدير لـ CAD يرجع لإحداثيات الرسمة الأصلية.")
        self.status.setStyleSheet("color:#2e933c;")

    def _export(self):
        st = self._settings()
        if not st.source or not os.path.exists(st.source):
            QMessageBox.warning(self, "تنبيه", "افتح رسمة DXF أولاً.")
            return
        path, _ = QFileDialog.getSaveFileName(self, "DXF محلي", os.path.splitext(os.path.basename(st.source))[0]
                                              + "_Detect3D_local.dxf", "DXF (*.dxf)")
        if not path:
            return
        try:
            QApplication.setOverrideCursor(Qt.WaitCursor)
            stats = C.clean_to_local(self.doc or C.read(st.source), st, path, C.project_overlays(self.project))
        except Exception as e:  # noqa: BLE001
            QApplication.restoreOverrideCursor()
            QMessageBox.critical(self, "خطأ", str(e))
            return
        QApplication.restoreOverrideCursor()
        st.local_dxf = path
        self.project.cad = st.to_dict()
        self.dirty()
        QMessageBox.information(self, "تم", f"تم حفظ {path}\n\nعناصر: {stats['kept']} — مراجعة الملف (audit): "
                                f"{stats['audit_errors']} أخطاء / {stats['audit_fixes']} إصلاحات.\n\n"
                                "لو Detect3D لا يقبل DXF: افتحه في AutoCAD واحفظه SAVEAS ← AutoCAD 2013 DWG.")

    # ------------------------------------------------------------------ view
    def refresh(self):
        st = C.CadSettings.from_dict(self.project.cad)
        self._loading = True
        if st.source and os.path.exists(st.source) and (self.doc is None or self.info is None or
                                                         getattr(self, "_src", "") != st.source):
            try:
                self.doc = C.read(st.source)
                self.info = C.inspect(self.doc)
                self._src = st.source
            except Exception:  # noqa: BLE001
                self.doc = self.info = None
        if not st.source:
            self.doc = self.info = None
        self.src.setText(st.source or "لم يتم تحميل رسمة. (ملفات DWG: احفظها من AutoCAD بصيغة DXF أولاً)")
        self.units.setCurrentIndex(max(self.units.findData(st.units), 0))
        if self.info:
            self.units_why.setText(f"المعلن في الملف ($INSUNITS): {self.info.insunits} — المقترح: "
                                   f"{self.info.suggested_units}. {self.info.units_reason}")
        w = st.window or [0, 0, 0, 0]
        for k, v_ in zip(("x0", "y0", "x1", "y1"), w):
            self.win[k].setValue(v_)
        for k in ("origin_x", "origin_y", "rot_deg"):
            self.org[k].setValue(getattr(st, k))
        self.layers.clear()
        if self.info:
            for lay, n in sorted(self.info.layers.items(), key=lambda t: -t[1]):
                it = QListWidgetItem(f"{lay}  ({n})")
                it.setData(Qt.UserRole, lay)
                it.setFlags(it.flags() | Qt.ItemIsUserCheckable)
                it.setCheckState(Qt.Unchecked if lay in st.skip_layers else Qt.Checked)
                self.layers.addItem(it)
        self._loading = False
        self._draw()

    def _draw(self):
        self.ax.clear()
        self.ax2.clear()
        st = self._settings() if self.doc else None
        if self.doc is None or st is None:
            self.ax.text(0.5, 0.5, "افتح رسمة DXF", ha="center", transform=self.ax.transAxes)
            self.canvas.draw_idle()
            return
        ents = list(C.geometry_entities(self.doc, st.skip_layers))
        for lay, pts in C.segments(ents)[:20000]:
            xs, ys = zip(*pts)
            self.ax.plot(xs, ys, lw=0.3, color="#495057")
        if st.window:
            x0, y0, x1, y1 = st.window
            self.ax.plot([x0, x1, x1, x0, x0], [y0, y0, y1, y1, y0], color="#e8590c", lw=1.5, ls="--")
        self.ax.plot([st.origin_x], [st.origin_y], marker="+", color="#d7263d", ms=16, mew=2)
        self.ax.set_aspect("equal")
        self.ax.set_title("Drawing (drawing units)", fontsize=9)
        tf = st.transform()
        inwin = [e for e in ents if C.entity_in_window(e, st.window)]
        for lay, pts in C.segments(inwin, tf):
            xs, ys = zip(*pts)
            self.ax2.plot(xs, ys, lw=0.4, color="#212529")
        for z in self.project.zones:
            self.ax2.plot([z.x0, z.x1, z.x1, z.x0, z.x0], [z.y0, z.y0, z.y1, z.y1, z.y0], color="#2e933c", ls="--", lw=1)
        self.ax2.plot([0], [0], marker="+", color="#d7263d", ms=14, mew=2)
        self.ax2.set_aspect("equal")
        self.ax2.grid(True, lw=0.3)
        self.ax2.set_title("Local frame (m) - origin (0,0)", fontsize=9)
        self.fig.tight_layout()
        self.canvas.draw_idle()
