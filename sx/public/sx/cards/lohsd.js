// Card "Lô cũ chưa có HSD" (W05, D131) — lô thành phẩm vào kho trước khi lô mang HSD.
//
// Lô không HSD thì truy xuất theo HSD in trên hộp không ra lô nào, và báo cận date bỏ
// sót. HSD gợi ý = NSX + hạn dùng của mã (bộ tự công bố) — người soát theo bao bì rồi
// bấm GHI. Lô còn tồn đứng trước; lô đã bán hết vẫn nên ghi (để tra khách đã mua).
//
// Không còn lô nào thì card TỰ ẨN.
//
// D208: GẬP sẵn thành một dòng (số lô + bao nhiêu lô đã có HSD gợi ý), bấm mới xổ danh sách — cùng
// kiểu ba thẻ sổ nợ. Vẽ lại sau GHI / "+ Lô đã hết hàng" vẫn giữ đang mở.
//
// D258: nút DỌN LÔ ĐÃ HẾT HÀNG — lô bán hết thì không còn hộp nào để soát: xem trước rồi ghi HSD ước tính cho mọi
// lô như vậy trong một lần bấm (máy chủ tính lại lúc bấm). Lô còn hàng, lô âm, lô của mã chưa khai hạn dùng và lô
// tồn cũ (…-TONCU) không bị đụng — cửa sổ xem trước nói rõ từng nhóm và vì sao.

import { esc } from '/assets/sx/sx/lib/dom.js';
import { formatNumber } from '/assets/sx/sx/lib/format.js';
import { toast, toastErr } from '/assets/sx/sx/components/toast.js';
import { confirm2Step, openModal } from '/assets/sx/sx/components/modal.js';
import { khungNo } from '/assets/sx/sx/components/gapno.js';

const ngay = (iso) => {
  const d = String(iso || '').slice(0, 10).split('-');
  return d.length === 3 ? `${d[2]}/${d[1]}/${d[0]}` : '';
};

const XEM_TOI_DA = 30;     // dòng vẽ trong mỗi nhóm của cửa sổ xem trước — còn lại ghi "… và n lô nữa"
const khoHtml = (r) => (r.kho || []).map((k) => `${esc(k.kho || 'sổ lô')} ${formatNumber(k.so)}`).join(' · ');

export async function render({ container, call }) {
  container.className = 'sx-card';
  container.style.display = 'none';
  const st = { caHet: false };
  async function tai() {
    let dl;
    try { dl = await call('sx.api.lohsd.danh_sach', { ca_het_hang: st.caHet ? 1 : 0 }); } catch (e) {
      return;   // chưa migrate / không có quyền: ẩn card, đừng làm hỏng cả màn
    }
    if (!dl.rows.length && !dl.het_hang) { container.style.display = 'none'; return; }
    container.style.display = '';
    ve(dl);
  }

  function ve(dl) {
    const hsd = {};
    dl.rows.forEach((r) => { hsd[r.batch] = r.goi_y || ''; });
    const goiY = dl.rows.filter((r) => r.goi_y).length;
    const than = khungNo(container, `Lô cũ chưa có HSD — ${dl.con_ton} lô còn tồn${
      dl.het_hang ? ` · ${dl.het_hang} lô đã hết hàng` : ''}`, [
      goiY && { chu: `${goiY} lô đã điền sẵn HSD gợi ý — soát theo bao bì rồi GHI`, loai: 'lam' },
      dl.rows.length > goiY && { chu: `${dl.rows.length - goiY} lô mã chưa khai hạn dùng — nhập HSD tay`, loai: 'gap' },
    ]);
    than.innerHTML = `
      <div class="sx-muted">Lô nhập trước khi lô mang HSD: truy xuất theo HSD in trên hộp
        không ra. Soát HSD theo bao bì (đã điền sẵn = NSX + hạn dùng) rồi bấm GHI. Hàng còn
        trong kho thì nên dùng thẻ <b>Kiểm kê kho thành phẩm</b>: đếm theo HSD in trên hộp —
        một lô cũ có thể chứa hộp nhiều HSD.</div>
      ${dl.ton_cu ? `<div class="sx-muted" id="lh-ton-cu">Không kể ${formatNumber(dl.ton_cu)} lô <b>tồn cũ</b> còn
        hàng (hàng chưa rõ HSD ở cửa hàng / xưởng): lô đó lẫn nhiều HSD nên không ghi một HSD cho cả lô — bán hết
        là hết.</div>` : ''}
      <div class="sx-vh-list" id="lh-ds">${dl.rows.map((r) => `
        <div class="sx-vh-row">
          <div class="sx-vh-who">
            <div class="sx-vh-name">${esc(r.ten)}</div>
            <div class="sx-vh-meta">${r.co_nsx ? 'NSX' : 'nhập'} ${esc(ngay(r.nsx))} ·
              ${r.ton > 0 ? `tồn ${formatNumber(r.ton)} ${esc(r.dvt)}` : 'đã hết hàng'}
              · <span class="sx-muted">mã cũ ${esc(r.batch)}</span></div>
            ${r.goi_y ? '' : '<div class="sx-warn-text">Mã chưa khai hạn dùng — nhập HSD theo bao bì.</div>'}
          </div>
          <input class="sx-textarea sx-lh-o" type="date" data-lo="${esc(r.batch)}"
            value="${esc(r.goi_y || '')}" aria-label="HSD lô ${esc(r.ten)}">
        </div>`).join('')}</div>
      <div class="sx-nobom-nut">
        <button type="button" class="sx-btn sx-btn-primary" id="lh-ghi">GHI HSD</button>
        <button type="button" class="sx-btn" id="lh-het">${st.caHet
          ? 'Chỉ lô còn tồn' : `+ Lô đã hết hàng (${dl.het_hang || 0})`}</button>
        ${dl.het_hang ? '<button type="button" class="sx-btn" id="lh-don">DỌN LÔ ĐÃ HẾT HÀNG</button>' : ''}
      </div>`;
    const nutDon = container.querySelector('#lh-don');
    if (nutDon) nutDon.addEventListener('click', moDon);
    container.querySelectorAll('.sx-lh-o').forEach((o) => o.addEventListener('change', () => {
      hsd[o.dataset.lo] = o.value;
    }));
    container.querySelector('#lh-het').addEventListener('click', () => {
      st.caHet = !st.caHet; tai();
    });
    container.querySelector('#lh-ghi').addEventListener('click', () => {
      const rows = Object.entries(hsd).filter(([, v]) => v).map(([batch, v]) => ({ batch, hsd: v }));
      if (!rows.length) { toastErr('Chưa có lô nào có HSD để ghi.'); return; }
      confirm2Step({
        title: `Ghi HSD cho ${rows.length} lô`,
        message: 'HSD ghi vào lô thành phẩm — truy xuất và báo cận date dùng ngay. '
          + 'Đã soát theo bao bì chưa? Lô đã có HSD thì không bị ghi đè.',
        confirmLabel: 'GHI HSD',
        onConfirm: async () => {
          try {
            const kq = await call('sx.api.lohsd.dat_hsd', { rows: JSON.stringify(rows) });
            if (kq.loi && kq.loi.length) toastErr(kq.loi.slice(0, 4).join(' · '));
            if (kq.xong) toast(`Đã ghi HSD cho ${kq.xong} lô.`);
            tai();
          } catch (e) { toastErr(e.message); throw e; }
        },
      });
    });
  }

  // ── D258: dọn lô đã hết hàng ─────────────────────────────────────────
  async function moDon() {
    const m = openModal({ kicker: 'Lô cũ chưa có HSD', title: 'Dọn lô đã hết hàng' });
    m.body.innerHTML = '<div class="sx-muted">Đang soát sổ kho…</div>';
    let x;
    try { x = await call('sx.api.lohsd.don_xem'); } catch (e) {
      m.body.innerHTML = `<div class="sx-error-box" id="lh-don-loi">${esc(e.message)}</div>`;
      return;
    }
    const nhom = (id, tieuDe, ds, dong, ghiChu) => (ds.length ? `
      <div class="sx-field-label" id="${id}">${esc(tieuDe)} — ${formatNumber(ds.length)} lô</div>
      ${ghiChu ? `<div class="sx-muted">${ghiChu}</div>` : ''}
      <div class="sx-vh-list">${ds.slice(0, XEM_TOI_DA).map((r) => `
        <div class="sx-vh-row" data-lo="${esc(r.batch)}"><div class="sx-vh-who">
          <div class="sx-vh-name">${esc(r.ten)}</div>
          <div class="sx-vh-meta">${dong(r)} · <span class="sx-muted">mã cũ ${esc(r.batch)}</span></div>
        </div></div>`).join('')}</div>
      ${ds.length > XEM_TOI_DA ? `<div class="sx-muted">… và ${formatNumber(ds.length - XEM_TOI_DA)} lô nữa.</div>` : ''}` : '');
    const ngayVao = (r) => `${r.co_nsx ? 'NSX' : 'nhập'} ${esc(ngay(r.nsx))}`;
    const khongDung = x.tay.length + x.con.length + x.am.length + x.ton_cu.length;
    m.body.innerHTML = `
      ${x.ghi.length ? '' : `<div class="sx-muted" id="lh-don-rong">Không có lô đã hết hàng nào dọn được${
    khongDung ? ' — các lô chưa có HSD còn lại đều thuộc nhóm phải làm tay bên dưới.' : '.'}</div>`}
      ${nhom('lh-don-ghi', 'Sẽ ghi HSD ước tính', x.ghi, (r) => `${ngayVao(r)} → HSD <b>${esc(ngay(r.hsd))}</b>`,
    'Lô đã bán hết ở mọi kho — không còn hộp nào để soát. HSD ước tính = NSX (hoặc ngày nhập) + hạn dùng của mã; '
    + 'trên lô ghi rõ đây là số ước tính.')}
      ${x.ghi.length ? `<button type="button" class="sx-btn sx-btn-primary sx-btn-big" id="lh-don-ok">DỌN ${
    formatNumber(x.ghi.length)} LÔ</button>` : ''}
      ${nhom('lh-don-tay', 'Không dọn được: mã chưa khai hạn dùng', x.tay, (r) => `${ngayVao(r)} · đã hết hàng`,
    'Khai hạn dùng cho mã (Sản phẩm tự công bố) rồi dọn lại, hoặc bật "+ Lô đã hết hàng" và nhập HSD tay.')}
      ${nhom('lh-don-con', 'Để nguyên: còn hàng', x.con, (r) => `còn ${khoHtml(r)} ${esc(r.dvt)}`,
    'Hàng còn trong kho phải đếm theo HSD in trên hộp (thẻ Kiểm kê kho thành phẩm, hoặc soát bao bì rồi GHI HSD).')}
      ${nhom('lh-don-am', 'Để nguyên: sổ đang âm', x.am, (r) => khoHtml(r),
    'Lô âm ở một kho là sổ đang lệch — sửa sổ trước (kiểm kê / Dọn tồn âm).')}
      ${nhom('lh-don-ton-cu', 'Để nguyên: lô tồn cũ', x.ton_cu, (r) => (r.kho.length ? `còn ${khoHtml(r)} ${esc(r.dvt)}`
    : 'đã hết hàng'),
    'Hàng chưa rõ HSD ở cửa hàng / xưởng lúc mã bật lô; lô còn dùng lại để nhận hàng chưa rõ HSD — cố ý không có HSD.')}
      <button type="button" class="sx-btn" id="lh-don-dong">Đóng</button>`;
    m.body.querySelector('#lh-don-dong').addEventListener('click', () => m.close());
    const ok = m.body.querySelector('#lh-don-ok');
    if (!ok) return;
    ok.addEventListener('click', () => {
      confirm2Step({
        title: `Dọn ${x.ghi.length} lô đã hết hàng`,
        message: `Ghi HSD ƯỚC TÍNH cho ${x.ghi.length} lô thành phẩm đã bán hết — truy xuất theo HSD dùng ngay. `
          + 'Máy chủ soát lại sổ kho lúc bấm: lô vừa có hàng trở lại thì không ghi. Lô đã có HSD không bị đụng.',
        confirmLabel: 'DỌN LÔ',
        onConfirm: async () => {
          try {
            const kq = await call('sx.api.lohsd.don');
            m.close();
            if (kq.xong) toast(`Đã ghi HSD ước tính cho ${kq.xong} lô đã hết hàng.`);
            else toastErr('Không lô nào được ghi — sổ kho vừa đổi. Mở lại để xem.');
            tai();
          } catch (e) { toastErr(e.message); throw e; }
        },
      });
    });
  }

  tai();
}
