"""Lô thành phẩm CŨ chưa có HSD (W05, D131) — thẻ "Lô cũ chưa có HSD".

Trước D114 lô thành phẩm vào kho không mang HSD; trước D131 lô sinh theo NGÀY NHẬP
chứ không theo HSD. Lô không HSD thì truy xuất theo HSD in trên hộp không ra, xuất
FEFO và báo cận date bỏ sót. Thẻ này liệt kê các lô đó — lô còn tồn trước — kèm HSD
GỢI Ý = NSX (hoặc ngày tạo lô) + hạn dùng của mã; người soát theo bao bì rồi ghi.

Không tự ghi hàng loạt ở patch: HSD in trên hộp là sự thật, gợi ý chỉ là ước tính
(lô cũ sinh theo ngày NHẬP, có thể chứa hàng đóng vài ngày khác nhau).
Không ghi đè HSD đã có: thẻ chỉ điền chỗ TRỐNG.

═══ DỌN LÔ ĐÃ HẾT HÀNG (D258) ═══
Lô đã bán hết thì không còn hộp nào để soát — HSD ước tính (NSX / ngày nhập + hạn dùng) là thứ tốt nhất còn có, và
để trống thì truy xuất theo HSD của khách đã mua không bao giờ ra lô đó. `don` ghi HSD ước tính cho MỌI lô như vậy
trong một lần bấm (không giới hạn 500 dòng của danh sách), ghi rõ trên lô đó là số ước tính.

`don` KHÔNG đụng:
  · lô còn hàng ở bất kỳ kho nào — phải đếm theo HSD in trên hộp (thẻ Kiểm kê), một lô cũ có thể lẫn nhiều HSD;
  · lô đang âm ở kho nào đó — sổ đang lệch, sửa sổ trước;
  · lô của mã chưa khai hạn dùng — không có gì để ước tính;
  · lô "tồn cũ" `…-TONCU` (D191) — CỐ Ý không có HSD: hàng chưa rõ HSD ở cửa hàng / xưởng, và lô còn được dùng lại
    để nhận hàng chưa rõ HSD về sau (lo_cu.py). Ghi một HSD lên lô đó thì tới ngày ấy ERPNext coi cả lô là hết hạn —
    cửa hàng không bán được. Vì thế lô tồn cũ cũng không nằm trong danh sách của thẻ và `dat_hsd` từ chối nó.
  · lô chờ `…-CHO` (D261, lo_cho.py) — cũng CỐ Ý không HSD (phần bán khi kho thiếu, tồn luôn về 0): không nằm trong
    danh sách, `don` bỏ qua, `dat_hsd` từ chối.
"Hết hàng" tính theo SỔ KHO (ton_cac_lo — từng kho), không tin riêng ô batch_qty của lô: hai số lệch nhau thì coi
như còn hàng, không đụng.
"""

import json

import frappe
from frappe import _
from frappe.utils import cint, flt, getdate, nowdate

from sx.config.roles import guard_card
from sx.utils import hsd_tu_nsx, items_tp, la_lo_cho, la_lo_ton_cu, nap_cong_bo, ton_cac_lo

CARD = "lohsd"
TOI_DA = 500
EPS = 1e-6
COT_LO = ["name", "item", "item_name", "manufacturing_date", "batch_qty", "creation", "stock_uom"]


def _lo_trong(tp, ca_het_hang=False):
    if not tp:
        return []
    loc = {"item": ("in", tp), "expiry_date": ("is", "not set")}
    if not ca_het_hang:
        loc["batch_qty"] = (">", 0)
    ds = frappe.get_all("Batch", filters=loc, fields=COT_LO, order_by="creation asc", limit=TOI_DA)
    return [b for b in ds if not la_lo_ton_cu(b.name) and not la_lo_cho(b.name)]   # tồn cũ / lô chờ: docstring


def _nsx(b):
    return b.get("manufacturing_date") or (getdate(b.get("creation")) if b.get("creation") else None)


@frappe.whitelist()
def danh_sach(ca_het_hang=0):
    """Lô TP chưa có HSD: mặc định chỉ lô CÒN TỒN (cái cần trước); `ca_het_hang=1`
    thêm lô đã bán hết (vẫn cần HSD để truy xuất khách đã mua). Không kể lô tồn cũ (`ton_cu` = số lô tồn cũ đang
    còn hàng, để thẻ nói rõ vì sao chúng không nằm đây)."""
    guard_card(CARD)
    tp = [i.name for i in items_tp(["name"])]
    ds = _lo_trong(tp, bool(cint(ca_het_hang)))
    nap_cong_bo(list({b.item for b in ds}))
    rows = []
    for b in ds:
        nsx = _nsx(b)
        rows.append({
            "batch": b.name, "item": b.item, "ten": b.item_name or b.item,
            "nsx": str(getdate(nsx)), "co_nsx": bool(b.manufacturing_date),
            "ton": flt(b.batch_qty, 3), "dvt": b.stock_uom or "",
            # Gợi ý = NSX + hạn dùng của mã (W28). None = mã chưa khai hạn dùng.
            "goi_y": hsd_tu_nsx(b.item, nsx),
        })
    rows.sort(key=lambda r: (r["ton"] <= 0, r["nsx"], r["ten"]))
    trong = frappe.get_all("Batch", filters={"item": ("in", tp), "expiry_date": ("is", "not set")},
                           fields=["name", "batch_qty"], limit_page_length=0) if tp else []
    return {
        "rows": rows,
        "con_ton": sum(1 for r in rows if r["ton"] > 0),
        "het_hang": sum(1 for b in trong if flt(b.batch_qty) <= 0 and not la_lo_ton_cu(b.name)
                        and not la_lo_cho(b.name)),
        "ton_cu": sum(1 for b in trong if flt(b.batch_qty) > 0 and la_lo_ton_cu(b.name)),
    }


@frappe.whitelist()
def dat_hsd(rows):
    """Ghi HSD cho các lô cũ. `rows` = [{batch, hsd}]. Chỉ điền lô CHƯA có HSD."""
    guard_card(CARD)
    rows = json.loads(rows) if isinstance(rows, str) else (rows or [])
    tp = {i.name for i in items_tp(["name"])}
    xong, loi = [], []
    for r in rows:
        b, h = r.get("batch"), r.get("hsd")
        if not b or not h:
            continue
        info = frappe.db.get_value("Batch", b, ["item", "item_name", "manufacturing_date",
                                                "expiry_date", "creation"], as_dict=True)
        if not info:
            loi.append(_("Không thấy lô {0}.").format(b))
            continue
        ten = info.item_name or info.item
        if info.item not in tp:
            loi.append(_("{0}: không phải thành phẩm.").format(ten))
            continue
        if la_lo_ton_cu(b):
            loi.append(_("{0}: {1} là lô tồn cũ (hàng chưa rõ HSD, nhiều HSD lẫn nhau) — không ghi một HSD cho "
                         "cả lô.").format(ten, b))
            continue
        if la_lo_cho(b):
            loi.append(_("{0}: {1} là lô chờ (bán khi kho thiếu hàng, trừ vào lô nhập sau) — cố ý không có HSD.")
                       .format(ten, b))
            continue
        if info.expiry_date:
            loi.append(_("{0}: lô đã có HSD {1} — không ghi đè.").format(
                ten, frappe.utils.formatdate(info.expiry_date)))
            continue
        # Lô không có NSX thì so với ngày tạo lô — HSD trước cả ngày hàng vào kho là gõ nhầm.
        nsx = info.manufacturing_date or (getdate(info.creation) if info.creation else None)
        if nsx and getdate(h) <= getdate(nsx):
            loi.append(_("{0}: HSD {1} không sau ngày sản xuất / nhập {2}.").format(
                ten, frappe.utils.formatdate(h), frappe.utils.formatdate(nsx)))
            continue
        frappe.db.set_value("Batch", b, "expiry_date", str(getdate(h)))
        xong.append(b)
    return {"xong": len(xong), "loi": loi}


# ───────────────────────────────────────────── dọn lô đã hết hàng (D258) ──


def _phan_loai():
    """Mọi lô thành phẩm chưa có HSD (không giới hạn số dòng), chia theo việc `don` làm được:
      ghi    — đã hết hàng ở mọi kho, tính được HSD ước tính → `don` ghi
      tay    — đã hết hàng nhưng mã chưa khai hạn dùng → không ước tính được
      con    — còn hàng (sổ kho còn ở kho nào đó, hoặc ô batch_qty của lô còn > 0) → phải đếm
      am     — đang âm ở kho nào đó → sổ lệch, không đụng
      ton_cu — lô tồn cũ `…-TONCU` → cố ý không có HSD
    Mỗi dòng: {batch, item, ten, dvt, nsx, co_nsx, hsd, kho: [{kho, so}]}."""
    ra = {"ghi": [], "tay": [], "con": [], "am": [], "ton_cu": []}
    tp = [i.name for i in items_tp(["name"])]
    if not tp:
        return ra
    ds = frappe.get_all("Batch", filters={"item": ("in", tp), "expiry_date": ("is", "not set")},
                        fields=COT_LO, order_by="creation asc", limit_page_length=0)
    nap_cong_bo(list({b.item for b in ds}))
    theo_lo = {}
    for (lo, kho), so in ton_cac_lo([b.name for b in ds]).items():
        if abs(flt(so)) > EPS:
            theo_lo.setdefault(lo, []).append({"kho": kho, "so": flt(so, 3)})
    for b in ds:
        if la_lo_cho(b.name):
            continue                      # lô chờ (D261): cố ý không HSD, tồn luôn về 0 — không phải lô cũ
        kho = sorted(theo_lo.get(b.name, []), key=lambda x: x["kho"] or "")
        nsx = _nsx(b)
        dong = {"batch": b.name, "item": b.item, "ten": b.item_name or b.item, "dvt": b.stock_uom or "",
                "nsx": str(getdate(nsx)) if nsx else "", "co_nsx": bool(b.manufacturing_date), "hsd": None,
                "kho": kho}
        if la_lo_ton_cu(b.name):
            nhom = "ton_cu"
        elif any(x["so"] < 0 for x in kho):
            nhom = "am"
        elif kho or flt(b.batch_qty) > EPS:
            # Sổ kho hết mà ô batch_qty của lô còn số (hai số lệch nhau): coi như còn hàng — không đụng.
            if not kho:
                dong["kho"] = [{"kho": "", "so": flt(b.batch_qty, 3)}]
            nhom = "con"
        else:
            dong["hsd"] = hsd_tu_nsx(b.item, nsx)
            nhom = "ghi" if dong["hsd"] else "tay"
        ra[nhom].append(dong)
    return ra


@frappe.whitelist()
def don_xem():
    """Xem trước việc dọn: lô nào sẽ được ghi HSD ước tính, lô nào để nguyên và vì sao. Không ghi gì."""
    guard_card(CARD)
    return _phan_loai()


@frappe.whitelist()
def don():
    """Dọn: ghi HSD ước tính cho mọi lô thành phẩm ĐÃ HẾT HÀNG chưa có HSD. Phân loại tính lại ngay lúc bấm (lô
    vừa có hàng trở lại giữa lúc xem và lúc bấm thì không bị ghi). Trên lô ghi rõ đây là số ước tính."""
    guard_card(CARD)
    nhom = _phan_loai()
    hom_nay = getdate(nowdate()).strftime("%d/%m/%Y")
    xong = []
    for r in nhom["ghi"]:
        ghi_chu = _("HSD ước tính lúc dọn lô {0} ({1}): {2} {3} + hạn dùng của mã — lô đã hết hàng, không còn hộp "
                    "để soát theo bao bì.").format(
            hom_nay, frappe.session.user, _("NSX") if r["co_nsx"] else _("ngày nhập"),
            getdate(r["nsx"]).strftime("%d/%m/%Y"))
        cu = (frappe.db.get_value("Batch", r["batch"], "description") or "").strip()
        frappe.db.set_value("Batch", r["batch"], {
            "expiry_date": str(getdate(r["hsd"])),
            "description": f"{cu}\n{ghi_chu}" if cu else ghi_chu,
        })
        xong.append(r["batch"])
    return {"xong": len(xong), "lo": xong,
            "con_lai": {k: len(nhom[k]) for k in ("tay", "con", "am", "ton_cu")}}
