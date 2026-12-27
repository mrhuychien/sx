// Lịch sử sửa của một ngày ghi hộp (D267) — mở từ màn Ghi hộp, chỉ đọc.
//
// Dùng lúc công nhân khiếu nại sau khi tin đã gửi nhóm: tìm tên → thấy số cũ → số mới, ai đổi, lúc nào. Mặc định chỉ bày
// phần SAU KHI GỬI (chưa gửi thì bày sửa / xoá): cả ngày có hàng trăm dòng ghi mới, bày hết thì không ai dò ra.

import { esc } from '/assets/sx/sx/lib/dom.js';
import { formatNumber } from '/assets/sx/sx/lib/format.js';
import { boDau } from '/assets/sx/sx/lib/ghep.js';
import { openModal } from '/assets/sx/sx/components/modal.js';

const GUI = 'Gửi nhóm';

/** "18:05" (đúng ngày ghi hộp) / "28/12 08:10" (sửa vào ngày khác). */
export function gioSua(luc, ngay) {
  const [d, h] = String(luc || '').split(' ');
  if (d === ngay) return h || '';
  const p = String(d || '').split('-');
  return `${p[2]}/${p[1]} ${h || ''}`.trim();
}

export async function moLichSu({ call, ngay, tenNguoi = () => '', tenHang = (c) => c }) {
  const r = await call('sx.api.lichsughop.danh_sach', { ngay });
  const dong = r.dong || [];
  const d8 = String(ngay || '').split('-');
  const m = openModal({ kicker: `Ghi hộp ngày ${d8.length === 3 ? `${d8[2]}/${d8[1]}/${d8[0]}` : ''}`, title: 'Lịch sử sửa' });
  if (!dong.length) {
    m.body.innerHTML = '<div class="sx-muted" id="ls-rong">Ngày này chưa có lịch sử. Lịch sử chỉ có từ khi app cập nhật bản '
      + 'này — số ghi trước đó không có vết.</div>';
    return m;
  }

  const LOC = {
    gui: { chu: 'Sau khi gửi', chon: (d) => d.sau_gui },
    sua: { chu: 'Sửa, xoá', chon: (d) => d.viec === 'Sửa' || d.viec === 'Xoá' },
    het: { chu: 'Tất cả', chon: () => true },
  };
  const doi = dong.filter((d) => d.viec !== GUI);
  const ten = (d) => tenNguoi(d.nhan_vien) || d.ten_nhan_vien || d.nhan_vien;
  const st = { q: '', loc: dong.some((d) => d.viec === GUI) ? 'gui' : 'sua' };

  const viec = (d) => {
    if (d.muc === 'hop') return `${tenHang(d.san_pham) || d.san_pham}${d.cach_lam ? ` · ${d.cach_lam}` : ''}`;
    if (d.muc === 'an_ca') return 'Ăn ca';
    if (d.muc === 'an_dem') return 'Ăn đêm';
    return `Làm theo giờ${d.don_gia ? ` · ${formatNumber(d.don_gia)} đ/giờ` : ''}`;
  };
  const so = (d, v) => `${formatNumber(v, 2)}${{ hop: ' sp', an_ca: ' suất', an_dem: ' suất' }[d.muc] || ' giờ'}`;
  const veSo = (d) => {
    if (d.viec === 'Thêm') return `+${esc(so(d, d.sau))}`;
    if (d.viec === 'Xoá') return `<s>${esc(so(d, d.truoc))}</s> <span class="sx-ls-xoa">xoá</span>`;
    return `<s>${esc(formatNumber(d.truoc, 2))}</s> → ${esc(so(d, d.sau))}`;
  };

  m.body.innerHTML = `
    <input class="sx-textarea" type="search" id="ls-q" placeholder="Tìm tên công nhân" aria-label="Tìm tên công nhân">
    <div class="sx-ls-loc" role="group" aria-label="Lọc">${Object.entries(LOC).map(([k, x]) => `
      <button type="button" class="sx-btn" data-loc="${k}">${esc(x.chu)} (${doi.filter(x.chon).length})</button>`).join('')}</div>
    <div id="ls-ds"></div>`;
  const o = m.body.querySelector('#ls-ds');

  function ve() {
    m.body.querySelectorAll('[data-loc]').forEach((b) => b.setAttribute('aria-pressed', String(b.dataset.loc === st.loc)));
    const q = boDau(st.q.trim());
    const hop = (d) => LOC[st.loc].chon(d) && (!q || boDau(`${ten(d)} ${d.ten_nhan_vien || ''}`).includes(q));
    const co = doi.some(hop);
    o.innerHTML = `${co ? '' : `<div class="sx-muted" id="ls-khong">${st.loc === 'gui' && !q
      ? (dong.some((d) => d.viec === GUI) ? 'Từ lúc gửi nhóm chưa sửa gì.' : 'Ngày này chưa copy gửi nhóm.')
      : 'Không có thay đổi nào khớp.'}</div>`}
      <div class="sx-vh-list">${dong.filter((d) => d.viec === GUI || hop(d)).map((d) => (d.viec === GUI
      ? `<div class="sx-ls-moc">✓ Copy gửi nhóm ${esc(gioSua(d.luc, ngay))} · ${esc(d.ten_nguoi)}${
        d.ghi_chu ? ` · ${esc(d.ghi_chu.toLowerCase())}` : ''}</div>`
      : `<div class="sx-vh-row sx-ls-dong">
          <div class="sx-vh-who">
            <div class="sx-vh-name">${esc(ten(d))}</div>
            <div class="sx-vh-meta">${esc(viec(d))}</div>
            <div class="sx-vh-meta">${esc(gioSua(d.luc, ngay))} · ${esc(d.ten_nguoi)}${
        d.sau_gui && st.loc !== 'gui' ? ' · <b>sau khi gửi</b>' : ''}</div>
          </div>
          <div class="sx-ls-so">${veSo(d)}</div>
        </div>`)).join('')}</div>`;
  }
  m.body.querySelector('#ls-q').addEventListener('input', (e) => { st.q = e.target.value; ve(); });
  m.body.querySelectorAll('[data-loc]').forEach((b) => b.addEventListener('click', () => { st.loc = b.dataset.loc; ve(); }));
  ve();
  return m;
}
