"""End-to-end playlist discovery tests; requires PHP CLI and Python 3."""
import functools
import http.server
import os
from pathlib import Path
import shutil
import subprocess
import tempfile
import threading
import unittest

APP = Path(__file__).resolve().parents[1] / "m3u-playlist-cleaner"


# Three MPEG transport packets with sync bytes 188 bytes apart.
TS = (b"\x47\x1f\xff\x10" + b"\xff" * 184) * 3


class QuietHandler(http.server.SimpleHTTPRequestHandler):
    def do_GET(self):
        if self.path == "/redirect":
            self.send_response(302)
            self.send_header("Location", "/tv/master.m3u8")
            self.end_headers()
        elif self.path.startswith("/status/"):
            self.send_response(int(self.path[8:11]))
            self.end_headers()
        else:
            super().do_GET()

    def log_message(self, *_args):
        pass


class PlaylistDiscoveryTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        if not shutil.which("php"):
            raise RuntimeError("PHP CLI is required to run these regression tests")
        cls.stream_dir = tempfile.TemporaryDirectory()
        root = Path(cls.stream_dir.name)
        (root / "stream").write_bytes(TS)
        (root / "second").write_bytes(TS * 100)
        (root / "login").write_bytes(b"<!DOCTYPE html><html>" + b"x" * 2048)
        (root / "unknown").write_bytes(b"x" * 2048)
        (root / "empty").touch()
        (root / "tv").mkdir()
        (root / "tv/master.m3u8").write_text(
            "#EXTM3U\n#EXT-X-STREAM-INF:BANDWIDTH=900000\nmedia.m3u8\n")
        media = "#EXTM3U\n#EXT-X-TARGETDURATION:8\n#EXTINF:8,\n"
        (root / "tv/media.m3u8").write_text(media + "../stream\n")
        (root / "broken.m3u8").write_text(media + "missing.ts\n")
        (root / "foreign.m3u8").write_text(media + "https://example.invalid/video.ts\n")
        (root / "encrypted.m3u8").write_text(
            '#EXTM3U\n#EXT-X-KEY:METHOD=AES-128,URI="key"\n#EXTINF:8,\nstream\n')
        shutil.copy(APP.parent / "docs/demo/news.mp4", root / "news.mp4")
        handler = functools.partial(QuietHandler, directory=cls.stream_dir.name)
        cls.server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), handler)
        cls.thread = threading.Thread(target=cls.server.serve_forever, daemon=True)
        cls.thread.start()

    @classmethod
    def tearDownClass(cls):
        cls.server.shutdown()
        cls.server.server_close()
        cls.thread.join()
        cls.stream_dir.cleanup()

    def run_validator(self, filenames=(), *, playlist=None, prior=None):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            inputs = root / "inputs"
            inputs.mkdir()
            for index, filename in enumerate(filenames):
                (inputs / filename).write_text(
                    '#EXTM3U\n#EXTINF:-1,Channel%s\nhttp://127.0.0.1:%s/stream\n'
                    % (index, self.server.server_port), encoding="utf-8"
                )
            output = root / "result.m3u"
            if playlist is not None:
                (inputs / "list.m3u").write_text("#EXTM3U\n" + playlist.replace(
                    "{base}", f"http://127.0.0.1:{self.server.server_port}"))
            if prior is not None:
                output = inputs / "playlist.m3u"
                output.write_text(prior)
            env = dict(os.environ, M3U_DIRECTORY=str(inputs),
                       LOG_FILE=str(root / "validator.log"), OUTPUT_FILE=str(output))
            result = subprocess.run(
                ["php", "playlist_validator.php"], cwd=APP, env=env,
                capture_output=True, text=True, timeout=20
            )
            self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
            self.assertEqual(result.stderr, "", result.stderr)
            return output.read_text() if output.exists() else None, result.stdout

    def test_m3u_only(self):
        output, log = self.run_validator(["channels.m3u"])
        self.assertIn("Channel0", output)
        self.assertIn("Playlist written successfully", log)

    def test_m3u8_only(self):
        output, log = self.run_validator(["channels.m3u8"])
        self.assertIn("Channel0", output)
        self.assertIn("Playlist written successfully", log)

    def test_mixed_extensions_and_unrelated_files(self):
        output, _ = self.run_validator(
            ["b.m3u", "a.m3u8", "ignored.txt", "backup.m3u8.bak", "other.m3u9"]
        )
        self.assertTrue(output.startswith("#EXTM3U\n"))
        self.assertIn("Channel0", output)
        self.assertIn("Channel1", output)
        self.assertEqual(output.count("#EXTINF"), 2)

    def test_empty_directory(self):
        output, log = self.run_validator([])
        self.assertIsNone(output)
        self.assertIn("No channels available to write to the playlist.", log)

    def test_unrelated_files_only(self):
        output, log = self.run_validator(["ignored.txt", "backup.m3u8.bak"])
        self.assertIsNone(output)
        self.assertIn("No channels available to write to the playlist.", log)


    def test_short_hls_redirect_relative_variant_segment_and_video(self):
        output, log = self.run_validator(playlist=(
            "#EXTINF:-1,Local news\n{base}/redirect\n"
            "#EXTINF:-1,Weather\n{base}/stream\n"
            "#EXTINF:-1,Sports\n{base}/second\n"
            "#EXTINF:-1,Sample\n{base}/news.mp4\n"))
        self.assertIn("4 responded, 0 kept for review", log)
        self.assertIn("/redirect", output)
        self.assertNotIn("master.m3u8", output)

    def test_html_and_missing_channels_are_not_video(self):
        output, log = self.run_validator(playlist=(
            "#EXTINF:-1,OK\n{base}/stream\n"
            "#EXTINF:-1,Not found\n{base}/status/404?token=SECRET\n"
            "#EXTINF:-1,Gone\n{base}/status/410\n"
            "#EXTINF:-1,Login\n{base}/login\n"
            "#EXTINF:-1,Invalid\nfile:///tmp/not-streamable\n"))
        self.assertEqual(output.count("#EXTINF"), 1)
        self.assertIn("4 removed", log)
        self.assertNotIn("SECRET", log)
        self.assertNotIn("127.0.0.1", log)

    def test_inconclusive_probes_keep_original_links_for_review(self):
        paths = ["empty", "unknown", "status/401", "status/403", "status/429",
                 "status/503", "broken.m3u8", "foreign.m3u8", "encrypted.m3u8"]
        output, log = self.run_validator(playlist="".join(
            f"#EXTINF:-1,Channel {n}\n{{base}}/{path}\n" for n, path in enumerate(paths)))
        self.assertIn("0 responded, 9 kept for review, 0 removed", log)
        self.assertIn("HLS sample: HTTP 404", log)
        self.assertIn("no suitable same-origin", log)
        for path in paths:
            self.assertIn("/" + path, output)

    def test_same_title_and_player_specific_options(self):
        feed = '#EXTINF:-1 group-title="Main",TV One\n{base}/stream\n'
        options = '#EXTINF:-1,TV One\n#EXTVLCOPT:http-user-agent=PLAYER_SECRET\n{base}/login\n'
        output, log = self.run_validator(playlist=(
            feed * 2 + feed.replace("stream", "second") + feed.replace("Main", "Local")
            + options + "#EXTINF:-1,IPTV\nudp://@239.0.0.1:1234\n"))
        self.assertEqual(output.count("TV One"), 4)
        self.assertIn("3 responded, 2 kept for review, 0 removed, 1 duplicates skipped", log)
        self.assertIn("PLAYER_SECRET", output)
        self.assertNotIn("PLAYER_SECRET", log)

    def test_orphans_and_plain_links(self):
        output, log = self.run_validator(playlist=(
            "{base}/stream\n#EXTINF:-1,Orphan\n#EXTINF:-1,Second\n{base}/second\n#EXTINF:-1,Last"))
        self.assertIn("2 responded, 0 kept for review, 2 removed", log)
        self.assertIn("Second", output)
        self.assertNotIn("Orphan", output)
        self.assertNotIn("Last", output)

    def test_output_is_not_an_input_and_no_results_preserve_last_copy(self):
        prior = "#EXTM3U\n#EXTINF:-1,Previous\nrtsp://example.invalid/old\n"
        output, log = self.run_validator(playlist="#EXTINF:-1,New\n{base}/stream\n", prior=prior)
        self.assertIn("New", output)
        self.assertNotIn("Previous", output)
        output, log = self.run_validator(playlist="#EXTINF:-1,Missing\n{base}/status/404\n", prior=prior)
        self.assertEqual(output, prior)
        self.assertIn("No channels available", log)

    def test_hls_manifests_are_not_channel_lists(self):
        output, log = self.run_validator(playlist="#EXT-X-TARGETDURATION:8\n#EXTINF:8,\n{base}/stream\n")
        self.assertIsNone(output)
        self.assertIn("Skipped an HLS", log)


if __name__ == "__main__":
    unittest.main()
