"""D270 — phiếu CHUYỂN KHO thiếu lô / thiếu hàng: chia lô, phần thiếu vào lô chờ, lô mới về thì đổi lô chờ ở kho nhận.

Nạp sx/api/pos_lo.py + sx/api/lo_cho.py THẬT, chạy qua đúng danh sách hook của sx/hooks.py. Phía ERPNext giả: Stock Entry
đi đủ các bước gửi / huỷ (before_validate → validate đặt giờ, tự dựng gói lô cho dòng trống lô → before_submit → ghi sổ →
on_submit; before_cancel → đảo sổ → on_cancel), sổ kho theo LÔ — lô nào âm là văng lỗi như ERPNext, gói lô nhiều lô, hoá đơn
bán đi qua chia_lo. Cuối bài: chạy ngẫu nhiên nhiều kho, mỗi bước đối chiếu với số hộp THẬT.

Hỏng im lặng ở đây: lấy lô thu hồi / lô chờ đem chuyển; lô chờ nằm lại kho nhận mãi; trả nợ hai lần; huỷ phiếu mà lô chờ,
nợ không về như cũ; nợ và tồn mỗi kho lệch số hộp thật.
Chạy: python3 scripts/test-chuyenkho.py   (verify.sh gọi sẵn)
"""

import copy
import importlib.util
import os
import random
import re
import sys
import types
from collections import OrderedDict
from datetime import date, datetime, timedelta

os.chdir(os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
hong = 0


def kiem(ten, dk, ct=""):
    global hong
    if not dk:
        hong += 1
    print(f"  {'ok  ' if dk else 'HỎNG'} {ten}{(' — ' + str(ct)) if (ct != '' and not dk) else ''}")


class _dict(dict):
    def __getattr__(self, k):
        if k.startswith("__"):
            raise AttributeError(k)
        return self.get(k)

    def __setattr__(self, k, v):
        self[k] = v


class Loi(Exception):
    pass


def flt(v, p=None):
    v = float(v or 0)
    return round(v, p) if p is not None else v


S = _dict()
KHO_TRA, KHO_CL = "Hàng trả về", "Cách ly"


def lam_moi():
    S.se, S.so, S.goi, S.lo, S.ban = OrderedDict(), [], {}, {}, OrderedDict()
    S.n, S.nay = 0, datetime(2026, 12, 30, 19, 0, 0)
    S.diem, S.msg = {}, []
    S.thu_hoi, S.chua_duyet, S.het_han = set(), set(), set()
    S.bat = 1
    S.loi = None                 # hàm (phiếu) → True: submit văng lỗi


def gio():
    S.nay += timedelta(seconds=1)
    return S.nay


def ton(item, kho, lo=None):
    return round(sum(x.qty for x in S.so if x.item == item and x.kho == kho and (lo is None or x.lo == lo)), 6)


def cac_lo(item, kho):
    return {x.lo for x in S.so if x.item == item and x.kho == kho}


def ghi(ct, item, kho, lo, qty):
    S.so.append(_dict(ct=ct, item=item, kho=kho, lo=lo, qty=qty))
    if ton(item, kho, lo) < -1e-6:
        raise Loi(f"The Batch {lo} of an item {item} has negative stock in the warehouse {kho}")


def dao(ct):
    bo = [x for x in S.so if x.ct == ct]
    S.so = [x for x in S.so if x.ct != ct]
    for x in bo:
        if ton(x.item, x.kho, x.lo) < -1e-6:
            raise Loi(f"huỷ {ct}: lô {x.lo} ở {x.kho} âm")


def get_available_batches(kw):
    item, kho = kw["item_code"], kw["warehouse"]
    co = [(b, ton(item, kho, b)) for b in cac_lo(item, kho) if ton(item, kho, b) > 1e-9 and b not in S.het_han]
    return OrderedDict(sorted(co, key=lambda x: (str((S.lo.get(x[0]) or {}).get("expiry_date") or "9999"), x[0])))


def cac_lo_cua_dong(r, kho):
    """[(lô, số)] mà ERPNext sẽ xuất cho dòng: gói lô, ô lô, hoặc tự bốc theo thứ tự của nó — FIFO thì lô chờ có thể đứng
    trước lô mới nhập, nên ở đây cho lô chờ đứng ĐẦU (ca xấu nhất)."""
    can = flt(flt(r.qty) * (flt(r.conversion_factor) or 1), 3)
    if r.serial_and_batch_bundle:
        g = S.goi[r.serial_and_batch_bundle]
        assert g["warehouse"] == kho, "gói lô khác kho"
        # make_serial_and_batch_bundle_for_outward: lệch dù rất ít là ERPNext chia lại lô của gói
        assert abs(sum(g["batches"].values()) - can) < 1e-9, "gói lô lệch số lượng"
        return list(g["batches"].items())
    if r.batch_no:
        return [(r.batch_no, can)]
    ra = []
    for b, q in sorted(get_available_batches({"item_code": r.item_code, "warehouse": kho}).items(), key=lambda x: "-CHO" not in x[0]):
        s = min(q, can)
        if s > 1e-9:
            ra.append((b, s))
            can -= s
    if can > 1e-6:
        raise Loi(f"ERPNext tự chọn lô: không đủ {r.item_code} ở {kho}")
    return ra


def hook(doc, viec):
    for dt in (doc.doctype,):
        h = HOOKS.get(dt, {}).get(viec) or []
        for d in [h] if isinstance(h, str) else h:
            mo, ham = d.rsplit(".", 1)
            if mo in ("sx.api.pos_lo", "sx.api.lo_cho"):
                getattr(sys.modules[mo], ham)(doc, viec)


class Dong(_dict):
    def precision(self, f):
        assert f == "transfer_qty"
        return 3


class SE(_dict):
    def append(self, k, v):
        self.setdefault(k, []).append(Dong(v, doctype="Stock Entry Detail"))

    def validate_posting_time(self):
        if not self.get("set_posting_time"):
            n = gio()
            self.posting_date, self.posting_time = n.date().isoformat(), n.strftime("%H:%M:%S")

    def insert(self):
        S.n += 1
        self.name, self.docstatus, self.creation = f"STE-{S.n:04d}", 0, S.n
        for i, r in enumerate(self["items"], 1):
            r.update(name=f"{self.name}-r{i}", idx=i, parent=self.name, transfer_qty=flt(r.qty) * (flt(r.conversion_factor) or 1))
        hook(self, "before_validate")          # lưu nháp cũng chạy before_validate
        self.validate_posting_time()
        S.se[self.name] = self
        return self

    def submit(self):
        assert self.docstatus == 0
        self.docstatus = 1
        hook(self, "before_validate")
        self.validate_posting_time()
        for r in self["items"]:                # validate của ERPNext: kho trống thì lấy kho ở đầu phiếu
            r.s_warehouse = r.s_warehouse or (self.from_warehouse if self.purpose != "Material Receipt" else None)
            r.t_warehouse = r.t_warehouse or (self.to_warehouse if self.purpose == "Material Transfer" else None)
        hook(self, "before_submit")
        if S.loi and S.loi(self):
            raise Loi("lỗi thử")
        vao = []
        for r in self["items"]:
            lo = cac_lo_cua_dong(r, r.s_warehouse) if r.s_warehouse else [(r.batch_no, flt(r.qty))]
            for b, q in lo:
                if r.s_warehouse:
                    ghi(self.name, r.item_code, r.s_warehouse, b, -q)
                if r.t_warehouse:
                    vao.append((self.name, r.item_code, r.t_warehouse, b, q))
        for v in vao:
            ghi(*v)
        hook(self, "on_submit")

    def cancel(self):
        assert self.docstatus == 1, (self.name, self.docstatus)
        hook(self, "before_cancel")
        self.docstatus = 2
        dao(self.name)
        hook(self, "on_cancel")


def _khop(h, f):
    for k, v in (f or {}).items():
        x = h.get(k)
        if isinstance(v, tuple):
            op, w = v
            ok = {"like": lambda: re.fullmatch(".*".join(re.escape(p) for p in w.split("%")), str(x or ""), re.S),
                  ">": lambda: (x or 0) > w, "in": lambda: x in w}[op]()
            if not ok:
                return False
        elif x != v:
            return False
    return True


def get_all(dt, filters=None, fields=None, order_by=None, limit=None, **k):
    if dt == "Stock Entry":
        ds = sorted((h for h in S.se.values() if _khop(h, filters)), key=lambda h: (h.posting_date, h.posting_time, h.creation),
                    reverse="desc" in (order_by or ""))
    elif dt == "Stock Entry Detail":
        ds = [r for h in S.se.values() for r in h["items"] if _khop(r, filters)]
    elif dt == "Batch":
        ds = [h for h in (_dict(name=b, **v) for b, v in S.lo.items()) if _khop(h, filters)]
    elif dt == "Item":
        ds = [h for h in (_dict(name=i, item_name=f"Bánh {i}", stock_uom="Hộp") for i in ("SEN", "GIAY", "SERI")) if _khop(h, filters)]
    elif dt == "Stock Ledger Entry":
        ds = [h for h in (_dict(voucher_type="Stock Entry", voucher_no=x.ct, is_cancelled=0, item_code=x.item, warehouse=x.kho,
                                actual_qty=x.qty, batch_no=x.lo) for x in S.so) if _khop(h, filters)]
    elif dt == "Serial and Batch Entry":
        ds = [h for h in (_dict(parent=g, batch_no=b, qty=-q) for g, v in S.goi.items() for b, q in v["batches"].items())
              if _khop(h, filters)]
    else:
        raise AssertionError(dt)
    ds = ds[:limit] if limit else ds
    return [_dict({f: h.get(f) for f in fields}) for h in ds]


def get_value(dt, ten, f, **k):
    if dt == "Stock Entry":
        assert f != "customer_name", "Stock Entry không có cột customer_name"
        return S.se[ten].get(f)
    if dt == "Stock Entry Detail":
        return next((r.get(f) for h in S.se.values() for r in h["items"] if r.name == ten), None)
    if dt == "Batch":
        return (S.lo.get(ten) or {}).get(f)
    if (dt, f) == ("Sales Invoice", "customer_name"):
        return "Đại lý Hà"
    raise AssertionError((dt, ten, f))          # như MariaDB: Stock Entry không có customer_name


def chup():
    return copy.deepcopy({k: S[k] for k in ("se", "so", "goi", "lo", "n")})


def rollback(save_point):
    """Savepoint cùng tên thì cái sau thay cái trước (MariaDB). Giữ nguyên đối tượng phiếu đang chạy dở."""
    cu = copy.deepcopy(S.diem[save_point])
    song = S.se
    S.update(cu)
    for t in S.se:
        moi = dict(S.se[t])
        if t in song:
            song[t].clear()
            song[t].update(moi)
            S.se[t] = song[t]


class SBC:
    def __init__(self, a):
        self.a = a

    def make_serial_and_batch_bundle(self):
        ten = f"GOI-{len(S.goi) + 1}-{S.n}"
        S.goi[ten] = dict(self.a)
        return _dict(name=ten)


frappe = types.ModuleType("frappe")
frappe._dict, frappe._ = _dict, lambda s: s
frappe.get_all, frappe.get_doc = get_all, lambda dt, t: S.se[t]
frappe.new_doc = lambda dt: SE(doctype="Stock Entry", items=[], flags=_dict())
frappe.whitelist = lambda *a, **k: a[0] if a and callable(a[0]) else (lambda f: f)
frappe.msgprint = lambda msg, title=None, indicator=None: S.msg.append(_dict(msg=msg, title=title, indicator=indicator))
frappe.session = _dict(user="ql@x")
frappe.get_cached_value = lambda dt, i, f: int(i != "GIAY") if f == "has_batch_no" else int(i == "SERI")


def throw(m, *a, **k):
    raise Loi(m)


frappe.throw = throw
frappe.db = types.SimpleNamespace(
    get_value=get_value, exists=lambda dt, t: t in S.lo, savepoint=lambda t: S.diem.__setitem__(t, chup()), rollback=rollback,
    set_value=lambda dt, t, v, **k: S.lo[t].update(v))
fu = types.ModuleType("frappe.utils")
fu.flt, fu.cint = flt, lambda v: int(float(v or 0))
fu.get_datetime = lambda x: x if isinstance(x, datetime) else datetime.fromisoformat(str(x))
fu.getdate = lambda x: x if isinstance(x, date) and not isinstance(x, datetime) else datetime.fromisoformat(str(x)[:10]).date()
fu.nowdate = lambda: S.nay.date().isoformat()
frappe.utils = fu
sys.modules.update({"frappe": frappe, "frappe.utils": fu})


def mod(ten, **k):
    m = types.ModuleType(ten)
    m.__path__ = []
    m.__dict__.update(k)
    sys.modules[ten] = m


for g in ("erpnext", "erpnext.stock", "erpnext.stock.doctype", "erpnext.stock.doctype.batch", "sx", "sx.api", "sx.config"):
    mod(g)
mod("erpnext.stock.doctype.batch.batch", get_available_batches=get_available_batches)
mod("erpnext.stock.serial_batch_bundle", SerialBatchCreation=SBC)
mod("erpnext.stock.utils", get_combine_datetime=lambda d, t: f"{d} {t}")
mod("sx.api.mfg", tao_batch=lambda i, b: S.lo.setdefault(b, {"item": i}) is not None and b, gia_von_hien=lambda i, k: 100,
    loai_phieu_kho=lambda p: p)
mod("sx.api.kiemke", so_vn=lambda x: "%g" % x)
mod("sx.config.roles", guard_card=lambda c: None)
mod("sx.api.thuhoi", lo_dang_thu_hoi=lambda ds: {b: 1 for b in ds if b in S.thu_hoi}, _kho=lambda: KHO_TRA, _kho_cach_ly=lambda: KHO_CL)
mod("sx.api.xuatxuong", lo_chua_duyet=lambda ds: {b: 1 for b in ds if b in S.chua_duyet})
mod("sx.utils", get_settings=lambda: _dict(cho_ban_thieu=S.bat, pos_khong_lo=1), prefix_lo=lambda i: i,
    _unique_suffix=lambda g, t: g, items_tp=lambda f: [_dict(name="SEN"), _dict(name="SERI")],
    la_lo_cho=lambda b: bool(re.search(r"-CHO(-\d+)?$", str(b or ""))), la_lo_ton_cu=lambda b: False,
    ton_cac_lo=lambda ds: {(x.lo, x.kho): ton(x.item, x.kho, x.lo) for x in S.so if x.lo in ds})
HK = {}
exec(compile(open("sx/hooks.py", encoding="utf-8").read(), "hooks", "exec"), HK)
HOOKS = HK["doc_events"]
for t in ("lo_cho", "pos_lo"):
    sp = importlib.util.spec_from_file_location(f"sx.api.{t}", f"sx/api/{t}.py")
    m = importlib.util.module_from_spec(sp)
    sys.modules[f"sx.api.{t}"] = m
    sp.loader.exec_module(m)
LC, PL = sys.modules["sx.api.lo_cho"], sys.modules["sx.api.pos_lo"]


def ve(kho, lo, so, item="SEN", hsd=None):
    """Hàng làm ra nhập thẳng vào kho + trả nợ như duyệt phiếu nhập kho TP."""
    S.lo.setdefault(lo, {"item": item, "expiry_date": hsd or f"20{lo[-6:-4]}-{lo[-4:-2]}-{lo[-2:]}"})
    S.n += 1
    pn = f"PN-{S.n}"
    ghi(pn, item, kho, lo, so)
    S.msg = []
    LC.tra_sau_nhap(_dict(doctype="SX Phieu Nhap TP", name=pn, kho_dich=kho), [(item, lo, so)])
    return pn


def chuyen(di, den, *dong, gui=True, **k):
    """Phiếu chuyển kho lập trên Desk: dong = (lô | None, số[, mã]). Gửi hỏng thì quay lui như một request."""
    d = frappe.new_doc("Stock Entry")
    d.update(purpose="Material Transfer", company="RVHG", **k)
    for x in dong:
        d.append("items", {"item_code": x[2] if len(x) > 2 else "SEN", "s_warehouse": di, "t_warehouse": den, "batch_no": x[0],
                           "qty": x[1], "conversion_factor": 1, "use_serial_batch_fields": 1})
    d.insert()
    S.nay += timedelta(minutes=5)              # lưu nháp trước, gửi sau
    S.msg = []
    return thu(d.submit, d) if gui else d


def thu(viec, tra=None):
    S.diem["req"] = chup()
    try:
        viec()
    except Loi as e:
        rollback("req")
        return e
    return tra


def ban(kho, so, lo=None, item="SEN"):
    """Hoá đơn bán trừ kho."""
    S.n += 1
    d = _dict(doctype="Sales Invoice", name=f"SI-{S.n}", update_stock=1, company="RVHG", flags=_dict(), items=[
        _dict(name=f"SI-{S.n}-r1", idx=1, item_code=item, warehouse=kho, batch_no=lo, qty=so, stock_qty=so,
              use_serial_batch_fields=1)])
    n = gio()
    d.posting_date, d.posting_time = n.date().isoformat(), n.strftime("%H:%M:%S")
    PL.chia_lo(d)
    for b, q in cac_lo_cua_dong(d["items"][0], kho):
        ghi(d.name, item, kho, b, -q)
    S.ban[d.name] = d
    return d


def huy_ban(d):
    dao(d.name)
    LC.huy_theo(d)
    S.ban.pop(d.name)


def no(kho=None, item="SEN"):
    return round(sum(x.con for x in LC.so_no(item, kho)), 6)


def that(kho, item="SEN"):
    return round(ton(item, kho) - no(kho, item), 6)


def lo_cua(d, i=0):
    r = d["items"][i]
    return S.goi[r.serial_and_batch_bundle]["batches"] if r.serial_and_batch_bundle else {r.batch_no: r.qty}


CHO = "SEN-CHO"
# ════════════════════════════════════════════════════════
print("-- thiếu LÔ: lấy sang lô khác --")
lam_moi()
ve("HGC", "SEN-260927", 42)
ve("HGC", "SEN-261015", 500)
d = chuyen("HGC", "CH", ("SEN-260927", 100))
kiem("lô đang gắn còn 42, chuyển 100 (ca thật 30/12: thiếu 58) → 42 lô đó + 58 lô kế, gửi được",
     not isinstance(d, Loi) and lo_cua(d) == {"SEN-260927": 42, "SEN-261015": 58}, d)
kiem("… kho nhận có đúng từng lô, không có lô chờ, không nợ", ton("SEN", "CH", "SEN-260927") == 42
     and ton("SEN", "CH", "SEN-261015") == 58 and CHO not in S.lo and no() == 0)
kiem("… báo cam nêu dòng, chữ là CHUYỂN", len(S.msg) == 1 and S.msg[0].indicator == "orange" and "chuyển 100" in S.msg[0].msg
     and "bán 100" not in S.msg[0].msg and S.msg[0].title == "Đã chia lô", S.msg)
g = S.goi[d["items"][0].serial_and_batch_bundle]
kiem("… gói lô xuất, đúng kho đi / phiếu / dòng, giờ ghi sổ là lúc GỬI chứ không phải lúc lưu nháp",
     (g["type_of_transaction"], g["warehouse"], g["voucher_type"], g["voucher_no"], g["voucher_detail_no"])
     == ("Outward", "HGC", "Stock Entry", d.name, f"{d.name}-r1") and g["posting_datetime"][:16] == f"{d.posting_date} {d.posting_time}"[:16], g)
d = chuyen("HGC", "CH", ("SEN-261015", 20))
kiem("lô đủ: để nguyên, không báo gì", d["items"][0].batch_no == "SEN-261015" and not d["items"][0].serial_and_batch_bundle and not S.msg)
d = chuyen("HGC", "CH", ("SEN-261015", 400), ("SEN-261015", 22))
kiem("hai dòng cùng lô vừa khít: để nguyên cả hai", not isinstance(d, Loi) and not S.msg and ton("SEN", "HGC") == 0, d)
lam_moi()
ve("HGC", "SEN-270101", 5)
ve("HGC", "SEN-270201", 50)
d = chuyen("HGC", "CH", ("SEN-270101", 1.33337), gui=False)
d["items"][0].conversion_factor = 12
kiem("chuyển theo thùng lẻ: số trong gói lô tròn đúng như ERPNext tính (1,33337 × 12 = 16)", not isinstance(thu(d.submit, d), Loi)
     and lo_cua(d) == {"SEN-270101": 5, "SEN-270201": 11}, d)
lam_moi()
ve("HGC", "SEN-A270101", 5, item="GIAY")
kiem("mã không quản lý lô: không đụng", chuyen("HGC", "CH", (None, 3, "GIAY"))["items"][0].serial_and_batch_bundle is None)
ve("HGC", "NL-270101", 5, item="SERI")
d = chuyen("HGC", "CH", ("NL-270101", 9, "SERI"))
kiem("mã có số serial: không đụng, ERPNext báo như cũ", isinstance(d, Loi))

print("\n-- lô không được lấy thay --")
lam_moi()
ve("HGC", "SEN-270101", 10)
ve("HGC", "SEN-270201", 50)
ve("HGC", "SEN-270301", 50)
S.thu_hoi, S.chua_duyet = {"SEN-270201"}, {"SEN-270301"}
d = chuyen("HGC", "CH", ("SEN-270101", 30))
kiem("bỏ qua lô đang thu hồi; lô chưa duyệt xuất xưởng vẫn chuyển được", lo_cua(d) == {"SEN-270101": 10, "SEN-270301": 20}, d)
S.het_han = {"SEN-270201"}
S.thu_hoi = set()
d = chuyen("HGC", "CH", ("SEN-270201", 50))
kiem("chuyển hàng HẾT HẠN đi, lô chọn tay còn đủ: đúng lô đó, không đổi sang lô khác", d["items"][0].batch_no == "SEN-270201"
     and ton("SEN", "CH", "SEN-270201") == 50, d)
S.het_han = set()
for di, den in (("HGC", KHO_CL), ("HGC", KHO_TRA)):
    d = chuyen(di, den, ("SEN-270301", 40))
    kiem(f"chuyển sang {den} quá số lô: không lấy lô khác lấp vào — ERPNext báo", isinstance(d, Loi) and "SEN-270301" in str(d), d)
ve(KHO_TRA, "SEN-270101", 3)
kiem("… chuyển ra khỏi kho hàng trả về cũng vậy", isinstance(chuyen(KHO_TRA, "HGC", ("SEN-270101", 9)), Loi))
d = frappe.new_doc("Stock Entry")
d.update(purpose="Material Issue", company="RVHG", from_warehouse="HGC")
d.append("items", {"item_code": "SEN", "s_warehouse": "HGC", "batch_no": "SEN-270301", "qty": 40})
d.insert()
kiem("phiếu xuất dùng / huỷ (không phải chuyển kho): không chia, không lô chờ", isinstance(thu(d.submit, d), Loi) and CHO not in S.lo)

for ten, den, muc in (("cùng một kho", "HGC", "Material Transfer"), ("chuyển đi sản xuất (loại phiếu khác)", "CH", "Material Transfer for Manufacture")):
    d = chuyen("HGC", den, ("SEN-270301", 40), gui=False)
    d.purpose = muc
    kiem(f"{ten}: không chia, không lô chờ", isinstance(thu(d.submit, d), Loi) and CHO not in S.lo and not S.goi.get("x"))
d = chuyen("HGC", "CH", ("SEN-270101", 40), gui=False)
kiem("lưu NHÁP quá số lô: chưa đụng gì (gửi mới chia)", d["items"][0].batch_no == "SEN-270101" and d["items"][0].serial_and_batch_bundle
     is None and CHO not in S.lo and no() == 0)
d.update(docstatus=1, remarks="sx-lo-cho:tra|STE-1|tay|ql@x")
PL.chia_chuyen(d)
kiem("phiếu máy lập để trả nợ: không chia lại", d["items"][0].batch_no == "SEN-270101" and CHO not in S.lo)

print("\n-- thiếu HÀNG: phần thiếu theo lô chờ sang kho nhận --")
lam_moi()
ve("HGC", "SEN-270101", 30)
d = chuyen("HGC", "CH", ("SEN-270101", 100))
kiem("kho đi có 30, chuyển 100 → 30 lô thật + 70 lô chờ", lo_cua(d) == {"SEN-270101": 30, CHO: 70}, d)
kiem("… kho đi: sổ 0, nợ 70, tồn thật −70; kho nhận 100", ton("SEN", "HGC") == 0 and that("HGC") == -70 and that("CH") == 100
     and no("CH") == 0)
n = next(x for x in S.se.values() if (x.remarks or "").startswith("sx-lo-cho:nhap"))
kiem("… phiếu nhập tạm vào KHO ĐI, sớm hơn phiếu chuyển, nói rõ là chuyển", n["items"][0].t_warehouse == "HGC"
     and (n.posting_date, n.posting_time) < (d.posting_date, d.posting_time) and "chuyển SEN" in n.remarks
     and datetime.fromisoformat(f"{d.posting_date} {d.posting_time}") - datetime.fromisoformat(f"{n.posting_date} {n.posting_time}")
     < timedelta(minutes=1), (n.posting_time, d.posting_time))
kiem("… báo: LÔ CHỜ, phần ở kho nhận sẽ tự đổi", S.msg[-1].title == "Chuyển thiếu — lô chờ" and "kho nhận tự đổi" in S.msg[-1].msg, S.msg)
g = LC.danh_sach()["no"]
kiem("… thẻ lô chờ: phiếu chuyển kho, sang kho nào (không hỏi tên khách)", [(c["loai"], c["ten"], c["den"], c["khach"]) for c in
     g[0]["chung_tu"]] == [("Stock Entry", d.name, "CH", "")], g)
pn = ve("HGC", "SEN-270601", 200)
kiem("lô mới về kho đi: 70 lô chờ ở kho nhận đổi thành đúng lô mới; hết nợ, hết lô chờ ở mọi kho",
     no() == 0 and ton("SEN", "CH", "SEN-270601") == 70 and ton("SEN", "CH", CHO) == 0 and ton("SEN", "HGC", CHO) == 0
     and ton("SEN", "HGC", "SEN-270601") == 130, S.so)
kiem("… báo xanh nêu phiếu chuyển", f"Phiếu chuyển kho {d.name}: 70 từ lô SEN-270601" in S.msg[-1].msg, S.msg)
t = LC.danh_sach()["da_tra"][0]
kiem("… mục Đã trừ gần đây ghi đúng phiếu chuyển", (t["loai"], t["chung_tu"], t["lo"], t["so"]) == ("Stock Entry", d.name, "SEN-270601", 70), t)
kiem("… truy xuất: không tính là đã giao cho khách", LC.ban_cua_tra(S.se[t["phieu"]].remarks) is None)
kiem("huỷ phiếu nhập (sau đó) cộng lại được phần đã chuyển trả nợ", LC.so_tra_tu("SX Phieu Nhap TP", pn) == {("SEN", "SEN-270601"): 70})
LC.huy_tra_tu("SX Phieu Nhap TP", pn)
kiem("huỷ phiếu nhập: kho nhận trả lại lô mới, nhận lại lô chờ; nợ mở lại 70", no("HGC") == 70 and ton("SEN", "HGC", "SEN-270601") == 200
     and ton("SEN", "CH", CHO) == 70 and ton("SEN", "CH", "SEN-270601") == 0)
LC.tra("SEN", "HGC")
kiem("trừ TAY ở thẻ cũng đổi được", no() == 0 and ton("SEN", "CH", "SEN-270601") == 70)
e = thu(d.cancel, d)
kiem("huỷ phiếu chuyển gốc (đã trả nợ): mọi thứ về như trước khi chuyển", e is d and d.docstatus == 2 and no() == 0
     and ton("SEN", "HGC", "SEN-270101") == 30 and ton("SEN", "HGC", "SEN-270601") == 200 and ton("SEN", "CH") == 0
     and all(abs(ton("SEN", k, CHO)) < 1e-6 for k in ("HGC", "CH")), e)
lam_moi()
d = chuyen("HGC", "CH", (None, 7))
kiem("dòng trống lô, kho hết sạch hàng → cả 7 vào lô chờ", not isinstance(d, Loi) and lo_cua(d) == {CHO: 7}, d)
kiem("huỷ khi CHƯA trả nợ: hết nợ, hết lô chờ", thu(d.cancel, d) is d and no() == 0 and not [x for x in S.so if abs(x.qty) > 0], S.so)
S.bat = 0
kiem("tắt ở SX Settings: ERPNext báo như cũ", isinstance(chuyen("HGC", "CH", (None, 7)), Loi) and no() == 0)
lam_moi()
ve("HGC", "SEN-270101", 30)
d = chuyen(None, None, ("SEN-270101", 40), from_warehouse="HGC", to_warehouse="CH")
kiem("kho chỉ ghi ở đầu phiếu, dòng để trống: vẫn đúng kho", not isinstance(d, Loi) and that("HGC") == -10 and that("CH") == 40, d)

print("\n-- dòng để trống lô --")
lam_moi()
ve("HGC", "SEN-270101", 10)
ve("HGC", "SEN-270201", 10)
d = chuyen("HGC", "CH", (None, 12))
kiem("đủ hàng: để ERPNext tự chọn như cũ", d["items"][0].serial_and_batch_bundle is None and not S.msg and that("CH") == 12)
d = chuyen("HGC", "CH", (None, 5), (None, 6))
kiem("hai dòng trống cùng mã, riêng từng dòng đủ mà cộng lại thiếu 3 → dòng sau trừ phần dòng trước, thiếu 3 vào lô chờ",
     not isinstance(d, Loi) and lo_cua(d) == {"SEN-270201": 5} and lo_cua(d, 1) == {"SEN-270201": 3, CHO: 3}, d)
kiem("… chỉ báo dòng thiếu", "Dòng 2" in S.msg[0].msg and "Dòng 1" not in S.msg[0].msg, S.msg)
ve("CH", "SEN-270501", 2)
kiem("(dựng: CH có 20 lô thật + 3 lô chờ + 2)", ton("SEN", "CH", CHO) == 3 and that("CH") == 25, S.so)
d = chuyen("CH", "KHO3", (None, 5))
kiem("kho đang có lô chờ: máy tự dựng gói lô để ERPNext khỏi bốc phải lô chờ", CHO not in lo_cua(d) and sum(lo_cua(d).values()) == 5
     and not S.msg, (lo_cua(d), S.msg))
d = chuyen("CH", "KHO3", (None, 20))
kiem("chuyển TIẾP phần hàng đang là lô chờ: kho này nợ riêng 3, lô chờ cũ không bị lấy", that("CH") == 0 and no("CH") == 3
     and that("KHO3") == 25 and ton("SEN", "CH", CHO) == 3, (that("CH"), that("KHO3"), no("CH")))
ve("HGC", "SEN-271201", 100)
kiem("lô mới về kho ĐẦU: đi hết chuỗi HGC → CH → KHO3, mọi nợ và lô chờ về 0", no() == 0
     and not any(abs(ton("SEN", k, CHO)) > 1e-6 for k in ("HGC", "CH", "KHO3")) and ton("SEN", "KHO3", "SEN-271201") == 3
     and (that("HGC"), that("CH"), that("KHO3")) == (97, 0, 25), S.so)

print("\n-- kho nhận bán phần hàng đang là lô chờ --")
lam_moi()
d = chuyen("HGC", "CH", (None, 50))
b = ban("CH", 20)
kiem("bán 20: thành nợ của CH, lô chờ của phiếu chuyển vẫn đủ 50; tồn thật CH 30", no("CH") == 20 and ton("SEN", "CH", CHO) == 50
     and that("CH") == 30)
pn = ve("HGC", "SEN-270601", 60)
kiem("lô mới về HGC: CH nhận 50 đúng lô, trừ luôn 20 đã bán → còn 30", no() == 0 and ton("SEN", "CH", "SEN-270601") == 30
     and ton("SEN", "CH", CHO) == 0 and ton("SEN", "HGC", "SEN-270601") == 10, S.so)
kiem("… truy xuất lô mới ra được hoá đơn đã bán", ("Sales Invoice", b.name) in [LC.ban_cua_tra(x.remarks) for x in S.se.values()])
kiem("huỷ phiếu nhập: gỡ cả chuỗi (nợ HGC 50, CH 20)", LC.huy_tra_tu("SX Phieu Nhap TP", pn) == 1 and no("HGC") == 50 and no("CH") == 20
     and ton("SEN", "HGC", "SEN-270601") == 60)
LC.tra("SEN", "HGC")
kiem("huỷ phiếu chuyển gốc khi CH đã bán: CH thành nợ 20, tồn thật −20", thu(d.cancel, d) is d and no("CH") == 20 and that("CH") == -20
     and that("HGC") == 60 and ton("SEN", "CH", CHO) == 0, d)
huy_ban(b)
kiem("… huỷ nốt hoá đơn: sạch", no() == 0 and ton("SEN", "CH") == 0)
lam_moi()
chuyen("HGC", "CH", (None, 50))
ve("HGC", "SEN-270601", 30)
kiem("lô về chỉ 30: đổi 30, còn nợ 20", no("HGC") == 20 and ton("SEN", "CH", CHO) == 20 and ton("SEN", "CH", "SEN-270601") == 30)

print("\n-- lô chờ ở kho nhận không còn (kiểm kê đã đổi sang lô thật, xuất dùng) --")
lam_moi()
chuyen("HGC", "CH", (None, 50))
ghi("KK", "SEN", "CH", CHO, -35)
ghi("KK", "SEN", "CH", "SEN-270501", 35)
ve("HGC", "SEN-270601", 60)
kiem("lô chờ còn 15: đổi 15, 35 kia xuất thẳng ở kho đi — kho nhận không bị cộng hai lần", no() == 0 and that("CH") == 50
     and that("HGC") == 10 and ton("SEN", "CH", CHO) == 0 and ton("SEN", "CH", "SEN-270601") == 15, S.so)

print("\n-- gói lô người lập tự chọn / phiếu nhận trung chuyển ERPNext chép gói lô --")
lam_moi()
ve("HGC", "SEN-270101", 4)
chuyen("HGC", "Trung chuyển", ("SEN-270101", 10))
d = chuyen("Trung chuyển", "CH", (None, 10), gui=False)
S.goi["GOI-CHEP"] = {"warehouse": "Trung chuyển", "batches": {"SEN-270101": 4, CHO: 6}}
d["items"][0].serial_and_batch_bundle = "GOI-CHEP"
d = thu(d.submit, d)
kiem("gói có 6 lô chờ: ghi thêm nợ của kho trung chuyển, lô chờ cũ còn nguyên ở đó", not isinstance(d, Loi) and no("Trung chuyển") == 6
     and that("Trung chuyển") == 0 and that("CH") == 10, (d, S.so))
ve("HGC", "SEN-270601", 6)
kiem("… lô về: tới tận CH, sạch nợ", no() == 0 and ton("SEN", "CH", "SEN-270601") == 6 and that("Trung chuyển") == 0
     and that("HGC") == 0)

lam_moi()
chuyen("HGC", "CH", (None, 9))
ve("CH", "SEN-270101", 9)
S.goi["GOI-BAN"] = {"warehouse": "CH", "batches": {CHO: 4}}
b = _dict(doctype="Sales Invoice", name="SI-GOI", update_stock=1, flags=_dict(), items=[_dict(
    name="g1", idx=1, item_code="SEN", warehouse="CH", qty=4, stock_qty=4, serial_and_batch_bundle="GOI-BAN")])
b.posting_date, b.posting_time = "2026-12-30", "20:00:00"
PL.chia_lo(b)
kiem("hoá đơn mà gói lô tự chọn có lô chờ: cũng ghi nợ của kho đó, giữ nguyên gói", no("CH") == 4 and b["items"][0].serial_and_batch_bundle
     == "GOI-BAN")

d = chuyen("CH", "KHO3", (CHO, 5))
kiem("tự gõ lô chờ vào dòng: không lấy thẳng lô chờ, tính như chưa chọn lô", not isinstance(d, Loi) and CHO not in lo_cua(d)
     and sum(lo_cua(d).values()) == 5, d)

print("\n-- lỗi giữa chừng khi trả nợ --")
lam_moi()
chuyen("HGC", "CH", (None, 50))
ban("CH", 20)
S.loi = lambda se: (se.remarks or "").startswith("sx-lo-cho:tra") and se.purpose == "Material Issue"
ve("HGC", "SEN-270601", 60)
kiem("trừ tiếp ở kho nhận hỏng: chỉ quay lui phần đó — phần đổi lô ở trên vẫn ghi, CH còn nợ 20", no("HGC") == 0 and no("CH") == 20
     and ton("SEN", "CH", "SEN-270601") == 50 and ton("SEN", "CH", CHO) == 0 and "orange" in [m.indicator for m in S.msg], (no("HGC"), no("CH")))
lam_moi()
chuyen("HGC", "CH", (None, 50))
S.loi = lambda se: (se.remarks or "").startswith("sx-lo-cho:tra")
ve("HGC", "SEN-270601", 60)
kiem("chính phiếu đổi lô hỏng: quay lui sạch cả phiếu bỏ lô chờ, phiếu nhập kho vẫn còn", no("HGC") == 50
     and ton("SEN", "CH", CHO) == 50 and ton("SEN", "HGC", "SEN-270601") == 60 and S.msg[-1].indicator == "orange", S.so)

lam_moi()
chuyen("HGC", "CH", (None, 50))
ban("CH", 20)
ban("HGC", 5)
truoc = sorted((x.ct, x.kho, x.lo, x.qty) for x in S.so)
S.loi = lambda se: (se.remarks or "").startswith("sx-lo-cho:tra") and se["items"][0].s_warehouse == "HGC" and se.purpose == "Material Issue"
ve("HGC", "SEN-270601", 60)
kiem("đổi lô + trừ tiếp ở kho nhận xong rồi khoản SAU mới hỏng: quay lui hết, không để nửa vời", no("HGC") == 55 and no("CH") == 20
     and [x for x in sorted((x.ct, x.kho, x.lo, x.qty) for x in S.so) if x[3] != 60] == truoc, (no("HGC"), no("CH")))
S.loi = None
kiem("số xin trừ lẻ quá mức làm tròn: dừng, không quay mãi", sum(x.so for x in LC.tra_no("SEN", "HGC", "SEN-270601", 50.0000004, (
    "tay", "x"))) == 50 and no("HGC") == 5)
t = next(x for x in S.se.values() if (x.remarks or "").startswith("sx-lo-cho:tra"))
t.docstatus = 2
kiem("phiếu đã huỷ rồi thì bỏ qua, không huỷ lần nữa", LC._huy(t.name) is None)

print("\n-- chuyển vòng (A thiếu chuyển B, B thiếu chuyển lại A) --")
lam_moi()
d1 = chuyen("A", "B", (None, 10))
d2 = chuyen("B", "A", (None, 6))
d3 = chuyen("A", "B", (None, 6))
kiem("(tồn thật A −10, B 10)", (that("A"), that("B")) == (-10, 10))
ve("A", "SEN-270601", 30)
kiem("lô về A: đi hết vòng, không trả hai lần, không treo", no() == 0 and (that("A"), that("B")) == (20, 10)
     and ton("SEN", "A", CHO) == ton("SEN", "B", CHO) == 0, (no(), S.so))
kiem("huỷ lần lượt từ phiếu mới nhất", all(thu(d.cancel, d) is d for d in (d3, d2, d1)) and no() == 0 and that("A") == 30
     and that("B") == 0 and ton("SEN", "A", CHO) == ton("SEN", "B", CHO) == 0, S.so)

print("\n-- chạy ngẫu nhiên: sổ − nợ ở mỗi kho luôn đúng số hộp thật --")
KHOS = ["HGC", "CH1", "CH2", "CH3"]
sai, huy_ok, buoc_ = [], 0, 0
for hat in range(40):
    rd = random.Random(hat)
    lam_moi()
    hop = dict.fromkeys(KHOS, 0)
    ct = []
    for buoc in range(28):
        buoc_ += 1
        kieu = rd.choices(["ve", "chuyen", "ban", "huy"], [2, 5, 4, 2])[0]
        k, q = rd.choice(KHOS), rd.randint(1, 30)
        lo = rd.choice([None, *sorted(x for x in S.lo if x != CHO)])
        if kieu == "ve":
            ve(k, f"SEN-27{rd.randint(1, 9):02d}01", q)
            hop[k] += q
        elif kieu == "chuyen":
            den = rd.choice([x for x in KHOS if x != k])
            d = chuyen(k, den, (lo, q))
            if isinstance(d, Loi):
                sai.append((hat, buoc, "chuyển bị chặn", str(d)))
                break
            hop[k] -= q
            hop[den] += q
            ct.append((d, k, den, q))
        elif kieu == "ban":
            d = ban(k, q, lo)
            hop[k] -= q
            ct.append((d, k, None, q))
        elif ct:
            d, di, den, so = ct.pop(rd.randrange(len(ct)))
            e = thu((lambda: huy_ban(d)) if den is None else d.cancel, d)
            if isinstance(e, Loi):          # lô thật đã đi tiếp khỏi kho nhận: ERPNext chặn huỷ là đúng
                S.ban.setdefault(d.name, d) if den is None else None
                ct.append((d, di, den, so))
            else:
                huy_ok += 1
                hop[di] += so
                if den:
                    hop[den] -= so
        lech = {x: (that(x), hop[x]) for x in KHOS if abs(that(x) - hop[x]) > 1e-6}
        am = [x for x in LC.so_no() if x.con < -1e-6 or x.da_tra < -1e-6]
        if lech or am:
            sai.append((hat, buoc, kieu, lech, am))
            break
    else:
        for x in KHOS:                      # hàng về đủ ở mọi kho, hai lượt (nợ dây chuyền)
            for i in range(2):
                ve(x, f"SEN-28{i + 1:02d}01", 2000)
        LC_con = {x: ton("SEN", x, CHO) for x in KHOS}
        if no() > 1e-6 or any(abs(v) > 1e-6 for v in LC_con.values()):
            sai.append((hat, "cuối", no(), LC_con))
kiem(f"40 lượt, {buoc_} bước (nhập, chuyển, bán, {huy_ok} lần huỷ): không lệch, không phiếu chuyển nào bị chặn, hàng về đủ thì "
     "hết nợ, hết lô chờ", not sai and huy_ok > 60, sai[:3])

print("\n-- dây nối --")
h = HOOKS["Stock Entry"]
kiem("hooks: chia lô TRƯỚC validate của ERPNext; báo sau chốt thu hồi; gỡ trả nợ ở before_cancel, huỷ nhập tạm ở on_cancel",
     h["before_validate"] == "sx.api.pos_lo.chia_chuyen" and h["before_submit"] == "sx.api.thuhoi.kiem_xuat"
     and h["on_submit"] == ["sx.api.thuhoi.kiem_xuat", "sx.api.pos_lo.bao_chia", "sx.api.lo_cho.tra_sau_chuyen"]
     and h["before_cancel"] == "sx.api.lo_cho.truoc_huy_chuyen" and h["on_cancel"] == "sx.api.lo_cho.huy_theo", h)

print()
print("CHUYENKHO-OK" if not hong else f"CHUYENKHO: {hong} HỎNG")
sys.exit(1 if hong else 0)
