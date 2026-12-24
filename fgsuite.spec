# PyInstaller spec - builds a single portable EXE (no installation required).
# Build:  pyinstaller --noconfirm --clean fgsuite.spec
import sys
from PyInstaller.utils.hooks import collect_data_files

block_cipher = None
datas = [("assets/icon.png", "assets"), ("assets/icon.ico", "assets"), ("fgsuite/core/presets.json", "fgsuite/core")]
datas += collect_data_files("docx")
datas += collect_data_files("ezdxf")  # fonts / resources used by ezdxf  # default.docx / header / footer templates used by python-docx
# python-docx resolves templates as "docx/parts/../templates/..."; on POSIX the docx/parts folder must exist
# inside the bundle for ".." to resolve, so ship a marker file there.
import docx as _docx, os as _os
datas += [(_os.path.join(_os.path.dirname(_docx.__file__), "parts", "__init__.py"), "docx/parts")]

excludes = [
    "PySide6.QtWebEngineCore", "PySide6.QtWebEngineWidgets", "PySide6.QtWebEngineQuick", "PySide6.Qt3DCore",
    "PySide6.Qt3DRender", "PySide6.QtQuick", "PySide6.QtQml", "PySide6.QtMultimedia", "PySide6.QtPdf",
    "PySide6.QtCharts", "PySide6.QtDataVisualization", "PySide6.QtBluetooth", "PySide6.QtPositioning",
    "PySide6.QtSensors", "PySide6.QtSerialPort", "PySide6.QtTest", "PySide6.QtDesigner", "PySide6.QtSql",
    "tkinter", "matplotlib.backends.backend_tkagg", "IPython", "pytest", "scipy", "pandas",
]

a = Analysis(
    ["run_fgsuite.py"],
    pathex=["."],
    binaries=[],
    datas=datas,
    hiddenimports=["fgsuite.web.server", "fgsuite.web.study", "fgsuite.web.native", "fgsuite.web.app_page", "fgsuite.web.app_js", "fgsuite.web.app_ws", "fgsuite.web.app_layout", "fgsuite.web.app_3d", "fgsuite.core.detector3d", "fgsuite.core.cad_export3d", "fgsuite.core.wind", 'fgsuite.web.app_flow', "fgsuite.web.app_study", "fgsuite.core.applications", "fgsuite.core.placement", "fgsuite.core.integrity", "fgsuite.core.labels", "fgsuite.core.workflow", "fgsuite.web.page_view", "fgsuite.web.page_ar", "fgsuite.web.page_shell", "fgsuite.web.page_simple", "fgsuite.core.shapes", "fgsuite.web.page", "fgsuite.web.page_js", "fgsuite.web.page_3d", "fgsuite.web.page_ui", "fgsuite.web.page_draw", "fgsuite.web.page_ws", "fgsuite.core.occlusion", "fgsuite.core.numbers",
                   "fgsuite.core.tolerances", "fgsuite.core.spatial", "fgsuite.core.geom_ops", "fgsuite.core.trace_ops", "fgsuite.core.cad_select", "fgsuite.core.type_registry", "fgsuite.core.edit_ops", "fgsuite.core.doctor", "fgsuite.web.geo_api", "fgsuite.web.page_core", "fgsuite.web.page_cad", "fgsuite.web.lib_api", "fgsuite.web.page_lib", "fgsuite.core.solids", "fgsuite.core.pipe_data", "fgsuite.core.asset_builders", "fgsuite.core.asset_library", "fgsuite.core.assets", "fgsuite.core.presets", "fgsuite.core.recognise_map", "fgsuite.core.smart", "fgsuite.core.fittings", "fgsuite.web.smart_api", "fgsuite.web.make_api", "fgsuite.web.page_make", "fgsuite.core.group_make", "fgsuite.web.page_smart",
                   "fgsuite.core.cad_convert", "fgsuite.core.progress", "fgsuite.core.isa_check", "fgsuite.core.dwg", "fgsuite.core.outside", "fgsuite.core.surface_graph", "matplotlib.backends.backend_qtagg", "openpyxl.cell._writer", "ezdxf.addons", "ezdxf.recover",
                   "ezdxf.path"],
    excludes=excludes,
    noarchive=False,
    cipher=block_cipher,
)
pyz = PYZ(a.pure, a.zipped_data, cipher=block_cipher)
exe = EXE(
    pyz, a.scripts, a.binaries, a.zipfiles, a.datas, [],
    name="FG_Mapping_Suite",
    debug=False,
    strip=False,
    upx=False,
    runtime_tmpdir=None,
    console=False,
    icon="assets/icon.ico" if sys.platform == "win32" else None,
)
