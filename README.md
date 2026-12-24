# m3u-playlist-cleaner

Clean an IPTV channel list without losing alternate feeds that share a name.

| What do you want to do? | Use | What it checks |
| --- | --- | --- |
| Tidy one TV playlist and download a copy | **[Open the browser cleaner](https://seanriggs.github.io/m3u-playlist-cleaner/)** | Formatting, duplicates and missing links only. **No stream checks.** |
| Combine playlists and check TV streams | **[Run the full Docker cleaner](#use-the-pre-built-image)** | Probes HTTP(S) links from your network and reports results. Keeps uncertain channels for review. |
| Open the Docker output by URL on the same computer | [Optional local player URL](#play-a-cleaned-playlist-by-url) | Serves the file at `http://localhost:8080/clean.m3u`. This is separate from cleaning. |

## Clean a file in your browser

[Open M3U Cleaner](https://seanriggs.github.io/m3u-playlist-cleaner/), then select **Choose playlist** or drop a UTF-8 `.m3u` or `.m3u8` file (up to 20 MB and 250,000 lines). Adjust the switches, then click **Download playlist** to save a new file such as `channels-clean.m3u8`. Your original stays untouched. For relative paths, keep the new playlist next to the original.

**Try it without your own list:** Select **Try a sample TV playlist**. The default settings keep three channels, remove one duplicate and skip one missing link. Download `sample-clean.m3u` and open it in a player such as VLC with internet access. The three links point to original, silent 8-second TV test clips on this site. They are not live broadcasts. Only your player fetches the videos.

By default the browser keeps the first copy of an exact entry, skips `#EXTINF` labels missing a path, and tidies whitespace. It keeps channel order, distinct URLs, group information and playback options. Turn off duplicate removal if you want to repeat a channel. HLS playback manifests containing `#EXT-X-` tags are rejected to protect segment order; channel lists linking to HLS streams are supported.

All processing happens on your device. The page does not contact the stream provider or load logos from your playlist. **It does not check for dead streams** — use Docker for that. A downloaded playlist can still contain private URLs or access tokens; keep it private.

To run the [browser app](docs/) locally from a checkout, run `python3 -m http.server 8000 --bind 127.0.0.1 --directory docs` and open `http://127.0.0.1:8000/`. This project's public page serves a tested copy of the contents of `docs/` from the root of the `gh-pages` branch. Changes on `main` need to be published to that branch to go live. To publish your own copy directly from GitHub Pages, choose **Settings → Pages → Deploy from a branch → main → /docs → Save**. Only the static website belongs in that folder.

## How Docker checks TV streams

Use playlists you trust: the container makes network requests from your machine. It checks each distinct HTTP(S) source once per run, sorts results by channel name and removes exact duplicates. Alternate URLs, groups and supported playback options stay separate.

| Result in `validator.log` | What it means | In `playlist.m3u`? |
| --- | --- | --- |
| Responded | The sample looks like MPEG-TS, MP4, FLV or Matroska/WebM. For ordinary HLS, the check looks for media in a segment, not just a playlist. | Yes |
| Kept for review | The check was inconclusive. Examples: timeout, access restrictions, 429, server error, missing segment, encrypted HLS, a different media host, or custom player options. Try these in your player. | Yes |
| Removed | Missing or invalid address, unsupported address scheme, HTTP 404/410 on the channel itself, or a channel that returned HTML. | No |
| Duplicate | The same tags and address appeared more than once. | First copy only |

A short HLS playlist can work, and a large login page is not video. The cleaner samples up to 16 KiB per response with a seven-second timeout per request. It follows up to four HTTP(S) redirects on the initial link. For HLS it can check one same-origin variant and one segment, without fetching keys or following child redirects. One failing variant does not invalidate a channel.

These checks do **not** guarantee playback, decode frames, or require FFprobe. Player-specific options (`#EXTVLCOPT`, `#KODIPROP`, `#EXTHTTP` and pipe headers) and RTSP, RTMP, UDP, RTP and SRT links are kept for review without probing. Use a TV channel list as input, not the HLS media manifest itself.

## Prerequisites

- Docker (No need to install PHP or Composer locally, as everything is handled within the Docker container)

## Architecture
Published Docker images support these Linux container platforms. On Windows or macOS, use Docker Desktop with Linux containers.

| Platform | Typical systems |
| --- | --- |
| `linux/amd64` | Intel/AMD PCs and servers |
| `linux/arm64` | 64-bit ARM systems |
| `linux/arm/v7` | 32-bit ARMv7 systems |

## Installation

Clone the repository to your local machine:

```bash
git clone https://github.com/SeanRiggs/m3u-playlist-cleaner.git
cd m3u-playlist-cleaner
```

## Build the Docker container:

```bash
docker build -t m3u-playlist-cleaner ./m3u-playlist-cleaner
```

### Usage
Run the Docker container:

```bash
docker run -ti --rm -v "/path/to/your/m3u/files:/var/tmp/m3u" m3u-playlist-cleaner
```
## Use the pre-built image

No repository clone or local build is required. Pull the latest image, then run it with your playlist directory mounted:

```bash
docker pull seanriggs/m3u-playlist-cleaner:latest
docker run --rm -v "/path/to/your/m3u/files:/var/tmp/m3u" seanriggs/m3u-playlist-cleaner:latest
```
- Replace `/path/to/your/m3u/files` with your host playlist directory. Files must have a lowercase `.m3u` or `.m3u8` extension; subdirectories are not searched.
- By default, `playlist.m3u` and `validator.log` are written to that same host directory. Use `OUTPUT_FILE` and `LOG_FILE` to customize their locations inside the container.
- The container runs once and exits after processing the playlists. The configured output file is excluded from input. Keep original lists under other names. If no channels remain, no new file is written and any previous output stays in place. Check the log before using it.
- The working directory only matters when building from source. You can run the pre-built image from any directory.

## Play a cleaned playlist by URL

Start with the [pre-built image](#use-the-pre-built-image) above. A stopped container is normal after the cleaner finishes. Check the host folder you mounted for `playlist.m3u` and the latest entry in `validator.log`. If your player accepts files, open the playlist directly. No web server is needed.

**For a player on the Docker host that needs a URL**, use this optional example with Docker Compose v2. The cleaner itself has no HTTP listener. Setting `OUTPUT_FILE` to a different filename or adding `-p 8080:80` to the cleaner alone will not serve it.

1. Save [compose.local.yml](compose.local.yml) next to the generated `playlist.m3u`. Open a terminal in that folder.
2. Start the local web server and check the response:

   ```bash
   docker compose -f compose.local.yml up -d
   curl -fsSI http://localhost:8080/clean.m3u
   ```

3. Look for `200 OK`, then open `http://localhost:8080/clean.m3u` in your player. A browser may download the playlist; that is expected.
4. To stop serving it, run `docker compose -f compose.local.yml down` from the same folder. This leaves your playlist in place.

The example mounts **only the cleaned file**, read-only, into Nginx. The URL uses the name `clean.m3u` even though the file on disk is `playlist.m3u`. The server does not rerun the cleaner, relay the streams, or provide authentication. Playlists can contain private stream credentials. Keep the loopback binding and do not expose the port to the Internet.

| Symptom | What to check |
| --- | --- |
| No output, or an old playlist | Look for a fresh success message in the log. If no channels pass validation, no new file is written and an old one may remain. Check the input mount and file extensions. |
| Connection refused | Run `docker compose -f compose.local.yml ps` on the Docker host. Try `http://127.0.0.1:8080/clean.m3u` if localhost resolves to IPv6 only. |
| Phone, TV or another container cannot connect | `localhost` means the device or container running the player. This example listens only on the Docker host. Transfer the file to that device or use a separately secured media server. |
| Different filename or port | In a `.env` file next to the Compose file, set `PLAYLIST_FILE=./my-output.m3u` or `PLAYLIST_PORT=8085` as needed. Use the chosen port in the URL. |
| Missing file, 403 or 404 | Confirm the configured path is an existing, readable file and the URL ends in `/clean.m3u`. If you replaced the file, repeat `docker compose -f compose.local.yml up -d --force-recreate` to refresh the file mount. |

When reporting a problem, include the player device, Docker host OS, HTTP status or error, and whether the file was generated. Remove private URLs, tokens and credentials from any logs or commands you share.

### Logs

The terminal and `validator.log` show a summary and the reasons for entries removed or kept for review. For example:

```text
Kept for review: Summit News (channel: HTTP 429).
Removed: Old feed (HTTP 410).
Stream checks: 3 responded, 1 kept for review, 1 removed, 1 duplicates skipped.
Playlist written successfully to /var/tmp/m3u/playlist.m3u
```

Keep playlists and logs private. Rotate the log periodically. If you use the optional local server, recreate it after replacing the playlist as described above.

## Environment Variables

These are the defaults in the published Docker image. Environment-variable paths refer to locations **inside the container**; mount a host directory to retain the files.

| Variable | Docker default | Description |
| --- | --- | --- |
| `LOG_FILE` | `/var/tmp/m3u/validator.log` | Log file location. |
| `OUTPUT_FILE` | `/var/tmp/m3u/playlist.m3u` | Cleaned playlist location. |
| `M3U_DIRECTORY` | `/var/tmp/m3u` | Directory containing `.m3u` and `.m3u8` input files. |

When running PHP directly, the default input directory is `m3u`, relative to the working directory.

### Usage

For example, use separate input and output directories to avoid reading the generated playlist on later runs:

```bash
docker run --rm \
  -e M3U_DIRECTORY="/input" \
  -e OUTPUT_FILE="/output/playlist.m3u" \
  -e LOG_FILE="/output/validator.log" \
  -v "/path/to/your/playlists:/input:ro" \
  -v "/path/to/your/output:/output" \
  seanriggs/m3u-playlist-cleaner:latest
```

Create both host directories before running the command.

**Example**
If you want to change the log file and output file while using the default M3U directory, you can run:
```docker
docker run -it --rm \
  -e LOG_FILE="/var/tmp/m3u/custom.log" \
  -e OUTPUT_FILE="/var/tmp/m3u/custom_playlist.m3u" \
  -v "/path/to/your/local/m3ufiles:/var/tmp/m3u" \
  seanriggs/m3u-playlist-cleaner:latest
```

**Important Notes**
Ensure that the specified paths for the log file and output file are writable by the Docker container.
The application will use the above default values if you don't set these variables.

## Acknowledgments

This project uses the [M3uParser](https://github.com/Gemorroj/M3uParser) library, which is licensed under the GNU Lesser General Public License (LGPL) Version 3.

You can find the source code for M3uParser at the following link:  
[https://github.com/Gemorroj/M3uParser](https://github.com/Gemorroj/M3uParser).

This project includes a copy of the GNU Lesser General Public License Version 3 in compliance with the LGPL.  
Please refer to the license document or visit the [Free Software Foundation](https://www.gnu.org/licenses/lgpl-3.0.html) for more information.


### License

Distributed under the MIT License. See LICENSE for more information.



Project Link: https://github.com/SeanRiggs/m3u-playlist-cleaner
<br>
DockerHub Link: https://hub.docker.com/r/seanriggs/m3u-playlist-cleaner


## Regression tests

For browser cleanup, run `node --test tests/browser-cleaner.test.cjs` with Node.js 22 or newer. The [browser workflow](.github/workflows/browser-cleaner.yml) also tests file selection, drag and drop, downloaded contents and network isolation in Chromium and WebKit.

With PHP 8 CLI, the PHP curl extension and Python 3 installed, run from the repository root:

```bash
php -l m3u-playlist-cleaner/playlist_validator.php
php -l m3u-playlist-cleaner/stream_check.php
python3 -m unittest discover -s tests -v
```

The tests run the validator and bundled parser against a local HTTP fixture. They cover both playlist extensions, redirects, short HLS manifests, video samples, provider errors, playback options, duplicate handling and repeat runs. No external stream service or private playlist is needed.

To check the Alpine Docker runtime as well, build from the application directory:

```bash
docker build -t m3u-playlist-cleaner:test m3u-playlist-cleaner
docker run --rm --entrypoint php m3u-playlist-cleaner:test -l /var/tmp/playlist_validator.php
```

On Linux with Docker Compose v2 and port 8080 free, run `python3 tests/check_local_playback.py` after building the test image. It uses a synthetic stream, checks the default output, compares the HTTP response with the generated file, and confirms that the input playlist and log are not served.

The published `latest` image includes the `.m3u8` discovery fix. Use `docker pull seanriggs/m3u-playlist-cleaner:latest` to update a cached image, or rebuild from source using the command above.
