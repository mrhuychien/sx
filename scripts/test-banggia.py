"""D247 — xuất bảng đơn giá công khoán: Excel + bản in (sx/api/banggia.py, sx/www/banggia.*).

Bảng đơn giá là TIỀN CÔNG cả xưởng: xuất sai bảng (không phải bảng đang áp dụng), in giá tạm 1 đồng như giá thật, lọt
giá của bảng khác, hay mở cho người ngoài quản lý xem đều là chuyện thật. Canh:
  · bảng mặc định = bảng ÁP DỤNG hôm nay (đúng hàm sx.utils.bang_don_gia THẬT); chọn được bảng khác; bảng huỷ / không có
    → báo; chưa có bảng nào → báo;
  · dữ liệu: chỉ dòng của bảng được chọn; xếp nhóm hàng → tên → giá chung trước cách làm, theo bảng chữ cái tiếng Việt
    (đ sau d, ă â sau a, dấu thanh xét sau); STT liền; tên lấy từ Item;
    giá tạm (≤ 1 đồng — D224) = "chưa có giá", không in 1 đ; đếm dòng / mã / dòng chưa có giá; đơn giá làm theo giờ;
  · Excel: mở lại bằng openpyxl — tiêu đề, dòng cột, đơn giá là SỐ định dạng #,##0, dòng giá tạm để trống đơn giá + ghi
    "Chưa có giá", lọc + cố định dòng tiêu đề, khổ A4 vừa ngang, phần làm theo giờ; tải về đúng tên tệp;
  · quyền: quản lý, System Manager, người đọc được SX Bang Don Gia trên Desk → được; còn lại / khách → chặn;
  · trang in: khách → đăng nhập rồi quay lại đúng bảng; không quyền → 403; chia nhóm, "Giá chung", "chưa có giá", thoát
    HTML tên hàng.
Chạy: python3 scripts/test-banggia.py   (verify.sh gọi sẵn)
"""

import importlib.util
import io
import os
import sys
import types
from datetime import date, datetime

import jinja2

os.chdir(os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))


class Loi(Exception):
    pass


class PermErr(Loi):
    pass


class KhongCo(Loi):
    pass


class ChuyenHuong(Exception):
    pass


class D(dict):
    def __getattr__(self, k):
        if k.startswith("__"):
            raise AttributeError(k)
        return self.get(k)

    def __setattr__(self, k, v):
        self[k] = v


HOM_NAY = "2026-12-02"
DB = {}                      # doctype → [D]
VAI = {"u": set()}           # vai của người đang dùng
DOC_QUYEN = {"u": False}     # quyền đọc SX Bang Don Gia trên Desk
NGUOI = {"u": "ql@x"}
CONF = {}


def _khop(r, f):
    for k, v in (f or {}).items():
        x = r.get(k)
        if isinstance(v, tuple):
            op, m = v
            if op == "in" and x not in m:
                return False
            if op == "<=" and not (x is not None and str(x) <= str(m)):
                return False
            if op == "<" and not (x is not None and x < m):
                return False
            if op == "!=" and x == m:
                return False
        elif x != v:
            return False
    return True


def get_all(dt, filters=None, fields=None, order_by=None, limit_page_length=None, pluck=None, **k):
    ds = [r for r in DB.get(dt, []) if _khop(r, filters)]
    if order_by:
        f, *chieu = order_by.split()
        ds = sorted(ds, key=lambda r: str(r.get(f)), reverse=bool(chieu and chieu[0] == "desc"))
    if pluck:
        return [r[pluck] for r in ds]
    return [D({f: r.get(f) for f in fields}) if fields else D(r) for r in ds]


def get_value(dt, ten, fld=None, as_dict=False, order_by=None, **k):
    if dt == "Company":
        return {"HGC": "Công ty Cổ phần Hoàng Giang"}.get(ten)
    ds = get_all(dt, filters=ten if isinstance(ten, dict) else {"name": ten}, order_by=order_by)
    if not ds:
        return None
    r = ds[0]
    if isinstance(fld, (list, tuple)):
        return D({f: r.get(f) for f in fld}) if as_dict else tuple(r.get(f) for f in fld)
    return r.get(fld or "name")


def _throw(m, exc=None, title=None):
    raise (exc or Loi)(str(m))


frappe = types.ModuleType("frappe")
frappe.throw = _throw
frappe.whitelist = lambda *a, **k: (lambda f: f)
frappe.__dict__["_"] = lambda s: s
frappe.PermissionError = PermErr
frappe.DoesNotExistError = KhongCo
frappe.Redirect = ChuyenHuong
frappe.get_roles = lambda u=None: sorted(VAI["u"])
frappe.has_permission = lambda dt, ptype="read", *a, **k: DOC_QUYEN["u"] and dt == "SX Bang Don Gia"
frappe.get_all = get_all
frappe.get_cached_doc = lambda dt, n=None: D(DB["SX Settings"][0]) if dt == "SX Settings" else None
frappe.db = types.SimpleNamespace(get_value=get_value)
frappe.conf = CONF
frappe.defaults = types.SimpleNamespace(get_global_default=lambda k: None)
frappe.local = types.SimpleNamespace(flags=types.SimpleNamespace(redirect_location=None), response=D())
frappe.form_dict = D()


class _Phien:
    user = property(lambda self: NGUOI["u"])


frappe.session = _Phien()
fu = types.ModuleType("frappe.utils")
fu.cint = lambda v: int(float(v or 0))
fu.flt = lambda v, p=None: round(float(v or 0), p) if p is not None else float(v or 0)
fu.getdate = lambda x=None: x if isinstance(x, date) else date.fromisoformat(str(x or HOM_NAY)[:10])
fu.nowdate = lambda: HOM_NAY
fu.now_datetime = lambda: datetime(2026, 12, 2, 9, 30)
frappe.utils = fu
sys.modules["frappe"], sys.modules["frappe.utils"] = frappe, fu
for g in ("sx", "sx.config", "sx.api", "sx.www"):
    m = types.ModuleType(g)
    m.__path__ = []
    sys.modules[g] = m


def nap(ten, tep):
    sp = importlib.util.spec_from_file_location(ten, tep)
    mod = importlib.util.module_from_spec(sp)
    sys.modules[ten] = mod
    sp.loader.exec_module(mod)
    return mod


UT = nap("sx.utils", "sx/utils.py")                  # bang_don_gia / giá tạm / đơn giá giờ THẬT
nap("sx.config.roles", "sx/config/roles.py")
BG = nap("sx.api.banggia", "sx/api/banggia.py")
W = nap("sx.www.banggia", "sx/www/banggia.py")
ENV = jinja2.Environment(loader=jinja2.FileSystemLoader("sx/www"), autoescape=False)

hong = 0


def kiem(ten, dk, ct=""):
    global hong
    if not dk:
        hong += 1
    print(f"  {'ok  ' if dk else 'HỎNG'} {ten}{f' — {ct}' if ct and not dk else ''}")


def loi(fn):
    try:
        fn()
        return None
    except Exception as e:      # noqa: BLE001
        return e


def du_lieu_mau():
    DB.clear()
    DB["SX Settings"] = [D(cong_ty="HGC", don_gia_gio=33000, don_gia_gio_2=None)]
    DB["SX Bang Don Gia"] = [D(name="DG-2026-05-01", hieu_luc_tu="2026-05-01", docstatus=0, ghi_chu="Giá cũ"),
                             D(name="DG-2026-11-01", hieu_luc_tu="2026-11-01", docstatus=0, ghi_chu=""),
                             D(name="DG-2027-01-01", hieu_luc_tu="2027-01-01", docstatus=0, ghi_chu="Giá Tết"),
                             D(name="DG-HUY", hieu_luc_tu="2026-11-15", docstatus=2, ghi_chu="")]
    dong = lambda parent, idx, sp, gia, cl=None, ten=None, gc=None: D(            # noqa: E731
        parent=parent, parenttype="SX Bang Don Gia", idx=idx, san_pham=sp, cach_lam=cl, don_gia=gia,
        ten_san_pham=ten, ghi_chu=gc)
    DB["SX Bang Don Gia Item"] = [
        dong("DG-2026-11-01", 1, "TP-SEN", 1200, "Máy"),
        dong("DG-2026-11-01", 2, "TP-SEN", 1000),                                   # giá chung
        dong("DG-2026-11-01", 3, "TP-DX", 1, "Tay"),                                # giá tạm
        dong("DG-2026-11-01", 4, "TP-<b>", 2500, gc="Hộp <i>thiếc</i>"),
        dong("DG-2026-11-01", 5, "BTP-VO", 800, "Tay"),
        dong("DG-2026-11-01", 6, "TP-LA", 12500, ten="Bánh lạ (không có Item)"),
        dong("DG-2026-05-01", 1, "TP-SEN", 900),
        dong("DG-2027-01-01", 1, "TP-SEN", 1500, gc='=HYPERLINK("http://x","bấm")'),       # chữ "=…" không thành công thức
        dong("DG-HUY", 1, "TP-SEN", 99999),
    ]
    DB["Item"] = [D(name="TP-SEN", item_name="Bánh đậu xanh sen", item_group="Thành phẩm"),
                  D(name="TP-DX", item_name="Bánh đậu xanh", item_group="Thành phẩm"),
                  D(name="TP-<b>", item_name="Bánh <script>x</script>", item_group="Thành phẩm"),
                  D(name="BTP-VO", item_name="Vỏ bánh", item_group="Bán thành phẩm")]


du_lieu_mau()
VAI["u"] = {"SX Quan Ly"}
print("-- chọn bảng --")
d = BG.du_lieu()
kiem("mặc định = bảng ÁP DỤNG hôm nay 02/12/2026 (DG-2026-11-01) — không lấy bảng Tết 2027 chưa tới, không lấy bảng huỷ",
     d["ten"] == "DG-2026-11-01" and d["ap_dung"] and d["hieu_luc"] == "01/11/2026", d["ten"])
d2 = BG.du_lieu("DG-2026-05-01")
kiem("chọn bảng cũ để đối chiếu: đúng dòng của bảng đó, không phải bảng đang áp dụng",
     d2["ten"] == "DG-2026-05-01" and not d2["ap_dung"] and [x["don_gia"] for x in d2["dong"]] == [900.0]
     and d2["ghi_chu"] == "Giá cũ")
kiem("bảng đã huỷ / không có → báo", isinstance(loi(lambda: BG.du_lieu("DG-HUY")), KhongCo)
     and isinstance(loi(lambda: BG.du_lieu("DG-KHONG")), KhongCo))

print("\n-- dữ liệu --")
kiem("xếp: nhóm hàng → tên hàng → giá chung trước cách làm; STT liền 1…6",
     [(x["stt"], x["nhom"], x["ma"], x["cach_lam"]) for x in d["dong"]] == [
         (1, "Bán thành phẩm", "BTP-VO", "Tay"), (2, "Khác", "TP-LA", ""), (3, "Thành phẩm", "TP-<b>", ""),
         (4, "Thành phẩm", "TP-DX", "Tay"), (5, "Thành phẩm", "TP-SEN", ""), (6, "Thành phẩm", "TP-SEN", "Máy")],
     str([(x["stt"], x["ma"], x["cach_lam"]) for x in d["dong"]]))
kiem("… gom theo nhóm (3 nhóm), tên lấy từ Item; mã không có Item → tên trên dòng, nhóm 'Khác'",
     [(g["ten"], len(g["dong"])) for g in d["nhom"]] == [("Bán thành phẩm", 1), ("Khác", 1), ("Thành phẩm", 4)]
     and d["dong"][1]["ten"] == "Bánh lạ (không có Item)" and d["dong"][4]["ten"] == "Bánh đậu xanh sen")
tam = next(x for x in d["dong"] if x["ma"] == "TP-DX")
kiem("giá TẠM 1 đồng = chưa có giá: đơn giá 0, không hiện '1'; đếm 6 dòng / 5 mã / 1 dòng chưa có giá",
     tam["gia_tam"] and tam["don_gia"] == 0 and tam["gia_hien"] == "" and (d["so_dong"], d["so_ma"], d["so_gia_tam"])
     == (6, 5, 1) and next(x for x in d["dong"] if x["ma"] == "TP-LA")["gia_hien"] == "12.500")
kiem("đơn giá làm theo giờ: mức 1 lấy SX Settings (33.000), mức 2 trống → mặc định 30.000; tên công ty từ SX Settings",
     [(g["nhan"], g["gia_hien"]) for g in d["gio"]] == [("Làm theo giờ — mức 1", "33.000"), ("Làm theo giờ — mức 2", "30.000")]
     and d["cong_ty"] == "Công ty Cổ phần Hoàng Giang")

print("\n-- xếp theo chữ cái tiếng Việt --")
DS_VN = ["Kẹo", "Bánh trung thu", "Ăn liền", "Bánh đậu xanh", "Bán thành phẩm", "Bánh dẻo", "Ống quà", "Ô mai", "Bao bì",
         "bánh nướng", "Bạ", "Bá", "Bã", "Bả", "Bà", "Ba", "Bấc", "Bặc", "Bắc"]
xep = sorted(DS_VN, key=BG._khoa_vn)
kiem("bảng chữ Việt: ă â sau a, đ sau d, ô ơ sau o; dấu thanh xét SAU chữ cái (a à ả ã á ạ) — không theo mã Unicode",
     xep == ["Ăn liền", "Ba", "Bà", "Bả", "Bã", "Bá", "Bạ", "Bán thành phẩm", "Bánh dẻo", "Bánh đậu xanh", "bánh nướng",
             "Bánh trung thu", "Bao bì", "Bắc", "Bặc", "Bấc", "Kẹo", "Ô mai", "Ống quà"], str(xep))
DB["SX Bang Don Gia"].append(D(name="DG-VN", hieu_luc_tu="2025-01-01", docstatus=0, ghi_chu=""))
DB["SX Bang Don Gia Item"] += [D(parent="DG-VN", parenttype="SX Bang Don Gia", idx=i, san_pham=ma, cach_lam=cl, don_gia=500,
                                 ten_san_pham=None, ghi_chu=None)
                               for i, (ma, cl) in enumerate([("VN-KEO", None), ("VN-NUONG", "Máy"), ("VN-DX", None),
                                                             ("VN-NUONG", None), ("VN-AN", None)], start=1)]
DB["Item"] += [D(name="VN-KEO", item_name="Kẹo lạc", item_group="Bánh trung thu"),
               D(name="VN-NUONG", item_name="Bánh nướng", item_group="Bánh đậu xanh"),
               D(name="VN-DX", item_name="Bánh đậu xanh", item_group="Bánh đậu xanh"),
               D(name="VN-AN", item_name="Mì ăn liền", item_group="Ăn liền")]
v = BG.du_lieu("DG-VN")
kiem("… áp vào bảng xuất: nhóm Ăn liền → Bánh đậu xanh → Bánh trung thu; trong nhóm 'Bánh đậu xanh' trước 'Bánh nướng'",
     [(x["stt"], x["nhom"], x["ten"], x["cach_lam"]) for x in v["dong"]] == [
         (1, "Ăn liền", "Mì ăn liền", ""), (2, "Bánh đậu xanh", "Bánh đậu xanh", ""),
         (3, "Bánh đậu xanh", "Bánh nướng", ""), (4, "Bánh đậu xanh", "Bánh nướng", "Máy"),
         (5, "Bánh trung thu", "Kẹo lạc", "")] and [g["ten"] for g in v["nhom"]] == ["Ăn liền", "Bánh đậu xanh", "Bánh trung thu"],
     str([(x["stt"], x["nhom"], x["ten"], x["cach_lam"]) for x in v["dong"]]))
DB["SX Bang Don Gia"].pop()
DB["SX Bang Don Gia Item"] = [r for r in DB["SX Bang Don Gia Item"] if r.parent != "DG-VN"]

print("\n-- danh sách bảng (thẻ Quản lý) --")
ds = BG.danh_sach()
kiem("các bảng chưa huỷ, mới trước; đếm dòng + dòng chưa có giá; đánh dấu bảng đang áp dụng",
     [(b["name"], b["so_dong"], b["so_gia_tam"], b["ap_dung"]) for b in ds["bang"]]
     == [("DG-2027-01-01", 1, 0, False), ("DG-2026-11-01", 6, 1, True), ("DG-2026-05-01", 1, 0, False)]
     and ds["ap_dung"] == "DG-2026-11-01", str(ds))

print("\n-- Excel --")
from openpyxl import load_workbook  # noqa: E402

frappe.local.response = D()
BG.xuat_excel()
r = frappe.local.response
wb = load_workbook(io.BytesIO(r.filecontent))
ws = wb.active
kiem("tải về: kiểu download, tên tệp theo bảng", r.type == "download" and r.filename == "Bang-don-gia-khoan-DG-2026-11-01.xlsx")
kiem("tiêu đề: công ty, BẢNG ĐƠN GIÁ CÔNG KHOÁN, bảng + hiệu lực + đang áp dụng + số dòng / mã / chưa có giá",
     ws["A1"].value == "CÔNG TY CỔ PHẦN HOÀNG GIANG" and ws["A2"].value == "BẢNG ĐƠN GIÁ CÔNG KHOÁN"
     and ws["A3"].value == "Bảng DG-2026-11-01 — hiệu lực từ 01/11/2026 (đang áp dụng) · 6 dòng · 5 mã hàng · 1 dòng chưa có giá"
     and ws["A4"].value.startswith("Xuất lúc 02/12/2026 09:30"), str(ws["A3"].value))
dau = 6
kiem("dòng cột", [c.value for c in ws[dau]] == list(BG.COT), str([c.value for c in ws[dau]]))
hang = [[c.value for c in ws[dau + i]] for i in range(1, 7)]
kiem("dòng dữ liệu đúng thứ tự; đơn giá là SỐ định dạng #,##0; giá chung ghi 'Giá chung'",
     hang[0] == [1, "BTP-VO", "Vỏ bánh", "Bán thành phẩm", "Tay", 800, None]
     and hang[4] == [5, "TP-SEN", "Bánh đậu xanh sen", "Thành phẩm", "Giá chung", 1000, None]
     and ws.cell(row=dau + 1, column=6).number_format == "#,##0", str(hang[:2]))
kiem("dòng giá tạm: ô đơn giá TRỐNG + ghi 'Chưa có giá (giá tạm 1 đ)'; ghi chú dòng giữ nguyên",
     hang[3][5] is None and hang[3][6] == "Chưa có giá (giá tạm 1 đ)" and hang[2][6] == "Hộp <i>thiếc</i>", str(hang[3]))
kiem("lọc sẵn đúng vùng bảng, cố định dòng tiêu đề, in A4 vừa ngang, lặp dòng cột mỗi trang",
     ws.auto_filter.ref == f"A{dau}:G{dau + 6}" and ws.freeze_panes == f"A{dau + 1}" and ws.page_setup.fitToWidth == 1
     and str(ws.page_setup.paperSize) == str(ws.PAPERSIZE_A4) and ws.print_title_rows.replace("$", "") == f"{dau}:{dau}",
     f"{ws.auto_filter.ref} {ws.freeze_panes}")
o_gio = {ws.cell(row=i, column=2).value: ws.cell(row=i, column=6).value for i in range(dau + 7, ws.max_row + 1)}
kiem("phần ĐƠN GIÁ LÀM THEO GIỜ: hai mức", "ĐƠN GIÁ LÀM THEO GIỜ" in o_gio and o_gio.get("Làm theo giờ — mức 1") == 33000
     and o_gio.get("Làm theo giờ — mức 2") == 30000, str(o_gio))
frappe.local.response = D()
BG.xuat_excel("DG-2027-01-01")
w2 = load_workbook(io.BytesIO(frappe.local.response.filecontent)).active
kiem("xuất bảng khác: đúng bảng đó (không ghi 'đang áp dụng')", "(đang áp dụng)" not in w2["A3"].value
     and w2.cell(row=dau + 1, column=6).value == 1500 and frappe.local.response.filename.endswith("DG-2027-01-01.xlsx"))
o = w2.cell(row=dau + 1, column=7)
kiem("ghi chú gõ '=…' vào Excel là CHỮ, không thành công thức (chống chèn công thức)",
     o.value == '=HYPERLINK("http://x","bấm")' and o.data_type == "s", f"{o.value!r} {o.data_type}")

print("\n-- quyền --")
for vai, doc, ten, duoc in (({"SX Quan Ly"}, False, "quản lý", True), ({"System Manager"}, False, "System Manager", True),
                            ({"Accounts User"}, True, "đọc được SX Bang Don Gia trên Desk", True),
                            ({"SX Vao Hop"}, False, "QC vào hộp (không quyền Desk)", False),
                            ({"Guest"}, False, "khách", False)):
    VAI["u"], DOC_QUYEN["u"] = vai, doc
    NGUOI["u"] = "Guest" if "Guest" in vai else "x@x"
    e1, e2 = loi(BG.danh_sach), loi(lambda: BG.xuat_excel())
    kiem(f"{ten}: {'được xuất' if duoc else 'bị chặn'}", (e1 is None and e2 is None) if duoc
         else (isinstance(e1, PermErr) and isinstance(e2, PermErr)), f"{e1!r} {e2!r}")

print("\n-- trang in /banggia --")


def trang(user, vai, **q):
    NGUOI["u"], VAI["u"], DOC_QUYEN["u"] = user, vai, False
    frappe.form_dict = D(q)
    frappe.local.flags.redirect_location = None
    ctx = D()
    W.get_context(ctx)
    return ctx, ENV.get_template("banggia.html").render(**ctx)


try:
    trang("Guest", {"Guest"}, ten="DG-2026-05-01")
    kiem("khách → đăng nhập", False)
except ChuyenHuong:
    kiem("khách → /login rồi quay lại ĐÚNG bảng", frappe.local.flags.redirect_location
         == "/login?redirect-to=%2Fbanggia%3Ften%3DDG-2026-05-01", frappe.local.flags.redirect_location)
kiem("không quyền (QC vào hộp) → 403", isinstance(loi(lambda: trang("qc@x", {"SX Vao Hop"})), PermErr))
ctx, h = trang("ql@x", {"SX Quan Ly"})
kiem("bảng áp dụng: tiêu đề, hiệu lực, Đang áp dụng, 3 nhóm, 'Giá chung', 'chưa có giá', nút Tải Excel đúng bảng",
     "BẢNG ĐƠN GIÁ CÔNG KHOÁN" in h and "Hiệu lực từ 01/11/2026" in h and "Đang áp dụng" in h
     and h.count('class="nhom"') == 3 and h.count("Giá chung") >= 2 and "chưa có giá</span>" in h
     and ctx["url_excel"] == "/api/method/sx.api.banggia.xuat_excel?ten=DG-2026-11-01" and "12.500" in h)
dong_tam = h[h.index('data-ma="TP-DX"'):].split("</tr>")[0]
kiem("dòng giá tạm (TP-DX): ô đơn giá ghi 'chưa có giá', không in số 1",
     '<td class="so gia"><span class="chua">chưa có giá</span></td>' in dong_tam and ">1<" not in dong_tam, dong_tam)
kiem("thoát HTML tên hàng / ghi chú / mã (không chạy được mã)", "<script>x</script>" not in h and "&lt;script&gt;" in h
     and "Hộp <i>thiếc</i>" not in h and 'data-ma="TP-&lt;b&gt;"' in h)
ctx, h = trang("ql@x", {"SX Quan Ly"}, ten="DG-2027-01-01")
kiem("chọn bảng khác qua ?ten= → đúng bảng, không ghi Đang áp dụng", ctx["ten"] == "DG-2027-01-01"
     and "Đang áp dụng" not in h and "1.500" in h)

print("\n-- chưa có bảng nào --")
DB["SX Bang Don Gia"] = []
DB["SX Bang Don Gia Item"] = []
frappe.local.sx_nho = {}                 # request mới: sx.utils.nho nhớ tạm theo request
VAI["u"] = {"SX Quan Ly"}
NGUOI["u"] = "ql@x"
e = loi(BG.du_lieu)
kiem("báo rõ: chưa có bảng nào, lập ở Desk; thẻ nhận danh sách rỗng", e is not None and "Chưa có bảng" in str(e)
     and BG.danh_sach() == {"ap_dung": None, "bang": []}, str(e))

print("BANGGIA-OK" if not hong else f"BANGGIA: {hong} HỎNG")
sys.exit(1 if hong else 0)
