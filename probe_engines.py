#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""فحص محركات بحث من بيئة GitHub Actions: أي محرك بيرجع نتايج فعلية."""
import json, os, re, urllib.parse, urllib.request, urllib.error, time

UA = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
      "(KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36")

def get(url, data=None, ua=UA, lang="ar,en;q=0.8", timeout=25):
    h = {"User-Agent": ua, "Accept-Language": lang,
         "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8"}
    req = urllib.request.Request(url, data=data, headers=h)
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return r.status, r.read().decode("utf-8", "replace")
    except urllib.error.HTTPError as e:
        return e.code, e.read().decode("utf-8", "replace")[:2000]
    except Exception as e:
        return 0, "ERR:%s" % e

def count(body, domain):
    return len(set(re.findall(r"%s/([A-Za-z0-9._%%\-]{2,60})" % re.escape(domain), body)))

Q_FB = 'site:facebook.com حضانات أطفال القاهرة'
Q_FB_EN = 'site:facebook.com nursery cairo'
Q_GH = 'site:github.com python'

tests = []
def add(name, url, data=None, ua=UA, probe=None):
    tests.append((name, url, data, ua, probe))

add("bing_gh", "https://www.bing.com/search?q=" + urllib.parse.quote(Q_GH) + "&count=20", probe="github.com")
add("bing_fb_ar", "https://www.bing.com/search?q=" + urllib.parse.quote(Q_FB) + "&count=30", probe="facebook.com")
add("bing_fb_en", "https://www.bing.com/search?q=" + urllib.parse.quote(Q_FB_EN) + "&count=30", probe="facebook.com")
add("bing_fb_noop", "https://www.bing.com/search?q=" + urllib.parse.quote("facebook.com حضانات أطفال القاهرة") + "&count=30", probe="facebook.com")
add("yahoo_fb", "https://search.yahoo.com/search?p=" + urllib.parse.quote(Q_FB), probe="facebook.com")
add("dogpile_fb", "https://www.dogpile.com/serp?q=" + urllib.parse.quote(Q_FB), probe="facebook.com")
add("ask_fb", "https://www.ask.com/web?q=" + urllib.parse.quote(Q_FB), probe="facebook.com")
add("ecosia_fb", "https://www.ecosia.org/search?q=" + urllib.parse.quote(Q_FB), probe="facebook.com")
add("startpage_fb", "https://www.startpage.com/sp/search?query=" + urllib.parse.quote(Q_FB), probe="facebook.com")
add("marginalia_fb", "https://search.marginalia.nu/search?query=" + urllib.parse.quote("facebook nursery cairo"), probe="facebook.com")
add("mojeek_alt_ua", "https://www.mojeek.com/search?q=" + urllib.parse.quote(Q_FB_EN),
    ua="Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Safari/537.36", probe="facebook.com")
add("ddg_lite_post", "https://lite.duckduckgo.com/lite/",
    data=urllib.parse.urlencode({"q": Q_FB}).encode(), probe="facebook.com")
add("google_fb", "https://www.google.com/search?q=" + urllib.parse.quote(Q_FB) + "&num=30&hl=ar", probe="facebook.com")
add("google_nojs", "https://www.google.com/search?q=" + urllib.parse.quote(Q_FB) + "&num=30&gbv=1&hl=ar", probe="facebook.com")
for inst in ["https://searx.be", "https://search.inetol.net", "https://baresearch.org",
             "https://search.hbubli.cc", "https://priv.au", "https://opnxng.com",
             "https://search.rhscz.eu", "https://searx.tiekoetter.com", "https://paulgo.io"]:
    add("searx:" + inst.split("//")[1], inst + "/search?q=" + urllib.parse.quote(Q_FB), probe="facebook.com")

report = {"when": time.strftime("%Y-%m-%d %H:%M"), "results": []}
for name, url, data, ua, probe in tests:
    st, body = get(url, data=data, ua=ua)
    hits = count(body, probe) if probe else 0
    note = ""
    if st == 200 and hits == 0:
        note = "200 بس مفيش لينكات " + probe
    report["results"].append({"engine": name, "status": st, "bytes": len(body), "hits": hits, "note": note})
    print("%-28s status=%-4s bytes=%-7s hits=%-3s %s" % (name, st, len(body), hits, note), flush=True)
    time.sleep(0.8)

os.makedirs("data", exist_ok=True)
with open("data/probe.json", "w", encoding="utf-8") as f:
    json.dump(report, f, ensure_ascii=False, indent=1)
print("done")
