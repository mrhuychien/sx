"""Phiếu nhập kho thành phẩm — CHỨNG TỪ ĐỘC LẬP, sinh ra tồn kho TP (D62).

═══ LUỒNG ═══
    Người lập (QC / tổ đóng gói)  →  ghi hàng chuyển sang kho: loại nào, bao nhiêu
    →  PHIẾU NHÁP
    Thủ kho  →  đếm thật, sửa số cho khớp  →  DUYỆT
    →  lệnh SX chạy theo SỐ ĐẾM, hàng vào Kho TP, tồn cập nhật

═══ KHÔNG LIÊN QUAN GÌ TỚI GHI HỘP ═══
Bảng vào hộp chấm công cho từng người để tính lương khoán. Phiếu này ghi hàng thật
chuyển vào kho. Hai việc, hai người, hai thời điểm — không cái nào là đầu vào của
cái nào, và không cái nào chặn cái nào.

Trước D62 tôi lấy bảng vào hộp làm số điền sẵn cho phiếu. Nghe thì tiện, nhưng nó
buộc hai việc vào nhau: chưa chấm xong thì không lập được phiếu, sửa bảng thì phiếu
lệch, và người dùng phải hiểu cả hai mới dùng được một. Bỏ hẳn.

Đối chiếu "vào hộp bao nhiêu / nhập kho bao nhiêu" là việc của BÁO CÁO bên Quản lý,
không phải của ràng buộc lúc nhập liệu.
"""

import json
import math

import frappe
from frappe import _
from frappe.utils import add_days, cint, flt, getdate, nowdate

from sx.config.roles import CARD_ROLES, QUAN_LY, guard_card, is_super, user_roles
from sx.utils import get_bom_active, get_settings, items_tp, nap_bom, nho, nhom_tp

# Khoảng ngày dùng CHUNG cho "còn được nhập": danh sách chờ nhận, nút tải, và
# lần kiểm lúc duyệt. Ba chỗ lấy ba khoảng khác nhau thì màn hình mời nhập một
# số mà lúc duyệt lại bảo vượt trần.
SO_NGAY_TRAN = 30

# D230: mốc tính nợ vào hộp (SX Settings) + phần đã chấm trước mốc mà chưa nhập kho, chụp lúc đặt mốc.
TRUONG_MOC_VH, TRUONG_MANG_SANG = "no_vh_tu_ngay", "no_vh_mang_sang"


def _moc_vh():
    """(mốc tính nợ vào hộp, {mã: [(ngày chấm, số chưa nhập kho)]}) — chưa đặt mốc: (None, {}).

    Phần mang sang giữ NGÀY CHẤM để hết hạn như hàng chấm thường (cửa sổ SO_NGAY_TRAN ngày): hàng chấm 03/10 mà
    không bao giờ nhập kho thì cũng thôi che nợ từ 02/11, không nằm lì tới hết 30 ngày sau mốc."""
    s = get_settings()
    moc = s.get(TRUONG_MOC_VH)
    if not moc:
        return None, {}
    try:
        mang = json.loads(s.get(TRUONG_MANG_SANG) or "{}")
    except (ValueError, TypeError):
        mang = {}
    ra = {}
    for item, ds in (mang.items() if isinstance(mang, dict) else []):
        try:
            ra[item] = [(getdate(d), flt(q)) for d, q in ds]
        except Exception:
            continue                    # dòng hỏng (sửa tay?) — bỏ, đừng làm hỏng cả màn nhập kho
    return getdate(moc), ra


def _cua_so(tu, den, mm=None):
    """Cửa sổ "đã chấm − đã nhận" khi đã đặt mốc tính nợ vào hộp (D230) → (từ ngày, {mã: số chấm mang sang}).

    Cửa sổ chạm vào trước mốc mà kết thúc từ mốc trở đi thì bắt đầu ĐÚNG mốc — chứng từ trước mốc không tính nữa —
    và cộng phần đã chấm trước mốc mà chưa nhập kho (chụp lúc đặt mốc): hàng chấm 31/10, 01/11 mới nhập kho không
    thành nợ. Cửa sổ nằm hẳn trước / hẳn sau mốc: như cũ. Mọi chỗ tính chấm − nhận (chờ nhận, tải, vượt lúc duyệt,
    đối soát nợ) đi qua đây — lệch nhau là màn hình mời nhập một số mà lúc duyệt lại ghi nợ."""
    tu = getdate(tu)
    moc, mang = mm or _moc_vh()
    if moc and tu < moc <= getdate(den):
        cong = {}
        for item, ds in mang.items():
            q = sum(q for d, q in ds if d >= tu)            # chỉ phần chấm còn nằm trong cửa sổ
            if q > 1e-6:
                cong[item] = flt(q, 3)
        return moc, cong
    return tu, {}


@frappe.whitelist()
def danh_muc_tp():
    """Thành phẩm chọn được khi lập phiếu — xem sx.utils.items_tp: Item thuộc Item
    Group đã chọn trong SX Settings, HOẶC Item gắn "Nhóm SX" = TP.

    Rỗng thì kèm `goi_y`: những Item CÓ BOM active mà chưa được tính là TP, kèm Item
    Group của nó để chọn thẳng nhóm đó trong SX Settings. Bế tắc kiểu "không tìm thấy
    sản phẩm nào" mà không nói vì sao là bế tắc không lối ra.
    """
    guard_card("nhapkhotp")
    ds = items_tp(fields=["name", "item_name", "stock_uom", "shelf_life_in_days"])
    # Một truy vấn cho cả danh mục, không gọi get_bom_active từng mã.
    co_bom_set = set(frappe.get_all(
        "BOM", filters={"is_active": 1, "is_default": 1, "docstatus": 1},
        pluck="item", distinct=True))
    _nap_uom([i.name for i in ds])
    from sx.utils import nap_cong_bo

    nap_cong_bo([i.name for i in ds])                 # D127: một lần cho cả danh mục
    rows = [
        {"item": i.name, "ten": i.item_name or i.name, "dvt": i.stock_uom or "",
         "uoms": _uom_cua(i.name, i.stock_uom),
         # D97: chưa có BOM vẫn chọn được — nhập tạm + ghi nợ. Cờ này để màn
         # hình nói ra NGAY lúc chọn, không đợi tới lúc duyệt.
         "co_bom": i.name in co_bom_set,
         # D114/D127: hạn dùng — màn hình điền sẵn HSD = ngày phiếu + hạn dùng.
         **_han_dung_js(i.name, i.get("shelf_life_in_days"))}
        for i in ds
    ]
    if rows:
        return {"rows": rows, "goi_y": []}

    co_bom = frappe.get_all(
        "BOM", filters={"is_active": 1, "docstatus": 1}, pluck="item", distinct=True)
    da_chon = set(nhom_tp())
    goi_y = [
        {"item": i.name, "ten": i.item_name or i.name,
         "nhom": i.item_group or "", "nhom_sx": i.custom_sx_nhom or ""}
        for i in frappe.get_all(
            "Item", filters={"name": ("in", co_bom or [""]), "disabled": 0},
            fields=["name", "item_name", "item_group", "custom_sx_nhom"],
            order_by="item_group, item_name",
        )
        if (i.custom_sx_nhom or "") != "TP" and (i.item_group or "") not in da_chon
    ]
    # Gom theo Item Group: chọn MỘT nhóm trong SX Settings là xong cả cụm, nên phải
    # cho người dùng thấy cụm chứ không phải danh sách Item rời rạc.
    cum = {}
    for g in goi_y:
        cum.setdefault(g["nhom"] or "(chưa có nhóm hàng)", []).append(g["ten"])
    return {
        "rows": [],
        "goi_y": [{"nhom": k, "so_item": len(v), "vi_du": v[:3]}
                  for k, v in sorted(cum.items(), key=lambda x: -len(x[1]))][:20],
    }


def _han_dung_js(item, shelf_life=None):
    """Hạn dùng gửi cho màn hình: `han_dung_thang` (bộ tự công bố, D127) hoặc
    `han_dung` ngày (Shelf Life). Màn hình cộng tháng theo lịch, không quy ra ngày."""
    from sx.utils import han_dung

    h = han_dung(item, shelf_life)
    if not h:
        return {"han_dung": 0, "han_dung_thang": 0}
    return {"han_dung": h[1] if h[0] == "ngay" else 0,
            "han_dung_thang": h[1] if h[0] == "thang" else 0}


def _nap_uom(items):
    """Bảng quy đổi ĐVT của cả danh sách mã — MỘT truy vấn (D120), nhớ theo request.
    Trước đây danh mục TP gọi một truy vấn cho mỗi mã."""
    m = nho("uom")
    thieu = [i for i in dict.fromkeys(items or []) if i and i not in m]
    if not thieu:
        return
    for i in thieu:
        m[i] = []
    for r in frappe.get_all(
            "UOM Conversion Detail",
            filters={"parent": ("in", thieu), "parenttype": "Item"},
            fields=["parent", "uom", "conversion_factor"]):
        m.setdefault(r.parent, []).append(r)


def _uom_cua(item, stock_uom):
    """Các đơn vị đếm được của một Item, kèm hệ số quy về đơn vị kho.

    Thủ kho đếm theo cách hàng XẾP ngoài kho: 2 thùng 3 hộp, không phải 27 hộp.
    Bắt quy đổi trong đầu là chỗ sinh lỗi, mà lỗi ở đây là lệch tồn kho thật.

    Sắp hệ số GIẢM DẦN (thùng trước, hộp sau) — đúng thứ tự người ta đọc số khi đếm.
    Đơn vị kho luôn có mặt với hệ số 1 dù Item chưa khai bảng quy đổi.
    """
    m = nho("uom")
    if item not in m:
        _nap_uom([item])
    ra = {}
    for r in m.get(item, []):
        he_so = flt(r.conversion_factor)
        if r.uom and he_so > 0:
            ra[r.uom] = he_so
    if stock_uom:
        ra[stock_uom] = 1.0
    return [{"uom": u, "he_so": h}
            for u, h in sorted(ra.items(), key=lambda x: -x[1])]


def tach_uom(tong, uoms):
    """Đổi một TỔNG theo đơn vị kho ra bậc lớn trước: 255 hộp -> 21 thùng 3 hộp.

    Trả None khi không chia khớp tuyệt đối. Thà không chia còn hơn chia ra một tổng
    khác tổng ban đầu — số này đi thẳng vào tồn kho. Bản sao đúng logic của tachUom()
    trong soluong.js: hai đầu phải ra cùng một cách chia, không thì thủ kho thấy số
    nhảy sau khi lưu.
    """
    ds = [u for u in (uoms or []) if u.get("uom") and flt(u.get("he_so")) > 0]
    tong = flt(tong)
    if len(ds) <= 1 or tong <= 0:
        return None
    bac = sorted(ds, key=lambda u: -flt(u["he_so"]))
    ra = []
    con = tong
    for i, u in enumerate(bac):
        h = flt(u["he_so"])
        # Bậc nhỏ nhất ôm phần dư; các bậc trên chỉ lấy phần chia chẵn.
        sl = int(round(con / h)) if i == len(bac) - 1 else int(con / h + 1e-9)
        if sl > 0:
            ra.append({"uom": u["uom"], "sl": sl, "he_so": h})
        con -= sl * h
    lai = sum(r["sl"] * r["he_so"] for r in ra)
    return ra if abs(lai - tong) < 1e-6 else None


@frappe.whitelist()
def phieu_dang_mo():
    """Phiếu nháp đang chờ duyệt (nếu có) + danh mục TP để lập phiếu mới."""
    guard_card("nhapkhotp")
    settings = get_settings()
    if not settings.get("kho_tp"):
        frappe.throw(_("SX Settings chưa cấu hình Kho TP."))
    # D122: phiếu Tết làm có thể có HAI phiếu nháp cùng lúc — duyệt lần lượt, cũ trước.
    nhap_ds = frappe.get_all("SX Phieu Nhap TP", filters={"docstatus": 0},
                             pluck="name", order_by="creation asc")
    nhap = nhap_ds[0] if nhap_ds else None
    dm = danh_muc_tp()
    return {
        "nhap": chi_tiet_phieu(nhap) if nhap else None,
        "so_nhap_cho": max(0, len(nhap_ds) - 1),
        "kho_tp": settings.kho_tp,
        "danh_muc": dm["rows"],
        "goi_y": dm["goi_y"],
        "duoc_duyet": _duoc_duyet(),
        # Gửi luôn để màn hình mở ra là thấy hàng vừa đóng — thêm một lượt gọi nữa
        # chỉ để lấy danh sách này là bắt thủ kho chờ hai lần.
        "cho_nhan": cho_nhan()["rows"],
    }


@frappe.whitelist()
def tao_phieu_nhap(rows=None, ngay=None, ghi_chu=None):
    """Lập PHIẾU NHÁP. `rows` = [{item, so_luong}] — người lập tự ghi, không lấy từ
    đâu khác. Bỏ trống thì tạo phiếu rỗng rồi thêm dòng sau.

    Mỗi lúc chỉ MỘT phiếu nháp: hai phiếu cùng lúc thì hai người đếm chồng nhau và
    duyệt cái sau sẽ nhập trùng.
    """
    guard_card("nhapkhotp")
    settings = get_settings()
    if not settings.get("kho_tp"):
        frappe.throw(_("SX Settings chưa cấu hình Kho TP."))
    nhap = frappe.db.get_value("SX Phieu Nhap TP", {"docstatus": 0}, "name")
    if nhap:
        frappe.throw(
            _("Đang có phiếu nháp {0} chưa duyệt. Duyệt hoặc xoá phiếu đó trước.")
            .format(nhap)
        )

    doc = frappe.new_doc("SX Phieu Nhap TP")
    doc.ngay = ngay or nowdate()
    doc.kho_dich = settings.kho_tp
    doc.nguoi_lap = frappe.session.user
    doc.ghi_chu = ghi_chu
    for r in (json.loads(rows) if isinstance(rows, str) else rows) or []:
        so = flt(r.get("so_luong"))
        ct = _ghi_json(r.get("chi_tiet"))
        if so > 0:
            doc.append("dong", {"item": r.get("item"), "so_lap": so, "so_dem": so,
                                "lap_uom": ct, "dem_uom": ct, "hsd": r.get("hsd") or None})
    doc.flags.ignore_permissions = True
    doc.insert()
    return chi_tiet_phieu(doc.name)


@frappe.whitelist()
def chi_tiet_phieu(name):
    guard_card("nhapkhotp")
    doc = frappe.get_doc("SX Phieu Nhap TP", name)
    # D101: phần kho nhận VƯỢT số đã chấm vào hộp — duyệt vẫn được, phần này thành
    # nợ vào hộp. Báo ở dòng ĐẦU của mỗi mã (hai dòng cùng mã chung một trần).
    vuot = vuot_so_cham(doc.ngay, doc.dong, doc.name) if doc.docstatus == 0 else {}
    vuot_dong = {}
    for r in doc.dong:
        vuot_dong.setdefault(r.item, r.idx)
    nap_bom([r.item for r in doc.dong])                   # D120: một truy vấn BOM
    from sx.sx.doctype.sx_phieu_nhap_tp.sx_phieu_nhap_tp import hsd_goi_y
    # W08 (D137): lô (mã, HSD) đã duyệt kiểm tra xuất xưởng chưa — nói TRƯỚC khi thủ
    # kho bấm duyệt, không để biết qua câu báo lỗi.
    xx_hsd = {r.idx: (str(r.hsd) if r.get("hsd") else hsd_goi_y(r.item, doc.ngay)) for r in doc.dong}
    xx = {}
    if doc.docstatus == 0:
        from sx.api.xuatxuong import _bat, trang_thai_cac_lo, tu_ngay

        tn = tu_ngay()
        if _bat() and not (tn and getdate(doc.ngay) < tn):
            xx = trang_thai_cac_lo([(r.item, xx_hsd[r.idx]) for r in doc.dong if xx_hsd[r.idx]])
    return {
        "name": doc.name, "ngay": str(doc.ngay), "docstatus": doc.docstatus,
        "trang_thai": doc.trang_thai, "kho_dich": doc.kho_dich,
        "nguoi_lap": doc.nguoi_lap, "nguoi_duyet": doc.nguoi_duyet,
        "duyet_luc": str(doc.duyet_luc) if doc.duyet_luc else None,
        "ghi_chu": doc.ghi_chu,
        "tong_dem": flt(doc.tong_dem, 0), "tong_lech": flt(doc.tong_lech, 0),
        "duoc_duyet": _duoc_duyet(),
        # Xoá NHÁP là quyền của người lập, khác với quyền DUYỆT — client cần hai cờ
        # riêng, không thì nút "Xoá phiếu nháp" đi theo nhầm cái.
        "duoc_xoa": doc.docstatus == 0 and (
            _duoc_duyet() or doc.nguoi_lap == frappe.session.user),
        # D104: huỷ phiếu ĐÃ DUYỆT — chỉ thủ kho / quản lý.
        "duoc_huy": doc.docstatus == 1 and _duoc_duyet(),
        "co_nhap": bool(frappe.db.get_value("SX Phieu Nhap TP", {"docstatus": 0}, "name")),
        "nguon": doc.get("nguon"),
        "dong": [
            {"item": r.item, "ten": r.ten or r.item, "dvt": r.dvt or "",
             "so_lap": flt(r.so_lap, 0), "so_dem": flt(r.so_dem, 0),
             "lap_uom": _doc_json(r.get("lap_uom")),
             "dem_uom": _doc_json(r.get("dem_uom")),
             "lech": flt(r.lech, 0), "ghi_chu": r.ghi_chu,
             # D114: HSD thủ kho gõ (None = chưa gõ) và HSD mặc định theo Shelf
             # Life — duyệt mà để trống thì lấy mặc định; cả hai None là bị chặn.
             "hsd": str(r.get("hsd")) if r.get("hsd") else None,
             "hsd_goi_y": hsd_goi_y(r.item, doc.ngay),
             # D97: dòng chưa có BOM vẫn duyệt được nhưng nhập tạm + ghi nợ.
             # Màn hình phải NÓI RA trước khi thủ kho bấm duyệt, không để họ
             # biết sau qua một dòng lạ trên sổ nợ.
             "co_bom": bool(get_bom_active(r.item)),
             "xx_hsd": str(xx_hsd[r.idx] or ""),
             "xx": xx.get((r.item, str(getdate(xx_hsd[r.idx])))) if xx_hsd[r.idx] else None,
             "vuot": flt(vuot.get(r.item, 0), 0) if vuot_dong[r.item] == r.idx else 0}
            for r in doc.dong
        ],
    }


@frappe.whitelist()
def phieu_gan_day(limit=5):
    """5 phiếu đã duyệt mới nhất — giữ cho máy còn bản trước D214 (bản mới dùng ds_phieu_nhap, chia trang)."""
    guard_card("nhapkhotp")
    return [
        {**g, "ngay": str(g["ngay"])}
        for g in frappe.get_all(
            "SX Phieu Nhap TP", filters={"docstatus": 1},
            fields=["name", "ngay", "tong_dem", "tong_lech", "nguoi_duyet"],
            order_by="creation desc", limit=cint(limit) or 5,
        )
    ]


MOI_TRANG = 10


@frappe.whitelist()
def ds_phieu_nhap(trang=1, moi_trang=MOI_TRANG):
    """Phiếu nhập kho ĐÃ DUYỆT, mới nhất trước, CHIA TRANG (D214) — thẻ Nhập kho, khối gập "Phiếu đã duyệt": bấm một
    phiếu để xem / huỷ (D104). Trang ngoài khoảng thì kéo về trang gần nhất (vừa huỷ bớt phiếu, số trang co lại).
    {ds, tong, trang, so_trang, moi_trang}."""
    guard_card("nhapkhotp")
    moi = min(max(cint(moi_trang) or MOI_TRANG, 1), 50)
    tong = frappe.db.count("SX Phieu Nhap TP", {"docstatus": 1})
    so_trang = max(1, -(-tong // moi))
    t = min(max(cint(trang) or 1, 1), so_trang)
    ds = frappe.get_all("SX Phieu Nhap TP", filters={"docstatus": 1},
                        fields=["name", "ngay", "tong_dem", "tong_lech", "nguoi_duyet"],
                        order_by="creation desc", limit_start=(t - 1) * moi, limit_page_length=moi)
    return {"ds": [{**g, "ngay": str(g["ngay"])} for g in ds], "tong": tong, "trang": t, "so_trang": so_trang,
            "moi_trang": moi}


@frappe.whitelist()
def sua_phieu(name, rows, ghi_chu=None):
    """Ghi lại toàn bộ dòng của phiếu nháp.

    `rows` = [{item, so_lap?, so_dem}]. Gửi TRỌN danh sách mỗi lần (thêm / sửa / bớt
    đều qua đây) — gửi lại nhiều lần vẫn ra một kết quả, không cộng dồn.
    `so_lap` bỏ trống thì giữ số cũ: thủ kho sửa số đếm KHÔNG được đụng vào số người
    lập đã ghi, vì chỗ lệch giữa hai số mới là thứ đáng xem.
    """
    guard_card("nhapkhotp")
    doc = frappe.get_doc("SX Phieu Nhap TP", name)
    if doc.docstatus != 0:
        frappe.throw(_("Phiếu {0} đã duyệt — không sửa được. Huỷ phiếu rồi lập lại.")
                     .format(name))
    co_uom = _co_chi_tiet_uom()
    # W05 (D131): một mã có thể nhiều dòng — mỗi HSD một dòng (một lô). Số cũ của
    # người lập tra theo (mã, HSD); mã chỉ có MỘT dòng cũ thì tra theo mã như trước.
    cu, theo_ma = {}, {}
    for r in doc.dong:
        cu[(r.item, _khoa_hsd(r.get("hsd")))] = (flt(r.so_lap), r.get("lap_uom"), r.get("hsd"))
        theo_ma.setdefault(r.item, []).append((flt(r.so_lap), r.get("lap_uom"), r.get("hsd")))
    doc.set("dong", [])
    for r in (json.loads(rows) if isinstance(rows, str) else rows) or []:
        item = r.get("item")
        if not item:
            continue
        so_dem = flt(r.get("so_dem"))
        mot = theo_ma.get(item) if len(theo_ma.get(item) or []) == 1 else None
        lap_cu, lap_uom_cu, hsd_cu = (cu.get((item, _khoa_hsd(r.get("hsd"))))
                                      or (mot[0] if mot else (so_dem, None, None)))
        so_lap = flt(r.get("so_lap")) if r.get("so_lap") is not None else lap_cu
        dong = {"item": item, "so_lap": so_lap, "so_dem": so_dem,
                "ghi_chu": r.get("ghi_chu"),
                # D114: không gửi `hsd` thì giữ HSD cũ; gửi rỗng = xoá (về mặc định).
                "hsd": (r.get("hsd") or None) if "hsd" in r else hsd_cu}
        if co_uom:
            # lap_uom cũ CHỈ giữ khi client không gửi so_lap. Gửi so_lap mới mà vẫn
            # giữ chi tiết cũ thì controller tính lại so_lap TỪ chi tiết cũ và nuốt
            # đúng con số người dùng vừa gõ.
            dong["lap_uom"] = (
                _ghi_json(r.get("lap_uom")) if r.get("lap_uom") is not None
                else (None if r.get("so_lap") is not None else lap_uom_cu))
            dong["dem_uom"] = _ghi_json(r.get("dem_uom"))
        doc.append("dong", dong)
    if ghi_chu is not None:
        doc.ghi_chu = ghi_chu
    doc.flags.ignore_permissions = True
    try:
        doc.save()
    except Exception:
        # Lỗi ORM ở đây rơi ra client thành 500 trống trơn — người dùng chỉ thấy
        # "duyệt không được", không có gì để lần. Ghi log rồi ném lại câu đọc được.
        frappe.log_error(title=f"sua_phieu {name} hỏng", message=frappe.get_traceback())
        frappe.throw(
            _("Không lưu được phiếu {0}. Thường là do site chưa chạy "
              "`bench migrate` sau lần cập nhật gần nhất. Chi tiết trong Error Log.")
            .format(name)
        )
    return chi_tiet_phieu(doc.name)


@frappe.whitelist()
def duyet_phieu(name):
    """THỦ KHO duyệt: submit phiếu -> sinh chứng từ kho -> hàng vào Kho TP."""
    guard_card("nhapkhotp")
    if not _duoc_duyet():
        frappe.throw(
            _("Chỉ THỦ KHO (role SX Thu Kho) mới được duyệt phiếu nhập kho. Người "
              "lập phiếu không tự duyệt phiếu của mình được — đó là lý do phiếu này "
              "tồn tại."), frappe.PermissionError
        )
    doc = frappe.get_doc("SX Phieu Nhap TP", name)
    if doc.docstatus != 0:
        frappe.throw(_("Phiếu {0} không còn ở trạng thái nháp.").format(name))
    doc.flags.ignore_permissions = True
    doc.submit()
    return chi_tiet_phieu(doc.name)


@frappe.whitelist()
def huy_phieu(name, ly_do=None, lap_lai=0):
    """Huỷ phiếu: NHÁP thì xoá, ĐÃ DUYỆT thì cancel (thu hồi chứng từ đã sinh).

    Hai việc khác hẳn nhau nên chốt quyền cũng khác nhau (D82):

    · Xoá phiếu NHÁP — người LẬP xoá được phiếu của chính mình. Chưa có gì vào kho,
      không có gì để thu hồi. Mà mỗi lúc chỉ tồn tại MỘT phiếu nháp, nên một phiếu
      lập nhầm mà người lập không xoá được là TẮC cả luồng nhập kho cho tới khi tìm
      được thủ kho — quyền "được lập phiếu nháp" mà không kèm quyền bỏ đi cái mình
      vừa lập thì chưa phải một quyền dùng được.

    · Huỷ phiếu ĐÃ DUYỆT — hàng đã vào kho, cancel là thu hồi chứng từ kho thật.
      Chỉ thủ kho / quản lý. Từ D104: bắt buộc lý do, kiểm hàng còn trong kho trước,
      và `lap_lai=1` thì lập luôn phiếu nháp mới chép dòng của phiếu vừa huỷ.
    """
    guard_card("nhapkhotp")
    doc = frappe.get_doc("SX Phieu Nhap TP", name)
    if doc.docstatus == 0:
        if not (_duoc_duyet() or doc.nguoi_lap == frappe.session.user):
            frappe.throw(
                _("Phiếu nháp này do {0} lập. Chỉ người lập hoặc thủ kho mới xoá được.")
                .format(doc.nguoi_lap or "?"), frappe.PermissionError
            )
        doc.flags.ignore_permissions = True
        doc.delete()
        return {"da_xoa": name}
    if not _duoc_duyet():
        frappe.throw(
            _("Phiếu đã duyệt rồi — chỉ THỦ KHO mới huỷ được, vì huỷ là thu hồi "
              "chứng từ kho đã ghi."), frappe.PermissionError
        )
    if doc.docstatus == 2:
        frappe.throw(_("Phiếu {0} đã huỷ rồi.").format(name))
    # D104: huỷ chứng từ kho đã ghi mà không ai nói vì sao thì tháng sau đối chiếu
    # tồn không ai giải thích được — bắt buộc lý do.
    if not (ly_do or "").strip():
        frappe.throw(_("Huỷ phiếu đã duyệt thì phải ghi lý do (đếm sai, nhập nhầm mã…)."))
    _kiem_hang_con_trong_kho(doc)

    doc.db_set("ghi_chu", ((doc.ghi_chu or "") + "\n[Lý do huỷ] " + ly_do.strip()).strip(),
               update_modified=False)
    doc.flags.ignore_permissions = True
    try:
        doc.cancel()
    except frappe.PermissionError:
        raise
    except Exception as e:
        # Lỗi ERPNext (tồn âm, lô…) bằng tiếng Anh — nói lại cho thủ kho hiểu, kèm
        # nguyên văn để người sửa hệ thống còn tra.
        frappe.db.rollback()
        frappe.throw(_("Không huỷ được phiếu {0} — chưa có gì bị thu hồi. Thường là "
                       "do hàng của phiếu đã được dùng ở chứng từ khác.<br><br>"
                       "Chi tiết: {1}").format(name, frappe.utils.escape_html(str(e))))

    ra = {"da_huy": name}
    if cint(lap_lai):
        ra["phieu_moi"] = _lap_lai_tu(doc)
    return ra


def _hang_vao_kho(doc):
    """[(item, batch, qty)] thành phẩm mà phiếu này đã nhập vào kho đích.

    Đọc từ CHÍNH các phiếu kho phiếu này sinh ra (ds_se), không suy lại mã lô:
    lô có thể mang đuôi -2, hoặc mã đó nhập không lô (D103)."""
    ses = [ct.get("name") for ct in json.loads(doc.ds_se or "[]")
           if ct.get("dt") == "Stock Entry"]
    if not ses:
        return []
    return [(r.item_code, r.batch_no, flt(r.qty)) for r in frappe.get_all(
        "Stock Entry Detail",
        filters={"parent": ("in", ses), "t_warehouse": doc.kho_dich},
        fields=["item_code", "batch_no", "qty"])]


def _kiem_hang_con_trong_kho(doc):
    """Hàng của phiếu còn nằm trong kho đích không — kiểm TRƯỚC khi huỷ (D104).

    Huỷ = rút hàng ra khỏi kho. Hàng đã bán / đã xuất thì rút không được, và ERPNext
    báo một câu tiếng Anh về tồn âm. Kiểm trước để nói rõ mã nào, thiếu bao nhiêu,
    và việc phải làm: huỷ / trả lại chứng từ xuất trước.
    """
    from erpnext.stock.doctype.batch.batch import get_batch_qty

    can_ma, can_lo = {}, {}
    for item, batch, qty in _hang_vao_kho(doc):
        can_ma[item] = can_ma.get(item, 0) + qty
        if batch:
            can_lo[(item, batch)] = can_lo.get((item, batch), 0) + qty
    # D261: phần lô đã xuất trả nợ lô chờ sẽ được huỷ TRƯỚC (on_cancel) — hàng về lại lô, không tính là đã ra khỏi kho
    from sx.api.lo_cho import so_tra_tu
    tra = so_tra_tu(doc.doctype, doc.name)
    thieu = []
    for (item, batch), can in sorted(can_lo.items()):
        con = flt(get_batch_qty(batch_no=batch, warehouse=doc.kho_dich, item_code=item)) + flt(tra.get((item, batch)))
        if con + 1e-6 < can:
            thieu.append(_("• {0} lô {1}: phiếu nhập {2}, trong kho còn {3}").format(
                item, batch, flt(can, 0), flt(con, 0)))
    from sx.utils import cho_phep_ton_am
    if not cho_phep_ton_am():
        for item, can in sorted(can_ma.items()):
            if any(k[0] == item for k in can_lo):
                continue          # đã kiểm theo lô — chặt hơn
            con = flt(frappe.db.get_value("Bin", {"item_code": item,
                                                 "warehouse": doc.kho_dich}, "actual_qty"))
            if con + 1e-6 < can:
                thieu.append(_("• {0}: phiếu nhập {1}, trong kho còn {2}").format(
                    item, flt(can, 0), flt(con, 0)))
    if thieu:
        frappe.throw(_("Không huỷ được: một phần hàng của phiếu {0} đã ra khỏi {1}:")
                     .format(doc.name, doc.kho_dich) + "<br>" + "<br>".join(thieu)
                     + "<br><br>" + _("Huỷ hoặc trả lại các chứng từ xuất / bán hàng "
                                      "đó trước, rồi huỷ phiếu này."))


def _lap_lai_tu(doc):
    """Huỷ & lập lại: phiếu NHÁP mới chép dòng của phiếu vừa huỷ (D104).

    Lý do huỷ thường gặp nhất là đếm sai một dòng — bắt thủ kho gõ lại cả phiếu là
    mời thêm một lần đếm sai nữa. Đang có phiếu nháp khác thì không lập (mỗi lúc
    chỉ một phiếu nháp) và nói ra."""
    nhap = frappe.db.get_value("SX Phieu Nhap TP", {"docstatus": 0}, "name")
    if nhap:
        frappe.msgprint(_("Đang có phiếu nháp {0} — không lập lại tự động được. Thêm "
                          "dòng vào phiếu đó.").format(nhap), indicator="orange")
        return None
    moi = frappe.new_doc("SX Phieu Nhap TP")
    moi.ngay = doc.ngay
    moi.kho_dich = doc.kho_dich
    moi.nguoi_lap = frappe.session.user
    moi.ghi_chu = _("Lập lại từ phiếu đã huỷ {0}").format(doc.name)
    for r in doc.dong:
        moi.append("dong", {"item": r.item, "so_lap": flt(r.so_lap), "so_dem": flt(r.so_dem),
                            "lap_uom": r.get("lap_uom"), "dem_uom": r.get("dem_uom"),
                            "ghi_chu": r.get("ghi_chu"), "hsd": r.get("hsd")})
    moi.flags.ignore_permissions = True
    moi.insert()
    return moi.name


def _co_chi_tiet_uom():
    """Bảng con đã có cột chi tiết ĐVT chưa (D65).

    Deploy mà quên `bench migrate` thì field chưa có trong meta, và ghi vào nó là
    lỗi 500 trống trơn — người dùng chỉ thấy "duyệt không được". Thà chạy ở chế độ
    một đơn vị còn hơn chết cả nút bấm; và hàm này cũng là chỗ nói ra sự thật đó.
    """
    return bool(frappe.get_meta("SX Phieu Nhap TP Item").get_field("dem_uom"))


def _khoa_hsd(v):
    """HSD về chuỗi ISO để làm khoá (date / str / rỗng)."""
    return str(getdate(v)) if v else ""


def _doc_json(v):
    if not v:
        return None
    try:
        return json.loads(v)
    except (ValueError, TypeError):
        return None


def _ghi_json(v):
    """Chi tiết ĐVT về dạng chuỗi JSON gọn. Rỗng -> None (dòng chỉ có một đơn vị)."""
    if not v:
        return None
    ds = json.loads(v) if isinstance(v, str) else v
    if not isinstance(ds, list):
        return None
    sach = [{"uom": d.get("uom"), "sl": flt(d.get("sl")), "he_so": flt(d.get("he_so") or 1)}
            for d in ds if d.get("uom") and flt(d.get("sl")) > 0]
    return json.dumps(sach, ensure_ascii=False) if sach else None


def _duoc_duyet():
    roles = set(frappe.get_roles())
    return bool(roles & {"SX Thu Kho", "SX Quan Ly", "System Manager", "Administrator"})


def phieu_da_duyet_sau(luc):
    """Phiếu ĐÃ DUYỆT sinh sau một mốc thời gian — dùng để chặn huỷ chốt Ghi sổ.

    Bột ở Kho BTP là bột chung nhiều mẻ, lấy ra theo FIFO, nên mọi phiếu duyệt sau
    mốc chốt đều CÓ THỂ đã tiêu thụ bột của mẻ đó. Chặn theo thời gian là chặt hơn
    và không phải đoán."""
    if not luc:
        return []
    return [
        r.name for r in frappe.get_all(
            "SX Phieu Nhap TP",
            filters={"docstatus": 1, "creation": (">=", luc)},
            fields=["name"], order_by="creation",
        )
    ]


def _nhan_theo_ngay(tu_ngay, items):
    """[(ngày, item, số đếm)] của phiếu nhập ĐÃ DUYỆT từ `tu_ngay`, chỉ các mã `items`."""
    phieu = {p.name: getdate(p.ngay) for p in frappe.get_all(
        "SX Phieu Nhap TP", filters={"docstatus": 1, "ngay": (">=", tu_ngay)},
        fields=["name", "ngay"])}
    if not phieu or not items:
        return []
    return [(phieu[r.parent], r.item, flt(r.so_dem)) for r in frappe.get_all(
        "SX Phieu Nhap TP Item",
        filters={"parent": ("in", list(phieu)), "parenttype": "SX Phieu Nhap TP",
                 "item": ("in", items)},
        fields=["parent", "item", "so_dem"])]


def _cham_theo_ngay(tu_ngay, den_ngay, items):
    """[(ngày, mã, số hộp)] đã chấm vào hộp (nháp + chốt) trong khoảng, các mã `items`."""
    ngay = {n.name: getdate(n.ngay) for n in frappe.get_all(
        "SX Ngay San Xuat",
        filters={"ngay": ("between", (tu_ngay, den_ngay)), "docstatus": ("<", 2)},
        fields=["name", "ngay"])}
    if not ngay or not items:
        return []
    bang = {b.name: ngay.get(b.ngay_sx) for b in frappe.get_all(
        "SX Bang Vao Hop", filters={"ngay_sx": ("in", list(ngay)), "docstatus": ("<", 2)},
        fields=["name", "ngay_sx"])}
    if not bang:
        return []
    return [(bang[r.parent], r.san_pham, cint(r.so_hop)) for r in frappe.get_all(
        "SX Bang Vao Hop Item",
        filters={"parent": ("in", list(bang)), "parenttype": "SX Bang Vao Hop",
                 "san_pham": ("in", items)},
        fields=["parent", "san_pham", "so_hop"]) if bang.get(r.parent)]


def _da_nhan_theo_ma(tu_ngay=None):
    """{item: đã nhận} — cộng số ĐẾM của mọi phiếu ĐÃ DUYỆT, để tính phần còn lại."""
    loc = {"docstatus": 1}
    if tu_ngay:
        loc["ngay"] = (">=", tu_ngay)
    ds = frappe.get_all("SX Phieu Nhap TP", filters=loc, pluck="name")
    ra = {}
    if not ds:
        return ra
    for r in frappe.get_all(
        "SX Phieu Nhap TP Item",
        filters={"parent": ("in", ds), "parenttype": "SX Phieu Nhap TP"},
        fields=["item", "so_dem"],
    ):
        ra[r.item] = ra.get(r.item, 0) + flt(r.so_dem)
    return ra


def _da_cham_theo_ma(tu_ngay, den_ngay):
    """{item: tổng đã chấm vào hộp} trong khoảng ngày — CẢ bảng nháp lẫn đã chốt.

    Lấy cả bảng nháp vì QC vẫn đang chấm khi hàng đã chuyển sang kho; đợi chốt mới
    cho tải là bắt thủ kho đứng chờ hết ca.
    """
    ngay = frappe.get_all(
        "SX Ngay San Xuat",
        filters={"ngay": ("between", (tu_ngay, den_ngay)), "docstatus": ("<", 2)},
        pluck="name",
    )
    if not ngay:
        return {}
    bang = frappe.get_all(
        "SX Bang Vao Hop",
        filters={"ngay_sx": ("in", ngay), "docstatus": ("<", 2)}, pluck="name")
    if not bang:
        return {}
    ra = {}
    for r in frappe.get_all(
        "SX Bang Vao Hop Item",
        filters={"parent": ("in", bang), "parenttype": "SX Bang Vao Hop"},
        fields=["san_pham", "so_hop"],
    ):
        if r.san_pham:
            ra[r.san_pham] = ra.get(r.san_pham, 0) + cint(r.so_hop)
    return ra


def tran_con_lai(tu_ngay, den_ngay, tru_phieu=None):
    """{item: còn được nhập} = đã chấm vào hộp − đã nhận.

    Đây là cái TRẦN của "chỉ được nhập trong số lượng đã chấm". `tru_phieu` là phiếu
    đang sửa: dòng của chính nó không tính vào phần đã nhận, nếu không sửa phiếu
    nháp lần thứ hai sẽ tự trừ mình.
    """
    tu_ngay, mang = _cua_so(tu_ngay, den_ngay)
    cham = _da_cham_theo_ma(tu_ngay, den_ngay)
    for item, q in mang.items():
        cham[item] = cham.get(item, 0) + q
    # CÙNG khoảng ngày với số đã chấm. Lấy đã nhận từ đầu thời gian mà đã chấm chỉ
    # trong 7 ngày thì phiếu tháng trước trừ vào bảng chấm tuần này -> ra âm, mã hàng
    # biến mất khỏi danh sách "chờ nhận" dù xưởng vừa đóng xong.
    nhan = _da_nhan_theo_ma(tu_ngay)
    # D122: hàng Tết đã có phiếu nháp riêng (chờ thủ kho duyệt) — không bày lại ở
    # "vừa vào hộp, chưa nhập kho", không thì tải vào phiếu khác là nhập hai lần.
    tet = frappe.get_all("SX Phieu Nhap TP",
                         filters={"docstatus": 0, "nguon": "Tết", "ngay": (">=", tu_ngay)},
                         pluck="name")
    tet = [t for t in tet if t != tru_phieu]
    if tet:
        for r in frappe.get_all(
            "SX Phieu Nhap TP Item",
            filters={"parent": ("in", tet), "parenttype": "SX Phieu Nhap TP"},
            fields=["item", "so_dem"],
        ):
            nhan[r.item] = nhan.get(r.item, 0) + flt(r.so_dem)
    if tru_phieu and frappe.db.get_value("SX Phieu Nhap TP", tru_phieu, "docstatus") == 1:
        for r in frappe.get_all(
            "SX Phieu Nhap TP Item",
            filters={"parent": tru_phieu, "parenttype": "SX Phieu Nhap TP"},
            fields=["item", "so_dem"],
        ):
            nhan[r.item] = nhan.get(r.item, 0) - flt(r.so_dem)
    return {item: flt(so) - flt(nhan.get(item, 0)) for item, so in cham.items()}


def con_theo_hsd(tu_ngay, den_ngay, tru_phieu=None):
    """{item: [{hsd, nsx, con}]} — phần CHƯA nhập kho, chia theo HSD (W05, D131).

    Phần còn lại của một mã (đã chấm − đã nhận, như tran_con_lai) được gán cho các
    ngày vào hộp MỚI NHẤT trước: hàng nhận rồi là hàng đóng trước (FIFO), phần chưa
    nhận là của những ngày gần đây. Mỗi ngày vào hộp = một NSX → HSD = NSX + hạn
    dùng (sx.utils.hsd_tu_nsx). Mã chưa khai hạn dùng thì HSD None, một nhóm.
    """
    from sx.utils import hsd_tu_nsx

    con = {k: flt(v) for k, v in tran_con_lai(tu_ngay, den_ngay, tru_phieu).items()
           if flt(v) > 1e-6}
    if not con:
        return {}
    cham = {}
    for d, item, so in _cham_theo_ngay(tu_ngay, den_ngay, list(con)):
        cham.setdefault(item, {})
        cham[item][d] = cham[item].get(d, 0) + flt(so)
    ra = {}
    for item, tong in con.items():
        nhom = {}
        lai = tong
        for d, so in sorted(cham.get(item, {}).items(), reverse=True):
            if lai <= 1e-6:
                break
            lay = min(so, lai)
            lai -= lay
            h = hsd_tu_nsx(item, d)
            g = nhom.setdefault(h, {"hsd": h, "nsx": str(d), "con": 0.0})
            g["con"] += lay
            g["nsx"] = min(g["nsx"], str(d))
        if lai > 1e-6:                 # không có ngày chấm nào (lệch dữ liệu) — một nhóm
            g = nhom.setdefault(None, {"hsd": None, "nsx": None, "con": 0.0})
            g["con"] += lai
        ra[item] = sorted(nhom.values(), key=lambda g: g["hsd"] or "")
    return ra


def vuot_so_cham(ngay, dong, tru_phieu=None):
    """{item: phần kho nhận VƯỢT số đã chấm vào hộp} cho một phiếu (D101).

    Cùng công thức, cùng khoảng ngày với trần của D70: còn được nhập = đã chấm −
    đã nhận trong SO_NGAY_TRAN ngày. Khác D70 ở hai chỗ:
      · không CHẶN nữa — phần vượt thành nợ (SX No Vao Hop);
      · mã chưa chấm lần nào cũng tính (trần 0). Trước D101 mã đó được bỏ qua vì
        hàng công nhật không có chỗ chấm; giờ công nhật chấm ở màn Ghi hộp, nên
        một mã không có dòng chấm nào là đúng thứ cần hỏi.
    Gộp theo mã: hai dòng cùng mã so với MỘT trần, không mỗi dòng một trần.
    D230: phiếu ghi ngày trước mốc tính nợ vào hộp không sinh nợ.
    """
    den = getdate(ngay)
    mm = _moc_vh()
    if mm[0] and den < mm[0]:
        return {}
    tu, mang = _cua_so(add_days(den, -SO_NGAY_TRAN + 1), den, mm)
    cham = _da_cham_theo_ma(tu, den)
    for item, q in mang.items():
        cham[item] = cham.get(item, 0) + q
    nhan = _da_nhan_theo_ma(tu)
    if tru_phieu and frappe.db.get_value("SX Phieu Nhap TP", tru_phieu, "docstatus") == 1:
        for r in frappe.get_all("SX Phieu Nhap TP Item",
                                filters={"parent": tru_phieu, "parenttype": "SX Phieu Nhap TP"},
                                fields=["item", "so_dem"]):
            nhan[r.item] = nhan.get(r.item, 0) - flt(r.so_dem)
    dem = {}
    for r in dong:
        if r.item and flt(r.so_dem) > 0:
            dem[r.item] = dem.get(r.item, 0) + flt(r.so_dem)
    ra = {}
    for item, q in dem.items():
        con = max(0.0, flt(cham.get(item, 0)) - flt(nhan.get(item, 0)))
        if q - con > 1e-6:
            ra[item] = flt(q - con, 3)
    return ra


@frappe.whitelist()
def cho_nhan(so_ngay=None, den=None):
    """Mã hàng ĐÃ CHẤM VÀO HỘP mà CHƯA NHẬP KHO — danh sách để thủ kho bấm vào ghi số.

    Đây là câu trả lời cho "ghi hộp rồi mà nhập kho không thấy đâu": bảng vào hộp và
    phiếu nhập kho vẫn là hai chứng từ độc lập, nhưng màn nhập kho phải BÀY RA thứ
    xưởng vừa làm xong, chứ không bắt thủ kho tự nhớ hôm nay đóng những mã nào.

    Lấy cả bảng NHÁP (xem _da_cham_theo_ma) vì QC còn đang chấm khi hàng đã ra kho.
    """
    guard_card("nhapkhotp")
    den_ngay = getdate(den or nowdate())
    tu_ngay = add_days(den_ngay, -abs(cint(so_ngay) or SO_NGAY_TRAN) + 1)
    con = tran_con_lai(tu_ngay, den_ngay)
    ma = [k for k, v in con.items() if flt(v) > 1e-6]
    if not ma:
        return {"rows": [], "tu_ngay": str(tu_ngay), "den_ngay": str(den_ngay)}

    ten = {
        i.name: (i.item_name or i.name, i.stock_uom or "")
        for i in frappe.get_all(
            "Item", filters={"name": ("in", ma)}, fields=["name", "item_name", "stock_uom"])
    }
    rows = []
    _nap_uom(ma)
    chia = con_theo_hsd(tu_ngay, den_ngay)
    for item in ma:
        t, dvt = ten.get(item, (item, ""))
        rows.append({"item": item, "ten": t, "dvt": dvt,
                     "uoms": _uom_cua(item, dvt), "con": flt(con[item], 0),
                     # W05: phần còn lại chia theo HSD — mỗi HSD một dòng trên phiếu.
                     "chia": [{"hsd": g["hsd"], "nsx": g["nsx"], "con": flt(g["con"], 0)}
                              for g in chia.get(item, [])]})
    rows.sort(key=lambda x: -x["con"])
    return {"rows": rows, "tu_ngay": str(tu_ngay), "den_ngay": str(den_ngay)}


@frappe.whitelist()
def tai_tu_vao_hop(name, so_ngay=None):
    """Tải tổng theo mã hàng từ bảng vào hộp vào phiếu nháp (D70).

    Điền phần CÒN LẠI = đã chấm − đã nhận, trong `so_ngay` ngày gần đây. Thủ kho vẫn
    sửa được số; nhận vượt phần còn lại thì từ D101 không bị chặn mà thành nợ vào hộp. Chấm thêm thì lập phiếu tiếp cho phần mới.
    """
    guard_card("nhapkhotp")
    doc = frappe.get_doc("SX Phieu Nhap TP", name)
    if doc.docstatus != 0:
        frappe.throw(_("Phiếu {0} đã duyệt — không tải lại được.").format(name))
    den = getdate(doc.ngay)
    tu = add_days(den, -abs(cint(so_ngay) or SO_NGAY_TRAN) + 1)
    con = {k: v for k, v in tran_con_lai(tu, den, name).items() if v > 1e-6}
    if not con:
        frappe.throw(
            _("Không còn mã hàng nào chưa nhập kho trong {0} ngày gần đây "
              "(từ {1}). Hoặc chưa chấm vào hộp, hoặc đã nhận hết.").format(
                cint(so_ngay) or SO_NGAY_TRAN, frappe.utils.formatdate(tu))
        )
    co_uom = _co_chi_tiet_uom()
    # W05 (D131): mỗi (mã, HSD) một dòng. Số thủ kho đã đếm giữ theo (mã, HSD).
    cu = {(r.item, _khoa_hsd(r.get("hsd"))): flt(r.so_dem) for r in doc.dong}
    # Mã chưa khai hạn dùng (nhóm HSD None) mà thủ kho đã gõ HSD trên ĐÚNG MỘT dòng
    # → giữ HSD đó, đừng bắt gõ lại sau mỗi lần tải.
    hsd_go = {}
    for r in doc.dong:
        hsd_go.setdefault(r.item, set()).add(_khoa_hsd(r.get("hsd")))
    chia = con_theo_hsd(tu, den, name)
    # Dòng KHÔNG có trong bảng chấm (hàng trả về, hàng làm bù thủ kho tự thêm) phải
    # sống sót qua lần tải: xoá sạch rồi chỉ dựng lại mã đã chấm là nuốt mất công
    # nhập tay của thủ kho, mà nuốt im lặng — bấm xong mới thấy dòng biến đâu mất.
    giu = [r for r in doc.dong if r.item not in con]
    dvt = {i.name: i.stock_uom for i in frappe.get_all(
        "Item", filters={"name": ("in", list(con))}, fields=["name", "stock_uom"])}
    doc.set("dong", [])
    for item, so_ma in sorted(con.items(), key=lambda x: -x[1]):
        nhom = chia.get(item) or [{"hsd": None, "con": so_ma}]
        for g in nhom:
            if not g["hsd"] and len(hsd_go.get(item, ())) == 1:
                g = dict(g, hsd=next(iter(hsd_go[item])) or None)
            # LÀM TRÒN XUỐNG, không round: trần là trần. flt(254.6, 0) ra 255 rồi
            # phiếu vừa tự điền lại tự sinh nợ vào hộp 1 hộp (D101).
            so_lap = float(int(flt(g["con"]) + 1e-9))
            if so_lap <= 0:
                continue
            # Giữ số thủ kho đã đếm nếu có, nhưng không vượt trần mới.
            so_dem = min(cu.get((item, _khoa_hsd(g["hsd"])), so_lap), so_lap)
            dong = {"item": item, "so_lap": so_lap, "so_dem": so_dem, "hsd": g["hsd"]}
            if co_uom:
                # Chia sẵn ra thùng + hộp: thủ kho đang đứng đếm thùng, đưa 255 hộp là
                # bắt họ chia nhẩm rồi gõ lại.
                uoms = _uom_cua(item, dvt.get(item))
                dong["lap_uom"] = _ghi_json(tach_uom(so_lap, uoms))
                dong["dem_uom"] = _ghi_json(tach_uom(so_dem, uoms))
            doc.append("dong", dong)
    for r in giu:
        them = {"item": r.item, "so_lap": flt(r.so_lap), "so_dem": flt(r.so_dem),
                "ghi_chu": r.get("ghi_chu"), "hsd": r.get("hsd")}
        if co_uom:
            them["lap_uom"] = r.get("lap_uom")
            them["dem_uom"] = r.get("dem_uom")
        doc.append("dong", them)
    doc.flags.ignore_permissions = True
    doc.save()
    return chi_tiet_phieu(doc.name)


# ═══════════════════════════ SỔ NỢ BOM (D97) ═══════════════════════════
#
# Thành phẩm nhập kho khi mã hàng CHƯA có BOM: hàng vào kho, nguyên liệu chưa trừ.
# Sổ này là danh sách phải xử lý sau — không xử lý thì tồn bột / bao bì trên sổ cao
# hơn thực tế mãi mãi, và lần kiểm kê nào cũng "thiếu" đúng bằng phần nợ này.
#
# Xem: THỦ KHO + QUẢN LÝ (card nobom). Xử lý: CHỈ QUẢN LÝ — hạch toán bù là ghi
# chứng từ kho, bỏ qua là quyết định "phần nguyên liệu này không bao giờ trừ".

NGAY_NO_LAU = 7     # nợ quá chừng này ngày thì card tô đỏ


def _duoc_xu_ly_no():
    roles = user_roles()
    return is_super(roles) or QUAN_LY in roles


def _chan_neu_khong_duoc_xu_ly():
    if not _duoc_xu_ly_no():
        frappe.throw(_("Chỉ QUẢN LÝ mới xử lý được sổ nợ BOM — hạch toán bù là ghi "
                       "chứng từ kho, bỏ qua là quyết định không bao giờ trừ phần "
                       "nguyên liệu đó."), frappe.PermissionError)


@frappe.whitelist()
def so_no_bom():
    """Nợ đang mở, GOM THEO MÃ HÀNG — vì xử lý là theo mã (tạo một BOM là trả được
    nợ của mọi phiếu đã nhập mã đó), không theo từng phiếu."""
    guard_card("nobom")
    ds = frappe.get_all(
        "SX No BOM", filters={"trang_thai": "Chờ BOM"},
        fields=["name", "item", "ten", "so_luong", "dvt", "ngay", "phieu_nhap",
                "dong_idx", "gia_tam", "batch"],
        order_by="ngay asc, creation asc")
    hom_nay = getdate(nowdate())
    nhom = {}
    for x in ds:
        g = nhom.setdefault(x.item, {
            "item": x.item, "ten": x.ten or x.item, "dvt": x.dvt or "",
            "so_luong": 0.0, "dong": [], "gia_0": False,
        })
        g["so_luong"] += flt(x.so_luong)
        g["gia_0"] = g["gia_0"] or not flt(x.gia_tam)
        g["dong"].append({
            "name": x.name, "ngay": str(x.ngay), "so_luong": flt(x.so_luong),
            "phieu_nhap": x.phieu_nhap, "batch": x.batch,
        })
    ra = []
    nap_bom([g["item"] for g in nhom.values()])          # D120: một truy vấn BOM
    for g in nhom.values():
        cu = getdate(g["dong"][0]["ngay"])
        g["so_ngay"] = (hom_nay - cu).days
        g["lau"] = g["so_ngay"] > NGAY_NO_LAU
        bom = get_bom_active(g["item"])
        g["bom"] = bom
        g["co_bom"] = bool(bom)
        ra.append(g)
    # Đã có BOM lên đầu (xử lý được ngay), rồi nợ lâu nhất.
    ra.sort(key=lambda g: (not g["co_bom"], -g["so_ngay"]))
    return {"nhom": ra, "tong_dong": len(ds), "duoc_xu_ly": _duoc_xu_ly_no(),
            "ngay_no_lau": NGAY_NO_LAU}


def nhu_cau_bu(bom, ds_no):
    """{(item_nl, kho): qty} cần trừ để bù cho danh sách nợ. Hàm thuần theo BOM."""
    from sx.api.chot import _kho_nguon, _nhu_cau_bom

    settings = get_settings()
    can = {}
    for no in ds_no:
        for it, q in _nhu_cau_bom(bom, flt(no["so_luong"])).items():
            k = (it, _kho_nguon(it, settings))
            can[k] = can.get(k, 0) + flt(q)
    return can


@frappe.whitelist()
def hach_toan_bu(item):
    """Trừ nguyên liệu bù cho MỌI dòng nợ đang mở của một mã hàng, theo BOM hiện có.

    Mỗi dòng nợ một phiếu kho riêng (không gộp): huỷ phiếu nhập nào thì huỷ đúng
    phiếu bù của dòng đó, không kéo theo nợ của phiếu khác.

    Kiểm tồn GỘP một lần trước khi ghi gì — kiểm từng dòng riêng thì năm dòng cùng
    cần 100 kg bột, tồn 100, lần nào kiểm cũng "đủ", tới dòng thứ hai mới vỡ giữa
    chừng. Cả lần bù là MỘT transaction: vỡ ở đâu thì không dòng nào được ghi.
    """
    from sx.api.chot import _kho_nguon, _nhu_cau_bom
    from sx.api.mfg import tao_se_xuat_bu
    from sx.utils import cho_phep_ton_am

    guard_card("nobom")
    _chan_neu_khong_duoc_xu_ly()
    bom = get_bom_active(item)
    if not bom:
        frappe.throw(_("{0} vẫn chưa có BOM active — tạo và submit BOM (đặt làm "
                       "mặc định) rồi bấm lại.").format(item))
    ds = frappe.get_all("SX No BOM", filters={"item": item, "trang_thai": "Chờ BOM"},
                        fields=["name", "so_luong", "ngay", "phieu_nhap"],
                        order_by="ngay asc, creation asc")
    if not ds:
        frappe.throw(_("{0} không còn khoản nợ nào đang mở.").format(item))

    thieu = []
    for (it, kho), can in sorted(nhu_cau_bu(bom, ds).items()):
        ton = flt(frappe.db.get_value("Bin", {"item_code": it, "warehouse": kho},
                                      "actual_qty"))
        if ton + 1e-6 < can:
            thieu.append(_("• {0} tại {1}: cần {2}, tồn {3}").format(
                it, kho, flt(can, 3), flt(ton, 3)))
    if thieu and not cho_phep_ton_am():
        frappe.throw(_("Không đủ nguyên liệu để hạch toán bù:") + "<br>"
                     + "<br>".join(thieu))

    settings = get_settings()
    xong = []
    for no in ds:
        se = tao_se_xuat_bu(
            settings.cong_ty, _nhu_cau_bom(bom, flt(no.so_luong)),
            lambda it: _kho_nguon(it, settings),
            ghi_chu=_("Hạch toán bù nợ BOM {0}: {1} {2} nhập ngày {3} (phiếu {4}) "
                      "theo {5}").format(no.name, flt(no.so_luong), item, no.ngay,
                                         no.phieu_nhap, bom))
        frappe.db.set_value("SX No BOM", no.name, {
            "trang_thai": "Đã hạch toán bù", "bom": bom,
            "se_bu": se.name if se else None,
            "xu_ly_boi": frappe.session.user, "xu_ly_luc": frappe.utils.now_datetime(),
        })
        xong.append(no.name)
    return {"item": item, "bom": bom, "so_dong": len(xong), "canh_bao": thieu}


@frappe.whitelist()
def bo_qua_no(name, ly_do=None):
    """Đóng MỘT dòng nợ mà KHÔNG trừ nguyên liệu — bắt buộc lý do.

    Dành cho trường hợp thật sự không có tiêu hao: hàng trả về nhập lại kho, hàng
    làm bù mà nguyên liệu đã trừ ở chứng từ khác. Theo từng dòng chứ không theo mã:
    một mã có năm phiếu thì thường chỉ một phiếu là hàng trả về.
    """
    guard_card("nobom")
    _chan_neu_khong_duoc_xu_ly()
    if not (ly_do or "").strip():
        frappe.throw(_("Bỏ qua khoản nợ thì phải ghi lý do — sau này đối chiếu kho "
                       "không ai nhớ vì sao phần nguyên liệu này không bị trừ."))
    no = frappe.get_doc("SX No BOM", name)
    if no.trang_thai != "Chờ BOM":
        frappe.throw(_("Khoản nợ {0} đã ở trạng thái {1}.").format(name, no.trang_thai))
    no.trang_thai = "Bỏ qua"
    no.ly_do = ly_do.strip()
    no.xu_ly_boi = frappe.session.user
    no.xu_ly_luc = frappe.utils.now_datetime()
    no.flags.ignore_permissions = True
    no.save()
    return {"name": name}


# ═══════════════════════════ SỔ NỢ VÀO HỘP (D101) ═══════════════════════════
#
# Kho nhận nhiều hơn số QC đã chấm vào hộp (khoán + công nhật). Duyệt không chặn;
# phần vượt thành nợ. Nợ tự giảm khi QC chấm bù — KHÔNG có nút "đã chấm bù" bấm
# tay: bấm tay được thì đóng được mà không ai chấm.
#
# Xem: QC vào hộp (người phải chấm bù) + Quản lý. Bỏ qua: CHỈ Quản lý.

NO_VH = "SX No Vao Hop"


def ghi_no_vao_hop(phieu, vuot):
    """Gọi TRONG lúc duyệt phiếu nhập: mỗi mã vượt một dòng nợ."""
    ten = {r.item: (r.ten or r.item) for r in phieu.dong}
    ra = []
    for item, q in sorted(vuot.items()):
        no = frappe.get_doc({
            "doctype": NO_VH, "item": item, "ten": ten.get(item, item),
            "so_luong": q, "con_lai": q, "trang_thai": "Chờ chấm",
            "ngay": phieu.ngay, "phieu_nhap": phieu.name,
        })
        # Thủ kho duyệt phiếu không có quyền tạo trên sổ nợ — hệ thống PHẢI ghi được.
        no.insert(ignore_permissions=True)
        ra.append(no.name)
    return ra


def doi_soat_sau_cham(doc=None, method=None):
    """Hook SX Bang Vao Hop (lưu / chốt): số chấm vừa đổi -> trừ nợ vào hộp (D121).
    Không có nợ đang mở thì chỉ tốn một truy vấn kiểm."""
    if frappe.db.exists(NO_VH, {"trang_thai": "Chờ chấm"}):
        doi_soat_no_vao_hop()


def doi_soat_no_vao_hop():
    """Trừ nợ theo số QC đã chấm bù — FIFO, nợ cũ trả trước.

    Nợ còn lại của một mã = đã nhận − đã chấm, tính từ (ngày nợ cũ nhất − 30 ngày)
    tới hôm nay: cùng công thức với trần nhập kho. Đây là SỔ CÁI GỘP theo mã, không
    theo ngày: chấm hôm nay cho hàng chưa chuyển kho cũng trừ nợ hôm qua — rồi khi
    hàng đó vào kho sẽ sinh nợ mới. Tổng nợ luôn đúng bằng phần kho nhận vượt chấm.
    """
    ds = frappe.get_all(NO_VH, filters={"trang_thai": "Chờ chấm"},
                        fields=["name", "item", "ngay", "con_lai"],
                        order_by="ngay asc, creation asc")
    theo_ma = {}
    for x in ds:
        theo_ma.setdefault(x.item, []).append(x)
    hom_nay = getdate(nowdate())
    dong = []
    if not theo_ma:
        return dong
    # D120: đọc nhận / chấm MỘT lần từ ngày sớm nhất, cộng theo từng mã trong bộ nhớ
    # — trước đây mỗi mã nợ 5 truy vấn quét lại cả khoảng ngày.
    # D230: cửa sổ cắt ở mốc tính nợ vào hộp + phần chấm mang sang (_cua_so).
    mm = _moc_vh()
    tu_cua, mang_cua = {}, {}
    for item, ds_no in theo_ma.items():
        tu, mang = _cua_so(add_days(getdate(ds_no[0].ngay), -SO_NGAY_TRAN + 1), hom_nay, mm)
        tu_cua[item], mang_cua[item] = tu, flt(mang.get(item))
    tu_min = min(tu_cua.values())
    nhan_ds = _nhan_theo_ngay(tu_min, list(theo_ma))
    cham_ds = _cham_theo_ngay(tu_min, hom_nay, list(theo_ma))
    # D203: phần nợ đã BỎ QUA (hàng trả về nhập lại…) không bao giờ được chấm — trừ khỏi "đã nhận". Trước D203
    # nó nằm mãi trong phần thiếu: chấm bù (hay ghi công khoán chung) đủ số nợ đang mở mà nợ không giảm.
    bo_qua = frappe.get_all(NO_VH, filters={"trang_thai": "Bỏ qua", "item": ("in", list(theo_ma))},
                            fields=["item", "ngay", "con_lai"])
    for item, ds_no in theo_ma.items():
        tu = tu_cua[item]
        da_nhan = sum(q for (ng, it, q) in nhan_ds if it == item and ng >= tu)
        da_cham = sum(q for (ng, it, q) in cham_ds if it == item and ng >= tu) + mang_cua[item]
        da_bo = sum(flt(x.con_lai) for x in bo_qua if x.item == item and getdate(x.ngay) >= tu)
        thieu = max(0.0, flt(da_nhan) - flt(da_cham) - flt(da_bo))
        giam = sum(flt(x.con_lai) for x in ds_no) - thieu
        for x in ds_no:
            if giam <= 1e-6:
                break
            tru = min(flt(x.con_lai), giam)
            con = flt(flt(x.con_lai) - tru, 3)
            giam -= tru
            vals = {"con_lai": con}
            if con <= 1e-6:
                vals.update(trang_thai="Đã chấm bù", con_lai=0,
                            xu_ly_luc=frappe.utils.now_datetime())
                dong.append(x.name)
            frappe.db.set_value(NO_VH, x.name, vals)
    return dong


def _duoc_bo_qua_no_vh():
    roles = user_roles()
    return is_super(roles) or QUAN_LY in roles


def _duoc_ghi_kc():
    """Ghi công khoán chung (D203) = ghi vào bảng vào hộp — ai được ghi hộp thì được (QC vào hộp, quản lý)."""
    roles = user_roles()
    return is_super(roles) or bool(roles & set(CARD_ROLES.get("vaohop", [])))


def _hop_no(q):
    """Số hộp nguyên phải ghi để trả hết `q` hộp nợ (số đếm kho có thể lẻ theo đơn vị quy đổi) — làm tròn LÊN."""
    return int(math.ceil(flt(q) - 1e-6)) if flt(q) > 1e-6 else 0


@frappe.whitelist()
def so_no_vao_hop(ngay=None):
    """Nợ đang mở, gom theo mã hàng. CHỈ ĐỌC (D121): đối soát chạy lúc QC lưu bảng
    vào hộp (doi_soat_sau_cham) — trước đây mỗi lần mở thẻ là ghi database, khoá
    dòng nợ trong khi người khác đang làm, và chậm cả màn.

    D203: kèm số hộp nguyên còn nợ (`so_hop`) và các mức giá của mã theo bảng đơn giá áp dụng cho `ngay` (ngày
    đang xem trên màn — nút "Ghi cho công khoán" ghi vào ngày đó): `cach_lam` [{ten, don_gia}], `gia_chung`."""
    from sx.utils import don_gia_ap_dung, gia_hien, la_gia_tam

    guard_card("novaohop")
    ds = frappe.get_all(NO_VH, filters={"trang_thai": "Chờ chấm"},
                        fields=["name", "item", "ten", "so_luong", "con_lai", "ngay",
                                "phieu_nhap"],
                        order_by="ngay asc, creation asc")
    hom_nay = getdate(nowdate())
    nhom = {}
    for x in ds:
        g = nhom.setdefault(x.item, {"item": x.item, "ten": x.ten or x.item,
                                     "con_lai": 0.0, "dong": []})
        g["con_lai"] += flt(x.con_lai)
        g["dong"].append({"name": x.name, "ngay": str(x.ngay), "so_luong": flt(x.so_luong),
                          "con_lai": flt(x.con_lai), "phieu_nhap": x.phieu_nhap})
    ra = list(nhom.values())
    bang = don_gia_ap_dung(getdate(ngay or nowdate())) if ra else {}
    for g in ra:
        g["so_ngay"] = (hom_nay - getdate(g["dong"][0]["ngay"])).days
        g["so_hop"] = _hop_no(g["con_lai"])
        g["cach_lam"] = [{"ten": cl, "don_gia": gia_hien(gia)} for (sp, cl), gia in sorted(bang.items())
                         if sp == g["item"] and cl]
        chung = bang.get((g["item"], ""))
        g["gia_chung"] = None if chung is None or la_gia_tam(chung) else flt(chung)    # D224: giá tạm = chưa có
    ra.sort(key=lambda g: -g["so_ngay"])
    return {"nhom": ra, "tong_dong": len(ds), "duoc_bo_qua": _duoc_bo_qua_no_vh(),
            "duoc_ghi_kc": _duoc_ghi_kc()}


@frappe.whitelist()
def ghi_no_khoan_chung(ngay_sx, item, so_hop, cach_lam=None):
    """Sổ nợ vào hộp → "Ghi cho công khoán" (D203): ghi TOÀN BỘ nợ đang mở của một mã thành MỘT dòng ★ Công khoán
    chung trong bảng vào hộp của ngày `ngay_sx` (ngày đang xem) — hộp kho đã nhận mà không rõ công nhân nào đóng.

    Dòng chung tính sản lượng + tiền khoán theo bảng đơn giá như dòng khoán, nhưng KHÔNG gắn người → không vào
    phiếu lương của ai; tổ tự chia. Lưu bảng là nợ tự trừ (như QC chấm bù tay). Ghi xong nợ mã đó PHẢI về 0 —
    không thì không ghi gì (bấm lại lần nữa là trả khoán hai lần cho cùng số hộp).
    `so_hop` = số máy đang hiện: nợ đã đổi (người khác vừa chấm bù / kho vừa nhận thêm) thì dừng, không ghi một
    con số người bấm chưa thấy."""
    from sx.api.portal import _chan_neu_chot
    from sx.utils import don_gia_ap_dung

    guard_card("vaohop")
    _chan_neu_chot(ngay_sx, "vaohop", _("ghi công khoán chung"))
    ngay = getdate(frappe.db.get_value("SX Ngay San Xuat", ngay_sx, "ngay"))
    if ngay > getdate(nowdate()):
        frappe.throw(_("Ngày {0} chưa tới — chọn hôm nay hoặc ngày đã qua.").format(ngay.strftime("%d/%m/%Y")))
    doi_soat_no_vao_hop()                       # nợ đúng tới lúc bấm
    ds = frappe.get_all(NO_VH, filters={"trang_thai": "Chờ chấm", "item": item},
                        fields=["name", "ten", "ngay", "con_lai"], order_by="ngay asc, creation asc")
    ten = (ds[0].ten if ds else None) or frappe.db.get_value("Item", item, "item_name") or item
    can = _hop_no(sum(flt(x.con_lai) for x in ds))
    if not can:
        frappe.throw(_("{0} không còn nợ vào hộp — có thể vừa được chấm bù. Mở lại thẻ.").format(ten))
    if cint(so_hop) != can:
        frappe.throw(_("Nợ vào hộp của {0} vừa đổi: còn {1} hộp (màn đang hiện {2}). Mở lại thẻ rồi bấm lại.")
                     .format(ten, can, cint(so_hop)))
    moc = _moc_vh()[0]
    if moc and ngay < moc:
        frappe.throw(_("Ngày {0} trước mốc tính nợ vào hộp ({1}) — chấm vào ngày đó không trả được nợ từ mốc. Chọn "
                       "ngày từ {1} tới hôm nay.").format(ngay.strftime("%d/%m/%Y"), moc.strftime("%d/%m/%Y")))
    tu = getdate(add_days(getdate(ds[0].ngay), -SO_NGAY_TRAN + 1))
    if ngay < tu:
        frappe.throw(_("Ngày {0} quá xa khoản nợ cũ nhất ({1}) — chọn ngày từ {2} tới hôm nay.").format(
            ngay.strftime("%d/%m/%Y"), getdate(ds[0].ngay).strftime("%d/%m/%Y"), tu.strftime("%d/%m/%Y")))

    bang = don_gia_ap_dung(ngay)
    cach = sorted({cl for (sp, cl) in bang if sp == item and cl})
    cl = cach_lam or None
    if cl and cl not in cach:
        frappe.throw(_("{0}: bảng đơn giá ngày {1} không có cách làm {2}.").format(ten, ngay.strftime("%d/%m/%Y"), cl))
    if not cl and cach and (item, "") not in bang:
        if len(cach) > 1:
            frappe.throw(_("{0} có {1} cách làm, mỗi cách một đơn giá — chọn cách làm.").format(ten, len(cach)))
        cl = cach[0]

    ten_bang = frappe.db.get_value("SX Bang Vao Hop", {"ngay_sx": ngay_sx, "docstatus": 0}, "name")
    doc = frappe.get_doc("SX Bang Vao Hop", ten_bang) if ten_bang else frappe.new_doc("SX Bang Vao Hop")
    doc.ngay_sx = ngay_sx
    r = doc.append("dong", {"khoan_chung": 1, "san_pham": item, "cach_lam": cl, "so_hop": can,
                            "nguoi_ghi": frappe.session.user, "ghi_luc": frappe.utils.now_datetime()})
    doc.flags.ignore_permissions = True
    doc.save()                                  # hook: trừ nợ (doi_soat_sau_cham) + đồng bộ lương (D123)
    doi_soat_no_vao_hop()                       # chạy lại cho chắc — đã đúng thì không đổi gì
    con = sum(flt(x.con_lai) for x in frappe.get_all(
        NO_VH, filters={"trang_thai": "Chờ chấm", "item": item}, fields=["con_lai"]))
    if con > 1e-6:
        frappe.throw(_("Ghi {0} hộp {1} mà nợ vẫn còn {2} — chưa ghi gì. Báo quản lý xem lại sổ nợ vào hộp.")
                     .format(can, ten, flt(con, 3)))
    return {"item": item, "ten": ten, "so_hop": can, "cach_lam": cl, "ngay": str(ngay),
            "don_gia": flt(r.get("don_gia")), "thanh_tien": flt(r.get("thanh_tien"))}


@frappe.whitelist()
def bo_qua_no_vao_hop(name, ly_do=None):
    """Đóng MỘT dòng nợ mà không chấm bù — bắt buộc lý do (hàng trả về nhập lại…)."""
    guard_card("novaohop")
    if not _duoc_bo_qua_no_vh():
        frappe.throw(_("Chỉ QUẢN LÝ mới bỏ qua được nợ vào hộp — bỏ qua nghĩa là "
                       "phần hộp này không bao giờ được chấm."), frappe.PermissionError)
    if not (ly_do or "").strip():
        frappe.throw(_("Bỏ qua khoản nợ thì phải ghi lý do."))
    no = frappe.get_doc(NO_VH, name)
    if no.trang_thai != "Chờ chấm":
        frappe.throw(_("Khoản nợ {0} đã ở trạng thái {1}.").format(name, no.trang_thai))
    _bo_qua_vh(no, ly_do.strip())
    return {"name": name}


def _bo_qua_vh(no, ly_do):
    no.trang_thai = "Bỏ qua"
    no.ly_do = ly_do
    no.xu_ly_boi = frappe.session.user
    no.xu_ly_luc = frappe.utils.now_datetime()
    no.flags.ignore_permissions = True
    no.save()


# ═══════════════════════════ mốc tính nợ vào hộp (D230) ═══════════════════════════
#
# "Bỏ nợ vào hộp tháng trước, chỉ tính từ đầu tháng này": nợ chờ chấm trước mốc → Bỏ qua, và từ đó mọi cửa sổ
# chấm − nhận bắt đầu ở mốc (_cua_so). Sổ nợ GỘP theo mã nên chỉ Bỏ qua là chưa đủ: phần kho nhận vượt tháng trước
# (nhập lại tồn sau kiểm kê…) vẫn nằm trong cửa sổ 30 ngày — nhập kho tháng mới lại sinh nợ, đối soát lấy chấm tháng
# mới trả nợ cũ trước. Cắt cứng ở mốc thì ngược lại: hàng chấm 31/10 mà 01/11 mới nhập kho thành nợ, QC chấm bù là
# trả lương hai lần — nên phần đã chấm trước mốc mà chưa nhập kho được mang sang (_mang_sang).

LY_DO_MOC_VH = "Bỏ nợ vào hộp trước {0} — chỉ tính nợ vào hộp từ {0} (D230)"


def _mang_sang(moc):
    """{mã: [[ngày chấm, số]]} — hàng đã chấm vào hộp trước mốc mà CHƯA nhập kho: đúng danh sách "Vừa vào hộp — chưa
    nhập kho" của hôm trước mốc — SO_NGAY_TRAN ngày trước mốc, chỉ chứng từ ghi ngày trước mốc, theo luật đang chạy
    (mốc cũ + phần mang sang cũ còn trong cửa sổ; phiếu Tết nháp như tran_con_lai); phần kho nhận vượt đã Bỏ qua — và nợ
    chờ chấm trước mốc, lệnh sắp Bỏ qua — trừ khỏi "đã nhận" theo số CÒN NỢ, như đối soát nợ (D203). Phần chưa nhập gán
    cho các ngày chấm MỚI nhất (nhận trước là hàng chấm trước — như con_theo_hsd).

    Giới hạn: sổ nợ gộp theo mã, đối soát lấy chấm mới trả nợ cũ trước — mã có phần nhập vượt chưa ai chấm (vd. nhập
    lại tồn sau kiểm kê) thì hàng chấm cuối tháng chưa nhập kho đã bị tính là trả nợ cũ → không mang sang được, nhập
    kho từ mốc sẽ hiện nợ. Cố ý lệch về phía HIỆN nợ (thấy, Bỏ qua được): lấy số ghi nợ ban đầu thì mỗi lần nhập kho
    bình thường sau phần vượt — cũng bị ghi nợ cả phiếu — thành "chấm chưa nhập", che mất nợ thật, im lặng."""
    den = getdate(add_days(moc, -1))
    tu0 = getdate(add_days(moc, -SO_NGAY_TRAN))
    mm = _moc_vh()
    tu = _cua_so(tu0, den, mm)[0]
    theo = {}                                      # {mã: {ngày chấm: số}}
    for d, item, q in _cham_theo_ngay(tu, den, list(_da_cham_theo_ma(tu, den))):
        theo.setdefault(item, {})
        theo[item][d] = theo[item].get(d, 0) + q
    if tu != tu0:                                  # cửa sổ bị mốc cũ cắt → phần mang sang cũ còn trong cửa sổ
        for item, ds in mm[1].items():
            for d, q in ds:
                if d >= tu0:
                    theo.setdefault(item, {})
                    theo[item][d] = theo[item].get(d, 0) + q
    if not theo:
        return {}
    items = list(theo)
    nhan = {}
    for ng, item, q in _nhan_theo_ngay(tu, items):
        if ng <= den:
            nhan[item] = nhan.get(item, 0) + q
    tet = frappe.get_all("SX Phieu Nhap TP", filters={"docstatus": 0, "nguon": "Tết", "ngay": ("between", (tu, den))},
                         pluck="name")
    if tet:
        for r in frappe.get_all("SX Phieu Nhap TP Item", filters={"parent": ("in", tet), "parenttype": "SX Phieu Nhap TP",
                                                                 "item": ("in", items)}, fields=["item", "so_dem"]):
            nhan[r.item] = nhan.get(r.item, 0) + flt(r.so_dem)
    for x in frappe.get_all(NO_VH, filters={"item": ("in", items), "ngay": ("between", (tu, den)),
                                            "trang_thai": ("in", ["Chờ chấm", "Bỏ qua"])}, fields=["item", "con_lai"]):
        nhan[x.item] = nhan.get(x.item, 0) - flt(x.con_lai)
    ra = {}
    for item, ngay_so in theo.items():
        con = flt(sum(ngay_so.values()) - nhan.get(item, 0), 3)
        ds = []
        for d, q in sorted(ngay_so.items(), reverse=True):
            if con <= 1e-6:
                break
            lay = flt(min(q, con), 3)
            ds.append([str(d), lay])
            con -= lay
        if ds:
            ra[item] = sorted(ds)
    return ra


def bo_no_vh_truoc(tu_ngay=None, chay=0):
    """bench: Bỏ qua mọi khoản nợ vào hộp ĐANG CHỜ CHẤM ghi ngày trước `tu_ngay` (mặc định đầu tháng này), đặt mốc tính
    nợ vào hộp + phần đã chấm trước mốc chưa nhập kho, rồi đối soát lại nợ từ mốc — gọi trần là xem trước:
      bench --site site1.local execute sx.api.khotp.bo_no_vh_truoc                          # xem trước
      bench --site site1.local execute sx.api.khotp.bo_no_vh_truoc --kwargs "{'chay': 1}"   # làm thật
    KHÔNG whitelist: chỉ chạy bằng bench (xoá nợ hàng loạt là quyết định về lương / kho, không phải nút trên màn)."""
    print(bao_cao_bo_no_vh(xu_ly_bo_no_vh(tu_ngay, chay)))


def xu_ly_bo_no_vh(tu_ngay=None, chay=0):
    """Xem trước (chay=0) / làm thật (chay=1) — trả dict cho báo cáo và test."""
    from sx.api.nogia import _ngay_moc

    meta = frappe.get_meta("SX Settings")
    if not (meta.has_field(TRUONG_MOC_VH) and meta.has_field(TRUONG_MANG_SANG)):
        frappe.throw(_("SX Settings chưa có ô mốc tính nợ vào hộp — chạy bench --site site1.local migrate trước."))
    moc = _ngay_moc(tu_ngay)
    moc_cu = _moc_vh()[0]
    ds = frappe.get_all(NO_VH, filters={"trang_thai": "Chờ chấm", "ngay": ("<", moc)},
                        fields=["name", "item", "ten", "ngay", "con_lai"], order_by="ngay asc, creation asc")
    mang = _mang_sang(moc)
    ly_do = LY_DO_MOC_VH.format(moc.strftime("%d/%m/%Y"))
    ve_0 = []
    if cint(chay):
        for x in ds:
            _bo_qua_vh(frappe.get_doc(NO_VH, x.name), ly_do)
        frappe.db.set_single_value("SX Settings", TRUONG_MOC_VH, str(moc))
        frappe.db.set_single_value("SX Settings", TRUONG_MANG_SANG, json.dumps(mang, ensure_ascii=False,
                                                                             sort_keys=True))
        frappe.clear_document_cache("SX Settings", "SX Settings")
        ve_0 = doi_soat_no_vao_hop()            # nợ từ mốc tính lại theo luật mới — ngay, không đợi lần lưu bảng sau
    nhom = {}
    for x in ds:
        g = nhom.setdefault(x.item, {"item": x.item, "ten": x.ten or x.item, "con_lai": 0.0, "ngay": []})
        g["con_lai"] += flt(x.con_lai)
        g["ngay"].append(getdate(x.ngay))
    con = {}
    for x in frappe.get_all(NO_VH, filters={"trang_thai": "Chờ chấm", "ngay": (">=", moc)},
                            fields=["item", "ten", "con_lai"]):
        g = con.setdefault(x.item, {"item": x.item, "ten": x.ten or x.item, "so": 0.0, "khoan": 0,
                                    "bo_cu": x.item in nhom})
        g["so"] += flt(x.con_lai)
        g["khoan"] += 1
    ten = {i.name: i.item_name for i in frappe.get_all("Item", filters={"name": ("in", list(mang))},
                                                      fields=["name", "item_name"])} if mang else {}
    return {"chay": cint(chay), "moc": moc, "moc_cu": moc_cu, "ly_do": ly_do, "dong": [x.name for x in ds],
            "nhom": sorted(nhom.values(), key=lambda g: g["ten"]),
            "mang": sorted(({"item": k, "ten": ten.get(k) or k, "so": flt(sum(q for _d, q in v), 3),
                             "ngay": [getdate(d) for d, _q in v]} for k, v in mang.items()), key=lambda m: -m["so"]),
            "ve_0": ve_0, "con": sorted(con.values(), key=lambda g: -g["so"])}


def bao_cao_bo_no_vh(kq):
    """Báo cáo tiếng Việt của bo_no_vh_truoc."""
    def dmy(d):
        return d.strftime("%d/%m/%Y")

    def so(n):
        t = f"{flt(n, 3):,.3f}".rstrip("0").rstrip(".")
        return t.replace(",", "_").replace(".", ",").replace("_", ".")

    def ten(g, ma):
        return g["ten"] if g["ten"] == ma else "{0} ({1})".format(g["ten"], ma)

    moc = dmy(kq["moc"])
    ra = [_("BỎ NỢ VÀO HỘP TRƯỚC {0} — ĐÃ GHI").format(moc) if kq["chay"] else
          _("BỎ NỢ VÀO HỘP TRƯỚC {0} — XEM TRƯỚC, chưa ghi gì (làm thật: thêm --kwargs \"{{'chay': 1}}\")").format(moc),
          _("Mốc tính nợ vào hộp: {0} (trước đó: {1})").format(moc, dmy(kq["moc_cu"]) if kq["moc_cu"] else _("chưa đặt"))]
    if kq["dong"]:
        ngay = sorted(d for g in kq["nhom"] for d in g["ngay"])
        ra.append(_("{0} khoản nợ đang chờ chấm trước mốc — {1} mã, {2} hộp, ngày {3} → {4}:").format(
            len(kq["dong"]), len(kq["nhom"]), so(sum(g["con_lai"] for g in kq["nhom"])), dmy(ngay[0]), dmy(ngay[-1])))
        for g in kq["nhom"]:
            ds_ngay = ", ".join(d.strftime("%d/%m") for d in g["ngay"][:10]) + (", …" if len(g["ngay"]) > 10 else "")
            ra.append(_("  • {0} — {1} khoản, {2} hộp: {3}").format(ten(g, g["item"]), len(g["ngay"]), so(g["con_lai"]),
                                                                    ds_ngay))
        ra.append((_("→ đã chuyển sang Bỏ qua") if kq["chay"] else _("→ sẽ chuyển sang Bỏ qua"))
                  + _(", lý do \"{0}\".").format(kq["ly_do"]))
    else:
        ra.append(_("Không có khoản nợ nào đang chờ chấm trước {0}.").format(moc))
    if kq["mang"]:
        ra.append(_("Hàng chấm trước mốc mà chưa nhập kho — mang sang, nhập kho từ {0} không thành nợ: {1} mã, {2} hộp:")
                  .format(moc, len(kq["mang"]), so(sum(m["so"] for m in kq["mang"]))))
        for m in kq["mang"][:15]:
            ra.append(_("  • {0} — {1} hộp (chấm {2})").format(ten(m, m["item"]), so(m["so"]), ", ".join(
                d.strftime("%d/%m") for d in m["ngay"])))
        if len(kq["mang"]) > 15:
            ra.append(_("  … và {0} mã khác").format(len(kq["mang"]) - 15))
    else:
        ra.append(_("Không có hàng chấm trước mốc mà chưa nhập kho."))
    khoan, hop = sum(g["khoan"] for g in kq["con"]), sum(g["so"] for g in kq["con"])
    if kq["chay"]:
        ra.append(_("Đối soát lại nợ từ {0} theo mốc: {1} khoản về 0; còn {2} khoản, {3} hộp{4}").format(
            moc, len(kq["ve_0"]), khoan, so(hop), ":" if kq["con"] else "."))
    else:
        ra.append(_("Nợ từ {0} trở đi hiện có: {1} khoản, {2} hộp — làm thật sẽ đối soát lại theo mốc (chấm từ mốc "
                    "không còn bị trừ vào nợ cũ){3}").format(moc, khoan, so(hop), ":" if kq["con"] else "."))
    for g in kq["con"][:15]:
        ra.append(_("  • {0} — {1} hộp{2}").format(
            ten(g, g["item"]), so(g["so"]),
            _("  ← mã vừa bỏ nợ cũ: thường là hàng chấm cuối tháng trước mà từ mốc mới nhập kho (phần nhập vượt cũ "
              "che mất nên không mang sang được) — xem lại, đúng thì Bỏ qua, ĐỪNG chấm bù")
            if kq["chay"] and g["bo_cu"] else ""))
    if len(kq["con"]) > 15:
        ra.append(_("  … và {0} mã khác").format(len(kq["con"]) - 15))
    ra.append((_("Đã đặt mốc") if kq["chay"] else _("Làm thật sẽ đặt mốc"))
              + _(" ở SX Settings: nợ vào hộp chỉ tính hàng chấm / nhập kho từ {0} (cộng phần mang sang); phiếu nhập ghi "
                  "ngày trước mốc không sinh nợ.").format(moc))
    return "\n".join(ra)
