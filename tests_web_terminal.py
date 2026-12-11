import subprocess,sys,time,urllib.request
from playwright.sync_api import sync_playwright, expect
p=subprocess.Popen([sys.executable,"web_terminal.py"])
try:
    for _ in range(60):
        try:
            urllib.request.urlopen("http://127.0.0.1:8765/state",timeout=1).close()
            break
        except OSError:time.sleep(1)
    else:raise RuntimeError("Backend unavailable")
    with sync_playwright() as pw:
        browser=pw.chromium.launch(args=["--enable-unsafe-swiftshader"])
        page=browser.new_page(viewport={"width":1366,"height":768})
        errors=[]
        page.on("pageerror",lambda e:errors.append(str(e)))
        page.goto("http://127.0.0.1:8765")
        expect(page.locator("#account")).to_contain_text("5000",timeout=15000)
        assert page.locator(".agentcard").count()==8
        assert page.locator("section").count()==15
        assert page.locator("#radar").count()==1
        assert page.locator("#wallet").count()==1
        fps=page.evaluate("new Promise(resolve=>{let n=0,s=performance.now();function f(t){n++;if(t-s>=2000)resolve(n*1000/(t-s));else requestAnimationFrame(f)}requestAnimationFrame(f)})")
        print("Browser animation FPS (CI software renderer):",fps)
        assert not errors,errors
        browser.close()
finally:
    p.terminate()
    p.wait(timeout=10)
