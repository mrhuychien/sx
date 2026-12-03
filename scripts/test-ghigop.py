"""D249 — công nhân ăn theo sản lượng GHI GỘP cả tháng một lần (rang đỗ, HR-EMP-00064): ngày công = số suất ăn ca.

Hỏi 03/12/2026: "nhân sự HR-EMP-00064 là công nhân rang đỗ ăn theo sản lượng. Cuối tháng tổng hợp ghi 1 lần sản lượng
và ăn ca. Nhân sự này tính số lượng ăn ca bằng số ngày công để xét chuyên cần". Phiếu khoán đếm ngày công theo SỐ DÒNG
ngày có ăn ca — người ghi gộp chỉ có một dòng nên luôn 1 công, không bao giờ được chuyên cần. Là TIỀN LƯƠNG; hỏng im
lặng theo mấy hướng:
  · đổi cách đếm cho MỌI người (ai ăn 2 suất một ngày thành 2 công);
  · tiền ăn bị đổi theo (phải giữ số suất × đơn giá);
  · dòng gộp ghi vào Chủ nhật → sản lượng cả tháng nhân 1,2; chuyên cần đổi theo thứ của ngày ghi;
  · patch thêm trùng, làm chết migrate, đụng phiếu đã duyệt / phiếu người khác.
Chạy ĐÚNG mã: controller SX Phieu Luong + patch d249 THẬT, frappe giả.
Chạy: python3 scripts/test-ghigop.py   (verify.sh gọi sẵn)
"""

import calendar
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


class Settings(D):
    """SX Settings (Single) giả: get_settings đọc bản này; get_doc + save ghi lại (đếm số lần lưu)."""

    def append(self, k, v):
        r = D(v)
        if self.get(k) is None:
            self[k] = []
        self[k].append(r)
        return r

    def save(self):
        if LUU_HONG["v"]:
            raise Loi("Ô \"Ngày tính như Chủ nhật\": 24/111 không phải ngày có thật.")
        LUU.append([dict(r) for r in self.get("ghi_gop_thang") or []])


CAI = Settings()           # SX Settings giả — trống = mặc định của code
LUU, LUU_HONG = [], {"v": False}
CO_O = {"ghi_gop_thang": True}      # SX Settings đã migrate (có bảng ghi gộp)?
NHAN_VIEN = {}             # mã → họ tên (hồ sơ giả)
PHIEU = {}                 # tên → phiếu lương (cho patch)


frappe = types.ModuleType("frappe")
frappe.throw = lambda m, e=None, title=None: (_ for _ in ()).throw(Loi(str(m)))
frappe.__dict__["_"] = lambda s: s
frappe.get_meta = lambda dt: types.SimpleNamespace(has_field=lambda f: dt == "SX Settings" and f in CO_O and CO_O[f])
frappe.db = types.SimpleNamespace(
    exists=lambda dt, n=None, *a, **k: (n in ("SX Settings", "SX Phieu Luong")) if dt == "DocType" else None,
    get_value=lambda dt, ten, fld=None, **k: NHAN_VIEN.get(ten) if dt == "Employee" else None)
frappe.get_doc = lambda dt, n=None: CAI if dt == "SX Settings" else PHIEU[n]
frappe.get_all = lambda dt, filters=None, fields=None, **k: [
    D(name=t, ngay_cong=p.get("ngay_cong"), chuyen_can=p.get("chuyen_can")) for t, p in sorted(PHIEU.items())
    if dt == "SX Phieu Luong" and p.employee == filters["employee"] and p.docstatus == filters["docstatus"]]
frappe.clear_document_cache = lambda *a: None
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
ut.get_settings = lambda: CAI
sys.modules["sx.utils"] = ut

sp = importlib.util.spec_from_file_location("sx.sx.doctype.sx_phieu_luong.sx_phieu_luong",
                                            "sx/sx/doctype/sx_phieu_luong/sx_phieu_luong.py")
PL = importlib.util.module_from_spec(sp)
sys.modules[sp.name] = PL
sp.loader.exec_module(PL)

hong = 0


def kiem(ten, dk, ct=""):
    global hong
    if not dk:
        hong += 1
    print(f"  {'ok  ' if dk else 'HỎNG'} {ten}{f' — {ct}' if ct and not dk else ''}")


PA_SP = importlib.util.spec_from_file_location("sx.patches.d249_ghi_gop_thang", "sx/patches/d249_ghi_gop_thang.py")
PA = importlib.util.module_from_spec(PA_SP)
PA_SP.loader.exec_module(PA)

RANG = "HR-EMP-00064"


class Phieu(PL.SXPhieuLuong):
    def __init__(self, **kw):
        self.__dict__.update(dict(name=None, employee=RANG, ten_nhan_vien=None, thang=11, nam=2026, docstatus=0,
                                  ngay_san_xuat=0, ho_tro=0, bao_hiem=0, bao_hiem_tay=1, tinh_thuong_tham_nien=0,
                                  chi_tiet=[], dong=[], phat=[], flags=D()))
        self.__dict__.update(kw)

    def get(self, k, d=None):
        return self.__dict__.get(k, d)

    def append(self, f, v):
        r = D(v)
        getattr(self, f).append(r)
        return r

    def save(self, ignore_permissions=None):
        if self.get("hong"):
            raise Loi("phiếu hỏng")
        self.validate()
        return self


def dat(gop=(RANG,), migrate=True, **cai):
    CAI.clear()
    CAI.update(flags=D(), **cai)
    CO_O["ghi_gop_thang"] = migrate
    if migrate:
        CAI["ghi_gop_thang"] = [D(employee=e) for e in gop]
    LUU.clear()
    LUU_HONG["v"] = False


def gop(suat=26, dem=0, ngay_sx=26, ngay=30, thang=11, kg=0, **kw):
    """Phiếu ghi GỘP: MỘT dòng ngày `ngay` mang `suat` suất ăn ca (+ `dem` suất ăn đêm) của cả tháng; `kg` × 500 đ."""
    d = date(2026, thang, ngay)
    ct = [D(ngay=d, san_pham="RANG-DO", cach_lam=None, so_luong=kg, don_gia=500, theo_gio=0, so_gio=0)] if kg else []
    p = Phieu(thang=thang, ngay_san_xuat=ngay_sx, dong=[D(ngay=d, an_ca=suat, an_dem=dem)], chi_tiet=ct, **kw)
    p.validate()
    return p


so = lambda p: (p.ngay_cong, p.chuyen_can, p.tien_an)

# Tháng 11/2026: 30 ngày; Chủ nhật 1, 8, 15, 22, 29; 30/11 là thứ Hai; tháng cao điểm.
print("-- ngày công = số suất ăn ca --")
dat(gop=())
kiem("đối chứng — CHƯA ở bảng ghi gộp: một dòng 26 suất chỉ là 1 ngày công, không chuyên cần (tiền ăn 26 × 20.000)",
     so(gop(26)) == (1, 0, 520_000), str(so(gop(26))))
dat()
kiem("ở bảng ghi gộp: ngày công = 26 suất → chuyên cần 200.000 (xưởng chạy 26 ngày, đi đủ)",
     so(gop(26)) == (26, 200_000, 520_000), str(so(gop(26))))
kiem("… tiền ăn KHÔNG đổi (vẫn số suất × đơn giá) — chỉ đổi cách đếm ngày công",
     gop(26).tien_an == 520_000 and gop(26).tong_tien == 520_000 + 200_000, str(gop(26).tong_tien))
kiem("25 suất / 26 ngày SX (thiếu 1 công) → không chuyên cần", so(gop(25))[1] == 0,
     str(so(gop(25))))
kiem("ghi hai đợt (15 + 11 suất, hai dòng) → cộng 26 công",
     (lambda p: (p.validate(), so(p))[1])(Phieu(ngay_san_xuat=26, dong=[
         D(ngay=date(2026, 11, 16), an_ca=15, an_dem=0), D(ngay=date(2026, 11, 30), an_ca=11, an_dem=0)]))
     == (26, 200_000, 520_000))
kiem("dòng chỉ có ăn đêm: mỗi suất 0,5 công (4 suất đêm → 2 công)", gop(0, dem=4).ngay_cong == 2, str(gop(0, dem=4).ngay_cong))
kiem("dòng có cả ăn ca lẫn ăn đêm: công theo ăn ca (20 ca + 6 đêm → 20), tiền ăn tính cả hai",
     so(gop(20, dem=6)) == (20, 0, 20 * 20_000 + 6 * 10_000), str(so(gop(20, dem=6))))
p = Phieu(ngay_san_xuat=26, dong=[D(ngay=date(2026, 11, d), an_ca=1, an_dem=0) for d in range(2, 28)])
p.validate()
kiem("người ghi gộp mà tháng này được ghi TỪNG NGÀY (mỗi ngày 1 suất) → vẫn đúng 26 công", so(p)[:2] == (26, 200_000))
kiem("người KHÁC (không ở bảng) không đổi: một dòng 26 suất vẫn 1 công",
     gop(26, employee="NV-KHAC").ngay_cong == 1)

print("\n-- chuyên cần các mức (tháng 11 cao điểm, xưởng chạy 30 ngày) --")
kiem("30 suất / 30 ngày SX → 1.000.000", so(gop(30, ngay_sx=30))[:2] == (30, 1_000_000), str(so(gop(30, ngay_sx=30))))
kiem("29 suất → 300.000: ghi gộp không biết nghỉ ngày nào, thiếu đúng 1 công coi như nghỉ Chủ nhật (D246)",
     so(gop(29, ngay_sx=30))[1] == 300_000, str(so(gop(29, ngay_sx=30))))
kiem("… không phụ thuộc NGÀY GHI dòng gộp: ghi vào Chủ nhật 29/11 cũng 300.000",
     so(gop(29, ngay_sx=30, ngay=29))[1] == 300_000, str(so(gop(29, ngay_sx=30, ngay=29))))
kiem("28 suất (thiếu 2 công) → 200.000 (công > 25)", so(gop(28, ngay_sx=30))[1] == 200_000)
kiem("tháng thường 10/2026, 31 suất / 31 ngày SX → 300.000", gop(31, ngay_sx=31, thang=10, ngay=30).chuyen_can == 300_000)

print("\n-- hỗ trợ ngày công (xưởng chạy ít hơn chuẩn 22 ngày) --")
kiem("xưởng chạy 20 ngày, 20 suất → bù (22 − 20) × 70.000 = 140.000 (+ chuyên cần 200.000)",
     (gop(20, ngay_sx=20).ho_tro_ngay_cong, gop(20, ngay_sx=20).chuyen_can) == (140_000, 200_000),
     str(gop(20, ngay_sx=20).ho_tro_ngay_cong))
dat(gop=())
kiem("đối chứng — chưa ở bảng: 1 công → không hỗ trợ ngày công", gop(20, ngay_sx=20).ho_tro_ngay_cong == 0)
dat()

print("\n-- dòng ghi gộp không nhân hệ số Chủ nhật / ngày lễ --")
p = gop(26, ngay=29, kg=1000)
kiem("ghi gộp vào Chủ nhật 29/11: 1.000 kg × 500 = 500.000, hệ số 1 (không ×1,2 cả tháng)",
     (p.luong_san_pham, p.dong[0].he_so) == (500_000, 1.0), str((p.luong_san_pham, p.dong[0].he_so)))
kiem("… ghi vào ngày tính như Chủ nhật 24/11 cũng hệ số 1", gop(26, ngay=24, kg=1000).luong_san_pham == 500_000)
dat(gop=())
kiem("đối chứng — người thường làm Chủ nhật 29/11 vẫn ×1,2 (600.000)", gop(1, ngay=29, kg=1000).luong_san_pham == 600_000)

print("\n-- cấu hình --")
dat(gop=(RANG, None, ""))
kiem("dòng trống ở bảng ghi gộp không làm gãy", gop(26).ngay_cong == 26)
dat(migrate=False)
kiem("site CHƯA migrate (chưa có bảng ghi gộp) → tính như trước, không lỗi", gop(26).ngay_cong == 1)
dat()
kiem("phiếu không có mã nhân viên → tính như thường, không lỗi", gop(26, employee=None).ngay_cong == 1)

print("\n-- patch d249: ghi HR-EMP-00064 vào SX Settings + tính lại phiếu nháp --")


def chay_patch():
    import contextlib
    import io
    ra = io.StringIO()
    with contextlib.redirect_stdout(ra):
        PA.execute()
    return ra.getvalue()


def phieu_cu(ten, **kw):
    """Phiếu ghi gộp 26 suất lập TRƯỚC D249: ngày công đang là 1, chưa có chuyên cần."""
    p = Phieu(name=ten, ngay_san_xuat=26, dong=[D(ngay=date(2026, 11, 30), an_ca=26, an_dem=0)], ngay_cong=1,
              chuyen_can=0, **kw)
    PHIEU[ten] = p
    return p


NHAN_VIEN[RANG] = "Nguyễn Văn Rang"
dat(gop=())
PHIEU.clear()
nhap, duyet = phieu_cu("PL-2026-11-" + RANG), phieu_cu("PL-2026-10-" + RANG, docstatus=1, thang=10)
khac = phieu_cu("PL-2026-11-NV2", employee="NV2")
hong_p = phieu_cu("PL-2026-12-" + RANG, thang=12, hong=1)
o = chay_patch()
kiem("ghi MỘT dòng (mã + họ tên trên hồ sơ), lưu SX Settings một lần; in họ tên để người deploy đối chiếu",
     LUU == [[{"employee": RANG, "ten_nhan_vien": "Nguyễn Văn Rang"}]] and "đã thêm Nguyễn Văn Rang (HR-EMP-00064)" in o,
     str((LUU, o)))
kiem("… bỏ qua quyền vì là patch", CAI["flags"].get("ignore_permissions") is True)
kiem("phiếu NHÁP tháng 11 của người đó được tính lại: ngày công 1 → 26, chuyên cần 0 → 200.000",
     (nhap.ngay_cong, nhap.chuyen_can) == (26, 200_000) and "PL-2026-11-HR-EMP-00064: ngày công 1 → 26" in o, o)
kiem("phiếu ĐÃ DUYỆT của người đó không đụng; phiếu của người khác không đụng",
     (duyet.ngay_cong, khac.ngay_cong) == (1, 1), str((duyet.ngay_cong, khac.ngay_cong)))
kiem("một phiếu lưu lỗi → in ra, không dừng migrate, phiếu khác vẫn tính", "KHÔNG tính lại được PL-2026-12-" + RANG in o, o)
del PHIEU["PL-2026-12-" + RANG]
o = chay_patch()
kiem("chạy lại (migrate lần nữa) → không thêm dòng trùng, không lưu SX Settings nữa",
     len(LUU) == 1 and len(CAI["ghi_gop_thang"]) == 1, str(LUU))
dat(gop=("NV-CU",))
chay_patch()
kiem("bảng đã có người khác → giữ nguyên, thêm bên cạnh", [r["employee"] for r in CAI["ghi_gop_thang"]] == ["NV-CU", RANG])
NHAN_VIEN.clear()
dat(gop=())
o = chay_patch()
kiem("site không có nhân viên HR-EMP-00064 → không ghi, in lý do", LUU == [] and CAI["ghi_gop_thang"] == []
     and "không có nhân viên" in o, o)
NHAN_VIEN[RANG] = "Nguyễn Văn Rang"
dat(migrate=False)
kiem("SX Settings chưa có bảng ghi gộp → patch không làm gì, không lỗi", chay_patch() == "" and LUU == [])
dat(gop=())
LUU_HONG["v"] = True
PHIEU.clear()
cho = phieu_cu("PL-2026-11-" + RANG)
try:
    o, nem = chay_patch(), None
except Exception as ex:                  # patch ném lỗi = cả lần bench migrate dừng
    o, nem = "", ex
kiem("SX Settings đang có ô sai (validate chặn lưu) → patch KHÔNG làm chết migrate, in cách thêm tay, không tính lại "
     "phiếu khi chưa ghi được cấu hình", nem is None and "KHÔNG ghi được" in o and "Thêm tay" in o
     and "tính lại" not in o, str(nem or o))
ptx = open("sx/patches.txt", encoding="utf-8").read()
kiem("patches.txt: d249 nằm SAU [post_model_sync] và sau d248",
     ptx.split("[post_model_sync]")[1].index("d249_ghi_gop_thang") > ptx.split("[post_model_sync]")[1].index("d248_"))

print("\n-- DocType --")
import json

st = json.load(open("sx/sx/doctype/sx_settings/sx_settings.json", encoding="utf-8"))
o = next(f for f in st["fields"] if f["fieldname"] == "ghi_gop_thang")
kiem("SX Settings có bảng ghi_gop_thang (SX Cong Nhan Ghi Gop) trong field_order, sau mục của nó",
     o["fieldtype"] == "Table" and o["options"] == "SX Cong Nhan Ghi Gop"
     and st["field_order"][st["field_order"].index("ghi_gop_thang") - 1] == "section_ghi_gop_thang")
kiem("… mọi ô trong field_order đều có định nghĩa, không ô nào khai hai lần",
     sorted(st["field_order"]) == sorted(f["fieldname"] for f in st["fields"])
     and len(set(st["field_order"])) == len(st["field_order"]))
tm = "sx/sx/doctype/sx_cong_nhan_ghi_gop/"
kiem("bảng con đủ ba file (thiếu là bench migrate chết)",
     all(os.path.exists(tm + f) for f in ("__init__.py", "sx_cong_nhan_ghi_gop.json", "sx_cong_nhan_ghi_gop.py")))
ck = json.load(open(tm + "sx_cong_nhan_ghi_gop.json", encoding="utf-8"))
f = {x["fieldname"]: x for x in ck["fields"]}
kiem("bảng con: chọn Employee (bắt buộc) + họ tên tự lấy; tên lớp controller khớp",
     ck["istable"] == 1 and ck["name"] == "SX Cong Nhan Ghi Gop" and f["employee"]["options"] == "Employee"
     and f["employee"].get("reqd") == 1 and f["ten_nhan_vien"].get("fetch_from") == "employee.employee_name"
     and "class SXCongNhanGhiGop(Document)" in open(tm + "sx_cong_nhan_ghi_gop.py", encoding="utf-8").read())

print()
print("GHIGOP-HỎNG ({})".format(hong) if hong else "GHIGOP-OK")
sys.exit(1 if hong else 0)
