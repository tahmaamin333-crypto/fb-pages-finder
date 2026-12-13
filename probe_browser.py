#!/usr/bin/env python3
# -*- coding: utf-8 -*-
import json, os, re, time
Q = [
 ("g_site_ar", "https://www.google.com/search?q=site%3Afacebook.com+%D8%AD%D8%B6%D8%A7%D9%86%D8%A7%D8%AA+%D8%A3%D8%B7%D9%81%D8%A7%D9%84&num=30&hl=ar&gl=eg"),
 ("g_plain_ar", "https://www.google.com/search?q=%D8%AD%D8%B6%D8%A7%D9%86%D8%A7%D8%AA+%D8%A3%D8%B7%D9%81%D8%A7%D9%84+%D8%A7%D9%84%D9%82%D8%A7%D9%87%D8%B1%D8%A9+facebook&num=30&hl=ar&gl=eg"),
 ("g_site_en", "https://www.google.com/search?q=site%3Afacebook.com+nursery+cairo&num=30&hl=en"),
 ("g_udm14", "https://www.google.com/search?q=site%3Afacebook.com+%D8%AD%D8%B6%D8%A7%D9%86%D8%A9+%D8%A3%D8%B7%D9%81%D8%A7%D9%84&num=30&hl=ar&gl=eg&udm=14"),
 ("bing_plain", "https://www.bing.com/search?q=%D8%AD%D8%B6%D8%A7%D9%86%D8%A7%D8%AA+%D8%A3%D8%B7%D9%81%D8%A7%D9%84+%D8%A7%D9%84%D9%82%D8%A7%D9%87%D8%B1%D8%A9+facebook&count=30&setlang=ar"),
]
out={"when":time.strftime("%Y-%m-%d %H:%M"),"results":[]}
from playwright.sync_api import sync_playwright
with sync_playwright() as p:
    b=p.chromium.launch(headless=True,args=["--no-sandbox","--disable-blink-features=AutomationControlled"])
    ctx=b.new_context(locale="ar-EG",timezone_id="Africa/Cairo",
        user_agent="Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36",
        viewport={"width":1366,"height":900})
    for name,url in Q:
        pg=ctx.new_page(); rec={"q":name,"status":None,"url":"","title":"","text":"","fb":0,"anchors":0}
        try:
            r=pg.goto(url,wait_until="domcontentloaded",timeout=45000)
            rec["status"]=r.status if r else None
            pg.wait_for_timeout(4000)
            rec["url"]=pg.url; rec["title"]=pg.title()
            rec["text"]=re.sub(r"\s+"," ",pg.inner_text("body"))[:350]
            hrefs=pg.eval_on_selector_all("a[href]","els=>els.map(e=>e.href)")
            rec["anchors"]=len(hrefs)
            rec["fb"]=len([h for h in hrefs if "facebook.com" in h])
        except Exception as e:
            rec["text"]="ERR "+str(e)[:200]
        print(json.dumps(rec,ensure_ascii=False),flush=True)
        out["results"].append(rec); pg.close()
    b.close()
os.makedirs("data",exist_ok=True)
json.dump(out,open("data/probe_browser.json","w",encoding="utf-8"),ensure_ascii=False,indent=1)
