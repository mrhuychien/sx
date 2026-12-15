"""Mã đăng nhập bằng QR / link của tài khoản xưởng (D81, D257).

Lưu BĂM chứ không lưu mã gốc, đúng như lưu mật khẩu: ai đọc được bảng này cũng không
đăng nhập được bằng nó.

Hai loại (ô `lau_dai`):
  · MỘT LẦN, có hạn (D81) — Quản lý và tài khoản kiêm vai ngoài xưởng. Mã gốc chỉ tồn tại lúc in thẻ. Tờ giấy có QR
    đăng nhập là giấy tờ tuỳ thân: một lần + có hạn giới hạn thiệt hại, và còn để lại dấu ("quét không vào" nghĩa là
    có người quét trước rồi).
  · LÂU DÀI (D257) — tài khoản chỉ có vai ở xưởng. Dùng nhiều lần, đếm lượt (`so_lan`, `lan_cuoi`). Ngoài băm còn giữ
    một bản MÃ HOÁ ở ô Password `ma` (nằm trong __Auth) để quản lý xem lại đúng link đã gửi.
Luật ai được loại nào: sx.api.nguoidung.duoc_link.
"""

import frappe
from frappe.model.document import Document


class SXMaDangNhap(Document):
    pass


def don_ma_cu():
    """Xoá mã MỘT LẦN hết hạn quá 30 ngày (link lâu dài không có het_han nên không dính). Gọi tay khi cần dọn, không gắn scheduler: bảng này
    mỗi lần cấp thẻ mới có một dòng, một xưởng 45 người thì cả năm chưa tới nghìn dòng."""
    cu = frappe.utils.add_days(frappe.utils.nowdate(), -30)
    for ten in frappe.get_all(
        "SX Ma Dang Nhap", filters={"het_han": ("<", cu)}, pluck="name"
    ):
        frappe.delete_doc("SX Ma Dang Nhap", ten, force=True, ignore_permissions=True)
