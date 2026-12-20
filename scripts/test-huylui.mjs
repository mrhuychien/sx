// D260 — thẻ "Huỷ hoá đơn bị kiểm kê khoá" (nút web cho sx.api.huy_lui), Chromium thật + CSS thật.
//
// Vì sao phải có bài này (luật của máy chủ đã chốt ở test-huylui.py): hai nút của thẻ HUỶ chứng từ và GHI lại
// phiếu kiểm kê — hỏng im lặng theo hướng
//   · mở cửa sổ xem trước đã gọi luôn lệnh làm; bấm một lần là làm luôn (không qua hai bước xác nhận);
//   · máy chủ trả lỗi (đã quay lui) mà thẻ báo "đã huỷ", hoặc nuốt lỗi; làm xong không vẽ lại danh sách chờ khoá —
//     người bấm quên bước KHOÁ LẠI, phiếu kiểm kê nằm huỷ mãi;
//   · gửi sai loại chứng từ (phiếu giao hàng thành hoá đơn bán), link Desk sai loại;
//   · tên khách / mã lô lạ chèn HTML; điện thoại 360px phải kéo ngang.
// Máy chủ ở đây là bản GIẢ theo đúng bộ ô của sx.api.huy_lui.xem / lam_mo / lam_khoa / danh_sach / tim.
// Chạy: node scripts/test-huylui.mjs   (verify.sh gọi sẵn). SX_SHOT=<thư mục> để chụp ảnh.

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
  console.log('HUYLUI-JS-OK');
  process.exit(0);
}

const PUB = join(GOC, 'sx/public/sx');
const TRANG = `<!doctype html><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<link rel="stylesheet" href="/assets/sx/sx/shell.css">
<body><div class="sx-app"><div class="sx-view"><div id="hl"></div></div></div>
<script type="module">
import * as HL from '/assets/sx/sx/cards/huylui.js';
window.CALLS = [];
window.HONG = {};
const A = 'sx.api.huy_lui.';
const KHO = 'Thành phẩm - HGC';
const dong = (lo) => ({ item: 'TLT', kho: KHO, lo, dem: 100, cu: 60, gia: 50000 });
// Máy chủ giả CÓ TRẠNG THÁI: buoc[hd] = 'mo' (chưa làm) → 'khoa' (đã huỷ, chờ khoá lại) → 'xong'.
function moKq(D, loai, hd, chay) {
  const x = D.hd[hd];
  return { buoc: 'mo', chay, loai, hoa_don: hd, chan: x.chan ? [x.chan] : [], loi: null, ngay: '2026-12-05',
    khach: x.khach, dong_hd: [{ item: 'TLT', kho: KHO, lo: x.lo, so: 40, luc: '2026-12-05 09:00:00' }],
    kiem_ke: [{ ten: 'MAT-RECO-2026-00038', luc: '2026-12-10 17:00:00.250000', dong: [dong(x.lo), dong('TLT-KHAC')],
      nhap_luc: '2026-12-10 17:00:01', nhap: x.khongNhap ? [] : [dong(x.lo)],
      ...(chay ? { phieu_nhap: 'MAT-STE-2026-00099' } : {}) }], xong: false };
}
function khoaKq(D, loai, hd, chay) {
  const xong = D.buoc[hd] === 'xong';
  return { buoc: 'khoa', chay, loai, hoa_don: hd, chan: D.chanKhoa ? [D.chanKhoa] : [], loi: null,
    hd_moi: structuredClone(D.hdMoi), xong: false,
    kiem_ke: [{ ten: 'MAT-RECO-2026-00038', posting_date: '2026-12-10', posting_time: '17:00:00.250000',
      dong: Array.from({ length: D.soDong || 2 }, (_, i) => dong(i ? \`TLT-\${i}\` : D.hd[hd].lo)),
      phieu_nhap: 'MAT-STE-2026-00099', da_lap: xong ? 'MAT-RECO-2026-00038-1' : null, trang_thai: xong ? 2 : 2,
      nhap_con: !xong, viec: !xong }] };
}
const call = async (m, a) => {
  window.CALLS.push([m, a || null]);
  const D = window.DL;
  if (window.HONG[m]) { window.HONG[m] -= 1; throw new Error('Máy chủ đang bận (lỗi thử).'); }
  if (m === A + 'danh_sach') {
    return { cho_khoa: Object.keys(D.buoc).filter((h) => D.buoc[h] === 'khoa').map((h) => ({ loai: D.hd[h].loai,
      hoa_don: h, luc: '2026-12-20 10:00', khach: D.hd[h].khach, kiem_ke: ['MAT-RECO-2026-00038'],
      hd_moi: structuredClone(D.hdMoi), loi: D.loiDs || null })) };
  }
  if (m === A + 'tim') {
    const q = a.q.toLowerCase();
    return { ds: Object.keys(D.hd).filter((h) => D.hd[h].loai === a.loai && D.buoc[h] === 'mo'
      && (h.toLowerCase().includes(q) || D.hd[h].khach.toLowerCase().includes(q)))
      .map((h) => ({ hoa_don: h, ngay: '2026-12-05', khach: D.hd[h].khach, tong: 1234567 })) };
  }
  if (m === A + 'xem') {
    return D.buoc[a.hoa_don] === 'mo' ? moKq(D, a.loai, a.hoa_don, 0) : khoaKq(D, a.loai, a.hoa_don, 0);
  }
  if (m === A + 'lam_mo') {
    const k = moKq(D, a.loai, a.hoa_don, 1);
    if (window.LOI_MO) { delete k.kiem_ke[0].phieu_nhap; k.loi = 'Batch TLT-1 âm -40 (lỗi thử của ERPNext)'; return k; }
    D.buoc[a.hoa_don] = 'khoa';
    k.xong = true;
    return k;
  }
  if (m === A + 'lam_khoa') {
    const k = khoaKq(D, a.loai, a.hoa_don, 1);
    D.buoc[a.hoa_don] = 'xong';
    k.kiem_ke[0].lap_lai = 'MAT-RECO-2026-00038-1';
    k.xong = true;
    return k;
  }
  return {};
};
window.ve = async () => {
  const cu = document.getElementById('hl');
  const c = document.createElement('div');
  c.id = 'hl';
  cu.replaceWith(c);
  await HL.render({ container: c, call });
};
window.SAN_SANG = true;
</script>`;

const HD = 'ACC-SINV-2026-00123';
const DL = () => ({
  hd: {
    [HD]: { loai: 'Sales Invoice', khach: 'KH <b id="chen">Bán</b> Lẻ', lo: 'TLT-HSD180927' },
    'ACC-SINV-2026-00124': { loai: 'Sales Invoice', khach: 'KH Bán Lẻ', lo: 'TLT-"><i id="chen2">x</i>' },
    'HD-CHAN': { loai: 'Sales Invoice', khach: 'Khách chặn', lo: 'TLT-1', chan: 'Có số serial — làm tay.' },
    'DN-0007': { loai: 'Delivery Note', khach: 'Đại lý Hải', lo: 'TLT-2', khongNhap: true },
  },
  buoc: { [HD]: 'mo', 'ACC-SINV-2026-00124': 'mo', 'HD-CHAN': 'mo', 'DN-0007': 'mo' },
  hdMoi: [],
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
    window.DL = d; window.CALLS = []; window.HONG = h ? { 'sx.api.huy_lui.danh_sach': 1 } : {}; window.LOI_MO = false;
    await window.ve();
  }, [dl, hongDs]);
  await ngu(50);
};
const goi = (m) => p.evaluate((x) => window.CALLS.filter(([y]) => y === `sx.api.huy_lui.${x}`), m);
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
const lamGi = async () => (await soGoi('lam_mo')) + (await soGoi('lam_khoa'));

try {
  console.log('-- thẻ: gập, tìm --');
  await nap(DL(), 1);
  kiem('không có quyền / máy chủ lỗi lúc mở: thẻ ẩn, không vỡ màn',
    (await p.evaluate(() => document.getElementById('hl').style.display)) === 'none');
  await nap(DL());
  await p.waitForSelector('#hl summary.sx-no-tom');
  kiem('chưa có hoá đơn chờ khoá: thẻ GẬP, tiêu đề đúng, không nhắc gì, chưa hỏi máy chủ gì ngoài danh sách',
    !(await p.evaluate(() => document.querySelector('#hl details').open))
    && gon(await p.textContent('#hl summary')) === 'Huỷ hoá đơn bị kiểm kê khoá'
    && JSON.stringify((await p.evaluate(() => window.CALLS)).map(([m]) => m)) === '["sx.api.huy_lui.danh_sach"]');
  await p.click('#hl summary.sx-no-tom');
  kiem('không có danh sách chờ khoá khi chưa có hoá đơn nào', (await p.locator('#hl-cho').count()) === 0);
  await p.fill('#hl-q', '0');
  await p.click('#hl-tim');
  kiem('tìm dưới 2 ký tự: báo, không hỏi máy chủ', (await toast()).startsWith('LỖI: Gõ ít nhất 2 ký tự')
    && (await soGoi('tim')) === 0);
  await p.fill('#hl-q', '  2026-001 ');
  await p.press('#hl-q', 'Enter');
  await p.waitForSelector('#hl-kq .sx-vh-row');
  const kq = await p.$$eval('#hl-kq .sx-vh-row', (ds) => ds.map((d) => [d.querySelector('.sx-vh-name').textContent,
    d.querySelector('.sx-vh-meta').textContent.replace(/\s+/g, ' ').trim()]));
  kiem('Enter cũng tìm; gửi chữ đã cắt khoảng trắng + loại Hoá đơn bán; ra 2 hoá đơn kèm ngày, khách (chữ HTML để nguyên), tổng tiền',
    JSON.stringify((await goi('tim'))[0][1]) === JSON.stringify({ q: '2026-001', loai: 'Sales Invoice' })
    && kq.length === 2 && kq[0][0] === HD && kq[1][0] === 'ACC-SINV-2026-00124' && kq[0][1] === '05/12/2026 · KH <b id="chen">Bán</b> Lẻ · 1.234.567 đ', kq);
  kiem('tên khách chứa HTML: hiện nguyên chữ, không thành thẻ', (await p.locator('#chen').count()) === 0);
  await p.fill('#hl-q', 'không có');
  await p.click('#hl-tim');
  await p.waitForSelector('#hl-kq-rong');
  kiem('không khớp: nói rõ không thấy', gon(await p.innerText('#hl-kq-rong')).startsWith('Không thấy chứng từ'));
  kiem('thẻ vừa màn 360px', (await tran()) <= 0, String(await tran()));

  console.log('\n-- bước 1: xem trước + HUỶ HOÁ ĐƠN --');
  await p.fill('#hl-q', '00123');
  await p.click('#hl-tim');
  await p.waitForSelector('#hl-kq .sx-hl-xem');
  await p.click('#hl-kq .sx-hl-xem');
  await hop().locator('#hl-mo-ok').waitFor();
  kiem('mở cửa sổ: chỉ gọi XEM TRƯỚC đúng hoá đơn + loại, chưa làm gì',
    JSON.stringify((await goi('xem'))[0][1]) === JSON.stringify({ hoa_don: HD, loai: 'Sales Invoice' })
    && (await lamGi()) === 0);
  const tx = gon(await hop().textContent());
  kiem('xem trước kể lô trên hoá đơn, phiếu kiểm kê sẽ huỷ, số nhập tạm (đếm 100 − sổ 60 = +40) và giờ nhập tạm',
    tx.includes('TLT lô TLT-HSD180927 · Thành phẩm - HGC') && tx.includes('Phiếu kiểm kê sẽ huỷ (mới nhất trước) — 1')
    && tx.includes('lúc 10/12/2026 17:00:00 · 2 dòng')
    && tx.includes('nhập tạm lúc 10/12/2026 17:00:01: TLT lô TLT-HSD180927 · Thành phẩm - HGC +40'), tx);
  kiem('nút ghi rõ huỷ hoá đơn nào; link Desk đúng loại', gon(await hop().locator('#hl-mo-ok').innerText()) === `HUỶ ${HD}`
    && (await hop().locator('a').first().getAttribute('href')) === `/app/sales-invoice/${HD}`);
  kiem('cửa sổ vừa màn 360px', (await tran()) <= 0, String(await tran()));
  await chup('huylui-1-xem-truoc');
  await hop().locator('#hl-mo-ok').click();
  kiem('bấm HUỶ: chưa làm — hộp xác nhận nói rõ phải KHOÁ LẠI và đừng bán lô',
    (await soHop()) === 2 && (await lamGi()) === 0
    && (await hop().locator('.sx-modal-msg').innerText()).includes('bấm KHOÁ LẠI ngay'));
  await hop().locator('.sx-btn-warn').click();
  kiem('bước 1 xong vẫn chưa làm', (await lamGi()) === 0);
  await hop().locator('.sx-btn-ghost').click();
  await p.waitForFunction(() => document.querySelectorAll('.sx-modal-overlay').length === 1);
  kiem('Quay lại: không làm gì, cửa sổ xem trước còn nguyên', (await lamGi()) === 0
    && (await hop().locator('#hl-mo-ok').count()) === 1);
  await p.evaluate(() => { window.LOI_MO = true; });
  await hop().locator('#hl-mo-ok').click();
  await hop().locator('.sx-btn-warn').click();
  await hop().locator('.sx-btn-danger').click();
  const baoLoi = await toast();
  await p.waitForFunction(() => document.querySelectorAll('.sx-modal-overlay').length === 1);
  kiem('máy chủ báo lỗi (đã quay lui): toast LỖI + ô lỗi trong cửa sổ, KHÔNG báo đã huỷ, nút HUỶ còn để bấm lại',
    baoLoi === 'LỖI: Batch TLT-1 âm -40 (lỗi thử của ERPNext)'
    && gon(await hop().locator('#hl-loi').innerText()) === 'LỖI — đã quay lui, không ghi gì: Batch TLT-1 âm -40 (lỗi thử của ERPNext)'
    && (await hop().locator('#hl-mo-xong').count()) === 0 && (await hop().locator('#hl-mo-ok').count()) === 1, baoLoi);
  kiem('lỗi không làm thẻ tải lại danh sách như đã xong', (await soGoi('danh_sach')) === 1);
  await p.evaluate(() => { window.LOI_MO = false; });
  await hop().locator('#hl-mo-ok').click();
  await hop().locator('.sx-btn-warn').click();
  await hop().locator('.sx-btn-danger').click();
  const bao = await toast();
  await p.waitForFunction(() => document.querySelectorAll('.sx-modal-overlay').length === 1);
  kiem('xác nhận đủ hai bước: gọi lam_mo đúng hoá đơn + loại; báo đã huỷ, nhắc KHOÁ LẠI',
    JSON.stringify((await goi('lam_mo')).map(([, a]) => a)) === JSON.stringify([{ hoa_don: HD, loai: 'Sales Invoice' },
      { hoa_don: HD, loai: 'Sales Invoice' }]) && bao === `Đã huỷ ${HD} — làm lại hoá đơn rồi bấm KHOÁ LẠI.`, bao);
  const xong = gon(await hop().locator('#hl-mo-xong').innerText());
  kiem('cửa sổ đổi sang "Đã huỷ" + 2 bước tiếp (Amend trên Desk, KHOÁ LẠI) + đừng bán lô; hết nút HUỶ; có số phiếu nhập tạm',
    xong.startsWith(`Đã huỷ ${HD}. Bước tiếp:`) && xong.includes('Amend → sửa → Submit') && xong.includes('KHOÁ LẠI')
    && xong.includes('đừng bán') && (await hop().locator('#hl-mo-ok').count()) === 0
    && gon(await hop().textContent()).includes('→ MAT-STE-2026-00099')
    && gon(await hop().textContent()).includes('Phiếu kiểm kê đã huỷ'), xong);
  kiem('link Desk trong ô "Đã huỷ" mở đúng hoá đơn ở tab mới',
    (await hop().locator('#hl-mo-xong a').getAttribute('href')) === `/app/sales-invoice/${HD}`
    && (await hop().locator('#hl-mo-xong a').getAttribute('target')) === '_blank');
  await p.waitForSelector('#hl-cho .sx-hl-khoa');
  kiem('thẻ tải lại: MỞ sẵn, nhắc "1 hoá đơn chờ KHOÁ LẠI", hoá đơn nằm trong danh sách chờ khoá',
    (await soGoi('danh_sach')) === 2 && (await p.evaluate(() => document.querySelector('#hl details').open))
    && gon(await p.textContent('#hl summary')) === 'Huỷ hoá đơn bị kiểm kê khoá1 hoá đơn chờ KHOÁ LẠI'
    && gon(await p.innerText('#hl-cho')).startsWith(`${HD} Hoá đơn bán · KH <b id="chen">Bán</b> Lẻ · huỷ lúc 20/12/2026 10:00`)
    && (await p.locator('#hl-cho .sx-warn-text').count()) === 0
    && gon(await p.innerText('#hl-cho')).includes('chưa có hoá đơn sửa'), gon(await p.textContent('#hl summary')));
  await chup('huylui-2-da-huy');
  await hop().locator('#hl-dong').click();
  kiem('Đóng đóng cửa sổ', (await soHop()) === 0);
  kiem('thẻ có danh sách chờ khoá vẫn vừa 360px', (await tran()) <= 0, String(await tran()));

  console.log('\n-- bước 3: KHOÁ LẠI --');
  await p.evaluate(async () => { window.DL.loiDs = 'Không đọc được <i id="chen3">x</i>'; await window.ve(); });
  await p.waitForSelector('#hl-cho .sx-warn-text');
  kiem('chứng từ đọc lỗi ở máy chủ: vẫn bày trong danh sách chờ khoá + dòng lỗi (chữ HTML để nguyên)',
    gon(await p.textContent('#hl-cho .sx-warn-text')) === 'Đọc lỗi: Không đọc được <i id="chen3">x</i>'
    && (await p.locator('#chen3').count()) === 0);
  await p.evaluate(async () => { window.DL.loiDs = null; await window.ve(); });
  await p.waitForSelector('#hl-cho .sx-hl-khoa');
  kiem('mở lại thẻ khi còn hoá đơn chờ khoá: MỞ sẵn', await p.evaluate(() => document.querySelector('#hl details').open));
  await p.click('#hl-cho .sx-hl-khoa');
  await hop().locator('#hl-khoa-ok').waitFor();
  let t = gon(await hop().textContent());
  kiem('KHOÁ LẠI ở danh sách: chỉ xem trước (chưa làm); chưa có hoá đơn sửa thì cảnh báo hoá đơn coi như huỷ hẳn',
    (await lamGi()) === 2 && gon(await hop().locator('#hl-hd-moi').innerText()).startsWith(`Chưa có — khoá lại thì ${HD} coi như huỷ hẳn`), t);
  kiem('xem trước kể phiếu kiểm kê sẽ lập lại đúng giờ cũ, số đếm, phiếu nhập tạm sẽ huỷ',
    t.includes('lúc 10/12/2026 17:00:00 · sẽ lập lại (Amend), đúng giờ cũ, đúng số đếm cũ')
    && t.includes('số đếm: TLT lô TLT-HSD180927 · Thành phẩm - HGC 100') && t.includes('sẽ huỷ phiếu nhập tạm MAT-STE-2026-00099'), t);
  await hop().locator('#hl-khoa-ok').click();
  kiem('hộp xác nhận KHOÁ LẠI nói số phiếu lập lại + cảnh báo huỷ hẳn',
    (await hop().locator('.sx-modal-msg').innerText()).includes('Lập lại 1 phiếu kiểm kê')
    && (await hop().locator('.sx-modal-msg').innerText()).includes('coi như huỷ hẳn'));
  await hop().locator('.sx-btn-ghost').click();
  await hop().locator('#hl-dong').click();
  await p.evaluate(() => { window.DL.hdMoi = [['ACC-SINV-2026-00123-1', 1]]; window.DL.soDong = 15; });
  await p.click('#hl-cho .sx-hl-khoa');
  await hop().locator('#hl-khoa-ok').waitFor();
  t = gon(await hop().textContent());
  kiem('có hoá đơn sửa đã gửi: kể ra, hết cảnh báo huỷ hẳn; 15 dòng số đếm chỉ vẽ 12 + "… và 3 dòng nữa"',
    gon(await hop().locator('#hl-hd-moi').innerText()) === 'ACC-SINV-2026-00123-1 (đã gửi)' && t.includes('… và 3 dòng nữa')
    && !t.includes('TLT-12 '), t);
  await chup('huylui-3-khoa');
  await p.evaluate(() => { window.HONG['sx.api.huy_lui.lam_khoa'] = 1; });
  await hop().locator('#hl-khoa-ok').click();
  kiem('xác nhận không còn cảnh báo huỷ hẳn', !(await hop().locator('.sx-modal-msg').innerText()).includes('huỷ hẳn'));
  await hop().locator('.sx-btn-warn').click();
  await hop().locator('.sx-btn-danger').click();
  const bl = await toast();
  kiem('lỗi mạng lúc KHOÁ LẠI: toast lỗi, hộp xác nhận còn, nút bật lại để bấm tiếp',
    bl === 'LỖI: Máy chủ đang bận (lỗi thử).' && (await soHop()) === 2 && (await hop().locator('.sx-btn-danger').isEnabled()), bl);
  await hop().locator('.sx-btn-danger').click();
  const bk = await toast();
  await p.waitForFunction(() => document.querySelectorAll('.sx-modal-overlay').length === 1);
  kiem('KHOÁ LẠI xong: gọi lam_khoa đúng hoá đơn + loại; báo đã khoá; ô xong; phiếu ghi "✓ đã lập lại"; hết nút',
    JSON.stringify((await goi('lam_khoa')).map(([, a]) => a)[1]) === JSON.stringify({ hoa_don: HD, loai: 'Sales Invoice' })
    && bk === `Đã khoá lại kiểm kê cho ${HD}.` && (await hop().locator('#hl-khoa-xong').count()) === 1
    && gon(await hop().textContent()).includes('✓ đã lập lại MAT-RECO-2026-00038-1')
    && gon(await hop().textContent()).includes('đã huỷ phiếu nhập tạm MAT-STE-2026-00099')
    && !gon(await hop().textContent()).includes('sẽ huỷ phiếu nhập tạm')
    && (await hop().locator('#hl-khoa-ok').count()) === 0, bk);
  await p.waitForFunction(() => !document.querySelector('#hl-cho'));
  kiem('thẻ tải lại: hết danh sách chờ khoá, hết dòng nhắc', gon(await p.textContent('#hl summary')) === 'Huỷ hoá đơn bị kiểm kê khoá');
  await hop().locator('#hl-dong').click();

  console.log('\n-- các ca khác --');
  await nap(DL());
  await p.evaluate(() => { window.DL.buoc['ACC-SINV-2026-00123'] = 'xong'; });
  await p.evaluate(async () => { await window.ve(); });
  await p.click('#hl summary.sx-no-tom');
  await p.selectOption('#hl-loai', 'Delivery Note');
  await p.fill('#hl-q', 'hải');
  await p.click('#hl-tim');
  await p.waitForSelector('#hl-kq .sx-hl-xem');
  kiem('chọn Phiếu giao hàng: gửi loại Delivery Note', (await goi('tim'))[0][1].loai === 'Delivery Note');
  await p.click('#hl-kq .sx-hl-xem');
  await hop().locator('#hl-mo-ok').waitFor();
  kiem('phiếu giao hàng: xem đúng loại, link Desk delivery-note',
    (await goi('xem'))[0][1].loai === 'Delivery Note'
    && (await hop().locator('a').first().getAttribute('href')) === '/app/delivery-note/DN-0007'
    && (await hop().locator('.sx-modal-title, h2, h3').first().innerText()).includes('Phiếu giao hàng DN-0007')
    && gon(await hop().textContent()).includes('· 2 dòng không cần nhập tạm'));
  await hop().locator('#hl-dong').click();
  await p.selectOption('#hl-loai', 'Sales Invoice');
  await p.fill('#hl-q', 'chặn');
  await p.click('#hl-tim');
  await p.waitForSelector('#hl-kq .sx-hl-xem');
  await p.click('#hl-kq .sx-hl-xem');
  await hop().locator('.sx-hl-chan').waitFor();
  kiem('máy chủ báo KHÔNG LÀM: hiện lý do, không có nút HUỶ',
    gon(await hop().locator('.sx-hl-chan').innerText()) === 'KHÔNG LÀM: Có số serial — làm tay.'
    && (await hop().locator('#hl-mo-ok').count()) === 0);
  await hop().locator('#hl-dong').click();
  await p.fill('#hl-q', '00124');
  await p.click('#hl-tim');
  await p.waitForSelector('#hl-kq .sx-hl-xem');
  await p.evaluate(() => { window.HONG['sx.api.huy_lui.xem'] = 1; });
  await p.click('#hl-kq .sx-hl-xem');
  await hop().locator('#hl-loi').waitFor();
  kiem('máy chủ lỗi lúc xem trước: ô lỗi trong cửa sổ, không có nút', gon(await hop().locator('#hl-loi').innerText())
    .includes('Máy chủ đang bận') && (await hop().locator('#hl-mo-ok').count()) === 0);
  await hop().locator('.sx-modal-close, button[aria-label]').first().click().catch(() => {});
  await p.evaluate(() => document.querySelectorAll('.sx-modal-overlay').forEach((n) => n.remove()));
  await p.click('#hl-kq .sx-hl-xem');
  await hop().locator('#hl-mo-ok').waitFor();
  kiem('mã lô chứa HTML: hiện nguyên chữ, không thành thẻ', (await p.locator('#chen2').count()) === 0
    && gon(await hop().textContent()).includes('lô TLT-"><i id="chen2">x</i>'));
  await hop().locator('#hl-dong').click();
  await p.evaluate(() => { window.DL.chanKhoa = 'ACC-SINV-2026-00124-1 còn NHÁP — Submit (hoặc xoá) trước.';
    window.DL.buoc['ACC-SINV-2026-00124'] = 'khoa'; });
  await p.click('#hl-kq .sx-hl-xem');
  await hop().locator('.sx-hl-chan').waitFor();
  kiem('hoá đơn sửa còn NHÁP: lý do chặn, không có nút KHOÁ LẠI', gon(await hop().locator('.sx-hl-chan').innerText())
    .includes('còn NHÁP') && (await hop().locator('#hl-khoa-ok').count()) === 0);
  await hop().locator('#hl-dong').click();
  await p.evaluate(() => { window.DL.chanKhoa = null; window.DL.buoc['ACC-SINV-2026-00124'] = 'xong'; });
  await p.click('#hl-kq .sx-hl-xem');
  await hop().locator('#hl-khoa-roi').waitFor();
  kiem('đã khoá lại từ trước: nói rõ, không có nút; phiếu nhập tạm ghi "đã huỷ"',
    (await hop().locator('#hl-khoa-ok').count()) === 0
    && gon(await hop().textContent()).includes('đã lập lại MAT-RECO-2026-00038-1')
    && gon(await hop().textContent()).includes('đã huỷ phiếu nhập tạm MAT-STE-2026-00099'));
  kiem('các ca khác chỉ xem: không gọi lam_mo / lam_khoa lần nào', (await lamGi()) === 0);
} catch (e) {
  hong += 1;
  console.log(`  HỎNG bài test dừng giữa chừng — ${e.stack || e}`);
}

await b.close();
srv.close();
// confirm2Step (dùng chung) ném lại lỗi của máy chủ sau khi thẻ đã báo toast — đúng MỘT lỗi thử ở ca "lỗi mạng lúc KHOÁ LẠI".
const la = loi.filter((l) => !l.includes('lỗi thử'));
kiem('không lỗi JavaScript nào ngoài đúng một lỗi thử của máy chủ giả', !la.length && loi.length - la.length === 1, loi.join(' | '));
console.log(hong ? `HUYLUI-JS: ${hong} HỎNG` : 'HUYLUI-JS-OK');
process.exit(hong ? 1 : 0);
