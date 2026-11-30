"""D244 — phiếu lương khoán lấy BẢO HIỂM từ hồ sơ công nhân (Employee → "Bảo hiểm", mức trừ / tháng).

Vì sao phải có bài này: bảo hiểm là TIỀN TRỪ LƯƠNG. Trước D244 phiếu khoán (tạo tự động lúc chốt ngày) để ô Bảo hiểm
trống — quên gõ tay là công nhân không bị trừ, phiếu trông vẫn đủ (hỏi 30/11/2026). Hỏng im lặng theo mấy hướng:
  · phiếu mới / phiếu nháp không lấy mức hồ sơ → thực nhận cao hơn thật;
  · hồ sơ đổi mức mà phiếu nháp giữ mức cũ;
  · tháng cần khác hồ sơ (vd không trừ) mà mỗi lần chốt ngày lại bị ghi đè về mức hồ sơ;
  · site không có field → phiếu tự về 0 hoặc nổ khi chốt ngày;
  · patch: ghi đè số bộ phận lương đã gõ tay, đụng phiếu đã duyệt, một phiếu hỏng làm hỏng cả lần migrate.

Chạy ĐÚNG mã: controller SX Phieu Luong + patch d244 THẬT; frappe giả.
Chạy: python3 scripts/test-baohiem.py   (verify.sh gọi sẵn)
"""

import importlib.util
import io
import json
import os
import sys
import types
from contextlib import redirect_stdout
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


F = "custom_bảo_hiểm"
HO_SO = {}                 # Employee → {field: giá trị} (hồ sơ công nhân giả)
CO_FIELD = {"v": True}     # site có field custom_bảo_hiểm trên Employee không
GOI_HO_SO = []             # lượt đọc hồ sơ (kiểm không đọc khi nhập tay)


def _get_value(dt, ten, fld=None, **k):
    if dt == "Employee":
        GOI_HO_SO.append((ten, fld))
        if fld == F and not CO_FIELD["v"]:
            raise Loi("(1054, \"Unknown column 'custom_bảo_hiểm'\")")      # như MariaDB khi thiếu cột
        return (HO_SO.get(ten) or {}).get(fld)
    return None


frappe = types.ModuleType("frappe")
frappe.throw = lambda m, e=None, title=None: (_ for _ in ()).throw(Loi(str(m)))
frappe.__dict__["_"] = lambda s: s
frappe.get_meta = lambda dt: types.SimpleNamespace(has_field=lambda f: dt == "Employee" and f == F and CO_FIELD["v"])
frappe.db = types.SimpleNamespace(exists=lambda *a, **k: None, get_value=_get_value)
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
for g in ("sx", "sx.sx", "sx.sx.doctype", "sx.sx.doctype.sx_phieu_luong", "sx.patches"):
    m = types.ModuleType(g)
    m.__path__ = []
    sys.modules[g] = m
ut = types.ModuleType("sx.utils")
ut.get_settings = lambda: D()
sys.modules["sx.utils"] = ut


def nap(ten, tep):
    sp = importlib.util.spec_from_file_location(ten, tep)
    mod = importlib.util.module_from_spec(sp)
    sys.modules[ten] = mod
    sp.loader.exec_module(mod)
    return mod


PL = nap("sx.sx.doctype.sx_phieu_luong.sx_phieu_luong", "sx/sx/doctype/sx_phieu_luong/sx_phieu_luong.py")
PA = nap("sx.patches.d244_bao_hiem_tu_ho_so", "sx/patches/d244_bao_hiem_tu_ho_so.py")

hong = 0


def kiem(ten, dk, ct=""):
    global hong
    if not dk:
        hong += 1
    print(f"  {'ok  ' if dk else 'HỎNG'} {ten}{f' — {ct}' if ct and not dk else ''}")


class Phieu(PL.SXPhieuLuong):
    """SX Phieu Luong giả: dòng con là D; save() chạy validate THẬT. Mặc định giống phiếu chốt ngày vừa tạo
    (chot._phieu_luong_thang chỉ đặt employee / tháng / năm — ô Bảo hiểm trống)."""

    def __init__(self, **kw):
        self.__dict__.update(dict(name=None, employee="NV1", ten_nhan_vien=None, thang=11, nam=2026, docstatus=0,
                                  ngay_san_xuat=0, ho_tro=0, bao_hiem=None, tinh_thuong_tham_nien=0, chi_tiet=[],
                                  dong=[], phat=[], flags=D()))
        self.__dict__.update(kw)

    def get(self, k, d=None):
        return self.__dict__.get(k, d)

    def append(self, f, v):
        r = D(v)
        getattr(self, f).append(r)
        return r

    def save(self, ignore_permissions=None):
        self.validate()


T3 = date(2026, 11, 3)


def phieu_co_cong(**kw):
    """Phiếu tháng 11 có một ngày đi làm: 100 hộp × 2.500 = 250.000 + ăn ca 20.000; phạt 30.000."""
    return Phieu(chi_tiet=[D(ngay=T3, san_pham="SEN", cach_lam=None, so_luong=100, don_gia=2500, theo_gio=0, so_gio=0)],
                 dong=[D(ngay=T3, an_ca=1, an_dem=0)], phat=[D(ly_do="Hộp móp", so_luong=3, gia_tien=10000)], **kw)


print("-- phiếu lấy bảo hiểm từ hồ sơ --")
HO_SO.update({"NV1": {F: 525_000}, "NV2": {F: 0}, "NV3": {F: None}})
p = phieu_co_cong()
p.save()
kiem("phiếu vừa tạo lúc chốt ngày (ô Bảo hiểm trống) → lấy 525.000 theo hồ sơ", p.bao_hiem == 525_000, str(p.bao_hiem))
kiem("… trừ vào khấu trừ + thực nhận: 270.000 − (30.000 phạt + 525.000)",
     (p.tong_tien, p.tong_khau_tru, p.luong_thuc_nhan) == (270_000, 555_000, -285_000),
     str((p.tong_tien, p.tong_khau_tru, p.luong_thuc_nhan)))
HO_SO["NV1"][F] = 600_000
p.save()
kiem("hồ sơ đổi mức → lần tính sau (chốt ngày / lưu) phiếu nháp theo mức mới", p.bao_hiem == 600_000
     and p.tong_khau_tru == 630_000)
p = phieu_co_cong(employee="NV2", bao_hiem=200_000)
p.save()
kiem("hồ sơ không đóng bảo hiểm (0) → phiếu 0, kể cả số cũ còn trên phiếu", p.bao_hiem == 0 and p.tong_khau_tru == 30_000)
p = phieu_co_cong(employee="NV3")
p.save()
kiem("hồ sơ để trống ô Bảo hiểm → 0 (không lỗi)", p.bao_hiem == 0)

print("\n-- nhập tay cho riêng một phiếu --")
HO_SO["NV1"][F] = 525_000
GOI_HO_SO.clear()
p = phieu_co_cong(bao_hiem=0, bao_hiem_tay=1)
p.save()
kiem("tích Nhập tay + 0 (tháng không trừ) → GIỮ 0 dù hồ sơ 525.000; lần chốt ngày sau cũng không ghi đè",
     p.bao_hiem == 0 and (p.save() or p.bao_hiem == 0) and p.tong_khau_tru == 30_000)
kiem("… nhập tay thì không đọc hồ sơ", not GOI_HO_SO, str(GOI_HO_SO))
p = phieu_co_cong(bao_hiem=300_000, bao_hiem_tay=1)
p.save()
kiem("tích Nhập tay + 300.000 → giữ 300.000", p.bao_hiem == 300_000 and p.tong_khau_tru == 330_000)
p.bao_hiem_tay = 0
p.save()
kiem("bỏ tích → lấy lại theo hồ sơ", p.bao_hiem == 525_000)

print("\n-- site không có field Bảo hiểm trên hồ sơ --")
CO_FIELD["v"] = False
try:
    p = phieu_co_cong(bao_hiem=150_000)
    p.save()
    kiem("không đọc cột không có (không nổ khi chốt ngày), phiếu GIỮ số đang có — không tự về 0",
         p.bao_hiem == 150_000 and p.tong_khau_tru == 180_000)
except Loi as e:
    kiem("không đọc cột không có (không nổ khi chốt ngày), phiếu GIỮ số đang có — không tự về 0", False, str(e))
CO_FIELD["v"] = True
kiem("không có mã nhân viên → không đọc hồ sơ (None)", PL.bao_hiem_ho_so(None) is None)

print("\n-- DocType: ô Nhập tay bảo hiểm --")
J = json.load(open("sx/sx/doctype/sx_phieu_luong/sx_phieu_luong.json", encoding="utf-8"))
fo = J["field_order"]
f = {x["fieldname"]: x for x in J["fields"]}
kiem("bao_hiem_tay (Check, mặc định 0) ngay sau ô Bảo hiểm", fo[fo.index("bao_hiem") + 1] == "bao_hiem_tay"
     and f["bao_hiem_tay"]["fieldtype"] == "Check" and f["bao_hiem_tay"].get("default") == "0")
kiem("ô Bảo hiểm chỉ sửa được khi tích Nhập tay; mô tả nói lấy từ hồ sơ",
     f["bao_hiem"].get("read_only_depends_on") == "eval:!doc.bao_hiem_tay" and "hồ sơ" in f["bao_hiem"].get("description", ""))
kiem("modified của DocType được nâng (migrate mới nạp field mới)", J["modified"] > "2026-08-25 12:00:00.000000", J["modified"])
kiem("patch đăng ký ở [post_model_sync] (chạy sau khi có cột bao_hiem_tay)",
     open("sx/patches.txt", encoding="utf-8").read().split("[post_model_sync]")[1].split().count("sx.patches.d244_bao_hiem_tu_ho_so") == 1)

print("\n-- patch d244: phiếu nháp đang có --")
tinh, giu = PA.phan_loai([
    D(name="A", employee="NV1", bao_hiem=0),          # chưa có → tính lại theo hồ sơ
    D(name="B", employee="NV1", bao_hiem=525_000),    # đã gõ đúng mức hồ sơ → không đụng
    D(name="C", employee="NV1", bao_hiem=300_000),    # gõ KHÁC hồ sơ → giữ, đánh dấu nhập tay
    D(name="E", employee="NV2", bao_hiem=200_000),    # hồ sơ 0 mà phiếu có số gõ tay → giữ
    D(name="G", employee="NV2", bao_hiem=0),          # hồ sơ 0, phiếu 0 → không đụng
    D(name="H", employee="NV3", bao_hiem=None),       # hồ sơ trống, phiếu trống → không đụng
], {"NV1": 525_000, "NV2": 0, "NV3": None})
kiem("phân loại: 0 mà hồ sơ có mức → tính lại; gõ tay khác hồ sơ → giữ; đã đúng → không đụng",
     (tinh, giu) == (["A"], ["C", "E"]), str((tinh, giu)))

PHIEU = {}            # tên → Phieu (DB giả cho patch)
DAT = []              # db.set_value
LUU = []


class PhieuDB(Phieu):
    def save(self, ignore_permissions=None):
        if self.name == "LOI":
            raise Loi("Ngày 03/12/2026 không thuộc tháng 11/2026.")
        self.validate()
        LUU.append(self.name)


def get_all(dt, filters=None, fields=None, **k):
    assert dt == "SX Phieu Luong" and filters == {"docstatus": 0, "bao_hiem_tay": 0}, (dt, filters)
    return [D(name=x.name, employee=x.employee, bao_hiem=x.bao_hiem) for x in PHIEU.values()
            if x.docstatus == 0 and not x.get("bao_hiem_tay")]


def chay_patch():
    out = io.StringIO()
    with redirect_stdout(out):
        PA.execute()
    return out.getvalue()


frappe.get_all = get_all
frappe.get_doc = lambda dt, ten: PHIEU[ten]
frappe.db = types.SimpleNamespace(exists=lambda dt, ten=None: dt == "DocType" or None, get_value=_get_value,
                                  commit=lambda: None,
                                  set_value=lambda dt, ten, f, v, update_modified=True: DAT.append((ten, f, v, update_modified)))
for ten, kw in (("A", dict(bao_hiem=0)), ("B", dict(bao_hiem=525_000)), ("C", dict(bao_hiem=300_000)),
                ("DUYET", dict(bao_hiem=0, docstatus=1)), ("HUY", dict(bao_hiem=0, docstatus=2)),
                ("TAY", dict(bao_hiem=0, bao_hiem_tay=1)), ("LOI", dict(bao_hiem=0))):
    PHIEU[ten] = PhieuDB(name=ten, **kw)
    if ten != "LOI":
        PHIEU[ten].chi_tiet = phieu_co_cong().chi_tiet
        PHIEU[ten].dong = phieu_co_cong().dong
in_ra = chay_patch()
kiem("phiếu nháp chưa có bảo hiểm → lưu lại, lấy mức hồ sơ + tính lại thực nhận",
     LUU == ["A"] and PHIEU["A"].bao_hiem == 525_000 and PHIEU["A"].tong_khau_tru == 525_000, str(LUU))
kiem("phiếu gõ tay khác hồ sơ → giữ số, chỉ đánh dấu Nhập tay (không đổi ngày sửa)", DAT == [("C", "bao_hiem_tay", 1, False)]
     and PHIEU["C"].bao_hiem == 300_000, str(DAT))
kiem("phiếu đã đúng / đã duyệt / đã huỷ / đã nhập tay → không đụng",
     PHIEU["B"].get("tong_khau_tru") is None and PHIEU["DUYET"].bao_hiem == 0 and PHIEU["HUY"].bao_hiem == 0
     and PHIEU["TAY"].bao_hiem == 0)
kiem("một phiếu lỗi khi lưu → in ra, không dừng migrate; in số phiếu đã sửa",
     "KHÔNG tính lại được LOI" in in_ra and "1 phiếu lương nháp lấy bảo hiểm theo hồ sơ; 1 phiếu giữ số gõ tay" in in_ra, in_ra)
LUU.clear()
DAT.clear()
PHIEU["C"].bao_hiem_tay = 1
del PHIEU["LOI"]
chay_patch()
kiem("chạy lại vô hại (không lưu / đánh dấu thêm gì)", LUU == [] and DAT == [], str((LUU, DAT)))
CO_FIELD["v"] = False
PHIEU["X"] = PhieuDB(name="X", bao_hiem=0)
chay_patch()
kiem("site không có field Bảo hiểm trên hồ sơ → patch không làm gì", LUU == [] and DAT == [])
CO_FIELD["v"] = True

print("BAOHIEM-OK" if not hong else f"BAOHIEM: {hong} HỎNG")
sys.exit(1 if hong else 0)
