<?php

// A player may have credentials, codecs or network access we don't. Only remove
// entries for clear failures. A positive check is evidence of media, not decoding.
function mediaType(string $bytes): ?string {
    if (strlen($bytes) >= 377 && $bytes[0] === 'G' && $bytes[188] === 'G' && $bytes[376] === 'G') {
        return 'MPEG-TS';
    }
    if (in_array(substr($bytes, 4, 4), ['ftyp', 'styp', 'moof'], true)) {
        return 'MP4';
    }
    if (str_starts_with($bytes, "FLV\x01")) return 'FLV';
    if (str_starts_with($bytes, "\x1A\x45\xDF\xA3")) return 'Matroska/WebM';
    return null;
}

function fetchSample(string $url, bool $followRedirects): array {
    $body = '';
    $enough = false;
    $curl = curl_init($url);
    curl_setopt_array($curl, [
        CURLOPT_FOLLOWLOCATION => $followRedirects,
        CURLOPT_MAXREDIRS => 4,
        CURLOPT_CONNECTTIMEOUT => 4,
        CURLOPT_TIMEOUT => 7,
        CURLOPT_USERAGENT => 'M3U-Playlist-Cleaner/3',
        CURLOPT_ENCODING => '',
        CURLOPT_WRITEFUNCTION => static function ($curl, string $chunk) use (&$body, &$enough): int {
            $body .= substr($chunk, 0, 16384 - strlen($body));
            // Stop a live response as soon as there's a signature or the sample is full.
            if (strlen($body) >= 16384 || mediaType($body) !== null) {
                $enough = true;
                return 0;
            }
            return strlen($chunk);
        },
    ]);
    if (defined('CURLOPT_PROTOCOLS_STR')) {
        curl_setopt($curl, CURLOPT_PROTOCOLS_STR, 'http,https');
        curl_setopt($curl, CURLOPT_REDIR_PROTOCOLS_STR, 'http,https');
    } else {
        curl_setopt($curl, CURLOPT_PROTOCOLS, CURLPROTO_HTTP | CURLPROTO_HTTPS);
        curl_setopt($curl, CURLOPT_REDIR_PROTOCOLS, CURLPROTO_HTTP | CURLPROTO_HTTPS);
    }
    $ok = curl_exec($curl);
    return [curl_getinfo($curl, CURLINFO_RESPONSE_CODE), $body,
            curl_getinfo($curl, CURLINFO_EFFECTIVE_URL), $ok || $enough];
}

// Probe only ordinary same-origin children. Don't forward signed queries, fetch
// HLS keys or follow redirects from inside a manifest. Let the player handle those.
function childUrl(string $base, string $uri): ?string {
    if ($uri === '' || preg_match('~[\x00-\x20\\\\]|^//|\{~', $uri)) return null;
    $parts = parse_url($base);
    if (!$parts || !isset($parts['host']) || isset($parts['user'])) return null;
    $origin = $parts['scheme'] . '://' . $parts['host'];
    if (isset($parts['port'])) $origin .= ':' . $parts['port'];
    if (preg_match('/^[a-z][a-z0-9+.-]*:/i', $uri)) {
        return str_starts_with($uri, $origin . '/') ? $uri : null;
    }
    if ($uri[0] === '/') return $origin . $uri;
    $path = $parts['path'] ?? '/';
    return $origin . substr($path, 0, strrpos($path, '/') + 1) . $uri;
}

function checkStream(string $url): array {
    if (preg_match('~^(?:rtmps?|rtsp[s]?|rtp|udp|srt)://~i', $url)) {
        return ['uncertain', 'player protocol'];
    }
    if (!preg_match('~^https?://~i', $url) || !filter_var($url, FILTER_VALIDATE_URL)) {
        return ['removed', 'invalid or unsupported address'];
    }

    // At most one master playlist, one media playlist, and one segment.
    for ($depth = 0; $depth < 3; $depth++) {
        [$code, $body, $effective, $ok] = fetchSample($url, $depth === 0);
        $stage = $depth ? 'HLS sample' : 'channel';
        if (!$depth && in_array($code, [404, 410], true)) return ['removed', "HTTP $code"];
        if ($code < 200 || $code >= 300 || !$ok || $body === '') {
            return ['uncertain', "$stage: " . ($code && ($code < 200 || $code >= 300) ? "HTTP $code" : 'no usable response')];
        }
        $type = mediaType($body);
        if ($type !== null) return ['responded', ($depth ? 'HLS / ' : '') . $type];

        $text = ltrim($body, "\xEF\xBB\xBF \t\r\n");
        if (preg_match('/^<(?:!doctype\s+html|html|head|body)\b/i', $text)) {
            return [$depth ? 'uncertain' : 'removed', "$stage returned HTML"];
        }
        if (!str_starts_with($text, '#EXTM3U')) return ['uncertain', "$stage: unrecognized content"];
        if (!str_contains($text, '#EXT-X-') || str_contains($text, '#EXT-X-KEY:') ||
            str_contains($text, '#EXT-X-BYTERANGE:')) {
            return ['uncertain', 'playlist requires player verification'];
        }

        // Take a single variant or recent segment. Never discard the whole
        // channel because one rendition failed or a live segment expired.
        $uri = null;
        $expectUrl = false;
        foreach (explode("\n", $text) as $line) {
            $line = trim($line);
            if (str_starts_with($line, '#EXT-X-STREAM-INF:') || str_starts_with($line, '#EXTINF:')) {
                $expectUrl = true;
            } elseif ($expectUrl && $line !== '' && $line[0] !== '#') {
                $uri = $line;
                $expectUrl = false;
                if (str_contains($text, '#EXT-X-STREAM-INF:')) break;
            }
        }
        if ($uri === null || !($url = childUrl($effective, $uri))) {
            return ['uncertain', 'no suitable same-origin HLS sample'];
        }
    }
    return ['uncertain', 'HLS nesting limit'];
}
