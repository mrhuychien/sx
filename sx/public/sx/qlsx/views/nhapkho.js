// /qlsx — Nhập kho thành phẩm: phiếu đang chờ thủ kho duyệt, hàng vào hộp chưa nhập kho, lịch tháng (số đã duyệt),
// một ngày (từng phiếu, từng dòng: số lập / số đếm / lệch / HSD), luỹ kế tháng theo mã. Chỉ đọc.

import {
  daiSo, el, esc, goi, hang, ngayChon, nhan, so, thanhThang, thangCua, the, thu, trong, veLich, vn,
} from '/assets/sx/sx/qlsx/chung.js';

export async function tai(q) {
  const th = thangCua(q);
  const ngay = ngayChon(q, th);
  const [thang, ct] = await Promise.all([
    goi('nhap_kho_thang', th),
    ngay ? goi('nhap_kho_ngay', { ngay }) : Promise.resolve(null),
  ]);
  return { th, ngay, thang, ct };
}

const soDvt = (v, dvt) => `${so(v, 2)}${dvt ? ` ${dvt}` : ''}`;

function vePhieu(p) {
  return `<details class="sx-q-nguoi-ct" data-phieu="${esc(p.name)}"${p.da_duyet ? '' : ' open'}><summary class="sx-vh-row">
    <div class="sx-vh-who"><div class="sx-vh-name">${esc(p.name)} ${p.da_duyet ? nhan('đã duyệt', 'ok') : nhan('nháp — chờ thủ kho', 'vang')}
      ${p.nguon ? nhan(p.nguon) : ''}</div>
      <div class="sx-vh-meta">${esc([p.nguoi_lap ? `lập: ${p.nguoi_lap}` : '', p.nguoi_duyet ? `duyệt: ${p.nguoi_duyet}` : '',
    p.ghi_chu].filter(Boolean).join(' · '))}</div></div>
    <span class="sx-q-phai">${esc(so(p.tong_dem, 2))}</span></summary>
    <table class="sx-table sx-q-bang"><thead><tr><th>Sản phẩm</th><th>Lập</th><th>Đếm</th><th>Lệch</th></tr></thead><tbody>
    ${p.dong.map((r) => `<tr><td>${esc(r.ten)}${r.hsd ? ` <span class="sx-vh-meta">· HSD ${esc(vn(r.hsd, true))}</span>` : ''}</td>
      <td>${esc(so(r.so_lap, 2))}</td><td>${esc(soDvt(r.so_dem, r.dvt))}</td>
      <td>${r.lech ? `<span class="sx-warn-text">${r.lech > 0 ? '+' : ''}${esc(so(r.lech, 2))}</span>` : ''}</td></tr>`).join('')}
    </tbody></table></details>`;
}

export function ve(hop, d, { doi }) {
  const { th, thang, ct } = d;
  const t = thang.tong;

  // Phiếu chờ duyệt — đứng đầu: hàng đã đóng xong mà chưa vào sổ kho là thứ phải thấy trước
  const cho = thang.cho_duyet || [];
  if (cho.length) {
    const k = el('div');
    k.innerHTML = the('Chờ thủ kho duyệt', `<div class="sx-vh-list" id="q-nk-cho">${cho.map((p) => `
      <a class="sx-vh-row sx-q-luong-dong" href="#/nhap-kho?ngay=${esc(p.ngay || '')}" data-phieu="${esc(p.name)}">
        <div class="sx-vh-who"><div class="sx-vh-name">${esc(p.name)}${p.nguon ? ` ${nhan(p.nguon)}` : ''}</div>
          <div class="sx-vh-meta">${esc([p.ngay ? `ngày ${vn(p.ngay, true)}` : '', `${so(p.so_dong)} dòng`,
    p.nguoi_lap ? `lập: ${p.nguoi_lap}` : ''].filter(Boolean).join(' · '))}</div></div>
        <span class="sx-q-phai">${esc(so(p.tong_dem, 2))}</span></a>`).join('')}</div>
      <div class="sx-muted">Phiếu nháp chưa vào kho. Duyệt là việc của thủ kho ở /sx → Nhập kho.</div>`,
    { phu: `${esc(so(cho.length))} phiếu`, lop: 'sx-q-the-can' });
    hop.appendChild(k.firstElementChild);
  }

  const chua = thang.chua_nhap;
  if (chua && chua.so_ma) {
    const k = el('div');
    k.innerHTML = the('Đã vào hộp, chưa nhập kho', `<details class="sx-q-gap"><summary class="sx-field-label">${
      esc(so(chua.so_ma))} mã · ${esc(so(chua.tong))} sp (${esc(vn(chua.tu_ngay))} – ${esc(vn(chua.den_ngay))})</summary>
      <div class="sx-vh-list" id="q-nk-chua">${chua.dong.map((r) => hang(r.ten, so(r.con))).join('')}</div></details>
      <div class="sx-muted">Số hộp QC đã chấm trừ số thủ kho đã nhận — cùng con số màn Nhập kho đang bày cho thủ kho.</div>`);
    hop.appendChild(k.firstElementChild);
  }

  const lich = el('section', 'sx-card sx-q-the sx-q-lich');
  lich.appendChild(thanhThang(th, (moi) => doi({ n: moi.nam, t: moi.thang, ngay: '' })));
  const dai = el('div');
  dai.innerHTML = daiSo([['Đã nhập cả tháng', so(t.so_dem, 2)], ['Phiếu đã duyệt', so(t.so_phieu)], ['Ngày có nhập', so(t.so_ngay)]]);
  lich.appendChild(dai.firstElementChild);
  lich.appendChild(veLich({
    nam: th.nam, thang: th.thang, ngay: thang.ngay, chon: d.ngay,
    giaTri: (x) => x.so_dem,
    lop: (x) => (x.nhap ? 'sx-q-o-vang' : ''),
    nhan: (x) => `đã nhập ${so(x.so_dem, 2)}, ${so(x.so_phieu)} phiếu đã duyệt${x.nhap ? `, ${so(x.nhap)} phiếu nháp` : ''}`,
    onChon: (k) => doi({ n: th.nam, t: th.thang, ngay: k }),
  }));
  lich.appendChild(el('div', 'sx-muted sx-lich-chu',
    'Số trong ô = số ĐÃ DUYỆT vào kho · chấm vàng = ngày còn phiếu nháp · bấm một ngày để xem từng phiếu.'));
  hop.appendChild(lich);

  const kn = el('div');
  if (!ct) {
    kn.innerHTML = the('Một ngày', trong('Bấm một ngày trên lịch để xem các phiếu nhập của ngày đó.'), { lop: 'sx-q-ngay-ct' });
  } else {
    kn.innerHTML = the(`${thu(ct.ngay)}, ${vn(ct.ngay, true)}`, !ct.phieu.length ? trong('Ngày này chưa có phiếu nhập kho.') : `
      ${daiSo([['Đã vào kho', so(ct.tong.so_dem, 2)], ['Phiếu đã duyệt', so(ct.tong.so_phieu)],
    ['Phiếu nháp', so(ct.tong.nhap), ct.tong.nhap ? 'sx-q-vang' : '']])}
      <div class="sx-field-label">Từng phiếu — bấm để xem dòng</div>
      <div class="sx-vh-list" id="q-nk-phieu">${ct.phieu.map(vePhieu).join('')}</div>
      ${ct.ma.length ? `<div class="sx-field-label">Đã vào kho theo mã hàng</div>
      <div class="sx-vh-list" id="q-nk-ma">${ct.ma.map((r) => hang(r.ten, soDvt(r.so_dem, r.dvt))).join('')}</div>` : ''}`,
    { lop: 'sx-q-ngay-ct' });
  }
  hop.appendChild(kn.firstElementChild);

  const kt = el('div');
  kt.innerHTML = the(`Cả tháng ${th.thang}/${th.nam} — đã vào kho theo mã`, !thang.ma.length ? trong('Tháng này chưa có phiếu nhập nào được duyệt.')
    : `<div class="sx-vh-list" id="q-nk-thang-ma">${thang.ma.map((r) => hang(r.ten, soDvt(r.so_dem, r.dvt), `${so(r.so_phieu)} phiếu`)).join('')}</div>`);
  hop.appendChild(kt.firstElementChild);
}
