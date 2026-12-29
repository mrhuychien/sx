"""Server THỬ cho bài test "iPhone cũ" (scripts/test-maycu.mjs, D268): cả hai trang /sx và /qlsx.

Là scripts/server-qlsx.py (trang /qlsx, API thật, /sx-assets/ qua renderer thật) thêm:
  · GET  /sx                 → render CHÍNH sx/www/sx.html với context của CHÍNH sx/www/sx.py (vai → màn, thẻ là bản thật)
  · import map bị vô hiệu ở cả hai trang (iPhone dưới iOS 16.4 không hiểu nó)
  · POST /api/method/<còn lại> → câu trả lời mẫu trong MAU; không có mẫu thì {}: thẻ nào không vẽ được thì hiện ô lỗi của
                               riêng nó, khung /sx vẫn đứng — bài này soi KHUNG và cách nạp tệp, không soi số liệu.
                               Mẫu nào là hàm thì gọi với tham số của trình duyệt.

Đứng ở bản chép nào thì phục vụ mã của bản chép đó (đường dẫn tính theo chỗ của tệp này) — test-maycu.mjs chép sx/ và
scripts/ ra thư mục tạm rồi sửa mã ngay trong đó để giả một lần cập nhật.

Chạy: python3 -B scripts/server-maycu.py <port>
"""

import importlib.util
import json
import os
import sys
from http.server import ThreadingHTTPServer
from urllib.parse import urlparse

_sp = importlib.util.spec_from_file_location("server_qlsx", os.path.join(os.path.dirname(os.path.abspath(__file__)), "server-qlsx.py"))
Q = importlib.util.module_from_spec(_sp)
_sp.loader.exec_module(Q)
W_SX = Q.F.nap("sx.www.sx", "sx/www/sx.py")
R = Q.G.M["roles"]
NGAY = "2026-12-09"


def _boot(a):
    vai = set(Q.fr.get_roles())
    return {
        "user": Q.fr.session.user, "is_quan_ly": R.is_super(vai), "la_iso": R.is_super(vai),
        "views": R.allowed_views(vai, True), "viewCards": R.view_cards(vai, True), "landing": R.landing_view(vai, True),
        "hom_nay": NGAY, "ngay_xem": a.get("ngay") or NGAY, "la_hom_nay": True, "bang_vao_hop": {"name": "BVH-1", "docstatus": 0, "xem_het": True, "dong": [
            {"nhan_vien": f"NV-{i}", "ten_nhan_vien": f"Người Thử {i}", "san_pham": sp, "cach_lam": "Máy", "so_hop": 120, "don_gia": 800,
             "thanh_tien": 96000} for i in (1, 2) for sp in ("TP-A", "TP-B")],
            "an_ca": [{"nhan_vien": "NV-1", "an_ca": 1, "an_dem": 0, "so_gio": 0, "so_gio_2": 0}]},
        "ngay_sx": {"name": "SXN-1", "ngay": NGAY, "docstatus": 0, "trang_thai": "Đang ghi", "bao_me": [], "bao_can": [],
                    "dong_bo": {"gs": {"cho": 0, "loi": "Lô ĐẬU-1 không đủ tồn"}, "vh": {"cho": 0, "loi": None}}},
    }


def _no(ma, ten, n):
    return [{"name": f"{ma}-{i}", "ngay": f"2026-12-0{i}", "so_luong": 20 + i, "con_lai": 10 + i, "phieu_nhap": f"PN-{i}",
             "batch": f"L{i}", "so_hop": 200, "so_nguoi": 3, "gia": 800} for i in range(1, n + 1)]


def _kiem_ke(_a):
    return {
        "kho": "Kho TP", "loai": "Thành phẩm", "duoc_chot": True, "hom_nay": NGAY, "bay_gio": f"{NGAY}T10:00",
        "phieu": {"name": "KK-1", "bat_dau_luc": f"{NGAY} 09:30", "duoc_huy": True}, "canh_bao": [], "danh_muc": [],
        "cac_kho": [{"kho": "Kho TP", "loai": "Thành phẩm", "nhan": "Thành phẩm"},
                    {"kho": "Kho BTP", "loai": "Bán thành phẩm", "nhan": "Bán thành phẩm"}],
        "gan_day": [{"name": "KK-0", "ngay": "2026-11-30", "trang_thai": "Đã chốt", "so_ma": 40, "tong_so_sach": 1000,
                     "tong_dem": 990, "tong_lech": -10}],
        "hang": [{"item": f"TP-{i}", "ten": f"Bánh số {i}", "dvt": "Hộp", "uoms": [], "so_sach": 10 + i, "chua_hsd": 5,
                  "thu_hoi": 0, "khong_lo": False, "theo_hsd": [{"hsd": "2027-04-01", "so": 5 + i}], "da_dem": i % 2 == 0,
                  "dem": [{"hsd": "2027-04-01", "so": 5 + i, "chi_tiet": None}] if i % 2 == 0 else [],
                  "tong_dem": 5 + i if i % 2 == 0 else 0} for i in range(10)],
    }


def _lich(a):
    chot = a.get("loai") == "chot"
    o = {"so": 12, "gs": 2, "vh": 3} if chot else {"so": 1234, "chot": True}
    return {"ngay": {f"2026-12-0{d}": o for d in range(1, 10)}, "tong": 11106, "don_vi": "hộp"}


def _nguoi_dung(_a):
    return {"co_link": True, "nhan_vien": [], "roles": [{"role": "SX QC", "nhan": "QC"}], "rows": [
        {"user": f"u{i}@x", "ten": f"Người thử {i}", "sdt": f"090000000{i}", "nhan_roles": "QC", "roles": ["SX QC"], "bat": i != 2,
         "luong": i == 1, "link": True, "lan_cuoi": f"{NGAY} 08:00:00", "employee": f"NV-{i}", "bo_phan": "QC"} for i in range(4)]}


def _nhac(_a):
    return {"tong": 2, "ds": [{"loai": "su_co_mo", "muc_do": md, "tieu_de": f"Sự cố đang mở {i}", "chi_tiet": "Máy cán kẹt bột", "route": "#/qc/incidents"}
                              for i, md in enumerate(("cao", "thuong"))]}


def _lo(i, con):
    return {"name": f"XD-{i}", "lo_rang": f"L{i}", "loai_dau": "Đỗ xanh", "dau_kg": 500, "ngay_rang": NGAY, "con_o_xuong": con,
            "chang": [{"chang": c, "nhan": n, "ton": 120, "thieu_item": False}
                      for c, n in (("dau_rang", "Đỗ rang"), ("dau_vo", "Đỗ vỡ"), ("bot_dau", "Bột đậu"))]}


BTP = [{"item": f"BTP-{i}", "ten": f"Bột bánh {i}", "ton": 120.5, "so_me": 3, "am": i == 1} for i in range(2)]
THEO_DOI = {
    "phieu": [{"ngay": f"2026-12-0{d}", "tong_hop_tp": 900 + d * 60, "tong_luong_sp": 4000000} for d in range(1, 8)],
    "phut_dung": 35, "su_co": [{}, {}],
    "san_luong_sku": [{"san_pham": "TP-SEN", "so_hop": 4200}, {"san_pham": "TP-DUA", "so_hop": 1300}],
    "nang_suat_vao_hop": [{"nhan_vien": "NV-1", "ten": "Người thử 1", "so_hop": 900, "tien": 720000}],
    "tron_vs_can": [{"item": "BB-1", "me_tron": 10, "me_can": 12, "canh_bao": True}],
    "ton_btp": [{"item": "BB-1", "ton_kg": -12, "am": True}],
    "doi_chieu_kho": [{"ten": "Bánh đậu xanh sen", "vao_hop": 4200, "nhap_kho": 4000, "lech": -200}],
}
# Mục kiểm của màn một lượt lấy từ sx/qc/muc.py thật: thêm mục, đổi tên mục thì bài này đo luôn mục đó
MUC = Q.F.nap("sx.qc.muc", "sx/qc/muc.py")
HOM_NAY_QC = {
    "muc": MUC.MUC, "buoc": [{"ma": a, "ten": b, "oprp": c, "ghi": d} for a, b, c, d in MUC.BUOC], "nguong": {},
    "buoc_tat_duoc": MUC.BUOC_TAT_DUOC, "nhom_may": {n: {"ten": t[0], "toi_da": t[1], "truong": t[2], "ma": MUC.MA_MAY.get(n, ())}
                                                     for n, t in MUC.NHOM_MAY.items()},
    "ngay": NGAY, "hom_nay": NGAY, "user": "qc1@x", "duoc_ghi": True, "co_san_xuat_bot": True, "bo_sung": [],
    "o_luot": [{"luot": f"Lượt {i}", "nhan": f"Lượt {i}", "gio": "08:00–10:00", "trang_thai": "chua",
                "round": {"name": f"QC-{i}", "docstatus": 1 if i == 1 else 0, "started_at": f"{NGAY} 08:00:00",
                          "finished_at": f"{NGAY} 09:00:00", "so_muc": 20, "da_cham": 12, "so_loi": 1} if i < 3 else None}
               for i in (1, 2, 3)],
}
LUOT = {
    "name": "QC-2", "luot": MUC.TUAN, "ngay": NGAY, "docstatus": 0, "duoc_ghi": True, "duoc_chot": True, "started_at": f"{NGAY} 08:00:00",
    "ap_dung": [m["f"] for m in MUC.muc_ap_dung(MUC.TUAN, 1)], "gia_tri": {"a1_ve_sinh": "Đạt", "a2_cong_nhan": "Không đạt"}, "so_may": {"rang": 2},
    "su_co": [], "se_thanh_su_co": [{"mo_ta": "Công nhân chưa đội mũ", "muc_do": "Cao"}], "canh_bao": ["Nhiệt máy rang M2 gần mức thấp nhất"],
    "vat_kinh": {"so": "BM.PRP.05", "ds": [{"vat": f"V-{i}", "ma": f"K0{i}", "ten": "Đèn phòng rang", "ket_qua": "", "ghi_chu": ""} for i in (1, 2)]},
    "truoc_do": {"ngay": "2026-12-08", "luot": "Cuối chiều", "may": [{"may": f"M{i}", "nhiet": 250, "vong": 6.5} for i in (1, 2, 3)]},
}
SU_CO = {
    "loai": MUC.LOAI_SU_CO, "nguon_tay": MUC.NGUON_TAY, "quyet_dinh_sp": MUC.QUYET_DINH_SP, "cong_doan": MUC.CONG_DOAN, "duoc_dong": True,
    "danh_sach": [{"name": "SC-0001", "ngay": NGAY, "mo_ta": "Bánh vỡ góc", "loai": "oPRP", "muc_do": "Cao", "trang_thai": "Mở", "qua_han": 1,
                   "nguon": "Khiếu nại", "ds_lo": [{"batch": "LO-1", "item": "TP-A", "ten": "Bánh đậu xanh dừa", "hsd": "2027-04-05", "nhan": "HSD 05/04/2027"}]}],
}
KHAC_PHUC = {
    "nguon": ["Sự cố", "Khiếu nại", "Đánh giá nội bộ", "Đánh giá bên ngoài", "Xem xét của lãnh đạo", "Thẩm tra", "Khác"],
    "dem": {"Mở": 1, "Chờ kiểm tra": 0, "Đóng": 0, "qua_han": 1}, "duoc_kiem": True, "hom_nay": NGAY, "user": "ql@x",
    "ds": [{"name": "SKP-00001", "ngay": NGAY, "nguon": "Thẩm tra", "trang_thai": "Mở", "mo_ta": "Đèn kho vỡ", "han": "2026-12-01", "qua_han": True}],
}
TIEP_NHAN = {
    "thang": NGAY[:7], "so_ngay": 14, "duoc_ghi": True,
    "ds": [{"doctype": "Purchase Receipt", "name": f"PN-{i}", "ncc": f"Nhà cung cấp {i}", "loai_ncc": "Nguyên liệu thực phẩm", "ngay": NGAY, "so_dong": 2,
            "da_kl": i, "xe_can": i == 2, "xe_kl": "Đạt", "nguoi_kiem": "qc1@x", "xong": i == 2} for i in (1, 2)],
}
XUAT_BC = {
    "tu": "2026-10-01", "den": NGAY, "hom_nay": NGAY, "kieu": ["Excel", "PDF"], "toi_da_thang": 24, "user": "ql@x", "nhom": [
        {"ten": t, "bm": [{"ma": f"BM.0{i}.0{j}", "ten": "Vòng kiểm hằng ngày", "ky": "mỗi tháng một tờ"} for j in (1, 2)]}
        for i, t in enumerate(("Sản phẩm", "Điều kiện nhà xưởng (PRP)"))],
    "ds": [{"name": "SXBC-1", "kieu": "Excel", "tu": "2026-11-01", "den": "2026-11-30", "trang_thai": "Xong", "so_bieu_mau": 2, "so_to": 2,
            "kich_thuoc": 6764, "xong_luc": f"{NGAY} 10:00:00", "creation": f"{NGAY} 09:59:00", "co_tep": True, "nguoi": "ql@x", "ket_qua": []}],
}
ATTP = {
    "ngay": NGAY, "tu": "2026-11-10", "den": NGAY, "so_ngay": 30, "dem": {"do": 1, "vang": 2, "xanh": 9},
    "linh_vuc": [{"ten": f"Lĩnh vực {i}", "bieu_mau": "BM.09.01", "den": den, "route": "#/qc/incidents", "so": 3, "nhan_so": "việc treo",
                  "dong": ["Tháng này 12 lượt"], "nhac": [{"muc_do": "cao", "tieu_de": "Quá hạn 2 ngày", "chi_tiet": "x"}]}
                 for i, den in enumerate(("do", "vang", "xanh", "xanh"))],
}

MAU = {
    "sx.api.portal.get_boot": _boot,
    "sx.api.portal.danh_muc": lambda a: {
        "phan": json.loads(a.get("phan") or "[]"),
        "nhan_vien": [{"name": f"NV-{i}", "employee_name": f"Người Thử {i}"} for i in range(1, 5)],
        "items_tp": [{"name": f"TP-{x}", "item_name": f"Bánh {x}", "item_group": "Thành phẩm"} for x in ("A", "B", "C")],
        **{k: [{"name": f"{k}-{i}", "item_name": f"Bột số {i}", "co_me_chuan_kg": 25} for i in range(3)]
           for k in ("items_nau", "items_bot_banh", "items_bot_dau")}},
    "sx.api.ton_kho.danh_sach": {"dong": [
        {"item": "TP-SEN", "ten": "Bánh đậu xanh sen", "kho": "Kho TP", "dvt": "Hộp", "ton_so": 0, "no": 40, "ton_that": -40,
         "no_tu": "2026-12-01", "chung_tu": "HĐ-7 (40)"},
        {"item": "TP-DUA", "ten": "Bánh dừa", "kho": "Cửa hàng 1", "dvt": "Hộp", "ton_so": 1234, "no": 0, "ton_that": 1234,
         "no_tu": None, "chung_tu": ""}]},
    "sx.api.khotp.phieu_dang_mo": {"nhap": None, "kho_tp": "Kho TP", "danh_muc": [{"item": "TP-A", "ten": "Bánh A", "dvt": "Hộp"}],
                                   "cho_nhan": [{"item": "TP-A", "ten": "Bánh A", "dvt": "Hộp", "con_lai": 120, "so_cham": 120,
                                                 "uoms": []}]},
    "sx.api.khotp.ds_phieu_nhap": {"ds": [{"name": f"PD-{i}", "ngay": NGAY, "tong_dem": 100 + i, "tong_lech": -i,
                                           "nguoi_duyet": "thukho"} for i in range(10)],
                                   "tong": 23, "trang": 1, "so_trang": 3, "moi_trang": 10},
    "sx.api.khotp.so_no_bom": {"tong_dong": 3, "duoc_xu_ly": True, "ngay_no_lau": 7, "nhom": [
        {"item": "TP-A", "ten": "Bánh A", "so_luong": 41, "dvt": "Hộp", "co_bom": True, "bom": "BOM-A", "lau": True,
         "gia_0": False, "so_ngay": 8, "dong": _no("A", "Bánh A", 3)}]},
    "sx.api.khotp.so_no_vao_hop": {"tong_dong": 2, "duoc_bo_qua": True, "duoc_ghi_kc": True, "nhom": [
        {"item": "TP-A", "ten": "Bánh A", "con_lai": 29.5, "so_hop": 30, "so_ngay": 5, "cach_lam": [], "gia_chung": 1000,
         "dong": _no("V", "Bánh A", 2)}]},
    "sx.api.nogia.so_no_gia": {"tong_dong": 2, "ngay_no_lau": 7, "nhom": [
        {"san_pham": "TP-A", "ten": "Bánh A", "cach_lam": "Máy", "so_hop": 500, "co_gia": True, "so_co_gia": 2, "tien": 400000,
         "bang": ["BG-10"], "lau": True, "so_ngay": 8, "dong": _no("G", "Bánh A", 2)}]},
    "sx.api.lohsd.danh_sach": {"con_ton": 2, "het_hang": 3, "rows": [
        {"batch": f"LO-{i}", "ten": f"Bánh số {i}", "nsx": "2026-08-01", "co_nsx": True, "ton": 12, "dvt": "Hộp",
         "goi_y": "2027-02-01"} for i in range(2)]},
    "sx.api.kiemke.tong_quan": _kiem_ke,
    "sx.api.lich.thang": _lich,
    "sx.api.qc.nhac": _nhac,
    "sx.api.qc.get_today": HOM_NAY_QC,
    "sx.api.qc.chi_tiet_round": LUOT,
    "sx.api.qc.list_incidents": SU_CO,
    "sx.api.qc_khacphuc.tong_quan": KHAC_PHUC,
    "sx.api.qc_tiepnhan.ds_tiep_nhan": TIEP_NHAN,
    "sx.api.qc_xuatbc.tong_quan": XUAT_BC,
    "sx.api.qc_attp.tong_quan": ATTP,
    "sx.api.nguoidung.danh_sach": _nguoi_dung,
    "sx.api.luong.thang": {
        "tong": {"thuc_nhan": 41000000, "luong_san_pham": 39000000, "da_duyet": 1, "so_nguoi": 2, "no_gia": 1},
        "danh_sach": [{"name": f"PL-{i}", "ten_nhan_vien": f"Người thử {i}", "da_duyet": i == 1, "no_gia": i == 2, "ngay_cong": 26,
                       "luong_san_pham": 19500000, "luong_thuc_nhan": 20500000} for i in (1, 2)]},
    "sx.api.banggia.danh_sach": {"ap_dung": "BG-10", "bang": [{"name": "BG-10", "ngay_ap_dung": "2026-10-01", "so_dong": 12}]},
    "sx.api.portal.dashboard": THEO_DOI,
    "sx.api.tang1.luu_do_lo": lambda a: {"lo": [_lo(1, 240), _lo(2, 0)]},
    "sx.api.portal.luu_do_btp": {"nhanh": [
        {"ten": "Đậu xanh", "tp": {"tong": 0, "items": []}, "chang": [
            {"nhan": "Bột đậu", "tong": 241, "dung_chung": True, "items": BTP}, {"nhan": "Bột bánh", "tong": 0, "items": []}]}]},
    "sx.api.lo_cho.danh_sach": {"bat": True, "da_tra": [], "no": [
        {"item": "TP-SEN", "ten": "Bánh đậu xanh sen", "kho": "Kho TP", "con": 40, "co": co, "dvt": "Hộp", "so_ngay": 3,
         "chung_tu": [{"loai": "Sales Invoice", "ten": "HĐ-7", "khach": "Khách thử", "luc": f"{NGAY} 08:00:00", "con": 40}]}
        for co in (55, 0)]},
    "sx.api.huy_lui.danh_sach": {"cho_khoa": [{"hoa_don": "HĐ-8", "loai": "Sales Invoice", "khach": "Khách thử", "luc": f"{NGAY} 08:00:00",
                                              "kiem_ke": ["KK-0"], "hd_moi": [["HĐ-9", 1]], "loi": None}]},
}


# Phần CSS nền của Frappe (website.bundle.css) mà khung hai trang dựa vào
NEN = "<style>*, ::before, ::after { box-sizing: border-box; } body { margin: 0; }</style>"


class H(Q.H):
    def _tra(self, ma, than, loai="application/json", dau=None):
        # iPhone dưới iOS 16.4 không hiểu import map: trang nào còn dùng thì ở đây coi như không có
        if loai == "text/html" and isinstance(than, str):
            than = than.replace('type="importmap"', 'type="khong-hieu"').replace("<head>", "<head>" + NEN, 1)
        return super()._tra(ma, than, loai, dau)

    def do_GET(self):
        if urlparse(self.path).path != "/sx":
            return super().do_GET()
        with Q.KHOA:
            self._vao()
            ctx = Q.F.Doc()
            W_SX.get_context(ctx)
            html = Q.ENV.get_template("sx.html").render(**ctx)
        return self._tra(200, html, "text/html")

    def do_POST(self):
        m = urlparse(self.path).path.removeprefix("/api/method/")
        if not self.path.startswith("/api/method/") or m.startswith("sx.api.qlsx."):
            return super().do_POST()
        a = self._than()
        with Q.KHOA:
            self._vao()
            ra = MAU.get(m, {})
            ra = ra(a) if callable(ra) else ra
        return self._tra(200, Q._json({"message": ra}))


if __name__ == "__main__":
    s = ThreadingHTTPServer(("127.0.0.1", int(sys.argv[1]) if len(sys.argv) > 1 else 0), H)
    s.daemon_threads = True
    print(f"server-maycu: http://127.0.0.1:{s.server_address[1]}", flush=True)
    s.serve_forever()
