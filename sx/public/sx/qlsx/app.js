// Shell portal /qlsx (D254) — màn CHỈ ĐỌC của quản lý sản xuất: Tổng quan · Ghi hộp · Nhập kho · Lương.
//
// Một ống cho mọi màn: đọc địa chỉ (#/<màn>?khoá=giá trị) → view.tai(q) lấy số TƯƠI từ máy chủ → view.ve(...) vẽ.
// Không có bộ nhớ đệm: mỗi lần mở màn / đổi ngày / bấm 🔄 Nạp dữ liệu là hỏi lại máy chủ — người xem ở đây cần số
// đang có, không phải số lúc mở trang. Lượt tải cũ về muộn thì bỏ (bộ đếm `luot`), không vẽ đè số mới.

import { el, esc } from '/assets/sx/sx/lib/dom.js';
import { onOffline } from '/assets/sx/sx/lib/api.js';
import { toastErr } from '/assets/sx/sx/components/toast.js';
import { CTX } from '/assets/sx/sx/qlsx/chung.js';

const BUILD = 'qlsx-2'; // PHẢI khớp QLSX_BUILD trong www/qlsx.py
window.QLSX_APP = { build: BUILD };

const MAN = [
  { ma: '', nhan: 'Tổng quan', icon: '📊', tep: 'tongquan' },
  { ma: 'ghi-hop', nhan: 'Ghi hộp', icon: '📦', tep: 'ghihop' },
  { ma: 'nhap-kho', nhan: 'Nhập kho', icon: '🏭', tep: 'nhapkho' },
  { ma: 'luong', nhan: 'Lương', icon: '💰', tep: 'luong' },
];
const withV = (p) => `${p}?v=${encodeURIComponent(CTX.assetVersion || BUILD)}`;
const NUT_NAP = '🔄 Nạp dữ liệu';

const st = { luot: 0, dangNap: false, man: null, q: {} };

function docDiaChi() {
  const h = (window.location.hash || '#/').replace(/^#\/?/, '');
  const [duong, qs = ''] = h.split('?');
  return { ma: duong.replace(/\/+$/, ''), q: Object.fromEntries(new URLSearchParams(qs)) };
}
function diaChi(ma, q) {
  const qs = new URLSearchParams(Object.entries(q).filter(([, v]) => v !== '' && v != null)).toString();
  return `#/${ma}${qs ? `?${qs}` : ''}`;
}

const app = document.getElementById('sx-app');
app.innerHTML = '';
const header = el('header', 'sx-header', `
  <div class="sx-header-inner">
    <div class="sx-header-title"><span class="sx-q-ten-app">Quản lý sản xuất</span>
      <span class="sx-q-nguoi">${esc(CTX.fullName || CTX.user || '')}</span></div>
    <div class="sx-header-actions">
      <span class="sx-q-nap-luc sx-muted" id="q-nap-luc" aria-live="polite"></span>
      <button type="button" class="sx-btn sx-q-nap" id="q-nap">${NUT_NAP}</button>
      <button type="button" class="sx-icon-btn" id="q-menu" aria-label="Tài khoản" aria-expanded="false">👤</button>
    </div>
  </div>`);
const menu = el('div', 'sx-q-menu', `
  <div class="sx-q-menu-ten"><b>${esc(CTX.fullName || CTX.user || '')}</b>
    <div class="sx-muted">${esc((CTX.vaiTro || []).join(' · ') || CTX.user || '')}</div></div>
  ${CTX.coSx ? '<a class="sx-btn" href="/sx">Sang portal Sản xuất (/sx)</a>' : ''}
  <a class="sx-btn" href="/api/method/logout?redirect-to=/login" id="q-dang-xuat">Đăng xuất</a>`);
menu.hidden = true;
const bao = el('div', 'sx-q-mat-mang', '📴 Đang mất mạng — số trên màn là số lần tải gần nhất.');
bao.hidden = true;
const main = el('main', 'sx-main sx-q-main');
const khung = el('div', 'sx-view');
khung.id = 'q-man';
main.appendChild(bao);
main.appendChild(khung);
const nav = el('nav', 'sx-bottom-nav');
nav.setAttribute('aria-label', 'Các màn');
MAN.forEach((m) => {
  const a = el('a', 'sx-nav-btn', `<span class="sx-nav-icon">${m.icon}</span><span>${m.nhan}</span>`);
  a.href = `#/${m.ma}`;
  a.dataset.man = m.ma;
  nav.appendChild(a);
});
app.appendChild(header);
app.appendChild(menu);
app.appendChild(main);
app.appendChild(nav);

const nutNap = header.querySelector('#q-nap');
const napLuc = header.querySelector('#q-nap-luc');
const nutMenu = header.querySelector('#q-menu');
nutMenu.addEventListener('click', () => {
  menu.hidden = !menu.hidden;
  nutMenu.setAttribute('aria-expanded', menu.hidden ? 'false' : 'true');
});
document.addEventListener('click', (e) => {
  if (!menu.hidden && !menu.contains(e.target) && !nutMenu.contains(e.target)) {
    menu.hidden = true;
    nutMenu.setAttribute('aria-expanded', 'false');
  }
});
onOffline((mat) => { bao.hidden = !mat; });

function veNap() {
  nutNap.disabled = st.dangNap;
  nutNap.textContent = st.dangNap ? 'Đang nạp…' : NUT_NAP;
}

/**
 * Tải + vẽ màn đang ở địa chỉ. `nap` = người dùng bấm Nạp dữ liệu / đổi lựa chọn TRONG màn: lỗi thì GIỮ màn đang có
 * và báo (không xoá số người ta đang đọc); mở màn mới mà lỗi thì vẽ khung lỗi kèm nút thử lại.
 */
async function chay({ nap = false } = {}) {
  const { ma, q } = docDiaChi();
  const man = MAN.find((m) => m.ma === ma);
  if (!man) {
    // Địa chỉ lạ: shell cũ gặp link của bản mới → tải lại ĐÚNG MỘT lần (cờ chống lặp), rồi mới về Tổng quan.
    const khoa = `sx-qlsx-heal-${ma}`;
    let da = true;
    try { da = !!sessionStorage.getItem(khoa); if (!da) sessionStorage.setItem(khoa, '1'); } catch (e) { /* bỏ qua */ }
    if (!da) { window.location.reload(); return; }
    window.history.replaceState(null, '', '#/');
    chay();
    return;
  }
  const luot = ++st.luot;
  const cungMan = st.man === man.ma;
  st.dangNap = true;
  veNap();
  nav.querySelectorAll('.sx-nav-btn').forEach((a) => {
    const dang = a.dataset.man === man.ma;
    a.classList.toggle('sx-nav-active', dang);
    if (dang) a.setAttribute('aria-current', 'page'); else a.removeAttribute('aria-current');
  });
  if (!(nap && cungMan)) khung.innerHTML = '<div class="sx-boot-loading">Đang tải…</div>';
  let view; let dl;
  try {
    view = await import(withV(`/assets/sx/sx/qlsx/views/${man.tep}.js`));
    dl = await view.tai(q);
  } catch (e) {
    if (luot !== st.luot) return;
    st.dangNap = false;
    veNap();
    if (nap && cungMan && khung.querySelector('[data-q-man]')) {
      toastErr(`Chưa nạp được dữ liệu mới: ${e.message}`);
      return;
    }
    st.man = null;
    khung.innerHTML = '';
    khung.appendChild(el('div', 'sx-error-box', esc(e.message)));
    const lai = el('button', 'sx-btn sx-btn-primary', 'Thử lại');
    lai.type = 'button';
    lai.id = 'q-thu-lai';
    lai.addEventListener('click', () => chay());
    khung.appendChild(lai);
    return;
  }
  if (luot !== st.luot) return;                    // lượt cũ về muộn — đã có lượt mới hơn đang chạy / đã vẽ
  st.man = man.ma;
  st.q = q;
  khung.innerHTML = '';
  const hop = el('div', 'sx-view');
  hop.dataset.qMan = man.ma;
  khung.appendChild(hop);
  try {
    view.ve(hop, dl, {
      q,
      /** Đổi lựa chọn trong màn (ngày, tháng, loại lương): sửa địa chỉ rồi tải lại số của lựa chọn mới. */
      doi: (thay) => {
        window.history.replaceState(null, '', diaChi(man.ma, { ...docDiaChi().q, ...thay }));
        return chay({ nap: true });
      },
      /** Chỉ ghi vào địa chỉ, KHÔNG tải lại (ô tìm: lọc ngay trên số đã có). */
      ghiDiaChi: (thay) => window.history.replaceState(null, '', diaChi(man.ma, { ...docDiaChi().q, ...thay })),
    });
  } catch (e) {
    console.error(e);
    hop.innerHTML = '';
    hop.appendChild(el('div', 'sx-error-box', `Không vẽ được màn này: ${esc(e.message)}`));
  }
  st.dangNap = false;
  veNap();
  const g = new Date();
  napLuc.textContent = `Số lúc ${String(g.getHours()).padStart(2, '0')}:${String(g.getMinutes()).padStart(2, '0')}`;
  if (!nap) window.scrollTo(0, 0);
}

nutNap.addEventListener('click', () => { if (!st.dangNap) chay({ nap: true }); });
window.addEventListener('hashchange', () => { menu.hidden = true; chay(); });
chay();
