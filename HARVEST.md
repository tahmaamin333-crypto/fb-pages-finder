# إجراء الحصاد — لينكات صفحات من الفيسبوك

ده دليل تشغيل حرفي لأي وكيل ينفّذ الحصاد بدل صاحبه. اقراه كله قبل ما تبدأ، ونفّذ الخطوات بالترتيب.
كل المسارات والأوامر مكتوبة كما هي؛ الأرقام والمعرّفات ثابتة ومش محتاجة تخمين.

## اللي هتحتاجه قبل ما تبدأ

| الحاجة | القيمة |
|---|---|
| الريبو | `tahmaamin333-crypto/fb-pages-finder` |
| توكن جيت هاب للكتابة | محفوظ في الـvault باسم **`github-fb-pages-finder`** (نوع login، الموقع github.com، صلاحيات Contents + Workflows + Actions + Secrets على الريبو ده). تجيبه بالأمر: `tools vault write-file --name github-fb-pages-finder --key password --return-channel telegram` — بيرجّع مسار ملف خاص (0600) فيه التوكن، وتقراه جوه الأمر نفسه `$(cat <PATH>)` وتمسح الملف بعد ما تخلص. لو رجّع `sandbox_not_allowed` مع `approval_url`: ابعت اللينك للـparent زي ما هو واستنى موافقته، ومتحاولش تكتب التوكن بنفسك في أي ملف ولا رسالة ولا في الريبو. |
| متصفح بجلسة المستخدم | `tools cloud_browser_scheduler acquire --config config-a --save-cookies` |
| الشيت الثابت | `1q1TPo0MiLp6HySRx-u9X6C6RSfZFpLFJ_nrXpiRCGm0` — تبويب «لينكات الصفحات» |
| صفحة الأداة | https://tahmaamin333-crypto.github.io/fb-pages-finder/ |
| ملف آخر حصاد | `data/last_harvest.json` |

> قاعدة أساسية: فيسبوك بيرفض القراءة الآلية (HTTP 400 أو صفحة تسجيل دخول)، فمفيش أي محاولة لسحب اللينكات
> من فيسبوك نفسه. اللينكات بتيجي من نتايج بحث، وبتتحقق من شكلها، مش من تحميل الصفحة.

---

## الخطوة 1 — اقرا الطلبات الجديدة واستخرج الموضوع والمكان

1. اقرا آخر حصاد:

   ```bash
   curl -s https://raw.githubusercontent.com/tahmaamin333-crypto/fb-pages-finder/main/data/last_harvest.json
   ```

   الناتج شكله: `{"last_harvest": "2026-12-13 23:22", "topic": "حضانات أطفال"}`

2. اقرا الإشعارات (الريبو عام، مش محتاج توكن):

   ```bash
   curl -s "https://api.github.com/repos/tahmaamin333-crypto/fb-pages-finder/issues?state=all&per_page=20"
   ```

3. خد الإشعارات اللي `title` بتاعها «تشغيل» بالظبط و`created_at` بعد `last_harvest`.
   لو مفيش ولا واحد: **اخرج من غير أي تشغيل** (مفيش حصاد، مفيش كتابة، مفيش تعليق).

4. من `body` بتاع الإشعار، اقرا سطرين بالشكل:

   ```
   الموضوع: حضانات أطفال
   المكان: القاهرة
   ```

   - سطر فيه «موضوع» → الموضوع.
   - سطر فيه «مكان» → المكان. لو المكان فاضي، استخدم المكان المحفوظ في `config.json`.

---

## الخطوة 2 — افتح متصفح بجلسة المستخدم

```bash
tools cloud_browser_scheduler acquire --config config-a --save-cookies \
  --task-description "harvest facebook pages for <الموضوع>" \
  --url "https://www.google.com/search?q=site%3Afacebook.com+<الموضوع+مُرمَّز>&num=30&hl=ar&gl=eg"
```

- احتفظ بـ `lease_id` و`tab_id` من الناتج واستخدمهما في كل أمر بعد كده.
- **متستخدمش** `config-b` ولا أي config تاني إلا لو الأول اتحجب فعلاً (مرتين كتير على نفس الموقع = محجوب).
- لو الناتج فيه `first_page_error` أو صفحة كابتشا: استنى ٣٠ ثانية واقرا الصفحة تاني مرة واحدة قبل ما تحكم إنها محجوبة.

---

## الخطوة 3 — نفّذ البحث واستخرج اللينكات

استعلامات البحث (نفّذها بالترتيب، استنى ~٢ ثانية بين كل واحد):

| # | الاستعلام | الغرض |
|---|---|---|
| 1 | `site:facebook.com "<الموضوع>"` | الصفحات اللي اسمها فيه الموضوع |
| 2 | `site:facebook.com <الموضوع>` | نفس الحاجة بدون علامات تنصيص |
| 3 | `site:facebook.com <الموضوع> <المكان>` | تضييق جغرافي |
| 4 | `site:facebook.com/pages <الموضوع>` | الصفحات القديمة اللي لينكها `/pages/...` |
| 5 | `"<الموضوع>" "<المكان>" facebook صفحة` | صفحات مذكورة في مواقع تانية |
| 6 | لو الموضوع عربي: جرّب نفس الاستعلام بترجمة إنجليزية (مثال `nursery cairo`) | بيجيب صفحات اسمها إنجليزي |

لكل استعلام:

```bash
tools cloud_browser navigate --lease-id <LEASE> --tab-id <TAB> \
  --url "https://www.google.com/search?q=<URL-ENCODED-QUERY>&num=30&hl=ar&gl=eg"
sleep 2
tools cloud_browser execute-js --lease-id <LEASE> --tab-id <TAB> --json \
  --script 'return Array.from(document.querySelectorAll("a[href]")).filter(a=>a.href.includes("facebook.com")).map(a=>({h:a.href.split("?")[0],t:(a.innerText||"").trim().slice(0,90)}))'
```

- كرر الاستعلام الأول بـ `&start=10` لو عايز صفحة نتايج تانية.
- لو جوجل رجّع «لم ينجح بحثك» أو صفحة فاضية: **مفيش نتايج للاستعلام ده**، كمّل على اللي بعده.
- لو ظهرت صفحة موافقة كوكيز: دوّر على زرار فيه «قبول الكل» / «Accept all» واضغطه مرة واحدة.

**لو جوجل محجوب تمامًا** (كابتشا مقفولة أو Access Denied): جرّب `https://www.bing.com/search?q=<QUERY>&count=30&setlang=ar`
بعدين `https://www.bing.com/search?format=rss&q=<QUERY>` — الاتنين بيرجعوا نتايج أحيانًا من سيرفرات جيت هاب
(المسار ده هو اللي جاب ٤ لينكات في تشغيل ١٣ ديسمبر). لو التلاتة فشلوا، سجّل الفشل في التقرير ومتعملش صفوف وهمية.

---

## الخطوة 4 — فلترة اللينكات (صفحة ولا بوست ولا جروب)

القاعدة الجاهزة موجودة في `finder.py` جوه `clean_url()`. **متعيدش كتابتها**؛ استخدم الاستيراد في الخطوة 5 وهو هيفلتر.

اللي بيعدّي:

- `https://www.facebook.com/<slug>` — صفحة.
- `https://www.facebook.com/<slug>-<رقم>` — صفحة برقم.
- `https://www.facebook.com/pages/<اسم>/<رقم>` — صفحة قديمة.
- `https://www.facebook.com/p/<اسم>-<رقم>` — صفحة قديمة.
- `https://www.facebook.com/<أرقام>` — صفحة بمعرّف رقمي.
- `https://www.facebook.com/ar-eg/<slug>` — بيتحوّل لصفحة عادية بعد شيل بادئة اللغة.

اللي بيترفض تلقائيًا:

- `.../posts/...` و`permalink.php` و`story.php` — بوستات.
- `.../groups/...` — مجموعات.
- `.../photos` و`/videos` و`/watch` و`/reel` — ميديا.
- `profile.php?id=` و`/people/...` — بروفايلات شخصية.
- `/share/...` و`l.php` و`login` و`marketplace` و`events` و`hashtag` و`search` و`settings` و`help` و`policies`.
- أي لينك فيه `?` أو `#` بعد التنضيف.
- `/about` و`/reviews` وأي تبويب جوه صفحة (بيتقصّ للصفحة الأم).

**إزالة التكرار**: المفتاح هو `id` الرقمي لو موجود، وإلا الـ`slug` بحروف صغيرة. صفحة واحدة = صف واحد مهما ظهرت في استعلامات مختلفة.
`finder.py` بيعمل ده لوحده في `--import`.

---

## الخطوة 5 — اكتب الصفوف في الريبو

1. اكتب ملف TSV مؤقت: كل سطر `اللينك` ثم **تاب** ثم `اسم الصفحة` (الاسم من عنوان نتيجة البحث، بدون « | Facebook» أو « | Cairo»):

   ```
   https://www.facebook.com/HadanatEgypt<TAB>دليل الحضانات في مصر
   ```

2. استورد (ده بيحدّث `data/pages.json` و`data/pages.csv` و`data/pages.xlsx` و`docs/index.html` و`docs/data/pages.json` مع بعض):

   ```bash
   cd <نسخة الريبو المحلية>
   python3 finder.py --import /tmp/harvest.tsv
   ```

   الناتج المتوقع: `استيراد: N جديد، M مرفوض، الإجمالي T`

3. اتأكد إن الصفوف دخلت:

   ```bash
   grep -c '' data/pages.csv          # لازم يزيد بعدد الصفوف الجديدة
   python3 -c "import openpyxl;print(openpyxl.load_workbook('data/pages.xlsx').active.max_row)"
   ```

4. ادفع الملفات بالتوكن اللي جبته من الـvault (الخطوة اللي فوق)، من غير ما تطبعه في أي مخرَج.
   PUT على Contents API: مسار الملف + base64 للمحتوى + `sha` لو الملف موجود:

   ```
   PUT https://api.github.com/repos/tahmaamin333-crypto/fb-pages-finder/contents/<path>
   { "message": "حصاد <الموضوع>", "content": "<base64>", "branch": "main", "sha": "<sha القديم لو موجود>" }
   ```

   الملفات اللي بتتدفع: `data/pages.json`, `data/pages.csv`, `data/pages.xlsx`, `data/last_run.json`,
   `docs/index.html`, `docs/data/pages.json`, `config.json`, `data/last_harvest.json`.

---

## الخطوة 6 — اكتب في نفس الشيت الثابت

- **ملف واحد ثابت**، مفيش ملف جديد كل مرة: `1q1TPo0MiLp6HySRx-u9X6C6RSfZFpLFJ_nrXpiRCGm0`
- التبويب: **«لينكات الصفحات»**
- الأعمدة بالترتيب (٧ أعمدة، والصف الأول هو العناوين):

  | A | B | C | D | E | F | G |
  |---|---|---|---|---|---|---|
  | اسم الصفحة | اللينك | الموضوع | المكان | تاريخ الجمع | المصدر | حالة اللينك |

1. اقرا `data/pages.csv` وحوّله لمصفوفة JSON (سطر العناوين + كل الصفوف).
2. امسح المحتوى القديم:

   ```bash
   tools google-sheets clear-range --spreadsheet-id 1q1TPo0MiLp6HySRx-u9X6C6RSfZFpLFJ_nrXpiRCGm0 \
     --range "لينكات الصفحات!A1:G400"
   ```

3. اكتب كل الصفوف مرة واحدة بـ `RAW` (مش `USER_ENTERED`، عشان اللينكات ما تتحولش لصيغة تانية):

   ```bash
   tools google-sheets write-range --spreadsheet-id 1q1TPo0MiLp6HySRx-u9X6C6RSfZFpLFJ_nrXpiRCGm0 \
     --range "لينكات الصفحات!A1" --value-input-option RAW --values-file /tmp/sheet_values.json
   ```

4. **اتأكد إن الكتابة نجحت** بالرجوع للسؤال ده:

   ```bash
   tools google-sheets read-range --spreadsheet-id 1q1TPo0MiLp6HySRx-u9X6C6RSfZFpLFJ_nrXpiRCGm0 \
     --range "لينكات الصفحات!A1:G5"
   ```

   لازم تلاقي نفس عدد الصفوف اللي كتبتها (`row_count` في ناتج الكتابة) وأول صف فيه «اسم الصفحة».
   لو العدد مش مطابق، أعد الكتابة مرة واحدة، وبعدها بلّغ الـparent بفشل الكتابة.

---

## الخطوة 7 — ملف آخر حصاد (بيتكتب لوحده)

`data/last_harvest.json` بقى بيتكتب من جوه `finder.py` نفسه (`write_last_harvest`) في آخر أي تشغيل ناجح،
سواء حصاد من المتصفح (`--import`) أو حصاد عادي. **مش خطوة يدوية، ومتحاولش تكتبه بإيدك.**

- لو شغّلت الحصاد بالطريقة الصح، الملف هيتحدّث لوحده وهتلاقيه في الفرق اللي هتدفعه (`data/`).
- لو لقيت الملف أقدم من `data/last_run.json`، يبقى الحصاد ما اشتغلش صح: اعمله من الأول بدل ما تكتب التاريخ بإيدك.
- الـworkflow نفسه فيه خطوة «فحص تحديث last_harvest» بتفشل لو الملف أقدم من آخر تشغيل ناجح، فالحالة دي مش هتعدي صامتة.

---

## الخطوة 8 — رد على الإشعار بتعليق صادق

علّق على نفس الإشعار (رقم ١ في الخطوة 1) بالنص ده بالظبط، مع تبديل القيم:

```
تم تسجيل الطلب.

- الموضوع: <الموضوع>
- المكان: <المكان>

البحث نفسه بيتنفّذ من جلسة المتصفح: فيسبوك ومحركات البحث بيرفضوا الوصول الآلي من سيرفرات جيت هاب.
الشيت اتحدّث في نفس الملف ونفس التبويب.

صفوف جديدة اتضافت: <N>
إجمالي الصفوف في الشيت: <T>
```

- لو N = 0 اكتب: `مفيش صفوف جديدة في الحصاد ده. الصفوف القديمة زي ما هي (<T> صف).`
- **ممنوع** تكتب «تم التشغيل» وتسكت، أو تكتب رقم صفوف مش متأكد منه.

التعليق بيتعمل بـ `gh issue comment <NUMBER> --body-file` أو بـ `POST /repos/.../issues/<NUMBER>/comments`.
لو التوكن الحالي مالوش صلاحية Issues، اعمل التعليق من المتصفح (فتح الإشعار ← مربع التعليق ← Comment).

---

## الخطوة 9 — اقفل الشغل

```bash
tools cloud_browser report --lease-id <LEASE> --website google.com --outcome success --did found
tools cloud_browser report --lease-id <LEASE> --website github.com --outcome success --did found
tools cloud_browser_scheduler release --lease-id <LEASE>
```

وبعّد تقرير للـparent فيه: عدد الصفوف الجديدة، الإجمالي، المصادر اللي اشتغلت، وأي حاجة اتحجبت.

---

## أخطاء معروفة وحلولها

| العرض | المعنى | التصرف |
|---|---|---|
| فيسبوك بيرجع `HTTP 400` أو صفحة تسجيل دخول | فيسبوك بيرفض القراءة الآلية | عادي ومتوقع. متحاولش تتحقق بتحميل الصفحة؛ اعتمد على شكل اللينك + إنه جاي من نتيجة بحث. |
| `HTTP 403` أو `429` من DuckDuckGo / Mojeek / SearXNG | المحرك رافض IP السيرفر | متكررش عليه. انتقل للمحرك اللي بعده، وسجّل إنه فشل. |
| Bing بيرجع نتايج مش فيها فيسبوك خالص | Bing بيسقط `site:` لما يشك إنك بوت | استخدم `format=rss` بدل HTML، أو جوجل من المتصفح. |
| Bing RSS بيرجع 0 عناصر | مفيش نتايج للاستعلام ده | جرّب استعلام أوسع (من غير المكان) أو بالإنجليزي. |
| جوجل «لم ينجح بحثك عن …» | فعلاً مفيش نتايج للاستعلام | وسّع الاستعلام؛ متعدّلش الكود. |
| كابتشا على جوجل من السيرفر | جوجل شاكك في IP | من السيرفر: استخدم Bing RSS. من متصفح المستخدم: استنى ٣٠ ثانية واقرا تاني، وبعدها جرّب config تاني مرة واحدة. |
| صفحات `/p/` فيها `%D8%…` (عربي مُرمَّز) | لينك صفحة قديمة بعنوان عربي | سيبها مُرمَّزة زي ما هي في الشيت؛ متفكّش الترميز ولا تترجمها، اللينك المُرمَّز هو اللي بيفتح. |
| نفس الصفحة ظهرت بلينكين (`/Name` و`/Name-12345`) | نفس الصفحة | المفتاح الرقمي بيمنع التكرار؛ لو ظهرت تاني راجع `data/pages.json` وامسح الأقدم. |
| الصفحة على GitHub Pages بترجع 404 بعد دفع `docs/` | نشر الصفحة بياخد دقيقة | استنى ٦٠–٩٠ ثانية وجرّب تاني. |
| الأكشن مش بيبدأ لما الإشعار بيتعمل | `if` بيرفض غير صاحب الريبو أو عنوان غير «تشغيل» | اتأكد إن العنوان «تشغيل» بالظبط والإشعار من صاحب الريبو. |

---

## قواعد ثابتة

1. مفيش لينك مخترع: كل لينك لازم ييجي من نتيجة بحث فعلية.
2. مفيش صف بيتكتب في الشيت قبل ما يعدّي فلتر `clean_url`.
3. الشيت ملف واحد، نفس التبويب، كل مرة.
4. `data/last_harvest.json` بيتحدّث بعد كل حصاد، وإلا الـwake هيعيد نفس الطلب.
5. التعليق على الإشعار بيقول الحقيقة: صفر يعني صفر.
