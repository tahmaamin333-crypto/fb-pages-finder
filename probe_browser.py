#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""فحص محركات البحث من متصفح حقيقي (Playwright) جوه GitHub Actions."""
import json, os, re, sys, time

QUERIES = [
    ("bing_ar", "https://www.bing.com/search?q=site%3Afacebook.com+%D8%AD%D8%B6%D8%A7%D9%86%D8%A7%D8%AA+%D8%A3%D8%B7%D9%81%D8%A7%D9%84+%D8%A7%D9%84%D9%82%D8%A7%D9%87%D8%B1%D8%A9&count=30&setlang=ar"),
    ("bing_en", "https://www.bing.com/search?q=site%3Afacebook.com+nursery+cairo&count=30"),
    ("google_ar", "https://www.google.com/search?q=site%3Afacebook.com+%D8%AD%D8%B6%D8%A7%D9%86%D8%A7%D8%AA+%D8%A3%D8%B7%D9%81%D8%A7%D9%84+%D8%A7%D9%84%D9%82%D8%A7%D9%87%D8%B1%D8%A9&num=30&hl=ar&gl=eg"),
    ("ddg", "https://duckduckgo.com/?q=site%3Afacebook.com+nursery+cairo&kl=eg-ar"),
]

def main():
    from playwright.sync_api import sync_playwright
    out = {"when": time.strftime("%Y-%m-%d %H:%M"), "results": []}
    with sync_playwright() as p:
        browser = p.chromium.launch(headless=True, args=["--no-sandbox", "--disable-blink-features=AutomationControlled"])
        ctx = browser.new_context(
            locale="ar-EG",
            user_agent=("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
                        "(KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36"),
            viewport={"width": 1366, "height": 900},
        )
        for name, url in QUERIES:
            page = ctx.new_page()
            rec = {"engine": name, "status": None, "title": "", "fb_links": [], "note": ""}
            try:
                resp = page.goto(url, wait_until="domcontentloaded", timeout=45000)
                rec["status"] = resp.status if resp else None
                page.wait_for_timeout(3500)
                rec["title"] = page.title()
                hrefs = page.eval_on_selector_all("a[href]", "els => els.map(e => e.href)")
                fbs = []
                for h in hrefs:
                    m = re.match(r"https?://(?:[a-z]{2}-[a-z]{2}\.)?(?:www\.|m\.|web\.)?facebook\.com/([A-Za-z0-9._%\-]+)", h)
                    if m and m.group(1).lower() not in ("sharer.php", "login", "policies", "help", "tr", "plugins", "watch", "groups"):
                        fbs.append(h.split("?")[0])
                rec["fb_links"] = sorted(set(fbs))[:25]
                body = page.inner_text("body")[:400]
                if not rec["fb_links"]:
                    rec["note"] = body.replace("\n", " ")[:200]
            except Exception as e:
                rec["note"] = "ERR %s" % str(e)[:200]
            out["results"].append(rec)
            print("%-10s status=%-4s fb=%d title=%s" % (name, rec["status"], len(rec["fb_links"]), rec["title"][:50]), flush=True)
            for l in rec["fb_links"][:5]:
                print("    ", l, flush=True)
            page.close()
        browser.close()
    os.makedirs("data", exist_ok=True)
    with open("data/probe_browser.json", "w", encoding="utf-8") as f:
        json.dump(out, f, ensure_ascii=False, indent=1)

main()
