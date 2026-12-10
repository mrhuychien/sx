"""D254 — portal /qlsx (sx/api/qlsx.py, sx/www/qlsx.py): màn CHỈ ĐỌC của quản lý sản xuất — ghi hộp, nhập kho, lương.

Vì sao phải có bài này: đây là màn người ta ĐỌC SỐ rồi ra quyết định, và là màn mở LƯƠNG của người khác. Hỏng ở đây
không nổ — nó chỉ bày một con số sai một cách đàng hoàng:
  · bảng đã huỷ / phiếu đã huỷ lọt vào tổng; hộp công nhật bị tính tiền khoán; giờ làm bị bỏ quên;
  · phiếu nhập còn nháp bị đếm là "đã vào kho"; phiếu nháp cũ tháng trước biến mất khỏi "chờ duyệt";
  · lương văn phòng lộ ra cho xưởng — ở danh sách, hoặc tệ hơn: gõ đúng tên phiếu là mở được;
  · ai đó không phải quản lý gọi thẳng method là lấy được bảng lương;
  · site không có app ns thì cả màn nổ.

Chạy trên frappe giả + dữ liệu mẫu của scripts/qlsx_gia.py (cùng bộ mà Chromium nhìn — test-qlsx.mjs). Mọi con số chốt
ở đây cộng tay được từ qlsx_gia.nap_du_lieu().
Chạy: python3 scripts/test-qlsx.py   (verify.sh gọi sẵn)
"""

import ast
import json
import os
import sys
import unicodedata

os.chdir(os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
sys.path.insert(0, "scripts")
import fakefrappe as F  # noqa: E402
import qlsx_gia as G  # noqa: E402

Q = G.dung()
R = G.M["roles"]
kiem = F.kiem
fr = sys.modules["frappe"]


def moi(u="qlsx@x"):
    G.nap_du_lieu()
    G.vao(u)


def bat(f):
    """→ (kết quả, lỗi) — lỗi là exception thật để hỏi được loại."""
    try:
        return f(), None
    except Exception as e:  # noqa: BLE001
        return None, e


def theo(ds, khoa="name"):
    return {x[khoa]: x for x in ds}


# ═══════════════════════════════════════════════════════════════════════════════════════════════════════════════
print("-- quyền: ai vào được /qlsx --")
moi()
NGUON = open("sx/api/qlsx.py", encoding="utf-8").read()
CAY = ast.parse(NGUON)
PUBLIC = {n.name for n in CAY.body if isinstance(n, ast.FunctionDef)
          and any("whitelist" in ast.dump(d) for d in n.decorator_list)}
kiem("module có đúng 7 method mở ra ngoài", PUBLIC == {
    "tong_quan", "ghi_hop_thang", "ghi_hop_ngay", "nhap_kho_thang", "nhap_kho_ngay", "luong_thang", "luong_phieu"},
     str(sorted(PUBLIC)))
GOI = {
    "tong_quan": lambda: Q.tong_quan(), "ghi_hop_thang": lambda: Q.ghi_hop_thang(2026, 12),
    "ghi_hop_ngay": lambda: Q.ghi_hop_ngay("2026-12-09"), "nhap_kho_thang": lambda: Q.nhap_kho_thang(2026, 12),
    "nhap_kho_ngay": lambda: Q.nhap_kho_ngay("2026-12-09"), "luong_thang": lambda: Q.luong_thang(2026, 12, "nhat"),
    "luong_phieu": lambda: Q.luong_phieu("nhat", "SD-THONG"),
}
kiem("bảng gọi thử phủ hết method", set(GOI) == PUBLIC)
kiem("VAI_QLSX = Production Manager + thủ kho (vai app, vai site) + vai quản trị của app",
     R.VAI_QLSX == {"Production Manager", "SX Thu Kho", "Thủ kho", "SX Quan Ly", "System Manager", "Administrator"},
     str(sorted(R.VAI_QLSX)))
kiem("hồ sơ vai trò được vào: đúng một — Thủ kho", tuple(R.HO_SO_QLSX) == ("Thủ kho",), str(R.HO_SO_QLSX))
# Ma trận: MỌI vai app biết tới × MỌI method. Lỗi phải là PermissionError (Frappe trả 403), không phải lỗi nào khác.
cac_vai = sorted(set(R.ROLE_VIEWS) | set(R.VAI_MAC_DINH) | {"System Manager", "Administrator", "Employee", "Guest",
                                                             "Thủ kho", "Thu kho", "Stock User"})
sai = []
for v in cac_vai:
    F.vai(v, u="ai@x")
    duoc = v in R.VAI_QLSX
    if Q.duoc_vao() != duoc:
        sai.append(f"duoc_vao({v}) = {Q.duoc_vao()}")
    for ten, f in GOI.items():
        _r, loi = bat(f)
        if duoc and loi:
            sai.append(f"{v} bị chặn {ten}: {loi}")
        if not duoc and not isinstance(loi, fr.PermissionError):
            sai.append(f"{v} GỌI ĐƯỢC {ten} ({loi!r})")
kiem(f"ma trận {len(cac_vai)} vai × {len(GOI)} method: đúng VAI_QLSX gọi được, còn lại PermissionError", not sai,
     "; ".join(sai[:6]))
kiem("ma trận có cả hai phía (không xanh vì rỗng)",
     len([v for v in cac_vai if v in R.VAI_QLSX]) == 6 and len(cac_vai) >= 18, str(len(cac_vai)))
F.vai(u="khach@x")
kiem("người không có vai nào: bị chặn cả 7", all(isinstance(bat(f)[1], fr.PermissionError) for f in GOI.values()))
F.vai("SX Vao Hop", "Warehouse", "SX QC", u="nhieu@x")
kiem("nhiều vai nhưng không vai nào thuộc VAI_QLSX: vẫn chặn", isinstance(bat(GOI["luong_thang"])[1], fr.PermissionError))
F.vai("SX Vao Hop", "Production Manager", u="kiem@x")
kiem("kiêm QC + Production Manager: vào được", bat(GOI["luong_thang"])[1] is None)

# ── D255: thủ kho xem được /qlsx — theo vai của app, vai tự tạo trên site, hoặc HỒ SƠ vai trò (Role Profile) "Thủ kho"
def goi_het(u):
    G.vao(u)
    return [bat(f)[1] for f in GOI.values()]


for u, cach in (("kho@x", "vai app SX Thu Kho"), ("khosite@x", "vai site Thủ kho"),
                ("khohs@x", "hồ sơ vai trò Thủ kho (có 2 hồ sơ)"), ("khohscu@x", 'ô cũ role_profile_name "THỦ  KHO"')):
    loi = goi_het(u)
    kiem(f"thủ kho theo {cach}: gọi được cả 7 method", loi == [None] * 7, repr(loi))
kiem("hồ sơ đọc từ bảng con User Role Profile + ô cũ", (Q.ho_so_cua("khohs@x"), Q.ho_so_cua("khohscu@x"),
     Q.ho_so_cua("kho@x")) == (["Bán hàng", "Thủ kho"], ["THỦ  KHO"], []), repr(Q.ho_so_cua("khohs@x")))
kiem('hồ sơ "Thủ kho nguyên liệu" KHÔNG phải "Thủ kho" (phải trùng cả tên): chặn cả 7',
     all(isinstance(e, fr.PermissionError) for e in goi_het("khonl@x")))
kiem('hồ sơ khác ("Bán hàng" ở ô cũ): chặn', all(isinstance(e, fr.PermissionError) for e in goi_het("khach@x")))
G.vao("qc1@x")
kiem("duoc_vao hỏi hồ sơ của ĐÚNG người được hỏi, không phải người khác",
     Q.duoc_vao() is False and Q.duoc_vao({"Employee"}, "khohs@x") is True and Q.duoc_vao({"Employee"}, "khonl@x") is False)
hs = {k: dict(v) for k, v in F.bang("User Role Profile").items()}
del F.bang("User Role Profile")["khohs@x-hs2"]
kiem("rút hồ sơ Thủ kho khỏi người đó: hết vào (đúng là nhờ hồ sơ mà vào)",
     all(isinstance(e, fr.PermissionError) for e in goi_het("khohs@x")))
F.bang("User Role Profile").update(hs)
G.KHONG_CO_BANG.add("User Role Profile")
kiem("site không có bảng User Role Profile: người theo hồ sơ bị chặn bằng PermissionError (không nổ), ô cũ vẫn vào",
     all(isinstance(e, fr.PermissionError) for e in goi_het("khohs@x")) and goi_het("khohscu@x") == [None] * 7)
G.KHONG_CO_BANG.clear()
G.KHONG_CO_COT.add(("User", "role_profile_name"))
kiem("site không có ô cũ role_profile_name: không nổ — bảng con vẫn dùng được, người ô cũ bị chặn",
     goi_het("khohs@x") == [None] * 7 and all(isinstance(e, fr.PermissionError) for e in goi_het("khohscu@x")))
G.KHONG_CO_COT.clear()
_goc_hs = Q.ho_so_cua


def _khong_duoc_hoi(u):
    raise AssertionError("đã hỏi bảng hồ sơ")


Q.ho_so_cua = _khong_duoc_hoi
kiem("người đã có vai thì KHÔNG hỏi bảng hồ sơ (hỏi vai trước)", goi_het("qlsx@x") == [None] * 7 and goi_het("kho@x") == [None] * 7)
Q.ho_so_cua = _goc_hs
G.vao("kho@x")
kiem("thủ kho cũng chịu luật ẩn lương văn phòng: gọi thẳng phiếu văn phòng → như không tồn tại",
     isinstance(bat(lambda: Q.luong_phieu("nhat", "SD-VP"))[1], fr.DoesNotExistError)
     and "SD-VP" not in [x["name"] for x in Q.luong_thang(2026, 12, "nhat")["danh_sach"]])
# Chốt quyền phải đứng TRƯỚC mọi việc khác: tham số hỏng cũng không được lộ "method này có tồn tại / đọc tới đâu"
F.vai("SX Vao Hop", u="qc1@x")
kiem("chưa qua cổng thì tham số sai cũng chỉ thấy PermissionError", all(isinstance(bat(f)[1], fr.PermissionError) for f in [
    lambda: Q.ghi_hop_thang("x", 99), lambda: Q.luong_thang(2026, 12, "bay"), lambda: Q.luong_phieu("la", "x"),
    lambda: Q.ghi_hop_ngay("khong-phai-ngay"), lambda: Q.luong_phieu("khoan", "PL-AN")]))
for n in CAY.body:
    if isinstance(n, ast.FunctionDef) and n.name in PUBLIC:
        than = [x for x in n.body if not (isinstance(x, ast.Expr) and isinstance(x.value, ast.Constant))]
        dau = than[0]
        kiem(f"{n.name}: dòng đầu là _guard_qlsx()", isinstance(dau, ast.Expr) and isinstance(dau.value, ast.Call)
             and getattr(dau.value.func, "id", "") == "_guard_qlsx")

print("-- chỉ đọc: module không có lời ghi nào --")
CAM = {"insert", "save", "submit", "cancel", "set_value", "db_set", "delete_doc", "delete", "new_doc", "get_doc",
       "sql", "commit", "db_insert", "db_update", "rename_doc", "enqueue", "sendmail"}
dung_cam = sorted({n.attr for n in ast.walk(CAY) if isinstance(n, ast.Attribute) and n.attr in CAM})
kiem("sx/api/qlsx.py không gọi insert / save / set_value / get_doc / sql …", not dung_cam, str(dung_cam))
moi()
truoc = json.dumps(F.DB, sort_keys=True, default=str, ensure_ascii=False)
for f in GOI.values():
    f()
Q.luong_phieu("khoan", "PL-AN")
Q.luong_thang(2026, 12, "khoan")
kiem("gọi hết 7 method: dữ liệu không đổi một ký tự",
     json.dumps(F.DB, sort_keys=True, default=str, ensure_ascii=False) == truoc)

# ═══════════════════════════════════════════════════════════════════════════════════════════════════════════════
print("-- ghi hộp: tháng --")
moi()
t = Q.ghi_hop_thang(2026, 12)
kiem("lịch: đúng 3 ngày có số (07, 08, 09)", sorted(t["ngay"]) == ["2026-12-07", "2026-12-08", "2026-12-09"],
     str(sorted(t["ngay"])))
kiem("ngày có bảng mà chưa chấm gì (05/12): KHÔNG có ô", "2026-12-05" not in t["ngay"])
kiem("ngày sản xuất đã huỷ (06/12, 7.777 hộp): không lọt", "2026-12-06" not in t["ngay"])
n9 = t["ngay"]["2026-12-09"]
kiem("09/12: 210 hộp (bảng đã huỷ 9.999 hộp không lọt)", n9["so_hop"] == 210, str(n9))
kiem("09/12: tiền = sản phẩm 200.000 + giờ 178.500", n9["tien"] == 378500, str(n9["tien"]))
kiem("09/12: 3 người khoán (An, Bình, Cúc làm giờ) — công nhật và ★ khoán chung không đếm", n9["so_nguoi"] == 3)
kiem("09/12: 5,5 giờ (hai mức giờ cộng lại)", n9["gio"] == 5.5)
kiem("trạng thái đồng bộ: 07 đã vào lương (2) · 08 LỖI (3) · 09 đang chờ (1)",
     [t["ngay"][k]["tt"] for k in sorted(t["ngay"])] == [2, 3, 1], str([t["ngay"][k]["tt"] for k in sorted(t["ngay"])]))
T = t["tong"]
kiem("tổng tháng: 355 hộp = khoán 325 + công nhật 30", (T["so_hop"], T["khoan"], T["cong_nhat"]) == (355, 325, 30), str(T))
kiem("tổng tháng: tiền sản phẩm 373.000, tiền giờ 178.500, cộng 551.500",
     (T["tien_sp"], T["tien_gio"], T["tien"]) == (373000, 178500, 551500), str(T))
kiem("tổng tháng = cộng các ô lịch (hộp và tiền)", T["so_hop"] == sum(x["so_hop"] for x in t["ngay"].values())
     and T["tien"] == sum(x["tien"] for x in t["ngay"].values()))
kiem("3 ngày có ghi; ngày lỗi đồng bộ = [08/12]", T["so_ngay"] == 3 and T["loi_dong_bo"] == ["2026-12-08"], str(T))
ng = t["nguoi"]
kiem("theo người: tiền nhiều trước, ★ khoán chung cuối",
     [p["ten"] for p in ng] == ["Nguyễn Thị An", "Trần Văn Bình", "Lý Thị Cúc", "★ Công khoán chung"],
     str([p["ten"] for p in ng]))
kiem("An: 260 hộp, 288.000 đ, 3 ngày", (ng[0]["so_hop"], ng[0]["tien"], ng[0]["so_ngay"]) == (260, 288000, 3), str(ng[0]))
kiem("Bình: 55 hộp, SP 65.000 + giờ 112.500 = 177.500, 3,5 giờ, 2 ngày, ăn ca 1 ăn đêm 1",
     (ng[1]["so_hop"], ng[1]["tien_sp"], ng[1]["tien_gio"], ng[1]["tien"], ng[1]["gio"], ng[1]["so_ngay"],
      ng[1]["an_ca"], ng[1]["an_dem"]) == (55, 65000, 112500, 177500, 3.5, 2, 1, 1), str(ng[1]))
kiem("Cúc chỉ làm giờ: 0 hộp, 66.000 đ, 2 giờ, 1 ngày", (ng[2]["so_hop"], ng[2]["tien"], ng[2]["gio"], ng[2]["so_ngay"])
     == (0, 66000, 2, 1), str(ng[2]))
kiem("★ khoán chung: không gắn nhân viên, 10 hộp 20.000 đ", ng[3]["employee"] is None and ng[3]["khoan_chung"]
     and (ng[3]["so_hop"], ng[3]["tien"]) == (10, 20000))
kiem("người công nhật (Thông) KHÔNG có trong danh sách tiền khoán", all("Thông" not in p["ten"] for p in ng))
kiem("tiền theo người cộng lại = tổng tháng", sum(p["tien"] for p in ng) == T["tien"])
kiem("công nhật đứng riêng: Thông 30 hộp, không có ô tiền",
     [(p["ten"], p["so_hop"]) for p in t["cong_nhat"]] == [("Đào Quang Thông", 30)]
     and not ({"tien", "tien_sp"} & set(t["cong_nhat"][0])), str(t["cong_nhat"]))
ma = theo(t["ma"], "item")
kiem("theo mã: nhiều hộp trước", [x["item"] for x in t["ma"]] == ["TP-SEN", "TP-TT", "TP-XSS"])
kiem("TP-SEN: 320 hộp = khoán 290 + công nhật 30; tiền 348.000 (hộp công nhật không ra tiền)",
     (ma["TP-SEN"]["so_hop"], ma["TP-SEN"]["khoan"], ma["TP-SEN"]["cong_nhat"], ma["TP-SEN"]["tien"])
     == (320, 290, 30, 348000), str(ma["TP-SEN"]))
kiem("hộp theo mã cộng lại = tổng tháng", sum(x["so_hop"] for x in t["ma"]) == T["so_hop"])
t11 = Q.ghi_hop_thang(2026, 11)
kiem("tháng 11: chỉ 28/11, 40 hộp 48.000 đ — không lẫn tháng 12",
     list(t11["ngay"]) == ["2026-11-28"] and (t11["tong"]["so_hop"], t11["tong"]["tien"]) == (40, 48000), str(t11["tong"]))
kiem("tháng không có gì: rỗng, không nổ", Q.ghi_hop_thang(2025, 1)["tong"]["so_hop"] == 0
     and Q.ghi_hop_thang(2025, 1)["nguoi"] == [])
kiem("tham số gửi dạng chuỗi (như trình duyệt gửi) vẫn chạy", Q.ghi_hop_thang("2026", "12")["tong"]["so_hop"] == 355)
for nam, thang in [(2026, 13), (2026, 0), (1999, 5), (2101, 1)]:
    _r, loi = bat(lambda: Q.ghi_hop_thang(nam, thang))
    kiem(f"tháng {thang}/{nam} không hợp lệ → từ chối", loi is not None and "không hợp lệ" in str(loi), str(loi))

print("-- ghi hộp: một ngày --")
n = Q.ghi_hop_ngay("2026-12-09")
kiem("một ngày khớp ô lịch (hộp, tiền, người)", (n["tong"]["so_hop"], n["tong"]["tien"], n["tong"]["so_nguoi"])
     == (n9["so_hop"], n9["tien"], n9["so_nguoi"]))
kiem("có bảng, đang chờ đồng bộ, không lỗi", n["co_bang"] and n["tt"] == 1 and n["loi"] is None)
kiem("1 dòng khoán chưa có giá (dòng công nhật 0 đồng KHÔNG tính là nợ giá)", n["chua_gia"] == 1, str(n["chua_gia"]))
kiem("QC ghi hiện bằng HỌ TÊN, không phải địa chỉ đăng nhập", n["qc"] == ["Chủ Xưởng", "Lê Thị QC"], str(n["qc"]))
an = next(p for p in n["nguoi"] if p["ten"] == "Nguyễn Thị An")
kiem("An: 2 dòng — sen Máy 100 × 1.200 = 120.000; trung thu Tay 20 × chưa có giá",
     [(r["ten"], r["cach_lam"], r["so_hop"], r["don_gia"], r["thanh_tien"], r["chua_gia"]) for r in an["dong"]]
     == [("Bánh đậu xanh sen", "Máy", 100, 1200, 120000, False), ("Bánh trung thu", "Tay", 20, 0, 0, True)],
     str(an["dong"]))
binh = next(p for p in n["nguoi"] if p["ten"] == "Trần Văn Bình")
kiem("Bình: 1 dòng sản phẩm + 3,5 giờ 112.500 đ", len(binh["dong"]) == 1 and (binh["gio"], binh["tien_gio"]) == (3.5, 112500))
kiem("công nhật của ngày: Thông — sen (Máy) 30 hộp", n["cong_nhat"] == [{
    "employee": G.THONG, "ten": "Đào Quang Thông", "so_hop": 30,
    "dong": [{"ten": "Bánh đậu xanh sen", "cach_lam": "Máy", "so_hop": 30}]}], str(n["cong_nhat"]))
n8 = Q.ghi_hop_ngay("2026-12-08")
kiem("08/12: LỖI đồng bộ kèm nguyên văn lỗi", n8["tt"] == 3 and n8["loi"] == "Thiếu đơn giá TP-TT (Tay)", str(n8["loi"]))
n5 = Q.ghi_hop_ngay("2026-12-05")
kiem("05/12: có bảng nhưng 0 hộp", n5["co_bang"] and n5["tong"]["so_hop"] == 0 and n5["nguoi"] == [])
n6 = Q.ghi_hop_ngay("2026-12-06")
kiem("06/12 (ngày đã huỷ): coi như không có bảng", not n6["co_bang"] and n6["tong"]["so_hop"] == 0)
kiem("ngày chưa tới: rỗng, không nổ", not Q.ghi_hop_ngay("2026-12-25")["co_bang"])
kiem("không gửi ngày → hôm nay", Q.ghi_hop_ngay()["ngay"] == "2026-12-09")
kiem("ngày vớ vẩn → từ chối", "không hợp lệ" in str(bat(lambda: Q.ghi_hop_ngay("32/13"))[1]))

# ═══════════════════════════════════════════════════════════════════════════════════════════════════════════════
print("-- nhập kho: tháng --")
moi()
k = Q.nhap_kho_thang(2026, 12)
kiem("lịch: 07 → 60, 08 → 78, 09 → 25 (chỉ số ĐÃ DUYỆT)",
     {d: x["so_dem"] for d, x in k["ngay"].items()} == {"2026-12-07": 60, "2026-12-08": 78, "2026-12-09": 25},
     str(k["ngay"]))
kiem("09/12: phiếu nháp 150 KHÔNG cộng vào số đã nhập, nhưng được đánh dấu 1 phiếu nháp",
     k["ngay"]["2026-12-09"] == {"so_dem": 25, "so_phieu": 1, "nhap": 1}, str(k["ngay"]["2026-12-09"]))
kiem("08/12: phiếu đã huỷ 999 không lọt", k["ngay"]["2026-12-08"] == {"so_dem": 78, "so_phieu": 1, "nhap": 0})
kiem("tổng tháng: 163 đã nhập, 3 phiếu duyệt, 3 ngày, 1 nháp",
     k["tong"] == {"so_dem": 163, "so_phieu": 3, "so_ngay": 3, "nhap": 1}, str(k["tong"]))
km = theo(k["ma"], "item")
kiem("theo mã: SEN 138 (2 phiếu) · TT 20 · XSS 5", [(x["item"], x["so_dem"], x["so_phieu"]) for x in k["ma"]]
     == [("TP-SEN", 138, 2), ("TP-TT", 20, 1), ("TP-XSS", 5, 1)], str(k["ma"]))
kiem("theo mã cộng lại = tổng tháng", sum(x["so_dem"] for x in k["ma"]) == k["tong"]["so_dem"])
kiem("số đếm (78), không phải số lập (80)", km["TP-SEN"]["so_dem"] == 60 + 78)
cho = k["cho_duyet"]
kiem("chờ duyệt: CẢ phiếu nháp cũ tháng trước (NK-4, 20/11) — cũ đứng trước",
     [(p["name"], p["ngay"], p["tong_dem"]) for p in cho] == [("NK-4", "2026-11-20", 40), ("NK-3", "2026-12-09", 150)],
     str(cho))
kiem("chờ duyệt: người lập bằng họ tên, nguồn Tết ghi rõ", cho[0]["nguoi_lap"] == "Lê Thị QC" and cho[0]["nguon"] == "Tết")
kiem("xem tháng khác vẫn thấy đủ phiếu chờ duyệt (việc kẹt không theo tháng đang xem)",
     [p["name"] for p in Q.nhap_kho_thang(2026, 3)["cho_duyet"]] == ["NK-4", "NK-3"])
c = k["chua_nhap"]
kiem("chưa nhập kho: hỏi đúng khotp.tran_con_lai; không nói khoảng = THÁNG NÀY (01/12 → hôm nay 09/12)",
     G.GOI_TRAN[-1] == ("2026-12-01", "2026-12-09") and (c["tu_ngay"], c["den_ngay"]) == ("2026-12-01", "2026-12-09"),
     str(G.GOI_TRAN[-1]))
kiem("chưa nhập kho: chỉ mã còn DƯƠNG (0 và âm bỏ), nhiều trước",
     [(x["item"], x["con"]) for x in c["dong"]] == [("TP-SEN", 50), ("TP-LA", 12)], str(c["dong"]))
kiem("chưa nhập kho: 2 mã, 62 sp; mã không có trong Item hiện bằng mã",
     (c["so_ma"], c["tong"]) == (2, 62) and c["dong"][1]["ten"] == "TP-LA" and c["dong"][0]["ten"] == "Bánh đậu xanh sen")


# D256: xem theo khoảng thời gian
def chua(tu=None, den=None, nam=2026, thang=12):
    c_ = Q.nhap_kho_thang(nam, thang, tu, den)["chua_nhap"]
    return (c_["tu_ngay"], c_["den_ngay"], c_["so_ma"], c_["tong"], [(x["item"], x["con"]) for x in c_["dong"]])


kiem("khoảng 30 ngày (10/11 → 09/12): 2 mã 94 sp — hỏi khotp đúng hai ngày đó",
     chua("2026-11-10", "2026-12-09") == ("2026-11-10", "2026-12-09", 2, 94, [("TP-SEN", 82), ("TP-LA", 12)])
     and G.GOI_TRAN[-1] == ("2026-11-10", "2026-12-09"), str(chua("2026-11-10", "2026-12-09")))
kiem("khoảng tháng trước (01/11 → 30/11): hàng chấm 20/11 đã nhận 06/12 → không còn mã nào",
     chua("2026-11-01", "2026-11-30") == ("2026-11-01", "2026-11-30", 0, 0, []), str(chua("2026-11-01", "2026-11-30")))
kiem("khoảng tháng 10: TP-LA 7", chua("2026-10-01", "2026-10-31")[2:] == (1, 7, [("TP-LA", 7)]), str(chua("2026-10-01", "2026-10-31")))
kiem("khoảng một ngày (05/12 → 05/12): được — SEN 150 − 100", chua("2026-12-05", "2026-12-05")[2:] == (1, 50, [("TP-SEN", 50)]))
kiem("chỉ có ngày kết thúc → từ mồng 1 của tháng đó; chỉ có ngày bắt đầu → tới hôm nay",
     chua(None, "2026-11-25")[:2] == ("2026-11-01", "2026-11-25") and chua("2026-11-15")[:2] == ("2026-11-15", "2026-12-09"))
kiem("khoảng không đổi theo THÁNG ĐANG XEM trên lịch (xem tháng 3 vẫn là tháng này 01/12 → 09/12)",
     chua(nam=2026, thang=3)[:4] == ("2026-12-01", "2026-12-09", 2, 62) and chua("2026-10-01", "2026-10-31", 2026, 3)[2:4] == (1, 7))
kiem("ngày bắt đầu sau ngày kết thúc → dừng, nói rõ", "bắt đầu sau" in str(bat(lambda: Q.nhap_kho_thang(2026, 12, "2026-12-09", "2026-12-01"))[1]))
kiem("ngày gõ bậy → dừng (không lặng lẽ đổi sang khoảng khác)",
     all("không hợp lệ" in str(bat(lambda t=t, d=d: Q.nhap_kho_thang(2026, 12, t, d))[1])
         for t, d in (("khong-phai-ngay", "2026-12-09"), ("2026-12-01", "32/13/2026"))))
kiem("khoảng đúng 366 ngày: được; 367 ngày: dừng (không cho hỏi cả lịch sử)",
     bat(lambda: Q.nhap_kho_thang(2026, 12, "2025-12-09", "2026-12-09"))[1] is None
     and "tối đa 366" in str(bat(lambda: Q.nhap_kho_thang(2026, 12, "2025-12-08", "2026-12-09"))[1]))
n_goi = len(G.GOI_TRAN)
G.vao("qc1@x")
kiem("chưa qua cổng thì khoảng sai cũng chỉ thấy PermissionError, và khotp không bị hỏi",
     isinstance(bat(lambda: Q.nhap_kho_thang(2026, 12, "2026-12-09", "2026-12-01"))[1], fr.PermissionError)
     and len(G.GOI_TRAN) == n_goi)
G.vao("qlsx@x")
G.CHUA_NHAP["__no"] = 1
kiem("khotp hỏng: ô chưa nhập = None, phần còn lại của màn vẫn trả đủ",
     Q.nhap_kho_thang(2026, 12)["chua_nhap"] is None and Q.nhap_kho_thang(2026, 12)["tong"]["so_dem"] == 163
     and Q.tong_quan()["chua_nhap"] is None)
G.CHUA_NHAP.pop("__no")
kiem("tháng 11: 40 đã nhập (NK-7); nháp NK-4 đánh dấu ở 20/11",
     Q.nhap_kho_thang(2026, 11)["tong"]["so_dem"] == 40 and Q.nhap_kho_thang(2026, 11)["ngay"]["2026-11-20"]["nhap"] == 1)

print("-- nhập kho: một ngày --")
d9 = Q.nhap_kho_ngay("2026-12-09")
p9 = theo(d9["phieu"])
kiem("09/12: 2 phiếu (nháp NK-3, đã duyệt NK-6)", sorted(p9) == ["NK-3", "NK-6"]
     and (p9["NK-3"]["da_duyet"], p9["NK-6"]["da_duyet"]) == (False, True))
kiem("tổng ngày chỉ tính phiếu đã duyệt: 25, 1 phiếu, 1 nháp", d9["tong"] == {"so_dem": 25, "so_phieu": 1, "nhap": 1},
     str(d9["tong"]))
kiem("theo mã của ngày không gồm dòng phiếu nháp", [(x["item"], x["so_dem"]) for x in d9["ma"]]
     == [("TP-TT", 20), ("TP-XSS", 5)], str(d9["ma"]))
kiem("phiếu đã duyệt: người lập / duyệt bằng họ tên, có giờ duyệt",
     (p9["NK-6"]["nguoi_lap"], p9["NK-6"]["nguoi_duyet"]) == ("Lê Thị QC", "Trần Thủ Kho")
     and p9["NK-6"]["duyet_luc"].startswith("2026-12-09 16:30"), str(p9["NK-6"]))
kiem("phiếu nháp: chưa có người duyệt", p9["NK-3"]["nguoi_duyet"] is None and p9["NK-3"]["duyet_luc"] is None)
kiem("dòng: HSD dạng ngày, dòng không HSD là None", [r["hsd"] for r in p9["NK-6"]["dong"]] == ["2027-03-09", None])
d8 = Q.nhap_kho_ngay("2026-12-08")
kiem("08/12: chỉ NK-2 (phiếu huỷ không hiện); lập 80 đếm 78 lệch −2; ghi chú",
     [p["name"] for p in d8["phieu"]] == ["NK-2"] and d8["phieu"][0]["tong_lech"] == -2
     and [(r["so_lap"], r["so_dem"], r["lech"]) for r in d8["phieu"][0]["dong"]] == [(80, 78, -2)]
     and d8["phieu"][0]["ghi_chu"] == "Móp 2 hộp", str(d8["phieu"]))
kiem("ngày không có phiếu: rỗng", Q.nhap_kho_ngay("2026-12-01") == {
    "ngay": "2026-12-01", "phieu": [], "ma": [], "tong": {"so_dem": 0, "so_phieu": 0, "nhap": 0}})

# ═══════════════════════════════════════════════════════════════════════════════════════════════════════════════
print("-- lương công khoán --")
moi()
lk = Q.luong_thang(2026, 12, "khoan")
kiem("khoán T12: 3 phiếu (đã huỷ và tháng 11 không lọt)", sorted(x["name"] for x in lk["danh_sach"])
     == ["PL-AN", "PL-BINH", "PL-XSS"], str([x["name"] for x in lk["danh_sach"]]))
kiem("khoán T12: thực nhận 501.000, tổng thu nhập 516.500, duyệt 1, nháp 2, nợ giá 1",
     (lk["tong"]["thuc_nhan"], lk["tong"]["tong_tien"], lk["tong"]["da_duyet"], lk["tong"]["nhap"], lk["tong"]["no_gia"])
     == (501000, 516500, 1, 2, 1), str(lk["tong"]))
kiem("khoán: cùng danh sách với thẻ Phiếu lương của /sx (một nguồn)", (lambda a, b: a == b)(
    [(x["name"], x["luong_thuc_nhan"]) for x in lk["danh_sach"]],
    [(x["name"], x["luong_thuc_nhan"]) for x in G.M["luong"].doc_thang(2026, 12)["danh_sach"]]))
kiem("mặc định loại = khoán", Q.luong_thang(2026, 12)["loai"] == "khoan")
pa = Q.luong_phieu("khoan", "PL-AN")
kiem("phiếu khoán An: thực nhận 300.000 = thu nhập 308.000 − trừ 8.000; 2 ngày; 1 lỗi phạt",
     (pa["thuc_nhan"], pa["tong_tien"], pa["tong_khau_tru"], len(pa["ngay"]), len(pa["phat"])) == (300000, 308000, 8000, 2, 1)
     and pa["loai"] == "khoan" and not pa["da_duyet"], str({k: pa[k] for k in ("thuc_nhan", "tong_tien", "tong_khau_tru")}))
kiem("loại lạ → từ chối", "không hợp lệ" in str(bat(lambda: Q.luong_thang(2026, 12, "thuong"))[1])
     and "không hợp lệ" in str(bat(lambda: Q.luong_phieu("thuong", "PL-AN"))[1]))
# Thẻ Phiếu lương của /sx vẫn do guard_card giữ: QLSX không phải vai của thẻ đó
kiem("tách hàm đọc không nới thẻ Phiếu lương của /sx: Production Manager vẫn bị chặn ở luong.thang / chi_tiet",
     bat(lambda: G.M["luong"].thang(2026, 12))[1] is not None and bat(lambda: G.M["luong"].chi_tiet("PL-AN"))[1] is not None)
G.vao("ql@x")
kiem("… còn SX Quan Ly gọi luong.thang như cũ", bat(lambda: G.M["luong"].thang(2026, 12))[1] is None)

print("-- lương công nhật (SalaryDay của app ns) + bộ phận ẩn --")
moi()
ln = Q.luong_thang(2026, 12, "nhat")
ten = [x["name"] for x in ln["danh_sach"]]
kiem("nhật T12: 4 phiếu của xưởng; văn phòng (2), đã huỷ, tháng 11 không lọt",
     sorted(ten) == ["SD-EM", "SD-EM2", "SD-KHO", "SD-THONG"], str(ten))
kiem("bộ phận ẩn khớp không phân biệt HOA / thường ('KHỐI VĂN PHÒNG')", "SD-VP2" not in ten and "SD-VP" not in ten)
kiem("phiếu không có bộ phận: vẫn hiện (không ẩn nhầm)", "SD-KHO" in ten)
kiem("nhật T12: thực nhận 6.500.001, thu nhập 6.760.001, duyệt 2, nháp 2 — KHÔNG gồm 17 triệu của văn phòng",
     (ln["tong"]["thuc_nhan"], ln["tong"]["tong_tien"], ln["tong"]["da_duyet"], ln["tong"]["nhap"], ln["tong"]["so_nguoi"])
     == (6500001, 6760001, 2, 2, 4), str(ln["tong"]))
kiem("màn được báo đang ẩn bộ phận nào", ln["an_bo_phan"] == ["Văn phòng"] and ln["co_nguon"] is True)
d = theo(ln["danh_sach"])
kiem("một người hai phiếu trong tháng → cả hai gắn cờ trùng; người khác không",
     d["SD-EM"]["trung"] and d["SD-EM2"]["trung"] and not d["SD-THONG"]["trung"])
kiem("dòng Thông: 8 công, làm thêm 6,5, thực nhận 2.810.000, nháp",
     (d["SD-THONG"]["ngay_cong"], d["SD-THONG"]["lam_them"], d["SD-THONG"]["luong_thuc_nhan"], d["SD-THONG"]["da_duyet"])
     == (8, 6.5, 2810000, False), str(d["SD-THONG"]))
pt = Q.luong_phieu("nhat", "SD-THONG")
kiem("phiếu nhật Thông: khoản cộng đúng thứ tự phiếu giấy, khoản 0 đồng không hiện",
     [(x["ten"], x["tien"]) for x in pt["cong"]] == [("Lương ngày công", 2400000), ("Lương làm thêm", 300000),
                                                    ("Tiền ăn ca", 160000)], str(pt["cong"]))
kiem("phiếu nhật Thông: trừ = phạt 50.000; thu nhập 2.860.000 − 50.000 = 2.810.000",
     [(x["ten"], x["tien"]) for x in pt["tru"]] == [("Tiền phạt vi phạm", 50000)]
     and (pt["tong_tien"], pt["tong_khau_tru"], pt["thuc_nhan"]) == (2860000, 50000, 2810000))
kiem("phiếu nhật: cộng − trừ = thực nhận (số lấy nguyên từ phiếu, tự khớp)",
     sum(x["tien"] for x in pt["cong"]) - sum(x["tien"] for x in pt["tru"]) == pt["thuc_nhan"])
kiem("chấm công: 3 ngày có công / thêm giờ (ngày 0-0 bỏ), đúng thứ tự",
     [(r["ngay"], r["cong"], r["them_gio"]) for r in pt["ngay"]]
     == [("2026-12-01", 1, 0), ("2026-12-02", 1, 2.5), ("2026-12-06", 0.5, 4)], str(pt["ngay"]))
kiem("lỗi phạt: ngày · lỗi, số lượng, tiền", pt["phat"] == [{"ly_do": "05/12 · Đi muộn", "so_luong": 2, "tien": 50000}],
     str(pt["phat"]))
# Cửa quan trọng nhất của bài: biết tên phiếu cũng không mở được phiếu bị ẩn
_r, loi_vp = bat(lambda: Q.luong_phieu("nhat", "SD-VP"))
_r, loi_ko = bat(lambda: Q.luong_phieu("nhat", "SD-KHONG-CO"))
kiem("mở thẳng phiếu văn phòng bằng tên: bị từ chối", isinstance(loi_vp, fr.DoesNotExistError), repr(loi_vp))
kiem("… và trả lời Y HỆT phiếu không tồn tại (không lộ 'có phiếu đó')",
     type(loi_vp) is type(loi_ko) and str(loi_vp).replace("SD-VP", "X") == str(loi_ko).replace("SD-KHONG-CO", "X"),
     f"{loi_vp} | {loi_ko}")
kiem("phiếu văn phòng viết HOA cũng không mở được", isinstance(bat(lambda: Q.luong_phieu("nhat", "SD-VP2"))[1],
                                                               fr.DoesNotExistError))
kiem("phiếu đã huỷ không mở được", isinstance(bat(lambda: Q.luong_phieu("nhat", "SD-HUY"))[1], fr.DoesNotExistError))
G.vao("admin@x")
kiem("luật ẩn áp cho MỌI người vào /qlsx, kể cả System Manager (muốn xem thì vào /ns)",
     isinstance(bat(lambda: Q.luong_phieu("nhat", "SD-VP"))[1], fr.DoesNotExistError)
     and "SD-VP" not in [x["name"] for x in Q.luong_thang(2026, 12, "nhat")["danh_sach"]])

print("-- bộ phận ẩn: cài đặt site_config sx_qlsx_an_bo_phan --")
moi()
kiem("không khai → mặc định ['Văn phòng']", Q.an_bo_phan() == ["Văn phòng"])
G.CONF["sx_qlsx_an_bo_phan"] = []
kiem("khai [] → hiện hết: 6 phiếu, mở được phiếu văn phòng", Q.an_bo_phan() == []
     and len(Q.luong_thang(2026, 12, "nhat")["danh_sach"]) == 6 and Q.luong_phieu("nhat", "SD-VP")["ten"] == "Phạm Kế Toán")
G.CONF["sx_qlsx_an_bo_phan"] = "van phong, Sản xuất"
kiem("khai chuỗi có dấu phẩy, gõ KHÔNG DẤU → khớp cả 'Văn phòng' lẫn 'Sản xuất'", Q.an_bo_phan() == ["van phong", "Sản xuất"]
     and [x["name"] for x in Q.luong_thang(2026, 12, "nhat")["danh_sach"]] == ["SD-KHO"])
G.CONF["sx_qlsx_an_bo_phan"] = ["  ", "", "Kế toán"]
kiem("mục rỗng / toàn dấu cách bị bỏ (không ẩn sạch mọi bộ phận)", Q.an_bo_phan() == ["Kế toán"]
     and len(Q.luong_thang(2026, 12, "nhat")["danh_sach"]) == 6)
G.CONF["sx_qlsx_an_bo_phan"] = ["Văn phòng"]
F.bang("SalaryDay")["SD-VP"]["department"] = unicodedata.normalize("NFD", "Văn phòng - HGC")
kiem("tên bộ phận lưu dạng Unicode tách dấu (NFD) vẫn bị ẩn", "SD-VP" not in [
    x["name"] for x in Q.luong_thang(2026, 12, "nhat")["danh_sach"]])
kiem("_bi_an: bộ phận trống không bao giờ bị ẩn", not Q._bi_an(None) and not Q._bi_an("") and Q._bi_an("văn  PHÒNG 2"))
G.CONF.clear()

print("-- site không có app ns (không có bảng SalaryDay) --")
moi()
goc = fr.db.table_exists
fr.db.table_exists = lambda dt: dt not in ("SalaryDay", "SalaryDayDetail", "SalaryPhat") and goc(dt)
khong = Q.luong_thang(2026, 12, "nhat")
kiem("danh sách công nhật: co_nguon = False, rỗng, không nổ", khong["co_nguon"] is False and khong["danh_sach"] == []
     and khong["tong"]["so_nguoi"] == 0)
kiem("tổng quan vẫn chạy; lương công nhật = None", Q.tong_quan()["luong"]["nhat"] is None
     and Q.tong_quan()["luong"]["khoan"]["so_nguoi"] == 3)
kiem("mở phiếu công nhật: báo rõ site chưa có", "chưa có phiếu lương công nhật" in str(bat(
    lambda: Q.luong_phieu("nhat", "SD-THONG"))[1]))
fr.db.table_exists = lambda dt: (_ for _ in ()).throw(RuntimeError("db nổ"))
kiem("table_exists nổ → coi như không có bảng, không nổ theo", Q.luong_thang(2026, 12, "nhat")["co_nguon"] is False)
fr.db.table_exists = goc

# ═══════════════════════════════════════════════════════════════════════════════════════════════════════════════
print("-- tổng quan --")
moi()
tq = Q.tong_quan()
kiem("không gửi ngày → hôm nay 09/12/2026", (tq["ngay"], tq["hom_nay"], tq["thang"], tq["nam"]) == ("2026-12-09", "2026-12-09", 12, 2026))
kiem("ghi hộp ngày = màn Ghi hộp của ngày đó", (tq["ghi_hop"]["ngay"]["so_hop"], tq["ghi_hop"]["ngay"]["tien"],
     tq["ghi_hop"]["ngay"]["so_nguoi"], tq["ghi_hop"]["ngay"]["tt"]) == (210, 378500, 3, 1), str(tq["ghi_hop"]["ngay"]))
kiem("ghi hộp tháng = tổng của màn Ghi hộp", tq["ghi_hop"]["thang"] == Q.ghi_hop_thang(2026, 12)["tong"])
kiem("nhập kho ngày / tháng = màn Nhập kho", tq["nhap_kho"]["ngay"] == {"so_dem": 25, "so_phieu": 1, "nhap": 1}
     and tq["nhap_kho"]["thang"] == Q.nhap_kho_thang(2026, 12)["tong"])
kiem("chờ duyệt: 2 phiếu, 190 sp", tq["nhap_kho"]["cho_duyet"] == {"so_phieu": 2, "so_dem": 190})
kiem("lương: khoán 501.000 / công nhật 6.500.001 (cùng số với màn Lương)",
     tq["luong"]["khoan"]["thuc_nhan"] == 501000 and tq["luong"]["nhat"]["thuc_nhan"] == 6500001
     and tq["luong"]["an_bo_phan"] == ["Văn phòng"])
can = theo(tq["can_xem"], "ma")
kiem("cần xem: đủ 6 việc, lỗi đồng bộ đứng đầu", [c["ma"] for c in tq["can_xem"]] == [
    "loi_dong_bo", "cho_duyet", "chua_nhap", "no_vao_hop", "no_don_gia", "luong_no_gia"], str([c["ma"] for c in tq["can_xem"]]))
kiem("lỗi đồng bộ: mức ĐỎ, nêu ngày, dẫn tới đúng ngày lỗi",
     can["loi_dong_bo"]["muc"] == "do" and "08/12" in can["loi_dong_bo"]["chu"]
     and can["loi_dong_bo"]["den"] == "#/ghi-hop?ngay=2026-12-08")
kiem("chờ duyệt: nêu 2 phiếu và ngày cũ nhất 20/11", "2 phiếu" in can["cho_duyet"]["chu"] and "20/11" in can["cho_duyet"]["chu"])
kiem("chưa nhập kho (tổng quan = THÁNG NÀY): 2 mã, 62 sp, lời báo nói rõ 'tháng này'",
     "2 mã" in can["chua_nhap"]["chu"] and "62 sp" in can["chua_nhap"]["chu"] and "tháng này" in can["chua_nhap"]["chu"]
     and (tq["chua_nhap"]["tu_ngay"], tq["chua_nhap"]["den_ngay"]) == ("2026-12-01", "2026-12-09"), can["chua_nhap"]["chu"])
kiem("sổ nợ: chỉ đếm dòng ĐANG chờ (2 chờ chấm, 1 chờ giá)", can["no_vao_hop"]["chu"].startswith("2 ")
     and can["no_don_gia"]["chu"].startswith("1 "))
kiem("các việc khác mức vàng", all(c["muc"] == "vang" for m, c in can.items() if m != "loi_dong_bo"))
cu = Q.tong_quan("2026-11-28")
kiem("xem ngày cũ 28/11: số của ngày đó và tháng 11", (cu["thang"], cu["ghi_hop"]["ngay"]["so_hop"], cu["nhap_kho"]["ngay"]["so_dem"],
     cu["ghi_hop"]["thang"]["so_hop"]) == (11, 40, 40, 40), str(cu["ghi_hop"]))
kiem("… nhưng việc đang kẹt vẫn tính tới HÔM NAY (chưa nhập kho vẫn là tháng này 01/12 → 09/12, vẫn 2 phiếu chờ)",
     (cu["chua_nhap"]["tu_ngay"], cu["chua_nhap"]["den_ngay"]) == ("2026-12-01", "2026-12-09")
     and cu["nhap_kho"]["cho_duyet"]["so_phieu"] == 2
     and cu["hom_nay"] == "2026-12-09")
kiem("xem tháng 11: lỗi đồng bộ của tháng 12 không báo ở đây; lương theo tháng 11",
     "loi_dong_bo" not in [c["ma"] for c in cu["can_xem"]] and cu["luong"]["khoan"]["thuc_nhan"] == 5000000)
# Sạch việc: không còn gì kẹt thì danh sách rỗng (không báo "0 phiếu chờ")
for dt in ("SX No Vao Hop", "SX No Don Gia"):
    F.DB[dt].clear()
for ten_p in ("NK-3", "NK-4"):
    F.bang("SX Phieu Nhap TP").pop(ten_p)
F.bang("SX Ngay San Xuat")["N-1208"]["loi_dong_bo_vh"] = None
G.CHAM_HOP.clear()
G.NO_GIA.clear()
kiem("hết việc kẹt → 'cần xem' rỗng", Q.tong_quan()["can_xem"] == [], str(Q.tong_quan()["can_xem"]))

# ═══════════════════════════════════════════════════════════════════════════════════════════════════════════════
print("-- trang www /qlsx --")
moi()
W = F.nap("sx.www.qlsx", "sx/www/qlsx.py")
A = open("sx/public/sx/qlsx/app.js", encoding="utf-8").read()
kiem("build của trang khớp build của shell (handshake chống shell cũ)", f"const BUILD = '{W.QLSX_BUILD}';" in A, W.QLSX_BUILD)
kiem("trang không cho cache", W.no_cache == 1)


def mo_trang(u):
    G.vao(u)
    if u == "Guest":
        F.NGUOI["u"] = "Guest"
    ctx = F.Doc()
    try:
        W.get_context(ctx)
        return ctx, None
    except Exception as e:  # noqa: BLE001
        return ctx, e


G.NGUOI_DUNG["Guest"] = ("Khách", ["Guest"])
_c, loi = mo_trang("Guest")
kiem("chưa đăng nhập → chuyển sang /login rồi quay lại /qlsx",
     isinstance(loi, fr.Redirect) and fr.local.flags.redirect_location == "/login?redirect-to=/qlsx", repr(loi))
for u in ("qc1@x", "iso@x", "khach@x", "khonl@x"):
    _c, loi = mo_trang(u)
    kiem(f"{u} ({', '.join(G.NGUOI_DUNG[u][1]) or 'không vai'}) → không mở được trang", isinstance(loi, fr.PermissionError), repr(loi))
for u in ("qlsx@x", "ql@x", "admin@x", "kho@x", "khosite@x", "khohs@x", "khohscu@x"):
    c, loi = mo_trang(u)
    kiem(f"{u} mở được trang", loi is None and c.shell_build == W.QLSX_BUILD, repr(loi))
c, _l = mo_trang("qlsx@x")
x = json.loads(c.qlsx_context.replace("<\\/", "</"))
kiem("context: người xem, hôm nay, build, csrf", (x["user"], x["fullName"], x["homNay"], x["build"], x["csrfToken"])
     == ("qlsx@x", "Vũ Quản Lý Xưởng", "2026-12-09", W.QLSX_BUILD, "csrf-thu"), str(x))
kiem("context: Production Manager có lối sang /sx", x["coSx"] is True)
for u, vai, sx_ in (("kho@x", ["Thủ kho"], True), ("khosite@x", ["Thủ kho"], False), ("khohs@x", ["Thủ kho"], False)):
    c, _l = mo_trang(u)
    y = json.loads(c.qlsx_context.replace("<\\/", "</"))
    kiem(f"context {u}: menu ghi vai Thủ kho; lối sang /sx chỉ khi có vai của app",
         (y["vaiTro"], y["coSx"]) == (vai, sx_), str((y["vaiTro"], y["coSx"])))
G.NGUOI_DUNG["qlsx@x"] = ('</script><script>window.__xss=1</script>', ["Production Manager"])
c, _l = mo_trang("qlsx@x")
kiem("họ tên chứa </script> không thoát được khỏi thẻ script của trang", "</script" not in c.qlsx_context.lower()
     and json.loads(c.qlsx_context.replace("<\\/", "</"))["fullName"].startswith("</script>"))
G.NGUOI_DUNG["qlsx@x"] = ("Vũ Quản Lý Xưởng", ["Production Manager"])

F.ket_thuc("QLSX")
