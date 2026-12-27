// Card Vào hộp — grid CN → picker LOẠI CÔNG VIỆC (search + gần đây, kèm đơn giá)
// → numpad số lượng → auto-save. Loại nào có ≥2 SKU thì hỏi thêm 1 bước chọn SKU
// (cần cho lệnh SX tầng 3); 1 SKU tự gán; 0 SKU chỉ tính lương khoán (D23).
// Đơn giá luôn do server tính lại từ Activity Type.

import { esc, el } from '/assets/sx/sx/lib/dom.js';
import { formatNumber, nhanNgay } from '/assets/sx/sx/lib/format.js';
import { toast, toastErr } from '/assets/sx/sx/components/toast.js';
import { openModal } from '/assets/sx/sx/components/modal.js';
import { openNumpad } from '/assets/sx/sx/components/numpad.js';
import { moQuet } from '/assets/sx/sx/components/quet.js';

// Dòng CÔNG NHẬT (D101): hộp do bộ phận công nhật đóng. Chấm cùng một cách như
// một người (chọn mã → số hộp) để vào hộp là số đếm ĐẦY ĐỦ của xưởng — và là trần
// nhập kho — nhưng server không tính khoán, không chấm ăn. Mã giả này chỉ sống ở
// màn hình + ranh giới API (sx/api/portal.py); trong DB là cờ cong_nhat.
const CONG_NHAT = 'CONG_NHAT';
const NV_CONG_NHAT = { name: CONG_NHAT, employee_name: 'Công nhật' };
// Dòng CÔNG KHOÁN CHUNG (D203): hộp kho đã nhận mà không rõ ai đóng, ghi từ thẻ Sổ nợ vào
// hộp ("Ghi cho công khoán"). Tính khoán theo đơn giá nhưng không gắn người — tổ tự chia.
// Ở đây chỉ hiện / sửa số / xoá; không chấm thêm (không có nút +), không chấm ăn.
const KHOAN_CHUNG = 'KHOAN_CHUNG';
const KHONG_NGUOI = [CONG_NHAT, KHOAN_CHUNG];
// Các mức làm theo giờ (D225, D233: 33.000 và 30.000) — khoá số giờ + khoá đơn giá, khớp MUC_GIO của bảng vào hộp.
// Đơn giá một dòng giờ = giá server đã chốt lúc ghi (an_ca[kg]); chưa ghi thì giá hiện hành ở SX Settings (boot[kg]).
const MUC_GIO = [{ k: 'so_gio', kg: 'don_gia_gio' }, { k: 'so_gio_2', kg: 'don_gia_gio_2' }];

export async function render({ container, boot, call, ensureNgay }) {
  container.className = 'sx-card';
  const ngay = boot.ngay_sx;
  const daChot = ngay && (ngay.docstatus === 1 || ngay.chot_vaohop);  // nửa Vào hộp (D55)
  const rows = ((boot.bang_vao_hop || {}).dong || []).map((r) => ({ ...r }));
  // D113: mỗi QC chỉ thấy dòng MÌNH ghi (quản lý thấy hết). `biet` = mã dòng máy đã
  // nhận từ server — server chỉ xoá dòng nằm trong đây, nên hai QC ghi cùng lúc
  // không xoá mất dòng của nhau.
  let biet = rows.map((r) => r.name).filter(Boolean);
  const thayHet = !!(boot.bang_vao_hop ? boot.bang_vao_hop.xem_het : boot.is_quan_ly);
  const itemsTp = boot.items_tp || [];
  // D68: ghi thẳng theo MÃ HÀNG, không còn Activity Type. Cùng một mã làm tay hay
  // có máy hỗ trợ thì đơn giá khác nhau, nên cách làm là một chiều riêng.
  const danhMuc = boot.danh_muc_khoan || [];
  const spGanDay = boot.sp_gan_day || [];
  const tenSPKhoan = (code) => (danhMuc.find((d) => d.item === code) || {}).ten || code;
  const nhanVien = boot.nhan_vien || [];
  // Chấm theo người: ăn ca / ăn đêm (D30), làm theo giờ (D225, D233 hai mức) —
  // {nhan_vien: {an_ca, an_dem, so_gio, so_gio_2, don_gia_gio, don_gia_gio_2}}
  const anCa = {};
  (((boot.bang_vao_hop || {}).an_ca) || []).forEach((r) => { anCa[r.nhan_vien] = theoNguoiMoi(r); });
  // Ảnh chụp ăn ca lần lưu cuối — chỉ gửi người VỪA ĐỔI, để hai QC chấm ăn cho hai
  // nhóm người khác nhau không đè lên nhau.
  let anCaGoc = JSON.parse(JSON.stringify(anCa));
  // Tên ngắn (chỉ tên gọi; trùng thì server đã thêm họ / viết tắt đệm)
  const tenNgan = {};
  nhanVien.forEach((nv) => { tenNgan[nv.name] = nv.ten_hien_thi || nv.employee_name || nv.name; });
  tenNgan[CONG_NHAT] = '★ Công nhật';
  tenNgan[KHOAN_CHUNG] = '★ Công khoán chung';

  // Bố cục theo bản thiết kế "Xưởng SX - App (1a)" (D40):
  //   [tổng sản lượng hôm nay]              [đã nhập N/43]
  //   [dải SKU: mỗi loại một ô, cuộn ngang]
  //   HAY NHẬP — BẤM TÊN ĐỂ CHẤM
  //   [ô tìm 43 công nhân | ⌗ QUÉT THẺ]   ← D73: quét đứng TRƯỚC lưới tên
  //   [hàng công nhân: tên + ăn ca bên trái · số hộp bên phải]
  //   [Xem hết 43 công nhân] → hiện nốt người còn lại
  //   BẢN GHI HÔM NAY  [tên · loại | SL | ✎ | ✕] … [Tổng]
  //   [Copy sản lượng gửi nhóm]
  container.innerHTML = `
    <div class="sx-vh-top">
      <div>
        <div class="sx-field-label">Vào hộp hôm nay</div>
        <div class="sx-vh-tong"><span id="sx-vh-tonghop">0</span> <i>sp</i></div>
        <div class="sx-vh-tien" id="sx-vh-tongtien"></div>
      </div>
      <div class="sx-vh-done">
        <div class="sx-field-label">Đã nhập</div>
        <div class="sx-vh-done-so"><span id="sx-vh-donecount">0</span><i>/${nhanVien.length}</i></div>
      </div>
    </div>
    ${boot.canh_bao_nhan_vien ? `<div class="sx-warn-text">⚠ ${esc(boot.canh_bao_nhan_vien)}</div>` : ''}
    ${daChot ? '<div class="sx-muted">Đã chốt — chỉ xem. Muốn sửa: bấm HUỶ CHỐT NGÀY bên thẻ Chốt ngày.</div>' : ''}
    ${thayHet ? '' : '<div class="sx-muted">Bạn đang thấy phần <b>mình ghi</b>. QC khác ghi riêng phần của họ; tổng cả ngày xem ở màn Quản lý.</div>'}
    <div class="sx-vh-strip" id="sx-vh-strip"></div>
    ${daChot ? '' : `
      <div class="sx-field-label" id="sx-vh-nhan">Chấm hộp cho công nhân</div>
      <div class="sx-vh-timhang">
        <div class="sx-vh-tim-wrap">
          <span class="sx-vh-tim-icon" aria-hidden="true">⌕</span>
          <input class="sx-textarea sx-vh-search" id="sx-vh-tim" type="search"
                 aria-label="Tìm công nhân" placeholder="Tìm ${nhanVien.length} công nhân">
        </div>
        <button type="button" class="sx-btn sx-quet-nut" id="sx-vh-quet"
          >⌗ QUÉT THẺ</button>
      </div>
      <button type="button" class="sx-btn sx-vh-congnhat" id="sx-vh-congnhat"
        >★ Chấm hộp CÔNG NHẬT <span>không tính khoán</span></button>
      <div id="sx-vh-nv"></div>
      <div class="sx-vh-hang2" id="sx-vh-ds-nut" hidden>
        <button type="button" class="sx-vh-xemhet" id="sx-vh-xemhet"
          >Xem hết ${nhanVien.length} công nhân</button>
        <button type="button" class="sx-btn sx-quet-nut" id="sx-vh-dong">✕ ĐÓNG</button>
      </div>
    `}
    <div class="sx-field-label">Bản ghi hôm nay</div>
    <div class="sx-vh-list" id="sx-vh-rows"></div>
    <div class="sx-vh-footer" id="sx-vh-footer"></div>
    <div class="sx-vh-footer" id="sx-vh-an"></div>
    <div class="sx-vh-actions">
      <button type="button" class="sx-btn" id="sx-vh-copy">Copy sản lượng gửi nhóm</button>
      <button type="button" class="sx-btn" id="sx-vh-copydoi">Copy thay đổi</button>
      <button type="button" class="sx-btn" id="sx-vh-lichsu">Lịch sử sửa</button>
      <button type="button" class="sx-btn" id="sx-vh-inthe">In thẻ quét</button>
    </div>
    <div class="sx-muted sx-vh-copy-tt" id="sx-vh-copy-tt" hidden></div>
  `;
  let timKiem = '';
  let xemHet = false;
  // Lưới 45 cái tên KHÔNG bày sẵn: nó đẩy bảng ghi hôm nay xuống dưới màn, mà phần
  // lớn thời gian QC quét thẻ hoặc gõ tìm chứ không dò mắt qua lưới. Bấm vào ô tìm
  // mới xổ ra.
  let moDS = false;
  const tbody = container.querySelector('#sx-vh-rows');
  const footer = container.querySelector('#sx-vh-footer');
  const anBox = container.querySelector('#sx-vh-an');

  const tenSP = (code) => {
    const it = itemsTp.find((x) => x.name === code);
    return it ? (it.item_name || it.name) : code;
  };
  const tenNV = (r) => tenNgan[r.nhan_vien] || r.ten_nhan_vien || r.nhan_vien;

  // Gộp các dòng CÙNG công nhân lại (server đã sắp, client sắp lại cho chắc)
  function theoNguoi() {
    const nhom = new Map();
    rows.forEach((r, i) => {
      if (!nhom.has(r.nhan_vien)) nhom.set(r.nhan_vien, { ten: tenNV(r), dong: [] });
      nhom.get(r.nhan_vien).dong.push({ ...r, _i: i });
    });
    // D225: làm theo giờ — mỗi người MỘT dòng giả cho mỗi mức (D233) có giờ: số giờ của cả ngày ở mức đó, sửa / xoá
    // theo người + mức, không theo dòng hộp.
    Object.entries(anCa).forEach(([nv, v]) => {
      if (KHONG_NGUOI.includes(nv)) return;
      MUC_GIO.forEach((m) => {
        const h = Number(v[m.k]) || 0;
        if (h <= 0) return;
        if (!nhom.has(nv)) nhom.set(nv, { ten: tenNgan[nv] || nv, dong: [] });
        nhom.get(nv).dong.push({ nhan_vien: nv, _gio: h, _muc: m.k, _gia: giaGio(v, m) });
      });
    });
    // Công khoán chung rồi công nhật xuống cuối — bảng đọc theo người, hai dòng này không phải người.
    const hang = (k) => ({ [KHOAN_CHUNG]: 1, [CONG_NHAT]: 2 }[k] || 0);
    return [...nhom.entries()]
      .sort(([ka, a], [kb, b]) => (hang(ka) - hang(kb)) || a.ten.localeCompare(b.ten, 'vi'))
      .map(([, g]) => g);
  }

  // Đơn giá / giờ của một mức cho một người: giá đã chốt trên bảng, chưa có thì giá hiện hành (D233)
  function giaGio(v, m) { return Number((v || {})[m.kg]) || Number(boot[m.kg]) || 0; }
  // Tổng giờ mọi mức của một người
  const gioNguoi = (v) => MUC_GIO.reduce((a, m) => a + (Number((v || {})[m.k]) || 0), 0);

  // Lưới chưa/đã nhập đổi theo dữ liệu -> vẽ lại CÙNG LÚC với bảng, không để lệch
  function paint() { veBang(); veNV(); veCopy(); }

  function veBang() {
    // Danh sách bản ghi: TÊN + loại bên trái, SỐ bên phải, rồi ✎ và ✕.
    // Bảng 3 cột trên tablet dọc bị bóp chữ; danh sách đọc lướt được theo chiều dọc.
    let html = '';
    theoNguoi().forEach((g) => {
      g.dong.forEach((r) => {
        if (r._gio) {
          html += `<div class="sx-vh-row sx-vh-row-gio">
            <div class="sx-vh-who">
              <div class="sx-vh-name">${esc(g.ten)}</div>
              <div class="sx-vh-meta">⏱ Làm theo giờ${r._gia ? ` · ${esc(formatNumber(r._gia))} đ/giờ` : ''}</div>
            </div>
            <button type="button" class="sx-vh-sl sx-vh-gio-sl" data-gio="${esc(r.nhan_vien)}" data-muc="${r._muc}"${
  daChot ? ' disabled' : ''}>${esc(formatNumber(r._gio, 2))} giờ</button>
            ${daChot ? '' : `
            <button type="button" class="sx-vh-them" data-nv="${esc(r.nhan_vien)}"
              aria-label="Ghi thêm cho ${esc(g.ten)}" title="Ghi thêm loại khác">+</button>
            <button type="button" class="sx-vh-del sx-vh-gio-del" data-gio="${esc(r.nhan_vien)}" data-muc="${r._muc}"
              aria-label="Bỏ giờ làm của ${esc(g.ten)}">✕</button>`}
          </div>`;
          return;
        }
        const cn = r.nhan_vien === CONG_NHAT;
        const kc = r.nhan_vien === KHOAN_CHUNG;
        html += `<div class="sx-vh-row${cn ? ' sx-vh-row-cn' : ''}${kc ? ' sx-vh-row-kc' : ''}">
          <div class="sx-vh-who">
            <div class="sx-vh-name">${esc(g.ten)}</div>
            <div class="sx-vh-meta">${esc(tenSPKhoan(r.san_pham) || '—')}${
              r.cach_lam ? ` · ${esc(r.cach_lam)}` : ''}${cn ? ' · không tính khoán' : ''}${
              kc ? ' · tính khoán, tổ tự chia' : ''}${
              thayHet && r.nguoi_ghi ? ` · ghi: ${esc(String(r.nguoi_ghi).split('@')[0])}` : ''}</div>
          </div>
          <button type="button" class="sx-vh-sl" data-i="${r._i}"${daChot ? ' disabled' : ''}
            >${esc(formatNumber(r.so_hop))}</button>
          ${daChot ? '' : `${kc ? '<span class="sx-vh-trong" aria-hidden="true"></span>' : `
            <button type="button" class="sx-vh-them" data-nv="${esc(r.nhan_vien)}"
              aria-label="Ghi thêm sản phẩm cho ${esc(g.ten)}" title="Ghi thêm loại khác">+</button>`}
            <button type="button" class="sx-vh-del" data-i="${r._i}"
              aria-label="Xoá dòng ${esc(g.ten)}">✕</button>`}
        </div>`;
      });
    });
    tbody.innerHTML = html || '<div class="sx-muted">Chưa có bản ghi nào.</div>';

    const tongHop = rows.reduce((a, r) => a + (Number(r.so_hop) || 0), 0);
    const tongTien = rows.reduce((a, r) => a + (Number(r.thanh_tien) || 0), 0);
    const coGio = Object.keys(anCa).filter((n) => gioNguoi(anCa[n]) > 0 && !KHONG_NGUOI.includes(n));
    const tongGio = coGio.reduce((a, n) => a + gioNguoi(anCa[n]), 0);
    // D233: giờ theo đơn giá — màn ghi công ghi RÕ mỗi mức (chỉ tin gửi nhóm mới gộp)
    const theoGia = new Map();
    coGio.forEach((n) => MUC_GIO.forEach((m) => {
      const h = Number(anCa[n][m.k]) || 0;
      if (h > 0) theoGia.set(giaGio(anCa[n], m), (theoGia.get(giaGio(anCa[n], m)) || 0) + h);
    }));
    const ctGio = [...theoGia.entries()].sort((a, b) => b[0] - a[0])
      .map(([gia, h]) => `${formatNumber(h, 2)} giờ × ${formatNumber(gia)} đ`).join(', ');
    const soNguoi = new Set([...rows.map((r) => r.nhan_vien), ...coGio]
      .filter((n) => !KHONG_NGUOI.includes(n))).size;
    const hopCN = rows.filter((r) => r.nhan_vien === CONG_NHAT)
      .reduce((a, r) => a + (Number(r.so_hop) || 0), 0);
    const hopKC = rows.filter((r) => r.nhan_vien === KHOAN_CHUNG)
      .reduce((a, r) => a + (Number(r.so_hop) || 0), 0);
    container.querySelector('#sx-vh-tonghop').textContent = formatNumber(tongHop);
    // Không hiện tiền ở màn nhập (D43) — giữ ô rỗng để bố cục không nhảy
    container.querySelector('#sx-vh-tongtien').textContent = '';
    container.querySelector('#sx-vh-donecount').textContent = soNguoi;
    footer.innerHTML = `<span class="sx-field-label">Tổng</span>
      <span>${formatNumber(tongHop)} sp${hopCN || hopKC
        ? ` <span class="sx-muted">(${[hopKC ? `công khoán chung ${formatNumber(hopKC)}` : '',
          hopCN ? `công nhật ${formatNumber(hopCN)}` : ''].filter(Boolean).join(' · ')})</span>` : ''}${
        tongGio ? ` <span class="sx-muted">· làm theo giờ ${formatNumber(tongGio, 2)} giờ (${coGio.length} người: ${
          ctGio})</span>` : ''}</span>`;

    // Dải SKU: mỗi loại công việc một ô, cuộn ngang — nhìn ra ngay hôm nay chạy loại gì
    const theoAct = {};
    rows.forEach((r) => {
      const k = r.san_pham || '—';
      theoAct[k] = (theoAct[k] || 0) + (Number(r.so_hop) || 0);
    });
    const strip = container.querySelector('#sx-vh-strip');
    const dsAct = Object.entries(theoAct).sort((a, b) => b[1] - a[1]);
    strip.innerHTML = dsAct.length
      ? dsAct.map(([k, v]) => `<div class="sx-vh-sku">
          <div class="sx-field-label">${esc(tenSPKhoan(k))}</div>
          <div class="sx-vh-sku-so">${formatNumber(v)}</div></div>`).join('')
      : '';
    strip.style.display = dsAct.length ? '' : 'none';

    const suatCa = Object.values(anCa).reduce((a, x) => a + (Number(x.an_ca) || 0), 0);
    const suatDem = Object.values(anCa).reduce((a, x) => a + (Number(x.an_dem) || 0), 0);
    anBox.innerHTML = (suatCa || suatDem)
      ? `<span class="sx-field-label">Suất ăn</span> <span>ca ${suatCa} · đêm ${suatDem}</span>`
      : '<span class="sx-muted">Chưa chấm ăn ca / ăn đêm.</span>';

    if (!daChot) {
      tbody.querySelectorAll('.sx-vh-del[data-i]').forEach((btn) => {
        btn.addEventListener('click', () => xoaDong(rows[Number(btn.dataset.i)]));
      });
      tbody.querySelectorAll('.sx-vh-sl[data-i]').forEach((btn) => {
        btn.addEventListener('click', () => suaSoLuong(Number(btn.dataset.i)));
      });
      const nvCua = (ma) => nhanVien.find((x) => x.name === ma) || { name: ma };
      tbody.querySelectorAll('.sx-vh-gio-sl').forEach((btn) => {
        const nv = nvCua(btn.dataset.gio);
        btn.addEventListener('click',
          () => nhapGio(nv, tenNgan[nv.name] || nv.name, anCa, save, boot, null, btn.dataset.muc));
      });
      tbody.querySelectorAll('.sx-vh-gio-del').forEach((btn) => {
        btn.addEventListener('click', () => boGio(btn.dataset.gio, btn.dataset.muc));
      });
      tbody.querySelectorAll('.sx-vh-them').forEach((btn) => {
        const nv = btn.dataset.nv === CONG_NHAT ? NV_CONG_NHAT
          : (nhanVien.find((x) => x.name === btn.dataset.nv) || { name: btn.dataset.nv });
        btn.addEventListener('click',
          () => themDong(nv, danhMuc, spGanDay, rows, save, tenNgan, anCa, boot));
      });
    }
  }

  // D266: ✕ không xoá ngay — hỏi lại một bước, nói rõ của AI, mã gì, bao nhiêu.
  function xoaDong(r) {
    if (!r) return;
    hoiXoa({
      ten: tenNV(r),
      dong: `${tenSPKhoan(r.san_pham) || '—'}${r.cach_lam ? ` · ${r.cach_lam}` : ''}`,
      so: `${formatNumber(r.so_hop)} sp`,
      onXoa: async () => {
        // Tìm lại dòng lúc bấm XOÁ: một lần lưu chạy dở vừa về là bảng đã thay hết, số thứ tự cũ trỏ sang dòng khác.
        const i = rows.findIndex((x) => x === r || (r.name && x.name === r.name));
        if (i < 0) { toastErr('Bảng vừa thay đổi — xem lại rồi bấm ✕ lần nữa.'); return; }
        rows.splice(i, 1);
        await save();
      },
    });
  }

  function boGio(ma, muc) {
    const v = anCa[ma];
    const m = MUC_GIO.find((x) => x.k === muc);
    if (!v || !m) return;
    const gia = giaGio(v, m);
    hoiXoa({
      ten: tenNgan[ma] || ma,
      dong: `Làm theo giờ${gia ? ` · ${formatNumber(gia)} đ/giờ` : ''}`,
      so: `${formatNumber(v[muc], 2)} giờ`,
      onXoa: async () => {
        if (anCa[ma]) anCa[ma][muc] = 0;
        await save();
      },
    });
  }

  // Sửa số lượng tại chỗ — chỉ khi chưa chốt (chốt rồi phải huỷ chốt mới sửa được)
  function suaSoLuong(i) {
    const r = rows[i];
    if (!r) return;
    openNumpad({
      // Kicker = việc đang làm, title = NGƯỜI. Bị ngắt quãng rồi quay lại vẫn biết
      // mình đang chấm cho ai (D39).
      kicker: `Sửa · ${tenSPKhoan(r.san_pham) || ''}`,
      title: tenNV(r),
      unitLabel: 'Số lượng',
      titleActions: KHONG_NGUOI.includes(r.nhan_vien) ? null : nutAnCa({ name: r.nhan_vien }, anCa, save),
      initial: r.so_hop,
      onOk: async (v) => {
        const sl = Math.round(v);
        if (sl <= 0) { toastErr('Số lượng phải > 0. Muốn xoá thì bấm ✕.'); return; }
        rows[i].so_hop = sl;
        await save();
      },
    });
  }

  if (!daChot) {
  }

  // QR vẽ NGAY TRÊN MÁY (D63): server chỉ trả danh sách tên + mã. Nạp bộ sinh QR
  // trễ để ai không in thẻ thì không phải tải nó.
  container.querySelector('#sx-vh-inthe').addEventListener('click', async (e) => {
    e.currentTarget.disabled = true;
    try {
      const ds = await call('sx.api.the.danh_sach_the');
      if (!ds || !ds.length) { toastErr('Chưa có công nhân nào để in thẻ.'); }
      else {
        const { moTrangInThe } = await import('/assets/sx/sx/lib/inthe.js');
        if (!moTrangInThe(ds)) {
          toastErr('Trình duyệt chặn cửa sổ mới — cho phép pop-up rồi thử lại.');
        }
      }
    } catch (err) { toastErr(err.message); }
    e.target.disabled = false;
  });

  // Tin gửi nhóm của ngày đang xem. D242: lần copy cuối (bản đã copy, từng người một khối) nhớ trên MÁY này theo
  // người dùng + ngày — "Copy thay đổi" chỉ chép khối của người đổi từ lần đó.
  const ngayTin = (boot.ngay_sx && boot.ngay_sx.ngay) || boot.ngay_xem;
  const khoaGui = `${boot.user || ''}|${ngayTin || ''}`;
  const tenHang = (code) => { const k = tenSPKhoan(code); return k && k !== code ? k : tenSP(code); };
  const tenNguoi = (ma) => tenNgan[ma] || ma;
  const khoiHienTai = () => khoiSanLuong(theoNguoi(), ngayTin, tenHang, anCa, tenNguoi);   // D231: kèm ăn
  const nhoDaCopy = (k, kieu) => {
    ghiDaGui(khoaGui, anhChup(k));
    veCopy();
    // D267: mốc "đã gửi nhóm" nằm ở máy chủ — lịch sử biết sửa nào là SAU khi gửi, xem ở máy nào cũng thấy.
    call('sx.api.lichsughop.da_gui', { ngay: ngayTin, kieu })
      .catch((e) => toastErr(`Đã copy, nhưng chưa ghi được mốc gửi vào lịch sử: ${e.message}`));
  };

  container.querySelector('#sx-vh-copy').addEventListener('click', () => {
    if (!coGiDeCopy(theoNguoi(), anCa)) {
      toastErr('Chưa có sản lượng hay suất ăn nào của công nhân để copy.'); return;
    }
    const k = khoiHienTai();
    chepVaoClipboard(vanBanTuKhoi(k), () => nhoDaCopy(k, 'ca_ngay'));
  });

  container.querySelector('#sx-vh-copydoi').addEventListener('click', () => {
    const dg = docDaGui(khoaGui);
    if (!dg) {
      toastErr(`Máy này chưa copy tin ngày ${nhanNgayTin(ngayTin)} — bấm "Copy sản lượng gửi nhóm" trước.`); return;
    }
    const k = khoiHienTai();
    const vb = vanBanThayDoi(dg, k);
    if (!vb) { toast(`Chưa có gì thay đổi so với lần copy ${lucCopy(dg.luc)}.`); return; }
    chepVaoClipboard(vb, () => nhoDaCopy(k, 'thay_doi'), 'Đã copy phần thay đổi');
  });

  // D267: lịch sử sửa của ngày đang xem — xem được cả ngày đã chốt.
  container.querySelector('#sx-vh-lichsu').addEventListener('click', async (e) => {
    const nut = e.currentTarget;
    nut.disabled = true;
    try {
      const { moLichSu } = await import('/assets/sx/sx/components/lichsughop.js');
      await moLichSu({ call, ngay: ngayTin, tenNguoi: (ma) => tenNgan[ma], tenHang });
    } catch (err) { toastErr(err.message); }
    nut.disabled = false;
  });

  // Dòng dưới hai nút copy: lần copy cuối trên máy này + ai đổi từ đó; nút "Copy thay đổi" kèm số người đổi.
  function veCopy() {
    const tt = container.querySelector('#sx-vh-copy-tt');
    const nut = container.querySelector('#sx-vh-copydoi');
    const dg = docDaGui(khoaGui);
    if (!dg) { tt.hidden = true; nut.textContent = 'Copy thay đổi'; return; }
    const t = thayDoi(dg, khoiHienTai());
    const ten = [...t.doi, ...t.bo].map((x) => String(x.ten)).sort((a, b) => a.localeCompare(b, 'vi'));
    nut.textContent = ten.length ? `Copy thay đổi (${ten.length})` : 'Copy thay đổi';
    tt.hidden = false;
    tt.textContent = `Đã copy ${lucCopy(dg.luc)} — ${ten.length
      ? `đổi từ đó: ${ten.length > 5 ? `${ten.slice(0, 5).join(', ')}… (${ten.length} người)` : ten.join(', ')}`
      : 'chưa có gì thay đổi'}.`;
  }

  async function save() {
    try {
      const ng = await ensureNgay();
      // Chỉ gửi người VỪA ĐỔI, và trong đó chỉ khoá vừa đổi (D225): QC khác vừa ghi giờ / chấm ăn cho cùng người
      // thì phần họ ghi không bị máy này đè bằng số cũ.
      const doiAn = Object.entries(anCa)
        .map(([nv, v]) => {
          const g = anCaGoc[nv] || {};
          const d = { nhan_vien: nv };
          ['an_ca', 'an_dem', ...MUC_GIO.map((m) => m.k)].forEach((k) => {
            if ((Number(v[k]) || 0) !== (Number(g[k]) || 0)) d[k] = Number(v[k]) || 0;
          });
          return d;
        })
        .filter((d) => Object.keys(d).length > 1);
      const r = await call('sx.api.portal.luu_bang_vao_hop', {
        ngay_sx: ng.name,
        rows: JSON.stringify(rows.map((x) => ({
          name: x.name || null, nhan_vien: x.nhan_vien, cach_lam: x.cach_lam,
          san_pham: x.san_pham, so_hop: x.so_hop,
        }))),
        biet: JSON.stringify(biet),
        an_ca: JSON.stringify(doiAn),
      });
      if (r && r._hang_cho) { paint(); toast('Mất mạng — đã lưu trên máy, sẽ gửi khi có mạng.'); return; }
      rows.length = 0;
      (r && r.dong ? r.dong : []).forEach((x) => rows.push(x));
      biet = rows.map((x) => x.name).filter(Boolean);
      Object.keys(anCa).forEach((k) => delete anCa[k]);
      ((r && r.an_ca) || []).forEach((x) => { anCa[x.nhan_vien] = theoNguoiMoi(x); });
      anCaGoc = JSON.parse(JSON.stringify(anCa));
      // Chấm xong một người là xong việc với lưới tên — thu lại để bảng ghi hôm nay
      // trở về đúng tầm mắt, khỏi phải cuộn qua 45 cái tên.
      dongDS();
      paint();
      toast('Đã lưu.');
    } catch (e) {
      toastErr(e.message);
      paint();
    }
  }

  // Lưới công nhân: TÁCH "chưa nhập" khỏi "đã nhập".
  //
  // QC#2 đi dọc chuyền hỏi từng người; câu hỏi duy nhất trong đầu là "còn ai chưa
  // hỏi?". Trước đây 30 chip dàn đều nhau, đã hỏi hay chưa nhìn không ra — phải dò
  // xuống bảng dưới rồi ngược lên. Giờ nhóm CHƯA NHẬP nằm trên, ô to; nhóm đã nhập
  // tụt xuống, nhỏ và mờ, kèm số hộp đã ghi để đối chiếu nhanh.
  function veNV() {
    if (daChot) return;
    const nvGrid = container.querySelector('#sx-vh-nv');
    if (!nvGrid) return;
    const nutDS = container.querySelector('#sx-vh-ds-nut');
    const nhan = container.querySelector('#sx-vh-nhan');
    if (nutDS) nutDS.hidden = !moDS;
    if (nhan) {
      nhan.textContent = moDS ? 'Bấm tên để chấm' : 'Chấm hộp cho công nhân';
    }
    if (!moDS) {
      nvGrid.innerHTML = '';
      return;
    }
    if (!nhanVien.length) {
      nvGrid.innerHTML = '<div class="sx-muted">Chưa có công nhân công khoán nào '
        + '(kiểm tra nhóm trong SX Settings).</div>';
      return;
    }
    const daNhap = {};
    const soLoai = {};
    rows.forEach((r) => {
      daNhap[r.nhan_vien] = (daNhap[r.nhan_vien] || 0) + (Number(r.so_hop) || 0);
      (soLoai[r.nhan_vien] = soLoai[r.nhan_vien] || new Set()).add(r.san_pham);
    });
    const gioCua = (ma) => gioNguoi(anCa[ma]);     // D225 / D233: tổng giờ mọi mức
    const xong = (ma) => !!(daNhap[ma] || gioCua(ma));

    // Chưa nhập lên trước: câu hỏi duy nhất trong đầu QC khi đi dọc chuyền là
    // "còn ai chưa hỏi". Không tìm gì thì chỉ hiện người chưa nhập + người đã nhập.
    const loc = timKiem.trim().toLowerCase();
    const khop = (nv) => !loc
      || (tenNgan[nv.name] || '').toLowerCase().includes(loc)
      || (nv.employee_name || '').toLowerCase().includes(loc);
    const sapXep = nhanVien.filter(khop)
      .sort((a, b) => (xong(a.name) ? 1 : 0) - (xong(b.name) ? 1 : 0));
    // Mặc định chỉ 8 người "hay nhập" — 43 thẻ đổ ra màn hình thì không ai đọc.
    // Gõ tìm hoặc bấm "Xem hết" thì hiện toàn bộ.
    const ds = (loc || xemHet) ? sapXep : sapXep.slice(0, 12);

    const veThe = (nv) => {
      const q = daNhap[nv.name] || 0;
      const nLoai = soLoai[nv.name] ? soLoai[nv.name].size : 0;
      const an = nhanAn(anCa[nv.name]);
      // Người CHƯA nhập không in dòng "chưa nhập": 45 lần cùng một chữ thì nó
      // không còn là thông tin, chỉ là mỗi ô cao gấp đôi. Chưa nhập = ô xám
      // trống; đã nhập = ô tô màu mùa CÓ số. Chỗ tiết kiệm được đủ hiện thêm
      // một hàng người.
      const h = gioCua(nv.name);
      const phu = [q ? `${formatNumber(q)} sp${nLoai > 1 ? ` · ${nLoai} loại` : ''}` : '',
        h ? `${formatNumber(h, 2)} giờ` : '', an].filter(Boolean).join(' · ');
      return `<button type="button" class="sx-nv-row${xong(nv.name) ? ' sx-nv-row-xong' : ''}"
          data-nv="${esc(nv.name)}" title="${esc(nv.employee_name || nv.name)}">
        <span class="sx-nv-ten">${esc(tenNgan[nv.name])}</span>
        ${phu ? `<span class="sx-nv-qty">${esc(phu)}</span>` : ''}
      </button>`;
    };

    nvGrid.innerHTML = ds.length
      ? `<div class="sx-nv-luoi">${ds.map(veThe).join('')}</div>`
      : '<div class="sx-muted">Không tìm thấy ai khớp.</div>';

    nvGrid.querySelectorAll('.sx-nv-row').forEach((b) => {
      const nv = nhanVien.find((x) => x.name === b.dataset.nv);
      b.addEventListener('click',
        () => themDong(nv, danhMuc, spGanDay, rows, save, tenNgan, anCa, boot));
    });
  }

  const btnHet = container.querySelector('#sx-vh-xemhet');
  if (btnHet) {
    btnHet.addEventListener('click', () => {
      xemHet = !xemHet;
      btnHet.textContent = xemHet
        ? 'Thu gọn — chỉ hiện người hay nhập'
        : `Xem hết ${nhanVien.length} công nhân`;
      veNV();
    });
  }

  // Quét thẻ = đường TẮT tới đúng người, không thay đường bấm tay. Thẻ ướt, bẩn,
  // quên ở nhà, người mới chưa có thẻ — bấm tay vẫn phải chạy.
  const btnCN = container.querySelector('#sx-vh-congnhat');
  if (btnCN) {
    btnCN.addEventListener('click',
      () => themDong(NV_CONG_NHAT, danhMuc, spGanDay, rows, save, tenNgan, anCa, boot));
  }

  const btnQuet = container.querySelector('#sx-vh-quet');
  if (btnQuet) {
    btnQuet.addEventListener('click', () => moQuet({
      ma_quet: boot.ma_quet, loai: 'nv',
      kicker: 'Ghi hộp', title: 'Quét thẻ công nhân',
      onTim: (emp) => {
        const nv = nhanVien.find((x) => x.name === emp);
        if (!nv) { toastErr('Người này không thuộc nhóm công khoán hôm nay.'); return; }
        themDong(nv, danhMuc, spGanDay, rows, save, tenNgan, anCa, boot);
      },
    }));
  }

  const oTim = container.querySelector('#sx-vh-tim');
  if (oTim) {
    const mo = () => { if (!moDS) { moDS = true; veNV(); } };
    // focus lẫn input: máy quét cầm tay đổ chữ vào ô mà không sinh focus.
    oTim.addEventListener('focus', mo);
    oTim.addEventListener('input', (e) => { timKiem = e.target.value; mo(); veNV(); });
  }

  const btnDong = container.querySelector('#sx-vh-dong');
  if (btnDong) {
    btnDong.addEventListener('click', () => { dongDS(); veNV(); });
  }

  function dongDS() {
    moDS = false;
    xemHet = false;
    timKiem = '';
    if (oTim) { oTim.value = ''; oTim.blur(); }
    if (btnHet) btnHet.textContent = `Xem hết ${nhanVien.length} công nhân`;
  }

  if (!daChot && !danhMuc.length) {
    container.querySelector('#sx-vh-nv').insertAdjacentHTML('beforebegin',
      '<div class="sx-warn-text">⚠ Chưa có mã hàng thành phẩm nào — vào SX Settings '
      + 'chọn "Nhóm hàng là thành phẩm", hoặc đánh dấu Item có Nhóm SX = TP.</div>');
  } else if (!daChot && !boot.bang_don_gia) {
    // Thiếu bảng đơn giá thì vẫn ghi được sản lượng, nhưng lương ra 0 — nói ngay đầu
    // ca, đừng để cuối tháng tính lương mới lộ.
    container.querySelector('#sx-vh-nv').insertAdjacentHTML('beforebegin',
      '<div class="sx-warn-text">⚠ Chưa có bảng đơn giá khoán — sản lượng vẫn ghi '
      + 'được nhưng tiền công đang tính 0. Lập MỘT bảng SX Bang Don Gia rồi lưu là '
      + 'tự tính lại; không phải lập lại mỗi tháng.</div>');
  }

  paint();
}

/** Hỏi lại trước khi xoá một dòng đã ghi (D266). Nút ✕ nằm sát nút + và số, chạm nhầm là mất sản lượng của người ta.
 *  Nút XOÁ khoá nửa giây đầu: chạm đúp vào ✕ thì cú thứ hai có thể rơi đúng vào nút vừa hiện ra. */
function hoiXoa({ ten, dong, so, onXoa }) {
  const m = openModal({ kicker: 'Xoá bản ghi', title: ten });
  m.body.innerHTML = `
    <div class="sx-modal-msg">Xoá dòng này khỏi bảng ghi? Xoá rồi không lấy lại được, phải ghi lại từ đầu.</div>
    <div class="sx-vh-row">
      <div class="sx-vh-who"><div class="sx-vh-name">${esc(dong)}</div></div>
      <b>${esc(so)}</b>
    </div>
    <button type="button" class="sx-btn sx-btn-ghost sx-btn-big" id="sx-xoa-khong">Không xoá</button>
    <button type="button" class="sx-btn sx-btn-danger sx-btn-big" id="sx-xoa-co" disabled>${esc(`XOÁ ${so}`)}</button>
  `;
  const co = m.body.querySelector('#sx-xoa-co');
  setTimeout(() => { co.disabled = false; }, 500);
  m.body.querySelector('#sx-xoa-khong').addEventListener('click', m.close);
  co.addEventListener('click', () => { m.close(); onXoa(); });
}

/** Hai nút bật/tắt ăn ca · ăn đêm gắn cạnh TÊN trong bàn số (D41).
 *
 * Chấm ăn là việc của cùng một lần chạm vào người đó: QC đang hỏi "hôm nay chị làm
 * bao nhiêu" thì hỏi luôn "có ăn ca không". Bắt đi hai vòng chuyền cho hai việc là
 * cách chắc chắn để lần thứ hai bị quên. Thẻ riêng vẫn giữ cho thao tác HÀNG LOẠT
 * (tất cả ăn ca / bỏ hết).
 *
 * Lưu NGAY khi bấm, không đợi bấm LƯU của bàn số: người dùng có thể bấm ✕ đóng bàn
 * số mà vẫn muốn giữ phần chấm ăn vừa bật.
 */
function nutAnCa(nv, anCa, save) {
  if (!anCa) return null;
  const cur = () => (anCa[nv.name] = anCa[nv.name] || { an_ca: 0, an_dem: 0 });
  return [
    { label: 'Ăn ca', value: Number(cur().an_ca) || 0,
      onChange: (n) => { cur().an_ca = n; save(); } },
    { label: 'Ăn đêm', value: Number(cur().an_dem) || 0,
      onChange: (n) => { cur().an_dem = n; save(); } },
  ];
}

/**
 * Chấm cho MỘT công nhân. Một người thường nhận nhiều loại hộp trong ca, nên sau khi
 * nhập số có hai lối ra: GHI TIẾP quay lại chọn mã hàng cho CHÍNH người đó, XONG thì
 * đóng hẳn. Bắt bấm lại tên người sau mỗi mã là bắt làm lại một bước đã làm.
 */
function themDong(nv, danhMuc, spGanDay, rows, save, tenNgan, anCa, boot) {
  const ten = (tenNgan && tenNgan[nv.name]) || nv.employee_name || nv.name;
  // D225: công khoán ra làm việc tính theo giờ — lối thay cho mã hàng (công nhật / công khoán chung không phải người)
  const gio = KHONG_NGUOI.includes(nv.name) ? null : (muc) => nhapGio(nv, ten, anCa, save, boot, chonMa, muc);
  const chonMa = () => openSanPhamPicker(ten, danhMuc, spGanDay, (sp) => {
    // Mã có nhiều cách làm -> hỏi thêm một bước, vì mỗi cách một đơn giá.
    // Chỉ một cách (và không có giá chung) -> tự chọn, QC không phải bấm.
    const cach = sp.cach_lam || [];
    const tiep = (cachLam) =>
      nhapSoLuong(nv, ten, sp, cachLam, rows, save, anCa, chonMa);
    if (cach.length > 1 || (cach.length === 1 && sp.gia_chung != null)) {
      openCachLamPicker(ten, sp, tiep);
    } else if (cach.length === 1) {
      tiep(cach[0].ten);
    } else {
      tiep(null);
    }
  }, boot, gio);
  chonMa();
}

/** Một người trong bảng chấm theo người (ăn ca / ăn đêm / số giờ) — dạng màn hình dùng. */
function theoNguoiMoi(r) {
  const v = { an_ca: Number(r.an_ca) || 0, an_dem: Number(r.an_dem) || 0 };
  MUC_GIO.forEach((m) => { v[m.k] = Number(r[m.k]) || 0; v[m.kg] = Number(r[m.kg]) || 0; });
  return v;
}

/** Làm theo giờ (D225): công khoán ra làm việc tính tiền theo giờ như công nhật. Một số giờ cho cả ngày của người
 * đó — nhập lại là SỬA (bàn số điền sẵn số đang có), muốn bỏ thì ✕ ở dòng giờ. Giờ lẻ dùng phím phẩy (2,5).
 * Tiền = số giờ × đơn giá / giờ (SX Settings), server chốt lúc lưu; chốt ngày vào phiếu lương như lương sản phẩm. */
function nhapGio(nv, ten, anCa, save, boot, ghiTiep, muc) {
  // D233: mỗi mức một số giờ riêng; đơn giá = giá đã chốt của người đó ở mức này, chưa có thì giá hiện hành
  const m = MUC_GIO.find((x) => x.k === muc) || MUC_GIO[0];
  const cu = anCa[nv.name] || {};
  const gia = Number(cu[m.kg]) || Number(boot && boot[m.kg]) || 0;      // server bỏ giá chốt khi bỏ giờ
  const luu = async (v) => {
    const h = Math.round(Number(v) * 100) / 100;
    if (!(h > 0)) { toastErr('Số giờ phải > 0. Muốn bỏ thì bấm ✕ ở dòng giờ.'); return false; }
    const khac = MUC_GIO.filter((x) => x.k !== m.k).reduce((a, x) => a + (Number((anCa[nv.name] || {})[x.k]) || 0), 0);
    if (h + khac > 24) { toastErr('Một ngày không quá 24 giờ (cộng mọi mức).'); return false; }
    anCa[nv.name] = { ...theoNguoiMoi(anCa[nv.name] || {}), [m.k]: h };
    await save();
    return true;
  };
  openNumpad({
    kicker: `⏱ Làm theo giờ${gia ? ` · ${formatNumber(gia)} đ/giờ` : ''}`,
    title: ten,
    unitLabel: 'Số giờ',
    allowDecimal: true,
    initial: Number(cu[m.k]) || '',
    titleActions: nutAnCa(nv, anCa, save),
    hint: (n) => (gia && n ? `${formatNumber(n * gia)} đ` : ''),
    okLabel: 'XONG',
    onOk: (v) => { luu(v); },
    okPhu: ghiTiep ? {
      label: '+ GHI TIẾP',
      onOk: async (v) => { if (await luu(v)) ghiTiep(); },
    } : null,
  });
}

function nhapSoLuong(nv, ten, sp, cachLam, rows, save, anCa, ghiTiep) {
  const cn = nv.name === CONG_NHAT;
  const gia = cachLam
    ? ((sp.cach_lam || []).find((c) => c.ten === cachLam) || {}).don_gia
    : sp.gia_chung;

  // Cả hai nút đều LƯU con số đang nhập; chỉ khác chuyện sau đó đi đâu.
  const luu = async (v) => {
    const sl = Math.round(v);
    if (sl <= 0) { toastErr('Số lượng phải > 0.'); return false; }
    rows.push({
      nhan_vien: nv.name, ten_nhan_vien: nv.employee_name,
      san_pham: sp.item, cach_lam: cachLam || null, so_hop: sl,
    });
    await save();
    return true;
  };

  openNumpad({
    kicker: cachLam ? `${sp.ten} · ${cachLam}` : sp.ten,
    title: ten,
    unitLabel: 'Số lượng',
    titleActions: cn ? null : nutAnCa(nv, anCa, save),
    // Đơn giá chỉ HIỆN để đối chiếu; server luôn tra lại từ bảng đơn giá áp dụng.
    hint: (n) => (cn ? 'công nhật — không tính khoán'
      : (gia ? `${formatNumber(n * gia)} đ` : '⚠ chưa khai đơn giá')),
    okLabel: 'XONG',
    onOk: (v) => { luu(v); },
    okPhu: ghiTiep ? {
      label: '+ GHI TIẾP',
      onOk: async (v) => { if (await luu(v)) ghiTiep(); },
    } : null,
  });
}

// Chọn MÃ HÀNG: mã hay dùng lên đầu, còn lại tìm theo tên. Mã chưa khai đơn giá vẫn
// chọn được (đánh dấu) — chặn QC giữa xưởng vì một dòng thiếu giá là bắt chuyền dừng.
// `onGio` (D225): có thì thêm lối "Làm theo giờ" thay cho mã hàng.
function openSanPhamPicker(ten, danhMuc, spGanDay, onPick, boot, onGio) {
  const m = openModal({ kicker: 'Chọn mã hàng', title: ten });
  m.body.innerHTML = `
    <div class="sx-vh-hang2">
      <input class="sx-textarea" id="sx-sp-tim" type="search" autocomplete="off"
        placeholder="Tìm trong ${danhMuc.length} mã hàng…">
      <button type="button" class="sx-btn sx-quet-nut" id="sx-sp-quet">⌗ QUÉT HỘP</button>
    </div>
    ${onGio ? MUC_GIO.map((mg, i) => (Number((boot || {})[mg.kg]) || !i ? `<button type="button"
      class="sx-btn sx-vh-congnhat sx-sp-gio" id="${i ? `sx-sp-gio-${i + 1}` : 'sx-sp-gio'}" data-muc="${mg.k}"
      >⏱ LÀM THEO GIỜ <span>${Number((boot || {})[mg.kg]) ? `${formatNumber(boot[mg.kg])} đ / giờ`
        : 'tính tiền theo giờ như công nhật'}</span></button>` : '')).join('') : ''}
    <div id="sx-sp-ds"></div>
  `;
  if (onGio) {
    m.body.querySelectorAll('.sx-sp-gio').forEach((b) => b.addEventListener('click', () => {
      m.close(); onGio(b.dataset.muc);
    }));
  }
  const box = m.body.querySelector('#sx-sp-ds');
  const oTim = m.body.querySelector('#sx-sp-tim');
  const byItem = {};
  danhMuc.forEach((d) => { byItem[d.item] = d; });

  const chip = (d) => `<button type="button" class="sx-sp-chip sx-sp-pick"
      data-item="${esc(d.item)}">${esc(d.ten)}${
    d.chua_gia ? '<div class="sx-muted">chưa khai giá</div>'
      : (d.cach_lam.length > 1 ? `<div class="sx-muted">${d.cach_lam.length} cách làm</div>` : '')}
    </button>`;

  function ve() {
    const q = oTim.value.toLowerCase().trim();
    const khop = danhMuc.filter((d) => !q || d.ten.toLowerCase().includes(q)
      || d.item.toLowerCase().includes(q));
    const ganDay = spGanDay.map((c) => byItem[c]).filter(Boolean);
    let html = '';
    if (!q && ganDay.length) {
      html += '<div class="sx-field-label">Hay ghi</div><div class="sx-sp-grid">'
        + ganDay.map(chip).join('') + '</div>';
    }
    html += khop.length
      ? `<div class="sx-field-label">${q ? 'Kết quả' : 'Tất cả mã hàng'}</div>`
        + '<div class="sx-sp-grid">' + khop.map(chip).join('') + '</div>'
      : '<div class="sx-muted">Không tìm thấy mã hàng nào.</div>';
    box.innerHTML = html;
    box.querySelectorAll('.sx-sp-pick').forEach((b) => {
      b.addEventListener('click', () => { m.close(); onPick(byItem[b.dataset.item]); });
    });
  }
  oTim.addEventListener('input', ve);
  m.body.querySelector('#sx-sp-quet').addEventListener('click', () => moQuet({
    ma_quet: boot && boot.ma_quet, loai: 'sp', kicker: ten, title: 'Quét hộp',
    onTim: (item) => {
      const d = byItem[item];
      if (!d) { toastErr('Mã này không nằm trong danh mục thành phẩm.'); return; }
      m.close();
      onPick(d);
    },
  }));
  ve();
}

// Chọn CÁCH LÀM — chỉ hiện khi mã đó có nhiều hơn một mức giá. Giá tạm 1 đồng (D224) tới đây là 0: "chưa có giá"
// (vẫn chọn được — dòng vào sổ nợ đơn giá, áp giá sau).
function openCachLamPicker(ten, sp, onPick) {
  const m = openModal({ kicker: sp.ten, title: `${ten} — làm bằng cách nào?` });
  const chon = [
    ...(sp.cach_lam || []).map((c) => ({ ten: c.ten, gia: c.don_gia, val: c.ten })),
    ...(sp.gia_chung != null ? [{ ten: 'Chung', gia: sp.gia_chung, val: null }] : []),
  ];
  m.body.innerHTML = '<div class="sx-sl-hang">' + chon.map((c, i) => `
    <button type="button" class="sx-sl-o" data-i="${i}">
      <span class="sx-sl-ten">${esc(c.ten)}</span>
      <span class="sx-sl-so">${c.gia ? `${formatNumber(c.gia)} đ` : 'chưa có giá'}</span>
    </button>`).join('') + '</div>';
  m.body.querySelectorAll('[data-i]').forEach((b) => {
    b.addEventListener('click', () => { m.close(); onPick(chon[Number(b.dataset.i)].val); });
  });
}

// Copy sản lượng ra clipboard để dán vào nhóm chat — công nhân tự đối chiếu (D27).
// D239: khuôn đọc trên điện thoại (nhóm Zalo) — mỗi người một khối: tên ĐẬM (kèm chấm ăn), dưới là từng sản phẩm một
// dòng thụt vào, gạch đầu dòng, số ĐẬM; các khối cách nhau một dòng trống:
//     𝗕𝗶̀𝗻𝗵 · ăn ca
//         - Bánh sen (M): 𝟭𝟮𝟬
//         - Làm theo giờ: 𝟯 giờ
// (Trước D239 mỗi người một dòng: "Khanh (Vào hộp 170: 29, Vào hộp 300: 50)" — người làm nhiều loại là dòng dài, khó dò.)
// Thụt đầu dòng bằng dấu cách KHÔNG NGẮT (NBSP): dấu cách thường liền nhau có nơi hiển thị gộp làm một (kiểu HTML).
const THUT_DONG = '\u00a0'.repeat(4);

/** Chữ ĐẬM cho tin dán vào Zalo (D239). Tin đi qua clipboard là chữ trơn và Zalo không có cú pháp in đậm (kiểu *…*)
 *  → dùng bộ chữ đậm có sẵn trong Unicode (Mathematical Sans-Serif Bold: 𝗔–𝗭 𝗮–𝘇 𝟬–𝟵), cách các bài đăng Facebook /
 *  Zalo vẫn làm. Chữ Việt: tách dấu từng chữ (NFD), đổi chữ gốc sang chữ đậm, GIỮ dấu kết hợp đi sau → "Bình" ra
 *  "𝗕𝗶̀𝗻𝗵". Không đổi, giữ nguyên chữ thường:
 *   · chữ HOA có dấu (Á, Ú, Ư…): dấu kết hợp đặt theo tầm chữ thường → trên chữ hoa đậm nó đè lên đầu chữ ("Út" đọc
 *     ra "Ưt" — đã thấy khi chụp thử). Tên như "Út", "Ánh" vì thế có chữ đầu nét thường;
 *   · đ / Đ (không tách được thành chữ gốc + dấu), dấu câu, khoảng trắng.
 *  Tên gõ kiểu "Unicode tổ hợp" (dấu rời) được ghép lại trước (NFC) nên ra y như tên gõ dựng sẵn. Đọc ngược: NFKC. */
export function dam(s) {
  return Array.from(String(s ?? '').normalize('NFC'), (c) => {
    const [goc, ...dau] = Array.from(c.normalize('NFD'));
    const n = goc.codePointAt(0);
    if (n >= 0x41 && n <= 0x5a) return dau.length ? c : String.fromCodePoint(0x1d5d4 + n - 0x41);   // A–Z → 𝗔–𝗭
    if (n >= 0x61 && n <= 0x7a) return String.fromCodePoint(0x1d5ee + n - 0x61) + dau.join('');   // a–z → 𝗮–𝘇
    if (n >= 0x30 && n <= 0x39) return String.fromCodePoint(0x1d7ec + n - 0x30);                  // 0–9 → 𝟬–𝟵
    return c;
  }).join('');
}

/** Văn bản sản lượng gửi nhóm chat. Hàm THUẦN — `tenSP(code)` truyền vào từ
 *  render(), nơi có danh mục mã hàng. (Trước đây hàm này gọi thẳng `tenSP` vốn chỉ
 *  sống TRONG render() → bấm nút là lỗi "tenSP is not defined", không copy gì.) */
export function vanBanSanLuong(nhomVao, ngay, tenSP, an = {}, tenNguoi = (ma) => ma) {
  return vanBanTuKhoi(khoiSanLuong(nhomVao, ngay, tenSP, an, tenNguoi));
}

/** Tin gửi nhóm tách theo NGƯỜI (D242) — hàm THUẦN, chung cho tin đầy đủ và tin thay đổi:
 *  { tieuDe, khoi: [{ nv, ten, chu }] xếp theo tên, tong, ca, dem } — `chu` là khối của người đó ĐÚNG như trong tin,
 *  tong / ca / dem là SỐ (tổng sản phẩm, suất ăn ca, suất ăn đêm). */
export function khoiSanLuong(nhomVao, ngay, tenSP, an = {}, tenNguoi = (ma) => ma) {
  // Bỏ dòng CÔNG NHẬT và ★ CÔNG KHOÁN CHUNG (D213): tin gửi nhóm là để từng công nhân
  // khoán đối chiếu số của mình — hai dòng đó không phải một người; tổng tin cũng không cộng.
  const nhom = nhomVao
    .map((g) => ({ ...g, dong: g.dong.filter((r) => !KHONG_NGUOI.includes(r.nhan_vien)) }))
    .filter((g) => g.dong.length)
    .map((g) => ({ ...g, nv: g.nv || g.dong[0].nhan_vien }));
  // D231: chấm ăn ca / ăn đêm của từng người đi kèm dòng của họ; người chỉ có chấm ăn (chưa có hộp / giờ) vẫn
  // có dòng — tin để mỗi người đối chiếu, thiếu dòng là thiếu chỗ để thấy mình được chấm ăn hay chưa.
  const coDong = new Set(nhom.map((g) => g.nv));
  const nguoiAn = Object.entries(an || {}).filter(([ma]) => !KHONG_NGUOI.includes(ma));
  nguoiAn.forEach(([ma, x]) => {
    if (!coDong.has(ma) && nhanAn(x)) nhom.push({ nv: ma, ten: tenNguoi(ma), dong: [] });
  });
  nhom.sort((a, b) => String(a.ten).localeCompare(String(b.ten), 'vi'));
  const d = (ngay || '').split('-');
  const tieuDe = d.length === 3 ? `SẢN LƯỢNG ${d[2]}/${d[1]}/${d[0]}` : 'SẢN LƯỢNG';
  const khoi = nhom.map((g) => {
    // D225 / D233: giờ của MỌI mức gộp một mục, KHÔNG ghi mức (33.000 hay 30.000) — tin cả nhóm đọc, tránh tị nạnh;
    // mức chỉ hiện ở màn ghi công / quản lý.
    const gio = g.dong.reduce((a, r) => a + (Number(r._gio) || 0), 0);
    const muc = [...g.dong.filter((r) => !r._gio).map((r) => `${tenSP(r.san_pham) || '?'}${
      r.cach_lam ? ` (${viTatCachLam(r.cach_lam)})` : ''}: ${dam(formatNumber(r.so_hop))}`),     // D232
    ...(gio ? [`Làm theo giờ: ${dam(formatNumber(gio, 2))} giờ`] : [])];
    return { nv: g.nv || g.ten, ten: g.ten, chu: [[dam(g.ten), nhanAn((an || {})[g.nv])].filter(Boolean).join(' · '),
      ...muc.map((x) => `${THUT_DONG}- ${x}`)].join('\n') };
  });
  const tong = nhom.reduce((a, g) => a + g.dong.reduce((x, r) => x + (Number(r.so_hop) || 0), 0), 0);
  const suat = (k) => nguoiAn.reduce((a, [, x]) => a + (Number(x[k]) || 0), 0);
  return { tieuDe, khoi, tong, ca: suat('an_ca'), dem: suat('an_dem') };
}

const dongTong = (tong) => `— Tổng: ${dam(formatNumber(tong))} sản phẩm`;
const dongSuat = (ca, dem) => `— Suất ăn: ăn ca ${dam(formatNumber(ca))} · ăn đêm ${dam(formatNumber(dem))}`;

/** Tin đầy đủ từ các khối: tiêu đề / từng người / tổng (+ suất ăn khi có chấm ăn) cách nhau dòng trống (D239). */
export function vanBanTuKhoi(k) {
  return [k.tieuDe, ...k.khoi.map((x) => x.chu),
    [dongTong(k.tong), ...(k.ca || k.dem ? [dongSuat(k.ca, k.dem)] : [])].join('\n')].join('\n\n');
}

/** Bản nhớ lần copy (D242): { luc, khoi: { [nv]: { ten, chu } }, tong, ca, dem } — đủ để so lần sau. */
export function anhChup(k, luc = Date.now()) {
  return { luc, khoi: Object.fromEntries(k.khoi.map((x) => [x.nv, { ten: x.ten, chu: x.chu }])),
    tong: k.tong, ca: k.ca, dem: k.dem };
}

/** So tin hiện tại (`hienTai` = khoiSanLuong) với lần copy trước (`daGui` = anhChup) — hàm THUẦN (D242).
 *  → { doi: [{ nv, ten, chu, moi, chuCu }], bo: [{ nv, ten, chuCu }], tong, suat }: `doi` = người có khối khác đi hoặc
 *  mới có (moi), `bo` = người có trong lần trước mà nay không còn khối, `chuCu` = khối của họ lần trước (D243: để ghi
 *  đổi gì); tong / suat = dòng tổng / suất ăn đổi số. */
export function thayDoi(daGui, hienTai) {
  const cu = (daGui && daGui.khoi) || {};
  const coNay = new Set(hienTai.khoi.map((x) => x.nv));
  const so = (v) => Number(v) || 0;
  return {
    doi: hienTai.khoi.filter((x) => !cu[x.nv] || cu[x.nv].chu !== x.chu)
      .map((x) => ({ ...x, moi: !cu[x.nv], chuCu: cu[x.nv] ? cu[x.nv].chu : '' })),
    bo: Object.entries(cu).filter(([nv]) => !coNay.has(nv)).map(([nv, x]) => ({ nv, ten: x.ten, chuCu: x.chu })),
    tong: so(hienTai.tong) !== so((daGui || {}).tong),
    suat: so(hienTai.ca) !== so((daGui || {}).ca) || so(hienTai.dem) !== so((daGui || {}).dem),
  };
}

/** Một khối của tin (dòng tên, các dòng "- nhãn: số") → { an: chữ chấm ăn sau " · " ở dòng tên, muc: [{ nhan, so }] }.
 *  Đọc lại đúng khuôn khoiSanLuong ghi ra — kể cả bản nhớ lưu từ D242 (chỉ có chữ). Số giữ nguyên chữ đậm. */
export function tachKhoi(chu) {
  const [dau, ...dong] = String(chu || '').split('\n');
  const i = dau.indexOf(' · ');
  return {
    an: i >= 0 ? dau.slice(i + 3) : '',
    muc: dong.map((d) => {
      const x = d.replace(/^\s*-\s/, '');                  // \s gồm cả dấu cách không ngắt của dòng thụt
      const j = x.lastIndexOf(': ');                         // nhãn có thể có ": " (tên hàng) — số thì không
      return j >= 0 ? { nhan: x.slice(0, j), so: x.slice(j + 2) } : { nhan: x, so: '' };
    }),
  };
}

// Số / chữ của lần gửi trước, ghi nét THƯỜNG sau số mới (NFKC: chữ đậm Unicode → chữ thường).
const truoc = (s) => ` (trước: ${String(s).normalize('NFKC')})`;

/** Khối của MỘT người kèm đổi gì so với lần gửi trước (D243) — hàm THUẦN. Dòng giữ nguyên ghi như cũ; dòng đổi số →
 *  "số mới (trước: số cũ)"; dòng mới → "(thêm)"; dòng không còn → "bỏ (trước: số cũ)", xếp sau các dòng đang có. Chấm ăn
 *  đổi ghi ở dòng tên. Người mới có (chuCu rỗng) → tên kèm "(mới)"; người không còn gì (chuMoi rỗng) → "bỏ hết". Dòng
 *  trùng nhãn (cùng mã + cách làm ghi hai dòng) ghép theo thứ tự. */
export function khoiCoDoi(ten, chuCu, chuMoi) {
  const cu = chuCu ? tachKhoi(chuCu) : null;
  const moi = chuMoi ? tachKhoi(chuMoi) : { an: '', muc: [] };
  let dau = dam(ten);
  if (!chuMoi) dau += ` · bỏ hết${cu.an ? truoc(cu.an) : ''}`;
  else if (!cu) dau += `${moi.an ? ` · ${moi.an}` : ''} (mới)`;
  else if (moi.an === cu.an) dau += moi.an ? ` · ${moi.an}` : '';
  else if (!moi.an) dau += ` · bỏ chấm ăn${truoc(cu.an)}`;
  else dau += ` · ${moi.an}${cu.an ? truoc(cu.an) : ' (thêm)'}`;
  const conCu = (cu ? cu.muc : []).map((x) => ({ ...x, dung: false }));
  const dong = moi.muc.map((x) => {
    const c = conCu.find((y) => !y.dung && y.nhan === x.nhan);
    if (c) c.dung = true;
    const duoi = !cu ? '' : !c ? ' (thêm)' : c.so !== x.so ? truoc(c.so) : '';
    return `${THUT_DONG}- ${x.nhan}: ${x.so}${duoi}`;
  });
  conCu.filter((x) => !x.dung).forEach((x) => dong.push(`${THUT_DONG}- ${x.nhan}: bỏ${truoc(x.so)}`));
  return [dau, ...dong].join('\n');
}

/** Tin "Copy thay đổi" (D242): chỉ khối của người ĐỔI so với lần copy trước — người sửa số / mới có ghi nguyên khối
 *  MỚI của họ, người không còn gì ghi "bỏ hết"; dòng tổng / suất ăn chỉ khi đổi. D243: kèm ĐỔI GÌ so với lần trước
 *  (khoiCoDoi; tổng / suất ăn "(trước: …)"). Không có gì đổi → ''. */
export function vanBanThayDoi(daGui, hienTai) {
  const t = thayDoi(daGui, hienTai);
  const cu = daGui || {};
  const khoi = [...t.doi.map((x) => ({ ten: x.ten, chu: khoiCoDoi(x.ten, x.chuCu, x.chu) })),
    ...t.bo.map((x) => ({ ten: x.ten, chu: khoiCoDoi(x.ten, x.chuCu, '') }))]
    .sort((a, b) => String(a.ten).localeCompare(String(b.ten), 'vi'));
  const cuoi = [...(t.tong ? [dongTong(hienTai.tong) + truoc(formatNumber(Number(cu.tong) || 0))] : []),
    ...(t.suat ? [dongSuat(hienTai.ca, hienTai.dem) + truoc(`ăn ca ${formatNumber(Number(cu.ca) || 0)} · ăn đêm ${
      formatNumber(Number(cu.dem) || 0)}`)] : [])];
  if (!khoi.length && !cuoi.length) return '';
  return [`${hienTai.tieuDe} — CẬP NHẬT`, ...khoi.map((x) => x.chu), ...(cuoi.length ? [cuoi.join('\n')] : [])]
    .join('\n\n');
}

// Lần copy cuối nhớ trên máy (localStorage, D242): { "user|ngày": anhChup } — giữ 14 ngày gần nhất. Bộ nhớ bị chặn /
// đầy (trình duyệt ẩn danh…) thì thôi: "Copy thay đổi" báo chưa copy, copy đầy đủ vẫn chạy.
const KHOA_DA_GUI = 'sx-vh-da-gui-nhom';
const GIU_SO_NGAY = 14;

function docTatCa() {
  try { return JSON.parse(localStorage.getItem(KHOA_DA_GUI) || '{}') || {}; } catch (e) { return {}; }
}

export function docDaGui(khoa) {
  const x = docTatCa()[khoa];
  return x && x.khoi ? x : null;
}

export function ghiDaGui(khoa, anh) {
  try {
    const tat = { ...docTatCa(), [khoa]: anh };
    const giu = Object.entries(tat).sort(([, a], [, b]) => ((b && b.luc) || 0) - ((a && a.luc) || 0)).slice(0, GIU_SO_NGAY);
    localStorage.setItem(KHOA_DA_GUI, JSON.stringify(Object.fromEntries(giu)));
  } catch (e) { /* bộ nhớ bị chặn / đầy: thôi */ }
}

/** "lúc 17:05" (hôm nay) / "24/11 lúc 17:05" (ngày khác) — giờ máy. */
export function lucCopy(luc, bayGio = new Date()) {
  const d = new Date(Number(luc) || 0);
  const h = `${String(d.getHours()).padStart(2, '0')}:${String(d.getMinutes()).padStart(2, '0')}`;
  return d.toDateString() === bayGio.toDateString() ? `lúc ${h}`
    : `${String(d.getDate()).padStart(2, '0')}/${String(d.getMonth() + 1).padStart(2, '0')} lúc ${h}`;
}

function nhanNgayTin(ngay) {
  const d = String(ngay || '').split('-');
  return d.length === 3 ? `${d[2]}/${d[1]}` : 'này';
}

/** Cách làm viết tắt trong tin gửi nhóm (D232): chữ đầu mỗi từ, viết hoa — Tay → T, Máy (hay "máy") → M,
 *  "Máy hỗ trợ" → MHT. Tên cách làm khai ở SX Cach Lam, không gõ cứng hai chữ: thêm cách làm mới vẫn ra chữ tắt. */
export function viTatCachLam(cl) {
  return String(cl || '').split(/\s+/).map((w) => w.charAt(0)).join('').toUpperCase();
}

/** Có gì để gửi nhóm không: một dòng hộp / giờ của công nhân, hoặc một người được chấm ăn (D231). */
export function coGiDeCopy(nhom, an = {}) {
  return nhom.some((g) => g.dong.some((r) => !KHONG_NGUOI.includes(r.nhan_vien)))
    || Object.entries(an || {}).some(([ma, x]) => !KHONG_NGUOI.includes(ma) && !!nhanAn(x));
}

/** Chấm ăn của MỘT người: "ăn ca", "ăn ca ×2 + ăn đêm"… — rỗng khi không chấm. Dùng chung cho thẻ tên và tin
 *  gửi nhóm (D231): hai chỗ viết hai kiểu là công nhân đọc tin không khớp màn QC. */
function nhanAn(x) {
  const suat = (n, ten) => (n ? (n > 1 ? `${ten} ×${n}` : ten) : '');
  return [suat(Number((x || {}).an_ca) || 0, 'ăn ca'),
    suat(Number((x || {}).an_dem) || 0, 'ăn đêm')].filter(Boolean).join(' + ');
}

/** Copy kiểu cũ (execCommand) — chạy được cả khi trang mở bằng http hoặc trình
 *  duyệt chặn Clipboard API, là chuyện thường trên điện thoại xưởng. */
function chepKieuCu(text) {
  const ta = document.createElement('textarea');
  ta.value = text;
  ta.setAttribute('readonly', '');
  ta.style.cssText = 'position:fixed;top:0;left:0;opacity:0;';
  document.body.appendChild(ta);
  ta.select();
  ta.setSelectionRange(0, text.length);
  let ok = false;
  try { ok = document.execCommand('copy'); } catch (e) { ok = false; }
  ta.remove();
  return ok;
}

// D239: cỡ chữ không đi theo chữ copy (clipboard chỉ mang chữ trơn) — chữ to là người gửi chọn trong Zalo: giữ nút
// Gửi rồi chọn cỡ chữ (bản Zalo điện thoại). Toast đứng lâu hơn để kịp đọc lời nhắc.
const NHAC_CHU_TO = 'Muốn chữ to: trong Zalo giữ nút Gửi rồi chọn cỡ chữ.';

// `daChep` (D242): gọi khi tin đã vào clipboard — hoặc đã bày ra ô chép tay (máy không cho chép): người dùng đang gửi
// đúng tin này, nhớ làm lần copy cuối.
function chepVaoClipboard(text, daChep = () => {}, nhan = 'Đã copy') {
  const xong = () => { daChep(); toast(`${nhan} — dán vào nhóm Zalo. ${NHAC_CHU_TO}`, 'ok', 6000); };
  const duPhong = () => {
    if (chepKieuCu(text)) { xong(); return; }
    daChep();
    hienDeChepTay(text);
  };
  if (navigator.clipboard && window.isSecureContext) {
    navigator.clipboard.writeText(text).then(xong, duPhong);
    return;
  }
  duPhong();
}

function hienDeChepTay(text) {
  const m = openModal({ title: 'Copy sản lượng' });
  m.body.innerHTML = `
    <div class="sx-modal-msg">Bấm giữ để chọn rồi copy, dán vào nhóm Zalo. ${esc(NHAC_CHU_TO)}</div>
    <textarea class="sx-textarea" id="sx-cp-text" rows="14" readonly></textarea>
  `;
  const ta = m.body.querySelector('#sx-cp-text');
  ta.value = text;
  ta.focus();
  ta.select();
}
