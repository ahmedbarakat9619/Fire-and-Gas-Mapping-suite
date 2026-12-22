"""Step 3: CAD drawing -> local frame (and, in later tabs, piping, leak sources and the 3D model)."""
from __future__ import annotations

import os

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (QApplication, QCheckBox, QComboBox, QDialog, QDialogButtonBox, QDoubleSpinBox, QFileDialog, QFormLayout, QGridLayout,
                               QGroupBox, QHBoxLayout, QLabel, QListWidget, QListWidgetItem, QMessageBox, QPushButton,
                               QTabWidget, QVBoxLayout, QWidget)
from matplotlib.backends.backend_qtagg import FigureCanvasQTAgg, NavigationToolbar2QT
from matplotlib.figure import Figure
from matplotlib.widgets import RectangleSelector

from ..core import cad as C
from ..core import fluids as FL
from ..core import refdata as R
from ..core import model3d as M3
from ..core.model import Fitting, LeakSource, PipeRun
from . import helptext as H
from .base import Page
from .widgets import Col, DataTable


class ProcessDialog(QDialog):
    """Process data needed once to turn the drawing into equipment, leak sources and zones."""

    def __init__(self, parent, project):
        super().__init__(parent)
        self.setWindowTitle("بيانات العملية للتحليل التلقائي")
        f = QFormLayout(self)
        f.addRow(QLabel("هذه البيانات تُستخدم لإنشاء المعدات (لتصنيف الخطورة) ومصادر التسريب وارتفاع منطقة الغاز. "
                        "يمكنك تعديل كل شيء بعد ذلك."))
        self.fluid = QComboBox()
        for n in FL.names(project):
            self.fluid.addItem(n)
        cur = next((e.fluid for e in project.equipment if e.fluid), "Natural gas")
        self.fluid.setCurrentIndex(max(self.fluid.findText(cur), 0))
        f.addRow("المائع", self.fluid)
        hb = QHBoxLayout()
        self.pres = QDoubleSpinBox()
        self.pres.setRange(0, 2000)
        self.pres.setValue(10)
        self.punit = QComboBox()
        self.punit.addItem("bar(g)", "barg")
        self.punit.addItem("psig", "psig")
        hb.addWidget(self.pres)
        hb.addWidget(self.punit)
        f.addRow("ضغط التشغيل", hb)
        self.temp = QDoubleSpinBox()
        self.temp.setRange(-200, 600)
        self.temp.setValue(30)
        self.temp.setSuffix(" °C")
        f.addRow("الحرارة", self.temp)
        self.h2s = QDoubleSpinBox()
        self.h2s.setRange(0, 1e6)
        self.h2s.setSuffix(" ppm")
        f.addRow("تركيز H2S", self.h2s)
        self.occ = QComboBox()
        for k, v in R.OCCUPANCY_AR.items():
            self.occ.addItem(v, k)
        self.occ.setCurrentIndex(self.occ.findData("rare" if project.info.manned == "unmanned" else "moderate"))
        f.addRow("التواجد", self.occ)
        self.ign = QComboBox()
        for k, v in R.IGNITION_AR.items():
            self.ign.addItem(v, k)
        self.ign.setCurrentIndex(self.ign.findData("low"))
        f.addRow("احتمال الاشتعال", self.ign)
        self.cong = QComboBox()
        for k, v in R.CONGESTION_AR.items():
            self.cong.addItem(v, k)
        self.cong.setCurrentIndex(self.cong.findData("low"))
        f.addRow("الحصر / الازدحام", self.cong)
        self.nps = QComboBox()
        for n in ('2"', '3"', '4"', '6"', '8"', '10"', '12"', '16"', '20"', '24"'):
            self.nps.addItem(n)
        self.nps.setCurrentText('4"')
        f.addRow("قطر افتراضي (لو المواسير مرسومة بخط واحد)", self.nps)
        self.zones = QCheckBox("إنشاء منطقة حريق ومنطقة غاز حول شبكة المواسير")
        self.zones.setChecked(True)
        f.addRow(self.zones)
        self.replace = QCheckBox("استبدال المناطق الموجودة")
        self.replace.setChecked(not project.zones)
        f.addRow(self.replace)
        self.confirm = QCheckBox("اعتبار مصادر التسريب المقترحة مؤكدة مبدئياً (راجعها لاحقاً)")
        f.addRow(self.confirm)
        bb = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        bb.button(QDialogButtonBox.Ok).setText("تحليل")
        bb.accepted.connect(self.accept)
        bb.rejected.connect(self.reject)
        f.addRow(bb)

    def data(self):
        from ..core.cad_study import ProcessData
        return ProcessData(fluid=self.fluid.currentText(), pressure=self.pres.value(),
                           pressure_unit=self.punit.currentData(), temp_c=self.temp.value(), h2s_ppm=self.h2s.value(),
                           occupancy=self.occ.currentData(), ignition=self.ign.currentData(),
                           congestion=self.cong.currentData(), single_line_nps=self.nps.currentText(),
                           create_zones=self.zones.isChecked(), replace_zones=self.replace.isChecked(),
                           confirm_leaks=self.confirm.isChecked())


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
        self.tabs.addTab(self._build_piping_tab(), "② المواسير والمحابس")
        self.tabs.addTab(self._build_leak_tab(), "③ مصادر التسريب (تأكيد المهندس)")
        self.tabs.addTab(self._build_model_tab(), "④ النموذج 3D لـ Detect3D")
        self.tabs.currentChanged.connect(lambda _i: self._redraw_overlays())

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
        b_auto = QPushButton("⚡ تحليل الرسمة تلقائياً (مواسير + مصادر تسريب + معدات + مناطق)")
        b_auto.setObjectName("primary")
        b_auto.clicked.connect(self._auto)
        hb3.addWidget(b_auto)
        hb3.addStretch()
        v.addLayout(hb3)
        self.status = QLabel()
        self.status.setWordWrap(True)
        v.addWidget(self.status)
        return w

    # ------------------------------------------------------------------ overlay canvas helper
    def _overlay_canvas(self, parent_layout, click=None):
        fig = Figure(figsize=(7, 6), dpi=90)
        cv = FigureCanvasQTAgg(fig)
        cv.setMinimumHeight(480)
        cv.setLayoutDirection(Qt.LeftToRight)
        tb = NavigationToolbar2QT(cv, self)
        tb.setLayoutDirection(Qt.LeftToRight)
        parent_layout.addWidget(tb)
        parent_layout.addWidget(cv)
        if click:
            cv.mpl_connect("button_press_event", click)
        return fig, cv

    def _draw_overlay(self, fig, cv, show_candidates=True):
        import math
        from matplotlib.patches import Polygon, Rectangle
        fig.clear()
        ax = fig.add_subplot(111)
        from ..core.plotting import add_cad_background
        add_cad_background(ax, self.project)
        for it in M3.build_items(self.project, include_equipment=False):
            if it["shape"] == "cyl":
                (x1, y1, _), (x2, y2, _), r = it["p1"], it["p2"], it["r"]
                L = math.hypot(x2 - x1, y2 - y1) or 1e-9
                nx, ny = -(y2 - y1) / L * r, (x2 - x1) / L * r
                ax.add_patch(Polygon([(x1 + nx, y1 + ny), (x2 + nx, y2 + ny), (x2 - nx, y2 - ny), (x1 - nx, y1 - ny)],
                                     closed=True, fc="#1971c2", ec="#1971c2", alpha=0.45))
            else:
                (a, b, _), (c, d, _) = it["p1"], it["p2"]
                ax.add_patch(Rectangle((a, b), c - a, d - b, fc="#d7263d", ec="#d7263d", alpha=0.55))
        for s in self.project.leak_sources:
            if s.confirmed:
                ax.plot([s.x], [s.y], marker="*", color="#c92a2a", ms=11)
            elif show_candidates:
                ax.plot([s.x], [s.y], marker="o", color="#f08c00", ms=8, mfc="none", mew=1.6)
            ax.annotate(s.tag, (s.x, s.y), (s.x + 0.3, s.y + 0.3), fontsize=7,
                        color="#c92a2a" if s.confirmed else "#b35c00")
        ax.set_aspect("equal")
        ax.grid(True, lw=0.3)
        fig.tight_layout()
        cv.draw_idle()

    def _redraw_overlays(self):
        i = self.tabs.currentIndex()
        if i == 1:
            self._draw_overlay(self.pfig, self.pcv, show_candidates=False)
        elif i == 2:
            self._draw_overlay(self.lfig, self.lcv)
        elif i == 3:
            self._draw_overlay(self.mfig, self.mcv)

    # ------------------------------------------------------------------ tab 2: piping
    def _build_piping_tab(self) -> QWidget:
        w = QWidget()
        v = QVBoxLayout(w)
        note = QLabel("المواسير في المسقط خطين متوازيين بينهما قطر الماسورة الخارجي (جدول NPS) — والمحابس الملحومة تظهر "
                      "كفراغ في الخطين في نفس المكان. المناسيب تُقرأ من نصوص الرسمة (CL EL / B.O.P / T.O.P). "
                      "<b>هذه اقتراحات</b>: راجعها، احذف الخطأ (سور، طريق، بلاطات Supports) وعدّل المناسيب.")
        note.setWordWrap(True)
        v.addWidget(note)
        hb = QHBoxLayout()
        b = QPushButton("🔍 التعرف على المواسير والمحابس من الرسمة")
        b.setObjectName("primary")
        b.clicked.connect(self._recognise)
        hb.addWidget(b)
        self.rec_lbl = QLabel()
        self.rec_lbl.setWordWrap(True)
        hb.addWidget(self.rec_lbl, 1)
        v.addLayout(hb)
        nps = {n: n for n in ['1/2"', '1"', '1-1/2"', '2"', '3"', '4"', '6"', '8"', '10"', '12"', '14"', '16"', '18"',
                              '20"', '24"', '30"', '36"']}
        self.rt = DataTable([
            Col("include", "يدخل؟", "bool", width=50), Col("name", "الاسم", width=110),
            Col("nps", "القطر", "choice", nps, width=70), Col("od", "OD (م)", "float", width=70),
            Col("x1", "X1", "float", width=60), Col("y1", "Y1", "float", width=60), Col("z1", "Z1", "float", width=60),
            Col("x2", "X2", "float", width=60), Col("y2", "Y2", "float", width=60), Col("z2", "Z2", "float", width=60),
            Col("source", "المصدر / المنسوب", width=220),
        ], factory=lambda: PipeRun(name=f"P{len(self.project.pipe_runs) + 1:02d}", source="user"),
            add_label="➕ ماسورة", height=220)
        self.ft = DataTable([
            Col("include", "يدخل؟", "bool", width=50), Col("name", "الاسم", width=130),
            Col("kind", "النوع", "choice", {"valve": "محبس", "fitting": "Fitting", "actuator": "Actuator",
                                           "other": "أخرى"}, width=90),
            Col("x", "X", "float", width=60), Col("y", "Y", "float", width=60), Col("z", "Z", "float", width=60),
            Col("lx", "الطول X", "float", width=65), Col("ly", "العرض Y", "float", width=65),
            Col("lz", "الارتفاع Z", "float", width=65),
        ], factory=lambda: Fitting(name=f"V{len(self.project.fittings) + 1:02d}", kind="other"),
            add_label="➕ محبس / صندوق", height=160)
        for t in (self.rt, self.ft):
            t.changed.connect(lambda: (self.dirty(), self._redraw_overlays()))
        v.addWidget(QLabel("المواسير:"))
        v.addWidget(self.rt)
        v.addWidget(QLabel("المحابس والـ Fittings (صناديق):"))
        v.addWidget(self.ft)
        self.pfig, self.pcv = self._overlay_canvas(v)
        return w

    def _recognise(self):
        from ..core import piping as PP
        st = self._settings()
        if not st.source:
            QMessageBox.warning(self, "تنبيه", "افتح رسمة DXF في التبويب الأول.")
            return
        if self.project.pipe_runs and QMessageBox.question(
                self, "تأكيد", "سيتم استبدال المواسير والمحابس المكتشفة سابقاً (الإضافات اليدوية تبقى). متابعة؟") \
                != QMessageBox.Yes:
            return
        QApplication.setOverrideCursor(Qt.WaitCursor)
        try:
            rec = PP.recognise(self.doc or C.read(st.source), st)
            info = M3.from_recognition(self.project, rec)
        except Exception as e:  # noqa: BLE001
            QApplication.restoreOverrideCursor()
            QMessageBox.critical(self, "خطأ", str(e))
            return
        QApplication.restoreOverrideCursor()
        self._candidates = info["leak_candidates"]
        self.rec_lbl.setText(f"✔ {info['runs']} ماسورة، {info['fittings']} محبس/Fitting، مناسيب من النص: "
                             f"{info['elevations']} — المنسوب الافتراضي للباقي {info['default_z']:g} م. "
                             f"مقترح {len(self._candidates)} مصدر تسريب (التبويب ③).")
        self.dirty()
        self.rt.bind(self.project.pipe_runs)
        self.ft.bind(self.project.fittings)
        self._redraw_overlays()

    # ------------------------------------------------------------------ tab 3: leak sources
    def _build_leak_tab(self) -> QWidget:
        w = QWidget()
        v = QVBoxLayout(w)
        note = QLabel("<b>لا يتم تصنيف الفلانشات تلقائياً من الرموز</b> (في رسومات حقيقية كانت رموز الفلانشات هي Pipe "
                      "Supports، والمحابس ملحومة). البرنامج يقترح (دائرة برتقالية = غير مؤكد) وأنت تؤكد ★ أو ترفض أو "
                      "تضيف. انقر على الخريطة: بجانب مقترح ← تبديل التأكيد، في مكان فارغ ← إضافة مصدر جديد.")
        note.setWordWrap(True)
        v.addWidget(note)
        hb = QHBoxLayout()
        b = QPushButton("💡 إضافة المصادر المقترحة (غير مؤكدة)")
        b.clicked.connect(self._add_candidates)
        b2 = QPushButton("🗑 حذف كل غير المؤكد")
        b2.clicked.connect(self._drop_unconfirmed)
        b3 = QPushButton("✔ تأكيد الكل")
        b3.clicked.connect(self._confirm_all)
        hb.addWidget(b)
        hb.addWidget(b2)
        hb.addWidget(b3)
        hb.addStretch()
        v.addLayout(hb)
        self.lt = DataTable([
            Col("confirmed", "مؤكد؟", "bool", width=55), Col("tag", "Tag", width=70),
            Col("kind", "النوع", "choice", {"flange": "فلانشة", "small_bore": "توصيلة صغيرة", "closure": "غطاء",
                                           "seal": "مانع تسريب", "valve": "محبس", "vent": "فنت", "drain": "درين", "instrument": "أجهزة", "other": "أخرى"}, width=110),
            Col("description", "الوصف", width=220), Col("x", "X", "float", width=60), Col("y", "Y", "float", width=60),
            Col("z", "Z", "float", width=60),
            Col("fluid", "المائع", "choice", lambda: {n: n for n in FL.names(self.project)}, width=100),
        ], factory=lambda: LeakSource(tag=f"L-{len(self.project.leak_sources) + 1:02d}"), add_label="➕ مصدر",
            height=220)
        self.lt.changed.connect(lambda: (self.dirty(), self._redraw_overlays()))
        v.addWidget(self.lt)
        self.lfig, self.lcv = self._overlay_canvas(v, self._leak_click)
        return w

    def _default_fluid(self):
        return self.project.equipment[0].fluid if self.project.equipment else ""

    def _default_z(self):
        zs = [r.z1 for r in self.project.pipe_runs if r.include]
        return round(sum(zs) / len(zs), 3) if zs else 1.0

    def _add_candidates(self):
        c = getattr(self, "_candidates", None)
        if not c:
            QMessageBox.information(self, "اقتراح", "شغّل التعرف على المواسير أولاً (التبويب ②).")
            return
        n = M3.add_leak_proposals(self.project, c, self._default_z(), self._default_fluid())
        self.dirty()
        self.lt.bind(self.project.leak_sources)
        self._redraw_overlays()
        QMessageBox.information(self, "اقتراح", f"تمت إضافة {n} مصدر غير مؤكد — راجع وأكّد.")

    def _confirm_all(self):
        for x in self.project.leak_sources:
            x.confirmed = True
        self.dirty()
        self.lt.bind(self.project.leak_sources)
        self._redraw_overlays()

    def _drop_unconfirmed(self):
        self.project.leak_sources[:] = [s for s in self.project.leak_sources if s.confirmed]
        self.dirty()
        self.lt.bind(self.project.leak_sources)
        self._redraw_overlays()

    def _leak_click(self, ev):
        import math
        if ev.inaxes is None or ev.button != 1:
            return
        tb = getattr(self.lcv, "toolbar", None)
        if tb is not None and tb.mode:  # zoom / pan active
            return
        near = min(self.project.leak_sources, key=lambda s: math.hypot(s.x - ev.xdata, s.y - ev.ydata), default=None)
        if near and math.hypot(near.x - ev.xdata, near.y - ev.ydata) < 0.4:
            near.confirmed = not near.confirmed
        else:
            self.project.leak_sources.append(LeakSource(tag=f"L-{len(self.project.leak_sources) + 1:02d}",
                                                        x=round(ev.xdata, 2), y=round(ev.ydata, 2), z=self._default_z(),
                                                        fluid=self._default_fluid()))
        self.dirty()
        self.lt.bind(self.project.leak_sources)
        self._redraw_overlays()

    # ------------------------------------------------------------------ tab 4: 3D model
    def _build_model_tab(self) -> QWidget:
        w = QWidget()
        v = QVBoxLayout(w)
        note = QLabel("المواسير ← اسطوانات (3DFACE)، والمحابس والمعدات والعوائق ← صناديق. يُراجع الملف ولا يُقبل إلا بصفر "
                      "أخطاء. لو Detect3D لا يقبل DXF: افتحه في AutoCAD واحفظه SAVEAS ← AutoCAD 2013 DWG ثم استورده "
                      "كـ Obstructions. جدول Box Point 1/2 لمن يفضل أداة CAD Creation في Detect3D (اسطوانتها رأسية فقط، "
                      "لذلك المواسير الأفقية صناديق).")
        note.setWordWrap(True)
        v.addWidget(note)
        hb = QHBoxLayout()
        for txt, fn in (("🧊 تصدير النموذج 3D DXF", self._export_3d), ("📊 جدول Box Point 1 / Point 2 (Excel)",
                                                                     self._export_boxes),
                        ("🖼 صورة المطابقة (Overlay PNG)", self._export_overlay)):
            b = QPushButton(txt)
            b.clicked.connect(fn)
            hb.addWidget(b)
        hb.addStretch()
        v.addLayout(hb)
        self.m_lbl = QLabel()
        v.addWidget(self.m_lbl)
        self.mfig, self.mcv = self._overlay_canvas(v)
        return w

    def _export_3d(self):
        path, _ = QFileDialog.getSaveFileName(self, "3D DXF", "Model_3D_Detect3D.dxf", "DXF (*.dxf)")
        if path:
            try:
                r = M3.write_3d_dxf(self.project, path)
            except Exception as e:  # noqa: BLE001
                QMessageBox.critical(self, "خطأ", str(e))
                return
            self.m_lbl.setText(f"✔ {path}: {r['items']} عنصر، {r['faces']} وجه — audit: 0 أخطاء.")

    def _export_boxes(self):
        path, _ = QFileDialog.getSaveFileName(self, "Box table", "CAD_Creation_items.xlsx", "Excel (*.xlsx)")
        if path:
            M3.write_box_table(self.project, path)
            self.m_lbl.setText(f"✔ {path}")

    def _export_overlay(self):
        path, _ = QFileDialog.getSaveFileName(self, "Overlay PNG", "model_check.png", "PNG (*.png)")
        if path:
            M3.overlay_png(self.project, path)
            self.m_lbl.setText(f"✔ {path}")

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
            idx = C.get_index(path)  # read + flatten ONCE; every later view uses the cached arrays
            doc, info = idx.doc, idx.info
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
        """Debounced: typing in a field restarts a short timer, the redraw happens once typing stops."""
        if getattr(self, "_loading", False):
            return
        if not hasattr(self, "_timer"):
            from PySide6.QtCore import QTimer
            self._timer = QTimer(self)
            self._timer.setSingleShot(True)
            self._timer.timeout.connect(self._changed_now)
        self._timer.start(400)

    def _changed_now(self):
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
        if not self.project.pipe_runs and QMessageBox.question(
                self, "التحليل التلقائي", "هل تريد تحليل الرسمة الآن لاستخراج المواسير ومصادر التسريب والمعدات "
                                         "والمناطق تلقائياً؟") == QMessageBox.Yes:
            self._auto()

    def _auto(self):
        from ..core import cad_study as CS
        st = self._settings()
        if not st.source or not os.path.exists(st.source):
            QMessageBox.warning(self, "تنبيه", "افتح رسمة DXF أولاً.")
            return
        self.project.cad = st.to_dict()
        if self.info and st.window:
            ex = (self.info.extmin[0], self.info.extmin[1], self.info.extmax[0], self.info.extmax[1])
            full = all(abs(a - b) <= 1e-6 * max(1.0, abs(b)) + 1e-6 for a, b in zip(st.window, ex))
            if full and QMessageBox.question(
                    self, "حدود الموقع", "حدود الموقع = الرسمة كلها. لو الملف فيه أكثر من رسمة أو جداول/إطار، حدد "
                                         "الموقع أولاً بزر «حدد الموقع بالسحب».\n\nمتابعة التحليل على الرسمة كلها؟") \
                    != QMessageBox.Yes:
                return
        dlg = ProcessDialog(self, self.project)
        if dlg.exec() != QDialog.Accepted:
            return
        QApplication.setOverrideCursor(Qt.WaitCursor)
        try:
            r = CS.auto_from_cad(self.project, dlg.data())
        except Exception as e:  # noqa: BLE001
            QApplication.restoreOverrideCursor()
            QMessageBox.critical(self, "خطأ في التحليل", str(e))
            return
        QApplication.restoreOverrideCursor()
        self.dirty()
        self.rt.bind(self.project.pipe_runs)
        self.ft.bind(self.project.fittings)
        self.lt.bind(self.project.leak_sources)
        self._draw()
        lines = [f"المواسير: {r.runs} (+ {r.runs_excluded} مستبعدة مشكوك فيها: سور/طريق — راجعها في التبويب ②)",
                 f"المحابس / Fittings: {r.fittings}",
                 f"مصادر تسريب مقترحة: {r.leaks} — " + ("مؤكدة مبدئياً" if dlg.confirm.isChecked() else
                                                        "غير مؤكدة: أكّدها في التبويب ③"),
                 f"معدات (لتصنيف الخطورة): {r.equipment}",
                 f"مناطق: {'، '.join(r.zones) if r.zones else 'لم تُنشأ'}"]
        if r.single_line:
            lines.append("⚠ المواسير مرسومة بخط واحد: تم استخدام القطر الافتراضي — راجع الأقطار والمناسيب.")
        lines += [f"• {n}" for n in r.notes]
        self.status.setText("✔ " + " | ".join(lines[:5]))
        self.status.setStyleSheet("color:#2e933c;")
        if QMessageBox.question(self, "نتيجة التحليل", "\n".join(lines) +
                                "\n\nالانتقال لتبويب مصادر التسريب لتأكيدها؟") == QMessageBox.Yes:
            self.tabs.setCurrentIndex(2)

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
                QApplication.setOverrideCursor(Qt.WaitCursor)
                idx = C.get_index(st.source)
                self.doc, self.info = idx.doc, idx.info
                self._src = st.source
            except Exception:  # noqa: BLE001
                self.doc = self.info = None
            finally:
                QApplication.restoreOverrideCursor()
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
        self.rt.bind(self.project.pipe_runs)
        self.ft.bind(self.project.fittings)
        self.lt.bind(self.project.leak_sources)
        self._redraw_overlays()

    def _draw(self):
        self.ax.clear()
        self.ax2.clear()
        st = self._settings() if self.doc else None
        if self.doc is None or st is None:
            self.ax.text(0.5, 0.5, "افتح رسمة DXF", ha="center", transform=self.ax.transAxes)
            self.canvas.draw_idle()
            return
        from ..core.plotting import add_lines
        idx = C.get_index(st.source)
        add_lines(self.ax, idx.polylines(st.skip_layers, None, None, limit=60000), "#495057", 0.3)
        self.ax.autoscale_view()
        if st.window:
            x0, y0, x1, y1 = st.window
            self.ax.plot([x0, x1, x1, x0, x0], [y0, y0, y1, y1, y0], color="#e8590c", lw=1.5, ls="--")
        self.ax.plot([st.origin_x], [st.origin_y], marker="+", color="#d7263d", ms=16, mew=2)
        self.ax.set_aspect("equal")
        self.ax.set_title("Drawing (drawing units)", fontsize=9)
        add_lines(self.ax2, idx.polylines(st.skip_layers, st.window, st.transform()), "#212529", 0.4)
        self.ax2.autoscale_view()
        for z in self.project.zones:
            self.ax2.plot([z.x0, z.x1, z.x1, z.x0, z.x0], [z.y0, z.y0, z.y1, z.y1, z.y0], color="#2e933c", ls="--", lw=1)
        self.ax2.plot([0], [0], marker="+", color="#d7263d", ms=14, mew=2)
        self.ax2.set_aspect("equal")
        self.ax2.grid(True, lw=0.3)
        self.ax2.set_title("Local frame (m) - origin (0,0)", fontsize=9)
        self.fig.tight_layout()
        self.canvas.draw_idle()
