from frappe.model.document import Document


class SXCongNhatGhiHop(Document):
    """Một người NGOÀI nhóm công khoán (công nhật) vẫn hiện ở bảng ghi hộp (D248) — có ngày làm khoán, hộp ghi đúng tên.
    Dòng của SX Settings → them_ghi_hop; sx.api.portal._nhan_vien_vao_hop đọc. Không có logic riêng."""

    pass
