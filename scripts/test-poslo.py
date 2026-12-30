"""D221 — phiếu POS: dòng bán quá số còn của lô đang gắn → chia sang các lô khác (một gói lô nhiều lô).
D222 — hoá đơn bán trừ kho / phiếu giao cũng vậy: lô người lập chọn luôn lấy trước, ghi lùi ngày lấy số nhỏ hơn giữa lúc
ghi sổ và hiện tại, gửi xong báo lại các dòng đã chia.

Lỗi thật (22/10/2026): mã còn hai lô, bán một lần số lượng mà phải gộp hai lô mới đủ → POS báo lô âm. Màn POS của
ERPNext gắn mỗi dòng MỘT lô (chọn lúc số lượng còn là 1), tăng số lượng lô vẫn vậy; lúc thanh toán ERPNext dựng gói lô
một lô cho cả dòng → "Batch No … has negative stock".

Bài này nạp sx/api/pos_lo.py THẬT; phía ERPNext giả đúng phần hook gọi tới: get_available_batches (số còn từng lô, đã
xếp HSD gần trước; lúc ghi sổ / hiện tại), SerialBatchCreation (ghi lại gói lô được dựng), lô thu hồi / chưa duyệt xuất
xưởng, HSD của lô, msgprint. Kiểm thêm dòng
sau khi chia đúng là dòng mà ERPNext on_submit KHÔNG dựng gói lô từ ô batch_no nữa (điều kiện chép nguyên văn).

Chạy: python3 scripts/test-poslo.py   (verify.sh gọi sẵn)
"""

import importlib.util
import os
import sys
import types
from collections import OrderedDict
from datetime import date, datetime

os.chdir(os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))


class _dict(dict):
    __getattr__ = dict.get

    def __setattr__(self, k, v):
        self[k] = v


frappe = types.ModuleType("frappe")
frappe._dict = _dict
fu = types.ModuleType("frappe.utils")
fu.flt = lambda v, p=None: round(float(v or 0), p) if p is not None else float(v or 0)
fu.cint = lambda v: int(float(v or 0))
fu.getdate = lambda d: d if isinstance(d, date) else datetime.strptime(str(d)[:10], "%Y-%m-%d").date()
fu.get_datetime = lambda x: x if isinstance(x, datetime) else datetime.fromisoformat(str(x))
fu.now_datetime = lambda: datetime(2026, 10, 22, 12, 0, 0)
fu.nowdate = lambda: "2026-10-22"
frappe.utils = fu
frappe._ = lambda s: s
sys.modules["frappe"] = frappe
sys.modules["frappe.utils"] = fu

TON = {}          # (mã, kho) → OrderedDict {lô: số còn} lúc ghi sổ — đã xếp HSD gần trước
TON_NAY = {}      # (mã, kho) → số còn hiện tại (hỏi không kèm ngày giờ); không có thì như lúc ghi sổ
GOI_TON = []      # các lần hỏi số còn
GOI = []          # các gói lô đã dựng
THU_HOI, CHUA_DUYET = set(), set()
HSD = {"SEN-A": date(2027, 3, 1), "SEN-B": date(2027, 4, 5)}
HOI_LO = []       # các lần đọc Batch (HSD cho lời báo)
MSG = []          # msgprint


def get_available_batches(kwargs):
    GOI_TON.append(dict(kwargs))
    k = (kwargs["item_code"], kwargs["warehouse"])
    if not kwargs.get("posting_date") and k in TON_NAY:
        return OrderedDict(TON_NAY[k])
    return OrderedDict(TON.get(k, {}))


POS_KHONG_LO = [0]     # SX Settings pos_khong_lo — phần D221 / D222 / D261 chạy với POS còn chọn lô (tắt); D265 bật
SERIAL = set()
DB = {}                # (doctype, tên) → {field: giá trị} cho frappe.db.get_value
LO_CO = set()          # Batch đang có
frappe.db = types.SimpleNamespace(
    get_value=lambda dt, n, f: DB.get((dt, n), {}).get(f), exists=lambda dt, n: n in LO_CO,
    set_value=lambda dt, n, v, update_modified=True: DB.setdefault((dt, n), {}).update(v))


GOI_CO = {}            # gói lô người lập tự chọn: tên → {lô: số}


def get_all(dt, filters=None, fields=None):
    if dt == "Serial and Batch Entry":
        assert filters["batch_no"] == ("like", "%-CHO%")
        return [_dict(parent=g, batch_no=b, qty=-q) for g in filters["parent"][1] for b, q in GOI_CO.get(g, {}).items()
                if "-CHO" in b]
    assert dt == "Batch" and fields == ["name", "expiry_date"], (dt, fields)
    HOI_LO.append(list(filters["name"][1]))
    return [_dict(name=b, expiry_date=HSD.get(b)) for b in filters["name"][1]]


frappe.get_all = get_all
frappe.msgprint = lambda msg, title=None, indicator=None: MSG.append(_dict(msg=msg, title=title, indicator=indicator))


class SerialBatchCreation:
    def __init__(self, args):
        self.args = dict(args)

    def make_serial_and_batch_bundle(self):
        GOI.append(self.args)
        return _dict(name=f"SABB-{len(GOI)}")


def mod(ten, **k):
    m = types.ModuleType(ten)
    m.__dict__.update(k)
    sys.modules[ten] = m
    return m


for g in ("erpnext", "erpnext.stock", "erpnext.stock.doctype", "erpnext.stock.doctype.batch", "sx", "sx.api"):
    m = types.ModuleType(g)
    m.__path__ = []
    sys.modules[g] = m
mod("erpnext.stock.doctype.batch.batch", get_available_batches=get_available_batches)
mod("erpnext.stock.serial_batch_bundle", SerialBatchCreation=SerialBatchCreation)
mod("erpnext.stock.utils", get_combine_datetime=lambda d, t: f"{d} {t}")
mod("sx.api.thuhoi", lo_dang_thu_hoi=lambda ds: {b: _dict(name=b) for b in ds if b in THU_HOI})
mod("sx.api.xuatxuong", lo_chua_duyet=lambda ds: {b: _dict(name=b) for b in ds if b in CHUA_DUYET})
mod("sx.api.kiemke", so_vn=lambda x: ("%g" % x).replace(".", ","))
# D261 — lô chờ: giả phần pos_lo gọi tới (bật / tắt, nhận ra lô chờ, lô chờ của mã, phiếu nhập tạm)
BAT = [True]
NHAP = []         # các phiếu nhập tạm đã lập: (chứng từ, dòng, số thiếu, lô chờ)
TP = {"TP-SEN", "TP-BOT", "TP-LE"}
KHONG_LO = {"TP-LE"}


def nhap_tam(doc, r, so, lo):
    NHAP.append((doc.name, r.name, round(so, 6), lo))
    return f"MAT-STE-T{len(NHAP)}"


mod("sx.api.lo_cho", bat=lambda: BAT[0], la_lo_cho=lambda b: bool(b) and str(b).endswith("-CHO"),
    lo_cho_cua=lambda item: f"{item}-CHO", nhap_tam=nhap_tam, kho_xuat=lambda doc, r: r.get("warehouse"))
LICH_SU = {}           # lô → [(giờ, số ±)]; không khai thì coi như nhập một lần từ xưa đúng số còn
HOI_LS = []


def lich_su_lo(item, kho, ds):
    HOI_LS.append((item, kho))
    return {b: LICH_SU.get(b) or [("2026-01-01", TON.get((item, kho), {}).get(b, 0))] for b in ds}


mod("sx.utils", items_tp=lambda fields=None: [_dict(name=i) for i in sorted(TP)], lich_su_lo=lich_su_lo,
    ton_cac_lo=lambda ds: {(b, k): q for (_i, k), lo in TON.items() for b, q in lo.items() if b in ds},
    get_settings=lambda: _dict(pos_khong_lo=POS_KHONG_LO[0]), la_lo_ton_cu=lambda b: str(b).endswith("-TONCU"))


def get_cached_value(dt, name, f):
    assert dt == "Item" and f in ("has_batch_no", "has_serial_no"), (dt, f)
    return int(name not in KHONG_LO) if f == "has_batch_no" else int(name in SERIAL)


frappe.get_cached_value = get_cached_value
MOC = {}               # sx.api.lo_cu.moc_bat_lo
mod("sx.api.lo_cu", moc_bat_lo=lambda: MOC)
mod("sx.api.mfg", tao_batch=lambda item, lo: LO_CO.add(lo) or lo)
for g in ("sx.sx", "sx.sx.doctype", "sx.sx.doctype.sx_kiem_ke"):
    mod(g).__path__ = []
mod("sx.sx.doctype.sx_kiem_ke.sx_kiem_ke", ma_lo_ton_cu=lambda item: f"{item}-TONCU")

sp = importlib.util.spec_from_file_location("sx.api.pos_lo", "sx/api/pos_lo.py")
PL = importlib.util.module_from_spec(sp)
sys.modules["sx.api.pos_lo"] = PL
sp.loader.exec_module(PL)

hong = 0


def kiem(ten, dk, ct=""):
    global hong
    if not dk:
        hong += 1
    print(f"  {'ok  ' if dk else 'HỎNG'} {ten}{(' — ' + str(ct)) if ct and not dk else ''}")


def dong(name, item="TP-SEN", lo="SEN-A", qty=1, kho="CH Ba", **k):
    return _dict(dict(name=name, idx=int(name[1:]), item_code=item, batch_no=lo, qty=qty, stock_qty=k.pop("stock_qty", qty),
                      conversion_factor=k.pop("cf", 1), warehouse=kho, use_serial_batch_fields=1,
                      serial_and_batch_bundle=None, **k))


def phieu(*rows, **k):
    d = dict(doctype="POS Invoice", name="POS-1", company="RVHG", posting_date="2026-10-22", posting_time="10:00:00",
             is_return=0, items=list(rows), flags=_dict())
    d.update(k)
    return _dict(d)


def lam(*rows, **k):
    GOI.clear()
    GOI_TON.clear()
    NHAP.clear()
    d = phieu(*rows, **k)
    PL.chia_lo(d)
    return d


def hd(*rows, **k):
    """Hoá đơn bán trừ kho trên Desk."""
    return lam(*rows, **dict(dict(doctype="Sales Invoice", name="ACC-SINV-1", update_stock=1), **k))


def erpnext_dung_o_lo(row):
    """erpnext/controllers/stock_controller.py (16.15.1) make_bundle_using_old_serial_batch_fields — dòng nào còn bị
    dựng gói lô từ ô batch_no / serial_no lúc on_submit (chép nguyên điều kiện)."""
    if not row.serial_no and not row.batch_no and not row.get("rejected_serial_no"):
        return False
    if not row.use_serial_batch_fields and (row.serial_no or row.batch_no or row.get("rejected_serial_no")):
        row.use_serial_batch_fields = 1
    return bool(row.use_serial_batch_fields and (not row.serial_and_batch_bundle
                                                 and not row.get("rejected_serial_and_batch_bundle")))


print("-- chia (hàm thuần) --")
kiem("lấy theo đúng thứ tự đưa vào cho tới đủ", PL.chia(6, [("A", 3), ("B", 5)]) == {"A": 3, "B": 3})
kiem("lô đầu đủ thì chỉ lô đầu", PL.chia(2, [("A", 3), ("B", 5)]) == {"A": 2})
kiem("bỏ lô số còn ≤ 0", PL.chia(4, [("A", 0), ("X", -2), ("B", 5)]) == {"B": 4})
kiem("cộng lại không đủ → None (không chia nửa vời)", PL.chia(9, [("A", 3), ("B", 5)]) is None)
kiem("một lô xuất hiện hai lần thì cộng dồn", PL.chia(4, [("A", 1), ("A", 2), ("B", 5)]) == {"A": 3, "B": 1})

kiem("D261 chia_thieu: lấy hết các lô theo thứ tự, trả phần còn thiếu",
     PL.chia_thieu(10, [("A", 3), ("B", 4)]) == ({"A": 3, "B": 4}, 3))
kiem("… đủ thì thiếu 0, lô sau chỉ lấy phần cần; bỏ lô ≤ 0",
     PL.chia_thieu(5, [("A", 0), ("X", -1), ("B", 3), ("C", 9)]) == ({"B": 3, "C": 2}, 0))
kiem("… không có lô nào: thiếu cả", PL.chia_thieu(2.5, []) == ({}, 2.5))

print("\n-- phiếu POS: dòng bán quá số còn của lô đang gắn --")
TON[("TP-SEN", "CH Ba")] = OrderedDict([("SEN-A", 3), ("SEN-B", 5)])
r = dong("r1", lo="SEN-A", qty=6)
d = lam(r)
kiem("bán 6 mà lô đang gắn (SEN-A) còn 3, lô kia còn 5 → MỘT gói lô hai lô: SEN-A 3 + SEN-B 3",
     len(GOI) == 1 and GOI[0]["batches"] == {"SEN-A": 3, "SEN-B": 3} and GOI[0]["qty"] == 6, GOI)
kiem("… gói lô xuất kho, gắn đúng phiếu / dòng / kho / ngày giờ ghi phiếu, NHÁP (phiếu gửi thì gửi theo)",
     GOI[0]["type_of_transaction"] == "Outward" and GOI[0]["voucher_type"] == "POS Invoice"
     and GOI[0]["voucher_no"] == "POS-1" and GOI[0]["voucher_detail_no"] == "r1" and GOI[0]["warehouse"] == "CH Ba"
     and GOI[0]["item_code"] == "TP-SEN" and GOI[0]["company"] == "RVHG"
     and GOI[0]["posting_datetime"] == "2026-10-22 10:00:00" and GOI[0]["do_not_submit"], GOI[0])
kiem("… dòng mang gói lô, bỏ ô lô (dòng, giá, số lượng không đổi)", r.serial_and_batch_bundle == "SABB-1"
     and r.batch_no is None and r.use_serial_batch_fields == 0 and r.qty == 6, r)
kiem("… ERPNext on_submit KHÔNG dựng thêm gói một lô từ ô batch_no cho dòng đó", not erpnext_dung_o_lo(r))
kiem("số còn hỏi đúng cách ERPNext tự chọn lô: theo HSD gần trước, tại thời điểm ghi phiếu",
     GOI_TON[0]["based_on"] == "Expiry" and GOI_TON[0]["posting_date"] == "2026-10-22"
     and GOI_TON[0]["posting_time"] == "10:00:00" and GOI_TON[0]["company"] == "RVHG", GOI_TON)

r = dong("r1", lo="SEN-A", qty=3)
lam(r)
kiem("lô đang gắn đủ → để nguyên (ERPNext tự dựng gói một lô như cũ)", not GOI and r.batch_no == "SEN-A"
     and r.serial_and_batch_bundle is None and r.use_serial_batch_fields == 1 and erpnext_dung_o_lo(r))

r = dong("r1", lo="SEN-B", qty=6)
lam(r)
kiem("lô đang gắn lấy TRƯỚC (thu ngân / ERPNext đã chọn), phần thiếu theo HSD gần trước: SEN-B 5 + SEN-A 1",
     list(GOI[0]["batches"].items()) == [("SEN-B", 5), ("SEN-A", 1)], GOI)

r1, r2 = dong("r1", lo="SEN-A", qty=2), dong("r2", lo="SEN-A", qty=4)
lam(r1, r2)
kiem("hai dòng cùng mã: dòng sau trừ phần dòng trước đã lấy (SEN-A còn 1) → SEN-A 1 + SEN-B 3",
     r1.batch_no == "SEN-A" and r1.serial_and_batch_bundle is None and len(GOI) == 1
     and GOI[0]["batches"] == {"SEN-A": 1, "SEN-B": 3} and GOI[0]["voucher_detail_no"] == "r2", GOI)
kiem("… số còn của một (mã, kho) chỉ hỏi một lần cho cả phiếu", len(GOI_TON) == 1, GOI_TON)

r1, r2 = dong("r1", lo="SEN-A", qty=5), dong("r2", lo="SEN-A", qty=3)
lam(r1, r2)
kiem("dòng trước đã chia sang lô khác (SEN-A 3 + SEN-B 2) → dòng sau lấy phần còn lại của SEN-B (3)",
     [g["batches"] for g in GOI] == [{"SEN-A": 3, "SEN-B": 2}, {"SEN-B": 3}], GOI)

r = dong("r1", lo="SEN-A", qty=9)
lam(r)
kiem("các lô cộng lại vẫn không đủ (8 < 9) → để nguyên, ERPNext báo như cũ", not GOI and r.batch_no == "SEN-A"
     and r.serial_and_batch_bundle is None)

TON[("TP-SEN", "CH Ba")] = OrderedDict([("SEN-A", 3), ("SEN-X", 10), ("SEN-Y", 4), ("SEN-B", 5)])
THU_HOI.add("SEN-X")
CHUA_DUYET.add("SEN-Y")
r = dong("r1", lo="SEN-A", qty=8)
lam(r)
kiem("lô đang thu hồi / chưa duyệt xuất xưởng xếp sau cùng dù HSD gần hơn: SEN-A 3 + SEN-B 5",
     GOI[0]["batches"] == {"SEN-A": 3, "SEN-B": 5}, GOI)
r = dong("r1", lo="SEN-A", qty=12)
lam(r)
kiem("… lô bán được không đủ mới đụng tới lô bị khoá (để chốt thu hồi / BM.08.04 báo đúng lý do)",
     list(GOI[0]["batches"].items()) == [("SEN-A", 3), ("SEN-B", 5), ("SEN-X", 4)], GOI)
r = dong("r1", lo="SEN-X", qty=12)
lam(r)
kiem("… lô đang gắn bị khoá cũng xuống cuối", list(GOI[0]["batches"].items())[:2] == [("SEN-A", 3), ("SEN-B", 5)], GOI)
THU_HOI.clear()
CHUA_DUYET.clear()

TON[("TP-SEN", "CH Ba")] = OrderedDict([("SEN-A", 3), ("SEN-B", 5)])
r = dong("r1", lo="SEN-HET", qty=4)
lam(r)
kiem("lô đang gắn không còn trong số còn (hết hạn / hết hàng) → lấy các lô khác theo HSD: SEN-A 3 + SEN-B 1",
     GOI[0]["batches"] == {"SEN-A": 3, "SEN-B": 1}, GOI)

TON[("TP-SEN", "CH Ba")] = OrderedDict([("SEN-A", 5), ("SEN-B", 10)])
r = dong("r1", lo="SEN-A", qty=1, stock_qty=12, cf=12, uom="Thùng")
lam(r)
kiem("bán theo thùng: tính theo số đơn vị kho (1 thùng = 12 hộp) → SEN-A 5 + SEN-B 7, gói lô 12",
     GOI[0]["batches"] == {"SEN-A": 5, "SEN-B": 7} and GOI[0]["qty"] == 12 and r.qty == 1, GOI)
r = dong("r1", lo="SEN-A", qty=1, stock_qty=0, cf=12)
lam(r)
kiem("… dòng chưa có số đơn vị kho thì lấy số lượng × hệ số", GOI and GOI[0]["qty"] == 12, GOI)
r = dong("r1", lo="SEN-A", qty=7, stock_qty=0, cf=None)
lam(r)
kiem("… thiếu cả hệ số thì hệ số 1: bán 7 → SEN-A 5 + SEN-B 2", GOI and GOI[0]["batches"] == {"SEN-A": 5, "SEN-B": 2}, GOI)

TON[("BOT-DX", "CH Ba")] = OrderedDict([("BOT-A", 0.3), ("BOT-B", 0.5)])


def gan(a, b):
    return a.keys() == b.keys() and all(abs(a[x] - b[x]) < 1e-6 for x in a)


r = dong("r1", item="BOT-DX", lo="BOT-A", qty=0.7)
lam(r)
kiem("bán lẻ theo kg: 0,7 kg mà lô đang gắn còn 0,3 → BOT-A 0,3 + BOT-B 0,4 (không làm tròn mất phần lẻ)",
     GOI and gan(GOI[0]["batches"], {"BOT-A": 0.3, "BOT-B": 0.4}), GOI)
r = dong("r1", item="BOT-DX", lo="BOT-A", qty=0.4)
lam(r)
kiem("… dòng dưới 1 kg cũng chia: 0,4 → BOT-A 0,3 + BOT-B 0,1", GOI and gan(GOI[0]["batches"], {"BOT-A": 0.3, "BOT-B": 0.1}),
     GOI)
r = dong("r1", item="BOT-DX", lo="BOT-A", qty=0.9)
lam(r)
kiem("… các lô cộng lại 0,8 < 0,9 — thiếu 0,1 vẫn là thiếu → để nguyên", not GOI and r.batch_no == "BOT-A", GOI)

TON[("TP-SEN", "CH Le")] = OrderedDict([("SEN-A", 9)])
r1, r2 = dong("r1", lo="SEN-A", qty=6, kho="CH Ba"), dong("r2", lo="SEN-A", qty=6, kho="CH Le")
lam(r1, r2)
kiem("kho khác tính số còn riêng: dòng ở CH Le (SEN-A còn 9) để nguyên", len(GOI) == 1
     and GOI[0]["voucher_detail_no"] == "r1" and r2.batch_no == "SEN-A" and len(GOI_TON) == 2, GOI)

r = dong("r1", lo="SEN-A", qty=12)
lam(r, is_return=1)
kiem("phiếu trả hàng: không xét", not GOI and not GOI_TON and r.batch_no == "SEN-A")
r = dong("r1", lo="SEN-A", qty=12)
r.serial_and_batch_bundle = "SABB-CO"
lam(r)
kiem("dòng đã có gói lô (thu ngân chọn nhiều lô): không đụng", not GOI and r.serial_and_batch_bundle == "SABB-CO")
GOI_CO["SABB-CO"] = {"TP-SEN-CHO": 12}
lam(r)
kiem("… kể cả gói có lô chờ: phiếu POS không ghi sổ kho, không lập phiếu nhập tạm", not NHAP and not GOI)
GOI_CO.clear()
lam(dong("r1", lo=None, qty=12), dong("r2", qty=0), dong("r3", kho=None, qty=40))
kiem("dòng không lô / số lượng 0 / không kho: bỏ qua, không hỏi số còn", not GOI and not GOI_TON)

print("\n-- D222: hoá đơn bán trừ kho / phiếu giao --")
TON[("TP-SEN", "CH Ba")] = OrderedDict([("SEN-A", 3), ("SEN-B", 5)])
r = dong("r1", lo="SEN-A", qty=6)
d = hd(r)
kiem("hoá đơn bán trừ kho: bán 6 mà lô đang chọn còn 3 → một gói lô SEN-A 3 + SEN-B 3, gắn đúng hoá đơn / dòng",
     len(GOI) == 1 and GOI[0]["batches"] == {"SEN-A": 3, "SEN-B": 3} and GOI[0]["voucher_type"] == "Sales Invoice"
     and GOI[0]["voucher_no"] == "ACC-SINV-1" and GOI[0]["voucher_detail_no"] == "r1" and r.batch_no is None
     and r.serial_and_batch_bundle == "SABB-1", GOI)
kiem("… ERPNext (Sales Invoice on_submit, trừ kho) không dựng thêm gói một lô cho dòng đó", not erpnext_dung_o_lo(r))
kiem("… nhớ dòng đã chia để gửi xong báo lại (dòng không có tên hàng thì lấy mã)",
     [(x.idx, x.ten, x.lo, x.con, x.can, x.phan) for x in d.flags.sx_chia_lo]
     == [(1, "TP-SEN", "SEN-A", 3, 6, {"SEN-A": 3, "SEN-B": 3})], d.flags)
r = dong("r1", lo="SEN-A", qty=3)
d = hd(r)
kiem("… lô đang chọn đủ: để nguyên, không nhớ gì", not GOI and r.batch_no == "SEN-A" and not d.flags.sx_chia_lo, d.flags)
r = dong("r1", lo="SEN-A", qty=6)
lam(r, doctype="Delivery Note", name="MAT-DN-1")
kiem("phiếu giao cũng chia", GOI and GOI[0]["voucher_type"] == "Delivery Note"
     and GOI[0]["batches"] == {"SEN-A": 3, "SEN-B": 3}, GOI)
r = dong("r1", lo="SEN-A", qty=6)
hd(r, update_stock=0)
kiem("hoá đơn không trừ kho: không xét (không hỏi số còn, không dựng gói lô)", not GOI and not GOI_TON
     and r.batch_no == "SEN-A")
r = dong("r1", lo="SEN-A", qty=6)
hd(r, is_consolidated=1)
kiem("hoá đơn gộp từ POS lúc đóng ca: dòng đã có lô không xét (phiếu POS đang gộp còn tính giữ chỗ)",
     not GOI and not GOI_TON and r.batch_no == "SEN-A")
r = dong("r1", lo="SEN-A", qty=6)
hd(r, is_return=1)
kiem("hoá đơn trả hàng: không xét", not GOI and not GOI_TON)
r = dong("r1", lo="SEN-A", qty=6)
lam(r, doctype="Delivery Note", is_return=1)
kiem("phiếu giao trả hàng: không xét", not GOI and not GOI_TON)

TON[("TP-SEN", "CH Ba")] = OrderedDict([("SEN-A", 3), ("SEN-X", 10), ("SEN-B", 5)])
THU_HOI.add("SEN-X")
r = dong("r1", lo="SEN-X", qty=12)
hd(r)
kiem("hoá đơn: lô người lập chọn đang thu hồi vẫn lấy TRƯỚC — chốt thu hồi chặn đúng lý do, không lặng lẽ đổi lô của "
     "thùng hàng đã giao", list(GOI[0]["batches"].items()) == [("SEN-X", 10), ("SEN-A", 2)], GOI)
r = dong("r1", lo="SEN-A", qty=12)
BAT[0] = False                    # tắt lô chờ (D261): bật thì phần thiếu vào lô chờ, không lấy lô khoá — xem phần D261
hd(r)
BAT[0] = True
kiem("… lô khác đang thu hồi vẫn xếp sau cùng: SEN-A 3 + SEN-B 5 + SEN-X 4",
     list(GOI[0]["batches"].items()) == [("SEN-A", 3), ("SEN-B", 5), ("SEN-X", 4)], GOI)
r = dong("r1", lo="SEN-X", qty=12)
lam(r)
kiem("… phiếu POS: lô đang gắn bị khoá xuống cuối (ERPNext tự gắn, thu ngân không chọn)",
     list(GOI[0]["batches"].items())[:2] == [("SEN-A", 3), ("SEN-B", 5)], GOI)
THU_HOI.clear()

TON[("TP-SEN", "CH Ba")] = OrderedDict([("SEN-A", 5), ("SEN-D", 3), ("SEN-C", 4)])                   # lúc ghi sổ
TON_NAY[("TP-SEN", "CH Ba")] = OrderedDict([("SEN-A", 2), ("SEN-B", 10), ("SEN-C", 4)])              # hiện tại
r = dong("r1", lo="SEN-A", qty=5)
hd(r, set_posting_time=1, posting_date="2026-10-21")
kiem("hoá đơn ghi lùi ngày: số còn lấy nhỏ hơn giữa lúc ghi sổ và hiện tại — SEN-A lúc đó 5 nay 2, SEN-D nay hết, "
     "SEN-B nhập sau ngày đó → SEN-A 2 + SEN-C 3", GOI and list(GOI[0]["batches"].items()) == [("SEN-A", 2), ("SEN-C", 3)],
     GOI)
kiem("… hỏi lúc ghi sổ (kèm ngày giờ) rồi hiện tại (không kèm)", len(GOI_TON) == 2
     and GOI_TON[0]["posting_date"] == "2026-10-21" and not GOI_TON[1].get("posting_date")
     and GOI_TON[1]["based_on"] == "Expiry" and GOI_TON[1]["company"] == "RVHG", GOI_TON)
r = dong("r1", lo="SEN-A", qty=5)
hd(r)
kiem("… không đặt tay ngày giờ ghi sổ: chỉ hỏi lúc ghi sổ (SEN-A 5 đủ → để nguyên)", not GOI and len(GOI_TON) == 1
     and r.batch_no == "SEN-A", GOI_TON)
TON_NAY.clear()

print("\n-- D271: lô còn hàng mà lịch sử sổ có lúc âm → ERPNext chặn --")
TON[("TP-SEN", "CH Ba")] = OrderedDict([("SEN-A", 5), ("SEN-B", 9)])
LICH_SU["SEN-A"] = [("2026-03-01", -4), ("2026-04-01", 9)]
r = dong("r1", lo="SEN-A", qty=3)
hd(r)
kiem("hoá đơn: lấy lô khác", GOI and GOI[0]["batches"] == {"SEN-B": 3}, GOI)
HOI_LS.clear()
r = dong("r1", lo="SEN-A", qty=3)
lam(r)
kiem("phiếu POS chưa ghi sổ kho: không soi lịch sử, giữ nguyên lô", not GOI and r.batch_no == "SEN-A" and not HOI_LS, HOI_LS)
LICH_SU.clear()

print("\n-- D222: gửi xong báo lại --")
TON[("TP-SEN", "CH Ba")] = OrderedDict([("SEN-A", 3), ("SEN-B", 5), ("SEN-C", 4)])
r1 = dong("r1", lo="SEN-A", qty=6, item_name="Bánh đậu xanh sen")
r2 = dong("r2", lo="SEN-HET", qty=3, item_name="Bánh đậu xanh sen")
d = hd(r1, r2)
MSG.clear()
HOI_LO.clear()
PL.bao_chia(d)
m = MSG[0].msg if MSG else ""
kiem("báo một lần, màu cam, có tiêu đề", len(MSG) == 1 and MSG[0].indicator == "orange" and MSG[0].title, MSG)
kiem("… từng dòng: số dòng, tên hàng, số bán, lô đang chọn còn bao nhiêu, các lô đã ghi kèm HSD",
     "• Dòng 1 · Bánh đậu xanh sen: bán 6, lô SEN-A chỉ còn 3 → ghi SEN-A 3 (HSD 01/03/2027) + SEN-B 3 (HSD 05/04/2027)"
     in m, m)
kiem("… lô đang chọn không còn hàng bán được; lô không có HSD thì không ghi HSD",
     "• Dòng 2 · Bánh đậu xanh sen: bán 3, lô SEN-HET không còn hàng bán được → ghi SEN-B 2 (HSD 05/04/2027) + SEN-C 1"
     in m, m)
kiem("… nhắc đối chiếu thùng hàng đã giao", "Đối chiếu với lô trên thùng hàng đã giao" in m, m)
kiem("… đọc HSD một lần, đúng các lô đã ghi", HOI_LO == [["SEN-A", "SEN-B", "SEN-C"]], HOI_LO)
MSG.clear()
HOI_LO.clear()
PL.bao_chia(phieu(doctype="Sales Invoice"))
kiem("không dòng nào phải chia → không báo, không đọc gì", not MSG and not HOI_LO, MSG)

print("\n-- D261: bán thiếu hàng → phần thiếu vào lô chờ (chỉ hoá đơn / phiếu giao) --")
TON[("TP-SEN", "CH Ba")] = OrderedDict([("SEN-A", 3), ("SEN-B", 5)])
r = dong("r1", lo="SEN-A", qty=12)
d = hd(r)
kiem("hoá đơn bán 12 mà các lô cộng lại chỉ 8 → lấy hết SEN-A 3 + SEN-B 5, THIẾU 4 vào lô chờ TP-SEN-CHO — MỘT gói lô",
     len(GOI) == 1 and list(GOI[0]["batches"].items()) == [("SEN-A", 3), ("SEN-B", 5), ("TP-SEN-CHO", 4)]
     and GOI[0]["qty"] == 12 and r.serial_and_batch_bundle == "SABB-1" and r.batch_no is None, GOI)
kiem("… lập MỘT phiếu nhập tạm đúng phần thiếu (4) vào lô chờ, gắn đúng hoá đơn / dòng",
     NHAP == [("ACC-SINV-1", "r1", 4, "TP-SEN-CHO")], NHAP)
kiem("… nhớ phiếu nhập tạm để gửi xong báo lại", d.flags.sx_chia_lo and d.flags.sx_chia_lo[0].nhap == "MAT-STE-T1",
     d.flags)
kiem("… ERPNext on_submit không dựng thêm gói một lô", not erpnext_dung_o_lo(r))
r = dong("r1", lo="SEN-A", qty=12)
lam(r, doctype="Delivery Note", name="MAT-DN-1")
kiem("phiếu giao cũng vậy", NHAP == [("MAT-DN-1", "r1", 4, "TP-SEN-CHO")]
     and GOI[0]["batches"]["TP-SEN-CHO"] == 4, (NHAP, GOI))
r = dong("r1", lo="SEN-A", qty=12)
lam(r)
kiem("phiếu POS: KHÔNG ghi lô chờ — để nguyên như cũ (thu ngân thấy hết hàng ngay)", not GOI and not NHAP
     and r.batch_no == "SEN-A", (GOI, NHAP))
r = dong("r1", lo="SEN-A", qty=8)
hd(r)
kiem("các lô cộng lại vừa đủ → chia như D222, không lập phiếu nhập tạm", not NHAP
     and GOI[0]["batches"] == {"SEN-A": 3, "SEN-B": 5}, (NHAP, GOI))

TON[("TP-SEN", "CH Ba")] = OrderedDict([("SEN-A", 3), ("SEN-X", 10), ("SEN-B", 5)])
THU_HOI.add("SEN-X")
r = dong("r1", lo="SEN-A", qty=12)
hd(r)
kiem("lô đang thu hồi KHÔNG lấp chỗ thiếu (dù cộng vào thì đủ): SEN-A 3 + SEN-B 5 + lô chờ 4 (SEN-X không đụng)",
     list(GOI[0]["batches"].items()) == [("SEN-A", 3), ("SEN-B", 5), ("TP-SEN-CHO", 4)] and NHAP[0][2] == 4, GOI)
r = dong("r1", lo="SEN-X", qty=20)
hd(r)
kiem("… nhưng lô người lập CHỌN (dù đang thu hồi) vẫn lấy trước — chốt thu hồi chặn đúng lý do: SEN-X 10 + SEN-A 3 + "
     "SEN-B 5 + lô chờ 2", list(GOI[0]["batches"].items()) == [("SEN-X", 10), ("SEN-A", 3), ("SEN-B", 5),
                                                            ("TP-SEN-CHO", 2)], GOI)
r = dong("r1", lo="SEN-A", qty=15)
hd(r)
kiem("… các lô bán được + lô khoá đủ (18 ≥ 15) vẫn KHÔNG lấy lô khoá: SEN-A 3 + SEN-B 5 + lô chờ 7",
     list(GOI[0]["batches"].items()) == [("SEN-A", 3), ("SEN-B", 5), ("TP-SEN-CHO", 7)] and NHAP[0][2] == 7, (GOI, NHAP))
CHUA_DUYET.add("SEN-B")
r = dong("r1", lo=None, qty=4)
TON[("TP-SEN", "CH Ba")] = OrderedDict([("SEN-X", 10), ("SEN-B", 5)])
hd(r)
kiem("… dòng chưa chọn lô, kho chỉ còn lô thu hồi / chưa duyệt xuất xưởng → cả 4 vào lô chờ",
     GOI and GOI[0]["batches"] == {"TP-SEN-CHO": 4} and NHAP[0][2] == 4, (GOI, NHAP))
CHUA_DUYET.clear()
BAT[0] = False
TON[("TP-SEN", "CH Ba")] = OrderedDict([("SEN-A", 3), ("SEN-X", 10), ("SEN-B", 5)])
r = dong("r1", lo="SEN-A", qty=15)
hd(r)
BAT[0] = True
kiem("… tắt lô chờ: như D222 — lô khoá xếp cuối, vẫn lấy để chốt thu hồi báo đúng lý do",
     list(GOI[0]["batches"].items()) == [("SEN-A", 3), ("SEN-B", 5), ("SEN-X", 7)] and not NHAP, (GOI, NHAP))
THU_HOI.clear()

TON[("TP-SEN", "CH Ba")] = OrderedDict([("TP-SEN-CHO", 5), ("SEN-A", 3)])
r = dong("r1", lo="SEN-A", qty=5)
hd(r)
kiem("số còn sót trên lô chờ KHÔNG tính là hàng bán được: SEN-A 3 + phiếu nhập tạm 2",
     NHAP == [("ACC-SINV-1", "r1", 2, "TP-SEN-CHO")] and GOI[0]["batches"] == {"SEN-A": 3, "TP-SEN-CHO": 2}, (NHAP, GOI))
r = dong("r1", lo="TP-SEN-CHO", qty=2)
hd(r)
kiem("… dòng chọn tay lô chờ: lô chờ không tính là còn → lấy lô bán được SEN-A 2, không nhập tạm",
     not NHAP and GOI and GOI[0]["batches"] == {"SEN-A": 2}, (NHAP, GOI))

TON[("TP-SEN", "CH Ba")] = OrderedDict()
r = dong("r1", lo=None, qty=6)
d = hd(r)
kiem("dòng chưa chọn lô, kho hết hàng → cả 6 vào lô chờ (gói lô một lô chờ + phiếu nhập tạm 6)",
     GOI and GOI[0]["batches"] == {"TP-SEN-CHO": 6} and NHAP == [("ACC-SINV-1", "r1", 6, "TP-SEN-CHO")]
     and r.serial_and_batch_bundle and r.batch_no is None, (GOI, NHAP))
kiem("… nhớ để báo: lô đang chọn trống, còn 0", d.flags.sx_chia_lo[0].lo is None and d.flags.sx_chia_lo[0].con == 0,
     d.flags)
TON[("TP-SEN", "CH Ba")] = OrderedDict([("SEN-A", 3), ("SEN-B", 5)])
r = dong("r1", lo=None, qty=6)
hd(r)
kiem("dòng chưa chọn lô mà kho đủ → để nguyên (chốt chọn lô / ERPNext tự chọn như cũ)", not GOI and not NHAP
     and r.batch_no is None and not r.serial_and_batch_bundle, (GOI, NHAP))

TON[("TP-SEN", "CH Ba")] = OrderedDict([("SEN-A", 3)])
r1, r2 = dong("r1", lo="SEN-A", qty=5), dong("r2", lo=None, qty=4)
hd(r1, r2)
kiem("hai dòng cùng mã đều thiếu: dòng 1 SEN-A 3 + chờ 2, dòng 2 chờ 4 — mỗi dòng một phiếu nhập tạm",
     [g["batches"] for g in GOI] == [{"SEN-A": 3, "TP-SEN-CHO": 2}, {"TP-SEN-CHO": 4}]
     and [x[1:3] for x in NHAP] == [("r1", 2), ("r2", 4)], (GOI, NHAP))

r = dong("r1", lo="SEN-A", qty=5)
BAT[0] = False
hd(r)
BAT[0] = True
kiem("SX Settings tắt \"Bán thiếu hàng: ghi vào lô chờ\" → như cũ: để nguyên, ERPNext báo lô âm", not GOI and not NHAP
     and r.batch_no == "SEN-A", (GOI, NHAP))
r = dong("r1", lo=None, qty=5)
BAT[0] = False
hd(r)
BAT[0] = True
kiem("… dòng chưa chọn lô cũng không đụng", not GOI and not NHAP and r.batch_no is None, (GOI, NHAP))
TON[("NVL-DUONG", "CH Ba")] = OrderedDict([("DUONG-1", 1)])
r = dong("r1", item="NVL-DUONG", lo="DUONG-1", qty=5)
hd(r)
kiem("mã không phải thành phẩm → không ghi lô chờ", not GOI and not NHAP and r.batch_no == "DUONG-1", (GOI, NHAP))
TON[("TP-LE", "CH Ba")] = OrderedDict()
r = dong("r1", item="TP-LE", lo=None, qty=5)
hd(r)
kiem("thành phẩm không quản lý lô → không đụng", not GOI and not NHAP, (GOI, NHAP))
r = dong("r1", lo="SEN-A", qty=5)
d = phieu(r, doctype="Sales Invoice", name="ACC-SINV-1", update_stock=1)
d.flags.sx_tam_tat_lo = ["TP-SEN"]
GOI.clear()
NHAP.clear()
PL.chia_lo(d)
kiem("mã đang tạm tắt lô (D198 — lô cũ) → không ghi lô chờ", not GOI and not NHAP, (GOI, NHAP))
r = dong("r1", lo="SEN-A", qty=5)
hd(r, is_return=1)
kiem("hoá đơn trả hàng → không xét", not GOI and not NHAP)

TON[("TP-SEN", "CH Ba")] = OrderedDict([("SEN-A", 3)])
r1 = dong("r1", lo="SEN-A", qty=5, item_name="Bánh đậu xanh sen")
r2 = dong("r2", lo=None, qty=4, item_name="Bánh đậu xanh sen")
d = hd(r1, r2)
MSG.clear()
HOI_LO.clear()
PL.bao_chia(d)
m = MSG[0].msg if MSG else ""
kiem("báo lại: tiêu đề \"Bán thiếu — lô chờ\", màu cam", MSG and MSG[0].title == "Bán thiếu — lô chờ"
     and MSG[0].indicator == "orange", MSG)
kiem("… dòng 1: lô đang chọn chỉ còn 3 → SEN-A 3 + LÔ CHỜ 2 (thiếu hàng — trừ vào lô nhập kho sau)",
     "• Dòng 1 · Bánh đậu xanh sen: bán 5, lô SEN-A chỉ còn 3 → ghi SEN-A 3 (HSD 01/03/2027) + LÔ CHỜ TP-SEN-CHO 2 "
     "(thiếu hàng — trừ vào lô nhập kho sau)" in m, m)
kiem("… dòng 2: chưa chọn lô — không còn hàng bán được",
     "• Dòng 2 · Bánh đậu xanh sen: bán 4, chưa chọn lô — không còn hàng bán được → ghi LÔ CHỜ TP-SEN-CHO 4" in m, m)
kiem("… liệt kê các phiếu nhập tạm + chỉ chỗ xem / tự trừ khi duyệt phiếu nhập kho",
     "phiếu nhập tạm MAT-STE-T1, MAT-STE-T2" in m and "Bán thiếu — lô chờ" in m and "tự trừ vào lô mới nhập" in m, m)
TON[("TP-SEN", "CH Ba")] = OrderedDict([("SEN-A", 3), ("SEN-B", 5)])
d = hd(dong("r1", lo="SEN-A", qty=6))
MSG.clear()
PL.bao_chia(d)
kiem("… chia đủ (không lô chờ) vẫn tiêu đề \"Đã chia lô\", không nhắc lô chờ", MSG and MSG[0].title == "Đã chia lô"
     and "LÔ CHỜ" not in MSG[0].msg, MSG)

print("\n-- D265: POS không cần lô — lúc bán --")
POS_KHONG_LO[0] = 1


def khong(name, **k):
    return dong(name, lo=None, **k)


def pos_gui(*rows, **k):
    """Phiếu POS đi hết đường gửi: before_validate → (ERPNext validate) → before_submit."""
    GOI.clear(), GOI_TON.clear(), NHAP.clear(), MSG.clear()
    d = phieu(*rows, **k)
    PL.bo_lo_pos(d)
    d.loi_validate = [r.name for r in rows if pos_doi_lo(r)]
    PL.chia_lo(d)
    return d


def pos_doi_lo(d):
    """erpnext pos_invoice.py (16.15.1) validate_serialised_or_batched_item — "Please select Batch No." (chép nguyên)."""
    return bool(d.get("has_batch_no") and ((not d.use_serial_batch_fields and not d.serial_and_batch_bundle)
                                           or (d.use_serial_batch_fields and not d.batch_no)))


def ban_moi_tu_chon(row):
    """version-16 mới: make_bundle_using_old_serial_batch_fields tự chọn lô cho dòng trống lô khi cờ này còn 1."""
    return not row.batch_no and bool(row.get("use_serial_batch_fields") and row.qty > 0)


TON[("TP-SEN", "CH Ba")] = OrderedDict([("SEN-A", 3), ("SEN-B", 5)])
r = khong("r1", qty=6)
d = pos_gui(r)
kiem("phiếu POS không lô: gửi được, không gói lô, không hỏi số còn, không lô chờ", not d.loi_validate and not GOI
     and not GOI_TON and not NHAP and not r.batch_no and not r.serial_and_batch_bundle, (d, GOI))
kiem("… ERPNext bản mới không tự chọn lô (use_serial_batch_fields = 0)", not ban_moi_tu_chon(r) and not erpnext_dung_o_lo(r))
r = dong("r1", lo="SEN-A", qty=50, has_batch_no=1)
d = pos_gui(r)
kiem("màn POS mở từ trước lúc cập nhật còn gửi lô: bỏ lô (bán quá lô cũng không báo lô âm)", not d.loi_validate
     and r.batch_no is None and not GOI and not erpnext_dung_o_lo(r), r)
r = khong("r1", has_batch_no=1)
kiem("… còn gửi cờ has_batch_no mà chưa chọn lô: bản gốc đòi lô, sau hook thì qua", pos_doi_lo(r)
     and not pos_gui(r).loi_validate, r)
r = khong("r1")
r.serial_and_batch_bundle = "SABB-CU"
pos_gui(r)
kiem("… dòng đã chọn nhiều lô (gói lô) ở màn cũ: giữ nguyên dòng", r.serial_and_batch_bundle == "SABB-CU"
     and r.use_serial_batch_fields == 1, r)
r = dong("r1", lo="SEN-A", qty=6)
lam(r)
kiem("… lúc lưu có gì điền lại ô lô thì trước khi gửi vẫn bỏ", r.batch_no is None and not GOI, (r, GOI))
SERIAL.add("MAY")
r = dong("r1", item="MAY", lo="MAY-1", has_batch_no=1)
r.serial_no = "S1"
PL.bo_lo_pos(phieu(r))
kiem("mã quản lý số serial: không đụng", r.batch_no == "MAY-1" and r.use_serial_batch_fields == 1 and r.has_batch_no == 1, r)
r = dong("r1", item="TP-LE", lo=None)
PL.bo_lo_pos(phieu(r))
kiem("mã không quản lý lô: không đụng", r.use_serial_batch_fields == 1)
POS_KHONG_LO[0] = 0
r = dong("r1", lo="SEN-A", qty=6, has_batch_no=1)
pos_gui(r)
kiem("tắt trong SX Settings: chọn lô ở quầy và chia lô như cũ (D221)", GOI and GOI[0]["batches"] == {"SEN-A": 3, "SEN-B": 3}
     and r.has_batch_no == 1, (r, GOI))
POS_KHONG_LO[0] = None
r = dong("r1", lo="SEN-A", qty=6)
pos_gui(r)
kiem("site chưa migrate (chưa có ô): coi như bật", not GOI and r.batch_no is None, r)
POS_KHONG_LO[0] = 1

print("\n-- D265: đóng ca — hoá đơn gộp gán lô --")


def ca(*rows, **k):
    for r in rows:
        r.use_serial_batch_fields = 0
    MSG.clear()
    d = hd(*rows, **dict(dict(name="SI-CA", is_consolidated=1, set_posting_time=1), **k))
    PL.bao_chia(d)
    return d


def goi():
    return [(g["voucher_detail_no"], dict(g["batches"])) for g in GOI]


TON[("TP-SEN", "CH Ba")] = OrderedDict([("SEN-A", 3), ("SEN-B", 5)])
r1, r2, r3 = khong("r1", qty=2), khong("r2", qty=4), khong("r3", qty=2)
d = ca(r1, r2, r3)
kiem("lô hạn gần trừ trước, dòng sau lấy tiếp phần còn lại, một dòng nhiều lô được",
     goi() == [("r1", {"SEN-A": 2}), ("r2", {"SEN-A": 1, "SEN-B": 3}), ("r3", {"SEN-B": 2})], GOI)
kiem("… gói lô gắn hoá đơn gộp, đúng số dòng; dòng mang gói, không ô lô; ERPNext không dựng thêm",
     all(g["voucher_type"] == "Sales Invoice" and g["voucher_no"] == "SI-CA" for g in GOI)
     and [g["qty"] for g in GOI] == [2, 4, 2] and [r.serial_and_batch_bundle for r in (r1, r2, r3)]
     == ["SABB-1", "SABB-2", "SABB-3"] and not any(erpnext_dung_o_lo(r) or ban_moi_tu_chon(r) for r in (r1, r2, r3)), GOI)
kiem("… đủ lô thì không nhập tạm, không báo gì; số còn một (mã, kho) hỏi một lượt (giờ ghi sổ + hiện tại)", not NHAP and not MSG
     and len(GOI_TON) == 2, (NHAP, MSG, GOI_TON))
TON[("TP-SEN", "CH Ba")] = OrderedDict([("SEN-X", 9), ("SEN-A", 3), ("SEN-Y", 9), ("SEN-B", 5), ("TP-SEN-CHO", 7),
                                        ("SEN-TONCU", 2)])
THU_HOI.add("SEN-X")
CHUA_DUYET.add("SEN-Y")
ca(khong("r1", qty=8))
kiem("lô tồn cũ (chưa rõ hạn) trước, rồi hạn gần; bỏ lô thu hồi, chưa duyệt xuất xưởng, lô chờ",
     [list(g["batches"].items()) for g in GOI] == [[("SEN-TONCU", 2), ("SEN-A", 3), ("SEN-B", 3)]] and not NHAP, GOI)
d = ca(khong("r1", qty=9, item_name="Bánh sen"), khong("r2", qty=4, item_name="Bánh sen"), khong("r3", qty=1))
kiem("bán quá số lô bán được: lấy hết 10, thiếu 4 vào LÔ CHỜ — không đụng lô thu hồi, đóng ca không kẹt",
     goi() == [("r1", {"SEN-TONCU": 2, "SEN-A": 3, "SEN-B": 4}), ("r2", {"SEN-B": 1, "TP-SEN-CHO": 3}),
               ("r3", {"TP-SEN-CHO": 1})], GOI)
kiem("… nhiều dòng thiếu cùng mã, kho: MỘT phiếu nhập tạm tổng số thiếu", NHAP == [("SI-CA", "r2", 4, "TP-SEN-CHO")], NHAP)
kiem("… gửi xong báo một lần: mã, kho, số thiếu, phiếu nhập tạm", len(MSG) == 1 and MSG[0].title == "Đóng ca — thiếu lô"
     and "• Bánh sen · CH Ba: thiếu 4 (phiếu nhập tạm MAT-STE-T1)" in MSG[0].msg, MSG)
BAT[0] = False
ca(khong("r1", qty=11))
BAT[0] = True
kiem("… tắt \"Bán thiếu hàng: ghi vào lô chờ\" thì đóng ca vẫn dùng lô chờ (khách đã cầm hàng về)",
     NHAP and NHAP[0][2] == 1, NHAP)
THU_HOI.clear(), CHUA_DUYET.clear()
TON[("NVL-DUONG", "CH Ba")] = OrderedDict([("DUONG-1", 1)])
ca(khong("r1", item="NVL-DUONG", qty=2.5))
kiem("mã có lô KHÔNG phải thành phẩm cũng gán, thiếu cũng vào lô chờ (không kẹt ca)",
     goi() == [("r1", {"DUONG-1": 1, "NVL-DUONG-CHO": 1.5})], GOI)
TON[("TP-SEN", "CH Ba")] = OrderedDict([("SEN-A", 5), ("SEN-B", 5)])
TON[("TP-SEN", "CH Le")] = OrderedDict([("SEN-B", 1)])
ca(dong("r1", lo="SEN-A", qty=4), khong("r2", qty=2), khong("r3", qty=1, kho="CH Le"))
kiem("dòng đã mang ô lô (lo_cu vừa gán) trừ ra trước, dù đứng sau hay trước; kho nào tính kho đó",
     goi() == [("r2", {"SEN-A": 1, "SEN-B": 1}), ("r3", {"SEN-B": 1})], GOI)
r = khong("r1", qty=2)
r.serial_and_batch_bundle = "SABB-POS"
ca(r, khong("r2", qty=1, stock_qty=6, cf=6))
kiem("dòng đã có gói lô từ phiếu POS: giữ nguyên, không trừ lần hai (số còn đã trừ phiếu POS đó); thùng tính theo hộp",
     r.serial_and_batch_bundle == "SABB-POS" and goi() == [("r2", {"SEN-A": 5, "SEN-B": 1})], GOI)
TON_NAY[("TP-SEN", "CH Ba")] = OrderedDict([("SEN-A", 1), ("SEN-B", 9)])
ca(khong("r1", qty=5))
kiem("số còn = nhỏ hơn giữa giờ ghi sổ và hiện tại", goi() == [("r1", {"SEN-A": 1, "SEN-B": 4})], GOI)
TON_NAY.clear()
r1, r2 = khong("r1", item="TP-LE", qty=2), khong("r2", item="MAY", qty=1)
ca(r1, r2)
kiem("mã không lô / mã serial: không đụng", not GOI and not NHAP and not r1.serial_and_batch_bundle)
d = phieu(khong("r1", qty=2), doctype="Sales Invoice", name="SI-CA", update_stock=1, is_consolidated=1)
d.flags.sx_tam_tat_lo = ["TP-SEN"]
GOI.clear()
PL.chia_lo(d)
kiem("mã đang tạm tắt lô (D198 — bán trước lúc bật lô): ghi không lô", not GOI)
POS_KHONG_LO[0] = 0
ca(khong("r1", qty=2))
kiem("tắt cài đặt giữa ca: phiếu POS không lô đã bán vẫn đóng ca được", goi() == [("r1", {"SEN-A": 2})], GOI)
POS_KHONG_LO[0] = 1
ca(khong("r1", qty=2), update_stock=0)
kiem("hoá đơn gộp không trừ kho: không gán", not GOI)
r1, r2 = khong("r1", qty=2), dong("r2", lo="SEN-A")
PL.truoc_kiem_gop(phieu(r1, r2, doctype="Sales Invoice", update_stock=1, is_consolidated=1))
kiem("lúc lưu hoá đơn gộp: dòng không lô không để ERPNext tự điền ô lô; dòng có lô giữ nguyên",
     r1.use_serial_batch_fields == 0 and r2.use_serial_batch_fields == 1 and r2.batch_no == "SEN-A")
r1 = khong("r1", qty=2)
PL.truoc_kiem_gop(phieu(r1, doctype="Sales Invoice", update_stock=1))
kiem("… hoá đơn bán thường: không đụng (ERPNext vẫn tự điền lô như cũ)", r1.use_serial_batch_fields == 1)

print("\n-- D265: khách trả hàng ở quầy --")


def tra_tim_goi(row, field):
    """erpnext stock_controller.py (16.15.1) get_reference_ids: dòng nào ERPNext đi tìm gói lô của dòng gốc (chép nguyên)."""
    return bool(row.get(field) and not row.get("use_serial_batch_fields") and not row.get("serial_and_batch_bundle"))


DB[("POS Invoice Item", "goc-co")] = {"serial_and_batch_bundle": "SABB-G"}
DB[("POS Invoice Item", "goc-khong")] = {}
r1, r2, r3 = (khong("r1", qty=-1, pos_invoice_item="goc-khong", has_batch_no=1),
              khong("r2", qty=-1, pos_invoice_item="goc-co"), dong("r3", lo="SEN-A", qty=-1, pos_invoice_item="goc-khong"))
for r in (r1, r2):
    r.use_serial_batch_fields = 0
d = phieu(r1, r2, r3, is_return=1)
PL.bo_lo_pos(d)
kiem("phiếu POS trả hàng: dòng không lô bỏ cờ đòi lô; dòng có lô giữ lô", not pos_doi_lo(r1) and r3.batch_no == "SEN-A", d)
kiem("… để nguyên thì ERPNext đi tìm gói lô dòng gốc (không có → báo \"No Serial / Batches are available for return\")",
     tra_tim_goi(r1, "pos_invoice_item"))
PL.chia_lo(d)
kiem("… sau hook: dòng gốc bán không lô → không đi tìm, gửi được, vẫn không lô", not tra_tim_goi(r1, "pos_invoice_item")
     and not r1.batch_no and not ban_moi_tu_chon(r1) and not erpnext_dung_o_lo(r1), r1)
kiem("… dòng gốc bán CÓ lô (trước lúc bật): vẫn trả về đúng lô gốc như cũ", tra_tim_goi(r2, "pos_invoice_item")
     and r3.batch_no == "SEN-A", (r2, r3))

DB[("Sales Invoice Item", "si-co")] = {"serial_and_batch_bundle": "SABB-1"}
DB[("Sales Invoice Item", "si-khong")] = {}
MOC["TP-BOT"] = {"lo_cu": "BOTX-TONCU"}
LO_CO.add("BOTX-TONCU")
r1, r2, r3, r4 = (khong("r1", qty=-1, sales_invoice_item="si-co"), khong("r2", qty=-1, sales_invoice_item="si-khong"),
                  khong("r3", qty=-1, item="TP-BOT"), dong("r4", lo="SEN-A", qty=-1, sales_invoice_item="si-co"))
d = hd(r1, r2, r3, r4, is_consolidated=1, is_return=1)
kiem("hoá đơn trả gộp: dòng gốc có gói lô → ERPNext dựng từ gói lô gốc (về đúng lô đã bán)",
     tra_tim_goi(r1, "sales_invoice_item") and not r1.batch_no, r1)
kiem("… dòng gốc không gói lô / không tìm được dòng gốc → lô tồn cũ của mã (lô lúc bật lô nếu có), ERPNext dựng từ ô lô",
     r2.batch_no == "TP-SEN-TONCU" and r3.batch_no == "BOTX-TONCU" and not tra_tim_goi(r2, "sales_invoice_item")
     and erpnext_dung_o_lo(r2) and erpnext_dung_o_lo(r3), (r2, r3))
kiem("… lô tồn cũ chưa có thì tạo: KHÔNG hạn (không bị chốt hết hạn / xuất xưởng), ghi rõ nguồn",
     "TP-SEN-TONCU" in LO_CO and DB[("Batch", "TP-SEN-TONCU")]["expiry_date"] is None
     and "D265" in DB[("Batch", "TP-SEN-TONCU")]["description"] and ("Batch", "BOTX-TONCU") not in DB, DB)
kiem("… dòng đã có lô: giữ; không chia, không nhập tạm", r4.batch_no == "SEN-A" and not GOI and not NHAP)

print("\n-- cài đặt D265 --")
import json  # noqa: E402

cd = json.load(open("sx/sx/doctype/sx_settings/sx_settings.json", encoding="utf-8"))
o = next((f for f in cd["fields"] if f["fieldname"] == "pos_khong_lo"), {})
kiem("SX Settings có ô \"Bán POS không cần chọn lô\", mặc định BẬT, ngay sau lô chờ; nói rõ chuyện lô thu hồi",
     o.get("fieldtype") == "Check" and o.get("default") == "1" and "thu hồi" in o.get("description", "")
     and cd["field_order"][cd["field_order"].index("cho_ban_thieu") + 1] == "pos_khong_lo", o)

print("\n-- dây nối --")
ns = {}
exec(open("sx/hooks.py", encoding="utf-8").read(), ns)
de = ns["doc_events"]
kiem("hook before_submit của POS Invoice: chia lô ĐỨNG ĐẦU, rồi mới chốt thu hồi / xuất xưởng (xét đúng các lô sẽ ghi)",
     de["POS Invoice"]["before_submit"] == ["sx.api.pos_lo.chia_lo", "sx.api.thuhoi.kiem_xuat",
                                           "sx.api.xuatxuong.kiem_ban"])
kiem("D265: bỏ lô / cờ đòi lô TRƯỚC khi ERPNext kiểm phiếu POS; hoá đơn gộp cũng chuẩn bị trước lúc lưu",
     de["POS Invoice"]["before_validate"] == "sx.api.pos_lo.bo_lo_pos"
     and de["Sales Invoice"]["before_validate"] == "sx.api.pos_lo.truoc_kiem_gop")
kiem("… phiếu POS gửi xong không báo (thu ngân đang bán)", "sx.api.pos_lo.bao_chia" not in de["POS Invoice"]["on_submit"])
for dt in ("Sales Invoice", "Delivery Note"):
    ev = de[dt]
    kiem(f"{dt}: chia lô sau tạm tắt lô (D198) + chốt thiếu lô (W06), trước chốt thu hồi / xuất xưởng",
         ev["before_submit"][:5] == ["sx.api.lo_cu.tam_tat_lo", "sx.api.banhang.kiem_lo_ban", "sx.api.pos_lo.chia_lo",
                                     "sx.api.thuhoi.kiem_xuat", "sx.api.xuatxuong.kiem_ban"], ev["before_submit"])
    kiem(f"… {dt} gửi xong báo lại: sau các chốt on_submit, trước bật lại lô (D198 đứng cuối)",
         ev["on_submit"] == ["sx.api.thuhoi.kiem_xuat", "sx.api.xuatxuong.kiem_ban", "sx.api.pos_lo.bao_chia",
                             "sx.api.lo_cu.bat_lai_lo"], ev["on_submit"])
    kiem(f"… {dt} huỷ: huỷ phiếu trả nợ / nhập tạm lô chờ (D261) TRƯỚC bật lại lô (D198 đứng cuối)",
         ev["on_cancel"] == ["sx.api.lo_cho.huy_theo", "sx.api.lo_cu.bat_lai_lo"], ev["on_cancel"])

print()
if hong:
    print(f"POSLO-HỎNG ({hong})")
    sys.exit(1)
print("POSLO-OK")
