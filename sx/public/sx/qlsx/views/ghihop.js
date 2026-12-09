// /qlsx — Ghi hộp: lịch tháng (số hộp mỗi ngày) → một ngày: theo mã hàng, theo người (từng dòng, đơn giá, tiền) →
// luỹ kế cả tháng. Chỉ đọc — sửa bảng ghi hộp là việc của QC ở /sx.

import {
  daiSo, el, esc, gio, goi, hang, ngayChon, nhan, so, thanhThang, thangCua, the, thu, tien, tienGon, trong, veLich, vn,
} from '/assets/sx/sx/qlsx/chung.js';

export async function tai(q) {
  const th = thangCua(q);
  const ngay = ngayChon(q, th);
  const [thang, ct] = await Promise.all([
    goi('ghi_hop_thang', th),
    ngay ? goi('ghi_hop_ngay', { ngay }) : Promise.resolve(null),
  ]);
  return { th, ngay, thang, ct };
}

const TT = { 1: ['đang đồng bộ lương', 'cho'], 2: ['đã vào phiếu lương', 'ok'], 3: ['LỖI đồng bộ lương', 'do'] };

function dongNguoi(p, coNgay) {
  const phu = [
    p.so_hop ? `${so(p.so_hop)} hộp` : '', p.gio ? `làm theo giờ ${gio(p.gio)}` : '',
    coNgay && p.so_ngay ? `${so(p.so_ngay)} ngày` : '',
    p.an_ca ? `ăn ca ${so(p.an_ca)}` : '', p.an_dem ? `ăn đêm ${so(p.an_dem)}` : '',
  ].filter(Boolean).join(' · ');
  const dau = `<div class="sx-vh-who"><div class="sx-vh-name">${esc(p.ten)}</div>${
    phu ? `<div class="sx-vh-meta">${esc(phu)}</div>` : ''}</div><span class="sx-q-phai">${esc(tien(p.tien))}</span>`;
  if (!p.dong) return `<div class="sx-vh-row" data-nv="${esc(p.employee || '')}">${dau}</div>`;
  // Một ngày: bấm vào người → từng dòng sản phẩm (số hộp × đơn giá = thành tiền)
  return `<details class="sx-q-nguoi-ct" data-nv="${esc(p.employee || '')}"><summary class="sx-vh-row">${dau}</summary>
    <table class="sx-table sx-q-bang"><thead><tr><th>Sản phẩm</th><th>SL</th><th>Đơn giá</th><th>Tiền</th></tr></thead><tbody>
    ${p.dong.map((r) => `<tr><td>${esc(r.ten)}${r.cach_lam ? ` <span class="sx-vh-meta">· ${esc(r.cach_lam)}</span>` : ''}</td>
      <td>${esc(so(r.so_hop))}</td><td>${r.chua_gia ? '<span class="sx-warn-text">⚠ chưa có giá</span>' : esc(so(r.don_gia))}</td>
      <td>${esc(so(r.thanh_tien))}</td></tr>`).join('')}
    ${p.gio ? `<tr><td>Làm theo giờ</td><td>${esc(gio(p.gio))}</td><td></td><td>${esc(so(p.tien_gio))}</td></tr>` : ''}
    </tbody></table></details>`;
}

/** Người công nhật có tên trên bảng: hộp tính vào sản lượng, không có cột tiền (lương họ ở phiếu công nhật). */
const khoiCongNhat = (ds, id) => (!(ds || []).length ? '' : `
  <div class="sx-field-label">Công nhật làm cùng — không tính lương khoán</div>
  <div class="sx-vh-list" id="${id}">${ds.map((p) => hang(p.ten, `${so(p.so_hop)} hộp`,
    p.dong.map((r) => `${r.ten}${r.cach_lam ? ` (${r.cach_lam})` : ''} ${so(r.so_hop)}`).join(' · '))).join('')}</div>`);

const dongMa = (r) => hang(r.ten, `${so(r.so_hop)} hộp`,
  r.cong_nhat ? `khoán ${so(r.khoan)} · công nhật ${so(r.cong_nhat)}` : (r.tien ? tien(r.tien) : ''));

export function ve(hop, d, { doi }) {
  const { th, thang, ct } = d;
  const t = thang.tong;

  const lich = el('section', 'sx-card sx-q-the sx-q-lich');
  lich.appendChild(thanhThang(th, (moi) => doi({ n: moi.nam, t: moi.thang, ngay: '' })));
  const dai = el('div');
  dai.innerHTML = daiSo([['Hộp cả tháng', so(t.so_hop)], ['Tiền SP + giờ', tienGon(t.tien)], ['Ngày có ghi', so(t.so_ngay)]]);
  lich.appendChild(dai.firstElementChild);
  lich.appendChild(veLich({
    nam: th.nam, thang: th.thang, ngay: thang.ngay, chon: d.ngay,
    giaTri: (x) => x.so_hop,
    lop: (x) => (x.tt === 3 ? 'sx-q-o-do' : x.tt === 2 ? 'sx-lich-chot' : ''),
    nhan: (x) => `${so(x.so_hop)} hộp, ${so(x.so_nguoi)} người${x.tt === 3 ? ', lỗi đồng bộ lương' : ''}`,
    onChon: (k) => doi({ n: th.nam, t: th.thang, ngay: k }),
  }));
  lich.appendChild(el('div', 'sx-muted sx-lich-chu',
    'Số trong ô = số hộp · ô trống = chưa ghi · viền xanh = đã vào phiếu lương · chấm đỏ = lỗi đồng bộ lương · bấm một ngày để xem.'));
  hop.appendChild(lich);

  // Một ngày
  const kn = el('div');
  if (!ct) {
    kn.innerHTML = the('Một ngày', trong('Bấm một ngày trên lịch để xem ngày đó ai làm gì.'), { lop: 'sx-q-ngay-ct' });
  } else {
    const c = ct.tong;
    const chip = [
      TT[ct.tt] ? nhan(TT[ct.tt][0], TT[ct.tt][1]) : '',
      c.so_nguoi ? nhan(`${so(c.so_nguoi)} người`) : '',
      c.cong_nhat ? nhan(`công nhật ${so(c.cong_nhat)} hộp`) : '',
      c.gio ? nhan(`làm theo giờ ${gio(c.gio)}`) : '',
      ct.chua_gia ? nhan(`${so(ct.chua_gia)} dòng chưa có giá`, 'vang') : '',
    ].filter(Boolean).join('');
    kn.innerHTML = the(`${thu(ct.ngay)}, ${vn(ct.ngay, true)}`, !ct.co_bang || !(c.so_hop || c.gio)
      ? trong('Ngày này chưa có gì được ghi hộp.')
      : `${daiSo([['Hộp', so(c.so_hop)], ['Tiền SP + giờ', tien(c.tien)]])}
        <div class="sx-q-nhan-hang">${chip}</div>
        ${ct.loi ? `<div class="sx-error-box">Lỗi đồng bộ lương: ${esc(ct.loi)}</div>` : ''}
        <div class="sx-field-label">Theo mã hàng</div>
        <div class="sx-vh-list" id="q-gh-ma">${ct.ma.map(dongMa).join('')}</div>
        <div class="sx-field-label">Theo người — bấm tên để xem từng dòng</div>
        <div class="sx-vh-list" id="q-gh-nguoi">${ct.nguoi.map((p) => dongNguoi(p, false)).join('') || trong('Không có dòng khoán nào.')}</div>
        ${khoiCongNhat(ct.cong_nhat, 'q-gh-cn')}
        <div class="sx-muted">Tiền = số hộp × đơn giá + giờ × đơn giá giờ, lấy nguyên từ bảng ghi hộp — chưa nhân hệ số Chủ nhật / lễ, chưa gồm tiền ăn.${
  ct.qc.length ? ` QC ghi: ${esc(ct.qc.join(', '))}.` : ''}</div>`, { lop: 'sx-q-ngay-ct' });
  }
  hop.appendChild(kn.firstElementChild);

  // Cả tháng
  const kt = el('div');
  kt.innerHTML = the(`Cả tháng ${th.thang}/${th.nam}`, !(t.so_hop || t.gio) ? trong('Tháng này chưa ghi hộp nào.') : `
    <details class="sx-q-gap" open><summary class="sx-field-label">Theo người (${esc(so(thang.nguoi.length))})</summary>
      <div class="sx-vh-list" id="q-gh-thang-nguoi">${thang.nguoi.map((p) => dongNguoi(p, true)).join('')}</div></details>
    <details class="sx-q-gap"><summary class="sx-field-label">Theo mã hàng (${esc(so(thang.ma.length))})</summary>
      <div class="sx-vh-list" id="q-gh-thang-ma">${thang.ma.map(dongMa).join('')}</div></details>
    ${khoiCongNhat(thang.cong_nhat, 'q-gh-thang-cn')}`);
  hop.appendChild(kt.firstElementChild);
}
