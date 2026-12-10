// /qlsx — Nhập kho thành phẩm: phiếu đang chờ thủ kho duyệt, hàng vào hộp chưa nhập kho (xem theo khoảng thời gian —
// D256), lịch tháng (số đã duyệt), một ngày (từng phiếu, từng dòng: số lập / số đếm / lệch / HSD), luỹ kế tháng theo
// mã. Chỉ đọc.

import {
  congNgay, daiSo, dauThang, el, esc, goi, hang, homNay, laNgay, ngayChon, nhan, so, soNgay, thanhThang, thangCua, the,
  thu, trong, veLich, vn,
} from '/assets/sx/sx/qlsx/chung.js';

const KHOANG_TOI_DA = 366;      // khớp SO_NGAY_CHO_NHAP_TOI_DA ở sx/api/qlsx.py

/** Các khoảng bấm sẵn của mục "Đã vào hộp, chưa nhập kho". "Tháng này" đứng đầu = mặc định. */
function khoangSan() {
  const nay = homNay();
  const dauNay = dauThang(nay);
  const cuoiTruoc = congNgay(dauNay, -1);
  return [
    { ma: 'thang-nay', ten: 'Tháng này', tu: dauNay, den: nay },
    { ma: 'thang-truoc', ten: 'Tháng trước', tu: dauThang(cuoiTruoc), den: cuoiTruoc },
    { ma: '30-ngay', ten: '30 ngày', tu: congNgay(nay, -29), den: nay },
  ];
}

/** "01/12 – 09/12"; khoảng vắt qua năm khác / không phải năm nay thì kèm năm — "09/12/2025 – 09/12/2026". */
function chuKhoang(tu, den) {
  const kemNam = tu.slice(0, 4) !== den.slice(0, 4) || den.slice(0, 4) !== homNay().slice(0, 4);
  return `${vn(tu, kemNam)} – ${vn(den, kemNam)}`;
}

/** Lời báo khi khoảng tự chọn không dùng được ('' = dùng được). */
function loiKhoang(tu, den) {
  if (!laNgay(tu) || !laNgay(den)) return 'Chọn đủ ngày bắt đầu và ngày kết thúc.';
  if (tu > den) return 'Ngày bắt đầu phải trước hoặc trùng ngày kết thúc.';
  if (soNgay(tu, den) > KHOANG_TOI_DA) return `Chỉ xem được tối đa ${KHOANG_TOI_DA} ngày một lần.`;
  return '';
}

/** Khoảng đang xem từ địa chỉ: ?tu=&den= dùng được thì theo đó; thiếu / hỏng thì Tháng này (địa chỉ gõ tay sai không
 *  làm trắng màn). `rieng` = có khoảng riêng trên địa chỉ (gửi lên máy chủ); không thì để máy chủ tự lấy Tháng này. */
function khoangCua(q) {
  if (!loiKhoang(q.tu, q.den)) return { tu: q.tu, den: q.den, rieng: true };
  const [nay] = khoangSan();
  return { tu: nay.tu, den: nay.den, rieng: false };
}

export async function tai(q) {
  const th = thangCua(q);
  const ngay = ngayChon(q, th);
  const khoang = khoangCua(q);
  const [thang, ct] = await Promise.all([
    goi('nhap_kho_thang', khoang.rieng ? { ...th, tu: khoang.tu, den: khoang.den } : th),
    ngay ? goi('nhap_kho_ngay', { ngay }) : Promise.resolve(null),
  ]);
  return { th, ngay, thang, ct, khoang };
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

/** Thẻ "Đã vào hộp, chưa nhập kho": nút khoảng bấm sẵn + hai ô ngày tự chọn + danh sách mã còn kẹt. Luôn vẽ — kể
 *  cả khi không còn mã nào (vẫn phải đổi được khoảng). */
function theChuaNhap(chua, khoang, doi) {
  const san = khoangSan();
  // Không có khoảng riêng trên địa chỉ = Tháng này. Có thì nút nào trùng ngày thì sáng (trùng hai nút: nút đứng trước).
  const dang = khoang.rieng ? (san.find((k) => k.tu === khoang.tu && k.den === khoang.den) || {}).ma : 'thang-nay';
  const tu = chua ? chua.tu_ngay : khoang.tu;
  const den = chua ? chua.den_ngay : khoang.den;
  let than;
  if (!chua) {
    than = '<div class="sx-warn-text" id="q-nk-chua-loi">Chưa tính được mục này — bấm 🔄 Nạp dữ liệu để thử lại.</div>';
  } else if (!chua.so_ma) {
    than = `<div id="q-nk-chua-rong">${trong(`Không có mã nào vào hộp trong ${chuKhoang(tu, den)} mà chưa nhập kho.`)}</div>`;
  } else {
    than = `<details class="sx-q-gap"${chua.so_ma <= 10 ? ' open' : ''}><summary class="sx-field-label">${
      esc(so(chua.so_ma))} mã · ${esc(so(chua.tong))} sp (${esc(chuKhoang(tu, den))})</summary>
      <div class="sx-vh-list" id="q-nk-chua">${chua.dong.map((r) => hang(r.ten, so(r.con))).join('')}</div></details>`;
  }
  const k = el('div');
  k.innerHTML = the('Đã vào hộp, chưa nhập kho', `
    <div class="sx-q-chon sx-q-khoang" id="q-nk-khoang" role="group" aria-label="Khoảng thời gian">${san.map((x) => `
      <button type="button" class="sx-q-chon-nut${x.ma === dang ? ' sx-q-chon-dang' : ''}" data-khoang="${x.ma}"
        aria-pressed="${x.ma === dang ? 'true' : 'false'}">${esc(x.ten)}</button>`).join('')}</div>
    <div class="sx-q-khoang-ngay">
      <label class="sx-field-label" for="q-nk-tu">Từ ngày</label><label class="sx-field-label" for="q-nk-den">Đến ngày</label>
      <input type="date" class="sx-textarea" id="q-nk-tu" value="${esc(tu)}" max="${esc(homNay())}">
      <input type="date" class="sx-textarea" id="q-nk-den" value="${esc(den)}" max="${esc(homNay())}">
    </div>
    <div class="sx-warn-text" id="q-nk-khoang-loi" role="alert" hidden></div>
    ${than}
    <div class="sx-muted">Hộp QC chấm trong khoảng này trừ số thủ kho đã nhận từ đầu khoảng tới nay. Bấm «30 ngày» để ra
      đúng con số màn Nhập kho đang bày cho thủ kho.</div>`);
  const the_ = k.firstElementChild;
  the_.id = 'q-nk-the-chua';
  the_.querySelectorAll('[data-khoang]').forEach((b) => b.addEventListener('click', () => {
    const x = san.find((s) => s.ma === b.dataset.khoang);
    if (x.ma === dang) return;
    // "Tháng này" = bỏ khoảng riêng khỏi địa chỉ (mặc định tự trôi theo ngày); nút khác ghi ngày cụ thể.
    doi(x.ma === 'thang-nay' ? { tu: '', den: '' } : { tu: x.tu, den: x.den });
  }));
  const oTu = the_.querySelector('#q-nk-tu');
  const oDen = the_.querySelector('#q-nk-den');
  const bao = the_.querySelector('#q-nk-khoang-loi');
  const doiNgay = () => {
    const loi = loiKhoang(oTu.value, oDen.value);
    bao.textContent = loi;
    bao.hidden = !loi;
    if (!loi && (oTu.value !== tu || oDen.value !== den)) doi({ tu: oTu.value, den: oDen.value });
  };
  oTu.addEventListener('change', doiNgay);
  oDen.addEventListener('change', doiNgay);
  return the_;
}

export function ve(hop, d, { doi }) {
  const { th, thang, ct, khoang } = d;
  const t = thang.tong;
  // Lối sang một ngày khác giữ nguyên khoảng "chưa nhập kho" đang xem
  const duoiKhoang = khoang.rieng ? `&tu=${encodeURIComponent(khoang.tu)}&den=${encodeURIComponent(khoang.den)}` : '';

  // Phiếu chờ duyệt — đứng đầu: hàng đã đóng xong mà chưa vào sổ kho là thứ phải thấy trước
  const cho = thang.cho_duyet || [];
  if (cho.length) {
    const k = el('div');
    k.innerHTML = the('Chờ thủ kho duyệt', `<div class="sx-vh-list" id="q-nk-cho">${cho.map((p) => `
      <a class="sx-vh-row sx-q-luong-dong" href="#/nhap-kho?ngay=${esc(p.ngay || '')}${esc(duoiKhoang)}" data-phieu="${esc(p.name)}">
        <div class="sx-vh-who"><div class="sx-vh-name">${esc(p.name)}${p.nguon ? ` ${nhan(p.nguon)}` : ''}</div>
          <div class="sx-vh-meta">${esc([p.ngay ? `ngày ${vn(p.ngay, true)}` : '', `${so(p.so_dong)} dòng`,
    p.nguoi_lap ? `lập: ${p.nguoi_lap}` : ''].filter(Boolean).join(' · '))}</div></div>
        <span class="sx-q-phai">${esc(so(p.tong_dem, 2))}</span></a>`).join('')}</div>
      <div class="sx-muted">Phiếu nháp chưa vào kho. Duyệt là việc của thủ kho ở /sx → Nhập kho.</div>`,
    { phu: `${esc(so(cho.length))} phiếu`, lop: 'sx-q-the-can' });
    hop.appendChild(k.firstElementChild);
  }

  hop.appendChild(theChuaNhap(thang.chua_nhap, khoang, doi));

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
