"""D272 — không cho gửi chứng từ có ngày giờ ghi sổ ở tương lai.

Hỏng im lặng: một đơn tương lai lọt vào là mọi đơn sau lấy cùng lô bị chặn; hoặc chặn nhầm phiếu bình thường — nháp cũ, phiếu
không đặt tay giờ — là kho đứng. Nạp sx/api/gio_ghi_so.py và sx/hooks.py THẬT.
Chạy: python3 scripts/test-gioghiso.py   (verify.sh gọi sẵn)
"""

import importlib.util
import os
import sys
import types
from datetime import date, datetime, time, timedelta

os.chdir(os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
hong = 0


def kiem(ten, dk, ct=""):
    global hong
    hong += not dk
    print(f"  {'ok  ' if dk else 'HỎNG'} {ten}{(' — ' + str(ct)) if ct and not dk else ''}")


class _dict(dict):
    __getattr__ = dict.get


class Loi(Exception):
    pass


def throw(m, title=None):
    raise Loi(m)


NAY = datetime(2026, 12, 30, 19, 36, 0)
frappe = types.ModuleType("frappe")
frappe._, frappe.throw, frappe.flags = (lambda s: s), throw, _dict()
fu = types.ModuleType("frappe.utils")
fu.cint = lambda v: int(float(v or 0))
# frappe.utils.get_datetime thật: fromisoformat, không được thì dateutil — giờ một chữ số ("9:05:00", timedelta từ CSDL) vẫn đọc được
fu.get_datetime = lambda s: datetime.strptime(s, "%Y-%m-%d %H:%M:%S.%f" if "." in s else "%Y-%m-%d %H:%M:%S")
fu.now_datetime = lambda: NAY
frappe.utils = fu
sys.modules.update({"frappe": frappe, "frappe.utils": fu})
sp = importlib.util.spec_from_file_location("gio_ghi_so", "sx/api/gio_ghi_so.py")
G = importlib.util.module_from_spec(sp)
sp.loader.exec_module(G)


def gui(ngay="2026-12-30", gio="19:58:09", **k):
    d = _dict(dict(doctype="Stock Entry", docstatus=1, set_posting_time=1, posting_date=ngay, posting_time=gio, flags=_dict()), **k)
    try:
        G.chan(d)
    except Loi as e:
        return str(e)


e = gui()
kiem("ca thật: bây giờ 19:36, phiếu đặt giờ 19:58:09 → không gửi được", e)
kiem("… lời báo có giờ phiếu, giờ hiện tại, cách sửa", e and all(x in e for x in (
    "30/12/2026 19:58:09", "30/12/2026 19:36:00", "Edit Posting Date and Time")), e)
kiem("ngày mai (kể cả 0 giờ, hay trống giờ) → chặn", gui("2026-12-31", "00:00:00") and gui("2026-12-31", None))
kiem("ghi lùi, hay đúng lúc này → gửi được", not gui("2026-12-29", "23:00:00") and not gui(gio="19:36:00") and not gui(gio=None))
kiem("lệch dưới một phút (đồng hồ máy lập phiếu) → gửi được; quá một phút → chặn", not gui(gio="19:37:00") and gui(gio="19:37:01"))
kiem("kiểu ngày giờ lấy từ CSDL (date + timedelta / time, có phần lẻ giây) đọc đúng",
     gui(date(2026, 12, 30), timedelta(hours=19, minutes=58, seconds=9)) and gui(date(2026, 12, 30), time(19, 58, 9, 5000))
     and not gui(date(2026, 12, 30), timedelta(hours=9, minutes=5)) and not gui(gio="19:35:59.123456"))
kiem("không tick đặt giờ: ERPNext lấy giờ lúc gửi → không chặn dù ô giờ đang là tương lai", not gui(set_posting_time=0))
kiem("lưu nháp: không chặn", not gui(docstatus=0))
frappe.flags.in_import = True
kiem("nhập từ tệp: ERPNext giữ nguyên giờ dù không tick → vẫn chặn", gui(set_posting_time=0))
frappe.flags.in_import = False
kiem("khôi phục phiếu: cũng vậy", gui(set_posting_time=0, flags=_dict(from_restore=1)))
kiem("phiếu không có ngày ghi sổ: bỏ qua", not gui(None, None))

HK = {}
exec(compile(open("sx/hooks.py", encoding="utf-8").read(), "hooks", "exec"), HK)
for dt in ("Sales Invoice", "Delivery Note", "POS Invoice", "Stock Entry", "Purchase Receipt", "Purchase Invoice",
           "Stock Reconciliation"):
    h = HK["doc_events"][dt].get("before_validate")
    kiem(f"hook {dt}: chạy ĐẦU TIÊN lúc gửi", (h if isinstance(h, str) else (h or [None])[0]) == "sx.api.gio_ghi_so.chan", h)

print("GIOGHISO-OK" if not hong else f"GIOGHISO: {hong} HỎNG")
sys.exit(1 if hong else 0)
