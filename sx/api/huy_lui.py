"""Huỷ hoá đơn bán / phiếu giao đã bị phiếu KIỂM KÊ (Stock Reconciliation) ghi SAU khoá lại (D259).

Ca thật (12/2026): huỷ hoá đơn bán lô TLT-HSD180927 ở Thành phẩm - HGC → ERPNext: "Since the stock reconciliation
exists for future dates, cancel it first…" (MAT-RECO-2026-00038); huỷ phiếu kiểm kê đó → "Batch No TLT-HSD180927 …
has negative stock of quantity -40.0". Hai cửa cùng đóng:
  · ERPNext 16 (SerialandBatchBundle.check_future_entries_exists): lô đã có phiếu Stock Reconciliation ghi sau thì mọi
    chứng từ ghi lùi trước nó trên lô đó, kho đó — kể cả HUỶ — bị chặn. Phiếu kiểm kê chốt cứng số của lô tại giờ đó
    (= số đếm); huỷ hoá đơn trước đó là trả hàng về lô ở ngày cũ, ERPNext không biết số đếm đã gồm hàng đó chưa.
  · Huỷ phiếu kiểm kê là bỏ phần nó đã cộng vào lô (số đếm − số sổ), mà sau giờ kiểm kê đã bán tiếp theo số đếm →
    lô âm.

Lệnh này gỡ theo hai bước (đúng thứ tự ERPNext cho phép), cả hai có XEM TRƯỚC:

  MỞ (mo): với mỗi phiếu kiểm kê chặn — tìm cả chuỗi: phiếu kiểm kê ghi sau trên CÙNG lô của phiếu đó cũng phải huỷ
  trước nó — từ phiếu MỚI NHẤT về cũ:
    1. phiếu NHẬP TẠM (Material Receipt) đúng phần phiếu kiểm kê đã cộng vào từng lô / mã, ghi 1 giây SAU giờ phiếu
       kiểm kê → huỷ phiếu kiểm kê không làm lô âm;
    2. huỷ phiếu kiểm kê;
  rồi 3. huỷ hoá đơn. Số đếm của từng phiếu kiểm kê ghi lại trong một bình luận trên hoá đơn.
  Tất cả trong MỘT lần: lỗi ở đâu (hoá đơn đã thanh toán, phiếu nào đó không huỷ được…) thì quay lui, không ghi gì.

  (Người dùng) Amend hoá đơn trên Desk, sửa, Submit — giữ lô cũ: lô khác mà có phiếu kiểm kê ghi sau thì vẫn bị chặn.
  Không làm lại hoá đơn thì bỏ qua bước này.

  KHOÁ (khoa): với mỗi phiếu kiểm kê đã huỷ, từ CŨ tới mới: lập lại phiếu kiểm kê (Amend: <tên>-1) ĐÚNG giờ cũ, ĐÚNG
  số đếm cũ, rồi huỷ phiếu nhập tạm của nó. Số đếm là hàng thật lúc đếm → tồn từ giờ kiểm kê trở đi y như trước; chỉ
  phần chênh kiểm kê (giá trị điều chỉnh kho) tính lại theo hoá đơn đã sửa. Số đếm khớp sổ (hoá đơn huỷ đúng phần chênh,
  không làm lại) thì ERPNext không nhận phiếu không có dòng nào đổi → không lập lại, chỉ huỷ phiếu nhập tạm.
  Hoá đơn sửa còn NHÁP → không khoá (khoá xong không ghi lùi trước phiếu kiểm kê được nữa).

KHÔNG làm (chỉ báo, làm tay): hoá đơn chưa gửi / đã huỷ / không trừ kho (huỷ bình thường); hoá đơn gộp từ POS (huỷ phiếu
đóng ca); không có phiếu kiểm kê nào chặn; phiếu kiểm kê "Adjustment Entry"; mã có số serial.
Giữa hai bước: các lô trong danh sách có thêm phần nhập tạm — đừng bán / chuyển chúng tới khi khoá xong.

TRÊN WEB (D260): thẻ "Huỷ hoá đơn bị kiểm kê khoá" ở màn Quản lý (chỉ quản lý — CARD_ROLES["huylui"]) — tìm hoá đơn,
xem trước, HUỶ HOÁ ĐƠN (bước mở), danh sách hoá đơn đang chờ KHOÁ LẠI. Gọi đúng xu_ly_mo / xu_ly_khoa như lệnh bench.

Chạy bằng bench (cùng việc, cho quản trị):
  bench --site <site> execute sx.api.huy_lui.mo --kwargs "{'hoa_don': 'ACC-SINV-2026-00123'}"              # xem trước
  bench --site <site> execute sx.api.huy_lui.mo --kwargs "{'hoa_don': 'ACC-SINV-2026-00123', 'chay': 1}"   # làm thật
  bench --site <site> execute sx.api.huy_lui.khoa --kwargs "{'hoa_don': 'ACC-SINV-2026-00123'}"            # xem trước
  bench --site <site> execute sx.api.huy_lui.khoa --kwargs "{'hoa_don': 'ACC-SINV-2026-00123', 'chay': 1}"
  # phiếu giao hàng: thêm 'loai': 'Delivery Note'
Hàm KHÔNG BAO GIỜ ném lỗi ra ngoài: `bench execute` gặp lỗi sẽ gọi lại hàm lần nữa (frappe/commands/utils.py).
Gọi từ code: xu_ly_mo(...) / xu_ly_khoa(...) — cùng tham số, trả dict.
"""

import json
import re
from datetime import timedelta

import frappe
from frappe import _
from frappe.utils import cint, flt, get_datetime

RECO = "Stock Reconciliation"
CARD = "huylui"
LOAI = ("Sales Invoice", "Delivery Note")
MUC_DICH = ("Stock Reconciliation", "Opening Stock")
DAU = "sx-huy-lui"                       # dấu của bình luận ghi nhớ trên hoá đơn
GHI_CHU = "Nhập tạm để huỷ hoá đơn ghi lùi (D259)"
EPS = 1e-6


def _tham_so(kq, chay=False):
    """--kwargs của lệnh bench in ra cho người dùng chép."""
    x = f"'hoa_don': '{kq['hoa_don']}'"
    if kq["loai"] != "Sales Invoice":
        x += f", 'loai': '{kq['loai']}'"
    return "{" + x + (", 'chay': 1" if chay else "") + "}"


def _sach(e):
    return " ".join(re.sub(r"<[^>]+>", " ", str(e)).split())


def _lo_cua(vt, vn):
    """Dòng lô (Serial and Batch Entry) còn hiệu lực của một chứng từ — đúng bảng ERPNext dùng khi kiểm phiếu kiểm kê
    ghi sau."""
    return frappe.db.sql("""
        select e.item_code as item, e.warehouse as kho, e.batch_no as lo, e.qty as q, e.posting_datetime as luc,
               e.type_of_transaction as kieu, e.parent as goi
          from `tabSerial and Batch Entry` e
         where e.voucher_type = %(vt)s and e.voucher_no = %(vn)s and e.docstatus = 1 and e.is_cancelled = 0
           and e.type_of_transaction in ('Inward', 'Outward') and ifnull(e.batch_no, '') != ''""",
                         {"vt": vt, "vn": vn}, as_dict=True)


def _reco_sau(item, kho, lo, luc):
    """Phiếu kiểm kê đã gửi có lô này ở kho này ghi SAU `luc` — như check_future_entries_exists."""
    return frappe.db.sql("""
        select distinct e.voucher_no as ten, e.posting_datetime as luc
          from `tabSerial and Batch Entry` e
         where e.voucher_type = 'Stock Reconciliation' and e.docstatus = 1 and e.is_cancelled = 0
           and e.type_of_transaction in ('Inward', 'Outward') and e.item_code = %(i)s and e.warehouse = %(w)s
           and e.batch_no = %(b)s and e.posting_datetime > %(l)s""",
                         {"i": item, "w": kho, "b": lo, "l": str(luc)}, as_dict=True)


def _chuoi(dong):
    """Mọi phiếu kiểm kê phải huỷ để huỷ được chứng từ có các dòng lô `dong`: phiếu ghi sau trên lô của chứng từ, và
    (vì huỷ phiếu kiểm kê cũng bị chặn y như vậy) phiếu ghi sau trên lô của các phiếu đó. Mới nhất trước."""
    gap, hang = {}, [(d.item, d.kho, d.lo, d.luc) for d in dong]
    xet = set()
    while hang:
        k = hang.pop()
        if k in xet:
            continue
        xet.add(k)
        for r in _reco_sau(*k):
            if r.ten in gap:
                continue
            gap[r.ten] = get_datetime(r.luc)
            hang.extend((d.item, d.kho, d.lo, d.luc) for d in _lo_cua(RECO, r.ten))
    return sorted(({"ten": t, "luc": l} for t, l in gap.items()), key=lambda x: (x["luc"], x["ten"]), reverse=True)


def _dong_reco(ten):
    """Số đếm của phiếu kiểm kê, mỗi (mã, kho, lô) một dòng: {item, kho, lo, dem, cu, gia}. `dem` = số đếm (dòng nhập
    của phiếu), `cu` = số sổ lúc đó (dòng xuất). Trả (dòng, [lý do không làm được])."""
    rows = frappe.get_all("Stock Reconciliation Item", filters={"parent": ten, "parenttype": RECO},
                          fields=["idx", "item_code", "warehouse", "qty", "current_qty", "valuation_rate", "batch_no",
                                  "serial_no", "serial_and_batch_bundle", "current_serial_and_batch_bundle"],
                          order_by="idx asc")
    ma = sorted({r.item_code for r in rows}) or [""]
    co = {i.name: i for i in frappe.get_all("Item", filters={"name": ("in", ma)},
                                             fields=["name", "has_batch_no", "has_serial_no"])}
    lo_phieu = _lo_cua(RECO, ten)
    ra, chan = [], []
    for r in rows:
        i = co.get(r.item_code) or frappe._dict()
        if cint(i.has_serial_no) or r.serial_no:
            chan.append(_("{0} dòng {1}: mã {2} có số serial — làm tay").format(ten, r.idx, r.item_code))
            continue
        if not cint(i.has_batch_no):
            ra.append({"item": r.item_code, "kho": r.warehouse, "lo": None, "dem": flt(r.qty),
                       "cu": flt(r.current_qty), "gia": flt(r.valuation_rate)})
            continue
        goi = {r.serial_and_batch_bundle, r.current_serial_and_batch_bundle} - {None, ""}
        theo_lo = {}
        for e in lo_phieu:
            if e.goi in goi:
                x = theo_lo.setdefault(e.lo, {"dem": 0.0, "cu": 0.0})
                x["dem" if e.kieu == "Inward" else "cu"] += abs(flt(e.q))
        if not theo_lo:
            chan.append(_("{0} dòng {1}: mã {2} có lô mà dòng không có lô nào — làm tay").format(ten, r.idx,
                                                                                                r.item_code))
            continue
        for lo, x in sorted(theo_lo.items()):
            ra.append({"item": r.item_code, "kho": r.warehouse, "lo": lo, "dem": flt(x["dem"], 6),
                       "cu": flt(x["cu"], 6), "gia": flt(r.valuation_rate)})
    return ra, chan


def _gio_nhap(luc):
    """1 giây sau giờ phiếu kiểm kê, chẵn giây (giờ ghi sổ có thể có phần lẻ giây) — luôn SAU phiếu."""
    return get_datetime(luc).replace(microsecond=0) + timedelta(seconds=1)


def _chuoi_sua(loai, ten):
    """Các bản Amend nối tiếp của chứng từ: [(tên, docstatus)]."""
    ra, cur = [], ten
    for _i in range(20):
        x = frappe.get_all(loai, filters={"amended_from": cur}, fields=["name", "docstatus"], limit=1)
        if not x:
            break
        ra.append((x[0].name, cint(x[0].docstatus)))
        cur = x[0].name
    return ra


# ─────────────────────────────────────────────────────────────────────────────────────────── MỞ ──


def mo(hoa_don=None, loai="Sales Invoice", chay=0):
    """Lệnh bench: bước MỞ — xem trước / làm thật, in báo cáo (xem đầu tệp)."""
    print(bao_cao(xu_ly_mo(hoa_don, loai, chay)))


def xu_ly_mo(hoa_don=None, loai="Sales Invoice", chay=0):
    kq = {"buoc": "mo", "chay": cint(chay), "loai": loai, "hoa_don": hoa_don, "chan": [], "loi": None,
          "dong_hd": [], "kiem_ke": [], "xong": False}
    try:
        _xem_mo(kq)
        if kq["chan"] or not cint(chay):
            return kq
        frappe.db.savepoint("sx_huy_lui")
        try:
            _lam_mo(kq)
            kq["xong"] = True
        except Exception as e:  # noqa: BLE001 — quay lui hết, báo lỗi
            frappe.db.rollback(save_point="sx_huy_lui")
            kq["loi"] = _sach(e)
            for r in kq["kiem_ke"]:
                r.pop("phieu_nhap", None)
    except Exception as e:  # noqa: BLE001 — bench execute gặp lỗi sẽ gọi lại hàm: không bao giờ ném ra
        kq["loi"] = _sach(e)
    return kq


def _xem_mo(kq):
    loai, ten = kq["loai"], kq["hoa_don"]
    if loai not in LOAI:
        kq["chan"].append(_("'loai' chỉ nhận {0}").format(" / ".join(LOAI)))
        return
    if not ten or not frappe.db.exists(loai, ten):
        kq["chan"].append(_("Không thấy {0} {1}.").format(loai, ten or "—"))
        return
    hd = frappe.get_doc(loai, ten)
    kq["ngay"] = str(hd.posting_date)
    kq["khach"] = hd.get("customer_name") or hd.get("customer") or ""
    if cint(hd.docstatus) != 1:
        kq["chan"].append(_("{0} {1} {2} — chỉ huỷ được chứng từ đã gửi.").format(
            loai, ten, _("đã huỷ") if cint(hd.docstatus) == 2 else _("còn nháp")))
        return
    if loai == "Sales Invoice" and not cint(hd.get("update_stock")):
        kq["chan"].append(_("Hoá đơn không trừ kho (không tick Update Stock) — phiếu kiểm kê không chặn nó; huỷ bình "
                            "thường trên Desk."))
        return
    if cint(hd.get("is_consolidated")) or hd.get("pos_closing_entry"):
        kq["chan"].append(_("Hoá đơn gộp từ POS — huỷ phiếu đóng ca (POS Closing Entry), không huỷ hoá đơn này."))
        return
    dong = _lo_cua(loai, ten)
    kq["dong_hd"] = [{"item": d.item, "kho": d.kho, "lo": d.lo, "so": abs(flt(d.q)), "luc": str(d.luc)}
                     for d in dong]
    if not dong:
        kq["chan"].append(_("Chứng từ không có dòng lô — phiếu kiểm kê không chặn nó; huỷ bình thường trên Desk."))
        return
    chuoi = _chuoi(dong)
    if not chuoi:
        kq["chan"].append(_("Không có phiếu kiểm kê nào ghi sau trên các lô của chứng từ — huỷ bình thường trên Desk."))
        return
    for c in chuoi:
        p = frappe.db.get_value(RECO, c["ten"], ["purpose", "company", "posting_date", "posting_time",
                                                  "expense_account", "cost_center"], as_dict=True) or frappe._dict()
        if p.purpose not in MUC_DICH:
            kq["chan"].append(_("{0} là phiếu '{1}' — làm tay.").format(c["ten"], p.purpose))
        dong_r, chan = _dong_reco(c["ten"])
        kq["chan"] += chan
        kq["kiem_ke"].append({
            "ten": c["ten"], "luc": str(c["luc"]), "purpose": p.purpose, "company": p.company,
            "posting_date": str(p.posting_date), "posting_time": str(p.posting_time),
            "expense_account": p.expense_account, "cost_center": p.cost_center, "dong": dong_r,
            "nhap_luc": str(_gio_nhap(c["luc"])),
            "nhap": [d for d in dong_r if d["dem"] - d["cu"] > EPS],
        })


def _lam_mo(kq):
    for r in kq["kiem_ke"]:                                   # mới nhất trước — xem _chuoi
        if r["nhap"]:
            r["phieu_nhap"] = _nhap_tam(r, kq)
        d = frappe.get_doc(RECO, r["ten"])
        d.flags.ignore_permissions = True
        d.cancel()
    hd = frappe.get_doc(kq["loai"], kq["hoa_don"])
    hd.flags.ignore_permissions = True
    hd.cancel()
    _ghi_nho(kq)


def _nhap_tam(r, kq):
    from sx.api.mfg import gia_von_hien, loai_phieu_kho
    from sx.sx.doctype.sx_kiem_ke.sx_kiem_ke import tam_bo_hsd, tra_hsd

    d = get_datetime(r["nhap_luc"])
    se = frappe.new_doc("Stock Entry")
    se.purpose = "Material Receipt"
    se.stock_entry_type = loai_phieu_kho("Material Receipt")
    se.company = r["company"]
    se.set_posting_time = 1
    se.posting_date, se.posting_time = d.date().isoformat(), d.strftime("%H:%M:%S")
    se.remarks = _("{0} [{1} {2}]: bù phần phiếu kiểm kê {3} đã cộng vào lô để huỷ được phiếu đó — bước khoá "
                   "(sx.api.huy_lui.khoa) huỷ lại phiếu này.").format(GHI_CHU, kq["loai"], kq["hoa_don"], r["ten"])
    for x in r["nhap"]:
        g = flt(x["gia"]) or flt(gia_von_hien(x["item"], x["kho"]))
        dong = {"item_code": x["item"], "qty": flt(x["dem"] - x["cu"], 6), "t_warehouse": x["kho"]}
        dong.update({"basic_rate": g} if g > 0 else {"allow_zero_valuation_rate": 1})
        if x["lo"]:
            dong.update({"use_serial_batch_fields": 1, "batch_no": x["lo"]})
        se.append("items", dong)
    het = tam_bo_hsd(se.items, d.date())
    se.flags.ignore_permissions = True
    se.insert()
    se.submit()
    tra_hsd(het)
    return se.name


def _ghi_nho(kq):
    """Bình luận trên hoá đơn: người đọc hiểu đã làm gì; bước khoá đọc lại số đếm từ đây."""
    nho = {"kiem_ke": [{k: r.get(k) for k in ("ten", "purpose", "company", "posting_date", "posting_time",
                                              "expense_account", "cost_center", "dong", "phieu_nhap")}
                       for r in reversed(kq["kiem_ke"])]}                                # cũ trước — thứ tự khoá
    chu = _("Đã gỡ khoá để huỷ (D259): huỷ phiếu kiểm kê {0}{1}. Sửa xong hoá đơn mới (Amend → Submit) thì khoá lại (xem "
            "trước, rồi thêm 'chay': 1): bench --site &lt;site&gt; execute sx.api.huy_lui.khoa --kwargs \"{2}\"").format(
        ", ".join(r["ten"] for r in nho["kiem_ke"]),
        "; nhập tạm " + ", ".join(r["phieu_nhap"] for r in nho["kiem_ke"] if r.get("phieu_nhap"))
        if any(r.get("phieu_nhap") for r in nho["kiem_ke"]) else "", _tham_so(kq))
    frappe.get_doc({"doctype": "Comment", "comment_type": "Comment", "reference_doctype": kq["loai"],
                    "reference_name": kq["hoa_don"],
                    "content": f"{chu}<!--{DAU} {json.dumps(nho, ensure_ascii=False)}-->"}).insert(
        ignore_permissions=True)


# ───────────────────────────────────────────────────────────────────────────────────────── KHOÁ ──


def khoa(hoa_don=None, loai="Sales Invoice", chay=0):
    """Lệnh bench: bước KHOÁ — xem trước / làm thật, in báo cáo (xem đầu tệp)."""
    print(bao_cao(xu_ly_khoa(hoa_don, loai, chay)))


def _doc_nho(loai, ten):
    cm = frappe.get_all("Comment", filters={"reference_doctype": loai, "reference_name": ten,
                                            "content": ("like", f"%{DAU}%")},
                        fields=["content", "creation"], order_by="creation desc", limit=1)
    if not cm:
        return None
    m = re.search(re.escape(DAU) + r" (\{.*\})-->", cm[0].content or "", re.S)
    return json.loads(m.group(1)) if m else None


def xu_ly_khoa(hoa_don=None, loai="Sales Invoice", chay=0):
    kq = {"buoc": "khoa", "chay": cint(chay), "loai": loai, "hoa_don": hoa_don, "chan": [], "loi": None,
          "kiem_ke": [], "hd_moi": [], "xong": False}
    try:
        _xem_khoa(kq)
        if kq["chan"] or not cint(chay) or not any(r["viec"] for r in kq["kiem_ke"]):
            return kq
        frappe.db.savepoint("sx_huy_lui")
        try:
            for r in kq["kiem_ke"]:                           # cũ trước
                _khoa_mot(r)
            kq["xong"] = True
        except Exception as e:  # noqa: BLE001
            frappe.db.rollback(save_point="sx_huy_lui")
            kq["loi"] = _sach(e)
            for r in kq["kiem_ke"]:
                r.pop("lap_lai", None)
                r.pop("khong_can", None)
    except Exception as e:  # noqa: BLE001
        kq["loi"] = _sach(e)
    return kq


def _xem_khoa(kq):
    loai, ten = kq["loai"], kq["hoa_don"]
    if loai not in LOAI or not ten or not frappe.db.exists(loai, ten):
        kq["chan"].append(_("Không thấy {0} {1}.").format(loai, ten or "—"))
        return
    nho = _doc_nho(loai, ten)
    if not nho:
        kq["chan"].append(_("Chưa chạy bước mở (sx.api.huy_lui.mo) cho {0} — không có gì để khoá lại.").format(ten))
        return
    kq["hd_moi"] = _chuoi_sua(loai, ten)
    nhap = [x for x, s in kq["hd_moi"] if s == 0]
    if nhap:
        kq["chan"].append(_("{0} {1} còn NHÁP — Submit (hoặc xoá) trước: khoá xong thì không ghi lùi trước phiếu kiểm "
                            "kê được nữa.").format(loai, ", ".join(nhap)))
    for r in nho.get("kiem_ke") or []:
        r = dict(r)
        lai = frappe.get_all(RECO, filters={"amended_from": r["ten"], "docstatus": 1}, fields=["name"], limit=1)
        r["da_lap"] = lai[0].name if lai else None
        r["trang_thai"] = cint(frappe.db.get_value(RECO, r["ten"], "docstatus"))
        r["nhap_con"] = bool(r.get("phieu_nhap")) and cint(
            frappe.db.get_value("Stock Entry", r["phieu_nhap"], "docstatus")) == 1
        r["viec"] = (r["trang_thai"] == 2 and not r["da_lap"]) or r["nhap_con"]
        kq["kiem_ke"].append(r)


def _khoa_mot(r):
    if r["trang_thai"] == 2 and not r["da_lap"]:
        try:
            r["lap_lai"] = _lap_lai(r)
        except Exception as e:  # noqa: BLE001
            # Số đếm khớp sổ mọi dòng: ERPNext báo phiếu rỗng ngay trong validate, trước khi ghi gì (insert) —
            # không còn gì để đặt lại. Lỗi khác: ném lên để quay lui cả bước.
            if type(e).__name__ != "EmptyStockReconciliationItemsError":
                raise
            r["khong_can"] = True
    if r["nhap_con"]:
        x = frappe.get_doc("Stock Entry", r["phieu_nhap"])
        x.flags.ignore_permissions = True
        x.cancel()


def _lap_lai(r):
    d = frappe.new_doc(RECO)
    d.update({"company": r["company"], "purpose": r["purpose"], "set_posting_time": 1,
              "posting_date": r["posting_date"], "posting_time": r["posting_time"], "amended_from": r["ten"]})
    for k in ("expense_account", "cost_center"):
        if r.get(k):
            d.set(k, r[k])
    for x in r["dong"]:
        dong = {"item_code": x["item"], "warehouse": x["kho"], "qty": flt(x["dem"], 6), "valuation_rate": x["gia"]}
        if x["lo"]:
            dong.update({"use_serial_batch_fields": 1, "batch_no": x["lo"]})
        d.append("items", dong)
    d.flags.ignore_permissions = True
    d.insert()
    d.submit()
    return d.name


# ────────────────────────────────────────────────────────────────────────────────────── báo cáo ──


def bao_cao(kq):
    """Kết quả xu_ly_mo / xu_ly_khoa → chữ in ra màn hình bench."""
    from sx.api.kiemke import so_vn

    mo_ = kq["buoc"] == "mo"
    ten = f'{kq["loai"]} {kq["hoa_don"] or "—"}'
    lenh = "mo" if mo_ else "khoa"
    ra = [(_("HUỶ HOÁ ĐƠN BỊ KIỂM KÊ KHOÁ — BƯỚC 1: MỞ") if mo_ else _("HUỶ HOÁ ĐƠN BỊ KIỂM KÊ KHOÁ — BƯỚC 2: KHOÁ LẠI"))
          + " — " + (_("LÀM THẬT") if kq["chay"] else _("XEM TRƯỚC, chưa ghi gì (làm thật: thêm 'chay': 1)")),
          f"{ten}" + (f' · ngày {kq["ngay"]}' if kq.get("ngay") else "") + (f' · {kq["khach"]}' if kq.get("khach")
                                                                              else "")]
    ma = lambda x: f'{x["item"]} ở {x["kho"]}' + (f' lô {x["lo"]}' if x.get("lo") else "")  # noqa: E731
    if mo_ and kq["dong_hd"]:
        ra.append(_("Dòng lô của chứng từ: ") + "; ".join(f'{ma(x)} {so_vn(x["so"])}' for x in kq["dong_hd"]))
    if mo_ and kq["kiem_ke"]:
        ra.append(_("Phiếu kiểm kê phải huỷ (mới nhất trước): {0}").format(len(kq["kiem_ke"])))
        for k, r in enumerate(kq["kiem_ke"], 1):
            ra.append(f'  {k}. {r["ten"]} lúc {r["luc"][:19]} — {len(r["dong"])} dòng')
            if r["nhap"]:
                ra.append("     " + _("nhập tạm lúc {0}: ").format(r["nhap_luc"]) + "; ".join(
                    f'{ma(x)} +{so_vn(x["dem"] - x["cu"])}' for x in r["nhap"])
                    + (_(" → {0}").format(r["phieu_nhap"]) if r.get("phieu_nhap") else ""))
            else:
                ra.append("     " + _("không cần nhập tạm (phiếu không cộng thêm vào lô / mã nào)"))
        ra.append(_("Thứ tự: nhập tạm → huỷ phiếu kiểm kê (mới nhất trước) → huỷ {0}. Tất cả một lần, lỗi thì không "
                    "ghi gì.").format(ten))
    if not mo_ and kq["kiem_ke"]:
        moi = [f"{x} ({'đã gửi' if s == 1 else 'nháp' if s == 0 else 'đã huỷ'})" for x, s in kq["hd_moi"]]
        ra.append(_("Hoá đơn sửa: {0}").format(", ".join(moi) if moi else _("không có (không làm lại hoá đơn)")))
        ra.append(_("Phiếu kiểm kê lập lại (cũ trước), đúng giờ cũ, đúng số đếm cũ:"))
        for k, r in enumerate(kq["kiem_ke"], 1):
            if r["da_lap"]:
                tt = _("đã lập lại {0}").format(r["da_lap"])
            elif r["trang_thai"] != 2:
                tt = _("phiếu không ở trạng thái đã huỷ — để nguyên")
            elif r.get("lap_lai"):
                tt = _("✓ đã lập lại {0}").format(r["lap_lai"])
            elif r.get("khong_can"):
                tt = _("✓ không cần lập lại — số đếm khớp sổ mọi dòng")
            else:
                tt = _("sẽ lập lại (Amend → {0}-1)").format(r["ten"])
            ra.append(f'  {k}. {r["ten"]} lúc {r["posting_date"]} {str(r["posting_time"])[:8]} — {tt}')
            ra.append("     " + _("số đếm: ") + "; ".join(f'{ma(x)} {so_vn(x["dem"])}' for x in r["dong"][:12])
                      + (" …" if len(r["dong"]) > 12 else ""))
            if r.get("phieu_nhap"):
                ra.append("     " + (_("huỷ phiếu nhập tạm {0}").format(r["phieu_nhap"]) if r["nhap_con"]
                                     else _("phiếu nhập tạm {0} đã huỷ").format(r["phieu_nhap"])))
        if not any(r["viec"] for r in kq["kiem_ke"]):
            ra.append(_("Đã khoá lại xong từ trước — không còn gì để làm."))
    for c in kq["chan"]:
        ra.append(_("✗ KHÔNG LÀM: {0}").format(c))
    if kq["loi"]:
        ra.append(_("✗ LỖI — đã quay lui, không ghi gì: {0}").format(kq["loi"]))
    if kq["chay"] and kq["xong"] and mo_:
        ra.append(_("✓ Xong bước 1: {0} đã huỷ.").format(ten))
        ra.append(_("Bước tiếp: Amend {0} trên Desk → sửa → Submit (giữ lô cũ). Không làm lại thì bỏ qua. Rồi chạy NGAY "
                    "bước khoá (xem trước rồi thêm 'chay': 1): bench --site <site> execute sx.api.huy_lui.khoa "
                    "--kwargs \"{1}\". Tới lúc đó đừng bán / chuyển các lô ở trên.").format(ten, _tham_so(kq)))
    elif kq["chay"] and kq["xong"]:
        ra.append(_("✓ Xong: phiếu kiểm kê đã về, phiếu nhập tạm đã huỷ — tồn từ giờ kiểm kê trở đi như cũ."))
    elif not kq["chay"] and not kq["chan"] and not kq["loi"] and (mo_ or any(r["viec"] for r in kq["kiem_ke"])):
        ra.append(_("Làm thật: bench --site <site> execute sx.api.huy_lui.{0} --kwargs \"{1}\"").format(
            lenh, _tham_so(kq, True)))
    return "\n".join(ra)


# ───────────────────────────────────────────────────────────────────────────────── web (D260) ──
# Thẻ "Huỷ hoá đơn bị kiểm kê khoá" — màn Quản lý. Cùng xu_ly_mo / xu_ly_khoa với lệnh bench; mỗi bước làm thật vẫn
# một lần, cả hoặc không (lỗi → quay lui, kết quả trả về mang `loi`). Ghi bằng ignore_permissions sau cổng quyền: quản
# lý không cần quyền Desk huỷ phiếu kiểm kê.

TIM_TOI_DA = 20


def _cho_khoa(loai, ten):
    """Bước khoá của chứng từ đã mở: kq xem trước, hoặc None khi không còn gì để làm."""
    kq = {"buoc": "khoa", "chay": 0, "loai": loai, "hoa_don": ten, "chan": [], "loi": None, "kiem_ke": [],
          "hd_moi": [], "xong": False}
    _xem_khoa(kq)
    return kq if any(r["viec"] for r in kq["kiem_ke"]) else None


@frappe.whitelist()
def danh_sach():
    """Chứng từ đã MỞ (huỷ xong) mà chưa KHOÁ LẠI — thẻ nhắc ở đầu: phiếu kiểm kê đang huỷ, lô đang có phần nhập
    tạm."""
    from sx.config.roles import guard_card

    guard_card(CARD)
    # Ghi nhớ chỉ bước mở ghi, mỗi chứng từ một lần (mở xong chứng từ đã huỷ, không mở lại được).
    cm = frappe.get_all("Comment", filters={"content": ("like", f"%{DAU}%")},
                        fields=["reference_doctype", "reference_name", "creation"], order_by="creation desc",
                        limit=200)
    ra = []
    for c in cm:
        k = (c.reference_doctype, c.reference_name)
        try:
            kq = _cho_khoa(*k)
        except Exception as e:  # noqa: BLE001 — một chứng từ đọc lỗi không được giấu cả danh sách (và cả thẻ)
            kq = {"kiem_ke": [], "hd_moi": [], "loi": _sach(e)}
        if kq:
            ra.append({"loai": k[0], "hoa_don": k[1], "luc": str(c.creation)[:16],
                       "khach": frappe.db.get_value(k[0], k[1], "customer_name") or "",
                       "kiem_ke": [r["ten"] for r in kq["kiem_ke"]],
                       "hd_moi": [list(x) for x in kq["hd_moi"]], "loi": kq.get("loi")})
    return {"cho_khoa": ra}


@frappe.whitelist()
def tim(q=None, loai="Sales Invoice"):
    """Tìm chứng từ ĐÃ GỬI có trừ kho theo số hoặc tên khách — mới nhất trước."""
    from sx.config.roles import guard_card

    guard_card(CARD)
    q = (q or "").strip()
    if loai not in LOAI or len(q) < 2:
        return {"ds": []}
    loc = {"docstatus": 1}
    if loai == "Sales Invoice":
        loc["update_stock"] = 1
    ds = frappe.get_all(loai, filters=loc, or_filters={"name": ("like", f"%{q}%"),
                                                        "customer_name": ("like", f"%{q}%")},
                        fields=["name", "posting_date", "customer_name", "grand_total"],
                        order_by="posting_date desc, creation desc", limit=TIM_TOI_DA)
    return {"ds": [{"hoa_don": d.name, "ngay": str(d.posting_date), "khach": d.customer_name or "",
                    "tong": flt(d.grand_total)} for d in ds]}


@frappe.whitelist()
def xem(hoa_don=None, loai="Sales Invoice"):
    """Xem trước bước đang tới của chứng từ: KHOÁ nếu nó đã được mở bằng công cụ này và còn việc, không thì MỞ."""
    from sx.config.roles import guard_card

    guard_card(CARD)
    if loai in LOAI and hoa_don and frappe.db.exists(loai, hoa_don) and _doc_nho(loai, hoa_don):
        kq = xu_ly_khoa(hoa_don, loai)
        if kq["loi"] or any(r["viec"] for r in kq["kiem_ke"]):     # hết việc: bước mở báo "đã huỷ"
            return kq
    return xu_ly_mo(hoa_don, loai)


@frappe.whitelist(methods=["POST"])
def lam_mo(hoa_don=None, loai="Sales Invoice"):
    """HUỶ HOÁ ĐƠN: nhập tạm → huỷ phiếu kiểm kê (mới trước) → huỷ chứng từ. Máy chủ tính lại hết lúc bấm."""
    from sx.config.roles import guard_card

    guard_card(CARD)
    return xu_ly_mo(hoa_don, loai, chay=1)


@frappe.whitelist(methods=["POST"])
def lam_khoa(hoa_don=None, loai="Sales Invoice"):
    """KHOÁ LẠI: lập lại phiếu kiểm kê đúng giờ, đúng số đếm cũ (cũ trước), huỷ nhập tạm."""
    from sx.config.roles import guard_card

    guard_card(CARD)
    return xu_ly_khoa(hoa_don, loai, chay=1)
