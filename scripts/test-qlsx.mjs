// D254 — portal /qlsx trên Chromium THẬT, chạy API Python THẬT (sx/api/qlsx.py) sau scripts/server-qlsx.py.
//
// Vì sao phải có bài này (test-qlsx.py đã chốt số của API): màn này là chỗ quản lý ĐỌC SỐ. Hỏng im lặng theo hướng
//   · API trả đúng mà màn bày sai ô / sai nhãn / thiếu dòng (lệch shape giữa method và view);
//   · phía sau vừa sửa mà màn vẫn giữ số cũ; bấm Nạp dữ liệu lúc mạng lỗi thì trắng màn; bấm ngày 7 rồi ngày 8, câu
//     trả lời của ngày 7 về muộn đè lên ngày 8;
//   · lương văn phòng hiện ra; tên hàng lạ chèn HTML; màn điện thoại 360px phải kéo ngang;
//   · tab mở trước deploy chạy shell cũ mà không ai biết.
// Chạy: node scripts/test-qlsx.mjs   (verify.sh gọi sẵn). SX_SHOT=<thư mục> để chụp ảnh xem bằng mắt.

import { spawn } from 'node:child_process';
import { existsSync } from 'node:fs';
import { createRequire } from 'node:module';
import { dirname, resolve } from 'node:path';
import { fileURLToPath } from 'node:url';

const GOC = resolve(dirname(fileURLToPath(import.meta.url)), '..');
let hong = 0;
const kiem = (ten, dk, ct = '') => {
  if (!dk) hong += 1;
  console.log(`  ${dk ? 'ok  ' : 'HỎNG'} ${ten}${ct !== '' && !dk ? ` — ${ct}` : ''}`);
};
const xong = () => {
  console.log(hong ? `QLSX-JS-HỎNG (${hong})` : 'QLSX-JS-OK');
  process.exit(hong ? 1 : 0);
};

const CHROME = ['/opt/pw-browsers/chromium', '/opt/pw-browsers/chromium-1194/chrome-linux/chrome']
  .find((f) => existsSync(f)) || '/opt/pw-browsers/chromium';
const PW = '/opt/node22/lib/node_modules/playwright/index.js';
if (!existsSync(PW)) {
  console.log('-- trình duyệt thật: BỎ QUA (máy này không có Playwright) --');
  xong();
}
const { chromium } = createRequire(import.meta.url)(PW);

const CONG = 8700 + Math.floor(Math.random() * 200);
const G = `http://127.0.0.1:${CONG}`;
const may = spawn('python3', ['-B', 'scripts/server-qlsx.py', String(CONG)], { cwd: GOC, stdio: ['ignore', 'pipe', 'pipe'] });
let logMay = '';
may.stdout.on('data', (d) => { logMay += d; });
may.stderr.on('data', (d) => { logMay += d; });
const ngu = (ms) => new Promise((r) => setTimeout(r, ms));
for (let i = 0; i < 60 && !logMay.includes('server-qlsx:'); i += 1) await ngu(100);
if (!logMay.includes('server-qlsx:')) {
  console.log(`  HỎNG không bật được server thử — ${logMay.slice(0, 400)}`);
  hong += 1;
  may.kill();
  xong();
}

const post = (duong, than) => fetch(`${G}${duong}`, { method: 'POST', headers: { 'Content-Type': 'application/json' },
  body: JSON.stringify(than) });
const nhatKy = async () => (await (await fetch(`${G}/__test/goi`)).json());
const moiLuotGoi = [];     // nhật ký của CẢ bài (dat_lai xoá nhật ký trên server — gom lại trước khi xoá)
const datLai = async () => { moiLuotGoi.push(...await nhatKy()); await fetch(`${G}/__test/dat_lai`); };
const sua = (dt, name, giaTri) => post('/__test/sua', { dt, name, gia_tri: giaTri });
const ten = (m) => m.method.split('.').pop();

const trinhDuyet = await chromium.launch({ executablePath: CHROME, args: ['--no-sandbox'] })
  .catch(() => chromium.launch({ args: ['--no-sandbox'] }));
const loiTrang = [];

async function moPhien(u, rong = 360, cao = 760) {
  const ctx = await trinhDuyet.newContext({ viewport: { width: rong, height: cao }, deviceScaleFactor: 1 });
  const p = await ctx.newPage();
  p.on('pageerror', (e) => loiTrang.push(`pageerror: ${e.message}`));
  p.on('console', (m) => {
    // 403 / 404 / 500 CỐ Ý của bài (cổng quyền, lỗi thử) trình duyệt cũng ghi ra console — không phải lỗi của trang
    if (m.type() === 'error' && !/Failed to load resource/.test(m.text())) loiTrang.push(`console: ${m.text()}`);
  });
  if (u) await p.goto(`${G}/__test/dang_nhap?u=${encodeURIComponent(u)}`);
  return { ctx, p };
}
/** Mở một địa chỉ của portal và chờ màn vẽ xong. */
async function mo(p, duong = '#/') {
  await p.goto('about:blank');          // đổi mỗi phần sau dấu # thì trình duyệt không tải lại trang — đi vòng qua trang trắng
  await p.goto(`${G}/qlsx${duong}`);
  await p.waitForSelector('[data-q-man]', { timeout: 10000 });
}
const chu = (p, sel) => p.locator(sel).first().innerText();
const cacChu = (p, sel) => p.locator(sel).allInnerTexts();
const tranNgang = (p) => p.evaluate(() => document.documentElement.scrollWidth - window.innerWidth);
const sach = (s) => s.replace(/\s+/g, ' ').trim();
/** Chờ nút Nạp dữ liệu hết bận (màn đã vẽ xong lượt mới nhất). */
const choNap = (p) => p.waitForFunction(() => {
  const b = document.querySelector('#q-nap');
  return b && !b.disabled && document.querySelector('[data-q-man]');
}, null, { timeout: 10000 });
const chup = async (p, tenAnh) => { if (process.env.SX_SHOT) await p.screenshot({ path: `${process.env.SX_SHOT}/${tenAnh}.png`, fullPage: true }); };

try {
  // ═════════════════════════════════════════════════════════════════════════════════════════════════════════
  console.log('-- cổng vào trang --');
  {
    const { ctx, p } = await moPhien(null);
    const r = await p.goto(`${G}/qlsx`);
    kiem('chưa đăng nhập → bị đưa sang /login', new URL(p.url()).pathname === '/login' && r.status() === 200, p.url());
    await ctx.close();
  }
  for (const u of ['qc1@x', 'iso@x', 'khach@x', 'khonl@x']) {
    const { ctx, p } = await moPhien(u);
    const r = await p.goto(`${G}/qlsx`);
    kiem(`${u}: trang trả 403, không dựng portal`, r.status() === 403 && (await p.locator('#sx-app').count()) === 0, String(r.status()));
    const api = await p.evaluate(async () => (await fetch('/api/method/sx.api.qlsx.luong_thang', {
      method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ nam: 2026, thang: 12, loai: 'nhat' }),
    })).status);
    kiem(`${u}: gọi thẳng API lương → 403`, api === 403, String(api));
    await ctx.close();
  }

  // D255: thủ kho vào được — theo vai của app, vai tự tạo trên site, hồ sơ vai trò (Role Profile) "Thủ kho"
  for (const [u, ten, coSx] of [['kho@x', 'Trần Thủ Kho', 1], ['khosite@x', 'Phạm Kho Site', 0], ['khohs@x', 'Đỗ Kho Hồ Sơ', 0], ['khohscu@x', 'Hồ Kho Ô Cũ', 0]]) {
    const { ctx, p } = await moPhien(u);
    const r = await p.goto(`${G}/qlsx#/luong?loai=nhat`);
    await p.waitForSelector('[data-q-man="luong"]', { timeout: 8000 }).catch(() => {});
    const phieu = await p.locator('#q-luong-ds [data-phieu]').evaluateAll((ds) => ds.map((x) => x.dataset.phieu).sort().join(','));
    kiem(`thủ kho ${u}: mở được portal, thấy màn Lương công nhật (4 phiếu, không có phiếu văn phòng)`,
      r.status() === 200 && phieu === 'SD-EM,SD-EM2,SD-KHO,SD-THONG', `${r.status()} ${phieu}`);
    await p.click('#q-menu');
    kiem(`thủ kho ${u}: menu ghi tên + vai "Thủ kho"; lối sang /sx ${coSx ? 'có' : 'không có'}`,
      sach(await chu(p, '.sx-q-menu-ten')).includes(ten) && sach(await chu(p, '.sx-q-menu-ten')).includes('Thủ kho')
      && (await p.locator('.sx-q-menu a[href="/sx"]').count()) === coSx, sach(await chu(p, '.sx-q-menu-ten')));
    await ctx.close();
  }

  // ═════════════════════════════════════════════════════════════════════════════════════════════════════════
  console.log('-- Tổng quan (điện thoại 360px) --');
  const { ctx, p } = await moPhien('qlsx@x');
  await mo(p);
  kiem('đầu trang: tên portal + người xem', sach(await chu(p, '.sx-header-title')) === 'Quản lý sản xuất Vũ Quản Lý Xưởng', await chu(p, '.sx-header-title'));
  kiem('có nút 🔄 Nạp dữ liệu ở đầu trang', sach(await chu(p, '#q-nap')) === '🔄 Nạp dữ liệu');
  kiem('thanh dưới: 4 màn, đang ở Tổng quan', (await cacChu(p, '.sx-nav-btn')).map(sach).join('|') === '📊 Tổng quan|📦 Ghi hộp|🏭 Nhập kho|💰 Lương'
    && sach(await chu(p, '.sx-nav-active')) === '📊 Tổng quan' && await p.locator('.sx-nav-active').getAttribute('aria-current') === 'page');
  kiem('thanh ngày: Thứ 4, 09/12/2026; đang ở hôm nay nên không có nút "Hôm nay"',
    sach(await chu(p, '.sx-q-ngay-chu')) === 'Thứ 4, 09/12/2026' && (await p.locator('[data-q="nay"]').count()) === 0);
  const can = await p.locator('.sx-q-can-dong').evaluateAll((ds) => ds.map((a) => [a.dataset.can, a.classList.contains('sx-q-can-do') ? 'do' : 'vang', a.getAttribute('href')]));
  kiem('cần xem: 6 việc, lỗi đồng bộ đứng đầu và là dòng ĐỎ duy nhất', can.map((c) => c[0]).join(',') === 'loi_dong_bo,cho_duyet,chua_nhap,no_vao_hop,no_don_gia,luong_no_gia'
    && can.map((c) => c[1]).join(',') === 'do,vang,vang,vang,vang,vang', JSON.stringify(can));
  const the = async (tieuDe) => sach(await p.locator('.sx-q-the', { has: p.locator('.sx-q-h2', { hasText: tieuDe }) }).first().innerText());
  const tGh = await the('Ghi hộp');
  kiem('thẻ Ghi hộp: hôm nay 210 hộp · 3 người · 378.500 đ', /HÔM NAY · HỘP 210 NGƯỜI LÀM 3 TIỀN SP \+ GIỜ 378\.500 đ/i.test(tGh), tGh);
  kiem('thẻ Ghi hộp: đang đồng bộ lương · công nhật 30 hộp · làm theo giờ 5,5 giờ', tGh.includes('đang đồng bộ lương · công nhật 30 hộp · làm theo giờ 5,5 giờ'), tGh);
  kiem('thẻ Ghi hộp: cả tháng 355 hộp · 551.500 đ · 3 ngày có ghi', tGh.includes('Cả tháng 12/2026: 355 hộp · 551.500 đ · 3 ngày có ghi'), tGh);
  const tNk = await the('Nhập kho thành phẩm');
  kiem('thẻ Nhập kho: hôm nay đã nhập 25 · 1 phiếu duyệt · 1 nháp', /ĐÃ NHẬP 25 PHIẾU ĐÃ DUYỆT 1 PHIẾU NHÁP 1/i.test(tNk), tNk);
  kiem('thẻ Nhập kho: cả tháng 163 sp · 3 phiếu · 2 phiếu chờ thủ kho duyệt', tNk.includes('Cả tháng 12/2026: 163 sp đã vào kho · 3 phiếu · 2 phiếu chờ thủ kho duyệt'), tNk);
  kiem('thẻ Nhập kho: hàng vào hộp THÁNG NÀY chưa nhập kho — sen 50, TP-LA 12 (mã 0 / âm không hiện), ghi rõ 01/12 – 09/12',
    (await cacChu(p, '#q-chua-nhap .sx-vh-row')).map(sach).join('|') === 'Bánh đậu xanh sen 50|TP-LA 12' && tNk.includes('(01/12 – 09/12)'), (await cacChu(p, '#q-chua-nhap .sx-vh-row')).join('|'));
  const lg = (await cacChu(p, '#q-tq-luong .sx-vh-row')).map(sach);
  kiem('thẻ Lương: khoán 3 phiếu duyệt 1/3 → 501.000 đ', lg[0] === 'Công khoán 3 phiếu · đã duyệt 1/3 501.000 đ', lg[0]);
  kiem('thẻ Lương: công nhật 4 phiếu duyệt 2/4 → 6.500.001 đ (không gồm văn phòng)', lg[1] === 'Công nhật 4 phiếu · đã duyệt 2/4 6.500.001 đ', lg[1]);
  kiem('thẻ Lương: ghi rõ bộ phận không gồm', (await the('Phiếu lương tháng 12/2026')).includes('Công nhật không gồm bộ phận: Văn phòng.'));
  kiem('360px: không phải kéo ngang', (await tranNgang(p)) <= 0, String(await tranNgang(p)));
  await chup(p, 'qlsx-tongquan-360');

  // đổi ngày
  await p.click('[data-q="lui"]');
  await p.waitForFunction(() => document.querySelector('.sx-q-ngay-chu')?.textContent.includes('08/12/2026'));
  kiem('‹ lùi một ngày: Thứ 3, 08/12/2026, địa chỉ mang ngay=2026-12-08', sach(await chu(p, '.sx-q-ngay-chu')) === 'Thứ 3, 08/12/2026'
    && p.url().endsWith('#/?ngay=2026-12-08'), p.url());
  kiem('08/12: 85 hộp, LỖI đồng bộ lương', /HỘP 85 NGƯỜI LÀM 2/i.test(await the('Ghi hộp')) && (await the('Ghi hộp')).includes('LỖI đồng bộ lương'), await the('Ghi hộp'));
  kiem('xem ngày khác thì có nút "Hôm nay"', (await p.locator('[data-q="nay"]').count()) === 1);
  await p.locator('#q-ngay').evaluate((o) => { o.value = '2026-11-28'; o.dispatchEvent(new Event('change', { bubbles: true })); });
  await p.waitForFunction(() => document.querySelector('.sx-q-ngay-chu')?.textContent.includes('28/11/2026'));
  kiem('chọn 28/11 bằng ô ngày: số của ngày đó (40 hộp) và tháng 11', /HỘP 40 NGƯỜI LÀM 1/i.test(await the('Ghi hộp'))
    && (await the('Ghi hộp')).includes('Cả tháng 11/2026: 40 hộp'), await the('Ghi hộp'));
  kiem('… phiếu lương cũng theo tháng 11 (khoán 5.000.000 đ)', (await the('Phiếu lương tháng 11/2026')).includes('5.000.000 đ'));
  kiem('… nhưng việc đang kẹt vẫn là của hôm nay (vẫn báo 2 phiếu chờ duyệt)', (await cacChu(p, '.sx-q-can-dong')).some((s) => s.includes('2 phiếu nhập kho đang chờ thủ kho duyệt')));
  await p.click('[data-q="nay"]');
  await p.waitForFunction(() => document.querySelector('.sx-q-ngay-chu')?.textContent.includes('09/12/2026'));
  kiem('"Hôm nay" đưa về 09/12, địa chỉ bỏ ngay=', p.url().endsWith('#/'), p.url());
  // dòng cần xem dẫn tới đúng chỗ
  await p.click('[data-can="loi_dong_bo"]');
  await p.waitForSelector('[data-q-man="ghi-hop"]');
  kiem('bấm việc "lỗi đồng bộ" → sang Ghi hộp đúng ngày 08/12, thấy nguyên văn lỗi', p.url().endsWith('#/ghi-hop?ngay=2026-12-08')
    && sach(await chu(p, '.sx-q-ngay-ct .sx-error-box')) === 'Lỗi đồng bộ lương: Thiếu đơn giá TP-TT (Tay)', p.url());

  // ═════════════════════════════════════════════════════════════════════════════════════════════════════════
  console.log('-- Ghi hộp --');
  await mo(p, '#/ghi-hop');
  const o = (ngay) => p.locator(`.sx-lich-o[data-ngay="${ngay}"]`);
  const soO = async (ngay) => ((await o(ngay).locator('.sx-lich-so').count()) ? o(ngay).locator('.sx-lich-so').innerText() : '');
  kiem('dải tổng tháng: 355 hộp · 551.500 đ · 3 ngày', sach(await chu(p, '.sx-q-lich .sx-q-dai')) === 'HỘP CẢ THÁNG 355 TIỀN SP + GIỜ 551.500 đ NGÀY CÓ GHI 3', await chu(p, '.sx-q-lich .sx-q-dai'));
  kiem('lịch: 07 → 60, 08 → 85, 09 → 210', [await soO('2026-12-07'), await soO('2026-12-08'), await soO('2026-12-09')].join(',') === '60,85,210');
  kiem('lịch: ngày có bảng mà chưa chấm (05) và ngày đã huỷ (06) để TRỐNG, không ghi 0', (await soO('2026-12-05')) === '' && (await soO('2026-12-06')) === ''
    && !(await o('2026-12-05').getAttribute('class')).includes('sx-lich-co'));
  kiem('lịch: 31 ô ngày', (await p.locator('.sx-lich-o[data-ngay]').count()) === 31);
  kiem('lịch: 08 mang dấu LỖI, 07 viền "đã vào phiếu lương", 09 không dấu nào', (await o('2026-12-08').getAttribute('class')).includes('sx-q-o-do')
    && (await o('2026-12-07').getAttribute('class')).includes('sx-lich-chot') && !/sx-q-o-do|sx-lich-chot/.test(await o('2026-12-09').getAttribute('class')));
  kiem('lịch: ô có nhãn đọc được (không chỉ là màu)', (await o('2026-12-08').getAttribute('aria-label')) === 'Ngày 8: 85 hộp, 2 người, lỗi đồng bộ lương', await o('2026-12-08').getAttribute('aria-label'));
  kiem('mở màn không kèm ngày → hôm nay được chọn sẵn', (await o('2026-12-09').getAttribute('aria-current')) === 'date'
    && sach(await chu(p, '.sx-q-ngay-ct .sx-q-h2')) === 'Thứ 4, 09/12/2026');
  kiem('một ngày: 210 hộp · 378.500 đ', sach(await chu(p, '.sx-q-ngay-ct .sx-q-dai')) === 'HỘP 210 TIỀN SP + GIỜ 378.500 đ', await chu(p, '.sx-q-ngay-ct .sx-q-dai'));
  kiem('một ngày: nhãn trạng thái', (await cacChu(p, '.sx-q-ngay-ct .sx-q-nhan-hang .sx-q-nhan')).join('|')
    === 'đang đồng bộ lương|3 người|công nhật 30 hộp|làm theo giờ 5,5 giờ|1 dòng chưa có giá', (await cacChu(p, '.sx-q-ngay-ct .sx-q-nhan-hang .sx-q-nhan')).join('|'));
  kiem('theo mã hàng: sen 180 (khoán 150 · công nhật 30), trung thu 30', (await cacChu(p, '#q-gh-ma .sx-vh-row')).map(sach).join('|')
    === 'Bánh đậu xanh sen khoán 150 · công nhật 30 180 hộp|Bánh trung thu 20.000 đ 30 hộp', (await cacChu(p, '#q-gh-ma .sx-vh-row')).join('|'));
  const nguoi = (await cacChu(p, '#q-gh-nguoi summary')).map(sach);
  kiem('theo người: Bình 172.500 · An 120.000 · Cúc 66.000 · ★ khoán chung 20.000', nguoi.join('|')
    === 'Trần Văn Bình 50 hộp · làm theo giờ 3,5 giờ · ăn ca 1 · ăn đêm 1 172.500 đ|Nguyễn Thị An 120 hộp · ăn ca 1 120.000 đ|Lý Thị Cúc làm theo giờ 2 giờ 66.000 đ|★ Công khoán chung 10 hộp 20.000 đ', nguoi.join('|'));
  kiem('từng dòng của một người ẩn tới khi bấm tên', !(await p.locator('#q-gh-nguoi details[data-nv="HR-EMP-00001"] table').isVisible()));
  await p.click('#q-gh-nguoi details[data-nv="HR-EMP-00001"] summary');
  const dongAn = await p.locator('#q-gh-nguoi details[data-nv="HR-EMP-00001"] tbody tr').evaluateAll((ds) => ds.map((tr) => [...tr.cells].map((c) => c.innerText.replace(/\s+/g, ' ').trim()).join('|')));
  kiem('bấm An: sen · Máy 100 × 1.200 = 120.000; trung thu · Tay 20 × ⚠ chưa có giá = 0', dongAn.join(' / ')
    === 'Bánh đậu xanh sen · Máy|100|1.200|120.000 / Bánh trung thu · Tay|20|⚠ chưa có giá|0', dongAn.join(' / '));
  await p.click('#q-gh-nguoi details[data-nv="HR-EMP-00002"] summary');
  const dongBinh = await p.locator('#q-gh-nguoi details[data-nv="HR-EMP-00002"] tbody tr').evaluateAll((ds) => ds.map((tr) => [...tr.cells].map((c) => c.innerText.replace(/\s+/g, ' ').trim()).join('|')));
  kiem('bấm Bình: có dòng "Làm theo giờ 3,5 giờ → 112.500"', dongBinh[1] === 'Làm theo giờ|3,5 giờ||112.500', dongBinh.join(' / '));
  kiem('công nhật đứng riêng, không có cột tiền: Thông 30 hộp', (await cacChu(p, '#q-gh-cn .sx-vh-row')).map(sach).join('|') === 'Đào Quang Thông Bánh đậu xanh sen (Máy) 30 30 hộp', (await cacChu(p, '#q-gh-cn .sx-vh-row')).join('|'));
  kiem('ghi rõ ai chấm: QC ghi: Chủ Xưởng, Lê Thị QC', (await chu(p, '.sx-q-ngay-ct')).includes('QC ghi: Chủ Xưởng, Lê Thị QC.'));
  kiem('cả tháng theo người: An 260 hộp · 3 ngày 288.000 đ đứng đầu', sach((await cacChu(p, '#q-gh-thang-nguoi .sx-vh-row'))[0]) === 'Nguyễn Thị An 260 hộp · 3 ngày · ăn ca 1 288.000 đ', (await cacChu(p, '#q-gh-thang-nguoi .sx-vh-row'))[0]);
  kiem('360px: không phải kéo ngang (cả khi đã xổ bảng dòng)', (await tranNgang(p)) <= 0, String(await tranNgang(p)));
  await chup(p, 'qlsx-ghihop-360');
  // bấm ngày khác
  let truoc = (await nhatKy()).length;
  await o('2026-12-08').click();
  await p.waitForFunction(() => document.querySelector('.sx-q-ngay-ct .sx-q-h2')?.textContent.includes('08/12/2026'));
  kiem('bấm ô 08: chi tiết đổi sang 08/12, địa chỉ ghi ngay=2026-12-08, ô 08 được chọn', p.url().includes('ngay=2026-12-08')
    && (await o('2026-12-08').getAttribute('aria-current')) === 'date' && (await o('2026-12-09').getAttribute('aria-current')) === null, p.url());
  kiem('tên hàng chứa HTML hiện NGUYÊN VĂN là chữ', (await chu(p, '#q-gh-ma')).includes('Bánh <img src=x onerror="window.__xss=1"> lạ')
    && (await p.locator('#sx-app img').count()) === 0);
  let goi = (await nhatKy()).slice(truoc);
  kiem('bấm ngày: hỏi máy chủ đúng ngày đó', goi.some((m) => ten(m) === 'ghi_hop_ngay' && m.args.ngay === '2026-12-08'), JSON.stringify(goi));
  await p.reload();
  await p.waitForSelector('[data-q-man="ghi-hop"]');
  kiem('tải lại trang vẫn đứng ở 08/12 (chỗ đang xem nằm trong địa chỉ)', sach(await chu(p, '.sx-q-ngay-ct .sx-q-h2')) === 'Thứ 3, 08/12/2026');
  // đổi tháng
  truoc = (await nhatKy()).length;
  await p.click('.sx-q-thang [aria-label="Tháng trước"]');
  await p.waitForFunction(() => document.querySelector('.sx-lich-ten')?.textContent.includes('Tháng 11/2026'));
  await choNap(p);
  kiem('‹ tháng trước: Tháng 11/2026, 28/11 → 40, 30 ô ngày', (await soO('2026-11-28')) === '40' && (await p.locator('.sx-lich-o[data-ngay]').count()) === 30);
  kiem('sang tháng khác: chưa chọn ngày nào, có lời nhắc bấm ngày', sach(await chu(p, '.sx-q-ngay-ct')).includes('Bấm một ngày trên lịch') && (await p.locator('[aria-current="date"]').count()) === 0);
  goi = (await nhatKy()).slice(truoc);
  kiem('sang tháng khác: chỉ hỏi tháng (không hỏi nhầm một ngày của tháng cũ)', goi.map(ten).join(',') === 'ghi_hop_thang' && goi[0].args.nam === 2026 && goi[0].args.thang === 11, JSON.stringify(goi));
  await p.click('[data-q="thang-nay"]');
  await p.waitForFunction(() => document.querySelector('.sx-lich-ten')?.textContent.includes('Tháng 12/2026'));
  await choNap(p);
  kiem('"Tháng này" đưa về 12/2026 và chọn lại hôm nay', (await o('2026-12-09').getAttribute('aria-current')) === 'date' && (await p.locator('[data-q="thang-nay"]').count()) === 0);

  // ═════════════════════════════════════════════════════════════════════════════════════════════════════════
  console.log('-- Nhập kho --');
  await mo(p, '#/nhap-kho');
  const cho = (await cacChu(p, '#q-nk-cho .sx-vh-row')).map(sach);
  kiem('chờ thủ kho duyệt: phiếu nháp CŨ tháng trước (NK-4 · Tết) đứng trên phiếu hôm nay', cho.join('|')
    === 'NK-4 Tết ngày 20/11/2026 · 1 dòng · lập: Lê Thị QC 40|NK-3 ngày 09/12/2026 · 1 dòng · lập: Lê Thị QC 150', cho.join('|'));
  kiem('vào hộp chưa nhập kho: mặc định THÁNG NÀY — 2 mã · 62 sp (01/12 – 09/12)', sach(await chu(p, '#q-nk-the-chua summary')) === '2 MÃ · 62 SP (01/12 – 09/12)', await chu(p, '#q-nk-the-chua summary'));
  kiem('dải tổng tháng: 163 đã nhập · 3 phiếu · 3 ngày', sach(await chu(p, '.sx-q-lich .sx-q-dai')) === 'ĐÃ NHẬP CẢ THÁNG 163 PHIẾU ĐÃ DUYỆT 3 NGÀY CÓ NHẬP 3', await chu(p, '.sx-q-lich .sx-q-dai'));
  kiem('lịch: 07 → 60, 08 → 78 (số ĐẾM, phiếu huỷ 999 không lọt), 09 → 25 (phiếu nháp 150 không cộng)', [await soO('2026-12-07'), await soO('2026-12-08'), await soO('2026-12-09')].join(',') === '60,78,25');
  kiem('lịch: 09 mang dấu "còn phiếu nháp", 08 thì không', (await o('2026-12-09').getAttribute('class')).includes('sx-q-o-vang') && !(await o('2026-12-08').getAttribute('class')).includes('sx-q-o-vang'));
  kiem('một ngày 09/12: đã vào kho 25 · 1 phiếu duyệt · 1 nháp', sach(await chu(p, '.sx-q-ngay-ct .sx-q-dai')) === 'ĐÃ VÀO KHO 25 PHIẾU ĐÃ DUYỆT 1 PHIẾU NHÁP 1', await chu(p, '.sx-q-ngay-ct .sx-q-dai'));
  const ph = (await cacChu(p, '#q-nk-phieu summary')).map(sach);
  kiem('từng phiếu: NK-3 nháp — chờ thủ kho (150) · NK-6 đã duyệt, có người duyệt (25)', ph.join('|')
    === 'NK-3 nháp — chờ thủ kho lập: Lê Thị QC 150|NK-6 đã duyệt lập: Lê Thị QC · duyệt: Trần Thủ Kho 25', ph.join('|'));
  kiem('phiếu NHÁP xổ sẵn, phiếu đã duyệt gập', (await p.locator('details[data-phieu="NK-3"]').getAttribute('open')) !== null && (await p.locator('details[data-phieu="NK-6"]').getAttribute('open')) === null);
  await p.click('details[data-phieu="NK-6"] summary');
  const dongNk = await p.locator('details[data-phieu="NK-6"] tbody tr').evaluateAll((ds) => ds.map((tr) => [...tr.cells].map((c) => c.innerText.replace(/\s+/g, ' ').trim()).join('|')));
  kiem('dòng phiếu NK-6: trung thu lập 20 đếm 20 Hộp · HSD 09/03/2027', dongNk[0] === 'Bánh trung thu · HSD 09/03/2027|20|20 Hộp|', dongNk.join(' / '));
  kiem('đã vào kho theo mã của ngày KHÔNG gồm dòng phiếu nháp (không có sen 150)', (await cacChu(p, '#q-nk-ma .sx-vh-row')).map(sach).join('|')
    === 'Bánh trung thu 20 Hộp|Bánh <img src=x onerror="window.__xss=1"> lạ 5 Hộp', (await cacChu(p, '#q-nk-ma .sx-vh-row')).join('|'));
  kiem('cả tháng theo mã: sen 138 Hộp (2 phiếu) đứng đầu', sach((await cacChu(p, '#q-nk-thang-ma .sx-vh-row'))[0]) === 'Bánh đậu xanh sen 2 phiếu 138 Hộp', (await cacChu(p, '#q-nk-thang-ma .sx-vh-row'))[0]);
  kiem('360px: không phải kéo ngang', (await tranNgang(p)) <= 0, String(await tranNgang(p)));
  await chup(p, 'qlsx-nhapkho-360');
  await o('2026-12-08').click();
  await p.waitForFunction(() => document.querySelector('.sx-q-ngay-ct .sx-q-h2')?.textContent.includes('08/12/2026'));
  await p.click('details[data-phieu="NK-2"] summary');
  const dong8 = await p.locator('details[data-phieu="NK-2"] tbody tr').evaluateAll((ds) => ds.map((tr) => [...tr.cells].map((c) => c.innerText.replace(/\s+/g, ' ').trim()).join('|')));
  kiem('08/12: NK-2 lập 80 đếm 78 lệch −2, có ghi chú; phiếu đã huỷ không hiện', dong8[0] === 'Bánh đậu xanh sen · HSD 08/03/2027|80|78 Hộp|-2'
    && (await chu(p, 'details[data-phieu="NK-2"] summary')).includes('Móp 2 hộp') && (await p.locator('details[data-phieu="NK-5"]').count()) === 0, dong8.join(' / '));
  await p.click('#q-nk-cho [data-phieu="NK-4"]');
  await p.waitForFunction(() => document.querySelector('.sx-lich-ten')?.textContent.includes('Tháng 11/2026'));
  await choNap(p);
  kiem('bấm phiếu chờ duyệt NK-4 → nhảy tới ngày của nó (20/11) và thấy phiếu', p.url().endsWith('#/nhap-kho?ngay=2026-11-20')
    && (await p.locator('details[data-phieu="NK-4"]').count()) === 1 && (await o('2026-11-20').getAttribute('class')).includes('sx-q-o-vang'), p.url());

  // ═════════════════════════════════════════════════════════════════════════════════════════════════════════
  // ── D256: "Đã vào hộp, chưa nhập kho" xem theo khoảng thời gian, mặc định Tháng này ──
  console.log('-- Nhập kho: khoảng xem "đã vào hộp, chưa nhập kho" --');
  await mo(p, '#/nhap-kho');
  const kh = async () => ({
    nut: (await p.locator('#q-nk-khoang [data-khoang]').evaluateAll((ds) => ds.map((b) => `${b.textContent.trim()}${b.getAttribute('aria-pressed') === 'true' ? '*' : ''}`))).join('|'),
    tu: await p.locator('#q-nk-tu').inputValue(), den: await p.locator('#q-nk-den').inputValue(),
    tom: (await p.locator('#q-nk-the-chua summary').count()) ? sach(await chu(p, '#q-nk-the-chua summary')) : '',
    dong: (await cacChu(p, '#q-nk-chua .sx-vh-row')).map(sach).join('|'),
  });
  const goiNk = async () => (await nhatKy()).filter((m) => ten(m) === 'nhap_kho_thang');
  const choTom = (chuoi) => p.waitForFunction((c) => (document.querySelector('#q-nk-the-chua')?.innerText || '').replace(/\s+/g, ' ').includes(c), chuoi, { timeout: 8000 }).catch(() => {});
  let k0 = await kh();
  kiem('mặc định: nút "Tháng này" sáng, hai ô ngày 01/12 → 09/12, danh sách mở sẵn (sen 50, TP-LA 12)',
    k0.nut === 'Tháng này*|Tháng trước|30 ngày' && k0.tu === '2026-12-01' && k0.den === '2026-12-09' && k0.dong === 'Bánh đậu xanh sen 50|TP-LA 12'
    && await p.locator('#q-nk-the-chua details').evaluate((d) => d.open), JSON.stringify(k0));
  kiem('mặc định: địa chỉ không mang khoảng, lời gọi máy chủ không gửi tu / den (máy chủ tự lấy tháng này)',
    !p.url().includes('tu=') && (await goiNk()).every((m) => !('tu' in m.args) && !('den' in m.args)), p.url());
  kiem('ô ngày không cho chọn quá hôm nay', (await p.locator('#q-nk-tu').getAttribute('max')) === '2026-12-09' && (await p.locator('#q-nk-den').getAttribute('max')) === '2026-12-09');
  await p.click('[data-khoang="30-ngay"]');
  await choTom('94 SP'); await choNap(p);
  k0 = await kh();
  kiem('bấm "30 ngày": 2 mã · 94 sp (10/11 – 09/12), sen 82; chỉ nút đó sáng; địa chỉ + lời gọi mang đúng hai ngày',
    k0.nut === 'Tháng này|Tháng trước|30 ngày*' && k0.tom === '2 MÃ · 94 SP (10/11 – 09/12)' && k0.dong === 'Bánh đậu xanh sen 82|TP-LA 12'
    && p.url().endsWith('#/nhap-kho?tu=2026-11-10&den=2026-12-09')
    && (({ tu, den }) => tu === '2026-11-10' && den === '2026-12-09')((await goiNk()).pop().args), `${JSON.stringify(k0)} ${p.url()}`);
  kiem('đổi khoảng không làm mất lịch và ngày đang xem (vẫn tháng 12, ngày 09)', sach(await chu(p, '.sx-lich-ten')).includes('Tháng 12/2026')
    && (await p.locator('.sx-q-o-chon').getAttribute('data-ngay')) === '2026-12-09');
  await p.click('[data-khoang="thang-truoc"]');
  await choTom('Không có mã nào'); await choNap(p);
  k0 = await kh();
  kiem('bấm "Tháng trước" (01/11 – 30/11): không còn mã nào → nói rõ, thẻ + nút chọn khoảng VẪN còn',
    k0.nut === 'Tháng này|Tháng trước*|30 ngày' && k0.tu === '2026-11-01' && k0.den === '2026-11-30' && k0.tom === ''
    && sach(await chu(p, '#q-nk-chua-rong')) === 'Không có mã nào vào hộp trong 01/11 – 30/11 mà chưa nhập kho.', JSON.stringify(k0));
  await p.fill('#q-nk-tu', '2026-10-01');
  await choTom('7 SP'); await choNap(p);
  k0 = await kh();
  kiem('tự chọn ngày bắt đầu 01/10 (tới 30/11): 1 mã · 7 sp, không nút bấm sẵn nào sáng, địa chỉ ghi khoảng',
    k0.nut === 'Tháng này|Tháng trước|30 ngày' && k0.tom === '1 MÃ · 7 SP (01/10 – 30/11)' && k0.dong === 'TP-LA 7'
    && p.url().endsWith('#/nhap-kho?tu=2026-10-01&den=2026-11-30'), `${JSON.stringify(k0)} ${p.url()}`);
  const truocSai = (await goiNk()).length;
  await p.fill('#q-nk-den', '2026-09-30');
  await ngu(400);
  kiem('ngày kết thúc trước ngày bắt đầu: báo ngay tại chỗ, KHÔNG gọi máy chủ, địa chỉ và số đang xem giữ nguyên',
    sach(await chu(p, '#q-nk-khoang-loi')) === 'Ngày bắt đầu phải trước hoặc trùng ngày kết thúc.' && (await goiNk()).length === truocSai
    && p.url().endsWith('tu=2026-10-01&den=2026-11-30') && (await kh()).dong === 'TP-LA 7', `${await chu(p, '#q-nk-khoang-loi')} ${p.url()}`);
  await p.fill('#q-nk-den', '2026-10-31');
  await choTom('(01/10 – 31/10)'); await choNap(p);
  kiem('sửa lại ngày kết thúc 31/10: lời báo biến mất, 1 mã · 7 sp (01/10 – 31/10)', (await kh()).tom === '1 MÃ · 7 SP (01/10 – 31/10)'
    && !(await p.locator('#q-nk-khoang-loi').isVisible()), JSON.stringify(await kh()));
  await o('2026-12-08').click();
  await p.waitForFunction(() => document.querySelector('.sx-q-ngay-ct .sx-q-h2')?.textContent.includes('08/12/2026'));
  await choNap(p);
  kiem('bấm ngày khác trên lịch: khoảng đang xem giữ nguyên', (await kh()).tom === '1 MÃ · 7 SP (01/10 – 31/10)' && p.url().includes('tu=2026-10-01') && p.url().includes('ngay=2026-12-08'), p.url());
  kiem('lối sang ngày của phiếu chờ duyệt cũng mang theo khoảng', (await p.locator('#q-nk-cho [data-phieu="NK-4"]').getAttribute('href')) === '#/nhap-kho?ngay=2026-11-20&tu=2026-10-01&den=2026-10-31');
  await p.click('#q-nap');
  await choNap(p);
  kiem('bấm 🔄 Nạp dữ liệu: vẫn khoảng đó', (await kh()).tom === '1 MÃ · 7 SP (01/10 – 31/10)' && (await goiNk()).pop().args.tu === '2026-10-01');
  await mo(p, '#/nhap-kho?tu=2026-10-01&den=2026-10-31');
  k0 = await kh();
  kiem('mở lại bằng địa chỉ có khoảng: vào thẳng khoảng đó', k0.tom === '1 MÃ · 7 SP (01/10 – 31/10)' && k0.tu === '2026-10-01' && k0.den === '2026-10-31', JSON.stringify(k0));
  await p.click('[data-khoang="thang-nay"]');
  await choTom('62 SP'); await choNap(p);
  kiem('bấm "Tháng này": về 2 mã · 62 sp, địa chỉ hết mang khoảng', (await kh()).tom === '2 MÃ · 62 SP (01/12 – 09/12)' && !p.url().includes('tu=') && !p.url().includes('den='), p.url());
  await mo(p, '#/nhap-kho?tu=2025-12-09&den=2026-12-09');
  kiem('khoảng dài đúng 366 ngày, vắt qua hai năm: xem được và ghi kèm NĂM (09/12/2025 – 09/12/2026)', (await kh()).tu === '2025-12-09' && (await kh()).tom === '2 MÃ · 101 SP (09/12/2025 – 09/12/2026)'
    && (await p.locator('.sx-error-box').count()) === 0, JSON.stringify(await kh()));
  for (const sai of ['?tu=abc&den=2026-12-09', '?tu=2026-12-09&den=2026-12-01', '?tu=2020-01-01&den=2026-12-09', '?tu=2025-12-08&den=2026-12-09', '?tu=2026-12-01']) {
    await mo(p, `#/nhap-kho${sai}`);
    k0 = await kh();
    kiem(`địa chỉ gõ tay hỏng (${sai}): không trắng màn — về Tháng này`, k0.nut === 'Tháng này*|Tháng trước|30 ngày' && k0.tom === '2 MÃ · 62 SP (01/12 – 09/12)'
      && (await p.locator('.sx-error-box').count()) === 0, JSON.stringify(k0));
  }
  await post('/__test/tran', { no: 1 });
  await mo(p, '#/nhap-kho?tu=2026-11-10&den=2026-12-09');
  k0 = await kh();
  kiem('không tính được (khotp hỏng): thẻ báo "chưa tính được", nút khoảng + ô ngày vẫn đúng khoảng đang hỏi, lịch vẫn chạy',
    sach(await chu(p, '#q-nk-chua-loi')).startsWith('Chưa tính được mục này') && k0.nut === 'Tháng này|Tháng trước|30 ngày*' && k0.tu === '2026-11-10'
    && k0.den === '2026-12-09' && (await soO('2026-12-07')) === '60', JSON.stringify(k0));
  await mo(p, '#/nhap-kho');
  k0 = await kh();
  kiem('không tính được + chưa chọn khoảng: ô ngày vẫn hiện Tháng này (01/12 → 09/12)', k0.nut === 'Tháng này*|Tháng trước|30 ngày'
    && k0.tu === '2026-12-01' && k0.den === '2026-12-09' && (await p.locator('#q-nk-chua-loi').count()) === 1, JSON.stringify(k0));
  await mo(p, '#/nhap-kho?tu=2026-11-10&den=2026-12-09');
  await post('/__test/tran', { no: 0 });
  await p.click('#q-nap');
  await choTom('94 SP'); await choNap(p);
  kiem('khotp chạy lại + 🔄 Nạp dữ liệu: số hiện lại (2 mã · 94 sp)', (await kh()).tom === '2 MÃ · 94 SP (10/11 – 09/12)');
  kiem('360px: thẻ chọn khoảng không làm tràn ngang, hai ô ngày nằm gọn trong thẻ', (await tranNgang(p)) <= 0
    && await p.evaluate(() => { const t = document.querySelector('#q-nk-the-chua').getBoundingClientRect(); return [...document.querySelectorAll('#q-nk-tu, #q-nk-den, #q-nk-khoang')].every((e) => { const r = e.getBoundingClientRect(); return r.left >= t.left && r.right <= t.right && r.height >= 44; }); }), String(await tranNgang(p)));
  await chup(p, 'qlsx-nhapkho-khoang-360');

  console.log('-- Lương: công khoán --');
  await mo(p, '#/luong');
  kiem('mặc định mở Công khoán', (await p.locator('.sx-q-chon-dang').innerText()) === 'Công khoán' && (await p.locator('.sx-q-chon-dang').getAttribute('aria-selected')) === 'true');
  kiem('dải tổng: thực nhận 501.000 đ · thu nhập 516.500 đ · duyệt 1/3', sach(await chu(p, '[data-q-man="luong"] .sx-q-dai')) === 'THỰC NHẬN 501.000 đ TỔNG THU NHẬP 516.500 đ ĐÃ DUYỆT 1/3', await chu(p, '[data-q-man="luong"] .sx-q-dai'));
  kiem('cảnh báo phiếu nợ đơn giá', (await chu(p, '[data-q-man="luong"] .sx-warn-text')).includes('1 phiếu còn dòng 0 đồng đang nợ đơn giá'));
  let ds = (await cacChu(p, '#q-luong-ds .sx-pl-dong')).map(sach);
  kiem('3 phiếu; phiếu đã huỷ (Cúc 9.999.999) và tháng 11 không lọt', ds.length === 3 && !ds.some((s) => s.includes('Cúc') || s.includes('9.999.999') || s.includes('5.000.000')), ds.join('|'));
  kiem('dòng An: nháp · nợ giá · SP 288.000 đ · 3 công → 300.000 đ', ds.includes('Nguyễn Thị An nháp nợ giá SP 288.000 đ · 3 công 300.000 đ'), ds.join('|'));
  kiem('dòng Bình: đã duyệt → 200.000 đ', ds.includes('Trần Văn Bình đã duyệt SP 177.500 đ · 2 công 200.000 đ'), ds.join('|'));
  kiem('tên nhân viên chứa HTML hiện nguyên văn', ds.some((s) => s.startsWith('Bánh <img src=x onerror="window.__xss=1"> lạ')) && (await p.locator('#sx-app img').count()) === 0);
  // tìm
  truoc = (await nhatKy()).length;
  await p.fill('#q-tim', 'BINH');
  ds = (await cacChu(p, '#q-luong-ds .sx-pl-dong')).map(sach);
  kiem('tìm "BINH" (không dấu, chữ hoa) → chỉ Trần Văn Bình', ds.length === 1 && ds[0].startsWith('Trần Văn Bình'), ds.join('|'));
  kiem('dòng trạng thái: Tìm “BINH”: 1 / 3 người', sach(await chu(p, '#q-tim-tt')) === 'Tìm “BINH”: 1 / 3 người', await chu(p, '#q-tim-tt'));
  kiem('tìm lọc ngay trên số đã có — KHÔNG gọi máy chủ', (await nhatKy()).length === truoc);
  kiem('tìm ghi vào địa chỉ (q=BINH)', p.url().includes('q=BINH'), p.url());
  kiem('tổng trên dải KHÔNG đổi theo ô tìm (vẫn là cả tháng)', sach(await chu(p, '[data-q-man="luong"] .sx-q-dai')).includes('501.000 đ'));
  await p.fill('#q-tim', '00001');
  kiem('tìm theo mã nhân viên "00001" → An', (await cacChu(p, '#q-luong-ds .sx-pl-dong')).map(sach).join('|').startsWith('Nguyễn Thị An'));
  await p.fill('#q-tim', 'khongco');
  kiem('tìm không ra ai: nói rõ, không để trắng', sach(await chu(p, '#q-luong-ds')) === 'Không ai khớp “khongco”.' && sach(await chu(p, '#q-tim-tt')) === 'Tìm “khongco”: 0 / 3 người');
  await p.fill('#q-tim', 'nguyễn thị');
  await p.reload();
  await p.waitForSelector('[data-q-man="luong"]');
  kiem('tải lại trang: ô tìm và kết quả lọc còn nguyên', (await p.inputValue('#q-tim')) === 'nguyễn thị' && (await p.locator('#q-luong-ds .sx-pl-dong').count()) === 1,
    String(await p.locator('#q-luong-ds .sx-pl-dong').count()));
  await p.fill('#q-tim', '');
  kiem('xoá ô tìm: đủ 3 người, dòng trạng thái trống', (await p.locator('#q-luong-ds .sx-pl-dong').count()) === 3 && (await chu(p, '#q-tim-tt')) === '');
  // mở phiếu khoán
  await p.click('#q-luong-ds [data-phieu="PL-AN"]');
  await p.waitForSelector('.sx-modal');
  kiem('phiếu khoán An: tiêu đề nói rõ loại, tháng, còn nháp', sach(await chu(p, '.sx-modal-kicker')).toUpperCase() === 'PHIẾU LƯƠNG CÔNG KHOÁN T12/2026 · NHÁP (TẠM TÍNH)'
    && (await chu(p, '.sx-modal-title')) === 'Nguyễn Thị An', await chu(p, '.sx-modal-kicker'));
  const khoan = (await cacChu(p, '.sx-modal .sx-vh-list >> nth=0 >> .sx-vh-row')).map(sach);
  kiem('các khoản đúng thứ tự phiếu: cộng → tổng thu nhập → trừ → thực nhận', khoan.join('|')
    === 'Lương sản phẩm 288.000 đ|Tiền ăn ca + ăn đêm 20.000 đ|Tổng thu nhập 308.000 đ|Tiền phạt − 8.000 đ|Thực nhận 300.000 đ', khoan.join('|'));
  const thanPhieu = sach(await chu(p, '.sx-modal-body'));
  kiem('sản phẩm trong tháng: sen 160 × 1.200 đ = 192.000 đ; trung thu 20 × ⚠ chưa có giá', thanPhieu.includes('Bánh đậu xanh sen · Máy 160 × 1.200 đ 192.000 đ') && thanPhieu.includes('Bánh trung thu · Tay 20 × ⚠ chưa có giá 0 đ'), thanPhieu);
  kiem('có bảng từng ngày (07/12, 09/12) và lỗi phạt "Hộp móp"', thanPhieu.includes('07/12') && thanPhieu.includes('09/12') && thanPhieu.includes('Hộp móp − 8.000 đ'), thanPhieu);
  kiem('tấm phiếu không rộng hơn màn 360px', (await p.locator('.sx-modal').evaluate((m) => m.scrollWidth - m.clientWidth)) <= 0 && (await tranNgang(p)) <= 0);
  kiem('tấm phiếu dùng font của app (không rơi về font mặc định của trình duyệt)', (await p.locator('.sx-modal-title').evaluate((x) => getComputedStyle(x).fontFamily)).includes('Be Vietnam Pro'));
  await chup(p, 'qlsx-phieukhoan-360');
  await p.click('.sx-modal-close');
  kiem('đóng tấm phiếu', (await p.locator('.sx-modal').count()) === 0);
  await p.click('#q-luong-ds [data-phieu="PL-XSS"]');
  await p.waitForSelector('.sx-modal');
  kiem('phiếu của người tên chứa HTML: tiêu đề là chữ, không chạy mã', (await chu(p, '.sx-modal-title')) === 'Bánh <img src=x onerror="window.__xss=1"> lạ' && (await p.locator('.sx-modal img').count()) === 0);
  await p.click('.sx-modal-close');

  console.log('-- Lương: công nhật (SalaryDay của app ns) --');
  await p.click('.sx-q-chon-nut[data-loai="nhat"]');
  await p.waitForFunction(() => document.querySelector('.sx-q-chon-dang')?.textContent === 'Công nhật');
  await choNap(p);
  kiem('bấm Công nhật: địa chỉ ghi loai=nhat', p.url().includes('loai=nhat'), p.url());
  kiem('dải tổng: thực nhận 6.500.001 đ · thu nhập 6.760.001 đ · duyệt 2/4', sach(await chu(p, '[data-q-man="luong"] .sx-q-dai')) === 'THỰC NHẬN 6.500.001 đ TỔNG THU NHẬP 6.760.001 đ ĐÃ DUYỆT 2/4', await chu(p, '[data-q-man="luong"] .sx-q-dai'));
  ds = (await cacChu(p, '#q-luong-ds .sx-pl-dong')).map(sach);
  kiem('4 phiếu của xưởng', ds.length === 4, ds.join('|'));
  const caTrang = await p.locator('body').innerText();
  kiem('KHÔNG có tên / số của văn phòng ở bất cứ đâu trên trang', !/Phạm Kế Toán|Đỗ Hành Chính|9\.000\.000|8\.000\.000/.test(caTrang));
  kiem('phiếu đã huỷ và tháng 11 không lọt', !/Phiếu Huỷ|7\.777\.777|3\.000\.000/.test(caTrang));
  kiem('dòng Thông: nháp · 8 công · làm thêm 6,5 giờ · bộ phận → 2.810.000 đ', ds.includes('Đào Quang Thông nháp 8 công · làm thêm 6,5 giờ · Sản xuất - HGC 2.810.000 đ'), ds.join('|'));
  kiem('một người hai phiếu: cả hai dòng mang nhãn "trùng phiếu"', ds.filter((s) => s.startsWith('Hoàng Văn Em') && s.includes('trùng phiếu')).length === 2, ds.join('|'));
  kiem('ghi rõ bộ phận không gồm + đây là màn chỉ xem', caTrang.includes('Không gồm bộ phận: Văn phòng.') && caTrang.includes('Chỉ xem.'));
  kiem('không có cảnh báo nợ đơn giá của bên khoán', (await p.locator('[data-q-man="luong"] .sx-warn-text').count()) === 0);
  await chup(p, 'qlsx-luongnhat-360');
  await p.click('#q-luong-ds [data-phieu="SD-THONG"]');
  await p.waitForSelector('.sx-modal');
  const pn = sach(await chu(p, '.sx-modal-body'));
  kiem('phiếu nhật Thông: tiêu đề', sach(await chu(p, '.sx-modal-kicker')).toUpperCase() === 'PHIẾU LƯƠNG CÔNG NHẬT T12/2026 · NHÁP (TẠM TÍNH)' && (await chu(p, '.sx-modal-title')) === 'Đào Quang Thông');
  kiem('phiếu nhật: dải số — thực nhận 2.810.000 đ · ngày công 8/26 · giờ làm thêm 6,5', sach(await chu(p, '.sx-modal .sx-q-dai')) === 'THỰC NHẬN 2.810.000 đ NGÀY CÔNG 8/26 GIỜ LÀM THÊM 6,5', await chu(p, '.sx-modal .sx-q-dai'));
  kiem('phiếu nhật: các khoản', pn.includes('Lương ngày công 2.400.000 đ Lương làm thêm 300.000 đ Tiền ăn ca 160.000 đ Tổng thu nhập 2.860.000 đ Tiền phạt vi phạm − 50.000 đ Thực nhận 2.810.000 đ'), pn);
  const cc = await p.locator('.sx-q-cham-cong tbody tr').evaluateAll((d2) => d2.map((tr) => [...tr.cells].map((c) => c.innerText.replace(/\s+/g, ' ').trim()).join('|')));
  kiem('phiếu nhật: chấm công 3 ngày (ngày 0 công 0 giờ không kê)', cc.join(' / ') === '01/12 · Thứ 3|1| / 02/12 · Thứ 4|1|2,5 / 06/12 · Chủ nhật|0,5|4', cc.join(' / '));
  kiem('phiếu nhật: lỗi phạt + bộ phận + nhắc còn nháp', pn.includes('05/12 · Đi muộn số lượng 2 − 50.000 đ') && pn.includes('Bộ phận: Sản xuất - HGC') && pn.includes('Phiếu còn nháp'), pn);
  kiem('tấm phiếu nhật không rộng hơn màn 360px', (await p.locator('.sx-modal').evaluate((m) => m.scrollWidth - m.clientWidth)) <= 0);
  await p.click('.sx-modal-close');
  // gõ thẳng tên phiếu văn phòng
  const lo = await p.evaluate(async () => {
    const goi1 = async (name) => {
      const r = await fetch('/api/method/sx.api.qlsx.luong_phieu', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ loai: 'nhat', name }) });
      return [r.status, await r.text()];
    };
    return [await goi1('SD-VP'), await goi1('SD-KHONG-CO')];
  });
  kiem('gọi thẳng phiếu văn phòng bằng tên → 404, không có một con số nào trong câu trả lời', lo[0][0] === 404 && !/9000000|Phạm|Kế Toán|Văn phòng/.test(lo[0][1]), JSON.stringify(lo[0]));
  kiem('… trả lời y hệt một phiếu không tồn tại', lo[1][0] === 404 && lo[0][1].replace('SD-VP', 'X') === lo[1][1].replace('SD-KHONG-CO', 'X'), JSON.stringify(lo));
  // cài đặt: hiện hết
  await post('/__test/conf', { sx_qlsx_an_bo_phan: [] });
  await p.click('#q-nap');
  await p.waitForFunction(() => document.querySelectorAll('#q-luong-ds .sx-pl-dong').length === 6);
  kiem('site đặt sx_qlsx_an_bo_phan = [] → Nạp dữ liệu là thấy đủ 6 phiếu, dòng "không gồm bộ phận" biến mất',
    (await p.locator('body').innerText()).includes('Phạm Kế Toán') && !(await p.locator('body').innerText()).includes('Không gồm bộ phận'));
  await post('/__test/conf', {});
  // site không có app ns
  await post('/__test/bang', { thieu: ['SalaryDay', 'SalaryDayDetail', 'SalaryPhat'] });
  await p.click('#q-nap');
  await p.waitForFunction(() => document.body.innerText.includes('chưa có phiếu lương công nhật'));
  kiem('site không có app ns: màn Công nhật nói rõ, không nổ; vẫn chuyển lại Công khoán được', (await p.locator('#q-luong-ds').count()) === 0 && (await p.locator('.sx-q-chon-nut').count()) === 2);
  await mo(p, '#/');
  kiem('site không có app ns: Tổng quan vẫn vẽ, dòng Công nhật báo chưa có', sach((await cacChu(p, '#q-tq-luong .sx-vh-row'))[1]) === 'Công nhật Site này chưa có phiếu lương công nhật (app ns).'
    && sach((await cacChu(p, '#q-tq-luong .sx-vh-row'))[0]).includes('501.000 đ'), (await cacChu(p, '#q-tq-luong .sx-vh-row')).join('|'));
  await post('/__test/bang', { thieu: [] });

  // ═════════════════════════════════════════════════════════════════════════════════════════════════════════
  console.log('-- nút 🔄 Nạp dữ liệu --');
  await datLai();
  await mo(p, '#/ghi-hop');
  await p.click('#q-gh-nguoi details[data-nv="HR-EMP-00001"] summary');
  // phía sau QC vừa chấm thêm: dòng sen của An 100 → 300 hộp
  await sua('SX Bang Vao Hop Item', 'B-1209-i1', { so_hop: 300, thanh_tien: 360000 });
  await ngu(400);
  kiem('phía sau vừa ghi thêm: màn CHƯA tự đổi (vẫn 210) — phải bấm nạp', (await soO('2026-12-09')) === '210');
  await p.evaluate(() => window.scrollTo(0, 400));
  const y0 = await p.evaluate(() => window.scrollY);
  truoc = (await nhatKy()).length;
  await p.click('#q-nap');
  await p.waitForFunction(() => document.querySelector('.sx-lich-o[data-ngay="2026-12-09"] .sx-lich-so')?.textContent === '410');
  await choNap(p);
  kiem('bấm Nạp dữ liệu: ô lịch 210 → 410, dải tháng 555 hộp', (await soO('2026-12-09')) === '410' && sach(await chu(p, '.sx-q-lich .sx-q-dai')).includes('HỘP CẢ THÁNG 555'), await chu(p, '.sx-q-lich .sx-q-dai'));
  kiem('… chi tiết ngày cũng là số mới (410 hộp · 618.500 đ) — không sót phần nào', sach(await chu(p, '.sx-q-ngay-ct .sx-q-dai')) === 'HỘP 410 TIỀN SP + GIỜ 618.500 đ', await chu(p, '.sx-q-ngay-ct .sx-q-dai'));
  goi = (await nhatKy()).slice(truoc);
  kiem('một lần bấm = hỏi lại CẢ tháng lẫn ngày đang mở, mỗi thứ đúng một lượt', goi.map(ten).sort().join(',') === 'ghi_hop_ngay,ghi_hop_thang', goi.map(ten).join(','));
  kiem('giữ chỗ đang đứng: vẫn ngày 09/12, không nhảy về đầu trang', (await o('2026-12-09').getAttribute('aria-current')) === 'date' && (await p.evaluate(() => window.scrollY)) > 0 && y0 > 0, String(await p.evaluate(() => window.scrollY)));
  kiem('có ghi giờ của số đang xem ("Số lúc HH:MM")', /^Số lúc \d\d:\d\d$/.test(await p.locator('#q-nap-luc').textContent()), await p.locator('#q-nap-luc').textContent());
  // nút tắt trong lúc tải, bấm dồn không sinh lượt thừa
  await post('/__test/cham', { method: 'ghi_hop_thang', ms: 700 });
  truoc = (await nhatKy()).length;
  await p.click('#q-nap');
  kiem('đang nạp: nút tắt và đổi chữ "Đang nạp…"', (await p.locator('#q-nap').isDisabled()) && (await chu(p, '#q-nap')) === 'Đang nạp…', await chu(p, '#q-nap'));
  kiem('đang nạp: màn cũ còn nguyên, không chớp trắng', (await p.locator('[data-q-man="ghi-hop"] .sx-lich-o').count()) > 0 && (await p.locator('.sx-boot-loading').count()) === 0);
  await p.locator('#q-nap').click({ force: true }).catch(() => {});
  await p.locator('#q-nap').dispatchEvent('click');
  await choNap(p);
  goi = (await nhatKy()).slice(truoc);
  kiem('bấm dồn 3 lần trong lúc đang nạp: máy chủ chỉ nhận MỘT lượt', goi.filter((m) => ten(m) === 'ghi_hop_thang').length === 1, goi.map(ten).join(','));
  kiem('nạp xong: nút bật lại, chữ về như cũ', !(await p.locator('#q-nap').isDisabled()) && sach(await chu(p, '#q-nap')) === '🔄 Nạp dữ liệu');
  // lỗi lúc nạp: giữ nguyên màn
  await post('/__test/hong', { method: 'ghi_hop_ngay', n: 1 });
  await p.click('#q-nap');
  await p.waitForSelector('.sx-toast', { timeout: 5000 });
  kiem('nạp lỗi: báo "Chưa nạp được dữ liệu mới: …" kèm lý do', sach(await chu(p, '.sx-toast')).includes('Chưa nạp được dữ liệu mới: Máy chủ đang bận (lỗi thử).'), await chu(p, '.sx-toast'));
  kiem('nạp lỗi: màn GIỮ NGUYÊN số đang xem (410), không trắng, không hiện khung lỗi', (await soO('2026-12-09')) === '410' && (await p.locator('#q-man > .sx-error-box').count()) === 0
    && sach(await chu(p, '.sx-q-ngay-ct .sx-q-dai')).includes('618.500 đ'));
  kiem('nạp lỗi: nút bật lại để bấm thử tiếp', !(await p.locator('#q-nap').isDisabled()) && sach(await chu(p, '#q-nap')) === '🔄 Nạp dữ liệu');
  await sua('SX Bang Vao Hop Item', 'B-1209-i1', { so_hop: 100, thanh_tien: 120000 });
  await p.click('#q-nap');
  await p.waitForFunction(() => document.querySelector('.sx-lich-o[data-ngay="2026-12-09"] .sx-lich-so')?.textContent === '210');
  kiem('bấm lại sau lỗi: nạp được, số về 210', true);
  // phản hồi cũ về muộn không đè số mới
  await choNap(p);
  await post('/__test/cham', { method: 'ghi_hop_ngay', ms: 900 });
  await o('2026-12-07').click();                       // lượt A: ngày 07 — máy chủ trả CHẬM
  await ngu(120);
  await o('2026-12-08').dispatchEvent('click');        // lượt B: ngày 08 — trả ngay
  await p.waitForFunction(() => document.querySelector('.sx-q-ngay-ct .sx-q-h2')?.textContent.includes('08/12/2026'));
  await ngu(1300);                                     // chờ câu trả lời của lượt A về tới
  kiem('bấm 07 rồi 08, câu trả lời của 07 về MUỘN: màn vẫn là 08/12 (lượt cũ bị bỏ)', sach(await chu(p, '.sx-q-ngay-ct .sx-q-h2')) === 'Thứ 3, 08/12/2026'
    && sach(await chu(p, '.sx-q-ngay-ct .sx-q-dai')).startsWith('HỘP 85') && p.url().includes('ngay=2026-12-08'), `${await chu(p, '.sx-q-ngay-ct .sx-q-h2')} ${p.url()}`);
  kiem('… và nút không kẹt ở "Đang nạp…"', !(await p.locator('#q-nap').isDisabled()));
  // lỗi ngay lúc mở trang
  await post('/__test/hong', { method: 'tong_quan', n: 1 });
  await p.goto('about:blank');
  await p.goto(`${G}/qlsx#/`);
  await p.waitForSelector('#q-thu-lai');
  kiem('mở trang mà máy chủ lỗi: khung lỗi nói lý do + nút Thử lại (không trắng màn)', sach(await chu(p, '#q-man .sx-error-box')) === 'Máy chủ đang bận (lỗi thử).' && !(await p.locator('#q-nap').isDisabled()));
  await p.click('#q-thu-lai');
  await p.waitForSelector('[data-q-man=""]');
  kiem('bấm Thử lại → vẽ được Tổng quan', (await p.locator('.sx-q-can-dong').count()) === 6);
  // nạp trên màn lương giữ ô tìm
  await mo(p, '#/luong?q=binh');
  await sua('SX Phieu Luong', 'PL-BINH', { luong_thuc_nhan: 250000 });
  await p.click('#q-nap');
  await p.waitForFunction(() => document.querySelector('#q-luong-ds')?.textContent.includes('250.000'));
  kiem('Nạp dữ liệu ở màn Lương: số mới (250.000 đ), ô tìm và bộ lọc còn nguyên', (await p.inputValue('#q-tim')) === 'binh' && (await p.locator('#q-luong-ds .sx-pl-dong').count()) === 1
    && sach(await chu(p, '[data-q-man="luong"] .sx-q-dai')).includes('551.000 đ'), await chu(p, '[data-q-man="luong"] .sx-q-dai'));
  // mất mạng
  await ctx.setOffline(true);
  await p.click('#q-nap');
  await p.waitForFunction(() => [...document.querySelectorAll('.sx-toast')].some((t) => t.textContent.includes('mất mạng')), null, { timeout: 5000 });
  const tMang = (await cacChu(p, '.sx-toast')).map(sach).join(' | ');
  kiem('mất mạng: báo đúng việc (chưa lấy được số mới) — không nói "ghi vào kho"', tMang.includes('Đang mất mạng — chưa lấy được số mới') && !tMang.includes('ghi vào kho'), tMang);
  kiem('mất mạng: màn giữ nguyên số đang xem', (await p.locator('#q-luong-ds .sx-pl-dong').count()) === 1 && (await chu(p, '#q-luong-ds')).includes('250.000'));
  await ctx.setOffline(false);
  await p.click('#q-nap');
  await choNap(p);
  kiem('có mạng lại: nạp bình thường', (await p.locator('#q-luong-ds .sx-pl-dong').count()) === 1);

  // ═════════════════════════════════════════════════════════════════════════════════════════════════════════
  console.log('-- điều hướng, tài khoản, bản cũ --');
  await datLai();
  await mo(p, '#/');
  for (const [ma, nhan] of [['ghi-hop', 'Ghi hộp'], ['nhap-kho', 'Nhập kho'], ['luong', 'Lương'], ['', 'Tổng quan']]) {
    await p.click(`.sx-nav-btn[data-man="${ma}"]`);
    await p.waitForSelector(`[data-q-man="${ma}"]`);
    kiem(`thanh dưới → ${nhan}: địa chỉ #/${ma}, đúng một nút đang sáng`, p.url().endsWith(`#/${ma}`) && (await cacChu(p, '.sx-nav-active')).map(sach).join('|').endsWith(nhan)
      && (await p.locator('.sx-nav-btn[aria-current="page"]').count()) === 1, p.url());
  }
  await p.goBack();
  await p.waitForSelector('[data-q-man="luong"]');
  kiem('nút Quay lại của trình duyệt về màn trước (Lương)', p.url().endsWith('#/luong'));
  await p.evaluate(() => { try { sessionStorage.clear(); } catch (e) { /* */ } });
  await p.goto('about:blank');
  let soLanTai = 0;
  // Đếm LƯỢT XIN TRANG (không đếm sự kiện load: shell tải lại trước khi lượt đầu kịp bắn load).
  const demTai = (r) => { if (r.isNavigationRequest() && r.frame() === p.mainFrame() && new URL(r.url()).pathname === '/qlsx') soLanTai += 1; };
  p.on('request', demTai);
  await p.goto(`${G}/qlsx#/man-la`);
  await p.waitForSelector('[data-q-man=""]', { timeout: 10000 });
  await ngu(500);
  p.off('request', demTai);
  kiem('địa chỉ lạ (#/man-la): tự tải lại ĐÚNG MỘT lần (shell cũ gặp link bản mới) rồi về Tổng quan — không trắng, không lặp',
    p.url().endsWith('#/') && soLanTai === 2 && (await p.evaluate(() => sessionStorage.getItem('sx-qlsx-heal-man-la'))) === '1', `${p.url()} tải ${soLanTai} lần`);
  // menu tài khoản
  kiem('menu tài khoản đóng sẵn', !(await p.locator('.sx-q-menu').isVisible()));
  await p.click('#q-menu');
  kiem('bấm 👤: tên, vai, lối sang /sx, nút Đăng xuất', (await p.locator('.sx-q-menu').isVisible()) && (await chu(p, '.sx-q-menu-ten')).includes('Vũ Quản Lý Xưởng')
    && (await p.locator('.sx-q-menu a[href="/sx"]').count()) === 1 && (await p.locator('#q-dang-xuat').getAttribute('href')) === '/api/method/logout?redirect-to=/login'
    && (await p.locator('#q-menu').getAttribute('aria-expanded')) === 'true');
  kiem('menu nằm gọn trong màn 360px', (await p.locator('.sx-q-menu').evaluate((m) => { const r = m.getBoundingClientRect(); return r.left >= 0 && r.right <= window.innerWidth; })));
  await p.mouse.click(40, 400);
  kiem('bấm ra ngoài: menu đóng', !(await p.locator('.sx-q-menu').isVisible()) && (await p.locator('#q-menu').getAttribute('aria-expanded')) === 'false');
  // handshake bản cũ
  await mo(p, '#/');
  await ngu(1800);
  kiem('build shell khớp build máy chủ: KHÔNG có băng "bản cũ"', (await p.locator('.sx-stale-banner').count()) === 0);
  await post('/__test/build', { build: 'qlsx-999' });
  await mo(p, '#/');
  await p.waitForSelector('.sx-stale-banner', { timeout: 5000 }).catch(() => {});
  kiem('máy chủ đã sang build mới mà trình duyệt còn shell cũ: hiện băng đỏ báo tải lại', (await p.locator('.sx-stale-banner').count()) === 1
    && (await chu(p, '.sx-stale-banner')).includes('bản cũ'));
  await post('/__test/build', { build: null });
  const tep = await p.evaluate(() => performance.getEntriesByType('resource').map((x) => x.name).filter((x) => x.startsWith(window.location.origin) && /\.(js|css)(\?|$)/.test(x)));
  kiem('mọi tệp của trang nạp từ một địa chỉ mang phiên bản, không cần import map (D268)', tep.length >= 9 && !(await p.locator('script[type="importmap"]').count())
    && new Set(tep.map((x) => (/\/sx-assets\/([0-9a-f]{12})\/[\w/-]+\.(js|css)$/.exec(x) || [x, x])[1])).size === 1, tep.join(' '));

  // ═════════════════════════════════════════════════════════════════════════════════════════════════════════
  console.log('-- chỉ đọc + không chạy mã lạ --');
  const het = [...moiLuotGoi, ...await nhatKy()];
  const DOC = ['tong_quan', 'ghi_hop_thang', 'ghi_hop_ngay', 'nhap_kho_thang', 'nhap_kho_ngay', 'luong_thang', 'luong_phieu'];
  kiem('cả bài: portal chỉ gọi 7 method đọc của sx.api.qlsx', het.length > 40 && het.every((m) => m.method.startsWith('sx.api.qlsx.') && DOC.includes(ten(m))), [...new Set(het.map((m) => m.method))].join(','));
  kiem('tên hàng / tên người chứa HTML chưa từng chạy được mã', (await p.evaluate(() => window.__xss)) === undefined);
  await ctx.close();

  // ═════════════════════════════════════════════════════════════════════════════════════════════════════════
  console.log('-- máy tính 1280px --');
  {
    await datLai();
    const { ctx: c2, p: p2 } = await moPhien('ql@x', 1280, 860);
    await mo(p2, '#/ghi-hop');
    const vt = await p2.evaluate(() => {
      const a = document.querySelector('.sx-q-lich').getBoundingClientRect();
      const b = document.querySelector('.sx-q-ngay-ct').getBoundingClientRect();
      return { a: [a.left, a.top, a.right], b: [b.left, b.top, b.right] };
    });
    kiem('lịch và chi tiết ngày đứng CẠNH nhau (không xếp chồng)', Math.abs(vt.a[1] - vt.b[1]) < 2 && vt.b[0] >= vt.a[2], JSON.stringify(vt));
    kiem('SX Quan Ly cũng vào được và thấy đủ số', (await p2.locator('.sx-lich-o[data-ngay="2026-12-09"] .sx-lich-so').innerText()) === '210');
    kiem('1280px: không tràn ngang', (await tranNgang(p2)) <= 0);
    kiem('1280px: thấy giờ của số ở đầu trang', await p2.locator('#q-nap-luc').isVisible());
    await chup(p2, 'qlsx-ghihop-1280');
    await mo(p2, '#/');
    const tq = await p2.evaluate(() => [...document.querySelectorAll('[data-q-man=""] > .sx-q-the')].map((x) => { const r = x.getBoundingClientRect(); return [Math.round(r.left), Math.round(r.top)]; }));
    kiem('Tổng quan: thẻ Ghi hộp và Nhập kho cùng hàng', tq[1][1] === tq[2][1] && tq[2][0] > tq[1][0], JSON.stringify(tq));
    await chup(p2, 'qlsx-tongquan-1280');
    await c2.close();
  }

  kiem('suốt bài: trang không văng lỗi JS nào', loiTrang.length === 0, loiTrang.slice(0, 4).join(' ¦ '));
} catch (e) {
  hong += 1;
  console.log(`  HỎNG bài test văng giữa chừng — ${e.stack || e}`);
} finally {
  await trinhDuyet.close();
  may.kill();
}
xong();
