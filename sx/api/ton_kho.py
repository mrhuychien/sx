"""Tồn kho THẬT theo mã × kho (D262, D264): tồn sổ − nợ lô chờ.

Bán thiếu hàng (D261) thì sổ kho không âm: phần thiếu nhập tạm vào lô chờ rồi xuất ngay, nên màn tồn kho của ERPNext hiện
0. Phần đã bán mà chưa có hàng là NỢ lô chờ — trừ nó ra thì thấy số âm.

  tồn sổ    Bin.actual_qty — đúng số các màn tồn kho của ERPNext đang hiện.
  nợ        sx.api.lo_cho.so_no — cùng một nguồn với thẻ "Bán thiếu — lô chờ".
  tồn thật  tồn sổ − nợ. Chỉ để XEM: không ghi gì vào sổ kho.

Dùng ở báo cáo Desk "Tồn kho thật" (mọi mã) và thẻ "Tồn kho thành phẩm" đầu tab Nhập kho (thành phẩm).
"""

import frappe
from frappe.utils import flt

CARD = "tonkho"
SO_LE = 6


def _ca_nhanh(doctype, ten):
    """Tên + mọi nút con (kho nhóm, nhóm hàng cha)."""
    from frappe.utils.nestedset import get_descendants_of

    return {ten, *get_descendants_of(doctype, ten)}


def tinh(kho=None, item=None, nhom=None, chi_no=False):
    """[{item_code, item_name, warehouse, stock_uom, ton_so, no, ton_that, no_tu, chung_tu}] — mỗi (mã, kho) một dòng."""
    from sx.api.kiemke import so_vn
    from sx.api.lo_cho import so_no

    khos = _ca_nhanh("Warehouse", kho) if kho else None
    loc = {"actual_qty": ("!=", 0)}
    if item:
        loc["item_code"] = item
    if khos:
        loc["warehouse"] = ("in", sorted(khos))
    gom = {}
    for b in frappe.get_all("Bin", filters=loc, fields=["item_code", "warehouse", "actual_qty"]):
        gom[(b.item_code, b.warehouse)] = {"ton_so": flt(b.actual_qty, SO_LE), "no": 0.0, "no_tu": None, "ct": {}}
    # Mã bán thiếu thường có tồn sổ 0 (không nằm trong Bin lọc ở trên) — nợ phải tự tạo dòng.
    for n in so_no(item=item or None):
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
    nhoms = _ca_nhanh("Item Group", nhom) if nhom else None
    ra = []
    for (m, k), g in gom.items():
        i = ma.get(m) or frappe._dict()
        if nhoms and i.item_group not in nhoms:
            continue
        if chi_no and not g["no"]:
            continue
        if not g["ton_so"] and not g["no"]:      # sai số làm tròn của Bin (1e-12)
            continue
        ra.append({
            "item_code": m, "item_name": i.item_name or m, "warehouse": k, "stock_uom": i.stock_uom,
            "ton_so": g["ton_so"], "no": g["no"], "ton_that": flt(g["ton_so"] - g["no"], SO_LE), "no_tu": g["no_tu"],
            "chung_tu": ", ".join(f"{ten} ({so_vn(q)})" for ten, q in g["ct"].items()),
        })
    # Thiếu nhiều nhất lên đầu, rồi các mã còn nợ mà chưa âm, rồi phần còn lại theo tên.
    return sorted(ra, key=lambda d: (min(d["ton_that"], 0), not d["no"], d["item_name"], d["warehouse"]))


@frappe.whitelist()
def danh_sach():
    """Thẻ "Tồn kho thành phẩm" (tab Nhập kho): tồn thật của thành phẩm ở mọi kho, thiếu nhiều nhất trước."""
    from sx.config.roles import guard_card
    from sx.utils import items_tp

    guard_card(CARD)
    tp = {i.name for i in items_tp(["name"])}
    # Mã còn nợ thì luôn kể, dù đã ngừng dùng / đổi nhóm: giấu là mất cảnh báo.
    return {"dong": [{"item": d["item_code"], "ten": d["item_name"], "kho": d["warehouse"], "dvt": d["stock_uom"] or "",
                      "ton_so": d["ton_so"], "no": d["no"], "ton_that": d["ton_that"], "no_tu": d["no_tu"],
                      "chung_tu": d["chung_tu"]} for d in tinh() if d["item_code"] in tp or d["no"]]}
