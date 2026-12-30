"""D261 — bán thiếu hàng → lô chờ, trừ vào lô nhập sau (sx/api/lo_cho.py THẬT).

Phía ERPNext giả đúng phần module gọi tới: Stock Entry (insert / submit / cancel ghi và gỡ sổ kho theo lô; xuất quá số
lô đang có → lỗi như ERPNext; huỷ phiếu nhập mà lô đã xuất mất → lỗi lô âm), get_available_batches (số còn từng lô, HSD
gần trước), số tồn từng lô (ton_cac_lo), tạo lô (tao_batch — mã có hạn dùng thì ERPNext tự điền HSD), savepoint /
rollback, quyền thẻ (guard_card).

Chạy: python3 scripts/test-locho.py   (verify.sh gọi sẵn)
"""

import copy
import importlib.util
import json
import os
import re
import subprocess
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
    print(f"  {'ok  ' if dk else 'HỎNG'} {ten}{(' — ' + str(ct)) if (ct and not dk) else ''}")


class _dict(dict):
    def __getattr__(self, k):
        if k.startswith("__"):
            raise AttributeError(k)
        return self.get(k)

    def __setattr__(self, k, v):
        self[k] = v


class Loi(Exception):
    pass


class PermissionError_(Exception):
    pass


def flt(v, p=None):
    v = float(v or 0)
    return round(v, p) if p is not None else v


def get_datetime(x):
    return x if isinstance(x, datetime) else datetime.fromisoformat(str(x))


def getdate(x):
    return x if isinstance(x, date) and not isinstance(x, datetime) else get_datetime(str(x)[:10]).date()


# ═══════════════════════════════════════════════════════════════════ kho giả ══
S = _dict()


def lam_moi():
    S.se = OrderedDict()          # tên → phiếu
    S.so = []                     # sổ kho: {se, item, kho, lo, qty}
    S.goc = {}                    # (item, kho, lo) → tồn sẵn có (không do phiếu nào ở đây)
    S.lo = {}                     # lô → {item, expiry_date, description}
    S.n = 0
    S.tao = 0
    S.diem = {}                   # savepoint → bản chụp
    S.loi_submit = None           # hàm (phiếu) → True thì submit văng lỗi (thử quay lui)
    S.gia = {"TP-SEN": 12000}
    S.khoa = set()
    S.msg = []
    S.quyen = {"locho"}
    S.guard = []
    S.cai_dat = _dict(cho_ban_thieu=1)
    S.khach = {("Sales Invoice", "SI-1"): "Đại lý Hà", ("Sales Invoice", "SI-2"): "Siêu thị B",
               ("Delivery Note", "DN-1"): "Cửa hàng C"}
    S.prefix = {"TP-SEN": "SEN", "TP-CU": "CU"}
    S.hsd_tu_dong = {"TP-SEN": "2027-06-01"}       # mã có hạn dùng: ERPNext tự điền HSD khi tạo lô
    S.nay = datetime(2026, 12, 21, 9, 30, 0)
    S.hoi = {}
    S.goi_lo = set()              # phiếu mà ERPNext tự chọn lô (chỉ có gói lô ở sổ cái)
    S.tp = ["TP-SEN", "TP-CU"]
    S.nhom = {"TP-SEN": "Bánh sen", "TP-CU": "Bột"}
    S.con = {("Warehouse", "Kho TP"): ["TP"], ("Item Group", "Thành phẩm"): ["Bánh sen"]}


def ton(item, kho, lo):
    return flt(S.goc.get((item, kho, lo))) + sum(x["qty"] for x in S.so
                                                 if (x["item"], x["kho"], x["lo"]) == (item, kho, lo))


def lo_cua(item, kho):
    return {b for i, k, b in S.goc if (i, k) == (item, kho)} | {x["lo"] for x in S.so
                                                               if (x["item"], x["kho"]) == (item, kho)}


def chup():
    return copy.deepcopy({k: S[k] for k in ("se", "so", "goc", "lo", "n", "tao")})


class SE(_dict):
    def append(self, k, v):
        self.setdefault(k, []).append(_dict(v))

    def insert(self):
        S.n += 1
        S.tao += 1
        self.name = f"MAT-STE-{S.n:03d}"
        self.docstatus = 0
        self.creation = S.tao
        if not self.get("set_posting_time"):
            self.posting_date, self.posting_time = S.nay.date().isoformat(), S.nay.strftime("%H:%M:%S")
        for r in self["items"]:
            r.transfer_qty = flt(r.qty)
            r.parent = self.name
        S.se[self.name] = self
        return self

    def submit(self):
        if S.loi_submit and S.loi_submit(self):
            raise Loi("Valuation Rate for the Item is required")
        for r in self["items"]:
            if r.get("s_warehouse"):
                if ton(r.item_code, r.s_warehouse, r.batch_no) + 1e-9 < flt(r.qty):
                    raise Loi(f"Batch No {r.batch_no} has negative stock")
                S.so.append({"se": self.name, "item": r.item_code, "kho": r.s_warehouse, "lo": r.batch_no,
                             "qty": -flt(r.qty)})
            if r.get("t_warehouse"):
                S.so.append({"se": self.name, "item": r.item_code, "kho": r.t_warehouse, "lo": r.batch_no,
                             "qty": flt(r.qty)})
        self.docstatus = 1

    def cancel(self):
        assert self.docstatus == 1, (self.name, self.docstatus)
        bo = [x for x in S.so if x["se"] == self.name]
        S.so = [x for x in S.so if x["se"] != self.name]
        for x in bo:
            if ton(x["item"], x["kho"], x["lo"]) < -1e-9:
                S.so.extend(bo)
                raise Loi(f"Batch No {x['lo']} has negative stock")
        self.docstatus = 2


def _khop(h, f):
    for k, v in (f or {}).items():
        x = h.get(k)
        if isinstance(v, tuple):
            op, w = v
            if op == "like":
                if not re.fullmatch(".*".join(re.escape(p) for p in w.split("%")), str(x or ""), re.S):
                    return False
            elif op == ">":
                if not (x or 0) > w:
                    return False
            elif op == "in":
                if x not in w:
                    return False
            elif op == "!=":
                if x == w:
                    return False
            else:
                raise AssertionError(op)
        elif x != v:
            return False
    return True


def _sap(ds, order_by):
    for phan in reversed([p.strip() for p in (order_by or "").split(",") if p.strip()]):
        f, *tt = phan.split()
        ds.sort(key=lambda h: str(h.get(f)) if f != "creation" else h.get(f), reverse=bool(tt and tt[0] == "desc"))
    return ds


def get_all(dt, filters=None, fields=None, order_by=None, limit=None, limit_page_length=None, pluck=None):
    S.hoi[dt] = S.hoi.get(dt, 0) + 1
    if dt == "Stock Entry":           # như Frappe: ô ngày trả về kiểu date
        ds = [_dict(h, posting_date=getdate(h.posting_date)) for h in S.se.values() if _khop(h, filters)]
    elif dt == "Stock Entry Detail":
        ds = [r for h in S.se.values() for r in h["items"] if _khop(r, filters)]
    elif dt == "Batch":
        ds = [_dict(name=k, **v) for k, v in S.lo.items() if _khop(_dict(name=k, **v), filters)]
    elif dt == "Item":
        ds = [_dict(name=k, item_name=f"Bánh {k}", stock_uom="Hộp", item_group=S.nhom.get(k)) for k in ("TP-SEN", "TP-CU")
              if _khop({"name": k}, filters)]
    elif dt == "Stock Ledger Entry":  # lô chỉ nằm ở gói lô (batch_no trống) khi phiếu có trong S.goi_lo
        ds = [_dict(voucher_type="Stock Entry", voucher_no=x["se"], is_cancelled=0, item_code=x["item"],
                    warehouse=x["kho"], actual_qty=x["qty"], batch_no=None if x["se"] in S.goi_lo else x["lo"],
                    serial_and_batch_bundle=f"GOI-{n}" if x["se"] in S.goi_lo else None) for n, x in enumerate(S.so)]
        ds = [h for h in ds if _khop(h, filters)]
    elif dt == "Serial and Batch Entry":
        ds = [_dict(parent=f"GOI-{n}", batch_no=x["lo"], qty=x["qty"]) for n, x in enumerate(S.so)]
        ds = [h for h in ds if _khop(h, filters)]
    elif dt == "Bin":                 # như ERPNext: tổng mọi lô của (mã, kho)
        cap = {(i, k) for i, k, _b in S.goc} | {(x["item"], x["kho"]) for x in S.so}
        ds = [_dict(item_code=i, warehouse=k, actual_qty=sum(ton(i, k, b) for b in lo_cua(i, k))) for i, k in sorted(cap)]
        ds = [h for h in ds if _khop(h, filters)]
    else:
        raise AssertionError(dt)
    ds = _sap(list(ds), order_by)
    if limit:
        ds = ds[:limit]
    return [_dict({f: h.get(f) for f in fields}) if fields else _dict(h) for h in ds]


def get_value(dt, ten, f, as_dict=False):
    if dt == "Stock Entry":
        h = S.se.get(ten)
        return h.get(f) if h else None
    if dt == "Batch":
        return (S.lo.get(ten) or {}).get(f)
    if dt in ("Sales Invoice", "Delivery Note"):
        assert f == "customer_name", f
        return S.khach.get((dt, ten))
    raise AssertionError((dt, f))


def set_value(dt, ten, v, w=None, update_modified=True):
    assert dt == "Batch"
    S.lo[ten].update(v if isinstance(v, dict) else {v: w})


def savepoint(ten):
    S.diem[ten] = chup()


def rollback(save_point=None):
    assert save_point in S.diem, save_point
    S.update(copy.deepcopy(S.diem[save_point]))


def new_doc(dt):
    assert dt == "Stock Entry"
    return SE(items=[], flags=_dict())


def get_doc(dt, ten):
    assert dt == "Stock Entry"
    return S.se[ten]


def throw(msg, exc=None):
    raise (exc or Loi)(msg)


def whitelist(*a, **k):
    if a and callable(a[0]):
        a[0].whitelisted = True
        return a[0]

    def boc(f):
        f.whitelisted = True
        f.methods = k.get("methods")
        return f
    return boc


frappe = types.ModuleType("frappe")
frappe._dict = _dict
frappe._ = lambda s: s
frappe.get_all = get_all
frappe.new_doc = new_doc
frappe.get_doc = get_doc
frappe.throw = throw
frappe.whitelist = whitelist
frappe.PermissionError = PermissionError_
frappe.msgprint = lambda msg, title=None, indicator=None: S.msg.append(_dict(msg=msg, title=title, indicator=indicator))
frappe.session = _dict(user="ql@x")
frappe.db = types.SimpleNamespace(get_value=get_value, set_value=set_value, savepoint=savepoint, rollback=rollback,
                                  exists=lambda dt, ten: dt == "Batch" and ten in S.lo)
fu = types.ModuleType("frappe.utils")
fu.flt, fu.getdate, fu.get_datetime = flt, getdate, get_datetime
fu.cint = lambda v: int(float(v or 0))
fu.nowdate = lambda: S.nay.date().isoformat()
frappe.utils = fu
sys.modules["frappe"] = frappe
sys.modules["frappe.utils"] = fu


def mod(ten, **k):
    m = types.ModuleType(ten)
    m.__dict__.update(k)
    sys.modules[ten] = m
    return m


for g in ("erpnext", "erpnext.stock", "erpnext.stock.doctype", "erpnext.stock.doctype.batch", "sx", "sx.api",
          "sx.config"):
    m = types.ModuleType(g)
    m.__path__ = []
    sys.modules[g] = m


def get_available_batches(kw):
    item, kho = kw["item_code"], kw["warehouse"]
    lo = {b for (i, k, b) in S.goc if (i, k) == (item, kho)} | {x["lo"] for x in S.so if (x["item"], x["kho"]) == (
        item, kho)}
    co = [(b, ton(item, kho, b)) for b in lo if ton(item, kho, b) > 1e-9]
    co.sort(key=lambda x: (S.lo.get(x[0], {}).get("expiry_date") or "9999", x[0]))
    return OrderedDict(co)


def tao_batch(item, ma, nsx=None, hsd=None):
    S.lo[ma] = {"item": item, "expiry_date": hsd or S.hsd_tu_dong.get(item), "description": None}
    return ma


def ton_cac_lo(ds):
    ra = {}
    for (i, k, b) in S.goc:
        if b in ds:
            ra[(b, k)] = ton(i, k, b)
    for x in S.so:
        if x["lo"] in ds:
            ra[(x["lo"], x["kho"])] = ton(x["item"], x["kho"], x["lo"])
    return ra


def guard_card(card):
    S.guard.append(card)
    if card not in S.quyen:
        raise PermissionError_(f"không có quyền thẻ {card}")


mod("erpnext.stock.doctype.batch.batch", get_available_batches=get_available_batches)
mod("erpnext.stock.utils", get_combine_datetime=lambda d, t: get_datetime(f"{d} {t}"))
mod("sx.api.mfg", tao_batch=tao_batch, gia_von_hien=lambda item, kho=None: S.gia.get(item, 0),
    loai_phieu_kho=lambda p: p)
mod("sx.api.kiemke", so_vn=lambda x: ("%g" % x).replace(".", ","))
mod("sx.config.roles", guard_card=guard_card)


def la_lo_cho_that():
    """Đúng hàm của sx/utils.py — nạp riêng (sx/utils.py cần cả Frappe thật)."""
    import ast
    src = open("sx/utils.py", encoding="utf-8").read()
    fn = next(n for n in ast.parse(src).body if isinstance(n, ast.FunctionDef) and n.name == "la_lo_cho")
    ns = {}
    exec(compile(ast.Module(body=[fn], type_ignores=[]), "sx/utils.py", "exec"), ns)
    return ns["la_lo_cho"]


def _unique_suffix(goc, trung):
    ma, dem = goc, 1
    while trung(ma):
        dem += 1
        ma = f"{goc}-{dem}"
    return ma


mod("sx.utils", get_settings=lambda: S.cai_dat, prefix_lo=lambda item: S.prefix.get(item, item),
    _unique_suffix=_unique_suffix, items_tp=lambda f: [_dict(name=i) for i in S.tp], ton_cac_lo=ton_cac_lo, la_lo_cho=la_lo_cho_that())


def _con_lai(doc, item, kho):
    return get_available_batches({"item_code": item, "warehouse": kho})


mod("sx.api.pos_lo", xuat_duoc_nay=lambda item, kho, ds: {b: max(0, ton(item, kho, b)) for b in ds}, _con_lai=_con_lai, _lo_khoa=lambda ds: {b for b in ds if b in S.khoa})

sp = importlib.util.spec_from_file_location("sx.api.lo_cho", "sx/api/lo_cho.py")
LC = importlib.util.module_from_spec(sp)
sys.modules["sx.api.lo_cho"] = LC
sp.loader.exec_module(LC)


def ban(dt="Sales Invoice", ten="SI-1", gio="2026-12-20 10:00:00", rows=()):
    d = _dict(doctype=dt, name=ten, company="RVHG", posting_date=gio[:10], posting_time=gio[11:],
              items=[_dict(r) for r in rows])
    return d


def dong(name="r1", item="TP-SEN", kho="TP", qty=5, idx=1):
    return _dict(name=name, item_code=item, warehouse=kho, qty=qty, stock_qty=qty, idx=idx)


def no_cua(item="TP-SEN", kho="TP"):
    return round(sum(d.con for d in LC.so_no(item, kho)), 6)


def phieu_nhap(ten="PN-1", kho="TP"):
    return _dict(doctype="SX Phieu Nhap TP", name=ten, kho_dich=kho)


def nhan(item, kho, lo, so, hsd="2027-06-15"):
    """Phiếu nhập kho TP giả: lô mới có `so` trong kho (như sau Manufacture / Material Receipt)."""
    S.lo.setdefault(lo, {"item": item, "expiry_date": hsd, "description": None})
    S.goc[(item, kho, lo)] = flt(S.goc.get((item, kho, lo))) + so


# ═══════════════════════════════════════════════════════════════════ kiểm ══
print("-- dấu ghi chú / nhận ra lô chờ / bật tắt --")
lam_moi()
kiem("đọc dấu phiếu nhập tạm / xuất trả (chỉ dòng đầu Ghi chú)",
     LC.doc_dau("sx-lo-cho:nhap|Sales Invoice|SI-1|r1\nNhập tạm…") == ["sx-lo-cho:nhap", "Sales Invoice", "SI-1", "r1"]
     and LC.doc_dau("sx-lo-cho:tra|MAT-STE-001|SX Phieu Nhap TP|PN-1") == ["sx-lo-cho:tra", "MAT-STE-001",
                                                                         "SX Phieu Nhap TP", "PN-1"])
kiem("… phiếu khác / thiếu phần / dấu nằm dòng sau → None",
     [LC.doc_dau(x) for x in (None, "", "Huỷ hàng vỡ", "sx-lo-cho:nhap|Sales Invoice|SI-1",
                              "sx-lo-cho:nhap|a|b|c|d", "Ghi chú\nsx-lo-cho:nhap|Sales Invoice|SI-1|r1",
                              "sx-lo-cho:khac|a|b|c")] == [None] * 7)
kiem("lô chờ: …-CHO, …-CHO-2; lô thường / tên có CHO ở giữa thì không",
     [LC.la_lo_cho(x) for x in ("SEN-CHO", "SEN-CHO-12", "SEN-HSD010727", "CHO-1", "SEN-CHOX", None)]
     == [True, True, False, False, False, False])
kiem("SX Settings: chưa migrate (None) → bật; 1 → bật; 0 → tắt",
     [LC.bat(_dict(cho_ban_thieu=v)) for v in (None, 1, "1", 0, "0")] == [True, True, True, False, False]
     and LC.bat() is True)

print("\n-- lô chờ của mã --")
lam_moi()
lo = LC.lo_cho_cua("TP-SEN")
kiem("tạo lần đầu: SEN-CHO, của đúng mã", lo == "SEN-CHO" and S.lo["SEN-CHO"]["item"] == "TP-SEN", S.lo)
kiem("… CỐ Ý không HSD: ERPNext tự điền HSD theo hạn dùng thì xoá đi; ghi mô tả", S.lo["SEN-CHO"]["expiry_date"] is None
     and "Lô chờ" in (S.lo["SEN-CHO"]["description"] or ""), S.lo["SEN-CHO"])
S.lo["SEN-CHO"]["description"] = "giữ"
kiem("lần sau: dùng lại, không tạo / sửa gì", LC.lo_cho_cua("TP-SEN") == "SEN-CHO"
     and S.lo["SEN-CHO"]["description"] == "giữ")
S.prefix["TP-CU"] = "SEN"
kiem("mã khác trùng đầu mã lô → SEN-CHO-2 (không dùng chung lô chờ)", LC.lo_cho_cua("TP-CU") == "SEN-CHO-2"
     and S.lo["SEN-CHO-2"]["item"] == "TP-CU" and LC.lo_cho_cua("TP-CU") == "SEN-CHO-2", S.lo)

print("\n-- nhập tạm (lúc gửi chứng từ bán) --")
lam_moi()
d = ban(gio="2026-12-20 10:00:00.250000", rows=[dong(qty=5)])
lo = LC.lo_cho_cua("TP-SEN")
ten = LC.nhap_tam(d, d["items"][0], 3, lo)
se = S.se[ten]
kiem("một phiếu Material Receipt đã gửi, đúng công ty", se.purpose == "Material Receipt" and se.docstatus == 1
     and se.company == "RVHG" and se.stock_entry_type == "Material Receipt", se)
kiem("… ghi sổ SỚM HƠN chứng từ 1 giây (bỏ phần lẻ giây), đặt tay ngày giờ",
     se.set_posting_time == 1 and (se.posting_date, se.posting_time) == ("2026-12-20", "09:59:59"), se)
kiem("… dòng: đúng mã, kho, lô chờ, số thiếu, ghi theo ô lô; giá = giá vốn đang có",
     [(r.item_code, r.t_warehouse, r.batch_no, r.qty, r.use_serial_batch_fields, r.basic_rate,
       r.get("allow_zero_valuation_rate")) for r in se["items"]] == [("TP-SEN", "TP", "SEN-CHO", 3, 1, 12000, None)],
     se["items"])
kiem("… dòng đầu Ghi chú trỏ về chứng từ / dòng bán", LC.doc_dau(se.remarks) == ["sx-lo-cho:nhap", "Sales Invoice",
                                                                                 "SI-1", "r1"], se.remarks)
kiem("… lô chờ có đúng 3 (chứng từ bán sẽ xuất ngay)", ton("TP-SEN", "TP", "SEN-CHO") == 3)
S.gia.pop("TP-SEN")
se = S.se[LC.nhap_tam(d, d["items"][0], 2, lo)]
kiem("mã chưa có giá vốn → cho giá 0 (không văng lỗi giá vốn giữa lúc bán)",
     se["items"][0].get("allow_zero_valuation_rate") == 1 and not se["items"][0].get("basic_rate"), se["items"])

print("\n-- sổ nợ --")
lam_moi()
lo = LC.lo_cho_cua("TP-SEN")
for ten_ct, q, gio in (("SI-1", 4, "2026-12-18 08:00:00"), ("SI-2", 6, "2026-12-19 08:00:00")):
    d = ban(ten=ten_ct, gio=gio, rows=[dong(qty=q)])
    LC.nhap_tam(d, d["items"][0], q, lo)
    S.so.append({"se": f"BAN-{ten_ct}", "item": "TP-SEN", "kho": "TP", "lo": lo, "qty": -q})   # chứng từ bán xuất
d = ban(dt="Delivery Note", ten="DN-1", gio="2026-12-19 09:00:00", rows=[dong(kho="CH Ba", qty=2)])
LC.nhap_tam(d, d["items"][0], 2, lo)
S.so.append({"se": "BAN-DN-1", "item": "TP-SEN", "kho": "CH Ba", "lo": lo, "qty": -2})
S.se["MAT-STE-900"] = SE(name="MAT-STE-900", docstatus=1, remarks="Huỷ hàng vỡ", posting_date="2026-12-19",
                         posting_time="00:00:00", creation=0, items=[_dict(parent="MAT-STE-900", item_code="TP-SEN",
                                                                         t_warehouse="TP", transfer_qty=50)])
ds = LC.so_no()
kiem("ba phiếu nhập tạm, cũ trước, đúng chứng từ / dòng / mã / kho / số",
     [(x.loai, x.chung_tu, x.dong, x.item, x.kho, x.so, x.con) for x in ds]
     == [("Sales Invoice", "SI-1", "r1", "TP-SEN", "TP", 4, 4), ("Sales Invoice", "SI-2", "r1", "TP-SEN", "TP", 6, 6),
         ("Delivery Note", "DN-1", "r1", "TP-SEN", "CH Ba", 2, 2)], ds)
kiem("… phiếu kho khác (không dấu) không tính", all(x.nhap != "MAT-STE-900" for x in ds))
kiem("lọc theo mã / kho", no_cua("TP-SEN", "TP") == 10 and no_cua("TP-SEN", "CH Ba") == 2 and no_cua("TP-CU", "TP") == 0)
S.se["MAT-STE-002"].docstatus = 2
kiem("phiếu nhập tạm đã huỷ không còn là nợ", no_cua() == 4)
S.se["MAT-STE-002"].docstatus = 1

print("\n-- trừ nợ từ lô mới nhập --")
nhan("TP-SEN", "TP", "SEN-HSD150627", 7)
ra = LC.tra_no("TP-SEN", "TP", "SEN-HSD150627", 7, ("SX Phieu Nhap TP", "PN-1"))
kiem("nhận 7: trả HẾT nợ SI-1 (4) rồi 3 của SI-2 — nợ cũ trước",
     [(x.chung_tu, x.so, x.lo) for x in ra] == [("SI-1", 4, "SEN-HSD150627"), ("SI-2", 3, "SEN-HSD150627")], ra)
se = S.se[ra[0].phieu]
kiem("… mỗi phần một phiếu Material Issue từ lô mới, ghi sổ lúc này, trỏ về phiếu nhập tạm + nguồn",
     se.purpose == "Material Issue" and se.docstatus == 1 and not se.get("set_posting_time")
     and LC.doc_dau(se.remarks) == ["sx-lo-cho:tra", "MAT-STE-001", "SX Phieu Nhap TP", "PN-1"]
     and [(r.item_code, r.s_warehouse, r.batch_no, r.qty) for r in se["items"]] == [("TP-SEN", "TP", "SEN-HSD150627", 4)],
     se)
kiem("… lô mới còn 0, nợ kho TP còn 3 (SI-2), kho CH Ba vẫn 2", ton("TP-SEN", "TP", "SEN-HSD150627") == 0
     and no_cua() == 3 and no_cua("TP-SEN", "CH Ba") == 2 and [x.con for x in LC.so_no("TP-SEN", "TP")] == [0, 3])
nhan("TP-SEN", "TP", "SEN-HSD200627", 2)
ra = LC.tra_no("TP-SEN", "TP", "SEN-HSD200627", 10, ("tay", "ql@x"))
kiem("không trừ quá số lô đang có (lô có 2, xin 10 → trả 2)", [x.so for x in ra] == [2] and no_cua() == 1, ra)
nhan("TP-SEN", "TP", "SEN-HSD250627", 50)
ra = LC.tra_no("TP-SEN", "TP", "SEN-HSD250627", 0.5, ("tay", "ql@x"))
kiem("… không quá số xin (0,5)", [x.so for x in ra] == [0.5] and no_cua() == 0.5, ra)
ra = LC.tra_no("TP-SEN", "TP", "SEN-HSD250627", 50, ("tay", "ql@x"))
kiem("không trả quá nợ (còn 0,5 → 0,5, lô còn 49)", [x.so for x in ra] == [0.5] and no_cua() == 0
     and ton("TP-SEN", "TP", "SEN-HSD250627") == 49, ra)
kiem("hết nợ: trả nữa không lập phiếu nào", LC.tra_no("TP-SEN", "TP", "SEN-HSD250627", 50, ("tay", "x")) == [])
kiem("phiếu trả cho đúng chứng từ bán (truy xuất)", LC.ban_cua_tra(S.se[ra[0].phieu].remarks) == ("Sales Invoice",
                                                                                                    "SI-2")
     and LC.ban_cua_tra("Huỷ hàng vỡ") is None and LC.ban_cua_tra(S.se["MAT-STE-001"].remarks) is None)

print("\n-- duyệt phiếu nhập kho TP: tự trừ --")
lam_moi()
lo = LC.lo_cho_cua("TP-SEN")
S.hoi.clear()
kiem("chưa từng có nợ lô chờ → hỏi MỘT lần (có phiếu nhập tạm nào không), không lập / báo gì",
     LC.tra_sau_nhap(phieu_nhap(), [("TP-SEN", "SEN-HSD1", 5), ("TP-SEN", "SEN-HSD2", 5)]) == [] and not S.msg
     and not S.se and S.hoi == {"Stock Entry": 1}, S.hoi)
d = ban(rows=[dong(qty=4)])
LC.nhap_tam(d, d["items"][0], 4, lo)
nhan("TP-SEN", "TP", "SEN-HSD150627", 10)
nhan("TP-CU", "TP", "CU-HSD1", 5)
ra = LC.tra_sau_nhap(phieu_nhap(), [("TP-SEN", lo, 3), ("TP-SEN", "SEN-HSD-0", 0), ("TP-SEN", "SEN-HSD150627", 10),
                                    ("TP-CU", "CU-HSD1", 5)])
kiem("trả 4 từ lô vừa nhập; lô chờ (dù đang còn 4) / số 0 / mã không nợ bỏ qua", [(x.chung_tu, x.so, x.lo) for x in ra]
     == [("SI-1", 4, "SEN-HSD150627")] and no_cua() == 0 and ton("TP-SEN", "TP", "SEN-HSD150627") == 6, ra)
kiem("… nguồn trả là phiếu nhập kho TP", LC.doc_dau(S.se[ra[0].phieu].remarks)[2:] == ["SX Phieu Nhap TP", "PN-1"])
kiem("… báo xanh, nêu chứng từ + số + lô", len(S.msg) == 1 and S.msg[0].indicator == "blue"
     and "Sales Invoice SI-1: 4 từ lô SEN-HSD150627" in S.msg[0].msg, S.msg)
lam_moi()
lo = LC.lo_cho_cua("TP-SEN")
for t, q in (("SI-1", 3), ("SI-2", 4)):
    d = ban(ten=t, rows=[dong(qty=q)])
    LC.nhap_tam(d, d["items"][0], q, lo)
d = ban(ten="DN-1", dt="Delivery Note", rows=[dong(kho="CH Ba", qty=2)])
LC.nhap_tam(d, d["items"][0], 2, lo)
nhan("TP-SEN", "TP", "SEN-HSD150627", 10)
LC.tra_sau_nhap(phieu_nhap(kho="TP"), [("TP-SEN", "SEN-HSD150627", 10)])
kiem("phiếu nhập vào kho TP: trả nợ kho TP (3 + 4), nợ cửa hàng CH Ba (2) để nguyên", no_cua() == 0
     and no_cua("TP-SEN", "CH Ba") == 2)
lam_moi()
lo = LC.lo_cho_cua("TP-SEN")
for t, q in (("SI-1", 3), ("SI-2", 4)):
    d = ban(ten=t, rows=[dong(qty=q)])
    LC.nhap_tam(d, d["items"][0], q, lo)
nhan("TP-SEN", "TP", "SEN-HSD150627", 10)
truoc = (len(S.se), list(S.so))
S.loi_submit = lambda se: se.purpose == "Material Issue" and "SI-2" in se.remarks
ra = LC.tra_sau_nhap(phieu_nhap(), [("TP-SEN", "SEN-HSD150627", 10)])
S.loi_submit = None
kiem("lỗi ở phần trả thứ hai → QUAY LUI cả phần trả nợ (phần trả SI-1 đã ghi cũng bỏ), KHÔNG văng lỗi",
     ra == [] and (len(S.se), S.so) == truoc and no_cua() == 7, (len(S.se), S.so))
kiem("… báo cam: chưa trừ được, nợ còn mở, chỉ chỗ trừ tay", S.msg and S.msg[-1].indicator == "orange"
     and "Nợ còn mở" in S.msg[-1].msg and "Valuation Rate" in S.msg[-1].msg, S.msg)

print("\n-- huỷ chứng từ bán / huỷ phiếu nhập kho TP --")
lam_moi()
lo = LC.lo_cho_cua("TP-SEN")
d1 = ban(ten="SI-1", gio="2026-12-18 08:00:00", rows=[dong(qty=3)])
n1 = LC.nhap_tam(d1, d1["items"][0], 3, lo)
S.so.append({"se": "BAN-SI-1", "item": "TP-SEN", "kho": "TP", "lo": lo, "qty": -3})
d2 = ban(ten="SI-2", gio="2026-12-19 08:00:00", rows=[dong(qty=4)])
n2 = LC.nhap_tam(d2, d2["items"][0], 4, lo)
S.so.append({"se": "BAN-SI-2", "item": "TP-SEN", "kho": "TP", "lo": lo, "qty": -4})
d3 = ban(ten="SI-12", gio="2026-12-19 09:00:00", rows=[dong(qty=1)])
n3 = LC.nhap_tam(d3, d3["items"][0], 1, lo)
S.so.append({"se": "BAN-SI-12", "item": "TP-SEN", "kho": "TP", "lo": lo, "qty": -1})
nhan("TP-SEN", "TP", "SEN-HSD150627", 5)
r1 = LC.tra_sau_nhap(phieu_nhap("PN-1"), [("TP-SEN", "SEN-HSD150627", 5)])
nhan("TP-SEN", "TP", "SEN-HSD200627", 5)
r2 = LC.tra_sau_nhap(phieu_nhap("PN-2"), [("TP-SEN", "SEN-HSD200627", 5)])
kiem("(dựng: SI-1 3 trả từ PN-1; SI-2 4 = 2 từ PN-1 + 2 từ PN-2; SI-12 1 từ PN-2)",
     [(x.chung_tu, x.so) for x in r1 + r2] == [("SI-1", 3), ("SI-2", 2), ("SI-2", 2), ("SI-12", 1)], r1 + r2)
kiem("phần đã trả từ một phiếu nhập (để huỷ phiếu nhập cộng lại)",
     LC.so_tra_tu("SX Phieu Nhap TP", "PN-1") == {("TP-SEN", "SEN-HSD150627"): 5}
     and LC.so_tra_tu("SX Phieu Nhap TP", "PN-2") == {("TP-SEN", "SEN-HSD200627"): 3}
     and LC.so_tra_tu("SX Phieu Nhap TP", "PN-9") == {})
# huỷ hoá đơn SI-2: ERPNext đảo bút xuất lô chờ của nó trước (on_cancel của chứng từ), rồi hook
S.so = [x for x in S.so if x["se"] != "BAN-SI-2"]
LC.huy_theo(d2)
huy = [k for k, v in S.se.items() if v.docstatus == 2]
kiem("huỷ SI-2: huỷ 2 phiếu trả của nó (lô PN-1, PN-2 nhận lại 2 + 2) rồi phiếu nhập tạm của nó",
     sorted(huy) == sorted([x.phieu for x in r1 + r2 if x.chung_tu == "SI-2"] + [n2])
     and ton("TP-SEN", "TP", "SEN-HSD150627") == 2 and ton("TP-SEN", "TP", "SEN-HSD200627") == 4, huy)
kiem("… lô chờ về 0; chứng từ khác (SI-1, SI-12 — tên bắt đầu giống) không đụng",
     ton("TP-SEN", "TP", lo) == 0 and S.se[n1].docstatus == 1 and S.se[n3].docstatus == 1 and no_cua() == 0)
LC.huy_theo(ban(ten="SI-99"))
kiem("huỷ chứng từ không bán thiếu: không làm gì", [k for k, v in S.se.items() if v.docstatus == 2] == huy)
kiem("huỷ phiếu nhập PN-2: huỷ phiếu trả lấy từ nó (SI-12), trả về số phiếu; nợ SI-12 mở lại; PN-1 không đụng",
     LC.huy_tra_tu("SX Phieu Nhap TP", "PN-2") == 1 and no_cua() == 1
     and [x.chung_tu for x in LC.so_no() if x.con > 0] == ["SI-12"] and ton("TP-SEN", "TP", "SEN-HSD200627") == 5
     and ton("TP-SEN", "TP", "SEN-HSD150627") == 2)
kiem("… huỷ lần nữa: không còn gì", LC.huy_tra_tu("SX Phieu Nhap TP", "PN-2") == 0)
S.so = [x for x in S.so if x["se"] != "BAN-SI-1"]
LC.huy_theo(d1)
kiem("huỷ SI-1: chỉ phiếu của SI-1 (trả từ PN-1 + nhập tạm) — SI-12 (tên bắt đầu bằng SI-1) KHÔNG đụng",
     S.se[n1].docstatus == 2 and S.se[n3].docstatus == 1 and S.se[r1[0].phieu].docstatus == 2
     and ton("TP-SEN", "TP", "SEN-HSD150627") == 5 and no_cua() == 1, [(k, v.docstatus) for k, v in S.se.items()])

print("\n-- dòng chưa chọn lô: kho hết hàng bán được chưa --")
lam_moi()
nhan("TP-SEN", "TP", "SEN-A", 3)
nhan("TP-SEN", "TP", "SEN-X", 10)
S.goc[("TP-SEN", "TP", "SEN-CHO")] = 9
S.lo["SEN-CHO"] = {"item": "TP-SEN", "expiry_date": None}
S.khoa = {"SEN-X"}
d = ban(rows=[dong("r2", qty=4)])
kiem("còn lô bán được (SEN-A 3) → chưa hết (phải chọn lô)", LC.het_hang_ban(d, d["items"][0]) is False)
d = ban(rows=[dong("r1", qty=3), dong("r2", qty=4)])
kiem("… dòng khác cùng mã cùng kho đã cần 3 → hết; lô đang thu hồi + số sót lô chờ không tính",
     LC.het_hang_ban(d, d["items"][1]) is True)
d = ban(rows=[dong("r1", qty=3, kho="CH Ba"), dong("r2", qty=4)])
kiem("… dòng ở kho khác không trừ", LC.het_hang_ban(d, d["items"][1]) is False)

print("\n-- thẻ web: quyền --")
lam_moi()
lo = LC.lo_cho_cua("TP-SEN")
d = ban(rows=[dong(qty=4)])
LC.nhap_tam(d, d["items"][0], 4, lo)
nhan("TP-SEN", "TP", "SEN-HSD150627", 10)
S.quyen = set()
loi = []
for f, a in ((LC.danh_sach, {}), (LC.xem_tra, {"item": "TP-SEN", "kho": "TP"}), (LC.tra, {"item": "TP-SEN", "kho": "TP"})):
    try:
        f(**a)
        loi.append(None)
    except PermissionError_ as e:
        loi.append(str(e))
kiem("không có quyền thẻ locho: danh sách / xem / TRỪ đều bị chặn (đang CÓ nợ trừ được thật)",
     all(loi) and S.guard == ["locho"] * 3, loi)
kiem("… và không ghi gì", no_cua() == 4 and len(S.se) == 1)
kiem("ba method web đều whitelist; TRỪ chỉ nhận POST", all(getattr(f, "whitelisted", False) for f in (
    LC.danh_sach, LC.xem_tra, LC.tra)) and LC.tra.methods == ["POST"] and not getattr(LC.xem_tra, "methods", None))
S.quyen = {"locho"}

print("\n-- thẻ web: danh sách / xem / trừ tay --")
lam_moi()
lo = LC.lo_cho_cua("TP-SEN")
for t, q, gio in (("SI-1", 4, "2026-12-15 08:00:00"), ("SI-2", 6, "2026-12-19 08:00:00")):
    d = ban(ten=t, gio=gio, rows=[dong(qty=q)])
    LC.nhap_tam(d, d["items"][0], q, lo)
d = ban(dt="Delivery Note", ten="DN-1", gio="2026-12-17 08:00:00", rows=[dong(kho="CH Ba", qty=2)])
LC.nhap_tam(d, d["items"][0], 2, lo)
nhan("TP-SEN", "TP", "SEN-HSD010627", 3, hsd="2027-06-01")
nhan("TP-SEN", "TP", "SEN-HSD010727", 5, hsd="2027-07-01")
nhan("TP-SEN", "TP", "SEN-HSD010827", 4, hsd="2027-08-01")
nhan("TP-SEN", "TP", "SEN-THUHOI", 9, hsd="2027-09-01")
S.khoa = {"SEN-THUHOI"}
x = LC.danh_sach()
json.dumps(x)
kiem("danh sách: gửi được JSON; bật", x["bat"] is True, x)
g = {(n["item"], n["kho"]): n for n in x["no"]}
kiem("nợ theo (mã, kho), cũ nhất trước: TP 10 (SI-1 4 + SI-2 6), CH Ba 2",
     [(n["kho"], n["con"]) for n in x["no"]] == [("TP", 10), ("CH Ba", 2)], x["no"])
kiem("… từng chứng từ: loại, số, khách, còn nợ",
     [(c["loai"], c["ten"], c["khach"], c["con"]) for c in g[("TP-SEN", "TP")]["chung_tu"]]
     == [("Sales Invoice", "SI-1", "Đại lý Hà", 4), ("Sales Invoice", "SI-2", "Siêu thị B", 6)], g)
kiem("… tên hàng, ĐVT, tuổi nợ cũ nhất (15/12 → 21/12 = 6 ngày), kho đang có bán được (bỏ lô thu hồi, lô chờ)",
     g[("TP-SEN", "TP")]["ten"] == "Bánh TP-SEN" and g[("TP-SEN", "TP")]["dvt"] == "Hộp"
     and g[("TP-SEN", "TP")]["so_ngay"] == 6 and g[("TP-SEN", "TP")]["co"] == 12 and g[("TP-SEN", "CH Ba")]["co"] == 0,
     g)
v = LC.xem_tra(item="TP-SEN", kho="TP")
kiem("xem trước: trừ LÔ MỚI NHẤT trước (HSD xa trước) — 4 lô 08/27, 5 lô 07/27, 1 lô 06/27; không lô thu hồi",
     [(p["lo"], p["so"], p["hsd"]) for p in v["phan"]] == [("SEN-HSD010827", 4, "2027-08-01"),
                                                         ("SEN-HSD010727", 5, "2027-07-01"),
                                                         ("SEN-HSD010627", 1, "2027-06-01")]
     and v["no"] == 10 and v["thieu"] == 0, v)
kiem("… xem trước không ghi gì", no_cua() == 10 and len(S.se) == 3)
v = LC.xem_tra(item="TP-SEN", kho="CH Ba")
kiem("… kho chưa có lô: không phần nào, thiếu 2", v["phan"] == [] and v["thieu"] == 2, v)
for a in ({"item": "TP-SEN"}, {"kho": "TP"}, {}):
    for f in (LC.xem_tra, LC.tra):
        try:
            f(**a)
            kiem(f"{f.__name__} thiếu mã / kho → chặn", False, a)
        except Loi:
            pass
kiem("thiếu mã hoặc kho → chặn (không trừ nhầm nợ mọi mã), không ghi gì", no_cua() == 10 and len(S.se) == 3)
S.loi_submit = lambda se: se.purpose == "Material Issue" and "SEN-HSD010727" in str(se["items"][0].batch_no)
kq = LC.tra(item="TP-SEN", kho="TP")
S.loi_submit = None
kiem("trừ tay lỗi giữa chừng → cả hoặc không: không ghi gì, trả lỗi gọn", kq["xong"] == 0 and kq["phieu"] == []
     and "Valuation Rate" in kq["loi"] and no_cua() == 10 and len(S.se) == 3, kq)
S.goc[("TP-SEN", "TP", "SEN-HSD010827")] = 1          # giữa lúc xem và lúc bấm: lô mới bán bớt còn 1
kq = LC.tra(item="TP-SEN", kho="TP")
kiem("trừ tay tính lại lúc bấm: lô 08/27 còn 1 → 1 + 5 + 3 = 9, nợ còn 1", kq["xong"] == 9 and kq["loi"] is None
     and len(kq["phieu"]) == 4 and no_cua() == 1, kq)
kiem("… danh sách sau khi trừ: chứng từ đã trả hết (SI-1) không còn, SI-2 còn 1",
     [(c["ten"], c["con"]) for n in LC.danh_sach()["no"] if n["kho"] == "TP" for c in n["chung_tu"]] == [("SI-2", 1)])
kiem("… nguồn ghi là trừ tay + người bấm", all(LC.doc_dau(S.se[p].remarks)[2:] == ["tay", "ql@x"] for p in kq["phieu"]))
x = LC.danh_sach()
json.dumps(x)
kiem("đã trừ gần đây: mới trước, lô + HSD, chứng từ bán, nguồn",
     [(t["lo"], t["so"], t["chung_tu"], t["nguon"]) for t in x["da_tra"]][:1] == [("SEN-HSD010627", 3, "SI-2", "tay")]
     and {t["chung_tu"] for t in x["da_tra"]} == {"SI-1", "SI-2"} and all(t["kho"] == "TP" for t in x["da_tra"])
     and x["da_tra"][-1]["hsd"] == "2027-08-01", x["da_tra"])
S.cai_dat.cho_ban_thieu = 0
kiem("tắt ở SX Settings: thẻ vẫn mở (nợ cũ vẫn trừ được), báo đang tắt", LC.danh_sach()["bat"] is False)

print("\n-- dây nối thẻ --")
src = {f: open(f, encoding="utf-8").read() for f in ("sx/config/roles.py", "sx/public/sx/shell.js",
                                                     "sx/public/sx/views/quanly.js")}
kiem("thẻ locho: chỉ Quản lý (CARD_ROLES), có trên màn Quản lý (VIEW_CARDS) cạnh các sổ nợ",
     '    "locho": [QUAN_LY],\n' in src["sx/config/roles.py"] and '"novaohop", "locho", "lohsd",' in src["sx/config/roles.py"])
kiem("… shell biết đường dẫn thẻ; màn Quản lý đặt ở cột trái (việc phải theo dõi)",
     "  locho: './cards/locho.js',\n" in src["sx/public/sx/shell.js"]
     and "'novaohop', 'locho', 'lohsd'" in src["sx/public/sx/views/quanly.js"].split("const COT_TRAI", 1)[1].split("\n")[0])

print("\n-- D262: báo cáo Tồn kho thật (Desk) --")
mod("frappe.utils.nestedset", get_descendants_of=lambda dt, ten: S.con.get((dt, ten), []))
THU = "sx/sx/report/sx_ton_kho_that/"
sp = importlib.util.spec_from_file_location("sx.api.ton_kho", "sx/api/ton_kho.py")
TK = importlib.util.module_from_spec(sp)
sys.modules["sx.api.ton_kho"] = TK
sp.loader.exec_module(TK)
sp = importlib.util.spec_from_file_location("sx_ton_kho_that", THU + "sx_ton_kho_that.py")
BC = importlib.util.module_from_spec(sp)
sp.loader.exec_module(BC)


def bao(**f):
    return [(d["item_code"], d["warehouse"], d["ton_so"], d["no"], d["ton_that"]) for d in BC.execute(_dict(f))[1]]


def ban_thieu(ten_ct, co, q, gio, item="TP-SEN", kho="TP", dt="Sales Invoice"):
    """Bán q mà lô chờ gánh hết phần thiếu q − co."""
    d = ban(dt=dt, ten=ten_ct, gio=gio, rows=[dong(item=item, kho=kho, qty=q)])
    lo = LC.lo_cho_cua(item)
    LC.nhap_tam(d, d["items"][0], q - co, lo)
    S.so.append({"se": f"BAN-{ten_ct}", "item": item, "kho": kho, "lo": lo, "qty": -(q - co)})


lam_moi()
nhan("TP-CU", "TP", "CU-HSD010727", 100)
ban_thieu("SI-2", 0, 1500.5, "2026-12-19 08:00:00")
ban_thieu("SI-1", 0, 40, "2026-12-18 08:00:00")
ban_thieu("DN-1", 0, 2, "2026-12-20 09:00:00", kho="CH Ba", dt="Delivery Note")
truoc = chup()
cot, dl, nhac, _bd, tong = BC.execute({})
kiem("sổ ERPNext hiện 0, báo cáo hiện ÂM đúng phần bán thiếu; thiếu nhiều nhất lên đầu, mã không nợ xuống cuối",
     bao() == [("TP-SEN", "TP", 0, 1540.5, -1540.5), ("TP-SEN", "CH Ba", 0, 2, -2), ("TP-CU", "TP", 100, 0, 100)], bao())
kiem("… nợ từ ngày cũ nhất (không theo thứ tự lập), kể đủ chứng từ + số còn", dl[0]["no_tu"] == "2026-12-18"
     and dl[0]["chung_tu"] == "SI-1 (40), SI-2 (1500,5)" and dl[2]["no_tu"] is None and dl[2]["chung_tu"] == "", dl)
kiem("… tên hàng, ĐVT; mỗi ô của dòng đều có cột (ô thừa / thiếu là cột trống)", (dl[0]["item_name"], dl[0]["stock_uom"])
     == ("Bánh TP-SEN", "Hộp") and [c["fieldname"] for c in cot] == list(dl[0]), list(dl[0]))
kiem("… ô tổng: 2 dòng âm (đỏ), 2 dòng nợ; câu nhắc nói số âm là thiếu hàng",
     [(t["value"], t["indicator"]) for t in tong] == [(2, "Red"), (2, "Orange")] and "ÂM" in nhac, tong)
kiem("… CHỈ XEM: không ghi phiếu / sổ nào", chup() == truoc)
kiem("lọc kho: kho lá, và kho NHÓM lấy cả kho con", bao(warehouse="CH Ba") == [("TP-SEN", "CH Ba", 0, 2, -2)]
     and [x[:2] for x in bao(warehouse="Kho TP")] == [("TP-SEN", "TP"), ("TP-CU", "TP")], bao(warehouse="Kho TP"))
kiem("lọc mã", bao(item_code="TP-CU") == [("TP-CU", "TP", 100, 0, 100)] and {x[0] for x in bao(item_code="TP-SEN")}
     == {"TP-SEN"})
kiem("lọc nhóm hàng cha lấy cả nhóm con", {x[0] for x in bao(item_group="Thành phẩm")} == {"TP-SEN"}
     and {x[0] for x in bao(item_group="Bột")} == {"TP-CU"})
kiem("chỉ mã đang nợ: bỏ mã không nợ; để trống / 0 thì hiện hết", {x[0] for x in bao(chi_no=1)} == {"TP-SEN"}
     and len(bao(chi_no=0)) == 3 and len(bao(chi_no="0")) == 3)
nhan("TP-SEN", "TP", "SEN-HSD010727", 2000)
kiem("hàng về mà chưa trừ nợ: tồn sổ 2000, tồn thật 459,5; còn nợ đứng trước mã không nợ dù tên sau",
     bao(warehouse="TP") == [("TP-SEN", "TP", 2000, 1540.5, 459.5), ("TP-CU", "TP", 100, 0, 100)], bao(warehouse="TP"))
LC.tra_sau_nhap(phieu_nhap(), [("TP-SEN", "SEN-HSD010727", 2000)])
kiem("trừ nợ xong: tồn sổ = tồn thật, hết nợ — tồn thật KHÔNG đổi vì trừ nợ",
     sorted(bao(warehouse="TP")) == [("TP-CU", "TP", 100, 0, 100), ("TP-SEN", "TP", 459.5, 0, 459.5)], bao(warehouse="TP"))
kiem("… dòng đã hết nợ không còn kể chứng từ / ngày nợ cũ", [(d["no_tu"], d["chung_tu"]) for d in
     BC.execute(_dict(item_code="TP-SEN", warehouse="TP"))[1]] == [(None, "")])
S.goc[("TP-CU", "TP", "CU-HSD010727")] = 1e-12
kiem("sai số làm tròn của kho (1e-12) không thành dòng 0", [x[0] for x in bao(warehouse="TP")] == ["TP-SEN"])
lam_moi()
ban_thieu("SI-1", 0, 40, "2026-12-18 08:00:00")
nhan("TP-SEN", "TP", "SEN-HSD010727", 40)
r = BC.execute({})
kiem("tồn sổ vừa đủ trả nợ: tồn thật 0, vẫn hiện dòng, KHÔNG đếm là âm", bao() == [("TP-SEN", "TP", 40, 40, 0)]
     and [t["value"] for t in r[4]] == [0, 1], r)
lam_moi()
r = BC.execute(None)
kiem("kho trống, không bộ lọc: bảng rỗng, ô tổng xanh, không lỗi", r[1] == [] and [t["indicator"] for t in r[4]]
     == ["Green", "Green"])
j = json.load(open(THU + "sx_ton_kho_that.json", encoding="utf-8"))
kiem("tệp Report nạp được khi migrate: đúng thư mục, chuẩn, Script Report, module SX, đang bật, đủ __init__.py",
     (j["doctype"], j["name"], j["report_name"], j["is_standard"], j["report_type"], j["module"], j["disabled"])
     == ("Report", "SX Ton Kho That", "SX Ton Kho That", "Yes", "Script Report", "SX", 0)
     and os.path.basename(THU[:-1]) == j["name"].replace(" ", "_").lower()
     and os.path.exists("sx/sx/report/__init__.py") and os.path.exists(THU + "__init__.py"), j)
kiem("… quyền: quản lý + kho; KHÔNG để trống (trống là ai cũng xem được); DocType gốc Item (người Desk nào cũng có "
     "quyền báo cáo — Bin thì System Manager / SX Quan Ly không có)",
     {x["role"] for x in j["roles"]} == {"SX Quan Ly", "System Manager", "Production Manager", "Stock User",
                                         "Stock Manager"} and j["ref_doctype"] == "Item", j["roles"])
kq = subprocess.run(["node", "-e", """
const frappe = { query_reports: {} }, __ = (s) => s;
eval(require('fs').readFileSync(process.argv[1], 'utf8'));
const r = frappe.query_reports['SX Ton Kho That'];
const f = (ten, d) => r.formatter(d[ten], [], { fieldname: ten }, d, (v) => `<div>${v}</div>`);
let t; r.onload({ page: { set_title: (x) => { t = x; } } });
console.log(JSON.stringify({ loc: r.filters.map((x) => [x.fieldname, x.options || x.fieldtype]), t,
  am: f('ton_that', { ton_that: -40 }), duong: f('ton_that', { ton_that: 40 }), khac: f('no', { no: 40, ton_that: -40 }),
  rong: r.formatter('', [], { fieldname: 'ton_that' }, undefined, (v) => 'x') }));
""", THU + "sx_ton_kho_that.js"], capture_output=True, text=True)
j = json.loads(kq.stdout) if kq.returncode == 0 else {}
kiem("tệp .js: đăng ký đúng tên báo cáo, bộ lọc trùng tên máy chủ đọc, tiêu đề có dấu", j.get("t") == "Tồn kho thật"
     and j.get("loc") == [["warehouse", "Warehouse"], ["item_code", "Item"], ["item_group", "Item Group"],
                          ["chi_no", "Check"]], kq.stderr or j)
kiem("… chỉ tồn thật ÂM tô đỏ, giữ định dạng số của Frappe; dòng không dữ liệu không văng lỗi",
     "red" in j.get("am", "") and "<div>-40</div>" in j.get("am", "") and j.get("duong") == "<div>40</div>"
     and j.get("khac") == "<div>40</div>" and j.get("rong") == "x", j)
kiem("bản dịch vi: tìm \"Tồn kho thật\" trên thanh tìm Desk ra báo cáo",
     open("sx/translations/vi.csv", encoding="utf-8").read() == "SX Ton Kho That,Tồn kho thật\n")

print("\n-- D264: thẻ Tồn kho thành phẩm (tab Nhập kho) --")
lam_moi()
S.quyen = {"tonkho"}
nhan("TP-CU", "TP", "CU-HSD010727", 100)
ban_thieu("SI-1", 0, 40, "2026-12-18 08:00:00")
S.tp = ["TP-CU"]
x = TK.danh_sach()
json.dumps(x)
kiem("đủ ô cho thẻ, âm trước; mã còn nợ vẫn kể dù đã ngừng dùng (không còn trong danh sách thành phẩm)",
     x == {"dong": [{"item": "TP-SEN", "ten": "Bánh TP-SEN", "kho": "TP", "dvt": "Hộp", "ton_so": 0, "no": 40,
                     "ton_that": -40, "no_tu": "2026-12-18", "chung_tu": "SI-1 (40)"},
                    {"item": "TP-CU", "ten": "Bánh TP-CU", "kho": "TP", "dvt": "Hộp", "ton_so": 100, "no": 0,
                     "ton_that": 100, "no_tu": None, "chung_tu": ""}]}, x)
S.tp = ["TP-SEN"]
kiem("mã không phải thành phẩm (nguyên liệu, BTP) và không nợ: không có trên thẻ", [d["item"] for d in
     TK.danh_sach()["dong"]] == ["TP-SEN"])
S.quyen, S.hoi = set(), {}
try:
    TK.danh_sach()
    chan = False
except PermissionError_:
    chan = True
kiem("không có quyền thẻ tonkho: chặn ở dòng đầu, chưa đọc gì", chan and S.hoi == {} and TK.danh_sach.whitelisted, S.hoi)
kiem("quyền: thủ kho + quản lý; thẻ ở ĐẦU tab Nhập kho (cảnh báo phải thấy ngay); shell biết đường dẫn",
     '    "tonkho": [THU_KHO, QUAN_LY],\n' in src["sx/config/roles.py"]
     and '"nhapkho": ["tonkho", "nhapkhotp",' in src["sx/config/roles.py"]
     and "  tonkho: './cards/tonkho.js',\n" in src["sx/public/sx/shell.js"])

print("\n-- D263: chuyển kho đưa hàng vào kho đang nợ → tự trừ --")


def chuyen(dong_, purpose="Material Transfer", goi=False):
    """Phiếu chuyển kho đã gửi: [(mã, kho đi, kho đến, lô, số)] → chạy hook on_submit."""
    d = new_doc("Stock Entry")
    d.doctype, d.purpose = "Stock Entry", purpose
    for i, di, den, lo, so in dong_:
        d.append("items", {"item_code": i, "s_warehouse": di, "t_warehouse": den, "batch_no": lo, "qty": so})
    d.insert()
    if goi:
        S.goi_lo.add(d.name)
    d.submit()
    S.msg.clear()
    return d, LC.tra_sau_chuyen(d)


def no_ch():
    lam_moi()
    ban_thieu("SI-1", 0, 10, "2026-12-18 08:00:00", kho="CH Ba")
    ban_thieu("DN-1", 0, 30, "2026-12-19 08:00:00", kho="CH Ba", dt="Delivery Note")
    ban_thieu("SI-2", 0, 5, "2026-12-19 08:00:00", kho="CH Tư")
    nhan("TP-SEN", "TP", "SEN-HSD010727", 100)
    nhan("TP-SEN", "TP", "SEN-HSD010827", 100)


no_ch()
d, ra = chuyen([("TP-SEN", "TP", "CH Ba", "SEN-HSD010727", 60)])
kiem("chuyển 60 về cửa hàng đang nợ 40: trả nợ cũ trước, lô ở cửa hàng còn 20, hết nợ kho đó",
     [(x.chung_tu, x.so, x.lo) for x in ra] == [("SI-1", 10, "SEN-HSD010727"), ("DN-1", 30, "SEN-HSD010727")]
     and ton("TP-SEN", "CH Ba", "SEN-HSD010727") == 20 and no_cua(kho="CH Ba") == 0, ra)
kiem("… nợ kho KHÁC không đụng; kho đi chỉ bớt đúng số chuyển", no_cua(kho="CH Tư") == 5
     and ton("TP-SEN", "TP", "SEN-HSD010727") == 40)
kiem("… phiếu xuất trả trỏ về phiếu chuyển; báo xanh \"vừa chuyển tới\"",
     all(LC.doc_dau(S.se[x.phieu].remarks)[2:] == ["Stock Entry", d.name] for x in ra)
     and [m.indicator for m in S.msg] == ["blue"] and "vừa chuyển tới" in S.msg[0].msg and "SI-1: 10 từ lô" in S.msg[0].msg,
     S.msg)
try:
    copy.deepcopy(d).cancel()
    am = False
except Loi:
    am = True
LC.truoc_huy_chuyen(d)
d.cancel()
kiem("huỷ phiếu chuyển: gỡ phần đã trừ TRƯỚC (không gỡ thì ERPNext báo lô âm) → nợ mở lại đủ 40, lô về kho cũ",
     am and no_cua(kho="CH Ba") == 40 and ton("TP-SEN", "TP", "SEN-HSD010727") == 100
     and ton("TP-SEN", "CH Ba", "SEN-HSD010727") == 0, (am, no_cua(kho="CH Ba")))

no_ch()
_d, ra = chuyen([("TP-SEN", "TP", "CH Ba", "SEN-HSD010727", 7), ("TP-SEN", "TP", "CH Ba", "SEN-HSD010827", 8),
                 ("TP-SEN", "TP", "CH Ba", "SEN-HSD010727", 5)], goi=True)
kiem("lô chỉ có ở gói lô của sổ cái (ERPNext tự chọn), nhiều dòng cùng lô: trừ đủ 20, còn nợ 20",
     sum(x.so for x in ra) == 20 and no_cua(kho="CH Ba") == 20 and ton("TP-SEN", "CH Ba", "SEN-HSD010727") == 0
     and ton("TP-SEN", "CH Ba", "SEN-HSD010827") == 0, ra)

no_ch()
nhan("TP-SEN", "CH Ba", "SEN-HSD010727", 50)
_d, ra = chuyen([("TP-SEN", "TP", "CH Ba", "SEN-HSD010727", 6)])
kiem("lô đó cửa hàng đã có sẵn 50: chỉ trừ tối đa số VỪA chuyển tới (6)", sum(x.so for x in ra) == 6
     and ton("TP-SEN", "CH Ba", "SEN-HSD010727") == 50, ra)

no_ch()
S.khoa = {"SEN-HSD010727"}
_d, ra = chuyen([("TP-SEN", "TP", "CH Ba", "SEN-HSD010727", 9), ("TP-SEN", "TP", "CH Ba", "SEN-HSD010827", 4)])
kiem("lô đang thu hồi / chưa duyệt xuất xưởng: KHÔNG trừ, báo cam tên lô; lô khác cùng phiếu vẫn trừ",
     [(x.lo, x.so) for x in ra] == [("SEN-HSD010827", 4)] and no_cua(kho="CH Ba") == 36
     and [m.indicator for m in S.msg] == ["blue", "orange"] and "SEN-HSD010727 ở kho CH Ba" in S.msg[1].msg
     and "010827" not in S.msg[1].msg, S.msg)

no_ch()
S.loi_submit = lambda se: se.purpose == "Material Issue" and "DN-1" in se.remarks
_d, ra = chuyen([("TP-SEN", "TP", "CH Ba", "SEN-HSD010727", 60)])
S.loi_submit = None
kiem("lỗi giữa chừng: quay lui cả phần trừ, báo cam, phiếu chuyển vẫn còn hiệu lực", ra == [] and no_cua(kho="CH Ba") == 40
     and ton("TP-SEN", "CH Ba", "SEN-HSD010727") == 60 and [m.indicator for m in S.msg] == ["orange"]
     and "Chưa trừ được" in S.msg[0].msg, S.msg)

no_ch()
kq = [chuyen([("TP-SEN", None, "CH Ba", "SEN-HSD010727", 9)], purpose="Material Receipt")[1],
      chuyen([("TP-SEN", "TP", "CH Năm", "SEN-HSD010727", 9)])[1]]
kiem("phiếu kho loại khác (Material Receipt), hay chuyển tới kho không nợ: không trừ, không báo gì",
     kq == [[], []] and no_cua(kho="CH Ba") == 40 and S.msg == [], (kq, S.msg))
S.khoa = {"SEN-HSD010727"}
_d, ra = chuyen([("TP-SEN", "TP", "CH Năm", "SEN-HSD010727", 9)])
kiem("lô bị khoá chuyển tới kho KHÔNG nợ: không báo cam (không liên quan nợ)", ra == [] and S.msg == [], S.msg)
S.khoa = set()
no_ch()
nhan("TP-SEN", "CH Tư", "SEN-HSD010727", 50)
_d, ra = chuyen([("TP-SEN", "CH Tư", "CH Năm", "SEN-HSD010727", 9)], goi=True)
kiem("kho ĐI đang nợ: chuyển hàng khỏi đó không làm trừ nợ của nó", ra == [] and no_cua(kho="CH Tư") == 5
     and ton("TP-SEN", "CH Tư", "SEN-HSD010727") == 41, ra)
nhan("TP-SEN", "CH Ba", "SEN-HSD010927", 12)
ra = LC.tra_sau_nhap(_dict(doctype="SX Phieu Nhap TP", name="PN-CH", kho_dich="CH Ba"), [("TP-SEN", "SEN-HSD010927", 12)])
kiem("phiếu nhập TP vào kho khác TP: trả đúng nợ kho đích", sum(x.so for x in ra) == 12 and no_cua(kho="CH Ba") == 28, ra)
_d2, _ra = chuyen([("TP-SEN", "TP", "CH Ba", "SEN-HSD010827", 40)])
no_truoc = no_cua(kho="CH Ba")
LC.truoc_huy_chuyen(_dict(_d2, purpose="Material Issue"))
kiem("huỷ phiếu kho loại khác: không gỡ gì", no_truoc == 0 and no_cua(kho="CH Ba") == 0)
nhan("TP-CU", "TP", "CU-HSD010727", 100)
S.hoi = {}
chuyen([("TP-CU", "TP", "CH Ba", "CU-HSD010727", 1)])
kiem("mã chưa từng bán thiếu (chuyển nguyên liệu hằng ngày): thôi ngay, không đọc sổ nợ", "Stock Entry" not in S.hoi
     and "Stock Ledger Entry" not in S.hoi, S.hoi)
hk = {}
exec(compile(open("sx/hooks.py", encoding="utf-8").read(), "hooks", "exec"), hk)
se_hk = hk["doc_events"]["Stock Entry"]
kiem("hooks: trừ nợ sau chốt thu hồi; gỡ ở before_cancel (on_cancel là muộn)",
     se_hk["on_submit"] == ["sx.api.thuhoi.kiem_xuat", "sx.api.pos_lo.bao_chia", "sx.api.lo_cho.tra_sau_chuyen"]
     and se_hk["before_cancel"] == "sx.api.lo_cho.truoc_huy_chuyen" and se_hk["before_submit"]
     == "sx.api.thuhoi.kiem_xuat", se_hk)

print("\n-- cài đặt --")
cd = json.load(open("sx/sx/doctype/sx_settings/sx_settings.json", encoding="utf-8"))
o = next((f for f in cd["fields"] if f["fieldname"] == "cho_ban_thieu"), {})
kiem("SX Settings có ô Check \"cho_ban_thieu\", mặc định BẬT, nằm trong field_order ngay sau chặn thiếu lô",
     o.get("fieldtype") == "Check" and o.get("default") == "1" and "lô chờ" in o.get("label", "")
     and cd["field_order"][cd["field_order"].index("chan_ban_thieu_lo") + 1] == "cho_ban_thieu", o)

print()
if hong:
    print(f"LOCHO-HỎNG ({hong})")
    sys.exit(1)
print("LOCHO-OK")
