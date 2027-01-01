#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
أداة جمع لينكات صفحات فيسبوك حسب موضوع ومكان.

الطريقة: فيسبوك بيرفض القراءة الآلية المباشرة، فالأداة بتجيب اللينكات من
نتايج محركات البحث (site:facebook.com + الموضوع)، بتتأكد إن اللينك صفحة
حقيقية مش بوست ولا مجموعة، بتشيل التكرار، وبتكتب النتيجة في ملفات
data/pages.csv و data/pages.xlsx و data/pages.json.
"""
import csv
import io
import json
import os
import re
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
import zipfile
from datetime import datetime, timedelta, timezone

ROOT = os.path.dirname(os.path.abspath(__file__))
CONFIG_PATH = os.path.join(ROOT, "config.json")
DATA_DIR = os.path.join(ROOT, "data")
DOCS_DIR = os.path.join(ROOT, "docs")
CAIRO = timezone(timedelta(hours=2))

UA = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
      "(KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36")

DEFAULT_CONFIG = {
    "topic": "حضانات أطفال",
    "place": "مصر",
    "max_pages": 120,
    "max_queries_per_engine": 4,
    "engines": ["duckduckgo", "bing", "bing_rss", "mojeek", "searx", "google_cse"],
    "searx_instances": [
        "https://searx.be",
        "https://search.inetol.net",
        "https://baresearch.org",
        "https://search.hbubli.cc",
        "https://priv.au",
        "https://searx.tiekoetter.com",
    ],
    "verify": True,
    "settings_sheet": "",
    "updated_at": "",
}


# ---------------------------------------------------------------- helpers
def now_local():
    return datetime.now(CAIRO).strftime("%Y-%m-%d %H:%M")


def today_local():
    return datetime.now(CAIRO).strftime("%Y-%m-%d")


def log(msg):
    print(msg, flush=True)


def http_get(url, data=None, timeout=25, headers=None, lang="ar,en;q=0.8"):
    h = {
        "User-Agent": UA,
        "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
        "Accept-Language": lang,
    }
    if headers:
        h.update(headers)
    req = urllib.request.Request(url, data=data, headers=h)
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            raw = r.read()
            try:
                body = raw.decode("utf-8")
            except UnicodeDecodeError:
                body = raw.decode("utf-8", "replace")
            return r.status, body, r.geturl()
    except urllib.error.HTTPError as e:
        try:
            body = e.read().decode("utf-8", "replace")
        except Exception:
            body = ""
        return e.code, body, url
    except Exception as e:  # noqa: BLE001 - network errors are data here
        return 0, "ERR:%s" % e, url


# ------------------------------------------------------- facebook url rules
RESERVED = {
    "watch", "marketplace", "gaming", "login", "login.php", "help", "policies",
    "business", "ads", "sharer", "sharer.php", "dialog", "plugins", "tr",
    "settings", "messages", "notifications", "bookmarks", "memories",
    "fundraisers", "search", "hashtag", "stories", "story.php", "reel", "reels",
    "live", "video", "videos", "photo", "photos", "photo.php", "notes",
    "questions", "offers", "places", "directory", "public", "friends", "saved",
    "create", "logout", "recover", "checkpoint", "legal", "privacy", "cookie",
    "terms", "about", "developers", "careers", "jobs", "press", "investors",
    "safety", "community", "groups", "events", "sponsor", "support",
    "instantgames", "payments", "l.php", "connect", "permalink.php", "share",
    "media", "profile.php", "people", "home.php", "bookmarks.php", "p", "policies.php",
    "ajax", "api", "graphql", "fbml", "iframe", "dialog", "device", "email",
    "login", "mobile", "n", "oid", "r.php", "reg", "signup", "terms.php",
}

BAD_SEGMENT_PREFIXES = (
    "posts", "photos", "videos", "groups", "events", "permalink.php",
    "story.php", "photo.php", "watch", "reel", "share", "sharer", "plugins",
    "dialog", "login", "l.php", "connect", "hashtag", "search", "media",
    "profile.php", "p/", "people/", "notes", "questions", "comments",
    "fundraisers", "settings", "messages", "notifications", "marketplace",
    "gaming", "stories", "business", "help", "policies", "ads", "ajax",
)

FB_URL_RE = re.compile(
    r"https?://(?:[a-z]{2}-[a-z]{2}\.)?(?:www\.|m\.|web\.|mbasic\.)?facebook\.com/[^\s\"'<>\\)\]]+",
    re.I,
)


def clean_url(raw):
    """حوّل لينك خام إلى صيغة موحّدة أو None لو مش لينك صفحة."""
    if not raw:
        return None
    url = raw.strip()
    if url.startswith("//"):
        url = "https:" + url
    # فك روابط تحويل داك داك جو
    if "duckduckgo.com/l/" in url:
        q = urllib.parse.parse_qs(urllib.parse.urlparse(url).query)
        if "uddg" in q:
            url = q["uddg"][0]
    if "bing.com/ck/a" in url:
        q = urllib.parse.parse_qs(urllib.parse.urlparse(url).query)
        u = q.get("u", [""])[0]
        if u.startswith("a1"):
            u = u[2:]
        if u:
            pad = "=" * (-len(u) % 4)
            try:
                import base64
                url = base64.urlsafe_b64decode(u + pad).decode("utf-8", "replace")
            except Exception:
                pass
    if "google.com/url" in url:
        q = urllib.parse.parse_qs(urllib.parse.urlparse(url).query)
        if "q" in q:
            url = q["q"][0]
    if "r.search.yahoo.com" in url or "/RU=" in url:
        m = re.search(r"/RU=([^/]+)/", url)
        if m:
            url = urllib.parse.unquote(m.group(1))

    p = urllib.parse.urlparse(url if "//" in url else "https://" + url)
    host = (p.netloc or "").lower()
    if not host.endswith("facebook.com"):
        return None
    path = p.path or "/"
    path = re.sub(r"^/[a-z]{2}(?:[-_][a-z]{2})?(?=/)", "", path)  # /ar-eg/...
    path = path.strip("/")
    if not path:
        return None
    low = path.lower()
    if "?" in path or "#" in path:
        return None
    # /p/Name-12345 صفحة قديمة، لازم تتفحص قبل البادئات الممنوعة
    if low.startswith("p/"):
        rest = path[2:]
        if re.match(r"^[^/]+-\d+$", rest):
            pid = rest.rsplit("-", 1)[1]
            return {"url": "https://www.facebook.com/p/" + rest, "slug": rest.lower(), "id": pid}
        return None
    if low.startswith(BAD_SEGMENT_PREFIXES):
        return None
    first = low.split("/")[0]
    if first in RESERVED:
        return None

    # صفحات بالشكل القديم /pages/Name/12345
    m = re.match(r"^pages/([^/]+)(?:/(\d+))?/?$", path, re.I)
    if m:
        pid = m.group(2)
        slug = m.group(1)
        if pid:
            return {"url": "https://www.facebook.com/pages/%s/%s" % (slug, pid),
                    "slug": slug.lower(), "id": pid}
        return {"url": "https://www.facebook.com/pages/%s" % slug,
                "slug": slug.lower(), "id": ""}
    # صفحة عادية: مقطع واحد
    if "/" not in path:
        m2 = re.match(r"^(.+)-(\d{6,})$", path)
        if m2:
            return {"url": "https://www.facebook.com/" + path, "slug": path.lower(), "id": m2.group(2)}
        if re.match(r"^\d{6,}$", path):
            return {"url": "https://www.facebook.com/" + path, "slug": path, "id": path}
        if re.match(r"^[A-Za-z0-9._\-\u0600-\u06FF%]+$", path) and len(path) >= 3:
            return {"url": "https://www.facebook.com/" + path, "slug": path.lower(), "id": ""}
    return None


def extract_candidates(body, engine):
    """كل لينكات فيسبوك في نص صفحة نتايج + عناوين تقريبية."""
    out = []
    # فك روابط التحويل الأول
    body = body.replace("&amp;", "&")
    for m in FB_URL_RE.finditer(body):
        raw = m.group(0).rstrip(".,);&")
        info = clean_url(raw)
        if info:
            out.append({"url": info["url"], "slug": info["slug"], "id": info["id"], "engine": engine})
    # روابط داك داك جو الملفوفة
    for m in re.finditer(r"uddg=([^&\"']+)", body):
        try:
            raw = urllib.parse.unquote(m.group(1))
        except Exception:
            continue
        info = clean_url(raw)
        if info:
            out.append({"url": info["url"], "slug": info["slug"], "id": info["id"], "engine": engine})
    return out


def pair_titles(body, engine):
    """عنوان لكل لينك فيسبوك لما يكون اللينك جوه <a>."""
    pairs = {}
    for m in re.finditer(r"<a[^>]+href=[\"']([^\"']+)[\"'][^>]*>(.*?)</a>", body, re.S | re.I):
        href, text = m.group(1), m.group(2)
        text = re.sub(r"<[^>]+>", " ", text)
        text = re.sub(r"\s+", " ", text).strip()
        info = clean_url(href)
        if info and text and len(text) > 1:
            pairs.setdefault(info["url"], text)
    return pairs


# ---------------------------------------------------------------- engines
def q_ddg(query):
    url = "https://html.duckduckgo.com/html/"
    st, body, _ = http_get(url, data=urllib.parse.urlencode({"q": query}).encode())
    if st != 200 or "result__a" not in body:
        return [], "ddg status=%s bytes=%s" % (st, len(body))
    return extract_candidates(body, "duckduckgo") + _pairs_to_candidates(pair_titles(body, "ddg"), "duckduckgo"), ""


def _pairs_to_candidates(pairs, engine):
    out = []
    for u in pairs:
        info = clean_url(u)
        if info:
            out.append({"url": info["url"], "slug": info["slug"], "id": info["id"],
                        "engine": engine, "title": pairs[u]})
    return out


def q_bing(query):
    url = ("https://www.bing.com/search?q=" + urllib.parse.quote(query)
           + "&count=30&mkt=en-US&setlang=en")
    st, body, _ = http_get(url)
    if st != 200:
        return [], "bing status=%s" % st
    cites = re.findall(r"<cite[^>]*>(.*?)</cite>", body, re.S)
    out = []
    for c in cites:
        c = re.sub(r"<[^>]+>", "", c).strip()
        info = clean_url(c if "//" in c else "https://" + c)
        if info:
            out.append({"url": info["url"], "slug": info["slug"], "id": info["id"], "engine": "bing"})
    if not out:
        out = extract_candidates(body, "bing")
    return out, "bing cites=%d" % len(cites)


def q_bing_rss(query):
    url = "https://www.bing.com/search?format=rss&q=" + urllib.parse.quote(query)
    st, body, _ = http_get(url)
    if st != 200:
        return [], "bing_rss status=%s" % st
    out = []
    for m in re.finditer(r"<item>(.*?)</item>", body, re.S):
        item = m.group(1)
        lm = re.search(r"<link>(.*?)</link>", item, re.S)
        tm = re.search(r"<title>(.*?)</title>", item, re.S)
        if not lm:
            continue
        link = lm.group(1).strip()
        title = re.sub(r"<[^>]+>", "", tm.group(1)).strip() if tm else ""
        info = clean_url(link)
        if info:
            out.append({"url": info["url"], "slug": info["slug"], "id": info["id"],
                        "engine": "bing_rss", "title": title})
    return out, "bing_rss items=%d" % len(out)


def q_mojeek(query):
    url = "https://www.mojeek.com/search?q=" + urllib.parse.quote(query)
    st, body, _ = http_get(url)
    if st != 200:
        return [], "mojeek status=%s" % st
    return extract_candidates(body, "mojeek") + _pairs_to_candidates(pair_titles(body, "mojeek"), "mojeek"), ""


def q_searx(query, instances):
    last = ""
    for base in instances:
        url = base + "/search?q=" + urllib.parse.quote(query)
        st, body, _ = http_get(url, timeout=20)
        last = "%s status=%s bytes=%s" % (base, st, len(body))
        if st == 200 and ("facebook.com" in body):
            got = extract_candidates(body, "searx") + _pairs_to_candidates(pair_titles(body, "searx"), "searx")
            if got:
                return got, last
    return [], last


def q_google_cse(query):
    key = os.environ.get("GOOGLE_CSE_KEY", "").strip()
    cx = os.environ.get("GOOGLE_CSE_ID", "").strip()
    if not key or not cx:
        return [], "google_cse skipped (no key)"
    out = []
    for start in (1, 11):
        url = ("https://www.googleapis.com/customsearch/v1?key=%s&cx=%s&num=10&start=%d&q=%s"
               % (urllib.parse.quote(key), urllib.parse.quote(cx), start, urllib.parse.quote(query)))
        st, body, _ = http_get(url)
        if st != 200:
            return out, "google_cse status=%s %s" % (st, body[:120])
        try:
            js = json.loads(body)
        except Exception:
            return out, "google_cse bad json"
        for it in js.get("items", []) or []:
            info = clean_url(it.get("link", ""))
            if info:
                out.append({"url": info["url"], "slug": info["slug"], "id": info["id"],
                            "engine": "google_cse", "title": it.get("title", "")})
        if not js.get("items"):
            break
        time.sleep(1)
    return out, "google_cse items=%d" % len(out)


ENGINE_FUNCS = {
    "duckduckgo": q_ddg,
    "bing": q_bing,
    "bing_rss": q_bing_rss,
    "mojeek": q_mojeek,
    "google_cse": q_google_cse,
}



# ---------------------------------------------------------------- browser search
def browser_search(queries, engines=("google", "bing"), per_query_pages=1):
    """بحث حقيقي بمتصفح Chromium (Playwright). بيرجع (candidates, notes)."""
    try:
        from playwright.sync_api import sync_playwright
    except Exception as e:  # noqa: BLE001
        return [], {"browser": "playwright مش متاح: %s" % e}
    cands, notes = [], {}
    urls = []
    for q in queries:
        urls.append(("google", q, 0))
        if per_query_pages > 1:
            urls.append(("google", q, 10))
    with sync_playwright() as p:
        browser = p.chromium.launch(headless=True, args=["--no-sandbox", "--disable-blink-features=AutomationControlled"])
        ctx = browser.new_context(
            locale="ar-EG", timezone_id="Africa/Cairo",
            user_agent=("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
                        "(KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36"),
            viewport={"width": 1366, "height": 900})
        for eng, q, start in urls:
            if eng == "google":
                url = "https://www.google.com/search?q=%s&num=30&hl=ar&gl=eg" % urllib.parse.quote(q)
                if start:
                    url += "&start=%d" % start
            page = ctx.new_page()
            try:
                page.goto(url, wait_until="domcontentloaded", timeout=45000)
                page.wait_for_timeout(2500)
                # صفحة موافقة الكوكيز
                try:
                    for txt in ("Accept all", "قبول الكل", "أوافق"):
                        b = page.query_selector("button:has-text('%s')" % txt)
                        if b:
                            b.click()
                            page.wait_for_timeout(1200)
                            break
                except Exception:
                    pass
                got = page.evaluate("""() => Array.from(document.querySelectorAll('a[href]'))
                    .map(a => ({href: a.href, text: (a.innerText || '').trim()}))""")
                n = 0
                for item in got:
                    info = clean_url(item.get("href", ""))
                    if not info:
                        continue
                    title = clean_title(item.get("text", ""))
                    cands.append({"url": info["url"], "slug": info["slug"], "id": info["id"],
                                  "engine": eng, "title": title})
                    n += 1
                notes["%s:%s" % (eng, q[:40])] = "%d candidate(s)" % n
                log("  %-8s %-48s -> %d" % (eng, q[:48], n))
            except Exception as e:  # noqa: BLE001
                notes["%s:%s" % (eng, q[:40])] = "ERR %s" % str(e)[:120]
                log("  %-8s %-48s -> ERR %s" % (eng, q[:48], str(e)[:80]))
            finally:
                page.close()
            time.sleep(1.5)
        browser.close()
    return cands, notes


# ---------------------------------------------------------------- queries
def build_queries(topic, place):
    t = (topic or "").strip()
    p = (place or "").strip()
    qs = []
    qs.append('site:facebook.com "%s"' % t)
    qs.append("site:facebook.com %s" % t)
    if p:
        qs.append("site:facebook.com %s %s" % (t, p))
    qs.append("site:facebook.com/pages %s" % t)
    if p:
        qs.append('"%s" "%s" facebook صفحة' % (t, p))
    seen, out = set(), []
    for q in qs:
        if q not in seen:
            seen.add(q)
            out.append(q)
    return out


# ---------------------------------------------------------------- verify
LOGIN_TITLES = ("facebook", "تسجيل الدخول", "log in", "log into facebook", "دخول")


def verify_page(url):
    """حاول تقرا اسم الصفحة من نفس اللينك. بيرجع (name, ok, note)."""
    for candidate in (url, url.replace("www.", "mbasic.")):
        st, body, final = http_get(candidate, timeout=20)
        if st == 200 and body and len(body) > 200:
            m = re.search(r'<meta[^>]+property="og:title"[^>]+content="([^"]*)"', body, re.I)
            name = m.group(1).strip() if m else ""
            if not name:
                m = re.search(r"<title[^>]*>(.*?)</title>", body, re.S | re.I)
                name = re.sub(r"\s+", " ", m.group(1)).strip() if m else ""
            name = re.sub(r"\s*[|\-–]\s*Facebook\s*$", "", name, flags=re.I).strip()
            low = name.lower()
            if name and not any(low == t or low.startswith(t) for t in LOGIN_TITLES):
                return name, True, "HTTP 200"
        if st in (400, 403, 429):
            return "", False, "HTTP %s (فيسبوك رافض القراءة الآلية)" % st
    return "", False, "مش متاح"


# ---------------------------------------------------------------- outputs
COLUMNS = ["اسم الصفحة", "اللينك", "الموضوع", "المكان", "تاريخ الجمع", "المصدر", "حالة اللينك"]


def write_csv(path, rows):
    with open(path, "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f, quoting=csv.QUOTE_MINIMAL)
        w.writerow(COLUMNS)
        for r in rows:
            src = r.get("source") or ", ".join(r.get("engines", [])) or "بحث"
            w.writerow([r["name"], r["url"], r["topic"], r["place"], r["collected_at"],
                        src, r.get("status", "")])


def write_xlsx(path, rows):
    """ملف إكسل بسيط بدون مكتبات خارجية."""
    def esc(s):
        s = "" if s is None else str(s)
        return (s.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")
                 .replace('"', "&quot;"))

    def cell(ref, val):
        return ('<c r="%s" t="inlineStr"><is><t xml:space="preserve">%s</t></is></c>'
                % (ref, esc(val)))

    def col(i):
        s = ""
        i += 1
        while i:
            i, rem = divmod(i - 1, 26)
            s = chr(65 + rem) + s
        return s

    lines = ['<?xml version="1.0" encoding="UTF-8" standalone="yes"?>',
             '<worksheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main">',
             '<sheetPr><outlinePr/></sheetPr><sheetViews><sheetView workbookViewId="0"/></sheetViews>',
             '<sheetFormatPr defaultRowHeight="15"/>',
             '<cols><col min="1" max="1" width="40" customWidth="1"/><col min="2" max="2" width="55" customWidth="1"/>'
             '<col min="3" max="6" width="18" customWidth="1"/><col min="7" max="7" width="14" customWidth="1"/></cols>',
             '<sheetData>']
    all_rows = [COLUMNS] + [[r["name"], r["url"], r["topic"], r["place"], r["collected_at"],
                             (r.get("source") or ", ".join(r.get("engines", [])) or "بحث"), r.get("status", "")] for r in rows]
    for ri, row in enumerate(all_rows, start=1):
        cells = "".join(cell("%s%d" % (col(ci), ri), v) for ci, v in enumerate(row))
        lines.append('<row r="%d">%s</row>' % (ri, cells))
    lines.append("</sheetData></worksheet>")
    sheet = "".join(lines)

    files = {
        "[Content_Types].xml": '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        '<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">'
        '<Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>'
        '<Default Extension="xml" ContentType="application/xml"/>'
        '<Override PartName="/xl/workbook.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet.main+xml"/>'
        '<Override PartName="/xl/worksheets/sheet1.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.worksheet+xml"/>'
        '<Override PartName="/xl/styles.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.styles+xml"/>'
        '</Types>',
        "_rels/.rels": '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
        '<Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument" Target="xl/workbook.xml"/>'
        '</Relationships>',
        "xl/workbook.xml": '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        '<workbook xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main" '
        'xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships">'
        '<sheets><sheet name="لينكات الصفحات" sheetId="1" r:id="rId1"/></sheets></workbook>',
        "xl/_rels/workbook.xml.rels": '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
        '<Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/worksheet" Target="worksheets/sheet1.xml"/>'
        '<Relationship Id="rId2" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/styles" Target="styles.xml"/>'
        '</Relationships>',
        "xl/styles.xml": '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        '<styleSheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main">'
        '<fonts count="1"><font><sz val="11"/><name val="Calibri"/></font></fonts>'
        '<fills count="1"><fill><patternFill patternType="none"/></fill></fills>'
        '<borders count="1"><border/></borders>'
        '<cellStyleXfs count="1"><xf/></cellStyleXfs>'
        '<cellXfs count="1"><xf xfId="0"/></cellXfs>'
        '</styleSheet>',
        "xl/worksheets/sheet1.xml": sheet,
    }
    with zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED) as z:
        for name, content in files.items():
            z.writestr(name, content.encode("utf-8"))


def write_dashboard(cfg, pages, stats):
    os.makedirs(DOCS_DIR, exist_ok=True)
    rows = "".join(
        "<tr><td>%s</td><td><a href=\"%s\" target=\"_blank\" rel=\"noopener\">%s</a></td>"
        "<td>%s</td><td>%s</td><td>%s</td></tr>"
        % (esc_html(p["name"] or p["slug"]), esc_html(p["url"]), esc_html(p["url"]),
           esc_html(p["topic"]), esc_html(p["place"]), esc_html(p["collected_at"]))
        for p in pages[:300]
    )
    tpl = DASHBOARD_TEMPLATE
    html_out = (tpl.replace("{{TOPIC}}", esc_html(cfg.get("topic", "")))
                   .replace("{{PLACE}}", esc_html(cfg.get("place", "")))
                   .replace("{{COUNT}}", str(len(pages)))
                   .replace("{{LAST_RUN}}", esc_html(stats.get("last_run", "")))
                   .replace("{{ENGINES}}", esc_html(", ".join(
                       {"browser": "متصفح حقيقي", "google": "جوجل", "bing": "بينج",
                        "duckduckgo": "DuckDuckGo", "mojeek": "Mojeek", "searx": "SearXNG",
                        "google_cse": "Google CSE"}.get(e, e)
                       for e in stats.get("engines_ok", [])) or "—"))
                   .replace("{{ROWS}}", rows or "<tr><td colspan=\"5\">لسه مفيش لينكات.</td></tr>"))
    with open(os.path.join(DOCS_DIR, "index.html"), "w", encoding="utf-8") as f:
        f.write(html_out)
    # نسخة JSON للصفحة لو احتاجتها لاحقًا (مش الصفحة بتعتمد عليها دلوقتي)
    os.makedirs(os.path.join(DOCS_DIR, "data"), exist_ok=True)
    with open(os.path.join(DOCS_DIR, "data", "pages.json"), "w", encoding="utf-8") as f:
        json.dump({"updated_at": stats.get("last_run", ""), "count": len(pages),
                   "pages": pages[:300]}, f, ensure_ascii=False, indent=1)


def esc_html(s):
    return ("" if s is None else str(s)).replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;").replace('"', "&quot;")


DASHBOARD_TEMPLATE = """<!DOCTYPE html>
<html lang="ar" dir="rtl">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>لينكات صفحات من الفيسبوك</title>
<style>
:root{--bg:#f6f7f9;--card:#fff;--ink:#15202b;--mut:#667;--line:#e3e6ea;--acc:#0b6b4f}
*{box-sizing:border-box}
body{margin:0;background:var(--bg);color:var(--ink);font-family:system-ui,-apple-system,"Segoe UI",Tahoma,sans-serif}
header{background:var(--acc);color:#fff;padding:18px 16px}
header h1{margin:0;font-size:19px}
header p{margin:6px 0 0;font-size:13px;opacity:.9}
main{max-width:760px;margin:0 auto;padding:16px}
.card{background:var(--card);border:1px solid var(--line);border-radius:14px;padding:16px;margin-bottom:14px}
label{display:block;font-size:13px;color:var(--mut);margin:10px 0 4px}
input{width:100%;padding:11px;border:1px solid var(--line);border-radius:10px;font-size:15px;font-family:inherit}
button{margin-top:14px;width:100%;padding:13px;border:0;border-radius:10px;background:var(--acc);color:#fff;font-size:16px;font-family:inherit}
.stats{display:flex;gap:10px;flex-wrap:wrap;font-size:13px;color:var(--mut)}
.stats b{color:var(--ink)}
table{width:100%;border-collapse:collapse;font-size:13px}
th,td{text-align:right;padding:8px 6px;border-bottom:1px solid var(--line);vertical-align:top}
th{color:var(--mut);font-weight:600}
a{color:#0b57d0;word-break:break-all}
.note{font-size:12px;color:var(--mut);line-height:1.7}
</style>
</head>
<body>
<header>
  <h1>لينكات صفحات من الفيسبوك</h1>
  <p>اكتب الموضوع والمكان، ودوس تشغيل. النتيجة بتنزل في نفس شيت جوجل.</p>
</header>
<main>
  <div class="card">
    <div class="stats">
      <span>الموضوع الحالي: <b>{{TOPIC}}</b></span>
      <span>المكان: <b>{{PLACE}}</b></span>
      <span>آخر تشغيل: <b>{{LAST_RUN}}</b></span>
      <span>عدد اللينكات: <b>{{COUNT}}</b></span>
    </div>
    <label for="topic">الموضوع (مثال: حضانات أطفال، مطاعم، عيادات أسنان)</label>
    <input id="topic" value="{{TOPIC}}" placeholder="اكتب الموضوع">
    <label for="place">المكان (مثال: القاهرة، الجيزة، مصر)</label>
    <input id="place" value="{{PLACE}}" placeholder="اكتب المكان">
    <button id="go">شغّل البحث</button>
    <p class="note">
      الزرار بيفتح صفحة على جيت هاب فيها نفس الكلام جاهز — دوس «Submit new issue» وهيرجعلك هنا،
      والأداة تشتغل وتكتب النتيجة في نفس الشيت. بعد التشغيل الصفحة دي بتتحدّث لوحدها.
    </p>
  </div>
  <div class="card">
    <div class="stats"><span>محركات اشتغلت: <b>{{ENGINES}}</b></span></div>
  </div>
  <div class="card">
    <table>
      <thead><tr><th>اسم الصفحة</th><th>اللينك</th><th>الموضوع</th><th>المكان</th><th>تاريخ الجمع</th></tr></thead>
      <tbody>{{ROWS}}</tbody>
    </table>
  </div>
</main>
<script>
const REPO = "tahmaamin333-crypto/fb-pages-finder";
document.getElementById("go").onclick = () => {
  const t = document.getElementById("topic").value.trim();
  const p = document.getElementById("place").value.trim();
  const body = "الموضوع: " + t + "\\nالمكان: " + p;
  const url = "https://github.com/" + REPO + "/issues/new?title=" +
    encodeURIComponent("تشغيل") + "&body=" + encodeURIComponent(body);
  window.open(url, "_blank");
};
</script>
</body>
</html>
"""


# ---------------------------------------------------------------- main flow
def load_config():
    cfg = dict(DEFAULT_CONFIG)
    if os.path.exists(CONFIG_PATH):
        try:
            with open(CONFIG_PATH, encoding="utf-8") as f:
                cfg.update(json.load(f))
        except Exception as e:
            log("تحذير: config.json مش مقروء: %s" % e)
    for env_key, cfg_key in (("TOPIC", "topic"), ("PLACE", "place")):
        v = os.environ.get(env_key, "").strip()
        if v:
            cfg[cfg_key] = v
    return cfg


def load_settings_sheet(cfg):
    """لو فيه شيت إعدادات عام، اقرا منه الموضوع والمكان."""
    sid = (cfg.get("settings_sheet") or "").strip()
    if not sid:
        return
    url = "https://docs.google.com/spreadsheets/d/%s/export?format=csv" % sid
    st, body, _ = http_get(url, timeout=20)
    if st != 200 or not body.strip():
        log("شيت الإعدادات مش مقروء (status=%s)" % st)
        return
    for row in csv.reader(io.StringIO(body)):
        if len(row) < 2:
            continue
        k = row[0].strip()
        v = row[1].strip()
        if not v:
            continue
        if "موضوع" in k or k.lower() in ("topic", "الموضوع"):
            cfg["topic"] = v
        elif "مكان" in k or k.lower() in ("place", "المكان"):
            cfg["place"] = v


def collect(cfg, probe=False):
    queries = build_queries(cfg["topic"], cfg["place"])
    cands, notes = browser_search(queries, per_query_pages=int(cfg.get("pages_per_query", 1)))
    engines_ok = sorted({c["engine"] for c in cands})
    if not cands:
        log("المتصفح ماجابش نتايج، بجرّب المحركات عبر HTTP")
        engines = [e for e in cfg.get("engines", []) if e]
        for eng in engines:
            for q in queries[: int(cfg.get("max_queries_per_engine", 4))]:
                if eng == "searx":
                    got, note = q_searx(q, cfg.get("searx_instances", []))
                else:
                    fn = ENGINE_FUNCS.get(eng)
                    if not fn:
                        continue
                    got, note = fn(q)
                cands.extend(got)
                if got:
                    engines_ok.append(eng)
                log("  %-12s %-45s -> %d" % (eng, q[:45], len(got)))
                time.sleep(1.0)
    per_engine = {}
    for c in cands:
        per_engine.setdefault(c["engine"], 0)
        per_engine[c["engine"]] += 1
    if probe:
        with open(os.path.join(DATA_DIR, "probe.json"), "w", encoding="utf-8") as f:
            json.dump({"when": now_local(), "topic": cfg["topic"], "place": cfg["place"],
                       "notes": notes, "per_engine": per_engine}, f, ensure_ascii=False, indent=1)
    return cands, sorted(set(engines_ok)), notes, per_engine


def write_last_harvest(stats):
    """اكتب data/last_harvest.json من نفس إحصائيات التشغيل الناجح."""
    payload = {"last_harvest": stats.get("last_run") or now_local(),
               "topic": stats.get("topic", "")}
    with open(os.path.join(DATA_DIR, "last_harvest.json"), "w", encoding="utf-8") as f:
        json.dump(payload, f, ensure_ascii=False, indent=1)
    log("last_harvest: %s (%s)" % (payload["last_harvest"], payload["topic"]))

def import_harvest(path):
    """استيراد لينكات متجمّعة من متصفح حقيقي: كل سطر لينك ثم تاب ثم الاسم."""
    cfg = load_config()
    archive_path = os.path.join(DATA_DIR, "pages.json")
    archive = {"pages": {}}
    if os.path.exists(archive_path):
        try:
            with open(archive_path, encoding="utf-8") as f:
                archive = json.load(f)
        except Exception:
            archive = {"pages": {}}
    pages = archive.get("pages", {})
    added = skipped = 0
    with open(path, encoding="utf-8") as f:
        for line in f:
            line = line.rstrip("\n")
            if not line.strip():
                continue
            parts = line.split("\t")
            info = clean_url(parts[0].strip())
            if not info:
                skipped += 1
                continue
            key = info["id"] or info["slug"]
            title = clean_title(parts[1]) if len(parts) > 1 else ""
            old = pages.get(key)
            if old:
                if title:
                    old["name"] = title
                elif old.get("name"):
                    old["name"] = clean_title(old["name"])
                old["engines"] = sorted(set(old.get("engines", [])) | {"browser"})
                old["collected_at"] = today_local()
                continue
            pages[key] = {
                "url": info["url"], "slug": info["slug"], "id": info["id"],
                "name": title or humanize(info["slug"]),
                "topic": cfg["topic"], "place": cfg["place"],
                "engines": ["browser"], "first_seen": today_local(),
                "collected_at": today_local(), "verified": False,
                "status": "صفحة (من نتيجة بحث جوجل)", "note": "من متصفح حقيقي",
            }
            added += 1
    archive = {"updated_at": now_local(), "topic": cfg["topic"], "place": cfg["place"], "pages": pages}
    with open(archive_path, "w", encoding="utf-8") as f:
        json.dump(archive, f, ensure_ascii=False, indent=1)
    rows = sorted(pages.values(), key=lambda p: (p.get("collected_at", ""), p.get("name", "")), reverse=True)
    write_csv(os.path.join(DATA_DIR, "pages.csv"), rows)
    write_xlsx(os.path.join(DATA_DIR, "pages.xlsx"), rows)
    stats = {"last_run": now_local(), "topic": cfg["topic"], "place": cfg["place"],
             "total": len(rows), "new_this_run": added, "engines_ok": ["browser"], "engine_notes": {}}
    with open(os.path.join(DATA_DIR, "last_run.json"), "w", encoding="utf-8") as f:
        json.dump(stats, f, ensure_ascii=False, indent=1)
    write_last_harvest(stats)
    write_dashboard(cfg, rows, stats)
    log("استيراد: %d جديد، %d مرفوض، الإجمالي %d" % (added, skipped, len(rows)))


def apply_issue_body():
    """اقرا الموضوع والمكان من نص الإشعار وحدّث config.json."""
    body = os.environ.get("ISSUE_BODY", "") or ""
    cfg = dict(DEFAULT_CONFIG)
    if os.path.exists(CONFIG_PATH):
        try:
            with open(CONFIG_PATH, encoding="utf-8") as f:
                cfg.update(json.load(f))
        except Exception:
            pass
    topic, place = "", ""
    for line in body.splitlines():
        line = line.strip().lstrip("-*•").strip()
        if not line:
            continue
        parts = re.split(r"[:：]", line, 1)
        if len(parts) < 2:
            continue
        label, value = parts[0].strip(), parts[1].strip()
        if not value:
            continue
        if "موضوع" in label or label.lower() in ("topic", "subject"):
            topic = value
        elif "مكان" in label or label.lower() in ("place", "location", "city", "area"):
            place = value
    changed = []
    if topic and topic != cfg.get("topic"):
        cfg["topic"] = topic
        changed.append("الموضوع: " + topic)
    if place and place != cfg.get("place"):
        cfg["place"] = place
        changed.append("المكان: " + place)
    cfg["updated_at"] = now_local()
    with open(CONFIG_PATH, "w", encoding="utf-8") as f:
        json.dump(cfg, f, ensure_ascii=False, indent=2)
        f.write("\n")
    log("إعدادات الإشعار: " + (", ".join(changed) if changed else "مفيش تغيير"))


def main():
    if "--import" in sys.argv:
        os.makedirs(DATA_DIR, exist_ok=True)
        import_harvest(sys.argv[sys.argv.index("--import") + 1])
        return
    if "--from-issue" in sys.argv:
        apply_issue_body()
        return
    os.makedirs(DATA_DIR, exist_ok=True)
    cfg = load_config()
    load_settings_sheet(cfg)
    probe = "--probe" in sys.argv
    log("الموضوع: %s | المكان: %s" % (cfg["topic"], cfg["place"]))
    cands, engines_ok, engine_notes, per_engine = collect(cfg, probe=probe)

    if probe:
        probe_out = {"when": now_local(), "topic": cfg["topic"], "place": cfg["place"],
                     "engines": per_engine, "engines_ok": engines_ok}
        with open(os.path.join(DATA_DIR, "probe.json"), "w", encoding="utf-8") as f:
            json.dump(probe_out, f, ensure_ascii=False, indent=1)
        log(json.dumps(probe_out, ensure_ascii=False)[:2000])
        return

    # تجميع وإزالة التكرار
    by_key = {}
    for c in cands:
        key = c.get("id") or c["slug"]
        cur = by_key.setdefault(key, {"url": c["url"], "slug": c["slug"], "id": c.get("id", ""),
                                      "engines": set(), "title": ""})
        cur["engines"].add(c["engine"])
        if not cur["title"] and c.get("title"):
            cur["title"] = c["title"]
    log("مرشحين فريدين: %d" % len(by_key))

    # حمّل الأرشيف القديم
    archive_path = os.path.join(DATA_DIR, "pages.json")
    archive = {"pages": {}}
    if os.path.exists(archive_path):
        try:
            with open(archive_path, encoding="utf-8") as f:
                archive = json.load(f)
        except Exception:
            archive = {"pages": {}}
    pages = archive.get("pages", {})
    before_keys = set(pages.keys())

    # تحقق من أول max_pages صفحة جديدة
    limit = int(cfg.get("max_pages", 120))
    checked = 0
    for key, c in by_key.items():
        old = pages.get(key)
        if old and old.get("verified"):
            continue
        if checked >= limit:
            break
        checked += 1
        name, ok, note = ("", False, "لم يتم التحقق")
        if cfg.get("verify", True):
            name, ok, note = verify_page(c["url"])
            time.sleep(0.7)
        title = clean_title(c.get("title", "")) or name
        entry = {
            "url": c["url"],
            "slug": c["slug"],
            "id": c.get("id", ""),
            "name": title or humanize(c["slug"]),
            "topic": cfg["topic"],
            "place": cfg["place"],
            "engines": sorted(c["engines"]),
            "first_seen": (old or {}).get("first_seen", today_local()),
            "collected_at": today_local(),
            "verified": bool(ok),
            "status": "صفحة مؤكدة (التحميل نجح)" if ok else "صفحة (من نتيجة بحث جوجل)",
            "note": note,
        }
        if old:
            entry["first_seen"] = old.get("first_seen", entry["first_seen"])
            entry["verified"] = entry["verified"] or bool(old.get("verified"))
            if entry["verified"]:
                entry["status"] = "صفحة مؤكدة (التحميل نجح)"
            if not title and old.get("name"):
                entry["name"] = old["name"]
        pages[key] = entry
        log("  %s %-50s %s" % ("✓" if ok else "•", entry["url"][:50], note))

    archive = {"updated_at": now_local(), "topic": cfg["topic"], "place": cfg["place"],
               "pages": pages}
    with open(archive_path, "w", encoding="utf-8") as f:
        json.dump(archive, f, ensure_ascii=False, indent=1)

    # رتّب: الأحدث جمعًا الأول
    rows = sorted(pages.values(), key=lambda p: (p.get("collected_at", ""), p.get("name", "")), reverse=True)
    write_csv(os.path.join(DATA_DIR, "pages.csv"), rows)
    write_xlsx(os.path.join(DATA_DIR, "pages.xlsx"), rows)

    stats = {
        "last_run": now_local(),
        "topic": cfg["topic"],
        "place": cfg["place"],
        "total": len(rows),
        "new_this_run": len(set(pages.keys()) - before_keys),
        "engines_ok": engines_ok,
        "engine_notes": engine_notes,
    }
    with open(os.path.join(DATA_DIR, "last_run.json"), "w", encoding="utf-8") as f:
        json.dump(stats, f, ensure_ascii=False, indent=1)
    write_last_harvest(stats)
    write_dashboard(cfg, rows, stats)
    log("تم: %d لينك، منهم %d متحقَّق منهم، النهاردة %d"
        % (len(rows), sum(1 for p in rows if p.get("verified")), stats["new_this_run"]))


CITY_SUFFIX = ("Cairo", "Giza", "Egypt", "Alexandria", "Qalyubia", "6th of October",
                "القاهرة", "الجيزة", "مصر", "الإسكندرية")


def clean_title(t):
    t = (t or "").strip()
    t = re.sub(r"\s*[|\-–]\s*Facebook\b.*$", "", t, flags=re.I)
    t = re.sub(r"\s*Facebook\s*·.*$", "", t, flags=re.I)
    t = re.sub(r"\s*·\s*أكثر من.*$", "", t)
    t = re.sub(r"\s*Facebook\s*$", "", t, flags=re.I)
    for city in CITY_SUFFIX:
        t = re.sub(r"\s*\|\s*%s\s*$" % re.escape(city), "", t)
    t = re.sub(r"\s+", " ", t).strip(" |·-–")
    return t


def humanize(slug):
    s = re.sub(r"[._\-]+", " ", slug)
    s = re.sub(r"\d{6,}$", "", s).strip()
    return s or slug


if __name__ == "__main__":
    main()
