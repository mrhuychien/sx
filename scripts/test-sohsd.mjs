// Bàn số MỘT MÀN thùng / hộp + HSD (D153) — moSoHsd, dùng chung cho Nhập kho thành phẩm và Vào hộp Tết.
//
// Vì sao phải có bài này: đây là chỗ số đếm đi thẳng vào sổ kho và HSD thành hạn dùng của lô. Sai ở đây
// là sai lặng lẽ — tab thùng nhân nhầm hệ số, gõ đè mất số thủ kho đếm, HSD tự rơi về mặc định, hai dòng
// cùng một lô — không lỗi nào hiện ra, chỉ có tồn kho lệch hoặc phiếu tới tay thủ kho thì không duyệt được.
// Kèm luôn ba ca của bài openSoLuong cũ (D75): bảng quy đổi đổi sau lúc ghi phiếu thì TỔNG vẫn giữ nguyên.
//
// Nạp code THẬT: chép các module vào thư mục tạm, đổi đường dẫn /assets/... sang file tạm; modal / toast /
// quét thay bằng bản giả ghi lại lời gọi; DOM là bộ giả tối thiểu đọc innerHTML bằng regex (đủ cho #id,
// .class, [data-x]). Chép logic sang đây rồi test bản chép là test chính mình.
//
// Chạy: node scripts/test-sohsd.mjs   (verify.sh gọi sẵn)

import { readFileSync, writeFileSync, mkdtempSync, rmSync } from 'node:fs';
import { tmpdir } from 'node:os';
import { join, posix } from 'node:path';
import { pathToFileURL } from 'node:url';

// ── DOM giả ────────────────────────────────────────────────────────────
class DsLop {
  constructor(e) { this.e = e; }
  add(...c) { c.forEach((x) => this.e._lop.add(x)); }
  remove(...c) { c.forEach((x) => this.e._lop.delete(x)); }
  contains(c) { return this.e._lop.has(c); }
  toggle(c, bat) {
    const on = bat === undefined ? !this.e._lop.has(c) : !!bat;
    if (on) this.e._lop.add(c); else this.e._lop.delete(c);
    return on;
  }
}

const lopRe = (c) => new RegExp(`\\bclass="(?:[^"]*\\s)?${c.replace(/[-]/g, '\\-')}(?:\\s[^"]*)?"`);
function khop(q, attrs) {
  if (q.startsWith('#')) return attrs.includes(`id="${q.slice(1)}"`);
  if (q.startsWith('.')) return lopRe(q.slice(1)).test(attrs);
  const m = q.match(/^\[([\w-]+)(?:="([^"]*)")?\]$/);
  if (m) return m[2] === undefined ? new RegExp(`(^|\\s)${m[1]}="`).test(attrs) : attrs.includes(`${m[1]}="${m[2]}"`);
  throw new Error(`DOM giả chưa hiểu selector: ${q}`);
}
const camel = (s) => s.replace(/-([a-z])/g, (_, c) => c.toUpperCase());

class E {
  constructor(tag = 'div', lop = '') {
    this.tagName = String(tag).toUpperCase();
    this._lop = new Set(String(lop || '').split(/\s+/).filter(Boolean));
    this.classList = new DsLop(this);
    this.kids = []; this.nghe = {}; this.dataset = {}; this.style = {};
    this.textContent = ''; this.value = ''; this.disabled = false; this.type = '';
    this._html = ''; this._the = new Map();
  }
  get className() { return [...this._lop].join(' '); }
  set className(v) { this._lop = new Set(String(v || '').split(/\s+/).filter(Boolean)); }
  get innerHTML() { return this._html; }
  set innerHTML(h) {
    this._html = String(h); this._the = new Map(); this.kids = [];
    this.textContent = this._html.replace(/<[^>]*>/g, '').replace(/\s+/g, ' ').trim();
  }
  appendChild(x) { this.kids.push(x); return x; }
  addEventListener(ev, f) { (this.nghe[ev] = this.nghe[ev] || []).push(f); }
  focus() {}
  bam() { (this.nghe.click || []).forEach((f) => f({ currentTarget: this, target: this, preventDefault() {} })); }
  doi(v) { this.value = v; (this.nghe.change || []).forEach((f) => f({ target: this })); }
  querySelector(q) { return this.querySelectorAll(q)[0] || null; }
  // Một thẻ trong chuỗi HTML = MỘT phần tử, tìm bằng selector nào cũng ra nó (theo vị trí thẻ) — code
  // gắn listener qua selector này, test bấm qua selector khác vẫn trúng đúng phần tử.
  querySelectorAll(q) {
    const ra = [];
    const re = /<([a-z]+)\b([^>]*)>/gi;
    let m;
    while ((m = re.exec(this._html))) {
      const [, tag, attrs] = m;
      if (!khop(q, attrs)) continue;
      if (this._the.has(m.index)) { ra.push(this._the.get(m.index)); continue; }
      const e = new E(tag, (attrs.match(/\bclass="([^"]*)"/) || [])[1]);
      this._the.set(m.index, e);
      for (const a of attrs.matchAll(/\bdata-([\w-]+)="([^"]*)"/g)) e.dataset[camel(a[1])] = a[2];
      const id = attrs.match(/\bid="([^"]*)"/);
      if (id) e.id = id[1];
      const v = attrs.match(/\bvalue="([^"]*)"/);
      if (v) e.value = v[1];
      const mn = attrs.match(/\bmin="([^"]*)"/);
      if (mn) e.min = mn[1];
      const het = this._html.indexOf(`</${tag}>`, re.lastIndex);
      e._html = het >= 0 ? this._html.slice(re.lastIndex, het) : '';
      e.textContent = e._html.replace(/<[^>]*>/g, '').replace(/\s+/g, ' ').trim();
      ra.push(e);
    }
    return ra;
  }
}

globalThis.document = { createElement: (t) => new E(t) };
const kho = new Map();
globalThis.localStorage = { getItem: (k) => (kho.has(k) ? kho.get(k) : null), setItem: (k, v) => kho.set(k, String(v)) };

// ── modal / toast / quét giả ──────────────────────────────────────────
const MO = [];      // các cửa sổ đã mở — cái cuối là cái đang mở
const HOI = [];     // confirm2Step
const TOAST = [];
globalThis.__gia = {
  openModal: (o) => { const m = { ...o, body: new E('div'), dong: false, close() { m.dong = true; } }; MO.push(m); return m; },
  confirm2Step: (o) => { HOI.push(o); },
  toast: (s, k) => { TOAST.push([s, k]); },
  moQuet: () => {},
};

// ── nạp module thật ───────────────────────────────────────────────────
const GOC = 'sx/public/sx/';
const tam = mkdtempSync(join(tmpdir(), 'sx-sohsd-'));
const tep = (rel) => join(tam, `${rel.replace(/\//g, '__').replace(/\.js$/, '')}.mjs`);
const doiDuong = (src, rel) => src.replace(/from '(\.\.?\/[^']+)'/g,
  (_, m) => `from '${pathToFileURL(tep(posix.join(posix.dirname(rel), m))).href}'`);
for (const rel of ['lib/dom.js', 'lib/format.js', 'components/soluong.js', 'components/numpad.js',
  'components/gapno.js', 'cards/nhapkhotp.js', 'cards/vaohoptet.js', 'cards/kiemke.js']) {
  writeFileSync(tep(rel), doiDuong(readFileSync(GOC + rel, 'utf8'), rel));
}
writeFileSync(tep('components/modal.js'), 'export const openModal = (o) => globalThis.__gia.openModal(o);\n'
  + 'export const confirm2Step = (o) => globalThis.__gia.confirm2Step(o);\n');
writeFileSync(tep('components/toast.js'), 'export const toast = (s, k) => globalThis.__gia.toast(s, k);\n'
  + "export const toastErr = (s) => globalThis.__gia.toast(s, 'err');\n");
writeFileSync(tep('components/quet.js'), 'export const moQuet = (o) => globalThis.__gia.moQuet(o);\n');
let NK; let TET; let KK;
try {
  NK = await import(pathToFileURL(tep('cards/nhapkhotp.js')).href);
  TET = await import(pathToFileURL(tep('cards/vaohoptet.js')).href);
  KK = await import(pathToFileURL(tep('cards/kiemke.js')).href);
} finally { rmSync(tam, { recursive: true, force: true }); }

// ── công cụ ───────────────────────────────────────────────────────────
let hong = 0;
function kiem(ten, dk, ct = '') {
  if (!dk) hong += 1;
  console.log(`  ${dk ? 'ok  ' : 'HỎNG'} ${ten}${!dk && ct !== '' ? ` — ${typeof ct === 'string' ? ct : JSON.stringify(ct)}` : ''}`);
}
const bang = (a, b) => JSON.stringify(a) === JSON.stringify(b);

/** Điều khiển bàn số đang mở (cửa sổ cuối cùng). */
function pad(m = MO[MO.length - 1]) {
  const $ = (q) => m.body.querySelector(q);
  const phim = (k) => $('#sh-phim').kids.find((b) => b.textContent === k);
  return {
    m,
    la: () => !!$('#sh-phim'),
    go(chuoi) { for (const k of String(chuoi)) phim(k).bam(); },
    phim: (k) => phim(k).bam(),
    tab(i) { $('#sh-tab').querySelectorAll('[data-tab]')[i].bam(); },
    tabs: () => ($('#sh-tab') ? $('#sh-tab').querySelectorAll('[data-tab]').map((b) => b.textContent) : []),
    so: () => ($('#sh-so').innerHTML.match(/sx-numpad-value">([^<]*)</) || [])[1],
    don: () => ($('#sh-so').innerHTML.match(/sx-numpad-unit">([^<]*)</) || [])[1],
    goiY: () => ($('#sh-so').innerHTML.match(/sx-np-hint">([\s\S]*?)<\/div>/) || [])[1].trim(),
    hsd: () => $('#sh-hsd').value,
    minHsd: () => $('#sh-hsd').min,
    datHsd(v) { $('#sh-hsd').doi(v); },
    nhanh(t) { m.body.querySelectorAll('[data-thang]').find((b) => b.dataset.thang === String(t)).bam(); },
    macDinh() { $('#sh-md').bam(); },
    mdBat: () => !!$('#sh-md') && $('#sh-md').classList.contains('sx-np-chip-on'),
    coMd: () => !!$('#sh-md'),
    daCo: () => m.body.querySelectorAll('[data-daco]'),
    luu() { $('#sh-ok').bam(); },
    nutLuu: () => $('#sh-ok').textContent,
    loi: () => $('#sh-loi').textContent,
    canh: () => /sx-warn-text">⚠/.test(m.body.innerHTML),
    dong: () => m.dong,
  };
}

/** Bấm một nút phải MỞ một bàn số MỚI — bàn số cũ đã đóng vẫn còn closure, bấm vào nó vẫn "chạy" nên
 *  không kiểm cái này thì nút không gắn gì mà bài vẫn xanh. Trả bàn số mới (hoặc null). */
function moi(nut) {
  const truoc = MO.length;
  nut.bam();
  const m = MO[MO.length - 1];
  return MO.length > truoc && !m.dong && m.body.querySelector('#sh-phim') ? pad(m) : null;
}

const UOMS = [{ uom: 'Thùng', he_so: 12 }, { uom: 'Hộp', he_so: 1 }];
const CT255 = [{ uom: 'Thùng', sl: 21, he_so: 12 }, { uom: 'Hộp', sl: 3, he_so: 1 }];
const NGAY = '2026-10-09';

/** Mở moSoHsd trực tiếp; trả [bàn số, danh sách lần onOk]. */
function moTrucTiep(o) {
  const ra = [];
  NK.moSoHsd({ ten: 'Sen 300g', ngay: NGAY, macDinh: '2027-04-09', ...o, onOk: (...a) => ra.push(a) });
  return [pad(), ra];
}

// ═════════════════════════════════════════════════════════════════════
console.log('-- moSoHsd: tab thùng / hộp + HSD trên một màn --');
{
  const [p, ra] = moTrucTiep({ uoms: UOMS });
  kiem('dòng mới: hai tab Thùng / Hộp, bắt đầu ở Thùng, ô số trống',
    p.tabs().length === 2 && /^Thùng/.test(p.tabs()[0]) && p.don() === 'Số thùng' && p.so() === '0', p.tabs());
  kiem('ô HSD điền sẵn HSD mặc định, nút "mặc định" đang sáng', p.hsd() === '2027-04-09' && p.mdBat());
  kiem('ô HSD không cho chọn ngày ≤ ngày nhập (min = ngày + 1)', p.minHsd() === '2026-10-10', p.minHsd());
  p.luu();
  kiem('chưa gõ số → LƯU bị chặn, nói rõ thiếu gì', !ra.length && !p.dong() && p.loi() === 'Chưa nhập số thùng / hộp.', p.loi());
  p.go('2');
  p.tab(1);
  kiem('sang tab Hộp: tab Thùng giữ số 2 (· 24 hộp tính vào tổng)', /Thùng · 2/.test(p.tabs()[0]) && p.don() === 'Số hộp', p.tabs());
  p.go('3');
  kiem('tổng = 2 × 12 + 3 = 27, nút LƯU đọc ra tổng', /Tổng 27 hộp/.test(p.goiY()) && p.nutLuu() === 'LƯU · 27 HỘP',
    `${p.goiY()} | ${p.nutLuu()}`);
  p.luu();
  kiem('LƯU: onOk(27, chi tiết thùng + hộp, hsd null = đúng mặc định), bàn số đóng',
    p.dong() && bang(ra, [[27, [{ uom: 'Thùng', sl: 2, he_so: 12 }, { uom: 'Hộp', sl: 3, he_so: 1 }], null]]), ra);
}
{
  const [p, ra] = moTrucTiep({ uoms: UOMS, tong: 255 });
  kiem('có tổng, chưa có chi tiết → tự chia 21 thùng 3 hộp', /Thùng · 21/.test(p.tabs()[0]) && /Hộp · 3/.test(p.tabs()[1])
    && p.so() === '21', p.tabs());
  p.go('20');
  kiem('phím đầu tiên GHI ĐÈ số điền sẵn (21 → gõ 20 = 20, không phải 2120)', p.so() === '20' && /Tổng 243 hộp/.test(p.goiY()),
    `${p.so()} ${p.goiY()}`);
  p.tab(1);
  p.go('5');
  kiem('sang tab khác cũng ghi đè (3 → gõ 5 = 5)', p.so() === '5' && /Tổng 245 hộp/.test(p.goiY()), p.goiY());
  p.nhanh(3);
  kiem('nút +3T: HSD = ngày nhập + 3 tháng, nút "mặc định" tắt', p.hsd() === '2027-01-09' && !p.mdBat(), p.hsd());
  p.luu();
  kiem('HSD khác mặc định thì trả ra đúng ngày đó', bang(ra[0], [245, [{ uom: 'Thùng', sl: 20, he_so: 12 },
    { uom: 'Hộp', sl: 5, he_so: 1 }], '2027-01-09']), ra);
}
{
  const [p, ra] = moTrucTiep({ uoms: UOMS, tong: 24, hsd: '2027-01-09' });
  kiem('HSD đang có (khác mặc định) được điền vào ô', p.hsd() === '2027-01-09' && !p.mdBat());
  p.macDinh();
  kiem('bấm "mặc định" → về HSD mặc định', p.hsd() === '2027-04-09' && p.mdBat());
  p.luu();
  kiem('… và trả hsd null (dòng theo mặc định, đổi ngày phiếu thì đi theo)', ra.length === 1 && ra[0][2] === null, ra);
}
{
  const [p, ra] = moTrucTiep({ uoms: UOMS, macDinh: null });
  p.go('1');
  p.luu();
  kiem('mã chưa khai hạn dùng: ô HSD trống, không có nút "mặc định", LƯU bị chặn',
    !ra.length && !p.coMd() && p.hsd() === '' && /Chưa có HSD/.test(p.loi()), p.loi());
  p.datHsd(NGAY);
  p.luu();
  kiem('HSD = ngày nhập → chặn "HSD phải sau ngày nhập."', !ra.length && p.loi() === 'HSD phải sau ngày nhập.', p.loi());
  p.datHsd('2027-02-01');
  p.luu();
  kiem('HSD hợp lệ → lưu, trả đúng ngày gõ', bang(ra, [[12, [{ uom: 'Thùng', sl: 1, he_so: 12 }], '2027-02-01']]), ra);
}
{
  const [p, ra] = moTrucTiep({ uoms: [], dvt: 'Hộp', tong: 0 });
  kiem('mã một đơn vị: không có tab, ô số theo đơn vị kho', !p.tabs().length && p.don() === 'Số hộp');
  p.go('40');
  kiem('nút LƯU đọc tổng', p.nutLuu() === 'LƯU · 40 HỘP', p.nutLuu());
  p.luu();
  kiem('một đơn vị: chi tiết null', bang(ra, [[40, null, null]]), ra);
}
{
  const [p, ra] = moTrucTiep({ uoms: UOMS, tong: 36, chi_tiet: [{ uom: 'Thùng', sl: 3, he_so: 12 }], choPhepKhong: true });
  p.go('0');
  p.luu();
  kiem('sửa dòng (choPhepKhong): gõ 0 → lưu được số 0 (để bỏ dòng), không đòi HSD', bang(ra, [[0, null, null]]), ra);
}
{
  const [p, ra] = moTrucTiep({ uoms: UOMS, tong: 0 });
  p.go('0');
  p.luu();
  kiem('dòng mới: số 0 không lưu', !ra.length && /Chưa nhập số/.test(p.loi()));
}
{
  const [p, ra] = moTrucTiep({ uoms: UOMS, kiemLuu: (t, h) => (h === '2027-04-09' ? `trùng ${t}` : '') });
  p.go('1');
  p.luu();
  kiem('kiemLuu báo lỗi → giữ bàn số, hiện lỗi, không gọi onOk', !ra.length && !p.dong() && p.loi() === 'trùng 12', p.loi());
  p.nhanh(9);
  p.luu();
  kiem('đổi HSD hết trùng → lưu', ra.length === 1 && p.dong() && ra[0][2] === '2027-07-09', ra);
}
{
  let chon = null;
  const [p] = moTrucTiep({ uoms: UOMS, daCo: [{ nhan: 'HSD 09/01/27', so: 245 }], onDaCo: (i) => { chon = i; } });
  const ds = p.daCo();
  kiem('dòng khác của cùng mã hiện thành ô bấm, kèm số', ds.length === 1 && /HSD 09\/01\/27 · 245/.test(ds[0].textContent),
    ds.map((b) => b.textContent));
  ds[0].bam();
  kiem('bấm ô đó → đóng bàn số, gọi onDaCo(0)', p.dong() && chon === 0);
}
{
  const [p] = moTrucTiep({ uoms: UOMS, daCo: [{ nhan: 'HSD 09/04/27', so: 245, hsd: '2027-04-09' }] });
  p.go('1');
  kiem('không bật congVao (Tết, kiểm kê): HSD trùng ô đã có cũng KHÔNG nói "cộng vào", nhãn giữ "Đã có dòng"',
    !/cộng vào/.test(p.goiY()) && !/cùng HSD thì cộng/.test(p.m.body.innerHTML), p.goiY());
}

console.log('\n-- congChiTiet: cộng thùng / hộp của cùng một lô (D218 / D220, hàm thuần) --');
{
  const T12 = { uom: 'Thùng', he_so: 12 };
  const ct = (...x) => x.map(([uom, sl, he_so]) => ({ uom, sl, he_so }));
  kiem('cộng theo từng đơn vị, thùng xếp trước: 3 hộp + 2 thùng 1 hộp = 2 thùng 4 hộp',
    bang(NK.congChiTiet(ct(['Hộp', 3, 1]), 3, ct(['Thùng', 2, 12], ['Hộp', 1, 1]), 25, UOMS, 'Hộp'),
      ct(['Thùng', 2, 12], ['Hộp', 4, 1])));
  kiem('bên chưa có cách chia: chia tạm tổng theo bảng quy đổi (30 = 2 thùng 6 hộp)',
    bang(NK.congChiTiet(ct(['Thùng', 1, 12]), 12, null, 30, UOMS, 'Hộp'), ct(['Thùng', 3, 12], ['Hộp', 6, 1])));
  kiem('không chia khớp được thì để nguyên ở ĐƠN VỊ KHO của mã (Gói 5), không bịa ra đơn vị khác',
    bang(NK.congChiTiet(ct(['Két', 1, 10]), 10, null, 5, [], 'Gói'), ct(['Két', 1, 10], ['Gói', 5, 1])));
  kiem('… chưa biết đơn vị kho thì lấy bậc nhỏ nhất của bảng quy đổi',
    bang(NK.congChiTiet(ct(['Thùng', 1, 12]), 12, null, 5.5, [T12, { uom: 'Gói', he_so: 1 }], ''),
      ct(['Thùng', 1, 12], ['Gói', 5.5, 1])));
  kiem('cùng tên đơn vị mà khác hệ số (bảng quy đổi đổi giữa hai lần ghi) → để riêng, giữ đúng tổng 10 + 12',
    bang(NK.congChiTiet(ct(['Thùng', 1, 10]), 10, ct(['Thùng', 1, 12]), 12, UOMS, 'Hộp'),
      ct(['Thùng', 1, 12], ['Thùng', 1, 10])));
  kiem('hai bên đều không chia (mã một đơn vị) → null; bên số 0 không đẻ ô 0',
    NK.congChiTiet(null, 5, [], 7, UOMS, 'Hộp') === null
    && bang(NK.congChiTiet(ct(['Thùng', 1, 12]), 12, null, 0, UOMS, 'Hộp'), ct(['Thùng', 1, 12])));
}

console.log('\n-- giữ đúng TỔNG khi bảng quy đổi đổi sau lúc ghi (ca cũ của openSoLuong, D75) --');
for (const [ten, uoms, mong] of [
  ['chi tiết khớp bảng quy đổi', UOMS, false],
  ['ĐVT bị đổi tên (Thùng → Két)', [{ uom: 'Két', he_so: 12 }, { uom: 'Hộp', he_so: 1 }], true],
  ['hệ số bị sửa (12 → 10)', [{ uom: 'Thùng', he_so: 10 }, { uom: 'Hộp', he_so: 1 }], true],
  ['xoá hẳn bậc Thùng (còn một ĐVT)', [{ uom: 'Hộp', he_so: 1 }], false],
]) {
  const [p, ra] = moTrucTiep({ uoms, chi_tiet: CT255, tong: 255, choPhepKhong: true });
  p.luu();
  kiem(`${ten}: LƯU không gõ gì vẫn ra 255, cảnh báo ${mong ? 'CÓ' : 'không'}`,
    ra.length === 1 && Math.abs(ra[0][0] - 255) < 1e-6 && p.canh() === mong, { ra, canh: p.canh() });
}

// ═════════════════════════════════════════════════════════════════════
console.log('\n-- Nhập kho: chọn sản phẩm → bàn số một màn --');
const DM = [
  { item: 'TP-SEN', ten: 'Sen 300g', dvt: 'Hộp', uoms: UOMS, han_dung_thang: 6, co_bom: true },
  { item: 'TP-DO', ten: 'Đỗ 200g', dvt: 'Hộp', uoms: [], han_dung: 90, co_bom: true },
];
const CT_DEM = [{ uom: 'Thùng', sl: 20, he_so: 12 }, { uom: 'Hộp', sl: 15, he_so: 1 }];   // = 255, đếm hộp lẻ riêng
function phieu(thuKho) {
  return {
    nhap: {
      name: 'PNK-0001', ngay: NGAY, duoc_duyet: thuKho, duoc_xoa: true, kho_dich: 'Kho TP', dong: [
        { item: 'TP-SEN', ten: 'Sen 300g', dvt: 'Hộp', so_lap: 255, so_dem: 255, lap_uom: CT255, dem_uom: CT255,
          lech: 0, hsd: null, hsd_goi_y: '2027-04-09', co_bom: true, xx_hsd: '', xx: null, vuot: 0 },
      ],
    },
    danh_muc: DM, cho_nhan: [], kho_tp: 'Kho TP',
  };
}
const GOI = [];
async function moNhapKho(r) {
  GOI.length = 0;
  const call = async (method, args) => {
    GOI.push([method, args]);
    if (method === 'sx.api.khotp.phieu_dang_mo') return r;
    if (method === 'sx.api.khotp.ds_phieu_nhap') return { ds: [], tong: 0, trang: 1, so_trang: 1 };
    if (method === 'sx.api.khotp.sua_phieu') return { dong: [] };
    return {};
  };
  const c = new E('div');
  await NK.render({ container: c, call, refresh: () => {}, boot: { hom_nay: NGAY } });
  return c;
}
// Cửa sổ chọn sản phẩm đang mở: danh sách vẽ trong khung con #sx-cs-ds.
const chonSP = (item) => moi(MO[MO.length - 1].body.querySelector('#sx-cs-ds').querySelector(`[data-item="${item}"]`));
const guiLuu = () => JSON.parse((GOI.filter(([m]) => m === 'sx.api.khotp.sua_phieu').pop() || [])[1].rows);
const choRe = () => new Promise((r) => { setTimeout(r, 0); });

{
  const c = await moNhapKho(phieu(false));
  const box = c.querySelector('#sx-nk-rows');
  let p = moi(box.querySelectorAll('.sx-vh-sl')[0]);
  kiem('người lập bấm SỐ của dòng → bàn số "Sửa dòng" điền sẵn 21 thùng 3 hộp + HSD mặc định của dòng',
    p && p.m.kicker === 'Sửa dòng' && /Thùng · 21/.test(p.tabs()[0]) && p.hsd() === '2027-04-09' && p.mdBat(),
    p && p.m.kicker);
  p.go('20');
  p.tab(1);
  p.go('5');
  p.luu();
  c.querySelector('#sx-nk-luu').bam();
  await choRe();
  let g = guiLuu();
  kiem('lưu phiếu: số LẬP và số ĐẾM cùng = 245, chi tiết 20 thùng 5 hộp, HSD vẫn mặc định (null)',
    g.length === 1 && g[0].so_lap === 245 && g[0].so_dem === 245 && g[0].hsd === null
    && bang(g[0].lap_uom, [{ uom: 'Thùng', sl: 20, he_so: 12 }, { uom: 'Hộp', sl: 5, he_so: 1 }])
    && bang(g[0].dem_uom, g[0].lap_uom), g);

  p = moi(c.querySelector('#sx-nk-rows').querySelectorAll('[data-hsd]')[0]);
  kiem('bấm HSD của dòng → mở CÙNG bàn số (số đang có giữ nguyên)', p && /Thùng · 20/.test(p.tabs()[0])
    && /Hộp · 5/.test(p.tabs()[1]), p && p.tabs());
  p.nhanh(3);
  p.luu();
  c.querySelector('#sx-nk-luu').bam();
  await choRe();
  g = guiLuu();
  kiem('đổi HSD trên bàn số → dòng mang HSD đó, số không đổi', g[0].hsd === '2027-01-09' && g[0].so_dem === 245, g);

  c.querySelector('#sx-nk-tim').bam();
  p = chonSP('TP-SEN');
  kiem('TÌM SẢN PHẨM → chọn mã → vào THẲNG bàn số (không qua cửa sổ chọn dòng / HSD)', p
    && p.m.kicker === 'Thêm sản phẩm' && p.so() === '0', p && p.m.kicker);
  kiem('dòng HSD khác của mã hiện thành ô bấm "HSD 09/01/27 · 245"', p.daCo().length === 1
    && /HSD 09\/01\/27 · 245/.test(p.daCo()[0].textContent), p.daCo().map((b) => b.textContent));
  p.go('10');
  p.datHsd('2027-01-09');
  kiem('D218: HSD trùng dòng đang có → bàn số nói trước "cộng vào dòng đang có 245 → 365"',
    /cộng vào dòng đang có 245 → 365/.test(p.goiY()) && /cùng HSD thì cộng vào/.test(p.m.body.innerHTML), p.goiY());
  TOAST.length = 0;
  p.luu();
  c.querySelector('#sx-nk-luu').bam();
  await choRe();
  g = guiLuu();
  kiem('D218: lưu trùng HSD → CỘNG vào dòng đó (không chặn, không đẻ dòng thứ hai): 245 + 120 = 365, '
    + 'thùng / hộp cộng theo đơn vị (20 thùng 5 hộp + 10 thùng = 30 thùng 5 hộp)', p.dong() && g.length === 1
    && g[0].so_lap === 365 && g[0].so_dem === 365 && g[0].hsd === '2027-01-09'
    && bang(g[0].lap_uom, [{ uom: 'Thùng', sl: 30, he_so: 12 }, { uom: 'Hộp', sl: 5, he_so: 1 }])
    && bang(g[0].dem_uom, g[0].lap_uom), g);
  kiem('… và nói ra đã cộng', TOAST.some(([t]) => t === 'Cộng vào dòng HSD 09/01/27: 245 + 120 = 365'), TOAST);

  c.querySelector('#sx-nk-tim').bam();
  p = chonSP('TP-SEN');
  p.go('10');
  kiem('HSD mặc định chưa có dòng → không có chữ "cộng vào"', !/cộng vào/.test(p.goiY()), p.goiY());
  p.luu();
  c.querySelector('#sx-nk-luu').bam();
  await choRe();
  g = guiLuu();
  kiem('HSD mặc định → thêm dòng thứ hai: 10 thùng = 120, HSD null', g.length === 2 && g[1].item === 'TP-SEN'
    && g[1].so_lap === 120 && g[1].hsd === null && bang(g[1].lap_uom, [{ uom: 'Thùng', sl: 10, he_so: 12 }]), g);

  c.querySelector('#sx-nk-tim').bam();
  p = chonSP('TP-SEN');
  kiem('D218: chọn lại mã đã có dòng HSD mặc định → vẫn là DÒNG MỚI (ô số trống, chưa gõ thì chưa nói "cộng vào"), '
    + 'hai dòng đang có là ô bấm', p && p.m.kicker === 'Thêm sản phẩm' && p.so() === '0' && p.daCo().length === 2
    && !/cộng vào/.test(p.goiY()), p && `${p.m.kicker} | ${p.goiY()}`);
  p.go('5');
  kiem('… gõ 5 thùng → "cộng vào dòng đang có 120 → 180"', /cộng vào dòng đang có 120 → 180/.test(p.goiY()), p.goiY());
  p.luu();
  c.querySelector('#sx-nk-luu').bam();
  await choRe();
  g = guiLuu();
  kiem('… LƯU → dòng HSD mặc định thành 15 thùng = 180, HSD vẫn null (đi theo ngày phiếu)', g.length === 2
    && g[1].so_lap === 180 && g[1].so_dem === 180 && g[1].hsd === null
    && bang(g[1].lap_uom, [{ uom: 'Thùng', sl: 15, he_so: 12 }]), g);

  c.querySelector('#sx-nk-tim').bam();
  p = chonSP('TP-SEN');
  p = moi(p.daCo()[0]);
  kiem('bấm ô dòng kia trên bàn số → chuyển sang sửa dòng HSD 09/01/27 (30 thùng 5 hộp)', p && p.m.kicker === 'Sửa dòng'
    && p.hsd() === '2027-01-09' && /Thùng · 30/.test(p.tabs()[0]) && /Hộp · 5/.test(p.tabs()[1]), p && p.hsd());
  p.macDinh();
  kiem('… đổi HSD sang mặc định (trùng dòng kia) → "cộng vào dòng đang có 180 → 545"',
    /cộng vào dòng đang có 180 → 545/.test(p.goiY()), p.goiY());
  p.luu();
  c.querySelector('#sx-nk-luu').bam();
  await choRe();
  g = guiLuu();
  kiem('D218: SỬA một dòng sang trùng HSD dòng khác → hai dòng gộp làm một: 545 = 45 thùng 5 hộp, cả số lập lẫn số đếm',
    g.length === 1 && g[0].so_lap === 545 && g[0].so_dem === 545 && g[0].hsd === null
    && bang(g[0].lap_uom, [{ uom: 'Thùng', sl: 45, he_so: 12 }, { uom: 'Hộp', sl: 5, he_so: 1 }])
    && bang(g[0].dem_uom, g[0].lap_uom), g);

  c.querySelector('#sx-nk-tim').bam();
  p = chonSP('TP-DO');
  kiem('mã một đơn vị: không tab, HSD mặc định = ngày + 90 ngày', p && !p.tabs().length && p.hsd() === '2027-01-07',
    p && p.hsd());
  p.go('40');
  p.luu();
  c.querySelector('#sx-nk-luu').bam();
  await choRe();
  g = guiLuu();
  kiem('thêm dòng Đỗ 40 hộp, chi tiết null', g.length === 2 && g[1].item === 'TP-DO' && g[1].so_dem === 40
    && g[1].lap_uom === null, g);
  c.querySelector('#sx-nk-tim').bam();
  p = chonSP('TP-DO');
  p.go('15');
  p.luu();
  c.querySelector('#sx-nk-luu').bam();
  await choRe();
  g = guiLuu();
  kiem('mã một đơn vị thêm dòng cùng HSD → cộng: 40 + 15 = 55, chi tiết vẫn null', g.length === 2
    && g[1].so_lap === 55 && g[1].so_dem === 55 && g[1].lap_uom === null && g[1].dem_uom === null, g);

  p = moi(c.querySelector('#sx-nk-rows').querySelectorAll('.sx-vh-sl')[1]);
  p.go('0');
  p.luu();
  c.querySelector('#sx-nk-luu').bam();
  await choRe();
  g = guiLuu();
  kiem('sửa dòng về 0 → bỏ dòng', g.length === 1 && g[0].item === 'TP-SEN', g);
}
{
  const r = phieu(true);
  r.nhap.dong[0].dem_uom = CT_DEM;
  const c = await moNhapKho(r);
  const p = moi(c.querySelector('#sx-nk-rows').querySelectorAll('.sx-vh-sl')[0]);
  kiem('thủ kho bấm SỐ → "Số thủ kho đếm", có dòng phụ "phiếu ghi 255"', p && p.m.kicker === 'Số thủ kho đếm'
    && /phiếu ghi 255/.test(p.goiY()), p && `${p.m.kicker} | ${p.goiY()}`);
  kiem('… dựng ô từ cách chia CỦA CỘT ĐẾM (20 thùng 15 hộp), không phải cột lập / tự chia',
    /Thùng · 20/.test(p.tabs()[0]) && /Hộp · 15/.test(p.tabs()[1]), p.tabs());
  p.go('19');
  p.luu();
  c.querySelector('#sx-nk-duyet').bam();
  await choRe();
  const g = guiLuu();
  kiem('thủ kho sửa: chỉ số ĐẾM đổi (243), số người lập giữ 255 — chỗ lệch còn nguyên để xem',
    g[0].so_dem === 243 && g[0].so_lap === 255 && bang(g[0].lap_uom, CT255)
    && bang(g[0].dem_uom, [{ uom: 'Thùng', sl: 19, he_so: 12 }, { uom: 'Hộp', sl: 15, he_so: 1 }]), g);
  kiem('duyệt: lưu số trước rồi mới hỏi xác nhận', HOI.length > 0 && /243/.test(HOI[HOI.length - 1].message));

  c.querySelector('#sx-nk-tim').bam();
  const q = chonSP('TP-SEN');
  q.go('2');
  kiem('D218: thủ kho thêm một chồng cùng HSD → "cộng vào dòng đang có 243 → 267"',
    /cộng vào dòng đang có 243 → 267/.test(q.goiY()), q.goiY());
  q.luu();
  c.querySelector('#sx-nk-duyet').bam();
  await choRe();
  const g2 = guiLuu();
  kiem('D218: dòng MỚI của thủ kho cộng vào dòng đang có CHỈ cộng số đếm (243 + 24 = 267 = 21 thùng 15 hộp) — số '
    + 'người lập giữ 255: lệch +12 là phần đếm thêm được so với phiếu', g2.length === 1 && g2[0].so_dem === 267
    && g2[0].so_lap === 255 && bang(g2[0].lap_uom, CT255)
    && bang(g2[0].dem_uom, [{ uom: 'Thùng', sl: 21, he_so: 12 }, { uom: 'Hộp', sl: 15, he_so: 1 }]), g2);
  kiem('… dòng hiện "phiếu ghi 255 · lệch +12"', /phiếu ghi 255 · lệch \+12/.test(c.querySelector('#sx-nk-rows').textContent),
    c.querySelector('#sx-nk-rows').textContent);
}
{
  // D218: thủ kho SỬA một dòng sang trùng HSD dòng khác — hai dòng người lập ghi hoá ra là một lô: cộng CẢ số lập.
  const r = phieu(true);
  r.nhap.dong = [
    { item: 'TP-SEN', ten: 'Sen 300g', dvt: 'Hộp', so_lap: 30, so_dem: 30, lap_uom: null, dem_uom: null, lech: 0,
      hsd: '2027-01-09', hsd_goi_y: '2027-04-09', co_bom: true, xx_hsd: '', xx: null, vuot: 0 },
    { item: 'TP-SEN', ten: 'Sen 300g', dvt: 'Hộp', so_lap: 5, so_dem: 5, lap_uom: [{ uom: 'Hộp', sl: 5, he_so: 1 }],
      dem_uom: [{ uom: 'Hộp', sl: 5, he_so: 1 }], lech: 0, hsd: null, hsd_goi_y: '2027-04-09', co_bom: true, xx_hsd: '',
      xx: null, vuot: 0 },
  ];
  const c = await moNhapKho(r);
  const p = moi(c.querySelector('#sx-nk-rows').querySelectorAll('.sx-vh-sl')[0]);
  p.macDinh();
  kiem('thủ kho đổi HSD dòng 09/01/27 sang mặc định → "cộng vào dòng đang có 5 → 35"',
    /cộng vào dòng đang có 5 → 35/.test(p.goiY()), p.goiY());
  p.luu();
  c.querySelector('#sx-nk-duyet').bam();
  await choRe();
  const g = guiLuu();
  kiem('D218: … cộng cả số LẬP (30 + 5 = 35) lẫn số đếm; dòng chưa có cách chia chia tạm (30 = 2 thùng 6 hộp), '
    + 'thùng xếp trước hộp', g.length === 1 && g[0].so_lap === 35 && g[0].so_dem === 35 && g[0].hsd === null
    && bang(g[0].lap_uom, [{ uom: 'Thùng', sl: 2, he_so: 12 }, { uom: 'Hộp', sl: 11, he_so: 1 }])
    && bang(g[0].dem_uom, g[0].lap_uom), g);
}
{
  const r = phieu(true);
  r.nhap.dong[0] = { ...r.nhap.dong[0], so_lap: 12, so_dem: 12, lap_uom: [{ uom: 'Thùng', sl: 1, he_so: 12 }],
    dem_uom: [{ uom: 'Thùng', sl: 1, he_so: 12 }] };
  const c = await moNhapKho(r);
  c.querySelector('#sx-nk-tim').bam();
  const p = chonSP('TP-SEN');
  p.go('2');
  p.luu();
  c.querySelector('#sx-nk-duyet').bam();
  await choRe();
  const g = guiLuu();
  kiem('thủ kho thêm 2 thùng vào dòng 1 thùng: đếm 3 thùng = 36; cách chia số lập giữ nguyên "1 thùng" (không đẻ ô 0 hộp)',
    g.length === 1 && g[0].so_dem === 36 && g[0].so_lap === 12
    && bang(g[0].dem_uom, [{ uom: 'Thùng', sl: 3, he_so: 12 }]) && bang(g[0].lap_uom, [{ uom: 'Thùng', sl: 1, he_so: 12 }]), g);
}
{
  const r = phieu(false);
  r.nhap = null;
  r.cho_nhan = [{ item: 'TP-SEN', ten: 'Sen 300g', dvt: 'Hộp', uoms: UOMS, con: 30, chia: [{ hsd: '2027-04-01', con: 30 }] }];
  const c = await moNhapKho(r);
  let p = moi(c.querySelector('[data-cn="TP-SEN"]'));
  kiem('chưa có phiếu, bấm mã "vừa vào hộp" → bàn số điền sẵn 2 thùng 6 hộp + HSD theo ngày đóng hộp',
    p && /Thùng · 2/.test(p.tabs()[0]) && /Hộp · 6/.test(p.tabs()[1]) && p.hsd() === '2027-04-01',
    p && `${p.tabs()} ${p.hsd()}`);
  kiem('… nút "mặc định" là HSD theo ngày đóng hộp (đang sáng)', p.mdBat());
  p.luu();
  await choRe();
  const tao = () => GOI.filter(([m]) => m === 'sx.api.khotp.tao_phieu_nhap').map(([, a]) => JSON.parse(a.rows));
  let rows = tao()[0];
  kiem('LƯU → lập phiếu kèm dòng: 30, chi tiết thùng / hộp, HSD theo ngày đóng hộp',
    rows && rows.length === 1 && rows[0].so_luong === 30 && rows[0].hsd === '2027-04-01'
    && bang(rows[0].chi_tiet, [{ uom: 'Thùng', sl: 2, he_so: 12 }, { uom: 'Hộp', sl: 6, he_so: 1 }]), rows);
  p = moi(c.querySelector('[data-cn="TP-SEN"]'));
  p.go('1');
  p.nhanh(9);
  p.luu();
  await choRe();
  rows = tao()[1];
  kiem('đổi số + HSD trên bàn số → phiếu lập theo đúng số + HSD vừa gõ (1 thùng 6 hộp = 18, HSD +9T)',
    rows && rows[0].so_luong === 18 && rows[0].hsd === '2027-07-09', rows);
}

// ═════════════════════════════════════════════════════════════════════
console.log('\n-- Vào hộp Tết: cùng bàn số --');
{
  const goi = [];
  const call = async (method, args) => {
    goi.push([method, args]);
    if (method === 'sx.api.tet.danh_muc') {
      return { rows: [{ item: 'TP-TET', ten: 'Hộp Tết Sen', dvt: 'Hộp', uoms: UOMS, han_dung_thang: 6 }],
        ma_quet: { sp: {} }, chua_co_nhom: false };
    }
    if (method === 'sx.api.tet.gan_day') return [];
    if (method === 'sx.api.tet.luu') return { phieu: 'PNK-0009', tong: 96 };
    return {};
  };
  const c = new E('div');
  await TET.render({ container: c, call, boot: { hom_nay: NGAY } });
  const chon = () => {
    c.querySelector('#tet-them').bam();
    return moi(MO[MO.length - 1].body.querySelector('#tet-ds-sp').querySelector('[data-item="TP-TET"]'));
  };
  let p = chon();
  kiem('THÊM HÀNG TẾT → chọn mã → bàn số một màn (kicker Vào hộp Tết, tab Thùng / Hộp, HSD mặc định)',
    /^Vào hộp Tết/.test(p.m.kicker) && p.tabs().length === 2 && p.hsd() === '2027-04-09', p.m.kicker);
  p.go('5');
  p.luu();
  p = chon();
  kiem('D220: chọn lại mã đã có dòng HSD mặc định → vẫn là DÒNG MỚI (ô số trống), dòng kia là ô "HSD 09/04/27 · 60"',
    p.so() === '0' && p.daCo().length === 1 && /HSD 09\/04\/27 · 60/.test(p.daCo()[0].textContent)
    && /cùng HSD thì cộng vào/.test(p.m.body.innerHTML), p.daCo().map((b) => b.textContent));
  p.go('2');
  kiem('… gõ 2 thùng → bàn số nói trước "cộng vào dòng đang có 60 → 84"', /cộng vào dòng đang có 60 → 84/.test(p.goiY()),
    p.goiY());
  TOAST.length = 0;
  p.luu();
  // Số dòng = số nút số của dòng; chữ cả khung để đọc từng dòng theo thứ tự (DOM giả cắt textContent ở thẻ đóng đầu).
  const dongTet = () => {
    const b = c.querySelector('#tet-dong');
    return { n: b.querySelectorAll('[data-sl]').length, t: b.textContent };
  };
  kiem('… LƯU → cộng vào dòng đó: 7 thùng = 84, vẫn một dòng; báo đã cộng', p.dong() && dongTet().n === 1
    && /7 thùng = 84/.test(dongTet().t) && TOAST.some(([t]) => t === 'Cộng vào dòng HSD 09/04/27: 60 + 24 = 84'),
    [dongTet(), TOAST]);
  p = moi(c.querySelector('#tet-dong').querySelectorAll('[data-sl]')[0]);
  p.nhanh(3);
  p.luu();
  p = chon();
  p.go('3');
  p.luu();
  kiem('dòng đó đổi HSD (09/01/27), thêm dòng HSD mặc định 3 thùng → hai dòng hai lô', dongTet().n === 2
    && /7 thùng = 84[\s\S]*HSD 09\/01\/27[\s\S]*3 thùng = 36[\s\S]*HSD 09\/04\/27/.test(dongTet().t), dongTet());
  p = chon();
  kiem('chọn lại mã → dòng mới, hai dòng đang có là ô bấm', p.so() === '0' && p.daCo().length === 2,
    p.daCo().map((b) => b.textContent));
  p.datHsd('2027-01-09');
  p.tab(1);
  p.go('6');
  kiem('… HSD trùng dòng 09/01/27 → "cộng vào dòng đang có 84 → 90"', /cộng vào dòng đang có 84 → 90/.test(p.goiY()),
    p.goiY());
  p.luu();
  kiem('… LƯU → dòng 09/01/27 thành 7 thùng 6 hộp = 90 (thùng / hộp cộng theo đơn vị)', dongTet().n === 2
    && /7 thùng \+ 6 hộp = 90[\s\S]*HSD 09\/01\/27[\s\S]*3 thùng = 36/.test(dongTet().t), dongTet());
  p = chon();
  p = moi(p.daCo()[0]);
  kiem('bấm ô dòng đang có trên bàn số → chuyển sang bàn số của dòng HSD 09/01/27 (7 thùng 6 hộp)', p
    && p.hsd() === '2027-01-09' && /Thùng · 7/.test(p.tabs()[0]) && /Hộp · 6/.test(p.tabs()[1]), p && p.hsd());
  p = moi(c.querySelector('#tet-dong').querySelectorAll('[data-hsd]')[1]);
  kiem('bấm HSD của dòng → bàn số của dòng đó (3 thùng, HSD mặc định)', p && p.hsd() === '2027-04-09'
    && /Thùng · 3/.test(p.tabs()[0]), p && p.hsd());
  p.datHsd('2027-01-09');
  kiem('… SỬA dòng sang HSD trùng dòng kia → "cộng vào dòng đang có 90 → 126"',
    /cộng vào dòng đang có 90 → 126/.test(p.goiY()), p.goiY());
  p.luu();
  kiem('… LƯU → hai dòng gộp làm một: 10 thùng 6 hộp = 126', dongTet().n === 1
    && /10 thùng \+ 6 hộp = 126/.test(dongTet().t), dongTet());
  p = chon();
  p.go('2');
  p.luu();
  c.querySelector('#tet-luu').bam();
  await HOI[HOI.length - 1].onConfirm();
  const luu = goi.find(([m]) => m === 'sx.api.tet.luu');
  const rows = luu && JSON.parse(luu[1].rows);
  kiem('LƯU: mỗi lô một dòng — 126 (HSD 09/01/27) và 24 (HSD mặc định tính sẵn)', bang(rows, [
    { item: 'TP-TET', so: 126, chi_tiet: [{ uom: 'Thùng', sl: 10, he_so: 12 }, { uom: 'Hộp', sl: 6, he_so: 1 }],
      hsd: '2027-01-09' },
    { item: 'TP-TET', so: 24, chi_tiet: [{ uom: 'Thùng', sl: 2, he_so: 12 }], hsd: '2027-04-09' },
  ]), rows);
}

// ═════════════════════════════════════════════════════════════════════
console.log('\n-- Kiểm kê (D154): đếm bằng cùng bàn số --');
{
  const goi = [];
  const KH = { chot: false, loi: [] };
  const st = { phieu: null, dem: {} };
  const HANG = [
    { item: 'TP-SEN', ten: 'Bánh sen', dvt: 'Hộp', uoms: UOMS, so_sach: 180, chua_hsd: 150, thu_hoi: 0,
      theo_hsd: [{ hsd: '2027-06-08', so: 30 }], khong_lo: false },
    { item: 'TP-DO', ten: 'Bột đậu', dvt: 'Gói', uoms: [], so_sach: 40, chua_hsd: 40, thu_hoi: 0, theo_hsd: [],
      khong_lo: false },
    // D189: mã chưa quản lý lô — đếm được, chốt bật lô; mã còn tồn ở kho khác thì báo ngay trên dòng.
    { item: 'TP-RONG', ten: 'Thỏi vàng Rồng', dvt: 'Hộp', uoms: [], so_sach: 10439, chua_hsd: 10439, thu_hoi: 0,
      theo_hsd: [], khong_lo: true, bat_lo: true, le_khong_lo: 0,
      kho_khac: [{ kho: 'CH Bạch Đằng', so: 54, cty_khac: false }, { kho: 'Xưởng', so: -20093, cty_khac: false }] },
    { item: 'TP-TUI', ten: 'Túi 250g', dvt: 'Hộp', uoms: [], so_sach: 8, chua_hsd: 8, thu_hoi: 0, theo_hsd: [],
      khong_lo: true, bat_lo: true, le_khong_lo: 0, kho_khac: [{ kho: 'Kho Cty B', so: 2, cty_khac: true }] },
  ];
  const tq = () => ({
    kho: 'Kho TP', duoc_chot: KH.chot, hom_nay: NGAY, bay_gio: '2026-10-09T10:00', phieu: st.phieu, danh_muc: [],
    gan_day: st.gan_day || [], canh_bao: [],
    hang: HANG.map((h) => ({ ...h, da_dem: !!st.dem[h.item], dem: st.dem[h.item] || [],
      tong_dem: (st.dem[h.item] || []).reduce((a, x) => a + x.so, 0) })),
  });
  const call = async (m, a = {}) => {
    goi.push([m, a]);
    if (m === 'sx.api.kiemke.bat_dau') st.phieu = { name: 'KK-1', bat_dau_luc: '2026-10-09 08:15', duoc_huy: true };
    if (m === 'sx.api.kiemke.ghi') {
      const ds = (st.dem[a.item] || []).filter((x) => x.hsd);
      const i = a.hsd_cu ? ds.findIndex((x) => x.hsd === a.hsd_cu) : -1;
      if (Number(a.so_dem) <= 0) ds.splice(i, 1);
      else if (i >= 0) ds[i] = { hsd: a.hsd, so: Number(a.so_dem), chi_tiet: a.chi_tiet ? JSON.parse(a.chi_tiet) : null };
      else ds.push({ hsd: a.hsd, so: Number(a.so_dem), chi_tiet: a.chi_tiet ? JSON.parse(a.chi_tiet) : null });
      ds.sort((x, y) => (x.hsd < y.hsd ? -1 : 1));          // server xếp dòng theo HSD
      if (ds.length) st.dem[a.item] = ds; else delete st.dem[a.item];
    }
    if (m === 'sx.api.kiemke.het_hang') st.dem[a.item] = [{ hsd: null, so: 0 }];
    if (m === 'sx.api.kiemke.dem_lai') delete st.dem[a.item];
    if (m === 'sx.api.kiemke.dat_thoi_diem') st.phieu = { ...st.phieu, thoi_diem: String(a.thoi_diem || '').slice(0, 16) };
    if (m === 'sx.api.kiemke.huy_chot') {         // D196
      st.phieu = { name: 'KK-2', bat_dau_luc: '2026-10-09 08:15', thoi_diem: '', duoc_huy: true };
      st.gan_day = st.gan_day.map((g) => (g.name === a.name ? { ...g, trang_thai: 'Đã huỷ' } : g));
      return { ...tq(), huy_chot: { cu: a.name, moi: 'KK-2' } };
    }
    if (m === 'sx.api.kiemke.xem_truoc') {
      return { name: 'KK-1', loi: KH.loi, canh_bao: [], duoc_chot: KH.chot,
        ma: [{ item: 'TP-SEN', ten: 'Bánh sen', so_sach: 180, dem: 120, chuyen: 120, lo_cu: 2, thieu: 60, thua: 0,
          bu_am: 0, thu_hoi: 0 },
        { item: 'TP-DO', ten: 'Bột đậu', so_sach: 40, dem: 0, chuyen: 0, lo_cu: 0, thieu: 40, thua: 0, bu_am: 0,
          thu_hoi: 0, chua_dem: true },
        { item: 'TP-RONG', ten: 'Thỏi vàng Rồng', so_sach: 50, dem: 55, chuyen: 50, lo_cu: 1, thieu: 0, thua: 5,
          bu_am: 0, thu_hoi: 0, bat_lo: true }],
        tong: { so_ma: 3, so_sach: 270, dem: 175, phieu_kho: 3, ve_0: 1, bat_lo: 1,
          kho_am: [{ ten: 'Thỏi vàng Rồng', kho: 'Xưởng', so: -20093 }],
          thoi_diem: st.phieu.thoi_diem || '', bat_lui: st.phieu.thoi_diem ? 1 : 0 } };
    }
    if (m === 'sx.api.kiemke.chot') { st.phieu = null; return { name: 'KK-1', so_ma: 1, tong_lech: -60, so_phieu_kho: 2 }; }
    // D193: dọn tồn âm thành phẩm ở Kho Xưởng sản xuất
    if (m === 'sx.api.tonam.ds_am') {
      return { kho: 'Xưởng sản xuất - HGC', loi: null, duoc_don: KH.chot,
        dong: st.da_don ? [] : [
          { item: 'TP-RONG', ten: 'Thỏi vàng Rồng', batch: null, hsd: null, so: -20093, gia: 12000, gia_tri: 241116000 },
          { item: 'TP-SEN', ten: 'Bánh sen', batch: 'SEN-HSD010926', hsd: '2026-09-01', so: -3, gia: 0, gia_tri: 0 }],
        tong: st.da_don ? { so_dong: 0, so_ma: 0, so_luong: 0, gia_tri: 0 }
          : { so_dong: 2, so_ma: 2, so_luong: 20096, gia_tri: 241116000 },
        lan_truoc: st.da_don ? [{ lan: 'DA-091026-100000', ngay: '2026-10-09', phieu: ['SE-9', 'SE-10'] }] : [] };
    }
    if (m === 'sx.api.tonam.don_am') {
      st.da_don = true;
      return { kho: 'Xưởng sản xuất - HGC', lan: 'DA-091026-100000', phieu: ['SE-9', 'SE-10'], so_dong: 2, so_ma: 2,
        so_luong: 20096, gia_tri: 241116000 };
    }
    if (m === 'sx.api.tonam.bien_ban') return '<div>danh sách</div>';
    // D198: tồn không lô còn lại của mã đã bật lô
    if (m === 'sx.api.lo_cu.ds_du') {
      if (st.da_don_du) {
        return { dong: [], duoc_don: KH.chot, tong: { so_dong: 0, so_ma: 0, dieu_chinh: 0 },
          lan_truoc: [{ lan: 'DL-091026-100000', ngay: '2026-10-09', phieu: ['SE-21', 'SE-22'] }] };
      }
      return { duoc_don: KH.chot, lan_truoc: [], tong: { so_dong: 3, so_ma: 2, dieu_chinh: 12000 },
        dong: [
          { item: 'TP-LC', ten: 'Bánh lá cẩm', kho: 'CH Ba', so: -5, cach: 'doi_lo',
            lay: [{ batch: 'LC-HSD010327', so: 2 }], vao: null, thieu: 3, gia: 12000, gia_tri: 60000, ct: [] },
          { item: 'TP-LC', ten: 'Bánh lá cẩm', kho: 'Kho TP', so: 1, cach: 'dieu_chinh', lay: [], vao: null, thieu: 0,
            gia: 12000, gia_tri: 12000, ct: ['Sales Invoice SI-1 (huỷ)', 'Sales Invoice SI-2'] },
          { item: 'TP-LD', ten: 'Bánh lá dứa', kho: 'CH Le', so: 2, cach: 'doi_lo', lay: [], vao: 'LD-TONCU', thieu: 0,
            gia: 9000, gia_tri: 18000, ct: ['DN-1', 'DN-2', 'DN-3', 'DN-4', 'DN-5', 'DN-6'] },
          { item: 'Mix510', ten: 'Bánh đậu xanh Mix 510g', kho: 'CH Tuệ Tĩnh', so: -48, cach: 'dieu_chinh',
            kk: 'Stock Reconciliation MAT-RECO-2026-00025 21/10 11:11', lay: [], vao: null, thieu: 0, gia: 63000,
            gia_tri: 3024000, ct: [] }] };
    }
    if (m === 'sx.api.lo_cu.don_du') {
      st.da_don_du = true;
      return { lan: 'DL-091026-100000', phieu: ['SE-21', 'SE-22'], so_dong: 3, so_ma: 2,
        con_thieu: [{ ten: 'Bánh lá cẩm', kho: 'CH Ba', so: 3 }] };
    }
    if (m === 'sx.api.lo_cu.bien_ban') return '<div>danh sách không lô</div>';
    return tq();
  };
  const loiGoi = (m) => goi.filter((g) => g[0] === m).pop();
  const c = new E('div');
  await KK.render({ container: c, call, boot: {} });
  kiem('chưa có phiếu: nhắc số mã còn hàng chưa ghi HSD (cả mã chưa quản lý lô) + nút BẮT ĐẦU',
    /4 mã còn hàng chưa ghi HSD · 10\.637/.test(c.innerHTML) && !!c.querySelector('#kk-bat'), c.innerHTML.slice(0, 600));
  kiem('D228: chưa có phiếu — chọn "Mã không đếm khi chốt", mặc định GIỮ NGUYÊN (nói rõ); mã đã đếm mỗi loại mỗi HSD một lô',
    /Mã không đếm khi chốt/.test(c.innerHTML) && /data-kd="Giữ nguyên" aria-pressed="true"/.test(c.innerHTML)
    && /class="sx-np-chip sx-np-chip-on" data-kd="Giữ nguyên"/.test(c.innerHTML)
    && /class="sx-np-chip" data-kd="Về 0"/.test(c.innerHTML)
    && /data-kd="Về 0" aria-pressed="false"/.test(c.innerHTML) && /mã không đếm giữ nguyên tồn/.test(c.innerHTML)
    && /mỗi loại, mỗi HSD một lô/.test(c.innerHTML), c.innerHTML.slice(0, 1200));
  c.querySelector('[data-kd="Về 0"]').bam();
  kiem('… bấm "Về 0 — đặt lại toàn kho" → nói rõ D188: đặt lại toàn bộ kho thành phẩm, mã có tồn mà không đếm về 0',
    /data-kd="Về 0" aria-pressed="true"/.test(c.innerHTML)
    && /đặt lại toàn bộ kho thành phẩm — mã có tồn mà không đếm về 0/.test(c.innerHTML));
  const tomKK = () => (c.innerHTML.match(/<summary class="sx-no-tom">([\s\S]*?)<\/summary>/) || [])[1] || '';
  kiem('D209: thẻ GẬP sẵn (details không open); dòng gập: tên thẻ + mã còn hàng chưa ghi HSD (đỏ)',
    /^<details class="sx-no-gap"><summary/.test(c.innerHTML) && tomKK().includes('Kiểm kê kho thành phẩm')
    && tomKK().includes('<span class="sx-no-nhac-gap">4 mã còn hàng chưa ghi HSD</span>'), tomKK());
  c.querySelector('#kk-bat').bam();
  await choRe();
  kiem('D209: đang đếm → dòng gập nói phiếu đang đếm dở + tiến độ (xanh)',
    tomKK().includes('<span class="sx-no-nhac-lam">Đang đếm dở phiếu KK-1 — Đã đếm 0/4 mã</span>'), tomKK());
  kiem('D228: BẮT ĐẦU gửi lựa chọn đã bấm (Về 0)', loiGoi('sx.api.kiemke.bat_dau')[1].khong_dem === 'Về 0',
    loiGoi('sx.api.kiemke.bat_dau'));
  kiem('BẮT ĐẦU → phiếu đang đếm, mã chưa đếm có nút + HSD / Không còn',
    !!c.querySelector('[data-them="0"]') && !!c.querySelector('[data-het="1"]'), c.innerHTML.slice(0, 200));
  kiem('… mã có tồn chưa đếm ghi "chưa đếm — chốt về 0"; nhắc đang kiểm kê nói chốt đặt lại toàn kho',
    (c.innerHTML.match(/chưa đếm — chốt về 0/g) || []).length === 4 && /đặt lại toàn kho theo số đếm/.test(c.innerHTML));
  kiem('D189: mã chưa quản lý lô là dòng đếm được (+ HSD, Không còn), ghi "chốt sẽ bật lô"; tính vào số mã phải đếm',
    !!c.querySelector('[data-them="2"]') && !!c.querySelector('[data-het="2"]')
    && /Mã chưa quản lý theo lô — chốt sẽ bật lô: tồn cũ không lô về 0, số đếm vào lô theo HSD/.test(c.innerHTML)
    && /Đã đếm 0\/4 mã/.test(c.innerHTML) && !/không ghi HSD được/.test(c.innerHTML), c.innerHTML.slice(0, 400));
  kiem('D191: tồn ở kho khác cùng công ty — nói trước chốt xử lý từng kho (cửa hàng → lô tồn cũ, xưởng âm → về 0), không chặn',
    /Cờ lô là của mã, áp cả kho khác — chốt xử lý luôn: CH Bạch Đằng 54 → lô tồn cũ \(chưa rõ HSD\), vẫn bán được; Xưởng -20\.093 → về 0 \(tồn âm\)/
      .test(c.innerHTML), c.innerHTML.match(/Cờ lô[^<]*/));
  kiem('… kho của công ty khác: ⚠ chưa bật lô được, nói kho, số, cách xử lý',
    /⚠ Mã chưa quản lý theo lô, còn tồn ở kho của công ty khác \(Kho Cty B: 2\) — chưa bật lô được/.test(c.innerHTML));
  const pr = moi(c.querySelector('[data-them="2"]'));
  kiem('… bấm + HSD của mã đó mở bàn số như mã khác (không báo lỗi)', pr && /^Kiểm kê · KK-1/.test(pr.m.kicker)
    && !TOAST.some(([t]) => /không quản lý theo lô/.test(t)));
  let p = moi(c.querySelector('[data-them="0"]'));
  kiem('+ HSD → bàn số một màn: tab thùng / hộp, HSD KHÔNG điền sẵn (phải đọc trên hộp)',
    p && /^Kiểm kê · KK-1/.test(p.m.kicker) && p.tabs().length === 2 && p.hsd() === '', p && p.hsd());
  const chip = p.m.body.querySelectorAll('[data-hsdnhanh]');
  kiem('nút HSD nhanh = các HSD đang có trên sổ của mã; không có +3T…, không có "mặc định"',
    chip.length === 1 && chip[0].textContent === '08/06/27' && !p.m.body.querySelector('[data-thang]') && !p.coMd(),
    chip.map((b) => b.textContent));
  kiem('ô HSD không chặn ngày cũ (hàng hết hạn vẫn phải đếm)', p.minHsd() === undefined, p.minHsd());
  p.go('10');
  chip[0].bam();
  kiem('… bấm nút HSD nhanh điền đúng ngày', p.hsd() === '2027-06-08' && /phiếu|sổ 180/.test(p.goiY()), p.goiY());
  p.luu();
  await choRe();
  let g = loiGoi('sx.api.kiemke.ghi');
  kiem('LƯU → ghi(mã, HSD, 10 thùng = 120, chi tiết thùng / hộp), dòng mới không có hsd_cu',
    g && g[1].item === 'TP-SEN' && g[1].hsd === '2027-06-08' && g[1].so_dem === 120
    && g[1].chi_tiet === JSON.stringify([{ uom: 'Thùng', sl: 10, he_so: 12 }]) && !('hsd_cu' in g[1]), g && g[1]);
  p = moi(c.querySelector('[data-them="0"]'));
  kiem('mở + HSD lần nữa: dòng đã đếm hiện thành ô bấm, nút nhanh bỏ HSD đã đếm',
    p && p.daCo().length === 1 && !p.m.body.querySelectorAll('[data-hsdnhanh]').length, p && p.daCo().map((b) => b.textContent));
  p.go('1');
  p.datHsd('2027-06-08');
  p.luu();
  kiem('trùng HSD dòng đã đếm → chặn ngay trên bàn số', !p.dong() && /đã có dòng HSD 08\/06\/27/.test(p.loi()), p.loi());
  p.tab(1);
  p.go('5');
  p.datHsd('2026-01-01');
  p.luu();
  await choRe();
  g = loiGoi('sx.api.kiemke.ghi');
  kiem('HSD đã qua (hàng hết hạn trong kho) vẫn ghi được', g[1].hsd === '2026-01-01' && p.dong(), g[1]);
  kiem('dòng hết hạn hiện cờ "hết hạn"', /sx-kk-hethan/.test(c.innerHTML) && /hết hạn/.test(c.innerHTML));
  p = moi(c.querySelector('[data-sua="0:1"]'));       // dòng xếp theo HSD: 01/01/26 rồi 08/06/27
  kiem('bấm dòng đã đếm → bàn số của dòng đó (10 thùng, HSD 08/06/27)', p && /Thùng · 10/.test(p.tabs()[0])
    && p.hsd() === '2027-06-08', p && p.tabs());
  p.go('0');
  p.luu();
  await choRe();
  g = loiGoi('sx.api.kiemke.ghi');
  kiem('sửa về 0 → ghi số 0 kèm hsd_cu (server bỏ dòng)', g[1].so_dem === 0 && g[1].hsd_cu === '2027-06-08', g[1]);
  c.querySelector('[data-het="1"]').bam();
  await choRe();
  kiem('KHÔNG CÒN → het_hang(mã)', loiGoi('sx.api.kiemke.het_hang')[1].item === 'TP-DO'
    && /không còn hàng/.test(c.innerHTML));
  c.querySelector('[data-lai="1"]').bam();
  await choRe();
  kiem('ĐẾM LẠI → dem_lai(mã)', loiGoi('sx.api.kiemke.dem_lai')[1].item === 'TP-DO');
  // D195: thời điểm chốt sổ — thủ kho / quản lý đổi được; không đụng số đếm, chỉ tính lại sổ sách tới lúc đó.
  kiem('D195: dòng "Chốt sổ tại: lúc bấm chốt"; không có quyền chốt thì không có nút đổi',
    /Chốt sổ tại: <b>lúc bấm chốt<\/b>/.test(c.innerHTML) && !c.querySelector('#kk-td'));
  KH.chot = true;
  await KK.render({ container: c, call, boot: {} });
  kiem('… thủ kho / quản lý: có nút ✎ Đổi', !!c.querySelector('#kk-td'));
  c.querySelector('#kk-td').bam();
  let hop = MO[MO.length - 1];
  const oTd = hop.body.querySelector('#kk-td-o');
  const nutTd = (t) => hop.body.kids.find((k) => k.textContent === t);
  kiem('bấm Đổi → hộp Thời điểm chốt sổ: ô ngày giờ điền sẵn lúc bắt đầu kiểm kê, không chọn quá hiện tại; nói chứng '
    + 'từ ghi lùi, số đã đếm giữ nguyên; chưa đặt thì không có nút BỎ',
  hop.kicker === 'Kiểm kê · KK-1' && hop.title === 'Thời điểm chốt sổ' && oTd && oTd.value === '2026-10-09T08:15'
    && /max="2026-10-09T10:00"/.test(hop.body.innerHTML) && /lùi về/.test(hop.body.innerHTML)
    && /giữ nguyên/.test(hop.body.innerHTML) && !nutTd('BỎ — CHỐT THEO LÚC BẤM'), hop.body.innerHTML);
  const nGoiTd = goi.length;
  oTd.value = '';
  nutTd('LƯU THỜI ĐIỂM').bam();
  kiem('… để trống mà LƯU → báo chọn ngày giờ, không gọi server', goi.length === nGoiTd
    && TOAST.some(([t, k]) => k === 'err' && /Chọn ngày giờ chốt sổ/.test(t)));
  oTd.value = '2026-10-09T08:30';
  nutTd('LƯU THỜI ĐIỂM').bam();
  await choRe();
  kiem('… LƯU → dat_thoi_diem(phiếu, "2026-10-09 08:30") — không gửi số đếm; đóng hộp, báo sổ sách đã tính lại',
    bang(loiGoi('sx.api.kiemke.dat_thoi_diem')[1], { name: 'KK-1', thoi_diem: '2026-10-09 08:30' }) && hop.dong
    && TOAST.some(([t]) => /Chốt sổ tại 09\/10\/26 08:30 — số sổ sách đã tính lại/.test(t)),
  loiGoi('sx.api.kiemke.dat_thoi_diem'));
  kiem('… màn ghi "Chốt sổ tại: 09/10/26 08:30"; nhắc nói sổ sách tính tới lúc đó, chứng từ ghi lùi, chứng từ ở giữa thì '
    + 'đếm lại', /Chốt sổ tại: <b>09\/10\/26 08:30<\/b>/.test(c.innerHTML)
    && /Số sổ sách tính tới 09\/10\/26 08:30; chốt ghi chứng từ kho lùi về lúc đó\. Có chứng từ kho giữa lúc đếm và lúc đó thì đếm lại/
      .test(c.innerHTML), c.innerHTML.match(/sx-kk-nhac">[^<]*/));
  c.querySelector('#kk-xem').bam();
  await choRe();
  const xtTd = MO[MO.length - 1];
  kiem('xem trước: "Chốt sổ tại: 09/10/26 08:30 — sổ sách tính tới lúc đó, chứng từ ghi lùi về lúc đó"',
    /Chốt sổ tại: <b>09\/10\/26 08:30 — sổ sách tính tới lúc đó, chứng từ ghi lùi về lúc đó<\/b>/.test(xtTd.body.innerHTML),
    xtTd.body.innerHTML.slice(0, 300));
  xtTd.body.kids.find((k) => k.textContent === 'CHỐT KIỂM KÊ').bam();
  kiem('… hộp xác nhận: chứng từ ghi lùi về lúc đó; riêng mã bật lô chuyển vào lô lúc bấm',
    /Sinh 3 chứng từ kho, ghi lùi về 09\/10\/26 08:30 \(riêng việc chuyển 1 mã bật lô vào lô theo HSD làm lúc bấm, với tồn hiện tại\)\./
      .test(HOI[HOI.length - 1].message) && /Chốt nhầm thì bấm "Huỷ chốt, mở lại"/.test(HOI[HOI.length - 1].message),
    HOI[HOI.length - 1].message);
  c.querySelector('#kk-td').bam();
  hop = MO[MO.length - 1];
  kiem('mở lại: ô điền thời điểm đang đặt; có nút BỎ', hop.body.querySelector('#kk-td-o').value === '2026-10-09T08:30'
    && !!nutTd('BỎ — CHỐT THEO LÚC BẤM'));
  nutTd('BỎ — CHỐT THEO LÚC BẤM').bam();
  await choRe();
  kiem('… BỎ → dat_thoi_diem(phiếu) không kèm thời điểm; màn về "lúc bấm chốt"',
    bang(loiGoi('sx.api.kiemke.dat_thoi_diem')[1], { name: 'KK-1' }) && hop.dong
    && /Chốt sổ tại: <b>lúc bấm chốt<\/b>/.test(c.innerHTML) && TOAST.some(([t]) => /Bỏ thời điểm chốt sổ/.test(t)));
  KH.chot = false;
  await KK.render({ container: c, call, boot: {} });
  const nhanTruoc = MO.length;
  c.querySelector('#kk-xem').bam();
  await choRe();
  let xm = MO[MO.length - 1];
  kiem('không được chốt (duoc_chot = false) XEM TRƯỚC: thấy kế hoạch, KHÔNG có nút chốt, nhắc báo người chốt',
    MO.length > nhanTruoc && /180 → 120/.test(xm.body.innerHTML) && !xm.body.kids.some((k) => k.textContent === 'CHỐT KIỂM KÊ')
    && xm.body.kids.some((k) => /báo thủ kho \/ quản lý/.test(k.textContent)), xm.body.kids.map((k) => k.textContent));
  KH.chot = true;
  KH.loi = ['Bánh sen: có chứng từ kho sau lúc đếm'];
  c.querySelector('#kk-xem').bam();
  await choRe();
  xm = MO[MO.length - 1];
  kiem('người chốt (thủ kho / quản lý) xem trước mà còn lỗi chặn → hiện lỗi, KHÔNG có nút chốt',
    /sau lúc đếm/.test(xm.body.innerHTML) && !xm.body.kids.some((k) => k.textContent === 'CHỐT KIỂM KÊ'));
  KH.loi = [];
  c.querySelector('#kk-xem').bam();
  await choRe();
  xm = MO[MO.length - 1];
  const nut = xm.body.kids.find((k) => k.textContent === 'CHỐT KIỂM KÊ');
  kiem('được chốt, không lỗi → có nút CHỐT KIỂM KÊ', !!nut);
  kiem('xem trước: mã chưa đếm ghi "chưa đếm → về 0"; cuối: đặt lại toàn bộ kho, 1 mã chưa đếm về 0',
    /chưa đếm → về 0<\/span> · thiếu 40/.test(xm.body.innerHTML) && /đặt lại toàn bộ kho thành phẩm/.test(xm.body.innerHTML)
    && /1 mã chưa đếm về 0/.test(xm.body.innerHTML), xm.body.innerHTML.slice(-400));
  kiem('… mã chuyển sang quản lý lô ghi "bật quản lý lô"; cuối: 1 mã bật quản lý lô (D189)',
    /bật quản lý lô<\/span> · chuyển 50/.test(xm.body.innerHTML) && /; 1 mã bật quản lý lô\./.test(xm.body.innerHTML),
    xm.body.innerHTML.slice(-600));
  nut.bam();
  kiem('… hộp xác nhận nói đặt lại toàn bộ kho + số mã về 0 + số mã bật lô + tồn âm kho khác về 0',
    /^Đặt lại toàn bộ kho thành phẩm theo số đếm\. 3 mã/.test(HOI[HOI.length - 1].message)
    && /1 mã chưa đếm về 0; 1 mã bật quản lý lô; tồn âm ở kho khác đưa về 0: Thỏi vàng Rồng ở Xưởng -20\.093\./
      .test(HOI[HOI.length - 1].message), HOI[HOI.length - 1].message);
  await HOI[HOI.length - 1].onConfirm();
  await choRe();
  kiem('CHỐT → xác nhận 2 bước rồi gọi chot(phiếu), thẻ về trạng thái chưa có phiếu',
    loiGoi('sx.api.kiemke.chot')[1].name === 'KK-1' && !!c.querySelector('#kk-bat')
    && TOAST.some(([t]) => /Đã chốt KK-1/.test(t)));

  // D193: dọn tồn âm thành phẩm ở Kho Xưởng sản xuất
  kiem('D193: thẻ thành phẩm có nút xem tồn âm ở Kho Xưởng sản xuất', /Tồn âm thành phẩm ở Kho Xưởng sản xuất/
    .test(c.querySelector('#kk-am') && c.querySelector('#kk-am').textContent));
  KH.chot = false;
  c.querySelector('#kk-am').bam();
  await choRe();
  let am = MO[MO.length - 1];
  kiem('… bấm → xem từng dòng âm (mã, lô, HSD, giá vốn, giá trị, số → 0), tổng; nói rõ chỉ kho này, bút toán điều chỉnh',
    !!loiGoi('sx.api.tonam.ds_am') && am.kicker === 'Dọn tồn âm thành phẩm' && am.title === 'Xưởng sản xuất - HGC'
    && /Thỏi vàng Rồng/.test(am.body.innerHTML) && /-20\.093 → 0/.test(am.body.innerHTML)
    && /lô SEN-HSD010926 · HSD 01\/09\/26/.test(am.body.innerHTML) && /giá trị 241\.116\.000 đ/.test(am.body.innerHTML)
    && /2 mã · 2 dòng · \+20\.096/.test(am.body.innerHTML) && /Chỉ kho này/.test(am.body.innerHTML)
    && /bút toán điều chỉnh kho/.test(am.body.innerHTML), am.body.innerHTML.slice(0, 600));
  kiem('… không phải quản lý: không có nút DỌN, nói chỉ quản lý dọn được',
    !am.body.kids.some((k) => k.textContent === 'DỌN TỒN ÂM') && am.body.kids.some((k) => /Chỉ quản lý/.test(k.textContent)));
  KH.chot = true;
  c.querySelector('#kk-am').bam();
  await choRe();
  am = MO[MO.length - 1];
  const nutDon = am.body.kids.find((k) => k.textContent === 'DỌN TỒN ÂM');
  kiem('… quản lý: có nút DỌN TỒN ÂM', !!nutDon);
  nutDon.bam();
  kiem('… hộp xác nhận nói số dòng, kho, tổng giá trị, bút toán điều chỉnh kho',
    /^Nhập điều chỉnh 2 dòng âm \(2 mã, \+20\.096\) về 0 ở Xưởng sản xuất - HGC, tổng giá trị 241\.116\.000 đ — bút toán điều chỉnh kho/
      .test(HOI[HOI.length - 1].message), HOI[HOI.length - 1].message);
  await HOI[HOI.length - 1].onConfirm();
  await choRe();
  kiem('… xác nhận → gọi don_am, báo đã dọn, in danh sách cho kế toán (đúng các phiếu vừa ghi)',
    !!loiGoi('sx.api.tonam.don_am') && TOAST.some(([t]) => /Đã dọn 2 dòng âm ở Xưởng sản xuất - HGC: SE-9, SE-10/.test(t))
    && loiGoi('sx.api.tonam.bien_ban')[1].phieu === JSON.stringify(['SE-9', 'SE-10']));
  c.querySelector('#kk-am').bam();
  await choRe();
  am = MO[MO.length - 1];
  kiem('… mở lại: hết dòng âm, có lần dọn trước để in lại',
    /Không còn tồn âm thành phẩm ở kho này/.test(am.body.innerHTML) && /DA-091026-100000/.test(am.body.innerHTML)
    && !am.body.kids.some((k) => k.textContent === 'DỌN TỒN ÂM'));

  // D196: huỷ chốt, mở lại đếm tiếp — phiếu chốt nhầm / chốt khi chưa đếm xong.
  st.gan_day = [
    { name: 'KK-1', ngay: '2026-10-09', trang_thai: 'Đã chốt', so_ma: 3, tong_so_sach: 270, tong_dem: 175, tong_lech: -95,
      chot_luc: '2026-10-09 10:05' },
    { name: 'KK-0', ngay: '2026-10-01', trang_thai: 'Đã chốt', so_ma: 2, tong_so_sach: 10, tong_dem: 10, tong_lech: 0,
      chot_luc: '2026-10-01 17:00' },
  ];
  KH.chot = false;
  await KK.render({ container: c, call, boot: {} });
  kiem('D196: không có quyền chốt → không có nút huỷ chốt', !c.querySelector('#kk-huychot'));
  KH.chot = true;
  await KK.render({ container: c, call, boot: {} });
  const hcNut = c.querySelector('#kk-huychot');
  kiem('… thủ kho / quản lý: nút "Huỷ chốt KK-1, mở lại đếm tiếp" — chỉ phiếu chốt MỚI NHẤT',
    hcNut && hcNut.dataset.name === 'KK-1' && /Huỷ chốt KK-1, mở lại đếm tiếp/.test(hcNut.textContent),
    hcNut && hcNut.textContent);
  hcNut.bam();
  const hcHop = MO[MO.length - 1];
  const hcLuu = hcHop.body.kids.find((k) => k.textContent === 'HUỶ CHỐT & MỞ LẠI');
  kiem('bấm → hộp nói: huỷ mọi chứng từ kho của lần chốt (chốt 09/10/26 10:05), tồn về như trước, mở lại đúng các dòng '
    + 'đã đếm; ô lý do', hcHop.title === 'Huỷ chốt, mở lại đếm tiếp' && /chốt 09\/10\/26 10:05/.test(hcHop.body.innerHTML)
    && /tồn kho về như trước lúc chốt/.test(hcHop.body.innerHTML) && /đúng các dòng đã đếm/.test(hcHop.body.innerHTML)
    && !!hcHop.body.querySelector('#kk-hc-ly') && !!hcLuu, hcHop.body.innerHTML);
  const nHoi = HOI.length;
  hcLuu.bam();
  kiem('… chưa ghi lý do → báo, không hỏi xác nhận',
    HOI.length === nHoi && TOAST.some(([t, k]) => k === 'err' && /Ghi lý do huỷ chốt/.test(t)));
  hcHop.body.querySelector('#kk-hc-ly').value = 'chốt nhầm khi chưa đếm xong';
  hcLuu.bam();
  kiem('… có lý do → xác nhận 2 bước: huỷ chứng từ, mở lại với số đã đếm, kèm lý do',
    /^Huỷ mọi chứng từ kho của lần chốt KK-1 .*mở lại phiếu đang đếm với đúng số đã đếm\. Lý do: chốt nhầm khi chưa đếm xong$/
      .test(HOI[HOI.length - 1].message), HOI[HOI.length - 1].message);
  await HOI[HOI.length - 1].onConfirm();
  await choRe();
  kiem('… xác nhận → huy_chot(KK-1, lý do); đóng hộp; thẻ mở phiếu đang đếm KK-2; báo đã huỷ chốt',
    bang(loiGoi('sx.api.kiemke.huy_chot')[1], { name: 'KK-1', ly_do: 'chốt nhầm khi chưa đếm xong' }) && hcHop.dong
    && /Kiểm kê KK-2/.test(c.innerHTML) && TOAST.some(([t]) => /Đã huỷ chốt KK-1 — mở lại phiếu KK-2 với số đã đếm/.test(t)),
  loiGoi('sx.api.kiemke.huy_chot'));

  // D198: phần không lô còn lại của mã đã bật lô (chứng từ lập trước lúc bật lô ghi sổ / huỷ sau đó).
  const nutDu = c.querySelector('#kk-du');
  kiem('D198: thẻ thành phẩm có nút "Tồn không lô còn lại của mã đã bật lô" (cả lúc đang đếm)',
    !!nutDu && /Tồn không lô còn lại của mã đã bật lô/.test(nutDu.textContent));
  KH.chot = false;
  nutDu.bam();
  await choRe();
  let du = MO[MO.length - 1];
  kiem('… bấm → xem từng (mã, kho): kho đã kiểm kê điều chỉnh (nhập bù / xuất, giá trị); kho khác đổi với lô (lấy lô nào, '
    + 'lô không đủ còn âm bao nhiêu; dương vào lô tồn cũ); số → 0; chứng từ gây ra (5 cái đầu …); tổng',
  !!loiGoi('sx.api.lo_cu.ds_du') && du.kicker === 'Mã đã bật quản lý lô' && du.title === 'Tồn không lô còn lại'
    && /Bánh lá cẩm · CH Ba/.test(du.body.innerHTML)
    && /đổi với lô: lấy LC-HSD010327 2 · lô không đủ, còn âm 3/.test(du.body.innerHTML)
    && /kho đã kiểm kê — điều chỉnh: xuất 1 không lô \(giá trị 12\.000 đ\)/.test(du.body.innerHTML)
    && /đổi với lô: vào lô tồn cũ LD-TONCU/.test(du.body.innerHTML) && /-5 → 0/.test(du.body.innerHTML)
    && /\+1 → 0/.test(du.body.innerHTML) && /do Sales Invoice SI-1 \(huỷ\), Sales Invoice SI-2</.test(du.body.innerHTML)
    && /do DN-1, DN-2, DN-3, DN-4, DN-5 …/.test(du.body.innerHTML)
    && /2 mã · 3 dòng · điều chỉnh 12\.000 đ/.test(du.body.innerHTML), du.body.innerHTML.slice(0, 900));
  kiem('… D217: cửa hàng đếm lại bằng Stock Reconciliation sau lúc bật lô → nói phiếu đó, điều chỉnh (không đổi với lô); '
    + 'chữ giải thích nói cả trường hợp này',
  /Bánh đậu xanh Mix 510g · CH Tuệ Tĩnh/.test(du.body.innerHTML)
    && /đã kiểm kê \(Stock Reconciliation MAT-RECO-2026-00025 21\/10 11:11\) — điều chỉnh: nhập bù 48 không lô \(giá trị 3\.024\.000 đ\)/
      .test(du.body.innerHTML)
    && /cửa\s+hàng đếm lại bằng phiếu Stock Reconciliation sau lúc bật lô/.test(du.body.innerHTML), du.body.innerHTML.slice(0, 1600));
  kiem('… không phải quản lý: không có nút DỌN, nói chỉ quản lý dọn được',
    !du.body.kids.some((k) => k.textContent === 'DỌN TỒN KHÔNG LÔ')
    && du.body.kids.some((k) => /Chỉ quản lý dọn được/.test(k.textContent)));
  KH.chot = true;
  nutDu.bam();
  await choRe();
  du = MO[MO.length - 1];
  const nutDonDu = du.body.kids.find((k) => k.textContent === 'DỌN TỒN KHÔNG LÔ');
  kiem('… quản lý: có nút DỌN TỒN KHÔNG LÔ', !!nutDonDu);
  nutDonDu.bam();
  kiem('… hộp xác nhận nói số dòng / mã, giá trị điều chỉnh (báo kế toán), đổi với lô, cách huỷ',
    /^Đưa 3 dòng \(2 mã\) phần không lô về 0: kho đã kiểm kê điều chỉnh \(giá trị 12\.000 đ — báo kế toán\), kho khác đổi với lô\. Muốn huỷ thì huỷ các phiếu kho trên Desk\.$/
      .test(HOI[HOI.length - 1].message), HOI[HOI.length - 1].message);
  await HOI[HOI.length - 1].onConfirm();
  await choRe();
  kiem('… xác nhận → gọi don_du, đóng hộp, báo đã dọn + dòng còn âm vì lô không đủ, in danh sách các phiếu vừa ghi',
    !!loiGoi('sx.api.lo_cu.don_du') && du.dong
    && TOAST.some(([t]) => t === 'Đã dọn 3 dòng: SE-21, SE-22. Còn âm (lô không đủ): Bánh lá cẩm ở CH Ba 3.')
    && loiGoi('sx.api.lo_cu.bien_ban')[1].phieu === JSON.stringify(['SE-21', 'SE-22']), TOAST.slice(-2));
  nutDu.bam();
  await choRe();
  du = MO[MO.length - 1];
  const nGoi = goi.length;
  const lanDu = du.body.querySelector('[data-indu="0"]');
  kiem('… mở lại: không còn dòng nào, không có nút DỌN; lần dọn trước (mã lần, ngày, phiếu) bấm để in lại',
    /Không còn tồn không lô nào của mã đã bật lô/.test(du.body.innerHTML)
    && /DL-091026-100000 · 09\/10\/26/.test(du.body.innerHTML) && /SE-21, SE-22/.test(du.body.innerHTML)
    && !du.body.kids.some((k) => k.textContent === 'DỌN TỒN KHÔNG LÔ') && !!lanDu, du.body.innerHTML);
  lanDu.bam();
  await choRe();
  kiem('… bấm lần dọn trước → in lại đúng các phiếu của lần đó',
    goi.length === nGoi + 1 && loiGoi('sx.api.lo_cu.bien_ban')[1].phieu === JSON.stringify(['SE-21', 'SE-22']));
}

// ═════════════════════════════════════════════════════════════════════
console.log('\n-- D219: kiểm kê CHỈ SỐ LƯỢNG — một số mỗi mã, HSD tự chia --');
{
  const goi = [];
  const st = { phieu: null, sl: {}, hsd: {} };
  const CHIA = { 55: [{ hsd: '2027-06-18', so: 40 }, { hsd: '2027-06-08', so: 15 }] };
  const HANG = [
    { item: 'TP-SEN', ten: 'Bánh sen', dvt: 'Hộp', uoms: UOMS, so_sach: 180, chua_hsd: 0, thu_hoi: 0,
      theo_hsd: [{ hsd: '2027-06-08', so: 30 }, { hsd: '2027-06-18', so: 150 }], khong_lo: false, tu_chia: true },
    { item: 'TP-CU', ten: 'Bánh cũ chưa có HSD', dvt: 'Hộp', uoms: [], so_sach: 12, chua_hsd: 12, thu_hoi: 0, theo_hsd: [],
      khong_lo: false, tu_chia: false },
  ];
  const tq = () => ({
    kho: 'Kho TP', duoc_chot: true, hom_nay: NGAY, bay_gio: '2026-10-09T10:00', phieu: st.phieu, danh_muc: [],
    gan_day: [], canh_bao: [],
    hang: HANG.map((h) => {
      const sl = st.sl[h.item];
      const dem = st.hsd[h.item] || [];
      return { ...h, da_dem: !!sl || dem.length > 0, sl: sl && sl.so > 0 ? sl : null,
        dem: sl && !(sl.so > 0) ? [{ hsd: null, so: 0 }] : dem,
        chia: sl && sl.so > 0 ? (CHIA[sl.so] || []) : [],
        tong_dem: sl ? sl.so : dem.reduce((a, x) => a + x.so, 0) };
    }),
  });
  const call = async (m, a = {}) => {
    goi.push([m, a]);
    if (m === 'sx.api.kiemke.bat_dau') {
      st.phieu = { name: 'KK-9', bat_dau_luc: '2026-10-09 08:15', duoc_huy: true, cach_dem: a.cach_dem };
    }
    if (m === 'sx.api.kiemke.ghi_so') {
      st.sl[a.item] = { so: Number(a.so_dem), chi_tiet: a.chi_tiet ? JSON.parse(a.chi_tiet) : null };
      delete st.hsd[a.item];
    }
    if (m === 'sx.api.kiemke.ghi') { st.hsd[a.item] = [{ hsd: a.hsd, so: Number(a.so_dem) }]; delete st.sl[a.item]; }
    if (m === 'sx.api.kiemke.dem_lai') { delete st.sl[a.item]; delete st.hsd[a.item]; }
    if (m === 'sx.api.kiemke.xem_truoc') {
      return { name: 'KK-9', loi: [], canh_bao: [], duoc_chot: true, loai: 'Thành phẩm',
        ma: [{ item: 'TP-SEN', ten: 'Bánh sen', so_sach: 180, dem: 55, chuyen: 0, lo_cu: 0, thieu: 125, thua: 0, bu_am: 0,
          thu_hoi: 0, chia: CHIA[55], khong_chia: false },
        { item: 'TP-CU', ten: 'Bánh cũ chưa có HSD', so_sach: 12, dem: 12, chuyen: 0, lo_cu: 0, thieu: 12, thua: 0,
          bu_am: 0, thu_hoi: 0, chia: null, khong_chia: true }],
        tong: { so_ma: 2, so_sach: 192, dem: 67, phieu_kho: 1, ve_0: 0, bat_lo: 0, kho_am: [], thoi_diem: '', bat_lui: 0 } };
    }
    return tq();
  };
  const loiGoi = (m) => goi.filter((g) => g[0] === m).pop();
  const tomKK = (c) => (c.innerHTML.match(/<summary class="sx-no-tom">([\s\S]*?)<\/summary>/) || [])[1] || '';
  const c = new E('div');
  await KK.render({ container: c, call, boot: {} });
  const sl = c.querySelector('#kk-bat-sl');
  kiem('chưa có phiếu: HAI cách — KIỂM KÊ CHỈ SỐ LƯỢNG (nút chính) và KIỂM KÊ KÈM HẠN SỬ DỤNG (tên mới của kiểm kê cũ)',
    sl && /sx-btn-primary/.test(c.innerHTML.match(/<button[^>]*id="kk-bat-sl"[^>]*>/)[0])
    && /KIỂM KÊ CHỈ SỐ LƯỢNG/.test(c.innerHTML) && /id="kk-bat">KIỂM KÊ KÈM HẠN SỬ DỤNG/.test(c.innerHTML)
    && /lô còn hạn ngắn\s+nhất coi như đã xuất trước/.test(c.innerHTML), c.innerHTML.slice(0, 400));
  sl.bam();
  await choRe();
  kiem('bấm → bat_dau(cách đếm "Chỉ số lượng"); tên thẻ "Kiểm kê chỉ số lượng — kho thành phẩm"',
    loiGoi('sx.api.kiemke.bat_dau')[1].cach_dem === 'Chỉ số lượng'
    && tomKK(c).includes('Kiểm kê chỉ số lượng — kho thành phẩm'), tomKK(c));
  kiem('mã tự chia được: nút ĐẾM (một số) + "kèm HSD" để đếm theo HSD nếu muốn; không có "+ HSD"',
    !!c.querySelector('[data-sl="0"]') && /data-sl="0">ĐẾM</.test(c.innerHTML) && !!c.querySelector('[data-them="0"]')
    && /data-them="0">kèm HSD</.test(c.innerHTML) && !/data-them="0">\+ HSD/.test(c.innerHTML), c.innerHTML.slice(0, 300));
  kiem('mã sổ không có lô HSD: dòng đếm kèm HSD như cũ + nhắc vì sao', /data-them="1">\+ HSD/.test(c.innerHTML)
    && !c.querySelector('[data-sl="1"]') && /Sổ không có lô nào có HSD để tự chia — đếm mã này kèm HSD in trên hộp\./
      .test(c.innerHTML), c.innerHTML);
  kiem('nhắc đang kiểm kê nói HSD tự chia', /HSD tự chia theo sổ: lô còn hạn ngắn nhất coi như đã xuất trước\./.test(c.innerHTML));
  let p = moi(c.querySelector('[data-sl="0"]'));
  kiem('ĐẾM → bàn số thùng / hộp KHÔNG có ô HSD, dòng phụ "sổ 180"', p && p.tabs().length === 2
    && !p.m.body.querySelector('#sh-hsd') && /sổ 180/.test(p.goiY()), p && p.m.body.innerHTML.slice(0, 300));
  p.go('4');
  p.tab(1);
  p.go('7');
  p.luu();
  await choRe();
  let g = loiGoi('sx.api.kiemke.ghi_so');
  kiem('LƯU (không đòi HSD) → ghi_so(mã, 55, chi tiết 4 thùng 7 hộp)', p.dong() && g && g[1].item === 'TP-SEN'
    && g[1].so_dem === 55 && g[1].chi_tiet === JSON.stringify([{ uom: 'Thùng', sl: 4, he_so: 12 }, { uom: 'Hộp', sl: 7, he_so: 1 }]),
    g && g[1]);
  kiem('dòng mã: "Đếm 55 (4 thùng + 7 hộp)", HSD tự chia bày ngay (18/06/27: 40 · 08/06/27: 15), lệch so với sổ',
    /data-sl="0">Đếm <b>55<\/b> <i>\(4 thùng \+ 7 hộp\)<\/i>/.test(c.innerHTML)
    && /→ HSD tự chia: 18\/06\/27: 40 · 08\/06\/27: 15/.test(c.innerHTML) && /đếm <b>55<\/b> · sổ 180/.test(c.innerHTML)
    && !/data-them="0"/.test(c.innerHTML), c.innerHTML.slice(0, 900));
  p = moi(c.querySelector('[data-sl="0"]'));
  kiem('bấm lại số → bàn số điền sẵn 4 thùng 7 hộp', p && /Thùng · 4/.test(p.tabs()[0]) && /Hộp · 7/.test(p.tabs()[1]),
    p && p.tabs());
  p.go('0');
  p.tab(1);
  p.go('0');
  p.luu();
  await choRe();
  g = loiGoi('sx.api.kiemke.ghi_so');
  kiem('sửa về 0 được (= không còn hàng) → ghi_so số 0', p.dong() && g[1].so_dem === 0, g[1]);
  kiem('… dòng mã "không còn hàng", nút Đếm lại', /không còn hàng/.test(c.innerHTML) && !!c.querySelector('[data-lai="0"]'));
  const quet = [];
  const goc = globalThis.__gia.moQuet;
  globalThis.__gia.moQuet = (o) => quet.push(o);
  c.querySelector('#kk-quet').bam();
  const nMo = MO.length;
  quet[0].onTim('TP-SEN');
  const pq = pad();
  kiem('QUÉT HỘP mã tự chia được → bàn số chỉ số lượng (không ô HSD)', MO.length === nMo + 1
    && !pq.m.body.querySelector('#sh-hsd'), pq.m.body.innerHTML.slice(0, 200));
  pq.m.close();
  c.querySelector('#kk-quet').bam();
  quet[1].onTim('TP-CU');
  kiem('… mã không tự chia được → bàn số kèm HSD', !!pad().m.body.querySelector('#sh-hsd'));
  pad().m.close();
  globalThis.__gia.moQuet = goc;
  c.querySelector('[data-lai="0"]').bam();
  await choRe();
  const pk = moi(c.querySelector('[data-them="0"]'));
  kiem('Đếm lại → mã chọn "kèm HSD" → bàn số CÓ ô HSD', pk && !!pk.m.body.querySelector('#sh-hsd'));
  pk.go('3');
  pk.datHsd('2027-06-18');
  pk.luu();
  await choRe();
  kiem('… đã đếm kèm HSD thì dòng mã là dòng HSD (ô HSD 18/06/27 · 3, + HSD), không còn nút ĐẾM một số',
    loiGoi('sx.api.kiemke.ghi')[1].hsd === '2027-06-18' && /data-sua="0:0">HSD 18\/06\/27 · 3/.test(c.innerHTML)
    && /data-them="0">\+ HSD/.test(c.innerHTML) && !c.querySelector('[data-sl="0"]'), c.innerHTML.slice(0, 600));
  const ph = moi(c.querySelector('[data-them="1"]'));
  ph.go('12');
  ph.datHsd('2027-01-01');
  ph.luu();
  await choRe();
  kiem('mã không tự chia: + HSD → ghi(mã, HSD, số) như kiểm kê kèm HSD', loiGoi('sx.api.kiemke.ghi')[1].item === 'TP-CU'
    && loiGoi('sx.api.kiemke.ghi')[1].hsd === '2027-01-01');
  c.querySelector('#kk-xem').bam();
  await choRe();
  const xt = MO[MO.length - 1].body.innerHTML;
  kiem('XEM TRƯỚC: mã chỉ số lượng ghi HSD tự chia; mã chưa chia được nói rõ phải đếm kèm HSD',
    /HSD tự chia 18\/06\/27: 40, 08\/06\/27: 15/.test(xt) && /chưa chia được HSD — đếm kèm HSD/.test(xt), xt.slice(0, 900));
}
{
  const goi = [];
  let phieu = null;
  const call = async (m, a = {}) => {
    goi.push([m, a]);
    if (m === 'sx.api.kiemke.bat_dau') phieu = { name: 'KK-8', bat_dau_luc: '2026-10-09 08:15', duoc_huy: true, cach_dem: a.cach_dem };
    return { kho: 'Kho TP', duoc_chot: true, hom_nay: NGAY, phieu, danh_muc: [], gan_day: [], canh_bao: [],
      hang: [{ item: 'TP-SEN', ten: 'Bánh sen', dvt: 'Hộp', uoms: UOMS, so_sach: 30, chua_hsd: 0, thu_hoi: 0,
        theo_hsd: [{ hsd: '2027-06-08', so: 30 }], khong_lo: false, tu_chia: true, da_dem: false, dem: [], sl: null,
        chia: [], tong_dem: 0 }] };
  };
  const c = new E('div');
  await KK.render({ container: c, call, boot: {} });
  c.querySelector('#kk-bat').bam();
  await choRe();
  const tom = (c.innerHTML.match(/<summary class="sx-no-tom">([\s\S]*?)<\/summary>/) || [])[1] || '';
  kiem('KIỂM KÊ KÈM HẠN SỬ DỤNG → bat_dau(cách đếm "Kèm hạn sử dụng"); tên thẻ đổi theo; mã đếm bằng + HSD như cũ',
    goi.find((x) => x[0] === 'sx.api.kiemke.bat_dau')[1].cach_dem === 'Kèm hạn sử dụng'
    && tom.includes('Kiểm kê kèm hạn sử dụng — kho thành phẩm') && /data-them="0">\+ HSD/.test(c.innerHTML)
    && !c.querySelector('[data-sl="0"]'), tom);
}

// ═════════════════════════════════════════════════════════════════════
console.log('\n-- D228: mã không đếm GIỮ NGUYÊN — chọn lúc bắt đầu, đổi được tới lúc chốt --');
{
  const goi = [];
  const st = { phieu: null, hsd: {} };
  const HANG = [
    { item: 'TP-SEN', ten: 'Bánh sen', dvt: 'Hộp', uoms: UOMS, so_sach: 30, chua_hsd: 0, thu_hoi: 0,
      theo_hsd: [{ hsd: '2027-06-08', so: 30 }], khong_lo: false, tu_chia: true },
    { item: 'TP-DO', ten: 'Bánh đỗ', dvt: 'Hộp', uoms: [], so_sach: 12, chua_hsd: 0, thu_hoi: 0,
      theo_hsd: [{ hsd: '2027-03-10', so: 12 }], khong_lo: false, tu_chia: true },
  ];
  const tq = () => ({
    kho: 'Kho TP', duoc_chot: true, hom_nay: NGAY, bay_gio: '2026-10-09T10:00', phieu: st.phieu, danh_muc: [],
    gan_day: [], canh_bao: [],
    hang: HANG.map((h) => {
      const dem = st.hsd[h.item] || [];
      return { ...h, da_dem: dem.length > 0, sl: null, dem, chia: [], tong_dem: dem.reduce((a, x) => a + x.so, 0) };
    }),
  });
  const call = async (m, a = {}) => {
    goi.push([m, a]);
    if (m === 'sx.api.kiemke.bat_dau') {
      st.phieu = { name: 'KK-28', bat_dau_luc: '2026-10-09 08:15', duoc_huy: true, cach_dem: a.cach_dem,
        khong_dem: a.khong_dem };
    }
    if (m === 'sx.api.kiemke.dat_khong_dem') st.phieu = { ...st.phieu, khong_dem: a.khong_dem };
    if (m === 'sx.api.kiemke.xem_truoc') {
      const g = st.phieu.khong_dem === 'Giữ nguyên';
      return { name: 'KK-28', loi: [], duoc_chot: true, loai: 'Thành phẩm',
        canh_bao: g ? ['1 mã có tồn trên sổ mà không đếm — GIỮ NGUYÊN số sổ, chốt không đụng tới: Bánh đỗ.'] : [],
        ma: [{ item: 'TP-SEN', ten: 'Bánh sen', so_sach: 30, dem: 28, chuyen: 0, lo_cu: 0, thieu: 2, thua: 0, bu_am: 0,
          thu_hoi: 0, chia: null, khong_chia: false }],
        tong: { so_ma: 1, so_sach: 30, dem: 28, phieu_kho: 1, ve_0: g ? 0 : 1, giu: g ? 1 : 0, khong_dem: st.phieu.khong_dem,
          bat_lo: 0, kho_am: [], thoi_diem: '', bat_lui: 0 } };
    }
    return tq();
  };
  const loiGoi = (m) => goi.filter((g) => g[0] === m).pop();
  const c = new E('div');
  await KK.render({ container: c, call, boot: {} });
  kiem('lần bắt đầu sau (phiếu trước đã bấm Về 0) lại mặc định GIỮ NGUYÊN',
    /data-kd="Giữ nguyên" aria-pressed="true"/.test(c.innerHTML), c.innerHTML.slice(0, 1200));
  c.querySelector('#kk-bat').bam();
  await choRe();
  kiem('BẮT ĐẦU (kèm HSD) gửi khong_dem = Giữ nguyên', loiGoi('sx.api.kiemke.bat_dau')[1].khong_dem === 'Giữ nguyên'
    && loiGoi('sx.api.kiemke.bat_dau')[1].cach_dem === 'Kèm hạn sử dụng', loiGoi('sx.api.kiemke.bat_dau'));
  kiem('đang đếm: lựa chọn trên phiếu (Giữ nguyên đang bật); mã chưa đếm "chưa đếm — giữ nguyên", không "chốt về 0"; '
    + 'nhắc đúng phạm vi', /data-kd="Giữ nguyên" aria-pressed="true"/.test(c.innerHTML)
    && (c.innerHTML.match(/chưa đếm — giữ nguyên/g) || []).length === 2 && !/chốt về 0/.test(c.innerHTML)
    && /Chốt chỉ đặt lại các mã đã đếm — mã không đếm giữ nguyên tồn/.test(c.innerHTML), c.innerHTML.slice(0, 1500));
  const n0 = goi.length;
  c.querySelector('[data-kd="Giữ nguyên"]').bam();
  await choRe();
  kiem('bấm lại lựa chọn đang bật → không gọi gì', goi.length === n0, goi.slice(n0));
  c.querySelector('[data-kd="Về 0"]').bam();
  await choRe();
  kiem('đổi sang Về 0 → dat_khong_dem(phiếu, Về 0); vẽ lại: mã chưa đếm "chưa đếm — chốt về 0", nhắc đặt lại toàn kho',
    loiGoi('sx.api.kiemke.dat_khong_dem')[1].name === 'KK-28'
    && loiGoi('sx.api.kiemke.dat_khong_dem')[1].khong_dem === 'Về 0'
    && (c.innerHTML.match(/chưa đếm — chốt về 0/g) || []).length === 2 && /đặt lại toàn kho theo số đếm/.test(c.innerHTML)
    && /data-kd="Về 0" aria-pressed="true"/.test(c.innerHTML), c.innerHTML.slice(0, 1500));
  st.hsd['TP-SEN'] = [{ hsd: '2027-06-08', so: 28 }];
  c.querySelector('[data-kd="Giữ nguyên"]').bam();
  await choRe();
  c.querySelector('#kk-xem').bam();
  await choRe();
  const xm = MO[MO.length - 1];
  kiem('xem trước (giữ nguyên): báo mã không đếm giữ nguyên; cuối: đặt lại CÁC MÃ ĐÃ ĐẾM, mỗi loại đã đếm mỗi HSD một '
    + 'lô, 1 mã không đếm giữ nguyên; không nói "về 0"', /GIỮ NGUYÊN số sổ/.test(xm.body.innerHTML)
    && /đặt lại các mã đã đếm<\/b>/.test(xm.body.innerHTML)
    && /Sau chốt mỗi loại đã đếm, mỗi HSD một lô; 1 mã không đếm giữ nguyên\./.test(xm.body.innerHTML)
    && !/về 0/.test(xm.body.innerHTML), xm.body.innerHTML.slice(-500));
  xm.body.kids.find((k) => k.textContent === 'CHỐT KIỂM KÊ').bam();
  kiem('… hộp xác nhận: "Đặt lại các mã đã đếm theo số đếm — mã không đếm giữ nguyên." + số mã giữ nguyên',
    /^Đặt lại các mã đã đếm theo số đếm — mã không đếm giữ nguyên\. 1 mã/.test(HOI[HOI.length - 1].message)
    && /; 1 mã không đếm giữ nguyên/.test(HOI[HOI.length - 1].message) && !/về 0/.test(HOI[HOI.length - 1].message),
    HOI[HOI.length - 1].message);
}

// ═════════════════════════════════════════════════════════════════════
console.log('\n-- Kiểm kê bán thành phẩm (D155): chọn kho, cân từng lô bằng bàn số kg --');
{
  /** Điều khiển bàn số openNumpad đang mở (cửa sổ cuối cùng). */
  function banSo(m = MO[MO.length - 1]) {
    const tat = (e) => [e, ...e.kids.flatMap(tat)];
    const all = () => tat(m.body);
    const grid = () => all().find((e) => e.classList.contains('sx-numpad-grid'));
    const man = () => all().find((e) => e.classList.contains('sx-numpad-display'));
    return {
      m,
      la: () => !!grid(),
      go(chuoi) { for (const k of String(chuoi)) grid().kids.find((b) => b.textContent === k).bam(); },
      so: () => (man().innerHTML.match(/sx-numpad-value">([^<]*)</) || [])[1],
      don: () => (man().innerHTML.match(/sx-numpad-unit">([^<]*)</) || [])[1],
      goiY: () => ((man().innerHTML.match(/sx-np-hint">([^<]*)</) || [])[1] || '').trim(),
      phim: () => grid().kids.map((b) => b.textContent),
      nut: (t) => all().find((e) => e.tagName === 'BUTTON' && e.textContent === t),
      dong: () => m.dong,
    };
  }
  function moiSo(nut) {
    const truoc = MO.length;
    nut.bam();
    const m = MO[MO.length - 1];
    const b = MO.length > truoc && !m.dong ? banSo(m) : null;
    return b && b.la() ? b : null;
  }
  const goi = [];
  const BTP = 'Bán thành phẩm';
  const KHO = [{ kho: 'Kho TP', loai: 'Thành phẩm', nhan: 'Thành phẩm' }, { kho: 'Kho BTP', loai: BTP, nhan: BTP },
    { kho: 'Kho Xuong', loai: BTP, nhan: 'Kho xưởng' }];
  const st = { kho: 'Kho TP', loai: 'Thành phẩm', phieu: null, can: {} };   // can: "mã|lô" → kg
  const LO = {
    'BOT-NEN': [{ batch: 'R-070926', so: 3, ngay: '2026-09-07', thu_hoi: true },
      { batch: 'R-011026', so: 40, ngay: '2026-10-01', thu_hoi: false },
      { batch: 'R-051026', so: 25.5, ngay: '2026-10-05', thu_hoi: false }],
    'DUONG-HOAN': [{ batch: null, so: 30, ngay: null, thu_hoi: false }],
  };
  const TEN = { 'BOT-NEN': 'Bột nền', 'DUONG-HOAN': 'Đường hoán' };
  const tq = () => {
    const chung = { kho: st.kho, loai: st.loai, cac_kho: KHO, duoc_chot: true, hom_nay: NGAY, gan_day: [] };
    if (st.loai !== BTP) return { ...chung, phieu: null, danh_muc: [], canh_bao: [], hang: [] };
    const hang = Object.entries(LO).map(([item, ls]) => {
      const lo = ls.map((l) => ({ ...l, can: st.can[`${item}|${l.batch}`] ?? null }));
      for (const [k, v] of Object.entries(st.can)) {
        const [it, b] = k.split('|');
        if (it === item && !lo.some((l) => String(l.batch) === b)) lo.push({ batch: b, so: 0, ngay: '2026-09-28', thu_hoi: false, can: v });
      }
      const xong = lo.filter((l) => l.can != null);
      return { item, ten: TEN[item], dvt: 'Kg', nhom: TEN[item], khong_lo: item === 'DUONG-HOAN', lo,
        le: item === 'BOT-NEN' ? 1.5 : 0, so_sach: lo.filter((l) => !l.thu_hoi).reduce((a, l) => a + l.so, 0),
        da_dem: xong.length > 0, tong_dem: xong.reduce((a, l) => a + l.can, 0),
        lech: xong.reduce((a, l) => a + l.can - l.so, 0), con_chua: lo.filter((l) => l.can == null && !l.thu_hoi).length };
    });
    return { ...chung, phieu: st.phieu, hang, canh_bao: ['1 ngày Vào hộp chưa đồng bộ vào kho (08/10): bột đã vào hộp chưa trừ sổ.'],
      danh_muc: st.phieu ? [{ item: 'BOT-BANH', ten: 'Bột bánh sen', dvt: 'Kg', nhom: 'Bột bánh', khong_lo: false },
        { item: 'DUONG-MOI', ten: 'Đường hoán mới', dvt: 'Kg', nhom: 'Đường hoán', khong_lo: true }] : [] };
  };
  const call = async (m, a = {}) => {
    goi.push([m, a]);
    if (m === 'sx.api.kiemke.tong_quan' && a.kho) { st.kho = a.kho; st.loai = a.loai; }
    if (m === 'sx.api.kiemke.bat_dau') st.phieu = { name: 'KK-B1', bat_dau_luc: '2026-10-09 08:15', duoc_huy: true };
    if (m === 'sx.api.kiemke.ghi_lo') st.can[`${a.item}|${a.batch || null}`] = Number(a.so_dem);
    if (m === 'sx.api.kiemke.bo_lo') delete st.can[`${a.item}|${a.batch || null}`];
    if (m === 'sx.api.kiemke.dem_lai') Object.keys(st.can).filter((k) => k.startsWith(`${a.item}|`)).forEach((k) => delete st.can[k]);
    if (m === 'sx.api.kiemke.lo_khac') return [{ batch: 'R-280926', ngay: '2026-09-28' }].filter((l) => !a.tim || l.batch.includes(a.tim));
    if (m === 'sx.api.kiemke.ghi_lo_moi') {
      const b = a.ma_lo || `R-KK${a.ngay.slice(8, 10)}${a.ngay.slice(5, 7)}${a.ngay.slice(2, 4)}`;
      st.can[`${a.item}|${b}`] = Number(a.so_dem);
      return { ...tq(), lo_moi: { batch: b, tao: true, tu_dat: !a.ma_lo } };
    }
    if (m === 'sx.api.kiemke.xem_truoc') {
      return { name: 'KK-B1', loai: BTP, loi: [], canh_bao: [], duoc_chot: true,
        ma: [{ item: 'BOT-NEN', ten: 'Bột nền', so_sach: 65.5, dem: 65.9, chuyen: 0, lo_cu: 0, thieu: 1.6, thua: 2,
          bu_am: 0, thu_hoi: 3, lo_can: 3 }], tong: { so_ma: 1, so_lo: 3, so_sach: 65.5, dem: 65.9, phieu_kho: 2 } };
    }
    if (m === 'sx.api.kiemke.chot') { st.phieu = null; st.can = {}; return { name: 'KK-B1', so_ma: 1, tong_lech: 0.4, so_phieu_kho: 2 }; }
    return tq();
  };
  const loiGoi = (m) => goi.filter((g) => g[0] === m).pop();
  kho.delete('sx-kk-kho');
  let c = new E('div');
  await KK.render({ container: c, call, boot: {} });
  const chip = c.querySelectorAll('[data-kho]');
  kiem('ba kho để chọn, máy chưa nhớ kho nào → mở Kho TP', chip.length === 3 && /sx-np-chip-on/.test(
    c.innerHTML.match(/<button[^>]*data-kho="0"[^>]*>/)[0]) && bang(goi[0], ['sx.api.kiemke.tong_quan', {}]),
  chip.map((b) => b.textContent));
  chip[1].bam();
  await choRe();
  kiem('chọn Bán thành phẩm → tải Kho BTP; màn chưa mở phiếu: số mã / lô trên sổ + cảnh báo chốt ngày',
    bang(loiGoi('sx.api.kiemke.tong_quan')[1], { kho: 'Kho BTP', loai: BTP })
    && /Kiểm kê kho bán thành phẩm/.test(c.innerHTML) && /2 mã · 3 lô trên sổ Kho BTP/.test(c.innerHTML)
    && /Vào hộp chưa đồng bộ vào kho/.test(c.innerHTML), c.textContent.slice(0, 300));
  kiem('… máy nhớ kho vừa chọn', kho.get('sx-kk-kho') === JSON.stringify({ kho: 'Kho BTP', loai: BTP }), kho.get('sx-kk-kho'));
  c = new E('div');
  await KK.render({ container: c, call, boot: {} });
  kiem('mở lại thẻ → vào thẳng kho đã nhớ', bang(goi[goi.length - 1], ['sx.api.kiemke.tong_quan', { kho: 'Kho BTP', loai: BTP }])
    && /bán thành phẩm/.test(c.innerHTML));
  c.querySelector('#kk-bat').bam();
  await choRe();
  kiem('BẮT ĐẦU → mở phiếu cho đúng kho / loại', bang(loiGoi('sx.api.kiemke.bat_dau')[1], { kho: 'Kho BTP', loai: BTP }));
  kiem('bán thành phẩm: không có nút tồn âm thành phẩm (D193), tồn không lô của mã bật lô (D198) — chỉ thành phẩm',
    !c.querySelector('#kk-am') && !c.querySelector('#kk-du'));
  kiem('đang cân: nhóm theo chuyền, mỗi lô một ô CÂN; lô thu hồi chỉ ghi, không bấm được; tồn không lô báo riêng',
    /sx-kk-nhom">Bột nền/.test(c.innerHTML) && /sx-kk-nhom">Đường hoán/.test(c.innerHTML)
    && !!c.querySelector('[data-lo="0:1"]') && !!c.querySelector('[data-lo="0:2"]') && !c.querySelector('[data-lo="0:0"]')
    && /R-070926 · thu hồi 3 kg/.test(c.innerHTML) && /1,5 kg tồn KHÔNG gắn lô/.test(c.innerHTML)
    && /Đã cân 0\/3 lô/.test(c.innerHTML), c.textContent.slice(0, 400));
  kiem('… + LÔ KHÁC cho mã có lô (không cho mã không lô); không có nút quét hộp; lọc ghi "Chưa cân"',
    !!c.querySelector('[data-lokhac="0"]') && !c.querySelector('[data-lokhac="1"]') && !c.querySelector('#kk-quet')
    && /Chưa cân <b>2/.test(c.innerHTML));
  let b = moiSo(c.querySelector('[data-lo="0:1"]'));
  kiem('bấm lô → bàn số kg có dấu phẩy, tên lô, sổ của lô', b && b.m.title === 'Lô R-011026' && /Bột nền$/.test(b.m.kicker)
    && b.don() === 'Cân thật · kg' && b.phim().includes(',') && b.goiY() === 'sổ 40' && !!b.nut('LÔ HẾT · 0'),
  b && [b.m.title, b.don(), b.goiY(), b.phim()]);
  b.go('38,4');
  kiem('… gõ 38,4 → đọc lại lệch ngay trên bàn số', b.so() === '38.4' && b.goiY() === 'sổ 40 · -1,6', [b.so(), b.goiY()]);
  b.nut('LƯU').bam();
  await choRe();
  kiem('LƯU → ghi_lo(mã, lô, 38,4)', bang(loiGoi('sx.api.kiemke.ghi_lo')[1],
    { name: 'KK-B1', item: 'BOT-NEN', batch: 'R-011026', so_dem: 38.4 }), loiGoi('sx.api.kiemke.ghi_lo'));
  kiem('… ô lô hiện số cân + lệch; tiến độ 1/3 lô, lệch -1,6 kg',
    /R-011026 · <b>38,4<\/b> kg <i>\(-1,6\)<\/i>/.test(c.innerHTML) && /Đã cân 1\/3 lô · lệch <span class="sx-kk-lech">-1,6 kg/.test(c.innerHTML),
  c.textContent.slice(0, 300));
  const nGhi = goi.filter((g) => g[0] === 'sx.api.kiemke.ghi_lo').length;
  b = moiSo(c.querySelector('[data-lo="0:2"]'));
  b.nut('LƯU').bam();
  await choRe();
  kiem('lô chưa cân: LƯU khi chưa gõ số → chặn (bấm nhầm là xoá cả lô), chỉ cách bấm LÔ HẾT',
    goi.filter((g) => g[0] === 'sx.api.kiemke.ghi_lo').length === nGhi && TOAST.some(([t, k]) => k === 'err' && /LÔ HẾT/.test(t)));
  b = moiSo(c.querySelector('[data-lo="0:2"]'));
  b.nut('LÔ HẾT · 0').bam();
  await choRe();
  kiem('LÔ HẾT → ghi_lo số 0; lô cân 0 vẫn là lô ĐÃ cân (2/3)', bang(loiGoi('sx.api.kiemke.ghi_lo')[1],
    { name: 'KK-B1', item: 'BOT-NEN', batch: 'R-051026', so_dem: 0 })
    && /R-051026 · <b>0<\/b> kg/.test(c.innerHTML) && /Đã cân 2\/3 lô/.test(c.innerHTML), c.textContent.slice(0, 200));
  b = moiSo(c.querySelector('[data-lo="0:1"]'));
  kiem('bấm lô đã cân → bàn số điền sẵn số cân, nút phụ BỎ SỐ CÂN', b && b.so() === '38.4' && !!b.nut('BỎ SỐ CÂN')
    && b.goiY() === 'sổ 40 · -1,6', b && [b.so(), b.goiY()]);
  b.nut('BỎ SỐ CÂN').bam();
  await choRe();
  kiem('BỎ SỐ CÂN → bo_lo(mã, lô); lô về chưa cân', bang(loiGoi('sx.api.kiemke.bo_lo')[1],
    { name: 'KK-B1', item: 'BOT-NEN', batch: 'R-011026' }) && /R-011026 <i>01\/10<\/i> · sổ 40 · <b>CÂN/.test(c.innerHTML),
  c.textContent.slice(0, 300));
  c.querySelector('[data-lokhac="0"]').bam();
  await choRe();
  let m = MO[MO.length - 1];
  const dsLo = m.body.querySelector('#kk-ds-lo');           // ô danh sách: vẽ lại sau khi tải xong
  kiem('+ LÔ KHÁC → danh sách lô của mã không có trên sổ', bang(loiGoi('sx.api.kiemke.lo_khac')[1],
    { name: 'KK-B1', item: 'BOT-NEN', tim: '' }) && !!dsLo.querySelector('[data-b="R-280926"]'), dsLo.innerHTML.slice(0, 200));
  // Mạng chậm: gõ tìm khi danh sách đầu chưa về — kết quả CŨ về sau không được đè kết quả mới.
  {
    let tra;
    const cham = async (mm, a = {}) => {
      if (mm === 'sx.api.kiemke.lo_khac' && !a.tim) { await new Promise((r) => { tra = r; }); return [{ batch: 'R-CU', ngay: '2026-09-01' }]; }
      if (mm === 'sx.api.kiemke.lo_khac') return [{ batch: 'R-250926', ngay: '2026-09-25' }];
      return call(mm, a);
    };
    const c2 = new E('div');
    await KK.render({ container: c2, call: cham, boot: {} });
    c2.querySelector('[data-lokhac="0"]').bam();
    const m2 = MO[MO.length - 1];
    const o2 = m2.body.querySelector('#kk-tim-lo');
    o2.value = '2509';
    (o2.nghe.input || []).forEach((f) => f({ target: o2 }));
    await new Promise((r) => { setTimeout(r, 320); });
    tra();
    await choRe();
    const ds2 = m2.body.querySelector('#kk-ds-lo');
    kiem('+ LÔ KHÁC, mạng chậm: danh sách cũ về sau không đè kết quả tìm mới',
      !!ds2.querySelector('[data-b="R-250926"]') && !ds2.querySelector('[data-b="R-CU"]'), ds2.innerHTML.slice(0, 200));
    m2.close();
  }
  b = moiSo(dsLo.querySelector('[data-b="R-280926"]'));
  kiem('… chọn lô → bàn số cân lô đó (sổ 0)', b && b.m.title === 'Lô R-280926' && b.goiY() === 'sổ 0' && m.dong);
  b.go('2');
  b.nut('LƯU').bam();
  await choRe();
  kiem('… LƯU → ghi_lo lô khác', bang(loiGoi('sx.api.kiemke.ghi_lo')[1], { name: 'KK-B1', item: 'BOT-NEN', batch: 'R-280926', so_dem: 2 }));
  // ── D156: tạo lô mới ngay trên màn kiểm kê ──
  kiem('ngayTuMa: nhóm ddmmyy cuối của mã lô; ngày không có thật thì rỗng',
    KK.ngayTuMa('R-280926') === '2026-09-28' && KK.ngayTuMa('R-280926-U') === '2026-09-28'
    && KK.ngayTuMa('BBS-KK071026-2') === '2026-10-07' && KK.ngayTuMa('R-310226') === '' && KK.ngayTuMa('ABC') === ''
    && KK.ngayTuMa('1234567') === '', [KK.ngayTuMa('R-280926-U'), KK.ngayTuMa('BBS-KK071026-2'), KK.ngayTuMa('R-310226')]);
  kiem('ô lô của mã có lô ghi "+ LÔ KHÁC / MỚI"', c.querySelector('[data-lokhac="0"]').textContent === '+ LÔ KHÁC / MỚI');
  c.querySelector('[data-lokhac="0"]').bam();
  await choRe();
  m = MO[MO.length - 1];
  const oTim = m.body.querySelector('#kk-tim-lo');
  oTim.value = 'r-071026';
  (oTim.nghe.input || []).forEach((h) => h({ target: oTim }));
  await new Promise((r) => { setTimeout(r, 320); });
  await choRe();
  const nutMoi = m.body.querySelector('#kk-lo-moi');
  kiem('tìm mã lô hệ thống không có → báo không có, nút TẠO LÔ MỚI mang đúng mã đang tìm (in hoa)',
    nutMoi.textContent === '+ TẠO LÔ MỚI «R-071026»'
    && /không có lô «R-071026»/.test(m.body.querySelector('#kk-ds-lo').innerHTML), nutMoi.textContent);
  nutMoi.bam();
  let f = MO[MO.length - 1];
  kiem('TẠO LÔ MỚI → form: mã điền sẵn, ngày làm đọc từ mã (07/10/26), không cho chọn ngày sau hôm nay',
    m.dong && f.title === 'Lô mới (hệ thống chưa có)' && f.body.querySelector('#kk-ma-moi').value === 'R-071026'
    && f.body.querySelector('#kk-ngay-moi').value === '2026-10-07' && f.body.innerHTML.includes(`max="${NGAY}"`),
  [f.title, f.body.querySelector('#kk-ma-moi').value, f.body.querySelector('#kk-ngay-moi').value]);
  b = moiSo(f.body.querySelector('#kk-tiep-moi'));
  kiem('TIẾP → bàn số kg cho lô mới (mã, ngày làm)', b && b.m.title === 'Lô mới R-071026' && b.goiY() === 'làm 07/10/26'
    && f.dong, b && [b.m.title, b.goiY()]);
  b.nut('LƯU').bam();
  kiem('lô mới: LƯU khi chưa có số → chặn, mở lại bàn số (không phải đi lại từ đầu)',
    TOAST.some(([t, k]) => k === 'err' && /Lô mới phải có số cân/.test(t)) && !loiGoi('sx.api.kiemke.ghi_lo_moi')
    && banSo().la() && banSo().m.title === 'Lô mới R-071026');
  b = banSo();
  b.go('4,5');
  b.nut('LƯU').bam();
  await choRe();
  kiem('LƯU → ghi_lo_moi(mã lô, ngày làm, kg) một lần; lô hiện trên thẻ; báo đã tạo',
    bang(loiGoi('sx.api.kiemke.ghi_lo_moi')[1], { name: 'KK-B1', item: 'BOT-NEN', ma_lo: 'R-071026', ngay: '2026-10-07', so_dem: 4.5 })
    && /R-071026 · <b>4,5<\/b> kg/.test(c.innerHTML) && TOAST.some(([t]) => /Đã tạo lô R-071026/.test(t)),
  loiGoi('sx.api.kiemke.ghi_lo_moi'));
  c.querySelector('[data-lokhac="0"]').bam();
  await choRe();
  MO[MO.length - 1].body.querySelector('#kk-lo-moi').bam();
  f = MO[MO.length - 1];
  const ma2 = f.body.querySelector('#kk-ma-moi');
  const ng2 = f.body.querySelector('#kk-ngay-moi');
  kiem('không tìm gì → mã trống (app tự đặt), ngày làm = hôm nay', ma2.value === '' && ng2.value === NGAY, [ma2.value, ng2.value]);
  ng2.doi('2026-10-12');
  f.body.querySelector('#kk-tiep-moi').bam();
  kiem('ngày làm sau hôm nay → chặn, form vẫn mở', !f.dong && TOAST.some(([t, k]) => k === 'err' && /Ngày làm sau hôm nay/.test(t)));
  ma2.value = 'R 07?10';
  ng2.doi('2026-10-08');
  f.body.querySelector('#kk-tiep-moi').bam();
  kiem('mã lô có ký tự lạ → chặn', !f.dong && TOAST.some(([t, k]) => k === 'err' && /chỉ gồm chữ, số/.test(t)));
  ma2.value = '';
  b = moiSo(f.body.querySelector('#kk-tiep-moi'));
  kiem('bỏ trống mã → bàn số "Lô mới (app đặt mã)"', b && b.m.title === 'Lô mới (app đặt mã)' && b.goiY() === 'làm 08/10/26',
    b && [b.m.title, b.goiY()]);
  b.go('3');
  b.nut('LƯU').bam();
  await choRe();
  const ghiThe = MO[MO.length - 1];
  kiem('app đặt mã → gửi mã trống; hiện cửa sổ "Ghi mã này ra thẻ hàng" với mã lô chữ to',
    bang(loiGoi('sx.api.kiemke.ghi_lo_moi')[1], { name: 'KK-B1', item: 'BOT-NEN', ma_lo: '', ngay: '2026-10-08', so_dem: 3 })
    && ghiThe.title === 'Ghi mã này ra thẻ hàng' && /sx-lot-display">R-KK081026</.test(ghiThe.body.innerHTML), ghiThe.title);
  ghiThe.body.querySelector('#kk-da-ghi').bam();
  kiem('✓ ĐÃ GHI THẺ → đóng cửa sổ', ghiThe.dong);
  c.querySelector('[data-lokhac="0"]').bam();
  await choRe();
  MO[MO.length - 1].body.querySelector('#kk-lo-moi').bam();
  f = MO[MO.length - 1];
  const ma3 = f.body.querySelector('#kk-ma-moi');
  const ng3 = f.body.querySelector('#kk-ngay-moi');
  ma3.value = 'R-300926-U';
  (ma3.nghe.input || []).forEach((h) => h({ target: ma3 }));
  kiem('gõ mã có ngày (R-300926-U) → ngày làm tự theo mã', ng3.value === '2026-09-30', ng3.value);
  ng3.doi('2026-09-29');
  ma3.value = 'R-010926';
  (ma3.nghe.input || []).forEach((h) => h({ target: ma3 }));
  kiem('… đã tự chọn ngày thì gõ mã không đè ngày', ng3.value === '2026-09-29', ng3.value);
  ma3.value = 'R-070926';
  f.body.querySelector('#kk-tiep-moi').bam();
  kiem('gõ mã lô đang thu hồi → chặn', !f.dong && TOAST.some(([t, k]) => k === 'err' && /R-070926 đang thu hồi/.test(t)));
  ma3.value = 'r-011026';
  b = moiSo(f.body.querySelector('#kk-tiep-moi'));
  kiem('gõ mã trùng lô đang có trong danh sách của mã → cân lô đó, không tạo lô', b && b.m.title === 'Lô R-011026'
    && /^sổ 40/.test(b.goiY()), b && [b.m.title, b.goiY()]);
  b.m.close();
  b = moiSo(c.querySelector('[data-lo="1:0"]'));
  kiem('mã không lô: bàn số mang tên mã', b && b.m.title === 'Đường hoán (không lô)', b && b.m.title);
  b.go('31,25');
  b.nut('LƯU').bam();
  await choRe();
  kiem('… LƯU → ghi_lo không lô (batch rỗng), 31,25', bang(loiGoi('sx.api.kiemke.ghi_lo')[1],
    { name: 'KK-B1', item: 'DUONG-HOAN', batch: '', so_dem: 31.25 }));
  c.querySelector('#kk-them').bam();
  m = MO[MO.length - 1];
  b = moiSo(m.body.querySelector('#kk-ds-ma').querySelector('[data-ma="DUONG-MOI"]'));
  kiem('+ MÃ KHÁC → mã không lô: vào thẳng bàn số', b && b.m.title === 'Đường hoán mới (không lô)' && m.dong);
  c.querySelector('#kk-them').bam();
  m = MO[MO.length - 1];
  m.body.querySelector('#kk-ds-ma').querySelector('[data-ma="BOT-BANH"]').bam();
  await choRe();
  kiem('+ MÃ KHÁC → mã có lô: chọn lô trước', MO[MO.length - 1].kicker === 'Kiểm kê · Bột bánh sen'
    && loiGoi('sx.api.kiemke.lo_khac')[1].item === 'BOT-BANH');
  c.querySelector('[data-lai="0"]').bam();
  await choRe();
  kiem('CÂN LẠI cả mã → dem_lai(mã), báo đã bỏ số cân', loiGoi('sx.api.kiemke.dem_lai')[1].item === 'BOT-NEN'
    && TOAST.some(([t]) => /Đã bỏ số cân của Bột nền — cân lại mã này/.test(t)));
  c.querySelector('#kk-xem').bam();
  await choRe();
  const xm = MO[MO.length - 1];
  kiem('XEM TRƯỚC: kg, số lô cân, thiếu / thừa từng mã', /1 mã · 3 lô · sổ 65,5 → cân 65,9 kg · /.test(xm.body.innerHTML)
    && /3 lô · thiếu 1,6 kg · thừa 2 kg/.test(xm.body.innerHTML) && /Lô chưa cân giữ nguyên/.test(xm.body.innerHTML),
  xm.body.innerHTML.slice(0, 400));
  xm.body.kids.find((k) => k.textContent === 'CHỐT KIỂM KÊ').bam();
  kiem('… xác nhận chốt nói số lô', /1 mã, 3 lô: sổ 65,5 → cân 65,9 kg \(\+0,4\)/.test(HOI[HOI.length - 1].message),
    HOI[HOI.length - 1].message);
  await HOI[HOI.length - 1].onConfirm();
  await choRe();
  kiem('CHỐT → về đúng kho đang kiểm (không nhảy sang Kho TP)', bang(loiGoi('sx.api.kiemke.tong_quan')[1], { kho: 'Kho BTP', loai: BTP })
    && !!c.querySelector('#kk-bat') && /bán thành phẩm/.test(c.innerHTML)
    && TOAST.some(([t]) => /Đã chốt KK-B1: 1 mã, lệch \+0,4 kg, 2 chứng từ kho/.test(t)));
  kho.set('sx-kk-kho', JSON.stringify({ kho: 'Kho Cu', loai: BTP }));
  const loiKho = async (mm, a = {}) => {
    if (mm === 'sx.api.kiemke.tong_quan' && a.kho === 'Kho Cu') throw new Error('Không kiểm kê kho Kho Cu ở đây.');
    return call(mm, a);
  };
  c = new E('div');
  await KK.render({ container: c, call: loiKho, boot: {} });
  kiem('kho đã nhớ không còn (đổi cấu hình) → về kho mặc định, không treo thẻ', !!c.querySelector('#kk-bat')
    && bang(goi[goi.length - 1], ['sx.api.kiemke.tong_quan', {}]), c.textContent.slice(0, 200));
  kho.delete('sx-kk-kho');
}

console.log(hong ? `SOHSD-FAIL (${hong} ca)` : 'SOHSD-OK');
process.exit(hong ? 1 : 0);
