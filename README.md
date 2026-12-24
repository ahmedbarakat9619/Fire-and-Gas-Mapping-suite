<div dir="rtl">

# 🔥 F&G Mapping Suite

برنامج Windows محمول (EXE واحد يعمل مباشرة بدون تثبيت) لأتمتة دراسة **Fire & Gas Mapping** من الفكرة حتى التقرير، طبقاً لـ:

- **EGPC-PSM-GL-017** — Fire and Gas Mapping Guideline (Rev.0, Dec-2022)
- **ISA-TR84.00.07-2018** — Guidance on the Evaluation of Fire, Combustible Gas and Toxic Gas System Effectiveness

ويعمل كشريك مكمّل لبرنامج **Detect3D** (Insight Numerics) المسؤول عن النمذجة ثلاثية الأبعاد على نموذج CAD الحقيقي.

![Overview](docs/img/overview.png)

## التحميل والتشغيل

1. من تبويب **Actions** في GitHub ← آخر تشغيل ناجح لـ *Build portable Windows EXE* ← حمّل `FG_Mapping_Suite-windows`.
   (أو من **Releases** عند إصدار tag مثل `v1.0.0`).
2. فك الضغط وشغّل `FG_Mapping_Suite.exe` مباشرة — لا يحتاج تثبيت ولا Python.
   البرنامج بيفتح في **شباك واحد حديث** (Edge/Chrome في وضع التطبيق، محلي بالكامل وبدون إنترنت) فيه الدراسة كلها **وأداة الرسم**.
3. من **نظرة عامة** اختار **تطبيق من المعرض** (37 تطبيق) أو ابدأ من رسمة DXF أو DWG، أو اضغط **«شوف مثال كامل»** (مثال EGPC Annex D + ISA D.3).

### الواجهة الموحدة (v7)

> **الجديد في 8.3: تشغيل AutoCAD من البرنامج.**
> - أي برنامج بيتشغّل من الـ EXE (AutoCAD، AutoCAD LT، ODA، Word) مش بياخد مكتبات البرنامج الداخلية، وده كان ممكن يوقفه قبل ما يحوّل الـ DWG.
> - طريقة تحويل تالتة لو أول طريقتين ما نفعوش، ومسار مؤقت من غير أسماء مختصرة (`~1`).
> - زرار «انسخ التفاصيل» بينسخ تفاصيل محاولة فتح الـ DWG كمان (من غير اسم المستخدم).
>
> **في 8.2: فتح ملفات DWG.**
> - البرنامج اللي بيقرا الـ DWG (AutoCAD أو ODA File Converter) بيشتغل مستخفي، ونسخة AutoCAD اللي بتتفتح عشانه بتتقفل دايماً. التصدير مش بيفتح AutoCAD لوحده.
> - لو ملف DWG ماتقراش أو طلع فاضي، بتظهر رسالة بالسبب بدل شاشة فاضية. تفاصيل المحاولات في `%TEMP%\fgs_dwg_log.txt` (من غير أي بيانات من الرسمة).
> - الرسومات المرتبطة (XREF) بتتقري مع الرسمة لو ملفاتها جنبها في الفولدر. افتح الرسمة من زرار الاختيار، لأن السحب بياخد ملف واحد بس.
> - AutoCAD بيتلاقى حتى لو متثبّت في فولدر غير المعتاد.
>
> **في 8.1: كواشف اللهب كمان عند مصادر التسريب.**
> - الحريق بيتحسب حوالين المصادر والمعدات اللي ليها هدف حريق، مش على طول الماسورة الملحومة (ISA B.5.1، D.2؛ EGPC Annex C). الماسورة الملحومة لسه داخلة في تصنيف الخطورة، وسيبها برّه الحجم قرار مشروع بيتكتب في التقرير. تقدر ترجّع «كل المواسير كمان».
> - المعدات اللي محتواها مبيولعش أو تصنيفها ملوش درجة مش بتتحسب، بس بتحجب الرؤية. السايل بيتحسب لحد الأرض تحت المصدر.
> - المناطق الفرعية و«العدد طالع على أي أساس» بقوا للحريق كمان. اتضاف نيتروجين وهوا ومياه/بخار لقايمة الموائع.
> - الدراسات القديمة بتفضل على اختيارها لحد ما تغيّره.
>
> **في 8.0: الكواشف في الـ 3D، وأساس أوضح لعدد كواشف الغاز.**
> - **2D و3D جنب بعض:** الكواشف بتظهر على المنشأة اللي رسمتها، بالارتفاع والاتجاه والميل والسبورت (عمود أو Bracket أو سقف). تقدر تختارها وتحركها وتوجهها من الـ 3D، وتشغّل أو تقفل مجال رؤية اللهب وتغطية الغاز.
> - **رسمة 3D (DXF)** من صفحة التقرير أو Detect3D: كل حاجة على لاير لوحدها وبإحداثيات الرسمة الأصلية، ومعاها DWG لو المحوّل موجود.
> - **كواشف الغاز عند مصادر التسريب** (ISA 4.4 Table 2، EGPC Table B2): الفلانشات والمحابس والـ seals والمعدات، والماسورة الملحومة مش مصدر. الاختيار التاني (في أي مكان) زي ما هو للأماكن المقفولة والزحمة.
> - **الريح:** بتكتب الاتجاه السايد أو وردة الرياح، والبرنامج بيجرب كل مصدر في 16 اتجاه وفي السكون، وبيختار أحسن أماكن. تقدر تخليها لازم توصل للهدف كمان. دي مراجعة هندسية بسحابة التصميم، مش CFD.
> - **المناطق الفرعية:** كل مجموعة مصادر ليها نسبة تغطية لوحدها، و«العدد طالع على أي أساس» بيعرض كل عامل ومرجعه، وكله بيطلع في التقرير.
> - الدراسات القديمة بتفضل على اختيارها لحد ما تغيّره.
>
> **في 7.7: من خطوط الرسمة لمعدة أو ماسورة.** زر **«من الخطوط»** (أو Shift+G): حدّد مجموعة خطوط زي AutoCAD، قول هي إيه من المكتبة (لودنج آرم، vessel، طلمبة، خزان، ماسورة...)، والبرنامج بيقيسها من الرسمة ويرسمها بمقاسها ومكانها واتجاهها. السحب من الشمال لليمين بياخد اللي جوه المربع بالكامل بس، ومن اليمين للشمال بياخد أي حاجة بيلمسها.
>
> **في 7.6:**
> - **DWG:** تقدر تفتح ملف DWG مباشرة، ومع كل DXF بيتصدر بيطلع DWG جنبه. البرنامج بيستخدم AutoCAD اللي على الجهاز، أو ODA File Converter (مجاني) لو مفيش AutoCAD.
> - **السرعة:** كل تعديل بيبعت العنصر اللي اتغير بس، والحفظ بيتم في الخلفية، والتحريك والزوم في الموديلات الكبيرة أخف بكتير. ولو ضغطت بسرعة، كل ضغطة بتستنى دورها ومش بتضيع.
> - **الرسم:** الـ Pick بياخد الحاجة اللي تحت الماوس نفسها. الزوم في الـ 3D مالوش آخر. أداة الرسم بتفتح بشريط بسيط، وباقي الأدوات في «كل الأدوات».
> - **الدراسة:** كاشف اللهب التلقائي Honeywell FS24X Plus (حساسية Medium، مدى 30 م) وتقدر تغيّر الحساسية. تطبيق جديد لرصيف استلام الغاز من مركب التغييز (FSRU). المكان المفتوح مبقاش بيسأل عن ارتفاع. مناطق الحريق والغاز التلقائية بتكبر وتصغر بالماوس. والشاشات كلها أبسط. وفي المباني العالية، الغاز بيتقسم لمنطقتين (تحت السقف وحوالين المعدات) فعدد الكواشف بيقل للنص تقريباً بنفس الهدف.
>
> **في 7.9.1:** المواسير بتتحسب ماسورة ماسورة، مش مستطيل واحد حواليهم كلهم، والحتت الفاضية في المنطقة بتبقى Null zones لوحدها ومعاها السبب. بتمشي مع مقاس المنطقة، ولو عدّلت أو مسحت واحدة بيفضل اللي إنت عملته.
>
> **في 7.5:** الاسم اللي فيه أكتر من مائع بيتقري على الأخطر (خزان ميثانول متغطي بنيتروجين = ميثانول). كواشف اللهب مش بتتحط فوق إلا لو فيه حاجة تشيلها، والبرنامج بيقولك كل كاشف عند أنهي معدة. المعدة اللي نوعها لسه مش معروف بتتحسب على أخطر احتمال. الدراسة القديمة بتتقارن بقراية الرسمة النهارده، وانت بتختار تاخد إيه. شاشة Detect3D بتقولك هتدخّل كام منطقة وكام Null zone قبل التصدير.
>
> **الجديد في 7.4:** البرنامج بيقرا وحدة الرسمة (متر، مللي، قدم) وزاويتها من الرسمة نفسها، ولو فيه شك بيسأل سؤال واحد بالمقاسات. وحدات محطات الغاز (فصل، أمين، تجفيف، NGL، ضواغط، LPG، شعلة، كبريت) بتتقري بأنواعها ومائعها، واللي اسمه مياه أو هواء أو مبنى بيتساب بره في قايمة ترجّعه منها بزرار. الأبراج العالية ليها كواشف لهب في أكتر من مستوى، وكواشف الغاز بتتحط فوق المعدات. لو التوزيع التلقائي وقف قبل الهدف بيقولك ليه وتكمّل منين. الزونات الزحمة بتتسلم لـ Detect3D كذا صندوق عشان النسبة تطلع قريبة. الرسومات الكبيرة جداً بتفتح وتتقري أسرع بكتير. والتقرير فيه جدول بالقيم اللي من عند البرنامج ومحتاجة مراجعة.
>
> **في 7.3:** اللي بيترسم في خطوة الرسمة بيوصل للدراسة لوحده: معدات بنوعها ومائعها، مواسير، محابس، ومصادر تسريب، وزرار واحد بيعمل حواليهم المناطق. المعدة اللي واقفة جوه منطقتين بتتحسب في الاتنين. الحفظ بقى آمن: لو حصل عطل في النص، آخر نسخة سليمة بتفضل زي ما هي. الكاشف اللي جوه جسم صلب مش بيتحسب وبيطلع عليه تنبيه. خط حدود الموقع مابقاش يتقري كمعدة. ملف تسليم Detect3D فيه Null-zones جاهزة عشان يحسب نفس الحجم اللي البرنامج حسبه. والتغطية والتقرير واللوحات أسرع بحوالي 3 مرات أو أكتر في الموديلات الكبيرة.
>
> **في 7.2:** الدراسة بتبدأ بالمائع والضغط والحرارة مرة واحدة وكل المعدات والمواسير بتمشي عليهم، ومعاه سؤال «فيه غاز سام ولا لأ». زر «يلا» بياخدك لكل خطوة ناقصة. خطوة الخطورة بتوضح تأثير كل معدة على الدرجة. توزيع الكواشف تلقائي بالأنواع والموديلات اللي تختارها وتعدّل بعده بحرية، والمناطق المستبعدة بتترسم في شاشة التغطية. أي قايمة ناقصة تضيف عليها: إجراءات، أنواع معدات، موديلات كواشف، غازات سامة، موائع. محرك التعرف على المعدات بيقرر بدليل من الرسمة (نص، بلوك، طبقة، شكل، وصلات) ويسأل لما مايكونش متأكد. الفلانشات والمحابس بتتقري بنفس النتيجة من أي أداة، والماسورة بين خطين بتلف مع الكيعان، والتصدير بيفتح Browse تختار الفولدر.
>
> **في 7.1:** مراجعة هندسية كاملة للبرنامج. نتايج Detect3D بتدخل بالقراية أو من جدول، ولو الموديل اتغير بعدها بتتعلّم «قديمة». الكاشف بيتحسب في كل منطقة مفتوحة بيوصلها. المحطات القائمة بترتيب EGPC §7.2 (إعادة توجيه، بعدها نقل بسيط، بعدها إضافة). الرسمة بتتقري حيطان ومناطق ومناطق مستبعدة، وكل تخمين بيتكتب كافتراض. التقرير بيبدأ بالملخص والتوصيات والنقط المفتوحة وعليه Preliminary لحد ما تتقفل. فيه **لوحات A1 جاهزة (DXF)** للحريق والغاز والسام وجدول الكواشف. وأداة الرسم بقت بالعربي. ونتيجة Detect3D السارية هي اللي بتحكم في كل الشاشات والتقرير، ولو ما حققتش الهدف زر «كمّل لحد الهدف» بيزود الفرق الناقص. وكل دراسة بتفتح برسمتها هي بس.
>
> **في 7.0:** واجهة الدراسة كلها اتعملت من جديد. معرض فيه 36 تطبيق (محطات غاز، بترول، LPG و LNG، بحري، هيدروجين، أمونيا، كلور، مباني...) كل واحد بيفتح دراسة جاهزة للتعديل. مسار مرقّم بيقولك إيه الناقص وإيه «التالي». مصفوفة خطورة تفاعلية بتوضح ليه الدرجة دي. الكواشف بتتوزع تلقائياً وتتعرض كاقتراح قبل ما تتضاف، وبتتوجّه بقرص ومنظر جانبي. شجرة أحداث للفعالية، وقائمة بالـ 11 جزء المطلوبين في التقرير.
>
> **الجديد في 6.8:** اللودنج آرم بيقف على عموده وبيتوجّه بعيد عن الماسورة اللي بتغذيه، والبلوف والفلانشات بتتنقل للدراسة في خانة «المحابس والقطع» بشكلها الحقيقي.
>
> **الجديد في 6.7:** البلوف (بفلانشات أو ملحومة) والفلانشات والقطع القصيرة بين الوصلات بتتقري من الرسمة لوحدها، وكليك واحد على الماسورة بيجيبها ومعاها كل اللي مرسوم عليها. والبرنامج أسرع بكتير مع الموديلات الكبيرة.
>
> **الجديد في 6.6:** كليك واحد (**Smart pick**) بيتعرف على الماسورة أو البلف أو الفلانشة أو الريديوسر أو التانك بمقاسه وزاويته وارتفاعه، وكل عنصر له مقابض كاملة تتسحب بالماوس: الطرفين والعرض والقطر والدوران. الارتفاع بيتاخد لوحده من الحاجة اللي العنصر ماسك فيها. التفاصيل في [docs/WEB_CONVERTER.md](docs/WEB_CONVERTER.md).
>
> **الجديد في 6.5:** المواسير المرسومة 3D بتاخد ارتفاعها وميلها وأجزاءها الرأسية من الرسمة لوحدها.
>
> **الجديد في 6.4:** استيراد أدق للرسمات الصعبة: الطبقات المقفولة في AutoCAD بتفتح مقفولة (ظاهرة ومابتتتبعش لحد ما تفك القفل)، أدوار الرف اللي فوق بعض مابقتش تتحسب تكرار، أسماء الطبقات العربي بتتصنف لوحدها، ورسايل الرسمة القديمة بتتمسح لما تفتح غيرها. ومعاه 12 رسمة اختبار صعبة تتولد بأمر واحد.
>
> **الجديد في 6.3:** واجهة جديدة للرسم: مسقط و3D وقطاع متزامنين، شجرة للموديل، جداول قابلة للتعديل، 3 ثيمات، تقسيمات شاشة جاهزة، وأوامر AutoCAD بالكتابة. التفاصيل في [docs/WEB_CONVERTER.md](docs/WEB_CONVERTER.md).
>
> **الجديد في 6.2:** مكتبة عناصر جاهزة (حوائط، خزانات، معدات، مواسير، محابس، مناطق) بمقاساتها، قوالب تحفظها بنفسك، نقط تسريب مقترحة تعتمدها أو ترفضها، وتصدير مظبوط لـ Detect3D. التفاصيل في [docs/WEB_CONVERTER.md](docs/WEB_CONVERTER.md).
>
> **الجديد في 6.1:** خط ذكي (`L`) بأقواس وسُمك، وأدوات تعديل CAD كاملة (Trim، Extend، Offset، Fillet، Cut...)، وتحويل خطوط الرسمة لعناصر بكليك، وتتبع مغناطيسي، وفحص هندسي. التفاصيل في [docs/WEB_CONVERTER.md](docs/WEB_CONVERTER.md).

| الخطوة | فيها إيه |
|---|---|
| نظرة عامة | معرض التطبيقات لبداية الدراسة، وبعدها: نسبة التقدم، الخطوة الجاية، تغطية كل خطر، ونقط لازم تاخد بالك منها في التطبيق ده |
| 1 أساس الدراسة | فلسفة الكشف والتصويت بكروت، نقاط الضبط بحدود EGPC، مدخلات §9.1، الإجراءات، الموائع |
| الرسمة | أداة الرسم كاملة (تتبع الأسطح، المواسير، المحابس، 3D)؛ الدراسة بتتحدث منها تلقائي |
| 2 المناطق والمعدات | ارسم منطقة بالسحب، حط معدة بكليك بمقاس نموذجي، غيّر المقاس بالمقابض، وعدّل من لوحة الخصائص |
| 3 الخطورة والأهداف | مصفوفة الاحتمال × العواقب، تأثير كل عامل، درجة يدوية بسبب مكتوب، وحجم الحريق أو السحابة المطلوب كشفها |
| 4 الكواشف والتغطية | بلاطة لكل خطر، خريطة تغطية حية، «كمّل لحد الهدف»، «أحسن مكان للجاي»، أكبر فجوة، قرص الاتجاه والمنظر الجانبي |
| 5 Detect3D | ملفات التسليم، قراءة ملفات Detect3D الأصلية بمراجعة، ومقارنة النتيجتين لكل خطر |
| 6 الفعالية | شجرة أحداث، RRF المحقق مقابل المطلوب، تغطية السيناريوهات |
| 7 المبررات / 8 التقرير | القرارات بالسبب والمرجع، افتراضات جاهزة؛ الـ 11 جزء بتوع EGPC §9.2، تقرير Word، السجل، قالب الشركة |

اختصارات: <kbd>Ctrl K</kbd> أي أمر، <kbd>Alt 1-0</kbd> مساحات العمل، <kbd>Ctrl S</kbd> حفظ، <kbd>Ctrl Z/Y</kbd> تراجع/إعادة، <kbd>Del</kbd> حذف. عربي/English ومظهر فاتح/داكن من الشريط الجانبي. الشغل بيتحفظ تلقائياً ويكمل من آخر نقطة.
الواجهة القديمة لسه موجودة: `FG_Mapping_Suite.exe --classic`.

> يحتوي الأرتيفاكت أيضاً على تقرير Word وملف تسليم Detect3D ومشروع `.fgs` تم إنتاجها آلياً من الـ EXE نفسه أثناء الـ CI (Self-test).

## خطوات الدراسة داخل البرنامج (نفس مسار العمل في الدراسات الحقيقية)

| # | الخطوة | المرجع | المخرج |
|---|--------|--------|--------|
| 1 | بيانات المشروع ومراجعة المدخلات الـ 12 | EGPC §9.1 | قائمة المدخلات/الافتراضات |
| 2 | فلسفة الحريق والغاز: إجراء تلقائي أو **إنذار فقط**، التصويت، نقاط الضبط، الطريقة | EGPC §7، §8.2-8.3، Annex B | فلسفة موثقة + تحذيرات Table A2 |
| 3 | **الرسمة CAD**: DXF ← الوحدات/الحدود/نقطة الأصل ← DXF نظيف ← المواسير والمحابس ← مصادر التسريب (تأكيد المهندس) ← نموذج 3D | ISA §5 | ملفات جاهزة لـ Detect3D |
| 4 | المناطق (حريق فقط / غاز فقط)، المعدات، **Null-zones**، الموائع، قاعدة ارتفاع منطقة الغاز حسب الكثافة | EGPC Annex C، ISA B.5.2 | مناطق مبررة |
| 5 | تصنيف الخطورة شبه الكمي ← درجة وهدف لكل منطقة | EGPC Annex C / ISA Annex A | A*/A/B/C + الهدف |
| 6 | أساس التصميم (kW، قطر السحابة) واختيار التقنية لأي مائع | ISA Tables 5-6، EGPC Annex A | جدول قرارات مبررة |
| 7 | توزيع الكواشف + تحقق حجمي ثلاثي الأبعاد مبدئي + تحسين تلقائي | ISA Annex B | خرائط 0/1/2+ |
| 8 | Detect3D: ملف التسليم + ورقة العناصر (Zones / Null-Zones / Targets...) ← **استيراد ملفات Detect3D الأصلية** ← مقارنة + DXF للكواشف بإحداثيات الرسمة الأصلية | EGPC §8.5 | PASS / MARGINAL / FAIL |
| 9 | الفعالية + تغطية السيناريوهات | ISA §4.6.9-11 | RRF + Event tree |
| 10 | سجل المبررات والافتراضات | EGPC §9.2-9 | Justification register |
| 11 | التقرير: قياسي، أو **على قالب الشركة** (وصف وتفسير فني فقط) + سجل Excel | EGPC §9.2 | التقرير |

البرنامج عام لأي مائع (مكتبة مدمجة + موائع المشروع) وأي شكل مشروع (هواء طلق، غرف مقفولة، Modules) وأي إصدار Detect3D وأي قالب شركة.

## أداة DXF ← Detect3D (واجهة ويب محلية)

`FG_Mapping_Suite.exe --web` (أو `python -m fgsuite.web`): تفتح أي رسمة DXF، وتحدد دور كل layer، وتتعرف على المواسير والمحابس والمعدات والمباني والأوعية ومقترحات مصادر التسريب. بعد مراجعة المهندس وتعديله على الرسمة، تُخرج 2D DXF و3D DXF جاهزين لـ Detect3D، ومعهما جدول CAD Creation وصورة مراجعة. التفاصيل في [`docs/WEB_CONVERTER.md`](docs/WEB_CONVERTER.md).

## التكامل مع Detect3D

انظر [`docs/DETECT3D_INTEGRATION.md`](docs/DETECT3D_INTEGRATION.md). باختصار:

- **إلى Detect3D**: DXF نظيف للرسمة بالإحداثيات المحلية، نموذج 3D للعوائق (3DFACE) + جدول Box Point 1/2، وملف Excel
  فيه ورقة **Detect3D items** بالترتيب وبأسماء حقول Detect3D (Risk Grades، Zones، Null-Zones بالمنطقة الأم، الكواشف،
  أهداف Cone عند مصادر التسريب، Contours).
- **من Detect3D**: ملفات Excel الأصلية كما هي (Layout / Coverage by Risk Grade / Target Results). الإصدار يُقرأ من
  Cover Sheet واتجاه الـ Azimuth يُضبط تلقائياً (أقل من 2.60: من الشرق عكس عقارب الساعة — 2.60 وأحدث: من الشمال مع
  عقارب الساعة)، مع تحذير من أي كواشف غير متوقعة.
- **إلى AutoCAD**: توزيع الكواشف DXF بوحدات وإحداثيات الرسمة الأصلية (PASTEORIG).

## المنهجية

ملخص فهم المرجعين والفروق بينهما وكيف تم تطبيقهما: [`docs/METHODOLOGY_AR.md`](docs/METHODOLOGY_AR.md).

## حدود يجب معرفتها

- المحرك الحجمي الداخلي **للتحقق المبدئي (FEED) والتحسين**، والتحقق النهائي يكون في Detect3D على نموذج 60%/90% (ISA §5.2).
- مكتبة كواشف اللهب قيم عامة — استخدم بيانات المصنّع (المدى لحريق 1 قدم² n-Heptane، مجال الرؤية).
- أسماء أعمدة Excel واصطلاح الزوايا يجب مطابقتها مع قالب الاستيراد في نسخة Detect3D لديك (الخطوة 7 ← تعديل أسماء الأعمدة).
- النتائج تُراجع وتُعتمد من مهندس مختص.

</div>

---

## English summary

**v7.2 – one flow from the fluid to the report.** Fluid, pressure and temperature are chosen once and inherited; toxic gas is a yes / no of the study; a guided
button leads to whatever is missing; the risk step shows what each item does to the grade; automatic detector layout with the types and models you choose; null-zones on
the coverage screen; own entries in every list; equipment is recognised from evidence in the drawing and asked about when unsure; valves and flanges read the same from every tool;
export asks for the folder.

**v7.1 – engineering review.** A valid Detect3D result decides on every screen and in the report, and a study opens with its own drawing only. Detect3D results come in by scan or table and are marked out of date when the model changes; a detector
counts in every open zone it reaches; existing plants follow EGPC §7.2 (re-aim, small moves, then add); drawings are read into walls,
areas and null-zones with every guess written as an assumption; the report opens with summary, recommendations and open points and stays
Preliminary until they are closed; A1 layout sheets (DXF) per hazard with schedule; the drawing tool speaks Arabic and English.

**v7 – guided study.** A gallery of 37 applications opens a study with a philosophy, zones and typical equipment to correct; a numbered
path shows what is missing and what comes next; the risk matrix shows why a zone has its grade; detectors are proposed automatically and
shown on the plan before they are added; the report page lists the 11 deliverables of EGPC §9.2.

**One modern app.** The EXE opens a single local window (Edge/Chrome app mode, offline, 127.0.0.1 only) with
workspaces for the whole study – Home, Project & philosophy, Plant (interactive plan: draw zones / equipment /
obstacles / null-zones, click leak sources, drag to move, multi-select, bulk-edit tables), Drawing (the full tracing
tool: surfaces, piping with elbows and risers, any shape, groups, move / copy / rotate; "Send to study"), Ranking,
Coverage (click to place detectors, drag / aim / rotate, live 0/1/2+ coverage map, optimiser), Detect3D, Effectiveness,
Basis (justification) and Report. Command palette (Ctrl+K), undo / redo, autosave, Arabic / English, light / dark,
native Windows file dialogs, single instance. `--classic` starts the previous Qt interface.

Portable single-file Windows application (PySide6) that automates a performance-based F&G mapping study per
EGPC-PSM-GL-017 and ISA-TR84.00.07-2018: philosophy → Annex C hazard ranking & coverage targets → design basis
(ISA Tables 5/6) → preliminary 3D geographic coverage (ISA Annex B procedure) with greedy optimisation →
Detect3D hand-over / result import & target verification → FGS effectiveness (coverage × availability ×
mitigation) → Word report structured per EGPC §9.2 with a full justification register.

CAD front-end (DXF units/window/origin, AutoCAD-safe rebuild, piping recognition, engineer-confirmed leak sources,
3D obstruction DXF), native Detect3D v2.5x export import with version-aware azimuth, hazard-typed zones and
null-zones, buoyancy-based gas-zone height for any fluid, alarm-only philosophy, company-template Word report and
detector layout DXF back in original drawing coordinates.

### Private regression fixtures

Company-internal study files are never committed. Point the tests at a local folder containing `expected.json`,
`detect3d_exports/`, `input/` (drawing, report template):

```bash
FGS_PRIVATE_FIXTURES=/path/to/fixtures_private python -m pytest -q tests
```

Without it the private tests are skipped (CI runs only the public, synthetic tests).

### Stress drawings

Twelve synthetic drawings (UTM coordinates, five units, nested mirrored blocks, micro gaps, dirty CAD, Arabic, curves, sloped pipes and
racks, vessels on legs, 20,000+ items, R12, a mini plant) and `expected_manifest.json` with the right answers:

```bash
python tests/generate_stress_dxfs.py --out tmp_stress_dxfs --include-dense   # same seed, same bytes
python -m pytest -q tests/test_stress_fixtures.py                            # checks the program against the manifest
python -m pytest -q -s tests -m slow                                         # load / pick / snap times on the big one
```

To look at one: `FG_Mapping_Suite.exe --web tmp_stress_dxfs\12_combined_mini_plant.dxf` (or Open in the app).

### Run from source

```bash
pip install -r requirements.txt
python -m fgsuite            # GUI
python -m pytest -q tests    # reproduces EGPC Annex D and ISA D.2/D.3 worked examples
```

### Build the EXE locally (Windows)

```bat
pip install -r requirements.txt pyinstaller
pyinstaller --noconfirm --clean fgsuite.spec
dist\FG_Mapping_Suite.exe --selftest %TEMP%\fgs   :: headless check, exit code 0 = OK
```

CI (`.github/workflows/build-exe.yml`) builds the EXE on `windows-latest`, runs the unit tests and the frozen
self-test, and uploads the EXE plus a demo report as an artifact (and as a GitHub release on `v*` tags).
