/* Pure playlist transforms. Stream addresses are data, never requests. */
'use strict';

function cleanPlaylist(text, { dedupe = true, incomplete = true, tidy = true } = {}) {
  // Bound line count as well as bytes so a dense file cannot exhaust a phone's memory.
  let lineCount = 1;
  for (const _ of text.matchAll(/\r\n?|\n/g)) {
    if (++lineCount > 250000) throw new Error('This playlist has over 250,000 lines. Split it into smaller files or use Docker.');
  }
  const lines = text.replace(/^\uFEFF/, '').split(/\r\n?|\n/);
  if (/\0/.test(text) || /^\s*(?:<!doctype\s+html|<html\b|<\?xml|\[playlist\])/i.test(text)) {
    throw new Error('This doesn’t look like an M3U playlist. Choose a plain-text .m3u or .m3u8 file.');
  }
  if (lines.some(line => /^#EXT-X-/i.test(line.trim()))) {
    throw new Error('This is an HLS playback manifest. Choose a channel or music playlist instead. No segments were changed.');
  }

  const output = [];
  const seen = new Set();
  let kept = 0, duplicates = 0, missing = 0;
  let block = [], hasInfo = false;
  const append = line => {
    if (!tidy || line.trim()) output.push(tidy ? line.trim() : line);
  };

  function finishBlock(path) {
    if (path === undefined) {
      if (hasInfo) missing++;
      if (!hasInfo || !incomplete) block.forEach(append);
    } else {
      // Include playback options and labels: one URL may legitimately appear
      // in several groups or require different headers. Preserve order.
      const identity = dedupe && JSON.stringify([...block.map(line => line.trim()).filter(Boolean), path.trim()]);
      const duplicate = dedupe && seen.has(identity);
      if (duplicate) duplicates++;
      if (!duplicate) {
        block.forEach(append);
        append(path);
        kept++;
      }
      if (dedupe) seen.add(identity);
    }
    block = [];
    hasInfo = false;
  }

  for (const line of lines) {
    const value = line.trim();
    if (/^#EXTM3U(?:\s|$)/i.test(value)) {
      finishBlock();
      append(line);
    } else if (/^#EXTINF\s*:/i.test(value)) {
      if (hasInfo) finishBlock();
      block.push(line);
      hasInfo = true;
    } else if (value && !value.startsWith('#')) {
      finishBlock(line);
    } else if (block.length || /^#(?:EXTVLCOPT|KODIPROP|EXTGRP|EXTHTTP|EXTALB|EXTART|EXTGENRE|EXTIMG|EXTBYT|EXTBIN|EXTENC)\s*:/i.test(value)) {
      block.push(line);
    } else {
      append(line);
    }
  }
  finishBlock();
  if (!kept) throw new Error('No entries found. Choose a playlist with at least one stream address or file path.');
  const eol = tidy ? '\n' : (text.match(/\r\n?|\n/) || ['\n'])[0];
  const prefix = !tidy && text.startsWith('\uFEFF') ? '\uFEFF' : '';
  const result = !tidy && !dedupe && !incomplete ? text : prefix + output.join(eol) + (tidy ? '\n' : '');
  return { text: result, kept, duplicates: dedupe ? duplicates : 0, missing: incomplete ? missing : 0 };
}

if (typeof module !== 'undefined') module.exports = { cleanPlaylist };
