"""D252 — lưu lại bảng ghi hộp của một ngày khi CÓ NGƯỜI phiếu lương tháng ĐÃ DUYỆT.

Trước D252: ngày đó chỉ lưu lại được khi MỌI người có dòng khoán trong ngày đều đang có phiếu nháp — còn một người phiếu
đã duyệt là cả lần lưu dừng. Sửa tay / máy cho MỘT người phải huỷ duyệt phiếu của tất cả những người làm cùng ngày.

Từ D252: người có phiếu đã duyệt mà ngày này của họ KHÔNG đổi thì bỏ qua (không đụng phiếu); có đổi mới dừng, nêu chỗ khác.
Hỏng im lặng theo hai hướng, bài này canh cả hai:
  · quá lỏng — số trên bảng đã khác số đã duyệt (số lượng, giá, cách làm, giờ, ăn ca / ăn đêm, thêm / bớt mã) mà vẫn cho
    qua: bảng ghi hộp và phiếu lương đã chốt lệch nhau không ai biết;
  · quá chặt / sai chỗ — ngày giống hệt mà vẫn chặn, hoặc bỏ qua xong làm rơi tên phiếu khỏi danh sách của ngày (người
    đó bị coi là đã rời ngày → bị "gỡ").

Chạy ĐÚNG mã: các hàm chép nguyên từ sx/api/chot.py (không nạp cả module nặng), controller SX Phieu Luong THẬT; frappe giả.
Chạy: python3 scripts/test-luongduyet.py   (verify.sh gọi sẵn)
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


PHIEU = {}                     # tên → Phieu ("CSDL")
DEM = {"luu": [], "nap": []}   # tên phiếu đã save() / đã get_doc()
TEN = {"NV1": "Nguyễn Văn Một", "NV2": "Trần Thị Hai", "NV3": "Lê Văn Ba"}


def _khop(p, f):
    for k, v in f.items():
        x = getattr(p, k, None)
        if isinstance(v, tuple):
            op, y = v
            if (op == "<" and not x < y) or (op == "!=" and x == y):
                return False
        elif x != v:
            return False
    return True


def _get_value(dt, f, fld=None, **k):
    if dt == "Employee":
        return TEN.get(f)
    if dt == "SX Phieu Luong":
        p = next((p for p in PHIEU.values() if _khop(p, f)), None)
        return getattr(p, fld) if p else None
    return None


def _exists(dt, f=None, *a, **k):
    p = next((p for p in PHIEU.values() if _khop(p, f)), None) if isinstance(f, dict) else PHIEU.get(f)
    return p.name if p else None


frappe = types.ModuleType("frappe")
frappe.throw = lambda m, e=None: (_ for _ in ()).throw(Loi(str(m)))
frappe.__dict__["_"] = lambda s: s
frappe.get_meta = lambda dt: types.SimpleNamespace(has_field=lambda f: False)
frappe.db = types.SimpleNamespace(exists=_exists, get_value=_get_value)
fu = types.ModuleType("frappe.utils")
fu.cint = lambda v: int(float(v or 0))
fu.flt = lambda v, p=None: round(float(v or 0), p) if p is not None else float(v or 0)
fu.getdate = lambda x=None: x if isinstance(x, date) else date.fromisoformat(str(x)[:10])
fu.formatdate = lambda d: str(d)
frappe.utils = fu
sys.modules["frappe"] = frappe
sys.modules["frappe.utils"] = fu
mm, md = types.ModuleType("frappe.model"), types.ModuleType("frappe.model.document")
md.Document = object
sys.modules["frappe.model"], sys.modules["frappe.model.document"] = mm, md
for g in ("sx", "sx.sx", "sx.sx.doctype", "sx.sx.doctype.sx_phieu_luong", "sx.sx.doctype.sx_bang_vao_hop"):
    m = types.ModuleType(g)
    m.__path__ = []
    sys.modules[g] = m


def hang_that(tep, ten):
    for n in ast.parse(open(tep, encoding="utf-8").read()).body:
        if isinstance(n, ast.Assign) and any(getattr(t, "id", None) == ten for t in n.targets):
            return ast.literal_eval(n.value)
    raise AssertionError(ten)


bvh = types.ModuleType("sx.sx.doctype.sx_bang_vao_hop.sx_bang_vao_hop")
bvh.MUC_GIO = hang_that("sx/sx/doctype/sx_bang_vao_hop/sx_bang_vao_hop.py", "MUC_GIO")
sys.modules[bvh.__name__] = bvh
ut = types.ModuleType("sx.utils")
ut.get_settings = lambda: D()
sys.modules["sx.utils"] = ut

sp = importlib.util.spec_from_file_location("sx.sx.doctype.sx_phieu_luong.sx_phieu_luong",
                                            "sx/sx/doctype/sx_phieu_luong/sx_phieu_luong.py")
PL = importlib.util.module_from_spec(sp)
sp.loader.exec_module(PL)


class Phieu(PL.SXPhieuLuong):
    """SX Phieu Luong giả: get_doc trả BẢN SAO (như Frappe); chỉ save() mới ghi vào "CSDL"; save chạy validate THẬT."""

    def __init__(self, **kw):
        self.__dict__.update(dict(name=None, employee="NV1", ten_nhan_vien=None, thang=11, nam=2026, docstatus=0,
                                  ngay_san_xuat=0, ho_tro=0, bao_hiem=0, tinh_thuong_tham_nien=0, chi_tiet=[],
                                  dong=[], phat=[], flags=D()))
        self.__dict__.update(kw)

    def get(self, k, d=None):
        return self.__dict__.get(k, d)

    def append(self, f, v):
        r = D(v)
        getattr(self, f).append(r)
        return r

    def set(self, f, v):
        setattr(self, f, list(v))

    def save(self):
        if self.docstatus != 0:
            raise Loi(f"Frappe: không lưu được phiếu docstatus {self.docstatus} như phiếu nháp ({self.name})")
        self.name = self.name or f"PL-{self.employee}-{self.thang}"
        self.validate()
        DEM["luu"].append(self.name)
        PHIEU[self.name] = copy.deepcopy(self)


def _get_doc(dt, ten):
    DEM["nap"].append(ten)
    return copy.deepcopy(PHIEU[ten])


frappe.get_doc = _get_doc
frappe.new_doc = lambda dt: Phieu(employee=None, thang=None, nam=None)


def ham_that(tep, ten, **g):
    goc = open(tep, encoding="utf-8").read()
    fn = next(n for n in ast.parse(goc).body if isinstance(n, ast.FunctionDef) and n.name == ten)
    ns = dict(g)
    exec(compile(ast.Module([fn], []), tep, "exec"), ns)
    return ns[ten]


CH = "sx/api/chot.py"
chung = dict(cint=fu.cint, flt=fu.flt, getdate=fu.getdate, frappe=frappe, _=lambda s: s)
chung["_so"] = ham_that(CH, "_so", **chung)
chung["_ngay_se_ghi"] = ham_that(CH, "_ngay_se_ghi", **chung)
chung["_ngay_tren_phieu"] = ham_that(CH, "_ngay_tren_phieu", **chung)
chung["_khac_ngay"] = ham_that(CH, "_khac_ngay", **chung)
khop = ham_that(CH, "_khop_phieu_da_duyet", **chung)
ghi_luong = ham_that(CH, "_ghi_luong_khoan", _thay_ngay=ham_that(CH, "_thay_ngay", **chung),
                     _gio_cua=ham_that(CH, "_gio_cua", **chung),
                     _phieu_luong_thang=ham_that(CH, "_phieu_luong_thang", **chung),
                     _khop_phieu_da_duyet=khop, **chung)

hong = 0


def kiem(ten, dk, ct=""):
    global hong
    if not dk:
        hong += 1
    print(f"  {'ok  ' if dk else 'HỎNG'} {ten}{(' — ' + str(ct)) if ct and not dk else ''}")


def thu(fn):
    try:
        fn()
        return None
    except Loi as e:
        return str(e)


T2, N10 = date(2026, 11, 2), date(2026, 11, 10)


def d(nv, sp, sl, gia=1000, cl=None, **k):
    return D(dict(idx=1, nhan_vien=nv, san_pham=sp, cach_lam=cl, so_hop=sl, don_gia=gia, cong_nhat=0, khoan_chung=0), **k)


def an(nv, an_ca=0, an_dem=0, gio=0, gia=33000):
    return D(nhan_vien=nv, an_ca=an_ca, an_dem=an_dem, so_gio=gio, don_gia_gio=gia if gio else 0, so_gio_2=0, don_gia_gio_2=0)


def bang(dong, an_ca=()):
    return D(dong=list(dong), an_ca=list(an_ca))


def goc(nv1=100):
    """Bảng ghi hộp 02/11: NV1 SEN (không cách làm); NV2 SEN · Máy 50 + làm 2 giờ + ăn ca; NV3 chỉ ăn ca."""
    return bang([d("NV1", "SEN", nv1), d("NV2", "SEN", 50, cl="Máy")],
                [an("NV1", an_ca=1), an("NV2", an_ca=1, gio=2), an("NV3", an_ca=1)])


def dung(duyet=("NV2", "NV3")):
    """Ghi ngày 02/11 lần đầu (cả ba là nháp) rồi DUYỆT phiếu của những người trong `duyet`."""
    PHIEU.clear()
    ghi_luong(D(ngay=T2), goc())
    for nv in duyet:
        PHIEU[f"PL-{nv}-11"].docstatus = 1
    DEM["luu"].clear()
    DEM["nap"].clear()
    return copy.deepcopy(PHIEU)


def ngay(ten, ng=T2):
    p = PHIEU[ten]
    return (sorted((r.san_pham, r.cach_lam, r.so_luong, r.don_gia) for r in p.chi_tiet if r.ngay == ng and not r.get("theo_gio")),
            sorted((r.so_gio, r.don_gia) for r in p.chi_tiet if r.ngay == ng and r.get("theo_gio")),
            [(r.an_ca, r.an_dem) for r in p.dong if r.ngay == ng])


def y_nguyen(truoc, *ten):
    return all(PHIEU[t].__dict__ == truoc[t].__dict__ for t in ten)


# ═══ 1. Ngày không đổi → bỏ qua phiếu đã duyệt ═══════════════════════════
print("-- người khác phiếu đã duyệt, ngày của họ KHÔNG đổi: sửa được người còn nháp --")
truoc = dung()
kiem("dựng: ba phiếu, NV2 có hộp Máy + 2 giờ + ăn ca, NV3 chỉ ăn ca",
     ngay("PL-NV2-11") == ([("SEN", "Máy", 50, 1000.0)], [(2.0, 33000.0)], [(1, 0)])
     and ngay("PL-NV3-11") == ([], [], [(1, 0)]), str(ngay("PL-NV2-11")))
ds = ghi_luong(D(ngay=T2), goc(nv1=120))
kiem("sửa số lượng của NV1 (nháp) → lưu được, phiếu NV1 ra 120",
     ngay("PL-NV1-11")[0] == [("SEN", None, 120, 1000.0)] and DEM["luu"] == ["PL-NV1-11"], str(DEM["luu"]))
kiem("… phiếu ĐÃ DUYỆT của NV2 / NV3 không bị lưu, không đổi một chữ", y_nguyen(truoc, "PL-NV2-11", "PL-NV3-11"))
kiem("… không sinh phiếu nháp thứ hai cho người đã có phiếu duyệt", sorted(PHIEU) == ["PL-NV1-11", "PL-NV2-11", "PL-NV3-11"])
kiem("… danh sách của ngày VẪN đủ ba người, đúng tên phiếu (người được bỏ qua không bị coi là đã rời ngày)",
     sorted((g["employee"], g["phieu"], g["ngay"]) for g in ds)
     == [("NV1", "PL-NV1-11", "2026-11-02"), ("NV2", "PL-NV2-11", "2026-11-02"), ("NV3", "PL-NV3-11", "2026-11-02")], str(ds))

truoc = dung()
b = bang([d("NV2", "SEN", 20, cl="Máy"), d("NV1", "SEN", 100), d("NV2", "SEN", 30, cl="Máy")],
         [an("NV3", an_ca=1), an("NV2", an_ca=1, gio=2), an("NV1", an_ca=1)])
kiem("bảng tách dòng (30 + 20 = 50) và đổi thứ tự dòng: vẫn là CÙNG nội dung → không chặn",
     thu(lambda: ghi_luong(D(ngay=T2), b)) is None and y_nguyen(truoc, "PL-NV2-11", "PL-NV3-11"))

truoc = dung(duyet=("NV1", "NV2", "NV3"))
kiem("cả ba đã duyệt, lưu lại bảng y nguyên (vd chỉ sửa ghi chú): không chặn, không lưu phiếu nào",
     thu(lambda: ghi_luong(D(ngay=T2), goc())) is None and DEM["luu"] == [] and y_nguyen(truoc, *PHIEU))

# ═══ 2. Ngày có đổi → dừng, nêu chỗ khác ═════════════════════════════════
print("\n-- phiếu đã duyệt mà ngày trên bảng KHÁC: dừng, nêu đúng chỗ khác --")


def chan(ten, b, *chua, ngay_ghi=T2):
    truoc = dung()
    loi = thu(lambda: ghi_luong(D(ngay=ngay_ghi), b)) or ""
    kiem(ten, all(x in loi for x in chua) and "ĐÃ DUYỆT" in loi and y_nguyen(truoc, "PL-NV2-11", "PL-NV3-11"), loi)
    return loi


loi = chan("đổi SỐ LƯỢNG của người đã duyệt (50 → 60)",
           bang([d("NV1", "SEN", 100), d("NV2", "SEN", 60, cl="Máy")], goc().an_ca),
           "SEN · Máy: 50 × 1.000 đ → 60 × 1.000 đ")
kiem("… lời báo: tên phiếu, tên người, tháng, NGÀY, chỉ chỗ huỷ duyệt + lưu lại bảng",
     all(x in loi for x in ("PL-NV2-11", "Trần Thị Hai", "tháng 11/2026", "ngày 02/11",
                            "app Nhân sự → Bảng lương tháng → ↩ Huỷ duyệt", "lưu lại bảng ghi hộp")), loi)
chan("đổi ĐƠN GIÁ (bảng đơn giá vừa đổi nên bảng ghi hộp tra ra giá mới: 1.000 → 1.200)",
     bang([d("NV1", "SEN", 100), d("NV2", "SEN", 50, gia=1200, cl="Máy")], goc().an_ca),
     "SEN · Máy: 50 × 1.000 đ → 50 × 1.200 đ")
chan("đổi CÁCH LÀM (Máy → Tay): dòng cũ mất, dòng mới thêm",
     bang([d("NV1", "SEN", 100), d("NV2", "SEN", 50, cl="Tay")], goc().an_ca),
     "SEN · Máy: 50 × 1.000 đ → không có", "SEN · Tay: không có → 50 × 1.000 đ")
chan("thêm một MÃ cho người đã duyệt",
     bang([d("NV1", "SEN", 100), d("NV2", "SEN", 50, cl="Máy"), d("NV2", "LA", 5, gia=500)], goc().an_ca),
     "LA: không có → 5 × 500 đ")
chan("bỏ hộp của người đã duyệt (còn giờ + ăn ca nên vẫn có mặt trong ngày)",
     bang([d("NV1", "SEN", 100)], goc().an_ca), "SEN · Máy: 50 × 1.000 đ → không có")
chan("đổi SỐ GIỜ làm theo giờ (2 → 2,5)",
     bang(goc().dong, [an("NV1", an_ca=1), an("NV2", an_ca=1, gio=2.5), an("NV3", an_ca=1)]),
     "làm theo giờ: 2 giờ × 33.000 đ → 2,5 giờ × 33.000 đ")
chan("bỏ làm theo giờ",
     bang(goc().dong, [an("NV1", an_ca=1), an("NV2", an_ca=1), an("NV3", an_ca=1)]),
     "làm theo giờ: 2 giờ × 33.000 đ → không có")
chan("đổi ĂN CA của người đã duyệt (1 → 0, vẫn còn hộp)",
     bang(goc().dong, [an("NV1", an_ca=1), an("NV2", an_ca=0, gio=2), an("NV3", an_ca=1)]), "ăn ca: 1 → 0")
chan("thêm ĂN ĐÊM cho người chỉ ăn ca",
     bang(goc().dong, [an("NV1", an_ca=1), an("NV2", an_ca=1, gio=2), an("NV3", an_ca=1, an_dem=1)]),
     "PL-NV3-11", "ăn đêm: 0 → 1")
chan("người đã duyệt xuất hiện ở một NGÀY MỚI chưa có trên phiếu",
     bang([d("NV2", "SEN", 10, cl="Máy")]), "ngày 10/11", "SEN · Máy: không có → 10 × 1.000 đ", ngay_ghi=N10)

truoc = dung()
loi = thu(lambda: ghi_luong(D(ngay=T2), bang(
    [d("NV1", "SEN", 100), d("NV2", "SEN", 51, cl="Máy"), d("NV2", "A", 1), d("NV2", "B", 1), d("NV2", "C", 1),
     d("NV2", "E", 1)], goc().an_ca))) or ""
kiem("khác nhiều chỗ: nêu 4 chỗ đầu rồi đếm phần còn lại (lời báo không dài vô hạn)",
     loi.count(" → ") >= 5 and "… (còn 1 chỗ)" in loi, loi)

# ═══ 3. Dòng nhập tay / lệch trên phiếu đã duyệt ═════════════════════════
print("\n-- phiếu đã duyệt có thứ mà bảng ghi hộp không có --")
dung()
PHIEU["PL-NV2-11"].chi_tiet.append(D(ngay=T2, san_pham="SEN", cach_lam="Máy", so_luong=50, don_gia=900.0))
loi = thu(lambda: ghi_luong(D(ngay=T2), bang([d("NV1", "SEN", 100), d("NV2", "SEN", 100, cl="Máy")], goc().an_ca))) or ""
kiem("phiếu có HAI dòng cùng mã + cách làm (một dòng nhập tay, giá khác): bảng gộp 100 hộp không được coi là khớp",
     "ĐÃ DUYỆT" in loi and "SEN · Máy" in loi, loi)
dung()
PHIEU["PL-NV2-11"].chi_tiet.append(D(ngay=T2, san_pham="QUA", cach_lam=None, so_luong=3, don_gia=2000.0))
loi = thu(lambda: ghi_luong(D(ngay=T2), goc())) or ""
kiem("phiếu có dòng nhập tay mà bảng không có (lưu lại sẽ xoá dòng đó) → dừng, nêu dòng",
     "QUA: 3 × 2.000 đ → không có" in loi, loi)
dung()
PHIEU["PL-NV2-11"].chi_tiet.append(D(ngay=T2, san_pham="SEN", cach_lam="Máy", so_luong=50, don_gia=1000.0))
loi = thu(lambda: ghi_luong(D(ngay=T2), goc())) or ""
kiem("phiếu có dòng nhập tay TRÙNG HỆT dòng của bảng (50 + 50 trên phiếu, bảng chỉ 50): không được coi là khớp",
     "ĐÃ DUYỆT" in loi and "SEN · Máy" in loi and "50 × 1.000 đ → không có" in loi, loi)
truoc = dung()
PHIEU["PL-NV2-11"].chi_tiet.append(D(ngay=N10, san_pham="QUA", cach_lam=None, so_luong=3, don_gia=2000.0))
PHIEU["PL-NV2-11"].dong.insert(0, D(ngay=N10, an_ca=0, an_dem=1))      # ngày khác, ăn khác — đứng TRƯỚC ngày 02/11
kiem("dòng nhập tay / dòng ăn ở NGÀY KHÁC trên phiếu đã duyệt không liên quan: lưu ngày 02/11 vẫn qua",
     thu(lambda: ghi_luong(D(ngay=T2), goc(nv1=110))) is None and ngay("PL-NV1-11")[0] == [("SEN", None, 110, 1000.0)])
dung()
PHIEU["PL-NV2-11"].chi_tiet[0].don_gia = 1000.0000000001
kiem("lệch do sai số dấu phẩy động trên phiếu không tính là khác", thu(lambda: ghi_luong(D(ngay=T2), goc())) is None)

# ═══ 4. Chỉ phiếu ĐÃ DUYỆT của ĐÚNG người + tháng + năm ══════════════════
print("\n-- chỉ xét phiếu đã duyệt của đúng người, đúng tháng --")
dung(duyet=())
PHIEU["PL-NV2-10"] = Phieu(name="PL-NV2-10", employee="NV2", thang=10, docstatus=1)
PHIEU["PL-NV2-11-2025"] = Phieu(name="PL-NV2-11-2025", employee="NV2", nam=2025, docstatus=1)
DEM["luu"].clear()
b = bang([d("NV1", "SEN", 100), d("NV2", "SEN", 70, cl="Máy")], goc().an_ca)
kiem("phiếu đã duyệt của THÁNG KHÁC / NĂM KHÁC không chặn: ghi vào phiếu nháp tháng này như thường",
     thu(lambda: ghi_luong(D(ngay=T2), b)) is None and ngay("PL-NV2-11")[0] == [("SEN", "Máy", 70, 1000.0)]
     and "PL-NV2-11" in DEM["luu"], str(DEM["luu"]))

dung(duyet=("NV2",))
PHIEU["PL-NV2-11"].docstatus = 2                    # đã HUỶ DUYỆT ĐỂ SỬA (app ns): phiếu cũ huỷ + bản nháp -1
ban = copy.deepcopy(PHIEU["PL-NV2-11"])
ban.name, ban.docstatus = "PL-NV2-11-1", 0
PHIEU[ban.name] = ban
truoc = copy.deepcopy(PHIEU)
ds = ghi_luong(D(ngay=T2), b)
kiem("phiếu đã HUỶ (huỷ duyệt để sửa) không chặn: số mới vào bản nháp -1, phiếu đã huỷ y nguyên",
     ngay("PL-NV2-11-1")[0] == [("SEN", "Máy", 70, 1000.0)] and y_nguyen(truoc, "PL-NV2-11")
     and ("NV2", "PL-NV2-11-1") in [(g["employee"], g["phieu"]) for g in ds], str(ds))

dung(duyet=("NV2",))
kiem("chỉ NV1 đổi nhưng NV1 cũng ĐÃ DUYỆT → chặn ở đúng phiếu của NV1 (người đổi), không phải NV2",
     (lambda l: "PL-NV1-11" in l and "PL-NV2-11" not in l)(
         (PHIEU["PL-NV1-11"].__setattr__("docstatus", 1), thu(lambda: ghi_luong(D(ngay=T2), goc(nv1=130))) or "")[1]))

# ═══ 5. Hàm so riêng ═════════════════════════════════════════════════════
print("\n-- hàm so: không có phiếu đã duyệt / khớp / khác --")
dung(duyet=("NV2",))
kiem("người chưa có phiếu đã duyệt → None (đi lối thường)", khop("NV1", T2, [("SEN", None, 100, 1000)], 1, 0) is None
     and khop("NV9", T2, [], 0, 0) is None)
kiem("khớp → trả TÊN phiếu đã duyệt", khop("NV2", T2, [("SEN", "Máy", 50, 1000)], 1, 0, [(2, 33000)]) == "PL-NV2-11")
kiem("hai dòng cùng mã + cách làm đưa vào (30 + 20) được gộp trước khi so — khớp dòng 50 trên phiếu",
     khop("NV2", T2, [("SEN", "Máy", 30, 1000), ("SEN", "Máy", 20, 1000)], 1, 0, [(2, 33000)]) == "PL-NV2-11")
kiem("dòng 0 hộp trên bảng không tính là một mã (đúng như lúc ghi: _thay_ngay bỏ dòng 0)",
     khop("NV2", T2, [("SEN", "Máy", 50, 1000), ("LA", None, 0, 500)], 1, 0, [(2, 33000), (0, 30000)]) == "PL-NV2-11")
src = open(CH, encoding="utf-8").read()
seg = src[src.index("def _ghi_luong_khoan"):src.index("def _ngay_se_ghi")]
kiem("_ghi_luong_khoan: xét phiếu đã duyệt TRƯỚC khi tìm / tạo phiếu nháp cho người đó",
     seg.index("_khop_phieu_da_duyet(") < seg.index("_phieu_luong_thang(nv, ngay)"))

print()
print("LUONGDUYET-HỎNG ({})".format(hong) if hong else "LUONGDUYET-OK")
sys.exit(1 if hong else 0)
