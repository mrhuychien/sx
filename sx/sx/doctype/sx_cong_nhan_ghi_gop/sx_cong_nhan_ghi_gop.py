from frappe.model.document import Document


class SXCongNhanGhiGop(Document):
    """Một công nhân ăn theo sản lượng được GHI GỘP cả tháng một lần (D249 — vd công nhân rang đỗ): một dòng mang sản
    lượng và số suất ăn ca của cả tháng, nên ngày công = số suất ăn ca. Dòng của SX Settings → ghi_gop_thang; controller
    SX Phieu Luong đọc. Không có logic riêng."""

    pass
