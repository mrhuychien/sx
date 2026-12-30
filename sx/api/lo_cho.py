"""Bán thiếu hàng → "lô chờ", trừ vào lô nhập sau (D261).

Hỏi: "Khi 1 mã hàng kho thiếu hàng thì cho phép xuất âm, số lượng sẽ trừ vào lô nhập sau này" — cách B: không cần biết
HSD của phần thiếu.

Vì sao KHÔNG cho lô âm thật (đọc mã ERPNext v16): huỷ bất kỳ chứng từ nào chạm một lô đang âm đều bị chặn —
SerialBatchBundle.delink → validate_serial_and_batch_inventory → validate_batch_inventory: lô có số còn < 0 thì
validate_negative_batch ném "Batch No … has negative stock" (không xét cờ Allow Negative Stock for Batch) — đúng câu lỗi
của ca huỷ hoá đơn 12/2026 (D259). Cờ Allow Negative Stock của mã thì làm giá vốn chạy theo số âm. Nên ở đây sổ KHÔNG
bao giờ âm:

  1. Bán (hoá đơn bán trừ kho / phiếu giao): dòng thành phẩm mà các lô bán được cộng lại không đủ → lấy hết phần đang có
     (như D222), phần THIẾU ghi vào lô chờ `{prefix}-CHO` của mã: trước đó một phiếu NHẬP TẠM (Material Receipt) đúng
     phần thiếu vào lô chờ, ghi sổ sớm hơn chứng từ bán 1 giây. Lô chờ luôn về 0 ngay sau dòng bán.
  2. Nhập kho thành phẩm (Phiếu nhập kho TP duyệt): lô vừa nhận trả nợ cho các phiếu nhập tạm còn nợ của mã ở kho đó,
     cũ trước — mỗi lần trả là một phiếu XUẤT (Material Issue) từ lô mới, ghi sổ lúc duyệt, trỏ về phiếu nhập tạm. Tổng
     tồn: nhập tạm + xuất trả = 0; lô mới bớt đúng phần đã giao trước.
  3. Huỷ chứng từ bán → huỷ phiếu xuất trả của nó (lô mới nhận lại) rồi huỷ phiếu nhập tạm. Huỷ phiếu nhập kho TP →
     huỷ các phiếu xuất trả lấy từ nó trước (nợ mở lại), rồi mới huỷ phiếu kho của nó.

Liên kết giữa các phiếu nằm ở dòng đầu ô Ghi chú (remarks) của Stock Entry — không thêm DocType / Custom Field:
  `sx-lo-cho:nhap|<loại chứng từ bán>|<số chứng từ>|<tên dòng>`  và  `sx-lo-cho:tra|<phiếu nhập tạm>|<nguồn>|<số>`.
Nợ = số nhập tạm − số đã xuất trả, tính lại mỗi lần đọc.

D263: phiếu CHUYỂN KHO (Stock Entry Material Transfer) đưa hàng vào kho đang nợ cũng tự trừ như bước 2 (vào đúng các lô
vừa chuyển tới); huỷ phiếu chuyển → huỷ phiếu xuất trả lấy từ nó trước.

D270 — phiếu CHUYỂN KHO mà kho ĐI thiếu hàng (pos_lo.chia_chuyen): phần thiếu cũng nhập tạm vào lô chờ ở kho đi, rồi đi
theo phiếu sang kho nhận. Khác hoá đơn: hàng không ra khỏi công ty, nên lô chờ CÒN TỒN ở kho nhận đúng phần đó tới khi
trả nợ. Lô chờ không bán, không chuyển tiếp được (mọi chỗ chọn lô đều bỏ qua): kho nhận bán phần hàng này thì thành nợ
riêng của kho nhận — tồn sổ trừ nợ ở mỗi kho vẫn đúng số hộp thật. Lô mới về kho ĐI thì trả nợ bằng hai phiếu:
  `sx-lo-cho:bo|<phiếu chuyển trả nợ>|<phiếu nhập tạm>|<phiếu chuyển gốc>`  xuất bỏ lô chờ ở kho nhận,
  `sx-lo-cho:tra|…`  phiếu CHUYỂN lô mới từ kho đi sang kho nhận — kho nhận có đúng lô thật; on_submit của chính phiếu này
  (tra_sau_chuyen) trừ tiếp nợ của kho nhận, qua bao nhiêu kho cũng vậy.
Lô chờ ở kho nhận không còn đủ (kiểm kê đã đổi sang lô thật, đã xuất dùng…) thì phần đó xuất thẳng lô mới ở kho đi như
trả nợ hoá đơn. Huỷ phiếu chuyển gốc: before_cancel gỡ các phiếu trả nợ của nó, on_cancel huỷ phiếu nhập tạm.

Thẻ "Bán thiếu — lô chờ" (màn Quản lý): nợ đang mở theo mã / kho, chứng từ đã giao trước, nút trừ tay vào lô đang có
(hàng về bằng đường khác: nhập mua, phiếu nhập kho lập thẳng trên ERPNext, lúc trừ tự động bị lỗi).
"""

import re
from datetime import timedelta

import frappe
from frappe import _
from frappe.utils import cint, flt, get_datetime, getdate, nowdate

CARD = "locho"
DAU_NHAP = "sx-lo-cho:nhap"
DAU_TRA = "sx-lo-cho:tra"
DAU_BO = "sx-lo-cho:bo"
EPS = 1e-9
DA_TRA_TOI_DA = 20


def bat(settings=None):
    """SX Settings → "Bán thiếu hàng: ghi vào lô chờ" — chưa migrate thì bật."""
    from sx.utils import get_settings

    v = (settings or get_settings()).get("cho_ban_thieu")
    return True if v is None else bool(cint(v))


def la_lo_cho(batch):
    """Lô chờ `{prefix}-CHO` (trùng mã của mặt hàng khác thì -2, -3) — sx.utils.la_lo_cho."""
    from sx.utils import la_lo_cho as la

    return la(batch)


def ma_lo_cho(item):
    from sx.utils import _unique_suffix, prefix_lo

    return _unique_suffix(f"{prefix_lo(item)}-CHO", lambda ma: frappe.db.exists("Batch", ma)
                          and frappe.db.get_value("Batch", ma, "item") != item)


def lo_cho_cua(item):
    """Lô chờ của mã — tạo lần đầu cần. CỐ Ý không HSD: ERPNext tự điền HSD cho mã có hạn dùng (shelf life) thì xoá đi —
    lô có HSD bị chốt xuất xưởng (W08) / chốt hết hạn của ERPNext chặn bán."""
    from sx.api.mfg import tao_batch

    ma = ma_lo_cho(item)
    if frappe.db.exists("Batch", ma):
        return ma
    ten = tao_batch(item, ma)
    if not ten:
        frappe.throw(_("Không tạo được lô chờ cho {0} — mã chưa bật được quản lý lô.").format(item))
    frappe.db.set_value("Batch", ten, {
        "expiry_date": None,
        "description": _("Lô chờ (D261): phần bán / chuyển khi kho thiếu hàng — trừ vào lô nhập kho sau. Không HSD."),
    }, update_modified=False)
    return ten


def doc_dau(remarks):
    """Dòng đầu ô Ghi chú của phiếu lô chờ → [dấu, …]; phiếu khác → None."""
    p = str(remarks or "").split("\n", 1)[0].strip().split("|")
    return p if p[0] in (DAU_NHAP, DAU_TRA, DAU_BO) and len(p) == 4 else None


def _gio_nhap(doc):
    from erpnext.stock.utils import get_combine_datetime

    return get_datetime(get_combine_datetime(doc.get("posting_date"), doc.get("posting_time"))).replace(
        microsecond=0) - timedelta(seconds=1)


def kho_xuat(doc, r):
    """Kho mà dòng `r` lấy hàng: hoá đơn / phiếu giao là `warehouse`; phiếu chuyển kho là kho đi của dòng, trống thì kho
    đi ở đầu phiếu (ERPNext điền lúc validate — sau chỗ này)."""
    if doc.doctype == "Stock Entry":
        return r.get("s_warehouse") or doc.get("from_warehouse")
    return r.get("warehouse")


def nhap_tam(doc, r, so, lo):
    """Phiếu nhập tạm `so` (ĐVT kho) vào lô chờ `lo` cho dòng `r` của chứng từ bán / phiếu chuyển kho — ghi sổ sớm hơn
    chứng từ 1 giây (cùng giây thì thứ tự hai bút phụ thuộc lúc tạo). Trả tên phiếu."""
    from sx.api.mfg import gia_von_hien, loai_phieu_kho

    kho = kho_xuat(doc, r)

    luc = _gio_nhap(doc)
    se = frappe.new_doc("Stock Entry")
    se.purpose = "Material Receipt"
    se.stock_entry_type = loai_phieu_kho("Material Receipt")
    se.company = doc.get("company")
    se.set_posting_time = 1
    se.posting_date, se.posting_time = luc.date().isoformat(), luc.strftime("%H:%M:%S")
    se.remarks = f"{DAU_NHAP}|{doc.doctype}|{doc.name}|{r.name}\n" + _(
        "Nhập tạm vào lô chờ (D261): {0} {1} dòng {2} {5} {3} mà kho {4} không đủ hàng — phần thiếu. Trừ vào lô nhập "
        "kho sau (phiếu xuất trả nợ trỏ về phiếu này).").format(doc.doctype, doc.name, r.get("idx"), r.item_code, kho,
                                                               _("chuyển") if doc.doctype == "Stock Entry" else _("bán"))
    g = flt(gia_von_hien(r.item_code, kho))
    dong = {"item_code": r.item_code, "qty": flt(so, 6), "t_warehouse": kho,
            "use_serial_batch_fields": 1, "batch_no": lo}
    dong.update({"basic_rate": g} if g > 0 else {"allow_zero_valuation_rate": 1})
    se.append("items", dong)
    se.flags.ignore_permissions = True
    se.insert()
    se.submit()
    return se.name


def _phieu(dau, them="", desc=False, limit=None):
    """Phiếu lô chờ đã gửi (dòng đầu Ghi chú bắt đầu bằng `dau|them`)."""
    tt = "desc" if desc else "asc"
    return frappe.get_all("Stock Entry", filters={"docstatus": 1, "remarks": ("like", f"{dau}|{them}%")},
                          fields=["name", "posting_date", "posting_time", "remarks", "creation"],
                          order_by=f"posting_date {tt}, posting_time {tt}, creation {tt}", limit=limit)


def _dong(ten):
    """{phiếu: [dòng]} — Stock Entry Detail của các phiếu."""
    if not ten:
        return {}
    ra = {}
    for d in frappe.get_all("Stock Entry Detail", filters={"parent": ("in", list(ten))},
                            fields=["parent", "item_code", "t_warehouse", "s_warehouse", "transfer_qty", "batch_no"]):
        ra.setdefault(d.parent, []).append(d)
    return ra


def so_no(item=None, kho=None):
    """Các phiếu nhập tạm (cũ trước) kèm số đã trả / còn nợ: [{nhap, loai, chung_tu, dong, item, kho, lo (lô chờ), so,
    da_tra, con, luc}]."""
    nhap = [n for n in _phieu(DAU_NHAP) if doc_dau(n.remarks)]
    tra = [t for t in _phieu(DAU_TRA) if doc_dau(t.remarks)]
    dong = _dong([x.name for x in nhap + tra])
    da = {}
    for t in tra:
        p = doc_dau(t.remarks)
        da[p[1]] = da.get(p[1], 0.0) + sum(flt(x.transfer_qty) for x in dong.get(t.name, []))
    ra = []
    for n in nhap:
        p = doc_dau(n.remarks)
        for x in dong.get(n.name, []):
            if item and x.item_code != item or kho and x.t_warehouse != kho:
                continue
            so = flt(x.transfer_qty)
            ra.append(frappe._dict(nhap=n.name, loai=p[1], chung_tu=p[2], dong=p[3], item=x.item_code,
                                   kho=x.t_warehouse, lo=x.batch_no, so=so, da_tra=flt(da.get(n.name), 6),
                                   con=flt(so - flt(da.get(n.name)), 6), luc=f"{n.posting_date} {n.posting_time}"))
    return ra


def _lap(muc, ghi_chu, nhap, dong):
    """Phiếu kho trả nợ (chưa gửi), ghi sổ lúc này, công ty theo phiếu nhập tạm."""
    from sx.api.mfg import loai_phieu_kho

    se = frappe.new_doc("Stock Entry")
    se.purpose = muc
    se.stock_entry_type = loai_phieu_kho(muc)
    se.company = frappe.db.get_value("Stock Entry", nhap, "company")
    se.remarks = ghi_chu
    se.append("items", dict(dong, use_serial_batch_fields=1))
    se.flags.ignore_permissions = True
    se.insert()
    return se


def _xuat_tra(d, lo, so, nguon):
    """Phiếu xuất trả nợ: `so` từ lô `lo` cho phiếu nhập tạm `d.nhap`."""
    se = _lap("Material Issue", f"{DAU_TRA}|{d.nhap}|{nguon[0]}|{nguon[1]}\n" + _(
        "Trả nợ lô chờ (D261): {0} {1} đã giao trước {2} {3} khi kho thiếu (nhập tạm {4}) — trừ vào lô {5}.").format(
        d.loai, d.chung_tu, flt(so, 6), d.item, d.nhap, lo), d.nhap,
        {"item_code": d.item, "qty": flt(so, 6), "s_warehouse": d.kho, "batch_no": lo})
    se.submit()
    return se.name


def _chuyen_tra(d, den, lo, so, nguon):
    """Trả nợ của một phiếu CHUYỂN KHO (D270): chuyển `so` lô `lo` từ kho đi `d.kho` sang kho nhận `den`, bỏ đúng số đó
    của lô chờ ở kho nhận. Bỏ lô chờ TRƯỚC rồi mới gửi phiếu chuyển: gửi xong là trừ tiếp nợ kho nhận, có thể quay vòng
    về chính lô chờ này."""
    se = _lap("Material Transfer", f"{DAU_TRA}|{d.nhap}|{nguon[0]}|{nguon[1]}\n" + _(
        "Trả nợ lô chờ (D270): phiếu chuyển kho {0} đã chuyển trước {1} {2} khi kho {3} thiếu (nhập tạm {4}) — đổi phần "
        "lô chờ ở kho {5} sang lô {6}.").format(d.chung_tu, flt(so, 6), d.item, d.kho, d.nhap, den, lo), d.nhap,
        {"item_code": d.item, "qty": flt(so, 6), "s_warehouse": d.kho, "t_warehouse": den, "batch_no": lo})
    _lap("Material Issue", f"{DAU_BO}|{se.name}|{d.nhap}|{d.chung_tu}\n" + _(
        "Bỏ lô chờ {0} ở kho {1} (D270): hàng này nay ghi đúng lô {2} theo phiếu chuyển {3}.").format(
        d.lo, den, lo, se.name), d.nhap,
        {"item_code": d.item, "qty": flt(so, 6), "s_warehouse": den, "batch_no": d.lo}).submit()
    se.submit()
    return se.name


def _kho_nhan(d):
    """Kho nhận của dòng phiếu chuyển kho mang nợ `d`; nợ của chứng từ bán → None."""
    return frappe.db.get_value("Stock Entry Detail", d.dong, "t_warehouse") if d.loai == "Stock Entry" else None


def tra_no(item, kho, lo, toi_da, nguon):
    """Trả nợ lô chờ của (mã, kho) từ lô `lo`, tối đa `toi_da` và không quá số lô đang còn; nợ cũ trước. Trả
    [{nhap, loai, chung_tu, lo, so, phieu}]."""
    from sx.api.pos_lo import xuat_duoc_nay

    def duoc(x, k):
        return xuat_duoc_nay(item, k, [x])[x]

    con, ra, xong = flt(toi_da), [], set()
    while True:
        # Đọc lại nợ và số còn của lô MỖI vòng: trả nợ phiếu chuyển kho có thể tự trừ tiếp ở kho khác rồi quay về kho này.
        han = min(con, duoc(lo, kho))
        d = next((x for x in so_no(item, kho) if x.con > EPS and x.nhap not in xong), None) if han > EPS else None
        if not d:
            return ra
        xong.add(d.nhap)
        s = flt(min(d.con, han), 6)
        den = _kho_nhan(d)
        doi = flt(min(s, duoc(d.lo, den)), 6) if den else 0.0
        for so, lam in ((doi, lambda q: _chuyen_tra(d, den, lo, q, nguon)),
                        (flt(s - doi, 6), lambda q: _xuat_tra(d, lo, q, nguon))):
            if so > EPS:
                ra.append(frappe._dict(nhap=d.nhap, loai=d.loai, chung_tu=d.chung_tu, lo=lo, so=so, phieu=lam(so)))
        con -= s


def tra_sau_nhap(phieu, ds):
    """Phiếu nhập kho TP vừa duyệt: `ds` = [(mã, lô, số nhận)] vào kho phiếu → trả nợ lô chờ. Lỗi thì quay lui riêng phần
    trả nợ, báo, KHÔNG chặn phiếu nhập (nợ còn mở — trừ tay ở thẻ)."""
    if not ds or not _phieu(DAU_NHAP, limit=1):
        return []
    return _tu_tra(phieu, lambda: [(item, phieu.kho_dich, lo, so) for item, lo, so in ds if lo and not la_lo_cho(lo)],
                   _("vừa nhập"))


def _tu_tra(phieu, viec, nhan):
    """Trả nợ tự động sau một phiếu đưa hàng vào kho: `viec()` → [(mã, kho, lô, tối đa)]. Cả hoặc không, trong savepoint
    riêng — lỗi chỉ báo cam, phiếu hàng vẫn duyệt. Tên savepoint theo phiếu: trả nợ phiếu chuyển kho gọi lồng vào đây lần
    nữa (D270), trùng tên thì savepoint ngoài bị thay mất."""
    diem = "sx_lo_cho_tra_" + re.sub(r"\W", "_", str(phieu.name), flags=re.ASCII)
    frappe.db.savepoint(diem)
    try:
        ra = []
        for item, kho, lo, so in viec():
            ra += tra_no(item, kho, lo, so, (phieu.doctype, phieu.name))
    except Exception as e:  # noqa: BLE001 — phiếu nhập kho vẫn phải duyệt được
        frappe.db.rollback(save_point=diem)
        frappe.msgprint(_("Chưa trừ được nợ lô chờ vào lô {0}: {1}. Nợ còn mở — trừ tay ở thẻ \"Bán thiếu — lô chờ\" "
                          "(màn Quản lý).").format(nhan, _sach(e)), title=_("Lô chờ"), indicator="orange")
        return []
    if ra:
        from sx.api.kiemke import so_vn

        frappe.msgprint(_("Đã trừ vào lô {0} phần đã giao / chuyển trước khi kho có hàng (lô chờ):").format(nhan) + "<br>"
                        + "<br>".join(_("• {0} {1}: {2} từ lô {3}").format(
                            _("Phiếu chuyển kho") if x.loai == "Stock Entry" else x.loai, x.chung_tu, so_vn(x.so), x.lo)
                                      for x in ra), title=_("Trả nợ lô chờ"), indicator="blue")
    return ra


# ─────────────────────────────────────────── CHUYỂN KHO (D263) ──


def _lo_vao(doc):
    """{(mã, kho, lô): số} phiếu kho vừa đưa VÀO các kho — đọc sổ cái của chính phiếu (lô ERPNext tự chọn, hay một dòng
    nhiều lô, chỉ có đủ ở gói lô của sổ cái; dòng phiếu trong bộ nhớ thì trống)."""
    sle = frappe.get_all("Stock Ledger Entry", filters={"voucher_type": doc.doctype, "voucher_no": doc.name,
                                                        "is_cancelled": 0, "actual_qty": (">", 0)},
                         fields=["item_code", "warehouse", "actual_qty", "batch_no", "serial_and_batch_bundle"])
    goi = {}
    ds = [x.serial_and_batch_bundle for x in sle if x.serial_and_batch_bundle]
    if ds:
        for e in frappe.get_all("Serial and Batch Entry", filters={"parent": ("in", ds)},
                                fields=["parent", "batch_no", "qty"]):
            goi.setdefault(e.parent, []).append((e.batch_no, abs(flt(e.qty))))
    ra = {}
    for x in sle:
        for lo, so in goi.get(x.serial_and_batch_bundle) or [(x.batch_no, flt(x.actual_qty))]:
            if lo:
                k = (x.item_code, x.warehouse, lo)
                ra[k] = flt(ra.get(k, 0) + so, 6)
    return ra


def tra_sau_chuyen(doc, method=None):
    """on_submit của Stock Entry: CHUYỂN KHO đưa hàng vào kho đang nợ → trừ vào đúng các lô vừa chuyển tới, nợ cũ trước.

    Chỉ lô bán được (`_ung_vien` — như nút trừ tay): lô đang thu hồi / chưa duyệt xuất xưởng / hết hạn thì để nợ, báo."""
    if doc.get("purpose") != "Material Transfer":
        return []
    ma = sorted({r.item_code for r in doc.get("items") or [] if r.get("t_warehouse")})
    # Chuyển nguyên liệu ra xưởng chạy hằng ngày: mã chưa từng có lô chờ thì thôi ngay, khỏi đọc cả sổ nợ.
    if not ma or not any(la_lo_cho(b.name) for b in frappe.get_all(
            "Batch", filters={"item": ("in", ma), "name": ("like", "%-CHO%")}, fields=["name"])):
        return []
    khoa = []

    def viec():
        no = {(d.item, d.kho) for d in so_no() if d.con > EPS}
        vao = {k: so for k, so in _lo_vao(doc).items() if k[:2] in no and not la_lo_cho(k[2])}
        duoc = {(i, k): {b for b, _q in _ung_vien(i, k)} for i, k, _lo in vao}
        khoa.extend(k for k in vao if k[2] not in duoc[k[:2]])
        return [(*k, so) for k, so in vao.items() if k not in khoa]

    ra = _tu_tra(doc, viec, _("vừa chuyển tới"))
    if khoa:
        frappe.msgprint(_("Kho đang nợ lô chờ nhưng lô vừa chuyển tới chưa bán được (đang thu hồi, chưa duyệt xuất xưởng "
                          "hoặc hết hạn) nên CHƯA trừ:") + "<br>" + "<br>".join(
            _("• {0}: lô {1} ở kho {2}").format(i, lo, k) for i, k, lo in khoa),
            title=_("Lô chờ"), indicator="orange")
    return ra


def truoc_huy_chuyen(doc, method=None):
    """before_cancel của Stock Entry chuyển kho: huỷ các phiếu xuất trả lấy từ nó TRƯỚC (nợ mở lại) — để sau thì ERPNext
    rút hàng khỏi lô đã xuất trả → lô âm, không huỷ được. D270: rồi tới các phiếu đã trả nợ CHO nó (kho nhận trả lại lô
    thật, nhận lại lô chờ để ERPNext rút ra được); chính nó là phiếu chuyển trả nợ thì huỷ phiếu bỏ lô chờ đi kèm."""
    if doc.get("purpose") != "Material Transfer":
        return
    huy_tra_tu(doc.doctype, doc.name)
    for n in reversed(_nhap_cua(doc)):
        for t in reversed(_tra_cua(n)):
            _huy(t)
    for b in _phieu(DAU_BO, f"{doc.name}|"):
        if (doc_dau(b.remarks) or [None, None])[1] == doc.name:
            _huy(b.name)


def _huy(ten):
    d = frappe.get_doc("Stock Entry", ten)
    if cint(d.docstatus) != 1:
        return                            # đã huỷ theo một phiếu khác trong cùng lượt
    d.flags.ignore_permissions = True
    d.cancel()


def _nhap_cua(doc):
    """Phiếu nhập tạm đã gửi của một chứng từ, cũ trước."""
    return [n.name for n in _phieu(DAU_NHAP, f"{doc.doctype}|{doc.name}|")
            if (doc_dau(n.remarks) or [None] * 3)[1:3] == [doc.doctype, doc.name]]


def _tra_cua(nhap):
    return [t.name for t in _phieu(DAU_TRA, f"{nhap}|") if (doc_dau(t.remarks) or [None, None])[1] == nhap]


def huy_theo(doc, method=None):
    """on_cancel của Sales Invoice / Delivery Note / phiếu chuyển kho: huỷ phiếu xuất trả (lô mới nhận lại) rồi phiếu nhập
    tạm của chứng từ. Phiếu chuyển kho: phiếu trả nợ đã gỡ ở before_cancel (truoc_huy_chuyen)."""
    if doc.doctype == "Stock Entry" and doc.get("purpose") != "Material Transfer":
        return
    for n in _nhap_cua(doc):
        for t in _tra_cua(n):
            _huy(t)
        _huy(n)


def _tra_tu(nguon_dt, nguon_ten):
    """Phiếu xuất trả nợ lấy từ một nguồn (phiếu nhập kho TP), mới trước."""
    return [t.name for t in _phieu(DAU_TRA, desc=True)
            if (doc_dau(t.remarks) or [None] * 4)[2:] == [nguon_dt, nguon_ten]]


def huy_tra_tu(nguon_dt, nguon_ten):
    """Huỷ các phiếu xuất trả lấy từ một nguồn (phiếu nhập kho TP sắp huỷ) — nợ mở lại. Trả số phiếu đã huỷ."""
    ds = _tra_tu(nguon_dt, nguon_ten)
    for t in ds:
        _huy(t)
    return len(ds)


def so_tra_tu(nguon_dt, nguon_ten):
    """{(mã, lô): số} đã xuất trả nợ lô chờ từ một nguồn — huỷ nguồn thì các phiếu này huỷ trước, hàng về lại lô
    (khotp._kiem_hang_con_trong_kho cộng vào số còn)."""
    ra = {}
    for ds in _dong(_tra_tu(nguon_dt, nguon_ten)).values():
        for x in ds:
            k = (x.item_code, x.batch_no)
            ra[k] = ra.get(k, 0.0) + flt(x.transfer_qty)
    return ra


def goc_cua_tra(remarks):
    """Phiếu trả nợ → (loại, số) chứng từ đã giao / chuyển trước; không phải phiếu trả nợ → None."""
    p = doc_dau(remarks)
    if not p or p[0] != DAU_TRA:
        return None
    q = doc_dau(frappe.db.get_value("Stock Entry", p[1], "remarks"))
    return (q[1], q[2]) if q and q[0] == DAU_NHAP else None


def ban_cua_tra(remarks):
    """Như goc_cua_tra nhưng chỉ chứng từ BÁN (truy xuất xuôi: lô này đã tới khách nào). Trả nợ phiếu chuyển kho thì hàng
    còn trong công ty → None."""
    q = goc_cua_tra(remarks)
    return q if q and q[0] != "Stock Entry" else None


def het_hang_ban(doc, r):
    """Dòng bán chưa chọn lô: kho không còn lô bán được nào cho phần này (các dòng khác của chứng từ đã lấy hết) →
    True: cho để trống, phần thiếu vào lô chờ. Còn hàng → người lập phải chọn lô theo HSD trên thùng (W06)."""
    from sx.api.pos_lo import _con_lai, _lo_khoa

    co = {b: flt(q) for b, q in _con_lai(doc, r.item_code, r.warehouse).items() if not la_lo_cho(b)}
    khoa = _lo_khoa(list(co))
    tong = sum(q for b, q in co.items() if q > EPS and b not in khoa)
    khac = sum(flt(x.get("stock_qty")) or flt(x.get("qty")) * (flt(x.get("conversion_factor")) or 1)
               for x in doc.get("items") or []
               if x is not r and x.item_code == r.item_code and x.warehouse == r.warehouse)
    return tong - khac <= EPS


def _sach(e):
    return " ".join(re.sub(r"<[^>]+>", " ", str(e)).split())


# ─────────────────────────────────────────── TRÊN WEB ──
# Thẻ "Bán thiếu — lô chờ" (màn Quản lý).


def _ung_vien(item, kho):
    """Lô bán được của mã ở kho lúc này, mới nhất trước (HSD xa trước = lô nhập sau): [(lô, số)]. Bỏ lô chờ, lô đang thu
    hồi / chưa duyệt xuất xưởng, lô hết hạn (ERPNext đã bỏ)."""
    from erpnext.stock.doctype.batch.batch import get_available_batches

    from sx.api.pos_lo import _lo_khoa, xuat_duoc_nay

    co = get_available_batches(frappe._dict(item_code=item, warehouse=kho, based_on="Expiry"))
    # D271: lô mà lịch sử từng âm thì ERPNext chặn mọi phiếu xuất — không đem ra trừ nợ
    duoc = xuat_duoc_nay(item, kho, list(co))
    co = [(b, min(flt(q), duoc[b])) for b, q in co.items() if not la_lo_cho(b)]
    co = [(b, q) for b, q in co if q > EPS]
    khoa = _lo_khoa([b for b, _q in co])
    return [x for x in reversed(co) if x[0] not in khoa]


def _ke_hoach(item, kho):
    no = flt(sum(d.con for d in so_no(item, kho) if d.con > EPS), 6)
    phan, con = [], no
    for b, q in _ung_vien(item, kho):
        if con <= EPS:
            break
        s = flt(min(q, con), 6)
        phan.append({"lo": b, "so": s})
        con -= s
    return no, phan


def _hsd(ds):
    ds = sorted({b for b in ds if b})
    if not ds:
        return {}
    return {x.name: str(x.expiry_date) if x.expiry_date else None
            for x in frappe.get_all("Batch", filters={"name": ("in", ds)}, fields=["name", "expiry_date"])}


def _ten_ma(ds):
    ds = sorted(set(ds))
    if not ds:
        return {}
    return {x.name: x for x in frappe.get_all("Item", filters={"name": ("in", ds)},
                                             fields=["name", "item_name", "stock_uom"])}


def _can_ma_kho(item, kho):
    """Trừ tay luôn theo MỘT (mã, kho) — thiếu một trong hai là trừ nhầm nợ của mọi mã."""
    if not item or not kho:
        frappe.throw(_("Thiếu mã hàng hoặc kho."))


@frappe.whitelist()
def danh_sach():
    """Nợ lô chờ đang mở theo (mã, kho) + các lần trả gần đây."""
    from sx.config.roles import guard_card

    guard_card(CARD)
    nhom = {}
    for d in so_no():
        if d.con <= EPS:
            continue
        g = nhom.setdefault((d.item, d.kho), {"item": d.item, "kho": d.kho, "con": 0.0, "cu_nhat": d.luc,
                                               "chung_tu": []})
        g["con"] = flt(g["con"] + d.con, 6)
        chuyen = d.loai == "Stock Entry"
        g["chung_tu"].append({"loai": d.loai, "ten": d.chung_tu, "nhap": d.nhap, "luc": d.luc, "con": d.con,
                              "khach": "" if chuyen else frappe.db.get_value(d.loai, d.chung_tu, "customer_name") or "",
                              "den": _kho_nhan(d) or ""})
    tra = [t for t in _phieu(DAU_TRA, desc=True, limit=DA_TRA_TOI_DA) if doc_dau(t.remarks)]
    dong = _dong([t.name for t in tra])
    ma = _ten_ma([g["item"] for g in nhom.values()] + [x.item_code for v in dong.values() for x in v])
    hsd = _hsd([x.batch_no for v in dong.values() for x in v])
    ra_no = []
    for g in nhom.values():
        i = ma.get(g["item"]) or {}
        co = sum(q for _b, q in _ung_vien(g["item"], g["kho"]))
        ra_no.append({**g, "ten": i.get("item_name") or g["item"], "dvt": i.get("stock_uom") or "",
                      "co": flt(co, 6), "so_ngay": max(0, (getdate(nowdate()) - getdate(g["cu_nhat"][:10])).days)})
    da_tra = []
    for t in tra:
        p = doc_dau(t.remarks)
        ban = goc_cua_tra(t.remarks) or ("", "")
        for x in dong.get(t.name, []):
            i = ma.get(x.item_code) or {}
            da_tra.append({"phieu": t.name, "ngay": str(t.posting_date), "item": x.item_code,
                           "ten": i.get("item_name") or x.item_code, "dvt": i.get("stock_uom") or "",
                           "kho": x.s_warehouse, "lo": x.batch_no, "hsd": hsd.get(x.batch_no), "so": flt(x.transfer_qty),
                           "loai": ban[0], "chung_tu": ban[1], "nguon": p[2], "nguon_ten": p[3]})
    return {"bat": bat(), "no": sorted(ra_no, key=lambda g: g["cu_nhat"]), "da_tra": da_tra}


@frappe.whitelist()
def xem_tra(item=None, kho=None):
    """Xem trước TRỪ TAY: nợ của (mã, kho) sẽ trừ vào những lô nào (lô mới nhất trước)."""
    from sx.config.roles import guard_card

    guard_card(CARD)
    _can_ma_kho(item, kho)
    no, phan = _ke_hoach(item, kho)
    hsd = _hsd([x["lo"] for x in phan])
    return {"item": item, "kho": kho, "no": no, "phan": [{**x, "hsd": hsd.get(x["lo"])} for x in phan],
            "thieu": flt(no - sum(x["so"] for x in phan), 6)}


@frappe.whitelist(methods=["POST"])
def tra(item=None, kho=None):
    """TRỪ TAY: trả nợ lô chờ của (mã, kho) từ các lô đang có (máy chủ tính lại lúc bấm). Cả hoặc không."""
    from sx.config.roles import guard_card

    guard_card(CARD)
    _can_ma_kho(item, kho)
    _no, phan = _ke_hoach(item, kho)
    frappe.db.savepoint("sx_lo_cho_tay")
    try:
        ra = []
        for x in phan:
            ra += tra_no(item, kho, x["lo"], x["so"], ("tay", frappe.session.user))
    except Exception as e:  # noqa: BLE001
        frappe.db.rollback(save_point="sx_lo_cho_tay")
        return {"xong": 0, "phieu": [], "loi": _sach(e)}
    return {"xong": flt(sum(x.so for x in ra), 6), "phieu": [x.phieu for x in ra], "loi": None}
