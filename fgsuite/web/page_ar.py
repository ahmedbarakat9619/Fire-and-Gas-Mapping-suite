"""Arabic of the drawing tool. The page is written in English; when the language of the program is Arabic, its texts are translated on
the way to the screen: whole texts from ``AR_T``, guides of the tools from ``AR_G``, messages with values from ``AR_P``. What is not
listed stays English, so a new text never breaks the page. The layout stays left to right, as in AutoCAD."""

# one per line: English = Arabic
AR_T = """
Suggest items on the screen only=اقترح اللي ظاهر على الشاشة بس
The whole drawing=الرسمة كلها
Only what is on the screen=اللي ظاهر على الشاشة بس
This drawing is very large: recognising all of it can take a few minutes.=الرسمة دي كبيرة جدًا: التعرّف عليها كلها ممكن ياخد كام دقيقة.
Recognising the drawing=بيتعرّف على الرسمة
Cancelled: nothing was changed=اتلغى: مفيش حاجة اتغيّرت
pipes=المواسير
texts and levels=النصوص والمناسيب
pipes that belong together=المواسير المتوصلة ببعض
outlines=حدود الأشكال
lines near each other=الخطوط القريبة من بعض
joints and valves on the pipes=الوصلات والمحابس على المواسير
as its fluid=زي المادة بتاعتها
From lines=من الخطوط
From drawing lines=من خطوط الرسمة
From drawing lines…=من خطوط الرسمة…
Item from drawing lines=عنصر من خطوط الرسمة
Make an item from drawing lines=اعمل عنصر من خطوط الرسمة
Make equipment / pipe from drawing lines…=اعمل معدة أو ماسورة من خطوط الرسمة…
Draw it as an item=ارسمها كعنصر
Draw it=ارسمها
1. Window round the lines of one thing (a loading arm, a vessel, a pipe).=1. حدّد بالماوس حوالين خطوط حاجة واحدة (لودنج آرم، vessel، ماسورة).
2. Say what it is.=2. قول هي إيه.
3. It is drawn from the library at its real size.=3. تترسم من المكتبة بمقاسها الحقيقي.
What is it?=دي إيه؟
Connected=المتصلة بيها
Similar=اللي شبهها
Layer=نفس الطبقة
Block=نفس الـ Block
search: vessel, arm, valve ...=بحث: vessel، محبس ...
Turned °=الدوران °
Tag / name=الـ Tag / الاسم
Fluid inside=المادة اللي جواها
Own pressure, barg=ضغطها هي، barg
Own temperature, °C=حرارتها هي، °C
More values=قيم زيادة
Z from drawing=المنسوب من الرسمة
One item for each separate thing=عنصر لكل حاجة منفصلة
Takes the place of=تتحط بدل
Suggest its leak points=اقترح نقط التسريب بتاعتها
Select more lines like these=حدّد خطوط زيادة زي دي
measured from the drawing=متقاس من الرسمة
typed by you=إنت اللي كاتبه
points where it is drawn=متجه زي ما هو مرسوم
check the direction=راجع الاتجاه
One of the values is not a length=فيه قيمة مش طول صحيح
Nothing is fully inside. Drag from right to left to take what the window touches=مفيش حاجة جوه المربع بالكامل. اسحب من اليمين للشمال علشان تاخد أي حاجة بيلمسها
Nothing here=مفيش حاجة هنا
Select the drawing lines first.=حدّد خطوط من الرسمة الأول.
The selected lines have no size.=الخطوط المحددة ملهاش مقاس.
No pipe in the selected lines: two parallel lines as far apart as a pipe is wide, or a centre line.=مفيش ماسورة في الخطوط دي: لازم خطين متوازيين المسافة بينهم قطر ماسورة، أو خط محور.
Draw zones and leak sources with their own tools.=ارسم المناطق ومصادر التسريب من الأدوات بتاعتها.
Select a group of drawing lines (as in AutoCAD), say what it is, and it is drawn from the library at its real size (Shift+G)=حدّد مجموعة خطوط زي AutoCAD، قول هي إيه، وتترسم من المكتبة بمقاسها الحقيقي (Shift+G)
Select and edit=تحديد وتعديل
Recognise by itself=اتعرّف لوحدك
All tools=كل الأدوات
Fewer tools=أدوات أقل
Is the size right?=المقاس مظبوط؟
The whole drawing is=الرسمة كلها
Change the units=غيّر الوحدة
Check the units=راجع الوحدة
Pipes and equipment=المواسير والمعدات
Proposals to accept or refuse:=اقتراحات توافق عليها أو ترفضها:
Look at them=بص عليهم
Taken from the drawing:=اتاخد من الرسمة:
Let the program find them, or click them one by one with the buttons above the plan.=خلي البرنامج يطلّعهم، أو اضغط عليهم واحدة واحدة بالأزرار اللي فوق المسقط.
Go on to the study=كمّل للدراسة
Everything you drew goes with you.=كل اللي رسمته بيروح معاك.
More settings=إعدادات أكتر
Draw a shape=ارسم شكل
As drawn=زي الرسمة
Next ▸=اللي بعده
Leak sources to confirm:=مصادر تسريب محتاجة تأكيد:
Draw a rectangle, a circle or a valve by hand=ارسم مستطيل أو دايرة أو محبس بإيدك
Go on=كمّل
One click on a pipe of the drawing takes its whole path with the elbows and valves=ضغطة واحدة على ماسورة بتاخد المسار كله بالأكواع والمحابس
Click inside the outline of a vessel, a skid or a building=اضغط جوه حدود وعاء أو Skid أو مبنى
Finds the pipes, valves and equipment of the whole drawing; you accept or refuse them=بيطلّع مواسير ومحابس ومعدات الرسمة كلها، وإنت توافق أو ترفض
Armed=جاهز للرسم
Busy=شغال
Polygon, inside=مضلّع، جوه
Zones and leak list=قايمة المناطق والتسريب
Edges=الحدود
Pending=مستني
Base Z=المنسوب
3D check=فحص 3D
Surfaces (trace) ★=الأسطح (شفّ) ★
Piping, valves & leaks=المواسير والمحابس والتسريب
Route=مسار
leave out=مستبعد
Round shapes=أشكال دائرية
Load=تحميل
Draw: walk edge=رسم: امشي على الحد
Draw: closed entity=رسم: شكل مقفول
Select by lasso=تحديد برسم حر
Select by polygon (inside)=تحديد بمضلّع (جوه)
Select by polygon (touching)=تحديد بمضلّع (بيلمس)
Select by a fence line=تحديد بخط قاطع
Copy details=انسخ التفاصيل
pipes do not cut areas (Pick inside)=المواسير مش بتقطع المساحات
Import DXF=استيراد DXF
no drawing=مفيش رسمة
No drawing=مفيش رسمة
2D Plan=مسقط 2D
Split=مقسوم
3D Orbit=مجسّم 3D
Search commands=ابحث عن أمر
Search commands…=ابحث عن أمر…
Send to study=ابعت للدراسة
Export=تصدير
Layers=الطبقات
Model=الموديل
Proposals=الاقتراحات
Doctor=الفحص
Properties=الخصائص
Leaks=التسريب
Zones=المناطق
Library=المكتبة
Setup=الإعداد
Box Pt=أبعاد Box
Leak Audit=مراجعة التسريب
Pan=تحريك
Select=تحديد
Select / pick=تحديد
Pick=تحديد
Draw=رسم
Trace=شفّ من الرسمة
Modify=تعديل
Equipment=المعدات
Equipment & vessels=المعدات والأوعية
Piping=المواسير
Piping & valves=المواسير والمحابس
Piping & Valves=المواسير والمحابس
Structures & surfaces=المنشآت والأسطح
Leak sources & zones=مصادر التسريب والمناطق
F&G zones & leaks=مناطق F&G والتسريب
Measure / frame=قياس وإحداثيات
Measure=قياس
Valves=المحابس
Vessels & tanks=الأوعية والخزانات
Walls & barriers=الحوائط والحواجز
Roofs & canopies=الأسقف والمظلات
Rotating=معدات دوّارة
Buildings=المباني
Containment=الاحتواء (Bunds)
Floors & civil=الأرضيات والأعمال المدنية
Open structures=منشآت مفتوحة
Pipe racks=حوامل المواسير
Piping specials=قطع مواسير خاصة
Presets=مقاسات جاهزة
Presets and the whole library=المقاسات الجاهزة والمكتبة كلها
Asset library=مكتبة العناصر
Smart pick=تحديد ذكي
Pick inside=دوس جوه المساحة
Pick inside a closed area=دوس جوه مساحة مقفولة
Walk edge=امشي على الحد
Walk along the edge lines=امشي على خطوط الحد
Trace pipe=شفّ ماسورة
Trace a pipe with one click=شفّ ماسورة بضغطة واحدة
Trace an area=شفّ مساحة
Pipe by edges=ماسورة بالحدّين
Pipe between two edge lines=ماسورة بين خطين
Centre-line pipe=ماسورة بخط المحور
Pipe along one centre line=ماسورة على خط محور واحد
Route pipe=مسار ماسورة
Draw a pipe=ارسم ماسورة
Pipe route=مسار الماسورة
Riser (vertical pipe)=ماسورة رأسية (Riser)
Closed entity=شكل مقفول
Take a closed polyline / circle=خد شكل مقفول أو دايرة
Polygon=مضلّع
Polygon / freehand=مضلّع أو رسم حر
Polygon, or freehand by dragging=مضلّع أو رسم حر بالسحب
Rectangle=مستطيل
Rectangle: corners, centre or rotated=مستطيل: ركنين أو من المركز أو مايل
Circle=دايرة
Circle / vessel=دايرة / وعاء
Circle / vessel / sphere / riser=دايرة / وعاء / كرة / Riser
Circle / vessel / sphere=دايرة / وعاء / كرة
Wall=حيطة
Wall with thickness=حيطة بسُمك
Curved wall=حيطة منحنية
Horizontal drum=وعاء أفقي
Stairs / ramp=سلم / منحدر
Pipe rack=حامل مواسير
Zone=منطقة
Detection zone=منطقة كشف
Null zone=منطقة مستبعدة
Null zone (no coverage needed)=منطقة مستبعدة (مش محتاجة تغطية)
Null volume=حجم مستبعد
Line / polyline=خط / Polyline
Line / smart polyline=خط / Polyline
Line / smart polyline: solid, surface or guide line, with arcs=خط أو Polyline: مجسم أو سطح أو خط إرشادي، بأقواس
Guide line=خط إرشادي
Construction line (reference only)=خط مساعد (مرجع بس)
Arc=قوس
Marker=علامة
Point marker=علامة نقطة
Cut out=فتحة في سطح
Cut an opening out of a surface=افتح فتحة في سطح
Cut opening=فتحة في سطح
Trim=قص
Trim at the crossing lines=قص عند التقاطع
Extend=مدّ
Extend to the next line=مدّ للخط اللي بعده
Break=قطع
Break a line=اقطع خط
Offset=نسخة موازية
Parallel copy=نسخة موازية
Fillet=تدوير ركن
Round a corner=تدوير ركن
Chamfer=شطف ركن
Cut a corner=شطف ركن
Door / window=باب / شباك
Door, window or louver in a wall=باب أو شباك أو لوڤر في حيطة
Array around a centre=تكرار حوالين مركز
Array along a line=تكرار على خط
Array in rows and columns=تكرار صفوف وأعمدة
Array in rows and columns…=تكرار صفوف وأعمدة…
Array=تكرار
Move=نقل
Copy=نسخ
Rotate=تدوير
Mirror=مرآة
Scale=تكبير / تصغير
Group=تجميع
Ungroup=فك التجميع
Explode=تفكيك
Join=وصل
Join / merge=وصل / دمج
Join lines / merge surfaces=وصل خطوط / دمج أسطح
Split surface=قسم السطح
Cut a surface in two=اقسم السطح نصين
cut a surface in two=اقسم السطح نصين
Duplicate=تكرار نسخة
Delete=مسح
Align / distribute=محاذاة / توزيع
Align / distribute…=محاذاة / توزيع…
Convert to…=حوّل إلى…
Edit=تعديل
More…=المزيد…
Valve=محبس
Valve on a pipe=محبس على ماسورة
Insert valve=ضيف محبس
Leak source=مصدر تسريب
Leak sources=مصادر التسريب
Leak Sources=مصادر التسريب
Leak=تسريب
Suggest leak points=اقترح نقط تسريب
Gate valve=محبس Gate
Ball valve=محبس Ball
Globe valve=محبس Globe
Check valve=محبس Check
Butterfly valve=محبس Butterfly
Control valve (CV)=محبس تحكم (CV)
Level=المنسوب
Level from text=المنسوب من نص
Set a level from a text=خد المنسوب من نص في الرسمة
Z from a drawing text: select pipes, then=المنسوب من نص في الرسمة: حدد المواسير، وبعدين
and click the text (CL EL / B.O.P / T.O.P).=ودوس على النص (CL EL / B.O.P / T.O.P).
Undo=تراجع
Redo=إعادة
Undo (Ctrl+Z)=تراجع (Ctrl+Z)
Turn it straight=اعدل الرسمة
Two things to check before you start=حاجتين تأكد منهم قبل ما تبدأ
One thing to check before you start=حاجة واحدة تأكد منها قبل ما تبدأ
What does 1 unit of this drawing mean?=الوحدة الواحدة في الرسمة دي معناها إيه؟
Pick the line whose sizes are right for your site.=اختار السطر اللي مقاساته مظبوطة على موقعك.
The plant is drawn at an angle=الموقع مرسوم مايل
Zones are boxes along the axes. The exports go back to the angle of the drawing.=المناطق صناديق على المحاور. التصدير بيرجع لزاوية الرسمة الأصلية.
Use this=استخدم ده
Later=بعدين
Leave it=سيبها
Redo (Ctrl+Y)=إعادة (Ctrl+Y)
Undo / redo=تراجع / إعادة
History: go back several steps at once=السجل: ارجع كذا خطوة مرة واحدة
Plan only=المسقط بس
Plan and 3D side by side=المسقط والـ 3D جنب بعض
3D only=الـ 3D بس
How the model is shown=شكل عرض الموديل
Shaded + edges=مظلل بالحدود
Solid=مصمت
Wireframe=خطوط بس
X-ray=شفاف
By occlusion=حسب حجب الرؤية
Drawing brightness=وضوح الرسمة
Show / hide: texts, excluded items, grid, colours=إظهار / إخفاء: النصوص، المستبعد، الشبكة، الألوان
Checks of the drawing, the model and the zones. Click for the Doctor=فحص الرسمة والموديل والمناطق. دوس عشان تفتح الفحص
All commands (Ctrl+K)=كل الأوامر (Ctrl+K)
All commands=كل الأوامر
all commands=كل الأوامر
Layout of the panels=ترتيب اللوحات
Theme=الألوان
Theme: Dark CAD, Light Paper, Blueprint=الألوان: غامق، فاتح، Blueprint
Dark CAD=غامق
Light Paper=فاتح
Blueprint=Blueprint
Keyboard shortcuts=اختصارات الكيبورد
Keyboard shortcuts and aliases (?)=اختصارات الكيبورد (؟)
Copy equipment, pipes, valves, solids, zones and leak sources into the study (Plant)=انقل المعدات والمواسير والمحابس والمجسمات والمناطق ومصادر التسريب للدراسة
Detect3D package: DXF 2D + 3D, Excel, CSV, picture=حزمة Detect3D: ملفات DXF 2D و3D و Excel و CSV وصورة
Detect3D package=حزمة Detect3D
Save the session and stop the local tool=احفظ الشغل واقفل الأداة
Open a drawing: Browse, drop a DXF on the window, or continue a saved session=افتح رسمة: اختارها، أو اسحب DXF على الشاشة، أو كمّل شغل محفوظ
Units, origin and study window of this drawing=وحدات الرسمة ونقطة الأصل ونافذة الدراسة
Digitize 2D=رسم 2D
Model 3D=موديل 3D
Compact (1366×768)=شاشة صغيرة (1366×768)
Studio=كامل
Split 2D/3D=مقسوم 2D/3D
Reset the layout=رجّع الترتيب الأصلي
Search name, class, layer, size…=ابحث بالاسم أو النوع أو الطبقة أو المقاس…
Search layers…=ابحث في الطبقات…
Search the table…=ابحث في الجدول…
group the tree by=رتّب الشجرة
by category=حسب النوع
by size=حسب المقاس
by deck / level=حسب الدور / المنسوب
by parent zone=حسب المنطقة
Show all=أظهر الكل
Show=إظهار
Hide=إخفاء
hide=إخفاء
Hide listed=أخفي المعروض
Hide every layer in the list below=أخفي كل الطبقات اللي تحت
show every level again=أظهر كل المناسيب تاني
show only this layer=أظهر الطبقة دي بس
Hide this panel=أخفي اللوحة دي
Hide the selection=أخفي المحدد
Show every hidden item=أظهر كل المخفي
Show only the selection=أظهر المحدد بس
Open the layer manager=افتح مدير الطبقات
candidate=مقترح
candidates=مقترحات
excluded=مستبعد
hidden=مخفي
locked=مقفول
free=حر
Reject all=ارفض الكل
Accept all=اقبل الكل
Accept=اقبل
Reject=ارفض
Suggest=اقترح
Suggest from the drawing=اقترح من الرسمة
Suggest items automatically=اقترح عناصر أوتوماتيك
Suggest (optional automatic proposals)=اقتراح أوتوماتيك (اختياري)
Nothing is waiting. "Suggest" reads the drawing and proposes pipes, vessels and equipment here.=مفيش حاجة مستنية. "اقترح" بيقرا الرسمة ويقترح المواسير والأوعية والمعدات هنا.
accept what the recogniser is at least this sure of=اقبل اللي البرنامج متأكد منه بالنسبة دي أو أكتر
change the limit=غيّر الحد
Nothing is selected. Click an item in the plan, in 3D, in the tree or in a table.=مفيش حاجة متحددة. دوس على عنصر في المسقط أو الـ 3D أو الشجرة أو الجدول.
Several items: drag a box, or=كذا عنصر: اسحب مربع، أو
+click. Their common values are shown here, different ones as=+ضغطة. القيم المشتركة بتظهر هنا، والمختلفة بتظهر
; typing a value sets it for all.=؛ وأي قيمة تكتبها بتتطبق على الكل.
Mixed=مختلف
Shape=الشكل
Class=النوع
Kind=النوع
Size=المقاس
Equipment type in the study=نوع المعدة في الدراسة
Recognised by the program=البرنامج يتعرف عليه
Not a hazard source=مش مصدر خطر
In the study:=في الدراسة:
Open there=افتحها هناك
Goes into the study as equipment when you leave the drawing.=هتدخل الدراسة كمعدة أول ما تخرج من الرسمة.
Main: =الأساسي: 
(mixed)=(مختلف)
Height=الارتفاع
Height (m)=الارتفاع (م)
Thickness=السُمك
Width=العرض
Depth=العمق
Length=الطول
Diameter=القطر
Radius=نصف القطر
Elbows=الأكواع
Floor=الأرضية
Ceiling=السقف
From Z=من Z
To Z=إلى Z
Z end=Z النهاية
CL Z (m)=منسوب المحور (م)
Z0 (m)=المنسوب (م)
Rotation (deg)=الدوران (درجة)
Turned=مايل
Name=الاسم
Number=العدد
Elevation=المنسوب
Insul. mm=العزل mm
Step height=ارتفاع الدرجة
Column size=مقاس العمود
Column spacing=مسافة الأعمدة
Sill=الجلسة
Head=العتب
Full height=بكامل الارتفاع
First side=الضلع الأول
Second side=الضلع التاني
Extrusion=مجسم بارتفاع
Vertical cylinder=أسطوانة رأسية
Horizontal cylinder=أسطوانة أفقية
Sphere=كرة
Vertical vessel / tank=وعاء رأسي / خزان
auto=تلقائي
auto level=منسوب تلقائي
with fittings=مع القطع
follow lines=اتبع الخطوط
leaks at open gaps=تسريب عند الفجوات
⋯ options=⋯ خيارات
more options of this tool=خيارات تانية للأداة دي
Selects=بيحدد
everything=كل حاجة
everything + locked=كله والمقفول
raw DXF lines=خطوط الرسمة
Raw DXF lines=خطوط الرسمة
confirmed items=العناصر المؤكدة
pending (auto-detected)=المقترحة
surfaces only=الأسطح بس
pipes only=المواسير بس
leaks only=التسريب بس
zones only=المناطق بس
guide lines only=الخطوط الإرشادية بس
items only=العناصر بس
drawing lines only=خطوط الرسمة بس
items + drawing lines=العناصر وخطوط الرسمة
rectangle=مستطيل
lasso=رسم حر
Lasso=رسم حر
fence line=خط قاطع
Fence line=خط قاطع
polygon (inside)=مضلّع (جوه)
polygon (touching)=مضلّع (بيلمس)
→ inside, ← touching=→ جوه، ← بيلمس
inside only (window)=جوه بس
touching (crossing)=بيلمس
Makes=بيعمل
By=بـ
Between clicks=بين الضغطات
Takes=بياخد
Line is=الخط هو
Corners=الأركان
From=من
centre=المركز
left face=الوش الشمال
right face=الوش اليمين
Centre line=خط المحور
2 corners=ركنين
rectangle (2 corners)=مستطيل (ركنين)
centre + radius=مركز ونصف قطر
centre + diameter=مركز وقطر
diameter (2 points)=قطر (نقطتين)
3 points=3 نقط
side + depth (rotated)=ضلع وعمق (مايل)
polyline / any shape=Polyline / أي شكل
start, end, point on it=بداية، نهاية، نقطة عليه
start, point on it, end=بداية، نقطة عليه، نهاية
centre, start, end=مركز، بداية، نهاية
solid with thickness=مجسم بسُمك
surface (closed outline)=سطح (شكل مقفول)
guide line (reference)=خط إرشادي (مرجع)
single-line pipe=ماسورة بخط واحد
follow the lines (magnetic)=اتبع الخطوط
stop at every branch=اقف عند كل تفريعة
straight=مستقيم
the area under the cursor=المساحة تحت المؤشر
the shortest loop=أقصر حلقة
the outer envelope=الحد الخارجي
take out a piece (2 points)=شيل جزء (نقطتين)
at one point=عند نقطة
door=باب
window=شباك
louver=لوڤر
sharp=حاد
straight side (L)=ضلع مستقيم (L)
arc side (A)=ضلع قوس (A)
Line=خط
level=المنسوب
Polar=زوايا
Snap=مسك
Grid=شبكة
Ortho=عمودي
Snap (mm)=المسك (mm)
Object snap (F3)=المسك على النقط (F3)
Which snaps are on=أنواع المسك الشغالة
Ortho: straight lines only (F8, or hold Shift)=خطوط مستقيمة بس (F8 أو Shift)
Polar guides 15/30/45/90° (F10)=زوايا مساعدة 15/30/45/90° (F10)
Custom polar angle…=زاوية مساعدة خاصة…
Snap to the grid (F9); click the step to change it=مسك على الشبكة (F9)؛ دوس على الخطوة تغيّرها
Tracking lines from the last snapped points=خطوط تتبع من آخر نقط اتمسكت
Number boxes at the cursor while drawing=خانات أرقام جنب المؤشر وأنت بترسم
Grid step=خطوة الشبكة
Ground 0.00=الأرض 0.00
+ New level…=+ منسوب جديد…
Work level…=منسوب الشغل…
Height the drawn points get (work level)=المنسوب اللي بيترسم عليه (منسوب الشغل)
In 3D: draw on the work level, or on top of the object that is clicked first=في الـ 3D: ارسم على منسوب الشغل، أو فوق العنصر اللي تدوس عليه الأول
on the level=على المنسوب
on the object=على العنصر
Local (0,0)=محلي (0,0)
local metres (X East, Y North)=متر محلي (X شرق، Y شمال)
World: the coordinates of the original drawing=World: إحداثيات الرسمة الأصلية
frames per second, measured while the view moves=سرعة العرض وأنت بتتحرك
Activity log=سجل الشغل
Idle=جاهز
✓ saved=✓ محفوظ
saving…=بيحفظ…
Zoom in=قرّب
Zoom out=بعّد
Fit=الكل
Fit (F)=أظهر الكل (F)
Zoom extents=أظهر الكل
Zoom to selection=قرّب على المحدد
zoom (100% = whole window)=التكبير (100% = النافذة كلها)
Z slice=شريحة Z
Z slice: work on one deck, hide what is above and below=شريحة Z: اشتغل على دور واحد وأخفي اللي فوقه وتحته
Deck ▾=الدور ▾
choose a deck=اختار دور
Off=إيقاف
Iso=Iso
Top=من فوق
Perspective=منظور
Perspective / parallel projection=منظور / إسقاط متوازي
Isometric direction=اتجاه Isometric
3D obstructions · orbit · click to inspect=عوائق الـ 3D · لف بالسحب · دوس على عنصر تشوفه
Plan with an elevation or a section beside it=المسقط وجنبه واجهة أو قطاع
CAD Creation=CAD Creation
Box Point 1/2=Box Point 1/2
Box Point 1 / 2=Box Point 1 / 2
Box Point 1 / 2 and CAD Creation numbers of the selection=أرقام Box Point 1 / 2 و CAD Creation للمحدد
Columns=الأعمدة
Choose the columns=اختار الأعمدة
Copy the table for Excel (tab separated) or as CSV=انسخ الجدول لـ Excel أو CSV
Open the whole table=افتح الجدول كله
Show / hide the table=أظهر / أخفي الجدول
Layers · Model · Doctor=الطبقات · الموديل · الفحص
Properties · Zones · Library=الخصائص · المناطق · المكتبة
filter=فلتر
any state=أي حالة
with a problem=فيه مشكلة
pipe=ماسورة
valve=محبس
vessel=وعاء
equipment=معدة
structure=منشأ
slab=بلاطة
building=مبنى
roof=سقف
pit=حفرة
box=صندوق
cylinder, sphere=أسطوانة، كرة
leak=تسريب
piping=مواسير
reference=مرجع
Reference=مرجع
annotation=كتابة
as solid=مجسم
see-through=شفاف
Porous=مسامي
Semi-open items=عناصر نص مفتوحة
real steel only=الحديد الفعلي بس
Pipes=المواسير
Surfaces=الأسطح
Text=نص
Frame=الإحداثيات
Units=الوحدات
Units & origin=الوحدات ونقطة الأصل
Units, window & origin=الوحدات والنافذة ونقطة الأصل
Units of the drawing and the origin=وحدات الرسمة ونقطة الأصل
Units of the files=وحدات الملفات
Drawing units=وحدات الرسمة
File says=الملف بيقول
Origin (0,0)=نقطة الأصل (0,0)
Origin (drawing units):=نقطة الأصل (بوحدات الرسمة):
Study window=نافذة الدراسة
Window:=النافذة:
whole drawing=الرسمة كلها
Whole drawing=الرسمة كلها
Pick origin (0,0)=حدد نقطة الأصل (0,0)
Pick study window=حدد نافذة الدراسة
⌖ Pick origin=⌖ حدد نقطة الأصل
□ Pick window=□ حدد النافذة
Local frame: metres, X = East, Y = North.=الإحداثيات المحلية: بالمتر، X شرق و Y شمال.
Exports keep the local frame; the layout goes back to the world coordinates with PASTEORIG.=الملفات بتطلع بالإحداثيات المحلية، والتوزيع بيرجع لإحداثيات الرسمة الأصلية بـ PASTEORIG.
millimetres=مليمتر
metres=متر
feet=قدم
custom=خاص
own size=مقاس خاص
metres, or 200mm, 8in ...=متر، أو 200mm أو 8in ...
metres, or with a unit: 2500mm · 2.5m · 8ft · 2,5=متر، أو بوحدة: 2500mm · 2.5m · 8ft
Open=فتح
Close=قفل
close=قفل
cancel=إلغاء
Cancel=إلغاء
Apply=تطبيق
Done=تمام
Browse…=اختار…
Browse for a drawing…=اختار الرسمة من الجهاز…
Upload=رفع
Upload a drawing…=ارفع رسمة…
Reload=إعادة تحميل
Reload the drawing=أعد تحميل الرسمة
Continue a session=كمّل شغل محفوظ
Continue a saved session…=كمّل شغل محفوظ…
Drop a DXF or DWG here=اسحب ملف DXF أو DWG هنا
Drop the DXF here to open it=سيب الملف هنا عشان يتفتح
Plan of the plant or room.=مسقط المحطة أو الغرفة.
A DWG is opened through the AutoCAD or the free ODA File Converter of this PC. The session is saved automatically.=ملف DWG بيتفتح عن طريق AutoCAD أو ODA File Converter (مجاني) اللي على الجهاز. الشغل بيتحفظ لوحده.
DWG beside every DXF=ملف DWG جنب كل DXF
Make DWG files with AutoCAD=اعمل ملفات DWG بالـ AutoCAD
DWG files too: install AutoCAD or the free ODA File Converter on this PC.=عايز DWG كمان: لازم AutoCAD أو ODA File Converter (مجاني) يكون على الجهاز.
Open drawing=افتح الرسمة
DXF or DWG file on this PC (full path)=ملف DXF أو DWG على الجهاز (المسار كامل)
or upload=أو ارفعه
or continue a saved session (JSON path)=أو كمّل شغل محفوظ (مسار JSON)
Export 2D + 3D=تصدير 2D + 3D
Export now (2D + 3D DXF, Excel, CSV, picture)=صدّر دلوقتي (DXF 2D و3D و Excel و CSV وصورة)
Choose the folder and export…=اختار الفولدر وصدّر…
Choose the folder for the export files=اختار الفولدر اللي ملفات التصدير هتتحفظ فيه
Export 2D + 3D…=صدّر 2D + 3D…
Export to this folder=صدّر في الفولدر ده
Type the folder in the box=اكتب مسار الفولدر في الخانة
Export cancelled: no folder was chosen=التصدير اتلغى: مفيش فولدر اتحدد
Export again to=صدّر تاني في
Options and folder…=الخيارات والفولدر…
Output folder=فولدر الملفات
Work folder:=فولدر الشغل:
not exported yet=لسه ما اتصدرش
exported=اتصدّر
check!=راجعه!
2D local DXF=رسمة 2D بالإحداثيات المحلية (DXF)
3D obstructions DXF=مجسم العوائق 3D (DXF)
Detect3D items (xlsx)=عناصر Detect3D (xlsx)
Items CSV=العناصر (CSV)
Overlay check (PNG)=صورة المراجعة فوق الرسمة (PNG)
Session JSON=ملف الشغل (JSON)
DXF check OK=فحص الـ DXF سليم
2D local DXF, 3D obstructions DXF (3DFACE), Detect3D items xlsx (CAD Creation boxes, a "use 3D DXF import" list, leak sources), CSV, overlay PNG, session JSON. Candidates and excluded items are not exported.=بيطلع: رسمة 2D ومجسم العوائق 3D (DXF)، ملف Excel لعناصر Detect3D ومصادر التسريب، CSV، صورة مراجعة، وملف الشغل. الاقتراحات اللي ما اتقبلتش والعناصر المستبعدة مش بتتصدر.
the export is up to date=آخر تصدير مطابق للموديل
2D + 3D side by side=2D و 3D جنب بعض
Setup, step by step=الإعداد خطوة خطوة
Open, units, window, export: step by step=فتح، وحدات، نافذة، تصدير: خطوة خطوة
Drawing and model checks=فحص الرسمة والموديل
Geometry doctor=فحص الهندسة
Geometry doctor: check lines and model=فحص الهندسة: الخطوط والموديل
Check lines and model=افحص الخطوط والموديل
Check in 3D=شوفه في 3D
Drawing file=ملف الرسمة
No problems=مفيش مشاكل
Every item is a clean solid.=كل عنصر مجسم سليم.
No problems found when reading the file.=مفيش مشاكل في قراية الملف.
Bridge all gaps=اقفل كل الفجوات
Bridge it=اقفلها
Bridge=وصل
Show open gaps=أظهر الفجوات
show gaps=أظهر الفجوات
Close gaps up to (mm)=اقفل الفجوات لحد (mm)
keep openings=سيب الفتحات
Close openings=اقفل الفتحات
closed gap=فجوة مقفولة
Trace tolerances=سماحية الشفّ
Simplify outlines=بسّط الحدود
Min vessel r (m)=أقل نصف قطر وعاء (م)
Default pipe CL (m)=منسوب المواسير الافتراضي (م)
Fix it=صلّح
Repair=إصلاح
Confirm all=أكّد الكل
Confirm=أكّد
Open the folder=افتح الفولدر
Copy the path=انسخ المسار
Path copied=المسار اتنسخ
Select all=حدد الكل
Select the drawing lines=حدد خطوط الرسمة
connected run=الخط المتصل
+ Zone=+ منطقة
+ Null zone=+ منطقة مستبعدة
+ Add=+ ضيف
+ level +=+ منسوب +
No zones. Draw them here; they go into the study when you go on.=مفيش مناطق. ارسمها هنا، وبتدخل الدراسة لما تكمّل.
No leak sources yet. Select equipment or a valve and press "Suggest leak points", trace pipes, or use the Leak tool.=مفيش مصادر تسريب لسه. حدد معدة أو محبس ودوس "اقترح نقط تسريب"، أو استخدم أداة التسريب.
Occlusion, zones, null zones, leak sources=حجب الرؤية، المناطق، المستبعد، مصادر التسريب
Search: tank, valve, wall, DN100, سقف, محبس…=ابحث: خزان، محبس، سقف، DN100…
Automatic contrast (black / white lines)=تباين تلقائي (الخطوط الأبيض والأسود)
Drawing texts=نصوص الرسمة
Excluded items=العناصر المستبعدة
Grid lines=خطوط الشبكة
Colours: by role=الألوان: حسب الدور
AutoCAD colours=ألوان AutoCAD
AutoCAD aliases=اختصارات AutoCAD
Type a command: wall, merge, 3D, layer …=اكتب أمر: حيطة، دمج، 3D …
While drawing=وأنت بترسم
Drag = pan · wheel = zoom ·=السحب = تحريك · العجلة = تكبير ·
View=العرض
Tools=الأدوات
Editing=التعديل
finish=إنهاء
undo a point=تراجع عن نقطة
type a length=اكتب طول
length and angle from the last point=طول وزاوية من آخر نقطة
next number field=الخانة اللي بعدها
next item under the cursor=العنصر اللي بعده تحت المؤشر
repeat the last tool=كرر آخر أداة
one item of a group=عنصر واحد من المجموعة
Right-click=كليك يمين
menu: finish, undo point=قايمة: إنهاء، تراجع عن نقطة
Copy / paste=نسخ / لصق
The tool is closed and your work is saved.=الأداة اتقفلت وشغلك اتحفظ.
You can close this browser tab.=تقدر تقفل الصفحة دي.
any path, risers=أي مسار، وRisers
one click, follows elbows=ضغطة واحدة، بيتبع الأكواع
click in an area=دوس جوه مساحة
click on a pipe=دوس على ماسورة
click both edge lines=دوس على الخطين
click the corners=دوس على الأركان
corners or freehand=أركان أو رسم حر
drag or type=اسحب أو اكتب
with thickness=بسُمك
round=دائري
polyline / circle=Polyline / دايرة
insulation thickness in mm; it is added to the outside diameter=سُمك العزل بالـ mm؛ بيتضاف على القطر الخارجي
outside diameter, when it is not a standard size=القطر الخارجي لو المقاس مش قياسي
the pipe slopes evenly from CL Z to this level (empty = level pipe)=الماسورة بتميل من منسوب المحور للمنسوب ده (فاضي = أفقية)
how the traced outline becomes 3D=الحد اللي اتشف بيتحول 3D إزاي
how a drag / clicks select=السحب والضغط بيحدد إزاي
what a click / a drag can select=الضغطة أو السحب يحدد إيه
what counts as selected by a drag=إيه اللي يتحسب متحدد بالسحب
locked = visible, not traced and not snapped=مقفولة = ظاهرة بس مش بتتشف ولا بيتمسك عليها
Thickness and height in the strip above.=السُمك والارتفاع في الشريط فوق.
Size, CL elevation and elbow radius of new pipes: in the strip above the plan.=مقاس المواسير الجديدة ومنسوب المحور والأكواع: في الشريط فوق المسقط.
A new pipe takes its level from the pipe, fitting or equipment it touches. CL Z is used when it touches nothing. A level typed just before drawing always wins.=الماسورة الجديدة بتاخد منسوبها من الماسورة أو المعدة اللي بتلمسها. لو مش لامسة حاجة بتاخد منسوب المحور. والمنسوب اللي تكتبه قبل الرسم مباشرة هو اللي بيمشي.
A click on a pipe (Smart pick, Trace pipe) also makes the valves, flanges and reducers drawn on it. Off = the pipe alone.=الضغطة على ماسورة بتعمل كمان المحابس والفلانشات والـ Reducers المرسومة عليها. مقفول = الماسورة لوحدها.
A gap in the pipe where no fitting is recognised becomes a leak proposal=أي فجوة في الماسورة من غير قطعة معروفة بتبقى اقتراح تسريب
Pipes drawn in 3D take their height, slope and risers from the drawing. A line drawn at Z = 0 uses CL Z. Untick to use CL Z for every pipe.=المواسير المرسومة 3D بتاخد ارتفاعها وميلها من الرسمة. الخط اللي على Z = 0 بياخد منسوب المحور. شيل العلامة عشان كل المواسير تاخد منسوب المحور.
Walk edge: after a click on a line end / intersection, follow the line by itself up to the next branch=بعد الضغط على نهاية خط أو تقاطع، بيمشي لوحده لحد التفريعة اللي بعدها
drawn inside another surface -> sits on top of it (a pit -> hole in it)=لو مرسوم جوه سطح تاني بيقعد فوقه (والحفرة بتفتح فيه)
stack=فوق بعض
auto = the tool decides from the drawing: what is drawn there, its layer, and the same shapes you already have. Any class can be chosen here, and changed afterwards.=تلقائي = البرنامج بيحدد النوع من الرسمة والطبقة والأشكال المشابهة. تقدر تختار أي نوع هنا وتغيّره بعدين.
Changing Shape / Class / Z0 / Height / Size / CL above changes the selected item(s) too=تغيير الشكل أو النوع أو المنسوب أو المقاس فوق بيغيّر المحدد كمان
Move over the drawing and click=حرّك على الرسمة ودوس
Open a DXF to start.=افتح ملف DXF عشان تبدأ.
Open a DXF first.=افتح ملف DXF الأول.
Open a DXF first=افتح ملف DXF الأول
Deleted - Ctrl+Z to undo=اتمسح - Ctrl+Z يرجّعه
Edited - Ctrl+Z to undo=اتعدل - Ctrl+Z يرجّعه
Nothing to undo=مفيش حاجة ترجع فيها
Nothing to undo yet=مفيش حاجة ترجع فيها لسه
Nothing to redo=مفيش حاجة تتعاد
Select items first=حدد عناصر الأول
Select one item first=حدد عنصر واحد الأول
Select the item(s) first=حدد العناصر الأول
Select a pipe first=حدد ماسورة الأول
Select surfaces first=حدد أسطح الأول
Select surfaces, cylinders or pipes first=حدد أسطح أو أسطوانات أو مواسير الأول
Select two or more items to group=حدد عنصرين أو أكتر عشان تجمعهم
Select two or more touching surfaces=حدد سطحين أو أكتر متلامسين
Select two or more lines, pipes or touching surfaces, then J=حدد خطين أو ماسورتين أو سطحين متلامسين أو أكتر، وبعدين J
Select items first, then Ctrl+C=حدد عناصر الأول وبعدين Ctrl+C
Select drawing lines, guide lines or surfaces first=حدد خطوط من الرسمة أو خطوط إرشادية أو أسطح الأول
Select surfaces (not pipes) to change their shape=حدد أسطح (مش مواسير) عشان تغيّر شكلها
Copy items first (Ctrl+C)=انسخ عناصر الأول (Ctrl+C)
Ungrouped=المجموعة اتفكت
Nothing under the cursor=مفيش حاجة تحت المؤشر
No item there=مفيش عنصر هنا
No surface there=مفيش سطح هنا
Click a corner=دوس على ركن
Click a line or a pipe=دوس على خط أو ماسورة
Click on (or near) a pipe=دوس على ماسورة أو جنبها
Click on a text=دوس على نص
Click inside a traced surface=دوس جوه سطح مرسوم
Now click the second line=دلوقتي دوس على الخط التاني
Click the item to copy in parallel=دوس على العنصر اللي عايز نسخة موازية منه
Locked items cannot be moved=العناصر المقفولة مش بتتحرك
Locked: unlock it in the Items list=مقفول: افتحه من القايمة
The selection is locked=المحدد مقفول
At least 2 points=نقطتين على الأقل
At least 2 points are needed=محتاج نقطتين على الأقل
At least 3 corners are needed=محتاج 3 أركان على الأقل
A surface needs at least 3 corners=السطح محتاج 3 أركان على الأقل
More points are needed=محتاج نقط أكتر
Pick two different points=اختار نقطتين مختلفتين
Area too small=المساحة صغيرة قوي
The shape has no area=الشكل ملوش مساحة
The outline has no area=الحد ملوش مساحة
The outline crosses itself (red marks). Backspace removes the last corner.=الحد بيقطع نفسه (العلامات الحمرا). Backspace يمسح آخر ركن.
No closed area here. Try Walk edge, or raise "Close gaps up to" in Trace tolerances.=مفيش مساحة مقفولة هنا. جرّب "امشي على الحد"، أو كبّر "اقفل الفجوات لحد" في سماحية الشفّ.
No closed polyline / circle under the cursor=مفيش شكل مقفول أو دايرة تحت المؤشر
That is not a number=ده مش رقم
That is not a length=ده مش طول
That is not a number. Examples: 2.5 · 2500mm · 8ft · 2,5=ده مش رقم. أمثلة: 2.5 · 2500mm · 8ft
One of the values in the panel is not a number=فيه قيمة في اللوحة مش رقم
Type a value first=اكتب قيمة الأول
Point 2 must be greater than Point 1 in X, Y and Z=النقطة 2 لازم تكون أكبر من النقطة 1 في X و Y و Z
The second corner must be above the first one (X1 > X0, Y1 > Y0, top > bottom)=الركن التاني لازم يكون أكبر من الأول
Exporting ...=بيصدّر…
Suggesting ...=بيقترح…
Checking the drawing lines and the model ...=بيفحص خطوط الرسمة والموديل…
Export OK - all DXF checks passed=التصدير تم وكل فحوصات الـ DXF سليمة
Saved=اتحفظ
Level applied=المنسوب اتطبق
Origin set - now trace the surfaces=نقطة الأصل اتحددت - ابدأ شفّ الأسطح
Window set - now pick the origin=النافذة اتحددت - حدد نقطة الأصل
Split done - set the height of each part in the table=اتقسم - حدد ارتفاع كل جزء في الجدول
Zone added - drag its corners to edit, name and heights in the panel=المنطقة اتضافت - اسحب أركانها للتعديل، والاسم والارتفاعات في اللوحة
One moment - the last command is still running=لحظة - آخر أمر لسه شغال
Nothing is waiting here=مفيش حاجة مستنية هنا
Nothing to repair=مفيش حاجة محتاجة إصلاح
Nothing to reject=مفيش حاجة تترفض
Turn the view a little: from straight above the height cannot be dragged=لف العرض شوية: من فوق بالظبط مينفعش تسحب الارتفاع
This PC has no WebGL: the 3D view shows wire lines. Everything else works the same.=الجهاز ده مفيهوش WebGL: الـ 3D هيظهر خطوط بس، وكل حاجة تانية شغالة عادي.
The graphics driver was reset - the 3D view restarts by itself=كارت الشاشة عمل Reset - الـ 3D بيرجع لوحده
Give it a name=اديله اسم
Straight sides=أضلاع مستقيمة
That does not apply to the selected item(s)=مش بينطبق على المحدد
That distance is larger than the shape=المسافة أكبر من الشكل
There is only one way along the lines to here=مفيش غير طريق واحد على الخطوط لحد هنا
Click on an edge line of the pipe=دوس على خط من خطوط الماسورة
Both clicks are on the same line: click on the opposite edge.=الضغطتين على نفس الخط: دوس على الخط اللي قصاده
Click on the two edge lines of the pipe (zoom in for a small one).=دوس على خطين الماسورة (قرّب للماسورة الصغيرة)
Class (all)=النوع (للكل)
Z0 bottom (m)=القاع Z0 (م)
Bottom (m)=القاع (م)
Elbow R (×D)=نصف قطر الكوع (×D)
include=داخل في الشغل
Zoom=قرّب عليه
In the coverage=في التغطية
Solid - blocks the view=مصمت - بيحجب الرؤية
Semi-open (grating, fence, louver)=نص مفتوح (Grating، سور، Louver)
Reference only - never blocks=مرجع بس - مش بيحجب
Change the type to=غيّر النوع لـ
choose…=اختار…
Solid wall=حيطة مصمتة
Firewall=حيطة ضد الحريق (Firewall)
Blast wall=حيطة ضد الانفجار (Blast wall)
Partition=قاطوع
Acoustic wall=حيطة عازلة للصوت
Flat roof=سقف مستوي
Pitched / gable roof=سقف جمالون
Sloped / lean-to roof=سقف مايل
Vaulted roof=سقف مقبب
Sunshade / canopy=مظلة
Solid deck=أرضية مصمتة (Deck)
Platform (solid)=منصة مصمتة
Mezzanine=ميزانين
Concrete slab=بلاطة خرسانة
Equipment plinth=قاعدة معدة
Terrain pad=أرض مستوية (Pad)
Extruded outline=شكل بارتفاع
Outline with sloping top=شكل سطحه مايل
Ramp=منحدر (Ramp)
Earth berm / embankment=ساتر ترابي
Bund wall / dike=حيطة Bund / Dike
Curb=بردورة
Trench / drainage channel=ترنش / مجرى صرف
Steel grating deck=أرضية Grating
Wire mesh fence=سور سلك
Handrail / guardrail=درابزين
Louver bank=شبابيك Louver
Staircase=سلم
Ladder=سلم بحّاري
Open truss / bracing=جمالون مفتوح / Bracing
Vertical storage tank=خزان رأسي
Vertical vessel=وعاء رأسي
Horizontal vessel / drum=وعاء أفقي / Drum
Horizontal separator=فاصل أفقي
Bullet tank=خزان Bullet
Sphere / Hortonsphere=خزان كروي
Column / tower=برج
Reactor=مفاعل
Stack=مدخنة
Flare stack=شعلة (Flare)
Box / package=صندوق / Package
Cabinet / panel=كابينة / لوحة
Control shelter=غرفة تحكم (Shelter)
E-house=غرفة كهربا (E-house)
Transformer=محول
Equipment skid=معدات على Skid
Shell & tube exchanger=مبادل Shell & tube
Air cooler (fin-fan)=مبرد هواء (Fin-fan)
Pump=طلمبة
Compressor=ضاغط
Turbine=توربينة
Motor=موتور
Generator=مولد
Pipe-rack bent (portal frame)=إطار Pipe rack
Rack longitudinal beams=كمرات Pipe rack الطولية
Pipe bundle=حزمة مواسير
Pipe=ماسورة
Elbow=كوع
Tee / branch=تي / فرع
Lateral 45°=فرع 45°
Reducer=مسلوب (Reducer)
Flange joint=وصلة فلانشات
Blind flange=فلانشة مصمتة (Blind)
End cap=طبة (Cap)
Manifold=مانيفولد
Metering skid=Skid قياس
Hose station=محطة خراطيم
Loading arm=ذراع شحن (Loading arm)
Vent=فنت (Vent)
Open drain=درين مفتوح
Save as preset=احفظه كمقاس جاهز
Drag the bend points in the plan, drag a round mid-point to add a bend, double-click a bend to delete it.=اسحب نقط الكيعان في المسقط، اسحب نقطة النص المدوّرة تضيف كوع، ودبل كليك على الكوع يمسحه.
outside diameter:=القطر الخارجي:
· steel OD:=· قطر الصلب:
· bottom of pipe:=· قاع الماسورة:
· top of pipe:=· أعلى الماسورة:
· length:=· الطول:
· slope %:=· الميل %:
Detect3D input=بيانات Detect3D
Point 1=نقطة 1
Point 2=نقطة 2
In the 3D DXF: diagonal in plan: a box would block a whole rectangle; modelled in the 3D obstructions DXF=في الـ 3D DXF: مايلة في المسقط، والـ Box هيحجب مستطيل كامل؛ فاترسمت في 3D obstructions DXF
Sits on=واقف على
ground / independent=الأرض / مستقل
Type=النوع
flange pair=فلانشتين
blind flange=فلانشة مصمتة
end cap=طبة
Axis=المحور
horizontal=أفقي
vertical=رأسي
Ends=النهايات
flanged=بفلانشات
welded=ملحوم
Stem=الساق
to the left=ناحية الشمال
to the right=ناحية اليمين
up=لفوق
down=لتحت
Pipe is=الماسورة
Fluid=المائع
Pipe flange and neck at end 1=فلانشة الماسورة ورقبتها عند الطرف 1
Pipe flange and neck at end 2=فلانشة الماسورة ورقبتها عند الطرف 2
flanges, seals, vents ... as suggestions=فلانشات و Seals و Vents كاقتراحات
What it is: change the class or make it a library part=نوعه إيه: غيّر النوع أو خليه قطعة من المكتبة
a click takes everything that is connected to the line or pipe=دوسة واحدة تاخد كل اللي متصل بالخط أو الماسورة
Copy: click a base point, then each place (Ctrl+C / Ctrl+V, or hold Ctrl and drag)=نسخ: دوس نقطة أساس، وبعدين كل مكان (Ctrl+C / Ctrl+V، أو Ctrl مع السحب)
Push / pull: height and level=زوّد / قلّل: الارتفاع والمنسوب
Take the level from another item=خد المنسوب من عنصر تاني
Flip the normal / direction=اقلب الاتجاه
Lock / unlock=اقفل / افتح
AutoCAD colour=لون AutoCAD
as typed=زي ما كتبت
"""

# guide of each tool (HTML)
AR_G = {
    "pan": "اسحب عشان تتحرك، والعجلة للتكبير. اختار أداة وبعدين اضغط على الرسمة.",
    "select_s": "دوس على أي عنصر عشان تعدّله، أو اسحب حوالين كذا عنصر. كليك يمين لباقي الأوامر.",
    "select": "دوس على عنصر (<kbd>Alt</kbd> = عنصر واحد من المجموعة). اسحب <b>شمال ← يمين</b> = اللي جوه بالكامل، و<b>يمين ← شمال</b> = أي حاجة بتلمس. <kbd>Shift</kbd>/<kbd>Ctrl</kbd> تضيف أو تشيل · <kbd>Tab</kbd> العنصر اللي بعده · <kbd>M</kbd> نقل · <kbd>Delete</kbd> مسح · كليك يمين = القايمة.",
    "tpipe": "<b>دوس على أي خط في الماسورة</b>: بيتبعها كلها مع الأكواع والمحابس والفلانشات لحد آخرها. المقاس بيتقري من الرسمة.",
    "cline": "دوس على ماسورة مرسومة بخط واحد: بيتبعها لحد التفريعة اللي بعدها. المقاس من خانة \"المقاس\".",
    "route": "دوس على أكواع الماسورة. اكتب <kbd>2.5</kbd> أو <kbd>2.5&lt;90</kbd> لطول وزاوية، و<kbd>Z</kbd> وبعدين المنسوب لجزء رأسي. <kbd>Enter</kbd> = إنهاء، <kbd>Backspace</kbd> = تراجع عن نقطة.",
    "move": "حدد العناصر الأول. دوس على <b>نقطة البداية</b> وبعدين <b>الهدف</b>، أو اكتب <kbd>dx,dy</kbd> أو <kbd>dx,dy,dz</kbd> و<kbd>Enter</kbd>.",
    "copy": "حدد العناصر الأول. دوس على <b>نقطة البداية</b> وبعدين كل <b>مكان</b> عايز فيه نسخة. <kbd>Esc</kbd> = إنهاء.",
    "rotate": "حدد العناصر الأول. دوس على <b>المركز</b>، وبعدين اكتب الزاوية (درجات، عكس عقارب الساعة) و<kbd>Enter</kbd>.",
    "scale": "دوس على نقطة البداية، وبعدين اكتب المعامل (مثلاً <kbd>1.5</kbd>) و<kbd>Enter</kbd>.",
    "mirror": "دوس على نقطتين على خط المرآة.",
    "window": "اسحب مستطيل حوالين منطقة الدراسة (الجزء ده بس اللي هيتستخدم).",
    "origin": "دوس على نقطة الأصل المحلية (0,0)، مثلاً الركن الجنوبي الغربي للسور.",
    "pick": "<b>حرّك على الرسمة ودوس</b>: الماسورة أو المحبس أو الفلانشة أو الخزان أو القاعدة بتتعرف بمقاسها وزاويتها ومنسوبها. البرتقالي = اللي الضغطة هتعمله. النوع غلط؟ غيّره من الشريط تحت العنصر.",
    "walk": "دوس على الأركان على الحد. <b>الخط الأخضر</b> = الطريق اللي الضغطة هتاخده، و<b>المساحة الخضرا</b> = الشكل اللي <kbd>Enter</kbd> هيقفله. <kbd>Tab</kbd> = طريق تاني، <kbd>Shift</kbd> = خط مستقيم، <kbd>Backspace</kbd> = تراجع. للقفل: أول ركن أو <kbd>Enter</kbd> أو <kbd>C</kbd> أو كليك يمين.",
    "entity": "دوس على Polyline مقفول أو دايرة: بيتاخد زي ما هو (الدايرة = أسطوانة رأسية).",
    "box": "اسحب أو دوس على ركنين. اكتب العرض والعمق (<kbd>Tab</kbd> = الخانة اللي بعدها). \"من\" بتختار الأركان أو المركز أو ضلع مايل.",
    "circle": "دوس على المركز وبعدين نصف القطر (أو اكتبه). الشكل من الشريط: أسطوانة رأسية أو كرة أو Riser.",
    "poly": "دوس على الأركان، أو اسحب للرسم الحر. دوس على أول ركن أو كليك يمين = قفل. اكتب الطول والزاوية في أي وقت.",
    "wall": "دوس على خط الحيطة؛ كليك يمين = إنهاء، ودوس على أول نقطة = غرفة مقفولة. السُمك والارتفاع في الشريط فوق.",
    "arcwall": "دوس على البداية، والنهاية، وبعدين نقطة على القوس.",
    "drum": "دوس على طرفي المحور. المنسوب = أسفل الوعاء، والقطر في الشريط.",
    "stairs": "دوس على أسفل السلم وبعدين أعلاه. الارتفاع = الصعود الكلي. للمنحدر استخدم ارتفاع درجة صغير (0.05 م).",
    "rack": "دوس على خط محور الحامل؛ كليك يمين = إنهاء. الارتفاع = أعلى الحديد.",
    "zone": "دوس على ركنين لمنطقة الكشف. بتروح للدراسة لوحدها لما تكمّل.",
    "null": "دوس على ركنين للحجم اللي مش محتاج تغطية. بيتبع المنطقة اللي حواليه.",
    "pline": "دوس على نقط الخط. كليك يمين = إنهاء، ودوس على أول نقطة = مقفول. <kbd>A</kbd> = قوس، <kbd>L</kbd> = خط.",
    "cons": "دوس على النقط. مرجع بس: بيتمسك عليه ومش بيتصدّر.",
    "arc": "تلات ضغطات. \"بـ\" في الشريط بيغيّر الترتيب.",
    "mark": "دوس على نقطة (أو اكتب X, Y). العلامة مرجع بس.",
    "cut": "ارسم شكل الفتحة فوق السطح أو الحيطة. حدد أسطح الأول لو عايز تقطع دول بس.",
    "trim": "دوس على الجزء اللي عايز تشيله: بيتقص لحد أقرب تقاطع.",
    "extend": "دوس قريب من نهاية خط أو ماسورة: بيمتد للخط اللي بعده.",
    "break": "دوس على الخط أو الماسورة مكان القطع.",
    "offset": "دوس على عنصر، وحرّك ناحية ودوس (أو اكتب المسافة و<kbd>Enter</kbd>).",
    "fillet": "دوس على ركن لتدويره، أو على خطين منفصلين (نصف قطر 0 = يتوصلوا في ركن).",
    "chamfer": "دوس على ركن لشطفه.",
    "opening": "دوس على حيطة: الفتحة بتتقطع في سُمكها. الجلسة والعتب من أسفل الحيطة.",
    "split": "1) دوس جوه السطح. 2) دوس على نقطتين لخط القطع.",
    "level": "حدد أسطح أو مواسير الأول، وبعدين دوس على نص منسوب (EL / TOS / CL EL / B.O.P) واختار استخدامه.",
    "pipe2e": "دوس على <b>خط الماسورة الأول</b> وبعدين <b>الخط اللي قصاده</b>: الماسورة بتظهر قبل الضغطة التانية بمقاسها وطولها، وبتمشي مع الكوع. بعدها اسحب أي طرف بالماوس عشان تقصّر أو تطوّل.",
    "pipe": "دوس على بداية المحور وبعدين نهايته.",
    "valve": "<b>دوس على الماسورة أو على المحبس المرسوم فيها</b>: المقاس والزاوية والمنسوب من الماسورة. تقدر تسحب أطرافه بعد كده.",
    "leak": "دوس على الماسورة عند نقطة التسريب (بتاخد منسوب الماسورة).",
    "measure": "دوس على نقطتين؛ المقاس بيفضل على المسقط لحد <kbd>Esc</kbd>.",
    "lib_pt": "دوس مكان العنصر (أو اكتب X, Y): قطع المواسير بتاخد المقاس والزاوية المرسومين. <kbd>R</kbd> = لف 90°.",
    "lib_ax": "دوس على طرفي المحور، أو اكتب الطول والزاوية.",
    "lib_ln": "دوس على نقط الخط. كليك يمين = إنهاء.",
    "lib_ar": "دوس على ركنين، أو اختار \"Polyline\" من الشريط لأي شكل.",
    "make": "حدّد خطوط <b>حاجة واحدة</b> من الرسمة: اسحب <b>شمال ← يمين</b> = اللي جوه المربع بالكامل بس (أزرق)، و<b>يمين ← شمال</b> = أي حاجة بتلمسها (أخضر). دوسة = خط زيادة، و<kbd>Shift</kbd> = تشيل. <kbd>Enter</kbd> = ارسمها، و<kbd>Esc</kbd> = من الأول.",
    "3d": "3D: زرار الشمال = لف · اليمين = تحريك · العجلة = تكبير · دوس على مجسم تحدده.",
}

# messages with values: [regular expression, Arabic with $1 $2 ...]
AR_P = [
    [r"^(\d+) drawing lines? selected$", "$1 خط محدد من الرسمة"], [r"^(\d+) drawing line\(s\) taken out$", "اتشال $1 خط"],
    [r"^(\d+) long line\(s\) that leave it were not measured$", "$1 خط طويل خارج منها ما اتحسبش في المقاس"], [r"^(\d+) leak point\(s\) to confirm$", "$1 نقطة تسريب مستنية موافقتك"],
    [r"^points away from its (.+) pipe$", "الاتجاه بعيد عن الماسورة بتاعتها $1"], [r"^turned like (.+)$", "نفس اتجاه $1"], [r"^(\d+) pipes?$", "$1 ماسورة"],
    [r"^(\d+) x (.+)$", "$1 × {2}"], [r"^takes the place of (.+)$", "بدل $1"],
    [r"^reading the DWG with (.+)$", "بيقرا الـ DWG عن طريق $1"],
    [r"^(\d+) external reference\(s\) were not found beside this drawing\..*$", "$1 رسومات مرتبطة (XREF) مش موجودة جنب الرسمة دي. حط ملفاتها في نفس الفولدر وافتح الرسمة منه من زرار الاختيار، أو في AutoCAD: XREF ← Bind واحفظ الرسمة تاني."],
    [r'^"(.*)" is not a DXF or DWG drawing\.$', '"$1" مش رسمة DXF ولا DWG.'], [r"^(\d+) DWG file\(s\) written$", "اتكتب $1 ملف DWG"],
    [r"^Making the DWG files …$", "بيجهّز ملفات DWG …"], [r"^(\d+) items, (\d+) faces$", "$1 عنصر، $2 وجه"], [r"^Folder: (.+)$", "الفولدر: $1"],
    [r"^(\d+) candidates - accept the good ones in the Proposals panel$", "اتلقى $1 حاجة: وافق على الصح منها"], [r"^(\d+) item\(s\): (.+?) - Ctrl\+Z to undo$", "اتضاف $1 عنصر (Ctrl+Z يرجّعها)"],
    [r"^([\d.]+) m$", "$1 م"],
    [r"^(\w+): (\S+) pipe$", "$1: ماسورة $2"], [r"^CL (.+?) m as typed$", "المحور $1 م زي ما كتبت"], [r"^(\d+) of (\d+) items$", "$1 من $2 عنصر"],
    [r"^(\d+) surfaces? · (\d+) pipes?$", "$1 سطح · $2 ماسورة"], [r"^with (.+)$", "ومعاها {1}"], [r"^(\d+) flanges?, (\d+) valves?$", "$1 فلانشة و $2 محبس"],
    [r"^(\d+) valves?, (\d+) flanges?$", "$1 محبس و $2 فلانشة"], [r"^(\d+) flanges?$", "$1 فلانشة"], [r"^(\d+) valves?$", "$1 محبس"], [r"^Undo: (.+) \(Ctrl\+Z\)$", "تراجع: {1} (Ctrl+Z)"],
    [r"^In the 3D DXF: (.+?): modelled in the 3D obstructions DXF; the two points are only the box around it$", "في الـ 3D DXF: {1} مرسومة في 3D obstructions DXF؛ والنقطتين دول الصندوق اللي حواليها بس"],
    [r"^The plant is drawn (.+?) degrees off the axes\. Zones and equipment .*$", "الموقع مرسوم مايل $1 درجة. المناطق والمعدات صناديق على المحاور: اعدل الرسمة قبل التعرف على العناصر. التصدير بيرجع لنفس ميل الرسمة الأصلية."],
    [r"^Open gap of (.+?)\.?$", "فجوة مفتوحة $1"], [r"^Declared units \((.+?)\) give a plausible size \((.+?)\)\.$", "وحدات الملف ($1) بتدي مقاس منطقي ($2)."],
    [r"^(\d+) items?$", "$1 عنصر"], [r"^(\d+) items? selected$", "$1 محدد"], [r"^(\d+) selected$", "$1 محدد"],
    [r"^(\d+) errors? · (\d+) warnings?$", "$1 خطأ · $2 تنبيه"], [r"^(\d+) warnings?$", "$1 تنبيه"], [r"^(\d+) errors?$", "$1 خطأ"],
    [r"^(\d+) surfaces? · (\d+) pipes/valves · (\d+) leaks? · (\d+) candidates?$", "$1 سطح · $2 ماسورة/محبس · $3 تسريب · $4 مقترح"],
    [r"^All (\d+)$", "الكل $1"], [r"^Pending (\d+)$", "مستني $1"], [r"^Confirmed (\d+)$", "مؤكد $1"], [r"^Rejected (\d+)$", "مرفوض $1"],
    [r"^Suggested (\d+)$", "مقترح $1"], [r"^Warnings (\d+)$", "تنبيهات $1"], [r"^Accept ≥ (\d+)%$", "اقبل ≥ $1%"], [r"^(\d+) sides$", "$1 ضلع"],
    [r"^Select items first \(V\), then (.+)$", "حدد عناصر الأول (V)، وبعدين {1}"], [r"^Opened (.+)$", "اتفتح $1"],
    [r"^(\S+) added(.*)$", "$1 اتضاف$2"], [r"^(\d+) selected item\(s\) updated$", "$1 عنصر اتعدل"], [r"^Already traced as (.+)$", "مرسوم قبل كده باسم $1"],
    [r"^Already in the model: (.+?) - it is selected now$", "موجود في الموديل: $1 - اتحدد دلوقتي"],
    [r"^Work level Z = (.+)$", "منسوب الشغل Z = $1"], [r"^Layout: (.+)$", "الترتيب: {1}"], [r"^Preset saved: (.+)$", "المقاس اتحفظ: $1"],
    [r"^([✓✕]) the two lines of the pipes are a standard outside diameter apart \((\d+%) of (\d+)\)$", "$1 المسافة بين خطين المواسير قطر خارجي قياسي ($2 من $3)"],
    [r"^([✓✕]) the size of (\d+) items with a tag$", "$1 مقاس $2 معدات عليها Tag"], [r"^([✓✕]) (\d+) texts are written in feet and inches$", "$1 $2 نصوص مكتوبة بالقدم والبوصة"],
    [r"^([✓✕]) (\d+) dimension\(s\) of the drawing say so$", "$1 $2 من أبعاد الرسمة بتقول كده"], [r"^([✓✕]) the note (.+)$", "$1 الملاحظة $2"],
    [r"^Matched two parallel lines (\d+) mm apart = no standard size.*$", "خطين متوازيين بينهم $1 مم، مش مقاس قياسي"], [r"^Matched two parallel lines (\d+) mm apart = (.+?) (?:->|→) .*$", "خطين متوازيين بينهم $1 مم = $2"],
    [r"^Matched ([\d.]+) m gap in both pipe edges.*?(?:->|→) (.+?)(?: candidate)?$", "فتحة $1 م في خطين الماسورة: {2}"], [r"^Matched circular closed line Ø([\d.]+)m.*?(?:->|→) (.+?)(?: candidate)?$", "دايرة قطرها $1 م: {2}"],
    [r"^Matched (?:rectangular |long thin )?closed outline ([\d.]+ x [\d.]+) m.*?(?:->|→) (.+?)(?: candidate)?$", "شكل مقفول $1 م: {2}"], [r"^recognised: (.+)$", "اتعرّف عليه: {1}"],
    [r"^(\d+) legs/bends$", "$1 جزء"], [r"^(\d+) reducers?$", "$1 مسلوب"], [r"^(\d+ (?:valve|flange|reducer)s?), (\d+ .+)$", "{1} و {2}"],
    [r"^(\d+) leak proposals? \(valves/flanges\) in the Leak sources tab$", "نقط تسريب مقترحة: $1"],
    [r"^Export finished, all DXF checks passed\. Folder: (.+)$", "التصدير خلص وكل فحوصات الـ DXF سليمة. الفولدر: $1"],
    [r"^Export finished, but a DXF check found a problem: see Setup, step 7\. Folder: (.+)$", "التصدير خلص، بس فحص الـ DXF لقى مشكلة: بص في Setup خطوة 7. الفولدر: $1"],
    [r"^layer name says '(.+)'$", "اسم الطبقة: $1"], [r"^CL (.+?) m: joins (\S+)$", "المحور $1 م، راكبة على $2"],
    [r"^The file says: (.+)$", "الملف نفسه مكتوب فيه: $1"],
    [r"^(.+?): (\d+) points are needed$", "{1}: محتاج $2 نقط"], [r"^Uploading (.+)$", "بيرفع $1"], [r"^Distance (.+)$", "المسافة $1"],
    [r"^No closed area here: the lines are open\. The nearest gap is (.+?) - click its mark to bridge it\.$",
     "مفيش مساحة مقفولة هنا: الخطوط مفتوحة. أقرب فجوة $1 - دوس على علامتها تتقفل."],
]

_T = dict(line.split("=", 1) for line in AR_T.strip().splitlines() if not line.startswith("="))
_T.update({  # texts that hold a "=" themselves
    "1 = 1 millimetre": "1 = 1 مليمتر", "1 = 1 centimetre": "1 = 1 سنتيمتر", "1 = 1 metre": "1 = 1 متر", "1 = 1 foot": "1 = 1 قدم", "1 = 1 inch": "1 = 1 بوصة",
    "zoom (100% = whole window)": "التقريب (100% يعني الرسمة كلها)",
    "auto = the tool decides from the drawing: what is drawn there, its layer, and the same shapes you already have. Any class can be chosen here": "auto يعني البرنامج يقرر من الرسمة: اللي مرسوم هناك، والطبقة، والأشكال اللي زيها عندك. وتقدر تختار أي نوع من هنا",
    "CAD Creation in Detect3D: the same numbers as in the exported Excel": "CAD Creation في Detect3D: نفس الأرقام اللي في ملف الـ Excel",
    "Drawn flange OD (0 = by class)": "قطر الفلانشة المرسوم (0 يعني حسب الـ Class)",
    "Drawn thickness (0 = by class)": "التخانة المرسومة (0 يعني حسب الـ Class)",
    "Drawn flange thickness (0 = by class)": "تخانة الفلانشة المرسومة (0 يعني حسب الـ Class)",
    "Length, end to end (0 = standard)": "الطول من الطرف للطرف (0 يعني القياسي)",
    "A click on a pipe (Smart pick, Trace pipe) also makes the valves, flanges and reducers drawn on it. Off = the pipe alone.": "الدوسة على ماسورة بتعمل كمان المحابس والفلانشات والمسلوبات اللي مرسومة عليها. مقفول = الماسورة لوحدها.",
})

JS_AR = r"""
// ============================================================== language: English page, Arabic on the way to the screen
window.AR=(()=>{ try{ return (localStorage.getItem('fg_lang')||(/embed=1/.test(location.search)?'ar':'en'))==='ar'}catch(e){ return false} })();
const AR_T=%T%, AR_G=%G%, AR_P=%P%.map(([r,t])=>[new RegExp(r),t]);
function tr(s){ if(!AR||!s) return s; const m=/^(\s*(?:[▸✓⬚+●•]\s*)?)([\s\S]*?)(\s*(?:[▾…]|\((?:Ctrl|Shift|[A-Z]\w{0,2})[^)]*\))?\s*)$/.exec(s), k=s.trim().replace(/\s+/g,' '); if(!/[A-Za-z]/.test(k)) return s;
  const one=t=>Object.prototype.hasOwnProperty.call(AR_T,t)?AR_T[t]:null; let r=one(k); if(r==null&&m){ const q=one(m[2].replace(/\s+/g,' ')); if(q!=null) return m[1]+q+m[3]}
  if(r==null){ const c=/^(.+?)( · |: )(.+)$/.exec(k); if(c){ const a=one(c[1]), b=one(c[3]); if(a!=null&&b!=null) r=a+c[2]+b} }
  if(r==null) for(const [x,t] of AR_P){ const g=x.exec(k); if(g){ r=t.replace(/\$(\d)/g,(_,i)=>g[i]||'').replace(/\{(\d)\}/g,(_,i)=>(g[i]?tr(g[i]):'')); break} }
  if(r==null&&k.includes(' · ')){ const u=/^(.*?)( - Ctrl\+Z to undo)?$/.exec(k), l=u[1].split(' · '), q=l.map(t=>{ if(!/[A-Za-z]/.test(t)) return t; const o=tr(t); return o===t?null:o}); if(q.some((t,i)=>t!=null&&t!==l[i])) r=q.map((t,i)=>t==null?l[i]:t).join(' · ')+(u[2]?' (Ctrl+Z يرجّعها)':'')}
  return r==null?s:(/^\s/.test(s)?' ':'')+r+(/\s$/.test(s)?' ':'')}
if(AR){ document.documentElement.classList.add('ar-ui'); const st=document.createElement('style'); st.textContent='.ar-ui #empty h2,.ar-ui #empty p{direction:rtl}.ar-ui button,.ar-ui label,.ar-ui .hint,.ar-ui .kv,.ar-ui h4,.ar-ui option,.ar-ui .nt,.ar-ui td,.ar-ui th,.ar-ui input[type=text]{unicode-bidi:plaintext}.ar-ui #toast{direction:rtl;text-align:right}.ar-ui #guide{direction:rtl;text-align:right}.ar-ui{font-family:"Segoe UI",Tahoma,sans-serif}'; document.head.appendChild(st);
  const SKIP='script,style,kbd,.brand,textarea,#status,#sb_xyz,#sb_w,.ar,.ar2,[data-notr]', txt=n=>{ const p=n.parentElement; if(!p||p.closest(SKIP)) return; const o=n.nodeValue, t=tr(o); if(t===o) return; if(p.tagName==='OPTION'&&!p.hasAttribute('value')) p.setAttribute('value',o.trim()); n.nodeValue=/[A-Za-z0-9]/.test(t)&&p.matches('.hd,a')?'\u2067'+t+'\u2069':t},
   att=e=>{ for(const a of ['title','placeholder']){ const o=e.getAttribute(a); if(o){ const t=tr(o); if(t!==o) e.setAttribute(a,t)} } },
   walk=r=>{ if(r.nodeType===3) return txt(r); if(r.nodeType!==1) return; const w=document.createTreeWalker(r,NodeFilter.SHOW_TEXT); let n; const l=[]; while(n=w.nextNode()) l.push(n); l.forEach(txt); att(r); r.querySelectorAll('[title],[placeholder]').forEach(att)};
  walk(document.body); new MutationObserver(l=>{ for(const m of l){ if(m.type==='characterData') txt(m.target); else if(m.type==='attributes') att(m.target); else m.addedNodes.forEach(walk)} }).observe(document.body,{subtree:true,childList:true,characterData:true,attributes:true,attributeFilter:['title','placeholder']});
  const g0=guide; guide=h=>{ const k=view==='3d'&&['select','pan'].includes(mode)?'3d':MK.on?'make':mode==='select'&&document.body.classList.contains('simple')?'select_s':mode; g0(S&&S.open&&!(xform&&xform.base)&&!(mode==='split'&&splitT)&&!(mode==='pipe2e'&&pipeP1)&&AR_G[k]||tr(h))}; setGuide() }
window.addEventListener('storage',async e=>{ if(e.key==='fg_lang'){ try{ await flushSave()}catch(x){} location.reload()} });
"""


def build() -> str:
    import json
    from ..core.type_registry import REGISTRY
    for t in list(REGISTRY._t.values()):                      # the names in the library carry their Arabic
        for en, ar in [(t.label, t.ar)] + [(p["label"], p.get("ar")) for p in t.params]:
            if ar:
                _T.setdefault(en, ar)
    d = lambda v: json.dumps(v, ensure_ascii=False, separators=(",", ":"))  # noqa: E731
    return JS_AR.replace("%T%", d(_T)).replace("%G%", d(AR_G)).replace("%P%", d(AR_P))
