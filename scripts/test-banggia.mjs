// D247 — thẻ "Bảng đơn giá khoán" (màn Quản lý): chọn bảng, xuất Excel / in. Chromium thật, CSS thật, 360px, server giả.
// Kèm nút "Xuất bảng giá" trên form Desk SX Bang Don Gia (file form THẬT, frappe giả).
//
// Hỏng im lặng theo mấy hướng: nút xuất trỏ nhầm bảng (không phải bảng đang áp dụng, hay bảng vừa chọn), in ra bảng còn
// dòng giá tạm mà không ai được nhắc, link tải Excel mở tab trắng, thẻ tràn ngang màn điện thoại, lỗi máy chủ làm thẻ
// đứng "Đang tải…".
// Chạy: node scripts/test-banggia.mjs   (verify.sh gọi sẵn)

import { existsSync, readFileSync } from 'node:fs';
import { createServer } from 'node:http';
import { dirname, join, resolve, normalize } from 'node:path';
import { fileURLToPath } from 'node:url';

const GOC = resolve(dirname(fileURLToPath(import.meta.url)), '..');
let hong = 0;
const kiem = (ten, dk, ct = '') => {
  if (!dk) hong += 1;
  console.log(`  ${dk ? 'ok  ' : 'HỎNG'} ${ten}${ct && !dk ? ` — ${ct}` : ''}`);
};

// ── Nút trên form Desk SX Bang Don Gia (sx_bang_don_gia.js) — nạp file THẬT với frappe giả ──
console.log('-- nút "Xuất bảng giá" trên form Desk --');
{
  const src = readFileSync(join(GOC, 'sx/sx/doctype/sx_bang_don_gia/sx_bang_don_gia.js'), 'utf8');
  let dk = null;
  const thong = [];
  const mo = [];
  const win = { open: (u, t) => mo.push([u, t]), location: { href: '' } };
  const fr = { ui: { form: { on: (dt, h) => { dk = { dt, h }; } } }, msgprint: (m) => thong.push(m) };
  new Function('frappe', '__', 'window', src)(fr, (x) => x, win);
  const form = ({ moi = false, ban = false, ten = 'DG-2026-11-01' } = {}) => {
    const nut = [];
    return { nut, doc: { name: ten }, is_new: () => moi, is_dirty: () => ban,
      add_custom_button: (nhan, fn, nhom) => nut.push({ nhan, fn, nhom }) };
  };
  kiem('đăng ký đúng DocType SX Bang Don Gia', dk && dk.dt === 'SX Bang Don Gia');
  const f0 = form({ moi: true });
  dk.h.refresh(f0);
  kiem('bảng mới chưa lưu: chưa có nút xuất (chưa có gì trên máy chủ để xuất)', f0.nut.length === 0);
  const f = form({ ten: 'DG 2026/11 #1' });
  dk.h.refresh(f);
  kiem('bảng đã lưu: 2 nút "Xuất Excel" / "In bảng giá" gom trong nhóm "Xuất bảng giá"',
    f.nut.map((x) => `${x.nhom}>${x.nhan}`).join() === 'Xuất bảng giá>Xuất Excel,Xuất bảng giá>In bảng giá');
  f.nut[0].fn();
  kiem('Xuất Excel: tải thẳng ở tab này (không tab trắng), tên bảng mã hoá URL',
    win.location.href === '/api/method/sx.api.banggia.xuat_excel?ten=DG%202026%2F11%20%231' && mo.length === 0,
    win.location.href);
  f.nut[1].fn();
  kiem('In bảng giá: trang in ở tab mới', JSON.stringify(mo) === '[["/banggia?ten=DG%202026%2F11%20%231","_blank"]]',
    JSON.stringify(mo));
  win.location.href = '';
  mo.length = 0;
  const fb = form({ ban: true });
  dk.h.refresh(fb);
  fb.nut[0].fn();
  fb.nut[1].fn();
  kiem('form đang sửa dở: nhắc Lưu trước, KHÔNG xuất (máy chủ còn giá cũ)', thong.length === 2 && !win.location.href
    && mo.length === 0 && thong[0].includes('chưa lưu'));
}

const CHROME = ['/opt/pw-browsers/chromium', '/opt/pw-browsers/chromium-1194/chrome-linux/chrome']
  .find((f) => existsSync(f)) || '/opt/pw-browsers/chromium';
const PW = '/opt/node22/lib/node_modules/playwright/index.js';
if (!existsSync(CHROME) || !existsSync(PW)) {
  console.log('-- trình duyệt thật: BỎ QUA (máy này không có Chromium) --');
  console.log(hong ? `BANGGIA-JS-HỎNG (${hong})` : 'BANGGIA-JS-OK');
  process.exit(hong ? 1 : 0);
}

const PUB = join(GOC, 'sx/public/sx');
const DS = {
  ap_dung: 'DG-2026-11-01',
  bang: [
    { name: 'DG-2027-01-01', hieu_luc_tu: '2027-01-01', hieu_luc: '01/01/2027', so_dong: 40, so_gia_tam: 0, ap_dung: false },
    { name: 'DG-2026-11-01', hieu_luc_tu: '2026-11-01', hieu_luc: '01/11/2026', so_dong: 412, so_gia_tam: 3, ap_dung: true },
    { name: 'DG-2026-05-01', hieu_luc_tu: '2026-05-01', hieu_luc: '01/05/2026', so_dong: 380, so_gia_tam: 0, ap_dung: false },
  ],
};
const trang = (kieu) => `<!doctype html><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<link rel="stylesheet" href="/assets/sx/sx/shell.css"><body><div id="bg"></div>
<script type="module">
import { render } from '/assets/sx/sx/cards/banggia.js';
try { localStorage.clear(); } catch (e) {}
window.GOI = [];
const call = async (m, a) => {
  window.GOI.push(m);
  if ('${kieu}' === 'loi') throw new Error('Bạn không có quyền xem bảng đơn giá khoán.');
  if ('${kieu}' === 'trong') return { ap_dung: null, bang: [] };
  return ${JSON.stringify(DS)};
};
await render({ container: document.getElementById('bg'), call });
window.SAN_SANG = true;
</script>`;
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
  res.writeHead(200, { 'Content-Type': 'text/html; charset=utf-8' });
  res.end(trang(u === '/loi' ? 'loi' : u === '/trong' ? 'trong' : 'du'));
});
await new Promise((r) => srv.listen(0, '127.0.0.1', r));
const GOCURL = `http://127.0.0.1:${srv.address().port}`;
const pw = (await import(PW)).default;
const b = await pw.chromium.launch({ executablePath: CHROME });
const p = await b.newPage({ viewport: { width: 360, height: 740 }, deviceScaleFactor: 1 });
const loi = [];
p.on('pageerror', (e) => loi.push(e.message));
const gon = (s) => (s || '').replace(/\s+/g, ' ').trim();
try {
  await p.goto(`${GOCURL}/`);
  await p.waitForFunction(() => window.SAN_SANG, null, { timeout: 10000 });
  console.log('\n-- thẻ gập sẵn, mở ra mới tải --');
  kiem('gập sẵn: chỉ có nút tiêu đề, chưa gọi máy chủ', gon(await p.innerText('#bg .sx-lich-nut')) === '💲 Bảng đơn giá khoán ▼'
    && (await p.evaluate(() => window.GOI.length)) === 0);
  await p.click('#bg .sx-lich-nut');
  await p.waitForSelector('#sx-bg-excel');
  kiem('mở: tải danh sách bảng; tiêu đề ghi bảng đang áp dụng', (await p.evaluate(() => window.GOI.join())) === 'sx.api.banggia.danh_sach'
    && gon(await p.innerText('#bg .sx-lich-nut')) === '💲 Bảng đơn giá khoán DG-2026-11-01 · ▲');
  const chon = await p.$$eval('#bg .sx-bg-chon option', (o) => o.map((x) => [x.value, x.selected, x.textContent]));
  kiem('ô chọn đủ 3 bảng (mới trước), MẶC ĐỊNH bảng đang áp dụng', chon.map((x) => x[0]).join() === 'DG-2027-01-01,DG-2026-11-01,DG-2026-05-01'
    && chon[1][1] && chon[1][2] === 'DG-2026-11-01 · hiệu lực từ 01/11/2026 (đang áp dụng)', JSON.stringify(chon));
  kiem('tóm tắt: tên, hiệu lực, đang áp dụng, số dòng; NHẮC 3 dòng chưa có giá',
    gon(await p.textContent('#bg .sx-bg-tom')) === 'DG-2026-11-01 · hiệu lực từ 01/11/2026 · đang áp dụng · 412 dòng giá'
    && gon(await p.textContent('#bg .sx-warn-text')).startsWith('⚠ 3 dòng chưa có giá'));
  const nut = async () => p.evaluate(() => ({
    excel: document.querySelector('#sx-bg-excel').getAttribute('href'),
    in_: document.querySelector('#sx-bg-in').getAttribute('href'),
    tab: document.querySelector('#sx-bg-in').getAttribute('target'),
    excelTab: document.querySelector('#sx-bg-excel').getAttribute('target'),
    desk: document.querySelector('.sx-bg-nut a.sx-btn-ghost').getAttribute('href'),
  }));
  let n = await nut();
  kiem('Xuất Excel → API tải thẳng ĐÚNG bảng (cùng tab, không mở tab trắng); In → trang in tab mới; Desk → form bảng',
    n.excel === '/api/method/sx.api.banggia.xuat_excel?ten=DG-2026-11-01' && n.excelTab === null
    && n.in_ === '/banggia?ten=DG-2026-11-01' && n.tab === '_blank' && n.desk === '/app/sx-bang-don-gia/DG-2026-11-01',
    JSON.stringify(n));
  await p.selectOption('#bg .sx-bg-chon', 'DG-2026-05-01');
  n = await nut();
  kiem('đổi sang bảng cũ → hai nút xuất trỏ theo bảng vừa chọn; hết nhắc giá tạm',
    n.excel.endsWith('ten=DG-2026-05-01') && n.in_ === '/banggia?ten=DG-2026-05-01' && !(await p.$('#bg .sx-warn-text'))
    && gon(await p.textContent('#bg .sx-bg-tom')) === 'DG-2026-05-01 · hiệu lực từ 01/05/2026 · 380 dòng giá', JSON.stringify(n));
  const tran = await p.evaluate(() => document.documentElement.scrollWidth - window.innerWidth);
  kiem('màn điện thoại 360px: không tràn ngang', tran <= 0, String(tran));
  if (process.env.SX_SHOT) await p.screenshot({ path: join(process.env.SX_SHOT, 'the-bang-gia.png'), fullPage: true });
  await p.click('#bg .sx-lich-nut');
  kiem('gập lại: thân thẻ trống', gon(await p.textContent('#bg .sx-lich-than')) === '');

  console.log('\n-- chưa có bảng / lỗi máy chủ --');
  await p.goto(`${GOCURL}/trong`);
  await p.waitForFunction(() => window.SAN_SANG);
  await p.click('#bg .sx-lich-nut');
  await p.waitForSelector('#bg .sx-muted:not(:empty)');
  kiem('chưa có bảng nào: nói rõ lập ở đâu, không có nút xuất', gon(await p.textContent('#bg .sx-lich-than')).includes('Chưa có bảng đơn giá khoán nào')
    && !(await p.$('#sx-bg-excel')));
  await p.goto(`${GOCURL}/loi`);
  await p.waitForFunction(() => window.SAN_SANG);
  await p.click('#bg .sx-lich-nut');
  await p.waitForSelector('#bg .sx-error-box');
  kiem('máy chủ báo lỗi (không quyền) → hiện lỗi, không đứng "Đang tải…"',
    gon(await p.textContent('#bg .sx-error-box')) === 'Bạn không có quyền xem bảng đơn giá khoán.' && !(await p.$('#sx-bg-excel')));
} catch (e) {
  hong += 1;
  console.log(`  HỎNG kịch bản dừng giữa chừng: ${e.message.split('\n')[0]}`);
} finally {
  await b.close();
  srv.close();
}
kiem('không lỗi JS trên trang', loi.length === 0, loi.join(' | '));
console.log(hong ? `BANGGIA-JS-HỎNG (${hong})` : 'BANGGIA-JS-OK');
process.exit(hong ? 1 : 0);
