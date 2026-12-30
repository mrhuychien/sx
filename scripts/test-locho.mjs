// D261 — thẻ "Bán thiếu — lô chờ" (sx.api.lo_cho), Chromium thật + CSS thật.
//
// Luật của máy chủ đã chốt ở test-locho.py. Ở đây bắt các kiểu hỏng im lặng của THẺ:
//   · mở cửa sổ xem trước đã trừ luôn; bấm một lần là trừ (không qua hai bước xác nhận);
//   · gửi sai mã / kho (trừ nợ của mã khác, kho khác); nút trừ bấm được khi kho chưa có lô nào;
//   · máy chủ trả lỗi (đã quay lui) mà thẻ báo "đã trừ"; trừ xong không vẽ lại danh sách nợ;
//   · tên khách / mã lô lạ chèn HTML; điện thoại 360px phải kéo ngang.
// Máy chủ ở đây là bản GIẢ theo đúng bộ ô của danh_sach / xem_tra / tra.
// Chạy: node scripts/test-locho.mjs   (verify.sh gọi sẵn). SX_SHOT=<thư mục> để chụp ảnh.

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
  console.log('LOCHO-JS-OK');
  process.exit(0);
}

const PUB = join(GOC, 'sx/public/sx');
const TRANG = `<!doctype html><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<link rel="stylesheet" href="/assets/sx/sx/shell.css">
<body><div class="sx-app"><div class="sx-view"><div id="lc"></div></div></div>
<script type="module">
import * as LC from '/assets/sx/sx/cards/locho.js';
window.CALLS = [];
window.HONG = {};
const A = 'sx.api.lo_cho.';
// Máy chủ giả CÓ TRẠNG THÁI: D.no = nợ theo (mã, kho); D.lo[mã|kho] = lô bán được, mới nhất trước.
const call = async (m, a) => {
  window.CALLS.push([m, a || null]);
  const D = window.DL;
  if (window.HONG[m]) { window.HONG[m] -= 1; throw new Error('Máy chủ đang bận (lỗi thử).'); }
  const k = a ? a.item + '|' + a.kho : '';
  const keHoach = () => {
    const g = D.no.find((x) => x.item === a.item && x.kho === a.kho);
    let con = g ? g.con : 0;
    const phan = [];
    for (const l of D.lo[k] || []) {
      if (con <= 0) break;
      const s = Math.min(l.so, con);
      phan.push({ lo: l.lo, so: s, hsd: l.hsd });
      con -= s;
    }
    return { no: g ? g.con : 0, phan, thieu: con };
  };
  if (m === A + 'danh_sach') {
    return { bat: D.bat, no: structuredClone(D.no.filter((g) => g.con > 0)), da_tra: structuredClone(D.da_tra) };
  }
  if (m === A + 'xem_tra') { const x = keHoach(); return { item: a.item, kho: a.kho, ...x }; }
  if (m === A + 'tra') {
    if (window.LOI_TRA) return { xong: 0, phieu: [], loi: 'Valuation Rate for the Item is required (lỗi thử)' };
    const x = keHoach();
    const g = D.no.find((y) => y.item === a.item && y.kho === a.kho);
    const tong = x.phan.reduce((s, p) => s + p.so, 0);
    g.con -= tong;
    const phieu = x.phan.map((p, i) => 'MAT-STE-2026-0090' + i);
    x.phan.forEach((p, i) => D.da_tra.unshift({ phieu: phieu[i], ngay: '2026-12-21', item: a.item, ten: g.ten,
      dvt: g.dvt, kho: a.kho, lo: p.lo, hsd: p.hsd, so: p.so, loai: 'Sales Invoice', chung_tu: 'ACC-SINV-2026-00007',
      nguon: 'tay', nguon_ten: 'ql@x' }));
    return { xong: tong, phieu, loi: null };
  }
  return {};
};
window.ve = async () => {
  const cu = document.getElementById('lc');
  const c = document.createElement('div');
  c.id = 'lc';
  cu.replaceWith(c);
  await LC.render({ container: c, call });
};
window.SAN_SANG = true;
</script>`;

const DL = () => ({
  bat: true,
  no: [
    { item: 'TP-SEN', kho: 'Thành phẩm - HGC', con: 10, cu_nhat: '2026-12-15 08:00:00', so_ngay: 6, co: 12,
      ten: 'Bánh đậu xanh sen', dvt: 'Hộp', chung_tu: [
        { loai: 'Sales Invoice', ten: 'ACC-SINV-2026-00007', nhap: 'MAT-STE-2026-00011', luc: '2026-12-15 07:59:59',
          con: 4, khach: 'Đại lý <b id="chen">Hà</b>' },
        { loai: 'Delivery Note', ten: 'MAT-DN-2026-00003', nhap: 'MAT-STE-2026-00012', luc: '2026-12-19 08:00:00',
          con: 6, khach: '' }] },
    { item: 'TP-CU', kho: 'CH Ba', con: 2, cu_nhat: '2026-12-21 08:00:00', so_ngay: 0, co: 0, ten: 'Bánh cũ',
      dvt: 'Hộp', chung_tu: [{ loai: 'Sales Invoice', ten: 'ACC-SINV-2026-00009', nhap: 'MAT-STE-2026-00013',
        luc: '2026-12-21 08:00:00', con: 2, khach: 'Khách lẻ' }] },
  ],
  lo: {
    'TP-SEN|Thành phẩm - HGC': [{ lo: 'SEN-HSD010827', so: 4, hsd: '2027-08-01' },
      { lo: 'SEN-"><i id="chen2">x</i>', so: 5, hsd: '2027-07-01' }, { lo: 'SEN-HSD010627', so: 3, hsd: '2027-06-01' }],
  },
  da_tra: [],
});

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
const nap = async (dl, hongDs = 0) => {
  await p.evaluate(async ([d, h]) => {
    document.querySelectorAll('.sx-modal-overlay, .sx-toast').forEach((n) => n.remove());
    window.DL = d; window.CALLS = []; window.HONG = h ? { 'sx.api.lo_cho.danh_sach': 1 } : {}; window.LOI_TRA = false;
    await window.ve();
  }, [dl, hongDs]);
  await ngu(50);
};
const goi = (m) => p.evaluate((x) => window.CALLS.filter(([y]) => y === `sx.api.lo_cho.${x}`), m);
const soGoi = async (m) => (await goi(m)).length;
const hop = () => p.locator('.sx-modal-overlay').last();
const soHop = () => p.locator('.sx-modal-overlay').count();
const toast = async () => {
  await p.waitForSelector('.sx-toast', { timeout: 5000 });
  const t = await p.$$eval('.sx-toast', (ds) => ds.map((d) => `${d.classList.contains('sx-toast-err') ? 'LỖI: ' : ''}${d.textContent.trim()}`).join(' | '));
  await p.evaluate(() => document.querySelectorAll('.sx-toast').forEach((n) => n.remove()));
  return t;
};
const tran = () => p.evaluate(() => document.documentElement.scrollWidth - window.innerWidth);

try {
  console.log('-- thẻ: gập, danh sách nợ --');
  await nap(DL(), 1);
  kiem('không có quyền / máy chủ lỗi lúc mở: thẻ ẩn, không vỡ màn',
    (await p.evaluate(() => document.getElementById('lc').style.display)) === 'none');
  const rong = DL();
  rong.no = [];
  await nap(rong);
  await p.waitForSelector('#lc summary.sx-no-tom');
  kiem('không nợ: thẻ GẬP, tiêu đề không nhắc gì; chỉ hỏi danh sách',
    !(await p.evaluate(() => document.querySelector('#lc details').open))
    && gon(await p.textContent('#lc summary')) === 'Bán thiếu — lô chờ'
    && JSON.stringify((await p.evaluate(() => window.CALLS)).map(([m]) => m)) === '["sx.api.lo_cho.danh_sach"]');
  await p.click('#lc summary.sx-no-tom');
  kiem('… mở ra: "Không có nợ lô chờ nào", không có nút trừ', gon(await p.innerText('#lc-rong')) === 'Không có nợ lô chờ nào.'
    && (await p.locator('.sx-lc-tra').count()) === 0 && (await p.locator('#lc-tat').count()) === 0);
  rong.bat = false;
  await nap(rong);
  kiem('đang tắt ở SX Settings: dòng gập nhắc "đang TẮT", mở ra có ô giải thích',
    gon(await p.textContent('#lc summary')) === 'Bán thiếu — lô chờđang TẮT'
    && gon(await p.textContent('#lc-tat')).startsWith('Đang TẮT ở SX Settings'));

  await nap(DL());
  kiem('có nợ: dòng gập nhắc số mã nợ, số mã trừ được ngay, cũ nhất bao lâu',
    gon(await p.textContent('#lc summary')) === 'Bán thiếu — lô chờ2 mã đang nợ · 1 mã trừ được ngay · cũ nhất 6 ngày',
    gon(await p.textContent('#lc summary')));
  await p.click('#lc summary.sx-no-tom');
  const rows = await p.$$eval('#lc-no .sx-lc-no', (ds) => ds.map((d) => d.innerText.replace(/\s+/g, ' ').trim()));
  kiem('mỗi mã một dòng: tên, mã, kho, nợ, tuổi; từng chứng từ đã giao trước (loại, số, khách, ngày, còn); kho đang có',
    rows.length === 2 && rows[0].startsWith('Bánh đậu xanh sen TP-SEN kho Thành phẩm - HGC · nợ 10 Hộp · cũ nhất 6 ngày')
    && rows[0].includes('• Hoá đơn ACC-SINV-2026-00007 · Đại lý <b id="chen">Hà</b> · 15/12/2026 · còn 4 Hộp')
    && rows[0].includes('• Phiếu giao MAT-DN-2026-00003 · 19/12/2026 · còn 6 Hộp')
    && rows[0].includes('kho đang có 12 Hộp bán được để trừ') && rows[1].includes('từ hôm nay'), rows);
  kiem('tên khách chứa HTML: hiện nguyên chữ', (await p.locator('#chen').count()) === 0);
  kiem('link chứng từ mở Desk đúng loại, tab mới',
    (await p.locator('#lc-no a').nth(0).getAttribute('href')) === '/app/sales-invoice/ACC-SINV-2026-00007'
    && (await p.locator('#lc-no a').nth(1).getAttribute('href')) === '/app/delivery-note/MAT-DN-2026-00003'
    && (await p.locator('#lc-no a').nth(0).getAttribute('target')) === '_blank');
  kiem('kho chưa có lô bán được: nút trừ TẮT + nói chờ nhập kho',
    !(await p.locator('.sx-lc-tra').nth(1).isEnabled()) && (await p.locator('.sx-lc-tra').nth(0).isEnabled())
    && rows[1].includes('kho chưa có lô nào bán được — chờ nhập kho'));
  kiem('chưa trừ lần nào: không có mục "Đã trừ gần đây"', (await p.locator('#lc-da').count()) === 0);
  kiem('thẻ vừa màn 360px', (await tran()) <= 0, String(await tran()));
  await chup('locho-1-danh-sach');

  console.log('\n-- trừ tay: xem trước + hai bước --');
  await p.locator('.sx-lc-tra').nth(0).click();
  await hop().locator('#lc-ok').waitFor();
  kiem('mở cửa sổ: chỉ gọi XEM TRƯỚC đúng mã + kho, chưa trừ',
    JSON.stringify((await goi('xem_tra'))[0][1]) === JSON.stringify({ item: 'TP-SEN', kho: 'Thành phẩm - HGC' })
    && (await soGoi('tra')) === 0);
  const t = gon(await hop().textContent());
  kiem('xem trước: nợ 10, lô mới nhất trước kèm HSD và số; mã lô chứa HTML để nguyên chữ',
    t.includes('Nợ Bánh đậu xanh sen ở kho Thành phẩm - HGC: 10 Hộp') && t.includes('Sẽ trừ')
    && t.includes('lô SEN-HSD010827 (HSD 01/08/2027) 4 Hộp') && t.includes('lô SEN-"><i id="chen2">x</i> (HSD 01/07/2027) 5 Hộp')
    && t.includes('lô SEN-HSD010627 (HSD 01/06/2027) 1 Hộp') && (await p.locator('#chen2').count()) === 0
    && (await hop().locator('#lc-thieu').count()) === 0, t);
  kiem('nút ghi rõ trừ bao nhiêu', gon(await hop().locator('#lc-ok').innerText()) === 'TRỪ 10 Hộp');
  kiem('cửa sổ vừa màn 360px', (await tran()) <= 0, String(await tran()));
  await chup('locho-2-xem-truoc');
  await hop().locator('#lc-ok').click();
  kiem('bấm TRỪ: chưa trừ — hộp xác nhận kể lô / số / kho',
    (await soHop()) === 2 && (await soGoi('tra')) === 0
    && (await hop().locator('.sx-modal-msg').innerText()).includes('Xuất 4 Hộp lô SEN-HSD010827, 5 Hộp lô')
    && (await hop().locator('.sx-modal-msg').innerText()).includes('ở kho Thành phẩm - HGC')
    && (await hop().locator('.sx-modal-msg').innerText()).includes('Số lô sẽ bớt đúng phần này'));
  await hop().locator('.sx-btn-warn').click();
  kiem('bước 1 xong vẫn chưa trừ', (await soGoi('tra')) === 0);
  await hop().locator('.sx-btn-ghost').click();
  await p.waitForFunction(() => document.querySelectorAll('.sx-modal-overlay').length === 1);
  kiem('Quay lại: không trừ gì, cửa sổ xem trước còn nguyên', (await soGoi('tra')) === 0
    && (await hop().locator('#lc-ok').count()) === 1);

  await p.evaluate(() => { window.LOI_TRA = true; });
  await hop().locator('#lc-ok').click();
  await hop().locator('.sx-btn-warn').click();
  await hop().locator('.sx-btn-danger').click();
  const bl = await toast();
  await p.waitForFunction(() => document.querySelectorAll('.sx-modal-overlay').length === 1);
  kiem('máy chủ báo lỗi (đã quay lui): toast LỖI + ô lỗi, KHÔNG báo đã trừ, nút TRỪ còn, không tải lại danh sách',
    bl === 'LỖI: Valuation Rate for the Item is required (lỗi thử)'
    && gon(await hop().locator('#lc-loi').innerText()).startsWith('LỖI — đã quay lui, không ghi gì: Valuation Rate')
    && (await hop().locator('#lc-xong').count()) === 0 && (await hop().locator('#lc-ok').count()) === 1
    && (await soGoi('danh_sach')) === 1, bl);
  await p.evaluate(() => { window.LOI_TRA = false; window.HONG['sx.api.lo_cho.tra'] = 1; });
  await hop().locator('#lc-ok').click();
  await hop().locator('.sx-btn-warn').click();
  await hop().locator('.sx-btn-danger').click();
  const bm = await toast();
  kiem('lỗi mạng: toast lỗi, hộp xác nhận còn, nút bật lại để bấm tiếp',
    bm === 'LỖI: Máy chủ đang bận (lỗi thử).' && (await soHop()) === 2 && (await hop().locator('.sx-btn-danger').isEnabled()), bm);
  await hop().locator('.sx-btn-danger').click();
  const bo = await toast();
  await p.waitForFunction(() => document.querySelectorAll('.sx-modal-overlay').length === 1);
  kiem('xác nhận đủ hai bước: gọi tra đúng mã + kho; báo đã trừ',
    JSON.stringify((await goi('tra')).map(([, a]) => a).at(-1)) === JSON.stringify({ item: 'TP-SEN', kho: 'Thành phẩm - HGC' })
    && bo === 'Đã trừ 10 Hộp nợ lô chờ Bánh đậu xanh sen.', bo);
  kiem('cửa sổ: ô "Đã trừ" kèm số phiếu (link Desk), hết nút TRỪ',
    gon(await hop().locator('#lc-xong').innerText()).startsWith('Đã trừ 10 Hộp — phiếu xuất trả nợ: MAT-STE-2026-00900')
    && (await hop().locator('#lc-xong a').first().getAttribute('href')) === '/app/stock-entry/MAT-STE-2026-00900'
    && (await hop().locator('#lc-ok').count()) === 0 && gon(await hop().textContent()).includes('Đã tính'));
  await p.waitForFunction(() => document.querySelectorAll('#lc-no .sx-lc-no').length === 1);
  kiem('thẻ tải lại, MỞ sẵn: hết mã vừa trừ, nhắc còn 1 mã nợ',
    (await soGoi('danh_sach')) === 2 && (await p.evaluate(() => document.querySelector('#lc details').open))
    && gon(await p.textContent('#lc summary')) === 'Bán thiếu — lô chờ1 mã đang nợ · cũ nhất 0 ngày'
      .replace('cũ nhất 0 ngày', 'từ hôm nay'), gon(await p.textContent('#lc summary')));
  await hop().locator('#lc-dong').click();
  kiem('Đóng đóng cửa sổ', (await soHop()) === 0);
  await p.click('#lc details.sx-lc-da summary');
  const da = await p.$$eval('#lc-da .sx-vh-row', (ds) => ds.map((d) => d.innerText.replace(/\s+/g, ' ').trim()));
  kiem('"Đã trừ gần đây": từng lô, HSD, phiếu, chứng từ bán, trừ tay ai bấm',
    da.length === 3 && da[0].startsWith('Bánh đậu xanh sen — 1 Hộp lô SEN-HSD010627 (HSD 01/06/2027)')
    && da[0].includes('21/12/2026 · MAT-STE-2026-00902 · cho Hoá đơn ACC-SINV-2026-00007 · trừ tay (ql@x)'), da);
  kiem('"Đã trừ gần đây": số phiếu và chứng từ bán là link Desk',
    (await p.locator('#lc-da .sx-vh-row').first().locator('a').nth(0).getAttribute('href')) === '/app/stock-entry/MAT-STE-2026-00902'
    && (await p.locator('#lc-da .sx-vh-row').first().locator('a').nth(1).getAttribute('href')) === '/app/sales-invoice/ACC-SINV-2026-00007');
  kiem('mã lô chứa HTML trong "Đã trừ gần đây": hiện nguyên chữ', (await p.locator('#chen2').count()) === 0
    && da[1].includes('lô SEN-"><i id="chen2">x</i>'), da);
  kiem('thẻ sau khi trừ vẫn vừa 360px', (await tran()) <= 0, String(await tran()));
  await chup('locho-3-da-tru');

  console.log('\n-- các ca khác --');
  const thieu = DL();
  thieu.lo['TP-SEN|Thành phẩm - HGC'] = [{ lo: 'SEN-HSD010827', so: 4, hsd: null }];
  await nap(thieu);
  await p.click('#lc summary.sx-no-tom');
  await p.locator('.sx-lc-tra').nth(0).click();
  await hop().locator('#lc-ok').waitFor();
  kiem('kho có ít hơn nợ: trừ phần có (4), báo còn thiếu 6 để nợ; lô không HSD thì không ghi HSD',
    gon(await hop().locator('#lc-thieu').innerText()).startsWith('Còn thiếu 6 Hộp')
    && gon(await hop().locator('#lc-ok').innerText()) === 'TRỪ 4 Hộp'
    && gon(await hop().textContent()).includes('lô SEN-HSD010827 4 Hộp'));
  await hop().locator('#lc-dong').click();
  thieu.lo['TP-SEN|Thành phẩm - HGC'] = [];
  await nap(thieu);
  await p.click('#lc summary.sx-no-tom');
  await p.locator('.sx-lc-tra').nth(0).click();
  await hop().locator('#lc-khong').waitFor();
  kiem('lô vừa bán hết giữa lúc mở thẻ và lúc xem: nói không có lô, không có nút TRỪ',
    (await hop().locator('#lc-ok').count()) === 0);
  await hop().locator('#lc-dong').click();
  await p.evaluate(() => { window.HONG['sx.api.lo_cho.xem_tra'] = 1; });
  await p.locator('.sx-lc-tra').nth(0).click();
  await hop().locator('#lc-loi').waitFor();
  kiem('máy chủ lỗi lúc xem trước: ô lỗi trong cửa sổ, không có nút', gon(await hop().locator('#lc-loi').innerText())
    .includes('Máy chủ đang bận') && (await hop().locator('#lc-ok').count()) === 0);
  kiem('các ca khác chỉ xem: không gọi tra lần nào', (await soGoi('tra')) === 0);

  console.log('\n-- D270: nợ của phiếu chuyển kho --');
  await nap({ bat: true, da_tra: [], lo: {}, no: [
    { item: 'TP-CK', kho: 'Thành phẩm - HGC', con: 70, cu_nhat: '2026-12-20 08:00:00', so_ngay: 1, co: 0, ten: 'Bánh chuyển',
      dvt: 'Hộp', chung_tu: [{ loai: 'Stock Entry', ten: 'MAT-STE-2026-00088', nhap: 'MAT-STE-2026-00089',
        luc: '2026-12-20 08:00:00', con: 70, khach: '', den: 'CH <i id="chen3">Ba</i>' }] },
  ] });
  await p.click('#lc summary');
  const ck = gon(await p.innerText('#lc-no .sx-vh-row'));
  kiem('ghi rõ phiếu chuyển kho, sang kho nào; tên kho lạ không chèn được HTML', ck.includes(
    'Phiếu chuyển kho MAT-STE-2026-00088 sang CH <i id="chen3">Ba</i> · 20/12/2026 · còn 70 Hộp') && !(await p.$('#chen3')), ck);
  kiem('… bấm mở đúng phiếu kho; không kéo ngang', (await p.getAttribute('#lc-no a', 'href')) === '/app/stock-entry/MAT-STE-2026-00088'
    && (await tran()) <= 0);

} catch (e) {
  hong += 1;
  console.log(`  HỎNG bài test dừng giữa chừng — ${e.stack || e}`);
}

await b.close();
srv.close();
// confirm2Step (dùng chung) ném lại lỗi của máy chủ sau khi thẻ đã báo toast — đúng MỘT lỗi thử ở ca "lỗi mạng".
const la = loi.filter((l) => !l.includes('lỗi thử'));
kiem('không lỗi JavaScript nào ngoài đúng một lỗi thử của máy chủ giả', !la.length && loi.length - la.length === 1, loi.join(' | '));
console.log(hong ? `LOCHO-JS: ${hong} HỎNG` : 'LOCHO-JS-OK');
process.exit(hong ? 1 : 0);
