// D203 — "Ghi cho công khoán" ở thẻ Sổ nợ vào hộp + dòng ★ Công khoán chung ở màn Ghi hộp.
//
// Vì sao phải có bài này: dòng chung là TIỀN KHOÁN không gắn người. Hỏng im lặng theo hai hướng:
//   · màn Ghi hộp coi dòng chung là một công nhân (đếm vào "đã nhập", cho chấm thêm / chấm ăn),
//     hoặc lần lưu sau làm rơi mất mã giả → dòng chung thành dòng của "người" KHOAN_CHUNG;
//   · thẻ sổ nợ ghi sai số / sai cách làm / sai ngày, hoặc ghi khi chưa chọn cách làm.
//
// Phần 1 (Node): văn bản gửi nhóm KHÔNG có dòng công khoán chung (D213). Phần 2 (Chromium thật, nếu máy có):
// bấm nút trên hai thẻ thật, đọc lại lời gọi API.
// Chạy: node scripts/test-khoanchung.mjs   (verify.sh gọi sẵn)

import { existsSync, readFileSync, writeFileSync, rmSync } from 'node:fs';
import { createServer } from 'node:http';
import { tmpdir } from 'node:os';
import { dirname, join, resolve, normalize } from 'node:path';
import { fileURLToPath } from 'node:url';

const GOC = resolve(dirname(fileURLToPath(import.meta.url)), '..');
let hong = 0;
const kiem = (ten, dk, ct = '') => {
  if (!dk) hong += 1;
  console.log(`  ${dk ? 'ok  ' : 'HỎNG'} ${ten}${ct ? ` — ${ct}` : ''}`);
};

// ── Phần 1: hàm thuần ───────────────────────────────────────────────────
const src = readFileSync(join(GOC, 'sx/public/sx/cards/vaohop.js'), 'utf8')
  .split('\n').filter((d) => !d.startsWith('import ')).join('\n');
const tam = join(tmpdir(), `kc-${process.pid}.mjs`);
writeFileSync(tam, `const formatNumber = (n) => Number(n).toLocaleString('vi-VN');\n${src}`);
const { vanBanSanLuong, dam } = await import(`file://${tam}`);
rmSync(tam);
console.log('-- văn bản gửi nhóm --');
const vb = vanBanSanLuong([
  { ten: 'An', dong: [{ nhan_vien: 'NV1', san_pham: 'TP-SEN', so_hop: 120 }] },
  { ten: '★ Công khoán chung', dong: [{ nhan_vien: 'KHOAN_CHUNG', san_pham: 'TP-SEN', so_hop: 30 }] },
  { ten: '★ Công nhật', dong: [{ nhan_vien: 'CONG_NHAT', san_pham: 'TP-SEN', so_hop: 50 }] },
], '2026-10-13', () => 'Bánh sen');
kiem('D213: KHÔNG có dòng công khoán chung (tin để từng công nhân đối chiếu số của mình), không có công nhật',
  vb === `SẢN LƯỢNG 13/10/2026\n\n${dam('An')}\n${'\u00a0'.repeat(4)}- Bánh sen: ${dam('120')}\n\n`
    + `— Tổng: ${dam('120')} sản phẩm`, JSON.stringify(vb));          // khuôn D239: tên / số đậm, dòng thụt
kiem('… tổng chỉ cộng phần của người (không cộng công khoán chung / công nhật)',
  vb.normalize('NFKC').endsWith('— Tổng: 120 sản phẩm') && !/hoán chung|ông nhật/.test(vb.normalize('NFKC')));

const Q = await import(`file://${join(GOC, 'sx/public/sx/lib/queue.js')}`);
kiem('mất mạng: Ghi cho công khoán KHÔNG xếp hàng gửi sau (gửi lại muộn = có thể trả khoán cho số đã chấm bù)',
  !Q.xepHangDuoc('sx.api.khotp.ghi_no_khoan_chung')
  && Q.lyDoChan('sx.api.khotp.ghi_no_khoan_chung').includes('đối chiếu sổ nợ'));

// ── Phần 2: hai thẻ thật trong Chromium ─────────────────────────────────
// Đường dẫn cố định của máy chạy thử (liên kết tới bản Chromium đang cài) — ghim số bản là máy đổi bản thì bài
// lặng lẽ BỎ QUA (D224).
const CHROME = ['/opt/pw-browsers/chromium', '/opt/pw-browsers/chromium-1194/chrome-linux/chrome']
  .find((f) => existsSync(f)) || '/opt/pw-browsers/chromium';
const PW = '/opt/node22/lib/node_modules/playwright/index.js';
if (!existsSync(CHROME) || !existsSync(PW)) {
  console.log('\n-- trình duyệt thật: BỎ QUA (máy này không có Chromium) --');
} else {
  const PUB = join(GOC, 'sx/public/sx');
  const TRANG = `<!doctype html><meta charset="utf-8"><body><div id="vh"></div><div id="no"></div>
<script type="module">
import { render as veVH } from '/assets/sx/sx/cards/vaohop.js';
import { render as veNo } from '/assets/sx/sx/cards/novaohop.js';
window.CALLS = [];
window.REFRESH = 0;
window.LOI = null;
const call = async (m, a) => {
  window.CALLS.push([m, a]);
  if (m === 'sx.api.portal.luu_bang_vao_hop' && window.CHO) await window.CHO;
  if (m === 'sx.api.portal.luu_bang_vao_hop') {
    const dong = JSON.parse(a.rows);
    if (window.DAO) dong.unshift({ name: 'R9', nhan_vien: 'KHOAN_CHUNG', san_pham: 'TP-SEN', so_hop: 5 });
    window.DAO = false;
    return { dong, an_ca: [] };
  }
  if (m === 'sx.api.khotp.so_no_vao_hop') return window.NO;
  if (m === 'sx.api.khotp.ghi_no_khoan_chung') {
    if (window.LOI) throw new Error(window.LOI);
    return { so_hop: a.so_hop, ten: 'Bánh sen', thanh_tien: 24000 };
  }
  return {};
};
const ngay = { name: 'N1', ngay: '2026-10-13', docstatus: 0 };
const boot = { ngay_xem: '2026-10-13', la_hom_nay: true, ngay_sx: ngay, bang_don_gia: 'BG',
  items_tp: [{ name: 'TP-SEN', item_name: 'Bánh đậu xanh sen' }],
  // D224: Tay / Máy giá tạm 1 đồng — server gửi đơn giá 0
  danh_muc_khoan: [{ item: 'TP-SEN', ten: 'Bánh đậu xanh sen', dvt: 'Hộp', gia_chung: null, chua_gia: false,
    cach_lam: [{ ten: 'Máy', don_gia: 0 }, { ten: 'Tay', don_gia: 0 }] }],
  nhan_vien: [{ name: 'NV1', employee_name: 'Nguyễn Thị An', ten_hien_thi: 'An' }],
  bang_vao_hop: { dong: [
    { name: 'R3', nhan_vien: 'CONG_NHAT', ten_nhan_vien: 'Công nhật', cong_nhat: 1, san_pham: 'TP-SEN', so_hop: 50 },
    { name: 'R2', nhan_vien: 'KHOAN_CHUNG', ten_nhan_vien: 'Công khoán chung', khoan_chung: 1, san_pham: 'TP-SEN',
      cach_lam: 'Máy', so_hop: 30 },
    { name: 'R1', nhan_vien: 'NV1', ten_nhan_vien: 'Nguyễn Thị An', san_pham: 'TP-SEN', so_hop: 120 }], an_ca: [] } };
await veVH({ container: document.getElementById('vh'), boot, call, ensureNgay: async () => ngay });
window.veNo = async (no) => {
  window.NO = no;
  const c = document.getElementById('no');
  c.innerHTML = '';
  await veNo({ container: c, call, boot, ensureNgay: async () => ngay, refresh: () => { window.REFRESH += 1; } });
};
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
    res.writeHead(200, { 'Content-Type': 'text/html; charset=utf-8' }); res.end(TRANG);
  });
  await new Promise((r) => srv.listen(0, '127.0.0.1', r));
  const pw = (await import(PW)).default;
  const b = await pw.chromium.launch({ executablePath: CHROME });
  const ctx = await b.newContext({ permissions: ['clipboard-read', 'clipboard-write'] });
  const p = await ctx.newPage();
  const loi = [];
  p.on('pageerror', (e) => loi.push(e.message));
  await p.goto(`http://127.0.0.1:${srv.address().port}/`);
  await p.waitForFunction(() => window.SAN_SANG, null, { timeout: 10000 });

  console.log('\n-- màn Ghi hộp: dòng ★ Công khoán chung --');
  const ten = await p.$$eval('#vh .sx-vh-name', (ds) => ds.map((d) => d.textContent.trim()));
  kiem('thứ tự: người → ★ Công khoán chung → ★ Công nhật', JSON.stringify(ten)
    === JSON.stringify(['An', '★ Công khoán chung', '★ Công nhật']), JSON.stringify(ten));
  const kc = await p.$eval('#vh .sx-vh-row-kc', (r) => ({
    meta: r.querySelector('.sx-vh-meta').textContent, them: r.querySelectorAll('.sx-vh-them').length,
    xoa: r.querySelectorAll('.sx-vh-del').length }));
  kiem('dòng chung: ghi rõ tính khoán, tổ tự chia; có ✕, KHÔNG có nút + (không chấm thêm cho "người" này)',
    kc.meta.includes('Máy') && kc.meta.includes('tính khoán, tổ tự chia') && kc.them === 0 && kc.xoa === 1,
    JSON.stringify(kc));
  kiem('"Đã nhập" chỉ đếm người (dòng chung, công nhật không phải người)',
    (await p.textContent('#sx-vh-donecount')).trim() === '1');
  const chan = (await p.textContent('#sx-vh-footer')).replace(/\s+/g, ' ');
  kiem('tổng ngày ghi riêng phần công khoán chung và công nhật',
    chan.includes('200') && chan.includes('công khoán chung 30') && chan.includes('công nhật 50'), chan);
  await p.click('#vh .sx-vh-them[data-nv="NV1"]');
  await p.click('.sx-modal .sx-sp-pick[data-item="TP-SEN"]');
  const cachVH = await p.$$eval('.sx-modal .sx-sl-o', (ds) => ds.map((d) => d.textContent.replace(/\s+/g, ' ').trim()));
  kiem('D224: mã có Tay / Máy giá tạm → chọn cách làm hiện "chưa có giá" (không phải "0 đ"), vẫn chọn được',
    JSON.stringify(cachVH) === JSON.stringify(['Máy chưa có giá', 'Tay chưa có giá']), JSON.stringify(cachVH));
  await p.click('.sx-modal .sx-sl-o:has-text("Tay")');
  const hintVH = await p.textContent('.sx-modal .sx-np-hint');
  kiem('… chọn Tay → bàn số báo chưa khai đơn giá', hintVH.includes('chưa khai đơn giá'), hintVH);
  await p.click('.sx-modal .sx-modal-close');
  await p.waitForTimeout(150);
  kiem('… đóng bàn số: không ghi dòng nào', !(await p.evaluate(() => window.CALLS))
    .some(([m]) => m === 'sx.api.portal.luu_bang_vao_hop'));
  // D266: ✕ hỏi lại một bước, không xoá ngay.
  const luuMay = async () => (await p.evaluate(() => window.CALLS))
    .filter(([m]) => m === 'sx.api.portal.luu_bang_vao_hop').length;
  const nutXoa = '#vh .sx-vh-row:not(.sx-vh-row-kc):not(.sx-vh-row-cn) .sx-vh-del';
  await p.click(nutXoa);
  const khoaDau = await p.$eval('.sx-modal #sx-xoa-co', (x) => x.disabled);
  const hoi = (await p.textContent('.sx-modal')).replace(/\s+/g, ' ');
  kiem('D266: bấm ✕ → hỏi lại, nói rõ của ai / mã gì / bao nhiêu; chưa lưu gì', hoi.includes('An')
    && hoi.includes('Bánh đậu xanh sen') && hoi.includes('XOÁ 120 sp') && (await luuMay()) === 0, hoi);
  kiem('… nút XOÁ khoá lúc vừa hiện (chạm đúp ✕ không lọt)', khoaDau);
  await p.click('.sx-modal #sx-xoa-khong');
  await p.waitForTimeout(150);
  kiem('… Không xoá → không lưu, dòng còn nguyên', (await luuMay()) === 0 && !(await p.$('.sx-modal'))
    && (await p.$$('#vh .sx-vh-row')).length === 3);
  await p.click(nutXoa);
  await p.click('.sx-modal .sx-modal-close');
  await p.waitForTimeout(150);
  kiem('… đóng hộp hỏi → không lưu, dòng còn nguyên', (await luuMay()) === 0 && !(await p.$('.sx-modal'))
    && (await p.$$('#vh .sx-vh-row')).length === 3);
  await p.click('#vh .sx-vh-row-cn .sx-vh-del');
  await p.click('.sx-modal #sx-xoa-co');
  await p.waitForTimeout(200);
  const luu = (await p.evaluate(() => window.CALLS)).filter(([m]) => m === 'sx.api.portal.luu_bang_vao_hop').pop();
  const rows = luu ? JSON.parse(luu[1].rows) : [];
  kiem('lưu bảng (xoá dòng công nhật): dòng chung gửi lại ĐÚNG mã giả + mã dòng, không thành dòng của người',
    rows.some((r) => r.name === 'R2' && r.nhan_vien === 'KHOAN_CHUNG' && r.so_hop === 30 && r.cach_lam === 'Máy')
    && !rows.some((r) => r.name === 'R3'), JSON.stringify(rows));
  await p.click('#sx-vh-copy');
  await p.waitForTimeout(400);
  const clip = await p.evaluate(() => navigator.clipboard.readText());
  kiem('D213: copy gửi nhóm KHÔNG có dòng công khoán chung; tổng chỉ phần người (120)',
    !/hoán chung/.test(clip.normalize('NFKC')) && clip.normalize('NFKC').includes('An\n    - Bánh đậu xanh sen: 120\n')
    && clip.normalize('NFKC').includes('Tổng: 120 sản phẩm'), JSON.stringify(clip));     // NFKC: đọc ngược chữ đậm D239
  // Chỉ còn dòng chung (xoá dòng của An) → không có gì của công nhân để gửi: báo, không chép tin rỗng.
  // D266: đang hỏi thì một lần lưu chạy dở về (bảng có thêm dòng ở đầu) — XOÁ vẫn đúng dòng đã hỏi.
  await p.evaluate(() => { window.CHO = new Promise((r) => { window.THA = r; }); });
  await p.click('#vh .sx-vh-row-kc .sx-vh-sl');
  await p.click('.sx-modal .sx-numpad-key:text-is("7")');
  await p.click('.sx-modal .sx-btn-primary');
  await p.click('#vh .sx-vh-row:not(.sx-vh-row-kc) .sx-vh-del');
  await p.evaluate(() => { window.DAO = true; window.CHO = null; window.THA(); });
  await p.waitForTimeout(200);
  await p.click('.sx-modal #sx-xoa-co');
  await p.waitForTimeout(250);
  const sau = JSON.parse((await p.evaluate(() => window.CALLS))
    .filter(([m]) => m === 'sx.api.portal.luu_bang_vao_hop').pop()[1].rows);
  kiem('D266: bảng thêm dòng lúc đang hỏi → vẫn xoá đúng dòng của An, hai dòng chung còn',
    sau.map((x) => `${x.name}:${x.so_hop}`).join() === 'R9:5,R2:7', JSON.stringify(sau));
  await p.evaluate(() => navigator.clipboard.writeText('(cũ)'));
  await p.click('#sx-vh-copy');
  await p.waitForTimeout(300);
  kiem('chỉ còn công khoán chung (không ai được chấm ăn): báo "Chưa có sản lượng hay suất ăn nào…", không chép',
    (await p.evaluate(() => navigator.clipboard.readText())) === '(cũ)'
    && (await p.textContent('.sx-toast-wrap')).includes('Chưa có sản lượng hay suất ăn nào của công nhân để copy.'));

  console.log('\n-- thẻ Sổ nợ vào hộp: Ghi cho công khoán --');
  const nhom = (x) => ({ nhom: [{ item: 'TP-SEN', ten: 'Bánh sen', con_lai: 29.5, so_hop: 30, so_ngay: 1,
    dong: [{ name: 'NV-1', ngay: '2026-10-12', so_luong: 30, con_lai: 29.5, phieu_nhap: 'PN-1' }],
    cach_lam: [], gia_chung: null, ...x }], tong_dong: 1, duoc_bo_qua: false, duoc_ghi_kc: true });
  // D208: thẻ gập sẵn — mở ra (như người bấm dòng gập) rồi mới tới nút trong danh sách.
  const mo = async (no) => {
    await p.evaluate(async (n) => {
      window.CALLS = []; window.REFRESH = 0; await window.veNo(n);
      const d = document.querySelector('#no details.sx-no-gap');
      if (d) d.open = true;
    }, no);
  };
  const okNut = () => p.$('.sx-modal .sx-btn-primary');
  const goiGhi = async () => (await p.evaluate(() => window.CALLS))
    .filter(([m]) => m === 'sx.api.khotp.ghi_no_khoan_chung');

  await mo(nhom({ cach_lam: [{ ten: 'Máy', don_gia: 800 }, { ten: 'Tay', don_gia: 1000 }] }));
  const doc = (await p.evaluate(() => window.CALLS)).find(([m]) => m === 'sx.api.khotp.so_no_vao_hop');
  kiem('thẻ hỏi sổ nợ kèm NGÀY ĐANG XEM (giá theo bảng đơn giá ngày đó)', doc && doc[1].ngay === '2026-10-13',
    JSON.stringify(doc));
  kiem('mỗi mã một nút ghi đúng số hộp nợ (làm tròn lên ở server)',
    (await p.textContent('#no .sx-nvh-kc')).trim() === '★ Ghi 30 hộp cho công khoán');
  await p.click('#no .sx-nvh-kc');
  kiem('mã hai cách làm: chưa chọn thì nút GHI khoá', await (await okNut()).isDisabled());
  const msg = await p.textContent('.sx-modal .sx-modal-msg');
  kiem('hộp xác nhận nói rõ: dòng chung, ngày ghi, không vào phiếu lương ai, nợ về 0',
    msg.includes('★ CÔNG KHOÁN CHUNG') && msg.includes('hôm nay') && msg.includes('KHÔNG vào phiếu lương')
    && msg.includes('Nợ mã này về 0'), msg);
  await p.click('.sx-modal .sx-sl-o:has-text("Máy")');
  const tien = await p.textContent('.sx-modal .sx-sl-o-co');
  kiem('chọn Máy: tô chọn, hiện tiền 800 × 30', tien.includes('Máy') && tien.includes('24.000'), tien);
  kiem('chọn xong thì nút GHI mở', !(await (await okNut()).isDisabled()));
  await (await okNut()).click();
  await p.waitForTimeout(200);
  let g = await goiGhi();
  kiem('gọi ghi_no_khoan_chung: ngày đang xem, mã, ĐÚNG số trên màn, cách làm đã chọn',
    g.length === 1 && JSON.stringify(g[0][1]) === JSON.stringify(
      { ngay_sx: 'N1', item: 'TP-SEN', so_hop: 30, cach_lam: 'Máy' }), JSON.stringify(g));
  kiem('ghi xong: đóng hộp, vẽ lại cả màn (dòng chung hiện ở bảng ghi)',
    !(await p.$('.sx-modal')) && (await p.evaluate(() => window.REFRESH)) === 1);

  await mo(nhom({ gia_chung: 1000 }));
  await p.click('#no .sx-nvh-kc');
  kiem('chỉ có giá chung: không phải chọn, nút GHI mở ngay', !(await (await okNut()).isDisabled()));
  await (await okNut()).click();
  await p.waitForTimeout(200);
  g = await goiGhi();
  kiem('… gửi cách làm rỗng (giá chung)', g.length === 1 && g[0][1].cach_lam === null, JSON.stringify(g));

  await mo(nhom({ cach_lam: [{ ten: 'Máy', don_gia: 800 }] }));
  await p.click('#no .sx-nvh-kc');
  kiem('chỉ một cách làm (không giá chung): tự chọn sẵn, tô chọn',
    !(await (await okNut()).isDisabled()) && (await p.textContent('.sx-modal .sx-sl-o-co')).includes('Máy'));
  await (await okNut()).click();
  await p.waitForTimeout(200);
  g = await goiGhi();
  kiem('… gửi đúng cách làm đó', g.length === 1 && g[0][1].cach_lam === 'Máy', JSON.stringify(g));

  await mo(nhom({ cach_lam: [{ ten: 'Máy', don_gia: 0 }, { ten: 'Tay', don_gia: 0 }] }));
  await p.click('#no .sx-nvh-kc');
  const oNo = await p.$$eval('.sx-modal .sx-sl-o', (ds) => ds.map((d) => d.textContent.replace(/\s+/g, ' ').trim()));
  kiem('D224: Tay / Máy giá tạm → "chưa có giá", thành tiền "—" (không phải 0 đ)',
    JSON.stringify(oNo) === JSON.stringify(['Máy chưa có giá —', 'Tay chưa có giá —']), JSON.stringify(oNo));
  await p.click('.sx-modal .sx-sl-o:has-text("Tay")');
  await (await okNut()).click();
  await p.waitForTimeout(200);
  g = await goiGhi();
  kiem('… vẫn ghi được, gửi đúng cách làm đã chọn', g.length === 1 && g[0][1].cach_lam === 'Tay', JSON.stringify(g));

  await mo(nhom({}));
  await p.click('#no .sx-nvh-kc');
  kiem('mã chưa khai giá: báo tạm 0 đồng + sổ nợ đơn giá, vẫn cho ghi',
    (await p.textContent('.sx-modal .sx-nvh-gia')).includes('chưa khai đơn giá')
    && !(await (await okNut()).isDisabled()));
  await p.evaluate(() => { window.LOI = 'Nợ vào hộp của Bánh sen vừa đổi: còn 8 hộp'; });
  await (await okNut()).click();
  await p.waitForTimeout(200);
  kiem('server báo nợ đã đổi: giữ hộp mở, nút bấm lại được, KHÔNG vẽ lại màn',
    !!(await p.$('.sx-modal')) && !(await (await okNut()).isDisabled())
    && (await p.evaluate(() => window.REFRESH)) === 0);
  await p.evaluate(() => { window.LOI = null; document.querySelector('.sx-modal-close').click(); });

  await mo({ ...nhom({ gia_chung: 1000 }), duoc_ghi_kc: false });
  kiem('không có quyền ghi hộp → không có nút', !(await p.$('#no .sx-nvh-kc')));

  await b.close();
  srv.close();
  kiem('không lỗi JavaScript', !loi.length, loi.join(' | '));
}

console.log(hong ? `KHOANCHUNG: ${hong} HỎNG` : 'KHOANCHUNG-OK');
process.exit(hong ? 1 : 0);
