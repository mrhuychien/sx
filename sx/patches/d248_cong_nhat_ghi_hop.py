"""D248: thêm công nhật Đào Quang Thông (HR-EMP-00078) vào bảng ghi hộp công khoán.

Hỏi 03/12/2026: "thêm công nhân bên công nhật vào phần ghi hộp công khoán — Đào Quang Thông, HR-EMP-00078 · Công nhật".
Ghi một dòng vào SX Settings → "Công nhật thêm vào bảng ghi hộp" (bảng mới của D248) để deploy xong là màn Ghi hộp có
anh Thông, khỏi phải mở Desk. Người sau: thêm dòng ở SX Settings, không cần patch.

Không ghi (in ra lý do) khi: site không có nhân viên mã đó, hoặc mã đó trên site mang TÊN KHÁC (site thử / dữ liệu
khác — thêm nhầm người vào bảng trả lương khoán thì tệ hơn là không thêm). Đã có dòng thì thôi. Chạy lại vô hại.
"""

import unicodedata

import frappe

MA, TEN = "HR-EMP-00078", "Đào Quang Thông"
BANG = "them_ghi_hop"


def _chuan(s):
    return " ".join(unicodedata.normalize("NFC", str(s or "")).lower().split())


def execute():
    if not frappe.db.exists("DocType", "SX Settings") or not frappe.get_meta("SX Settings").has_field(BANG):
        return
    ten = frappe.db.get_value("Employee", MA, "employee_name")
    if ten is None:
        print(f"D248: site không có nhân viên {MA} — không thêm ai vào bảng ghi hộp")
        return
    if _chuan(ten) != _chuan(TEN):
        print(f"D248: {MA} trên site là \"{ten}\", không phải \"{TEN}\" — KHÔNG thêm. Thêm tay ở SX Settings → "
              "Công nhật thêm vào bảng ghi hộp.")
        return
    s = frappe.get_doc("SX Settings")
    if any(r.get("employee") == MA for r in (s.get(BANG) or [])):
        return
    s.append(BANG, {"employee": MA, "ten_nhan_vien": ten})
    s.flags.ignore_permissions = True
    try:
        s.save()                        # lưu cả doc: có lịch sử phiên bản
    except Exception as e:              # SX Settings đang có ô sai (validate chặn) — không làm hỏng cả lần migrate
        print(f"D248: KHÔNG ghi được {TEN} ({MA}) vào SX Settings: {e}. Thêm tay ở SX Settings → Công nhật thêm vào "
              "bảng ghi hộp.")
        return
    frappe.clear_document_cache("SX Settings", "SX Settings")
    print(f"D248: đã thêm {ten} ({MA}) vào SX Settings → Công nhật thêm vào bảng ghi hộp")
