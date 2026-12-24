"""Exercise the image's normal command and the optional Compose server on Linux."""
from functools import partial
from http.client import HTTPConnection
from http.server import ThreadingHTTPServer
from pathlib import Path
import os
import shutil
import subprocess
import tempfile
import threading
import time

from test_playlist_discovery import QuietHandler


def fetch(path):
    conn = HTTPConnection("localhost", 8080, timeout=3)
    try:
        conn.request("GET", path)
        response = conn.getresponse()
        return response.status, response.read()
    finally:
        conn.close()


def check(directory):
    # Use the documented defaults, regardless of the runner's environment.
    env = os.environ.copy()
    for key in ("PLAYLIST_FILE", "PLAYLIST_PORT"):
        env.pop(key, None)
    config = Path(__file__).resolve().parents[1] / "compose.local.yml"
    shutil.copy(config, directory)
    compose = ["docker", "compose", "-p", f"playlist-check-{os.getpid()}", "-f", config.name]

    def run(*args):
        return subprocess.run(args, cwd=directory, env=env, check=True, text=True,
                              stdout=subprocess.PIPE, timeout=120).stdout

    (directory / "stream").write_bytes(b"x" * 2048)
    handler = partial(QuietHandler, directory=str(directory))
    with ThreadingHTTPServer(("127.0.0.1", 0), handler) as server:
        url = f"http://127.0.0.1:{server.server_port}/stream"
        (directory / "source.m3u8").write_text(f"#EXTM3U\n#EXTINF:-1,Test Channel\n{url}\n")
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        try:
            # Host networking is only for reaching the local test stream.
            run("docker", "run", "--rm", "--network", "host",
                "-v", f"{directory}:/var/tmp/m3u", "m3u-playlist-cleaner:test")
        finally:
            server.shutdown()
            thread.join()

    generated = (directory / "playlist.m3u").read_bytes()
    assert generated.startswith(b"#EXTM3U\n") and url.encode() in generated
    assert (directory / "validator.log").is_file()
    assert not (directory / "clean.m3u").exists()
    print("Default command exited and wrote playlist.m3u and validator.log")

    try:
        run(*compose, "up", "-d")
        assert run(*compose, "port", "playlist", "80").strip() == "127.0.0.1:8080"
        for attempt in range(50):
            try:
                status, contents = fetch("/clean.m3u")
                break
            except OSError:
                if attempt == 49:
                    raise
                time.sleep(0.2)
        assert status == 200 and contents == generated, "Playlist missing or changed"
        print("GET http://localhost:8080/clean.m3u: 200, identical to playlist.m3u")
        for path in ("/source.m3u8", "/validator.log", "/playlist.m3u"):
            status, _ = fetch(path)
            assert status == 404, (path, status)
            print(f"GET {path}: 404")
    finally:
        run(*compose, "down")


if __name__ == "__main__":
    with tempfile.TemporaryDirectory() as temp:
        check(Path(temp))
