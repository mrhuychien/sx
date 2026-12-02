"""D247 — XUẤT BẢNG ĐƠN GIÁ CÔNG KHOÁN: Excel + bản in (hỏi 02/12/2026: "viết chức năng xuất bảng đơn giá công khoán").

Bảng đơn giá khoán (SX Bang Don Gia — D67 / D80) chỉ sửa được trên form Desk, không có chỗ XEM gọn cả bảng, gửi cho
người khác, hay in dán bảng tin. Xuất:
  · Excel (.xlsx — `xuat_excel`): tiêu đề (công ty, tên bảng, hiệu lực, số dòng), bảng STT · Mã hàng · Tên hàng · Nhóm
    hàng · Cách làm · Đơn giá (đ/hộp) · Ghi chú — xếp theo nhóm hàng rồi tên, giá chung đứng trước các cách làm; số tiền
    là SỐ (cộng / lọc được), lọc sẵn, cố định dòng tiêu đề, in vừa ngang A4; cuối bảng đơn giá làm theo giờ (D225 / D233).
  · Bản in (/banggia?ten=… — sx/www/banggia.*): cùng dữ liệu, chia theo nhóm hàng, chữ ký người lập / giám đốc duyệt.
Giá TẠM (≤ 1 đồng — D224: khai cách làm trước, nhập giá thật sau) không phải giá: in "chưa có giá", ô đơn giá để trống.
Bảng nào: mặc định bảng ÁP DỤNG hôm nay (sx.utils.bang_don_gia — đúng bảng màn Ghi hộp đang tra giá); chọn được bảng
khác (giữ giá cũ để đối chiếu). Mở từ thẻ "Bảng đơn giá khoán" (màn Quản lý) hoặc nút trên form SX Bang Don Gia.
Quyền: quản lý (card "banggia") hoặc ai đọc được SX Bang Don Gia trên Desk. Chỉ đọc.
"""
import io
import unicodedata

import frappe
from frappe import _
from frappe.utils import cint, flt, getdate, now_datetime, nowdate

from sx.config.roles import CARD_ROLES, is_super, user_roles

BG = "SX Bang Don Gia"
BG_DONG = "SX Bang Don Gia Item"
COT = ("STT", "Mã hàng", "Tên hàng", "Nhóm hàng", "Cách làm", "Đơn giá (đ/hộp)", "Ghi chú")
RONG = (6, 16, 46, 22, 15, 16, 34)
GIA_CHUNG = "Giá chung"
CHUA_GIA = "Chưa có giá"
CHU_VN = "aăâbcdđeêfghijklmnoôơpqrstuưvwxyz"
THANH_VN = {"\u0300": 1, "\u0309": 2, "\u0303": 3, "\u0301": 4, "\u0323": 5}     # huyền hỏi ngã sắc nặng


def _guard_bg():
    """Quản lý (card banggia) hoặc người đọc được SX Bang Don Gia trên Desk."""
    roles = user_roles()
    if is_super(roles) or roles & set(CARD_ROLES.get("banggia", [])):
        return
    if frappe.session.user != "Guest" and frappe.has_permission(BG, "read"):
        return
    frappe.throw(_("Bạn không có quyền xem bảng đơn giá khoán."), frappe.PermissionError)


def _khoa_vn(s):
    """Khoá xếp theo bảng chữ cái tiếng Việt: a ă â b c d đ e ê … o ô ơ … u ư, dấu thanh xét SAU chữ cái (a à ả ã á ạ).
    So thẳng mã Unicode thì "Bánh đậu xanh" đứng sau "Bánh trung thu", "Ăn liền" / "Ống quà" xuống tận cuối bảng.
    Khoảng trắng, số, dấu câu đứng trước chữ (như máy xếp chữ Việt thông thường)."""
    chu, thanh = [], []
    for c in unicodedata.normalize("NFD", str(s or "").lower()):
        if c in THANH_VN:
            if thanh:
                thanh[-1] = THANH_VN[c]
        elif unicodedata.combining(c) and chu:
            chu[-1] = unicodedata.normalize("NFC", chu[-1] + c)          # a + ˘ → ă, o + ̛ → ơ, e + ̂ → ê …
        else:
            chu.append(c)
            thanh.append(0)
    return (tuple((1, CHU_VN.index(c)) if len(c) == 1 and c in CHU_VN else (2, c) if c.isalpha() or len(c) > 1
                  else (0, ord(c)) for c in chu), tuple(thanh))


def _dong(v):
    """12500 → "12.500"."""
    return f"{int(round(flt(v))):,}".replace(",", ".")


def _ngay_vn(d):
    d = getdate(d)
    return f"{d.day:02d}/{d.month:02d}/{d.year}"


def _ten_cong_ty():
    """Tên in trên giấy tờ: công ty ở SX Settings (mặc định của site nếu trống). site_config ns_in_ten_cong_ty —
    ô ghi đè dùng chung với phiếu lương (app ns) — khi tên Company trên site viết tắt."""
    if frappe.conf.get("ns_in_ten_cong_ty"):
        return frappe.conf.get("ns_in_ten_cong_ty")
    try:
        from sx.utils import get_settings

        ten = get_settings().get("cong_ty") or frappe.defaults.get_global_default("company")
        return (frappe.db.get_value("Company", ten, "company_name") or ten or "") if ten else ""
    except Exception:
        return ""


def du_lieu(ten=None):
    """Mọi thứ hai bản xuất cần, của bảng `ten` (trống = bảng áp dụng hôm nay)."""
    from sx.utils import bang_don_gia, don_gia_gio, don_gia_gio_2, la_gia_tam

    ap_dung = bang_don_gia(nowdate())
    ten = ten or ap_dung
    if not ten:
        frappe.throw(_("Chưa có bảng đơn giá khoán nào — lập ở Desk: SX Bang Don Gia."))
    b = frappe.db.get_value(BG, ten, ["name", "hieu_luc_tu", "ghi_chu", "docstatus"], as_dict=True)
    if not b or cint(b.docstatus) == 2:
        frappe.throw(_("Không có bảng đơn giá {0}.").format(ten), frappe.DoesNotExistError)
    rows = frappe.get_all(BG_DONG, filters={"parent": ten, "parenttype": BG},
                          fields=["idx", "san_pham", "ten_san_pham", "cach_lam", "don_gia", "ghi_chu"],
                          order_by="idx asc", limit_page_length=0)
    ma = sorted({r.san_pham for r in rows if r.san_pham})
    items = {i.name: i for i in frappe.get_all("Item", filters={"name": ("in", ma)},
                                               fields=["name", "item_name", "item_group"], limit_page_length=0)} if ma else {}
    dong = []
    for r in rows:
        it = items.get(r.san_pham) or {}
        tam = la_gia_tam(r.don_gia)
        dong.append({"ma": r.san_pham or "", "ten": it.get("item_name") or r.ten_san_pham or r.san_pham or "",
                     "nhom": it.get("item_group") or _("Khác"), "cach_lam": r.cach_lam or "",
                     "don_gia": 0.0 if tam else flt(r.don_gia), "gia_tam": tam, "ghi_chu": r.ghi_chu or "",
                     "gia_hien": "" if tam else _dong(r.don_gia)})
    # nhóm hàng → tên → giá chung trước các cách làm; xếp chữ Việt (tên gốc đi kèm khoá để một nhóm luôn liền một khối)
    dong.sort(key=lambda x: (_khoa_vn(x["nhom"]), x["nhom"], _khoa_vn(x["ten"]), x["ten"], x["ma"], x["cach_lam"] != "",
                             _khoa_vn(x["cach_lam"]), x["cach_lam"]))
    nhom = []
    for i, x in enumerate(dong, start=1):
        x["stt"] = i
        if not nhom or nhom[-1]["ten"] != x["nhom"]:
            nhom.append({"ten": x["nhom"], "dong": []})
        nhom[-1]["dong"].append(x)
    return {
        "ten": ten, "hieu_luc_tu": str(getdate(b.hieu_luc_tu)), "hieu_luc": _ngay_vn(b.hieu_luc_tu),
        "ghi_chu": b.ghi_chu or "", "ap_dung": ten == ap_dung, "dong": dong, "nhom": nhom, "so_dong": len(dong),
        "so_ma": len({x["ma"] for x in dong}), "so_gia_tam": sum(1 for x in dong if x["gia_tam"]),
        "gio": [{"nhan": nhan, "gia": flt(g), "gia_hien": _dong(g)}
                for nhan, g in ((_("Làm theo giờ — mức 1"), don_gia_gio()), (_("Làm theo giờ — mức 2"), don_gia_gio_2()))],
        "cong_ty": _ten_cong_ty(), "xuat_luc": now_datetime().strftime("%d/%m/%Y %H:%M"),
    }


@frappe.whitelist()
def danh_sach():
    """Các bảng đơn giá (mới trước) + bảng áp dụng hôm nay — cho thẻ chọn bảng để xuất."""
    _guard_bg()
    from sx.utils import bang_don_gia, la_gia_tam

    ap_dung = bang_don_gia(nowdate())
    dem, tam = {}, {}
    for r in frappe.get_all(BG_DONG, filters={"parenttype": BG}, fields=["parent", "don_gia"], limit_page_length=0):
        dem[r.parent] = dem.get(r.parent, 0) + 1
        if la_gia_tam(r.don_gia):
            tam[r.parent] = tam.get(r.parent, 0) + 1
    bang = [{"name": b.name, "hieu_luc_tu": str(getdate(b.hieu_luc_tu)), "hieu_luc": _ngay_vn(b.hieu_luc_tu),
             "so_dong": dem.get(b.name, 0), "so_gia_tam": tam.get(b.name, 0), "ap_dung": b.name == ap_dung}
            for b in frappe.get_all(BG, filters={"docstatus": ("<", 2)}, fields=["name", "hieu_luc_tu"],
                                    order_by="hieu_luc_tu desc", limit_page_length=0)]
    return {"ap_dung": ap_dung, "bang": bang}


def lam_xlsx(d):
    """Bytes tệp .xlsx của bảng (dữ liệu từ du_lieu)."""
    from openpyxl import Workbook
    from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
    from openpyxl.utils import get_column_letter

    wb = Workbook()
    ws = wb.active
    ws.title = "Bang don gia"
    n = len(COT)
    cuoi = get_column_letter(n)
    ke = Side(style="thin", color="B8C2CC")
    o_ke = Border(left=ke, right=ke, top=ke, bottom=ke)
    dong_tieu_de = [
        (d["cong_ty"].upper() if d["cong_ty"] else "", Font(bold=True, size=11, color="0C4A6E")),
        ("BẢNG ĐƠN GIÁ CÔNG KHOÁN", Font(bold=True, size=16)),
        (f"Bảng {d['ten']} — hiệu lực từ {d['hieu_luc']}{' (đang áp dụng)' if d['ap_dung'] else ''} · "
         f"{d['so_dong']} dòng · {d['so_ma']} mã hàng"
         + (f" · {d['so_gia_tam']} dòng chưa có giá" if d["so_gia_tam"] else ""), Font(size=10, color="444444")),
        (f"Xuất lúc {d['xuat_luc']}" + (f" · Ghi chú: {d['ghi_chu']}" if d["ghi_chu"] else ""),
         Font(size=9, italic=True, color="666666")),
    ]
    for i, (chu, font) in enumerate(dong_tieu_de, start=1):
        ws.cell(row=i, column=1, value=chu).font = font
        ws.merge_cells(f"A{i}:{cuoi}{i}")
    ws.row_dimensions[2].height = 24
    dau = len(dong_tieu_de) + 2                                   # chừa một dòng trống
    for j, c in enumerate(COT, start=1):
        o = ws.cell(row=dau, column=j, value=c)
        o.font = Font(bold=True, color="FFFFFF")
        o.fill = PatternFill("solid", fgColor="0C4A6E")
        o.alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)
        o.border = o_ke
    ws.row_dimensions[dau].height = 22
    r = dau
    for x in d["dong"]:
        r += 1
        ghi = "; ".join(s for s in (f"{CHUA_GIA} (giá tạm 1 đ)" if x["gia_tam"] else "", x["ghi_chu"]) if s)
        gia = None if x["gia_tam"] else x["don_gia"]
        for j, v in enumerate((x["stt"], x["ma"], x["ten"], x["nhom"], x["cach_lam"] or GIA_CHUNG, gia, ghi), start=1):
            o = ws.cell(row=r, column=j, value=v)
            if isinstance(v, str) and v.startswith("="):
                o.data_type = "s"        # "=…" là chữ người gõ, không phải công thức (chống chèn công thức — như D176)
            o.border = o_ke
            o.alignment = Alignment(vertical="top", wrap_text=j in (3, 7))
            if j == 6:
                o.number_format = "#,##0"
            if x["gia_tam"] and j in (6, 7):
                o.font = Font(color="B42318", bold=j == 7)
    if d["dong"]:
        ws.auto_filter.ref = f"A{dau}:{cuoi}{r}"
    ws.freeze_panes = f"A{dau + 1}"
    r += 2
    ws.cell(row=r, column=2, value="ĐƠN GIÁ LÀM THEO GIỜ").font = Font(bold=True, color="0C4A6E")
    for g in d["gio"]:
        r += 1
        ws.cell(row=r, column=2, value=g["nhan"])
        o = ws.cell(row=r, column=6, value=g["gia"])
        o.number_format = '#,##0 "đ/giờ"'
    r += 2
    ws.cell(row=r, column=2, value=(f"\"{GIA_CHUNG}\": áp cho mọi cách làm của mã đó, trừ cách làm có dòng giá riêng. "
                                    "Số tiền đã chấm không đổi theo khi sửa bảng giá.")).font = Font(size=9, italic=True)
    for j, w in enumerate(RONG, start=1):
        ws.column_dimensions[get_column_letter(j)].width = w
    ws.page_setup.orientation = "portrait"
    ws.page_setup.paperSize = ws.PAPERSIZE_A4
    ws.page_setup.fitToWidth = 1
    ws.page_setup.fitToHeight = 0
    ws.sheet_properties.pageSetUpPr.fitToPage = True
    ws.print_title_rows = f"{dau}:{dau}"
    ws.print_options.horizontalCentered = True
    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()


def ten_tep(d):
    return f"Bang-don-gia-khoan-{d['ten']}.xlsx".replace(" ", "-").replace("/", "-")


@frappe.whitelist()
def xuat_excel(ten=None):
    """Tải .xlsx bảng đơn giá (GET — trình duyệt tải thẳng; bấm từ thẻ Quản lý hoặc form Desk)."""
    _guard_bg()
    d = du_lieu(ten)
    frappe.local.response.filename = ten_tep(d)
    frappe.local.response.filecontent = lam_xlsx(d)
    frappe.local.response.type = "download"
