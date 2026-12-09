// /qlsx — Phiếu lương tháng: công khoán (SX Phieu Luong) / công nhật (SalaryDay — app ns). Mỗi người một dòng, bấm để
// xem phiếu. Chỉ đọc — duyệt / sửa lương là việc của phòng nhân sự (/ns).

import {
  daiSo, el, esc, goi, khongDau, nhan, so, thanhThang, thangCua, the, thu, tien, trong, vn,
} from '/assets/sx/sx/qlsx/chung.js';
import { toastErr } from '/assets/sx/sx/components/toast.js';
import { openModal } from '/assets/sx/sx/components/modal.js';
import { veNgay } from '/assets/sx/sx/cards/phieuluong.js';

const loaiCua = (q) => (q.loai === 'nhat' ? 'nhat' : 'khoan');

export async function tai(q) {
  const th = thangCua(q);
  const loai = loaiCua(q);
  return { th, loai, dl: await goi('luong_thang', { ...th, loai }) };
}

export function ve(hop, d, { q, doi, ghiDiaChi }) {
  const { th, loai, dl } = d;
  const t = dl.tong;
  const k = el('section', 'sx-card sx-q-the');

  const chon = el('div', 'sx-q-chon');
  chon.setAttribute('role', 'tablist');
  [['khoan', 'Công khoán'], ['nhat', 'Công nhật']].forEach(([ma, ten]) => {
    const b = el('button', `sx-q-chon-nut${ma === loai ? ' sx-q-chon-dang' : ''}`, ten);
    b.type = 'button';
    b.dataset.loai = ma;
    b.setAttribute('role', 'tab');
    b.setAttribute('aria-selected', ma === loai ? 'true' : 'false');
    b.addEventListener('click', () => { if (ma !== loai) doi({ loai: ma }); });
    chon.appendChild(b);
  });
  k.appendChild(chon);
  k.appendChild(thanhThang(th, (moi) => doi({ n: moi.nam, t: moi.thang })));

  if (!dl.co_nguon) {
    k.appendChild(el('div', 'sx-muted sx-q-trong', 'Site này chưa có phiếu lương công nhật (app ns chưa cài).'));
    hop.appendChild(k);
    return;
  }
  const dai = el('div');
  dai.innerHTML = daiSo([['Thực nhận', tien(t.thuc_nhan)], ['Tổng thu nhập', tien(t.tong_tien)],
    ['Đã duyệt', `${so(t.da_duyet)}/${so(t.so_nguoi)}`, t.nhap ? 'sx-q-vang' : '']]);
  k.appendChild(dai.firstElementChild);
  if (loai === 'khoan' && t.no_gia) {
    k.appendChild(el('div', 'sx-warn-text', `⚠ ${so(t.no_gia)} phiếu còn dòng 0 đồng đang nợ đơn giá.`));
  }

  const tim = el('input', 'sx-textarea sx-q-tim');
  tim.type = 'search';
  tim.id = 'q-tim';
  tim.autocomplete = 'off';
  tim.placeholder = 'Tìm tên / mã nhân viên';
  tim.setAttribute('aria-label', 'Tìm theo tên hoặc mã nhân viên');
  tim.value = q.q || '';
  k.appendChild(tim);
  const dem = el('div', 'sx-muted');
  dem.id = 'q-tim-tt';
  k.appendChild(dem);

  const ds = el('div', 'sx-vh-list');
  ds.id = 'q-luong-ds';
  k.appendChild(ds);
  const veDs = () => {
    const khoa = khongDau(tim.value);
    const loc = khoa ? dl.danh_sach.filter((x) => khongDau(`${x.ten_nhan_vien || ''} ${x.employee || ''}`).includes(khoa)) : dl.danh_sach;
    dem.textContent = khoa ? `Tìm “${tim.value.trim()}”: ${loc.length} / ${dl.danh_sach.length} người` : '';
    ds.innerHTML = '';
    if (!loc.length) {
      ds.innerHTML = trong(khoa ? `Không ai khớp “${tim.value.trim()}”.`
        : (loai === 'khoan' ? 'Tháng này chưa có phiếu lương khoán — phiếu tự ghi khi có bảng ghi hộp.'
          : 'Tháng này chưa có phiếu lương công nhật.'));
      return;
    }
    loc.forEach((x) => {
      const h = el('button', 'sx-vh-row sx-pl-dong');
      h.type = 'button';
      h.dataset.phieu = x.name;
      const phu = loai === 'khoan'
        ? `SP ${tien(x.luong_san_pham)} · ${so(x.ngay_cong, 2)} công`
        : [`${so(x.ngay_cong, 2)} công`, x.lam_them ? `làm thêm ${so(x.lam_them, 2)} giờ` : '', x.bo_phan].filter(Boolean).join(' · ');
      h.innerHTML = `<div class="sx-vh-who"><div class="sx-vh-name">${esc(x.ten_nhan_vien || x.employee)}
          ${[x.da_duyet ? nhan('đã duyệt', 'ok') : nhan('nháp'), x.no_gia ? nhan('nợ giá', 'vang') : '',
    x.trung ? nhan('trùng phiếu', 'do') : ''].filter(Boolean).join(' ')}</div>
          <div class="sx-vh-meta">${esc(phu)}</div></div>
        <span class="sx-q-phai">${esc(tien(x.luong_thuc_nhan))}</span>`;
      h.addEventListener('click', () => moPhieu(loai, x.name));
      ds.appendChild(h);
    });
  };
  tim.addEventListener('input', () => { ghiDiaChi({ q: tim.value.trim() }); veDs(); });
  veDs();

  if (loai === 'nhat' && (dl.an_bo_phan || []).length) {
    k.appendChild(el('div', 'sx-muted', `Không gồm bộ phận: ${esc(dl.an_bo_phan.join(', '))}.`));
  }
  k.appendChild(el('div', 'sx-muted', 'Chỉ xem. Sửa / duyệt phiếu lương là việc của phòng nhân sự.'));
  hop.appendChild(k);
}

/** Mở một phiếu lương trong tấm trượt. Mọi số lấy nguyên từ phiếu — không tính lại ở trình duyệt. */
export async function moPhieu(loai, name) {
  let p;
  try { p = await goi('luong_phieu', { loai, name }); } catch (e) { toastErr(e.message); return; }
  const m = openModal({
    kicker: `Phiếu lương ${loai === 'khoan' ? 'công khoán' : 'công nhật'} T${p.thang}/${p.nam}${p.da_duyet ? ' · đã duyệt' : ' · nháp (tạm tính)'}`,
    title: p.ten,
  });
  const b = m.body;
  // Tấm trượt gắn vào <body>, nằm NGOÀI #sx-app → không thừa hưởng font của app; gắn lớp để CSS đặt lại.
  const phu = b.closest('.sx-modal-overlay');
  if (phu) phu.classList.add('sx-q-phu');
  b.classList.add('sx-q-phieu');
  const them = (html) => { const x = el('div'); x.innerHTML = html; [...x.children].forEach((c) => b.appendChild(c)); };
  them(daiSo([['Thực nhận', tien(p.thuc_nhan)],
    ['Ngày công', `${so(p.ngay_cong, 2)}${p.ngay_san_xuat ? `/${so(p.ngay_san_xuat, 2)}` : ''}`],
    ...(loai === 'nhat' && p.lam_them ? [['Giờ làm thêm', so(p.lam_them, 2)]] : [])]));
  const khoi = (ten, dong) => {
    if (!dong.length) return;
    them(`<div class="sx-field-label">${esc(ten)}</div><div class="sx-vh-list">${dong.map(([trai, phai, phu]) => `
      <div class="sx-vh-row"><div class="sx-vh-who"><div class="sx-vh-name">${esc(trai)}</div>${
  phu ? `<div class="sx-vh-meta">${esc(phu)}</div>` : ''}</div><span class="sx-q-phai">${esc(phai)}</span></div>`).join('')}</div>`);
  };
  // Đúng thứ tự phiếu giấy: cộng → tổng thu nhập → trừ → thực nhận
  khoi('Các khoản', [
    ...p.cong.map((x) => [x.ten, tien(x.tien)]),
    ['Tổng thu nhập', tien(p.tong_tien)],
    ...p.tru.map((x) => [x.ten, `− ${tien(x.tien)}`]),
    ...(p.tru.length ? [['Thực nhận', tien(p.thuc_nhan)]] : []),
  ]);
  if (loai === 'khoan') {
    khoi('Sản phẩm trong tháng', (p.san_pham || []).map((x) => [
      `${x.ten}${x.cach_lam ? ` · ${x.cach_lam}` : ''}`, tien(x.thanh_tien),
      `${x.theo_gio ? `${so(x.so_luong, 2)} giờ` : so(x.so_luong)} × ${x.don_gia ? `${so(x.don_gia)} đ` : '⚠ chưa có giá'}`]));
    if ((p.ngay || []).length) {
      them(`<div class="sx-field-label">Từng ngày (đồng)</div>
        <table class="sx-table sx-pl-ngay"><thead><tr><th>Sản phẩm</th><th>SL</th><th>Đơn giá</th><th>Thành tiền</th></tr></thead>${
  p.ngay.map(veNgay).join('')}</table>`);
    }
    khoi('Lỗi phạt', (p.phat || []).map((x) => [x.ly_do || '—', `− ${tien(x.tien)}`]));
    if (p.ghi_chu) them(`<div class="sx-muted">${esc(p.ghi_chu)}</div>`);
  } else {
    if ((p.ngay || []).length) {
      them(`<div class="sx-field-label">Chấm công từng ngày</div>
        <table class="sx-table sx-q-bang sx-q-cham-cong"><thead><tr><th>Ngày</th><th>Công</th><th>Thêm giờ</th></tr></thead><tbody>${
  p.ngay.map((r) => `<tr><td>${esc(vn(r.ngay))} · ${esc(thu(r.ngay))}</td><td>${r.cong ? esc(so(r.cong, 2)) : ''}</td>
          <td>${r.them_gio ? esc(so(r.them_gio, 2)) : ''}</td></tr>`).join('')}</tbody></table>`);
    }
    khoi('Lỗi phạt', (p.phat || []).map((x) => [x.ly_do || '—', `− ${tien(x.tien)}`, x.so_luong ? `số lượng ${so(x.so_luong, 2)}` : '']));
    if (p.bo_phan) them(`<div class="sx-muted">Bộ phận: ${esc(p.bo_phan)}</div>`);
  }
  if (!p.da_duyet) them('<div class="sx-muted">Phiếu còn nháp — số có thể đổi tới khi phòng nhân sự duyệt.</div>');
}
