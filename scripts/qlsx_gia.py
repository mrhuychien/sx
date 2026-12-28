"""Site GIẢ cho portal /qlsx (D254): frappe giả (scripts/fakefrappe.py) + dữ liệu mẫu + module THẬT của app.

Dùng chung cho hai bài test — để số mà test Python chốt cũng là số trình duyệt nhìn thấy:
    scripts/test-qlsx.py     gọi thẳng sx.api.qlsx
    scripts/server-qlsx.py   bọc sau HTTP cho scripts/test-qlsx.mjs (Chromium thật)

`dung()` nạp frappe giả + module (gọi MỘT lần); `nap_du_lieu()` xoá sạch rồi nạp lại dữ liệu mẫu (gọi bao nhiêu lần
cũng được). Hôm nay = thứ Tư 09/12/2026.

Thứ KHÔNG thật ở đây (và bài test không chốt được):
  · `sx.api.khotp.tran_con_lai` là bản GIẢ: tính "chấm trong khoảng − nhận từ đầu khoảng trở đi" (như hàm thật) trên
    hai bảng CHAM_HOP / DA_NHAN — KHÔNG có mốc tính nợ, hàng Tết… Luật thật kiểm ở test của màn Nhập kho.
    Ở đây chỉ chốt: /qlsx hỏi ĐÚNG hàm đó, đúng khoảng ngày, và bày đúng kết quả.
  · `frappe.db.sql` (đếm dòng nợ đơn giá của phiếu lương) trả bảng NO_GIA.
"""

import os
import sys
import types
from datetime import date, datetime

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import asset_gia  # noqa: E402
import fakefrappe as F  # noqa: E402

HOM_NAY = date(2026, 12, 9)
CHAM_HOP = []         # bản giả của khotp.tran_con_lai — đã chấm vào hộp: (ngày, mã, số)
DA_NHAN = []          # … thủ kho đã nhận: (ngày, mã, số)
CHUA_NHAP = {}        # công tắc của bản giả: {"__no": 1} = hàm nổ
GOI_TRAN = []         # các lượt hỏi tran_con_lai: (từ, đến)
NO_GIA = {}           # phiếu lương → số dòng nợ giá
CONF = {}             # frappe.conf (site_config)
KHONG_CO_BANG = set() # DocType coi như CHƯA có bảng trên site (vd site không cài app ns)
KHONG_CO_COT = set()  # (DocType, cột) coi như CHƯA có trên site
NGUOI_DUNG = {        # tài khoản → (họ tên, các vai)
    "qlsx@x": ("Vũ Quản Lý Xưởng", ["Production Manager"]),
    "ql@x": ("Chủ Xưởng", ["SX Quan Ly"]),
    "admin@x": ("Quản Trị", ["System Manager"]),
    "qc1@x": ("Lê Thị QC", ["SX Vao Hop"]),
    "kho@x": ("Trần Thủ Kho", ["SX Thu Kho"]),                # D255: thủ kho theo vai của app
    "khosite@x": ("Phạm Kho Site", ["Thủ kho"]),              # … theo vai tự tạo trên site
    "khohs@x": ("Đỗ Kho Hồ Sơ", ["Employee"]),                # … theo HỒ SƠ vai trò "Thủ kho" (HO_SO)
    "khohscu@x": ("Hồ Kho Ô Cũ", []),                         # … theo ô cũ role_profile_name, gõ "THỦ  KHO"
    "khonl@x": ("Mai Kho Nguyên Liệu", ["Warehouse"]),        # hồ sơ "Thủ kho nguyên liệu" — KHÔNG phải thủ kho
    "iso@x": ("Trưởng Ban ISO", ["ISO Manager"]),
    "khach@x": ("Người Ngoài", []),
}
HO_SO = {"khohs@x": ["Bán hàng", "Thủ kho"], "khonl@x": ["Thủ kho nguyên liệu"]}   # bảng con User Role Profile
HO_SO_CU = {"khohscu@x": "THỦ  KHO", "khach@x": "Bán hàng"}                         # ô cũ User.role_profile_name
XSS = 'Bánh <img src=x onerror="window.__xss=1"> lạ'
M = {}                # module đã nạp: roles, luong, qlsx


def dung():
    """Cài frappe giả + nạp module thật. Trả module sx.api.qlsx."""
    if M:
        return M["qlsx"]
    fr = F.cai()
    fr.conf = CONF
    fr.log_error = lambda *a, **k: None
    fr.db.table_exists = lambda dt: dt not in F.DON and dt not in KHONG_CO_BANG
    fr.db.has_column = lambda dt, c: (dt, c) not in KHONG_CO_COT
    fr.get_traceback = lambda *a, **k: ""
    fr.db.sql = lambda q, a=None, **k: [(t, NO_GIA[t]) for t in a[0] if NO_GIA.get(t)]
    fr.utils.get_fullname = lambda u=None: NGUOI_DUNG.get(u, (u,))[0]
    fr.sessions = types.SimpleNamespace(get_csrf_token=lambda: "csrf-thu")
    fr.local = types.SimpleNamespace(flags=types.SimpleNamespace())
    fr.Redirect = type("Redirect", (Exception,), {})
    cfg = types.ModuleType("sx.config")
    cfg.__path__ = []
    sys.modules["sx.config"] = cfg
    kho = types.ModuleType("sx.api.khotp")

    def tran_con_lai(tu, den, tru_phieu=None):
        tu, den = F.getdate(tu), F.getdate(den)
        GOI_TRAN.append((str(tu), str(den)))
        if CHUA_NHAP.get("__no"):
            raise RuntimeError("khotp nổ")
        ra = {}
        for d, ma, q in CHAM_HOP:
            if tu <= d <= den:
                ra[ma] = ra.get(ma, 0) + q
        for d, ma, q in DA_NHAN:                      # như hàm thật: nhận từ `tu` trở đi, KHÔNG chặn ở `den`
            if d >= tu and ma in ra:
                ra[ma] -= q
        return ra

    kho.tran_con_lai = tran_con_lai
    sys.modules["sx.api.khotp"] = kho
    asset_gia.cai()                                  # sx/www/qlsx.py lấy asset_base ở đây (D268)
    M["roles"] = F.nap("sx.config.roles", "sx/config/roles.py")
    M["luong"] = F.nap("sx.api.luong", "sx/api/luong.py")
    M["qlsx"] = F.nap("sx.api.qlsx", "sx/api/qlsx.py")
    return M["qlsx"]


def vao(u):
    """Đổi người đang đăng nhập (theo NGUOI_DUNG)."""
    F.vai(*NGUOI_DUNG[u][1], u=u)


def _them(dt, name, **kw):
    F.bang(dt)[name] = dict(kw, name=name, doctype=dt)
    return name


def _hop(bang, i, **kw):
    """Một dòng sản phẩm của bảng ghi hộp."""
    goc = dict(parent=bang, parenttype="SX Bang Vao Hop", parentfield="items", idx=i, nhan_vien=None,
               ten_nhan_vien=None, cong_nhat=0, khoan_chung=0, san_pham="TP-SEN", ten_san_pham="Bánh đậu xanh sen",
               cach_lam="Máy", so_hop=0, don_gia=0, thanh_tien=0, nguoi_ghi="qc1@x")
    goc.update(kw)
    _them("SX Bang Vao Hop Item", f"{bang}-i{i}", **goc)


def _an(bang, i, **kw):
    goc = dict(parent=bang, parenttype="SX Bang Vao Hop", parentfield="an_ca", idx=i, an_ca=0, an_dem=0, so_gio=0,
               so_gio_2=0, tien_gio=0)
    goc.update(kw)
    _them("SX Bang Vao Hop An Ca", f"{bang}-a{i}", **goc)


def _nhap(name, ngay, ds, dong, **kw):
    goc = dict(ngay=ngay, docstatus=ds, tong_dem=sum(r[2] for r in dong), tong_lech=sum(r[2] - r[1] for r in dong),
               nguoi_lap="qc1@x", nguoi_duyet="kho@x" if ds == 1 else None,
               duyet_luc=datetime(ngay.year, ngay.month, ngay.day, 16, 30) if ds == 1 else None, nguon="", ghi_chu="")
    goc.update(kw)
    _them("SX Phieu Nhap TP", name, **goc)
    for i, (item, lap, dem, hsd) in enumerate(dong, 1):
        _them("SX Phieu Nhap TP Item", f"{name}-{i}", parent=name, parenttype="SX Phieu Nhap TP", parentfield="items",
              idx=i, item=item, ten=TEN_HANG[item], dvt="Hộp", so_lap=lap, so_dem=dem, lech=dem - lap, hsd=hsd)


TEN_HANG = {"TP-SEN": "Bánh đậu xanh sen", "TP-TT": "Bánh trung thu", "TP-XSS": XSS}
AN, BINH, CUC, THONG = "HR-EMP-00001", "HR-EMP-00002", "HR-EMP-00003", "HR-EMP-00078"


def nap_du_lieu():
    """Xoá sạch rồi nạp dữ liệu mẫu. Con số chốt trong test-qlsx.py đều đọc ra được từ hàm này."""
    F.DB.clear()
    CONF.clear()
    KHONG_CO_BANG.clear()
    KHONG_CO_COT.clear()
    NO_GIA.clear()
    GOI_TRAN.clear()
    CHUA_NHAP.clear()
    CHAM_HOP.clear()
    DA_NHAN.clear()
    F.dat_ngay(HOM_NAY)
    for u, (ten, _vai) in NGUOI_DUNG.items():
        _them("User", u, full_name=ten, role_profile_name=HO_SO_CU.get(u))
    for u, ds in HO_SO.items():
        for i, hs in enumerate(ds, 1):
            _them("User Role Profile", f"{u}-hs{i}", parent=u, parenttype="User", parentfield="role_profiles", idx=i,
                  role_profile=hs)
    for ma, ten in TEN_HANG.items():
        _them("Item", ma, item_name=ten)

    # ── Ghi hộp ────────────────────────────────────────────────────────────────────────────────────────────────
    def ngay_sx(name, d, ds=0, **kw):
        _them("SX Ngay San Xuat", name, ngay=d, docstatus=ds, can_dong_bo_vh=0, loi_dong_bo_vh=None, **kw)

    def bang(name, ngay_sx_ten, ds=0):
        _them("SX Bang Vao Hop", name, ngay_sx=ngay_sx_ten, docstatus=ds)

    ngay_sx("N-1128", date(2026, 11, 28))
    ngay_sx("N-1205", date(2026, 12, 5))                       # có bảng nhưng CHƯA chấm gì → ô lịch phải trống
    ngay_sx("N-1207", date(2026, 12, 7))                       # đã vào phiếu lương (tt 2)
    ngay_sx("N-1208", date(2026, 12, 8))
    F.bang("SX Ngay San Xuat")["N-1208"]["loi_dong_bo_vh"] = "Thiếu đơn giá TP-TT (Tay)"      # tt 3
    ngay_sx("N-1209", date(2026, 12, 9))
    F.bang("SX Ngay San Xuat")["N-1209"]["can_dong_bo_vh"] = 1                                # tt 1
    ngay_sx("N-HUY", date(2026, 12, 6), ds=2)                  # ngày sản xuất ĐÃ HUỶ
    for b, n in [("B-1128", "N-1128"), ("B-1205", "N-1205"), ("B-1207", "N-1207"), ("B-1208", "N-1208"),
                 ("B-1209", "N-1209"), ("B-NHUY", "N-HUY")]:
        bang(b, n)
    bang("B-HUY", "N-1209", ds=2)                              # bảng ĐÃ HUỶ của hôm nay

    _hop("B-1128", 1, nhan_vien=AN, ten_nhan_vien="Nguyễn Thị An", so_hop=40, don_gia=1200, thanh_tien=48000)
    _hop("B-1207", 1, nhan_vien=AN, ten_nhan_vien="Nguyễn Thị An", so_hop=60, don_gia=1200, thanh_tien=72000)
    _hop("B-1208", 1, nhan_vien=AN, ten_nhan_vien="Nguyễn Thị An", so_hop=80, don_gia=1200, thanh_tien=96000)
    _hop("B-1208", 2, nhan_vien=BINH, ten_nhan_vien="Trần Văn Bình", san_pham="TP-XSS", ten_san_pham=XSS, cach_lam="",
         so_hop=5, don_gia=1000, thanh_tien=5000)
    # Hôm nay 09/12: An 2 dòng (một dòng chưa có giá), Bình 1 dòng + giờ, Cúc chỉ làm giờ, Thông CÔNG NHẬT (hộp có, tiền
    # khoán không), một dòng ★ khoán chung.
    _hop("B-1209", 1, nhan_vien=AN, ten_nhan_vien="Nguyễn Thị An", so_hop=100, don_gia=1200, thanh_tien=120000)
    _hop("B-1209", 2, nhan_vien=AN, ten_nhan_vien="Nguyễn Thị An", san_pham="TP-TT", ten_san_pham="Bánh trung thu",
         cach_lam="Tay", so_hop=20, don_gia=0, thanh_tien=0)
    _hop("B-1209", 3, nhan_vien=BINH, ten_nhan_vien="Trần Văn Bình", so_hop=50, don_gia=1200, thanh_tien=60000)
    _hop("B-1209", 4, nhan_vien=THONG, ten_nhan_vien="Đào Quang Thông", cong_nhat=1, so_hop=30)
    _hop("B-1209", 5, khoan_chung=1, san_pham="TP-TT", ten_san_pham="Bánh trung thu", cach_lam="Máy", so_hop=10,
         don_gia=2000, thanh_tien=20000, nguoi_ghi="ql@x")
    _an("B-1209", 1, nhan_vien=AN, ten_nhan_vien="Nguyễn Thị An", an_ca=1)
    _an("B-1209", 2, nhan_vien=BINH, ten_nhan_vien="Trần Văn Bình", an_ca=1, an_dem=1, so_gio=2.5, so_gio_2=1,
        tien_gio=112500)
    _an("B-1209", 3, nhan_vien=CUC, ten_nhan_vien="Lý Thị Cúc", so_gio=2, tien_gio=66000)
    # Thứ KHÔNG được lọt vào số: bảng đã huỷ, bảng của ngày sản xuất đã huỷ
    _hop("B-HUY", 1, nhan_vien=AN, ten_nhan_vien="Nguyễn Thị An", so_hop=9999, don_gia=1200, thanh_tien=11998800)
    _hop("B-NHUY", 1, nhan_vien=AN, ten_nhan_vien="Nguyễn Thị An", so_hop=7777, don_gia=1200, thanh_tien=9332400)

    # ── Nhập kho ───────────────────────────────────────────────────────────────────────────────────────────────
    _nhap("NK-1", date(2026, 12, 7), 1, [("TP-SEN", 60, 60, date(2027, 3, 7))])
    _nhap("NK-2", date(2026, 12, 8), 1, [("TP-SEN", 80, 78, date(2027, 3, 8))], ghi_chu="Móp 2 hộp")
    _nhap("NK-3", date(2026, 12, 9), 0, [("TP-SEN", 150, 150, None)])                          # nháp hôm nay
    _nhap("NK-4", date(2026, 11, 20), 0, [("TP-TT", 40, 40, date(2027, 2, 20))], nguon="Tết")   # nháp CŨ tháng trước
    _nhap("NK-5", date(2026, 12, 8), 2, [("TP-SEN", 999, 999, None)])                          # đã huỷ
    _nhap("NK-6", date(2026, 12, 9), 1, [("TP-TT", 20, 20, date(2027, 3, 9)), ("TP-XSS", 5, 5, None)])
    _nhap("NK-7", date(2026, 11, 28), 1, [("TP-SEN", 40, 40, None)])                           # tháng trước, đã duyệt
    # Vào hộp chưa nhập kho (bản giả khotp). Tháng này 01/12–09/12: SEN 150−100 = 50, LA 12, TT 0, XSS −3 → 2 mã 62 sp.
    # 30 ngày 10/11–09/12: SEN 32+150−100 = 82, LA 12 → 94. Tháng trước 01/11–30/11: SEN 32−100 < 0 → không mã nào
    # (hàng chấm 20/11 đã được nhận ngày 06/12). Tháng 10: LA 7.
    CHAM_HOP.extend([(date(2026, 10, 15), "TP-LA", 7), (date(2026, 11, 20), "TP-SEN", 32),
                     (date(2026, 12, 3), "TP-TT", 30), (date(2026, 12, 5), "TP-SEN", 150),
                     (date(2026, 12, 6), "TP-XSS", 5), (date(2026, 12, 8), "TP-LA", 12)])
    DA_NHAN.extend([(date(2026, 12, 4), "TP-TT", 30), (date(2026, 12, 6), "TP-SEN", 100),
                    (date(2026, 12, 7), "TP-XSS", 8)])

    # ── Phiếu lương công khoán (SX Phieu Luong) ───────────────────────────────────────────────────────────────
    D = F.Doc

    def pl(name, nv, ten, ds, thang=12, **kw):
        goc = dict(employee=nv, ten_nhan_vien=ten, thang=thang, nam=2026, docstatus=ds,
                   trang_thai="Đã duyệt" if ds == 1 else "Nháp", ngay_cong=0, ngay_san_xuat=26, luong_san_pham=0,
                   tien_an=0, chuyen_can=0, ho_tro_ngay_cong=0, thuong_tham_nien=0, ho_tro=0, tien_phat=0, bao_hiem=0,
                   tong_tien=0, tong_khau_tru=0, luong_thuc_nhan=0, chi_tiet=[], dong=[], phat=[], ghi_chu="")
        goc.update(kw)
        _them("SX Phieu Luong", name, **goc)

    pl("PL-AN", AN, "Nguyễn Thị An", 0, ngay_cong=3, luong_san_pham=288000, tien_an=20000, tong_tien=308000,
       tien_phat=8000, tong_khau_tru=8000, luong_thuc_nhan=300000,
       chi_tiet=[D(ngay=date(2026, 12, 7), san_pham="TP-SEN", ten_san_pham="Bánh đậu xanh sen", cach_lam="Máy",
                   so_luong=60, don_gia=1200, thanh_tien=72000),
                 D(ngay=date(2026, 12, 9), san_pham="TP-SEN", ten_san_pham="Bánh đậu xanh sen", cach_lam="Máy",
                   so_luong=100, don_gia=1200, thanh_tien=120000),
                 D(ngay=date(2026, 12, 9), san_pham="TP-TT", ten_san_pham="Bánh trung thu", cach_lam="Tay",
                   so_luong=20, don_gia=0, thanh_tien=0)],
       dong=[D(ngay=date(2026, 12, 7), thu="Thứ 2", an_ca=0, an_dem=0, tien_an=0, luong_sp=72000, he_so=1,
               thu_nhap_ngay=72000),
             D(ngay=date(2026, 12, 9), thu="Thứ 4", an_ca=1, an_dem=0, tien_an=20000, luong_sp=120000, he_so=1,
               thu_nhap_ngay=140000)],
       phat=[D(ly_do="Hộp móp", thanh_tien=8000)], ghi_chu="Tạm tính tới 09/12")
    pl("PL-BINH", BINH, "Trần Văn Bình", 1, ngay_cong=2, luong_san_pham=177500, tien_an=30000, tong_tien=207500,
       bao_hiem=7500, tong_khau_tru=7500, luong_thuc_nhan=200000,
       chi_tiet=[D(ngay=date(2026, 12, 9), san_pham="TP-SEN", ten_san_pham="Bánh đậu xanh sen", cach_lam="Máy",
                   so_luong=50, don_gia=1200, thanh_tien=60000),
                 D(ngay=date(2026, 12, 9), theo_gio=1, so_gio=2.5, san_pham=None, ten_san_pham="Làm theo giờ",
                   cach_lam=None, so_luong=0, don_gia=33000, thanh_tien=82500)],
       dong=[D(ngay=date(2026, 12, 9), thu="Thứ 4", an_ca=1, an_dem=1, tien_an=30000, luong_sp=142500, he_so=1,
               thu_nhap_ngay=172500)])
    pl("PL-XSS", "HR-EMP-00009", XSS, 0, luong_thuc_nhan=1000, tong_tien=1000)
    pl("PL-HUY", CUC, "Lý Thị Cúc", 2, luong_thuc_nhan=9999999, tong_tien=9999999)        # đã huỷ
    pl("PL-T11", AN, "Nguyễn Thị An", 1, thang=11, luong_thuc_nhan=5000000, tong_tien=5000000)
    NO_GIA["PL-AN"] = 1

    # ── Phiếu lương công nhật (SalaryDay — app ns) ────────────────────────────────────────────────────────────
    def sd(name, nv, ten, bo_phan, ds, thang=12, **kw):
        goc = dict(employee=nv, employee_name=ten, department=bo_phan, month=thang, year=2026, docstatus=ds,
                   ngaysanxuat=26, congngay=0, lamthem=0, luongngaycong=0, luonglamthem=0, anca=0, chuyencan=0,
                   hotrongaycong=0, hotro=0, thuongkhac=0, thuongthamnien=0, tongtien=0, baohiem=0, tienphat=0,
                   tongkhautru=0, luongthucnhan=0)
        goc.update(kw)
        _them("SalaryDay", name, **goc)

    sd("SD-THONG", THONG, "Đào Quang Thông", "Sản xuất - HGC", 0, congngay=8, lamthem=6.5, luongngaycong=2400000,
       luonglamthem=300000, anca=160000, tongtien=2860000, tienphat=50000, tongkhautru=50000, luongthucnhan=2810000)
    sd("SD-EM", "HR-EMP-00080", "Hoàng Văn Em", "Sản xuất - HGC", 1, congngay=7, luongngaycong=2100000,
       chuyencan=300000, tongtien=2400000, baohiem=210000, tongkhautru=210000, luongthucnhan=2190000)
    sd("SD-EM2", "HR-EMP-00080", "Hoàng Văn Em", "Sản xuất - HGC", 0, luongthucnhan=1, tongtien=1)   # TRÙNG phiếu
    sd("SD-KHO", "HR-EMP-00081", "Kho Không Bộ Phận", None, 1, congngay=5, tongtien=1500000, luongthucnhan=1500000)
    sd("SD-VP", "HR-EMP-00090", "Phạm Kế Toán", "Văn phòng - HGC", 1, congngay=9, tongtien=9000000,
       luongthucnhan=9000000)                                                                # ẨN: văn phòng
    sd("SD-VP2", "HR-EMP-00091", "Đỗ Hành Chính", "KHỐI VĂN PHÒNG", 0, tongtien=8000000, luongthucnhan=8000000)
    sd("SD-HUY", "HR-EMP-00082", "Phiếu Huỷ", "Sản xuất - HGC", 2, tongtien=7777777, luongthucnhan=7777777)
    sd("SD-T11", THONG, "Đào Quang Thông", "Sản xuất - HGC", 1, thang=11, tongtien=3000000, luongthucnhan=3000000)
    for i, (d, cong, them) in enumerate([(date(2026, 12, 1), 1, 0), (date(2026, 12, 2), 1, 2.5),
                                         (date(2026, 12, 3), 0, 0), (date(2026, 12, 6), 0.5, 4)], 1):
        _them("SalaryDayDetail", f"SD-THONG-d{i}", parent="SD-THONG", parenttype="SalaryDay", idx=i, ngaycc=d,
              congngay=cong, themgio=them)
    _them("SalaryPhat", "SD-THONG-p1", parent="SD-THONG", parenttype="SalaryDay", idx=1, ngay="05/12",
          loiphat="Đi muộn", soluong=2, giatien=25000, thanhtienphat=50000)
    _them("SalaryDayDetail", "SD-VP-d1", parent="SD-VP", parenttype="SalaryDay", idx=1, ngaycc=date(2026, 12, 1),
          congngay=1, themgio=0)

    # ── Sổ nợ ─────────────────────────────────────────────────────────────────────────────────────────────────
    _them("SX No Vao Hop", "NVH-1", trang_thai="Chờ chấm")
    _them("SX No Vao Hop", "NVH-2", trang_thai="Chờ chấm")
    _them("SX No Vao Hop", "NVH-3", trang_thai="Đã chấm")
    _them("SX No Don Gia", "NDG-1", trang_thai="Chờ giá")
    _them("SX No Don Gia", "NDG-2", trang_thai="Đã có giá")
