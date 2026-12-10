// Portal /qlsx (D254) — phần dùng chung của các màn: gọi máy chủ, định dạng, lịch tháng, hàng danh sách.
// Chỉ đọc: file này không có lời gọi ghi nào.

import { call } from '/assets/sx/sx/lib/api.js';
import { el, esc } from '/assets/sx/sx/lib/dom.js';
import { formatNumber } from '/assets/sx/sx/lib/format.js';

export { el, esc, formatNumber };

export const CTX = window.QLSX_CONTEXT || {};

/** Gọi một method của sx.api.qlsx. */
export async function goi(ten, args = {}) {
  try {
    return await call(`sx.api.qlsx.${ten}`, args);
  } catch (e) {
    // lib/api.js nói "thao tác này ghi vào kho" cho mọi lời gọi không xếp hàng được — ở đây chỉ ĐỌC, nói cho đúng.
    if (e && e.mat_mang) throw Object.assign(new Error('📴 Đang mất mạng — chưa lấy được số mới.'), { mat_mang: true });
    throw e;
  }
}

export const so = (n, le = 0) => formatNumber(n, le);
export const tien = (n) => `${formatNumber(Math.round(Number(n || 0)))} đ`;
/** Tiền rút gọn cho ô hẹp: 1.234.000 → "1,23 tr"; dưới 1 triệu để nguyên. */
export function tienGon(n) {
  const v = Math.round(Number(n || 0));
  if (Math.abs(v) >= 1e9) return `${formatNumber(v / 1e9, 2)} tỷ`;
  if (Math.abs(v) >= 1e6) return `${formatNumber(v / 1e6, 2)} tr`;
  return `${formatNumber(v)} đ`;
}
export const gio = (h) => `${formatNumber(h, 2)} giờ`;

const pad = (n) => String(n).padStart(2, '0');
export const iso = (y, m, d) => `${y}-${pad(m)}-${pad(d)}`;
/** "2026-12-09" → "09/12" (kèm năm: "09/12/2026"). Không qua Date — tránh lệch múi giờ khi chỉ có ngày. */
export function vn(ngay, nam = false) {
  const d = String(ngay || '').split('-');
  if (d.length !== 3) return String(ngay || '');
  return nam ? `${d[2]}/${d[1]}/${d[0]}` : `${d[2]}/${d[1]}`;
}
const THU_DAI = ['Chủ nhật', 'Thứ 2', 'Thứ 3', 'Thứ 4', 'Thứ 5', 'Thứ 6', 'Thứ 7'];
export function thu(ngay) {
  const d = String(ngay || '').split('-').map(Number);
  return d.length === 3 ? THU_DAI[new Date(d[0], d[1] - 1, d[2]).getDay()] : '';
}
export const homNay = () => CTX.homNay || new Date().toISOString().slice(0, 10);
export const laNgay = (s) => /^\d{4}-\d{2}-\d{2}$/.test(String(s || ''));

/** Tháng đang xem từ địa chỉ: ?n=&t= → không có thì theo ?ngay= → không có thì tháng này. */
export function thangCua(q) {
  const goc = laNgay(q.ngay) ? q.ngay : homNay();
  const n = Number(q.n); const t = Number(q.t);
  if (n >= 2000 && n <= 2100 && t >= 1 && t <= 12) return { nam: n, thang: t };
  return { nam: Number(goc.slice(0, 4)), thang: Number(goc.slice(5, 7)) };
}
export function thangKe({ nam, thang }, buoc) {
  let t = thang + buoc; let n = nam;
  if (t < 1) { t = 12; n -= 1; }
  if (t > 12) { t = 1; n += 1; }
  return { nam: n, thang: t };
}
export const trongThang = (ngay, { nam, thang }) => laNgay(ngay) && ngay.startsWith(`${nam}-${pad(thang)}-`);

/** Ngày đang mở chi tiết (Ghi hộp / Nhập kho): ?ngay= nếu thuộc tháng đang xem; không có ?ngay= mà đang xem tháng
 *  này thì hôm nay; còn lại chưa chọn ngày nào. */
export function ngayChon(q, th) {
  if (trongThang(q.ngay, th)) return q.ngay;
  return !laNgay(q.ngay) && trongThang(homNay(), th) ? homNay() : null;
}

/** Cộng / trừ ngày trên chuỗi "YYYY-MM-DD" — tính qua UTC, không lệch múi giờ. */
export function congNgay(ngay, n) {
  const d = String(ngay).split('-').map(Number);
  return new Date(Date.UTC(d[0], d[1] - 1, d[2] + n)).toISOString().slice(0, 10);
}
export const dauThang = (ngay) => `${String(ngay).slice(0, 8)}01`;
/** Số ngày của khoảng, tính cả hai đầu. */
export const soNgay = (tu, den) => Math.round((Date.parse(`${den}T00:00:00Z`) - Date.parse(`${tu}T00:00:00Z`)) / 864e5) + 1;

/** Bỏ dấu + chữ thường + gộp khoảng trắng — tìm tên: "thong", "THÔNG", "Thông" đều ra "Đào Quang Thông". */
export function khongDau(s) {
  return String(s == null ? '' : s).normalize('NFD').replace(/[̀-ͯ]/g, '').replace(/đ/g, 'd').replace(/Đ/g, 'D')
    .toLowerCase().replace(/\s+/g, ' ').trim();
}

/** Thanh đổi tháng: ‹ Tháng 12/2026 › (+ "Tháng này" khi đang xem tháng khác). `doi({nam, thang})`. */
export function thanhThang(th, doi, phu = '') {
  const dau = el('div', 'sx-lich-dau sx-q-thang');
  const nut = (chu, nhan, fn) => {
    const b = el('button', 'sx-icon-btn', chu);
    b.type = 'button';
    b.setAttribute('aria-label', nhan);
    b.addEventListener('click', fn);
    return b;
  };
  dau.appendChild(nut('‹', 'Tháng trước', () => doi(thangKe(th, -1))));
  dau.appendChild(el('div', 'sx-lich-ten', `<b>Tháng ${th.thang}/${th.nam}</b>${phu ? ` · ${phu}` : ''}`));
  dau.appendChild(nut('›', 'Tháng sau', () => doi(thangKe(th, 1))));
  const nay = thangCua({});
  if (nay.nam !== th.nam || nay.thang !== th.thang) {
    const b = el('button', 'sx-btn sx-q-nut-nho', 'Tháng này');
    b.type = 'button';
    b.dataset.q = 'thang-nay';
    b.addEventListener('click', () => doi(nay));
    dau.appendChild(b);
  }
  return dau;
}

/** Số trong ô lịch (ô rộng ~44px ở màn 360px): tới 9.999 hiện đủ, từ 10.000 rút "12,4k". */
function soO(n) {
  const v = Math.round(n * 10) / 10;
  const chu = v >= 10000 ? `${formatNumber(Math.round(v / 100) / 10, 1)}k` : formatNumber(v, 1);
  return `<span class="sx-lich-so${chu.length >= 5 ? ' sx-lich-so-dai' : ''}">${esc(chu)}</span>`;
}

/**
 * Lịch tháng: mỗi ô MỘT con số. Ô trống = không có gì (không ghi 0 — 0 trông như "đã ghi, bằng không").
 * @param ngay  {"YYYY-MM-DD": x}      dữ liệu từng ngày
 * @param giaTri (x) => số trong ô     (0 / null → không ghi số)
 * @param lop    (x) => class thêm     ('sx-lich-chot' viền xanh, 'sx-q-o-do' chấm đỏ, 'sx-q-o-vang' chấm vàng)
 * @param nhan   (x) => chữ đọc cho trình đọc màn hình
 * @param chon   ngày đang mở chi tiết
 * @param onChon (iso) => void
 */
export function veLich({ nam, thang, ngay, giaTri, lop = null, nhan = null, chon = null, onChon }) {
  const luoi = el('div', 'sx-lich-luoi');
  ['T2', 'T3', 'T4', 'T5', 'T6', 'T7', 'CN'].forEach((t) => luoi.appendChild(el('div', 'sx-lich-thu', t)));
  const soNgay = new Date(nam, thang, 0).getDate();
  const thuDau = (new Date(nam, thang - 1, 1).getDay() + 6) % 7;      // T2 = 0
  for (let i = 0; i < thuDau; i += 1) luoi.appendChild(el('div', 'sx-lich-o sx-lich-rong'));
  const nay = homNay();
  for (let d = 1; d <= soNgay; d += 1) {
    const k = iso(nam, thang, d);
    const x = ngay[k];
    const v = x ? Number(giaTri(x) || 0) : 0;
    const o = el('button', `sx-lich-o${x ? ' sx-lich-co' : ''}${k === nay ? ' sx-lich-nay' : ''}${
      k === chon ? ' sx-q-o-chon' : ''}${x && lop ? ` ${lop(x) || ''}` : ''}`);
    o.type = 'button';
    o.dataset.ngay = k;
    o.innerHTML = `<span class="sx-lich-d">${d}</span>${v ? soO(v) : ''}`;
    o.setAttribute('aria-label', `Ngày ${d}: ${x ? (nhan ? nhan(x) : so(v)) : 'không có gì'}`);
    if (k === chon) o.setAttribute('aria-current', 'date');
    o.addEventListener('click', () => onChon(k));
    luoi.appendChild(o);
  }
  return luoi;
}

/** Một hàng danh sách: trái là tên (+ dòng phụ), phải là con số. Chuỗi đã qua esc() ở đây — đừng esc trước. */
export function hang(trai, phai, phu = '', lopThem = '') {
  return `<div class="sx-vh-row${lopThem ? ` ${lopThem}` : ''}">
    <div class="sx-vh-who"><div class="sx-vh-name">${esc(trai)}</div>${
  phu ? `<div class="sx-vh-meta">${esc(phu)}</div>` : ''}</div>
    <span class="sx-q-phai">${esc(phai)}</span></div>`;
}

/** Thẻ có tiêu đề. `than` là chuỗi HTML đã an toàn. */
export function the(tieuDe, than, { phu = '', lop = '' } = {}) {
  return `<section class="sx-card sx-q-the${lop ? ` ${lop}` : ''}">
    <div class="sx-q-the-dau"><h2 class="sx-q-h2">${esc(tieuDe)}</h2>${
  phu ? `<span class="sx-muted">${phu}</span>` : ''}</div>${than}</section>`;
}

/** Dải số tổng: [[nhãn, giá trị], …] — nhịp NHÃN nhỏ → SỐ đậm. */
export function daiSo(cap) {
  return `<div class="sx-pl-tong sx-q-dai">${cap.map(([nhan, gt, lop]) => `<div${lop ? ` class="${lop}"` : ''}>
    <span class="sx-field-label">${esc(nhan)}</span><b>${esc(gt)}</b></div>`).join('')}</div>`;
}

export const nhan = (chu, kieu = '') => `<span class="sx-q-nhan${kieu ? ` sx-q-nhan-${kieu}` : ''}">${esc(chu)}</span>`;
export const trong = (chu) => `<div class="sx-muted sx-q-trong">${esc(chu)}</div>`;
