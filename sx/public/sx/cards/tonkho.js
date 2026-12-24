// Card "Tồn kho thành phẩm" (D264) — ĐẦU tab Nhập kho.
//
// Tồn THẬT = tồn sổ − nợ lô chờ (bán khi kho thiếu, D261). Sổ ERPNext không bao giờ âm nên màn tồn kho của ERPNext hiện
// 0; ở đây thấy đúng số đang thiếu. Hai phần:
//   · ô đỏ ĐANG ÂM KHO — luôn hiện, KHÔNG nằm trong khung gập (gập thì không ai thấy cảnh báo); không âm thì không có;
//   · bảng tồn gập sẵn: tìm theo tên / mã (không cần dấu), chọn kho, chỉ mã đang âm / nợ, nạp lại tại chỗ.
//
// Chỉ đọc. Số tính ở sx/api/ton_kho.py — cùng nguồn với báo cáo Desk "Tồn kho thật". Quyền: thủ kho + quản lý.

import { esc } from '/assets/sx/sx/lib/dom.js';
import { formatNumber } from '/assets/sx/sx/lib/format.js';
import { boDau } from '/assets/sx/sx/lib/ghep.js';
import { khungNo } from '/assets/sx/sx/components/gapno.js';
import { toastErr } from '/assets/sx/sx/components/toast.js';

const AM_TOI_DA = 5;       // dòng kể trong ô đỏ — còn lại xem ở bảng
const MOI_LAN = 30;        // dòng vẽ mỗi lần ở bảng
const so = (q, dvt) => `${formatNumber(q, 3)}${dvt ? ` ${dvt}` : ''}`;
const ngay = (iso) => {
  const d = String(iso || '').slice(0, 10).split('-');
  return d.length === 3 ? `${d[2]}/${d[1]}/${d[0]}` : '';
};

export async function render({ container, call }) {
  container.className = 'sx-card sx-tk';
  const st = { q: '', kho: '', chiNo: false, ve: MOI_LAN };
  let dong = null;

  async function tai() {
    try {
      dong = (await call('sx.api.ton_kho.danh_sach')).dong || [];
    } catch (e) {
      // Đã có số trên màn: giữ nguyên, chỉ báo. Chưa có gì: nói rõ là không tải được — thẻ ẩn đi thì người xem tưởng
      // không mã nào âm.
      if (dong) { toastErr(`Chưa nạp lại được tồn kho: ${e.message}`); return; }
      container.innerHTML = `<div class="sx-error-box" id="tk-loi">Không tải được tồn kho: ${esc(e.message)}</div>
        <button type="button" class="sx-btn" id="tk-thu">THỬ LẠI</button>`;
      container.querySelector('#tk-thu').addEventListener('click', (ev) => { ev.target.disabled = true; tai(); });
      return;
    }
    veThe();
  }

  function veThe() {
    const am = dong.filter((d) => d.ton_that < 0);
    const no = dong.filter((d) => d.no > 0 && d.ton_that >= 0);
    // Khung gập nằm trong hộp riêng, giữ qua các lần vẽ → nạp lại không tự gập.
    let canhBao = container.querySelector('#tk-am');
    if (!canhBao) {
      container.innerHTML = '<div id="tk-am"></div><div id="tk-khung"></div>';
      canhBao = container.querySelector('#tk-am');
    }
    canhBao.innerHTML = am.length ? `<div class="sx-error-box sx-tk-am" role="alert">
      <div class="sx-tk-am-dau">⚠ ĐANG ÂM KHO — ${am.length} dòng</div>
      <ul>${am.slice(0, AM_TOI_DA).map((d) => `<li><b>${esc(d.ten)}</b>: <b class="sx-tk-so">${esc(so(d.ton_that, d.dvt))}</b>
        · kho ${esc(d.kho)}${
    d.no > 0 ? ` · từ ${esc(ngay(d.no_tu))}` : ' · sổ kho ERPNext đang âm'}</li>`).join('')}</ul>
      ${am.length > AM_TOI_DA ? `<div>… và ${am.length - AM_TOI_DA} dòng nữa — mở bảng bên dưới.</div>` : ''}
      ${am.some((d) => d.no > 0) ? `<div class="sx-tk-am-nhac">Hàng đã bán mà kho chưa có. Duyệt phiếu nhập kho (ghi đủ cả số
        đã giao trước) hoặc phiếu chuyển kho về đúng kho đó thì máy tự trừ.</div>` : ''}</div>` : '';
    const than = khungNo(container.querySelector('#tk-khung'), 'Tồn kho thành phẩm', [
      { chu: `${dong.length} dòng` },
      am.length && { chu: `${am.length} đang âm`, loai: 'gap' },
      no.length && { chu: `${no.length} còn nợ lô chờ` },
    ]);
    const khos = [...new Set(dong.map((d) => d.kho))].sort((a, b) => a.localeCompare(b, 'vi'));
    if (!khos.includes(st.kho)) st.kho = '';
    than.innerHTML = `
      <div class="sx-tk-loc">
        <input class="sx-textarea" type="search" id="tk-q" placeholder="Tìm tên / mã hàng" aria-label="Tìm tên / mã hàng"
          value="${esc(st.q)}">
        <select class="sx-textarea" id="tk-kho" aria-label="Kho"><option value="">Mọi kho</option>${khos.map((k) => `
          <option value="${esc(k)}"${k === st.kho ? ' selected' : ''}>${esc(k)}</option>`).join('')}</select>
      </div>
      <div class="sx-tk-loc2">
        <label class="sx-tk-chi"><input type="checkbox" id="tk-no"${st.chiNo ? ' checked' : ''}> Chỉ mã đang âm / nợ</label>
        <button type="button" class="sx-btn" id="tk-nap">↻ NẠP LẠI</button>
      </div>
      <div id="tk-ds"></div>`;
    const doi = (fn) => (e) => { fn(e.target); st.ve = MOI_LAN; veDs(); };
    than.querySelector('#tk-q').addEventListener('input', doi((o) => { st.q = o.value; }));
    than.querySelector('#tk-kho').addEventListener('change', doi((o) => { st.kho = o.value; }));
    than.querySelector('#tk-no').addEventListener('change', doi((o) => { st.chiNo = o.checked; }));
    than.querySelector('#tk-nap').addEventListener('click', async (e) => {
      const nut = e.currentTarget;
      nut.disabled = true;
      await tai();
      nut.disabled = false;
    });
    veDs();
  }

  function veDs() {
    const o = container.querySelector('#tk-ds');
    const q = boDau(st.q.trim());
    const ds = dong.filter((d) => (!st.kho || d.kho === st.kho) && (!st.chiNo || d.no > 0 || d.ton_that < 0)
      && (!q || boDau(`${d.ten} ${d.item}`).includes(q)));
    o.innerHTML = ds.length ? `<div class="sx-vh-list">${ds.slice(0, st.ve).map((d) => `
      <div class="sx-vh-row${d.ton_that < 0 ? ' sx-tk-dong-am' : ''}">
        <div class="sx-vh-who">
          <div class="sx-vh-name">${esc(d.ten)}</div>
          <div class="sx-vh-meta">${esc(d.item)} · kho ${esc(d.kho)}</div>
          ${d.no > 0 ? `<div class="sx-vh-meta">sổ ${esc(so(d.ton_so))} − nợ lô chờ ${esc(so(d.no))} · từ ${
    esc(ngay(d.no_tu))} · ${esc(d.chung_tu)}</div>` : ''}
        </div>
        <span class="sx-tk-so">${esc(so(d.ton_that, d.dvt))}</span>
      </div>`).join('')}</div>${ds.length > st.ve ? `<button type="button" class="sx-btn" id="tk-them">XEM THÊM (còn ${
      ds.length - st.ve})</button>` : ''}`
      : `<div class="sx-muted" id="tk-rong">${dong.length ? 'Không có dòng nào khớp.' : 'Kho chưa có thành phẩm nào.'}</div>`;
    const them = o.querySelector('#tk-them');
    if (them) them.addEventListener('click', () => { st.ve += MOI_LAN; veDs(); });
  }

  await tai();
}
