import json, time
from playwright.sync_api import sync_playwright
JWT=open('admin_jwt.txt').read().strip()
out='/tmp/opsqa/review/'
res={"admin":[], "site":[]}
with sync_playwright() as p:
    b=p.chromium.launch(channel="chrome", headless=True)
    ctx=b.new_context(viewport={"width":1440,"height":900})
    ctx.add_cookies([{"name":"opsroom_admin_session","value":JWT,"domain":"admin.opsroom.live","path":"/","httpOnly":True,"secure":True}])
    pg=ctx.new_page()
    errs=[]
    pg.on("console", lambda m: errs.append(m.text) if m.type=="error" else None)
    pg.on("pageerror", lambda e: errs.append(str(e)))
    failed=[]
    pg.on("requestfailed", lambda r: failed.append(r.url))
    for path in ["/licensing","/orders"]:
        errs.clear(); failed.clear()
        pg.goto("https://admin.opsroom.live"+path, wait_until="networkidle", timeout=60000)
        pg.wait_for_timeout(800)
        text=pg.inner_text("body")
        res["admin"].append({"path":path,"title":pg.title(),"h1":pg.locator("h1").first.inner_text() if pg.locator("h1").count() else "","rows":pg.locator("table tbody tr").count(),"console_errors":list(errs),"failed":list(failed),"em_dash":("—" in text or "–" in text),"overflow":pg.evaluate("document.documentElement.scrollWidth > document.documentElement.clientWidth"),"emails_visible":("exzonom" not in text)})
        pg.screenshot(path=out+f"admin{path.replace('/','_')}_1440.png", full_page=False)
        if path=="/licensing":
            # show reveal on first active row
            row=pg.locator("table tbody tr").filter(has_text="active").first
            before=row.locator("td").first.inner_text()
            row.get_by_role("button", name="Show").click()
            pg.wait_for_timeout(700)
            after=row.locator("td").first.inner_text()
            res["admin"][-1]["reveal_before"]=before.split("\n")[0][:30]
            res["admin"][-1]["reveal_after_prefix"]=after[:10]
            res["admin"][-1]["reveal_changed"]= before != after and "OR-" in after
            row.get_by_role("button", name="Hide").click()
            pg.wait_for_timeout(300)
            res["admin"][-1]["hide_restored"]= row.locator("td").first.inner_text().split("\n")[0][:30]==before.split("\n")[0][:30]
            # search box
            sb=pg.locator("input[type=search], input[placeholder*=Search i]").first
            if sb.count():
                sb.fill("QA OVERNIGHT")
                pg.wait_for_timeout(400)
                res["admin"][-1]["search_rows"]=pg.locator("table tbody tr").count()
                sb.fill("")
                pg.wait_for_timeout(300)
            pg.screenshot(path=out+"admin_licensing_revealed_1440.png")
            pg.set_viewport_size({"width":390,"height":844})
            pg.wait_for_timeout(400)
            res["admin"][-1]["mobile_overflow"]=pg.evaluate("document.documentElement.scrollWidth > document.documentElement.clientWidth")
            pg.screenshot(path=out+"admin_licensing_390.png")
            pg.set_viewport_size({"width":1440,"height":900})
        if path=="/orders":
            row=pg.locator("table tbody tr").first
            res["admin"][-1]["order_row_text"]=row.inner_text()[:120].replace("\n"," | ")
            if row.get_by_role("button", name="Copy").count():
                res["admin"][-1]["has_copy"]=True
            pg.screenshot(path=out+"admin_orders_1440.png")
    # website
    sctx=b.new_context(viewport={"width":1440,"height":900})
    sp=sctx.new_page()
    serrs=[]
    sp.on("console", lambda m: serrs.append(m.text) if m.type=="error" else None)
    sp.on("pageerror", lambda e: serrs.append(str(e)))
    for path in ["/","/download","/pro","/support","/changelog"]:
        serrs.clear()
        sp.goto("https://opsroom.live"+path, wait_until="networkidle", timeout=60000)
        sp.wait_for_timeout(500)
        body=sp.inner_text("body")
        res["site"].append({"path":path,"status_ok":True,"has_0251":("0.25.1" in body),"not_found":("Page not found" in body or "404" in body[:400]),"console_errors":list(serrs),"em_dash":("—" in body or "–" in body),"overflow":sp.evaluate("document.documentElement.scrollWidth > document.documentElement.clientWidth")})
        if path in ("/","/download"):
            sp.screenshot(path=out+f"site{path.replace('/','_') or '_home'}_1440.png")
    b.close()
print(json.dumps(res, indent=1)[:3500])
