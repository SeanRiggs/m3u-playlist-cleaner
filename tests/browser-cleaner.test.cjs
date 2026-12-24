const { test } = require('node:test');
const assert = require('node:assert/strict');
const { cleanPlaylist } = require('../docs/cleaner.js');

test('preserves guide data, Unicode, options, and distinct sources in order', () => {
  const info = '#EXTINF:-1 tvg-id="A" group-title="News" tvg-logo="https://img.invalid/a.png",Música, 東京';
  const options = '#EXTVLCOPT:http-referrer=https://origin.invalid/';
  const url = 'https://example.invalid/live.m3u8?a=%20&b=1';
  const first = [info, options, url].join('\n');
  const other = [info, options, url + '2'].join('\n');
  const sameLink = [info.replace('News', 'Local'), options, url].join('\n');
  const otherHeaders = [info, '#KODIPROP:inputstream=foo', url].join('\n');
  const header = '#EXTM3U url-tvg="https://guide.invalid/epg.xml"';
  const src = [header, first, other, first, sameLink, otherHeaders].join('\n');
  const result = cleanPlaylist(src);
  assert.equal(result.text, [header, first, other, sameLink, otherHeaders, ''].join('\n'));
  assert.deepEqual([result.kept, result.duplicates, result.missing], [4, 1, 0]);
});

test('handles BOM, CRLF, plain paths, comments, and repeat cleanup', () => {
  const result = cleanPlaylist('\uFEFF#EXTM3U\r\n# comment\r\n\r\n  ../My songs/a.mp3  \r\n../My songs/a.mp3\r\nC:\\Music\\2.mp3');
  assert.equal(result.text, '#EXTM3U\n# comment\n../My songs/a.mp3\nC:\\Music\\2.mp3\n');
  assert.equal(cleanPlaylist(result.text).text, result.text);
  assert.equal(result.duplicates, 1);
});

test('incomplete entries do not steal the next link or leak their options', () => {
  const src = '#EXTM3U\n#EXTINF:-1,Missing\n#EXTVLCOPT:http-user-agent=abc\n#EXTINF:-1,Keep\na.mp3\n#EXTINF:-1,Missing too';
  const result = cleanPlaylist(src);
  assert.equal(result.text, '#EXTM3U\n#EXTINF:-1,Keep\na.mp3\n');
  assert.equal(result.missing, 2);
  assert.equal(cleanPlaylist(src, { incomplete: false }).text, src + '\n');
});

test('users can keep repetitions or preserve formatting', () => {
  const src = '\uFEFF#EXTM3U\r\n\r\n a.mp3 \r\n a.mp3 \r\n#EXTINF:-1,Extra';
  assert.equal(cleanPlaylist(src, { dedupe: false }).kept, 2);
  assert.equal(cleanPlaylist(src, { tidy: false, incomplete: false, dedupe: false }).text, src);
  assert.equal(cleanPlaylist(src, { tidy: false, incomplete: false }).text, '\uFEFF#EXTM3U\r\n\r\n a.mp3 \r\n#EXTINF:-1,Extra');
});

test('declines HLS media and multivariant manifests, but keeps links to them', () => {
  for (const tag of ['#EXT-X-STREAM-INF:BANDWIDTH=1', '#EXT-X-TARGETDURATION:5', '#EXT-X-ENDLIST']) {
    assert.throws(() => cleanPlaylist('#EXTM3U\n' + tag + '\nfile.ts\nfile.ts'), /HLS/);
  }
  assert.equal(cleanPlaylist('https://example.invalid/channel.m3u8').kept, 1);
});

test('rejects empty, header-only, non-playlist and excessively dense inputs', () => {
  for (const input of ['', '#EXTM3U\n#EXTINF:-1,Missing', 'a\u0000b', '<!DOCTYPE html>oops', '[playlist]\nFile1=test', '\n'.repeat(250000)]) {
    assert.throws(() => cleanPlaylist(input));
  }
});

test('large channel list retains first and last entries', () => {
  const lines = Array.from({length: 25000}, (_, n) => '#EXTINF:-1,Test ' + n + '\nhttps://example.invalid/' + n);
  const output = cleanPlaylist([...lines, ...lines].join('\n'));
  assert.equal(output.text, lines.join('\n') + '\n');
  assert.equal(output.duplicates, 25000);
});
