"""D244: phiếu lương khoán lấy bảo hiểm từ HỒ SƠ công nhân (Employee → "Bảo hiểm", mức trừ / tháng).

Phiếu NHÁP đang có (tạo trước D244 — ô Bảo hiểm trống, trừ khi ai đó gõ tay):
  · bảo hiểm 0 mà hồ sơ có mức → tính lại (lưu lại: controller lấy mức hồ sơ, trừ vào thực nhận);
  · gõ tay ĐÚNG bằng mức hồ sơ → không đụng;
  · gõ tay KHÁC mức hồ sơ → giữ số gõ tay, đánh dấu "Nhập tay bảo hiểm" (bộ phận lương đã quyết số đó cho phiếu này).
Phiếu đã duyệt / đã huỷ: không đụng (lương đã chốt — sửa là việc của người làm lương). Site không có field
custom_bảo_hiểm: không làm gì. Phiếu lỗi khi lưu được in ra, không dừng migrate. Chạy lại vô hại.
"""

import frappe
from frappe.utils import flt

from sx.sx.doctype.sx_phieu_luong.sx_phieu_luong import F_BAO_HIEM_HO_SO, bao_hiem_ho_so


def phan_loai(phieu, muc):
    """Phiếu nháp [{name, employee, bao_hiem}] + {employee: mức hồ sơ} → (tên cần tính lại, tên giữ số gõ tay), theo
    thứ tự gặp. Hàm thuần."""
    tinh, giu = [], []
    for p in phieu:
        bh, m = flt(p["bao_hiem"]), flt(muc.get(p["employee"]))
        if abs(bh - m) < 0.005:
            continue
        (tinh if not bh else giu).append(p["name"])
    return tinh, giu


def execute():
    if not frappe.db.exists("DocType", "SX Phieu Luong") or not frappe.get_meta("Employee").has_field(F_BAO_HIEM_HO_SO):
        return
    phieu = frappe.get_all("SX Phieu Luong", filters={"docstatus": 0, "bao_hiem_tay": 0},
                           fields=["name", "employee", "bao_hiem"], order_by="name asc", limit_page_length=0)
    muc = {e: bao_hiem_ho_so(e) for e in {p["employee"] for p in phieu}}
    tinh, giu = phan_loai(phieu, muc)
    for ten in giu:
        frappe.db.set_value("SX Phieu Luong", ten, "bao_hiem_tay", 1, update_modified=False)
    so, loi = 0, []
    for ten in tinh:
        try:
            frappe.get_doc("SX Phieu Luong", ten).save(ignore_permissions=True)
            so += 1
        except Exception as e:       # một phiếu hỏng không làm hỏng cả lần migrate — ghi ra để người xem
            loi.append(f"{ten}: {e}")
    frappe.db.commit()
    print(f"D244: {so} phiếu lương nháp lấy bảo hiểm theo hồ sơ; {len(giu)} phiếu giữ số gõ tay (đánh dấu Nhập tay)")
    for x in loi:
        print(f"D244: KHÔNG tính lại được {x}")
