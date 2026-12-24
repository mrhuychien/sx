// D264 — thẻ "Tồn kho thành phẩm" đầu tab Nhập kho (sx.api.ton_kho.danh_sach), Chromium thật + CSS thật.
//
// Số của máy chủ đã chốt ở test-locho.py. Ở đây bắt các kiểu hỏng im lặng của THẺ:
//   · đang âm kho mà cảnh báo nằm trong khung gập / không hiện; hết âm mà ô đỏ còn; mã còn nợ chưa âm bị báo là âm;
//   · lỗi tải mà thẻ im lặng (người xem tưởng không mã nào âm); nạp lại lỗi thì mất số đang xem;
//   · lọc tìm theo tên có dấu / không dấu, kho, chỉ mã âm / nợ; danh sách dài bị cắt mà không nói;
//   · tên hàng lạ chèn HTML; điện thoại 360px phải kéo ngang.
// Chạy: node scripts/test-tonkho.mjs   (verify.sh gọi sẵn). SX_SHOT=<thư mục> để chụp ảnh.

import { existsSync, readFileSync } from 'node:fs';
import { createServer } from 'node:http';
import { dirname, join, resolve, normalize } from 'node:path';
import { fileURLToPath } from 'node:url';

const GOC = resolve(dirname(fileURLToPath(import.meta.url)), '..');
let hong = 0;
const kiem = (ten, dk, ct = '') => {
  if (!dk) hong += 1;
  console.log(`  ${dk ? 'ok  ' : 'HỎNG'} ${ten}${ct !== '' && !dk ? ` — ${typeof ct === 'string' ? ct : JSON.stringify(ct)}` : ''}`);
};
const CHROME = ['/opt/pw-browsers/chromium', '/opt/pw-browsers/chromium-1194/chrome-linux/chrome']
  .find((f) => existsSync(f)) || '/opt/pw-browsers/chromium';
const PW = '/opt/node22/lib/node_modules/playwright/index.js';
if (!existsSync(CHROME) || !existsSync(PW)) {
  console.log('-- trình duyệt thật: BỎ QUA (máy này không có Chromium) --');
  console.log('TONKHO-JS-OK');
  process.exit(0);
}

const PUB = join(GOC, 'sx/public/sx');
const TRANG = `<!doctype html><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<link rel="stylesheet" href="/assets/sx/sx/shell.css">
<body><div class="sx-app"><div class="sx-view"><div id="tk"></div></div></div>
<script type="module">
import * as TK from '/assets/sx/sx/cards/tonkho.js';
const call = async (m, a) => {
  window.CALLS.push([m, a || null]);
  if (window.HONG) { window.HONG -= 1; throw new Error('Máy chủ bận <i id="chen3">x</i> (lỗi thử)'); }
  return { dong: structuredClone(window.DL) };
};
window.ve = async (dl, hong = 0) => {
  document.querySelectorAll('.sx-toast').forEach((n) => n.remove());
  window.DL = dl; window.HONG = hong; window.CALLS = [];
  const c = document.createElement('div');
  c.id = 'tk';
  document.getElementById('tk').replaceWith(c);
  await TK.render({ container: c, call });
};
window.SAN_SANG = true;
</script>`;

const D = (item, ten, kho, tonSo, no = 0, them = {}) => ({ item, ten, kho, dvt: 'Hộp', ton_so: tonSo, no,
  ton_that: tonSo - no, no_tu: no ? '2026-12-18' : null, chung_tu: no ? `ACC-SINV-2026-00007 (${no})` : '', ...them });
const DL = () => [
  D('TP-SEN', 'Bánh đậu xanh <b id="chen">sen</b>', 'Thành phẩm - HGC', 0, 40),
  D('TP-DUA', 'Bánh dừa', 'CH Ba Đình - HGC', 2, 3.5),
  D('TP-CU', 'Bánh cũ', 'Thành phẩm - HGC', 50, 5),
  D('TP-CHE', 'Chè đậu xanh', 'Thành phẩm - HGC', 1234),
  D('TP-SEN', 'Bánh đậu xanh <b id="chen">sen</b>', 'CH Ba Đình - HGC', 12),
];

const srv = createServer((req, res) => {
  const u = decodeURIComponent(req.url.split('?')[0]);
  if (u.startsWith('/assets/sx/sx/')) {
    const f = normalize(join(PUB, u.slice('/assets/sx/sx/'.length)));
    if (f.startsWith(PUB) && existsSync(f)) {
      res.writeHead(200, { 'Content-Type': f.endsWith('.js') ? 'text/javascript' : 'text/css' });
      res.end(readFileSync(f)); return;
    }
    res.writeHead(404); res.end(); return;
  }
  res.writeHead(200, { 'Content-Type': 'text/html; charset=utf-8' }); res.end(TRANG);
});
await new Promise((r) => srv.listen(0, '127.0.0.1', r));
const pw = (await import(PW)).default;
const b = await pw.chromium.launch({ executablePath: CHROME, args: ['--no-sandbox'] });
const p = await b.newPage({ viewport: { width: 360, height: 780 } });
const loi = [];
p.on('pageerror', (e) => loi.push(e.message));
p.on('console', (m) => { if (m.type() === 'error') loi.push(m.text()); });
await p.goto(`http://127.0.0.1:${srv.address().port}/`);
await p.waitForFunction(() => window.SAN_SANG, null, { timeout: 10000 });
const SHOT = process.env.SX_SHOT;
const ngu = (ms) => new Promise((r) => setTimeout(r, ms));
const chup = async (ten) => { if (SHOT) { await ngu(450); await p.screenshot({ path: join(SHOT, `${ten}.png`) }); } };
const gon = (s) => (s || '').replace(/\s+/g, ' ').trim();
const toast = async () => {
  await p.waitForSelector('.sx-toast', { timeout: 5000 });
  const t = await p.$$eval('.sx-toast', (ds) => ds.map((d) => `${d.classList.contains('sx-toast-err') ? 'LỖI: ' : ''}${d.textContent.trim()}`).join(' | '));
  await p.evaluate(() => document.querySelectorAll('.sx-toast').forEach((n) => n.remove()));
  return t;
};
const tran = () => p.evaluate(() => document.documentElement.scrollWidth - window.innerWidth);
const nap = async (dl, h = 0) => { await p.evaluate(([d, x]) => window.ve(d, x), [dl, h]); };
const dongs = () => p.$$eval('#tk-ds .sx-vh-row', (ds) => ds.map((d) => d.innerText.replace(/\s+/g, ' ').trim()));
const soGoi = () => p.evaluate(() => window.CALLS.length);
const mo = () => p.evaluate(() => document.querySelector('#tk details').open);

try {
  console.log('-- cảnh báo đang âm kho --');
  await nap(DL());
  const am = gon(await p.innerText('#tk-am'));
  kiem('đang âm: ô đỏ HIỆN NGAY khi thẻ còn gập, đếm đúng 2 (mã còn nợ mà chưa âm không tính)',
    !(await mo()) && (await p.locator('#tk-am .sx-error-box').isVisible()) && am.startsWith('⚠ ĐANG ÂM KHO — 2 dòng')
    && !am.includes('Bánh cũ'), am);
  kiem('… kể tên, số âm, kho, từ ngày nào', am.includes('-40 Hộp · kho Thành phẩm - HGC · từ 18/12/2026')
    && am.includes('Bánh dừa: -1,5 Hộp · kho CH Ba Đình - HGC'), am);
  kiem('… số âm màu đỏ (khác màu chữ thường)', await p.evaluate(() => {
    const [r, g] = getComputedStyle(document.querySelector('.sx-tk-dong-am .sx-tk-so')).color.match(/\d+/g).map(Number);
    return r > 120 && g < 90;
  }));
  kiem('tên hàng chứa HTML: hiện nguyên chữ', (await p.locator('#chen').count()) === 0);
  const tom = gon(await p.textContent('#tk summary'));
  kiem('dòng gập: số dòng, số đang âm, số còn nợ', tom === 'Tồn kho thành phẩm5 dòng · 2 đang âm · 1 còn nợ lô chờ'
    && gon(await p.textContent('#tk summary .sx-no-nhac-gap')) === '2 đang âm', tom);
  kiem('vừa màn 360px khi gập', (await tran()) <= 0, String(await tran()));
  await chup('tonkho-1-am');
  const nhieu = Array.from({ length: 7 }, (_, i) => D(`TP-${i}`, `Bánh ${i}`, 'K', 0, 9 - i));
  await nap(nhieu);
  const t7 = gon(await p.innerText('#tk-am'));
  kiem('âm 7 dòng: kể 5, nói rõ còn 2 dòng nữa', (await p.locator('#tk-am li').count()) === 5
    && t7.includes('7 dòng') && t7.includes('… và 2 dòng nữa'), t7);
  await nap([D('TP-X', 'Bánh X', 'Xưởng', -7)]);
  const soAm = gon(await p.innerText('#tk-am'));
  kiem('sổ kho âm sẵn, không phải bán thiếu: vẫn cảnh báo, ghi đúng lý do, không hứa "máy tự trừ"',
    soAm === '⚠ ĐANG ÂM KHO — 1 dòng Bánh X: -7 Hộp · kho Xưởng · sổ kho ERPNext đang âm', soAm);
  await nap(DL().slice(2));
  kiem('không âm: không có ô đỏ, dòng gập không nhắc âm', gon(await p.innerText('#tk-am')) === ''
    && gon(await p.textContent('#tk summary')) === 'Tồn kho thành phẩm3 dòng · 1 còn nợ lô chờ');

  console.log('\n-- bảng tồn + lọc --');
  await nap(DL());
  await p.click('#tk summary');
  let r = await dongs();
  kiem('đủ 5 dòng, giữ thứ tự máy chủ (âm trước); dòng nợ ghi sổ − nợ và chứng từ; dòng thường chỉ tồn',
    r.length === 5 && r[0].includes('sổ 0 − nợ lô chờ 40 · từ 18/12/2026 · ACC-SINV-2026-00007 (40)')
    && r[0].endsWith('-40 Hộp') && r[2].endsWith('45 Hộp') && r[3] === 'Chè đậu xanh TP-CHE · kho Thành phẩm - HGC 1.234 Hộp', r);
  kiem('chỉ dòng âm được tô đỏ', (await p.locator('.sx-tk-dong-am').count()) === 2);
  kiem('bảng vừa màn 360px', (await tran()) <= 0, String(await tran()));
  await chup('tonkho-2-bang');
  await p.fill('#tk-q', 'DAU XANH');
  r = await dongs();
  kiem('tìm không dấu "DAU XANH": ra đúng 3 dòng', r.length === 3 && r.every((x) => x.includes('đậu xanh')), r);
  await p.fill('#tk-q', 'tp-dua');
  kiem('tìm theo mã', (await dongs()).length === 1);
  await p.fill('#tk-q', 'không có');
  kiem('không khớp: nói rõ', gon(await p.innerText('#tk-rong')) === 'Không có dòng nào khớp.');
  await p.fill('#tk-q', '');
  await p.selectOption('#tk-kho', 'CH Ba Đình - HGC');
  r = await dongs();
  kiem('chọn kho: chỉ kho đó', r.length === 2 && r.every((x) => x.includes('CH Ba Đình')), r);
  await p.check('#tk-no');
  r = await dongs();
  kiem('… cộng "chỉ mã đang âm / nợ": còn 1', r.length === 1 && r[0].startsWith('Bánh dừa'), r);
  await p.selectOption('#tk-kho', '');
  kiem('chỉ mã âm / nợ ở mọi kho: 3 (kể cả còn nợ mà chưa âm)', (await dongs()).length === 3);
  kiem('lọc tại chỗ: không hỏi lại máy chủ', (await soGoi()) === 1);
  kiem('ô đỏ KHÔNG đổi theo bộ lọc', gon(await p.innerText('#tk-am')).includes('2 dòng'));

  console.log('\n-- nạp lại --');
  await p.fill('#tk-q', 'sen');
  await p.evaluate(() => { window.DL = window.DL.map((d) => (d.no ? { ...d, ton_so: 100, no: 0, ton_that: 100 } : d)); });
  await p.uncheck('#tk-no');
  await p.click('#tk-nap');
  await p.waitForFunction(() => !document.querySelector('.sx-tk-am'));
  r = await dongs();
  kiem('nhập hàng xong bấm NẠP LẠI: ô đỏ mất, số mới, thẻ vẫn mở, ô tìm còn nguyên', (await mo())
    && (await p.inputValue('#tk-q')) === 'sen' && r.length === 2 && r[0].endsWith('100 Hộp'), r);
  await p.evaluate(() => { window.HONG = 1; });
  await p.click('#tk-nap');
  const tl = await toast();
  kiem('nạp lại lỗi: báo LỖI, giữ nguyên số đang xem, nút bấm lại được', tl.startsWith('LỖI: ') && (await dongs()).length === 2
    && (await p.locator('#tk-nap').isEnabled()), tl);

  console.log('\n-- lỗi lúc mở, kho trống, danh sách dài --');
  await nap(DL(), 1);
  kiem('lỗi lúc mở: nói rõ không tải được (không im lặng), chữ HTML để nguyên', (await p.locator('#tk-loi').isVisible())
    && gon(await p.innerText('#tk-loi')).startsWith('Không tải được tồn kho: Máy chủ bận') && (await p.locator('#chen3').count()) === 0);
  await p.click('#tk-thu');
  await p.waitForSelector('#tk-am .sx-error-box');
  kiem('… THỬ LẠI: hiện như thường', (await p.locator('#tk-loi').count()) === 0 && (await dongs()).length === 5);
  await nap([]);
  await p.click('#tk summary');
  kiem('kho trống: nói rõ, không cảnh báo', gon(await p.innerText('#tk-rong')) === 'Kho chưa có thành phẩm nào.'
    && gon(await p.innerText('#tk-am')) === '');
  await nap(Array.from({ length: 65 }, (_, i) => D(`TP-${i}`, `Bánh ${i}`, 'K', i + 1)));
  await p.click('#tk summary');
  kiem('65 dòng: vẽ 30, nút ghi còn 35', (await dongs()).length === 30
    && gon(await p.innerText('#tk-them')) === 'XEM THÊM (còn 35)');
  await p.click('#tk-them');
  await p.click('#tk-them');
  kiem('… bấm hai lần: đủ 65, hết nút', (await dongs()).length === 65 && (await p.locator('#tk-them').count()) === 0);
} catch (e) {
  hong += 1;
  console.log(`  HỎNG bài test dừng giữa chừng — ${e.stack || e}`);
}

await b.close();
srv.close();
kiem('không lỗi JavaScript nào', !loi.length, loi.join(' | '));
console.log(hong ? `TONKHO-JS: ${hong} HỎNG` : 'TONKHO-JS-OK');
process.exit(hong ? 1 : 0);
