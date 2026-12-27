// D267 — nút "Lịch sử sửa" ở màn Ghi hộp + mốc gửi nhóm khi copy. Chromium thật, CSS thật, server giả (dữ liệu đúng dạng
// sx.api.lichsughop.danh_sach — luật ghi / quyền xem đã chốt ở test-ghihop.py).
//
// Hỏng im lặng ở đây: copy mà không gọi mốc gửi (hoặc gọi khi chưa copy gì) → mọi sửa sau đó không bao giờ là "sau khi
// gửi"; ghi mốc lỗi mà không báo; mặc định bày cả trăm dòng ghi mới; lọc / tìm sai người; số trước / sau đảo chỗ; tên lạ
// chèn HTML; điện thoại phải kéo ngang.
// Chạy: node scripts/test-lichsughop.mjs   (verify.sh gọi sẵn). SX_SHOT=<thư mục> để chụp ảnh.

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
  console.log('LICHSUGHOP-JS-OK');
  process.exit(0);
}

const PUB = join(GOC, 'sx/public/sx');
const TRANG = `<!doctype html><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<link rel="stylesheet" href="/assets/sx/sx/shell.css">
<body><div class="sx-app"><div class="sx-view"><div id="vh"></div></div></div>
<script type="module">
import { render } from '/assets/sx/sx/cards/vaohop.js';
window.CALLS = [];
const call = async (m, a) => {
  window.CALLS.push([m, a]);
  if (m === 'sx.api.lichsughop.danh_sach') {
    if (window.LOI) throw new Error('Máy chủ bận (lỗi thử)');
    return { dong: structuredClone(window.DL), xem_het: true };
  }
  if (m === 'sx.api.lichsughop.da_gui' && window.LOI) throw new Error('mất mạng');
  return {};
};
window.ve = async (rows, chot) => {
  window.CALLS = [];
  document.querySelectorAll('.sx-toast, .sx-modal-overlay').forEach((n) => n.remove());
  const c = document.createElement('div');
  c.id = 'vh';
  document.getElementById('vh').replaceWith(c);
  const ngay = { name: 'N1', ngay: '2026-12-27', docstatus: chot ? 1 : 0 };
  await render({ container: c, call, ensureNgay: async () => ngay, boot: { user: 'qc@x', ngay_xem: '2026-12-27', ngay_sx: ngay,
    bang_don_gia: 'BG', items_tp: [],
    danh_muc_khoan: [{ item: 'TP-SEN', ten: 'Bánh đậu xanh sen 300g', cach_lam: [], gia_chung: 1000 }],
    nhan_vien: [{ name: 'NV1', employee_name: 'Nguyễn Thị Hạnh', ten_hien_thi: 'Hạnh' },
      { name: 'NV2', employee_name: 'Trần Văn Bình', ten_hien_thi: 'Bình' }],
    bang_vao_hop: { dong: rows, an_ca: [] } } });
};
window.SAN_SANG = true;
</script>`;
const D = (viec, luc, nhan_vien, muc, truoc, sau, them = {}) => ({ name: luc + nhan_vien + muc, luc, viec, nhan_vien, muc, truoc,
  sau, san_pham: muc === 'hop' ? 'TP-SEN' : '', cach_lam: '', don_gia: 0, nguoi: 'lan@x', ten_nguoi: 'Lan QC',
  ten_nhan_vien: '', ghi_chu: '', sau_gui: false, ...them });
// mới nhất trước — như máy chủ trả
const DL = [
  D('Xoá', '2026-12-28 08:10', 'NV2', 'so_gio', 2.5, 0, { don_gia: 33000, sau_gui: true, ten_nguoi: 'Quản lý' }),
  D('Gửi nhóm', '2026-12-27 18:40', '', '', 0, 0, { ghi_chu: 'Phần thay đổi' }),
  D('Sửa', '2026-12-27 18:32', 'NV1', 'hop', 1200, 1250, { cach_lam: 'Máy', sau_gui: true }),
  D('Gửi nhóm', '2026-12-27 18:05', '', '', 0, 0, { ghi_chu: 'Cả ngày' }),
  D('Sửa', '2026-12-27 17:20', 'NV2', 'hop', 80, 90),
  D('Thêm', '2026-12-27 16:01', 'NV9', 'an_ca', 0, 1, { ten_nhan_vien: 'Người nghỉ <b id="chen">x</b>' }),
  D('Thêm', '2026-12-27 16:00', 'NV2', 'hop', 0, 80),
  D('Thêm', '2026-12-27 15:30', 'NV1', 'hop', 0, 1200, { cach_lam: 'Máy' }),
];
const ROWS = [{ name: 'R1', nhan_vien: 'NV1', san_pham: 'TP-SEN', cach_lam: 'Máy', so_hop: 1250 }];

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
const ctx = await b.newContext({ viewport: { width: 360, height: 780 }, deviceScaleFactor: process.env.SX_SHOT ? 2 : 1,
  permissions: ['clipboard-read', 'clipboard-write'] });
const p = await ctx.newPage();
const loi = [];
p.on('pageerror', (e) => loi.push(e.message));
await p.goto(`http://127.0.0.1:${srv.address().port}/`);
await p.waitForFunction(() => window.SAN_SANG, null, { timeout: 10000 });
const gon = (s) => (s || '').replace(/\s+/g, ' ').trim();
const goi = async (ten) => (await p.evaluate(() => window.CALLS)).filter(([m]) => m === `sx.api.lichsughop.${ten}`).map(([, a]) => a);
const nap = (rows, { dl = [], loi: l = false, chot = false } = {}) => p.evaluate(async ([r, d, x, c]) => {
  window.DL = d; window.LOI = x; await window.ve(r, c);
}, [rows, dl, l, chot]);
const mo = async () => { await p.click('#sx-vh-lichsu'); await p.waitForSelector('.sx-modal'); };
const dongs = () => p.$$eval('#ls-ds .sx-ls-dong, #ls-ds .sx-ls-moc', (ds) => ds.map((d) => d.innerText.replace(/\s+/g, ' ').trim()));

try {
  console.log('-- mốc gửi nhóm khi copy --');
  await p.evaluate(() => localStorage.clear());
  await nap([]);
  await p.click('#sx-vh-copy');
  await p.waitForTimeout(150);
  kiem('chưa có gì để copy → không ghi mốc', (await goi('da_gui')).length === 0);
  await nap(ROWS);
  await p.click('#sx-vh-copy');
  await p.waitForTimeout(200);
  kiem('Copy sản lượng gửi nhóm → ghi mốc cả ngày, đúng ngày đang xem', JSON.stringify(await goi('da_gui'))
    === JSON.stringify([{ ngay: '2026-12-27', kieu: 'ca_ngay' }]), await goi('da_gui'));
  await p.click('#sx-vh-copydoi');
  await p.waitForTimeout(150);
  kiem('Copy thay đổi mà chưa có gì đổi → không ghi thêm mốc', (await goi('da_gui')).length === 1);
  await nap([{ ...ROWS[0], so_hop: 1300 }]);
  await p.click('#sx-vh-copydoi');
  await p.waitForTimeout(200);
  kiem('Copy thay đổi có đổi → mốc phần thay đổi', JSON.stringify(await goi('da_gui'))
    === JSON.stringify([{ ngay: '2026-12-27', kieu: 'thay_doi' }]), await goi('da_gui'));
  await nap(ROWS, { loi: true });
  await p.click('#sx-vh-copy');
  await p.waitForSelector('.sx-toast-err', { timeout: 3000 });
  kiem('ghi mốc lỗi → vẫn copy được, và báo là chưa ghi mốc', gon(await p.textContent('.sx-toast-err')).includes('chưa ghi được mốc gửi')
    && (await p.evaluate(() => navigator.clipboard.readText())).includes('SẢN LƯỢNG'), await p.textContent('.sx-toast-err'));

  console.log('\n-- xem lịch sử --');
  await nap(ROWS, { dl: DL });
  await mo();
  kiem('hỏi đúng ngày đang xem; tiêu đề ghi ngày', JSON.stringify(await goi('danh_sach')) === JSON.stringify([{ ngay: '2026-12-27' }])
    && gon(await p.textContent('.sx-modal-kicker')).includes('27/12/2026'));
  let d = await dongs();
  kiem('đã gửi nhóm → mặc định chỉ bày phần sau khi gửi, xen mốc gửi, mới nhất trước', d.length === 4
    && d[0].startsWith('Bình') && d[1].startsWith('✓ Copy gửi nhóm 18:40') && d[2].startsWith('Hạnh')
    && d[3].startsWith('✓ Copy gửi nhóm 18:05 · Lan QC · cả ngày'), d);
  kiem('dòng sửa: tên, mã hàng + cách làm, giờ + người sửa, số trước → sau',
    d[2] === 'Hạnh Bánh đậu xanh sen 300g · Máy 18:32 · Lan QC 1.200 → 1.250 sp', d[2]);
  kiem('dòng giờ bị bỏ vào hôm sau: ghi cả ngày sửa, đơn giá, số cũ + xoá',
    d[0] === 'Bình Làm theo giờ · 33.000 đ/giờ 28/12 08:10 · Quản lý 2,5 giờ xoá', d[0]);
  const nut = await p.$$eval('.sx-ls-loc button', (ds) => ds.map((x) => `${x.textContent.trim()}|${x.getAttribute('aria-pressed')}`));
  kiem('ba nút lọc kèm số dòng (không đếm mốc gửi)', JSON.stringify(nut) === JSON.stringify(
    ['Sau khi gửi (2)|true', 'Sửa, xoá (3)|false', 'Tất cả (6)|false']), nut);
  if (process.env.SX_SHOT) { await p.waitForTimeout(500); await p.screenshot({ path: join(process.env.SX_SHOT, 'lichsu.png') }); }
  await p.click('[data-loc="sua"]');
  d = await dongs();
  kiem('Sửa, xoá: thêm sửa trước khi gửi; dòng sau khi gửi có ghi rõ', d.filter((x) => !x.startsWith('✓')).length === 3
    && d.some((x) => x.includes('80 → 90 sp') && !x.includes('sau khi gửi')) && d[0].includes('sau khi gửi'), d);
  await p.click('[data-loc="het"]');
  d = await dongs();
  kiem('Tất cả: có dòng ghi mới (+), người không còn trong danh sách lấy tên đã lưu', d.length === 8
    && d.some((x) => x.endsWith('+1.200 sp')) && d.some((x) => x.startsWith('Người nghỉ <b id="chen">x</b>') && x.endsWith('+1 suất')), d);
  kiem('… tên lạ không chèn được HTML', !(await p.$('#chen')));
  await p.fill('#ls-q', 'hanh');
  d = (await dongs()).filter((x) => !x.startsWith('✓'));
  kiem('tìm không dấu → chỉ người đó', d.length === 2 && d.every((x) => x.startsWith('Hạnh')), d);
  await p.fill('#ls-q', 'khong co ai');
  kiem('tìm không thấy → nói rõ', gon(await p.textContent('#ls-khong')) === 'Không có thay đổi nào khớp.');
  kiem('điện thoại 360px không kéo ngang', (await p.evaluate(() => {
    const m = document.querySelector('.sx-modal');
    return Math.max(m.scrollWidth - m.clientWidth, document.documentElement.scrollWidth - window.innerWidth);
  })) <= 0);

  await nap(ROWS, { dl: DL.slice(4) });
  await mo();
  kiem('chưa gửi nhóm → mặc định bày sửa / xoá', (await p.getAttribute('[data-loc="sua"]', 'aria-pressed')) === 'true'
    && (await dongs()).length === 1);
  await p.click('[data-loc="gui"]');
  kiem('… bấm Sau khi gửi → nói chưa copy gửi nhóm', gon(await p.textContent('#ls-khong')) === 'Ngày này chưa copy gửi nhóm.');
  await nap(ROWS, { dl: DL.slice(3) });
  await mo();
  kiem('gửi rồi mà chưa sửa gì → nói rõ', gon(await p.textContent('#ls-khong')) === 'Từ lúc gửi nhóm chưa sửa gì.');
  await nap(ROWS, { chot: true });
  await mo();
  kiem('ngày đã chốt vẫn mở được; ngày chưa có vết → nói lý do', gon(await p.textContent('#ls-rong')).includes('chưa có lịch sử'));
  await nap(ROWS, { loi: true });
  await p.click('#sx-vh-lichsu');
  await p.waitForSelector('.sx-toast-err', { timeout: 3000 });
  kiem('tải lỗi → báo lỗi, không mở hộp trống, bấm lại được', !(await p.$('.sx-modal'))
    && !(await p.$eval('#sx-vh-lichsu', (x) => x.disabled)));
} catch (e) { hong += 1; console.log(`  HỎNG chạy dở: ${e.message.split('\n')[0]}`); }
kiem('không lỗi JavaScript', !loi.length, loi.join(' | '));
await b.close();
srv.close();
console.log(hong ? `LICHSUGHOP-JS: ${hong} HỎNG` : 'LICHSUGHOP-JS-OK');
process.exit(hong ? 1 : 0);
