// D268 — /sx và /qlsx trên iPhone cũ: Chromium thật, giả Safari đời cũ bằng cách bỏ đi những thứ Safari đó chưa có. Phần
// không cần trình duyệt ở scripts/test-maycu.py. Trang là bản thật, máy chủ là scripts/server-maycu.py.
//
//   noi      iOS 13 – 14.4 (chưa có inset, gap của flex, aspect-ratio): hộp thoại phủ kín màn, bảng nằm trọn trong màn và chạm
//            được; ô chọn ngày trong suốt phủ đúng khối ngày; khung ngắm quét mã có hình
//   khe      … mọi màn ở 390, 320 (iPhone SE đời đầu), 1024 px (iPad ngang): hai ô liền nhau không dính nhau, không tràn ngang
//   capnhat  iOS dưới 16.4 (chưa có import map): cập nhật xong thì lần mở ĐẦU đã là bản mới, từ shell tới lib/, components/, CSS;
//            chưa cập nhật gì thì mở lại không tải lại tệp nào; tab mở từ trước lần cập nhật vẫn chạy
//   quacu    iOS dưới 13.4 không đọc được mã của portal: báo đúng lý do, không bảo tải lại
//
// Chạy: node scripts/test-maycu.mjs   (verify.sh gọi sẵn). MAY_CU_NHOM=noi,khe chỉ chạy các nhóm đó (dùng khi thử phá).

import { spawn } from 'node:child_process';
import { cpSync, existsSync, mkdtempSync, readFileSync, rmSync, writeFileSync } from 'node:fs';
import { createRequire } from 'node:module';
import { tmpdir } from 'node:os';
import { dirname, join, resolve } from 'node:path';
import { fileURLToPath } from 'node:url';

const GOC = resolve(dirname(fileURLToPath(import.meta.url)), '..');
const CHON = (process.env.MAY_CU_NHOM || '').split(',').filter(Boolean);
const J = (x) => JSON.stringify(x);
const ngu = (ms) => new Promise((r) => { setTimeout(r, ms); });
let hong = 0;
const kiem = (ten, dk, ct = '') => {
  if (!dk) hong += 1;
  console.log(`  ${dk ? 'ok  ' : 'HỎNG'} ${ten}${ct !== '' && !dk ? ` — ${String(ct).slice(0, 1200)}` : ''}`);
};
const xong = () => {
  console.log(hong ? `MAYCU-JS-HỎNG (${hong})` : 'MAYCU-JS-OK');
  process.exit(hong ? 1 : 0);
};

const PW = '/opt/node22/lib/node_modules/playwright/index.js';
if (!existsSync(PW)) {
  console.log('-- trình duyệt thật: BỎ QUA (máy này không có Playwright) --');
  xong();
}
const { chromium } = createRequire(import.meta.url)(PW);
const CHROME = existsSync('/opt/pw-browsers/chromium') ? { executablePath: '/opt/pw-browsers/chromium' } : {};

// ── máy chủ trên BẢN CHÉP của app: nhóm capnhat sửa mã ngay trong đó ─────────────────────────────────────────────────
const TAM = mkdtempSync(join(tmpdir(), 'sx-maycu-'));
const mayChu = [];
process.on('exit', () => { mayChu.forEach((p) => p.kill()); rmSync(TAM, { recursive: true, force: true }); });
['SIGINT', 'SIGTERM'].forEach((s) => process.on(s, () => process.exit(1)));
/** Bật máy chủ trên thư mục `app` (cổng 0: tự chọn) → { p, goc }. */
function bat(app, cong) {
  const p = spawn('python3', ['-B', join(app, 'scripts/server-maycu.py'), String(cong)], { stdio: ['ignore', 'pipe', 'pipe'] });
  mayChu.push(p);
  let log = '';
  p.stderr.on('data', (d) => { log += d; });
  return new Promise((ok, loi) => {
    p.stdout.on('data', (d) => { const m = /http:\/\/127\.0\.0\.1:\d+/.exec(log += d); if (m) ok({ p, goc: m[0] }); });
    p.on('exit', () => loi(new Error(`server thử dừng — ${log.slice(-600)}`)));
  });
}
async function moMayChu(ten) {
  const app = join(TAM, ten);
  ['sx', 'scripts'].forEach((d) => cpSync(join(GOC, d), join(app, d), { recursive: true, filter: (t) => !t.includes('__pycache__') }));
  const { p, goc } = await bat(app, 0);
  /** Như `bench restart`: mã Python nạp lại, địa chỉ giữ nguyên. */
  const khoiDongLai = async () => {
    p.kill();
    await new Promise((r) => { p.on('exit', r); });
    await bat(app, new URL(goc).port);
  };
  return { goc, app, khoiDongLai };
}

// ── Safari cũ ────────────────────────────────────────────────────────────────────────────────────────────────────────
/** CSS như Safari dưới 14.5 đọc: khối @supports not dành cho máy cũ thì có hiệu lực; khai báo máy đó không hiểu thì bỏ. */
const cssCu = (s) => s.replace(/\/\*[\s\S]*?\*\//g, '')
  .replace(/@supports (not )?\((?:margin-inline: 0|overflow-wrap: anywhere|aspect-ratio: 1)\)/g, (_, khong) => `@supports (color: ${khong ? 'red' : 'khong-co'})`)
  .replace(/(?<=[{;]\s*)(?:inset(?:-inline|-block)?\s*:[^;}]*|aspect-ratio\s*:[^;}]*|overflow-wrap:\s*anywhere|scroll-margin-top\s*:[^;}]*|[\w-]+\s*:[^;{}]*\d[dsl]v[hw]\b[^;}]*);?/g, '');

/** Chạy trước mọi mã của trang: khung flex nào hiện ra cũng bị gỡ gap (khung lưới thì không: máy đó hiểu), nhớ lại khe định đặt. */
const boGap = () => {
  window.__khe = new Map();
  const go = () => document.querySelectorAll('body *').forEach((e) => {
    const s = getComputedStyle(e);
    if (!/flex/.test(s.display) || !(parseFloat(s.rowGap) || parseFloat(s.columnGap))) return;
    window.__khe.set(e, [parseFloat(s.rowGap) || 0, parseFloat(s.columnGap) || 0]);
    e.style.setProperty('row-gap', '0', 'important');
    e.style.setProperty('column-gap', '0', 'important');
  });
  new MutationObserver(go).observe(document, { childList: true, subtree: true, attributes: true, attributeFilter: ['class', 'open', 'hidden'] });
  window.addEventListener('load', go);
};
/** Các cặp ô liền nhau mà dính nhau, trong những khung flex có đặt khe từ 4px. trong: chỉ xem bên trong khung này. */
const doKhe = (trong) => {
  const ds = [...window.__khe].filter(([e]) => e.isConnected && (!trong || e.closest(trong)) && /flex/.test(getComputedStyle(e).display)).map(([e, [dong, ngang]]) => {
    const cot = /column/.test(getComputedStyle(e).flexDirection);
    return { e, cot, khe: cot ? dong : ngang, dong };
  });
  const hop = (n) => { if (n.nodeType === 1) return n.getBoundingClientRect(); const r = document.createRange(); r.selectNodeContents(n); return r.getBoundingClientRect(); };
  const hien = (n) => (n.nodeType === 3 ? n.data.trim() : n.nodeType === 1 && getComputedStyle(n).display !== 'none' && !/absolute|fixed|sticky/.test(getComputedStyle(n).position));
  const ten = (n) => (n.nodeType === 3 ? `"${n.data.trim().slice(0, 14)}"` : `${n.tagName.toLowerCase()}.${n.className}`);
  const dinh = new Set();
  let cap = 0;
  ds.filter((x) => x.khe >= 4 && x.e.getClientRects().length).forEach(({ e, cot, dong }) => {
    const con = [...e.childNodes].filter(hien).map((n) => [n, hop(n)]).filter(([, r]) => r.width && r.height);
    for (let i = 1; i < con.length; i += 1) {
      const [a, x] = con[i - 1];
      const [b, y] = con[i];
      const ngang = !cot && y.top < x.bottom - 1 && y.left >= x.left;
      if (!cot && !ngang && dong < 4) continue;          // đã xuống dòng, mà khung này không đặt khe giữa hai dòng
      cap += 1;
      if ((ngang ? y.left - x.right : y.top - x.bottom) < 3) dinh.add(`${e.className || `(trong ${e.parentElement.className})`}: ${ten(a)} | ${ten(b)}`);
    }
  });
  return { dinh: [...dinh], cap, tran: document.documentElement.scrollWidth - innerWidth };
};

let trinhDuyet;
/** Mở một trang bằng tài khoản quản lý. cu: đọc CSS như Safari dưới 14.5. */
async function mo(goc, duong, { rong = 390, cao = 664, cu = true, truoc = null, cho = '[data-q-man], .sx-view, .sx-qc-than' } = {}) {
  const ctx = await trinhDuyet.newContext({ viewport: { width: rong, height: cao }, isMobile: true, hasTouch: true });
  ctx.setDefaultTimeout(15000);
  const p = await ctx.newPage();
  const loi = [];
  p.on('pageerror', (e) => loi.push(e.message));
  await ctx.route(/^https?:\/\/(?!127\.0\.0\.1[:/])/, (r) => r.abort());
  if (cu) await ctx.addInitScript(boGap);
  if (cu) await ctx.route(/\.css(\?|$)/, async (r) => {
    if (!r.request().url().startsWith(goc)) { await r.fallback(); return; }
    const t = await r.fetch();
    await r.fulfill({ response: t, body: cssCu(await t.text()) });
  });
  if (truoc) await truoc(p);
  await p.goto(`${goc}/__test/dang_nhap?u=ql@x`);
  await p.goto(goc + duong);
  if (cho) {
    await p.waitForSelector(cho);
    await p.waitForFunction(() => !document.querySelector('.sx-boot-loading'));
    await ngu(400);
  }
  return { ctx, p, loi };
}

const MAN_SX = ['ghiso', 'vaohop', 'nhapkho', 'tet', 'quanly', 'qc', 'qc/round/QC-2', 'qc/tiepnhan', 'qc/incidents', 'qc/khacphuc', 'iso', 'iso/xuat', 'tailieu']
  .map((v) => `/sx#/${v}`);
const MAN_QLSX = ['', 'luong', 'nhapkho', 'ghihop'].map((v) => `/qlsx#/${v}`);

// ── noi ──────────────────────────────────────────────────────────────────────────────────────────────────────────────
/** Nền phủ kín màn; bảng nằm trọn trong màn; nút nào trong bảng đang thấy cũng chạm trúng chính nó. */
const xemHop = () => {
  const hop = (e) => { const r = e.getBoundingClientRect(); return [r.left, r.top, r.right, r.bottom].map(Math.round); };
  const nen = [...document.querySelectorAll('.sx-modal-overlay')].pop();
  if (!nen) return { loi: 'không có hộp thoại' };
  const [l, t, r, b] = hop(nen.querySelector('.sx-modal'));
  const nut = [...nen.querySelectorAll('button')].map((e) => [e, hop(e)]).filter(([, o]) => o[3] > o[1] && (o[1] + o[3]) / 2 > t && (o[1] + o[3]) / 2 < b);
  const truot = nut.filter(([e, o]) => !e.contains(document.elementFromPoint((o[0] + o[2]) / 2, (o[1] + o[3]) / 2))).map(([e]) => e.textContent.trim().slice(0, 30));
  return { nen: hop(nen).join() === [0, 0, innerWidth, innerHeight].join(), trong: l >= 0 && t >= 0 && r <= innerWidth && b <= innerHeight && r - l > innerWidth * 0.7 && b - t > 80,
    nut: nut.length, truot, keo: nen.querySelector('.sx-modal').scrollWidth - (r - l), hop: [hop(nen), [l, t, r, b]] };
};
const dungHop = (k, it = 1) => !k.loi && k.nen && k.trong && k.nut >= it && !k.truot.length && k.keo <= 0;
/** Ô trong suốt nằm chồng (ô ngày) phải phủ kín khối chứa nó → '' hoặc số đo của hai bên. */
const phuKin = (sel) => {
  const o = document.querySelector(sel);
  const [a, b] = [o, o.offsetParent].map((e) => { const r = e.getBoundingClientRect(); return [r.left, r.top, r.right, r.bottom].map(Math.round); });
  return a.every((x, i) => Math.abs(x - b[i]) <= 2) && b[2] - b[0] > 60 && b[3] - b[1] > 30 ? '' : `${a} / ${b}`;
};
/** Chờ hộp thoại hiện ra và trượt xong. */
const choHop = async (p) => {
  await p.waitForSelector('.sx-modal', { timeout: 5000 }).catch(() => {});
  await p.evaluate(() => Promise.all(document.getAnimations().filter((a) => a.effect.getComputedTiming().iterations < 9).map((a) => a.finished.catch(() => {}))));
};
const HOP = [ // hộp thoại, màn, nút mở, ít nhất mấy cặp ô để đo khe
  ['chọn mùa', '/sx#/qc', '#sx-head-mua', 6],
  ['ghi xử lý sự cố', '/sx#/qc/incidents', '.sx-qc-sc button', 14],
  ['lập phiếu khắc phục', '/sx#/qc/khacphuc', 'button:has-text("+ LẬP PHIẾU")', 5],
];
async function nhomNoi({ goc }, rong, cao) {
  const tag = `[iOS 13 – 14.4, ${rong} × ${cao}]`;
  const { ctx, p, loi } = await mo(goc, '/sx#/nhapkho', { rong, cao });
  const nenTrang = await p.evaluate(() => { const s = getComputedStyle(document.querySelector('#sx-app'), '::before'); return [parseFloat(s.width), parseFloat(s.height)]; });
  kiem(`${tag} /sx: nền của trang phủ kín màn hình`, J(nenTrang) === J([rong, cao]), J(nenTrang));
  let k = await p.evaluate(phuKin, '#sx-day-input');
  kiem(`${tag} /sx: ô chọn ngày trong suốt phủ kín khối ngày`, !k, k);
  await p.tap('#sx-day-tag');
  await choHop(p);
  k = await p.evaluate(xemHop);
  kiem(`${tag} /sx: chạm nhãn "lỗi đồng bộ" thì hộp thoại nằm trọn trong màn hình, chạm được`, dungHop(k, 2), J(k));
  await p.tap('.sx-modal-close').catch(() => {});
  kiem(`${tag} … chạm × thì đóng`, !await p.$('.sx-modal'));

  // Khung quét mã: máy ảnh giả của Chromium đưa hình thật
  await p.evaluate(() => { window.location.hash = '#/vaohop'; });
  await p.waitForSelector('#sx-vh-quet');
  await p.tap('#sx-vh-quet');
  await p.waitForFunction(() => document.querySelector('.sx-quet-video')?.videoWidth > 0).catch(() => {});
  await choHop(p);
  k = await p.evaluate(() => ['.sx-quet-khung', '.sx-quet-video', '.sx-quet-o-ngam'].map((s) => {
    const r = document.querySelector(s)?.getBoundingClientRect();
    return r ? [Math.round(r.width), Math.round(r.height), Math.round(r.top)] : null;
  }));
  const [khung, hinh, ngam] = k;
  kiem(`${tag} /sx: khung quét mã cao đúng 4:3, hình của máy ảnh phủ kín khung, ô ngắm vuông nằm trong khung`, !!khung && !!hinh && !!ngam
    && Math.abs(khung[1] / khung[0] - 0.75) < 0.03 && Math.abs(hinh[0] - khung[0]) <= 6 && Math.abs(hinh[1] - khung[1]) <= 6
    && Math.abs(ngam[0] - ngam[1]) <= 2 && ngam[1] > 80 && ngam[2] >= khung[2] && ngam[2] + ngam[1] <= khung[2] + khung[1], J(k));
  k = await p.evaluate(xemHop);
  kiem(`${tag} … hộp thoại quét mã nằm trọn trong màn hình, chạm được`, dungHop(k), J(k));
  kiem(`${tag} /sx: không lỗi JS`, !loi.length, loi.join(' | '));
  await ctx.close();

  for (const [ten, man, nut, it] of HOP) {
    const H = await mo(goc, man, { rong, cao });
    await H.p.locator(nut).first().tap();
    await choHop(H.p);
    k = await H.p.evaluate(xemHop);
    kiem(`${tag} hộp thoại ${ten}: nằm trọn trong màn hình, chạm được, không phải kéo ngang`, dungHop(k), J(k));
    k = await H.p.evaluate(doKhe, '.sx-modal');
    kiem(`${tag} … các ô không dính nhau, không lỗi JS`, !k.dinh.length && k.cap >= it && !H.loi.length, J([k, H.loi]));
    await H.ctx.close();
  }

  const Q = await mo(goc, '/qlsx#/nhapkho', { rong, cao });
  k = await Q.p.evaluate(phuKin, '.sx-q-ngay-o');
  kiem(`${tag} /qlsx: ô chọn ngày trong suốt phủ kín khối ngày`, !k, k);
  await Q.p.evaluate(() => { window.location.hash = '#/luong'; });
  await Q.p.tap('[data-phieu]').catch(() => {});
  await choHop(Q.p);
  k = await Q.p.evaluate(xemHop);
  kiem(`${tag} /qlsx: hộp thoại phiếu lương nằm trọn trong màn hình, chạm được`, dungHop(k), J(k));
  kiem(`${tag} /qlsx: không lỗi JS`, !Q.loi.length, Q.loi.join(' | '));
  await Q.ctx.close();
}

// ── khe ──────────────────────────────────────────────────────────────────────────────────────────────────────────────
async function nhomKhe({ goc }) {
  const tag = '[iOS 13 – 14.4]';
  const dinh = {};
  const tran = {};
  const loiJs = [];
  const tenMuc = [];
  let cap = 0;
  const viec = [390, 320, 1024].flatMap((rong) => [...MAN_SX, ...MAN_QLSX].map((m) => [m, rong]));
  await Promise.all([0, 1, 2].map(async () => {
    for (let v = viec.shift(); v; v = viec.shift()) {
      const [m, rong] = v;
      const { ctx, p, loi } = await mo(goc, m, { rong });
      // Mở mọi khối đang gập: khối gập thì ô bên trong không có chỗ để đo
      await p.evaluate(() => document.querySelectorAll('#sx-app details:not([open]) > summary, #sx-app [aria-expanded="false"]').forEach((e) => e.click()));
      await ngu(250);
      const k = await p.evaluate(doKhe);
      cap += k.cap;
      if (k.dinh.length) dinh[`${m} @${rong}`] = k.dinh;
      if (k.tran > 0) tran[`${m} @${rong}`] = k.tran;
      tenMuc.push(...await p.evaluate(() => [...document.querySelectorAll('.sx-qc-hang .sx-qc-ten')].map((e) => Math.round(e.getBoundingClientRect().width))));
      if (loi.length) loiJs.push(`${m}: ${loi.join(' | ')}`);
      await ctx.close();
    }
  }));
  kiem(`${tag} ${MAN_SX.length + MAN_QLSX.length} màn × ba cỡ máy, ${cap} cặp ô liền nhau: không cặp nào dính nhau`, cap > 2000 && !Object.keys(dinh).length, J([cap, dinh]));
  kiem(`${tag} … không màn nào tràn ngang`, !Object.keys(tran).length, J(tran));
  kiem(`${tag} … tên mục của lượt kiểm rộng từ 70px, không bị hai nút ép`, tenMuc.length > 90 && Math.min(...tenMuc) >= 70, J([tenMuc.length, Math.min(...tenMuc)]));
  kiem(`${tag} … không lỗi JS`, !loiJs.length, loiJs.join(' ‖ '));
}

// ── capnhat ──────────────────────────────────────────────────────────────────────────────────────────────────────────
// KHÔNG chặn đường nào ở đây: route() của Playwright tắt bộ nhớ đệm HTTP, thứ đang cần thử. Địa chỉ ngoài 127.0.0.1 bị trình
// duyệt từ chối ngay từ bước tìm tên.
const TRANG = [
  { duong: '/sx#/nhapkho', khac: '#/ghiso', dau: 'SX_APP', shell: 'shell.js', man: 'views/nhapkho.js', manKhac: 'views/ghiso.js', www: 'sx.py', bien: 'SHELL_BUILD',
    tep: ['lib/api.js', 'lib/dom.js', 'components/toast.js', 'cards/tonkho.js'] },
  { duong: '/qlsx#/', khac: '#/luong', dau: 'QLSX_APP', shell: 'qlsx/app.js', man: 'qlsx/views/tongquan.js', manKhac: 'qlsx/views/luong.js', www: 'qlsx.py', bien: 'QLSX_BUILD',
    tep: ['lib/api.js', 'lib/dom.js', 'components/toast.js', 'qlsx/chung.js'] },
];
async function nhomCapNhat(T) {
  const tag = `[không có import map] ${T.duong.split('#')[0]}`;
  const { goc, app, khoiDongLai } = await moMayChu(`cap-nhat-${T.www}`);
  const b = await chromium.launch({ ...CHROME, args: ['--no-sandbox', '--no-proxy-server', '--host-resolver-rules=MAP * ~NOTFOUND , EXCLUDE 127.0.0.1'] });
  const ctx = await b.newContext({ viewport: { width: 390, height: 664 }, isMobile: true, hasTouch: true });
  ctx.setDefaultTimeout(15000);
  const choVe = async (M) => { await M.p.waitForFunction((x) => window[x] && document.querySelector('[data-q-man], .sx-view') && !document.querySelector('.sx-boot-loading'), T.dau).catch(() => {}); await ngu(400); };
  const moTab = async () => {
    const M = { p: await ctx.newPage(), loi: [], tep: [] };
    M.p.on('pageerror', (e) => M.loi.push(e.message));
    M.p.on('response', (r) => { if (/\.(js|css)(\?|$)/.test(r.url()) && r.url().startsWith(goc)) M.tep.push([r.url().slice(goc.length), r.headers()['cache-control']]); });
    await M.p.goto(goc + T.duong);
    await choVe(M);
    return M;
  };
  /** Trang đang chạy bản nào: dấu bản, các tệp đã tự ghi tên, chữ lấy từ lib/ mới, CSS, băng báo bản cũ. */
  const ban = (M) => M.p.evaluate((x) => ({ dau: window[x]?.build, moi: [...new Set(window.__moi || [])].sort(), chu: window.__chuMoi || '',
    css: getComputedStyle(document.documentElement).getPropertyValue('--ban-moi').trim(), bang: document.querySelector('.sx-stale-banner')?.textContent || '',
    loi: [...document.querySelectorAll('.sx-error-box')].map((e) => e.textContent).filter((s) => /does not provide|Không tải được|Failed to fetch/.test(s)).join() }), T.dau);
  const taiLai = (M) => M.p.evaluate(() => performance.getEntriesByType('resource').filter((x) => /assets\/.+\.(js|css)/.test(x.name) && x.transferSize > 0).map((x) => new URL(x.name).pathname));
  const sua = (tep, ham) => { const t = join(app, 'sx', tep); writeFileSync(t, ham(readFileSync(t, 'utf8'))); };

  const V = await ctx.newPage();
  await V.goto(`${goc}/__test/dang_nhap?u=ql@x`);
  await V.close();
  const A = await moTab();                               // tab này để mở suốt lần cập nhật
  const banA = await ban(A);
  kiem(`${tag}: trình duyệt không có import map vẫn mở được`, !!banA.dau && !A.loi.length && !banA.loi && !await A.p.$('script[type="importmap"]'), J([banA, A.loi]));
  if (!banA.dau) { await b.close(); return; }            // không mở nổi thì các phép dưới chỉ là chờ hết giờ
  kiem(`${tag}: mọi tệp ở cùng một địa chỉ mang phiên bản`, A.tep.length > 10 && new Set(A.tep.map(([u]) => /^\/sx-assets\/([0-9a-f]{12})\//.exec(u)?.[1] || u)).size === 1, J(A.tep.map(([u]) => u).slice(0, 8)));
  let N = await moTab();
  let lai = await taiLai(N);
  kiem(`${tag}: chưa cập nhật gì, mở lại không tải lại tệp nào`, !lai.length && N.tep.length > 10, J(lai));
  await N.p.close();

  // Bản mới: màn đang mở dùng một thứ lib/ vừa có thêm (bản cũ của lib/ mà còn nằm trong máy thì màn hỏng ngay)
  const CAN = [T.shell, T.man, ...T.tep].sort();
  [...CAN, T.manKhac].forEach((t) => sua(`public/sx/${t}`, (s) => `${s}\n(window.__moi = window.__moi || []).push('${t}');\n`));
  sua('public/sx/lib/dom.js', (s) => `${s}export const CHU_MOI = 'chữ của bản mới';\n`);
  sua(`public/sx/${T.man}`, (s) => `import { CHU_MOI } from '${T.man.startsWith('qlsx') ? '../../' : '../'}lib/dom.js';\n${s}window.__chuMoi = CHU_MOI;\n`);
  sua('public/sx/shell.css', (s) => `${s}\n:root { --ban-moi: 1; }\n`);
  sua(`public/sx/${T.shell}`, (s) => s.replace(/const BUILD = '[^']+'/, "const BUILD = 'ban-moi'"));
  sua(`www/${T.www}`, (s) => s.replace(new RegExp(`${T.bien} = "[^"]+"`), `${T.bien} = "ban-moi"`));
  await khoiDongLai();

  N = await moTab();
  let k = await ban(N);
  kiem(`${tag}: cập nhật xong, lần mở ĐẦU: shell, lib/, components/, màn đang mở đều là bản mới`, k.dau === 'ban-moi' && J(k.moi) === J(CAN) && k.chu === 'chữ của bản mới' && !k.loi && !N.loi.length, J([k, N.loi]));
  kiem(`${tag}: … cả CSS`, k.css === '1', J(k));
  await ngu(1800);
  k = await ban(N);
  kiem(`${tag}: … không có băng báo đang chạy bản cũ`, k.bang === '', k.bang);
  await N.p.close();

  // Tab mở từ trước: sang một màn chưa mở bao giờ
  A.tep.length = 0;
  await A.p.evaluate((h) => { window.location.hash = h; }, T.khac);
  await A.p.waitForFunction((t) => (window.__moi || []).includes(t), T.manKhac).catch(() => {});
  await choVe(A);
  k = await ban(A);
  kiem(`${tag}: tab mở từ trước lần cập nhật sang màn chưa mở bao giờ vẫn chạy, tệp của màn đó là bản mới`, k.dau === banA.dau && k.moi.includes(T.manKhac) && !k.moi.includes(T.shell) && !k.loi && !A.loi.length, J([k, A.loi]));
  kiem(`${tag}: … tệp đó không bị giữ lại dưới địa chỉ của phiên bản cũ`, A.tep.some(([u]) => u.endsWith(T.manKhac)) && A.tep.every(([, c]) => c === 'no-cache'), J(A.tep));
  N = await moTab();
  lai = await taiLai(N);
  k = await ban(N);
  kiem(`${tag}: mở lại lần nữa: vẫn bản mới, không tải lại tệp nào`, k.dau === 'ban-moi' && !N.loi.length && !lai.length, J([k, lai]));
  await b.close();
}

// ── quacu ────────────────────────────────────────────────────────────────────────────────────────────────────────────
async function nhomQuaCu({ goc }) {
  for (const [duong, shell, dau] of [['/sx', '/shell.js', 'SX_APP'], ['/qlsx', '/qlsx/app.js', 'QLSX_APP']]) {
    /** Trình duyệt không chạy được shell. khongHieu: vì chưa có ?. và ??; không thì vì tệp không về / đang chạy bản cũ (than). */
    const bang = async (khongHieu, than) => {
      const { ctx, p } = await mo(goc, duong, { cho: null, truoc: async (t) => {
        await t.route((u) => u.pathname.endsWith(shell), (r) => r.fulfill({ contentType: 'text/javascript', body: than }));
        if (khongHieu) await t.addInitScript(() => { const F = window.Function; window.Function = function Gia(...a) { if (/\?\.|\?\?/.test(a.join())) throw new SyntaxError('Unexpected token'); return new F(...a); }; });
      } });
      await ngu(1700);
      const chu = await p.evaluate(() => [...document.querySelectorAll('.sx-stale-banner')].map((x) => x.textContent).join());
      await ctx.close();
      return chu;
    };
    const XOA = "document.querySelectorAll('.sx-boot-loading').forEach((e) => e.remove());";
    let chu = await bang(true, `let x = ;`);
    kiem(`${duong} trên iOS dưới 13.4: nói máy quá cũ, cần iOS 13.4, không bảo tải lại`, /iOS 13\.4 trở lên/.test(chu) && !/tải lại/.test(chu), chu);
    chu = await bang(false, `let x = ;`);
    kiem(`${duong}: tệp hỏng trên máy đời mới: không đổ cho máy cũ`, !/iOS/.test(chu), chu);
    chu = await bang(false, `window.${dau} = { build: 'cu' }; ${XOA}`);
    kiem(`${duong}: đang chạy bản cũ thì vẫn báo tải lại như trước`, /bản cũ.*tải lại/.test(chu), chu);
  }
}

// ── chạy ─────────────────────────────────────────────────────────────────────────────────────────────────────────────
trinhDuyet = await chromium.launch({ ...CHROME, args: ['--no-sandbox', '--use-fake-device-for-media-stream', '--use-fake-ui-for-media-stream'] });
try {
  const co = (n) => !CHON.length || CHON.includes(n);
  const S = co('noi') || co('khe') || co('quacu') ? await moMayChu('chung') : null;
  const viec = [
    ...(co('noi') ? [['noi', () => nhomNoi(S, 390, 664)], ['noi', () => nhomNoi(S, 320, 454)]] : []),
    ...(co('khe') ? [['khe', () => nhomKhe(S)]] : []),
    ...(co('quacu') ? [['quacu', () => nhomQuaCu(S)]] : []),
    ...(co('capnhat') ? TRANG.map((T) => ['capnhat', () => nhomCapNhat(T)]) : []),
  ];
  await Promise.all([0, 1, 2].map(async () => {
    for (let v = viec.shift(); v; v = viec.shift()) {
      const [ten, chay] = v;
      await chay().catch((e) => kiem(`nhóm ${ten} chạy hết`, false, e.stack));
    }
  }));
} finally { await trinhDuyet.close(); }
xong();
