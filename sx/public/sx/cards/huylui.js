// Card "Huỷ hoá đơn bị kiểm kê khoá" (D260) — nút web cho công cụ bench sx.api.huy_lui (D259).
//
// Huỷ hoá đơn bán (hoặc phiếu giao hàng) ghi TRƯỚC một phiếu kiểm kê (Stock Reconciliation) thì ERPNext chặn:
// "Since the stock reconciliation exists for future dates, cancel it first"; huỷ phiếu kiểm kê thì lại báo lô âm.
// Thẻ này làm hai bước như lệnh bench, mỗi bước xem trước rồi bấm hai lần mới ghi:
//   1. HUỶ HOÁ ĐƠN — nhập tạm số lô thiếu ngay sau giờ kiểm kê, huỷ phiếu kiểm kê (mới nhất trước), huỷ hoá đơn.
//   2. (Amend hoá đơn trên Desk → sửa → Submit, nếu cần làm lại)
//   3. KHOÁ LẠI — lập lại phiếu kiểm kê đúng giờ cũ, đúng số đếm cũ; huỷ phiếu nhập tạm.
// Hoá đơn đã qua bước 1 mà chưa khoá lại nằm ở danh sách "Chờ khoá lại" đầu thẻ (đọc từ ghi nhớ trên hoá đơn).
//
// Quyền thật ở máy chủ (guard_card 'huylui' — chỉ Quản lý). Không có quyền / chưa deploy: thẻ ẩn.

import { esc } from '/assets/sx/sx/lib/dom.js';
import { formatNumber, formatVND } from '/assets/sx/sx/lib/format.js';
import { toast, toastErr } from '/assets/sx/sx/components/toast.js';
import { confirm2Step, openModal } from '/assets/sx/sx/components/modal.js';
import { khungNo } from '/assets/sx/sx/components/gapno.js';

const API = 'sx.api.huy_lui.';
const LOAI = [['Sales Invoice', 'Hoá đơn bán'], ['Delivery Note', 'Phiếu giao hàng']];
const tenLoai = (loai) => (LOAI.find((x) => x[0] === loai) || [loai, loai])[1];
const DESK = { 'Sales Invoice': 'sales-invoice', 'Delivery Note': 'delivery-note' };
const deskUrl = (loai, ten) => `/app/${DESK[loai] || 'sales-invoice'}/${encodeURIComponent(ten)}`;
const so = (q) => formatNumber(q, 3);
const ngay = (iso) => {
  const d = String(iso || '').slice(0, 10).split('-');
  return d.length === 3 ? `${d[2]}/${d[1]}/${d[0]}` : '';
};
const gio = (s) => {
  const x = String(s || '');
  return `${ngay(x)} ${x.slice(11, 19)}`.trim();
};
const ma = (x) => `${esc(x.item)}${x.lo ? ` lô ${esc(x.lo)}` : ''} · ${esc(x.kho)}`;
const TOI_DA = 12;          // dòng số đếm vẽ trong mỗi phiếu kiểm kê — còn lại "… và n dòng nữa"

export async function render({ container, call }) {
  container.className = 'sx-card';
  container.style.display = 'none';
  const st = { loai: 'Sales Invoice', q: '', kq: null };

  async function tai() {
    let dl;
    try { dl = await call(`${API}danh_sach`); } catch (e) {
      return;   // không có quyền / chưa deploy: ẩn thẻ, đừng làm hỏng cả màn
    }
    container.style.display = '';
    ve(dl.cho_khoa || []);
  }

  function ve(cho) {
    const than = khungNo(container, 'Huỷ hoá đơn bị kiểm kê khoá', [
      cho.length && { chu: `${cho.length} hoá đơn chờ KHOÁ LẠI`, loai: 'gap' },
    ], cho.length ? true : null);
    than.innerHTML = `
      <div class="sx-muted">Hoá đơn ghi trước một phiếu kiểm kê thì ERPNext không cho huỷ ("stock reconciliation
        exists for future dates"), huỷ phiếu kiểm kê thì báo lô âm. Tìm hoá đơn → xem trước → <b>HUỶ HOÁ ĐƠN</b>
        (máy tự nhập tạm, gỡ phiếu kiểm kê, huỷ hoá đơn) → Amend làm lại trên Desk nếu cần → quay lại bấm
        <b>KHOÁ LẠI</b> (phiếu kiểm kê về đúng giờ, đúng số đếm cũ).</div>
      ${cho.length ? `<div class="sx-field-label" id="hl-cho-nhan">Chờ khoá lại — ${cho.length} hoá đơn</div>
      <div class="sx-error-box">Đã huỷ nhưng phiếu kiểm kê chưa về: khoá lại ngay sau khi làm lại hoá đơn. Tới lúc
        đó đừng bán / chuyển các lô của hoá đơn.</div>
      <div class="sx-vh-list" id="hl-cho">${cho.map((x) => `
        <div class="sx-vh-row">
          <div class="sx-vh-who">
            <div class="sx-vh-name">${esc(x.hoa_don)}</div>
            <div class="sx-vh-meta">${esc(tenLoai(x.loai))}${x.khach ? ` · ${esc(x.khach)}` : ''} · huỷ lúc
              ${esc(gio(x.luc))}</div>
            <div class="sx-vh-meta">kiểm kê: ${(x.kiem_ke || []).map(esc).join(', ')} · ${(x.hd_moi || []).length
    ? `hoá đơn sửa ${x.hd_moi.map((h) => `${esc(h[0])} (${h[1] === 1 ? 'đã gửi' : h[1] === 0 ? 'nháp' : 'đã huỷ'})`)
      .join(', ')}` : 'chưa có hoá đơn sửa'}</div>
            ${x.loi ? `<div class="sx-warn-text">Đọc lỗi: ${esc(x.loi)}</div>` : ''}
          </div>
          <button type="button" class="sx-btn sx-btn-primary sx-hl-khoa" data-loai="${esc(x.loai)}"
            data-hd="${esc(x.hoa_don)}">KHOÁ LẠI</button>
        </div>`).join('')}</div>` : ''}
      <div class="sx-field-label">Tìm hoá đơn cần huỷ</div>
      <div class="sx-nobom-nut">
        <select class="sx-textarea" id="hl-loai" aria-label="Loại chứng từ">${LOAI.map(([v, t]) => `
          <option value="${esc(v)}"${v === st.loai ? ' selected' : ''}>${esc(t)}</option>`).join('')}</select>
        <input class="sx-textarea" id="hl-q" type="search" placeholder="Số hoá đơn hoặc tên khách"
          value="${esc(st.q)}" aria-label="Số hoá đơn hoặc tên khách">
        <button type="button" class="sx-btn" id="hl-tim">TÌM</button>
      </div>
      <div id="hl-kq"></div>`;
    than.querySelectorAll('.sx-hl-khoa').forEach((b) => b.addEventListener('click', () => moXem(b.dataset.loai,
      b.dataset.hd)));
    const o = than.querySelector('#hl-q');
    than.querySelector('#hl-loai').addEventListener('change', (e) => { st.loai = e.target.value; });
    o.addEventListener('input', () => { st.q = o.value; });
    o.addEventListener('keydown', (e) => { if (e.key === 'Enter') { e.preventDefault(); tim(); } });
    than.querySelector('#hl-tim').addEventListener('click', tim);
    if (st.kq) veKq(st.kq);
  }

  async function tim() {
    const q = st.q.trim();
    if (q.length < 2) { toastErr('Gõ ít nhất 2 ký tự: số hoá đơn hoặc tên khách.'); return; }
    let dl;
    try { dl = await call(`${API}tim`, { q, loai: st.loai }); } catch (e) { toastErr(e.message); return; }
    st.kq = { loai: st.loai, ds: dl.ds || [] };
    veKq(st.kq);
  }

  function veKq(kq) {
    const hop = container.querySelector('#hl-kq');
    if (!hop) return;
    hop.innerHTML = kq.ds.length ? `<div class="sx-vh-list">${kq.ds.map((x) => `
      <div class="sx-vh-row">
        <div class="sx-vh-who">
          <div class="sx-vh-name">${esc(x.hoa_don)}</div>
          <div class="sx-vh-meta">${esc(ngay(x.ngay))}${x.khach ? ` · ${esc(x.khach)}` : ''}${x.tong != null
    ? ` · ${esc(formatVND(x.tong))}` : ''}</div>
        </div>
        <button type="button" class="sx-btn sx-hl-xem" data-hd="${esc(x.hoa_don)}">XEM</button>
      </div>`).join('')}</div>`
      : '<div class="sx-muted" id="hl-kq-rong">Không thấy chứng từ đã gửi (có trừ kho) nào khớp.</div>';
    hop.querySelectorAll('.sx-hl-xem').forEach((b) => b.addEventListener('click', () => moXem(kq.loai,
      b.dataset.hd)));
  }

  // ── Cửa sổ xem trước / làm ──────────────────────────────────────────
  async function moXem(loai, hd) {
    const m = openModal({ kicker: 'Huỷ hoá đơn bị kiểm kê khoá', title: `${tenLoai(loai)} ${hd}` });
    m.body.innerHTML = '<div class="sx-muted">Đang soát sổ kho…</div>';
    let x;
    try { x = await call(`${API}xem`, { hoa_don: hd, loai }); } catch (e) {
      m.body.innerHTML = `<div class="sx-error-box" id="hl-loi">${esc(e.message)}</div>`;
      return;
    }
    veXem(m, x);
  }

  function dau(x) {
    return `<div class="sx-muted">${esc(tenLoai(x.loai))} <b>${esc(x.hoa_don)}</b>${x.ngay ? ` · ngày ${esc(ngay(x.ngay))}`
      : ''}${x.khach ? ` · ${esc(x.khach)}` : ''} · <a href="${esc(deskUrl(x.loai, x.hoa_don))}" target="_blank"
      rel="noopener">mở trên Desk</a></div>
      ${(x.chan || []).map((c) => `<div class="sx-error-box sx-hl-chan">KHÔNG LÀM: ${esc(c)}</div>`).join('')}
      ${x.loi ? `<div class="sx-error-box" id="hl-loi">LỖI — đã quay lui, không ghi gì: ${esc(x.loi)}</div>` : ''}`;
  }

  function veXem(m, x) {
    if (x.buoc === 'khoa') { veKhoa(m, x); return; }
    const duoc = !(x.chan || []).length;
    const daXong = x.chay && x.xong;
    m.body.innerHTML = `
      ${dau(x)}
      ${daXong ? `<div class="sx-ok-box" id="hl-mo-xong">
        <b>Đã huỷ ${esc(x.hoa_don)}.</b> Bước tiếp:<br>
        1. <a href="${esc(deskUrl(x.loai, x.hoa_don))}" target="_blank" rel="noopener">Mở ${esc(x.hoa_don)} trên
        Desk</a> → Amend → sửa → Submit (giữ đúng lô). Không làm lại thì bỏ qua bước này.<br>
        2. Quay lại thẻ này bấm <b>KHOÁ LẠI</b> ngay (hoá đơn nằm ở danh sách "Chờ khoá lại").<br>
        Tới lúc đó đừng bán / chuyển các lô bên dưới.</div>` : ''}
      ${(x.dong_hd || []).length ? `<div class="sx-field-label">Lô trên chứng từ</div>
      <div class="sx-vh-list" id="hl-dong-hd">${x.dong_hd.map((d) => `
        <div class="sx-vh-row"><div class="sx-vh-who"><div class="sx-vh-name">${ma(d)}</div>
          <div class="sx-vh-meta">${so(d.so)}</div></div></div>`).join('')}</div>` : ''}
      ${(x.kiem_ke || []).length ? `<div class="sx-field-label">Phiếu kiểm kê ${daXong ? 'đã huỷ' : 'sẽ huỷ'}
        (mới nhất trước) — ${x.kiem_ke.length}</div>
      <div class="sx-vh-list" id="hl-kk">${x.kiem_ke.map((r) => `
        <div class="sx-vh-row"><div class="sx-vh-who">
          <div class="sx-vh-name">${esc(r.ten)}</div>
          <div class="sx-vh-meta">lúc ${esc(gio(r.luc))} · ${formatNumber((r.dong || []).length)} dòng</div>
          <div class="sx-vh-meta">${(r.nhap || []).length ? `nhập tạm lúc ${esc(gio(r.nhap_luc))}: ${r.nhap.map((d) =>
    `${ma(d)} +${so(d.dem - d.cu)}`).join('; ')}${r.phieu_nhap ? ` → ${esc(r.phieu_nhap)}` : ''}`
    : 'không cần nhập tạm'}</div>
        </div></div>`).join('')}</div>` : ''}
      ${duoc && !daXong ? `<div class="sx-muted">Một lần bấm: nhập tạm → huỷ phiếu kiểm kê (mới nhất trước) → huỷ
        ${esc(x.hoa_don)}. Lỗi giữa chừng thì không ghi gì. Phiếu kiểm kê sẽ lập lại đúng giờ, đúng số đếm cũ ở bước
        KHOÁ LẠI.</div>
      <button type="button" class="sx-btn sx-btn-danger sx-btn-big" id="hl-mo-ok">HUỶ ${esc(x.hoa_don)}</button>`
    : ''}
      <button type="button" class="sx-btn" id="hl-dong">Đóng</button>`;
    m.body.querySelector('#hl-dong').addEventListener('click', () => m.close());
    const ok = m.body.querySelector('#hl-mo-ok');
    if (!ok) return;
    ok.addEventListener('click', () => {
      confirm2Step({
        title: `Huỷ ${x.hoa_don}`,
        message: `Huỷ ${x.kiem_ke.length} phiếu kiểm kê ghi sau rồi huỷ ${x.hoa_don}. Sau đó làm lại hoá đơn (nếu cần) `
          + 'và bấm KHOÁ LẠI ngay — tới lúc đó đừng bán / chuyển các lô của hoá đơn.',
        confirmLabel: 'HUỶ HOÁ ĐƠN',
        onConfirm: async () => {
          let kq;
          try { kq = await call(`${API}lam_mo`, { hoa_don: x.hoa_don, loai: x.loai }); } catch (e) {
            toastErr(e.message); throw e;
          }
          veXem(m, kq);
          if (kq.xong) { toast(`Đã huỷ ${kq.hoa_don} — làm lại hoá đơn rồi bấm KHOÁ LẠI.`); tai(); } else {
            toastErr(kq.loi || (kq.chan || [])[0] || 'Không làm được.');
          }
        },
      });
    });
  }

  function trangThai(r) {
    if (r.lap_lai) return `✓ đã lập lại ${esc(r.lap_lai)}`;
    if (r.khong_can) return '✓ không cần lập lại — số đếm khớp sổ mọi dòng';
    if (r.da_lap) return `đã lập lại ${esc(r.da_lap)}`;
    if (r.trang_thai !== 2) return 'phiếu không ở trạng thái đã huỷ — để nguyên';
    return 'sẽ lập lại (Amend), đúng giờ cũ, đúng số đếm cũ';
  }

  function veKhoa(m, x) {
    const viec = (x.kiem_ke || []).some((r) => r.viec);
    const duoc = !(x.chan || []).length && viec && !(x.chay && x.xong);
    const moi = x.hd_moi || [];
    m.body.innerHTML = `
      ${dau(x)}
      ${x.chay && x.xong ? `<div class="sx-ok-box" id="hl-khoa-xong">Đã khoá lại: phiếu kiểm kê đã về, phiếu nhập
        tạm đã huỷ — tồn từ giờ kiểm kê trở đi như cũ.</div>` : ''}
      ${!viec && !(x.chan || []).length ? '<div class="sx-ok-box" id="hl-khoa-roi">Đã khoá lại xong từ trước — không '
    + 'còn gì để làm.</div>' : ''}
      <div class="sx-field-label">Hoá đơn sửa</div>
      <div class="sx-muted" id="hl-hd-moi">${moi.length ? moi.map((h) => `${esc(h[0])} (${h[1] === 1 ? 'đã gửi'
    : h[1] === 0 ? 'NHÁP' : 'đã huỷ'})`).join(', ') : `Chưa có — khoá lại thì ${esc(x.hoa_don)} coi như huỷ hẳn. Cần
        làm lại thì <a href="${esc(deskUrl(x.loai, x.hoa_don))}" target="_blank" rel="noopener">Amend trên Desk</a>
        → Submit trước.`}</div>
      <div class="sx-field-label">Phiếu kiểm kê (cũ trước)</div>
      <div class="sx-vh-list" id="hl-kk">${(x.kiem_ke || []).map((r) => `
        <div class="sx-vh-row"><div class="sx-vh-who">
          <div class="sx-vh-name">${esc(r.ten)}</div>
          <div class="sx-vh-meta">lúc ${esc(ngay(r.posting_date))} ${esc(String(r.posting_time || '').slice(0, 8))} ·
            ${trangThai(r)}</div>
          <div class="sx-vh-meta">số đếm: ${(r.dong || []).slice(0, TOI_DA).map((d) => `${ma(d)} ${so(d.dem)}`)
    .join('; ')}${(r.dong || []).length > TOI_DA ? ` … và ${formatNumber(r.dong.length - TOI_DA)} dòng nữa` : ''}</div>
          ${r.phieu_nhap ? `<div class="sx-vh-meta">${r.nhap_con && !(x.chay && x.xong) ? 'sẽ huỷ' : 'đã huỷ'} phiếu nhập tạm
            ${esc(r.phieu_nhap)}</div>` : ''}
        </div></div>`).join('')}</div>
      ${duoc ? `<button type="button" class="sx-btn sx-btn-primary sx-btn-big" id="hl-khoa-ok">KHOÁ LẠI</button>`
    : ''}
      <button type="button" class="sx-btn" id="hl-dong">Đóng</button>`;
    m.body.querySelector('#hl-dong').addEventListener('click', () => m.close());
    const ok = m.body.querySelector('#hl-khoa-ok');
    if (!ok) return;
    ok.addEventListener('click', () => {
      confirm2Step({
        title: `Khoá lại kiểm kê cho ${x.hoa_don}`,
        message: `Lập lại ${x.kiem_ke.filter((r) => r.trang_thai === 2 && !r.da_lap).length} phiếu kiểm kê đúng giờ `
          + `cũ, đúng số đếm cũ, rồi huỷ phiếu nhập tạm.${moi.length ? '' : ` Chưa có hoá đơn sửa: ${x.hoa_don} coi như `
          + 'huỷ hẳn.'} Lỗi giữa chừng thì không ghi gì.`,
        confirmLabel: 'KHOÁ LẠI',
        onConfirm: async () => {
          let kq;
          try { kq = await call(`${API}lam_khoa`, { hoa_don: x.hoa_don, loai: x.loai }); } catch (e) {
            toastErr(e.message); throw e;
          }
          veXem(m, kq);
          if (kq.xong) { toast(`Đã khoá lại kiểm kê cho ${kq.hoa_don}.`); tai(); } else {
            toastErr(kq.loi || (kq.chan || [])[0] || 'Không làm được.');
          }
        },
      });
    });
  }

  tai();
}
