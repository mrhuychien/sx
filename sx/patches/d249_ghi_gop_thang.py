"""D249: công nhân rang đỗ HR-EMP-00064 ăn theo sản lượng, cuối tháng ghi GỘP một lần — ngày công = số suất ăn ca.

Hỏi 03/12/2026: "nhân sự HR-EMP-00064 là công nhân rang đỗ ăn theo sản lượng. Cuối tháng tổng hợp ghi 1 lần sản lượng
và ăn ca. Nhân sự này tính số lượng ăn ca bằng số ngày công để xét chuyên cần".
1. Ghi một dòng vào SX Settings → "Công nhân ghi gộp cả tháng" (bảng mới của D249) — deploy xong là áp dụng, khỏi mở
   Desk. Site không có nhân viên mã đó: không ghi. Đã có dòng: thôi. In ra HỌ TÊN vừa thêm để người deploy đối chiếu.
2. Tính lại phiếu lương NHÁP của người đó (vd phiếu tháng 11 ghi gộp cuối tháng, chưa duyệt): ngày công đang là 1 →
   theo số suất ăn ca, chuyên cần / hỗ trợ ngày công tính lại theo. Phiếu đã duyệt / đã huỷ: không đụng.
Phiếu lỗi khi lưu được in ra, không dừng migrate. Chạy lại vô hại.
"""

import frappe

MA = "HR-EMP-00064"
BANG = "ghi_gop_thang"


def execute():
    if not frappe.db.exists("DocType", "SX Settings") or not frappe.get_meta("SX Settings").has_field(BANG):
        return
    ten = frappe.db.get_value("Employee", MA, "employee_name")
    if ten is None:
        print(f"D249: site không có nhân viên {MA} — không thêm ai vào bảng ghi gộp cả tháng")
        return
    s = frappe.get_doc("SX Settings")
    if not any(r.get("employee") == MA for r in (s.get(BANG) or [])):
        s.append(BANG, {"employee": MA, "ten_nhan_vien": ten})
        s.flags.ignore_permissions = True
        try:
            s.save()                    # lưu cả doc: có lịch sử phiên bản
        except Exception as e:          # SX Settings đang có ô sai (validate chặn) — không làm hỏng cả lần migrate
            print(f"D249: KHÔNG ghi được {ten} ({MA}) vào SX Settings: {e}. Thêm tay ở SX Settings → Công nhân ghi "
                  "gộp cả tháng.")
            return
        frappe.clear_document_cache("SX Settings", "SX Settings")
        print(f"D249: đã thêm {ten} ({MA}) vào SX Settings → Công nhân ghi gộp cả tháng (ngày công = số suất ăn ca)")
    if not frappe.db.exists("DocType", "SX Phieu Luong"):
        return
    for p in frappe.get_all("SX Phieu Luong", filters={"employee": MA, "docstatus": 0},
                            fields=["name", "ngay_cong", "chuyen_can"], order_by="name asc", limit_page_length=0):
        try:
            d = frappe.get_doc("SX Phieu Luong", p["name"])
            d.save(ignore_permissions=True)
            print(f"D249: tính lại phiếu nháp {p['name']}: ngày công {p['ngay_cong'] or 0:g} → {d.ngay_cong or 0:g}, "
                  f"chuyên cần {p['chuyen_can'] or 0:,.0f} → {d.chuyen_can or 0:,.0f}")
        except Exception as e:          # một phiếu hỏng không làm hỏng cả lần migrate — ghi ra để người xem
            print(f"D249: KHÔNG tính lại được {p['name']}: {e}")
