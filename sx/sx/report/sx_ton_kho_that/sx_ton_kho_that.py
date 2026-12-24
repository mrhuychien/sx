"""Báo cáo Desk "Tồn kho thật" (D262): tồn sổ − nợ lô chờ, theo mã × kho.

Bán thiếu hàng (D261) thì sổ kho không âm: phần thiếu nhập tạm vào lô chờ rồi xuất ngay, nên mọi màn tồn kho của ERPNext
hiện 0. Phần đã bán mà chưa có hàng là NỢ lô chờ — báo cáo này trừ nó ra, nên thấy số âm.

  tồn sổ    Bin.actual_qty — đúng số các màn tồn kho của ERPNext đang hiện.
  nợ        sx.api.lo_cho.so_no — cùng một nguồn với thẻ "Bán thiếu — lô chờ".
  tồn thật  tồn sổ − nợ. Chỉ để XEM: không ghi gì vào sổ kho.

Quyền: vai khai ở tệp .json (Frappe kiểm trước khi gọi execute) + quyền xem báo cáo trên Item.
"""

import frappe
from frappe import _
from frappe.utils import cint, flt

SO_LE = 6


def execute(filters=None):
    f = frappe._dict(filters or {})
    dong = _dong(f)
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


def _ca_nhanh(doctype, ten):
    """Tên + mọi nút con (kho nhóm, nhóm hàng cha)."""
    from frappe.utils.nestedset import get_descendants_of

    return {ten, *get_descendants_of(doctype, ten)}


def _dong(f):
    from sx.api.kiemke import so_vn
    from sx.api.lo_cho import so_no

    khos = _ca_nhanh("Warehouse", f.warehouse) if f.get("warehouse") else None
    loc = {"actual_qty": ("!=", 0)}
    if f.get("item_code"):
        loc["item_code"] = f.item_code
    if khos:
        loc["warehouse"] = ("in", sorted(khos))
    gom = {}
    for b in frappe.get_all("Bin", filters=loc, fields=["item_code", "warehouse", "actual_qty"]):
        gom[(b.item_code, b.warehouse)] = {"ton_so": flt(b.actual_qty, SO_LE), "no": 0.0, "no_tu": None, "ct": {}}
    # Mã bán thiếu thường có tồn sổ 0 (không nằm trong Bin lọc ở trên) — nợ phải tự tạo dòng.
    for n in so_no(item=f.get("item_code") or None):
        if n.con <= 0 or khos and n.kho not in khos:
            continue
        g = gom.setdefault((n.item, n.kho), {"ton_so": 0.0, "no": 0.0, "no_tu": None, "ct": {}})
        g["no"] = flt(g["no"] + n.con, SO_LE)
        g["no_tu"] = min(filter(None, (g["no_tu"], n.luc[:10])))
        g["ct"][n.chung_tu] = flt(g["ct"].get(n.chung_tu, 0) + n.con, SO_LE)

    ma = {}
    if gom:
        ma = {x.name: x for x in frappe.get_all(
            "Item", filters={"name": ("in", sorted({i for i, _k in gom}))},
            fields=["name", "item_name", "stock_uom", "item_group"])}
    nhom = _ca_nhanh("Item Group", f.item_group) if f.get("item_group") else None
    ra = []
    for (item, kho), g in gom.items():
        i = ma.get(item) or frappe._dict()
        if nhom and i.item_group not in nhom:
            continue
        if cint(f.get("chi_no")) and not g["no"]:
            continue
        if not g["ton_so"] and not g["no"]:      # sai số làm tròn của Bin (1e-12)
            continue
        ra.append({
            "item_code": item, "item_name": i.item_name or item, "warehouse": kho, "stock_uom": i.stock_uom,
            "ton_so": g["ton_so"], "no": g["no"], "ton_that": flt(g["ton_so"] - g["no"], SO_LE), "no_tu": g["no_tu"],
            "chung_tu": ", ".join(f"{ten} ({so_vn(q)})" for ten, q in g["ct"].items()),
        })
    # Thiếu nhiều nhất lên đầu, rồi các mã còn nợ mà chưa âm, rồi phần còn lại theo tên.
    return sorted(ra, key=lambda d: (min(d["ton_that"], 0), not d["no"], d["item_name"], d["warehouse"]))
