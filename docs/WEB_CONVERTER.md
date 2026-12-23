<div dir="rtl">

# أداة DXF ← Detect3D (واجهة ويب محلية)

أداة محلية تأخذ أي رسمة DXF وتُخرج ملفات جاهزة لـ Detect3D: رسمة 2D نظيفة بالإحداثيات المحلية، ونموذج 3D للعوائق، وجدول عناصر CAD Creation، ومصادر التسريب. الأداة عامة لأي مشروع وأي شكل خطوط أو معدات. المهندس يرسم الأسطح بنفسه بأدوات سريعة تلتصق بخطوط الرسمة، ولكل سطح ارتفاعه الخاص. الاقتراح الأوتوماتيكي اختياري، ولا يدخل أي مقترح في الملفات إلا بعد قبوله.

## التشغيل

- من الـ EXE: شغّل `FG_Mapping_Suite.exe` عادي، واختار **«الرسمة»** من الشريط الجانبي. الأداة جوه البرنامج الرئيسي، وزر **Browse…** بيفتح شباك اختيار الملف بتاع Windows.
- بعد ما تخلص: زر **«⇨ Send to study»** (أو «استيراد من الرسمة» في مساحة «المصنع») بينقل المواسير (كل جزء مستقيم كخط)، والمحابس، والأسطح/الأوعية (عوائق)، ومصادر التسريب المؤكدة للدراسة. التكرار بيستبدل اللي اتنقل قبل كده، مش بيكرره.
- في المتصفح بدل الشباك المستقل: `FG_Mapping_Suite.exe --web` (أو `python -m fgsuite.web [drawing.dxf] [--port 8765] [--workdir DIR]`). الأداة لوحدها على `/draw`.

### المواسير بكل أنواعها (v5)

| الأداة | الاختصار | الاستخدام |
|---|---|---|
| Trace pipe | `T` | كليك واحدة على أي ماسورة (خطين أو خطين وخط منتصف): بيمشي معاها في الاتجاهين عبر الأكواع (ARC أو زاوية حادة) والمحابس والفلنجات (فجوات) لحد الـ tee أو نهاية الخط، ويحسب الـ OD والـ NPS. الفجوات ممكن تتسجل كمصادر تسرب مقترحة |
| Centre line | `K` | كليك على خط منتصف (خط واحد / isometric) فيتتبع السلسلة كلها |
| Route | `R` | ارسم أي مسار: كليكات، أو اكتب طول (`5`) أو طول وزاوية (`5<90`)، و`z4.5` لجزء رأسي (riser). الأكواع بنصف قطر `×D` من الإعداد. `Enter` أو دبل كليك للإنهاء |
| Pipe by edges | | كليك على الحافتين (الطريقة القديمة) |

### أي شكل

اختار الشكل قبل الرسم أو حوّل المحدد: منشور (أي مضلع × ارتفاع)، أسطوانة رأسية، أسطوانة أفقية (بايب/وعاء أفقي)، كرة، أو riser. الفئة حرة (اكتب أي اسم، وبيتعمل لها layer خاص في الـ 3D DXF).

### التحديد والمجموعات

`Ctrl+A` الكل، سحب من الشمال لليمين = اللي جوه بالكامل، ومن اليمين للشمال = أي حاجة بيلمسها. `Shift`/`Ctrl`+كليك للإضافة. `Ctrl+G` يجمع المحدد في مجموعة (كليك على أي عنصر بيحدد المجموعة كلها، و`Alt`+كليك لعنصر واحد)، `Ctrl+Shift+G` يفك. `M` تحريك، `C` نسخ، `O` لف، `Ctrl+D` تكرار.

المتصفح يفتح تلقائياً على `http://127.0.0.1:8765`. البرنامج يعمل على الجهاز فقط، ولا يرسل أي بيانات للخارج. مجلد العمل الافتراضي هو `FG_Converter` في مجلد المستخدم.

## الخطوات

| # | الخطوة | ملاحظات |
|---|---|---|
| 1 | فتح الرسمة (مسار أو رفع ملف) أو تحميل جلسة | ملفات DWG بتتفتح مباشرة لو على الجهاز AutoCAD أو ODA File Converter |
| 2 | الوحدات، الـ window، نقطة الأصل، الدوران | الوحدات تُستنتج من أبعاد الرسمة لأن `$INSUNITS` كثيراً ما يكون خطأ. فعّل Snap لاختيار الأركان بدقة |
| 3 | دور كل layer | piping / equipment / building / structure / auto / annotation (يظهر في الـ 2D فقط) / hide (يُحذف). الدور يُخمَّن من اسم الـ layer ويمكن تعديله |
| 4 ★ | رسم الأسطح (Trace) | الخطوة الأساسية: ارسم كل سطح بارتفاعه (بلاطات، معدات، مباني، حفر، أسقف، إنشاءات...). التفاصيل في القسم التالي |
| 5 | المواسير والمحابس ومصادر التسريب | Pipe (edges): نقرة على حافة الماسورة ونقرة على الحافة الثانية (أو على خط المنتصف)، فيُحسب الـ OD ويُطابق بأقرب مقاس NPS. أداة Leak تلتصق بأقرب ماسورة |
| 6 | المراجعة في 3D | زر الماوس الأيسر للدوران، والأيمن للتحريك، والعجلة للتكبير. النقر على مجسم يحدد صفه في الجدول |
| 7 | التصدير | 2D DXF، و3D DXF، وملف xlsx، وCSV، وصورة مراجعة PNG، وملف الجلسة |

## رسم الأسطح (Trace)

![Trace](img/surface_trace_2d.png)

### أدوات الرسم

| الأداة | الاختصار | الاستخدام |
|---|---|---|
| Pick inside | `P` | حرّك الماوس داخل أي مساحة مغلقة فيظهر حدها، وانقر لإضافتها. الأداة تقفل الفجوات الصغيرة بين الخطوط تلقائياً وتعلّمها باللون الماجنتا |
| Walk edge | `W` | انقر على الأركان واحداً بعد الآخر. الـ snap يفضّل بالترتيب: طرف خط، ثم تقاطع، ثم منتصف، ثم أقرب نقطة، ثم عمودي. بعد أول ضلع تقترح الأداة متابعة الخط حتى الركن التالي: `Enter` أو `Space` للقبول، و`Tab` للتبديل بين التفرعات. يمكن كتابة طول (`5`) أو طول وزاوية (`5<90`) ثم `Enter`. للإقفال انقر على نقطة البداية أو اضغط `Enter`، و`Backspace` يلغي آخر نقطة |
| Closed entity | `E` | انقر على polyline مغلق أو دائرة (الدائرة تتحول إلى أسطوانة رأسية) |
| Rect | `R` | اسحب مستطيلاً، أو حدد ركناً واكتب الأبعاد |
| Split | `S` | ارسم خط قطع عبر سطح فينقسم إلى جزأين، ثم ارفع أو اخفض أي جزء |
| Level from text | `N` | انقر على نص منسوب (`EL +0.300` أو `TOS 2500` أو `H=` أو `CL EL` أو `B.O.P`...) واختر تطبيقه على السطح المحدد أو على الأسطح الجديدة |

أدوات مساعدة: `V` للتحديد، و`D` للقياس، و`F` لعرض الرسمة كاملة، و`F8` لتفعيل Ortho، و`Esc` للخروج من الأداة، و`Delete` لحذف المحدد، و`Ctrl+Z` / `Ctrl+Y` للتراجع والإعادة.

### الارتفاعات والعلاقات

لكل سطح: الاسم، والفئة (building / equipment / structure / slab / pit / roof / custom)، والبداية Z0، والارتفاع، والقمة Z1. تعديل الارتفاع يغيّر Z1، وتعديل Z1 يغيّر الارتفاع. يُسمح بـ Z0 سالب.

علاقة السطح بسطح آخر (عمود relation):

| العلاقة | المعنى |
|---|---|
| `-` (solid) | سطح مستقل: Z0 وZ1 كما هما مكتوبان |
| on top of (stack) | فوق السطح الأب: Z0 = قمة الأب، ويتحرك معه لو تغيّر ارتفاعه |
| raise | جزء من الأب بقمة مختلفة (درجة مرفوعة أو منخفضة). غطاء الأب يُقص مكانه |
| hole in (hole) | حفرة أو فتحة في الأب: حوائط من قاع الحفرة حتى قمة الأب، بدون غطاء |

لو فعّلت "drawn inside another surface" فأي سطح يُرسم داخل سطح آخر يوضع فوقه تلقائياً، والحفرة (pit) تصبح hole in. في نموذج الـ 3D لا يتكرر الغطاء: السطح الذي فوق سطح آخر ليس له غطاء سفلي.

### الجدول والتعديل الجماعي

حدّد صفوفاً (أو انقر على الأسطح في الرسمة) واستخدم شريط التعديل الجماعي: Include / Exclude، والفئة، وZ0، والارتفاع، وZ1، وOn top of... (ثم انقر على السطح الأب)، وIndependent، وDelete. تبويب Pipes & valves يتيح تعديل الـ NPS وارتفاع خط المنتصف لعدة مواسير معاً.

### الجديد في الإصدار 7.7: عنصر من خطوط الرسمة

1. اضغط **«من الخطوط»** في الشريط (أو Shift+G، أو كليك يمين).
2. حدّد خطوط الحاجة زي AutoCAD، بالسحب أو بدوستين:
   - **من الشمال لليمين** (أزرق): اللي جوه المربع بالكامل بس.
   - **من اليمين للشمال** (أخضر متقطع): أي حاجة المربع بيلمسها.
   - كل مربع بيزوّد على اللي قبله، والدوسة بتزوّد خط، و**Shift** بيشيل، و**Esc** بيبدأ من الأول.
3. اللوحة بتقترح النوع وبتملا المقاسات والـ Tag من الرسمة. القيم اللي عليها إطار أزرق متقاسة، وأي قيمة تكتبها بإيدك هي اللي بتمشي. تقدر تختار أي نوع من المكتبة، وتكتب المادة والضغط والحرارة.
4. **Enter** أو «ارسمها». خطوط الرسمة نفسها مش بتتغير، و Ctrl+Z واحدة بترجّع كل حاجة.

- **كذا حاجة زي بعض** (4 خزانات مثلاً): كل واحدة بتبقى عنصر لوحدها.
- **ماسورة:** الخطين بيبقوا ماسورة واحدة بقطرها والكيعان والبلوف والفلانشات اللي عليها. الخط الواحد بيتاخد كخط محور، ومقاسه من رقم الخط المكتوب جنبه.
- **الخطوط الطويلة** اللي معدّية على المربع بس (حيطة، منصة، ماسورة خارجة) مش بتدخل في المقاس، واللوحة بتقولك عددها.
- **لو الحاجة مرسومة قبل كده** بيسألك يحط الجديدة بدلها.
- العنصر بيروح للدراسة زي أي عنصر البرنامج اتعرّف عليه: نوع، مادة، ونقط تسريب مستنية موافقتك.

### الجديد في الإصدار 7.6: DWG وسرعة

- **فتح DWG:** اسحب الملف أو اختاره زي الـ DXF بالظبط. البرنامج بيعمل نسخة DXF مؤقتة ويقراها، والملف الأصلي مش بيتلمس. لو الـ DWG اتحفظ تاني، النسخة بتتعمل من جديد لوحدها.
- **تصدير DWG:** خيار **«ملف DWG جنب كل DXF»** في خطوة التصدير (شغال لوحده). نفس الكلام في لوحة توزيع الكواشف وملف الكواشف. كل DWG بيتقرا مرة تانية للتأكد إنه كامل قبل ما يتسلّم.
- **بيستخدم إيه؟** بالترتيب: AutoCAD Core Console، بعده ODA File Converter (مجاني من موقع Open Design Alliance)، بعده AutoCAD نفسه. لو مفيش ولا واحد، الـ DXF بيطلع عادي والبرنامج بيقولك تعمل إيه.
- **شغل كتير على نفس الرسمة:** بيتبعت العنصر اللي اتغير بس، والملف بيتحفظ في الخلفية.
- **الزوم في الـ 3D:** بيقرّب لحد السطح اللي تحت الماوس، ولو مفيش حاجة تحته بيكمّل لقدام.

### الجديد في الإصدار 6.8: اللودنج آرم والمحابس

- **اللودنج آرم:** كليك على أي جزء كبير من قاعدته (المربع أو الدايرة) بيحطه على عموده بالظبط. اتجاهه عكس الماسورة اللي بتغذيه، ولو مرسوم مفرود بياخد اتجاهه وطوله من الرسمة. لو لفّيت واحد أو غيّرت طوله بإيدك، اللي بعده على نفس الطبقة بيطلع زيه. لو الاتجاه مش باين في الرسمة، الرسالة بتقولك تكتب **Turned °**.
- **Send to study:** البلوف والفلانشات والريديوسرات بتتنقل لخانة **المحابس والقطع** بدل العوائق، بنفس شكلها في الـ 3D وفي حساب التغطية وفي ملفات الدراسة. الدراسات القديمة بتتحول لما تعمل Send to study تاني.

### الجديد في الإصدار 6.7: بلوف وفلانشات لوحدها، وسرعة

- **كليك واحد على الماسورة** بـ Smart pick أو Trace pipe بيعمل الماسورة ومعاها البلوف والفلانشات والريديوسرات المرسومة عليها وعند طرفيها، وكلها في خطوة Undo واحدة. لو عايز الماسورة لوحدها شيل علامة **with fittings** من الشريط اللي فوق.
- **البلف** بيتقري بأجزاؤه كلها: جسمه وفلانشاته ورقبة اللحام، بأي زاوية. الأنواع: ball وcheck وbutterfly وgate، بفلانشات أو ملحوم. والرمز المعتاد (مثلثين راس في راس) بلف واحد، بدايرة أو من غيرها. طوله من اللحام للحام زي المرسوم.
- **الفلانشة** بتاخد قطرها وسمكها ورقبتها من الرسمة. الدعامات (clamps) مش بتتحسب فلانشات.
- **القطع القصيرة** بين فلانشة وبلف أو ريديوسر بتبقى ماسورة بمقاسها.
- **اقتراحات التسريب** بتطلع بس عند فتحة مفيش عليها وصلة معروفة. المكان اللي ماسورة تانية معدّية فوقه مش بيتحسب.
- **السرعة:** بعد أي تعديل البرنامج بيحسب المجسمات اللي اتغيرت بس، والـ 3D بيترسم من جديد لما يتغير بس.

### الجديد في الإصدار 6.6: رسم أذكى بالماوس

- **Smart pick:** حرّك الماوس واللي هيتعمل بيظهر برتقالي، وكليك بيعمله. الماسورة بتتبع كلها بكيعانها، والبلف والفلانشة والريديوسر بياخدوا مقاسهم من الرسمة، والدايرة خزان، ولودنج أرم لو اسم الطبقة بيقول كده.
- **النوع `auto`** بدل «equipment» دايماً: بيتحدد من اسم الطبقة ودورها والشكل، والرسالة بتقول ليه. لو غلط، غيّره من الشريط اللي تحت العنصر (أول زرار فيه)، والبرنامج بيعرض يغيّر اللي زيه كمان ويمشي على اختيارك في الجديد.
- **المقابض** على العنصر المحدد:
  - الماسورة: معيّن القطر (أو اسحب من أي حتة في حافتها) بيقف على المقاسات القياسية، و`Alt` = أي مقاس. الأطراف والأكواع بتتسحب، وعلامة `+` بتكمّل الماسورة من نفس الطرف. `Alt` + سحب نص الضلع = ينقل الضلع.
  - البلف والريديوسر وباقي القطع: كل طرف بيروح مكان ما تسحبه بأي زاوية والطرف التاني ثابت، وكل قطر في الريديوسر لوحده.
  - المعدات والأسطح: الطول والعرض من الجوانب، ونصف القطر للدواير، والدوران والنقل للكل.
- **تحط قطعة من المكتبة:** كليك على شكلها المرسوم = بتاخد مقاسه، أو اسحب من طرف لطرف.
- **الارتفاع التلقائي:** الماسورة الجديدة بتاخد ارتفاع الماسورة أو البلف اللي بتلمسه، وإلا آخر `CL Z` كتبته. المعدة اللي فوق سطح بتقف عليه. لو كتبت رقم، رقمك هو اللي بيتاخد. لإلغاء ده شيل علامة `auto level`.
  - زرار **Take the level from another item** بياخد الارتفاع من عنصر تاني (نفس المحور، نفس القاع، أو فوقه).
  - لما تغيّر ارتفاع ماسورة، البرنامج بيعرض يظبط البلوف والقطع المتصلة بيها معاها.
- **النسخ:** زرار Copy تحت العنصر، أو `Ctrl+C` / `Ctrl+X` / `Ctrl+V`، أو `Ctrl` + سحب.
- **واجهة أهدى:** الاختيارات اللي نادراً ما تحتاجها بقت ورا زرار `⋯ options`.

### الجديد في الإصدار 6.5: ارتفاع المواسير من الرسمة

- **المواسير المرسومة 3D** بتاخد ارتفاعها وميلها والأجزاء الرأسية من الرسمة لوحدها، في Centreline وTrace pipe وPipe by two edges وConvert والتعرّف التلقائي. الاختيار `Z from drawing` في الشريط اللي فوق، وشغال من الأول. الخط المرسوم على Z = 0 بياخد الـ CL اللي انت كاتبه.
  - مواسير فوق بعض: كل كليك في نفس المكان بياخد الدور اللي بعده.
  - لو الخط كمّل على ارتفاع تاني من غير ماسورة رأسية مرسومة، الماسورة بتقف عنده والرسالة بتقولك.
  - الارتفاع بيتاخد زي ما هو مرسوم. لو أرضية الرسمة على +100.000 مثلاً، نزّل المواسير بـ dZ.

### الجديد في الإصدار 6.4: استيراد الرسمات الصعبة

- **الطبقات المقفولة** في AutoCAD بتفتح مقفولة هنا كمان: ظاهرة، ومابتتحددش ومابتتتبعش. فك القفل من Layers لما تحتاجها.
- **الارتفاع المشترك** للرسمة هو الارتفاع اللي عليه أكتر العناصر. والخطوط اللي فوق بعض على ارتفاعات مختلفة (أدوار الرف) بتتقال لوحدها، مش «تكرار».
- **أسماء الطبقات العربي** (مواسير، تانك، مبنى، جدار، منطقة، مسار...) بتاخد الدور المناسب تلقائي.

### الجديد في الإصدار 6.3: واجهة الاستوديو

**العرض:** `2D Plan` و`Split` و`3D Orbit` و`Elevation` من الشريط العلوي. الماوس على عنصر في أي مكان (المسقط، الـ3D، الشجرة، الجدول) ينوّره في الباقي. كليك على صف في الجدول يحدد العنصر ويقرّب عليه في الـ2D والـ3D.

**القطاع:** في `Elevation` اختار الاتجاه S / N / E / W، وعلّم Section، واسحب الخط الأحمر في المسقط.

**شريحة الارتفاع (Z slice):** زر `Z` تحت المسقط. اللي بره الشريحة بيختفي ومابيتحددش، وده بيسهّل الشغل تحت الـ decks.

**مكعب الاتجاهات** في الـ3D: كليك على وش أو ركن. وتحته Perspective / Parallel. وطريقة العرض: Shaded + edges أو Wireframe أو X-Ray أو لون حسب حجب الرؤية.

**الشمال:** Layers، وModel (شجرة بالفئة أو الدور أو المنطقة، واسحب العنصر لفئة أو دور تاني)، وProposals (نسبة الثقة، قبول ورفض فردي أو جماعي، والمرفوض يرجع)، وDoctor (المشاكل أول بأول مع إصلاح بكليك).

**اليمين:** Properties وBox Pt وF&G وPresets وSetup. لو حددت كذا عنصر، القيم المختلفة بتظهر Mixed، واللي تكتبه بيتطبق عليهم كلهم.

**الجداول تحت:** CAD Creation، Box Point 1/2 (بيتعدل من الجدول)، Piping & Valves، Leak Sources، Proposals، Activity log. فيهم بحث، وترتيب بكليك على العنوان، وإخفاء أعمدة، ونسخ لـ Excel.

**الثيمات:** Dark CAD وLight Paper وBlueprint. لون خطوط الـ DXF بيتظبط لوحده عشان يبان على الخلفية.

**التقسيمات:** Digitize 2D وSplit 2D/3D وModel 3D وLeak Audit وCompact (1366×768). بتتحفظ لوحدها، وReset the layout يرجّعها.

**أوامر AutoCAD:** اكتب الاختصار وأنت واقف على الرسمة:

| اكتب | الأمر | اكتب | الأمر |
|---|---|---|---|
| `L` `PL` | خط | `M` `CO` | تحريك / نسخ |
| `REC` | مستطيل | `RO` `MI` `SC` | لف / عكس / تكبير |
| `C` `A` | دايرة / قوس | `J` | ضم |
| `TR` `EX` | Trim / Extend | `F` + Enter (أو `FI`) | Fillet |
| `O` | Offset | `CH` | Chamfer |
| `TRACE` `TP` | تتبع مساحة / ماسورة | `BP` | صندوق بنقطتين |
| `Z E` | عرض الكل | `U` `REDO` | تراجع / إعادة |
| `E` + Enter | مسح المحدد | | |

الاختصارات مابتشتغلش وأنت بتكتب في خانة. **اللي اتغير عن 6.2:** `O` بقى Offset (اللف بقى `RO`)، و`U` بقى تراجع (الـ Fillet بقى `F` ثم Enter). `F` لوحدها لسه بتعرض الكل.

**من غير شبابيك منبثقة:** الأسئلة والتحذيرات كروت في الركن وفيها زرار الحل.

### الجديد في الإصدار 6.2: مكتبة العناصر

**التبويب Library:** ابحث بالعربي أو الإنجليزي، اختار العنصر، اكتب مقاساته، وشوف شكله على الرسمة قبل ما تكليك. فيه عناصر بنقطة، وعناصر بكليكتين (طرفين المحور)، وعناصر على خط (حوائط، أسوار، مواسير)، وعناصر بمساحة (أرضيات، حفر، مناطق). `R` يلف 90° و`Shift+R` يلف 15°.

**المحابس والوصلات:** كليك جنب ماسورة وهي تاخد خطها ومقاسها ومنسوبها لوحدها.

**بعد الوضع:** كل المقاسات بتتعدل من الخصائص أو بالمقابض، وتقدر تغيّر نوع العنصر، وتضيف أبواب وشبابيك وفتحات في الحوائط.

**حجب الرؤية:** لكل عنصر: مصمت يحجب، أو شبه مفتوح (grating وأسوار وlouvers)، أو للعرض فقط. شبه المفتوح له اختيار في التصدير: الحديد الفعلي فقط، أو مصمت، أو يتشال.

**نقط التسريب:** Suggest leak points يقترح الفلنجات والسيلات والفنتات. كل اقتراح بيستنى قرارك في تبويب Zones: ✓ اعتماد أو ✕ رفض. النقطة مربوطة بالعنصر وبتتحرك معاه. المعتمد بس هو اللي بيدخل الدراسة.

**القوالب:** Save as preset يحفظ العناصر المحددة بمقاساتها ونقط التسريب بتاعتها في `presets.json` جوه فولدر الشغل. Export وImport لنقلها لجهاز تاني.

**المناطق:** درجة الخطورة، وارتفاع أوتوماتيك حسب كثافة الغاز. الـ null zone اللي بره أي منطقة بتظهر كتحذير في Checks.

**التعرف التلقائي:** تبويب Candidates بيعرض النوع المقترح ونسبة الثقة والسبب، وزرار يقبله كعنصر مكتبة.

**التصدير:** الوحدات (متر، قدم، مليمتر)، ونعومة الأشكال الدائرية، وتحذير لو الموديل اتغير بعد آخر تصدير.

### الجديد في الإصدار 6.1

**الخط الذكي (`L`):** كليكات متتالية ومعاها كتابة الطول أو الزاوية. وأنت بترسم: `A` ضلع قوس (كرّرها لتغيير طريقة القوس: مماسي، بـ3 نقط، نصف قطر ثابت)، `L` ضلع مستقيم، `C` إقفال، `F` يقلب ناحية السُمك، `Backspace` يمسح آخر نقطة، `Enter` أو `Space` إنهاء. من الشريط اختار الناتج: جسم بسُمك، سطح مقفول، أو خط مساعد. القوس بيفضل قوس وتقدر تعدّله بعد الرسم. وفيه كمان أداة قوس (`A`)، خط مساعد، وعلامة نقطة.

**التعديل:** Trim (`X`)، Extend (`Shift+X`)، Offset (`Y`)، Fillet (`U`)، Chamfer (`Shift+U`)، Break، Join (`J`)، Cut out (فتحة بأي شكل، بكامل الارتفاع أو بين منسوبين)، Door / window، Array (صفوف، على خط، حول مركز)، Align، Distribute، Subtract، Explode، Simplify. كل أمر بيوري الناتج قبل الكليك، وبيتراجع بـ`Ctrl+Z` واحدة.

**المقابض:** اسحب الركن، منتصف الضلع (يضيف ركن، ومع `Alt` يزق الضلع كله)، منتصف القوس، المركز، أو اليد الدائرية للّف (`Shift` = كل 15°). كليك يمين على ركن أو ضلع: مسح، إضافة، إحداثي بالظبط، خط ↔ قوس.

**التحديد:** من الشمال لليمين (أزرق) = اللي جوه بالكامل، والعكس (أخضر) = أي حاجة يلمسها. وكمان Lasso، مضلع، وخط Fence من خانة «by». `Tab` يبدّل بين العناصر اللي فوق بعض، والاسم بيظهر جنب الماوس. الفلتر بيفصل خطوط الرسمة عن المقترحات والعناصر المؤكدة.

**تحويل خطوط الرسمة:** كليك على أي خط في الـ DXF (أو Connected / Similar / Layer / Block)، اختار يبقى إيه (سطح، حائط، حفرة، أسطوانة، ماسورة...)، وشوف الناتج قبل Convert.

**التتبع:** Pick (`P`) فيه 3 طرق بـ`Tab`: المساحة اللي تحت الماوس، أقصر حلقة، أو الحد الخارجي، مع الاحتفاظ بالفتحات لو حبيت. الفجوات الأكبر من السماحية بتتعلّم بالمقاس، وكليك واحدة تقفلها (ملف الرسمة نفسه لا يتغير). Walk (`W`) بقى مغناطيسي: الخط الأخضر هو المسار اللي هيتاخد على خطوط الرسمة، وابعد عن الخطوط لو عايز ضلع حر.

**Geometry doctor** (تبويب Checks): فجوات، نسخ مكررة، أضلاع صفرية، أركان زيادة، حدود متقاطعة، نقط Z شاذة. مع Show وإصلاح بكليك، وتراجع واحد عن الكل.

**اختصارات اتغيرت عن 6.0:** `L` بقى الخط، ومسار الماسورة بقى `Q`.

**السماحيات:** كلها في ملف واحد `fgsuite/core/tolerances.py`. نصف قطر الالتقاط (6 أو 8 أو 10 بكسل) من زر `…` في الشريط السفلي.

### الجديد في الإصدار 6

**أدوات الرسم:** مضلع أو رسم حر (`G`)، مستطيل (`R`)، دائرة أو وعاء رأسي (`C`)، حائط (`B`)، حائط منحني، خزان أفقي (`H`)، سلالم، Pipe rack، مسار ماسورة (`Q`)، منطقة (`Z`)، منطقة مستثناة، نقطة تسرب (`I`). وللتعديل: تحريك (`M`)، نسخ (`Shift+C`)، لف (`O`)، Mirror، Scale، Split (`S`)، ودمج الأسطح المتلامسة من قائمة الكليك اليمين.

**كتابة الأرقام:** اكتب الطول والماوس في مكانه، و`Tab` ينقلك للخانة التالية. الوحدات مقبولة: `2500mm` و`2,5` و`8'6"` والأرقام العربية.

**الارتفاعات:** اختر Level من الشريط السفلي قبل الرسم، أو ارسم على وش عنصر في الـ 3D. مقابض الـ 3D تحرك العنصر وتغيّر سقفه وقاعدته.

**Layers:** إظهار وإخفاء، عرض layer واحد فقط، وقفل: الـ layer المقفول يظهر لكن لا يلتقطه الـ snap ولا التتبع.

**Checks:** يعرض العناصر اللي فيها مشكلة (حدود متقاطعة، ارتفاع صفر، ...) مع زر إصلاح.

**الربط بالدراسة:** أول مرة اضغط «استيراد من الرسمة». بعد كده أي تغيير في الرسمة ينتقل للدراسة لوحده لما تسيب مساحة الرسمة. اللي عدّلته أو مسحته في الدراسة بيفضل زي ما هو، وزر الاستيراد يرجّع كل شيء من الرسمة. لو الموديل اتغير بعد استيراد نتائج Detect3D، تظهر علامة «Detect3D ⚠» فوق.

**التغطية:** المحرك الداخلي بيحسب الحجب بالشكل الحقيقي للعنصر، مش بالصندوق المحيط بيه، فنسب التغطية ممكن تختلف عن الإصدار 5. لو عنصر لا يحجب الرؤية (سور شبك مثلاً)، شيل علامة "blocks the view".

**اختصارات اتغيرت عن 5.1:** `L` بقى مسار ماسورة (كان المنسوب، وبقى `N`)، و`B` حائط (كان المستطيل، وبقى `R`)، و`C` دائرة. `?` يعرض كل الاختصارات، و`Ctrl+K` كل الأوامر.

**حساسية الماوس:** كلها بالبكسل على الشاشة، فلا تتأثر بالزوم ولا بوحدات الرسمة. مكانها `SCREEN` في `fgsuite/core/tolerances.py`: snap 12، إمساك المقابض 9، الإقفال على نقطة البداية 10، زاوية polar ‏9، خطوط المحاذاة 7.

### الحساسية (Trace tolerances)

- Snap (افتراضي 10 مم): النقاط الأقرب من هذه المسافة تُعتبر نقطة واحدة.
- Gap (افتراضي 50 مم): الفجوات الأصغر من هذه المسافة تُقفل في Pick inside.
- "pipes do not cut areas" (مفعّل افتراضياً): خطوط layers المواسير لا تقسم المساحات، فالبلاطة التي تمر فوقها ماسورة تُختار كسطح واحد.

### المقترحات (Suggest)

زر Suggest اختياري. يقترح أسطحاً ومواسير من الرسمة، وكل ما يقترحه يظهر في تبويب Candidates بإطار متقطع. لا يدخل أي مقترح في الملفات إلا بعد قبوله (Accept).

### التعديل بعد الرسم

- اختار العنصر (`V` ثم كليك). هتظهر نقط زرقا على أركانه:
  - **اسحب الركن** عشان تحركه، والـ Snap شغال. `Shift` يخلي الحركة أفقي أو رأسي.
  - **اسحب النقطة المدورة** اللي في نص الضلع عشان تضيف ركن جديد.
  - **دبل كليك على ركن** عشان تمسحه.
  - **اسحب العنصر نفسه** عشان تحركه كله.
- الأسطوانة والكرة ليهم نقطة مركز ونقطة نصف قطر.
- المواسير ليها نقط عند الأكواع: تتسحب أو تتمسح، والنقطة اللي في نص الماسورة تضيف كوع جديد.
- **الشريط اللي فوق** (Shape / Class / Z0 / Height / Size / CL / Elbows) بيعدّل العنصر المحدد على طول. يعني لو رسمت سطح وغيرت الشكل من فوق، السطح نفسه بيتغير. ولو رجعته Extrusion، بيرجع لنفس الحدود اللي رسمتها.
- لوحة **Properties** على اليمين، فوق قائمة العناصر، فيها كل خصائص المحدد: الاسم، الكلاس، الارتفاعات، الشكل، القاعدة اللي واقف عليها، المقاس، الـ CL، ونصف قطر الكوع.
- كل تعديل بيترجع بـ `Ctrl+Z`.

**Walk:** بيمشي على الخط لوحده لحد أول تفرع (من غير ما يرجع على نفسه). قبل الإغلاق بيشيل النقط المكررة واللي على خط واحد. لو الحدود بتقطع نفسها، مش بيضيف سطح مقلوب، وبيقولك فين المشكلة. ولو عايز تمشي ركن ركن بنفسك، اقفل "follow lines".

**Trace pipe:** بياخد بس العرض اللي يطابق مقاس ماسورة قياسي، وبيتأكد إن الخطين موجودين بطول الماسورة. الحيطان ورموز المحابس والدواير مش بتتحسب مواسير.

**3D:** الحركة ناعمة. السحب يلف، والكليك اليمين يحرك الكاميرا، والعجلة تقرّب ناحية المؤشر، والدبل كليك يروح للعنصر. اسم العنصر بيظهر لما تقف عليه، وفيه مؤشر محاور في الركن.

### المراجعة في 3D

![3D](img/surface_trace_3d.png)

### إغلاق الأداة

زر Close tool يحفظ الجلسة ويوقف الخادم المحلي. الجلسات المحفوظة من النسخ السابقة تفتح بشكل عادي.

## ما يقترحه زر Suggest

- **مواسير**: خطان متوازيان المسافة بينهما تساوي OD قياسي، أو polyline عريض.
- **محابس**: فجوة طولها بين 0.2 و1.2 م في حافتي الماسورة.
- **معدات / مباني / إنشاءات**: أي شكل مغلق، سواء polyline مغلق أو حلقة من خطوط وأقواس منفصلة، حتى لو كان الشكل غير منتظم.
- **أوعية وخزانات**: دائرة نصف قطرها 0.25 م أو أكثر تتحول إلى أسطوانة رأسية.
- **مصادر تسريب**: دوائر صغيرة على الماسورة، والأطراف المفتوحة للمواسير الكبيرة. مصادر التسريب المؤكدة فقط هي التي تدخل الملفات.

### ما يُستبعد تلقائياً (ويمكن إعادته)

- مواسير كبيرة على layers من نوع auto بدون نص ارتفاع (غالباً أسوار أو حوائط).
- مواسير غير متصلة بشبكة المواسير الرئيسية.
- أشكال صغيرة أقل من 0.8 م (رموز).
- سحابات المراجعة (revision clouds).

## ملفات الخرج

- `*_2D_local.dxf`: الرسمة داخل الـ window بالمتر من نقطة الأصل (R2010، من primitives فقط)، ومعها مصادر التسريب المؤكدة.
- `*_3D_obstructions.dxf`: المواسير أسطوانات، والمحابس صناديق، والأسطح منشورات مثلّثة الغطاء (مع قص الحفر والدرجات)، والأوعية أسطوانات رأسية. كلها 3DFACE على layers من نوع D3D_* (منها D3D_SLABS وD3D_PITS وD3D_ROOFS وD3D_CUSTOM).
- `*_Detect3D_items.xlsx`: جدول CAD Creation (Box / Cylinder) ومصادر التسريب والإعدادات. الأسطح التي ليست مستطيلاً موازياً للمحاور، أو المقصوصة، أو الحفر، تظهر في قسم منفصل بعنوان "USE 3D DXF IMPORT": هذه تُستورد من ملف الـ 3D DXF وليس كـ Box.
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
HTTP server, no new dependencies). Steps: open → units/window/origin → layer roles → **trace surfaces** → pipes,
valves & leaks → 3D check → export.

### New in v6.8: loading arms and valves

- **Loading arm**: a click on any larger part of its base (the square or the round riser) puts it exactly on its riser. It points away from the pipe that feeds it; an arm that is drawn stretched out takes its direction and reach from the drawing. When you turn or lengthen one by hand, the next ones on the same layer follow it. If the drawing does not show the direction, the message asks for **Turned °**.
- **Send to study**: valves, flanges and reducers go to **Valves / fittings** and no longer to the obstacles, with the same solids in the 3D model, the coverage and the study files. An older study changes over at the next Send to study.

### New in v6.7: valves and flanges by themselves, and speed

- **One click on a pipe** (Smart pick or Trace pipe) makes the pipe with the valves, flanges and reducers drawn on it and at its two ends, as one undo step. Untick **with fittings** in the strip to get the pipe alone.
- **Valves** are read with all their parts (body, flanges, weld necks) at any angle: ball, check, butterfly and gate, flanged or welded. The usual symbol, two triangles point to point, is one valve, with or without a circle. The length is from weld to weld, as drawn.
- **Flanges** take their diameter, thickness and necks from the drawing. Pipe clamps on supports are not taken for flanges.
- **Short pieces** between a flange, a valve and a reducer become a pipe of their size.
- **Leak proposals** are made only at a gap where no fitting is recognised. A place where another pipe just passes over is not one.
- **Speed**: after a change only the solids that changed are worked out and sent again, and the 3D view is redrawn only when it changed.

### New in v6.6: smarter drawing with the mouse

- **Smart pick**: what the click will make is shown in orange. A pipe is followed as a whole through its elbows and fittings; valves, flanges and reducers take the size, length and angle that are drawn; a circle is a vessel; a layer named after a loading arm gives a loading arm. Clicking something that is already modelled selects it.
- **Class `auto`** replaces the fixed "equipment": read from the layer name, the layer role and the shape, and the message says why. Correct it in the bar under the item (first button); the same shapes can follow with one click, and later ones follow your correction.
- **Size grips on every item**
  - Pipes: the diameter diamond, or any point of the edge line, stops at the standard sizes (`Alt` = any size). Ends and bends are dragged, `+` continues the pipe from that end, `Alt` + the middle of a leg moves the leg.
  - Valves, reducers and other in-line parts: each end goes where it is dragged, at any angle, while the other end stays. A reducer has a diameter grip at both ends.
  - Equipment and surfaces: length and width from the sides, radius for round ones, turn and move for all.
- **Library parts on the drawing**: click the drawn symbol to take its size, or drag from one end to the other.
- **Automatic levels**: a new pipe takes the level of the pipe, valve or equipment it touches, else the last typed `CL Z`; equipment drawn on a surface stands on it. A typed value wins, and `auto level` in the strip switches this off.
  - **Take the level from another item** (bar under the item): same centre line, same bottom, or on its top.
  - After a pipe gets another level, the connected valves, fittings and pipes can follow with one click.
- **Copy**: the Copy button, `Ctrl+C` / `Ctrl+X` / `Ctrl+V`, or `Ctrl` + drag.
- Rarely needed settings are behind `⋯ options`.
- Known limits: symbols are recognised by their shape, so check the class of anything unusual. A valve between a pipe and a reducer may not be recognised; drag it from one end to the other instead.

### New in v6.5: pipe heights from the drawing

- **Pipes drawn in 3D** bring their own height, slope and risers: Centreline, Trace pipe, Pipe by two edges, Convert to pipe and Auto-detect read Z from the lines (`Z from drawing` in the options strip, on by default). A line at Z = 0 uses the typed CL. The message after each pipe says which one was used.
  - Pipes above each other: every further click on the same place takes the next tier. Pipes that only cross in the plan are not joined; where a line goes on at another height without a riser the pipe stops and the message says so.
  - The two edge lines of a pipe are taken as drawn at centre-line height. Heights are used as drawn: when grade is e.g. +100.000 in the drawing, move the pipes down with dZ.

### New in v6.4: difficult drawings

- **Locked layers** of the DXF start locked: shown, not picked and not traced. Unlock them under Layers when you need them.
- The **common elevation** of a drawing is the one most items have. Lines that lie over each other at different heights (rack tiers) are reported as such, no longer as duplicates. A polyline with a single point counts as zero length.
- **Arabic layer names** (مواسير، تانك، مبنى، جدار، منطقة، مسار ...) get their role automatically.
- Messages about a drawing disappear when another drawing is opened. Dark CAD colours are lifted to a contrast of 3:1.

### New in v6.3: the studio interface

- **Views:** 2D Plan, Split, 3D Orbit and Elevation. Hover and selection are shared by the plan, 3D, model tree and tables; a click on a row zooms to the item in both views.
- **Section and Z slice:** in Elevation choose the side, tick Section and drag the red line in the plan. `Z` under the plan shows one height range only; what is outside cannot be picked.
- **3D:** view cube, perspective / parallel, and four display modes (shaded, wireframe, X-ray, colour by occlusion).
- **Left panel:** Layers, Model tree (by category, deck or zone; drag to reassign), Proposals (confidence, single or batch accept / reject, restore), Doctor (live findings with one-click fixes).
- **Right panel:** Properties, Box Pt, F&G, Presets, Setup. Different values of a multiple selection are shown as *Mixed*; a typed value goes to all.
- **Tables:** CAD Creation, Box Point 1/2 (editable), Piping & Valves, Leak Sources, Proposals, Activity log; search, sort, hidden columns, copy as TSV / CSV.
- **Themes:** Dark CAD, Light Paper, Blueprint. Drawing colours are adjusted so that every line stands out.
- **Layouts:** Digitize 2D, Split 2D/3D, Model 3D, Leak Audit, Compact (1366×768). Kept between sessions; "Reset the layout" restores one.
- **AutoCAD aliases**, typed over the drawing: `L PL REC C A TR EX O M CO RO MI SC J FI CH TRACE TP BP Z E U REDO`, and `F` or `E` followed by Enter (fillet, erase). They are ignored in input boxes.
- **Changed keys:** `O` is offset (rotate is `RO`), `U` is undo (fillet is `F` + Enter). `F` alone still zooms to everything.
- Questions and warnings are cards with action buttons, not browser dialogs.

### New in v6.2: the asset library

- **Library tab:** search in English or Arabic, choose a type, set its sizes and see it on the plan before you click. Types are placed by a point, by both ends of an axis, along a line or by an outline. `R` turns by 90°, `Shift+R` by 15°.
- **Valves and fittings** clicked near a pipe take its line, size and elevation.
- **Properties:** every size stays editable, by value or by grips. The type can be changed; walls take doors, windows, louvers and openings.
- **Occlusion class:** solid, semi-open (grating, fences, louvers) or reference only. Semi-open items are exported as their real steel, as a solid, or left out.
- **Leak points:** suggested points wait for your decision (confirm or reject) in the Zones tab and move with their item. Only confirmed ones go to the study.
- **Presets:** save the selection with its sizes and leak points. They are kept in `presets.json` in the work folder; export and import move them to another computer.
- **Zones:** risk grade, automatic height from the gas density, and a warning for a null-zone that belongs to no zone.
- **Candidates** show the recognised type, the confidence and the reason, and can be accepted as library items.
- **Export:** units (m, ft, mm), smoothness of round shapes, and a warning when the model changed after the last export.

### New in v6.1

- **Smart polyline `L`:** click or type length / angle. While drawing: `A` arc side (again = tangent, 3 points, fixed bulge), `L` straight, `C` close, `F` other side of the thickness, `Backspace` undo a point, `Enter` / `Space` finish. It makes a solid with thickness, a closed surface or a guide line. Arcs stay editable as arcs. Also: arc `A`, guide line, marker.
- **Edit:** trim `X`, extend `Shift+X`, offset `Y`, fillet `U`, chamfer `Shift+U`, break, join `J`, cut out (any shape, full height or between two levels), door / window, arrays (grid, line, polar), align, distribute, subtract, explode, simplify. Each shows its result before the click and is one `Ctrl+Z`.
- **Grips:** corners, side mid-points (`Alt` = push the side), arcs, centre, rotation handle (`Shift` = 15° steps), openings. Right-click a corner or side: delete, add, exact position, line ↔ arc.
- **Selection:** left → right = inside (blue), right → left = touched (green), lasso, polygon, fence. `Tab` goes through overlapping items and names them at the cursor. The filter separates drawing lines, candidates and confirmed items; locked and hidden layers are left out.
- **Convert:** click drawing lines (or take connected / similar / layer / block), choose what they become, check the preview, Convert.
- **Tracing:** pick inside `P` has three policies (`Tab`): area under the cursor, shortest loop, outer envelope; openings can be kept. Gaps above the tolerance are marked with their size and bridged by one click (the drawing file is not changed). Walk edge `W` is magnetic.
- **Geometry doctor** (Checks tab): gaps, duplicates, zero-length sides, redundant corners, crossing outlines, stray Z; one-click repairs, one undo step.
- **Changed keys:** `L` is the polyline, pipe route is `Q`.
- **Tolerances:** `fgsuite/core/tolerances.py`. Interfaces for other modules: [CAD_CONTRACT.md](CAD_CONTRACT.md).

### New in v6

- **Draw:** polygon / freehand `G`, rectangle `R`, circle / vessel `C`, wall `B`, curved wall, horizontal drum `H`, stairs, pipe rack, pipe route `Q`, zone `Z`, null zone, leak `I`. **Edit:** move `M`, copy `Shift+C`, rotate `O`, mirror, scale, split `S`, merge touching surfaces (right-click).
- **Numbers:** type while drawing, `Tab` for the next field. `2500mm`, `2,5`, `8'6"` and Arabic digits are accepted.
- **Levels:** choose the work level in the status bar, or draw on an object face in 3D. 3D handles move an item and change its top / base.
- **Layers:** show, hide, solo, lock (a locked layer is shown but never snapped or traced).
- **Checks:** lists items with a problem and repairs them.
- **Study link:** after the first "Import from drawing", later drawing changes are copied when you leave the Drawing workspace. Names, fluids and deletions made in the study are kept; the import button brings everything back. "Detect3D ⚠" appears when the model changed after the results were imported.
- **Coverage:** sight lines are now blocked by the real shape, not its bounding box, so percentages can differ from v5. Clear "blocks the view" for open items such as fences.
- **Changed keys:** `L` is pipe route (level is `N`), `B` is wall (rectangle is `R`), `C` is circle. `?` lists all keys, `Ctrl+K` all commands, `F3` snap, `F8` ortho, `F9` grid, `F10` polar.
- **Mouse tolerances** are screen pixels, independent of zoom and drawing units: `SCREEN` in `fgsuite/core/tolerances.py` (snap 12, grips 9, close 10, polar 9, tracking 7).
- **Not read:** 3D solids (ACIS), proxy objects, OLE / images and unbound XREFs. The file report names what was skipped.

### Editing after drawing (v5.1)

Select an item (`V`, click). Then:

- **Corners:** drag the blue corner grips (snap on, `Shift` = straight); drag a round mid-edge grip to add a corner; double-click a corner to delete it.
- **Moving:** drag the body to move the item.
- **Cylinders and spheres** have centre and radius grips.
- **Pipe runs** have bend grips: move a bend, add one from the mid-leg grip, or double-click a bend to delete it.
- **Top strip:** Shape / Class / Z0 / Height / Size / CL / Elbows apply to the selection. A shape change keeps the traced outline, so changing back to an extrusion restores it.
- **Properties panel:** the inspector shows every field of the selection.

**Walk edge:**

- It never follows a line back the way it came.
- On close, the outline is cleaned of duplicates, spikes and points on a straight line.
- An outline that crosses itself is refused, with the place shown.

**Trace pipe:**

- Only widths matching a standard pipe size are accepted.
- Every result is checked: the two edges must really be there along the run. Walls, valve symbols and hand-wheels are not taken as pipes.

**3D:**

- Navigation is damped and smooth: zoom goes towards the cursor, double-click flies to an item.
- Hovering an item shows its name.
- Edge outlines can be turned on or off; every selected item is highlighted.
- An axis gizmo sits in the corner, and picking is done off-screen.

### Trace surfaces (step 4)

Every surface is a prism with a class (building / equipment / structure / slab / pit / roof / custom), Z0, height
and Z1. Height and Z1 are linked, and a negative Z0 is allowed.

| Tool | Key | Use |
|---|---|---|
| Pick inside | `P` | Hover an enclosed area to highlight it, click to add. Small gaps (up to the gap tolerance) are closed and shown in magenta |
| Walk edge | `W` | Click corners. Snap priority: end > intersection > mid > nearest > perpendicular. After the first edge the tool proposes following the line chain: `Enter`/`Space` accepts, `Tab` cycles branches. Type `5` or `5<90` + `Enter` for length/angle. Close with a click on the start point or `Enter`. `Backspace` removes the last point |
| Closed entity | `E` | Click a closed polyline or a circle (circle → vertical cylinder) |
| Rect | `R` | Drag a rectangle, or click a corner and type the sizes |
| Split | `S` | Draw a cut line across a surface; raise or lower either part afterwards |
| Level from text | `N` | Click an elevation text (`EL`, `TOS`, `H=`, `CL EL`, `B.O.P`, …) and apply it to the selection or to new surfaces |

Other keys: `V` select, `D` measure, `F` fit, `F8` ortho, `Esc` stop, `Delete`, `Ctrl+Z` / `Ctrl+Y`.

Relations:
- *solid*: independent.
- *on top of*: Z0 = parent top, follows the parent.
- *raise*: part of the parent with its own top; the parent's lid is cut there.
- *hole in*: pit or opening; walls from its bottom up to the parent top, no lid.

With "drawn inside another surface" on, a new surface drawn inside another one is stacked on it (a pit becomes a
hole). The 3D mesh never produces double lids.

Tolerances: snap 10 mm, gap 50 mm, and "pipes do not cut areas" (on by default, so a pipe running over a slab does
not split it).

**Suggest** is optional: it adds proposals as dashed *candidates* that are exported only after Accept. The table
supports bulk edits (include/exclude, class, Z0, height, Z1, on top of…, independent, delete). The **3D view**
(WebGL) orbits, pans and zooms; clicking a solid selects its row. **Close tool** saves the session and stops the
server. Sessions saved by older versions still load.

### Outputs

- An AutoCAD/Detect3D-safe 2D DXF in local metres.
- A 3D obstruction DXF (3DFACE, with holes and steps cut).
- A Detect3D CAD-Creation item table (xlsx). Surfaces that are not axis-aligned rectangles (or are cut, or are
  holes) are listed under "USE 3D DXF IMPORT" instead of as boxes.
- CSV, an overlay check PNG and a resumable session JSON.

Every DXF passes a strict check (audit, undefined APPIDs, linetypes, styles and layers).

Engine: `fgsuite/core/cad_convert.py`; planar graph: `fgsuite/core/surface_graph.py`. Server and UI:
`fgsuite/web/`. Tests: `tests/test_web_converter.py`, `tests/test_surface_trace.py`.
