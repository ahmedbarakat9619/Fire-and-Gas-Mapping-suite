<div dir="rtl">

# أداة DXF ← Detect3D (واجهة ويب محلية)

أداة محلية تأخذ أي رسمة DXF وتُخرج ملفات جاهزة لـ Detect3D: رسمة 2D نظيفة بالإحداثيات المحلية، ونموذج 3D للعوائق، وجدول عناصر CAD Creation، ومصادر التسريب. الأداة عامة لأي مشروع وأي شكل خطوط أو معدات. التعرف على العناصر شبه أوتوماتيكي: الأداة تقترح، والمهندس يراجع ويعدّل قبل التصدير.

## التشغيل

- من الـ EXE: افتح `cmd` في مجلد البرنامج واكتب `FG_Mapping_Suite.exe --web`. يمكن إضافة مسار رسمة: `FG_Mapping_Suite.exe --web "C:\Projects\VR2.dxf"`.
- من Python: `python -m fgsuite.web [drawing.dxf] [--port 8765] [--workdir DIR]`.

المتصفح يفتح تلقائياً على `http://127.0.0.1:8765`. البرنامج يعمل على الجهاز فقط، ولا يرسل أي بيانات للخارج. مجلد العمل الافتراضي هو `FG_Converter` في مجلد المستخدم.

## الخطوات

| # | الخطوة | ملاحظات |
|---|---|---|
| 1 | فتح الرسمة (مسار أو رفع ملف) | ملفات DWG تُحفظ أولاً من AutoCAD بصيغة AutoCAD 2018 DXF |
| 2 | الوحدات، الـ window، نقطة الأصل، الدوران | الوحدات تُستنتج من أبعاد الرسمة لأن `$INSUNITS` كثيراً ما يكون خطأ. فعّل Snap لاختيار الأركان بدقة |
| 3 | دور كل layer | piping / equipment / building / structure / auto / annotation (يظهر في الـ 2D فقط) / hide (يُحذف). الدور يُخمَّن من اسم الـ layer ويمكن تعديله |
| 4 | القيم الافتراضية والتعرف | ارتفاع خط المنتصف للمواسير، وارتفاعات المعدات والمباني والإنشاءات والأوعية. نصوص `CL EL` / `B.O.P` / `T.O.P` / `EL` القريبة من الماسورة، ونصوص `H=` / `TOS` داخل الشكل، لها الأولوية على القيم الافتراضية |
| 5 | المراجعة والتعديل | اختيار بالنقر أو بالسحب، وتضمين أو استبعاد، وتغيير الفئة والارتفاعات، وحذف. أدوات Box / Polygon / Pipe لإضافة ما لم يُكتشف، وأداة Leak لإضافة مصدر تسريب يلتصق بأقرب ماسورة |
| 6 | التصدير | 2D DXF، و3D DXF، وملف xlsx، وCSV، وصورة مراجعة PNG، وملف الجلسة |

## ما يتم التعرف عليه

- **مواسير**: خطان متوازيان المسافة بينهما تساوي OD قياسي، أو polyline عريض.
- **محابس**: فجوة طولها بين 0.2 و1.2 م في حافتي الماسورة.
- **معدات / مباني / إنشاءات**: أي شكل مغلق، سواء polyline مغلق أو حلقة من خطوط وأقواس منفصلة، حتى لو كان الشكل غير منتظم. يتحول إلى منشور ثلاثي الأبعاد.
- **أوعية وخزانات**: دائرة نصف قطرها 0.25 م أو أكثر تتحول إلى أسطوانة رأسية.
- **مقترحات مصادر التسريب**: دوائر صغيرة على الماسورة، والأطراف المفتوحة للمواسير الكبيرة. لا يُعتمد أي مقترح إلا بتأكيد المهندس، ومصادر التسريب المؤكدة فقط هي التي تدخل الملفات.

### ما يُستبعد تلقائياً (ويمكن إعادته)

- مواسير كبيرة على layers من نوع auto بدون نص ارتفاع (غالباً أسوار أو حوائط).
- مواسير غير متصلة بشبكة المواسير الرئيسية.
- أشكال صغيرة أقل من 0.8 م (رموز).
- سحابات المراجعة (revision clouds).

## ملفات الخرج

- `*_2D_local.dxf`: الرسمة داخل الـ window بالمتر من نقطة الأصل (R2010، من primitives فقط)، ومعها مصادر التسريب المؤكدة.
- `*_3D_obstructions.dxf`: المواسير أسطوانات، والمحابس صناديق، والأشكال المغلقة منشورات مثلّثة الغطاء، والأوعية أسطوانات رأسية. كلها 3DFACE على layers من نوع D3D_*.
- `*_Detect3D_items.xlsx`: جدول CAD Creation (Box / Cylinder) ومصادر التسريب والإعدادات.
- `*_items.csv`، و`*_overlay_check.png`، و`*_session.json`. الجلسة تُحفظ تلقائياً، وفتح نفس الرسمة مرة أخرى يعيد الشغل كما كان.

كل ملف DXF يمر بفحص صارم:
- audit = 0/0.
- لا يوجد XDATA بـ APPID غير معرّف.
- لا توجد linetypes أو text styles أو layers غير معرّفة.

هذه هي الأسباب التي تجعل AutoCAD يعرض رسالة "press ENTER" ثم يفتح رسمة فارغة.

</div>

---

## English summary

`python -m fgsuite.web` (or `FG_Mapping_Suite.exe --web`) starts a local web tool (127.0.0.1 only, standard library
HTTP server, no new dependencies). It opens any DXF, assigns a role to every layer, picks the plot window and the
origin, and recognises pipes (edge pairs / wide polylines), valves (edge gaps), closed outlines of any shape
(polylines or loops of separate lines and arcs) as extruded prisms, and big circles as vertical cylinders. It also
proposes leak sources. The engineer reviews everything on a canvas and in editable tables, and can add boxes,
polygons, pipes and leak sources by hand. The tool then exports an AutoCAD/Detect3D-safe 2D DXF in local metres, a
3D obstruction DXF (3DFACE), a Detect3D CAD-Creation item table (xlsx), CSV, an overlay check PNG and a resumable
session JSON. Every DXF passes a strict check (audit, undefined APPIDs, linetypes, styles and layers).

Engine: `fgsuite/core/cad_convert.py`. Server and UI: `fgsuite/web/`. Tests: `tests/test_web_converter.py`.
