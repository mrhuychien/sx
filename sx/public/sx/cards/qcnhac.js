// Card "QC đang treo việc gì" trên màn Quản lý (#/quanly).
//
// Cùng một danh sách với hộp nhắc trong màn QC, cố ý: quản lý và QC phải nhìn
// thấy ĐÚNG MỘT bản. Hai bản khác nhau là cách sinh ra cuộc cãi nhau "tôi có
// thấy gì đâu" — và người thua luôn là tờ hồ sơ.
//
// Không có việc treo thì card TỰ ẨN. Một thẻ "mọi thứ ổn" nằm trên đầu dashboard
// mỗi ngày sẽ dạy mắt bỏ qua đúng vùng đó, rồi hôm có việc thật cũng bỏ qua nốt.

import { el } from '../lib/dom.js';
import { veNhac } from '../components/qcui.js';

export async function render({ container, call }) {
  container.className = 'sx-card';
  container.style.display = 'none';
  let nh = null;
  try {
    nh = await call('sx.api.qc.nhac');
  } catch (e) {
    // Chưa migrate module QC / chưa có quyền: im lặng ẩn card, đừng làm hỏng
    // cả màn Quản lý vì một khối phụ.
    return;
  }
  const ds = (nh && nh.ds) || [];
  const hop = veNhac(ds, { tieu_de: `QC đang treo ${ds.length} việc` });
  if (!hop) return;
  container.style.display = '';
  container.appendChild(hop);
  // W22 (D148): Giám đốc xem đèn từng mảng hồ sơ ở Tổng quan ATTP — D176: trang đầu của màn ISO.
  const nut = el('div');
  [['#/iso', 'TỔNG QUAN ATTP'], ['#/qc', 'MỞ MÀN QC']].forEach(([href, ten]) => {
    const a = el('a', 'sx-btn sx-btn-ghost', ten);
    a.href = href;
    a.style.cssText = 'text-align:center;text-decoration:none';
    nut.appendChild(a);
  });
  // lưới, không phải flex: gap của khung flex chỉ có từ iOS 14.5
  nut.style.cssText = 'display:grid;grid-template-columns:1fr 1fr;gap:var(--sx-s2);margin-top:var(--sx-s3)';
  container.appendChild(nut);
}
