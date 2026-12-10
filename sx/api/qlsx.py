"""Portal /qlsx — màn CHỈ ĐỌC của quản lý sản xuất (D254).

Một chỗ để quản lý sản xuất nắm ba việc: GHI HỘP (ai làm gì, bao nhiêu, tiền sản phẩm), NHẬP KHO (phiếu đã duyệt, phiếu
đang chờ thủ kho, hàng vào hộp rồi mà chưa nhập kho) và PHIẾU LƯƠNG (công khoán của app sx, công nhật của app ns).

Luật của file này:
  · KHÔNG ghi gì. Sửa bảng ghi hộp là việc của QC (/sx → Ghi hộp), duyệt phiếu nhập là việc của thủ kho, duyệt lương
    là việc của phòng nhân sự (/ns). Ở đây chỉ đọc — không có `insert`, `save`, `set_value`, `submit` nào.
  · KHÔNG tính lại tiền. Số tiền lấy nguyên từ chứng từ (bảng ghi hộp, phiếu lương) — hai nơi tính là hai con số.
  · Chốt quyền `_guard_qlsx()` ở DÒNG ĐẦU mọi method: Production Manager, thủ kho (D255 — theo vai HOẶC theo hồ sơ
    vai trò "Thủ kho") + các vai quản trị của app (roles.VAI_QLSX, roles.HO_SO_QLSX). QLSX và thủ kho không phải vai
    "siêu quyền" của /sx nên không đi qua guard_card.
  · Phiếu lương công nhật (`SalaryDay`) là bảng của app ns → ĐỌC MỀM: site không có bảng thì trả `co_nguon = False`,
    không nổ. Chỉ `frappe.get_all` (không get_doc — không kéo controller của ns vào).
  · Lương công nhật của bộ phận văn phòng KHÔNG hiện ở đây (portal của xưởng): danh sách bộ phận ẩn ở site_config
    `sx_qlsx_an_bo_phan` (mặc định ["Văn phòng"], khớp một đoạn tên bộ phận, không phân biệt dấu / hoa thường; đặt []
    để hiện hết). Luật áp cho CẢ danh sách lẫn mở từng phiếu — biết tên phiếu cũng không mở được phiếu bị ẩn.
"""

import calendar
import unicodedata
from datetime import date

import frappe
from frappe import _
from frappe.utils import cint, flt, getdate, nowdate

from sx.config.roles import HO_SO_QLSX, VAI_QLSX, user_roles

SD = "SalaryDay"                 # phiếu lương công nhật — DocType của app ns
AN_BO_PHAN_MAC_DINH = ["Văn phòng"]
KHOA_AN_BO_PHAN = "sx_qlsx_an_bo_phan"
SO_NGAY_CHO_NHAP_TOI_DA = 366    # D256: khoảng xem "vào hộp chưa nhập kho" dài nhất (một năm) — chặn hỏi cả lịch sử

# Các khoản trên phiếu công nhật, theo thứ tự phiếu giấy (ô của SalaryDay → nhãn)
KHOAN_NHAT = (
    ("luongngaycong", "Lương ngày công"), ("luonglamthem", "Lương làm thêm"), ("anca", "Tiền ăn ca"),
    ("chuyencan", "Thưởng chuyên cần"), ("hotrongaycong", "Hỗ trợ ngày công"),
    ("hotro", "Trách nhiệm / độc hại / xăng xe"), ("thuongkhac", "Thưởng khác"),
    ("thuongthamnien", "Thưởng thâm niên"),
)
TRU_NHAT = (("baohiem", "Bảo hiểm xã hội"), ("tienphat", "Tiền phạt vi phạm"))


# ═══════════════════════════════════════════════════════════════ quyền ══

def ho_so_cua(user):
    """Tên các hồ sơ vai trò (Role Profile) gán cho `user`.

    Frappe v16 lưu ở bảng con `User Role Profile` (ô nhiều lựa chọn "Role Profiles" trên User — chính Frappe cũng hỏi
    bảng này trong role_profile.py `update_all_users`), và còn ô cũ `role_profile_name` (một hồ sơ, đã ẩn). Đọc cả hai.
    Đọc mềm: site thiếu bảng thì coi như không ai có hồ sơ — không nổ ở cổng vào.
    """
    ten = []
    if _co_bang("User Role Profile"):
        ten += frappe.get_all("User Role Profile", filters={"parent": user, "parenttype": "User"},
                              pluck="role_profile")
    if _co_cot("User", "role_profile_name"):
        ten.append(frappe.db.get_value("User", user, "role_profile_name"))
    return [t for t in ten if t]


def duoc_vao(roles=None, user=None):
    """Người này có vào được portal /qlsx không (trang www và mọi method hỏi cùng một chỗ).

    Vào được khi giữ một vai trong VAI_QLSX, HOẶC được gán hồ sơ vai trò có tên trong HO_SO_QLSX (D255 — "Thủ kho").
    Hỏi vai trước: người có vai thì không tốn lượt hỏi bảng hồ sơ.
    """
    if set(roles or user_roles()) & VAI_QLSX:
        return True
    cho = {_khong_dau(h) for h in HO_SO_QLSX}
    return any(_khong_dau(t) in cho for t in ho_so_cua(user or frappe.session.user))


def _guard_qlsx():
    if not duoc_vao():
        frappe.throw(_("Bạn không có quyền xem màn Quản lý sản xuất."), frappe.PermissionError)


# ═══════════════════════════════════════════════════════════ tiện ích ══

def _khong_dau(s):
    """'Văn phòng - HGC' → 'van phong - hgc' — so tên bộ phận không phụ thuộc dấu, hoa thường, dạng Unicode."""
    s = unicodedata.normalize("NFD", str(s or ""))
    s = "".join(c for c in s if unicodedata.category(c) != "Mn")
    return " ".join(s.replace("đ", "d").replace("Đ", "D").lower().split())


def an_bo_phan():
    """Các đoạn tên bộ phận KHÔNG hiện lương công nhật ở /qlsx (đúng như người cài đặt gõ — để ghi lên màn hình)."""
    v = (getattr(frappe, "conf", None) or {}).get(KHOA_AN_BO_PHAN)
    if v is None:
        return list(AN_BO_PHAN_MAC_DINH)
    if isinstance(v, str):
        v = v.split(",")
    return [str(x).strip() for x in (v or []) if str(x).strip()]


def _bi_an(bo_phan, ds_an=None):
    ten = _khong_dau(bo_phan)
    return any(_khong_dau(a) in ten for a in (an_bo_phan() if ds_an is None else ds_an))


def _khoang_thang(nam, thang):
    nam, thang = cint(nam), cint(thang)
    if not (1 <= thang <= 12 and 2000 <= nam <= 2100):
        frappe.throw(_("Tháng không hợp lệ."))
    return date(nam, thang, 1), date(nam, thang, calendar.monthrange(nam, thang)[1])


def _ngay(ngay=None):
    try:
        return getdate(ngay or nowdate())
    except Exception:
        frappe.throw(_("Ngày không hợp lệ."))


def _ten_hang(ma):
    ma = [m for m in set(ma) if m]
    if not ma:
        return {}
    return {i.name: i.item_name or i.name for i in frappe.get_all(
        "Item", filters={"name": ("in", ma)}, fields=["name", "item_name"])}


def _ten_nguoi(users):
    """{user: họ tên} — người lập / người duyệt / QC ghi hiện bằng tên, không phải địa chỉ đăng nhập."""
    users = [u for u in set(users) if u]
    if not users:
        return {}
    return {u.name: u.full_name or u.name for u in frappe.get_all(
        "User", filters={"name": ("in", users)}, fields=["name", "full_name"])}


def _tt_dong_bo(n):
    """Trạng thái đồng bộ lương của một ngày có bảng ghi hộp (cùng nghĩa với lịch D123):
    1 đang chờ đồng bộ · 2 đã vào phiếu lương · 3 LỖI (cần người xem)."""
    if n.get("loi_dong_bo_vh"):
        return 3
    return 1 if cint(n.get("can_dong_bo_vh")) else 2


# ════════════════════════════════════════════════════════════ ghi hộp ══

def _doc_ghi_hop(tu, den):
    """→ (ngày {tên phiếu ngày: dòng}, bảng {tên bảng: phiếu ngày}, dòng sản phẩm, dòng ăn ca / giờ).

    Cả bảng NHÁP lẫn đã chốt (docstatus < 2): QC còn đang chấm thì quản lý vẫn phải thấy số đang lên."""
    ngay = {r.name: r for r in frappe.get_all(
        "SX Ngay San Xuat", filters={"ngay": ("between", (tu, den)), "docstatus": ("<", 2)},
        fields=["name", "ngay", "can_dong_bo_vh", "loi_dong_bo_vh"])}
    if not ngay:
        return ngay, {}, [], []
    bang = {b.name: ngay[b.ngay_sx] for b in frappe.get_all(
        "SX Bang Vao Hop", filters={"ngay_sx": ("in", list(ngay)), "docstatus": ("<", 2)},
        fields=["name", "ngay_sx"]) if b.ngay_sx in ngay}
    if not bang:
        return ngay, bang, [], []
    loc = {"parent": ("in", list(bang)), "parenttype": "SX Bang Vao Hop"}
    dong = frappe.get_all(
        "SX Bang Vao Hop Item", filters=loc,
        fields=["parent", "nhan_vien", "ten_nhan_vien", "cong_nhat", "khoan_chung", "san_pham", "ten_san_pham",
                "cach_lam", "so_hop", "don_gia", "thanh_tien", "nguoi_ghi"])
    an = frappe.get_all(
        "SX Bang Vao Hop An Ca", filters=loc,
        fields=["parent", "nhan_vien", "ten_nhan_vien", "an_ca", "an_dem", "so_gio", "so_gio_2", "tien_gio"])
    return ngay, bang, dong, an


def _gio(r):
    return flt(r.get("so_gio")) + flt(r.get("so_gio_2"))


def _gop_ghi_hop(dong, an):
    """Cộng một tập dòng ghi hộp → {so_hop, khoan, cong_nhat, tien_sp, tien_gio, tien, gio, so_nguoi}.

    `tien` = tiền sản phẩm (đơn giá × số hộp, đã chốt trên bảng) + tiền làm theo giờ. CHƯA nhân hệ số Chủ nhật / lễ,
    CHƯA gồm tiền ăn — hai thứ đó phiếu lương mới tính. Dòng công nhật (cong_nhat) có hộp nhưng không có tiền khoán."""
    t = {"so_hop": 0, "khoan": 0, "cong_nhat": 0, "tien_sp": 0.0, "tien_gio": 0.0, "gio": 0.0}
    nguoi = set()
    for r in dong:
        sl = cint(r.so_hop)
        t["so_hop"] += sl
        if cint(r.cong_nhat):
            t["cong_nhat"] += sl
            continue
        t["khoan"] += sl
        t["tien_sp"] += flt(r.thanh_tien)
        if r.nhan_vien and not cint(r.khoan_chung):
            nguoi.add(r.nhan_vien)
    for r in an:
        if _gio(r) > 0:
            t["gio"] += _gio(r)
            t["tien_gio"] += flt(r.tien_gio)
            if r.nhan_vien:
                nguoi.add(r.nhan_vien)
    t["tien"] = t["tien_sp"] + t["tien_gio"]
    t["so_nguoi"] = len(nguoi)
    return t


def _theo_ma(dong):
    """Gộp theo mã hàng: [{item, ten, so_hop, khoan, cong_nhat, tien}] — nhiều hộp trước."""
    ten = _ten_hang(r.san_pham for r in dong)
    g = {}
    for r in dong:
        if not r.san_pham:
            continue
        x = g.setdefault(r.san_pham, {"item": r.san_pham, "ten": r.ten_san_pham or ten.get(r.san_pham, r.san_pham),
                                      "so_hop": 0, "khoan": 0, "cong_nhat": 0, "tien": 0.0})
        sl = cint(r.so_hop)
        x["so_hop"] += sl
        if cint(r.cong_nhat):
            x["cong_nhat"] += sl
        else:
            x["khoan"] += sl
            x["tien"] += flt(r.thanh_tien)
    return sorted(g.values(), key=lambda x: (-x["so_hop"], x["ten"]))


def _theo_nguoi(dong, an, bang=None, chi_tiet=False):
    """Gộp theo người (chỉ dòng khoán — dòng công nhật không gắn tiền cho ai).

    Mỗi người: {employee, ten, khoan_chung, so_hop, tien_sp, tien_gio, tien, gio, an_ca, an_dem, so_ngay[, dong]}.
    `chi_tiet`: kèm từng dòng sản phẩm (tên · cách làm, số hộp, đơn giá, thành tiền; `chua_gia` = đang 0 đồng).
    Dòng ★ Công khoán chung (không gắn người) gom về một mục riêng, xếp cuối."""
    ten = _ten_hang(r.san_pham for r in dong) if chi_tiet else {}
    g = {}

    def cua(ma, ten_nv, kc=False):
        khoa = "" if kc else (ma or "")
        return g.setdefault(khoa, {
            "employee": None if kc else ma, "ten": "★ Công khoán chung" if kc else (ten_nv or ma or "—"),
            "khoan_chung": bool(kc), "so_hop": 0, "tien_sp": 0.0, "tien_gio": 0.0, "gio": 0.0, "an_ca": 0,
            "an_dem": 0, "_ngay": set(), "dong": []})

    for r in dong:
        if cint(r.cong_nhat):
            continue
        p = cua(r.nhan_vien, r.ten_nhan_vien, cint(r.khoan_chung))
        sl = cint(r.so_hop)
        p["so_hop"] += sl
        p["tien_sp"] += flt(r.thanh_tien)
        if bang is not None:
            p["_ngay"].add(bang.get(r.parent))
        if chi_tiet:
            p["dong"].append({
                "ten": r.ten_san_pham or ten.get(r.san_pham, r.san_pham), "cach_lam": r.cach_lam or "", "so_hop": sl,
                "don_gia": flt(r.don_gia), "thanh_tien": flt(r.thanh_tien), "chua_gia": flt(r.don_gia) <= 0})
    for r in an:
        if not (_gio(r) > 0 or cint(r.an_ca) or cint(r.an_dem)):
            continue
        p = cua(r.nhan_vien, r.ten_nhan_vien)
        p["gio"] += _gio(r)
        p["tien_gio"] += flt(r.tien_gio)
        p["an_ca"] += cint(r.an_ca)
        p["an_dem"] += cint(r.an_dem)
        if bang is not None and _gio(r) > 0:
            p["_ngay"].add(bang.get(r.parent))
    ra = []
    for p in g.values():
        p["tien"] = p["tien_sp"] + p["tien_gio"]
        p["so_ngay"] = len(p.pop("_ngay") - {None})
        if not chi_tiet:
            p.pop("dong")
        ra.append(p)
    return sorted(ra, key=lambda p: (p["khoan_chung"], -p["tien"], -p["so_hop"], p["ten"]))


def _cong_nhat(dong):
    """Người CÔNG NHẬT có tên trên bảng ghi hộp: [{employee, ten, so_hop, dong: [{ten, cach_lam, so_hop}]}].

    Hộp của họ tính vào sản lượng nhưng KHÔNG ra tiền khoán (lương họ theo ngày công, ở phiếu công nhật) — nên đứng
    thành danh sách riêng, không lẫn vào "theo người" (danh sách có cột tiền)."""
    ten = _ten_hang(r.san_pham for r in dong if cint(r.cong_nhat))
    g = {}
    for r in dong:
        if not cint(r.cong_nhat) or not cint(r.so_hop):
            continue
        p = g.setdefault(r.nhan_vien or "", {"employee": r.nhan_vien, "ten": r.ten_nhan_vien or r.nhan_vien or "—",
                                             "so_hop": 0, "_ma": {}})
        p["so_hop"] += cint(r.so_hop)
        k = (r.san_pham, r.cach_lam or "")
        x = p["_ma"].setdefault(k, {"ten": r.ten_san_pham or ten.get(r.san_pham, r.san_pham),
                                    "cach_lam": r.cach_lam or "", "so_hop": 0})
        x["so_hop"] += cint(r.so_hop)
    for p in g.values():
        p["dong"] = sorted(p.pop("_ma").values(), key=lambda x: (-x["so_hop"], x["ten"]))
    return sorted(g.values(), key=lambda p: (-p["so_hop"], p["ten"]))


def _ghi_hop_thang(tu, den):
    ngay, bang, dong, an = _doc_ghi_hop(tu, den)
    ten_ngay = {b: str(getdate(n.ngay)) for b, n in bang.items()}
    o = {}
    for b, n in bang.items():
        k = ten_ngay[b]
        d1 = [r for r in dong if r.parent == b]
        a1 = [r for r in an if r.parent == b]
        t = _gop_ghi_hop(d1, a1)
        x = o.setdefault(k, {"so_hop": 0, "tien": 0.0, "so_nguoi": 0, "gio": 0.0, "tt": 0})
        x["so_hop"] += t["so_hop"]
        x["tien"] += t["tien"]
        x["gio"] += t["gio"]
        x["so_nguoi"] = max(x["so_nguoi"], t["so_nguoi"])
        x["tt"] = max(x["tt"], _tt_dong_bo(n))
    # Ngày có bảng mà chưa ai chấm gì thì không gửi: ô trống trên lịch NÓI "chưa ghi".
    o = {k: v for k, v in o.items() if v["so_hop"] or v["gio"]}
    tong = _gop_ghi_hop(dong, an)
    tong["so_ngay"] = len(o)
    tong["loi_dong_bo"] = sorted(k for k, v in o.items() if v["tt"] == 3)
    return {"ngay": o, "tong": tong, "dong": dong, "an": an, "ten_ngay": ten_ngay}


@frappe.whitelist()
def ghi_hop_thang(nam, thang):
    """Ghi hộp một tháng: mỗi ngày một số (lịch), tổng tháng, luỹ kế theo người (khoán), theo mã hàng, và người công nhật."""
    _guard_qlsx()
    tu, den = _khoang_thang(nam, thang)
    g = _ghi_hop_thang(tu, den)
    return {"nam": tu.year, "thang": tu.month, "ngay": g["ngay"], "tong": g["tong"],
            "nguoi": _theo_nguoi(g["dong"], g["an"], g["ten_ngay"]), "ma": _theo_ma(g["dong"]),
            "cong_nhat": _cong_nhat(g["dong"])}


@frappe.whitelist()
def ghi_hop_ngay(ngay=None):
    """Ghi hộp một ngày: theo mã hàng, theo người (từng dòng sản phẩm, đơn giá, tiền; ăn ca, giờ), ai ghi."""
    _guard_qlsx()
    d = _ngay(ngay)
    ds_ngay, bang, dong, an = _doc_ghi_hop(d, d)
    tt = max((_tt_dong_bo(n) for n in bang.values()), default=0)
    ten_qc = _ten_nguoi(r.nguoi_ghi for r in dong)
    return {
        "ngay": str(d), "co_bang": bool(bang), "tt": tt,
        "loi": next((n.loi_dong_bo_vh for n in bang.values() if n.get("loi_dong_bo_vh")), None),
        "tong": _gop_ghi_hop(dong, an),
        "ma": _theo_ma(dong),
        "nguoi": _theo_nguoi(dong, an, chi_tiet=True),
        "cong_nhat": _cong_nhat(dong),
        "chua_gia": sum(1 for r in dong if not cint(r.cong_nhat) and flt(r.don_gia) <= 0 and cint(r.so_hop)),
        "qc": sorted({ten_qc.get(r.nguoi_ghi, r.nguoi_ghi) for r in dong if r.nguoi_ghi}),
    }


# ═══════════════════════════════════════════════════════════ nhập kho ══

def _phieu_nhap(loc):
    return frappe.get_all(
        "SX Phieu Nhap TP", filters=loc,
        fields=["name", "ngay", "docstatus", "tong_dem", "tong_lech", "nguoi_lap", "nguoi_duyet", "duyet_luc",
                "nguon", "ghi_chu"],
        order_by="ngay asc, name asc")


def _dong_nhap(ten_phieu):
    if not ten_phieu:
        return []
    return frappe.get_all(
        "SX Phieu Nhap TP Item", filters={"parent": ("in", list(ten_phieu)), "parenttype": "SX Phieu Nhap TP"},
        fields=["parent", "item", "ten", "dvt", "so_lap", "so_dem", "lech", "hsd"])


def _ma_nhap(dong):
    g = {}
    for r in dong:
        x = g.setdefault(r.item, {"item": r.item, "ten": r.ten or r.item, "dvt": r.dvt or "", "so_dem": 0.0,
                                  "_phieu": set()})
        x["so_dem"] += flt(r.so_dem)
        x["_phieu"].add(r.parent)
    for x in g.values():
        x["so_phieu"] = len(x.pop("_phieu"))
    return sorted(g.values(), key=lambda x: (-x["so_dem"], x["ten"]))


def _cho_duyet():
    """MỌI phiếu nhập còn nháp (không giới hạn tháng — phiếu nháp cũ nằm lì mới là thứ cần thấy), cũ trước."""
    ds = _phieu_nhap({"docstatus": 0})
    dong = _dong_nhap([p.name for p in ds])
    ten = _ten_nguoi(p.nguoi_lap for p in ds)
    ra = []
    for p in ds:
        cua = [r for r in dong if r.parent == p.name]
        ra.append({"name": p.name, "ngay": str(getdate(p.ngay)) if p.ngay else None,
                   "tong_dem": sum(flt(r.so_dem) for r in cua), "so_dong": len(cua),
                   "nguoi_lap": ten.get(p.nguoi_lap, p.nguoi_lap), "nguon": p.nguon or ""})
    return ra


def _nhap_kho_thang(tu, den):
    """Số ĐÃ DUYỆT của tháng (hàng đã thật sự vào kho) + số phiếu nháp từng ngày để lịch đánh dấu."""
    ds = _phieu_nhap({"ngay": ("between", (tu, den)), "docstatus": ("<", 2)})
    duyet = [p for p in ds if cint(p.docstatus) == 1]
    dong = _dong_nhap([p.name for p in duyet])
    o = {}
    for p in ds:
        x = o.setdefault(str(getdate(p.ngay)), {"so_dem": 0.0, "so_phieu": 0, "nhap": 0})
        if cint(p.docstatus) == 1:
            x["so_dem"] += flt(p.tong_dem)
            x["so_phieu"] += 1
        else:
            x["nhap"] += 1
    return {"ngay": o, "dong": dong,
            "tong": {"so_dem": sum(flt(p.tong_dem) for p in duyet), "so_phieu": len(duyet),
                     "so_ngay": sum(1 for v in o.values() if v["so_phieu"]), "nhap": len(ds) - len(duyet)}}


@frappe.whitelist()
def nhap_kho_thang(nam, thang, tu=None, den=None):
    """Nhập kho một tháng: mỗi ngày số đã duyệt (lịch), tổng tháng, luỹ kế theo mã; kèm hai thứ KHÔNG theo tháng đang
    xem (việc đang kẹt): mọi phiếu chờ duyệt, và hàng vào hộp chưa nhập kho trong khoảng `tu` – `den` (D256 — bỏ trống
    = THÁNG NÀY: từ mồng 1 tới hôm nay)."""
    _guard_qlsx()
    dau, cuoi = _khoang_thang(nam, thang)
    k_tu, k_den = _khoang_chua_nhap(tu, den)
    g = _nhap_kho_thang(dau, cuoi)
    return {"nam": dau.year, "thang": dau.month, "ngay": g["ngay"], "tong": g["tong"], "ma": _ma_nhap(g["dong"]),
            "cho_duyet": _cho_duyet(), "chua_nhap": _chua_nhap(k_tu, k_den)}


@frappe.whitelist()
def nhap_kho_ngay(ngay=None):
    """Nhập kho một ngày: từng phiếu (nháp + đã duyệt) với từng dòng — số lập, số đếm, lệch, HSD."""
    _guard_qlsx()
    d = _ngay(ngay)
    ds = _phieu_nhap({"ngay": d, "docstatus": ("<", 2)})
    dong = _dong_nhap([p.name for p in ds])
    ten = _ten_nguoi([p.nguoi_lap for p in ds] + [p.nguoi_duyet for p in ds])
    duyet = {p.name for p in ds if cint(p.docstatus) == 1}
    phieu = []
    for p in ds:
        cua = [r for r in dong if r.parent == p.name]
        phieu.append({
            "name": p.name, "da_duyet": p.name in duyet, "tong_dem": sum(flt(r.so_dem) for r in cua),
            "tong_lech": sum(flt(r.lech) for r in cua),
            "nguoi_lap": ten.get(p.nguoi_lap, p.nguoi_lap), "nguoi_duyet": ten.get(p.nguoi_duyet, p.nguoi_duyet),
            "duyet_luc": str(p.duyet_luc) if p.duyet_luc else None, "nguon": p.nguon or "", "ghi_chu": p.ghi_chu or "",
            "dong": [{"ten": r.ten or r.item, "dvt": r.dvt or "", "so_lap": flt(r.so_lap), "so_dem": flt(r.so_dem),
                      "lech": flt(r.lech), "hsd": str(getdate(r.hsd)) if r.hsd else None} for r in cua]})
    da = [r for r in dong if r.parent in duyet]
    return {"ngay": str(d), "phieu": phieu, "ma": _ma_nhap(da),
            "tong": {"so_dem": sum(flt(r.so_dem) for r in da), "so_phieu": len(duyet), "nhap": len(ds) - len(duyet)}}


def _khoang_chua_nhap(tu=None, den=None):
    """Khoảng xem "đã vào hộp, chưa nhập kho" (D256) → (từ, đến). Bỏ trống cả hai = THÁNG NÀY (mồng 1 → hôm nay);
    chỉ có `den` = từ mồng 1 của tháng đó; chỉ có `tu` = tới hôm nay. Sai thì dừng với lời nói rõ sai gì."""
    try:
        den = getdate(den) if den else getdate(nowdate())
        tu = getdate(tu) if tu else den.replace(day=1)
    except Exception:
        frappe.throw(_("Khoảng ngày không hợp lệ."))
    if tu > den:
        frappe.throw(_("Khoảng ngày không hợp lệ: ngày bắt đầu sau ngày kết thúc."))
    if (den - tu).days + 1 > SO_NGAY_CHO_NHAP_TOI_DA:
        frappe.throw(_("Chỉ xem được tối đa {0} ngày một lần.").format(SO_NGAY_CHO_NHAP_TOI_DA))
    return tu, den


def _chua_nhap(tu, den):
    """Hàng ĐÃ CHẤM VÀO HỘP trong khoảng `tu` – `den` mà tới nay CHƯA NHẬP KHO. Cùng hàm `khotp.tran_con_lai` của màn
    Nhập kho (một luật, không tính lại ở đây): số chấm trong khoảng − số thủ kho đã nhận TỪ `tu` TRỞ ĐI (không chặn
    ở `den` — hàng chấm tháng trước mà tháng này mới nhập thì không còn là "chưa nhập"). Màn Nhập kho của thủ kho gọi
    nó với 30 ngày tới hôm nay. Hỏng → None (màn vẫn chạy, chỉ thiếu ô này)."""
    try:
        from sx.api.khotp import tran_con_lai

        con = {k: flt(v) for k, v in tran_con_lai(tu, den).items() if flt(v) > 1e-6}
        ten = _ten_hang(con)
        dong = sorted(({"item": k, "ten": ten.get(k, k), "con": flt(v, 0)} for k, v in con.items()),
                      key=lambda x: (-x["con"], x["ten"]))
        return {"tu_ngay": str(getdate(tu)), "den_ngay": str(getdate(den)), "so_ma": len(dong),
                "tong": sum(x["con"] for x in dong), "dong": dong}
    except Exception:
        frappe.log_error(title="sx qlsx: không tính được hàng vào hộp chưa nhập kho", message=frappe.get_traceback())
        return None


# ═════════════════════════════════════════════════════════════ lương ══

def _co_bang(dt):
    try:
        return bool(frappe.db.table_exists(dt))
    except Exception:
        return False


def _co_cot(dt, cot):
    try:
        return bool(frappe.db.has_column(dt, cot))
    except Exception:
        return False


def _luong_khoan_thang(nam, thang, q=None):
    from sx.api.luong import doc_thang

    r = doc_thang(nam, thang, q)
    r["loai"] = "khoan"
    r["co_nguon"] = True
    t = r["tong"]
    t["nhap"] = t["so_nguoi"] - t["da_duyet"]
    t["tong_tien"] = sum(flt(x.get("tong_tien")) for x in r["danh_sach"])
    return r


def _luong_nhat_thang(nam, thang):
    """Phiếu lương công nhật (SalaryDay — app ns) một tháng, đọc mềm. Bộ phận trong danh sách ẩn thì bỏ."""
    an = an_bo_phan()
    ra = {"nam": cint(nam), "thang": cint(thang), "loai": "nhat", "co_nguon": _co_bang(SD), "an_bo_phan": an,
          "danh_sach": [], "tong": {"so_nguoi": 0, "thuc_nhan": 0.0, "tong_tien": 0.0, "da_duyet": 0, "nhap": 0}}
    if not ra["co_nguon"]:
        return ra
    ds = frappe.get_all(
        SD, filters={"month": cint(thang), "year": cint(nam), "docstatus": ("<", 2)},
        fields=["name", "employee", "employee_name", "department", "docstatus", "congngay", "lamthem", "tongtien",
                "tongkhautru", "luongthucnhan"],
        order_by="employee_name asc")
    ds = [x for x in ds if not _bi_an(x.department, an)]
    dem = {}
    for x in ds:
        dem[x.employee] = dem.get(x.employee, 0) + 1
    for x in ds:
        ra["danh_sach"].append({
            "name": x.name, "employee": x.employee, "ten_nhan_vien": x.employee_name or x.employee,
            "bo_phan": x.department or "", "ngay_cong": flt(x.congngay), "lam_them": flt(x.lamthem),
            "tong_tien": flt(x.tongtien), "tong_khau_tru": flt(x.tongkhautru),
            "luong_thuc_nhan": flt(x.luongthucnhan), "da_duyet": cint(x.docstatus) == 1,
            "trung": dem[x.employee] > 1})
    t = ra["tong"]
    t["so_nguoi"] = len(ra["danh_sach"])
    t["thuc_nhan"] = sum(x["luong_thuc_nhan"] for x in ra["danh_sach"])
    t["tong_tien"] = sum(x["tong_tien"] for x in ra["danh_sach"])
    t["da_duyet"] = sum(1 for x in ra["danh_sach"] if x["da_duyet"])
    t["nhap"] = t["so_nguoi"] - t["da_duyet"]
    return ra


@frappe.whitelist()
def luong_thang(nam, thang, loai="khoan"):
    """Phiếu lương một tháng — `loai` = "khoan" (SX Phieu Luong) hoặc "nhat" (SalaryDay của app ns)."""
    _guard_qlsx()
    _khoang_thang(nam, thang)
    if loai not in ("khoan", "nhat"):
        frappe.throw(_("Loại lương không hợp lệ."))
    return _luong_khoan_thang(nam, thang) if loai == "khoan" else _luong_nhat_thang(nam, thang)


def _phieu_nhat(name):
    if not _co_bang(SD):
        frappe.throw(_("Site này chưa có phiếu lương công nhật (app ns)."))
    o = ["name", "employee", "employee_name", "department", "month", "year", "docstatus", "ngaysanxuat", "congngay",
         "lamthem", "tongtien", "tongkhautru", "luongthucnhan"] + [k for k, _t in KHOAN_NHAT + TRU_NHAT]
    ds = frappe.get_all(SD, filters={"name": name, "docstatus": ("<", 2)}, fields=o, limit=1)
    # Phiếu bị ẩn trả lời Y HỆT phiếu không có: không để ai dò tên phiếu mà biết "có phiếu đó, chỉ là tôi không được xem".
    if not ds or _bi_an(ds[0].department):
        frappe.throw(_("Không tìm thấy phiếu lương {0}.").format(name), frappe.DoesNotExistError)
    p = ds[0]
    con = {"parent": p.name, "parenttype": SD}
    ngay = frappe.get_all("SalaryDayDetail", filters=con, fields=["ngaycc", "congngay", "themgio"],
                          order_by="ngaycc asc") if _co_bang("SalaryDayDetail") else []
    phat = frappe.get_all("SalaryPhat", filters=con, fields=["ngay", "loiphat", "soluong", "thanhtienphat"],
                          order_by="idx asc") if _co_bang("SalaryPhat") else []
    return {
        "loai": "nhat", "name": p.name, "employee": p.employee, "ten": p.employee_name or p.employee,
        "bo_phan": p.department or "", "thang": cint(p.month), "nam": cint(p.year),
        "da_duyet": cint(p.docstatus) == 1, "ngay_cong": flt(p.congngay), "ngay_san_xuat": flt(p.ngaysanxuat),
        "lam_them": flt(p.lamthem),
        "cong": [{"ten": _(t), "tien": flt(p.get(k))} for k, t in KHOAN_NHAT if flt(p.get(k))],
        "tru": [{"ten": _(t), "tien": flt(p.get(k))} for k, t in TRU_NHAT if flt(p.get(k))],
        "tong_tien": flt(p.tongtien), "tong_khau_tru": flt(p.tongkhautru), "thuc_nhan": flt(p.luongthucnhan),
        "ngay": [{"ngay": str(getdate(r.ngaycc)), "cong": flt(r.congngay), "them_gio": flt(r.themgio)}
                 for r in ngay if r.ngaycc and (flt(r.congngay) or flt(r.themgio))],
        "phat": [{"ly_do": " · ".join(str(x) for x in (r.ngay, r.loiphat) if x) or "—", "so_luong": flt(r.soluong),
                  "tien": flt(r.thanhtienphat)} for r in phat],
    }


@frappe.whitelist()
def luong_phieu(loai, name):
    """Một phiếu lương: các khoản cộng / trừ, thực nhận; khoán kèm sản phẩm từng ngày, công nhật kèm chấm công."""
    _guard_qlsx()
    if loai == "khoan":
        from sx.api.luong import doc_chi_tiet

        r = doc_chi_tiet(name)
        r["loai"] = "khoan"
        return r
    if loai == "nhat":
        return _phieu_nhat(name)
    frappe.throw(_("Loại lương không hợp lệ."))


# ═════════════════════════════════════════════════════════ tổng quan ══

def _dem(dt, loc):
    try:
        return len(frappe.get_all(dt, filters=loc, pluck="name")) if _co_bang(dt) else 0
    except Exception:
        return 0


def _vn(d):
    d = getdate(d)
    return f"{d.day:02d}/{d.month:02d}"


@frappe.whitelist()
def tong_quan(ngay=None):
    """Một màn nắm tình hình: ngày đang xem + tháng của nó — ghi hộp, nhập kho, lương — và các việc CẦN XEM."""
    _guard_qlsx()
    d = _ngay(ngay)
    tu, den = _khoang_thang(d.year, d.month)
    k = str(d)

    gh = _ghi_hop_thang(tu, den)
    bang_ngay = {b for b, ng in gh["ten_ngay"].items() if ng == k}
    gh_ngay = _gop_ghi_hop([r for r in gh["dong"] if r.parent in bang_ngay],
                           [r for r in gh["an"] if r.parent in bang_ngay])
    gh_ngay["tt"] = gh["ngay"].get(k, {}).get("tt", 0)

    nk = _nhap_kho_thang(tu, den)
    cho = _cho_duyet()
    # Việc đang kẹt (chờ duyệt, chưa nhập kho, sổ nợ) luôn tính tới HÔM NAY — xem lại ngày cũ không làm chúng "hết kẹt".
    chua = _chua_nhap(*_khoang_chua_nhap())
    khoan = _luong_khoan_thang(d.year, d.month)["tong"]
    nhat_r = _luong_nhat_thang(d.year, d.month)
    no_vh = _dem("SX No Vao Hop", {"trang_thai": "Chờ chấm"})
    no_gia = _dem("SX No Don Gia", {"trang_thai": "Chờ giá"})

    can = []

    def them(ma, muc, chu, den_dau):
        can.append({"ma": ma, "muc": muc, "chu": chu, "den": den_dau})

    loi = gh["tong"]["loi_dong_bo"]
    if loi:
        them("loi_dong_bo", "do", _("{0} ngày ghi hộp LỖI đồng bộ lương: {1}").format(
            len(loi), ", ".join(_vn(x) for x in loi)), f"#/ghi-hop?ngay={loi[0]}")
    if cho:
        cu = min((x["ngay"] for x in cho if x["ngay"]), default=None)
        them("cho_duyet", "vang", _("{0} phiếu nhập kho đang chờ thủ kho duyệt").format(len(cho))
             + (_(" — cũ nhất {0}").format(_vn(cu)) if cu else ""), "#/nhap-kho")
    if chua and chua["so_ma"]:
        them("chua_nhap", "vang", _("{0} mã hàng vào hộp tháng này mà chưa nhập kho ({1} sp)").format(
            chua["so_ma"], f"{chua['tong']:,.0f}".replace(",", ".")), "#/nhap-kho")
    if no_vh:
        them("no_vao_hop", "vang", _("{0} dòng kho nhận vượt số chấm — chờ QC chấm bù").format(no_vh), "#/ghi-hop")
    if no_gia:
        them("no_don_gia", "vang", _("{0} dòng ghi hộp đang 0 đồng — chờ khai đơn giá").format(no_gia), "#/ghi-hop")
    if khoan.get("no_gia"):
        them("luong_no_gia", "vang", _("{0} phiếu lương khoán còn dòng chưa có giá").format(khoan["no_gia"]),
             f"#/luong?loai=khoan&t={d.month}&n={d.year}")

    return {
        "ngay": k, "hom_nay": str(getdate(nowdate())), "nam": d.year, "thang": d.month,
        "ghi_hop": {"ngay": gh_ngay, "thang": gh["tong"]},
        "nhap_kho": {"ngay": nk["ngay"].get(k, {"so_dem": 0.0, "so_phieu": 0, "nhap": 0}), "thang": nk["tong"],
                     "cho_duyet": {"so_phieu": len(cho), "so_dem": sum(x["tong_dem"] for x in cho)}},
        "chua_nhap": chua,
        "luong": {"khoan": khoan,
                  "nhat": nhat_r["tong"] if nhat_r["co_nguon"] else None, "an_bo_phan": nhat_r["an_bo_phan"]},
        "can_xem": can,
    }
