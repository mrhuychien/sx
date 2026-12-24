"""Báo cáo Desk "Tồn kho thật" (D262): tồn sổ − nợ lô chờ, theo mã × kho.

Bán thiếu hàng (D261) thì sổ kho không âm: phần thiếu nhập tạm vào lô chờ rồi xuất ngay, nên mọi màn tồn kho của ERPNext
hiện 0. Phần đã bán mà chưa có hàng là NỢ lô chờ — báo cáo này trừ nó ra, nên thấy số âm.

Cách tính ở sx/api/ton_kho.py (`tinh`) — dùng chung với thẻ "Tồn kho thành phẩm" ở tab Nhập kho (D264).

Quyền: vai khai ở tệp .json (Frappe kiểm trước khi gọi execute) + quyền xem báo cáo trên Item.
"""

import frappe
from frappe import _
from frappe.utils import cint


def execute(filters=None):
    from sx.api.ton_kho import tinh

    f = frappe._dict(filters or {})
    dong = tinh(kho=f.get("warehouse"), item=f.get("item_code"), nhom=f.get("item_group"), chi_no=cint(f.get("chi_no")))
    am = sum(1 for d in dong if d["ton_that"] < 0)
    no = sum(1 for d in dong if d["no"] > 0)
    return _cot(), dong, _(
        "Tồn thật = tồn sổ − nợ lô chờ (hàng đã bán khi kho thiếu, chưa trừ vào lô nhập nào). Số ÂM là đang thiếu hàng."
    ), None, [
        {"label": _("Dòng tồn thật âm"), "value": am, "datatype": "Int", "indicator": "Red" if am else "Green"},
        {"label": _("Dòng đang nợ lô chờ"), "value": no, "datatype": "Int", "indicator": "Orange" if no else "Green"},
    ]


def _cot():
    def so(ten, nhan):
        return {"fieldname": ten, "label": nhan, "fieldtype": "Float", "precision": 3, "width": 120}

    return [
        {"fieldname": "item_code", "label": _("Mã hàng"), "fieldtype": "Link", "options": "Item", "width": 180},
        {"fieldname": "item_name", "label": _("Tên hàng"), "fieldtype": "Data", "width": 220},
        {"fieldname": "warehouse", "label": _("Kho"), "fieldtype": "Link", "options": "Warehouse", "width": 170},
        {"fieldname": "stock_uom", "label": _("ĐVT"), "fieldtype": "Link", "options": "UOM", "width": 70},
        so("ton_so", _("Tồn sổ")),
        so("no", _("Nợ lô chờ")),
        so("ton_that", _("Tồn thật")),
        {"fieldname": "no_tu", "label": _("Nợ từ ngày"), "fieldtype": "Date", "width": 110},
        {"fieldname": "chung_tu", "label": _("Chứng từ đã bán thiếu"), "fieldtype": "Data", "width": 320},
    ]
