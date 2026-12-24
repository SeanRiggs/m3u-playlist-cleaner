<?php
require __DIR__ . '/vendor/autoload.php';
require __DIR__ . '/stream_check.php';

use M3uParser\M3uParser;

// Configuration
$config = [
    'logFile' => getenv('LOG_FILE') ?: '/var/tmp/m3u/validator.log',
    'outputFile' => getenv('OUTPUT_FILE') ?: '/var/tmp/m3u/playlist.m3u',
    'm3uDirectory' => getenv('M3U_DIRECTORY') ?: 'm3u',
];

$logFile = $config['logFile']; // Path to log file

function logEvent($message) {
    global $logFile;
    $logMessage = date('[Y-m-d H:i:s] ') . $message . PHP_EOL;
    file_put_contents($logFile, $logMessage, FILE_APPEND);
    echo $logMessage; // Output to terminal
}

// Preserve the text of IPTV tags, including playback options the library
// would otherwise ignore. Never send user-supplied headers to a probe.
final class ChannelTag implements \M3uParser\Tag\ExtTagInterface {
    public function __construct(public ?string $lineStr = null) {}
    public static function isMatch(string $lineStr): bool {
        return (bool)preg_match('/^#(?:EXTINF|EXTTV|EXTLOGO|EXTGRP|EXTVLCOPT|EXTHTTP|KODIPROP)\s*:/i', $lineStr);
    }
    public function __toString(): string {
        return $this->lineStr ?? '';
    }
}

if (!extension_loaded('curl')) {
    fwrite(STDERR, "Stream checks require PHP's curl extension.\n");
    exit(1);
}

$parser = new M3uParser();
$parser->addTag(ChannelTag::class);
$files = array_merge(
    glob($config['m3uDirectory'] . '/*.m3u') ?: [],
    glob($config['m3uDirectory'] . '/*.m3u8') ?: []
);
sort($files, SORT_STRING);

$seen = $checks = $channels = [];
$counts = ['responded' => 0, 'uncertain' => 0, 'removed' => 0, 'duplicates' => 0];
foreach ($files as $file) {
    if (!is_file($file) || realpath($file) === realpath($config['outputFile'])) continue;
    $input = @file_get_contents($file);
    if ($input === false) {
        logEvent('Could not read an input playlist.');
        continue;
    }
    if (preg_match('/^\s*#EXT-X-/mi', $input)) {
        logEvent('Skipped an HLS playback manifest. Use a channel list as input.');
        continue;
    }
    foreach ($parser->parse($input) as $entry) {
        try {
            $url = $entry->getPath();
        } catch (TypeError $e) {
            // The parser represents a trailing label without a URL as a null path.
            $counts['removed']++;
            logEvent('Removed an incomplete channel (missing address).');
            continue;
        }
        $tags = [];
        $name = '';
        $options = false;
        foreach ($entry->getExtTags() as $tag) {
            $line = (string)$tag;
            if (preg_match('/^#EXTINF\s*:/i', $line)) {
                if ($name !== '') {
                    // An orphan label must not steal the next channel's address.
                    $counts['removed']++;
                    $tags = [];
                    $options = false;
                }
                $name = trim(substr($line, strpos($line, ',') + 1)) ?: 'Unnamed channel';
            }
            if (preg_match('/^#(?:EXTVLCOPT|EXTHTTP|KODIPROP)\s*:/i', $line)) $options = true;
            $tags[] = $line;
        }

        $record = implode("\n", [...$tags, $url]);
        if (isset($seen[$record])) {
            $counts['duplicates']++;
            continue;
        }
        $seen[$record] = true;
        if ($options || (str_contains($url, '|') && preg_match('~^https?://~i', $url))) {
            [$status, $reason] = ['uncertain', 'custom player options'];
        } else {
            [$status, $reason] = $checks[$url] ??= checkStream($url);
        }
        $counts[$status]++;
        $label = $name && !preg_match('~://|[?=&]|[[:cntrl:]]~', $name) ? $name : 'Channel #' . count($seen);
        if ($status === 'removed') {
            logEvent("Removed: $label ($reason).");
            continue;
        }
        if ($status === 'uncertain') logEvent("Kept for review: $label ($reason).");
        $channels[] = ['key' => strtolower(preg_replace('/[^\w]/', '', $name)), 'entry' => $record];
    }
}

logEvent("Stream checks: {$counts['responded']} responded, {$counts['uncertain']} kept for review, "
    . "{$counts['removed']} removed, {$counts['duplicates']} duplicates skipped.");
usort($channels, static fn($a, $b) => strcmp($a['key'], $b['key']));
if (!$channels) {
    logEvent('No channels available to write to the playlist.');
    exit(0);
}

$filename = $config['outputFile'];
$temp = @tempnam(dirname($filename), '.playlist-');
if ($temp === false || dirname($temp) !== realpath(dirname($filename))) {
    if ($temp !== false) unlink($temp);
    logEvent('Failed to create temporary output in the playlist directory.');
    exit(1);
}
try {
    $content = "#EXTM3U\n" . implode("\n", array_column($channels, 'entry')) . "\n";
    $permissions = is_file($filename) ? fileperms($filename) & 0777 : 0666 & ~umask();
    if (is_link($filename) || file_put_contents($temp, $content) !== strlen($content)
        || !chmod($temp, $permissions) || !rename($temp, $filename)) {
        throw new RuntimeException('Could not replace output playlist.');
    }
} catch (Throwable $e) {
    @unlink($temp);
    logEvent('Failed to save the playlist. Check the output path and permissions.');
    exit(1);
}
logEvent("Playlist written successfully to $filename");
