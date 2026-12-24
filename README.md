# m3u-playlist-cleaner

Choose the cleaner that fits the job:

- **[Open the browser cleaner](https://seanriggs.github.io/m3u-playlist-cleaner/)** — select a file, review the cleanup counts and download a new copy. No installation, accounts or uploads.
- **[Docker cleaner](#use-the-pre-built-image)** — combine playlists and check whether the streams respond. Runs on your machine and writes `playlist.m3u`.
- **[Local playback URL](#play-a-cleaned-playlist-by-url)** — optionally serve the Docker output to a player on the same computer at `http://localhost:8080/clean.m3u`.

## Clean a file in your browser

[Open M3U Cleaner](https://seanriggs.github.io/m3u-playlist-cleaner/), then select **Choose playlist** or drop a UTF-8 `.m3u` or `.m3u8` file (up to 20 MB and 250,000 lines). Use **Try a sample playlist** to see how it works. Adjust the switches, then click **Download playlist** to save a new file such as `channels-clean.m3u8`. Your original stays untouched. For relative paths, keep the new playlist next to the original.

By default the browser keeps the first copy of an exact entry, skips `#EXTINF` labels missing a path, and tidies whitespace. It keeps channel order, distinct URLs, group information and playback options. Turn off duplicate removal if a song should play more than once. HLS playback manifests containing `#EXT-X-` tags are rejected to protect segment order; channel lists linking to HLS streams are supported.

All processing happens on your device. The page does not contact the stream provider or load logos from your playlist. **It does not check for dead streams** — use Docker for that. A downloaded playlist can still contain private URLs or access tokens; keep it private.

To run the [browser app](docs/) locally from a checkout, run `python3 -m http.server 8000 --bind 127.0.0.1 --directory docs` and open `http://127.0.0.1:8000/`. This project's public page serves a tested copy of the contents of `docs/` from the root of the `gh-pages` branch. Changes on `main` need to be published to that branch to go live. To publish your own copy directly from GitHub Pages, choose **Settings → Pages → Deploy from a branch → main → /docs → Save**. Only the static website belongs in that folder.

## Docker features

- **Stream Validation**: Automatically checks each channel's stream availability.
- **Duplicate Removal**: Identifies and removes duplicate channel entries.
- **Logging**: Detailed logs of actions performed on the playlists, including which channels were removed.
- **Docker Integration**: Packaged into a Docker container for easy deployment and isolation.

## Docker update — October 22, 2026

- Fixed `.m3u8` playlist discovery; renaming files to `.m3u` is no longer needed ([issue #2](https://github.com/SeanRiggs/m3u-playlist-cleaner/issues/2)).
- Published the fix in `seanriggs/m3u-playlist-cleaner:latest` for AMD64, ARM64, and ARMv7.
- Added automated regression tests, including tests inside the Docker image.

If you already use the pre-built image, pull the update before running it again:

```bash
docker pull seanriggs/m3u-playlist-cleaner:latest
```

## What's New in Version 2

Version 2 brings several improvements and changes over version 1:

- **Improved URL Validation**: Version 2 includes enhanced URL and stream validation to ensure that only working channels are included in the playlist.
- **Better Logging**: The logging system now prints to both a log file and the terminal for better tracking of stream validation.
- **Configurable Options**: Version 2 allows for more configurable options through <i>environment variables</i> such as `LOG_FILE`, `OUTPUT_FILE`, and `M3U_DIRECTORY`.
- **Streamlined Duplicate Handling**: The new version improves the handling of duplicate channels in playlists, ensuring they are handled more efficiently.

For users still interested in version 1, you can switch to the `v1` branch using the following command:

```bash
git checkout v1
```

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
- The container runs once and exits after processing the playlists. Each run reads all matching input files, including a previous output playlist if it remains in the input directory.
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

Logs are written to <code>/var/tmp/m3u/validator.log </code> inside the Docker container. 

**Additional Tips:**
- Monitor and manage the size of log files regularly to prevent them from consuming excessive disk space on the host.

**validator.log example:**
```
[2024-09-06 05:06:04] 'US: UP TV' does not have a valid stream; skipping.
[2024-09-06 05:06:16] 'US: Christian TV' does not have a valid stream; skipping.
[2024-09-06 05:06:41] 'USA  CINEMAX 5 STARMAX' does not have a valid stream; skipping.
[2024-09-06 05:06:46] 'USA  HBO EAST' does not have a valid stream; skipping.
[2024-09-06 05:07:02] 'USA  CINEMAX THRILLERMAX HD' does not have a valid stream; skipping.
[2024-09-06 05:07:04] 'USA  STARZ ENCORE BLACK FHD' does not have a valid stream; skipping.
[2024-09-06 05:07:10] 'USA  CINEMAX ACTION MAX' does not have a valid stream; skipping.
[2024-09-06 05:07:32] 'USA  CINEMAX EAST' does not have a valid stream; skipping.
[2024-09-06 05:07:54] 'USA  STARZ ENCORE CLASSIC' does not have a valid stream; skipping.
[2024-09-06 05:08:05] 'USA Showtime Next' does not have a valid stream; skipping.
[2024-09-06 05:08:26] Playlist written successfully to /var/tmp/m3u/playlist.m3u
```

### Configuration
Modify the playlist_validator.php script to customize the validation logic or to change the logging verbosity as per your requirements.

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

With PHP 8 CLI and Python 3 installed, run from the repository root:

```bash
php -l m3u-playlist-cleaner/playlist_validator.php
python3 -m unittest discover -s tests -v
```

The tests run the real validator and bundled parser against a local HTTP stream.
They cover each supported extension alone, mixed playlists, unrelated extensions,
and an empty directory. No external stream service is needed.

To check the Alpine Docker runtime as well, build from the application directory:

```bash
docker build -t m3u-playlist-cleaner:test m3u-playlist-cleaner
docker run --rm --entrypoint php m3u-playlist-cleaner:test -l /var/tmp/playlist_validator.php
```

On Linux with Docker Compose v2 and port 8080 free, run `python3 tests/check_local_playback.py` after building the test image. It uses a synthetic stream, checks the default output, compares the HTTP response with the generated file, and confirms that the input playlist and log are not served.

The published `latest` image includes the `.m3u8` discovery fix. Use `docker pull seanriggs/m3u-playlist-cleaner:latest` to update a cached image, or rebuild from source using the command above.
