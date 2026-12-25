"""Chứng từ bán: dòng bán nhiều hơn số còn của lô đang gắn → tự chia sang các lô khác (D221 phiếu POS; D222 hoá đơn bán
trừ kho, phiếu giao).

ERPNext gắn MỖI DÒNG MỘT LÔ (ô batch_no): chọn mã là nó điền lô đầu tiên còn hàng — lúc đó số lượng mới là 1
(erpnext/stock/get_item_details.update_stock; màn POS và hoá đơn / phiếu giao trên Desk như nhau) — rồi tăng số lượng thì
dòng vẫn mang lô đó; người lập chọn tay cũng chỉ một ô lô. Màn POS chỉ kiểm TỔNG tồn của mã, không kiểm từng lô; tới lúc
gửi ERPNext dựng gói lô MỘT lô cho cả số lượng của dòng (on_submit) và báo lô âm ("Batch No … has negative stock") — dù
các lô cộng lại thừa đủ.

Ở đây (before_submit, trước khi ERPNext dựng gói lô): dòng có lô mà lô đó không đủ — số còn ERPNext tính (đã trừ phiếu
POS khác chưa đóng ca, hàng giữ chỗ; bỏ lô hết hạn), trừ tiếp phần các dòng trước của chính phiếu này; chứng từ đặt tay
ngày giờ ghi sổ thì lấy số nhỏ hơn giữa lúc ghi sổ và hiện tại — thì lấy hết phần còn của lô đó, phần thiếu lấy lần lượt
các lô khác theo HSD gần trước (FEFO). Lô đang thu hồi (W26) / chưa duyệt xuất xưởng (W08) xếp sau cùng: chỉ đụng tới khi
lô bán được không đủ — để chốt bán báo đúng lý do thay cho "lô âm". Phiếu POS: cả lô đang gắn bị khoá cũng xuống cuối
(ERPNext tự gắn, thu ngân không chọn). Hoá đơn / phiếu giao: lô đang gắn luôn lấy trước (W06 — người lập chọn theo thùng
hàng giao; lô đó bị khoá thì chốt bán chặn, không lặng lẽ đổi lô), gửi xong báo lại các dòng đã chia (bao_chia) để đối
chiếu. Ghi thành MỘT gói lô (Serial and Batch Bundle) nhiều lô cho dòng đó: dòng, giá, tiền không đổi; đóng ca gộp hoá
đơn mang nguyên gói lô sang hoá đơn bán. Các lô cộng lại vẫn không đủ thì để nguyên — ERPNext báo như cũ.

D261 (hoá đơn / phiếu giao — không phải phiếu POS): các lô bán được cộng lại vẫn không đủ → lấy hết phần đang có, phần
THIẾU ghi vào lô chờ của mã (sx.api.lo_cho: nhập tạm đúng phần thiếu ngay trước chứng từ, trừ vào lô nhập kho sau).
Dòng chưa chọn lô mà kho không còn lô bán được (banhang.kiem_lo_ban cho để trống) cũng đi đường này. Dòng được ghi lô chờ
thì lô đang thu hồi / chưa duyệt xuất xưởng (trừ lô người lập chọn) không lấp chỗ thiếu — thiếu vào lô chờ. Tắt ở SX Settings →
"Bán thiếu hàng: ghi vào lô chờ" thì như cũ (ERPNext báo lô âm).

Không chia: phiếu trả hàng; hoá đơn không trừ kho; dòng đã mang lô của hoá đơn gộp từ POS.

D265 — POS KHÔNG CẦN LÔ (SX Settings → "Bán POS không cần chọn lô", mặc định bật): màn POS không thấy lô (sx.va_erpnext
bản vá 3), phiếu POS gửi đi không lô (bo_lo_pos). Phiếu POS không ghi sổ kho; hàng chỉ ra khỏi sổ lúc ĐÓNG CA — hoá đơn
gộp (Sales Invoice is_consolidated). Lúc đó mới gán lô cho các dòng không lô (_dong_ca): lô tồn cũ trước (hàng cũ chưa
rõ HSD — D191), rồi HSD gần trước; bỏ lô đang thu hồi, chưa duyệt xuất xưởng, hết hạn; một dòng nhiều lô được. Không đủ
thì phần thiếu vào lô chờ — kể cả khi tắt "Bán thiếu hàng: ghi vào lô chờ" và kể cả mã không phải thành phẩm: khách đã
cầm hàng về, đóng ca không được kẹt. Mỗi (mã, kho) một phiếu nhập tạm.
Phiếu trả hàng ở quầy: phiếu POS không lô; hoá đơn trả gộp lấy lại lô của dòng hoá đơn gốc (ERPNext tự dựng từ gói lô
gốc), dòng gốc không có gói lô thì vào lô tồn cũ (_lo_tra). Phần đóng ca chạy cả khi TẮT cài đặt — phiếu POS không lô đã
bán trước lúc tắt vẫn phải đóng ca được. Mã quản lý số serial: không đụng.
"""

from collections import OrderedDict

import frappe
from frappe import _
from frappe.utils import cint, flt, getdate

EPS = 1e-9


def chia(can, co):
    """Hàm thuần: lấy đủ `can` từ các lô `co` = [(lô, số còn)] theo đúng thứ tự đưa vào. Trả {lô: số}; None khi các
    lô cộng lại không đủ."""
    ra, con = {}, flt(can)
    for b, q in co:
        lay = min(flt(q), con)
        if lay > EPS:
            ra[b] = ra.get(b, 0.0) + lay
            con -= lay
    return ra if con <= EPS else None


def chia_thieu(can, co):
    """Hàm thuần: lấy hết phần các lô `co` đang có (theo thứ tự) tới đủ `can`. Trả ({lô: số}, phần còn thiếu)."""
    ra, con = {}, flt(can)
    for b, q in co:
        lay = min(flt(q), con)
        if lay > EPS:
            ra[b] = ra.get(b, 0.0) + lay
            con -= lay
    return ra, max(con, 0.0)


def _xet(doc):
    """Chứng từ cần chia lô (xem đầu module)."""
    if cint(doc.get("is_return")):
        return False
    if doc.doctype == "Sales Invoice":
        return bool(cint(doc.get("update_stock")))
    return True


def khong_lo(settings=None):
    """SX Settings → "Bán POS không cần chọn lô" (D265) — chưa migrate thì bật."""
    from sx.utils import get_settings

    v = (settings or get_settings()).get("pos_khong_lo")
    return True if v is None else bool(cint(v))


def _gop_pos(doc):
    """Hoá đơn (bán / trả hàng) ERPNext gộp từ phiếu POS lúc đóng ca, có trừ kho."""
    return bool(doc.doctype == "Sales Invoice" and cint(doc.get("is_consolidated")) and cint(doc.get("update_stock")))


def _ma_lo(item):
    """Mã có quản lý lô, không quản lý số serial."""
    return bool(cint(frappe.get_cached_value("Item", item, "has_batch_no"))
                and not cint(frappe.get_cached_value("Item", item, "has_serial_no")))


def _dong_khong_lo(doc):
    """Dòng của mã quản lý lô mà chưa có lô nào (ô lô / gói lô) — trừ mã đang tạm tắt lô (D198)."""
    tam = set(getattr(doc.flags, "sx_tam_tat_lo", None) or [])
    return [r for r in doc.get("items") or []
            if r.get("item_code") and not r.get("batch_no") and not r.get("serial_and_batch_bundle")
            and r.item_code not in tam and _ma_lo(r.item_code)]


def bo_lo_pos(doc, method=None):
    """before_validate của POS Invoice, và đầu before_submit (D265): bỏ lô khỏi các dòng bán. Bỏ cả cờ has_batch_no mà
    màn POS mở từ trước lúc cập nhật còn gửi lên — ERPNext thấy cờ đó là đòi chọn lô. Dòng đã có gói lô (thu ngân chọn
    nhiều lô ở màn cũ) giữ nguyên. Phiếu trả hàng: chỉ bỏ cờ ở dòng không lô. use_serial_batch_fields = 0: ERPNext bản mới thấy 1 mà trống lô là tự chọn lô."""
    tra = cint(doc.get("is_return"))
    if not tra and not khong_lo():
        return
    for r in doc.get("items") or []:
        if not r.get("item_code") or r.get("serial_and_batch_bundle") or not _ma_lo(r.item_code):
            continue
        if not tra:
            r.batch_no, r.use_serial_batch_fields = None, 0
        elif r.get("batch_no"):
            continue
        if r.get("has_batch_no"):
            r.has_batch_no = 0


def _tra_pos(doc):
    """Phiếu POS trả hàng mà dòng gốc bán KHÔNG lô: use_serial_batch_fields = 1 với ô lô trống — để 0 thì ERPNext đi tìm
    gói lô của dòng gốc, không có là chặn "No Serial / Batches are available for return". Dòng gốc có lô: như cũ."""
    for r in _dong_khong_lo(doc):
        goc = r.get("pos_invoice_item")
        if not (goc and frappe.db.get_value("POS Invoice Item", goc, "serial_and_batch_bundle")):
            r.use_serial_batch_fields = 1


def truoc_kiem_gop(doc, method=None):
    """before_validate của Sales Invoice gộp từ POS: dòng không lô thì use_serial_batch_fields = 0 — để 1 thì lúc lưu
    ERPNext tự điền ô lô (một lô cho cả dòng, không tránh lô thu hồi)."""
    if _gop_pos(doc):
        for r in _dong_khong_lo(doc):
            r.use_serial_batch_fields = 0


def _dong_ca(doc):
    """Hoá đơn gộp lúc đóng ca (D265): gán lô cho các dòng không lô — xem đầu module."""
    from sx.api.lo_cho import lo_cho_cua, nhap_tam
    from sx.utils import la_lo_ton_cu

    dong = [(r, _so_ban(r)) for r in _dong_khong_lo(doc) if r.get("warehouse")]
    dong = [(r, can) for r, can in dong if can > EPS]
    if not dong:
        return
    con = {}
    for r, _can in dong:
        k = (r.item_code, r.warehouse)
        if k not in con:
            lo = _con_lai(doc, *k)
            khoa = _lo_khoa(list(lo))
            con[k] = OrderedDict((b, flt(lo[b])) for b in sorted(lo, key=lambda b: not la_lo_ton_cu(b))
                                 if b not in khoa and not _la_lo_cho(b))
    # Dòng đã có ô lô (lo_cu vừa gán cho phiếu lập trước lúc bật lô) chưa vào sổ — trừ ra. Dòng có gói lô thì _con_lai đã
    # trừ rồi: phiếu POS gốc của nó còn tính là giữ chỗ tới khi đóng ca xong.
    for r in doc.get("items") or []:
        k = (r.get("item_code"), r.get("warehouse"))
        if r.get("batch_no") and not r.get("serial_and_batch_bundle") and r.batch_no in con.get(k, {}):
            con[k][r.batch_no] -= _so_ban(r)
    phan, thieu = [], OrderedDict()             # phan: song song với dong
    for r, can in dong:
        k = (r.item_code, r.warehouse)
        p, t = chia_thieu(can, list(con[k].items()))
        for b, q in p.items():
            con[k][b] -= q
        phan.append(p)
        if t > EPS:
            thieu.setdefault(k, []).append((r, p, t))
    bao = []
    for (item, kho), ds in thieu.items():
        lo, so = lo_cho_cua(item), flt(sum(t for _r, _p, t in ds), 6)
        nhap = nhap_tam(doc, ds[0][0], so, lo)
        for _r, p, t in ds:
            p[lo] = t
        bao.append(frappe._dict(ten=ds[0][0].get("item_name") or item, kho=kho, so=so, lo=lo, nhap=nhap))
    for (r, can), p in zip(dong, phan):
        r.serial_and_batch_bundle = _tao_goi(doc, r, can, p)
        r.use_serial_batch_fields = 0
    if bao:
        doc.flags.sx_dong_ca_thieu = bao


def _lo_tra(doc):
    """Hoá đơn TRẢ HÀNG gộp lúc đóng ca (D265): dòng không lô → về lô của dòng hoá đơn gốc (ERPNext dựng gói lô từ gói lô
    gốc khi use_serial_batch_fields = 0); dòng gốc không có gói lô (bán lúc mã chưa có lô, không tìm được dòng gốc) → lô
    tồn cũ của mã."""
    for r in _dong_khong_lo(doc):
        goc = r.get("sales_invoice_item")
        if goc and frappe.db.get_value("Sales Invoice Item", goc, "serial_and_batch_bundle"):
            r.use_serial_batch_fields = 0
        else:
            r.batch_no, r.use_serial_batch_fields = _lo_ton_cu(r.item_code), 1


def _lo_ton_cu(item):
    """Lô tồn cũ — chưa rõ HSD (D191) của mã; chưa có thì tạo, không HSD."""
    from sx.api.lo_cu import moc_bat_lo
    from sx.api.mfg import tao_batch
    from sx.sx.doctype.sx_kiem_ke.sx_kiem_ke import ma_lo_ton_cu

    lo = (moc_bat_lo().get(item) or {}).get("lo_cu") or ma_lo_ton_cu(item)
    if not frappe.db.exists("Batch", lo):
        tao_batch(item, lo)
        frappe.db.set_value("Batch", lo, {"expiry_date": None, "description": _(
            "Tồn KHÔNG LÔ chưa rõ HSD (khách trả hàng ở quầy POS, không rõ lô đã bán — D265).")}, update_modified=False)
    return lo


def _so_ban(r):
    """Số của dòng theo ĐVT kho."""
    return flt(r.get("stock_qty")) or flt(r.get("qty")) * (flt(r.get("conversion_factor")) or 1)


def chia_lo(doc, method=None):
    """Hook before_submit của POS Invoice, Sales Invoice, Delivery Note."""
    if doc.doctype == "POS Invoice":
        if cint(doc.get("is_return")):
            _tra_pos(doc)
        else:
            bo_lo_pos(doc)
    elif _gop_pos(doc):
        _lo_tra(doc) if cint(doc.get("is_return")) else _dong_ca(doc)
        return
    if not _xet(doc):
        return
    giu = doc.doctype != "POS Invoice"
    ton, dung, da_chia = {}, {}, []
    cho = _cho(doc) if giu else (lambda r: False)
    for r in doc.get("items") or []:
        b = r.get("batch_no")
        if r.get("serial_and_batch_bundle") or not r.get("warehouse") or not b and not cho(r):
            continue
        can = _so_ban(r)
        if can <= EPS:
            continue
        k = (r.item_code, r.warehouse)
        if k not in ton:
            ton[k] = _con_lai(doc, r.item_code, r.warehouse)
        da = dung.setdefault(k, {})
        con = [(x, flt(q) - da.get(x, 0.0)) for x, q in ton[k].items() if not (giu and _la_lo_cho(x))]
        co_b = dict(con).get(b, 0.0) if b else 0.0
        if b and co_b + EPS >= can:
            da[b] = da.get(b, 0.0) + can
            continue
        khoa = _lo_khoa([x for x, _q in con])
        # sorted giữ thứ tự HSD gần trước của ERPNext cho các lô cùng hạng
        thu_tu = sorted(con, key=lambda x: (not (giu and x[0] == b), x[0] in khoa, x[0] != b))
        # D261: dòng được ghi lô chờ thì lô khoá (trừ lô người lập chọn) không lấp chỗ thiếu — thiếu vào lô chờ
        ban_duoc = [x for x in thu_tu if x[0] == b or x[0] not in khoa] if cho(r) else thu_tu
        phan = chia(can, ban_duoc)
        if not b and phan:
            continue                      # chưa chọn lô mà kho đủ hàng: như cũ (chặn chọn lô / ERPNext tự chọn)
        nhap = None
        if not phan:
            if not cho(r):
                continue
            from sx.api.lo_cho import lo_cho_cua, nhap_tam

            phan, thieu = chia_thieu(can, ban_duoc)
            lo = lo_cho_cua(r.item_code)
            nhap = nhap_tam(doc, r, thieu, lo)
            phan[lo] = phan.get(lo, 0.0) + thieu
        r.serial_and_batch_bundle = _tao_goi(doc, r, can, phan)
        r.batch_no = None
        r.use_serial_batch_fields = 0
        for x, q in phan.items():
            da[x] = da.get(x, 0.0) + q
        da_chia.append(frappe._dict(idx=r.get("idx"), ten=r.get("item_name") or r.item_code, can=can, lo=b, con=co_b,
                                    phan=phan, nhap=nhap))
    if da_chia:
        doc.flags.sx_chia_lo = da_chia


def _la_lo_cho(b):
    from sx.api.lo_cho import la_lo_cho

    return la_lo_cho(b)


def _cho(doc):
    """Hàm (dòng) → dòng này được ghi phần thiếu vào lô chờ không (D261): thành phẩm có lô, không tạm tắt lô (D198),
    SX Settings đang bật."""
    from sx.api.lo_cho import bat

    if not bat():
        return lambda r: False
    from sx.utils import items_tp

    tp = {i.name for i in items_tp(["name"])}
    tam = set(getattr(doc.flags, "sx_tam_tat_lo", None) or [])
    return lambda r: (r.item_code in tp and r.item_code not in tam
                      and bool(cint(frappe.get_cached_value("Item", r.item_code, "has_batch_no"))))


def bao_chia(doc, method=None):
    """on_submit của Sales Invoice / Delivery Note — đứng cuối, gửi xong mới báo: các dòng chia_lo đã lấy thêm lô khác,
    để người lập đối chiếu với lô trên thùng hàng đã giao (truy xuất xuôi W06)."""
    from sx.api.kiemke import so_vn

    ca = getattr(doc.flags, "sx_dong_ca_thieu", None)
    if ca:
        frappe.msgprint(
            _("Đóng ca POS: trên sổ các lô bán được không đủ số đã bán — phần thiếu ghi vào LÔ CHỜ:") + "<br>" + "<br>".join(
                _("• {0} · {1}: thiếu {2} (phiếu nhập tạm {3})").format(x.ten, x.kho, so_vn(x.so), x.nhap) for x in ca)
            + "<br><br>" + _("Nhập / chuyển hàng của mã vào kho đó thì tự trừ. Kho vẫn còn hàng mà báo thiếu: lô đang thu "
                             "hồi, chưa duyệt xuất xưởng hoặc hết hạn — xem lại hàng ở cửa hàng."),
            title=_("Đóng ca — thiếu lô"), indicator="orange")
    ds = getattr(doc.flags, "sx_chia_lo", None)
    if not ds:
        return
    hsd = {x.name: x.expiry_date for x in frappe.get_all(
        "Batch", filters={"name": ("in", sorted({b for x in ds for b in x.phan}))}, fields=["name", "expiry_date"])}

    def lo(b, q):
        if _la_lo_cho(b):
            return _("LÔ CHỜ {0} {1} (thiếu hàng — trừ vào lô nhập kho sau)").format(b, so_vn(q))
        return f"{b} {so_vn(q)}" + (f" (HSD {getdate(hsd[b]).strftime('%d/%m/%Y')})" if hsd.get(b) else "")

    frappe.msgprint(
        _("Lô trên dòng không đủ số bán — đã lấy thêm lô khác (HSD gần trước):") + "<br>" + "<br>".join(
            _("• Dòng {0} · {1}: bán {2}, {3} {4} → ghi {5}").format(
                x.idx, x.ten, so_vn(x.can), _("lô {0}").format(x.lo) if x.lo else _("chưa chọn lô —"),
                _("chỉ còn {0}").format(so_vn(x.con)) if x.con > EPS else _("không còn hàng bán được"),
                " + ".join(lo(b, q) for b, q in x.phan.items()))
            for x in ds)
        + "<br><br>" + _("Đối chiếu với lô trên thùng hàng đã giao. Sai lô: huỷ chứng từ, chọn lại lô cho dòng (nhiều "
                         "lô thì chọn trong gói lô của dòng) rồi gửi lại.")
        + ("<br><br>" + _("Phần thiếu đã ghi vào LÔ CHỜ (phiếu nhập tạm {0}): duyệt phiếu nhập kho thành phẩm của mã thì "
                          "tự trừ vào lô mới nhập — xem thẻ \"Bán thiếu — lô chờ\" ở màn Quản lý.").format(
            ", ".join(x.nhap for x in ds if x.get("nhap"))) if any(x.get("nhap") for x in ds) else ""),
        title=_("Bán thiếu — lô chờ") if any(x.get("nhap") for x in ds) else _("Đã chia lô"), indicator="orange")


def _con_lai(doc, item, kho):
    """{lô: số còn} của mã tại kho lúc ghi phiếu, xếp HSD gần trước — đúng cách ERPNext tính khi tự chọn lô (đã trừ phiếu
    POS chưa đóng ca, hàng giữ chỗ; bỏ lô hết hạn / tắt). Chứng từ đặt tay ngày giờ ghi sổ (ghi lùi): lấy số nhỏ hơn giữa
    lúc ghi sổ và hiện tại — lô đã bán bớt sau lúc đó, lô có hàng sau lúc đó không lấy được."""
    from erpnext.stock.doctype.batch.batch import get_available_batches

    def hoi(**k):
        return get_available_batches(frappe._dict(item_code=item, warehouse=kho, company=doc.get("company"),
                                                  based_on="Expiry", **k))

    ra = hoi(posting_date=doc.get("posting_date"), posting_time=doc.get("posting_time"))
    if cint(doc.get("set_posting_time")):
        nay = hoi()
        ra = OrderedDict((b, min(flt(q), flt(nay.get(b)))) for b, q in ra.items())
    return ra


def _lo_khoa(ds):
    """Lô không bán được: đang thu hồi (W26) hoặc chưa duyệt xuất xưởng BM.08.04 (W08)."""
    from sx.api.thuhoi import lo_dang_thu_hoi
    from sx.api.xuatxuong import lo_chua_duyet

    return set(lo_dang_thu_hoi(ds)) | set(lo_chua_duyet(ds))


def _tao_goi(doc, r, can, phan):
    """Gói lô NHÁP nhiều lô cho dòng `r` (gửi cùng chứng từ: POS Invoice on_submit / sổ kho của hoá đơn) — tên gói."""
    from erpnext.stock.serial_batch_bundle import SerialBatchCreation
    from erpnext.stock.utils import get_combine_datetime

    return SerialBatchCreation({
        "item_code": r.item_code, "warehouse": r.warehouse, "company": doc.get("company"),
        "voucher_type": doc.doctype, "voucher_no": doc.name, "voucher_detail_no": r.name,
        "posting_datetime": get_combine_datetime(doc.get("posting_date"), doc.get("posting_time")),
        "qty": can, "type_of_transaction": "Outward", "batches": frappe._dict(phan), "do_not_submit": True,
    }).make_serial_and_batch_bundle().name
