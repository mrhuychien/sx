// D258 — nút DỌN LÔ ĐÃ HẾT HÀNG trên thẻ "Lô cũ chưa có HSD", Chromium thật + CSS thật.
//
// Vì sao phải có bài này (luật của máy chủ đã chốt ở test-lohsd.py): dọn là GHI HSD hàng loạt lên lô — hỏng im lặng
// theo hướng
//   · cửa sổ xem trước bày lô còn hàng / lô tồn cũ lẫn vào nhóm "sẽ ghi", hoặc đếm sai số lô trên nút;
//   · bấm một lần là ghi luôn (không qua hai bước xác nhận), hoặc xem trước đã gọi luôn lệnh dọn;
//   · dọn xong thẻ không vẽ lại — người bấm tưởng chưa ăn, bấm tiếp;
//   · tên mã / tên kho lạ chèn HTML; 620 lô làm cửa sổ dài vô tận; điện thoại 360px phải kéo ngang.
// Máy chủ ở đây là bản GIẢ theo đúng bộ ô của sx.api.lohsd.don_xem / don (test-lohsd.py khoá bộ ô đó).
// Chạy: node scripts/test-donlo.mjs   (verify.sh gọi sẵn). SX_SHOT=<thư mục> để chụp ảnh.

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
  console.log('DONLO-OK');
  process.exit(0);
}

const PUB = join(GOC, 'sx/public/sx');
const TRANG = `<!doctype html><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<link rel="stylesheet" href="/assets/sx/sx/shell.css">
<body><div class="sx-app"><div class="sx-view"><div id="lo"></div></div></div>
<script type="module">
import * as LO from '/assets/sx/sx/cards/lohsd.js';
window.CALLS = [];
window.HONG = {};
// Máy chủ giả CÓ TRẠNG THÁI: dọn xong thì các lô nhóm "ghi" có HSD → biến khỏi danh sách, như máy chủ thật.
const call = async (m, a) => {
  window.CALLS.push([m, a || null]);
  const D = window.DL;
  if (window.HONG[m]) { window.HONG[m] -= 1; throw new Error('Máy chủ đang bận (lỗi thử).'); }
  if (m === 'sx.api.lohsd.danh_sach') {
    const het = D.xem.ghi.length + D.xem.tay.length;
    return { rows: structuredClone(D.rows), con_ton: D.rows.filter((r) => r.ton > 0).length, het_hang: het,
      ton_cu: D.xem.ton_cu.filter((r) => r.kho.length).length };
  }
  if (m === 'sx.api.lohsd.don_xem') return structuredClone(D.xem);
  if (m === 'sx.api.lohsd.don') {
    if (window.KHONG_GHI) return { xong: 0, lo: [], con_lai: {} };
    const lo = D.xem.ghi.map((r) => r.batch);
    D.xem.ghi = [];
    return { xong: lo.length, lo, con_lai: { tay: D.xem.tay.length, con: D.xem.con.length, am: D.xem.am.length,
      ton_cu: D.xem.ton_cu.length } };
  }
  return {};
};
window.ve = async () => {
  const cu = document.getElementById('lo');
  const c = document.createElement('div');
  c.id = 'lo';
  cu.replaceWith(c);
  await LO.render({ container: c, call });
};
window.SAN_SANG = true;
</script>`;

const lo = (batch, ten, them = {}) => ({ batch, item: batch.split('-')[0], ten, dvt: 'Hộp', nsx: '2026-06-01',
  co_nsx: false, hsd: null, kho: [], ...them });
const DL = () => ({
  rows: [{ batch: 'SEN-200826', ten: 'Bánh sen', nsx: '2026-08-20', co_nsx: true, ton: 12, dvt: 'Hộp', goi_y: '2027-05-20' }],
  xem: {
    ghi: [lo('SEN-010626', 'Bánh sen', { hsd: '2027-03-01' }),
      lo('SEN-100726', 'Bánh sen', { nsx: '2026-07-10', co_nsx: true, hsd: '2027-04-10' }),
      lo('LA-01"><i id="chen2">x</i>', '<img src=x onerror="window.BI_CHEN=1"> Tên lạ', { hsd: '2027-03-01' })],
    tay: [lo('CU-010626', 'Bánh cũ')],
    con: [lo('SEN-200826', 'Bánh sen', { nsx: '2026-08-20', co_nsx: true, kho: [{ kho: 'Kho TP - HGC', so: 12 }] }),
      lo('SEN-250826', 'Bánh sen', { kho: [{ kho: 'CH <b id="chen">Tuệ Tĩnh</b>', so: 3 }] }),
      lo('SEN-260826', 'Bánh sen', { kho: [{ kho: '', so: 5 }] })],
    am: [lo('SEN-270826', 'Bánh sen', { kho: [{ kho: 'Kho TP - HGC', so: 4 }, { kho: 'Xưởng - HGC', so: -4 }] })],
    ton_cu: [lo('SEN-TONCU', 'Bánh sen', { kho: [{ kho: 'CH Tuệ Tĩnh - HGC', so: 30 }] }), lo('CU-TONCU-2', 'Bánh cũ')],
  },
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
const nap = async (dl) => {
  await p.evaluate(async (d) => {
    document.querySelectorAll('.sx-modal-overlay, .sx-toast').forEach((n) => n.remove());
    window.DL = d; window.CALLS = []; window.HONG = {}; window.KHONG_GHI = false;
    await window.ve();
  }, dl);
  await p.waitForFunction(() => document.querySelector('#lo summary.sx-no-tom') || document.getElementById('lo').style.display === 'none');
};
const goi = (m) => p.evaluate((x) => window.CALLS.filter(([y]) => y === x).length, m);
const hop = () => p.locator('.sx-modal-overlay').last();
const soHop = () => p.locator('.sx-modal-overlay').count();
const nhomXem = () => hop().evaluate((h) => Object.fromEntries(
  ['lh-don-ghi', 'lh-don-tay', 'lh-don-con', 'lh-don-am', 'lh-don-ton-cu'].map((id) => {
    const t = h.querySelector(`#${id}`);
    if (!t) return [id, null];
    let ds = t.nextElementSibling;
    while (ds && !ds.classList.contains('sx-vh-list')) ds = ds.nextElementSibling;
    return [id, { tieuDe: t.textContent.replace(/\s+/g, ' ').trim(),
      dong: [...ds.querySelectorAll('.sx-vh-row')].map((r) => [r.dataset.lo,
        r.querySelector('.sx-vh-meta').textContent.replace(/\s+/g, ' ').trim()]) }];
  })));
const toast = async () => {
  await p.waitForSelector('.sx-toast', { timeout: 5000 });
  const t = await p.$$eval('.sx-toast', (ds) => ds.map((d) => `${d.classList.contains('sx-toast-err') ? 'LỖI: ' : ''}${d.textContent.trim()}`).join(' | '));
  await p.evaluate(() => document.querySelectorAll('.sx-toast').forEach((n) => n.remove()));
  return t;
};
const tran = () => p.evaluate(() => document.documentElement.scrollWidth - window.innerWidth);

try {
  console.log('-- thẻ: nút dọn + dòng nói về lô tồn cũ --');
  await nap(DL());
  await p.click('#lo summary.sx-no-tom');
  kiem('thẻ có nút DỌN LÔ ĐÃ HẾT HÀNG (đang có lô hết hàng); chưa bấm thì chưa hỏi máy chủ gì về dọn',
    gon(await p.innerText('#lh-don')) === 'DỌN LÔ ĐÃ HẾT HÀNG' && (await goi('sx.api.lohsd.don_xem')) === 0
    && (await goi('sx.api.lohsd.don')) === 0);
  kiem('thẻ nói rõ có 1 lô tồn cũ còn hàng không nằm trong danh sách, và vì sao',
    gon(await p.innerText('#lh-ton-cu')).startsWith('Không kể 1 lô tồn cũ còn hàng')
    && gon(await p.innerText('#lh-ton-cu')).includes('không ghi một HSD cho cả lô'), await p.innerText('#lh-ton-cu'));
  kiem('danh sách của thẻ không có lô tồn cũ', (await p.$$eval('#lh-ds .sx-lh-o', (ds) => ds.map((d) => d.dataset.lo))).join() === 'SEN-200826');
  const d0 = DL(); d0.xem.ghi = []; d0.xem.tay = [];
  await nap(d0);
  await p.click('#lo summary.sx-no-tom');
  kiem('không còn lô hết hàng nào: không bày nút dọn', (await p.locator('#lh-don').count()) === 0);
  const d1 = DL(); d1.xem.ton_cu = [d1.xem.ton_cu[1]];
  await nap(d1);
  await p.click('#lo summary.sx-no-tom');
  kiem('lô tồn cũ đã hết hàng cả: không có dòng nhắc lô tồn cũ', (await p.locator('#lh-ton-cu').count()) === 0);

  console.log('\n-- xem trước --');
  await nap(DL());
  await p.click('#lo summary.sx-no-tom');
  await p.click('#lh-don');
  await hop().locator('#lh-don-ok').waitFor();
  let x = await nhomXem();
  kiem('mở cửa sổ: chỉ gọi XEM TRƯỚC, chưa gọi dọn', (await goi('sx.api.lohsd.don_xem')) === 1 && (await goi('sx.api.lohsd.don')) === 0);
  kiem('nhóm "Sẽ ghi HSD ước tính — 3 lô": đúng 3 lô, mỗi lô ghi ngày vào → HSD sẽ ghi; lô không có NSX ghi "nhập"',
    x['lh-don-ghi'].tieuDe === 'Sẽ ghi HSD ước tính — 3 lô'
    && JSON.stringify(x['lh-don-ghi'].dong.slice(0, 2)) === JSON.stringify([
      ['SEN-010626', 'nhập 01/06/2026 → HSD 01/03/2027 · mã cũ SEN-010626'],
      ['SEN-100726', 'NSX 10/07/2026 → HSD 10/04/2027 · mã cũ SEN-100726']]), x['lh-don-ghi']);
  kiem('nhóm mã chưa khai hạn dùng: tách riêng, không nằm trong nhóm sẽ ghi',
    x['lh-don-tay'].tieuDe === 'Không dọn được: mã chưa khai hạn dùng — 1 lô'
    && x['lh-don-tay'].dong[0][0] === 'CU-010626' && !x['lh-don-ghi'].dong.some((d) => d[0].startsWith('CU-')));
  kiem('nhóm còn hàng: kể kho + số; sổ kho hết mà sổ lô còn thì ghi "sổ lô"',
    x['lh-don-con'].tieuDe === 'Để nguyên: còn hàng — 3 lô'
    && x['lh-don-con'].dong[0][1] === 'còn Kho TP - HGC 12 Hộp · mã cũ SEN-200826'
    && x['lh-don-con'].dong[2][1] === 'còn sổ lô 5 Hộp · mã cũ SEN-260826', x['lh-don-con']);
  kiem('nhóm sổ âm: kể cả kho dương lẫn kho âm', x['lh-don-am'].dong[0][1] === 'Kho TP - HGC 4 · Xưởng - HGC -4 · mã cũ SEN-270826',
    x['lh-don-am']);
  kiem('nhóm lô tồn cũ: lô còn hàng kể kho, lô đã hết ghi "đã hết hàng" — đều để nguyên',
    x['lh-don-ton-cu'].tieuDe === 'Để nguyên: lô tồn cũ — 2 lô'
    && x['lh-don-ton-cu'].dong[0][1] === 'còn CH Tuệ Tĩnh - HGC 30 Hộp · mã cũ SEN-TONCU'
    && x['lh-don-ton-cu'].dong[1][1] === 'đã hết hàng · mã cũ CU-TONCU-2', x['lh-don-ton-cu']);
  kiem('nút đếm ĐÚNG số lô sẽ ghi (3), không phải tổng số lô', gon(await hop().locator('#lh-don-ok').innerText()) === 'DỌN 3 LÔ');
  kiem('nút dọn đứng NGAY dưới nhóm sẽ ghi, trên các nhóm để nguyên (không phải kéo hết danh sách mới thấy)',
    await hop().evaluate((h) => {
      const sau = (a, b) => !!(h.querySelector(a).compareDocumentPosition(h.querySelector(b)) & Node.DOCUMENT_POSITION_FOLLOWING);
      return sau('#lh-don-ghi', '#lh-don-ok') && sau('#lh-don-ok', '#lh-don-tay') && sau('#lh-don-ok', '#lh-don-con');
    }));
  kiem('tên mã / mã lô / tên kho chứa HTML: hiện nguyên chữ, không thành thẻ, script không chạy',
    (await p.locator('#chen').count()) === 0 && (await p.locator('#chen2').count()) === 0
    && x['lh-don-ghi'].dong[2][0] === 'LA-01"><i id="chen2">x</i>' && (await hop().locator('img').count()) === 0
    && !(await p.evaluate(() => window.BI_CHEN))
    && x['lh-don-con'].dong[1][1].includes('CH <b id="chen">Tuệ Tĩnh</b> 3'), x['lh-don-con'].dong[1]);
  kiem('cửa sổ xem trước vừa màn 360px', (await tran()) <= 0, String(await tran()));
  await chup('donlo-1-xem-truoc');

  console.log('\n-- dọn: hai bước xác nhận --');
  await hop().locator('#lh-don-ok').click();
  kiem('bấm DỌN 3 LÔ: chưa ghi — hiện hộp xác nhận nói rõ ghi HSD ƯỚC TÍNH cho 3 lô',
    (await soHop()) === 2 && (await goi('sx.api.lohsd.don')) === 0
    && (await hop().locator('.sx-modal-msg').innerText()).includes('HSD ƯỚC TÍNH cho 3 lô'));
  await hop().locator('.sx-btn-warn').click();
  kiem('bước 1 xong vẫn chưa ghi', (await goi('sx.api.lohsd.don')) === 0);
  await hop().locator('.sx-btn-ghost').click();
  await p.waitForFunction(() => document.querySelectorAll('.sx-modal-overlay').length === 1);
  kiem('Quay lại ở bước 2: không ghi gì, cửa sổ xem trước còn nguyên', (await goi('sx.api.lohsd.don')) === 0
    && (await hop().locator('#lh-don-ok').count()) === 1);
  await p.evaluate(() => { window.HONG['sx.api.lohsd.don'] = 1; });
  await hop().locator('#lh-don-ok').click();
  await hop().locator('.sx-btn-warn').click();
  await hop().locator('.sx-btn-danger').click();
  const baoLoi = await toast();
  kiem('máy chủ lỗi lúc dọn: báo lỗi, hộp xác nhận + cửa sổ xem trước còn đó, nút xác nhận bật lại để bấm tiếp',
    baoLoi === 'LỖI: Máy chủ đang bận (lỗi thử).' && (await soHop()) === 2 && (await p.locator('#lh-don-ok').count()) === 1
    && (await hop().locator('.sx-btn-danger').isEnabled())
    && gon(await hop().locator('.sx-btn-danger').innerText()) === 'XÁC NHẬN LẦN 2 — DỌN LÔ', baoLoi);
  const truocDs = await goi('sx.api.lohsd.danh_sach');
  await hop().locator('.sx-btn-danger').click();
  const bao = await toast();
  await p.waitForFunction(() => document.querySelectorAll('.sx-modal-overlay').length === 0);
  kiem('xác nhận đủ hai bước: gọi dọn đúng MỘT lần (không tính lượt lỗi), không gửi danh sách lô từ máy khách',
    (await goi('sx.api.lohsd.don')) === 2
    && (await p.evaluate(() => window.CALLS.filter(([m]) => m === 'sx.api.lohsd.don').every(([, a]) => a === null))));
  kiem('báo đúng số lô đã ghi, đóng hết cửa sổ, thẻ tải lại danh sách', bao === 'Đã ghi HSD ước tính cho 3 lô đã hết hàng.'
    && (await goi('sx.api.lohsd.danh_sach')) === truocDs + 1, bao);
  await p.waitForFunction(() => document.querySelector('#lo .sx-field-label').textContent.includes('1 lô đã hết hàng'));
  kiem('thẻ vẽ lại vẫn MỞ, số lô đã hết hàng giảm còn 1 (lô mã chưa khai hạn dùng)',
    (await p.evaluate(() => document.querySelector('#lo details').open))
    && gon(await p.innerText('#lo summary .sx-field-label')).toLowerCase() === 'lô cũ chưa có hsd — 1 lô còn tồn · 1 lô đã hết hàng');

  console.log('\n-- không còn gì dọn được / lỗi / danh sách dài --');
  await p.click('#lh-don');
  await hop().locator('#lh-don-rong').waitFor();
  x = await nhomXem();
  kiem('mở lại: nói rõ không còn lô nào dọn được, KHÔNG có nút dọn, các nhóm phải làm tay vẫn liệt kê',
    gon(await hop().locator('#lh-don-rong').innerText()).startsWith('Không có lô đã hết hàng nào dọn được')
    && (await hop().locator('#lh-don-ok').count()) === 0 && x['lh-don-ghi'] === null && x['lh-don-tay'].dong.length === 1);
  await hop().locator('#lh-don-dong').click();
  kiem('nút Đóng đóng cửa sổ', (await soHop()) === 0);
  await p.evaluate(() => { window.HONG['sx.api.lohsd.don_xem'] = 1; });
  await p.click('#lh-don');
  await hop().locator('#lh-don-loi').waitFor();
  kiem('máy chủ lỗi lúc xem trước: ô lỗi trong cửa sổ, không có nút dọn',
    gon(await hop().locator('#lh-don-loi').innerText()).includes('Máy chủ đang bận') && (await hop().locator('#lh-don-ok').count()) === 0);
  await p.evaluate(() => document.querySelectorAll('.sx-modal-overlay').forEach((n) => n.remove()));
  await nap(DL());
  await p.click('#lo summary.sx-no-tom');
  await p.click('#lh-don');
  await hop().locator('#lh-don-ok').waitFor();
  await p.evaluate(() => { window.KHONG_GHI = true; });
  await hop().locator('#lh-don-ok').click();
  await hop().locator('.sx-btn-warn').click();
  await hop().locator('.sx-btn-danger').click();
  const bao0 = await toast();
  await p.waitForFunction(() => document.querySelectorAll('.sx-modal-overlay').length === 0);
  kiem('sổ kho đổi giữa lúc xem và lúc bấm (máy chủ ghi 0 lô): báo LỖI nói rõ không lô nào được ghi, không báo "đã ghi"',
    bao0 === 'LỖI: Không lô nào được ghi — sổ kho vừa đổi. Mở lại để xem.', bao0);
  const d2 = DL();
  d2.xem.ghi = Array.from({ length: 620 }, (_, i) => lo(`SEN-X${String(i).padStart(3, '0')}`, 'Bánh sen', { hsd: '2026-08-01' }));
  await nap(d2);
  await p.click('#lo summary.sx-no-tom');
  await p.click('#lh-don');
  await hop().locator('#lh-don-ok').waitFor();
  x = await nhomXem();
  kiem('620 lô: cửa sổ vẽ 30 dòng đầu + "… và 590 lô nữa", tiêu đề và nút vẫn đếm đủ 620',
    x['lh-don-ghi'].dong.length === 30 && x['lh-don-ghi'].tieuDe === 'Sẽ ghi HSD ước tính — 620 lô'
    && gon(await hop().locator('.sx-modal-body, .sx-modal').first().innerText()).includes('… và 590 lô nữa.')
    && gon(await hop().locator('#lh-don-ok').innerText()) === 'DỌN 620 LÔ', x['lh-don-ghi'].tieuDe);
} catch (e) {
  hong += 1;
  console.log(`  HỎNG bài test dừng giữa chừng — ${e.stack || e}`);
}

await b.close();
srv.close();
// confirm2Step (dùng chung) ném lại lỗi của máy chủ sau khi thẻ đã báo toast — đúng MỘT lỗi thử ở ca "máy chủ lỗi lúc dọn".
const la = loi.filter((l) => !l.includes('lỗi thử'));
kiem('không lỗi JavaScript nào ngoài đúng một lỗi thử của máy chủ giả', !la.length && loi.length - la.length === 1, loi.join(' | '));
console.log(hong ? `DONLO: ${hong} HỎNG` : 'DONLO-OK');
process.exit(hong ? 1 : 0);
