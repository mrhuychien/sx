"""D131 (W05) — lô thành phẩm theo HSD: mỗi (sản phẩm, HSD) một lô, NSX tính ngược.

Hỏng theo hướng nguy hiểm, và im lặng:
  · Hai ngày đóng hộp (hai HSD) dồn vào MỘT dòng một HSD → một lô mang HSD sai cho
    nửa số hộp; truy xuất theo HSD in trên hộp không ra.
  · NSX = ngày nhập kho thay vì ngày làm ra → "quá trình" khớp nhầm ngày vào hộp.
  · Cùng mã cùng HSD mà ra hai lô (hai phiếu) → tồn theo lô bị xé, xuất FEFO sai.
  · Sửa / tải lại phiếu làm rơi số người lập, số đếm, HSD đã gõ của từng dòng.
  · Lô cũ chưa có HSD bị ghi đè, hoặc ghi HSD trước NSX.

Nạp sx/utils.py, sx/api/khotp.py, sx/api/lohsd.py, controller SX Phieu Nhap TP THẬT.
Chạy: python3 scripts/test-lohsd.py   (verify.sh gọi sẵn)
"""

import calendar
import datetime as dt
import importlib.util
import json
import os
import subprocess
import sys
import types

os.chdir(os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))


class Loi(Exception):
    pass


class _dict(dict):
    __getattr__ = dict.get

    def __setattr__(self, k, v):
        self[k] = v


class Doc(dict):
    def __getattr__(self, k):
        if k.startswith("__"):
            raise AttributeError(k)
        if k == "flags":
            return self.setdefault("_flags", _dict())
        return self.get(k)

    def __setattr__(self, k, v):
        self[k] = v

    def append(self, k, v):
        r = Doc(v)
        r.setdefault("idx", len(self.get(k) or []) + 1)
        self.setdefault(k, []).append(r)
        return r

    def set(self, k, v):
        self[k] = v

    def db_set(self, k, v=None, **kw):
        self[k] = v


ITEM = {"TP-SEN": Doc(name="TP-SEN", item_name="Bánh sen", stock_uom="Hộp",
                      custom_batch_prefix="SEN", custom_sp_cong_bo="SPCB-001",
                      shelf_life_in_days=0),
        "TP-CU": Doc(name="TP-CU", item_name="Bánh cũ", stock_uom="Hộp",
                     custom_batch_prefix="CU", custom_sp_cong_bo=None, shelf_life_in_days=0),
        "TP-KHAC": Doc(name="TP-KHAC", item_name="Mã khác", stock_uom="Hộp",
                       custom_batch_prefix="SEN", custom_sp_cong_bo=None, shelf_life_in_days=0)}
SP = {"SPCB-001": Doc(name="SPCB-001", so_cong_bo="01/2023", han_dung_thang=9)}
BATCH = {}
PHIEU = {}
VAI = {"SX Thu Kho"}


class PhieuDoc(Doc):
    def gop_trung_lo(self):          # D218: validate gọi qua self — Doc giả không kế thừa controller
        return P.SXPhieuNhapTP.gop_trung_lo(self)

    def save(self):
        for i, r in enumerate(self["dong"], 1):
            r["idx"] = i
        P.SXPhieuNhapTP.validate(self)
        PHIEU[self["name"]] = PhieuDoc(self, dong=[Doc(r) for r in self["dong"]])
        return self


class BatchDoc(Doc):
    def insert(self):
        self["name"] = self["batch_id"]
        BATCH[self["name"]] = dict(self, expiry_date=self.get("expiry_date"),
                                   manufacturing_date=self.get("manufacturing_date"))
        return self


def _khop(h, f):
    for k, v in (f or {}).items():
        x = h.get(k)
        if isinstance(v, tuple):
            op, m = v
            if op == "in" and x not in m:
                return False
            if op == "is" and ((m == "set") != bool(x)):
                return False
            if op == ">" and not (float(x or 0) > m):
                return False
            if op == "<=" and not (float(x or 0) <= m):
                return False
        elif x != v:
            return False
    return True


def get_all(dt_, filters=None, fields=None, pluck=None, **k):
    nguon = {"Item": ITEM, "SX San Pham Cong Bo": SP, "Batch": BATCH}.get(dt_)
    if nguon is None:
        return []
    ra = [Doc(x) for x in nguon.values() if _khop(x, filters)]
    if k.get("limit"):                   # như Frappe: `limit` cắt số dòng (D258 — dọn lô không được dính mức này)
        ra = ra[:int(k["limit"])]
    return [x.get(pluck) for x in ra] if pluck else ra


def get_value(dt_, f, field=None, as_dict=False, **k):
    nguon = {"Item": ITEM, "Batch": BATCH}.get(dt_, {})
    x = nguon.get(f) if isinstance(f, str) else next(
        (v for v in nguon.values() if _khop(v, f)), None)
    if not x:
        return None
    if isinstance(field, list):
        return Doc({c: x.get(c) for c in field}) if as_dict else tuple(x.get(c) for c in field)
    return x.get(field)


def exists(dt_, f=None):
    if dt_ == "Batch":
        return f in BATCH if isinstance(f, str) else False
    if dt_ == "Item" and isinstance(f, dict):
        return any(_khop(x, {k: v for k, v in f.items() if k != "name"})
                   and x["name"] != f.get("name", (None, None))[1] for x in ITEM.values())
    return False


def set_value(dt_, n, k, v=None, **kw):
    {"Batch": BATCH, "Item": ITEM}[dt_][n].update(k if isinstance(k, dict) else {k: v})


def _gd(x=None):
    return x if isinstance(x, dt.date) else dt.date.fromisoformat(str(x)[:10])


def _add_months(d, n):
    d = _gd(d)
    t = d.month - 1 + n
    y, m = d.year + t // 12, t % 12 + 1
    return dt.date(y, m, min(d.day, calendar.monthrange(y, m)[1]))


frappe = types.ModuleType("frappe")
frappe.throw = lambda m, e=None, title=None: (_ for _ in ()).throw(Loi(str(m)))
frappe.whitelist = lambda *a, **k: (lambda f: f)
frappe.PermissionError = type("PermissionError", (Loi,), {})
frappe.msgprint = lambda *a, **k: None
frappe.session = types.SimpleNamespace(user="thukho@x")
frappe.get_roles = lambda u=None: list(VAI)
frappe.get_all = get_all
frappe.get_doc = lambda d, n=None: (BatchDoc(d) if isinstance(d, dict)
                                    else PhieuDoc(PHIEU[n], dong=[Doc(r) for r in PHIEU[n]["dong"]]))
frappe.get_meta = lambda d: types.SimpleNamespace(get_field=lambda f: True, has_field=lambda f: True)
frappe.get_cached_value = lambda d, n, f=None: (ITEM.get(n) or {}).get(f) if d == "Item" else None
frappe.get_cached_doc = lambda d: Doc(kho_tp="TP", cong_ty="C", kho_nvl="NVL", nhom_tp=[])
frappe.local = types.SimpleNamespace()
frappe.log_error = lambda **k: None
frappe.db = types.SimpleNamespace(get_value=get_value, set_value=set_value, exists=exists,
                                  count=lambda dt_, f=None: len(get_all(dt_, f)))
frappe.__dict__["_"] = lambda s: s
fu = types.ModuleType("frappe.utils")
fu.flt = lambda v, p=None: round(float(v or 0), p) if p is not None else float(v or 0)
fu.cint = lambda v: int(float(v or 0))
fu.getdate = _gd
fu.nowdate = lambda: "2026-10-08"
fu.add_days = lambda d, n: _gd(d) + dt.timedelta(days=n)
fu.add_months = _add_months
fu.now_datetime = lambda: "2026-10-08 10:00:00"
fu.formatdate = lambda d: str(d)
frappe.utils = fu
sys.modules["frappe"] = frappe
sys.modules["frappe.utils"] = fu
mdl = types.ModuleType("frappe.model"); mdl.__path__ = []
dm = types.ModuleType("frappe.model.document"); dm.Document = Doc
sys.modules["frappe.model"] = mdl
sys.modules["frappe.model.document"] = dm
for g in ("sx", "sx.api", "sx.config", "sx.sx", "sx.sx.doctype"):
    m = types.ModuleType(g); m.__path__ = []; sys.modules[g] = m


def nap(ten, p):
    sp = importlib.util.spec_from_file_location(ten, p)
    mo = importlib.util.module_from_spec(sp)
    sys.modules[ten] = mo
    sp.loader.exec_module(mo)
    return mo


R = nap("sx.config.roles", "sx/config/roles.py")
U = nap("sx.utils", "sx/utils.py")
U.items_tp = lambda fields=None, **k: [Doc(x) for x in ITEM.values() if x["name"] != "TP-KHAC"]
U.get_bom_active = lambda i: "BOM-" + i
M = nap("sx.api.mfg", "sx/api/mfg.py")
M.dam_bao_quan_ly_lo = lambda item: True
# D261: lô chờ — phiếu nhập kho TP duyệt gọi trả nợ, huỷ gọi huỷ phiếu trả (ghi lại để kiểm)
_lc = types.ModuleType("sx.api.lo_cho")
_lc.TRA, _lc.HUY = [], []
_lc.tra_sau_nhap = lambda p, ds: _lc.TRA.append((p.name, list(ds))) or []
_lc.huy_tra_tu = lambda dt, ten: _lc.HUY.append((dt, ten)) and 0
_lc.TRA_TU = {}
_lc.so_tra_tu = lambda dt, ten: dict(_lc.TRA_TU)
sys.modules["sx.api.lo_cho"] = _lc
K = nap("sx.api.khotp", "sx/api/khotp.py")
P = nap("sx.sx.doctype.sx_phieu_nhap_tp.sx_phieu_nhap_tp",
        "sx/sx/doctype/sx_phieu_nhap_tp/sx_phieu_nhap_tp.py")
L = nap("sx.api.lohsd", "sx/api/lohsd.py")
K.vuot_so_cham = lambda *a, **k: {}
K._uom_cua = lambda *a, **k: []
P.SXPhieuNhapTP.kiem_tran_da_cham = lambda self: None
P.SXPhieuNhapTP.kiem_ton_nguyen_lieu = lambda self: None
ch = types.ModuleType("sx.api.chot"); ch._kho_nguon = lambda i, s: "NVL"
sys.modules["sx.api.chot"] = ch
# D137 (W08): chốt BM.08.04 có test riêng (test-xuatxuong) — ở đây coi như tắt.
_xx = types.ModuleType("sx.api.xuatxuong")
_xx.chan_nhap_kho = lambda phieu: None
_xx._bat = lambda s=None: False
_xx.tu_ngay = lambda s=None: None
_xx.trang_thai_cac_lo = lambda cap: {}
sys.modules["sx.api.xuatxuong"] = _xx

hong = 0


def kiem(ten, dk, ct=""):
    global hong
    if not dk:
        hong += 1
    print(f"  {'ok  ' if dk else 'HỎNG'} {ten}{(' — ' + str(ct)) if ct else ''}")


def thu(fn):
    try:
        return fn(), None
    except Loi as e:
        return None, str(e)


print("-- mã lô theo HSD --")
kiem("(sản phẩm, HSD) → {prefix}-HSD{DDMMYY}", U.ma_lo_hsd("TP-SEN", "2027-07-08") == "SEN-HSD080727",
     U.ma_lo_hsd("TP-SEN", "2027-07-08"))
BATCH["SEN-HSD080727"] = {"name": "SEN-HSD080727", "item": "TP-SEN"}
kiem("lô đã có của CHÍNH mã đó → dùng lại (cùng HSD = cùng lô)",
     U.ma_lo_hsd("TP-SEN", "2027-07-08") == "SEN-HSD080727")
kiem("trùng mã lô của mặt hàng KHÁC (prefix trùng) → thêm -2",
     U.ma_lo_hsd("TP-KHAC", "2027-07-08") == "SEN-HSD080727-2")
BATCH.clear()
kiem("nhận ra lô theo HSD", U.la_lo_hsd("SEN-HSD080727") and not U.la_lo_hsd("SEN-081026"))

print("\n-- vừa vào hộp chia theo HSD (ngày đóng hộp → HSD) --")
CHAM = [("2026-10-01", "TP-SEN", 100), ("2026-10-02", "TP-SEN", 50), ("2026-10-03", "TP-SEN", 80),
        ("2026-10-02", "TP-CU", 20)]
K._cham_theo_ngay = lambda tu, den, items: [(_gd(d), i, so) for d, i, so in CHAM if i in items]
K.tran_con_lai = lambda tu, den, tru=None: {"TP-SEN": 110.0, "TP-CU": 20.0}
c = K.con_theo_hsd("2026-09-09", "2026-10-08")
kiem("phần còn lại gán cho ngày đóng MỚI NHẤT trước (đã nhận = hàng đóng trước)",
     [(g["nsx"], g["con"]) for g in c["TP-SEN"]] == [("2026-10-02", 30.0), ("2026-10-03", 80.0)],
     c["TP-SEN"])
kiem("mỗi ngày đóng một HSD = ngày + 9 tháng (theo lịch)",
     [g["hsd"] for g in c["TP-SEN"]] == ["2027-07-02", "2027-07-03"])
kiem("mã chưa khai hạn dùng → một nhóm, HSD None (thủ kho gõ theo bao bì)",
     [(g["hsd"], g["con"]) for g in c["TP-CU"]] == [(None, 20.0)])

print("\n-- tải từ vào hộp: mỗi HSD một dòng --")
PHIEU["PN-1"] = PhieuDoc(name="PN-1", docstatus=0, ngay="2026-10-08", kho_dich="TP", dong=[
    Doc(item="TP-SEN", ten="Bánh sen", so_lap=80, so_dem=75, hsd="2027-07-03", idx=1),
    Doc(item="TP-CU", ten="Bánh cũ", so_lap=20, so_dem=20, hsd="2027-05-01", idx=2),
    Doc(item="TP-TRA", ten="Hàng trả về", so_lap=3, so_dem=3, hsd="2027-01-01", idx=3)])
ct = K.tai_tu_vao_hop("PN-1")
dong = [(x["item"], x["hsd"], x["so_lap"], x["so_dem"]) for x in ct["dong"]]
kiem("bánh sen thành HAI dòng theo HSD", [d for d in dong if d[0] == "TP-SEN"]
     == [("TP-SEN", "2027-07-02", 30, 30), ("TP-SEN", "2027-07-03", 80, 75)], dong)
kiem("số thủ kho đã đếm giữ theo (mã, HSD) — 75 của dòng HSD 03/07",
     ("TP-SEN", "2027-07-03", 80, 75) in dong)
kiem("mã chưa khai hạn dùng: HSD thủ kho đã gõ được giữ", ("TP-CU", "2027-05-01", 20, 20) in dong)
kiem("dòng không có trong bảng chấm (hàng trả về) sống sót", any(d[0] == "TP-TRA" for d in dong))

print("\n-- sửa phiếu: số người lập theo (mã, HSD) --")
VAI.clear(); VAI.add("SX Thu Kho")
ct = K.sua_phieu("PN-1", json.dumps([
    {"item": "TP-SEN", "so_dem": 29, "hsd": "2027-07-02"},
    {"item": "TP-SEN", "so_dem": 70, "hsd": "2027-07-03"}]))
d = {x["hsd"]: x for x in ct["dong"]}
kiem("thủ kho sửa số đếm → số người lập GIỮ đúng dòng (30 / 80)",
     (d["2027-07-02"]["so_lap"], d["2027-07-03"]["so_lap"]) == (30, 80),
     [(x["hsd"], x["so_lap"], x["so_dem"]) for x in ct["dong"]])
ct = K.sua_phieu("PN-1", json.dumps([
    {"item": "TP-SEN", "so_lap": 30, "so_dem": 29, "hsd": "2027-07-02"},
    {"item": "TP-SEN", "so_lap": 80, "so_dem": 70, "hsd": "2027-07-03"},
    {"item": "TP-SEN", "so_lap": 6, "so_dem": 6, "hsd": "2027-07-03"}]))
kiem("D218: máy chưa cập nhật gửi lên hai dòng cùng (mã, HSD) → phiếu lưu MỘT dòng (80 + 6 / 70 + 6)",
     [(x["hsd"], x["so_lap"], x["so_dem"]) for x in ct["dong"]] == [("2027-07-02", 30, 29), ("2027-07-03", 86, 76)],
     [(x["hsd"], x["so_lap"], x["so_dem"]) for x in ct["dong"]])

print("\n-- D218: dòng trùng (mã, HSD) tự gộp lúc lưu --")
K._uom_cua = lambda *a, **k: [{"uom": "Thùng", "he_so": 12.0}, {"uom": "Hộp", "he_so": 1.0}]


def ct_uom(*ds):
    return json.dumps([{"uom": u, "sl": sl, "he_so": h} for u, sl, h in ds], ensure_ascii=False)


p = P.SXPhieuNhapTP(name="PN-9", docstatus=0, ngay="2026-10-08", kho_dich="TP", dong=[
    Doc(item="TP-SEN", ten="Bánh sen", dvt="Hộp", so_lap=27, so_dem=25, hsd="2027-07-02", idx=1,
        lap_uom=ct_uom(("Thùng", 2, 12), ("Hộp", 3, 1)), dem_uom=ct_uom(("Thùng", 2, 12), ("Hộp", 1, 1)),
        ghi_chu="vỡ 2 hộp"),
    Doc(item="TP-CU", ten="Bánh cũ", dvt="Hộp", so_lap=5, so_dem=5, hsd="2027-05-01", idx=2),
    Doc(item="TP-SEN", ten="Bánh sen", dvt="Hộp", so_lap=30, so_dem=31, hsd=dt.date(2027, 7, 2), idx=3,
        ghi_chu="thừa 1"),
    Doc(item="TP-SEN", ten="Bánh sen", dvt="Hộp", so_lap=12, so_dem=12, hsd="2027-07-03", idx=4,
        lap_uom=ct_uom(("Thùng", 1, 12)), dem_uom=ct_uom(("Thùng", 1, 12))),
    Doc(item="TP-SEN", ten="Bánh sen", dvt="Hộp", so_lap=10, so_dem=10, hsd=None, idx=5, ghi_chu="vỡ 2 hộp"),
    Doc(item="TP-SEN", ten="Bánh sen", dvt="Hộp", so_lap=4, so_dem=4, hsd="2027-07-08", idx=6,
        ghi_chu="vỡ 2 hộp"),
    Doc(item="TP-CU", ten="Bánh cũ", dvt="Hộp", so_lap=7, so_dem=7, hsd=None, idx=7),
    Doc(item="TP-CU", ten="Bánh cũ", dvt="Hộp", so_lap=8, so_dem=8, hsd=None, idx=8),
    Doc(item="TP-CU", ten="Bánh cũ", dvt="Hộp", so_lap=2, so_dem=2, hsd="2027-07-03", idx=9)])
P.SXPhieuNhapTP.validate(p)
dong = [(r["idx"], r["item"], str(r.get("hsd")) if r.get("hsd") else None, r["so_lap"], r["so_dem"])
        for r in p["dong"]]
kiem("cùng mã cùng HSD → MỘT dòng ở chỗ dòng đầu: lập 27 + 30 = 57, đếm 25 + 31 = 56 (HSD ngày / chuỗi như nhau)",
     dong[0] == (1, "TP-SEN", "2027-07-02", 57, 56), dong)
kiem("thùng / hộp cộng theo đơn vị; dòng chưa có chi tiết chia tạm ra (30 = 2 thùng 6 hộp, 31 = 2 thùng 7 hộp)",
     json.loads(p["dong"][0]["lap_uom"]) == [{"uom": "Thùng", "sl": 4, "he_so": 12}, {"uom": "Hộp", "sl": 9, "he_so": 1}]
     and json.loads(p["dong"][0]["dem_uom"]) == [{"uom": "Thùng", "sl": 4, "he_so": 12},
                                                 {"uom": "Hộp", "sl": 8, "he_so": 1}],
     (p["dong"][0]["lap_uom"], p["dong"][0]["dem_uom"]))
kiem("chỗ lệch giữ nguyên tổng (−2 + 1 = −1), lý do lệch nối lại", p["dong"][0]["lech"] == -1
     and p["dong"][0]["ghi_chu"] == "vỡ 2 hộp; thừa 1", (p["dong"][0]["lech"], p["dong"][0]["ghi_chu"]))
kiem("HSD trống = HSD mặc định của mã (08/10 + 9 tháng = 08/07/27) → gộp với dòng gõ đúng ngày đó, giữ HSD đã gõ",
     dong[3] == (4, "TP-SEN", "2027-07-08", 14, 14), dong)
kiem("lý do lệch trùng nhau không lặp", p["dong"][3]["ghi_chu"] == "vỡ 2 hộp", p["dong"][3]["ghi_chu"])
kiem("HSD khác → dòng riêng; mã chưa khai hạn dùng mà chưa gõ HSD → chưa biết lô nào, để nguyên hai dòng; "
     "mã KHÁC cùng HSD là lô khác",
     dong[1:3] == [(2, "TP-CU", "2027-05-01", 5, 5), (3, "TP-SEN", "2027-07-03", 12, 12)]
     and dong[4:] == [(5, "TP-CU", None, 7, 7), (6, "TP-CU", None, 8, 8), (7, "TP-CU", "2027-07-03", 2, 2)], dong)
kiem("tổng phiếu không đổi sau gộp (56 + 5 + 12 + 14 + 7 + 8 + 2)", p["tong_dem"] == 104 and p["tong_lech"] == -1,
     (p["tong_dem"], p["tong_lech"]))
_, loi = thu(lambda: P.SXPhieuNhapTP.before_submit(p))
kiem("… hai dòng chưa HSD đó vẫn bị chặn lúc duyệt như cũ", bool(loi) and "Chưa có hạn sử dụng" in loi, loi)
p = P.SXPhieuNhapTP(name="PN-9", docstatus=0, ngay="2026-10-08", kho_dich="TP", dong=[
    Doc(item="TP-SEN", so_lap=1, so_dem=1, hsd="2027-07-02", idx=1, ghi_chu="a" * 100),
    Doc(item="TP-SEN", so_lap=1, so_dem=1, hsd="2027-07-02", idx=2, ghi_chu="b" * 100)])
P.SXPhieuNhapTP.validate(p)
kiem("lý do lệch nối dài quá 140 ký tự (ô Data) → cắt, không làm hỏng lần lưu",
     len(p["dong"]) == 1 and len(p["dong"][0]["ghi_chu"]) == 140, len(p["dong"][0]["ghi_chu"] or ""))
kiem("hai dòng không chi tiết thì chi tiết vẫn trống",
     p["dong"][0]["so_dem"] == 2 and p["dong"][0].get("dem_uom") is None, p["dong"][0])
p = P.SXPhieuNhapTP(name="PN-9", docstatus=0, ngay="2026-10-08", kho_dich="TP", dong=[
    Doc(item="TP-SEN", so_lap=5, so_dem=5, hsd="2027-07-02", idx=1, dem_uom=ct_uom(("Hộp", 5, 1))),
    Doc(item="TP-SEN", so_lap=7, so_dem=7, hsd="2027-07-02", idx=2)])
K._uom_cua = lambda *a, **k: []
P.SXPhieuNhapTP.validate(p)
kiem("mã không có bảng quy đổi: dòng không chi tiết cộng vào ĐƠN VỊ KHO của mã (Hộp 5 + 7 = 12)",
     json.loads(p["dong"][0]["dem_uom"]) == [{"uom": "Hộp", "sl": 12, "he_so": 1}] and p["dong"][0]["so_dem"] == 12,
     p["dong"][0]["dem_uom"])
K._uom_cua = lambda *a, **k: [{"uom": "Thùng", "he_so": 12.0}, {"uom": "Hộp", "he_so": 1.0}]
p = P.SXPhieuNhapTP(name="PN-9", docstatus=0, ngay="2026-10-08", kho_dich="TP", dong=[
    Doc(item="TP-SEN", so_lap=24, so_dem=24, hsd="2027-07-02", idx=1, dem_uom=ct_uom(("Thùng", 2, 12))),
    Doc(item="TP-SEN", so_lap=3, so_dem=0, hsd="2027-07-02", idx=2),
    Doc(item="TP-SEN", so_lap=12, so_dem=12, hsd="2027-07-02", idx=3, lap_uom='{"uom": "Thùng"}', dem_uom="hỏng")])
P.SXPhieuNhapTP.validate(p)
kiem("dòng đếm 0 không đẻ ô \"0 hộp\" trong chi tiết; chi tiết hỏng (không phải danh sách / không đọc được) coi như "
     "chưa có, chia tạm từ tổng", json.loads(p["dong"][0]["dem_uom"]) == [{"uom": "Thùng", "sl": 3, "he_so": 12}]
     and p["dong"][0]["so_dem"] == 36
     and json.loads(p["dong"][0]["lap_uom"]) == [{"uom": "Thùng", "sl": 3, "he_so": 12}, {"uom": "Hộp", "sl": 3, "he_so": 1}]
     and p["dong"][0]["so_lap"] == 39, (p["dong"][0]["lap_uom"], p["dong"][0]["dem_uom"]))

print("\n-- duyệt: một lô mỗi (mã, HSD), NSX = HSD − hạn dùng --")
p = P.SXPhieuNhapTP(name="PN-2", docstatus=0, ngay="2026-10-08", kho_dich="TP", dong=[
    Doc(item="TP-SEN", ten="Bánh sen", so_lap=30, so_dem=30, hsd="2027-07-02", idx=1),
    Doc(item="TP-SEN", ten="Bánh sen", so_lap=80, so_dem=80, hsd="2027-07-02", idx=2),
    Doc(item="TP-SEN", ten="Bánh sen", so_lap=9, so_dem=9, hsd="2027-07-03", idx=3)])
P.SXPhieuNhapTP.validate(p)           # Frappe chạy validate TRƯỚC before_submit
_, loi = thu(lambda: P.SXPhieuNhapTP.before_submit(p))
kiem("D218: hai dòng cùng mã cùng HSD không còn bị chặn — lưu là gộp", loi is None and len(p["dong"]) == 2,
     loi or p["dong"])
SE_SO = []
M.tao_wo = lambda *a, **k: types.SimpleNamespace(name="WO-1")
M.tao_se_manufacture = lambda wo, qty, batch, **k: (SE_SO.append((batch, qty)),
                                                    types.SimpleNamespace(name=f"SE-{batch}"))[1]
P.SXPhieuNhapTP.on_submit(p)
kiem("… duyệt ra MỘT chứng từ 110 hộp cho lô 02/07 (không phải hai phiếu kho 30 + 80), lô 03/07 riêng",
     SE_SO == [("SEN-HSD020727", 110), ("SEN-HSD030727", 9)], SE_SO)
kiem("hai lô theo HSD", sorted(BATCH) == ["SEN-HSD020727", "SEN-HSD030727"], sorted(BATCH))
kiem("NSX = HSD − 9 tháng (02/07/2027 → 02/10/2026), KHÔNG phải ngày nhập 08/10",
     BATCH["SEN-HSD020727"]["manufacturing_date"] == "2026-10-02",
     BATCH["SEN-HSD020727"]["manufacturing_date"])
kiem("HSD ghi vào lô", BATCH["SEN-HSD030727"]["expiry_date"] == "2027-07-03")
p2 = P.SXPhieuNhapTP(name="PN-3", docstatus=0, ngay="2026-10-09", kho_dich="TP", dong=[
    Doc(item="TP-SEN", ten="Bánh sen", so_lap=5, so_dem=5, hsd="2027-07-03", idx=1)])
P.SXPhieuNhapTP.before_submit(p2)
P.SXPhieuNhapTP.on_submit(p2)
kiem("phiếu sau, cùng mã cùng HSD → vào ĐÚNG lô cũ, không đẻ lô mới",
     sorted(BATCH) == ["SEN-HSD020727", "SEN-HSD030727"]
     and json.loads(p2["ds_se"])[-1]["name"] == "SE-SEN-HSD030727")
p3 = P.SXPhieuNhapTP(name="PN-4", docstatus=0, ngay="2026-10-09", kho_dich="TP", dong=[
    Doc(item="TP-CU", ten="Bánh cũ", so_lap=5, so_dem=5, hsd="2027-05-01", idx=1)])
P.SXPhieuNhapTP.before_submit(p3)
P.SXPhieuNhapTP.on_submit(p3)
kiem("mã chưa khai hạn dùng → NSX lấy ngày nhập", BATCH["CU-HSD010527"]["manufacturing_date"]
     == "2026-10-09")

print("\n-- lô cũ chưa có HSD --")
BATCH.clear()
BATCH["SEN-290926"] = {"name": "SEN-290926", "item": "TP-SEN", "item_name": "Bánh sen",
                       "manufacturing_date": "2026-09-29", "expiry_date": None, "batch_qty": 40,
                       "creation": "2026-09-29 10:00:00", "stock_uom": "Hộp"}
BATCH["SEN-150926"] = {"name": "SEN-150926", "item": "TP-SEN", "item_name": "Bánh sen",
                       "manufacturing_date": None, "expiry_date": None, "batch_qty": 0,
                       "creation": "2026-09-15 08:00:00", "stock_uom": "Hộp"}
BATCH["SEN-HSD010727"] = {"name": "SEN-HSD010727", "item": "TP-SEN", "item_name": "Bánh sen",
                          "manufacturing_date": "2026-10-01", "expiry_date": "2027-07-01",
                          "batch_qty": 9, "creation": "2026-10-01", "stock_uom": "Hộp"}
BATCH["BOT-1"] = {"name": "BOT-1", "item": "BOT", "expiry_date": None, "batch_qty": 5,
                  "creation": "2026-10-01"}
ds = L.danh_sach()
kiem("mặc định chỉ lô thành phẩm CÒN TỒN, chưa có HSD", [r["batch"] for r in ds["rows"]] == ["SEN-290926"],
     ds["rows"])
kiem("gợi ý HSD = NSX + 9 tháng", ds["rows"][0]["goi_y"] == "2027-06-29")
kiem("đếm lô đã hết hàng chưa có HSD", ds["het_hang"] == 1)
ds = L.danh_sach(ca_het_hang=1)
kiem("bật 'lô đã hết hàng': thêm lô hết hàng, NSX trống thì lấy ngày tạo lô",
     [(r["batch"], r["nsx"], r["co_nsx"]) for r in ds["rows"]]
     == [("SEN-290926", "2026-09-29", True), ("SEN-150926", "2026-09-15", False)], ds["rows"])
kq = L.dat_hsd(json.dumps([{"batch": "SEN-290926", "hsd": "2027-06-30"},
                           {"batch": "SEN-HSD010727", "hsd": "2028-01-01"},
                           {"batch": "SEN-150926", "hsd": "2026-09-01"},
                           {"batch": "BOT-1", "hsd": "2027-01-01"}]))
kiem("ghi HSD cho lô trống", BATCH["SEN-290926"]["expiry_date"] == "2027-06-30" and kq["xong"] == 1, kq)
kiem("HSD trước ngày tạo lô (lô không có NSX) → từ chối", BATCH["SEN-150926"]["expiry_date"] is None)
kiem("lô đã có HSD → KHÔNG ghi đè", BATCH["SEN-HSD010727"]["expiry_date"] == "2027-07-01")
kiem("không phải thành phẩm → từ chối", BATCH["BOT-1"]["expiry_date"] is None)
kiem("… và nói ra từng lô không ghi được", len(kq["loi"]) == 3, kq["loi"])
VAI.clear(); VAI.add("SX Ghi So")
_, loi = thu(lambda: L.dat_hsd("[]"))
kiem("người ngoài thủ kho / quản lý không dùng được thẻ", loi is not None)
VAI.clear(); VAI.add("SX Thu Kho")
kiem("thẻ có quyền: thủ kho + quản lý", R.CARD_ROLES["lohsd"] == ["SX Thu Kho", "SX Quan Ly"]
     and "lohsd" in R.VIEW_CARDS["nhapkho"] and "lohsd" in R.VIEW_CARDS["quanly"])
sh = open("sx/public/sx/shell.js", encoding="utf-8").read()
kiem("shell biết thẻ lohsd", "lohsd: '/assets/sx/sx/cards/lohsd.js'" in sh)

print("\n-- D258: lô tồn cũ (…-TONCU) không phải lô để ghi HSD --")
kiem("nhận ra lô tồn cũ theo đúng cách sx_kiem_ke đặt tên (kể cả đuôi -2 khi trùng mã khác)",
     [U.la_lo_ton_cu(x) for x in ("SEN-TONCU", "SEN-TONCU-2", "SEN-HSD010727", "TONCU-290926", "SEN-TONCU-X", None)]
     == [True, True, False, False, False, False]
     and 'f"{prefix_lo(item)}-TONCU"' in open("sx/sx/doctype/sx_kiem_ke/sx_kiem_ke.py", encoding="utf-8").read())


def lo(ten, item, sl=0, nsx=None, tao="2026-06-01 08:00:00", hsd=None, **them):
    BATCH[ten] = dict({"name": ten, "item": item, "item_name": ITEM[item]["item_name"] if item in ITEM else item,
                       "manufacturing_date": nsx, "expiry_date": hsd, "batch_qty": sl, "creation": tao,
                       "stock_uom": "Hộp"}, **them)


TON = {}
L.ton_cac_lo = lambda ds: {k: v for k, v in TON.items() if k[0] in ds}
BATCH.clear()
lo("SEN-010626", "TP-SEN")                                             # hết hàng, không NSX → theo ngày tạo lô
lo("SEN-100726", "TP-SEN", nsx="2026-07-10", tao="2026-07-11 09:00:00", description="ghi chú cũ")
lo("SEN-200826", "TP-SEN", sl=12, nsx="2026-08-20")                    # còn hàng ở Kho TP
lo("SEN-250826", "TP-SEN", sl=0, nsx="2026-08-25")                     # ô batch_qty ghi 0 mà sổ kho còn ở cửa hàng
lo("SEN-260826", "TP-SEN", sl=5, nsx="2026-08-26")                     # sổ kho hết mà ô batch_qty còn 5
lo("SEN-270826", "TP-SEN", sl=0, nsx="2026-08-27")                     # +4 ở kho này, −4 ở kho kia
lo("CU-010626", "TP-CU")                                               # mã chưa khai hạn dùng
lo("SEN-TONCU", "TP-SEN", sl=30, tao="2026-10-14 15:00:00")            # lô tồn cũ còn hàng ở cửa hàng
lo("CU-TONCU-2", "TP-CU", sl=0, tao="2026-10-14 15:00:00")             # lô tồn cũ đã hết
lo("SEN-HSD010727", "TP-SEN", sl=0, nsx="2026-10-01", hsd="2027-07-01")
lo("KHAC-010626", "TP-KHAC")                                           # không phải thành phẩm (items_tp bỏ)
lo("SEN-CHO", "TP-SEN", sl=0, tao="2026-10-15 09:00:00")              # D261 lô chờ (luôn về 0)
lo("CU-CHO-2", "TP-CU", sl=0, tao="2026-10-15 09:00:00")               # D261 lô chờ, đuôi -2
BATCH["BOT-1"] = {"name": "BOT-1", "item": "BOT", "expiry_date": None, "batch_qty": 0, "creation": "2026-06-01"}
TON.update({("SEN-100726", "TP"): 0.0, ("SEN-200826", "TP"): 12.0, ("SEN-250826", "CH Tuệ Tĩnh"): 3.0,
            ("SEN-270826", "TP"): 4.0, ("SEN-270826", "Xưởng"): -4.0, ("SEN-TONCU", "CH Tuệ Tĩnh"): 30.0})
ds = L.danh_sach(ca_het_hang=1)
kiem("thẻ: lô tồn cũ KHÔNG nằm trong danh sách (còn hàng lẫn hết hàng), không tính vào số lô đã hết hàng",
     not [r for r in ds["rows"] if "TONCU" in r["batch"]] and len(ds["rows"]) == 7 and ds["het_hang"] == 5
     and ds["con_ton"] == 2, [(r["batch"], r["ton"]) for r in ds["rows"]])
kiem("… và thẻ biết có 1 lô tồn cũ còn hàng để nói rõ (lô tồn cũ đã hết thì thôi)", ds["ton_cu"] == 1
     and L.danh_sach()["ton_cu"] == 1 and [r["batch"] for r in L.danh_sach()["rows"]] == ["SEN-200826", "SEN-260826"])
kq = L.dat_hsd(json.dumps([{"batch": "SEN-TONCU", "hsd": "2027-07-14"}, {"batch": "CU-TONCU-2", "hsd": "2027-07-14"}]))
kiem("GHI HSD lên lô tồn cũ: từ chối, nói rõ vì sao — tới ngày đó ERPNext coi cả lô hết hạn, cửa hàng không bán được",
     kq["xong"] == 0 and len(kq["loi"]) == 2 and "lô tồn cũ" in kq["loi"][0]
     and BATCH["SEN-TONCU"]["expiry_date"] is None and BATCH["CU-TONCU-2"]["expiry_date"] is None, kq)

kiem("D261: lô chờ (…-CHO, …-CHO-2) nhận ra đúng; lô thường / tên chứa CHO ở giữa thì không",
     [U.la_lo_cho(x) for x in ("SEN-CHO", "SEN-CHO-2", "SEN-CHOX", "CHO-010626", "SEN-HSD010727", None)]
     == [True, True, False, False, False, False])
kiem("… lô chờ KHÔNG nằm trong danh sách thẻ, không tính vào số lô đã hết hàng",
     not [r for r in L.danh_sach(ca_het_hang=1)["rows"] if "CHO" in r["batch"]], "")
kq = L.dat_hsd(json.dumps([{"batch": "SEN-CHO", "hsd": "2027-07-14"}]))
kiem("… GHI HSD lên lô chờ: từ chối, nói rõ là lô chờ", kq["xong"] == 0 and "lô chờ" in kq["loi"][0]
     and BATCH["SEN-CHO"]["expiry_date"] is None, kq)

print("\n-- D258: dọn lô đã hết hàng — xem trước --")
anh = json.dumps(BATCH, sort_keys=True, default=str)
x = L.don_xem()
ten = {k: [r["batch"] for r in v] for k, v in x.items()}
kiem("chia đúng 5 nhóm; lô đã có HSD, lô không phải thành phẩm, lô chờ (D261) không nằm nhóm nào",
     ten == {"ghi": ["SEN-010626", "SEN-100726"], "tay": ["CU-010626"],
             "con": ["SEN-200826", "SEN-250826", "SEN-260826"], "am": ["SEN-270826"],
             "ton_cu": ["SEN-TONCU", "CU-TONCU-2"]}, ten)
g = {r["batch"]: r for k in x for r in x[k]}
kiem("HSD ước tính = NSX + 9 tháng; lô không có NSX thì theo ngày tạo lô và nói rõ là ngày nhập",
     (g["SEN-100726"]["hsd"], g["SEN-100726"]["nsx"], g["SEN-100726"]["co_nsx"]) == ("2027-04-10", "2026-07-10", True)
     and (g["SEN-010626"]["hsd"], g["SEN-010626"]["nsx"], g["SEN-010626"]["co_nsx"]) == ("2027-03-01", "2026-06-01", False),
     (g["SEN-100726"], g["SEN-010626"]))
kiem("\"hết hàng\" theo SỔ KHO từng kho: ô batch_qty ghi 0 mà cửa hàng còn 3 → còn hàng, kể tên kho",
     g["SEN-250826"]["kho"] == [{"kho": "CH Tuệ Tĩnh", "so": 3.0}] and g["SEN-250826"]["hsd"] is None)
kiem("… sổ kho hết mà ô batch_qty còn 5 (hai số lệch) → cũng coi là còn hàng, không đụng",
     g["SEN-260826"]["kho"] == [{"kho": "", "so": 5.0}])
kiem("… +4 kho này −4 kho kia (tổng 0) → nhóm âm, kể cả hai kho", g["SEN-270826"]["kho"]
     == [{"kho": "TP", "so": 4.0}, {"kho": "Xưởng", "so": -4.0}])
kiem("mã chưa khai hạn dùng: không bịa HSD", g["CU-010626"]["hsd"] is None)
kiem("lô tồn cũ: kèm tồn từng kho để người xem biết hàng nằm đâu", g["SEN-TONCU"]["kho"]
     == [{"kho": "CH Tuệ Tĩnh", "so": 30.0}] and g["CU-TONCU-2"]["kho"] == [])
kiem("mỗi dòng đủ đúng các ô thẻ đọc (test-donlo.mjs dựng dữ liệu theo đúng bộ này)",
     all(set(r) == {"batch", "item", "ten", "dvt", "nsx", "co_nsx", "hsd", "kho"} for r in g.values())
     and set(x) == {"ghi", "tay", "con", "am", "ton_cu"})
kiem("xem trước KHÔNG ghi gì", json.dumps(BATCH, sort_keys=True, default=str) == anh)

print("\n-- D258: dọn --")
VAI.clear(); VAI.add("SX Ghi So")
loi_xem, loi_don = thu(L.don_xem)[1], thu(L.don)[1]
kiem("người ngoài thủ kho / quản lý: xem trước lẫn dọn đều bị chặn (đang CÓ lô dọn được), không ghi gì",
     loi_xem is not None and loi_don is not None and json.dumps(BATCH, sort_keys=True, default=str) == anh,
     (loi_xem, loi_don))
VAI.clear(); VAI.add("SX Thu Kho")
TON[("SEN-010626", "TP")] = 2.0                 # giữa lúc xem và lúc bấm: lô này có hàng trở lại (trả hàng)
kq = L.don()
kiem("dọn tính lại lúc bấm: lô vừa có hàng trở lại KHÔNG bị ghi, lô kia ghi đúng HSD ước tính",
     kq["xong"] == 1 and kq["lo"] == ["SEN-100726"] and BATCH["SEN-100726"]["expiry_date"] == "2027-04-10"
     and BATCH["SEN-010626"]["expiry_date"] is None, kq)
kiem("… trên lô ghi rõ là số ƯỚC TÍNH (ngày dọn, ai dọn, tính từ đâu), ghi chú cũ của lô giữ nguyên",
     BATCH["SEN-100726"]["description"].startswith("ghi chú cũ\nHSD ước tính lúc dọn lô 08/10/2026 (thukho@x): "
                                                    "NSX 10/07/2026 + hạn dùng"), BATCH["SEN-100726"]["description"].replace("\n", " | "))
kiem("… báo lại số lô còn nằm ở từng nhóm chưa dọn được", kq["con_lai"] == {"tay": 1, "con": 4, "am": 1, "ton_cu": 2}, kq)
kiem("không đụng: lô còn hàng, lô âm, mã chưa khai hạn dùng, lô tồn cũ, lô đã có HSD, lô không phải thành phẩm",
     all(BATCH[b]["expiry_date"] is None and not BATCH[b].get("description") for b in (
         "SEN-200826", "SEN-250826", "SEN-260826", "SEN-270826", "CU-010626", "SEN-TONCU", "CU-TONCU-2",
         "KHAC-010626", "BOT-1", "SEN-CHO", "CU-CHO-2")) and BATCH["SEN-HSD010727"]["expiry_date"] == "2027-07-01")
del TON[("SEN-010626", "TP")]
kq = L.don()
kiem("hàng ra hết rồi dọn lại: lô đó được ghi, ghi chú nói tính từ NGÀY NHẬP (lô không có NSX)",
     kq["lo"] == ["SEN-010626"] and BATCH["SEN-010626"]["expiry_date"] == "2027-03-01"
     and "ngày nhập 01/06/2026" in BATCH["SEN-010626"]["description"], kq)
truoc = json.dumps(BATCH, sort_keys=True, default=str)
kq = L.don()
kiem("bấm dọn lần nữa: không còn gì để ghi, không ghi đè, không nối thêm ghi chú",
     kq["xong"] == 0 and kq["lo"] == [] and json.dumps(BATCH, sort_keys=True, default=str) == truoc)
kiem("dọn xong thẻ còn đúng các lô phải làm tay (mã chưa khai hạn dùng, lô sổ kho còn hàng / đang âm) + 2 lô còn tồn",
     L.danh_sach()["het_hang"] == 3 and L.danh_sach()["con_ton"] == 2
     and [r["batch"] for r in L.danh_sach(ca_het_hang=1)["rows"] if r["ton"] <= 0] == ["CU-010626", "SEN-250826", "SEN-270826"])

BATCH.clear(); TON.clear()
for i in range(620):
    lo(f"SEN-X{i:03d}", "TP-SEN", tao="2025-11-01 08:00:00")
kiem("danh sách của thẻ dừng ở 500 dòng, nhưng dọn thì làm HẾT 620 lô (không dính mức 500)",
     len(L.danh_sach(ca_het_hang=1)["rows"]) == 500 and L.danh_sach()["het_hang"] == 620
     and L.don()["xong"] == 620 and all(b["expiry_date"] == "2026-08-01" for b in BATCH.values())
     and L.danh_sach()["het_hang"] == 0)
kiem("HSD ước tính đã qua (lô cũ từ năm trước) vẫn ghi — lô hết hàng, chỉ để truy xuất", BATCH["SEN-X000"]["expiry_date"]
     == "2026-08-01")
BATCH.clear(); TON.clear()
# Không có mã thành phẩm nào (site mới / chưa gắn nhóm): bộ lọc `item in []` trên Frappe thật là chuyện may rủi —
# phải dừng TRƯỚC khi hỏi bảng Batch, không được vơ lô của mã khác vào dọn.
lo("NL-010626", "NL-BOT", tao="2025-11-01 08:00:00")
_tp_cu, _ga_cu = U.items_tp, frappe.get_all
L.items_tp = lambda fields=None, **k: []
hoi = []
frappe.get_all = lambda dt_, *a, **k: (hoi.append(dt_), _ga_cu(dt_, *a, **k))[1]
rong = L.don_xem()
kq0 = L.don()
frappe.get_all = _ga_cu
L.items_tp = _tp_cu
kiem("không có mã thành phẩm nào: xem trước rỗng cả 5 nhóm, dọn 0 lô, KHÔNG hỏi bảng Batch, lô của mã khác nguyên",
     all(rong[k] == [] for k in ("ghi", "tay", "con", "am", "ton_cu")) and kq0["xong"] == 0
     and "Batch" not in hoi and not BATCH["NL-010626"].get("expiry_date"), f"{rong} {kq0} {hoi}")
BATCH.clear()

print("\n-- màn nhập kho: mỗi (mã, HSD) một dòng --")
js = open("sx/public/sx/cards/nhapkhotp.js", encoding="utf-8").read()
# D153: hỏi "sửa dòng nào / + DÒNG HSD KHÁC" bỏ — chọn mã là vào thẳng bàn số; hành vi chạy thật ở
# scripts/test-sohsd.mjs, đây chỉ soát dây nối.
kiem("D218: chọn mã là mở dòng mới; dòng đang có là ô bấm trên bàn số; trùng HSD thì cộng vào, không chặn",
     "function themItem(item)" in js and "daCo: khac.map(" in js and "congVao: true" in js
     and "function gopDong(dich, x)" in js and "kiemLuu: (tong, h)" not in js)
kiem("bấm 'vừa vào hộp' thêm đủ các dòng theo HSD", "function themTuVaoHop(d)" in js
     and "chiaCua(d)" in js)
kiem("tổng 'đã ghi' của một mã cộng mọi dòng của mã", "rows || []).filter((x) => x.item === d.item)" in js)
tx = open("sx/public/sx/cards/truyxuat.js", encoding="utf-8").read()
kiem("truy xuất: lô thành phẩm hiện HSD thay mã lô (ẩn mã lô)",
     "x.la_tp && x.hsd" in tx and "l.la_tp && l.hsd" in tx)

print()
if hong:
    print(f"LOHSD-HỎNG ({hong})")
    sys.exit(1)
print("LOHSD-OK")
