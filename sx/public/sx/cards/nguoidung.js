// Card Tài khoản xưởng (D81, D257) — quản lý cấp tài khoản /sx cho người ở xưởng.
//
// D257 — làm như màn Tài khoản của app ns, cho dễ dùng:
//   · TẠO: chọn người từ danh sách NHÂN VIÊN (họ tên + số điện thoại lấy từ hồ sơ), tick nhiều người tạo một lượt.
//     Người không có hồ sơ thì nhập số điện thoại như trước. Người đã có tài khoản xem phiếu lương → gắn thêm vai
//     xưởng vào chính tài khoản đó (hỏi lại trước), không đẻ tài khoản thứ hai.
//   · LINK / QR đăng nhập một chạm, DÙNG NHIỀU LẦN, xem lại lúc nào cũng được: chép gửi Zalo, in thẻ, đổi link khi lộ.
//     Chỉ tài khoản chỉ có vai ở xưởng mới có (máy chủ quyết — sx.api.nguoidung.duoc_link); Quản lý và tài khoản kiêm
//     vai khác vẫn mật khẩu + QR một lần.
//   · Danh sách có lọc (đang dùng / chưa vào lần nào / đã khoá), mỗi dòng một nút ⋯: link, cấp lại, đổi vai trò,
//     khoá / mở, gỡ khỏi xưởng.
//
// MẬT KHẨU chỉ hiện ĐÚNG MỘT LẦN, ngay sau khi tạo / cấp lại — Frappe lưu mật khẩu đã băm nên không ai đọc lại được,
// kể cả app này. Cửa sổ kết quả nói thẳng điều đó và chỉ sẵn đường sửa (Cấp lại), chứ không cố chặn thao tác đóng.
// Quyền thật do máy chủ kiểm ở từng method; ở đây ẩn nút chỉ để khỏi bấm vào thứ chắc chắn bị từ chối.

import { esc } from '/assets/sx/sx/lib/dom.js';
import { toast, toastErr } from '/assets/sx/sx/components/toast.js';
import { openModal, confirm2Step } from '/assets/sx/sx/components/modal.js';
import { moTrangInDangNhap, veQR } from '/assets/sx/sx/lib/inthe.js';

const API = 'sx.api.nguoidung.';
const MOI_TRANG = 30;      // dòng tài khoản mỗi lượt "Xem thêm"
const NV_TOI_DA = 60;      // dòng nhân viên vẽ trong ô chọn — nhiều hơn thì gõ tên để lọc
const LOC = [
  ['tat', 'Tất cả', () => true],
  ['dung', 'Đang dùng', (r) => r.bat && !!r.lan_cuoi],
  ['chua', 'Chưa vào lần nào', (r) => r.bat && !r.lan_cuoi],
  ['khoa', 'Đã khoá', (r) => !r.bat],
];
const NV_NHAN = {
  gan: 'đã có tài khoản xem lương — gắn thêm vai xưởng',
  co: 'đã có tài khoản xưởng',
  thieu_sdt: 'hồ sơ chưa có số điện thoại',
  khong_gan: 'số này đang là tài khoản khác — làm trong Desk',
};

/** Bỏ dấu + chữ thường: gõ "nga" tìm ra "Nguyễn Thị Nga", gõ "dao" ra "Đào". */
const khongDau = (s) => String(s == null ? '' : s).normalize('NFD').replace(/[̀-ͯ]/g, '')
  .replace(/đ/g, 'd').replace(/Đ/g, 'D').toLowerCase();

/** "2026-09-24 15:00:00" -> "24/09" */
function veNgay(iso) {
  const d = String(iso || '').slice(0, 10).split('-');
  return d.length === 3 ? `${d[2]}/${d[1]}` : String(iso || '');
}

/** Chép chữ vào bộ nhớ tạm. Clipboard API cần HTTPS + quyền; không được thì lùi về execCommand. */
async function saoChep(chu) {
  try {
    await navigator.clipboard.writeText(chu);
    return true;
  } catch (e) { /* thử cách cũ */ }
  try {
    const o = document.createElement('textarea');
    o.value = chu;
    o.setAttribute('readonly', '');
    o.style.position = 'fixed';
    o.style.opacity = '0';
    document.body.appendChild(o);
    o.select();
    const ok = document.execCommand('copy');
    o.remove();
    return ok;
  } catch (e) { return false; }
}

/** Dãy chip vai trò. `nhieu` = chọn nhiều (đổi vai trò), không thì đúng một. Trả hàm đọc các vai đang chọn. */
function chipVai(hop, roles, dangChon, nhieu) {
  const chon = new Set(dangChon);
  hop.innerHTML = roles.map((r) => `
    <button type="button" class="sx-sp-chip${chon.has(r.ma) ? ' sx-sp-chip-on' : ''}"
      aria-pressed="${chon.has(r.ma)}" data-role="${esc(r.ma)}">${esc(r.ten)}</button>`).join('');
  hop.querySelectorAll('[data-role]').forEach((b) => {
    b.addEventListener('click', () => {
      const ma = b.dataset.role;
      if (nhieu) {
        if (chon.has(ma)) chon.delete(ma); else chon.add(ma);
      } else {
        chon.clear();
        chon.add(ma);
      }
      hop.querySelectorAll('[data-role]').forEach((x) => {
        const on = chon.has(x.dataset.role);
        x.classList.toggle('sx-sp-chip-on', on);
        x.setAttribute('aria-pressed', String(on));
      });
      hop.dispatchEvent(new Event('change'));
    });
  });
  return () => roles.map((r) => r.ma).filter((ma) => chon.has(ma));
}

export async function render({ container, call }) {
  container.className = 'sx-card';
  container.innerHTML = '<div class="sx-muted">Đang tải…</div>';

  const S = { rows: [], roles: [], nv: [], coLink: false, loc: 'tat', q: '', hien: MOI_TRANG };

  async function tai() {
    const d = await call(`${API}danh_sach`);
    S.rows = d.rows || [];
    S.roles = d.roles || [];
    S.nv = d.nhan_vien || [];
    S.coLink = !!d.co_link;
  }

  async function mo() {
    container.innerHTML = '<div class="sx-muted">Đang tải…</div>';
    try {
      await tai();
    } catch (e) {
      container.innerHTML = `<div class="sx-error-box">${esc(e.message)}</div>
        <button type="button" class="sx-btn" id="sx-nd-thu-lai">Thử lại</button>`;
      container.querySelector('#sx-nd-thu-lai').addEventListener('click', mo);
      return;
    }
    veKhung();
  }

  /** Tải lại danh sách sau một thao tác, giữ ô tìm + bộ lọc đang đứng. Lỗi thì giữ nguyên màn, chỉ báo. */
  async function taiLai() {
    try {
      await tai();
      ve();
    } catch (e) { toastErr(`Chưa tải lại được danh sách: ${e.message}`); }
  }

  function veKhung() {
    container.innerHTML = `
      <div class="sx-field-label">Tài khoản xưởng</div>
      <div class="sx-muted" id="sx-nd-tom"></div>
      <div class="sx-nd-loc" id="sx-nd-loc" role="group" aria-label="Lọc tài khoản"></div>
      <div class="sx-vh-timhang">
        <div class="sx-vh-tim-wrap">
          <span class="sx-vh-tim-icon" aria-hidden="true">⌕</span>
          <input class="sx-textarea sx-vh-search" id="sx-nd-tim" type="search"
                 aria-label="Tìm tài khoản" placeholder="Tìm theo tên hoặc số">
        </div>
        <button type="button" class="sx-btn sx-btn-primary sx-quet-nut" id="sx-nd-them">+ TẠO</button>
      </div>
      <div class="sx-vh-list" id="sx-nd-ds"></div>
      <div id="sx-nd-chan"></div>
    `;
    const oTim = container.querySelector('#sx-nd-tim');
    oTim.value = S.q;
    oTim.addEventListener('input', () => { S.q = oTim.value; S.hien = MOI_TRANG; ve(); });
    container.querySelector('#sx-nd-them').addEventListener('click', moTao);
    ve();
  }

  function ve() {
    const chua = S.rows.filter(LOC[2][2]).length;
    container.querySelector('#sx-nd-tom').textContent = `${S.rows.length} tài khoản`
      + `${chua ? ` · ${chua} người chưa vào lần nào` : ''} · bấm 🔗 để lấy link đăng nhập gửi Zalo, ⋯ để sửa.`;

    const hopLoc = container.querySelector('#sx-nd-loc');
    hopLoc.innerHTML = LOC.map(([ma, ten, dk]) => `
      <button type="button" class="sx-sp-chip${S.loc === ma ? ' sx-sp-chip-on' : ''}" data-loc="${ma}"
        aria-pressed="${S.loc === ma}">${esc(ten)} <b>${S.rows.filter(dk).length}</b></button>`).join('');
    hopLoc.querySelectorAll('[data-loc]').forEach((b) => {
      b.addEventListener('click', () => { S.loc = b.dataset.loc; S.hien = MOI_TRANG; ve(); });
    });

    const q = khongDau(S.q.trim());
    const dkLoc = LOC.find((l) => l[0] === S.loc)[2];
    const ds = S.rows.filter((r) => dkLoc(r)
      && (!q || khongDau(r.ten).includes(q) || String(r.sdt).includes(q) || khongDau(r.employee).includes(q)));
    const hien = ds.slice(0, S.hien);
    const box = container.querySelector('#sx-nd-ds');
    box.innerHTML = hien.length
      ? hien.map((r, i) => dongHtml(r, i)).join('')
      : `<div class="sx-muted" id="sx-nd-rong">${S.rows.length
        ? 'Không có tài khoản nào khớp.'
        : 'Chưa có tài khoản nào — bấm + TẠO.'}</div>`;
    box.querySelectorAll('[data-link]').forEach((b) => {
      b.addEventListener('click', () => moLink(hien[Number(b.dataset.link)]));
    });
    box.querySelectorAll('[data-cap]').forEach((b) => {
      b.addEventListener('click', () => moCapLai(hien[Number(b.dataset.cap)]));
    });
    box.querySelectorAll('[data-mo]').forEach((b) => {
      b.addEventListener('click', () => moThaoTac(hien[Number(b.dataset.mo)]));
    });

    const chan = container.querySelector('#sx-nd-chan');
    const con = ds.length - hien.length;
    chan.innerHTML = con > 0
      ? `<button type="button" class="sx-btn sx-btn-ghost sx-nd-rong-nut" id="sx-nd-xem-them">Xem thêm (còn ${con})</button>`
      : '';
    if (con > 0) {
      chan.querySelector('#sx-nd-xem-them').addEventListener('click', () => { S.hien += MOI_TRANG; ve(); });
    }
  }

  function dongHtml(r, i) {
    const nhan = [];
    if (!r.bat) nhan.push('<span class="sx-nd-nhan sx-nd-nhan-khoa">đã khoá</span>');
    if (r.toi) nhan.push('<span class="sx-nd-nhan">bạn</span>');
    if (r.luong) nhan.push('<span class="sx-nd-nhan">+ xem lương</span>');
    const meta = [r.sdt, r.nhan_roles, r.bat ? (r.lan_cuoi ? `vào lần cuối ${veNgay(r.lan_cuoi)}` : 'chưa vào lần nào') : '']
      .filter(Boolean).map(esc).join(' · ');
    // Tài khoản System Manager (không phải mình): máy chủ từ chối mọi thao tác từ màn này → không bày nút.
    const khoaSua = r.he_thong && !r.toi;
    const nutChinh = khoaSua ? '<span class="sx-vh-meta">sửa trong Desk</span>'
      : (r.link && S.coLink
        ? `<button type="button" class="sx-btn sx-quet-nut" data-link="${i}"
             aria-label="Link đăng nhập của ${esc(r.ten)}">🔗 LINK</button>`
        : `<button type="button" class="sx-btn sx-quet-nut" data-cap="${i}">CẤP LẠI</button>`);
    return `
      <div class="sx-vh-row sx-nd-dong${r.bat ? '' : ' sx-nd-khoa'}" data-user="${esc(r.user)}">
        <div class="sx-vh-who">
          <div class="sx-vh-name">${esc(r.ten)} ${nhan.join(' ')}</div>
          <div class="sx-vh-meta">${meta}</div>
        </div>
        ${nutChinh}
        ${khoaSua ? '' : `<button type="button" class="sx-vh-del sx-nd-ba-cham" data-mo="${i}"
          aria-label="Thao tác với ${esc(r.ten)}">⋯</button>`}
      </div>`;
  }

  // ── ⋯ : mọi việc làm được với một tài khoản ──────────────────────────
  function moThaoTac(r) {
    const m = openModal({ kicker: 'Tài khoản xưởng', title: r.ten });
    const coLink = r.link && S.coLink;
    m.body.innerHTML = `
      <div class="sx-vh-meta" id="sx-nd-tt-tom">${[
    r.sdt ? `Tên đăng nhập: ${r.sdt}` : '', r.nhan_roles,
    r.employee ? `Hồ sơ ${r.employee}${r.bo_phan ? ` · ${r.bo_phan}` : ''}` : '',
    r.bat ? '' : 'ĐANG KHOÁ',
  ].filter(Boolean).map(esc).join(' · ')}</div>
      ${!coLink && r.khong_link ? `<div class="sx-muted" id="sx-nd-tt-khong-link">${esc(r.khong_link)}</div>` : ''}
      <div class="sx-nd-cot">
        ${coLink ? '<button type="button" class="sx-btn sx-btn-primary" data-viec="link">🔗 Link đăng nhập (gửi Zalo / QR)</button>' : ''}
        <button type="button" class="sx-btn" data-viec="cap">Cấp lại mật khẩu</button>
        ${r.toi ? '' : '<button type="button" class="sx-btn" data-viec="vai">Đổi vai trò</button>'}
        ${r.toi ? '' : `<button type="button" class="sx-btn" data-viec="khoa">${r.bat ? 'Khoá tài khoản' : 'Mở khoá'}</button>`}
        ${!r.toi && r.go_duoc ? '<button type="button" class="sx-btn sx-btn-ghost" data-viec="go">Gỡ khỏi xưởng (giữ tài khoản)</button>' : ''}
      </div>`;
    const VIEC = { link: moLink, cap: moCapLai, vai: moVaiTro, khoa: doiKhoa, go: moGo };
    m.body.querySelectorAll('[data-viec]').forEach((b) => {
      b.addEventListener('click', () => { m.close(); VIEC[b.dataset.viec](r); });
    });
  }

  // ── link đăng nhập một chạm ───────────────────────────────────────────
  async function moLink(r) {
    const m = openModal({ kicker: 'Link đăng nhập', title: r.ten });
    m.body.innerHTML = '<div class="sx-muted">Đang lấy link…</div>';
    try {
      veLink(m, await call(`${API}link`, { user: r.user }));
    } catch (e) {
      m.body.innerHTML = `<div class="sx-error-box" id="sx-nd-link-loi">${esc(e.message)}</div>`;
    }
  }

  function veLink(m, the) {
    m.body.innerHTML = `
      ${oLinkHtml(the)}
      <div class="sx-vh-meta" id="sx-nd-link-dung">${the.so_lan
    ? `Đã dùng ${esc(the.so_lan)} lần${the.lan_cuoi ? ` · lần cuối ${esc(veNgay(the.lan_cuoi))}` : ''}.`
    : 'Chưa ai dùng link này.'}</div>
      <button type="button" class="sx-btn" id="sx-nd-in">⎙ In thẻ có QR này</button>
      <div class="sx-warn-text sx-nd-canh">Ai có link là vào được tài khoản này — gửi riêng cho đúng người, đừng thả
        vào nhóm chat chung. Lỡ gửi nhầm thì bấm Đổi link.</div>
      <button type="button" class="sx-btn sx-btn-ghost" id="sx-nd-doi-link">🔄 Đổi link (link cũ hết dùng)</button>`;
    ganNutLink(m.body, the);
    m.body.querySelector('#sx-nd-in').addEventListener('click', () => inThe([the]));
    m.body.querySelector('#sx-nd-doi-link').addEventListener('click', () => {
      confirm2Step({
        title: 'Đổi link đăng nhập',
        message: `Link và mã QR cũ của ${the.ten} hết dùng NGAY, mọi máy đang đăng nhập tài khoản này bị đăng xuất. `
          + 'Mật khẩu giữ nguyên. Người này phải nhận link mới thì mới bấm vào được.',
        confirmLabel: 'ĐỔI LINK',
        onConfirm: async () => {
          try {
            veLink(m, await call(`${API}doi_link`, { user: the.user }));
            toast('Đã đổi link — gửi link mới cho đúng người.');
          } catch (e) { toastErr(e.message); throw e; }
        },
      });
    });
  }

  /** Ô QR + link + hai nút gửi — dùng ở màn link lẫn màn kết quả một người. */
  function oLinkHtml(the) {
    return `
      <div class="sx-nd-qr" id="sx-nd-qr">${veQR(the.link, 5)}</div>
      <div class="sx-muted">Quét mã, hoặc gửi link này — bấm là vào thẳng app, không gõ mật khẩu. Dùng được nhiều lần.</div>
      <input class="sx-textarea sx-nd-link" id="sx-nd-link" readonly value="${esc(the.link)}"
        aria-label="Link đăng nhập của ${esc(the.ten)}">
      <button type="button" class="sx-btn sx-btn-primary sx-btn-big" id="sx-nd-chep-link">📋 SAO CHÉP LINK</button>
      ${navigator.share ? '<button type="button" class="sx-btn" id="sx-nd-gui">↗ Gửi qua Zalo…</button>' : ''}`;
  }

  function ganNutLink(hop, the) {
    const o = hop.querySelector('#sx-nd-link');
    o.addEventListener('focus', () => o.select());
    hop.querySelector('#sx-nd-chep-link').addEventListener('click', async () => {
      if (await saoChep(the.link)) toast('Đã chép link — dán vào Zalo gửi riêng cho người này.');
      else { o.focus(); o.select(); toastErr('Máy không cho chép tự động — bấm giữ vào ô link để chép tay.'); }
    });
    const gui = hop.querySelector('#sx-nd-gui');
    if (gui) {
      gui.addEventListener('click', async () => {
        try {
          await navigator.share({ title: 'App xưởng', text: `${the.ten} — bấm link để vào app xưởng:`, url: the.link });
        } catch (e) { /* người dùng đóng bảng chia sẻ — không phải lỗi */ }
      });
    }
  }

  function inThe(ds) {
    if (!moTrangInDangNhap(ds)) {
      toastErr('Trình duyệt chặn cửa sổ in. Cho phép pop-up rồi bấm lại, hoặc chép link gửi Zalo.');
    }
  }

  // ── cấp lại ──────────────────────────────────────────────────────────
  function moCapLai(r) {
    const coLink = r.link && S.coLink;
    confirm2Step({
      title: 'Cấp lại mật khẩu',
      message: `Đặt MẬT KHẨU MỚI cho ${r.ten} (${r.sdt}) và cấp ${coLink ? 'link + mã QR' : 'mã QR'} mới. `
        + `Mật khẩu cũ${coLink ? ', link cũ' : ''} ngừng dùng được ngay, mọi máy đang đăng nhập bị đăng xuất — `
        + `người này phải nhận ${coLink ? 'link' : 'thẻ'} mới thì mới vào lại được.`
        + `${r.luong ? '\n\nTài khoản này cũng dùng để XEM PHIẾU LƯƠNG: mật khẩu mới áp dụng cho cả hai.' : ''}`,
      confirmLabel: 'CẤP LẠI',
      onConfirm: async () => {
        try {
          const kq = await call(`${API}cap_lai`, { user: r.user });
          moKetQua([kq], 'Đã cấp lại');
          taiLai();
        } catch (e) { toastErr(e.message); throw e; }
      },
    });
  }

  // ── khoá / mở ────────────────────────────────────────────────────────
  function doiKhoa(r) {
    if (!r.bat) { datKhoa(r, 1); return; }
    confirm2Step({
      title: 'Khoá tài khoản',
      message: `${r.ten} (${r.sdt}) sẽ không đăng nhập được nữa — mật khẩu, link và mã QR đều không vào được, máy `
        + 'đang đăng nhập bị đăng xuất. Dữ liệu đã ghi vẫn giữ nguyên; mở khoá lại là dùng tiếp link cũ.'
        + `${r.luong ? '\n\n⚠ Tài khoản này cũng dùng để XEM PHIẾU LƯƠNG — khoá thì người này không xem được lương '
          + 'nữa. Chỉ thôi làm việc ở xưởng thì dùng "Gỡ khỏi xưởng".' : ''}`,
      confirmLabel: 'KHOÁ',
      onConfirm: () => datKhoa(r, 0),
    });
  }

  async function datKhoa(r, bat) {
    try {
      await call(`${API}bat_tat`, { user: r.user, bat });
      toast(bat ? 'Đã mở lại tài khoản.' : 'Đã khoá tài khoản.');
      await taiLai();
    } catch (e) { toastErr(e.message); throw e; }
  }

  // ── đổi vai trò ──────────────────────────────────────────────────────
  function moVaiTro(r) {
    const m = openModal({ kicker: 'Đổi vai trò', title: r.ten });
    m.body.innerHTML = `
      <div class="sx-muted">Chọn MỌI việc người này làm ở xưởng — một người có thể giữ nhiều vai.</div>
      <div class="sx-sp-grid" id="sx-nd-vai"></div>
      <div class="sx-muted" id="sx-nd-vai-nhac"></div>
      <button type="button" class="sx-btn sx-btn-primary sx-btn-big" id="sx-nd-vai-luu">LƯU VAI TRÒ</button>`;
    const hop = m.body.querySelector('#sx-nd-vai');
    const doc = chipVai(hop, S.roles, r.roles, true);
    const nut = m.body.querySelector('#sx-nd-vai-luu');
    const nhac = m.body.querySelector('#sx-nd-vai-nhac');
    const capNhat = () => {
      const chon = doc();
      nut.disabled = !chon.length;
      // Quản lý là vai duy nhất làm mất link một chạm (máy chủ quyết; ở đây chỉ nhắc trước)
      const maQL = (S.roles.find((x) => x.ten === 'Quản lý') || {}).ma;
      nhac.textContent = !chon.length ? 'Chọn ít nhất một vai trò. Thôi không dùng nữa thì bấm Khoá.'
        : (r.link && maQL && chon.includes(maQL)
          ? 'Thêm vai Quản lý: link đăng nhập một chạm của người này hết dùng — Quản lý đăng nhập bằng mật khẩu.' : '');
    };
    hop.addEventListener('change', capNhat);
    capNhat();
    nut.addEventListener('click', async () => {
      nut.disabled = true;
      try {
        await call(`${API}doi_vai_tro`, { user: r.user, roles: doc() });
        m.close();
        toast('Đã đổi vai trò.');
        await taiLai();
      } catch (e) { nut.disabled = false; toastErr(e.message); }
    });
  }

  // ── gỡ khỏi xưởng ────────────────────────────────────────────────────
  function moGo(r) {
    confirm2Step({
      title: 'Gỡ khỏi xưởng',
      message: `Bỏ mọi vai trò xưởng (${r.nhan_roles}) khỏi tài khoản của ${r.ten}: không vào /sx được nữa, link xưởng `
        + `hết dùng. Tài khoản KHÔNG bị khoá${r.luong ? ' — vẫn xem được phiếu lương' : ''}.`,
      confirmLabel: 'GỠ',
      onConfirm: async () => {
        try {
          await call(`${API}go`, { user: r.user });
          toast('Đã gỡ vai trò xưởng.');
          await taiLai();
        } catch (e) { toastErr(e.message); throw e; }
      },
    });
  }

  // ── tạo mới ──────────────────────────────────────────────────────────
  function moTao() {
    const m = openModal({ kicker: 'Tài khoản xưởng', title: 'Tạo tài khoản' });
    const coNv = S.nv.length > 0;
    m.body.innerHTML = `
      ${coNv ? `<div class="sx-nd-che" role="group" aria-label="Cách tạo">
        <button type="button" class="sx-sp-chip sx-sp-chip-on" data-che="nv" aria-pressed="true">Chọn từ nhân viên</button>
        <button type="button" class="sx-sp-chip" data-che="tay" aria-pressed="false">Nhập số điện thoại</button>
      </div>` : ''}
      <div class="sx-field-label">Vai trò</div>
      <div class="sx-sp-grid" id="sx-nd-vai"></div>
      <div class="sx-nd-than" id="sx-nd-than"></div>`;
    const docVai = chipVai(m.body.querySelector('#sx-nd-vai'), S.roles, S.roles.length ? [S.roles[0].ma] : [], false);
    const role = () => docVai()[0];
    const nhanRole = () => (S.roles.find((x) => x.ma === role()) || {}).ten || role();
    const than = m.body.querySelector('#sx-nd-than');
    const che = (ma) => {
      m.body.querySelectorAll('[data-che]').forEach((b) => {
        b.classList.toggle('sx-sp-chip-on', b.dataset.che === ma);
        b.setAttribute('aria-pressed', String(b.dataset.che === ma));
      });
      if (ma === 'nv') veChonNv(m, than, role, nhanRole); else veNhapTay(m, than, role, nhanRole);
    };
    m.body.querySelectorAll('[data-che]').forEach((b) => b.addEventListener('click', () => che(b.dataset.che)));
    che(coNv ? 'nv' : 'tay');
  }

  /** Tạo từ danh sách nhân viên: tick một hay nhiều người, một vai cho cả lượt. */
  function veChonNv(m, than, role, nhanRole) {
    const chon = new Set();
    than.innerHTML = `
      <div class="sx-field-label" id="sx-nd-nv-dem">Chọn người</div>
      <div class="sx-vh-tim-wrap">
        <span class="sx-vh-tim-icon" aria-hidden="true">⌕</span>
        <input class="sx-textarea sx-vh-search" id="sx-nd-nv-tim" type="search" autocomplete="off"
          aria-label="Tìm nhân viên" placeholder="Tìm tên, mã nhân viên, số điện thoại">
      </div>
      <div class="sx-vh-list sx-nd-nv" id="sx-nd-nv-ds"></div>
      <div class="sx-muted" id="sx-nd-nv-con"></div>
      <div class="sx-muted">Số điện thoại trên hồ sơ là TÊN ĐĂNG NHẬP. Mật khẩu do app đặt, hiện một lần ngay sau khi tạo.</div>
      <button type="button" class="sx-btn sx-btn-primary sx-btn-big" id="sx-nd-ok" disabled>CHỌN NGƯỜI ĐỂ TẠO</button>`;
    const oTim = than.querySelector('#sx-nd-nv-tim');
    const box = than.querySelector('#sx-nd-nv-ds');
    const nut = than.querySelector('#sx-nd-ok');
    const chonDuoc = (e) => e.trang_thai === 'moi' || e.trang_thai === 'gan';

    const capNut = () => {
      nut.disabled = !chon.size;
      nut.textContent = chon.size ? `TẠO ${chon.size} TÀI KHOẢN` : 'CHỌN NGƯỜI ĐỂ TẠO';
      than.querySelector('#sx-nd-nv-dem').textContent = chon.size ? `Chọn người · đang chọn ${chon.size}` : 'Chọn người';
    };

    const veDs = () => {
      const q = khongDau(oTim.value.trim());
      // Người đã có tài khoản xưởng chỉ hiện khi TÌM (để quản lý khỏi tưởng thiếu người) — bình thường chỉ là nhiễu.
      const khop = S.nv.filter((e) => (q
        ? (khongDau(e.ten).includes(q) || khongDau(e.employee).includes(q) || String(e.sdt).includes(q))
        : e.trang_thai !== 'co'));
      const ds = [...khop.filter(chonDuoc), ...khop.filter((e) => !chonDuoc(e))];
      const hien = ds.slice(0, NV_TOI_DA);
      box.innerHTML = hien.length ? hien.map((e) => `
        <label class="sx-vh-row sx-nd-nv-dong${chonDuoc(e) ? '' : ' sx-nd-khoa'}">
          <input type="checkbox" class="sx-nd-tick" data-nv="${esc(e.employee)}"
            ${chon.has(e.employee) ? 'checked' : ''} ${chonDuoc(e) ? '' : 'disabled'}>
          <div class="sx-vh-who">
            <div class="sx-vh-name">${esc(e.ten)}</div>
            <div class="sx-vh-meta">${[e.employee, e.bo_phan, e.sdt].filter(Boolean).map(esc).join(' · ')}</div>
            ${NV_NHAN[e.trang_thai] ? `<div class="sx-vh-meta sx-nd-nv-ghi">${esc(NV_NHAN[e.trang_thai])}</div>` : ''}
          </div>
        </label>`).join('')
        : `<div class="sx-muted" id="sx-nd-nv-rong">${q ? 'Không có nhân viên nào khớp.'
          : 'Mọi nhân viên đang làm đều đã có tài khoản xưởng.'}</div>`;
      than.querySelector('#sx-nd-nv-con').textContent = ds.length > hien.length
        ? `Còn ${ds.length - hien.length} người nữa — gõ tên để tìm.` : '';
      box.querySelectorAll('[data-nv]').forEach((o) => {
        o.addEventListener('change', () => {
          if (o.checked) chon.add(o.dataset.nv); else chon.delete(o.dataset.nv);
          capNut();
        });
      });
    };
    oTim.addEventListener('input', veDs);
    veDs();
    capNut();

    nut.addEventListener('click', () => {
      const ds = S.nv.filter((e) => chon.has(e.employee));
      const gan = ds.filter((e) => e.trang_thai === 'gan');
      const chay = async () => {
        nut.disabled = true;
        const ok = [];
        const loi = [];
        for (let i = 0; i < ds.length; i += 1) {
          const e = ds[i];
          nut.textContent = `Đang tạo ${i + 1}/${ds.length}…`;
          try {
            // eslint-disable-next-line no-await-in-loop — tuần tự có chủ ý: máy chủ kiểm trùng số theo từng người
            const r = await call(`${API}tao_user`, {
              employee: e.employee, role: role(), xac_nhan: e.trang_thai === 'gan' ? 1 : 0,
            });
            if (r && r.can_xac_nhan) {
              loi.push({ ten: e.ten, ly_do: 'Người này vừa có tài khoản xem phiếu lương — mở lại ô Tạo rồi chọn lại.' });
            } else ok.push(r);
          } catch (err) { loi.push({ ten: e.ten, ly_do: err.message }); }
        }
        m.close();
        await taiLai();
        const tieuDe = !ok.length ? 'Chưa tạo được'
          : (ok.every((r) => r.gan) ? 'Đã gắn vai trò xưởng'
            : (ok.length > 1 ? `Đã tạo ${ok.length} tài khoản` : 'Đã tạo tài khoản'));
        moKetQua(ok, tieuDe, loi);
      };
      if (!gan.length) { chay(); return; }
      confirm2Step({
        title: 'Gắn vào tài khoản đang có',
        message: `${gan.map((e) => e.ten).join(', ')} đã có tài khoản xem phiếu lương. Vai trò "${nhanRole()}" sẽ được `
          + 'THÊM vào chính tài khoản đó — không tạo tài khoản thứ hai, mật khẩu giữ nguyên.\n\n'
          + 'Link xem lương đã gửi trước đây (nếu có) hết dùng: từ giờ người này vào bằng link xưởng hoặc mật khẩu đang dùng.',
        confirmLabel: 'GẮN VAI TRÒ',
        onConfirm: chay,
      });
    });
    setTimeout(() => oTim.focus(), 50);
  }

  /** Tạo bằng số điện thoại — người không có hồ sơ nhân viên (thời vụ, bảo vệ thuê ngoài…). */
  function veNhapTay(m, than, role, nhanRole) {
    than.innerHTML = `
      <div class="sx-field-label">Số điện thoại</div>
      <input class="sx-textarea sx-quet-input" id="sx-nd-sdt" type="tel"
        inputmode="numeric" autocomplete="off" placeholder="0912345678">
      <div class="sx-field-label">Họ tên</div>
      <input class="sx-textarea" id="sx-nd-ten" autocomplete="off" placeholder="Nguyễn Thị Nga">
      <div class="sx-muted">Số điện thoại là TÊN ĐĂNG NHẬP. Mật khẩu do app đặt, hiện một lần ngay sau khi tạo.</div>
      <button type="button" class="sx-btn sx-btn-primary sx-btn-big" id="sx-nd-ok">TẠO TÀI KHOẢN</button>`;
    const oSdt = than.querySelector('#sx-nd-sdt');
    const oTen = than.querySelector('#sx-nd-ten');
    const nut = than.querySelector('#sx-nd-ok');
    // Gợi ý tên từ hồ sơ nhân viên: số đã có trong danh bạ công ty thì khỏi gõ lại,
    // mà gõ lại là chỗ sinh ra hai cách viết tên cho cùng một người.
    oSdt.addEventListener('change', async () => {
      if (!oSdt.value.trim() || oTen.value.trim()) return;
      try {
        const g = await call(`${API}goi_y_ten`, { sdt: oSdt.value.trim() });
        if (g && g.ten && !oTen.value.trim()) oTen.value = g.ten;
      } catch (e) { /* không gợi ý được thì thôi, người dùng tự gõ */ }
    });

    const gui = async (xacNhan) => {
      const r = await call(`${API}tao_user`, {
        sdt: oSdt.value.trim(), ho_ten: oTen.value.trim(), role: role(), xac_nhan: xacNhan ? 1 : 0,
      });
      if (r && r.can_xac_nhan) {
        confirm2Step({
          title: 'Số này đã có tài khoản',
          message: `Số ${r.sdt} đang là tài khoản xem phiếu lương của ${r.ten}. Thêm vai trò "${nhanRole()}" vào chính `
            + 'tài khoản đó? Không tạo tài khoản thứ hai, mật khẩu giữ nguyên.\n\n'
            + 'Link xem lương đã gửi trước đây (nếu có) hết dùng: từ giờ người này vào bằng link xưởng hoặc mật khẩu đang dùng.',
          confirmLabel: 'GẮN VAI TRÒ',
          onConfirm: async () => {
            try { await gui(true); } catch (e) { toastErr(e.message); throw e; }
          },
        });
        return;
      }
      m.close();
      await taiLai();
      moKetQua([r], r.gan ? 'Đã gắn vai trò xưởng' : 'Đã tạo tài khoản');
    };
    nut.addEventListener('click', async () => {
      if (!oSdt.value.trim()) { toastErr('Nhập số điện thoại.'); return; }
      nut.disabled = true;
      try { await gui(false); } catch (err) { toastErr(err.message); }
      nut.disabled = false;
    });
    setTimeout(() => oSdt.focus(), 50);
  }

  /**
   * Cửa sổ kết quả — chỗ DUY NHẤT mật khẩu hiện ra.
   *
   * Đóng là mất thật: Frappe lưu mật khẩu đã băm nên không ai đọc lại được, kể cả app này. Cửa sổ vẫn có nút ✕ và
   * vẫn đóng khi bấm ra ngoài (dùng chung openModal), nên chỗ dựa không phải là chặn thao tác mà là NÓI RÕ trước, và
   * chỉ sẵn đường sửa: đóng nhầm thì bấm Cấp lại ở dòng của người đó. LINK lâu dài thì khác — xem lại được bằng nút 🔗.
   */
  function moKetQua(ds, tieuDe, loi = []) {
    const mot = ds.length === 1 ? ds[0] : null;
    const coMk = ds.some((r) => r.mat_khau);
    const m = openModal({ kicker: tieuDe, title: mot ? (mot.ten || mot.sdt) : `${ds.length} người` });
    const theHtml = (r) => `
      <div class="sx-nd-the" data-the="${esc(r.user)}">
        ${mot ? '' : `<div class="sx-vh-name">${esc(r.ten)} <span class="sx-vh-meta">${esc(r.nhan_role || '')}</span></div>`}
        <div class="sx-nd-o"><span class="sx-vh-meta">Số điện thoại (tên đăng nhập)</span>
          <span class="sx-nd-gt">${esc(r.sdt)}</span></div>
        <div class="sx-nd-o"><span class="sx-vh-meta">Mật khẩu</span>
          ${r.mat_khau ? `<span class="sx-nd-gt sx-nd-mk">${esc(r.mat_khau)}</span>`
    : '<span class="sx-vh-meta sx-nd-mk-cu">giữ nguyên mật khẩu đang dùng</span>'}</div>
        ${!r.lau_dai && r.link ? `<div class="sx-vh-meta sx-nd-mot-lan">Mã QR trên thẻ dùng được MỘT lần${
    r.het_han ? ` · hết hạn ${esc(veNgay(r.het_han))}` : ''} — in thẻ để có mã.</div>` : ''}
        ${!mot && r.lau_dai ? '<div class="sx-vh-meta">Link đăng nhập: bấm 🔗 LINK ở dòng của người này, hoặc in thẻ.</div>' : ''}
      </div>`;
    m.body.innerHTML = `
      ${loi.length ? `<div class="sx-error-box" id="sx-nd-kq-loi">Chưa tạo được ${loi.length} người:<br>${
    loi.map((l) => `· <b>${esc(l.ten)}</b> — ${esc(l.ly_do)}`).join('<br>')}</div>` : ''}
      ${coMk ? `<div class="sx-warn-text" id="sx-nd-kq-canh">⚠ Mật khẩu chỉ hiện MỘT LẦN, ngay bây giờ. Đóng cửa sổ là
        không xem lại được — lỡ đóng thì bấm Cấp lại ở dòng của người đó.</div>` : ''}
      <div class="sx-nd-kq">${ds.map(theHtml).join('')}</div>
      ${mot && mot.lau_dai && mot.link ? oLinkHtml(mot) : ''}
      ${ds.length ? `<button type="button" class="sx-btn${mot && mot.lau_dai ? '' : ' sx-btn-primary sx-btn-big'}" id="sx-nd-in"
        >⎙ IN ${ds.length > 1 ? `${ds.length} THẺ` : 'THẺ'} ĐĂNG NHẬP</button>
      <button type="button" class="sx-btn" id="sx-nd-chep">Chép nội dung thẻ</button>` : ''}
      <button type="button" class="sx-btn" id="sx-nd-xong">${coMk ? 'Tôi đã lưu — đóng' : 'Đóng'}</button>`;

    if (mot && mot.lau_dai && mot.link) ganNutLink(m.body, mot);
    const nutIn = m.body.querySelector('#sx-nd-in');
    if (nutIn) nutIn.addEventListener('click', () => inThe(ds));
    const nutChep = m.body.querySelector('#sx-nd-chep');
    if (nutChep) {
      nutChep.addEventListener('click', async () => {
        const chu = ds.map((r) => [
          r.ten || '', `Số điện thoại: ${r.sdt}`,
          r.mat_khau ? `Mật khẩu: ${r.mat_khau}` : '',
          r.link ? `Link đăng nhập${r.lau_dai ? '' : ' (một lần)'}: ${r.link}` : '',
        ].filter(Boolean).join('\n')).join('\n\n');
        if (await saoChep(chu)) toast('Đã chép. Gửi riêng cho từng người, đừng thả vào nhóm chat chung.');
        else toastErr('Máy không cho chép tự động — bấm IN THẺ, hoặc chép tay.');
      });
    }
    m.body.querySelector('#sx-nd-xong').addEventListener('click', () => {
      if (!coMk) { m.close(); return; }
      confirm2Step({
        title: 'Đóng cửa sổ',
        message: 'Mật khẩu sẽ không xem lại được. Đã in hoặc chép rồi chứ?',
        confirmLabel: 'ĐÃ LƯU — ĐÓNG',
        onConfirm: () => { m.close(); },
      });
    });
    return m;
  }

  await mo();
}
