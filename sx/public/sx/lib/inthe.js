// In thẻ QR cho công nhân (D63) — dựng HTML ngay trên máy rồi mở tab in.
//
// QR vẽ bằng vendor/qrcode.js (MIT), không phụ thuộc thư viện Python nào trên site
// và chạy được cả khi mất mạng. Vẽ ra SVG (hình vector) thay vì ảnh: in nét ở mọi độ
// phân giải, không lệ thuộc canvas hay data-URI.
//
// D186: trước đây vẽ bằng <table> ô có MÀU NỀN đen — trình duyệt mặc định KHÔNG in màu
// nền (ô "Đồ hoạ nền" tắt sẵn), nên trên màn hình thấy QR mà in ra tem trắng trơn. Hình
// SVG là nội dung, in ra luôn, không cần bật gì.

import qrcode from '../vendor/qrcode.js';

const VIEN = 4;   // vùng trắng quanh mã, chuẩn QR đòi tối thiểu 4 ô

export function veQR(text, oPx) {
  // Mức sửa lỗi M: chịu được ~15% bẩn/xước — thẻ đeo trong xưởng bột thì cần.
  const qr = qrcode(0, 'M');
  qr.addData(String(text));
  qr.make();
  const n = qr.getModuleCount();
  const m = n + VIEN * 2;
  let d = '';
  for (let y = 0; y < n; y++) {
    for (let x = 0; x < n; x++) {
      if (qr.isDark(y, x)) d += `M${x + VIEN} ${y + VIEN}h1v1h-1z`;
    }
  }
  return `<svg class="qr" xmlns="http://www.w3.org/2000/svg" viewBox="0 0 ${m} ${m}" width="${m * oPx}" `
    + `height="${m * oPx}" shape-rendering="crispEdges"><rect width="${m}" height="${m}" fill="#fff"/>`
    + `<path d="${d}" fill="#000"/></svg>`;
}

const esc = (s) => String(s == null ? '' : s)
  .replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;');

/** Mở một trang HTML dựng sẵn trong tab mới. Trả false nếu bị chặn pop-up. */
function moTrang(html) {
  // Blob thay vì điều hướng: giữ nguyên trang đang nhập liệu (QC hay bị ngắt
  // quãng), và chạy được cả khi mất mạng vì HTML dựng ngay tại máy.
  const url = URL.createObjectURL(new Blob([html], { type: 'text/html' }));
  const w = window.open(url, '_blank');
  setTimeout(() => URL.revokeObjectURL(url), 60000);
  return !!w;
}

const KHUNG = `
 body { font-family: Arial, sans-serif; margin: 8mm; }
 .luoi { display: flex; flex-wrap: wrap; gap: 5mm; }
 @supports not (margin-inline: 0) { .luoi > * { margin: 0 5mm 5mm 0; } }
 .qr { display: block; margin: 0 auto; }
 .huongdan { margin-bottom: 5mm; font-size: 10pt; color: #444; }
 @media print { .huongdan { display: none } }`;

/**
 * Thẻ ĐĂNG NHẬP cho một tài khoản portal (D81, D257).
 *
 * Ba thứ trên một tờ, vì chúng phục vụ ba tình huống khác nhau:
 *   · QR      — quét là vào thẳng. Tài khoản chỉ có vai ở xưởng: link LÂU DÀI, quét bao nhiêu lần cũng được
 *               (e.lau_dai). Quản lý / tài khoản kiêm vai khác: mã MỘT LẦN, có hạn.
 *   · SĐT     — tên đăng nhập, dùng mãi.
 *   · Mật khẩu— đường vào khi không có thẻ trong tay. Chỉ in được lúc vừa tạo / cấp lại (không ai đọc lại được mật
 *               khẩu cũ); in lại thẻ từ màn Link thì ô này nhắc "mật khẩu đang dùng".
 * In mật khẩu ra giấy là đánh đổi có ý thức: xưởng không có email để gửi, mà bắt
 * quản lý đọc mật khẩu qua điện thoại thì sai một ký tự là gọi lại lần nữa.
 */
export function moTrangInDangNhap(ds) {
  const the = ds.map((e) => `
    <div class="the">
      <div class="ten">${esc(e.ten)}</div>
      <div class="vai">${esc(e.nhan_role || '')}</div>
      ${e.link ? veQR(e.link, 3) : ''}
      <div class="nhac">${e.link ? (e.lau_dai ? 'Quét là vào app · dùng được nhiều lần'
    : `Quét để vào lần đầu · dùng được MỘT lần${e.het_han ? ` · hết hạn ${esc(veNgay(e.het_han))}` : ''}`)
    : 'Đăng nhập bằng số điện thoại + mật khẩu'}</div>
      <div class="o">
        <div class="nhan">Số điện thoại</div>
        <div class="gt">${esc(e.sdt)}</div>
        <div class="nhan">Mật khẩu</div>
        ${e.mat_khau ? `<div class="gt mk">${esc(e.mat_khau)}</div>`
    : '<div class="cu">mật khẩu đang dùng — quên thì báo quản lý cấp lại</div>'}
      </div>
      <div class="chan">Giữ tờ này như giữ chìa khoá.</div>
    </div>`).join('');
  const coLauDai = ds.some((e) => e.link && e.lau_dai);
  const coMotLan = ds.some((e) => e.link && !e.lau_dai);

  return moTrang(`<!doctype html><html lang="vi"><head><meta charset="utf-8">
<title>Thẻ đăng nhập</title><style>${KHUNG}
 .the { width: 62mm; border: 1px solid #999; border-radius: 3mm; padding: 4mm;
   text-align: center; page-break-inside: avoid; }
 .ten { font-size: 13pt; font-weight: 700; }
 .vai { font-size: 9pt; color: #555; margin-bottom: 2mm; }
 .nhac { font-size: 7.5pt; color: #555; margin: 1.5mm 0 2mm; line-height: 1.3; }
 .o { border-top: 1px dashed #bbb; padding-top: 2mm; text-align: left; }
 .nhan { font-size: 7.5pt; color: #666; text-transform: uppercase; letter-spacing: .5px; }
 .gt { font-family: monospace; font-size: 12pt; font-weight: 700; margin-bottom: 1.5mm;
   letter-spacing: 1px; word-break: break-all; }
 .gt.mk { font-size: 14pt; }
 .cu { font-size: 8pt; color: #555; margin-bottom: 1.5mm; line-height: 1.3; }
 .chan { margin-top: 2mm; font-size: 7.5pt; color: #888; }
</style></head><body>
<div class="huongdan">Cắt rời từng thẻ, đưa TẬN TAY người dùng — thẻ là chìa khoá, đừng để lại trên bàn.${
  coLauDai ? ' Mã QR quét được nhiều lần: mất thẻ thì bấm Đổi link (hoặc Cấp lại) ở màn Tài khoản để thẻ cũ hết dùng.' : ''}${
  coMotLan ? ' Thẻ ghi "MỘT lần": mã QR chỉ quét được một lần; quét xong vẫn giữ thẻ vì còn số điện thoại và mật khẩu.' : ''}</div>
<div class="luoi">${the}</div>
</body></html>`);
}

/** "2026-09-24 15:00:00" -> "24/09" */
function veNgay(iso) {
  const d = String(iso || '').slice(0, 10).split('-');
  return d.length === 3 ? `${d[2]}/${d[1]}` : String(iso || '');
}

/** Dựng trang in từ [{ten, ma}] và mở tab mới. Trả false nếu bị chặn pop-up. */
export function moTrangInThe(ds) {
  const the = ds.map((e) => `
    <div class="the">
      <div class="ten">${esc(e.ten)}</div>
      ${veQR(e.ma, 3)}
      <div class="ma">${esc(e.ma)}</div>
    </div>`).join('');

  const html = `<!doctype html><html lang="vi"><head><meta charset="utf-8">
<title>Thẻ quét công nhân</title><style>${KHUNG}
 .the { width: 54mm; border: 1px solid #999; border-radius: 3mm; padding: 3mm;
   text-align: center; page-break-inside: avoid; }
 .ten { font-size: 12pt; font-weight: 700; margin-bottom: 2mm;
   white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }
 .ma { font-family: monospace; font-size: 9pt; letter-spacing: 1px; margin-top: 1.5mm; }
</style></head><body>
<div class="huongdan">In thử MỘT thẻ và quét thử trước khi in cả ${ds.length} cái.
 In ở 100% (không "fit to page"), và để chế độ in màu/độ nét cao — QR co giãn lệch
 tỉ lệ là máy quét đọc sai.</div>
<div class="luoi">${the}</div>
</body></html>`;
  return moTrang(html);
}

/**
 * Tem QR dán tại trạm động vật gây hại (W15, D140). ds = [{ma, loai, khu, vi_tri, url}].
 *
 * QR chứa URL chứ không chỉ mã trạm: QC chưa mở app, giơ camera điện thoại lên là vào
 * thẳng phiếu ghi dấu hiệu của trạm đó. Quét trong app cũng nhận (mã cuối URL). Mã trạm
 * in TO bên dưới — tem bẩn, quét không ăn thì gõ mã.
 */
export function moTrangInTram(ds) {
  const the = ds.map((t) => `
    <div class="the">
      <div class="ma">${esc(t.ma)}</div>
      <div class="loai">${esc(t.loai || '')}${t.khu ? ` · ${esc(t.khu)}` : ''}</div>
      ${veQR(t.url, 3)}
      <div class="nhac">Thấy dấu hiệu động vật gây hại → quét mã này, ghi vào app</div>
    </div>`).join('');
  return moTrang(`<!doctype html><html lang="vi"><head><meta charset="utf-8">
<title>Tem trạm động vật gây hại</title><style>${KHUNG}
 .the { width: 46mm; border: 1px solid #999; border-radius: 3mm; padding: 3mm;
   text-align: center; page-break-inside: avoid; }
 .ma { font-size: 22pt; font-weight: 800; letter-spacing: 2px; line-height: 1; }
 .loai { font-size: 8pt; color: #444; margin: 1mm 0 1.5mm; white-space: nowrap;
   overflow: hidden; text-overflow: ellipsis; }
 .nhac { font-size: 7pt; color: #555; margin-top: 1.5mm; line-height: 1.25; }
</style></head><body>
<div class="huongdan">${ds.length} tem. In ở 100%, quét thử MỘT tem bằng camera điện thoại
 trước khi cắt dán. Dán nơi khô, ngang tầm mắt; tem ướt / bẩn thì in lại tem đó.</div>
<div class="luoi">${the}</div>
</body></html>`);
}
