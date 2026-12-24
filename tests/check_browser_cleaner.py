"""Local-only smoke tests, including actual downloaded bytes on both browser engines."""
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from threading import Thread

from playwright.sync_api import sync_playwright, expect

DOCS = Path(__file__).resolve().parents[1] / "docs"
TRACK = '#EXTINF:-1 tvg-logo="https://images.example.invalid/pic",Café\nhttps://example.invalid/live.m3u8?key=demo\n'


def check(engine, url):
    browser = engine.launch()
    for width, height in [(1280, 820), (375, 812), (812, 375)]:
        page = browser.new_page(viewport={"width": width, "height": height}, accept_downloads=True)
        requests, errors = [], []
        page.on("pageerror", lambda error: errors.append(str(error)))
        page.on("request", lambda req: requests.append(req.url) if req.url.startswith("http") else None)
        page.goto(url, wait_until="networkidle")
        assert requests and all(req.startswith(url) for req in requests)
        requests.clear()
        assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
        expect(page.locator(".intro")).to_contain_text("doesn’t test streams")
        expect(page.locator(".intro a")).to_contain_text("Docker")
        page.get_by_text("Try a sample TV playlist").click()
        expect(page.locator("#note")).to_contain_text("test clips")
        with page.expect_download(timeout=12000) as sample:
            page.locator("#save").click()
        assert sample.value.suggested_filename == "sample-clean.m3u"
        lines = sample.value.path().read_text(encoding="utf-8").splitlines()
        assert lines[0] == "#EXTM3U" and len(lines) == 7
        assert lines[2::2] == [url + "demo/" + f + ".mp4" for f in ("news", "sports", "nature")]
        for link in lines[2::2]:
            assert (DOCS / link.removeprefix(url)).read_bytes()[4:8] == b"ftyp"
        expect(page.locator("#kept")).to_have_text("3")
        expect(page.locator("#duplicates")).to_have_text("1")
        expect(page.locator("#missing")).to_have_text("1")
        page.locator("#dedupe").click()
        expect(page.locator("#kept")).to_have_text("4")
        page.locator("#dedupe").click()
        page.locator("#reset").click()
        with page.expect_file_chooser() as chooser:
            page.locator("#choose").click()
        chooser.value.set_files({"name": "channels.m3u8", "mimeType": "audio/x-mpegurl",
                                 "buffer": ('#EXTM3U\n' + TRACK * 2).encode()})
        expect(page.locator("#kept")).to_have_text("1")
        expect(page.locator("#note")).to_contain_text("haven’t been tested")
        assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
        with page.expect_download(timeout=12000) as download:
            page.locator("#save").click()
        assert download.value.suggested_filename == "channels-clean.m3u8"
        assert download.value.path().read_bytes() == ('#EXTM3U\n' + TRACK).encode()
        page.locator("#reset").click()
        page.locator("#file").set_input_files({"name": "media.m3u8", "mimeType": "text/plain",
                                               "buffer": b"#EXTM3U\n#EXT-X-TARGETDURATION:5\npart.ts"})
        expect(page.get_by_role("alert")).to_contain_text("HLS")
        expect(page.locator("#save")).to_be_hidden()
        page.evaluate("""() => {
          const dataTransfer = new DataTransfer();
          dataTransfer.items.add(new File(["channel.ts\\nchannel.ts"], "sports.m3u"));
          document.dispatchEvent(new DragEvent("drop", {dataTransfer}));
        }""")
        expect(page.locator("#filename")).to_have_text("sports-clean.m3u")
        expect(page.locator("#duplicates")).to_have_text("1")
        assert not requests, "Unexpected network requests during local cleanup"
        assert not errors, errors
        print(engine.name, width, height, "sample, file picker, download, HLS, drop and privacy passed")
        page.close()
    browser.close()


if __name__ == "__main__":
    handler = partial(SimpleHTTPRequestHandler, directory=str(DOCS))
    with ThreadingHTTPServer(("127.0.0.1", 0), handler) as server, sync_playwright() as p:
        thread = Thread(target=server.serve_forever, daemon=True)
        thread.start()
        try:
            for engine in (p.chromium, p.webkit):
                check(engine, f"http://127.0.0.1:{server.server_port}/")
        finally:
            server.shutdown()
            thread.join()
