// Card "Bảng đơn giá khoán" trên màn Quản lý — XUẤT bảng giá ra Excel / bản in (D247).
//
// Bảng đơn giá (SX Bang Don Gia) sửa trên Desk; thẻ này chỉ để LẤY RA: chọn bảng (mặc định bảng đang áp dụng hôm nay
// — đúng bảng màn Ghi hộp tra giá), bấm Xuất Excel (tải .xlsx) hoặc In bảng giá (trang in A4, tab mới). Số dòng chưa
// có giá (giá tạm 1 đồng — D224) báo ngay để khỏi in ra một bảng còn thiếu giá. Gập sẵn như các thẻ tra cứu khác.

import { el, esc } from '/assets/sx/sx/lib/dom.js';

const KHOA_MO = 'sx-banggia-mo';

export const urlExcel = (ten) => `/api/method/sx.api.banggia.xuat_excel?ten=${encodeURIComponent(ten)}`;
export const urlIn = (ten) => `/banggia?ten=${encodeURIComponent(ten)}`;

export async function render({ container, call }) {
  container.className = 'sx-card sx-lich';
  const st = { mo: false, chon: null, dl: null };
  try { st.mo = localStorage.getItem(KHOA_MO) === '1'; } catch (e) { /* bỏ qua */ }

  const nut = el('button', 'sx-lich-nut');
  nut.type = 'button';
  const than = el('div', 'sx-lich-than');
  container.appendChild(nut);
  container.appendChild(than);
  const veNut = () => {
    const ap = st.dl && st.dl.bang.find((b) => b.ap_dung);
    nut.innerHTML = `<span>💲 Bảng đơn giá khoán</span><span class="sx-lich-tong">${
      ap ? `${esc(ap.name)} · ` : ''}${st.mo ? '▲' : '▼'}</span>`;
    nut.setAttribute('aria-expanded', st.mo ? 'true' : 'false');
  };
  nut.addEventListener('click', () => {
    st.mo = !st.mo;
    try { localStorage.setItem(KHOA_MO, st.mo ? '1' : '0'); } catch (e) { /* bỏ qua */ }
    if (st.mo) tai(); else { than.innerHTML = ''; veNut(); }
  });

  async function tai() {
    than.innerHTML = '<div class="sx-muted">Đang tải…</div>';
    try { st.dl = await call('sx.api.banggia.danh_sach', {}); } catch (e) {
      than.innerHTML = '';
      than.appendChild(el('div', 'sx-error-box', esc(e.message)));
      return;
    }
    if (!st.chon || !st.dl.bang.some((b) => b.name === st.chon)) {
      st.chon = st.dl.ap_dung || (st.dl.bang[0] && st.dl.bang[0].name) || null;
    }
    veNut();
    ve();
  }

  function ve() {
    than.innerHTML = '';
    const ds = st.dl.bang;
    if (!ds.length) {
      than.appendChild(el('div', 'sx-muted', 'Chưa có bảng đơn giá khoán nào — lập trên Desk: SX Bang Don Gia.'));
      return;
    }
    if (ds.length > 1) {
      const chon = el('select', 'sx-textarea sx-bg-chon');
      chon.setAttribute('aria-label', 'Chọn bảng đơn giá');
      chon.innerHTML = ds.map((b) => `<option value="${esc(b.name)}" ${b.name === st.chon ? 'selected' : ''}>${
        esc(`${b.name} · hiệu lực từ ${b.hieu_luc}${b.ap_dung ? ' (đang áp dụng)' : ''}`)}</option>`).join('');
      chon.addEventListener('change', () => { st.chon = chon.value; ve(); });
      than.appendChild(chon);
    }
    const b = ds.find((x) => x.name === st.chon) || ds[0];
    than.appendChild(el('div', 'sx-bg-tom', `<b>${esc(b.name)}</b> · hiệu lực từ ${esc(b.hieu_luc)}${
      b.ap_dung ? ' · <span class="sx-badge sx-badge-ok">đang áp dụng</span>' : ''} · ${b.so_dong} dòng giá`));
    if (b.so_gia_tam) {
      than.appendChild(el('div', 'sx-warn-text',
        `⚠ ${b.so_gia_tam} dòng chưa có giá (giá tạm) — bảng xuất ra ghi "chưa có giá" ở các dòng này.`));
    }
    const hang = el('div', 'sx-bg-nut');
    hang.innerHTML = `
      <a class="sx-btn sx-btn-primary" id="sx-bg-excel" href="${esc(urlExcel(b.name))}">⬇️ Xuất Excel</a>
      <a class="sx-btn" id="sx-bg-in" href="${esc(urlIn(b.name))}" target="_blank" rel="noopener">🖨️ In bảng giá</a>
      <a class="sx-btn sx-btn-ghost" href="/app/sx-bang-don-gia/${encodeURIComponent(b.name)}" target="_blank"
        rel="noopener">Sửa giá trên Desk</a>`;
    than.appendChild(hang);
  }

  veNut();
  if (st.mo) tai();
}
