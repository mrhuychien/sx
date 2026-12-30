// Card "Bán thiếu — lô chờ" (D261) — màn Quản lý.
//
// Hoá đơn bán trừ kho / phiếu giao bán thành phẩm mà kho không đủ hàng: phần THIẾU ghi vào lô chờ `…-CHO` của mã
// (máy chủ lập phiếu nhập tạm đúng phần thiếu ngay trước chứng từ — sổ kho không bao giờ âm). Duyệt phiếu nhập kho
// thành phẩm / phiếu chuyển kho về kho đang nợ (D263) thì tự trừ vào lô mới tới (phiếu xuất trả nợ). Phiếu chuyển kho mà
// kho đi thiếu hàng cũng vậy (D270) — nợ nằm ở kho đi, kho nhận giữ phần đó ở lô chờ. Thẻ này cho thấy:
//   · nợ đang mở theo mã / kho, các chứng từ đã giao trước (khách, ngày), kho đang có bao nhiêu để trừ;
//   · nút TRỪ VÀO LÔ ĐANG CÓ — hàng về bằng đường khác (nhập mua, trừ tự động bị lỗi): xem trước sẽ trừ
//     lô nào (mới nhất trước), bấm hai lần mới ghi; máy chủ tính lại lúc bấm;
//   · các lần trả gần đây (lô nào, cho chứng từ nào, do phiếu nhập kho nào / trừ tay).
//
// Quyền thật ở máy chủ (guard_card 'locho' — chỉ Quản lý). Không có quyền / chưa deploy: thẻ ẩn.

import { esc } from '../lib/dom.js';
import { formatNumber } from '../lib/format.js';
import { toast, toastErr } from '../components/toast.js';
import { confirm2Step, openModal } from '../components/modal.js';
import { cuNhat, khungNo } from '../components/gapno.js';

const API = 'sx.api.lo_cho.';
const LOAI = { 'Sales Invoice': 'Hoá đơn', 'Delivery Note': 'Phiếu giao', 'SX Phieu Nhap TP': 'Phiếu nhập kho TP',
  'Stock Entry': 'Phiếu chuyển kho' };
const tenLoai = (loai) => LOAI[loai] || loai || '';
const DESK = { 'Sales Invoice': 'sales-invoice', 'Delivery Note': 'delivery-note', 'Stock Entry': 'stock-entry' };
const deskUrl = (loai, ten) => `/app/${DESK[loai] || 'stock-entry'}/${encodeURIComponent(ten)}`;
const link = (loai, ten) => `<a href="${esc(deskUrl(loai, ten))}" target="_blank" rel="noopener">${esc(ten)}</a>`;
const so = (q, dvt) => `${formatNumber(q, 3)}${dvt ? ` ${dvt}` : ''}`;
const ngay = (iso) => {
  const d = String(iso || '').slice(0, 10).split('-');
  return d.length === 3 ? `${d[2]}/${d[1]}/${d[0]}` : '';
};
const nguon = (x) => (x.nguon === 'tay' ? `trừ tay (${x.nguon_ten || '?'})` : `${tenLoai(x.nguon)} ${x.nguon_ten || ''}`);

export async function render({ container, call }) {
  container.className = 'sx-card';
  container.style.display = 'none';

  async function tai(mo = null) {
    let dl;
    try { dl = await call(`${API}danh_sach`); } catch (e) {
      return;   // không có quyền / chưa deploy: ẩn thẻ, đừng làm hỏng cả màn
    }
    container.style.display = '';
    ve(dl, mo);
  }

  function ve(dl, mo) {
    const no = dl.no || [];
    const daTra = dl.da_tra || [];
    const lamDuoc = no.filter((g) => g.co > 0).length;
    const than = khungNo(container, 'Bán thiếu — lô chờ', [
      no.length && { chu: `${no.length} mã đang nợ` },
      lamDuoc && { chu: `${lamDuoc} mã trừ được ngay`, loai: 'lam' },
      no.length && cuNhat(no),
      !dl.bat && { chu: 'đang TẮT', loai: 'gap' },
    ], mo);
    than.innerHTML = `
      <div class="sx-muted">Bán hoặc chuyển kho thành phẩm khi kho thiếu: phần thiếu ghi vào <b>lô chờ</b> của mã (sổ
        kho không âm).
        Duyệt phiếu nhập kho thành phẩm, hoặc phiếu chuyển kho đưa mã đó về đúng kho đang nợ, thì máy tự trừ. Hàng về
        bằng đường khác (nhập mua) thì bấm <b>TRỪ VÀO LÔ ĐANG CÓ</b>. Nợ của phiếu chuyển kho: trừ xong thì phần lô chờ
        ở kho nhận tự đổi sang đúng lô đó.</div>
      ${dl.bat ? '' : `<div class="sx-error-box" id="lc-tat">Đang TẮT ở SX Settings ("Bán thiếu hàng: ghi vào lô
        chờ") — bán thiếu thì ERPNext báo lô âm như cũ. Nợ cũ bên dưới vẫn trừ được.</div>`}
      ${no.length ? `<div class="sx-field-label">Đang nợ — ${no.length} mã</div>
      <div class="sx-vh-list" id="lc-no">${no.map((g, i) => `
        <div class="sx-vh-row sx-lc-no">
          <div class="sx-vh-who">
            <div class="sx-vh-name">${esc(g.ten)} <span class="sx-muted">${esc(g.item)}</span></div>
            <div class="sx-vh-meta">kho ${esc(g.kho)} · nợ <b>${esc(so(g.con, g.dvt))}</b> · ${g.so_ngay
    ? `cũ nhất ${esc(g.so_ngay)} ngày` : 'từ hôm nay'}</div>
            ${(g.chung_tu || []).map((c) => `<div class="sx-vh-meta">• ${esc(tenLoai(c.loai))} ${link(c.loai, c.ten)}${
    c.khach ? ` · ${esc(c.khach)}` : ''}${c.den ? ` sang ${esc(c.den)}` : ''} · ${esc(ngay(c.luc))} · còn ${esc(so(c.con, g.dvt))}</div>`).join('')}
            <div class="sx-vh-meta">${g.co > 0 ? `kho đang có ${esc(so(g.co, g.dvt))} bán được để trừ`
    : '<span class="sx-warn-text">kho chưa có lô nào bán được — chờ nhập kho</span>'}</div>
          </div>
          <button type="button" class="sx-btn sx-lc-tra" data-i="${i}"${g.co > 0 ? '' : ' disabled'}>TRỪ VÀO LÔ
            ĐANG CÓ</button>
        </div>`).join('')}</div>` : '<div class="sx-ok-box" id="lc-rong">Không có nợ lô chờ nào.</div>'}
      ${daTra.length ? `<details class="sx-lc-da"><summary class="sx-field-label">Đã trừ gần đây — ${daTra.length}
        dòng</summary>
      <div class="sx-vh-list" id="lc-da">${daTra.map((x) => `
        <div class="sx-vh-row"><div class="sx-vh-who">
          <div class="sx-vh-name">${esc(x.ten)} — ${esc(so(x.so, x.dvt))} lô ${esc(x.lo)}${x.hsd
    ? ` (HSD ${esc(ngay(x.hsd))})` : ''}</div>
          <div class="sx-vh-meta">${esc(ngay(x.ngay))} · ${link('Stock Entry', x.phieu)} · cho ${x.chung_tu
    ? `${esc(tenLoai(x.loai))} ${link(x.loai, x.chung_tu)}` : '?'} · ${esc(nguon(x))}</div>
        </div></div>`).join('')}</div></details>` : ''}`;
    than.querySelectorAll('.sx-lc-tra').forEach((b) => b.addEventListener('click', () => moXem(no[+b.dataset.i])));
  }

  // ── Cửa sổ xem trước / trừ tay ──────────────────────────────────────
  async function moXem(g) {
    const m = openModal({ kicker: 'Bán thiếu — lô chờ', title: `Trừ nợ ${g.ten} · ${g.kho}` });
    m.body.innerHTML = '<div class="sx-muted">Đang xem các lô đang có…</div>';
    let x;
    try { x = await call(`${API}xem_tra`, { item: g.item, kho: g.kho }); } catch (e) {
      m.body.innerHTML = `<div class="sx-error-box" id="lc-loi">${esc(e.message)}</div>`;
      return;
    }
    veXem(m, g, x, null);
  }

  function veXem(m, g, x, kq) {
    const phan = x.phan || [];
    const xong = kq && !kq.loi;
    m.body.innerHTML = `
      ${kq && kq.loi ? `<div class="sx-error-box" id="lc-loi">LỖI — đã quay lui, không ghi gì: ${esc(kq.loi)}</div>`
    : ''}
      ${xong ? `<div class="sx-ok-box" id="lc-xong">Đã trừ ${esc(so(kq.xong, g.dvt))} — phiếu xuất trả nợ:
        ${(kq.phieu || []).map((p) => link('Stock Entry', p)).join(', ')}.</div>` : ''}
      <div class="sx-muted">Nợ ${esc(g.ten)} ở kho ${esc(g.kho)}: <b>${esc(so(x.no, g.dvt))}</b>. Trừ vào lô đang
        có, <b>lô mới nhất trước</b> (hàng giao trước khi kho có thường là hàng của đợt làm gần nhất). Bỏ qua lô chờ, lô
        đang thu hồi / chưa duyệt xuất xưởng.</div>
      ${phan.length ? `<div class="sx-field-label">${xong ? 'Đã tính' : 'Sẽ trừ'}</div>
      <div class="sx-vh-list" id="lc-phan">${phan.map((p) => `
        <div class="sx-vh-row"><div class="sx-vh-who"><div class="sx-vh-name">lô ${esc(p.lo)}${p.hsd
    ? ` (HSD ${esc(ngay(p.hsd))})` : ''}</div></div>
        <span class="sx-nv-qty">${esc(so(p.so, g.dvt))}</span></div>`).join('')}</div>`
    : '<div class="sx-muted" id="lc-khong">Kho chưa có lô nào bán được để trừ.</div>'}
      ${x.thieu > 0 ? `<div class="sx-warn-text" id="lc-thieu">Còn thiếu ${esc(so(x.thieu, g.dvt))} — để nợ, trừ tiếp
        khi nhập kho.</div>` : ''}
      ${phan.length && !xong ? `<div class="sx-muted">Mỗi phần trừ là một phiếu xuất từ lô đó, trỏ về chứng từ đã giao
        trước. Lỗi giữa chừng thì không ghi gì.</div>
      <button type="button" class="sx-btn sx-btn-danger sx-btn-big" id="lc-ok">TRỪ ${esc(so(
    phan.reduce((s, p) => s + p.so, 0), g.dvt))}</button>` : ''}
      <button type="button" class="sx-btn" id="lc-dong">Đóng</button>`;
    m.body.querySelector('#lc-dong').addEventListener('click', () => m.close());
    const ok = m.body.querySelector('#lc-ok');
    if (!ok) return;
    ok.addEventListener('click', () => {
      confirm2Step({
        title: `Trừ nợ lô chờ ${g.ten}`,
        message: `Xuất ${phan.map((p) => `${so(p.so, g.dvt)} lô ${p.lo}`).join(', ')} ở kho ${g.kho} để trả nợ lô chờ `
          + '(hàng đã giao trước). Số lô sẽ bớt đúng phần này.',
        confirmLabel: 'TRỪ VÀO LÔ ĐANG CÓ',
        onConfirm: async () => {
          let r;
          try { r = await call(`${API}tra`, { item: g.item, kho: g.kho }); } catch (e) {
            toastErr(e.message); throw e;
          }
          veXem(m, g, x, r);
          if (r.loi) { toastErr(r.loi); return; }
          toast(`Đã trừ ${so(r.xong, g.dvt)} nợ lô chờ ${g.ten}.`);
          tai(true);
        },
      });
    });
  }

  tai();
}
