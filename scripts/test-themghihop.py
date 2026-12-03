"""D248 — thêm công nhật vào bảng ghi hộp công khoán: Đào Quang Thông (HR-EMP-00078).

Vì sao phải có bài này: danh sách công nhân của màn Ghi hộp là danh sách TRẢ LƯƠNG khoán. Thêm một người ngoài nhóm
công khoán vào đó hỏng im lặng theo mấy hướng:
  · có ở màn Ghi hộp mà bảng mã quét / in thẻ QR không có — quét thẻ của họ không ra ai;
  · điều kiện "hoặc" viết thành "và" — thêm một người là cả nhóm công khoán biến khỏi màn Ghi hộp;
  · người đã nghỉ / người đang bị ẩn (D235) hiện lại vì nằm ở bảng thêm;
  · họ có HAI phiếu lương một tháng (công nhật + khoán) — bảo hiểm trên hồ sơ bị trừ hai lần;
  · patch thêm nhầm người trên site mà mã HR-EMP-00078 mang tên khác, thêm trùng khi migrate lại, làm chết migrate.

Nạp sx/api/portal.py, sx/api/the.py, sx/config/roles.py, controller SX Phieu Luong, patch d248 và dat_ten_hien_thi
(sx/utils.py) THẬT; frappe giả.
Chạy: python3 scripts/test-themghihop.py   (verify.sh gọi sẵn)
"""

import ast
import contextlib
import importlib.util
import io
import json
import os
import sys
import types
import unicodedata
from datetime import date

os.chdir(os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))


class Loi(Exception):
    pass


class D(dict):
    __getattr__ = dict.get

    def __setattr__(self, k, v):
        self[k] = v


HOM_NAY = date(2026, 12, 3)
VAI = {"SX Vao Hop"}
CO_O = {"them_ghi_hop": True, "an_ghi_hop": True}      # SX Settings đã migrate (có hai bảng)?
F_BH = "custom_bảo_hiểm"


def nv(ma, ten, so=None, loai="Công khoán", trang="Active", bh=0):
    return D(name=ma, employee_name=ten, employee_number=so, employment_type=loai, status=trang, **{F_BH: bh})


DB = {}


def dat_du_lieu(nhan_vien, loai_hd=("Công khoán", "Công nhật")):
    DB.clear()
    DB["Employee"] = list(nhan_vien)
    DB["Employment Type"] = [D(name=x) for x in loai_hd]


def _khop1(x, v):
    if isinstance(v, (tuple, list)):
        op, val = v
        return {"in": x in val, "not in": x not in val}[op]
    return x == v


def _khop(r, loc):
    return all(_khop1(r.get(k), v) for k, v in (loc or {}).items())


TRUY = []


def get_all(dt, filters=None, fields=None, order_by=None, pluck=None, or_filters=None, **k):
    """Như Frappe: mọi điều kiện `filters` (VÀ) và — nếu có — ít nhất MỘT điều kiện `or_filters` (HOẶC)."""
    TRUY.append((dt, filters, or_filters))
    ds = [r for r in DB.get(dt, []) if _khop(r, filters)
          and (not or_filters or any(_khop1(r.get(a), b) for a, b in or_filters.items()))]
    if order_by == "employee_name":
        ds.sort(key=lambda r: r.get("employee_name") or "")
    if pluck:
        return [r.get(pluck) for r in ds]
    return [D({f: r.get(f) for f in fields}) if fields else D(r) for r in ds]


class Settings(D):
    """SX Settings (Single) giả: get_settings đọc bản này; get_doc + save ghi lại (đếm số lần lưu)."""

    def append(self, k, v):
        r = D(v)
        self.setdefault(k, []).append(r)
        return r

    def save(self):
        if LUU_HONG["v"]:
            raise Loi("Ô \"Ngày tính như Chủ nhật\": 24/111 không phải ngày có thật.")
        LUU.append(json.loads(json.dumps({k: v for k, v in self.items() if k != "flags"}, default=str)))
        return self


SET = Settings()
LUU = []
LUU_HONG = {"v": False}


def dat_settings(them=None, an=None, migrate=True, nhom=("Employment Type", "Công khoán")):
    SET.clear()
    SET.update(nguon_cong_khoan=nhom[0], gia_tri_cong_khoan=nhom[1], flags=D())
    CO_O["them_ghi_hop"] = migrate
    if migrate:
        SET["them_ghi_hop"] = [D(employee=e, ten_nhan_vien=t) for e, t in (them or [])]
    SET["an_ghi_hop"] = [D(employee=e, ten_nhan_vien=t) for e, t in (an or [])]
    LUU.clear()
    LUU_HONG["v"] = False


GOI_HO_SO = []


def _get_value(dt, ten, fld=None, **k):
    if dt == "Employee":
        GOI_HO_SO.append((ten, fld))
        r = next((e for e in DB.get("Employee", []) if e["name"] == ten), None)
        return r.get(fld) if r else None
    return None


frappe = types.ModuleType("frappe")
frappe.throw = lambda m, e=None, title=None: (_ for _ in ()).throw((e or Loi)(str(m)))
frappe.whitelist = lambda *a, **k: (lambda f: f)
frappe.PermissionError = type("PermissionError", (Loi,), {})
frappe.session = types.SimpleNamespace(user="qc@x")
frappe.get_roles = lambda u=None: list(VAI)
frappe.get_all = get_all
frappe.get_doc = lambda dt, n=None: SET if dt == "SX Settings" else None
frappe.get_meta = lambda dt: types.SimpleNamespace(has_field=lambda f: (
    CO_O[f] if dt == "SX Settings" and f in CO_O else dt == "Employee" and f in ("employee_number", F_BH)))
frappe.db = types.SimpleNamespace(exists=lambda dt, n=None, *a, **k: dt == "DocType", get_value=_get_value)
XOA_CACHE = []
frappe.clear_document_cache = lambda *a: XOA_CACHE.append(a)
frappe.__dict__["_"] = lambda s: s
fu = types.ModuleType("frappe.utils")
fu.cint = lambda v: int(float(v or 0))
fu.flt = lambda v, p=None: float(v or 0)
fu.getdate = lambda x=None: x if isinstance(x, date) else (HOM_NAY if x is None else date.fromisoformat(str(x)[:10]))
fu.nowdate = lambda: str(HOM_NAY)
fu.add_days = lambda d, n: d
fu.formatdate = lambda d: str(d)
frappe.utils = fu
sys.modules["frappe"] = frappe
sys.modules["frappe.utils"] = fu
mm, md = types.ModuleType("frappe.model"), types.ModuleType("frappe.model.document")
md.Document = object
sys.modules["frappe.model"], sys.modules["frappe.model.document"] = mm, md
for g in ("sx", "sx.api", "sx.config", "sx.sx", "sx.sx.doctype", "sx.sx.doctype.sx_bang_vao_hop",
          "sx.sx.doctype.sx_phieu_luong", "sx.patches"):
    m = types.ModuleType(g)
    m.__path__ = []
    sys.modules[g] = m
bvh = types.ModuleType("sx.sx.doctype.sx_bang_vao_hop.sx_bang_vao_hop")
bvh.CONG_NHAT, bvh.KHOAN_CHUNG = "CONG_NHAT", "KHOAN_CHUNG"
sys.modules[bvh.__name__] = bvh


def ham_that(tep, ten, **g):
    """ĐÚNG mã một hàm trong tệp nguồn — test chạy mã thật."""
    goc = open(tep, encoding="utf-8").read()
    fn = next(n for n in ast.parse(goc).body if isinstance(n, ast.FunctionDef) and n.name == ten)
    ns = dict(g)
    exec(compile(ast.Module([fn], []), tep, "exec"), ns)
    return ns[ten]


ut = types.ModuleType("sx.utils")
for ten in ("bang_don_gia", "don_gia_ap_dung", "get_bom_active", "get_dau_items", "nap_bom", "ton_bin"):
    setattr(ut, ten, lambda *a, **k: None)
ut.items_tp = lambda *a, **k: []
ut.get_settings = lambda: SET
ut.dat_ten_hien_thi = ham_that("sx/utils.py", "dat_ten_hien_thi")
ut.don_gia_gio = lambda: 33000.0
ut.don_gia_gio_2 = lambda: 30000.0
sys.modules["sx.utils"] = ut


def nap(ten, p):
    sp = importlib.util.spec_from_file_location(ten, p)
    mo = importlib.util.module_from_spec(sp)
    sys.modules[ten] = mo
    sp.loader.exec_module(mo)
    return mo


R = nap("sx.config.roles", "sx/config/roles.py")
PT = nap("sx.api.portal", "sx/api/portal.py")
THE = nap("sx.api.the", "sx/api/the.py")
PL = nap("sx.sx.doctype.sx_phieu_luong.sx_phieu_luong", "sx/sx/doctype/sx_phieu_luong/sx_phieu_luong.py")
PA = nap("sx.patches.d248_cong_nhat_ghi_hop", "sx/patches/d248_cong_nhat_ghi_hop.py")

hong = 0


def kiem(ten, dk, ct=""):
    global hong
    if not dk:
        hong += 1
    print(f"  {'ok  ' if dk else 'HỎNG'} {ten}{(' — ' + str(ct)) if ct and not dk else ''}")


THONG = ("HR-EMP-00078", "Đào Quang Thông")
XUONG = [nv("HR-01", "Nguyễn Văn An", "101"), nv("HR-02", "Trần Thị Hà", "102"), nv("HR-03", "Lê Văn Lập", "103"),
         nv("HR-06", "Vũ Văn Bình", "106", loai="Hành chính"), nv("HR-07", "Hoàng Văn Cường", "107", trang="Left"),
         nv("HR-08", "Lý Thị Hà", "108", loai="Công nhật"), nv("HR-09", "Phan Văn Khoa", "109", loai="Công nhật",
                                                             trang="Left"),
         nv(THONG[0], THONG[1], "178", loai="Công nhật", bh=525000)]
KHOAN = {"HR-01": "An", "HR-02": "Hà", "HR-03": "Lập"}


def ten_ngan(ds):
    return {e["name"]: e["ten_hien_thi"] for e in ds}


def truy_nv():
    return next(t for t in reversed(TRUY) if t[0] == "Employee")


print("-- danh sách công nhân của bảng ghi hộp --")
dat_du_lieu(XUONG)
dat_settings()
TRUY.clear()
ds, cb = PT._nhan_vien_vao_hop()
kiem("chưa thêm ai: chỉ công khoán Active — công nhật / hành chính / đã nghỉ không có", ten_ngan(ds) == KHOAN
     and cb is None, ten_ngan(ds))
kiem("… truy vấn Employee y như trước D248 (lọc nhóm trong filters, không có or_filters)",
     truy_nv()[1] == {"status": "Active", "employment_type": "Công khoán"} and truy_nv()[2] is None, truy_nv())

dat_settings(them=[THONG])
TRUY.clear()
ds, cb = PT._nhan_vien_vao_hop()
kiem("thêm Đào Quang Thông (công nhật) → có anh Thông, công khoán còn đủ",
     ten_ngan(ds) == dict(KHOAN, **{THONG[0]: "Thông"}) and cb is None, ten_ngan(ds))
kiem("… MỘT truy vấn Employee: Active VÀ (nhóm công khoán HOẶC mã được thêm)",
     [t for t in TRUY if t[0] == "Employee"] == [("Employee", {"status": "Active"},
                                                  {"employment_type": "Công khoán", "name": ("in", [THONG[0]])})],
     TRUY)
kiem("… xếp tên chung một thứ tự với công khoán (không dồn người thêm xuống cuối)",
     [e["employee_name"] for e in ds] == sorted(e["employee_name"] for e in ds), [e["employee_name"] for e in ds])
kiem("… đủ ô như công khoán: mã, họ tên, mã chấm công",
     next(e for e in ds if e["name"] == THONG[0])["employee_number"] == "178")

dat_settings(them=[THONG, ("HR-08", "Lý Thị Hà")])
kiem("thêm người trùng tên với công khoán → tên ngắn tính trên danh sách chung (\"Hà Trần\" / \"Hà Lý\")",
     (t := ten_ngan(PT._nhan_vien_vao_hop()[0])).get("HR-02") == "Hà Trần" and t.get("HR-08") == "Hà Lý", t)
dat_settings(them=[THONG, ("HR-09", "Phan Văn Khoa")])
kiem("người ở bảng thêm đã nghỉ việc → không hiện", ten_ngan(PT._nhan_vien_vao_hop()[0])
     == dict(KHOAN, **{THONG[0]: "Thông"}))
dat_settings(them=[THONG, ("HR-01", "Nguyễn Văn An")])
kiem("thêm người vốn đã là công khoán → một dòng, không trùng",
     sorted(e["name"] for e in PT._nhan_vien_vao_hop()[0]) == ["HR-01", "HR-02", "HR-03", THONG[0]])
dat_settings(them=[THONG, (None, None), ("", "")])
try:
    con = ten_ngan(PT._nhan_vien_vao_hop()[0])
except TypeError as ex:                 # sorted([None, "HR-…"]) — gãy cả màn Ghi hộp
    con = f"lỗi: {ex}"
kiem("dòng trống ở bảng thêm (chưa chọn người) không làm gãy, không thêm ai khác",
     con == dict(KHOAN, **{THONG[0]: "Thông"}), con)
dat_settings(migrate=False)
kiem("site CHƯA migrate (chưa có bảng thêm) → như cũ, không lỗi", ten_ngan(PT._nhan_vien_vao_hop()[0]) == KHOAN)

print("\n-- cùng với bảng ẩn (D235) --")
dat_settings(them=[THONG], an=[("HR-02", "Trần Thị Hà")])
kiem("ẩn Hà (công khoán) + thêm Thông (công nhật) → An, Lập, Thông",
     ten_ngan(PT._nhan_vien_vao_hop()[0]) == {"HR-01": "An", "HR-03": "Lập", THONG[0]: "Thông"})
dat_settings(them=[THONG], an=[THONG])
TRUY.clear()
kiem("một người ở CẢ hai bảng → ẩn thắng (không hiện)", ten_ngan(PT._nhan_vien_vao_hop()[0]) == KHOAN)
kiem("… và truy vấn trở lại như chưa thêm ai (không để 'name in []')",
     truy_nv()[1] == {"status": "Active", "employment_type": "Công khoán", "name": ("not in", [THONG[0]])}
     and truy_nv()[2] is None, truy_nv())
kiem("lệnh an_ghi_hop dò tên (ca_nguoi_an=True) thấy cả người được thêm",
     THONG[0] in ten_ngan(PT._nhan_vien_vao_hop(ca_nguoi_an=True)[0]))

print("\n-- chưa cấu hình nhóm công khoán --")
dat_settings(them=[THONG], nhom=("", ""))
TRUY.clear()
ds, cb = PT._nhan_vien_vao_hop()
kiem("SX Settings để trống → tự dò Employment Type có chữ 'khoán', vẫn cộng người được thêm",
     ten_ngan(ds) == dict(KHOAN, **{THONG[0]: "Thông"}) and cb is None, ten_ngan(ds))
dat_du_lieu(XUONG, loai_hd=("Chính thức",))
dat_settings(them=[THONG], nhom=("", ""))
TRUY.clear()
ds, cb = PT._nhan_vien_vao_hop()
kiem("dò không ra nhóm → mọi nhân viên Active + cảnh báo; không lọc theo bảng thêm (không mất ai)",
     len(ds) == 6 and "Chưa xác định được nhóm công khoán" in (cb or "") and truy_nv()[1] == {"status": "Active"}
     and truy_nv()[2] is None, (len(ds), cb, truy_nv()))
dat_du_lieu(XUONG)

print("\n-- một chỗ lọc cho cả mã quét và in thẻ QR --")
dat_settings(them=[THONG])
PT._danh_muc_khoan = lambda ngay: []
PT._sp_gan_day = lambda: []
dm = PT._danh_muc({"vaohop", "quet"}, "2026-12-03", set(VAI), False)
kiem("màn Ghi hộp (boot): có anh Thông", THONG[0] in [e["name"] for e in dm["nhan_vien"]]
     and len(dm["nhan_vien"]) == 4, [e["name"] for e in dm["nhan_vien"]])
kiem("bảng mã quét: quét thẻ anh Thông (178 / HR-EMP-00078) ra đúng người; công nhật khác vẫn không quét được",
     dm["ma_quet"]["nv"].get("178") == THONG[0] and dm["ma_quet"]["nv"].get(THONG[0]) == THONG[0]
     and not ({"108", "HR-08", "106", "HR-06"} & set(dm["ma_quet"]["nv"])), dm["ma_quet"]["nv"])
the = THE.danh_sach_the()
kiem("in thẻ QR: có thẻ Đào Quang Thông, mã 178", {"ten": THONG[1], "ma": "178"} in the and len(the) == 4, the)

print("\n-- phiếu lương khoán của công nhật được thêm: không trừ bảo hiểm lần hai --")


class Phieu(PL.SXPhieuLuong):
    """SX Phieu Luong giả: dòng con là D; save() chạy validate THẬT."""

    def __init__(self, **kw):
        self.__dict__.update(dict(name=None, employee=THONG[0], ten_nhan_vien=None, thang=12, nam=2026, docstatus=0,
                                  ngay_san_xuat=0, ho_tro=0, bao_hiem=None, tinh_thuong_tham_nien=0, chi_tiet=[],
                                  dong=[], phat=[], flags=D()))
        self.__dict__.update(kw)

    def get(self, k, d=None):
        return self.__dict__.get(k, d)

    def append(self, f, v):
        r = D(v)
        getattr(self, f).append(r)
        return r

    def save(self):
        self.validate()
        return self


T3 = date(2026, 12, 3)


def phieu(**kw):
    """Một ngày thường làm khoán: 100 hộp × 2.500 = 250.000; phạt 30.000."""
    return Phieu(chi_tiet=[D(ngay=T3, san_pham="SEN", cach_lam=None, so_luong=100, don_gia=2500, theo_gio=0, so_gio=0)],
                 dong=[D(ngay=T3, an_ca=0, an_dem=0)], phat=[D(ly_do="Hộp móp", so_luong=3, gia_tien=10000)], **kw)


dat_settings()
p = phieu().save()
kiem("đối chứng — CHƯA ở bảng thêm: phiếu lấy bảo hiểm hồ sơ 525.000 (D244)",
     (p.bao_hiem, p.luong_san_pham, p.luong_thuc_nhan) == (525000, 250000, 250000 - 30000 - 525000),
     (p.bao_hiem, p.luong_san_pham, p.luong_thuc_nhan))
dat_settings(them=[THONG])
GOI_HO_SO.clear()
p = phieu().save()
kiem("ở bảng thêm: bảo hiểm 0 — thực nhận = lương SP − phạt (bảo hiểm trừ ở phiếu công nhật)",
     (p.bao_hiem, p.tong_khau_tru, p.luong_thuc_nhan) == (0, 30000, 220000),
     (p.bao_hiem, p.tong_khau_tru, p.luong_thuc_nhan))
kiem("… lương sản phẩm tính như mọi công khoán (100 × 2.500)", (p.luong_san_pham, p.tong_tien) == (250000, 250000))
kiem("… không đọc mức bảo hiểm trên hồ sơ", not [g for g in GOI_HO_SO if g[1] == F_BH], GOI_HO_SO)
p = phieu(bao_hiem=525000).save()
kiem("phiếu nháp lập TRƯỚC khi thêm (đang trừ 525.000) → lần tính sau về 0", p.bao_hiem == 0
     and p.luong_thuc_nhan == 220000, (p.bao_hiem, p.luong_thuc_nhan))
p = phieu(bao_hiem=200000, bao_hiem_tay=1).save()
kiem("tích \"Nhập tay bảo hiểm\" → giữ đúng số gõ (bộ phận lương quyết trừ ở phiếu này)",
     (p.bao_hiem, p.luong_thuc_nhan) == (200000, 250000 - 30000 - 200000), (p.bao_hiem, p.luong_thuc_nhan))
DB["Employee"].append(nv("HR-02B", "Công Khoán Thường", bh=400000))
p = phieu(employee="HR-02B").save()
kiem("công khoán thường (không ở bảng thêm) vẫn trừ theo hồ sơ như D244", p.bao_hiem == 400000, p.bao_hiem)
dat_settings()
p = phieu(bao_hiem=0).save()
kiem("gỡ khỏi bảng thêm → lần tính sau lấy lại mức hồ sơ", p.bao_hiem == 525000, p.bao_hiem)
dat_settings(migrate=False)
kiem("site chưa migrate (chưa có bảng thêm) → phiếu tính như trước, không lỗi", phieu().save().bao_hiem == 525000)
dat_du_lieu(XUONG)

print("\n-- patch d248: ghi Đào Quang Thông vào SX Settings --")


def chay_patch():
    ra = io.StringIO()
    with contextlib.redirect_stdout(ra):
        PA.execute()
    return ra.getvalue()


dat_settings()
o = chay_patch()
kiem("ghi MỘT dòng (mã + họ tên trên hồ sơ), lưu SX Settings một lần", len(LUU) == 1
     and [(r["employee"], r["ten_nhan_vien"]) for r in LUU[0]["them_ghi_hop"]] == [THONG] and "đã thêm" in o, (LUU, o))
kiem("… lưu qua save() của doc (có lịch sử phiên bản), bỏ qua quyền vì là patch",
     SET["flags"].get("ignore_permissions") is True)
kiem("… sau patch màn Ghi hộp có anh Thông", THONG[0] in ten_ngan(PT._nhan_vien_vao_hop()[0]))
o = chay_patch()
kiem("chạy lại (migrate lần nữa) → không thêm dòng trùng, không lưu nữa", len(LUU) == 1
     and len(SET["them_ghi_hop"]) == 1, (LUU, o))
dat_settings(them=[("HR-08", "Lý Thị Hà")])
chay_patch()
kiem("bảng đã có người khác → giữ nguyên, thêm anh Thông bên cạnh",
     [r["employee"] for r in SET["them_ghi_hop"]] == ["HR-08", THONG[0]], SET["them_ghi_hop"])

dat_du_lieu([e for e in XUONG if e["name"] != THONG[0]])
dat_settings()
o = chay_patch()
kiem("site không có nhân viên HR-EMP-00078 → không ghi, in lý do", LUU == [] and SET["them_ghi_hop"] == []
     and "không có nhân viên" in o, o)
dat_du_lieu([nv(THONG[0], "Nguyễn Văn Khác", "178", loai="Công nhật")])
dat_settings()
o = chay_patch()
kiem("mã đó trên site mang TÊN KHÁC → KHÔNG thêm (không đưa nhầm người vào bảng trả lương khoán)",
     LUU == [] and SET["them_ghi_hop"] == [] and "KHÔNG thêm" in o and "Nguyễn Văn Khác" in o, o)
dat_du_lieu([nv(THONG[0], unicodedata.normalize("NFD", "  ĐÀO  quang Thông "), "178", loai="Công nhật")])
dat_settings()
chay_patch()
kiem("họ tên trên hồ sơ gõ HOA / thừa dấu cách / dấu tổ hợp (NFD) → vẫn nhận đúng người", len(LUU) == 1)
dat_du_lieu(XUONG)
dat_settings(migrate=False)
o = chay_patch()
kiem("SX Settings chưa có bảng thêm → patch không làm gì, không lỗi", LUU == [] and o == "", o)
dat_settings()
LUU_HONG["v"] = True
try:
    o, nem = chay_patch(), None
except Exception as ex:                  # patch ném lỗi = cả lần bench migrate dừng
    o, nem = "", ex
kiem("SX Settings đang có ô sai (validate chặn lưu) → patch KHÔNG làm chết migrate, in cách thêm tay",
     nem is None and "KHÔNG ghi được" in o and "Thêm tay" in o, nem or o)
ptx = open("sx/patches.txt", encoding="utf-8").read()
kiem("patches.txt: d248 nằm SAU [post_model_sync] (bảng mới phải có trước khi patch chạy)",
     "sx.patches.d248_cong_nhat_ghi_hop" in ptx.split("[post_model_sync]")[1]
     and "d248" not in ptx.split("[post_model_sync]")[0])

print("\n-- DocType --")
st = json.load(open("sx/sx/doctype/sx_settings/sx_settings.json", encoding="utf-8"))
o = next(f for f in st["fields"] if f["fieldname"] == "them_ghi_hop")
kiem("SX Settings có bảng them_ghi_hop (SX Cong Nhat Ghi Hop) trong field_order, ngay sau bảng ẩn",
     o["fieldtype"] == "Table" and o["options"] == "SX Cong Nhat Ghi Hop"
     and st["field_order"].index("them_ghi_hop") == st["field_order"].index("an_ghi_hop") + 2
     and st["field_order"][st["field_order"].index("them_ghi_hop") - 1] == "section_them_ghi_hop")
kiem("… mọi ô trong field_order đều có định nghĩa, không ô nào khai hai lần",
     sorted(st["field_order"]) == sorted(f["fieldname"] for f in st["fields"])
     and len(set(st["field_order"])) == len(st["field_order"]))
tm = "sx/sx/doctype/sx_cong_nhat_ghi_hop/"
kiem("bảng con đủ ba file (thiếu là bench migrate chết)",
     all(os.path.exists(tm + f) for f in ("__init__.py", "sx_cong_nhat_ghi_hop.json", "sx_cong_nhat_ghi_hop.py")))
ck = json.load(open(tm + "sx_cong_nhat_ghi_hop.json", encoding="utf-8"))
f = {x["fieldname"]: x for x in ck["fields"]}
kiem("bảng con: chọn Employee (bắt buộc) + họ tên tự lấy, hiện cả hai trên lưới",
     ck["istable"] == 1 and ck["name"] == "SX Cong Nhat Ghi Hop" and ck["module"] == "SX"
     and f["employee"]["options"] == "Employee" and f["employee"].get("reqd") == 1
     and f["ten_nhan_vien"].get("fetch_from") == "employee.employee_name"
     and all(x.get("in_list_view") for x in f.values()))
kiem("… tên lớp controller khớp tên DocType",
     "class SXCongNhatGhiHop(Document)" in open(tm + "sx_cong_nhat_ghi_hop.py", encoding="utf-8").read())

print()
print("THEMGHIHOP-HỎNG ({})".format(hong) if hong else "THEMGHIHOP-OK")
sys.exit(1 if hong else 0)
