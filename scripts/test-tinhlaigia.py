"""D251 — tính lại ĐƠN GIÁ trên phiếu lương khoán NHÁP theo bảng đơn giá hiện tại (nút ở app Nhân sự, 08/12/2026).

Hỏi: "Khi sửa đơn giá, phiếu lương nháp có tự cập nhật theo bảng giá mới không?" → không; làm nút tính lại có xem trước.
Là TIỀN LƯƠNG; hỏng im lặng theo mấy hướng:
  · bản xem trước ĐÃ ghi (hoặc ghi số khác số đã xem);
  · đụng phiếu ĐÃ DUYỆT, phiếu của người khác, dòng 0 đồng (việc của Áp giá — sổ nợ), dòng làm theo giờ;
  · bảng giá nay không có giá cho mã đang có giá → tiền công đã chấm thành 0;
  · tra sai luật (bảng hiệu lực ngày khác, cách làm, giá tạm 1 đồng) → lưu lại bảng ghi hộp ra số khác;
  · phiếu đổi mà bảng ghi hộp của ngày không đổi (báo cáo theo ngày lệch phiếu lương), hoặc đổi cả dòng người khác;
  · một phiếu lỗi giữa chừng để lại nửa vời.
Chạy ĐÚNG mã: sx/api/tinhlaigia.py + sx/utils.py (luật tra giá) + controller SX Phieu Luong THẬT; frappe giả có
savepoint thật (chụp / trả lại cả "CSDL").
Chạy: python3 scripts/test-tinhlaigia.py   (verify.sh gọi sẵn)
"""

import ast
import copy
import importlib.util
import os
import sys
import types
from datetime import date

os.chdir(os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))


class Loi(Exception):
    pass


class D(dict):
    def __getattr__(self, k):
        if k.startswith("__"):
            raise AttributeError(k)
        return self.get(k)

    def __setattr__(self, k, v):
        self[k] = v


class Dong:
    """Dòng bảng con như Frappe: đọc bằng thuộc tính / .get, KHÔNG subscript được (bài học D202)."""

    def __init__(self, **k):
        self.__dict__.update(k)

    def __getattr__(self, k):
        if k.startswith("__"):
            raise AttributeError(k)
        return None

    def get(self, k, d=None):
        return self.__dict__.get(k, d)


# ── "CSDL" giả ───────────────────────────────────────────────────────────
CSDL = {"phieu": {}, "bvh": {}, "ngay": {}, "bl": []}   # phiếu lương · bảng ghi hộp · phiếu ngày · bình luận
BANG_GIA = []            # [{name, hieu_luc_tu, gia: {(sp, cl): don_gia}}]
ITEM = {"TP-A": "Bánh A", "TP-B": "Bánh B", "TP-C": "Bánh <C>"}
CHUP = {}                # savepoint → bản chụp CSDL
DEM = {"xoa_tb": 0, "luu": [], "sp": 0, "lui": 0}
HONG = {"luu": set(), "bl": set()}     # tên phiếu: lưu hỏng / ghi bình luận hỏng


def _khop(h, f):
    for k, v in (f or {}).items():
        hv = h.get(k)
        if isinstance(v, tuple):
            op, x = v
            if (op == "<=" and not hv <= x) or (op == "<" and not hv < x) or (op == "!=" and hv == x):
                return False
        elif str(hv) != str(v):
            return False
    return True


def _get_value(dt, f, field=None, order_by=None, **k):
    if dt == "SX Bang Don Gia":
        ds = [b for b in BANG_GIA if _khop(b, {x: y for x, y in f.items() if x != "docstatus"})]
        ds.sort(key=lambda b: b["hieu_luc_tu"], reverse="desc" in (order_by or ""))
        return ds[0]["name"] if ds else None
    if dt == "Item":
        return ITEM.get(f)
    if dt == "SX Ngay San Xuat":
        return next((n for n, x in CSDL["ngay"].items() if _khop(dict(x, name=n), f)), None)
    if dt == "SX Bang Vao Hop":
        return next((n for n, x in CSDL["bvh"].items() if _khop(dict(x, name=n), f)), None)
    if dt == "Employee":
        return None
    return None


def _get_all(dt, filters=None, fields=None, **k):
    if dt == "SX Bang Don Gia Item":
        b = next((x for x in BANG_GIA if x["name"] == filters["parent"]), None)
        return [D(san_pham=sp, cach_lam=cl or None, don_gia=g) for (sp, cl), g in (b["gia"].items() if b else [])]
    return []


def _exists(dt, n=None, *a, **k):
    if dt == "DocType":
        return True
    if dt != "SX Phieu Luong":
        return None
    if isinstance(n, dict):
        return next((t for t, x in CSDL["phieu"].items() if _khop(dict(x, name=t), n)), None)
    return n if n in CSDL["phieu"] else None


def _set_value(dt, name, vals, v=None, **kw):
    vals = vals if isinstance(vals, dict) else {vals: v}
    if dt == "SX Bang Vao Hop Item":
        for b in CSDL["bvh"].values():
            for r in b["dong"]:
                if r["name"] == name:
                    r.update(vals)
                    return
        raise Loi(f"không có dòng {name}")
    if dt == "SX Ngay San Xuat":
        CSDL["ngay"][name].update(vals)


def _savepoint(ten):
    DEM["sp"] += 1
    CHUP[ten] = copy.deepcopy(CSDL)


def _rollback(save_point=None):
    DEM["lui"] += 1
    CSDL.clear()
    CSDL.update(copy.deepcopy(CHUP[save_point]))


frappe = types.ModuleType("frappe")
frappe.throw = lambda m, e=None, title=None: (_ for _ in ()).throw(Loi(str(m)))
frappe.__dict__["_"] = lambda s: s
frappe.clear_messages = lambda: DEM.__setitem__("xoa_tb", DEM["xoa_tb"] + 1)
frappe.get_meta = lambda dt: types.SimpleNamespace(has_field=lambda f: False)
frappe.get_cached_doc = lambda dt=None, *a, **k: D()
frappe.get_all = _get_all
frappe.clear_document_cache = lambda *a: None
frappe.session = types.SimpleNamespace(user="ql@x")
frappe.db = types.SimpleNamespace(get_value=_get_value, exists=_exists, set_value=_set_value, savepoint=_savepoint,
                                  rollback=_rollback, get_single_value=lambda *a, **k: None)
fu = types.ModuleType("frappe.utils")
fu.cint = lambda v: int(float(v or 0))
fu.flt = lambda v, p=None: round(float(v or 0), p) if p is not None else float(v or 0)
fu.getdate = lambda x=None: x if isinstance(x, date) else date.fromisoformat(str(x)[:10]) if x else date(2026, 12, 8)
fu.nowdate = lambda: "2026-12-08"
fu.now_datetime = lambda: "2026-12-08 10:00:00"
fu.formatdate = lambda d: str(d)
fu.escape_html = lambda s: str(s).replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")
frappe.utils = fu
sys.modules["frappe"] = frappe
sys.modules["frappe.utils"] = fu
mm, md = types.ModuleType("frappe.model"), types.ModuleType("frappe.model.document")
mm.__path__ = []
md.Document = object
sys.modules["frappe.model"], sys.modules["frappe.model.document"] = mm, md
for g in ("sx", "sx.api", "sx.config", "sx.sx", "sx.sx.doctype", "sx.sx.doctype.sx_phieu_luong"):
    m = types.ModuleType(g)
    m.__path__ = []
    sys.modules[g] = m


def nap(ten, p):
    sp = importlib.util.spec_from_file_location(ten, p)
    mo = importlib.util.module_from_spec(sp)
    sys.modules[ten] = mo
    sp.loader.exec_module(mo)
    return mo


U = nap("sx.utils", "sx/utils.py")
PL = nap("sx.sx.doctype.sx_phieu_luong.sx_phieu_luong", "sx/sx/doctype/sx_phieu_luong/sx_phieu_luong.py")
T = nap("sx.api.tinhlaigia", "sx/api/tinhlaigia.py")

hong = 0


def kiem(ten, dk, ct=""):
    global hong
    if not dk:
        hong += 1
    print(f"  {'ok  ' if dk else 'HỎNG'} {ten}{f' — {ct}' if ct and not dk else ''}")


def thu(fn):
    try:
        fn()
        return None
    except Loi as e:
        return str(e) or type(e).__name__


O_PHIEU = ("employee", "ten_nhan_vien", "thang", "nam", "docstatus", "ngay_san_xuat", "ho_tro", "bao_hiem",
           "bao_hiem_tay", "tinh_thuong_tham_nien", "chi_tiet", "dong", "phat", "luong_san_pham", "tien_an",
           "luong_thuc_nhan", "tong_tien", "trang_thai", "ngay_cong", "chuyen_can")


class Phieu(PL.SXPhieuLuong):
    """Phiếu nạp từ "CSDL" — bản riêng trong bộ nhớ như frappe.get_doc; chỉ save() mới ghi lại."""

    def __init__(self, name):
        x = copy.deepcopy(CSDL["phieu"][name])
        self.__dict__.update({k: None for k in O_PHIEU})
        self.__dict__.update(x, name=name, flags=D())
        for b in ("chi_tiet", "dong", "phat"):
            self.__dict__[b] = [D(r) for r in x.get(b) or []]

    def get(self, k, d=None):
        v = self.__dict__.get(k, d)
        return d if v is None else v

    def append(self, f, v):
        r = D(v)
        getattr(self, f).append(r)
        return r

    def save(self):
        if self.name in HONG["luu"]:
            raise Loi("phiếu hỏng lúc lưu")
        self.validate()
        DEM["luu"].append((self.name, bool(self.flags.get("ignore_permissions"))))
        CSDL["phieu"][self.name] = copy.deepcopy({k: v for k, v in self.__dict__.items() if k not in ("name", "flags")})
        return self

    def add_comment(self, loai, text):
        if self.name in HONG["bl"]:
            raise Loi("không ghi được bình luận")
        CSDL["bl"].append((self.name, loai, text))


class BangVH:
    def __init__(self, name):
        x = CSDL["bvh"][name]
        self.name = name
        self.dong = [Dong(**r) for r in x["dong"]]
        self._an_ca = [Dong(**r) for r in x.get("an_ca") or []]

    def get(self, k, d=None):
        return self._an_ca if k == "an_ca" else d

    def db_set(self, k, v, update_modified=True):
        CSDL["bvh"][self.name][k] = v


frappe.get_doc = lambda dt, n=None: Phieu(n) if dt == "SX Phieu Luong" else BangVH(n)

# Tháng 11/2026: 01/11 là Chủ nhật (hệ số 1,2), 02/11 thứ Hai, 10/11 thứ Ba, 20/11 thứ Sáu.
CN, T2, N10, N20 = date(2026, 11, 1), date(2026, 11, 2), date(2026, 11, 10), date(2026, 11, 20)


def ct(ngay, sp, sl, gia, cl=None, **k):
    return dict(ngay=ngay, san_pham=sp, cach_lam=cl, so_luong=sl, don_gia=gia, **k)


def phieu(ten, nv, dong, docstatus=0, thang=11, **k):
    CSDL["phieu"][ten] = dict(dict(employee=nv, ten_nhan_vien=f"Người {nv}", thang=thang, nam=2026, docstatus=docstatus,
                                   ngay_san_xuat=26, ho_tro=0, bao_hiem=0, bao_hiem_tay=1, tinh_thuong_tham_nien=0,
                                   chi_tiet=[dict(r) for r in dong], dong=[], phat=[]), **k)
    if docstatus != 2:
        p = Phieu(ten)                    # số trên phiếu là số controller thật tính ra với giá đang ghi
        p.validate()
        CSDL["phieu"][ten].update(luong_san_pham=p.luong_san_pham, luong_thuc_nhan=p.luong_thuc_nhan,
                                  tong_tien=p.tong_tien, chi_tiet=[dict(r) for r in p.chi_tiet])
    CSDL["phieu"][ten]["docstatus"] = docstatus


def bvh(ngay, dong, an_ca=()):
    ten = f"NSX-{ngay.day:02d}"
    CSDL["ngay"][ten] = dict(ngay=str(ngay), docstatus=0, tong_luong_sp=0)
    ds = []
    for i, (nv, sp, sl, gia, cl, co) in enumerate(dong):
        ds.append(dict(name=f"{ten}/{i}", nhan_vien=nv, san_pham=sp, so_hop=sl, don_gia=gia, thanh_tien=gia * sl,
                       cach_lam=cl, cong_nhat=1 if co == "nhat" else 0, khoan_chung=1 if co == "chung" else 0))
    CSDL["bvh"][f"BVH-{ten}"] = dict(ngay_sx=ten, docstatus=0, dong=ds, an_ca=[dict(r) for r in an_ca],
                                     tong_tien=sum(r["thanh_tien"] for r in ds))


def lam_sach(**gia):
    for b in ("phieu", "bvh", "ngay"):
        CSDL[b].clear()
    CSDL["bl"].clear()
    BANG_GIA.clear()
    BANG_GIA.append({"name": "BG-01", "hieu_luc_tu": date(2026, 1, 1),
                     "gia": {("TP-A", ""): 1000.0, ("TP-B", ""): 500.0, ("TP-C", "Máy"): 800.0, ("TP-C", ""): 900.0}})
    BANG_GIA[0]["gia"].update({(k.replace("_", "-"), ""): v for k, v in gia.items()})
    for x in HONG.values():
        x.clear()
    DEM.update(xoa_tb=0, sp=0, lui=0)
    DEM["luu"].clear()


def chup():
    return copy.deepcopy(CSDL)


def dong_cua(ten):
    return [(str(r["ngay"]), r["san_pham"], r.get("cach_lam"), r["don_gia"]) for r in CSDL["phieu"][ten]["chi_tiet"]]


# ═══ 1. Xem trước ════════════════════════════════════════════════════════
print("-- xem trước: tính bằng công thức thật của phiếu, KHÔNG ghi gì --")
lam_sach()
phieu("PL-1", "NV1", [ct(CN, "TP-A", 100, 1000), ct(T2, "TP-A", 50, 1000), ct(T2, "TP-B", 10, 500)])
phieu("PL-2", "NV2", [ct(T2, "TP-B", 40, 500)])
bvh(CN, [("NV1", "TP-A", 100, 1000, None, "")])
bvh(T2, [("NV1", "TP-A", 30, 1000, None, ""), ("NV1", "TP-A", 20, 1000, None, ""), ("NV1", "TP-B", 10, 500, None, ""),
         ("NV2", "TP-A", 7, 1000, None, ""), ("NV2", "TP-B", 40, 500, None, ""),
         ("NV1", "TP-A", 5, 0, None, "nhat"), ("NV1", "TP-A", 9, 1000, None, "chung")],
    an_ca=[dict(nhan_vien="NV1", tien_gio=66000)])
kiem("phiếu dựng sẵn: lương SP = 100×1.000×1,2 (Chủ nhật) + 50×1.000 + 10×500 = 175.000",
     CSDL["phieu"]["PL-1"]["luong_san_pham"] == 175000.0, str(CSDL["phieu"]["PL-1"]["luong_san_pham"]))
BANG_GIA[0]["gia"][("TP-A", "")] = 1200.0
truoc = chup()
r = T.tinh_lai(["PL-1", "PL-2"])
p1 = r["phieu"][0] if r["phieu"] else {}
kiem("chỉ phiếu có dòng lệch giá vào danh sách; phiếu không đổi được ĐẾM là đã xét",
     [x["name"] for x in r["phieu"]] == ["PL-1"] and r["so_xet"] == 2 and r["ghi"] is False and r["da_ghi"] == 0)
kiem("… 2 dòng đổi gom thành MỘT mục theo mã: giá cũ → mới, 150 sp, 2 ngày, chênh chưa hệ số 30.000",
     p1.get("so_dong") == 2 and p1.get("doi") == [dict(san_pham="TP-A", ten="Bánh A", cach_lam="", gia_cu=1000.0,
                                                     gia_moi=1200.0, so_luong=150, chenh=30000.0, so_ngay=2)],
     str(p1.get("doi")))
kiem("… số mới do validate THẬT tính: lương SP 175.000 → 209.000 (Chủ nhật ×1,2), thực nhận chênh đúng 34.000",
     (p1.get("luong_sp_cu"), p1.get("luong_sp_moi")) == (175000.0, 209000.0) and p1.get("chenh") == 34000.0
     and p1.get("thuc_nhan_moi") - p1.get("thuc_nhan_cu") == 34000.0 and r["tong_chenh"] == 34000, str(p1))
kiem("… gom theo mã cho cả lượt: TP-A 1.000 → 1.200, 150 sp, 1 phiếu",
     r["ma"] == [dict(san_pham="TP-A", ten="Bánh A", cach_lam="", gia_cu=1000.0, gia_moi=1200.0, so_luong=150,
                      chenh=30000.0, so_phieu=1)], str(r["ma"]))
kiem("xem trước KHÔNG ghi gì: phiếu, bảng ghi hộp, phiếu ngày, bình luận y nguyên; không lưu, không savepoint",
     chup() == truoc and DEM["luu"] == [] and DEM["sp"] == 0)

# ═══ 2. Ghi ══════════════════════════════════════════════════════════════
print("\n-- ghi: đúng số đã xem, phiếu + bảng ghi hộp + tổng ngày; không đụng thứ khác --")
loi = thu(lambda: T.tinh_lai(["PL-1", "PL-2"], ghi=True))
kiem("ghi mà không kèm số đã xem trước → dừng, không ghi gì", loi and "xem trước" in loi and chup() == truoc, loi or "")
loi = thu(lambda: T.tinh_lai(["PL-1", "PL-2"], ghi=True, chenh=30000))
kiem("số đã xem (30.000) khác số tính lại bây giờ (34.000) → dừng, nói rõ hai số, không ghi gì",
     loi and "30.000" in loi and "34.000" in loi and "Chưa ghi gì" in loi and chup() == truoc, loi or "")
r = T.tinh_lai(["PL-1", "PL-2"], ghi=True, chenh="34000")
p1 = r["phieu"][0]
kiem("ghi đúng số đã xem: 1 phiếu đã ghi, lưu qua controller, bỏ qua quyền DocType (app gọi đã kiểm quyền)",
     r["da_ghi"] == 1 and p1["da_ghi"] == 1 and p1["loi"] is None and DEM["luu"] == [("PL-1", True)])
kiem("… phiếu: 2 dòng TP-A lên 1.200, dòng TP-B giữ 500; lương SP 209.000",
     dong_cua("PL-1") == [("2026-11-01", "TP-A", None, 1200.0), ("2026-11-02", "TP-A", None, 1200.0),
                          ("2026-11-02", "TP-B", None, 500)]
     and CSDL["phieu"]["PL-1"]["luong_san_pham"] == 209000.0, str(dong_cua("PL-1")))
kiem("… phiếu người khác (không lệch giá) không bị lưu", CSDL["phieu"]["PL-2"] == truoc["phieu"]["PL-2"])
b2 = {x["name"]: (x["don_gia"], x["thanh_tien"]) for x in CSDL["bvh"]["BVH-NSX-02"]["dong"]}
kiem("… bảng ghi hộp 02/11: CẢ HAI dòng TP-A của NV1 lên 1.200 (30 → 36.000, 20 → 24.000)",
     b2["NSX-02/0"] == (1200.0, 36000.0) and b2["NSX-02/1"] == (1200.0, 24000.0), str(b2))
kiem("… dòng TP-B của NV1, dòng TP-A / TP-B của NV2 (phiếu khác), dòng công nhật / khoán chung (dù CÙNG người, cùng "
     "mã): KHÔNG đụng",
     b2["NSX-02/2"] == (500, 5000) and b2["NSX-02/3"] == (1000, 7000) and b2["NSX-02/4"] == (500, 20000)
     and b2["NSX-02/5"] == (0, 0) and b2["NSX-02/6"] == (1000, 9000), str(b2))
kiem("… tổng bảng = cộng lại mọi dòng; tổng lương SP của ngày = tổng bảng + tiền làm theo giờ (66.000)",
     CSDL["bvh"]["BVH-NSX-02"]["tong_tien"] == 36000 + 24000 + 5000 + 7000 + 20000 + 0 + 9000
     and CSDL["ngay"]["NSX-02"]["tong_luong_sp"] == 101000 + 66000
     and CSDL["bvh"]["BVH-NSX-01"]["tong_tien"] == 120000 and CSDL["ngay"]["NSX-01"]["tong_luong_sp"] == 120000,
     str((CSDL["bvh"]["BVH-NSX-02"]["tong_tien"], CSDL["ngay"])))
bl = CSDL["bl"]
kiem("… một bình luận trên phiếu: mã, giá cũ → mới, số sản phẩm, thực nhận cũ → mới",
     len(bl) == 1 and bl[0][0] == "PL-1" and bl[0][1] == "Comment" and "Bánh A: 1.000 → 1.200 (150 sp)" in bl[0][2]
     and f"Thực nhận {T._tien(p1['thuc_nhan_cu'])} → {T._tien(p1['thuc_nhan_moi'])} đ" in bl[0][2], str(bl))
sau = chup()
r = T.tinh_lai(["PL-1", "PL-2"])
kiem("chạy lại sau khi ghi: không còn gì để đổi (không cộng dồn lần hai)",
     r["phieu"] == [] and r["tong_chenh"] == 0 and r["ma"] == [] and chup() == sau)
r = T.tinh_lai(["PL-1", "PL-2"], ghi=True, chenh=0)
kiem("… bấm ghi khi không có gì đổi: không lưu phiếu nào", r["da_ghi"] == 0 and chup() == sau)

# ═══ 3. Thứ không được đụng ══════════════════════════════════════════════
print("\n-- phiếu đã duyệt / đã huỷ / không có; dòng 0 đồng; dòng theo giờ; mã mất giá --")
lam_sach()
phieu("PL-D", "NV1", [ct(T2, "TP-A", 100, 1000), ct(T2, "TP-B", 10, 500)], docstatus=1)
phieu("PL-D2", "NV2", [ct(T2, "TP-B", 10, 500)], docstatus=1)
phieu("PL-H", "NV3", [ct(T2, "TP-A", 100, 1000)], docstatus=2)
phieu("PL-N", "NV4", [ct(T2, "TP-A", 10, 1000)])
BANG_GIA[0]["gia"][("TP-A", "")] = 1100.0
truoc = chup()
r = T.tinh_lai(["PL-D", "PL-D2", "PL-H", "PL-MA", "PL-N", ""], ghi=True, chenh=1000)
kiem("phiếu ĐÃ DUYỆT lệch giá: không ghi, liệt kê riêng kèm chênh (để biết phải huỷ duyệt phiếu nào)",
     [(x["name"], x["chenh_sp"], x["so_dong"], x["doi"][0]["gia_moi"]) for x in r["da_duyet"]]
     == [("PL-D", 10000.0, 1, 1100.0)] and CSDL["phieu"]["PL-D"] == truoc["phieu"]["PL-D"], str(r["da_duyet"]))
kiem("… phiếu đã duyệt KHÔNG lệch giá: không nêu; phiếu đã duyệt không tính vào số phiếu nháp đã xét",
     all(x["name"] != "PL-D2" for x in r["da_duyet"]) and r["so_xet"] == 1)
kiem("… phiếu đã huỷ → bỏ qua; phiếu không có / tên rỗng → lỗi từng phiếu; phiếu nháp cùng lượt vẫn được ghi",
     r["bo_qua"] == [{"name": "PL-H", "ly_do": "Đã huỷ"}] and [x["name"] for x in r["loi"]] == ["PL-MA", ""]
     and CSDL["phieu"]["PL-H"] == truoc["phieu"]["PL-H"] and r["da_ghi"] == 1 and dong_cua("PL-N")[0][3] == 1100.0)

lam_sach()
phieu("PL-1", "NV1", [ct(T2, "TP-A", 10, 0), ct(T2, "TP-X", 5, 0), ct(T2, "TP-B", 10, 500),
                      dict(ngay=T2, theo_gio=1, so_gio=2, don_gia=33000)])
BANG_GIA[0]["gia"][("TP-B", "")] = 600.0
r = T.tinh_lai(["PL-1"], ghi=True, chenh=1000)
kiem("dòng đang 0 đồng (nợ đơn giá) KHÔNG được điền dù bảng đã có giá — việc của Áp giá (đóng sổ nợ)",
     [x for x in dong_cua("PL-1") if x[1] in ("TP-A", "TP-X")] == [("2026-11-02", "TP-A", None, 0),
                                                                  ("2026-11-02", "TP-X", None, 0)], str(dong_cua("PL-1")))
kiem("… nhưng được đếm ra: mã đã có giá (áp được) tách khỏi mã chưa có giá",
     sorted((x["san_pham"], x["co_gia"], x["so_luong"], x["so_phieu"]) for x in r["no_gia"])
     == [("TP-A", True, 10, 1), ("TP-X", False, 5, 1)], str(r["no_gia"]))
kiem("… dòng làm theo giờ giữ nguyên 33.000 (không thuộc bảng đơn giá); dòng TP-B vẫn được tính lại",
     [x for x in CSDL["phieu"]["PL-1"]["chi_tiet"] if x.get("theo_gio")][0]["don_gia"] == 33000
     and r["phieu"][0]["doi"][0]["san_pham"] == "TP-B" and r["da_ghi"] == 1)

lam_sach()
phieu("PL-1", "NV1", [ct(T2, "TP-A", 10, 1000), ct(T2, "TP-B", 10, 500), ct(N10, "TP-C", 4, 800, "Máy")])
phieu("PL-2", "NV2", [ct(T2, "TP-A", 6, 1000)])
del BANG_GIA[0]["gia"][("TP-A", "")]             # xoá dòng giá
BANG_GIA[0]["gia"][("TP-C", "Máy")] = 1.0         # đổi thành GIÁ TẠM (D224) — dù TP-C có giá chung 900
truoc = chup()
r = T.tinh_lai(["PL-1", "PL-2"], ghi=True, chenh=0)
kiem("bảng giá nay không tra ra giá (xoá dòng / giá tạm 1 đồng): GIỮ giá đang ghi, không biến tiền công thành 0",
     chup() == truoc and r["phieu"] == [] and r["da_ghi"] == 0, str(r["phieu"]))
kiem("… và báo ra từng mã: giá đang ghi, số lượng, số phiếu (giá tạm không rơi về giá chung)",
     [(x["san_pham"], x["cach_lam"], x["gia"], x["so_luong"], x["so_phieu"]) for x in r["khong_gia"]]
     == [("TP-C", "Máy", 800.0, 4, 1), ("TP-A", "", 1000.0, 16, 2)], str(r["khong_gia"]))

# ═══ 4. Luật tra giá = luật của bảng ghi hộp ═════════════════════════════
print("\n-- đúng luật tra giá của bảng ghi hộp: cách làm, bảng hiệu lực theo NGÀY của dòng --")
lam_sach()
BANG_GIA[0]["gia"][("TP-A", "Tay")] = 1500.0
phieu("PL-1", "NV1", [ct(T2, "TP-A", 10, 1500, "Tay"), ct(T2, "TP-A", 10, 1000, "Máy"), ct(T2, "TP-A", 10, 1000)])
bvh(T2, [("NV1", "TP-A", 10, 1500, "Tay", ""), ("NV1", "TP-A", 10, 1000, "Máy", ""), ("NV1", "TP-A", 10, 1000, None, "")])
BANG_GIA[0]["gia"][("TP-A", "")] = 1100.0         # chỉ đổi giá CHUNG
r = T.tinh_lai(["PL-1"], ghi=True, chenh=2000)
kiem("đổi giá chung: dòng có giá riêng theo cách làm (Tay 1.500) giữ; dòng cách làm không có giá riêng (Máy) + dòng "
     "không cách làm theo giá chung mới", [x[3] for x in dong_cua("PL-1")] == [1500, 1100.0, 1100.0], str(dong_cua("PL-1")))
kiem("… bảng ghi hộp khớp theo CẢ cách làm: dòng Tay giữ 1.500, hai dòng kia 1.100",
     [x["don_gia"] for x in CSDL["bvh"]["BVH-NSX-02"]["dong"]] == [1500, 1100.0, 1100.0])
kiem("… gom theo (mã, cách làm): hai mục riêng 'Máy' và không cách làm",
     [(x["cach_lam"], x["so_luong"]) for x in r["ma"]] == [("", 10), ("Máy", 10)], str(r["ma"]))

lam_sach()
BANG_GIA.append({"name": "BG-15", "hieu_luc_tu": date(2026, 11, 15), "gia": {("TP-A", ""): 1300.0, ("TP-B", ""): 500.0}})
phieu("PL-1", "NV1", [ct(N10, "TP-A", 10, 1000), ct(N20, "TP-A", 10, 1000)])
r = T.tinh_lai(["PL-1"], ghi=True, chenh=3000)
kiem("bảng giá mới có hiệu lực từ 15/11: dòng ngày 10/11 giữ giá bảng cũ, CHỈ dòng 20/11 lên 1.300",
     [x[3] for x in dong_cua("PL-1")] == [1000, 1300.0] and r["phieu"][0]["doi"][0]["so_ngay"] == 1, str(dong_cua("PL-1")))
BANG_GIA[0]["gia"][("TP-A", "")] = 1050.0         # sửa bảng CŨ → chỉ các ngày trước 15/11
r = T.tinh_lai(["PL-1"], ghi=True, chenh=500)
kiem("… sửa bảng cũ: chỉ dòng 10/11 đổi (1.050), dòng 20/11 vẫn theo bảng mới",
     [x[3] for x in dong_cua("PL-1")] == [1050.0, 1300.0])

lam_sach()
phieu("PL-1", "NV1", [ct(T2, "TP-A", 10, 1000), ct(N10, "TP-A", 10, 900)])
BANG_GIA[0]["gia"][("TP-A", "")] = 1200.0
r = T.tinh_lai(["PL-1"])
kiem("cùng mã mà hai ngày đang ghi hai giá cũ khác nhau → hai mục (không trộn giá cũ)",
     [(x["gia_cu"], x["gia_moi"], x["chenh"]) for x in r["phieu"][0]["doi"]] == [(900.0, 1200.0, 3000.0), (1000.0, 1200.0, 2000.0)],
     str(r["phieu"][0]["doi"]))
BANG_GIA[0]["gia"][("TP-A", "")] = 1000.0000001
r = T.tinh_lai(["PL-1"])
kiem("lệch do sai số dấu phẩy động (1.000,0000001) không tính là đổi giá", [x["gia_cu"] for x in r["phieu"][0]["doi"]] == [900.0])

# ═══ 5. Lỗi giữa chừng ═══════════════════════════════════════════════════
print("\n-- lỗi: lùi đúng phiếu đó, phiếu khác vẫn ghi; phiếu không tính được không làm hỏng lượt --")
lam_sach()
for i in (1, 2, 3):
    phieu(f"PL-{i}", f"NV{i}", [ct(T2, "TP-A", 10, 1000)])
bvh(T2, [(f"NV{i}", "TP-A", 10, 1000, None, "") for i in (1, 2, 3)])
BANG_GIA[0]["gia"][("TP-A", "")] = 1200.0
truoc = chup()
HONG["bl"].add("PL-2")                           # hỏng SAU khi đã lưu phiếu + sửa bảng ghi hộp
r = T.tinh_lai(["PL-1", "PL-2", "PL-3"], ghi=True, chenh=6000)
kiem("phiếu lỗi giữa chừng: lùi CẢ phiếu lẫn dòng bảng ghi hộp của người đó; nêu lỗi ở đúng phiếu",
     r["da_ghi"] == 2 and [x["da_ghi"] for x in r["phieu"]] == [1, 0, 1] and "bình luận" in (r["phieu"][1]["loi"] or "")
     and CSDL["phieu"]["PL-2"] == truoc["phieu"]["PL-2"]
     and [x["don_gia"] for x in CSDL["bvh"]["BVH-NSX-02"]["dong"]] == [1200.0, 1000, 1200.0],
     str([x["don_gia"] for x in CSDL["bvh"]["BVH-NSX-02"]["dong"]]))
kiem("… mỗi phiếu một savepoint; lùi đúng 1 lần; xoá thông báo treo của phiếu lỗi; tổng ngày chỉ tính 2 dòng đã đổi",
     DEM["sp"] == 3 and DEM["lui"] == 1 and DEM["xoa_tb"] == 1 and CSDL["ngay"]["NSX-02"]["tong_luong_sp"] == 34000
     and [x[0] for x in CSDL["bl"]] == ["PL-1", "PL-3"])
lam_sach()
phieu("PL-1", "NV1", [ct(T2, "TP-A", 10, 1000)])
phieu("PL-2", "NV2", [ct(T2, "TP-A", 10, 1000)])
BANG_GIA[0]["gia"][("TP-A", "")] = 1200.0
HONG["luu"].add("PL-1")
r = T.tinh_lai(["PL-1", "PL-2"], ghi=True, chenh=4000)
kiem("lưu phiếu hỏng → phiếu đó giữ giá cũ + nêu lỗi; phiếu sau vẫn ghi",
     dong_cua("PL-1")[0][3] == 1000 and r["phieu"][0]["loi"] == "phiếu hỏng lúc lưu" and dong_cua("PL-2")[0][3] == 1200.0
     and r["da_ghi"] == 1)
lam_sach()
phieu("PL-1", "NV1", [ct(T2, "TP-A", 10, 1000)])
phieu("PL-2", "NV2", [ct(T2, "TP-A", 10, 1000)])
CSDL["phieu"]["PL-1"]["chi_tiet"].append(ct(date(2026, 10, 30), "TP-A", 1, 1000))    # dòng lạc tháng: validate thật chặn
BANG_GIA[0]["gia"][("TP-A", "")] = 1200.0
r = T.tinh_lai(["PL-1", "PL-2"])
kiem("phiếu mà validate không tính được (dòng lạc tháng): nêu lỗi từng phiếu, không vào số chênh; phiếu khác vẫn tính",
     [x["name"] for x in r["loi"]] == ["PL-1"] and "không thuộc tháng" in r["loi"][0]["loi"]
     and [x["name"] for x in r["phieu"]] == ["PL-2"] and r["tong_chenh"] == 2000 and DEM["xoa_tb"] == 1, str(r["loi"]))
r = T.tinh_lai(["PL-1", "PL-2"], ghi=True, chenh=2000)
kiem("… ghi: phiếu lỗi không bị lưu, phiếu kia ghi", dong_cua("PL-1")[0][3] == 1000 and dong_cua("PL-2")[0][3] == 1200.0)
lam_sach()
phieu("PL-1", "NV1", [ct(T2, "TP-A", 100, 1000), ct(T2, "TP-B", 10, 500)], tinh_thuong_tham_nien=1)
phieu("PL-2", "NV2", [ct(T2, "TP-A", 100, 1000)])
BANG_GIA[0]["gia"].update({("TP-A", ""): 1200.0, ("TP-B", ""): 400.0})
r = T.tinh_lai(["PL-1", "PL-2"])
x1, x2 = r["phieu"]
kiem("giá GIẢM cũng được tính lại (TP-B 500 → 400): lương SP +20.000 − 1.000 = +19.000",
     x1["luong_sp_moi"] - x1["luong_sp_cu"] == 19000.0
     and [(m["san_pham"], m["gia_moi"], m["chenh"]) for m in x1["doi"]] == [("TP-A", 1200.0, 20000.0), ("TP-B", 400.0, -1000.0)],
     str(x1))
kiem("chênh báo ra là chênh THỰC NHẬN (người có thưởng thâm niên 5%: 19.000 × 1,05 = 19.950), không phải chênh lương SP",
     abs(x1["chenh"] - 19950.0) < 1e-6 and x2["chenh"] == 20000.0 and r["tong_chenh"] == 39950,
     str((x1["chenh"], x2["chenh"], r["tong_chenh"])))

lam_sach()
phieu("PL-1", "NV1", [ct(T2, "TP-B", 10, 500), dict(ngay=T2, theo_gio=1, so_gio=2, don_gia=33000)])
CSDL["phieu"]["PL-1"]["chi_tiet"][1]["san_pham"] = "TP-B"      # dữ liệu cũ: dòng theo giờ còn dính mã hàng
BANG_GIA[0]["gia"][("TP-B", "")] = 600.0
r = T.tinh_lai(["PL-1"])
kiem("dòng làm theo giờ còn dính mã hàng (dữ liệu cũ) vẫn KHÔNG bị tra giá sản phẩm: chỉ dòng TP-B đổi (+1.000)",
     r["tong_chenh"] == 1000 and r["phieu"][0]["so_dong"] == 1, str(r["phieu"]))

# ═══ 6. Vặt ══════════════════════════════════════════════════════════════
print("\n-- ngày không có bảng ghi hộp; tên mã có ký tự HTML; không mở ra HTTP --")
lam_sach()
phieu("PL-1", "NV1", [dict(ct(T2, "TP-C", 10, 900), ten_san_pham=None)])
BANG_GIA[0]["gia"][("TP-C", "")] = 950.0
r = T.tinh_lai(["PL-1"], ghi=True, chenh=500)
kiem("dòng nhập tay trên phiếu (ngày không có bảng ghi hộp): phiếu vẫn được tính lại, không nổ",
     r["da_ghi"] == 1 and dong_cua("PL-1")[0][3] == 950.0)
kiem("… tên mã lấy từ Item khi dòng không ghi tên; bình luận THOÁT ký tự HTML",
     r["phieu"][0]["doi"][0]["ten"] == "Bánh <C>" and "Bánh &lt;C&gt;: 900 → 950 (10 sp)" in CSDL["bl"][0][2], str(CSDL["bl"]))
lam_sach()
phieu("PL-1", "NV1", [ct(T2, "TP-A", 10, 1000)])
CSDL["bvh"]["BVH-HUY"] = dict(ngay_sx="NSX-02", docstatus=2, tong_tien=10000, an_ca=[], dong=[
    dict(name="HUY/0", nhan_vien="NV1", san_pham="TP-A", so_hop=10, don_gia=1000, thanh_tien=10000, cach_lam=None,
         cong_nhat=0, khoan_chung=0)])
bvh(T2, [("NV1", "TP-A", 10, 1000, None, "")])
BANG_GIA[0]["gia"][("TP-A", "")] = 1100.0
r = T.tinh_lai(["PL-1"], ghi=True, chenh=1000)
kiem("ngày có bảng ghi hộp ĐÃ HUỶ nằm trước bảng đang dùng: sửa bảng đang dùng, bảng đã huỷ y nguyên",
     r["da_ghi"] == 1 and CSDL["bvh"]["BVH-NSX-02"]["dong"][0]["don_gia"] == 1100.0
     and CSDL["bvh"]["BVH-NSX-02"]["tong_tien"] == 11000.0 and CSDL["bvh"]["BVH-HUY"]["dong"][0]["don_gia"] == 1000
     and CSDL["bvh"]["BVH-HUY"]["tong_tien"] == 10000, str(CSDL["bvh"]))
kiem("không có phiếu nào / danh sách rỗng → kết quả rỗng, không nổ",
     T.tinh_lai([])["phieu"] == [] and T.tinh_lai(None)["so_xet"] == 0)
cay = ast.parse(open("sx/api/tinhlaigia.py", encoding="utf-8").read())
kiem("KHÔNG hàm nào whitelist (chỉ app Nhân sự gọi trong tiến trình, sau khi kiểm quyền quản trị)",
     all(not f.decorator_list for f in cay.body if isinstance(f, ast.FunctionDef)))
src_vh = open("sx/sx/doctype/sx_bang_vao_hop/sx_bang_vao_hop.py", encoding="utf-8").read()
src = open("sx/api/tinhlaigia.py", encoding="utf-8").read()
kiem("dùng CHUNG hàm tra giá với bảng ghi hộp (don_gia_ap_dung + tra_don_gia)",
     "from sx.utils import don_gia_ap_dung, tra_don_gia" in src and "tra_don_gia(bang, row.san_pham, row.cach_lam)" in src_vh
     and "don_gia_ap_dung(ngay)" in src_vh)

print('TINHLAIGIA-OK' if not hong else f'TINHLAIGIA: {hong} HỎNG')
sys.exit(1 if hong else 0)
