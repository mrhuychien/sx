"""D259 — huỷ hoá đơn bị phiếu kiểm kê ghi sau khoá (sx.api.huy_lui). Câu SQL của lệnh chạy THẬT trên SQLite; chứng
từ do một ERPNext giả làm, kiểm ĐÚNG các điều ERPNext 16 kiểm (đã đọc mã v16):
  · ghi / huỷ chứng từ có lô: có phiếu Stock Reconciliation ghi SAU trên cùng lô, cùng kho → chặn
    (SerialandBatchBundle.check_future_entries_exists — cả khi huỷ phiếu kiểm kê);
  · lô không được có điểm âm trong lịch sử (cộng dồn theo giờ ghi sổ, giờ tạo) sau khi ghi / huỷ;
  · phiếu kiểm kê: số sổ của từng dòng tính tại giờ ghi; dòng không đổi bị bỏ; không còn dòng nào →
    EmptyStockReconciliationItemsError; dòng xuất (số sổ) + dòng nhập (số đếm) mỗi lô.
Ca thật (12/2026): huỷ hoá đơn bán TLT-HSD180927 → "Since the stock reconciliation exists for future dates…"
(MAT-RECO-2026-00038); huỷ phiếu đó → "Batch No TLT-HSD180927 … has negative stock of quantity -40.0".

Chạy: python3 scripts/test-huylui.py   (verify.sh gọi sẵn)
"""

import copy
import importlib.util
import json
from decimal import Decimal
import os
import re
import sqlite3
import sys
import types
from datetime import date, datetime, timedelta

GOC = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
os.chdir(GOC)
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


class EmptyStockReconciliationItemsError(Exception):
    pass


def get_datetime(x=None):
    if isinstance(x, datetime):
        return x
    if isinstance(x, date):
        return datetime(x.year, x.month, x.day)
    return datetime.fromisoformat(str(x))


def ts(x):
    return str(get_datetime(x))


# ═══════════════════════════════════════════════════════════════════ ERPNext giả ══
con = sqlite3.connect(":memory:", isolation_level=None)
con.row_factory = sqlite3.Row
con.executescript("""
create table `tabSerial and Batch Entry` (parent text, item_code text, warehouse text, batch_no text, qty real,
  posting_datetime text, creation int, is_cancelled int, docstatus int, type_of_transaction text, voucher_type text,
  voucher_no text);
create table `nb` (item_code text, warehouse text, qty real, posting_datetime text, creation int, is_cancelled int,
  voucher_type text, voucher_no text);
""")
SQL_LOG = []


def sql(q, args=None, as_dict=False):
    SQL_LOG.append(q)
    q2 = re.sub(r"%\((\w+)\)s", lambda m: f":{m.group(1)}", q)
    rows = con.execute(q2, dict(args or {})).fetchall()
    return [_dict(dict(r)) for r in rows] if as_dict else [tuple(r) for r in rows]


S = {"tao": 0, "goi": 0, "so": {}, "docs": {}, "nhat_ky": [], "loi_huy": {}, "loi_gui": {}}
ITEM = {"TLT": _dict(name="TLT", has_batch_no=1, has_serial_no=0),
        "BANH": _dict(name="BANH", has_batch_no=1, has_serial_no=0),
        "NL": _dict(name="NL", has_batch_no=0, has_serial_no=0),
        "SR": _dict(name="SR", has_batch_no=1, has_serial_no=1)}
TP, CH = "Thành phẩm - HGC", "CH Tuệ Tĩnh - HGC"


def _tao():
    S["tao"] += 1
    return S["tao"]


def _ten(dt):
    tien = {"Stock Entry": "STE", "Stock Reconciliation": "MAT-RECO", "Sales Invoice": "SINV",
            "Delivery Note": "DN", "Comment": "CMT"}[dt]
    S["so"][dt] = S["so"].get(dt, 0) + 1
    return f"{tien}-{S['so'][dt]:03d}"


def _ghi_lo(doc, item, kho, lo, q, luc, kieu=None):
    S["goi"] += 1
    goi = f"SABB-{S['goi']}"
    con.execute("insert into `tabSerial and Batch Entry` values (?,?,?,?,?,?,?,?,?,?,?,?)",
                (goi, item, kho, lo, q, ts(luc), _tao(), 0, 1, kieu or ("Inward" if q > 0 else "Outward"),
                 doc.doctype, doc.name))
    return goi


def _ghi_nb(doc, item, kho, q, luc):
    con.execute("insert into nb values (?,?,?,?,?,?,?,?)", (item, kho, q, ts(luc), _tao(), 0, doc.doctype, doc.name))


def _luc(doc):
    return get_datetime(f"{doc.posting_date} {doc.posting_time}")


def _future_reco(doc, ba, luc):
    """check_future_entries_exists: phiếu kiểm kê đã gửi ghi sau, cùng mã / kho / lô (không phải chính nó)."""
    for i, w, b in ba:
        r = con.execute("""select voucher_no from `tabSerial and Batch Entry` where voucher_type='Stock Reconciliation'
              and docstatus=1 and is_cancelled=0 and type_of_transaction in ('Inward','Outward') and item_code=?
              and warehouse=? and batch_no=? and posting_datetime > ? and voucher_no != ?""",
                        (i, w, b, ts(luc), doc.name)).fetchall()
        if r:
            raise Loi(f"Since the stock reconciliation exists for future dates, cancel it first. … {b} in {r[0][0]}")


def _ba_cua(doc):
    return {(r[0], r[1], r[2]) for r in con.execute(
        "select item_code, warehouse, batch_no from `tabSerial and Batch Entry` where voucher_type=? and voucher_no=?"
        " and is_cancelled=0", (doc.doctype, doc.name)).fetchall()}


def _kiem_am(ba, nb=()):
    for i, w, b in ba:
        ton = 0.0
        for r in con.execute("""select qty from `tabSerial and Batch Entry` where item_code=? and warehouse=? and
              batch_no=? and is_cancelled=0 and docstatus=1 order by posting_datetime, creation""", (i, w, b)):
            ton += r[0]
            if round(ton, 6) < 0:
                raise Loi(f"Batch No {b} of an Item {i} has negative stock of quantity {round(ton, 1)} in the "
                          f"warehouse {w}")
    for i, w in nb:
        ton = 0.0
        for r in con.execute("""select qty from nb where item_code=? and warehouse=? and is_cancelled=0
              order by posting_datetime, creation""", (i, w)):
            ton += r[0]
            if round(ton, 6) < 0:
                raise Loi(f"{i}: negative stock in {w}")


def _huy_so(doc):
    con.execute("update `tabSerial and Batch Entry` set is_cancelled=1, docstatus=2 where voucher_type=? and "
                "voucher_no=?", (doc.doctype, doc.name))
    con.execute("update nb set is_cancelled=1 where voucher_type=? and voucher_no=?", (doc.doctype, doc.name))


def ton_lo(i, w, b, den=None):
    q = "select coalesce(sum(qty),0) from `tabSerial and Batch Entry` where item_code=? and warehouse=? and " \
        "batch_no=? and is_cancelled=0 and docstatus=1"
    a = [i, w, b]
    if den:
        q += " and posting_datetime <= ?"
        a.append(ts(den))
    return round(con.execute(q, a).fetchone()[0], 6)


def ton_nb(i, w, den=None):
    q, a = "select coalesce(sum(qty),0) from nb where item_code=? and warehouse=? and is_cancelled=0", [i, w]
    if den:
        q += " and posting_datetime <= ?"
        a.append(ts(den))
    return round(con.execute(q, a).fetchone()[0], 6)


class Doc:
    def __init__(self, doctype, **k):
        self.__dict__.update(doctype=doctype, name=None, docstatus=0, items=[], flags=types.SimpleNamespace(),
                             amended_from=None)
        self.__dict__.update(k)

    def get(self, k, d=None):
        return self.__dict__.get(k, d)

    def set(self, k, v):
        self.__dict__[k] = v

    def update(self, d):
        self.__dict__.update(d)

    def append(self, k, v):
        r = _dict(v)
        r.idx = len(getattr(self, k)) + 1
        getattr(self, k).append(r)
        return r

    def insert(self, ignore_permissions=False):
        if self.doctype == "Stock Reconciliation":
            self._reco_validate()
        if self.amended_from:
            self.name = f"{self.amended_from}-1"
        else:
            self.name = self.name or _ten(self.doctype)
        S["docs"][(self.doctype, self.name)] = self
        S["nhat_ky"].append(("insert", self.doctype, self.name))
        return self

    def submit(self):
        S["nhat_ky"].append(("submit", self.doctype, self.name))
        if S["loi_gui"].get(self.name):
            raise Loi(S["loi_gui"][self.name])
        if self.doctype == "Stock Entry":
            luc = _luc(self)
            ba = {(r.item_code, r.t_warehouse, r.batch_no) for r in self.items if r.batch_no}
            _future_reco(self, ba, luc)
            for r in self.items:
                if r.batch_no:
                    _ghi_lo(self, r.item_code, r.t_warehouse, r.batch_no, r.qty, luc)
                else:
                    _ghi_nb(self, r.item_code, r.t_warehouse, r.qty, luc)
            _kiem_am(ba, {(r.item_code, r.t_warehouse) for r in self.items if not r.batch_no})
        elif self.doctype == "Stock Reconciliation":
            self._reco_submit()
        self.docstatus = 1

    def cancel(self):
        S["nhat_ky"].append(("cancel", self.doctype, self.name))
        if self.docstatus != 1:
            raise Loi(f"{self.name}: chỉ huỷ được chứng từ đã gửi")
        if S["loi_huy"].get(self.name):
            raise Loi(S["loi_huy"][self.name])
        ba = _ba_cua(self)
        _future_reco(self, ba, _luc(self))
        nb = {(r[0], r[1]) for r in con.execute("select item_code, warehouse from nb where voucher_type=? and "
                                                "voucher_no=?", (self.doctype, self.name)).fetchall()}
        con.execute("savepoint huy_doc")              # ERPNext: lỗi thì cả giao dịch quay lui
        try:
            _huy_so(self)
            _kiem_am(ba, nb)
        except Exception:
            con.execute("rollback to savepoint huy_doc")
            raise
        self.docstatus = 2

    # ── phiếu kiểm kê ──
    def _reco_validate(self):
        luc = _luc(self)
        giu = []
        for r in self.items:
            it = ITEM[r.item_code]
            if it.has_batch_no and not r.batch_no:
                raise Loi(f"Row # {r.idx}: Please add Serial and Batch Bundle for Item {r.item_code}")
            r.current_qty = ton_lo(r.item_code, r.warehouse, r.batch_no, luc) if r.batch_no else \
                ton_nb(r.item_code, r.warehouse, luc)
            r.current_valuation_rate = r.valuation_rate          # giá không đổi — chỉ xét số
            if abs(r.qty - r.current_qty) > 1e-9:
                giu.append(r)
        if not giu:
            raise EmptyStockReconciliationItemsError("None of the items have any change in quantity or value.")
        self.items = giu

    def _reco_submit(self):
        luc = _luc(self)
        ba = {(r.item_code, r.warehouse, r.batch_no) for r in self.items if r.batch_no}
        _future_reco(self, ba, luc)
        for r in self.items:
            if r.batch_no:
                r.current_serial_and_batch_bundle = _ghi_lo(self, r.item_code, r.warehouse, r.batch_no,
                                                            -r.current_qty, luc, "Outward") if r.current_qty else None
                r.serial_and_batch_bundle = _ghi_lo(self, r.item_code, r.warehouse, r.batch_no, r.qty, luc,
                                                    "Inward") if r.qty else None
                if not CO_LO_TREN_DONG["v"] and not r.use_serial_batch_fields:
                    r.batch_no = None          # dòng nhập bằng gói lô: ô batch_no trống, lô nằm trong gói
            else:
                _ghi_nb(self, r.item_code, r.warehouse, r.qty - r.current_qty, luc)
        _kiem_am(ba, {(r.item_code, r.warehouse) for r in self.items if not r.batch_no and
                      not ITEM[r.item_code].has_batch_no})


CO_LO_TREN_DONG = {"v": False}


def lap_reco(luc, dong, purpose="Stock Reconciliation", ten=None):
    d = Doc("Stock Reconciliation", company="HGC", purpose=purpose, posting_date=str(get_datetime(luc).date()),
            posting_time=str(get_datetime(luc).time()), expense_account="Chênh lệch kho - HGC",
            cost_center="Chính - HGC", set_posting_time=1, name=ten)
    for item, kho, lo, q, gia in dong:
        d.append("items", {"item_code": item, "warehouse": kho, "batch_no": lo, "qty": q, "valuation_rate": gia})
    d.insert()
    d.submit()
    return d


def ban(luc, dong, ten=None, loai="Sales Invoice", **k):
    """Hoá đơn trừ kho: dòng (mã, kho, lô, số)."""
    k = {"update_stock": 1, "customer": "KH-BL", "customer_name": "KH Bán Lẻ", "grand_total": Decimal("1000000.00"),
         **k}
    d = Doc(loai, posting_date=str(get_datetime(luc).date()), posting_time=str(get_datetime(luc).time()),
            name=ten or _ten(loai), **k)
    d.dong_ban = dong
    S["docs"][(loai, d.name)] = d
    for item, kho, lo, q in dong:
        _future_reco(d, {(item, kho, lo)}, get_datetime(luc))
        _ghi_lo(d, item, kho, lo, -q, luc)
    _kiem_am({(i, w, b) for i, w, b, _q in dong})
    d.docstatus = 1
    return d


def nhap(luc, dong):
    d = Doc("Stock Entry", purpose="Material Receipt", posting_date=str(get_datetime(luc).date()),
            posting_time=str(get_datetime(luc).time()))
    for item, kho, lo, q in dong:
        d.append("items", {"item_code": item, "t_warehouse": kho, "batch_no": lo, "qty": q})
    d.insert()
    d.submit()
    return d


def sua_hd(hd, luc, dong):
    """Amend hoá đơn đã huỷ trên Desk → Submit."""
    d = ban(luc, dong, ten=f"{hd.name}-1")
    d.amended_from = hd.name
    return d


# ── frappe giả ──
def _get_doc(dt, name=None):
    if isinstance(dt, dict):
        d = Doc(dt["doctype"], **{k: v for k, v in dt.items() if k != "doctype"})
        return d
    if (dt, name) not in S["docs"]:
        raise Loi(f"{dt} {name} not found")
    return S["docs"][(dt, name)]


def _exists(dt, name=None):
    return (dt, name) in S["docs"]


def _get_value(dt, name, fields=None, as_dict=False, **k):
    d = S["docs"].get((dt, name))
    if d is None:
        return None
    if isinstance(fields, (list, tuple)):
        v = _dict({f: d.get(f) for f in fields})
        return v if as_dict else tuple(v.values())
    return d.get(fields)


def _khop(d, f):
    for k, v in (f or {}).items():
        x = d.get(k)
        if isinstance(v, tuple) and v[0] == "in":
            if x not in v[1]:
                return False
        elif isinstance(v, tuple) and v[0] == "like":
            if not re.search(re.escape(v[1]).replace("%", ".*"), str(x or ""), re.S | re.I):   # MariaDB: không phân hoa thường
                return False
        elif x != v:
            return False
    return True


def _get_all(dt, filters=None, fields=None, order_by=None, limit=None, or_filters=None, **k):
    if dt == "Item":
        return [_dict(v) for n, v in ITEM.items() if _khop(v, filters)]
    if dt == "Stock Reconciliation Item":
        d = S["docs"].get(("Stock Reconciliation", filters["parent"]))
        return [_dict(r, serial_no=None) for r in (d.items if d else [])]
    ds = [d for (t, n), d in S["docs"].items() if t == dt and _khop(d, filters)
          and (not or_filters or any(_khop(d, {kk: v}) for kk, v in or_filters.items()))]
    if dt in ("Sales Invoice", "Delivery Note") and (order_by or "").startswith("posting_date"):
        ds.sort(key=lambda d: (str(d.posting_date), str(d.name)), reverse=order_by.split(",")[0].endswith(" desc"))
    GET_ALL.append(dt)
    if dt == "Comment":
        ds.sort(key=lambda d: d.creation, reverse=True)
    ds = ds[:limit] if limit else ds
    return [_dict({f: d.get(f) for f in (fields or ["name"])}) for d in ds]


SAO = {}
GET_ALL = []


def _savepoint(ten):
    con.execute(f"savepoint {ten}")
    SAO[ten] = copy.deepcopy({k: S[k] for k in ("so", "docs", "goi")})


def _rollback(save_point=None):
    con.execute(f"rollback to savepoint {save_point}")
    S.update(copy.deepcopy(SAO[save_point]))


fr = types.ModuleType("frappe")
fr._dict = _dict
fr._ = lambda s: s
fr.db = types.SimpleNamespace(sql=sql, get_value=_get_value, exists=_exists, savepoint=_savepoint,
                              rollback=_rollback)
fr.get_doc = _get_doc
fr.new_doc = lambda dt: Doc(dt)
fr.get_all = _get_all
fr.whitelist = lambda *a, **k: (lambda f: f)
fr.PermissionError = PermissionError
CONG = {"vai": "quan_ly", "goi": []}


def _guard_card(card):
    CONG["goi"].append(card)
    if CONG["vai"] != "quan_ly":
        raise PermissionError(f"Bạn không có quyền thao tác '{card}'.")


cfg_roles = types.ModuleType("sx.config.roles")
cfg_roles.guard_card = _guard_card
sx_cfg = types.ModuleType("sx.config")
sx_cfg.__path__ = []
sys.modules.update({"sx.config": sx_cfg, "sx.config.roles": cfg_roles})
fu = types.ModuleType("frappe.utils")
fu.cint = lambda v: int(float(v or 0))
fu.flt = lambda v, p=None: round(float(v or 0), p) if p is not None else float(v or 0)
fu.get_datetime = get_datetime
fr.utils = fu
sys.modules.update({"frappe": fr, "frappe.utils": fu})
for g in ("sx", "sx.api", "sx.sx", "sx.sx.doctype", "sx.sx.doctype.sx_kiem_ke"):
    m = types.ModuleType(g)
    m.__path__ = []
    sys.modules[g] = m
kk = types.ModuleType("sx.api.kiemke")
kk.so_vn = lambda q: f"{float(q):g}"
mfg = types.ModuleType("sx.api.mfg")
mfg.gia_von_hien = lambda item, kho=None: 50000.0
mfg.loai_phieu_kho = lambda purpose="Manufacture": purpose
HSD_GOI = []
kke = types.ModuleType("sx.sx.doctype.sx_kiem_ke.sx_kiem_ke")
kke.tam_bo_hsd = lambda items, d: HSD_GOI.append(("bo", [r.batch_no for r in items], str(d))) or ["het"]
kke.tra_hsd = lambda het: HSD_GOI.append(("tra", het))
sys.modules.update({"sx.api.kiemke": kk, "sx.api.mfg": mfg, "sx.sx.doctype.sx_kiem_ke.sx_kiem_ke": kke})

sp = importlib.util.spec_from_file_location("sx.api.huy_lui", "sx/api/huy_lui.py")
H = importlib.util.module_from_spec(sp)
sys.modules["sx.api.huy_lui"] = H
sp.loader.exec_module(H)
_doc_cmt = Doc.insert


def _ins(self, ignore_permissions=False):
    if self.doctype == "Comment":
        self.creation = _tao()
    return _doc_cmt(self, ignore_permissions)


Doc.insert = _ins


def lam_moi():
    con.execute("delete from `tabSerial and Batch Entry`")
    con.execute("delete from nb")
    S.update(tao=0, goi=0, so={}, docs={}, nhat_ky=[], loi_huy={}, loi_gui={})
    HSD_GOI.clear()
    CO_LO_TREN_DONG["v"] = False


def thu(fn):
    try:
        fn()
        return None
    except Exception as e:  # noqa: BLE001
        return str(e)


B, L2 = "TLT-HSD180927", "BANH-HSD010327"
T_R = "2026-12-10 17:00:00.250000"


def ca_that(chi_b=False):
    """Ca thật: nhập 100 lô B; hoá đơn bán 40 (hàng CHƯA rời kho — lập nhầm); kiểm kê đếm 100 → +40; sau đó bán 100."""
    lam_moi()
    nhap("2026-12-01 08:00:00", [("TLT", TP, B, 100), ("BANH", TP, L2, 8)])
    S["docs"][("Stock Entry", "STE-001")].posting_time = "08:00:00"
    con.execute("insert into nb values ('NL', ?, 7, '2026-12-01 08:00:00', 0, 0, 'Stock Entry', 'STE-NL')", (TP,))
    hd = ban("2026-12-05 09:00:00", [("TLT", TP, B, 40)], ten="ACC-SINV-2026-00123")
    dong = [("TLT", TP, B, 100, 50000)] + ([] if chi_b else [("BANH", TP, L2, 5, 30000), ("NL", TP, None, 10, 9000)])
    r = lap_reco(T_R, dong, ten="MAT-RECO-2026-00038")
    ban("2026-12-11 10:00:00", [("TLT", TP, B, 100)] + ([] if chi_b else [("BANH", TP, L2, 5)]), ten="SINV-SAU")
    return hd, r


def chup():
    """Tồn cuối từng lô / mã + giữa chừng (ngay sau giờ kiểm kê) — để so trước / sau."""
    return {"B": ton_lo("TLT", TP, B), "L2": ton_lo("BANH", TP, L2), "NL": ton_nb("NL", TP),
            "B@R": ton_lo("TLT", TP, B, "2026-12-10 23:00:00")}


# ═════════════════════════════════════════════════════════════════════ bài test ══
print("-- ERPNext giả tái hiện đúng hai lỗi của ca thật --")
hd, r = ca_that()
goc = chup()
kiem("tồn sau cùng: lô B còn 0 (đếm 100 − bán 100), lô BANH 0, NL 10", goc == {"B": 0, "L2": 0, "NL": 10, "B@R": 100},
     goc)
e1 = thu(hd.cancel)
kiem("huỷ hoá đơn thẳng → chặn vì phiếu kiểm kê ghi sau", e1 and "Since the stock reconciliation exists" in e1
     and "MAT-RECO-2026-00038" in e1, e1)
e2 = thu(r.cancel)
kiem("huỷ phiếu kiểm kê thẳng → lô âm −40", e2 and "negative stock of quantity -40.0" in e2, e2)
kiem("hai lần thử không đổi gì", chup() == goc and hd.docstatus == 1 and r.docstatus == 1)

print("\n-- bước mở: xem trước --")
# rác trong sổ lô (ERPNext giữ dòng của gói đã huỷ; gói không phải nhập/xuất) — không được tính
con.execute("insert into `tabSerial and Batch Entry` values ('SABB-HUY','TLT',?,'LO-HUY',-5,'2026-12-05 09:00:00',0,1,2,"
            "'Outward','Sales Invoice','ACC-SINV-2026-00123')", (TP,))
con.execute("insert into `tabSerial and Batch Entry` values ('SABB-BT','TLT',?,'LO-BT',-5,'2026-12-05 09:00:00',0,0,1,"
            "'Maintenance','Sales Invoice','ACC-SINV-2026-00123')", (TP,))
con.execute("insert into `tabSerial and Batch Entry` values ('SABB-RH','TLT',?,?,7,'2026-12-12 09:00:00',0,1,2,"
            "'Inward','Stock Reconciliation','R-DA-HUY')", (TP, B))
nk0, so0 = len(S["nhat_ky"]), con.execute("select count(*) from `tabSerial and Batch Entry`").fetchone()[0]
kq = H.xu_ly_mo("ACC-SINV-2026-00123")
kiem("không chặn, một phiếu kiểm kê phải huỷ", not kq["chan"] and not kq["loi"]
     and [x["ten"] for x in kq["kiem_ke"]] == ["MAT-RECO-2026-00038"], kq["chan"] or kq["loi"])
kk0 = kq["kiem_ke"][0]
kiem("nhập tạm đúng phần phiếu đã cộng vào: lô B +40, NL +3; lô BANH (đếm ít hơn sổ) không cần",
     sorted((x["item"], x["lo"], round(x["dem"] - x["cu"], 6)) for x in kk0["nhap"])
     == [("NL", None, 3.0), ("TLT", B, 40.0)], kk0["nhap"])
kiem("số đếm ghi đủ 3 dòng: B 100, BANH 5, NL 10",
     sorted((x["item"], x["lo"], x["dem"]) for x in kk0["dong"])
     == [("BANH", L2, 5.0), ("NL", None, 10.0), ("TLT", B, 100.0)], kk0["dong"])
kiem("giờ nhập tạm = 1 giây sau phiếu kiểm kê, chẵn giây (phiếu có lẻ giây 17:00:00.25)",
     kk0["nhap_luc"] == "2026-12-10 17:00:01", kk0["nhap_luc"])
kiem("dòng lô của hoá đơn: B 40 — bỏ dòng đã huỷ, dòng không phải nhập / xuất", [(x["lo"], x["so"]) for x in
                                                                              kq["dong_hd"]] == [(B, 40.0)],
     kq["dong_hd"])
kiem("phiếu kiểm kê đã huỷ (R-DA-HUY) ghi sau trên lô B không tính", "R-DA-HUY" not in [x["ten"] for x in kq["kiem_ke"]])
kiem("xem trước không ghi gì", len(S["nhat_ky"]) == nk0 and so0 == con.execute(
    "select count(*) from `tabSerial and Batch Entry`").fetchone()[0] and hd.docstatus == 1 and r.docstatus == 1)
bc = H.bao_cao(kq)
kiem("báo cáo xem trước: nói XEM TRƯỚC, tên phiếu, nhập tạm, lệnh làm thật",
     "XEM TRƯỚC" in bc and "MAT-RECO-2026-00038" in bc and "nhập tạm lúc 2026-12-10 17:00:01" in bc
     and "TLT ở Thành phẩm - HGC lô TLT-HSD180927 +40" in bc
     and "execute sx.api.huy_lui.mo --kwargs \"{'hoa_don': 'ACC-SINV-2026-00123', 'chay': 1}\"" in bc, bc)

print("\n-- bước mở: làm thật --")
kq = H.xu_ly_mo("ACC-SINV-2026-00123", chay=1)
kiem("xong, không lỗi", kq["xong"] and not kq["loi"], kq["loi"])
kiem("hoá đơn đã huỷ, phiếu kiểm kê đã huỷ", hd.docstatus == 2 and r.docstatus == 2)
x = S["docs"].get(("Stock Entry", kq["kiem_ke"][0].get("phieu_nhap")))
kiem("phiếu nhập tạm đã gửi, đúng giờ, đúng 2 dòng, lô B dùng ô batch_no", x is not None and x.docstatus == 1
     and f"{x.posting_date} {x.posting_time}" == "2026-12-10 17:00:01"
     and sorted((d.item_code, d.batch_no, d.qty) for d in x.items) == [("NL", None, 3.0), ("TLT", B, 40.0)]
     and all(d.use_serial_batch_fields == 1 for d in x.items if d.batch_no)
     and all(d.basic_rate > 0 for d in x.items), x and x.items)
kiem("giá nhập tạm = giá trên dòng phiếu kiểm kê", x and {d.item_code: d.basic_rate for d in x.items}
     == {"TLT": 50000, "NL": 9000}, x and x.items)
kiem("phiếu nhập ghi rõ nó là gì, cho hoá đơn nào, phiếu kiểm kê nào", x and "Nhập tạm để huỷ hoá đơn ghi lùi" in
     x.remarks and "ACC-SINV-2026-00123" in x.remarks and "MAT-RECO-2026-00038" in x.remarks and "khoa" in x.remarks)
kiem("lô hết hạn: tạm bỏ HSD lúc nhập rồi trả lại (như D190)", HSD_GOI and HSD_GOI[0][0] == "bo"
     and HSD_GOI[-1] == ("tra", ["het"]), HSD_GOI)
thu_tu = [(a, b) for a, b, c in S["nhat_ky"][nk0:] if a in ("submit", "cancel")]
kiem("thứ tự: gửi nhập tạm → huỷ phiếu kiểm kê → huỷ hoá đơn",
     thu_tu == [("submit", "Stock Entry"), ("cancel", "Stock Reconciliation"), ("cancel", "Sales Invoice")], thu_tu)
cm = [d for (t, n), d in S["docs"].items() if t == "Comment"]
kiem("bình luận ghi nhớ trên hoá đơn: chữ cho người đọc + lệnh khoá", len(cm) == 1
     and cm[0].reference_name == "ACC-SINV-2026-00123"
     and "huy_lui.khoa --kwargs \"{'hoa_don': 'ACC-SINV-2026-00123'}\"" in cm[0].content
     and "MAT-RECO-2026-00038" in cm[0].content, cm and cm[0].content)
mo_ = chup()
kiem("giữa hai bước: tồn sau giờ kiểm kê KHÔNG âm ở đâu cả (lô B có thêm 40 tạm)", mo_["B"] == 40 and mo_["NL"] == 10
     and mo_["L2"] == 3, mo_)
bc = H.bao_cao(kq)
kiem("báo cáo làm thật: xong bước 1, bước tiếp Amend + lệnh khoá + dặn đừng bán", "LÀM THẬT" in bc
     and "Xong bước 1" in bc and "Amend" in bc and "huy_lui.khoa" in bc and "đừng bán" in bc, bc)
kiem("chạy lại bước mở: hoá đơn đã huỷ → không làm gì",
     H.xu_ly_mo("ACC-SINV-2026-00123", chay=1)["chan"] == ["Sales Invoice ACC-SINV-2026-00123 đã huỷ — chỉ huỷ được "
                                                           "chứng từ đã gửi."])

print("\n-- bước khoá --")
moi = ban("2026-12-05 09:00:00", [("TLT", TP, B, 30)], ten="ACC-SINV-2026-00123-1")
moi.docstatus = 0
moi.amended_from = "ACC-SINV-2026-00123"
con.execute("update `tabSerial and Batch Entry` set docstatus=0 where voucher_no='ACC-SINV-2026-00123-1'")
kq = H.xu_ly_khoa("ACC-SINV-2026-00123", chay=1)
kiem("hoá đơn sửa còn NHÁP → không khoá, không ghi gì", kq["chan"] and "NHÁP" in kq["chan"][0]
     and not kq["xong"] and x.docstatus == 1 and S["docs"].get(("Stock Reconciliation", "MAT-RECO-2026-00038-1"))
     is None, kq["chan"])
moi.docstatus = 1                       # người dùng Submit hoá đơn sửa: bán 30 (ghi lùi được — phiếu kiểm kê đã huỷ)
con.execute("update `tabSerial and Batch Entry` set docstatus=1 where voucher_no='ACC-SINV-2026-00123-1'")
kq = H.xu_ly_khoa("ACC-SINV-2026-00123")
kiem("xem trước khoá: thấy hoá đơn sửa đã gửi, sẽ lập lại, chưa ghi gì", not kq["chan"] and not kq["xong"]
     and kq["hd_moi"] == [("ACC-SINV-2026-00123-1", 1)] and kq["kiem_ke"][0]["viec"]
     and S["docs"].get(("Stock Reconciliation", "MAT-RECO-2026-00038-1")) is None and x.docstatus == 1, kq)
bc = H.bao_cao(kq)
kiem("báo cáo xem trước khoá: hoá đơn sửa, sẽ lập lại -1, số đếm, huỷ nhập tạm, lệnh làm thật",
     "ACC-SINV-2026-00123-1 (đã gửi)" in bc and "MAT-RECO-2026-00038-1" in bc and "TLT ở Thành phẩm - HGC lô "
     "TLT-HSD180927 100" in bc and f"huỷ phiếu nhập tạm {x.name}" in bc and "huy_lui.khoa" in bc, bc)
nk1 = len(S["nhat_ky"])
kq = H.xu_ly_khoa("ACC-SINV-2026-00123", chay=1)
r2 = S["docs"].get(("Stock Reconciliation", "MAT-RECO-2026-00038-1"))
kiem("xong: lập lại MAT-RECO-2026-00038-1 (Amend), đúng giờ cũ, đã gửi", kq["xong"] and not kq["loi"] and r2
     and r2.docstatus == 1 and r2.amended_from == "MAT-RECO-2026-00038" and r2.set_posting_time == 1
     and f"{r2.posting_date} {r2.posting_time}" == "2026-12-10 17:00:00.250000", kq["loi"])
kiem("lập lại đúng số đếm cũ, lô qua ô batch_no; số sổ tính lại theo hoá đơn sửa (B: 100 − 30 = 70 → +30)",
     sorted((d.item_code, d.batch_no, d.qty, d.current_qty) for d in r2.items)
     == [("BANH", L2, 5.0, 8.0), ("NL", None, 10.0, 7.0), ("TLT", B, 100.0, 70.0)]
     and all(d.use_serial_batch_fields == 1 for d in r2.items if d.batch_no), [dict(d) for d in r2.items])
kiem("giá trên phiếu lập lại = giá cũ", {d.item_code: d.valuation_rate for d in r2.items}
     == {"TLT": 50000, "BANH": 30000, "NL": 9000})
kiem("phiếu nhập tạm đã huỷ", x.docstatus == 2)
thu_tu = [(a, b) for a, b, c in S["nhat_ky"][nk1:] if a in ("submit", "cancel")]
kiem("thứ tự: gửi phiếu kiểm kê lập lại → huỷ nhập tạm", thu_tu == [("submit", "Stock Reconciliation"),
                                                                    ("cancel", "Stock Entry")], thu_tu)
kiem("tồn sau cùng y như trước khi gỡ (đếm là hàng thật)", chup() == goc, chup())
kiem("lô B tại giờ kiểm kê = số đếm 100", ton_lo("TLT", TP, B, "2026-12-10 23:00:00") == 100)
kiem("khoá xong: hoá đơn ghi lùi trước phiếu kiểm kê lại bị chặn như ERPNext muốn",
     "Since the stock reconciliation" in (thu(moi.cancel) or ""))
kq = H.xu_ly_khoa("ACC-SINV-2026-00123", chay=1)
kiem("chạy lại khoá: không còn gì để làm, không ghi thêm", not kq["xong"] and not any(r["viec"] for r in kq["kiem_ke"])
     and "Đã khoá lại xong từ trước" in H.bao_cao(kq) and S["docs"].get(("Stock Reconciliation",
                                                                         "MAT-RECO-2026-00038-1-1")) is None)

print("\n-- không làm lại hoá đơn --")
hd, r = ca_that()
goc = chup()
H.xu_ly_mo("ACC-SINV-2026-00123", chay=1)
kq = H.xu_ly_khoa("ACC-SINV-2026-00123", chay=1)
r2 = S["docs"].get(("Stock Reconciliation", "MAT-RECO-2026-00038-1"))
kiem("lập lại: lô B đếm khớp sổ (hoá đơn huỷ đúng phần chênh) → dòng B bị bỏ, còn BANH + NL",
     kq["xong"] and r2 and sorted(d.item_code for d in r2.items) == ["BANH", "NL"], kq["loi"])
kiem("tồn sau cùng y như trước", chup() == goc, chup())
kiem("báo cáo: hoá đơn sửa — không có", "không có (không làm lại hoá đơn)" in H.bao_cao(kq))

hd, r = ca_that(chi_b=True)
goc = chup()
H.xu_ly_mo("ACC-SINV-2026-00123", chay=1)
kq = H.xu_ly_khoa("ACC-SINV-2026-00123", chay=1)
kiem("phiếu chỉ có lô B, số đếm khớp sổ → ERPNext không nhận phiếu rỗng: không lập lại, vẫn huỷ nhập tạm, xong",
     kq["xong"] and not kq["loi"] and kq["kiem_ke"][0].get("khong_can")
     and S["docs"].get(("Stock Reconciliation", "MAT-RECO-2026-00038-1")) is None
     and all(d.docstatus == 2 for (t, n), d in S["docs"].items() if t == "Stock Entry" and "Nhập tạm" in
             (d.get("remarks") or "")), kq)
kiem("tồn sau cùng y như trước", chup() == goc, chup())
kiem("báo cáo: không cần lập lại", "không cần lập lại" in H.bao_cao(kq))

print("\n-- chuỗi nhiều phiếu kiểm kê --")
lam_moi()
nhap("2026-12-01 08:00:00", [("TLT", TP, B, 100), ("BANH", TP, L2, 50)])
hd = ban("2026-12-02 09:00:00", [("TLT", TP, B, 10)], ten="HD-CHUOI")
r1 = lap_reco("2026-12-03 17:00:00", [("TLT", TP, B, 95, 1), ("BANH", TP, L2, 52, 1)], ten="R1")
ban("2026-12-04 09:00:00", [("TLT", TP, B, 20), ("BANH", TP, L2, 30)])
r2 = lap_reco("2026-12-06 17:00:00", [("BANH", TP, L2, 25, 1)], ten="R2")        # chỉ BANH — không chạm lô B
r3 = lap_reco("2026-12-08 17:00:00", [("TLT", TP, B, 80, 1)], ten="R3")
ban("2026-12-09 09:00:00", [("TLT", TP, B, 70), ("BANH", TP, L2, 25)])
goc = {"B": ton_lo("TLT", TP, B), "L2": ton_lo("BANH", TP, L2)}
kq = H.xu_ly_mo("HD-CHUOI")
kiem("tìm cả chuỗi: R3, R1 trên lô B; R2 vì chạm lô BANH của R1 — mới nhất trước",
     [x["ten"] for x in kq["kiem_ke"]] == ["R3", "R2", "R1"], [x["ten"] for x in kq["kiem_ke"]])
nk = len(S["nhat_ky"])
kq = H.xu_ly_mo("HD-CHUOI", chay=1)
thu_tu = [(a, c) for a, b, c in S["nhat_ky"][nk:] if a in ("submit", "cancel")]
kiem("làm thật: mỗi phiếu: nhập tạm (nếu cần) rồi huỷ, từ mới tới cũ, cuối cùng huỷ hoá đơn", kq["xong"]
     and [c for a, c in thu_tu if a == "cancel"] == ["R3", "R2", "R1", "HD-CHUOI"], (kq["loi"], thu_tu))
kq = H.xu_ly_khoa("HD-CHUOI", chay=1)
kiem("khoá: lập lại R1-1, R2-1, R3-1 (cũ trước), huỷ hết nhập tạm", kq["xong"]
     and [r.get("lap_lai") for r in kq["kiem_ke"]] == ["R1-1", "R2-1", "R3-1"]
     and all(d.docstatus == 2 for (t, n), d in S["docs"].items() if t == "Stock Entry" and "Nhập tạm" in
             (d.get("remarks") or "")), (kq["loi"], [r.get("lap_lai") for r in kq["kiem_ke"]]))
kiem("tồn sau cùng y như trước", {"B": ton_lo("TLT", TP, B), "L2": ton_lo("BANH", TP, L2)} == goc)

print("\n-- dòng phiếu kiểm kê có lô ngay trên ô batch_no (không qua gói lô) --")
lam_moi()
CO_LO_TREN_DONG["v"] = True
nhap("2026-12-01 08:00:00", [("TLT", TP, B, 100)])
ban("2026-12-02 09:00:00", [("TLT", TP, B, 10)], ten="HD-O")
lap_reco("2026-12-03 17:00:00", [("TLT", TP, B, 95, 1)], ten="R-O")
kq = H.xu_ly_mo("HD-O")
kiem("vẫn đọc đúng số đếm 95 / số sổ 90 của lô", not kq["chan"] and [(x["lo"], x["dem"], x["cu"]) for x in
                                                                    kq["kiem_ke"][0]["dong"]] == [(B, 95.0, 90.0)],
     kq["kiem_ke"] and kq["kiem_ke"][0]["dong"])

print("\n-- lỗi giữa chừng: quay lui hết --")
hd, r = ca_that()
goc = chup()
S["loi_huy"]["ACC-SINV-2026-00123"] = "Cannot delete or cancel because Sales Invoice is linked with Payment Entry"
nk = len(S["nhat_ky"])
kq = H.xu_ly_mo("ACC-SINV-2026-00123", chay=1)
kiem("lỗi huỷ hoá đơn (đã thanh toán): báo lỗi, không ném ra ngoài", kq["loi"] and "Payment Entry" in kq["loi"]
     and not kq["xong"])
kiem("đã quay lui: phiếu kiểm kê còn, không có phiếu nhập tạm, không bình luận, tồn như cũ",
     S["docs"][("Stock Reconciliation", "MAT-RECO-2026-00038")].docstatus == 1
     and S["docs"][("Sales Invoice", "ACC-SINV-2026-00123")].docstatus == 1 and not [1 for (t, n), d in S["docs"].items() if t in ("Stock Entry", "Comment")
                                    and n != "STE-001"] and chup() == goc, [k for k in S["docs"]])
kiem("báo cáo: lỗi, đã quay lui; không nói xong", "đã quay lui" in H.bao_cao(kq) and "Xong" not in H.bao_cao(kq))
kiem("kết quả không còn tên phiếu nhập đã bị quay lui", not kq["kiem_ke"][0].get("phieu_nhap"))
S["loi_huy"].clear()
H.xu_ly_mo("ACC-SINV-2026-00123", chay=1)
S["loi_huy"]["STE-002"] = "Stock frozen upto 2026-12-31"
kq = H.xu_ly_khoa("ACC-SINV-2026-00123", chay=1)
kiem("lỗi lúc khoá: quay lui — phiếu kiểm kê lập lại không còn, nhập tạm còn, chạy lại được", kq["loi"]
     and "frozen" in kq["loi"] and S["docs"].get(("Stock Reconciliation", "MAT-RECO-2026-00038-1")) is None
     and S["docs"][("Stock Entry", "STE-002")].docstatus == 1 and not kq["kiem_ke"][0].get("lap_lai"), kq["loi"])
S["loi_huy"].clear()
S["loi_gui"]["MAT-RECO-2026-00038-1"] = "Posting date is in a closed accounting period"
kq = H.xu_ly_khoa("ACC-SINV-2026-00123", chay=1)
kiem("lỗi khi gửi phiếu lập lại (không phải phiếu rỗng): báo lỗi, quay lui, nhập tạm còn", kq["loi"]
     and "closed accounting period" in kq["loi"] and not kq["kiem_ke"][0].get("khong_can")
     and S["docs"][("Stock Entry", "STE-002")].docstatus == 1, kq)
S["loi_gui"].clear()
kq = H.xu_ly_khoa("ACC-SINV-2026-00123", chay=1)
kiem("chạy lại khoá sau khi gỡ lỗi: xong, tồn như cũ", kq["xong"] and chup() == goc, (kq["loi"], chup()))

hd, r = ca_that()
goc = chup()
H.xu_ly_mo("ACC-SINV-2026-00123", chay=1)
tay = lap_reco(T_R, [("TLT", TP, B, 100, 50000), ("BANH", TP, L2, 5, 30000), ("NL", TP, None, 11, 9000)],
               ten="MAT-RECO-2026-00038-1")              # ai đó đã Amend phiếu kiểm kê tay trên Desk (sửa NL 10 → 11)
tay.amended_from = "MAT-RECO-2026-00038"
nk = len(S["nhat_ky"])
kq = H.xu_ly_khoa("ACC-SINV-2026-00123", chay=1)
kiem("phiếu kiểm kê đã được lập lại tay: không lập lần nữa, chỉ huỷ nhập tạm", kq["xong"]
     and [(a, b) for a, b, c in S["nhat_ky"][nk:] if a in ("submit", "cancel", "insert")] == [("cancel", "Stock Entry")]
     and "đã lập lại MAT-RECO-2026-00038-1" in H.bao_cao(kq), (kq, S["nhat_ky"][nk:]))
kiem("giữ đúng phiếu lập tay (NL 11), còn lại như cũ", chup() == dict(goc, NL=11), chup())

print("\n-- không làm (chỉ báo) --")


def chan(fn):
    kq = fn()
    return (kq["chan"] or [""])[0]


hd, r = ca_that()
kiem("loại chứng từ lạ", "chỉ nhận" in chan(lambda: H.xu_ly_mo("ACC-SINV-2026-00123", loai="Journal Entry")))
kiem("không có hoá đơn", "Không thấy" in chan(lambda: H.xu_ly_mo("KHONG-CO")))
kiem("không truyền tên", "Không thấy" in chan(lambda: H.xu_ly_mo()))
hd.docstatus = 0
kiem("hoá đơn nháp", "còn nháp" in chan(lambda: H.xu_ly_mo("ACC-SINV-2026-00123")))
hd.docstatus = 1
hd.update_stock = 0
kiem("hoá đơn không trừ kho", "không trừ kho" in chan(lambda: H.xu_ly_mo("ACC-SINV-2026-00123")))
hd.update_stock = 1
hd.is_consolidated = 1
kiem("hoá đơn gộp từ POS", "POS" in chan(lambda: H.xu_ly_mo("ACC-SINV-2026-00123")))
hd.is_consolidated = 0
r.purpose = "Adjustment Entry"
kiem("phiếu kiểm kê 'Adjustment Entry'", "Adjustment Entry" in chan(lambda: H.xu_ly_mo("ACC-SINV-2026-00123")))
r.purpose = "Stock Reconciliation"
r.items[0].item_code = "SR"
ITEM["SR"].has_batch_no = 1
kiem("mã có số serial trong phiếu kiểm kê", "serial" in chan(lambda: H.xu_ly_mo("ACC-SINV-2026-00123")))
nk = len(S["nhat_ky"])
kq = H.xu_ly_mo("ACC-SINV-2026-00123", chay=1)
kiem("bị chặn thì làm thật cũng không ghi gì", kq["chan"] and not kq["xong"] and hd.docstatus == 1
     and r.docstatus == 1 and len(S["nhat_ky"]) == nk)
r.items[0].item_code = "TLT"
lam_moi()
nhap("2026-12-01 08:00:00", [("TLT", TP, B, 100)])
hd2 = ban("2026-12-05 09:00:00", [("TLT", TP, B, 10)], ten="HD-KHONG-KK")
kiem("không có phiếu kiểm kê ghi sau → huỷ bình thường", "huỷ bình thường" in chan(lambda: H.xu_ly_mo("HD-KHONG-KK")))
lap_reco("2026-12-03 17:00:00", [("TLT", TP, B, 105, 1)], ten="R-TRUOC")
lap_reco("2026-12-05 09:00:00", [("TLT", TP, B, 91, 1)], ten="R-CUNG-GIO")
kiem("phiếu kiểm kê ghi CÙNG giờ hoá đơn không tính (ERPNext: chỉ phiếu ghi SAU)",
     "huỷ bình thường" in chan(lambda: H.xu_ly_mo("HD-KHONG-KK")))
kiem("phiếu kiểm kê ghi TRƯỚC hoá đơn không tính", "huỷ bình thường" in chan(lambda: H.xu_ly_mo("HD-KHONG-KK")))
nhap("2026-12-01 08:00:00", [("TLT", CH, B, 100)])
lap_reco("2026-12-07 17:00:00", [("TLT", CH, B, 100 - 1, 1)], ten="R-KHO-KHAC")
kiem("phiếu kiểm kê ghi sau nhưng ở KHO KHÁC không tính", "huỷ bình thường" in chan(lambda: H.xu_ly_mo("HD-KHONG-KK")))
hd3 = ban("2026-12-06 09:00:00", [], ten="HD-KHONG-LO")
kiem("hoá đơn không có dòng lô (mã không quản lý lô)", "không có dòng lô" in chan(lambda: H.xu_ly_mo("HD-KHONG-LO")))
kiem("khoá khi chưa mở", "Chưa chạy bước mở" in chan(lambda: H.xu_ly_khoa("HD-KHONG-KK")))
dn = ban("2026-12-05 09:00:00", [("TLT", TP, B, 5)], ten="DN-1", loai="Delivery Note")
lap_reco("2026-12-09 17:00:00", [("TLT", TP, B, 88, 1)], ten="R-DN")
kq = H.xu_ly_mo("DN-1", loai="Delivery Note", chay=1)
kiem("phiếu giao hàng (Delivery Note) cũng gỡ được", kq["xong"] and dn.docstatus == 2, kq["chan"] or kq["loi"])
kiem("lệnh in ra cho phiếu giao hàng mang 'loai'", "'loai': 'Delivery Note'" in H.bao_cao(kq)
     and "'loai': 'Delivery Note'" in [d for (t, n), d in S["docs"].items() if t == "Comment"][-1].content)
kiem("bước khoá của phiếu giao hàng chạy được", H.xu_ly_khoa("DN-1", loai="Delivery Note", chay=1)["xong"])

print("\n-- không bao giờ ném lỗi ra (bench execute gặp lỗi sẽ gọi lại hàm) --")
cu_doc = fr.get_doc
fr.get_doc = lambda *a, **k: (_ for _ in ()).throw(RuntimeError("<b>hỏng</b> bất ngờ"))
kq1 = thu(lambda: H.xu_ly_mo("DN-1", loai="Delivery Note"))
kq2 = H.xu_ly_mo("HD-KHONG-KK")
fr.get_doc = cu_doc
kiem("lỗi bất ngờ khi xem: trả về lỗi (bỏ thẻ HTML), không ném", kq1 is None and kq2["loi"] == "hỏng bất ngờ", kq2)
out = []
cu_print = __builtins__.print if hasattr(__builtins__, "print") else print
import builtins  # noqa: E402

builtins.print = lambda *a, **k: out.append(" ".join(map(str, a)))
try:
    H.mo("KHONG-CO")
    H.khoa("KHONG-CO")
finally:
    builtins.print = cu_print
kiem("mo / khoa in báo cáo chữ (không trả JSON)", len(out) == 2 and "Không thấy" in out[0] and "BƯỚC 2" in out[1], out)

print("\n-- web (D260): thẻ Huỷ hoá đơn bị kiểm kê khoá --")
hd, r = ca_that()
goc = chup()
ban("2026-12-06 09:00:00", [], ten="ACC-SINV-2026-00200", update_stock=0)
kiem("tìm theo số: ra hoá đơn", [x["hoa_don"] for x in H.tim("00123")["ds"]] == ["ACC-SINV-2026-00123"],
     H.tim("00123"))
kiem("tìm theo tên khách: ra hoá đơn có trừ kho, mới nhất trước; không ra hoá đơn không trừ kho",
     [x["hoa_don"] for x in H.tim("Bán Lẻ")["ds"]] == ["SINV-SAU", "ACC-SINV-2026-00123"],
     H.tim("Bán Lẻ"))
kiem("tìm trả ngày, khách, tổng tiền", H.tim("00123")["ds"][0] == {"hoa_don": "ACC-SINV-2026-00123",
                                                                 "ngay": "2026-12-05", "khach": "KH Bán Lẻ",
                                                                 "tong": 1000000.0}, H.tim("00123"))
GET_ALL.clear()
kiem("tìm dưới 2 ký tự / loại lạ: rỗng, không đọc bảng nào", H.tim("0")["ds"] == []
     and H.tim(" 0 ")["ds"] == [] and H.tim("00123", "Journal Entry")["ds"] == [] and GET_ALL == [], GET_ALL)
t = H.tim("  bán lẻ ")
kiem("tìm: cắt khoảng trắng, không phân hoa thường", len(t["ds"]) == 2, t)
kiem("tìm trả tổng tiền là số thường (Decimal của MariaDB không đổi được sang JSON)",
     type(t["ds"][0]["tong"]) is float and json.dumps(t), t)
x0 = H.xem("ACC-SINV-2026-00123")
kiem("xem: bước MỞ, có phiếu kiểm kê, chưa ghi gì", x0["buoc"] == "mo" and not x0["chay"]
     and [k["ten"] for k in x0["kiem_ke"]] == ["MAT-RECO-2026-00038"] and hd.docstatus == 1)
kiem("kết quả gửi về trình duyệt đổi được sang JSON", json.dumps(x0, ensure_ascii=False) and True)
kiem("chưa mở gì: danh sách chờ khoá rỗng", H.danh_sach() == {"cho_khoa": []})
for vai in ("thu_kho", "khach"):
    CONG["vai"] = vai
    sl, nk = len(SQL_LOG), len(S["nhat_ky"])
    bi = []
    for ten, fn in (("danh_sach", lambda: H.danh_sach()), ("tim", lambda: H.tim("00123")),
                    ("xem", lambda: H.xem("ACC-SINV-2026-00123")),
                    ("lam_mo", lambda: H.lam_mo("ACC-SINV-2026-00123")),
                    ("lam_khoa", lambda: H.lam_khoa("ACC-SINV-2026-00123"))):
        CONG["goi"].clear()
        try:
            fn()
            bi.append(f"{ten} lọt")
        except PermissionError:
            if CONG["goi"] != ["huylui"]:
                bi.append(f"{ten} sai cổng {CONG['goi']}")
    kiem(f"không phải quản lý ({vai}): cả 5 method bị chặn ở cổng 'huylui' trên hoá đơn hợp lệ, trước khi đọc gì",
         not bi and len(SQL_LOG) == sl and len(S["nhat_ky"]) == nk and hd.docstatus == 1, bi)
CONG["vai"] = "quan_ly"
src = open("sx/api/huy_lui.py", encoding="utf-8").read()
kiem("hai method ghi chỉ nhận POST", '@frappe.whitelist(methods=["POST"])\ndef lam_mo(' in src
     and '@frappe.whitelist(methods=["POST"])\ndef lam_khoa(' in src)
k1 = H.lam_mo("ACC-SINV-2026-00123")
kiem("HUỶ HOÁ ĐƠN trên web: xong, hoá đơn + phiếu kiểm kê đã huỷ", k1["xong"] and hd.docstatus == 2
     and r.docstatus == 2 and json.dumps(k1, ensure_ascii=False), k1["loi"])
ds = H.danh_sach()["cho_khoa"]
kiem("danh sách chờ khoá: hoá đơn vừa huỷ, khách, phiếu kiểm kê đang huỷ, chưa có hoá đơn sửa",
     [(x["hoa_don"], x["khach"], x["kiem_ke"], x["hd_moi"]) for x in ds]
     == [("ACC-SINV-2026-00123", "KH Bán Lẻ", ["MAT-RECO-2026-00038"], [])] and json.dumps(ds), ds)
kiem("tìm không còn ra hoá đơn đã huỷ", "ACC-SINV-2026-00123" not in [x["hoa_don"] for x in H.tim("00123")["ds"]])
x1 = H.xem("ACC-SINV-2026-00123")
kiem("xem hoá đơn đã mở: bước KHOÁ", x1["buoc"] == "khoa" and x1["kiem_ke"][0]["viec"] and not x1["chay"]
     and r.docstatus == 2, x1)
sua_hd(hd, "2026-12-05 09:00:00", [("TLT", TP, B, 30)])
kiem("danh sách chờ khoá thấy hoá đơn sửa đã gửi", H.danh_sach()["cho_khoa"][0]["hd_moi"]
     == [["ACC-SINV-2026-00123-1", 1]])
cu_xk = H._xem_khoa
H._xem_khoa = lambda kq: (_ for _ in ()).throw(RuntimeError("<b>hỏng</b> đọc"))
try:
    ds = H.danh_sach()["cho_khoa"]
    xl = H.xem("ACC-SINV-2026-00123")
finally:
    H._xem_khoa = cu_xk
kiem("xem hoá đơn đã mở mà đọc bước khoá lỗi: báo lỗi ở bước KHOÁ (không rơi về bước mở báo 'đã huỷ')",
     xl["buoc"] == "khoa" and xl["loi"] == "hỏng đọc", xl)
kiem("một chứng từ đọc lỗi: vẫn nằm trong danh sách chờ khoá, kèm lỗi (không giấu cả thẻ)",
     [(x["hoa_don"], x["loi"], x["kiem_ke"]) for x in ds] == [("ACC-SINV-2026-00123", "hỏng đọc", [])], ds)
kiem("danh sách chờ khoá bình thường: không có lỗi", H.danh_sach()["cho_khoa"][0]["loi"] is None)
src_r = open("sx/config/roles.py", encoding="utf-8").read()
kiem("thẻ huylui: chỉ Quản lý (CARD_ROLES), có trên màn Quản lý (VIEW_CARDS)", '"huylui": [QUAN_LY],' in src_r
     and '"banggia", "huylui",' in src_r)
k2 = H.lam_khoa("ACC-SINV-2026-00123")
kiem("KHOÁ LẠI trên web: xong, tồn như cũ, hết chờ", k2["xong"] and chup() == goc and H.danh_sach() == {"cho_khoa": []}
     and json.dumps(k2, ensure_ascii=False), (k2["loi"], chup()))
x2 = H.xem("ACC-SINV-2026-00123")
kiem("xem sau khi khoá xong: quay về bước mở, báo đã huỷ (không bày nút)", x2["buoc"] == "mo" and x2["chan"]
     and "đã huỷ" in x2["chan"][0], x2)
kiem("lam_mo lên hoá đơn bị chặn: trả lý do, không ném", H.lam_mo("KHONG-CO")["chan"])
hd, r = ca_that()
H.lam_mo("ACC-SINV-2026-00123")
moi = ban("2026-12-05 09:00:00", [("TLT", TP, B, 30)], ten="ACC-SINV-2026-00123-1")
moi.docstatus, moi.amended_from = 0, "ACC-SINV-2026-00123"
x3 = H.xem("ACC-SINV-2026-00123")
kiem("xem khi hoá đơn sửa còn nháp: bước KHOÁ, có lý do chặn (không rơi về bước mở)", x3["buoc"] == "khoa"
     and x3["chan"] and "NHÁP" in x3["chan"][0], x3)

print()
if hong:
    print(f"HUYLUI-HỎNG ({hong})")
    sys.exit(1)
print("HUYLUI-OK")
