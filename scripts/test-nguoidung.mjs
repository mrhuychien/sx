// D257 — màn Tài khoản xưởng + trang /vao trên Chromium THẬT, chạy API Python THẬT (sx/api/nguoidung.py,
// sx/api/dangnhap.py, sx/www/vao.py) sau scripts/server-nguoidung.py.
//
// Vì sao phải có bài này (test-nguoidung.py đã chốt luật của API): đây là màn quản lý CẤP CHÌA KHOÁ. Hỏng im lặng theo hướng
//   · API trả đúng mà màn bày sai nút (tài khoản Quản lý có nút Link, tài khoản của mình có nút Khoá), sai người
//     (bấm ⋯ ở dòng đang lọc lại ra người khác), sai link (QR của người này, chữ của người kia);
//   · tick 3 người mà chỉ tạo 2, một người lỗi làm mất kết quả của hai người kia, mật khẩu hiện ra rồi mất mà không báo;
//   · link gửi Zalo mở ra đăng nhập nhầm tài khoản đang dùng trên máy, hoặc ô xem trước của Zalo đốt mất mã;
//   · tên nhân viên lạ chèn HTML; màn điện thoại 360px phải kéo ngang.
// Chạy: node scripts/test-nguoidung.mjs   (verify.sh gọi sẵn). SX_SHOT=<thư mục> để chụp ảnh xem bằng mắt.

import { spawn } from 'node:child_process';
import { existsSync } from 'node:fs';
import { createRequire } from 'node:module';
import { dirname, join, resolve } from 'node:path';
import { fileURLToPath } from 'node:url';

const GOC = resolve(dirname(fileURLToPath(import.meta.url)), '..');
let hong = 0;
const kiem = (ten, dk, ct = '') => {
  if (!dk) hong += 1;
  console.log(`  ${dk ? 'ok  ' : 'HỎNG'} ${ten}${ct !== '' && !dk ? ` — ${typeof ct === 'string' ? ct : JSON.stringify(ct)}` : ''}`);
};
const xong = () => {
  console.log(hong ? `NGUOIDUNG-JS-HỎNG (${hong})` : 'NGUOIDUNG-JS-OK');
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

const CONG = 8900 + Math.floor(Math.random() * 200);
const G = `http://127.0.0.1:${CONG}`;
const may = spawn('python3', ['-B', 'scripts/server-nguoidung.py', String(CONG)], { cwd: GOC, stdio: ['ignore', 'pipe', 'pipe'] });
let logMay = '';
may.stdout.on('data', (d) => { logMay += d; });
may.stderr.on('data', (d) => { logMay += d; });
const ngu = (ms) => new Promise((r) => setTimeout(r, ms));
for (let i = 0; i < 60 && !logMay.includes('server-nguoidung:'); i += 1) await ngu(100);
if (!logMay.includes('server-nguoidung:')) {
  console.log(`  HỎNG không bật được server thử — ${logMay.slice(0, 400)}`);
  hong += 1;
  may.kill();
  xong();
}

const post = (duong, than) => fetch(`${G}${duong}`, { method: 'POST', headers: { 'Content-Type': 'application/json' },
  body: JSON.stringify(than) });
const nhatKy = async () => (await (await fetch(`${G}/__test/goi`)).json());
const trangThai = async () => (await (await fetch(`${G}/__test/trang_thai`)).json());
const datLai = () => fetch(`${G}/__test/dat_lai`);
const sua = (than) => post('/__test/sua', than);
const lamHong = (method, n = 1, ma = 500) => post('/__test/hong', { method, n, ma });
const QL = 'quanly@x.com';
const QC = '0955000666@sx.local';
const LUONG = '0911000111@sx.local';
const gon = (s) => (s || '').replace(/\s+/g, ' ').trim();
const SHOT = process.env.SX_SHOT;

const trinhDuyet = await chromium.launch({ executablePath: CHROME, args: ['--no-sandbox'] })
  .catch(() => chromium.launch({ args: ['--no-sandbox'] }));
const loiTrang = [];

async function moPhien(u, { rong = 360, cao = 780, chiaSe = false } = {}) {
  const ctx = await trinhDuyet.newContext({ viewport: { width: rong, height: cao }, deviceScaleFactor: 1 });
  await ctx.grantPermissions(['clipboard-read', 'clipboard-write'], { origin: G }).catch(() => {});
  // Cửa sổ in mở bằng window.open(blob:) — bắt lại địa chỉ để đọc nội dung thẻ; navigator.share chỉ có trên điện thoại
  await ctx.addInitScript((coChiaSe) => {
    window.__MO = [];
    window.open = (dc) => { window.__MO.push(dc); return {}; };
    window.__GUI = [];
    if (coChiaSe) navigator.share = async (d) => { window.__GUI.push(d); };
  }, chiaSe);
  const p = await ctx.newPage();
  p.on('pageerror', (e) => loiTrang.push(`pageerror: ${e.message}`));
  p.on('console', (m) => {
    // 4xx / 5xx CỐ Ý của bài (cổng quyền, lỗi thử) trình duyệt cũng ghi ra console — không phải lỗi của trang
    if (m.type() === 'error' && !/Failed to load resource/.test(m.text())) loiTrang.push(`console: ${m.text()}`);
  });
  if (u) await p.goto(`${G}/__test/dang_nhap?u=${encodeURIComponent(u)}`);
  return { ctx, p };
}
async function moThe(p) {
  await p.goto(`${G}/`);
  await p.waitForFunction(() => window.SAN_SANG, null, { timeout: 10000 });
}
const dong = (p) => p.$$eval('#sx-nd-ds .sx-nd-dong', (ds) => ds.map((d) => ({
  user: d.dataset.user,
  ten: d.querySelector('.sx-vh-name').textContent.replace(/\s+/g, ' ').trim(),
  meta: d.querySelector('.sx-vh-meta').textContent.replace(/\s+/g, ' ').trim(),
  nut: [...d.querySelectorAll('button')].map((b) => b.textContent.replace(/\s+/g, ' ').trim()),
  khoa: d.classList.contains('sx-nd-khoa'),
})));
const chip = (p) => p.$$eval('#sx-nd-loc [data-loc]', (ds) => ds.map((d) => [d.dataset.loc,
  d.textContent.replace(/\s+/g, ' ').trim(), d.getAttribute('aria-pressed')]));
const hop = (p) => p.locator('.sx-modal-overlay').last();
const soHop = (p) => p.locator('.sx-modal-overlay').count();
const tieuDe = async (p) => gon(await hop(p).locator('.sx-modal-head').innerText()).replace(/\s*×$/, '');
const dongHop = async (p) => { await hop(p).locator('.sx-modal-close').click(); };
const xoaToast = (p) => p.evaluate(() => document.querySelectorAll('.sx-toast').forEach((n) => n.remove()));
const toast = async (p) => {
  await p.waitForSelector('.sx-toast', { timeout: 5000 });
  const t = await p.$$eval('.sx-toast', (ds) => ds.map((d) => d.textContent.trim()));
  await xoaToast(p);
  return t.join(' | ');
};
/** Xác nhận hai bước (confirm2Step) ở cửa sổ trên cùng. Trả câu hỏi. */
async function xacNhan(p) {
  const h = hop(p);
  const cau = await h.locator('.sx-modal-msg').innerText();
  await h.locator('.sx-btn-warn').click();
  await h.locator('.sx-btn-danger').click();
  return cau;
}
const nutDong = (p, user, chu) => p.locator(`#sx-nd-ds .sx-nd-dong[data-user="${user}"] button`, { hasText: chu });
const choDong = (p, user, chu) => p.waitForFunction(([u, c]) => {
  const d = document.querySelector(`#sx-nd-ds .sx-nd-dong[data-user="${u}"]`);
  return d && d.textContent.includes(c);
}, [user, chu], { timeout: 5000 });
const tran = (p) => p.evaluate(() => document.documentElement.scrollWidth - window.innerWidth);
// Chờ cửa sổ trượt lên xong rồi mới chụp — không thì ảnh dính lúc còn mờ
const chup = async (p, ten) => {
  if (!SHOT) return;
  await ngu(450);
  await p.screenshot({ path: join(SHOT, `${ten}.png`), fullPage: false });
};
const vaoBang = async (k, doi = 0, dau = {}) => post('/api/method/sx.api.dangnhap.vao', { k, doi }, dau);

try {
  // ══════════════════════════════════════════════════════════════════════════════════════
  console.log('-- danh sách: ai có nút gì --');
  await sua({ op: 'them_user', email: 'admin2@congty.com', ten: 'An Quản Trị', roles: ['System Manager', 'SX Quan Ly'] });
  await sua({ op: 'them_user', email: '0900000009@sx.local', ten: 'Zô Thị Khoá', roles: ['SX Ghi So'], sdt: '0900000009', bat: 0 });
  const { p } = await moPhien(QL, { chiaSe: true });
  await moThe(p);
  let ds = await dong(p);
  kiem('không lỗi lúc vẽ; đủ 6 tài khoản của app, xếp theo tên; tài khoản ngoài app (kế toán, xem lương, khách) không hiện',
    (await p.evaluate(() => window.LOI.length)) === 0
    && ds.map((d) => d.user).join() === ['admin2@congty.com', 'hoso@congty.com', QL, QC, 'thukho@congty.com', '0900000009@sx.local'].join(),
    ds.map((d) => d.user));
  const theo = () => Object.fromEntries(ds.map((d) => [d.user, d]));
  kiem('QC chỉ có vai xưởng: nút 🔗 LINK + ⋯; ghi số, vai, lần vào cuối',
    theo()[QC].nut.join() === '🔗 LINK,⋯' && theo()[QC].meta === '0955000666 · QC vào hộp · vào lần cuối 10/12', theo()[QC]);
  kiem('Quản lý (chính mình): KHÔNG có nút Link — nút Cấp lại; nhãn "bạn"',
    theo()[QL].nut.join() === 'CẤP LẠI,⋯' && theo()[QL].ten === 'Chị Quản Lý bạn', theo()[QL]);
  kiem('thủ kho kiêm vai Desk: không Link (Cấp lại); chưa vào lần nào',
    theo()['thukho@congty.com'].nut.join() === 'CẤP LẠI,⋯' && theo()['thukho@congty.com'].meta === '0966000777 · Thủ kho · chưa vào lần nào',
    theo()['thukho@congty.com']);
  kiem('tài khoản System Manager của người khác: không nút nào, ghi "sửa trong Desk"',
    theo()['admin2@congty.com'].nut.length === 0
    && gon(await p.innerText('.sx-nd-dong[data-user="admin2@congty.com"]')).includes('sửa trong Desk'));
  kiem('tài khoản đã khoá: mờ + nhãn "đã khoá", vẫn bấm ⋯ được để mở lại',
    theo()['0900000009@sx.local'].khoa && theo()['0900000009@sx.local'].ten === 'Zô Thị Khoá đã khoá'
    && theo()['0900000009@sx.local'].nut.includes('⋯'));
  kiem('dòng tóm tắt: tổng số + số người chưa vào lần nào',
    gon(await p.innerText('#sx-nd-tom')).startsWith('6 tài khoản · 3 người chưa vào lần nào ·'), await p.innerText('#sx-nd-tom'));
  kiem('chip lọc có số đếm, mặc định Tất cả', JSON.stringify(await chip(p)) === JSON.stringify([
    ['tat', 'Tất cả 6', 'true'], ['dung', 'Đang dùng 2', 'false'], ['chua', 'Chưa vào lần nào 3', 'false'], ['khoa', 'Đã khoá 1', 'false']]),
  await chip(p));
  kiem('màn điện thoại 360px: không tràn ngang', (await tran(p)) <= 0, String(await tran(p)));
  await chup(p, '1-danh-sach');
  const sm = await moPhien('admin2@congty.com');
  await moThe(sm.p);
  const dsSm = Object.fromEntries((await dong(sm.p)).map((d) => [d.user, d]));
  kiem('System Manager kiêm Quản lý mở màn này: dòng CỦA MÌNH vẫn có Cấp lại + ⋯ (máy chủ cho tự cấp lại mật khẩu), nhãn "bạn"',
    dsSm['admin2@congty.com'].nut.join() === 'CẤP LẠI,⋯' && dsSm['admin2@congty.com'].ten === 'An Quản Trị bạn'
    && dsSm[QC].nut.join() === '🔗 LINK,⋯' && dsSm[QL].ten === 'Chị Quản Lý', dsSm['admin2@congty.com']);
  await sm.ctx.close();

  console.log('\n-- lọc + tìm --');
  await p.click('#sx-nd-loc [data-loc="khoa"]');
  kiem('lọc Đã khoá: đúng một người', (await dong(p)).map((d) => d.user).join() === '0900000009@sx.local'
    && (await chip(p))[3][2] === 'true');
  await p.click('#sx-nd-loc [data-loc="chua"]');
  kiem('lọc Chưa vào lần nào: người đang bật mà chưa đăng nhập (không tính người đã khoá)',
    (await dong(p)).map((d) => d.user).join() === 'admin2@congty.com,hoso@congty.com,thukho@congty.com', await dong(p));
  await p.click('#sx-nd-loc [data-loc="tat"]');
  await p.fill('#sx-nd-tim', 'quyen');
  kiem('tìm không dấu "quyen" ra "Hoàng Thị Quyên"', (await dong(p)).map((d) => d.user).join() === QC);
  // Bấm nút ở dòng ĐANG LỌC phải ra đúng người đó (chỉ số dòng theo danh sách đang hiện, không theo danh sách gốc)
  await p.click('#sx-nd-ds .sx-nd-ba-cham');
  kiem('bấm ⋯ ở dòng đang lọc → đúng người đó', (await tieuDe(p)) === 'TÀI KHOẢN XƯỞNG Hoàng Thị Quyên', await tieuDe(p));
  await dongHop(p);
  await p.click('#sx-nd-ds [data-link]');
  await hop(p).locator('#sx-nd-link').waitFor();
  kiem('bấm 🔗 LINK ở dòng đang lọc → link của đúng người đó', (await tieuDe(p)) === 'LINK ĐĂNG NHẬP Hoàng Thị Quyên', await tieuDe(p));
  await dongHop(p);
  await p.fill('#sx-nd-tim', '0966');
  kiem('tìm theo số điện thoại', (await dong(p)).map((d) => d.user).join() === 'thukho@congty.com');
  await p.click('#sx-nd-ds [data-cap]');
  kiem('bấm CẤP LẠI ở dòng đang lọc → hỏi đúng tên người đó; Quay lại thì chưa đổi gì',
    (await hop(p).locator('.sx-modal-msg').innerText()).includes('Trịnh Thủ Kho (0966000777)')
    && !('thukho@congty.com' in (await trangThai()).mat_khau));
  await hop(p).locator('.sx-btn-ghost').click();
  await p.waitForFunction(() => document.querySelectorAll('.sx-modal-overlay').length === 0);
  await p.fill('#sx-nd-tim', 'emp-00020');
  kiem('tìm theo mã nhân viên', (await dong(p)).map((d) => d.user).join() === QC);
  await p.fill('#sx-nd-tim', 'khongcoai');
  kiem('không ai khớp: nói rõ, không bảng trống trơn', gon(await p.innerText('#sx-nd-rong')) === 'Không có tài khoản nào khớp.');
  await p.fill('#sx-nd-tim', '');

  // ══════════════════════════════════════════════════════════════════════════════════════
  console.log('\n-- ⋯ : việc làm được với từng loại tài khoản --');
  const viec = async (user) => {
    await p.click(`.sx-nd-dong[data-user="${user}"] .sx-nd-ba-cham`);
    const v = await hop(p).locator('[data-viec]').evaluateAll((ds) => ds.map((d) => d.dataset.viec));
    const tom = gon(await hop(p).locator('#sx-nd-tt-tom').innerText());
    const khongLink = await hop(p).locator('#sx-nd-tt-khong-link').count()
      ? gon(await hop(p).locator('#sx-nd-tt-khong-link').innerText()) : '';
    await dongHop(p);
    return { v: v.join(), tom, khongLink };
  };
  let v = await viec(QC);
  kiem('QC: link, cấp lại, đổi vai trò, khoá — KHÔNG có Gỡ (chỉ có vai xưởng); tóm tắt ghi hồ sơ nhân viên',
    v.v === 'link,cap,vai,khoa' && v.tom === 'Tên đăng nhập: 0955000666 · QC vào hộp · Hồ sơ HR-EMP-00020 · Đóng gói - RVHG'
    && v.khongLink === '', v);
  v = await viec('thukho@congty.com');
  kiem('thủ kho kiêm vai Desk: không Link + nói vì sao (kể tên vai); có Gỡ khỏi xưởng',
    v.v === 'cap,vai,khoa,go' && v.khongLink.includes('Stock User'), v);
  v = await viec(QL);
  kiem('chính mình: chỉ Cấp lại (không tự khoá / tự đổi vai / tự gỡ); nói vì sao Quản lý không có link',
    v.v === 'cap' && v.khongLink.includes('Quản lý không có link'), v);
  v = await viec('0900000009@sx.local');
  kiem('tài khoản đang khoá: nút là "Mở khoá", tóm tắt ghi ĐANG KHOÁ', v.v === 'link,cap,vai,khoa' && v.tom.endsWith('ĐANG KHOÁ'), v);

  // ══════════════════════════════════════════════════════════════════════════════════════
  console.log('\n-- link đăng nhập: xem lại, chép, gửi, in, đổi --');
  await nutDong(p, QC, 'LINK').click();
  await hop(p).locator('#sx-nd-link').waitFor();
  const link1 = await hop(p).locator('#sx-nd-link').inputValue();
  kiem('cửa sổ Link: đúng người, link trỏ /vao?k=<mã dài>, có QR, "Chưa ai dùng"',
    (await tieuDe(p)) === 'LINK ĐĂNG NHẬP Hoàng Thị Quyên' && /^https:\/\/test\.rongvanghoanggia\.com\/vao\?k=[\w-]{32,}$/.test(link1)
    && (await hop(p).locator('#sx-nd-qr svg.qr path').count()) === 1
    && gon(await hop(p).locator('#sx-nd-link-dung').innerText()) === 'Chưa ai dùng link này.', link1);
  kiem('QR vừa màn 360px (không tràn ngang cả khi đang mở cửa sổ)', (await tran(p)) <= 0
    && (await hop(p).locator('#sx-nd-qr svg').evaluate((e) => e.getBoundingClientRect().width)) <= 328);
  const mep = await hop(p).evaluate((h) => {
    const o = h.querySelector('#sx-nd-link').getBoundingClientRect();
    const n = h.querySelector('#sx-nd-chep-link').getBoundingClientRect();
    return [Math.round(o.left), Math.round(o.right), Math.round(n.left), Math.round(n.right)];
  });
  kiem('ô link nằm gọn trong cửa sổ (không thò ra ngoài mép phải), thẳng mép với nút Sao chép',
    mep[1] <= 360 && mep[0] === mep[2] && mep[1] === mep[3], mep);
  await chup(p, '2-link');
  await hop(p).locator('#sx-nd-chep-link').click();
  const bao = await toast(p);
  const chep = await p.evaluate(() => navigator.clipboard.readText()).catch(() => '(không đọc được)');
  kiem('Sao chép link: bộ nhớ tạm đúng link, có báo', chep === link1 && bao.includes('Đã chép link'), `${chep} / ${bao}`);
  await hop(p).locator('#sx-nd-gui').click();
  const gui = await p.evaluate(() => window.__GUI);
  kiem('Gửi qua Zalo (máy có bảng chia sẻ): mở bảng chia sẻ với đúng link + tên người',
    gui.length === 1 && gui[0].url === link1 && gui[0].text.includes('Hoàng Thị Quyên'), gui);
  await hop(p).locator('#sx-nd-in').click();
  let the = await p.evaluate(async () => (await fetch(window.__MO[window.__MO.length - 1])).text());
  kiem('In thẻ: tên, vai, QR (SVG), "dùng được nhiều lần", số điện thoại; KHÔNG in mật khẩu (không ai đọc lại được)',
    the.includes('Hoàng Thị Quyên') && the.includes('QC vào hộp') && (the.match(/<svg class="qr"/g) || []).length === 1
    && the.includes('dùng được nhiều lần') && the.includes('0955000666') && the.includes('mật khẩu đang dùng')
    && !the.includes('MỘT lần ·') && !the.includes('class="gt mk"'), the.slice(the.indexOf('<div class="the"'), the.indexOf('<div class="the"') + 400));
  await dongHop(p);
  await nutDong(p, QC, 'LINK').click();
  await hop(p).locator('#sx-nd-link').waitFor();
  kiem('mở lại: ĐÚNG link cũ (tin đã gửi vẫn dùng được)', (await hop(p).locator('#sx-nd-link').inputValue()) === link1);

  // người nhận bấm link trên máy của họ (chưa đăng nhập gì)
  const khach = await moPhien(null);
  await khach.p.goto(link1.replace('https://test.rongvanghoanggia.com', G));
  await khach.p.waitForURL(`${G}/sx`, { timeout: 10000 });
  kiem('người nhận bấm link trên máy mình: vào thẳng /sx bằng ĐÚNG tài khoản của link',
    (await khach.p.innerText('#nguoi')) === QC, await khach.p.innerText('#nguoi'));
  await khach.ctx.close();
  await dongHop(p);
  await nutDong(p, QC, 'LINK').click();
  await hop(p).locator('#sx-nd-link-dung').waitFor();
  kiem('quản lý mở lại: thấy link đã được dùng 1 lần',
    gon(await hop(p).locator('#sx-nd-link-dung').innerText()).startsWith('Đã dùng 1 lần · lần cuối'), await hop(p).locator('#sx-nd-link-dung').innerText());

  await hop(p).locator('#sx-nd-doi-link').click();
  const cauDoi = await xacNhan(p);
  await p.waitForFunction((cu) => { const o = document.querySelectorAll('#sx-nd-link'); return o.length === 1 && o[0].value !== cu; }, link1);
  const link2 = await hop(p).locator('#sx-nd-link').inputValue();
  kiem('Đổi link: hỏi 2 bước (nói rõ link cũ chết, đăng xuất, mật khẩu giữ) → cửa sổ hiện link MỚI, đếm lượt về 0',
    cauDoi.includes('hết dùng NGAY') && cauDoi.includes('Mật khẩu giữ nguyên') && link2 !== link1 && /k=[\w-]{32,}$/.test(link2)
    && gon(await hop(p).locator('#sx-nd-link-dung').innerText()) === 'Chưa ai dùng link này.' && (await soHop(p)) === 1, link2);
  await xoaToast(p);
  const r401 = await vaoBang(link1.split('k=')[1]);
  kiem('… link cũ chết thật (401), link mới vào được', r401.status === 401 && (await vaoBang(link2.split('k=')[1])).status === 200);
  kiem('… và mọi máy của người đó bị đăng xuất', (await trangThai()).phien.some((x) => x[0] === 'xoa_het' && x[1] === QC));
  await dongHop(p);

  await lamHong('link', 1);
  await nutDong(p, QC, 'LINK').click();
  await hop(p).locator('#sx-nd-link-loi').waitFor();
  kiem('máy chủ lỗi lúc lấy link: cửa sổ báo lỗi, không QR rỗng', gon(await hop(p).locator('#sx-nd-link-loi').innerText()).includes('Máy chủ đang bận')
    && (await hop(p).locator('#sx-nd-qr').count()) === 0);
  await dongHop(p);

  // ══════════════════════════════════════════════════════════════════════════════════════
  console.log('\n-- tạo: chọn từ danh sách nhân viên, nhiều người một lượt --');
  await p.click('#sx-nd-them');
  await hop(p).locator('#sx-nd-nv-ds').waitFor();
  const nvDong = () => hop(p).locator('.sx-nd-nv-dong').evaluateAll((ds) => ds.map((d) => ({
    ma: d.querySelector('input').dataset.nv, tat: d.querySelector('input').disabled, chon: d.querySelector('input').checked,
    ten: d.querySelector('.sx-vh-name').textContent.trim(),
    ghi: d.querySelector('.sx-nd-nv-ghi') ? d.querySelector('.sx-nd-nv-ghi').textContent.trim() : '',
  })));
  let nv = await nvDong();
  kiem('mở ô Tạo: mặc định "Chọn từ nhân viên", vai đầu tiên chọn sẵn, nút chưa bấm được',
    (await hop(p).locator('[data-che="nv"]').getAttribute('aria-pressed')) === 'true'
    && (await hop(p).locator('#sx-nd-vai .sx-sp-chip-on').innerText()) === 'QC vào hộp'
    && (await hop(p).locator('#sx-nd-ok').isDisabled()) && (await hop(p).locator('#sx-nd-ok').innerText()) === 'CHỌN NGƯỜI ĐỂ TẠO');
  kiem('người chọn được đứng trước (5), người không chọn được đứng sau + ghi lý do; người đã có tài khoản xưởng không hiện',
    nv.map((x) => x.ma.slice(-5)).join() === '00001,00012,00078,00011,00010,00080,00005,00002,00079'
    && nv.filter((x) => !x.tat).length === 5 && !nv.some((x) => x.ma === 'HR-EMP-00020'), nv.map((x) => x.ma));
  const nvTheo = Object.fromEntries(nv.map((x) => [x.ma.slice(-5), x]));
  kiem('ghi chú từng người: Thông "đã có tài khoản xem lương — gắn", Bình "chưa có số điện thoại", kế toán / số trùng "làm trong Desk"',
    nvTheo['00078'].ghi.includes('gắn thêm vai xưởng') && !nvTheo['00078'].tat && nvTheo['00002'].ghi.includes('chưa có số điện thoại')
    && nvTheo['00002'].tat && nvTheo['00005'].ghi.includes('Desk') && nvTheo['00080'].tat && nvTheo['00079'].tat
    && nvTheo['00001'].ghi === '', nvTheo);
  await hop(p).locator('#sx-nd-nv-tim').fill('quyen');
  nv = await nvDong();
  kiem('tìm người đã có tài khoản xưởng: hiện ra (mờ, không tick được) kèm lý do — quản lý khỏi tưởng thiếu người',
    nv.length === 1 && nv[0].ma === 'HR-EMP-00020' && nv[0].tat && nv[0].ghi === 'đã có tài khoản xưởng', nv);
  await hop(p).locator('#sx-nd-nv-tim').fill('khong co ai');
  kiem('tìm không ra ai: nói rõ', gon(await hop(p).locator('#sx-nd-nv-rong').innerText()) === 'Không có nhân viên nào khớp.');
  await hop(p).locator('#sx-nd-nv-tim').fill('nga');
  await hop(p).locator('[data-nv="HR-EMP-00001"]').check();
  await hop(p).locator('#sx-nd-nv-tim').fill('0977111222');
  await hop(p).locator('[data-nv="HR-EMP-00010"]').check();
  await hop(p).locator('#sx-nd-nv-tim').fill('');
  nv = await nvDong();
  kiem('tick qua hai lượt tìm: cả hai vẫn được chọn khi bỏ ô tìm; nút đếm đúng "TẠO 2 TÀI KHOẢN"',
    nv.filter((x) => x.chon).map((x) => x.ma.slice(-5)).join() === '00001,00010'
    && (await hop(p).locator('#sx-nd-ok').innerText()) === 'TẠO 2 TÀI KHOẢN'
    && gon(await hop(p).locator('#sx-nd-nv-dem').innerText()).toLowerCase() === 'chọn người · đang chọn 2');
  await hop(p).locator('#sx-nd-vai [data-role="SX Ghi So"]').click();
  kiem('ô chọn người trên 360px: không tràn ngang', (await tran(p)) <= 0);
  await chup(p, '3-chon-nhan-vien');
  await hop(p).locator('#sx-nd-ok').click();
  await p.waitForSelector('.sx-nd-kq');
  let kq = await hop(p).locator('.sx-nd-the').evaluateAll((ds) => ds.map((d) => ({
    user: d.dataset.the, chu: d.textContent.replace(/\s+/g, ' ').trim(),
    mk: d.querySelector('.sx-nd-mk') ? d.querySelector('.sx-nd-mk').textContent : '',
  })));
  let tt = await trangThai();
  kiem('kết quả: "Đã tạo 2 tài khoản", mỗi người một thẻ có số + mật khẩu 10 ký tự ĐÚNG với mật khẩu đã đặt trên máy chủ',
    (await tieuDe(p)) === 'ĐÃ TẠO 2 TÀI KHOẢN 2 người' && kq.length === 2
    && kq.map((x) => x.user).join() === '0912345678@sx.local,0977111222@sx.local'
    && kq.every((x) => x.mk.length === 10 && tt.mat_khau[x.user] === x.mk) && kq[0].chu.includes('Nguyễn Thị Nga')
    && kq[0].chu.includes('0912345678') && kq[1].chu.includes('Đặng Thị Hoa') && kq[1].chu.includes('Ghi sổ'), kq);
  kiem('… đúng vai đã chọn SAU khi tick (Ghi sổ, không phải vai mặc định)',
    tt.vai['0912345678@sx.local'].join() === 'SX Ghi So' && tt.vai['0977111222@sx.local'].join() === 'SX Ghi So', tt.vai);
  kiem('… cảnh báo mật khẩu chỉ hiện một lần; nút in đếm đúng số thẻ',
    gon(await hop(p).locator('#sx-nd-kq-canh').innerText()).includes('MỘT LẦN')
    && gon(await hop(p).locator('#sx-nd-in').innerText()) === '⎙ IN 2 THẺ ĐĂNG NHẬP');
  await hop(p).locator('#sx-nd-in').click();
  the = await p.evaluate(async () => (await fetch(window.__MO[window.__MO.length - 1])).text());
  kiem('In 2 thẻ: mỗi người một QR + mật khẩu của CHÍNH người đó',
    (the.match(/<div class="the">/g) || []).length === 2 && (the.match(/<svg class="qr"/g) || []).length === 2
    && kq.every((x) => the.includes(x.mk)) && the.indexOf('Nguyễn Thị Nga') < the.indexOf(kq[0].mk)
    && the.indexOf(kq[0].mk) < the.indexOf('Đặng Thị Hoa') && the.indexOf('Đặng Thị Hoa') < the.indexOf(kq[1].mk));
  await hop(p).locator('#sx-nd-chep').click();
  await toast(p);
  const chepThe = await p.evaluate(() => navigator.clipboard.readText()).catch(() => '');
  kiem('Chép nội dung thẻ: đủ hai người — tên, số, mật khẩu, link', kq.every((x) => chepThe.includes(`Mật khẩu: ${x.mk}`))
    && (chepThe.match(/Link đăng nhập: https:\/\//g) || []).length === 2 && chepThe.includes('Đặng Thị Hoa'), chepThe);
  await chup(p, '4-ket-qua');
  await hop(p).locator('#sx-nd-xong').click();
  kiem('đóng cửa sổ có mật khẩu: hỏi lại trước (mật khẩu không xem lại được)',
    (await soHop(p)) === 2 && (await hop(p).locator('.sx-modal-msg').innerText()).includes('không xem lại được'));
  await xacNhan(p);
  await p.waitForFunction(() => document.querySelectorAll('.sx-modal-overlay').length === 0);
  ds = await dong(p);
  kiem('danh sách tự nạp lại: có hai người mới, có nút Link ngay',
    ds.length === 8 && theo()['0912345678@sx.local'].nut.join() === '🔗 LINK,⋯'
    && theo()['0912345678@sx.local'].meta === '0912345678 · Ghi sổ · chưa vào lần nào', ds.map((d) => d.user));

  console.log('\n-- tạo: một người lỗi không làm mất kết quả của người kia --');
  await p.click('#sx-nd-them');
  await hop(p).locator('[data-nv="HR-EMP-00011"]').check();
  await hop(p).locator('[data-nv="HR-EMP-00012"]').check();
  await lamHong('tao_user', 1);
  await hop(p).locator('#sx-nd-ok').click();
  await p.waitForSelector('#sx-nd-kq-loi');
  kq = await hop(p).locator('.sx-nd-the').evaluateAll((d) => d.map((x) => x.dataset.the));
  kiem('người đầu lỗi máy chủ, người sau vẫn được tạo: ô lỗi ghi TÊN + lý do, thẻ của người tạo được vẫn hiện',
    gon(await hop(p).locator('#sx-nd-kq-loi').innerText()).startsWith('Chưa tạo được 1 người: · Phạm Thị Em — Máy chủ đang bận')
    && kq.join() === '0977111333@sx.local' && (await tieuDe(p)) === 'ĐÃ TẠO TÀI KHOẢN Đào Văn Dũng', await hop(p).locator('#sx-nd-kq-loi').innerText());
  kiem('… một người + link lâu dài: màn kết quả có luôn QR + nút chép link',
    (await hop(p).locator('#sx-nd-qr svg').count()) === 1 && (await hop(p).locator('#sx-nd-chep-link').count()) === 1
    && (await hop(p).locator('#sx-nd-link').inputValue()).includes('/vao?k='));
  await hop(p).locator('#sx-nd-xong').click();
  await xacNhan(p);
  await p.waitForFunction(() => document.querySelectorAll('.sx-modal-overlay').length === 0);

  console.log('\n-- tạo: người đã có tài khoản xem lương → gắn thêm vai --');
  await p.click('#sx-nd-them');
  await hop(p).locator('[data-nv="HR-EMP-00078"]').check();
  await hop(p).locator('#sx-nd-ok').click();
  kiem('hỏi lại TRƯỚC khi làm: kể tên người, nói thêm vào tài khoản đang có, mật khẩu giữ nguyên, link xem lương cũ hết dùng',
    (await soHop(p)) === 2 && (await hop(p).locator('.sx-modal-msg').innerText()).includes('Đào Quang Thông đã có tài khoản xem phiếu lương')
    && (await hop(p).locator('.sx-modal-msg').innerText()).includes('"QC vào hộp"')
    && (await hop(p).locator('.sx-modal-msg').innerText()).includes('mật khẩu giữ nguyên')
    && (await hop(p).locator('.sx-modal-msg').innerText()).includes('Link xem lương'));
  kiem('… chưa xác nhận thì chưa có gì đổi trên máy chủ', (await trangThai()).vai[LUONG].join() === 'NS Cong Nhan'
    && !(await nhatKy()).some((g) => g.args.employee === 'HR-EMP-00078'));
  await xacNhan(p);
  await p.waitForSelector('.sx-nd-kq');
  tt = await trangThai();
  kiem('xác nhận 2 bước → gắn: tiêu đề "Đã gắn vai trò xưởng", ghi "giữ nguyên mật khẩu", KHÔNG cảnh báo mật khẩu một lần, có QR',
    (await tieuDe(p)) === 'ĐÃ GẮN VAI TRÒ XƯỞNG Đào Quang Thông' && (await hop(p).locator('.sx-nd-mk-cu').count()) === 1
    && (await hop(p).locator('#sx-nd-kq-canh').count()) === 0 && (await hop(p).locator('#sx-nd-qr svg').count()) === 1
    && tt.vai[LUONG].join() === 'NS Cong Nhan,SX Vao Hop' && !(LUONG in tt.mat_khau));
  await hop(p).locator('#sx-nd-xong').click();
  await p.waitForFunction(() => document.querySelectorAll('.sx-modal-overlay').length === 0);
  ds = await dong(p);
  kiem('không có mật khẩu trên màn → Đóng là đóng luôn; dòng của Thông có nhãn "+ xem lương"',
    theo()[LUONG].ten === 'Đào Quang Thông + xem lương' && theo()[LUONG].nut.join() === '🔗 LINK,⋯', theo()[LUONG]);

  console.log('\n-- tạo: nhập số điện thoại (người không có hồ sơ) --');
  await p.click('#sx-nd-them');
  await hop(p).locator('[data-che="tay"]').click();
  await hop(p).locator('#sx-nd-sdt').fill('0977111444');
  await hop(p).locator('#sx-nd-sdt').dispatchEvent('change');
  await p.waitForFunction(() => document.querySelector('#sx-nd-ten').value !== '');
  kiem('gõ số có trong hồ sơ nhân viên: tự điền họ tên', (await hop(p).locator('#sx-nd-ten').inputValue()) === 'Phạm Thị Em');
  await hop(p).locator('#sx-nd-sdt').fill('0933000111');
  await hop(p).locator('#sx-nd-ok').click();
  let loiTao = await toast(p);
  kiem('số của tài khoản kế toán: từ chối, kể tên vai, ô Tạo VẪN mở và bấm lại được',
    loiTao.includes('Accounts User') && (await soHop(p)) === 1 && !(await hop(p).locator('#sx-nd-ok').isDisabled()), loiTao);
  await hop(p).locator('#sx-nd-sdt').fill('');
  await hop(p).locator('#sx-nd-ok').click();
  kiem('bỏ trống số: nhắc, không gọi máy chủ', (await toast(p)).includes('Nhập số điện thoại'));
  await hop(p).locator('#sx-nd-sdt').fill('0901 222 333');
  await hop(p).locator('#sx-nd-ten').fill('Bảo Vệ Thuê Ngoài');
  await hop(p).locator('#sx-nd-vai [data-role="SX Bao Ve"]').click();
  await hop(p).locator('#sx-nd-ok').click();
  await p.waitForSelector('.sx-nd-kq');
  kiem('số mới: tạo được, số chuẩn hoá, đúng vai', (await tieuDe(p)) === 'ĐÃ TẠO TÀI KHOẢN Bảo Vệ Thuê Ngoài'
    && (await trangThai()).vai['0901222333@sx.local'].join() === 'SX Bao Ve');
  await hop(p).locator('#sx-nd-xong').click();
  await xacNhan(p);
  await p.waitForFunction(() => document.querySelectorAll('.sx-modal-overlay').length === 0);
  await sua({ op: 'them_user', email: '0911000333@sx.local', ten: 'Ngô Văn Tay', roles: ['NS Cong Nhan'], sdt: '0911000333' });
  await p.click('#sx-nd-them');
  await hop(p).locator('[data-che="tay"]').click();
  await hop(p).locator('#sx-nd-sdt').fill('0911000333');
  await hop(p).locator('#sx-nd-ten').fill('Tên Gõ Tay');
  await hop(p).locator('#sx-nd-ok').click();
  await p.waitForFunction(() => document.querySelectorAll('.sx-modal-overlay').length === 2);
  kiem('số đã có tài khoản xem lương: hỏi lại, báo TÊN CHỦ tài khoản (không phải tên vừa gõ)',
    (await hop(p).locator('.sx-modal-msg').innerText()).includes('tài khoản xem phiếu lương của Ngô Văn Tay')
    && (await trangThai()).vai['0911000333@sx.local'].join() === 'NS Cong Nhan');
  await xacNhan(p);
  await p.waitForSelector('.sx-nd-kq');
  kiem('… xác nhận → gắn vào tài khoản đó', (await tieuDe(p)) === 'ĐÃ GẮN VAI TRÒ XƯỞNG Ngô Văn Tay'
    && (await trangThai()).vai['0911000333@sx.local'].join() === 'NS Cong Nhan,SX Vao Hop' && (await soHop(p)) === 1);
  await hop(p).locator('#sx-nd-xong').click();

  // ══════════════════════════════════════════════════════════════════════════════════════
  console.log('\n-- đổi vai trò --');
  await p.click(`.sx-nd-dong[data-user="${QC}"] .sx-nd-ba-cham`);
  await hop(p).locator('[data-viec="vai"]').click();
  const chonVai = () => hop(p).locator('#sx-nd-vai .sx-sp-chip-on').evaluateAll((d) => d.map((x) => x.dataset.role));
  kiem('mở: vai đang giữ được chọn sẵn', (await chonVai()).join() === 'SX Vao Hop' && (await tieuDe(p)) === 'ĐỔI VAI TRÒ Hoàng Thị Quyên');
  await hop(p).locator('[data-role="SX Vao Hop"]').click();
  kiem('bỏ hết: nút Lưu tắt + chỉ đường Khoá', (await hop(p).locator('#sx-nd-vai-luu').isDisabled())
    && gon(await hop(p).locator('#sx-nd-vai-nhac').innerText()).includes('ít nhất một vai trò'));
  await hop(p).locator('[data-role="SX Thu Kho"]').click();
  await hop(p).locator('[data-role="SX Quan Ly"]').click();
  kiem('chọn thêm Quản lý cho người đang có link: nhắc trước link sẽ hết dùng',
    gon(await hop(p).locator('#sx-nd-vai-nhac').innerText()).includes('link đăng nhập một chạm của người này hết dùng'));
  await hop(p).locator('[data-role="SX Quan Ly"]').click();
  await hop(p).locator('[data-role="SX Vao Hop"]').click();
  await hop(p).locator('#sx-nd-vai-luu').click();
  let bao2 = await toast(p);
  await choDong(p, QC, 'Thủ kho');
  ds = await dong(p);
  kiem('lưu 2 vai: máy chủ đúng 2 vai, dòng ghi cả hai, có báo, cửa sổ đóng',
    (await trangThai()).vai[QC].join() === 'SX Thu Kho,SX Vao Hop' && theo()[QC].meta.includes('Thủ kho, QC vào hộp')
    && bao2.includes('Đã đổi vai trò') && (await soHop(p)) === 0, [theo()[QC], bao2]);
  await p.click('.sx-nd-dong[data-user="hoso@congty.com"] .sx-nd-ba-cham');
  await hop(p).locator('[data-viec="vai"]').click();
  await hop(p).locator('[data-role="SX Ghi So"]').click();
  await hop(p).locator('#sx-nd-vai-luu').click();
  loiTao = await toast(p);
  kiem('tài khoản nhận vai theo Hồ sơ vai trò: báo rõ phải đổi trong Desk, cửa sổ vẫn mở, nút bấm lại được',
    loiTao.includes('Hồ sơ vai trò') && (await soHop(p)) === 1 && !(await hop(p).locator('#sx-nd-vai-luu').isDisabled()), loiTao);
  await dongHop(p);

  console.log('\n-- khoá / mở, cấp lại, gỡ --');
  await p.click(`.sx-nd-dong[data-user="${LUONG}"] .sx-nd-ba-cham`);
  await hop(p).locator('[data-viec="khoa"]').click();
  let cau = await hop(p).locator('.sx-modal-msg').innerText();
  kiem('khoá tài khoản dùng chung: cảnh báo MẤT XEM LƯƠNG, chỉ đường Gỡ khỏi xưởng',
    cau.includes('XEM PHIẾU LƯƠNG') && cau.includes('Gỡ khỏi xưởng') && (await trangThai()).bat[LUONG] === 1);
  await hop(p).locator('.sx-btn-ghost').click();          // Quay lại — không khoá
  await p.waitForFunction(() => document.querySelectorAll('.sx-modal-overlay').length === 0);
  await p.click(`.sx-nd-dong[data-user="${LUONG}"] .sx-nd-ba-cham`);
  await hop(p).locator('[data-viec="go"]').click();
  cau = await xacNhan(p);
  await p.waitForFunction((u) => !document.querySelector(`.sx-nd-dong[data-user="${u}"]`), LUONG);
  tt = await trangThai();
  bao2 = await toast(p);
  kiem('gỡ khỏi xưởng: hỏi 2 bước (nói vẫn xem được lương) → hết vai xưởng, tài khoản vẫn bật, biến khỏi danh sách',
    cau.includes('vẫn xem được phiếu lương') && tt.vai[LUONG].join() === 'NS Cong Nhan' && tt.bat[LUONG] === 1
    && bao2.includes('Đã gỡ'), [cau, bao2]);

  const QC2 = '0912345678@sx.local';
  await p.click(`.sx-nd-dong[data-user="${QC2}"] .sx-nd-ba-cham`);
  await hop(p).locator('[data-viec="khoa"]').click();
  cau = await xacNhan(p);
  await p.waitForSelector(`.sx-nd-dong.sx-nd-khoa[data-user="${QC2}"]`);
  bao2 = await toast(p);
  kiem('khoá tài khoản chỉ dùng cho xưởng: không nhắc gì về lương; dòng mờ + nhãn; chip "Đã khoá" tăng',
    !cau.includes('LƯƠNG') && (await trangThai()).bat[QC2] === 0 && (await chip(p))[3][1] === 'Đã khoá 2'
    && bao2.includes('Đã khoá'), [cau, bao2, await chip(p)]);
  await p.click(`.sx-nd-dong[data-user="${QC2}"] .sx-nd-ba-cham`);
  kiem('⋯ của tài khoản vừa khoá: nút đổi thành "Mở khoá"', (await hop(p).locator('[data-viec="khoa"]').innerText()) === 'Mở khoá');
  await hop(p).locator('[data-viec="khoa"]').click();
  await p.waitForSelector(`.sx-nd-dong[data-user="${QC2}"]:not(.sx-nd-khoa)`);
  bao2 = await toast(p);
  kiem('mở khoá: một chạm, không hỏi; tài khoản bật lại', (await trangThai()).bat[QC2] === 1 && (await soHop(p)) === 0
    && bao2.includes('Đã mở lại'), bao2);

  const mkCu = (await trangThai()).mat_khau[QC2];
  await p.click(`.sx-nd-dong[data-user="${QC2}"] .sx-nd-ba-cham`);
  await hop(p).locator('[data-viec="cap"]').click();
  cau = await xacNhan(p);
  await p.waitForSelector('.sx-nd-kq');
  const mkMoi = await hop(p).locator('.sx-nd-mk').innerText();
  kiem('cấp lại: hỏi 2 bước (mật khẩu + link cũ chết) → mật khẩu MỚI hiện ra đúng với máy chủ, kèm QR link mới',
    cau.includes('MẬT KHẨU MỚI') && cau.includes('link cũ') && mkMoi.length === 10 && mkMoi !== mkCu
    && (await trangThai()).mat_khau[QC2] === mkMoi && (await hop(p).locator('#sx-nd-qr svg').count()) === 1
    && (await tieuDe(p)) === 'ĐÃ CẤP LẠI Nguyễn Thị Nga');
  await dongHop(p);
  await p.click('.sx-nd-dong[data-user="thukho@congty.com"] button[data-cap]');
  cau = await xacNhan(p);
  await p.waitForSelector('.sx-nd-kq');
  kiem('cấp lại cho tài khoản KHÔNG có link (thủ kho kiêm vai Desk): mật khẩu + ghi "mã QR MỘT lần · hết hạn", không QR trên màn; in thẻ ghi MỘT lần',
    !cau.includes('link cũ') && (await hop(p).locator('.sx-nd-mk').innerText()).length === 10
    && gon(await hop(p).locator('.sx-nd-mot-lan').innerText()).startsWith('Mã QR trên thẻ dùng được MỘT lần · hết hạn 29/12')
    && (await hop(p).locator('#sx-nd-qr').count()) === 0);
  await hop(p).locator('#sx-nd-in').click();
  the = await p.evaluate(async () => (await fetch(window.__MO[window.__MO.length - 1])).text());
  kiem('… thẻ in: QR + "dùng được MỘT lần · hết hạn 29/12" + mật khẩu', the.includes('dùng được MỘT lần · hết hạn 29/12')
    && the.includes('class="gt mk"') && (the.match(/<svg class="qr"/g) || []).length === 1 && !the.includes('nhiều lần ·'));
  await dongHop(p);

  // ══════════════════════════════════════════════════════════════════════════════════════
  console.log('\n-- tình huống ngoài lề: lỗi tải, chưa migrate, không có hồ sơ nhân viên, chữ lạ, danh sách dài --');
  await lamHong('danh_sach', 1);
  await moThe(p);
  kiem('máy chủ lỗi lúc mở: ô lỗi + nút Thử lại (không đứng "Đang tải…")',
    gon(await p.innerText('#nd .sx-error-box')).includes('Máy chủ đang bận') && (await p.locator('#sx-nd-thu-lai').count()) === 1);
  await p.click('#sx-nd-thu-lai');
  await p.waitForSelector('#sx-nd-ds .sx-nd-dong');
  kiem('bấm Thử lại: ra danh sách', (await dong(p)).length >= 8);

  await datLai();
  await sua({ op: 'khong_cot', bat: 1 });
  await moThe(p);
  ds = await dong(p);
  kiem('site CHƯA migrate D257: không dòng nào có nút Link (Cấp lại như trước), màn không chết',
    ds.every((d) => !d.nut.includes('🔗 LINK')) && theo()[QC].nut.join() === 'CẤP LẠI,⋯');
  await p.click(`.sx-nd-dong[data-user="${QC}"] .sx-nd-ba-cham`);
  kiem('… ⋯ không có việc "link"', (await hop(p).locator('[data-viec="link"]').count()) === 0);
  await dongHop(p);
  await p.click('#sx-nd-them');
  await hop(p).locator('[data-nv="HR-EMP-00001"]').check();
  await hop(p).locator('#sx-nd-ok').click();
  await p.waitForSelector('.sx-nd-kq');
  kiem('… tạo vẫn chạy, kết quả ghi mã QR MỘT lần (không vẽ link lâu dài)',
    (await hop(p).locator('.sx-nd-mot-lan').count()) === 1 && (await hop(p).locator('#sx-nd-qr').count()) === 0);
  await dongHop(p);

  await datLai();
  await sua({ op: 'khong_bang', thieu: ['Employee'] });
  await moThe(p);
  await p.click('#sx-nd-them');
  kiem('site không có bảng nhân viên: ô Tạo chỉ còn nhập số điện thoại (không có chip chọn cách)',
    (await hop(p).locator('[data-che]').count()) === 0 && (await hop(p).locator('#sx-nd-sdt').count()) === 1);
  await dongHop(p);

  await datLai();
  await sua({ op: 'them_nv', ma: 'HR-EMP-00666', ten: '<img src=x onerror="window.BI_CHEN=1"> Tên Lạ', sdt: '0901000666' });
  await sua({ op: 'them_user', email: 'la@sx.local', ten: '<b id="chen">Đậm</b> & "nháy"', roles: ['SX Ghi So'], sdt: '0901000777' });
  for (let i = 0; i < 35; i += 1) {
    await sua({ op: 'them_user', email: `09020000${String(i).padStart(2, '0')}@sx.local`, ten: `Người ${String(i).padStart(2, '0')}`,
      roles: ['SX Vao Hop'], sdt: `09020000${String(i).padStart(2, '0')}` });
  }
  for (let i = 0; i < 70; i += 1) {
    await sua({ op: 'them_nv', ma: `NV-${String(i).padStart(3, '0')}`, ten: `Công Nhân ${String(i).padStart(3, '0')}`,
      sdt: `09030000${String(i).padStart(2, '0')}` });
  }
  await moThe(p);
  ds = await dong(p);
  kiem('40 tài khoản: vẽ 30 dòng đầu + nút "Xem thêm (còn 10)"', ds.length === 30
    && gon(await p.innerText('#sx-nd-xem-them')) === 'Xem thêm (còn 10)', ds.length);
  await p.click('#sx-nd-xem-them');
  kiem('bấm Xem thêm: đủ 40, nút biến mất', (await dong(p)).length === 40 && (await p.locator('#sx-nd-xem-them').count()) === 0);
  await p.fill('#sx-nd-tim', 'nháy');
  ds = await dong(p);
  kiem('tên tài khoản chứa HTML: hiện nguyên chữ, không thành thẻ', ds.length === 1 && ds[0].ten === '<b id="chen">Đậm</b> & "nháy"'
    && (await p.locator('#chen').count()) === 0, ds[0]);
  await p.click('#sx-nd-ds .sx-nd-ba-cham');
  kiem('… tiêu đề cửa sổ + nhãn nút cũng không bị chèn', (await p.locator('#chen').count()) === 0
    && (await tieuDe(p)).includes('<b id="chen">'));
  await dongHop(p);
  await p.click('#sx-nd-them');
  nv = await nvDong();
  kiem('ô chọn 77 nhân viên: vẽ 60 dòng + nhắc "Còn … người nữa — gõ tên để tìm"', nv.length === 60
    && /^Còn \d+ người nữa — gõ tên để tìm\.$/.test(gon(await hop(p).locator('#sx-nd-nv-con').innerText())), nv.length);
  await hop(p).locator('#sx-nd-nv-tim').fill('tên lạ');
  nv = await nvDong();
  kiem('tên nhân viên chứa <img onerror>: hiện nguyên chữ, script KHÔNG chạy',
    nv.length === 1 && nv[0].ten.startsWith('<img src=x') && !(await p.evaluate(() => window.BI_CHEN))
    && (await hop(p).locator('.sx-nd-nv img').count()) === 0, nv);
  await dongHop(p);
  await p.context().close();

  // ══════════════════════════════════════════════════════════════════════════════════════
  console.log('\n-- trang /vao: bấm link / quét QR --');
  await datLai();
  const ql = await moPhien(QL);
  await moThe(ql.p);
  await nutDong(ql.p, QC, 'LINK').click();
  await hop(ql.p).locator('#sx-nd-link').waitFor();
  const kQC = (await hop(ql.p).locator('#sx-nd-link').inputValue()).split('k=')[1];
  await dongHop(ql.p);
  const truoc = (await trangThai()).phien.length;
  const tho = await fetch(`${G}/vao?k=${kQC}`);
  const html = await tho.text();
  kiem('GET trang /vao (ô xem trước của Zalo, máy không chạy JS): KHÔNG ai được đăng nhập, không cookie phiên, mã không bị ghi lượt dùng',
    tho.status === 200 && !tho.headers.get('set-cookie') && (await trangThai()).phien.length === truoc
    && (await trangThai()).ma.find((m) => m.nguoi_dung === QC).so_lan === 0 && !html.includes(QC) && !html.includes('Quyên'));
  kiem('… phần đầu trang chung chung: không tên ai, không cho máy tìm kiếm, không gửi Referer',
    html.includes('<title>Vào app xưởng</title>') && html.includes('noindex') && html.includes('no-referrer'));

  let k1 = await moPhien(null);
  await k1.p.goto(`${G}/vao?k=${kQC}`);
  await k1.p.waitForURL(`${G}/sx`);
  kiem('máy chưa đăng nhập + link đúng: vào /sx bằng tài khoản của link; bấm Back không quay lại trang có mã (location.replace)',
    (await k1.p.innerText('#nguoi')) === QC && (await k1.p.evaluate(() => history.length)) <= 2);
  await k1.p.goto(`${G}/vao?k=${kQC}`);
  await k1.p.waitForURL(`${G}/sx`);
  kiem('máy ĐANG đăng nhập đúng tài khoản đó bấm lại link: vào thẳng, không hỏi (POST kèm CSRF của phiên — máy chủ thử có kiểm)',
    (await k1.p.innerText('#nguoi')) === QC && (await trangThai()).ma.find((m) => m.nguoi_dung === QC).so_lan === 1);
  await k1.ctx.close();

  await ql.p.goto(`${G}/vao?k=${kQC}`);
  await ql.p.waitForSelector('#sx-vao-doi:not([hidden])');
  kiem('quản lý bấm thử link trên máy mình: HỎI trước — kể tên tài khoản đang dùng và tài khoản của link; chưa đổi gì',
    (await ql.p.innerText('#sx-vao-dang-dung')) === 'Chị Quản Lý' && (await ql.p.innerText('#sx-vao-ten')) === 'Hoàng Thị Quyên'
    && (await ql.p.locator('#sx-vao-giu').getAttribute('href')) === '/sx'
    && !(await trangThai()).phien.some((x) => x[0] === 'xoa_phien'));
  kiem('… trang hỏi vừa màn 360px', (await tran(ql.p)) <= 0);
  await chup(ql.p, '5-vao-hoi-doi');
  await ql.p.click('#sx-vao-giu');
  await ql.p.waitForURL(`${G}/sx`);
  kiem('chọn "Không — giữ tài khoản đang dùng": về /sx, vẫn là quản lý', (await ql.p.innerText('#nguoi')) === QL);
  await ql.p.goto(`${G}/vao?k=${kQC}`);
  await ql.p.waitForSelector('#sx-vao-doi:not([hidden])');
  await ql.p.click('#sx-vao-dong-y');
  await ql.p.waitForURL(`${G}/sx`);
  kiem('chọn "Đăng xuất và vào tài khoản này": phiên quản lý trên máy này bị bỏ, vào bằng tài khoản của link',
    (await ql.p.innerText('#nguoi')) === QC && (await trangThai()).phien.some((x) => x[0] === 'xoa_phien' && x[2] === QL));
  await ql.ctx.close();

  const loiVao = async (dc, cho = '#sx-vao-loi:not([hidden])') => {
    const k = await moPhien(null);
    await k.p.goto(`${G}${dc}`);
    await k.p.waitForSelector(cho);
    const ra = { chu: gon(await k.p.innerText('#sx-vao-loi-chu')), thuLai: await k.p.locator('#sx-vao-thu-lai').isVisible(),
      mk: await k.p.locator('#sx-vao-mat-khau').getAttribute('href'), url: k.p.url(), tran: await tran(k.p) };
    if (dc.includes('sai')) await chup(k.p, '6-vao-loi');
    await k.ctx.close();
    return ra;
  };
  let lv = await loiVao('/vao?k=ma-sai-hoan-toan');
  kiem('mã sai: nói rõ, KHÔNG có nút Thử lại (thử lại vô ích), có lối đăng nhập bằng số điện thoại + mật khẩu về /sx',
    lv.chu.startsWith('Mã này không đúng') && !lv.thuLai && lv.mk === '/login?redirect-to=%2Fsx' && lv.tran <= 0, lv);
  lv = await loiVao('/vao');
  kiem('thiếu mã: nói rõ, không gọi máy chủ', lv.chu.startsWith('Đường dẫn thiếu mã') && !lv.thuLai
    && !(await nhatKy()).some((g) => g.method.endsWith('dangnhap.vao') && !g.co_k), lv);

  // mã MỘT LẦN (Quản lý) qua cùng trang
  await sua({ op: 'them_user', email: 'ql2@x.com', ten: 'Anh Quản Lý Hai', roles: ['SX Quan Ly'], sdt: '0900000002' });
  const ql2 = await moPhien(QL);
  await moThe(ql2.p);
  await ql2.p.click('.sx-nd-dong[data-user="ql2@x.com"] button[data-cap]');
  await xacNhan(ql2.p);
  await ql2.p.waitForSelector('.sx-nd-kq');
  await hop(ql2.p).locator('#sx-nd-in').click();
  const theQl = await ql2.p.evaluate(async () => (await fetch(window.__MO[window.__MO.length - 1])).text());
  await ql2.ctx.close();
  // mã nằm trong QR của thẻ — lấy lại bằng cách hỏi thẳng nhật ký máy chủ là không được (không lưu mã gốc): đọc từ thẻ in
  kiem('thẻ của Quản lý: mã QR một lần (thẻ ghi MỘT lần)', theQl.includes('dùng được MỘT lần'));
  const cap = await (await fetch(`${G}/api/method/sx.api.nguoidung.cap_lai`, { method: 'POST',
    headers: { 'Content-Type': 'application/json', Cookie: `sid=${encodeURIComponent(QL)}`, 'X-Frappe-CSRF-Token': `csrf-${QL}` },
    body: JSON.stringify({ user: 'ql2@x.com' }) })).json();
  const kMot = cap.message.link.split('k=')[1];
  k1 = await moPhien(null);
  await k1.p.goto(`${G}/vao?k=${kMot}`);
  await k1.p.waitForURL(`${G}/sx`);
  kiem('mã một lần: quét lần đầu vào đúng tài khoản', (await k1.p.innerText('#nguoi')) === 'ql2@x.com');
  await k1.ctx.close();
  lv = await loiVao(`/vao?k=${kMot}`);
  kiem('… quét lần hai (máy khác): "đã được dùng rồi", không Thử lại', lv.chu.startsWith('Mã đã được dùng rồi') && !lv.thuLai, lv);

  await lamHong('vao', 1, 429);
  lv = await loiVao(`/vao?k=${kQC}`);
  kiem('quá lượt (429): bảo đợi rồi bấm lại, CÓ nút Thử lại', lv.chu.startsWith('Mở link quá nhiều lần') && lv.thuLai, lv);
  await lamHong('vao', 1, 500);
  lv = await loiVao(`/vao?k=${kQC}`);
  kiem('máy chủ lỗi (500): đọc được câu báo, CÓ nút Thử lại', lv.chu.includes('Máy chủ đang bận') && lv.thuLai, lv);
  const mat = await moPhien(null);
  await mat.p.route('**/api/method/sx.api.dangnhap.vao', (r) => r.abort());
  await mat.p.goto(`${G}/vao?k=${kQC}`);
  await mat.p.waitForSelector('#sx-vao-loi:not([hidden])');
  kiem('mất mạng giữa chừng: nói kiểm tra mạng, CÓ nút Thử lại',
    gon(await mat.p.innerText('#sx-vao-loi-chu')).startsWith('Không kết nối được máy chủ') && (await mat.p.locator('#sx-vao-thu-lai').isVisible()));
  await mat.p.unroute('**/api/method/sx.api.dangnhap.vao');
  await mat.p.click('#sx-vao-thu-lai');
  await mat.p.waitForURL(`${G}/sx`);
  kiem('… có mạng lại, bấm Thử lại: vào được', (await mat.p.innerText('#nguoi')) === QC);
  await mat.ctx.close();

  console.log('\n-- không lỗi JavaScript nào suốt bài --');
  kiem('trang không ném lỗi, console không có error', loiTrang.length === 0, loiTrang.slice(0, 3));
} catch (e) {
  hong += 1;
  console.log(`  HỎNG bài test dừng giữa chừng — ${e.stack || e}`);
  if (logMay.includes('Traceback')) console.log(logMay.slice(-1500));
} finally {
  await trinhDuyet.close();
  may.kill();
}
xong();
