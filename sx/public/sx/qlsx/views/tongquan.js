// /qlsx — Tổng quan: một ngày + tháng của nó. Việc cần xem trước, rồi ghi hộp, nhập kho, lương. Chỉ đọc.

import {
  daiSo, el, esc, goi, hang, homNay, laNgay, so, the, thu, tien, tienGon, trong, vn,
} from '/assets/sx/sx/qlsx/chung.js';

export const tai = (q) => goi('tong_quan', { ngay: laNgay(q.ngay) ? q.ngay : null });

function dichNgay(ngay, buoc) {
  const [y, m, d] = ngay.split('-').map(Number);
  const x = new Date(Date.UTC(y, m - 1, d + buoc));
  return x.toISOString().slice(0, 10);
}

/** Thanh chọn ngày: ‹ [ngày] › Hôm nay. */
export function thanhNgay(ngay, doi) {
  const t = el('div', 'sx-card sx-q-ngay');
  t.innerHTML = `
    <button type="button" class="sx-icon-btn" data-q="lui" aria-label="Ngày trước">‹</button>
    <label class="sx-q-ngay-giua"><span class="sx-q-ngay-chu">${esc(thu(ngay))}, ${esc(vn(ngay, true))}</span>
      <input type="date" class="sx-q-ngay-o" id="q-ngay" value="${esc(ngay)}" aria-label="Chọn ngày xem"></label>
    <button type="button" class="sx-icon-btn" data-q="toi" aria-label="Ngày sau">›</button>
    ${ngay === homNay() ? '' : '<button type="button" class="sx-btn sx-q-nut-nho" data-q="nay">Hôm nay</button>'}`;
  t.querySelector('[data-q="lui"]').addEventListener('click', () => doi({ ngay: dichNgay(ngay, -1) }));
  t.querySelector('[data-q="toi"]').addEventListener('click', () => doi({ ngay: dichNgay(ngay, 1) }));
  const nay = t.querySelector('[data-q="nay"]');
  if (nay) nay.addEventListener('click', () => doi({ ngay: '' }));
  const o = t.querySelector('#q-ngay');
  // Ô ngày phủ trong suốt lên dòng chữ: bấm vào chữ là mở bảng chọn ngày của máy (showPicker — máy cũ không có thì
  // ô vẫn nhận gõ / chạm như thường).
  o.addEventListener('click', () => { try { if (o.showPicker) o.showPicker(); } catch (e) { /* trình duyệt từ chối: thôi */ } });
  o.addEventListener('change', () => { if (laNgay(o.value)) doi({ ngay: o.value }); });
  return t;
}

export function ve(hop, d, { doi }) {
  const laNay = d.ngay === d.hom_nay;
  const nhanNgay = laNay ? 'Hôm nay' : `Ngày ${vn(d.ngay)}`;
  const T = `tháng ${d.thang}/${d.nam}`;
  hop.appendChild(thanhNgay(d.ngay, doi));

  // 1. Việc cần xem — đứng đầu: thứ đang kẹt phải thấy trước mọi con số
  const can = d.can_xem || [];
  const khoiCan = el('div');
  khoiCan.innerHTML = the('Cần xem', can.length
    ? `<div class="sx-q-can">${can.map((c) => `<a class="sx-q-can-dong sx-q-can-${esc(c.muc)}" href="${esc(c.den)}" data-can="${esc(c.ma)}">
        <span class="sx-q-cham" aria-hidden="true"></span><span class="sx-q-can-chu">${esc(c.chu)}</span><span aria-hidden="true">›</span></a>`).join('')}</div>`
    : trong('✓ Không có việc nào đang kẹt.'), { lop: 'sx-q-the-can' });
  hop.appendChild(khoiCan.firstElementChild);
  hop.classList.add('sx-q-luoi2');

  // 2. Ghi hộp
  const g = d.ghi_hop.ngay; const gt = d.ghi_hop.thang;
  const tt = { 1: 'đang đồng bộ lương', 2: 'đã vào phiếu lương', 3: 'LỖI đồng bộ lương' }[g.tt] || '';
  const k2 = el('div');
  k2.innerHTML = the('Ghi hộp', `
    ${g.so_hop || g.gio ? daiSo([[`${nhanNgay} · hộp`, so(g.so_hop)], ['Người làm', so(g.so_nguoi)], ['Tiền SP + giờ', tienGon(g.tien)]])
    : trong(`${nhanNgay}: chưa ghi hộp nào.`)}
    ${g.so_hop || g.gio ? `<div class="sx-muted">${esc([tt, g.cong_nhat ? `công nhật ${so(g.cong_nhat)} hộp` : '',
    g.gio ? `làm theo giờ ${so(g.gio, 2)} giờ` : ''].filter(Boolean).join(' · '))}</div>` : ''}
    <div class="sx-q-luy-ke">Cả ${esc(T)}: <b>${esc(so(gt.so_hop))}</b> hộp · <b>${esc(tien(gt.tien))}</b> · ${esc(so(gt.so_ngay))} ngày có ghi</div>
    <a class="sx-btn sx-q-xem" href="#/ghi-hop?ngay=${esc(d.ngay)}" data-den="ghi-hop">Xem ghi hộp ${esc(nhanNgay.toLowerCase())} ›</a>`);
  hop.appendChild(k2.firstElementChild);

  // 3. Nhập kho
  const n = d.nhap_kho.ngay; const nt = d.nhap_kho.thang; const cho = d.nhap_kho.cho_duyet;
  const chua = d.chua_nhap;
  const k3 = el('div');
  k3.innerHTML = the('Nhập kho thành phẩm', `
    ${n.so_phieu || n.nhap ? daiSo([[`${nhanNgay} · đã nhập`, so(n.so_dem)], ['Phiếu đã duyệt', so(n.so_phieu)],
    ['Phiếu nháp', so(n.nhap), n.nhap ? 'sx-q-vang' : '']]) : trong(`${nhanNgay}: chưa có phiếu nhập kho.`)}
    <div class="sx-q-luy-ke">Cả ${esc(T)}: <b>${esc(so(nt.so_dem))}</b> sp đã vào kho · ${esc(so(nt.so_phieu))} phiếu${
  cho.so_phieu ? ` · <b class="sx-q-vang">${esc(so(cho.so_phieu))} phiếu chờ thủ kho duyệt</b>` : ''}</div>
    ${chua && chua.so_ma ? `<div class="sx-field-label">Đã vào hộp, chưa nhập kho (${esc(vn(chua.tu_ngay))} – ${esc(vn(chua.den_ngay))})</div>
      <div class="sx-vh-list" id="q-chua-nhap">${chua.dong.slice(0, 5).map((r) => hang(r.ten, so(r.con))).join('')}</div>
      ${chua.dong.length > 5 ? `<div class="sx-muted">… và ${esc(so(chua.dong.length - 5))} mã nữa — xem ở màn Nhập kho.</div>` : ''}` : ''}
    <a class="sx-btn sx-q-xem" href="#/nhap-kho?ngay=${esc(d.ngay)}" data-den="nhap-kho">Xem nhập kho ›</a>`);
  hop.appendChild(k3.firstElementChild);

  // 4. Lương
  const L = d.luong;
  const dongLuong = (ten, t, loai) => (t ? `<a class="sx-vh-row sx-q-luong-dong" href="#/luong?loai=${loai}&t=${d.thang}&n=${d.nam}" data-den="luong-${loai}">
      <div class="sx-vh-who"><div class="sx-vh-name">${esc(ten)}</div>
        <div class="sx-vh-meta">${esc(t.so_nguoi ? `${so(t.so_nguoi)} phiếu · đã duyệt ${so(t.da_duyet)}/${so(t.so_nguoi)}` : 'chưa có phiếu nào')}</div></div>
      <span class="sx-q-phai">${esc(tien(t.thuc_nhan))}</span></a>`
    : `<div class="sx-vh-row"><div class="sx-vh-who"><div class="sx-vh-name">${esc(ten)}</div>
        <div class="sx-vh-meta">Site này chưa có phiếu lương công nhật (app ns).</div></div></div>`);
  const k4 = el('div');
  k4.innerHTML = the(`Phiếu lương ${T}`, `<div class="sx-vh-list" id="q-tq-luong">${dongLuong('Công khoán', L.khoan, 'khoan')}${
    dongLuong('Công nhật', L.nhat, 'nhat')}</div>
    <div class="sx-muted">Số bên phải là tổng thực nhận.${L.nhat && (L.an_bo_phan || []).length
    ? ` Công nhật không gồm bộ phận: ${esc(L.an_bo_phan.join(', '))}.` : ''}</div>`, { lop: 'sx-q-the-rong' });
  hop.appendChild(k4.firstElementChild);
}
