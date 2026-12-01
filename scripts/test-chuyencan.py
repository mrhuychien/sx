"""D246 — chuyên cần lương khoán theo quy chế 09/TB-HGC §2: xưởng chạy cả tháng mà chỉ nghỉ 1 ngày Chủ nhật vẫn 300.000.

Quy chế (áp dụng 01/11/2026): "Trong tháng người lao động nghỉ 01 ngày vào chủ nhật hoặc ½ ngày vào ngày bình thường thì
vẫn được thưởng chuyên cần". Chủ xưởng xác nhận 01/12/2026: xưởng chạy cả tháng (ngày SX > 29), chỉ nghỉ 1 ngày Chủ nhật
→ 300.000 — cả tháng cao điểm (mức 1.000.000 đòi đủ 100% cả Chủ nhật). Trước D246 trường hợp này rơi xuống 200.000.
Chuyên cần là TIỀN LƯƠNG; hỏng im lặng theo mấy hướng:
  · nghỉ 1 ngày THƯỜNG cũng được 300.000 (phải là 200.000 — quy chế chỉ tha ½ ngày thường);
  · nghỉ 1 Chủ nhật + ½ ngày thường vẫn được (quy chế: "hoặc", không phải "và");
  · tháng cao điểm nghỉ 1 Chủ nhật vẫn 1.000.000;
  · ngày tính như Chủ nhật (24/11) không được coi như Chủ nhật;
  · xưởng không chạy cả tháng (ngày SX ≤ 29) mà vẫn áp.
Chạy ĐÚNG mã: controller SX Phieu Luong THẬT (validate), frappe giả.
Chạy: python3 scripts/test-chuyencan.py   (verify.sh gọi sẵn)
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


CAI = D()                  # SX Settings giả — trống = mặc định của code


frappe = types.ModuleType("frappe")
frappe.throw = lambda m, e=None, title=None: (_ for _ in ()).throw(Loi(str(m)))
frappe.__dict__["_"] = lambda s: s
frappe.get_meta = lambda dt: types.SimpleNamespace(has_field=lambda f: False)
frappe.db = types.SimpleNamespace(exists=lambda *a, **k: None, get_value=lambda *a, **k: None)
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
for g in ("sx", "sx.sx", "sx.sx.doctype", "sx.sx.doctype.sx_phieu_luong"):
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


class Phieu(PL.SXPhieuLuong):
    def __init__(self, **kw):
        self.__dict__.update(dict(name=None, employee="NV1", ten_nhan_vien=None, thang=11, nam=2026, docstatus=0,
                                  ngay_san_xuat=0, ho_tro=0, bao_hiem=0, bao_hiem_tay=1, tinh_thuong_tham_nien=0,
                                  chi_tiet=[], dong=[], phat=[], flags=D()))
        self.__dict__.update(kw)

    def get(self, k, d=None):
        return self.__dict__.get(k, d)

    def append(self, f, v):
        r = D(v)
        getattr(self, f).append(r)
        return r


def cc(thang=11, nam=2026, ngay_sx=30, nghi=(), nua=()):
    """Chuyên cần của phiếu đi làm MỌI ngày trong tháng, trừ ngày `nghi` (không dòng) và `nua` (chỉ ăn đêm = ½ công)."""
    so = calendar.monthrange(nam, thang)[1]
    dong = [D(ngay=date(nam, thang, d), an_ca=0 if d in nua else 1, an_dem=1 if d in nua else 0)
            for d in range(1, so + 1) if d not in nghi]
    p = Phieu(thang=thang, nam=nam, ngay_san_xuat=ngay_sx, dong=dong)
    p.validate()
    return p.chuyen_can, p.ngay_cong


# Tháng 11/2026: 30 ngày; Chủ nhật 1, 8, 15, 22, 29; 24/11 (thứ Ba) tính như Chủ nhật → 6 ngày, 24 ngày thường.
print("-- xưởng chạy cả tháng 11/2026 (tháng cao điểm) --")
kiem("đi đủ cả tháng → 1.000.000", cc() == (1_000_000, 30), str(cc()))
kiem("nghỉ ½ ngày thường → vẫn 1.000.000 (quy chế tha ½ ngày thường — giữ như trước)", cc(nua=(3,))[0] == 1_000_000)
kiem("nghỉ 1 ngày Chủ nhật (29/11) → 300.000 (D246; trước: 200.000) — mất mức cao điểm vì 1.000.000 đòi đủ cả Chủ nhật",
     cc(nghi=(29,)) == (300_000, 29), str(cc(nghi=(29,))))
kiem("nghỉ ngày tính như Chủ nhật (24/11) → như nghỉ Chủ nhật: 300.000", cc(nghi=(24,))[0] == 300_000)
kiem("nghỉ 1 ngày THƯỜNG → 200.000 (quy chế chỉ tha ½ ngày thường)", cc(nghi=(3,)) == (200_000, 29), str(cc(nghi=(3,))))
kiem("nghỉ 1 Chủ nhật + ½ ngày thường → 200.000 (quy chế: một trong hai, không phải cả hai)",
     cc(nghi=(29,), nua=(3,))[0] == 200_000)
kiem("nghỉ 2 ngày Chủ nhật → 200.000", cc(nghi=(22, 29))[0] == 200_000)
kiem("nghỉ 1 Chủ nhật + ½ Chủ nhật khác (thiếu 1,5 công, ngày thường đủ) → 200.000 — chỉ tha đúng 1 ngày",
     cc(nghi=(29,), nua=(22,)) == (200_000, 28.5), str(cc(nghi=(29,), nua=(22,))))
kiem("Chủ nhật chỉ làm ½ (ăn đêm) → thiếu ½ công → vẫn 1.000.000", cc(nua=(29,))[0] == 1_000_000)

print("\n-- tháng thường (10/2026: 31 ngày, Chủ nhật 4, 11, 18, 25) --")
kiem("xưởng chạy 31 ngày, đi đủ → 300.000", cc(10, ngay_sx=31)[0] == 300_000)
kiem("… nghỉ 1 Chủ nhật → 300.000 (trước: 200.000)", cc(10, ngay_sx=31, nghi=(25,))[0] == 300_000)
kiem("… nghỉ 1 ngày thường → 200.000", cc(10, ngay_sx=31, nghi=(5,))[0] == 200_000)

print("\n-- không áp khi xưởng KHÔNG chạy cả tháng --")
kiem("ngày SX 29 (≤ 29), nghỉ 1 Chủ nhật → theo mức thường (200.000), không lên 300.000",
     cc(ngay_sx=29, nghi=(29,))[0] == 200_000)
CAI["thang_cao_diem"] = "0"
kiem("Tháng cao điểm ghi 0 (hết đợt thưởng đặc biệt) → tháng 11 đi đủ chỉ 300.000", cc()[0] == 300_000)
CAI["thang_cao_diem"] = None
CAI["ngay_nhu_chu_nhat"] = "01/01"
kiem("24/11 không còn trong danh sách ngày như Chủ nhật → nghỉ 24/11 là nghỉ ngày thường → 200.000",
     cc(nghi=(24,))[0] == 200_000)
CAI["ngay_nhu_chu_nhat"] = None
kiem("hàm đếm ngày hưởng hệ số: 11/2026 = 6 (5 Chủ nhật + 24/11); tháng hỏng → None",
     PL.so_ngay_he_so(11, 2026) == 6 and PL.so_ngay_he_so(13, 2026) is None and PL.so_ngay_he_so(0, 0) is None)

print("CHUYENCAN-OK" if not hong else f"CHUYENCAN: {hong} HỎNG")
sys.exit(1 if hong else 0)
