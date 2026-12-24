'use strict';
const $ = id => document.getElementById(id);
// Absolute links still work when the downloaded playlist is opened outside the browser.
const demo = new URL('demo/', document.baseURI);
const sample = `#EXTM3U
#EXTINF:-1 group-title="News",Summit News
${demo}news.mp4

#EXTINF:-1 group-title="News",Summit News
${demo}news.mp4
#EXTINF:-1,Missing channel link
#EXTINF:-1 group-title="Sports",Peak Sports
${demo}sports.mp4
#EXTINF:-1 group-title="Nature",Wildlife TV
${demo}nature.mp4
`;
let current = null;
let request = 0;

function release() {
  if ($('save').hasAttribute('href')) URL.revokeObjectURL($('save').href);
  $('save').removeAttribute('href');
}

function clear() {
  request++;
  current = null;
  release();
  $('file').value = '';
  $('choose').disabled = false;
  $('result').hidden = true;
  $('start').hidden = false;
  for (const id of ['error', 'status', 'filename']) $(id).textContent = '';
}

function refresh(focus = false) {
  if (!current) return;
  const { name, content } = current;
  let result;
  try {
    result = cleanPlaylist(content, {
      dedupe: $('dedupe').checked, incomplete: $('incomplete').checked, tidy: $('tidy').checked
    });
  } catch (error) {
    clear();
    $('error').textContent = error.message;
    return;
  }
  release();
  const file = new Blob([result.text], {type: 'audio/x-mpegurl;charset=utf-8'});
  $('save').href = URL.createObjectURL(file);
  $('save').download = name.replace(/(\.m3u8?)$/i, '-clean$1');
  $('filename').textContent = $('save').download;
  $('note').textContent = current.demo
    ? 'Open the downloaded list in VLC to watch three 8-second TV test clips. These are samples, not live broadcasts.'
    : 'File cleaned. Streams haven’t been tested for playback.';
  for (const field of ['kept', 'duplicates', 'missing']) {
    $(field).textContent = result[field].toLocaleString();
  }
  $('start').hidden = true;
  $('result').hidden = false;
  $('status').textContent = '';
  if (focus) $('ready').focus();
}

async function loadFiles(files) {
  if (!files.length) return;
  const file = files[0];
  const count = files.length;
  clear();
  if (count !== 1 || !/\.m3u8?$/i.test(file.name)) {
    $('error').textContent = 'Choose one .m3u or .m3u8 file at a time.';
    return;
  }
  if (file.size > 20_000_000) {
    $('error').textContent = 'This file is over 20 MB. Split it into smaller playlists or use Docker.';
    return;
  }
  const id = request;
  $('choose').disabled = true;
  $('status').textContent = 'Reading your playlist…';
  try {
    const data = await file.arrayBuffer();
    if (id !== request) return;
    const content = new TextDecoder('utf-8', { fatal: true, ignoreBOM: true }).decode(data);
    current = { name: file.name, content };
  } catch {
    if (id !== request) return;
    clear();
    $('error').textContent = 'Couldn’t read this file. Save it as UTF-8 text and try again.';
    return;
  }
  refresh(true);
}

$('choose').onclick = () => $('file').click();
$('file').onchange = event => loadFiles(event.target.files);
$('reset').onclick = () => { clear(); $('choose').focus(); };
$('sample').onclick = () => {
  clear();
  current = { name: 'sample.m3u', content: sample, demo: true };
  refresh(true);
};
$('options').onchange = () => refresh();
document.addEventListener('dragover', event => {
  event.preventDefault();
  $('work').classList.add('drag');
});
document.addEventListener('dragleave', event => {
  if (!event.relatedTarget) $('work').classList.remove('drag');
});
document.addEventListener('drop', event => {
  event.preventDefault();
  $('work').classList.remove('drag');
  loadFiles(event.dataTransfer.files);
});
window.addEventListener('pagehide', clear);
