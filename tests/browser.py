"""The page in a real browser with a recording as its microphone: python -m tests.browser mic.wav <folder for pictures>"""
import sys

from playwright.sync_api import sync_playwright

wav, out = sys.argv[1], sys.argv[2]
with sync_playwright() as p:
    chrome = p.chromium.launch(channel="chrome", args=["--use-fake-ui-for-media-stream", "--use-fake-device-for-media-stream", f"--use-file-for-fake-audio-capture={wav}%noloop", "--autoplay-policy=no-user-gesture-required"])
    page = chrome.new_page(viewport={"width": 1200, "height": 760})
    errors = []
    page.on("console", lambda m: errors.append(m.text) if m.type == "error" else None)
    page.on("pageerror", lambda e: errors.append(str(e)))
    page.goto("http://127.0.0.1:8093/")
    page.screenshot(path=f"{out}/page_start.png")
    page.click("#call")
    page.wait_for_timeout(33000)
    spoken = page.inner_text("#record")
    page.screenshot(path=f"{out}/page_call.png")
    page.fill("#say", "My name is Danish Mehmood, D A N I S H, M E H M O O D. My PTE score is 58.")
    page.click("#type button")
    page.wait_for_timeout(9000)
    typed = page.inner_text("#record")
    page.click("#call")
    page.wait_for_timeout(2500)
    print("AFTER SPEAKING\n" + spoken, "\nAFTER TYPING\n" + typed, "\nSTATE:", page.inner_text("#state"), "|", page.inner_text("#badge"), "\nERRORS:", errors)
    page.goto("http://127.0.0.1:8093/desk"); page.wait_for_selector(".item")
    page.screenshot(path=f"{out}/page_desk.png")
    phone = chrome.new_page(viewport={"width": 390, "height": 800})
    phone.goto("http://127.0.0.1:8093/"); phone.screenshot(path=f"{out}/page_phone.png")
    print("phone page wider than the screen:", phone.evaluate("document.documentElement.scrollWidth > innerWidth"))
    chrome.close()
