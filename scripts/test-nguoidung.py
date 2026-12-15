"""Kiểm phần TÀI KHOẢN XƯỞNG: chuẩn hoá số, sinh mật khẩu, vòng đời mã QR một lần (D81), và từ D257 — link đăng nhập
lâu dài, tạo từ hồ sơ nhân viên, gắn vào tài khoản sẵn có, đổi vai trò, gỡ, cửa đăng nhập bằng mã.

Vì sao phải có bài này: đây là màn duy nhất trong app CẤP QUYỀN cho người khác, và mã / link đăng nhập là một thứ
bearer credential — ai cầm là vào được. Hỏng ở đây không hiện ra màn hình như một lỗi; nó hiện ra sáu tháng sau dưới
dạng một tài khoản không ai nhớ đã tạo, hoặc một cái link cũ vẫn mở được tài khoản đã thành Quản lý.

Những thứ phải đúng, và đều im lặng khi sai:
  · Cùng một người viết số kiểu nào cũng ra CÙNG một tài khoản.
  · Mật khẩu đủ mạnh và không có ký tự dễ đọc nhầm khi chép tay.
  · Mã một lần: lưu BĂM, dùng MỘT lần, có hạn, huỷ được.
  · Link lâu dài: CHỈ tài khoản chỉ có vai ở xưởng; kiểm lại lúc đăng nhập; đổi link / cấp lại / thêm vai Quản lý là
    link cũ chết; khoá là không vào được.
  · Không cấp được role ngoài danh sách của app, không đụng được tài khoản của người ngoài app, không gắn vai xưởng vào
    tài khoản không phải tài khoản xem lương của công nhân (cửa chiếm tài khoản).
  · Mọi method chặn người không phải quản lý — thử trên ĐÍCH HỢP LỆ, để bỏ cổng là đỏ.

Chạy: python3 scripts/test-nguoidung.py   (verify.sh gọi sẵn)
"""

import datetime
import hashlib
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import nguoidung_gia as G  # noqa: E402

G.dung()
nd, dn, DB, Throw = G.ND, G.DN, G.DB, G.Throw
get_value, set_value = G.get_value, G.set_value
COT_LINK = ("SX Ma Dang Nhap", "lau_dai")

hong = 0


def kiem(ten, dk, ct=""):
    global hong
    if not dk:
        hong += 1
    print(f"  {'ok  ' if dk else 'HỎNG'} {ten}{(' — ' + str(ct)) if ct else ''}")


def chan(ham, chua="", loai=None):
    """Hàm phải throw (và câu báo phải chứa `chua`, lớp lỗi phải là `loai`). Trả (đúng?, câu báo)."""
    try:
        ham()
    except Throw as e:
        return (chua in str(e)) and (loai is None or e.loai is loai), str(e)[:110]
    return False, "KHÔNG bị chặn"


def ma_cua(link):
    return link.split("k=")[1]


def vai(user):
    return sorted(h["role"] for h in DB["Has Role"] if h["parent"] == user and h["parenttype"] == "User")


print("-- chuẩn hoá số điện thoại: một người = một tài khoản --")
for vao in ["0912345678", "+84912345678", "84912345678", "0912.345.678",
            " 0912 345 678 ", "0912-345-678"]:
    got = nd.chuan_sdt(vao)
    kiem(f"{vao!r}", got == "0912345678", f"ra {got}")
kiem("số máy bàn 11 chữ số vẫn nhận", nd.chuan_sdt("02838221234") == "02838221234")

print("\n-- số sai thì DỪNG, không tạo tài khoản rác --")
for xau in ["", "091234", "1912345678", "abcdefghij", "09123456789012", None]:
    kiem(f"{xau!r} bị chặn", chan(lambda: nd.chuan_sdt(xau))[0])

print("\n-- mật khẩu: chép tay được, mà vẫn đủ mạnh --")
mks = [nd.mat_khau_moi() for _ in range(300)]
kiem("đủ dài", all(len(m) == 10 for m in mks))
kiem("luôn có chữ hoa, chữ thường và số",
     all(any(c.isupper() for c in m) and any(c.islower() for c in m)
         and any(c.isdigit() for c in m) for m in mks))
xau_de_nham = set("0Oo1lIi")
kiem("không có ký tự dễ đọc nhầm (0 O o 1 l I i)",
     all(not (set(m) & xau_de_nham) for m in mks),
     "lọt: " + "".join(sorted({c for m in mks for c in m if c in xau_de_nham}))
     if any(set(m) & xau_de_nham for m in mks) else "300 mật khẩu đều sạch")
kiem("không trùng nhau (ngẫu nhiên thật)", len(set(mks)) == len(mks))
kiem("không có ký tự đặc biệt", all(m.isalnum() for m in mks))

# ══════════════════════════════════════════════════════════════════════════════════════════════════
# Phần D81 chạy trên site CHƯA migrate các ô link lâu dài: mọi thứ phải y như trước D257 (QR một lần).
# ══════════════════════════════════════════════════════════════════════════════════════════════════
G.nap(rong=True)
G.KHONG_COT.add(COT_LINK)

print("\n-- tạo tài khoản (site chưa migrate D257 → QR một lần như trước) --")
r = nd.tao_user("+84 912 345 678", "Nguyễn Thị Nga", "SX Vao Hop")
kiem("số được chuẩn hoá", r["sdt"] == "0912345678")
kiem("username = số điện thoại",
     get_value("User", {"username": "0912345678"}, "name") is not None)
kiem("email ghép từ số + tên miền mặc định",
     r["user"] == "0912345678@sx.local", r["user"])
kiem("có role đã chọn", vai(r["user"]) == ["SX Vao Hop"] and r["roles"] == ["SX Vao Hop"]
     and r["nhan_role"] == "QC vào hộp")
kiem("trả về mật khẩu để in thẻ, và đó đúng là mật khẩu đã đặt",
     bool(r.get("mat_khau")) and G.AUTH[("User", r["user"], "password")] == r["mat_khau"])
kiem("link QR trỏ đúng trang /vao", str(r["link"]).startswith(
    "https://test.rongvanghoanggia.com/vao?k="), r["link"])
kiem("chưa migrate: mã là mã MỘT LẦN có hạn 14 ngày, danh sách báo co_link = False",
     r["lau_dai"] is False and r["het_han"] == "2026-12-29 08:00:00" and nd.danh_sach()["co_link"] is False,
     str((r["lau_dai"], r["het_han"])))

print("\n-- mã QR một lần: lưu BĂM, không lưu mã gốc --")
ma_goc = ma_cua(r["link"])
luu = DB["SX Ma Dang Nhap"][0]
kiem("bảng KHÔNG chứa mã gốc, chỉ chứa băm; __Auth cũng không giữ", ma_goc not in str(luu)
     and not [k for k in G.AUTH if k[0] == "SX Ma Dang Nhap"])
kiem("lưu đúng SHA-256 của mã",
     luu["ma_bam"] == hashlib.sha256(ma_goc.encode()).hexdigest())
kiem("mã đủ dài để không đoán được", len(ma_goc) >= 40, f"{len(ma_goc)} ký tự")

print("\n-- vòng đời mã: dùng một lần --")
kiem("tim_ma chỉ TRA, không đốt: tra hai lần vẫn còn", nd.tim_ma(ma_goc)[1] == "" and nd.tim_ma(ma_goc)[1] == "")
u, ly = nd.doi_ma_lay_user(ma_goc)
kiem("lần đầu: vào được", u == r["user"] and ly == "", f"{u} / {ly}")
u2, ly2 = nd.doi_ma_lay_user(ma_goc)
kiem("lần hai: BỊ CHẶN, và nói rõ đã dùng", u2 is None and ly2 == "da_dung", ly2)
kiem("mã sai", nd.doi_ma_lay_user("khong-phai-ma-that")[1] == "sai")
kiem("mã rỗng", nd.doi_ma_lay_user("")[1] == "trong")
dem_bam, bam_goc = [], nd._bam
nd._bam = lambda m: (dem_bam.append(len(m)), bam_goc(m))[1]
ra_dai, ra_vua = nd.tim_ma("x" * 201)[1], nd.tim_ma("x" * 200)[1]
nd._bam = bam_goc
kiem("mã dài bất thường (dội rác) bị loại ngay — KHÔNG băm, không tra bảng; mã 200 ký tự thì vẫn tra như thường",
     ra_dai == "sai" and ra_vua == "sai" and dem_bam == [200], str(dem_bam))

print("\n-- hết hạn --")
r2 = nd.cap_lai(r["user"])
ma2 = ma_cua(r2["link"])
for m in DB["SX Ma Dang Nhap"]:
    if m["ma_bam"] == hashlib.sha256(ma2.encode()).hexdigest():
        m["het_han"] = datetime.datetime(2026, 12, 14, 0, 0, 0)
kiem("mã quá hạn không vào được", nd.doi_ma_lay_user(ma2)[1] == "het_han")

print("\n-- cấp lại thì mã CŨ chết ngay --")
r3 = nd.cap_lai(r["user"])
ma3 = ma_cua(r3["link"])
r4 = nd.cap_lai(r["user"])
kiem("mã của lần cấp trước bị huỷ", nd.doi_ma_lay_user(ma3)[1] == "sai")
kiem("mã mới nhất dùng được", nd.doi_ma_lay_user(ma_cua(r4["link"]))[1] == "")
kiem("cấp lại có đổi mật khẩu (khác mật khẩu cũ), và đăng xuất mọi máy của người đó",
     bool(r4.get("mat_khau")) and r4["mat_khau"] != r3["mat_khau"]
     and G.AUTH[("User", r["user"], "password")] == r4["mat_khau"]
     and G.PHIEN[-1] == ("xoa_het", r["user"], False), str(G.PHIEN[-1:]))

print("\n-- tài khoản bị khoá thì mã cũng không vào được --")
r5 = nd.cap_lai(r["user"])
set_value("User", r["user"], "enabled", 0)
kiem("khoá -> chặn, nói rõ lý do", nd.doi_ma_lay_user(ma_cua(r5["link"]))[1] == "khoa")
set_value("User", r["user"], "enabled", 1)

print("\n-- KHÔNG leo thang quyền --")
kiem("gán System Manager bị chặn", *chan(lambda: nd.tao_user("0987654321", "Kẻ gian", "System Manager"), "không cấp được"))
kiem("gán Administrator bị chặn", *chan(lambda: nd.tao_user("0987654321", "Kẻ gian", "Administrator"), "không cấp được"))
kiem("… và không tài khoản nào lỡ được tạo", get_value("User", {"username": "0987654321"}, "name") is None)

G.them_user("sep@congty.com", "Sếp", ["System Manager"])
for ten, ham in [("cap_lai", lambda: nd.cap_lai("sep@congty.com")),
                 ("bat_tat", lambda: nd.bat_tat("sep@congty.com", 0))]:
    kiem(f"{ten} lên tài khoản ngoài app bị chặn", *chan(ham, "không thuộc app sản xuất"))

DB["Has Role"].append({"parent": "sep@congty.com", "parenttype": "User", "role": "SX Quan Ly"})
for ten, ham in [("cap_lai", lambda: nd.cap_lai("sep@congty.com")),
                 ("bat_tat", lambda: nd.bat_tat("sep@congty.com", 0)),
                 ("doi_vai_tro", lambda: nd.doi_vai_tro("sep@congty.com", ["SX Ghi So"])),
                 ("go", lambda: nd.go("sep@congty.com")),
                 ("link", lambda: nd.link("sep@congty.com")),
                 ("doi_link", lambda: nd.doi_link("sep@congty.com"))]:
    kiem(f"có role SX nhưng KIÊM System Manager -> {ten} vẫn chặn", *chan(ham, "System Manager"))
kiem("… mật khẩu và vai của tài khoản System Manager không suy suyển",
     ("User", "sep@congty.com", "password") not in G.AUTH and vai("sep@congty.com") == ["SX Quan Ly", "System Manager"]
     and get_value("User", "sep@congty.com", "enabled") == 1)
G.la("sep@congty.com")
G.PHIEN.clear()
tu_cap = nd.cap_lai("sep@congty.com")
kiem("… nhưng CHÍNH người đó tự cấp lại mật khẩu cho mình thì được, và phiên đang bấm không bị văng",
     len(tu_cap["mat_khau"]) == 10 and G.AUTH[("User", "sep@congty.com", "password")] == tu_cap["mat_khau"]
     and G.PHIEN == [("xoa_het", "sep@congty.com", True)], str(G.PHIEN))
kiem("… tự khoá / tự đổi vai / tự gỡ thì vẫn không", all(chan(h)[0] for h in (
    lambda: nd.bat_tat("sep@congty.com", 0), lambda: nd.doi_vai_tro("sep@congty.com", ["SX Ghi So"]),
    lambda: nd.go("sep@congty.com"))))
G.AUTH.pop(("User", "sep@congty.com", "password"))
for m_ in [x for x in DB["SX Ma Dang Nhap"] if x["nguoi_dung"] == "sep@congty.com"]:
    DB["SX Ma Dang Nhap"].remove(m_)
G.la("quanly@x.com")

print("\n-- không tạo trùng số, không tự khoá mình --")
kiem("số đã có tài khoản xưởng bị chặn, chỉ đường Đổi vai trò / Cấp lại",
     *chan(lambda: nd.tao_user("0912345678", "Người khác", "SX Ghi So"), "đã có tài khoản xưởng (QC vào hộp)"))
kiem("… kể cả khi gọi với xac_nhan=1 (không có cửa gắn đè lên tài khoản xưởng)",
     *chan(lambda: nd.tao_user("0912345678", "Người khác", "SX Ghi So", xac_nhan=1), "đã có tài khoản xưởng"))
kiem("tự khoá mình bị chặn", *chan(lambda: nd.bat_tat("quanly@x.com", 0), "chính mình"))

print("\n-- khoá thì huỷ luôn mã một lần + đăng xuất mọi máy --")
nd.cap_lai(r["user"])
truoc = len([m for m in DB["SX Ma Dang Nhap"] if m["nguoi_dung"] == r["user"]])
G.PHIEN.clear()
kq = nd.bat_tat(r["user"], 0)
sau = len([m for m in DB["SX Ma Dang Nhap"] if m["nguoi_dung"] == r["user"]])
kiem("mã bị xoá sạch khi khoá", truoc > 0 and sau == 0, f"{truoc} -> {sau}")
kiem("tài khoản tắt thật, phiên đang mở bị xoá (phiên Frappe sống tới hết hạn nếu không tự xoá)",
     kq == {"user": r["user"], "bat": False} and get_value("User", r["user"], "enabled") == 0
     and G.PHIEN == [("xoa_het", r["user"], False)], str(G.PHIEN))
G.PHIEN.clear()
nd.bat_tat(r["user"], 1)
kiem("mở lại: bật, không đụng tới phiên", get_value("User", r["user"], "enabled") == 1 and G.PHIEN == [])

print("\n-- danh sách chỉ bày tài khoản CỦA APP --")
G.them_user("ngoai@congty.com", "Người ngoài", [])
DB["Has Role"].append({"parent": "Trang SX", "parenttype": "Page", "role": "SX Vao Hop"})   # role gắn cho Page
kiem("tài khoản QC vào hộp (chỉ role xưởng) là Website User như Frappe tính",
     get_value("User", r["user"], "user_type") == "Website User", get_value("User", r["user"], "user_type"))
rq = nd.tao_user("0977111222", "Trần Văn QC", "SX QC")
rp = nd.tao_user("0977333444", "Lê Thị Gói", "SX QC Packing")
rk = nd.tao_user("0977555666", "Phạm Thủ Kho", "SX Thu Kho")
set_value("User", rk["user"], "enabled", 0)
ds = nd.danh_sach()
ten_ds = {x["user"]: x for x in ds["rows"]}
kiem("D197: tài khoản QC vào hộp (Website User) CÓ trong danh sách — trước đây lọc System User nên mất",
     r["user"] in ten_ds, str(sorted(ten_ds)))
kiem("… QC chế biến, QC đóng gói tạo được ở đây, hiện đúng vai",
     ten_ds.get(rq["user"], {}).get("nhan_roles") == "QC chế biến"
     and ten_ds.get(rp["user"], {}).get("nhan_roles") == "QC đóng gói"
     and {"ma": "SX QC", "ten": "QC chế biến"} in ds["roles"] and {"ma": "SX QC Packing", "ten": "QC đóng gói"} in ds["roles"],
     str([ten_ds.get(rq["user"]), ten_ds.get(rp["user"])]))
kiem("… tài khoản đã khoá vẫn hiện (để mở lại), ghi đã khoá",
     rk["user"] in ten_ds and ten_ds[rk["user"]]["bat"] is False)
kiem("… quản lý (System User) vẫn hiện", "sep@congty.com" in ten_ds and "quanly@x.com" in ten_ds)
kiem("tài khoản không có role SX bị loại; role gắn cho trang (Page) không đẻ dòng ma",
     "ngoai@congty.com" not in ten_ds and "Trang SX" not in ten_ds)
kq = nd.cap_lai(rq["user"])
kiem("cấp lại tài khoản Website User được (mật khẩu mới, QR mới)", bool(kq.get("mat_khau")) and "k=" in kq["link"])
kiem("chưa migrate: xin link lâu dài thì nói rõ phải migrate, không tạo gì",
     *chan(lambda: nd.link(rq["user"]), "migrate"))

# ══════════════════════════════════════════════════════════════════════════════════════════════════
# D257 — site đã migrate, bộ mẫu của một xưởng thật (xem nguoidung_gia.nap)
# ══════════════════════════════════════════════════════════════════════════════════════════════════
G.nap()
QC = "0955000666@sx.local"          # QC vào hộp sẵn có
LUONG = "0911000111@sx.local"       # tài khoản xem lương của Thông (ns tạo)

print("\n-- D257: ai được có link lâu dài --")
X, K = "SX Vao Hop", "NS Cong Nhan"
for ten, roles, mong in [
    ("chỉ một vai xưởng", {X}, True),
    ("nhiều vai xưởng", {X, "SX Thu Kho", "SX Ghi So"}, True),
    ("vai xưởng + xem phiếu lương", {X, K}, True),
    ("Quản lý", {"SX Quan Ly"}, False),
    ("vai xưởng + Quản lý", {X, "SX Quan Ly"}, False),
    ("vai xưởng + System Manager", {X, "System Manager"}, False),
    ("vai xưởng + vai Desk khác (Stock User)", {"SX Thu Kho", "Stock User"}, False),
    ("vai xưởng + vai site tự tạo (Thủ kho)", {"SX Thu Kho", "Thủ kho"}, False),
    ("chỉ xem phiếu lương (không vai xưởng)", {K}, False),
    ("không vai nào", set(), False),
]:
    kiem(f"{ten}: {'có' if mong else 'KHÔNG'}", nd.duoc_link("ai@x", roles) is mong
         and (nd.ly_do_khong_link(roles) is None) is mong, str(nd.ly_do_khong_link(roles))[:60])
kiem("Administrator / Guest / rỗng: không bao giờ, dù truyền vai gì",
     not nd.duoc_link("Administrator", {X}) and not nd.duoc_link("Guest", {X}) and not nd.duoc_link("", {X})
     and not nd.duoc_link(None, {X}))
kiem("không truyền vai → tự đọc vai GÁN TRỰC TIẾP (Has Role), không phải get_roles (có All / Guest)",
     nd.duoc_link(QC) is True and nd.duoc_link("quanly@x.com") is False and nd.duoc_link("thukho@congty.com") is False)
kiem("câu giải thích nói đúng chuyện: Quản lý / kể tên vai ngoài",
     "Quản lý" in nd.ly_do_khong_link({"SX Quan Ly"}) and "Stock User" in nd.ly_do_khong_link({"SX Thu Kho", "Stock User"}))

print("\n-- D257: link lâu dài — tạo, xem lại, dùng nhiều lần --")
t = nd.tao_user("0988123456", "Lý Thị Mới", "SX Ghi So")
ma_t = ma_cua(t["link"])
ban = [m for m in DB["SX Ma Dang Nhap"] if m["nguoi_dung"] == t["user"]]
kiem("tài khoản chỉ có vai xưởng: tạo xong có LINK LÂU DÀI (không hạn), kèm mật khẩu hiện một lần",
     t["lau_dai"] is True and t["het_han"] is None and t["moi"] is True and len(t["mat_khau"]) == 10
     and t["link"].startswith("https://test.rongvanghoanggia.com/vao?k=") and t["gan"] is False, str(t))
kiem("lưu: một bản ghi, băm SHA-256 để tra + bản MÃ HOÁ ở __Auth để xem lại; trên bản ghi không có mã gốc",
     len(ban) == 1 and ban[0]["lau_dai"] == 1 and ban[0]["ma_bam"] == hashlib.sha256(ma_t.encode()).hexdigest()
     and ma_t not in str(ban[0]) and G.AUTH[("SX Ma Dang Nhap", ban[0]["name"], "ma")] == ma_t
     and ban[0]["nguoi_tao"] == "quanly@x.com" and not ban[0].get("het_han"), str(ban))
kiem("mã đủ dài để không đoán được (≥ 144 bit)", len(ma_t) >= 32, f"{len(ma_t)} ký tự")
l1 = nd.link(t["user"])
kiem("xem lại: trả ĐÚNG link cũ (thẻ đã in, tin Zalo đã gửi vẫn dùng được), không đẻ bản ghi mới, không lộ mật khẩu",
     l1["link"] == t["link"] and l1["moi"] is False and l1["mat_khau"] is None and l1["lau_dai"] is True
     and len([m for m in DB["SX Ma Dang Nhap"] if m["nguoi_dung"] == t["user"]]) == 1 and l1["so_lan"] == 0
     and l1["ten"] == "Lý Thị Mới" and l1["sdt"] == "0988123456" and l1["nhan_role"] == "Ghi sổ", str(l1))
for _ in range(3):
    u, ly = nd.doi_ma_lay_user(ma_t)
kiem("dùng 3 lần vẫn vào được — không bị đốt như mã một lần", u == t["user"] and ly == "")
ban[0]["het_han"], ban[0]["da_dung_luc"] = datetime.datetime(2026, 1, 1), datetime.datetime(2026, 1, 2)
kiem("link lâu dài KHÔNG xét hạn / đã dùng, kể cả khi hai ô đó lỡ có giá trị (dữ liệu sửa tay trong Desk)",
     nd.tim_ma(ma_t)[1] == "")
ban[0]["het_han"], ban[0]["da_dung_luc"] = None, None
G.BAY_GIO["t"] = datetime.datetime(2026, 12, 16, 9, 30, 0)
nd.doi_ma_lay_user(ma_t)
l2 = nd.link(t["user"])
kiem("đếm lượt dùng + lần cuối (quản lý biết link có ai dùng không)",
     l2["so_lan"] == 4 and l2["lan_cuoi"] == "2026-12-16 09:30:00", str((l2["so_lan"], l2["lan_cuoi"])))
kiem("QC sẵn có chưa có link: bấm Link là tạo, bấm lần nữa vẫn link đó",
     nd.link(QC)["moi"] is True and nd.link(QC)["moi"] is False and nd.link(QC)["link"] == nd.link(QC)["link"])
G.AUTH.pop(("SX Ma Dang Nhap", [m for m in DB["SX Ma Dang Nhap"] if m["nguoi_dung"] == QC][0]["name"], "ma"))
l_qc_cu = [m["ma_bam"] for m in DB["SX Ma Dang Nhap"] if m["nguoi_dung"] == QC]
l_qc = nd.link(QC)
kiem("bản mã hoá không đọc lại được (đổi encryption_key của site) → cấp link MỚI, bản ghi cũ bị thay, không trả link rỗng",
     l_qc["moi"] is True and "k=" in l_qc["link"] and len(ma_cua(l_qc["link"])) >= 32
     and [m["ma_bam"] for m in DB["SX Ma Dang Nhap"] if m["nguoi_dung"] == QC] != l_qc_cu
     and len([m for m in DB["SX Ma Dang Nhap"] if m["nguoi_dung"] == QC]) == 1)

print("\n-- D257: đổi link / cấp lại / khoá --")
G.PHIEN.clear()
d1 = nd.doi_link(t["user"])
kiem("đổi link: link mới khác link cũ, link cũ CHẾT ngay, mật khẩu giữ nguyên, đăng xuất mọi máy",
     d1["link"] != t["link"] and d1["moi"] is True and d1["mat_khau"] is None and nd.tim_ma(ma_t)[1] == "sai"
     and nd.tim_ma(ma_cua(d1["link"]))[1] == "" and G.AUTH[("User", t["user"], "password")] == t["mat_khau"]
     and G.PHIEN == [("xoa_het", t["user"], False)] and d1["so_lan"] == 0, str(G.PHIEN))
G.PHIEN.clear()
c1 = nd.cap_lai(t["user"])
kiem("cấp lại: mật khẩu mới + link mới (lâu dài), link trước đó chết, đăng xuất mọi máy",
     c1["mat_khau"] and c1["mat_khau"] != t["mat_khau"] and c1["lau_dai"] is True and c1["link"] != d1["link"]
     and nd.tim_ma(ma_cua(d1["link"]))[1] == "sai" and nd.tim_ma(ma_cua(c1["link"]))[1] == ""
     and G.PHIEN == [("xoa_het", t["user"], False)], str(G.PHIEN))
kiem("… vẫn chỉ MỘT bản ghi link cho người này (không tích rác)",
     len([m for m in DB["SX Ma Dang Nhap"] if m["nguoi_dung"] == t["user"]]) == 1)
nd.bat_tat(t["user"], 0)
kiem("khoá: link GIỮ nguyên nhưng không vào được (nói rõ đang khoá)",
     nd.tim_ma(ma_cua(c1["link"]))[1] == "khoa"
     and len([m for m in DB["SX Ma Dang Nhap"] if m["nguoi_dung"] == t["user"]]) == 1)
nd.bat_tat(t["user"], 1)
kiem("mở khoá: dùng tiếp ĐÚNG link cũ, không phải gửi lại", nd.tim_ma(ma_cua(c1["link"]))[1] == ""
     and nd.link(t["user"])["link"] == c1["link"])
G.PHIEN.clear()
G.la("quanly@x.com")
c_minh = nd.cap_lai("quanly@x.com")
kiem("quản lý tự cấp lại cho mình: GIỮ phiên đang bấm (không thì vừa thấy mật khẩu đã bị văng ra); Quản lý → mã một lần",
     G.PHIEN == [("xoa_het", "quanly@x.com", True)] and c_minh["lau_dai"] is False and c_minh["het_han"], str(G.PHIEN))

print("\n-- D257: link không bao giờ mở tài khoản có quyền rộng --")
kiem("Quản lý: xin link bị từ chối, nói rõ vì sao", *chan(lambda: nd.link("quanly@x.com"), "Quản lý không có link"))
kiem("thủ kho kiêm vai Desk (Stock User): từ chối, kể tên vai", *chan(lambda: nd.link("thukho@congty.com"), "Stock User"))
kiem("… đổi link cũng thế", *chan(lambda: nd.doi_link("thukho@congty.com"), "Stock User"))
kiem("… và không bản ghi link nào lỡ được tạo cho họ",
     not [m for m in DB["SX Ma Dang Nhap"] if m["nguoi_dung"] in ("thukho@congty.com",) and m.get("lau_dai")])
kiem("tài khoản không thuộc app (kế toán, tài khoản xem lương): không có cửa link",
     chan(lambda: nd.link("ketoan@congty.com"), "không thuộc app")[0] and chan(lambda: nd.link(LUONG), "không thuộc app")[0])
kiem("tài khoản không tồn tại", *chan(lambda: nd.link("ma@x"), "Không có tài khoản"))
kk = nd.cap_lai("thukho@congty.com")
kiem("thủ kho kiêm vai Desk: vẫn cấp lại được như trước — mật khẩu + QR MỘT LẦN có hạn",
     kk["lau_dai"] is False and kk["het_han"] and kk["mat_khau"], str(kk))
# vai được thêm SAU khi link đã gửi (ai đó vào Desk gán thêm vai cho QC)
l_truoc = nd.link(QC)
DB["Has Role"].append({"parent": QC, "parenttype": "User", "role": "Accounts User"})
kiem("link đã gửi, rồi tài khoản được gán thêm vai ngoài xưởng trong Desk → LÚC ĐĂNG NHẬP link bị từ chối",
     nd.tim_ma(ma_cua(l_truoc["link"])) == (None, "doi_vai"))
kiem("… và xin xem lại link cũng bị từ chối", *chan(lambda: nd.link(QC), "Accounts User"))
G._dat_vai(QC, ["SX Vao Hop"])
kiem("… gỡ vai đó đi thì link cũ dùng lại được", nd.tim_ma(ma_cua(l_truoc["link"]))[1] == "")

print("\n-- D257: danh sách — cờ từng tài khoản + nhân viên để chọn --")
ds = nd.danh_sach()
dong = {x["user"]: x for x in ds["rows"]}
kiem("đã migrate: co_link = True; chỉ tài khoản của app", ds["co_link"] is True
     and sorted(dong) == sorted(["quanly@x.com", QC, "thukho@congty.com", "hoso@congty.com", t["user"]]), str(sorted(dong)))
kiem("QC: có link, không lý do; gắn đúng hồ sơ nhân viên theo số điện thoại",
     dong[QC]["link"] is True and dong[QC]["khong_link"] is None and dong[QC]["employee"] == "HR-EMP-00020"
     and dong[QC]["bo_phan"] == "Đóng gói - RVHG" and dong[QC]["lan_cuoi"] == "2026-12-10 06:30:00"
     and dong[QC]["luong"] is False and dong[QC]["go_duoc"] is False and dong[QC]["he_thong"] is False
     and dong[QC]["toi"] is False, str(dong[QC]))
kiem("Quản lý (mình): không link + lý do; cờ `toi`", dong["quanly@x.com"]["link"] is False
     and "Quản lý" in dong["quanly@x.com"]["khong_link"] and dong["quanly@x.com"]["toi"] is True)
kiem("thủ kho kiêm vai Desk: không link + kể tên vai; còn vai khác nên gỡ được",
     dong["thukho@congty.com"]["link"] is False and "Stock User" in dong["thukho@congty.com"]["khong_link"]
     and dong["thukho@congty.com"]["go_duoc"] is True and dong["thukho@congty.com"]["roles"] == ["SX Thu Kho"])
nv = {e["employee"]: e for e in ds["nhan_vien"]}
kiem("nhân viên: chỉ người ĐANG LÀM, xếp theo tên", "HR-EMP-00090" not in nv
     and [e["ten"] for e in ds["nhan_vien"]] == sorted(e["ten"] for e in ds["nhan_vien"]) and len(nv) == 10, str(sorted(nv)))
kiem("… chưa có gì + có SĐT → `moi`, số đã chuẩn hoá từ '+84 912 345 678' / '0977.111.222'",
     nv["HR-EMP-00001"]["trang_thai"] == "moi" and nv["HR-EMP-00001"]["sdt"] == "0912345678"
     and nv["HR-EMP-00001"]["user"] is None and nv["HR-EMP-00010"]["sdt"] == "0977111222")
kiem("… hồ sơ không SĐT → `thieu_sdt`", nv["HR-EMP-00002"]["trang_thai"] == "thieu_sdt" and nv["HR-EMP-00002"]["sdt"] == "")
kiem("… đã có tài khoản xưởng → `co`", nv["HR-EMP-00020"]["trang_thai"] == "co" and nv["HR-EMP-00020"]["user"] == QC)
kiem("… có tài khoản xem lương (ô ns_tai_khoan) → `gan`", nv["HR-EMP-00078"]["trang_thai"] == "gan"
     and nv["HR-EMP-00078"]["user"] == LUONG and nv["HR-EMP-00078"]["ghi_chu"] is None)
kiem("… tài khoản xem lương đang khoá → `khong_gan`, nói rõ", nv["HR-EMP-00079"]["trang_thai"] == "khong_gan"
     and "đang bị khoá" in nv["HR-EMP-00079"]["ghi_chu"])
kiem("… số trùng tài khoản kế toán (mobile viết '0933 000 111') → `khong_gan`, kể tên vai",
     nv["HR-EMP-00005"]["trang_thai"] == "khong_gan" and nv["HR-EMP-00005"]["user"] == "ketoan@congty.com"
     and "Accounts User" in nv["HR-EMP-00005"]["ghi_chu"])
kiem("… số trùng tài khoản KHÔNG VAI của portal khác → `khong_gan` (không đụng tài khoản lạ)",
     nv["HR-EMP-00080"]["trang_thai"] == "khong_gan" and "chưa có vai trò nào" in nv["HR-EMP-00080"]["ghi_chu"])
G.KHONG_FIELD.add(("Employee", "ns_tai_khoan"))
DB["Employee"][7]["cell_number"] = ""
kiem("site không có ô ns_tai_khoan (không cài ns): không chết, hồ sơ không SĐT của Thông thành `thieu_sdt`",
     {e["employee"]: e for e in nd.danh_sach()["nhan_vien"]}["HR-EMP-00078"]["trang_thai"] == "thieu_sdt")
DB["Employee"][7]["cell_number"] = "0911 000 111"
kiem("… có SĐT thì vẫn tìm ra tài khoản xem lương theo SỐ → `gan`",
     {e["employee"]: e for e in nd.danh_sach()["nhan_vien"]}["HR-EMP-00078"]["trang_thai"] == "gan")
G.KHONG_FIELD.clear()
G.KHONG_BANG.add("Employee")
kiem("site không có bảng Employee: danh sách vẫn ra, nhân viên rỗng (màn hình lùi về nhập số)",
     nd.danh_sach()["nhan_vien"] == [] and len(nd.danh_sach()["rows"]) == 5)
kiem("… tạo theo hồ sơ thì nói rõ", *chan(lambda: nd.tao_user(employee="HR-EMP-00001"), "không có danh sách nhân viên"))
G.KHONG_BANG.clear()

print("\n-- D257: tạo từ hồ sơ nhân viên --")
n1 = nd.tao_user(employee="HR-EMP-00001", role="SX Vao Hop")
kiem("họ tên + số lấy từ hồ sơ (số viết '+84 912 345 678' → tên đăng nhập 0912345678)",
     n1["ten"] == "Nguyễn Thị Nga" and n1["sdt"] == "0912345678" and n1["user"] == "0912345678@sx.local"
     and vai(n1["user"]) == ["SX Vao Hop"] and n1["mat_khau"] and n1["lau_dai"] is True and n1["gan"] is False, str(n1))
kiem("… tạo lần nữa cho cùng người: chặn (không đẻ tài khoản thứ hai)",
     *chan(lambda: nd.tao_user(employee="HR-EMP-00001", role="SX Ghi So"), "đã có tài khoản xưởng"))
kiem("hồ sơ không có SĐT: dừng, chỉ đường", *chan(lambda: nd.tao_user(employee="HR-EMP-00002"), "chưa có số điện thoại"))
n2 = nd.tao_user(employee="HR-EMP-00002", sdt="0977 999 888", role="SX Bao Ve")
kiem("… nhưng truyền kèm số thì tạo được, tên vẫn lấy từ hồ sơ",
     n2["ten"] == "Trần Văn Bình" and n2["sdt"] == "0977999888" and n2["nhan_role"] == "Bảo vệ")
kiem("nhân viên đã nghỉ: không tạo", *chan(lambda: nd.tao_user(employee="HR-EMP-00090"), "không còn ở trạng thái đang làm"))
kiem("mã nhân viên không có: không tạo", *chan(lambda: nd.tao_user(employee="HR-EMP-99999"), "Không có nhân viên"))
kiem("vai ngoài danh sách: chặn TRƯỚC khi đụng gì", *chan(lambda: nd.tao_user(employee="HR-EMP-00010", role="System Manager"),
                                                         "không cấp được"))
kiem("… nhân viên đó vẫn chưa có tài khoản", get_value("User", {"username": "0977111222"}, "name") is None)
G.them_user("luongcu@ns.local", "Lò Văn Sáu", ["NS Cong Nhan"])
G.them_nv("HR-EMP-00081", "Lò Văn Sáu", "", tk_ns="luongcu@ns.local")
G.them_nv("HR-EMP-00082", "Mai Thị Bảy", "0977 222 333", tk_ns="da-xoa@sx.local")
nv2 = {e["employee"]: e for e in nd.danh_sach()["nhan_vien"]}
kiem("hồ sơ KHÔNG có số nhưng có ô tài khoản xem lương → vẫn `gan` (tìm theo ô đó, không theo số)",
     nv2["HR-EMP-00081"]["trang_thai"] == "gan" and nv2["HR-EMP-00081"]["user"] == "luongcu@ns.local", str(nv2["HR-EMP-00081"]))
h81 = nd.tao_user(employee="HR-EMP-00081")
kiem("… tạo: hỏi lại, xác nhận thì gắn vào ĐÚNG tài khoản đó (không đòi số điện thoại)",
     h81.get("can_xac_nhan") is True and h81["user"] == "luongcu@ns.local"
     and nd.tao_user(employee="HR-EMP-00081", xac_nhan=1)["gan"] is True
     and vai("luongcu@ns.local") == ["NS Cong Nhan", "SX Vao Hop"], str(h81))
kiem("ô tài khoản xem lương trỏ vào tài khoản ĐÃ XOÁ → coi như chưa có: `moi`, không phải `khong_gan`",
     nv2["HR-EMP-00082"]["trang_thai"] == "moi" and nv2["HR-EMP-00082"]["user"] is None, str(nv2["HR-EMP-00082"]))
n82 = nd.tao_user(employee="HR-EMP-00082")
kiem("… tạo mới bình thường theo số của hồ sơ", n82.get("user") == "0977222333@sx.local" and n82["gan"] is False
     and len(n82["mat_khau"]) == 10, str(n82))

print("\n-- D257: người đã có tài khoản xem lương → GẮN thêm vai, không tạo trùng --")
so_user = len(DB["User"])
h = nd.tao_user(employee="HR-EMP-00078", role="SX Vao Hop")
kiem("lần đầu: HỎI LẠI — chưa đổi gì (vai, số tài khoản, mã)",
     h == {"can_xac_nhan": True, "user": LUONG, "sdt": "0911000111", "ten": "Đào Quang Thông", "nhan_role": "QC vào hộp"}
     and vai(LUONG) == ["NS Cong Nhan"] and len(DB["User"]) == so_user
     and not [m for m in DB["SX Ma Dang Nhap"] if m["nguoi_dung"] == LUONG], str(h))
g = nd.tao_user(employee="HR-EMP-00078", role="SX Vao Hop", xac_nhan=1)
kiem("xác nhận: THÊM vai vào chính tài khoản đó — không tạo tài khoản mới, không đổi mật khẩu, có link lâu dài",
     g["user"] == LUONG and g["gan"] is True and g["mat_khau"] is None and vai(LUONG) == ["NS Cong Nhan", "SX Vao Hop"]
     and len(DB["User"]) == so_user and ("User", LUONG, "password") not in G.AUTH and g["lau_dai"] is True
     and nd.tim_ma(ma_cua(g["link"]))[1] == "", str(g))
kiem("… danh sách: dòng của Thông có cờ `luong` (khoá là mất xem lương) và `go_duoc`",
     {x["user"]: x for x in nd.danh_sach()["rows"]}[LUONG]["luong"] is True
     and {x["user"]: x for x in nd.danh_sach()["rows"]}[LUONG]["go_duoc"] is True
     and {x["user"]: x for x in nd.danh_sach()["rows"]}[LUONG]["link"] is True)
G.them_user("0911000333@sx.local", "Ngô Văn Tay", ["NS Cong Nhan"], sdt="0911000333")
h2 = nd.tao_user("0911 000 333", "Tên gõ tay", "SX Ghi So")
kiem("nhập tay số đã có tài khoản xem lương: cũng hỏi lại, báo TÊN CHỦ tài khoản (không phải tên vừa gõ)",
     h2.get("can_xac_nhan") is True and h2["ten"] == "Ngô Văn Tay" and vai("0911000333@sx.local") == ["NS Cong Nhan"])
g2 = nd.tao_user("0911 000 333", "Tên gõ tay", "SX Quan Ly", xac_nhan=1)
kiem("gắn vai Quản lý vào tài khoản xem lương: được, nhưng KHÔNG có link lâu dài (mã một lần)",
     g2["gan"] is True and g2["lau_dai"] is False and vai("0911000333@sx.local") == ["NS Cong Nhan", "SX Quan Ly"])
for ten, ham, chua in [
    ("tài khoản kế toán (theo hồ sơ)", lambda: nd.tao_user(employee="HR-EMP-00005", role="SX Thu Kho", xac_nhan=1), "Accounts User"),
    ("tài khoản kế toán (gõ số)", lambda: nd.tao_user("0933000111", "X", "SX Thu Kho", xac_nhan=1), "Accounts User"),
    ("tài khoản không vai của portal khác", lambda: nd.tao_user("0944000555", "X", "SX Vao Hop", xac_nhan=1), "chưa có vai trò nào"),
    ("tài khoản xem lương đang khoá", lambda: nd.tao_user(employee="HR-EMP-00079", role="SX Vao Hop", xac_nhan=1), "đang bị khoá"),
]:
    kiem(f"KHÔNG gắn vào {ten} — kể cả khi đã 'xác nhận'", *chan(ham, chua))
kiem("… vai của các tài khoản đó không đổi", vai("ketoan@congty.com") == ["Accounts User"] and vai("0944000555@cus.local") == []
     and vai("0911000222@sx.local") == ["NS Cong Nhan"])
G.them_user("hosoluong@x", "Lương Theo Hồ Sơ", ["NS Cong Nhan"], sdt="0911000444", ho_so=["Công nhân"])
G.HO_SO["Công nhân"] = ["NS Cong Nhan"]
kiem("tài khoản nhận vai theo Hồ sơ vai trò: Frappe đặt lại vai mỗi lần lưu → vai vừa thêm biến mất → BÁO, không nói 'xong'",
     *chan(lambda: nd.tao_user("0911000444", "X", "SX Vao Hop", xac_nhan=1), "Hồ sơ vai trò"))

print("\n-- D257: đổi vai trò --")
v = nd.doi_vai_tro(QC, ["SX Vao Hop", "SX Thu Kho"])
kiem("thêm vai: tài khoản giữ cả hai, nhãn tiếng Việt", vai(QC) == ["SX Thu Kho", "SX Vao Hop"]
     and v["nhan_role"] == "Thủ kho, QC vào hộp" and v["roles"] == ["SX Thu Kho", "SX Vao Hop"], str(v))
nd.doi_vai_tro(QC, '["SX Ghi So"]')
kiem("đặt lại (chuỗi JSON như Frappe gửi): bỏ cái thừa, thêm cái thiếu", vai(QC) == ["SX Ghi So"])
nd.doi_vai_tro(LUONG, ["SX Ghi So"])
kiem("vai ngoài app (xem phiếu lương) KHÔNG bị đụng", vai(LUONG) == ["NS Cong Nhan", "SX Ghi So"])
l_qc = nd.link(QC)
nd.doi_vai_tro(QC, ["SX Ghi So", "SX Quan Ly"])
kiem("thêm vai Quản lý: link một chạm đã gửi bị XOÁ — link cũ không mở được tài khoản Quản lý",
     nd.tim_ma(ma_cua(l_qc["link"])) == (None, "sai")
     and not [m for m in DB["SX Ma Dang Nhap"] if m["nguoi_dung"] == QC and m.get("lau_dai")])
nd.doi_vai_tro(QC, ["SX Vao Hop"])
kiem("bỏ vai Quản lý: lại xin được link (link MỚI, không hồi sinh link cũ)",
     nd.link(QC)["link"] != l_qc["link"] and nd.tim_ma(ma_cua(l_qc["link"]))[1] == "sai")
kiem("không vai nào: chặn, chỉ đường Khoá", *chan(lambda: nd.doi_vai_tro(QC, []), "ít nhất một vai trò"))
kiem("vai ngoài danh sách (System Manager): chặn", *chan(lambda: nd.doi_vai_tro(QC, ["SX Vao Hop", "System Manager"]), "không cấp được"))
kiem("… vai của QC không đổi sau hai lần bị chặn", vai(QC) == ["SX Vao Hop"])
kiem("tự đổi vai của chính mình: chặn (lỡ bỏ vai Quản lý là tự khoá ngoài cửa)",
     *chan(lambda: nd.doi_vai_tro("quanly@x.com", ["SX Ghi So"]), "chính mình"))
kiem("tài khoản không thuộc app: chặn", *chan(lambda: nd.doi_vai_tro("ketoan@congty.com", ["SX Thu Kho"]), "không thuộc app"))
kiem("… kế toán không lỡ được gán vai xưởng", vai("ketoan@congty.com") == ["Accounts User"])
kiem("tài khoản nhận vai theo Hồ sơ vai trò: báo rõ phải đổi trong Desk",
     *chan(lambda: nd.doi_vai_tro("hoso@congty.com", ["SX Thu Kho", "SX Ghi So"]), "Hồ sơ vai trò"))

print("\n-- D257: gỡ khỏi xưởng --")
l_luong = nd.link(LUONG)
G.PHIEN.clear()
kq = nd.go(LUONG)
kiem("tài khoản dùng chung: bỏ MỌI vai xưởng, giữ vai xem lương, tài khoản vẫn bật, link xưởng chết",
     kq == {"user": LUONG, "da_go": True} and vai(LUONG) == ["NS Cong Nhan"] and get_value("User", LUONG, "enabled") == 1
     and nd.tim_ma(ma_cua(l_luong["link"]))[1] == "sai" and LUONG not in {x["user"] for x in nd.danh_sach()["rows"]})
kiem("… gỡ xong thì gắn lại được (không kẹt)", nd.tao_user(employee="HR-EMP-00078", role="SX Vao Hop", xac_nhan=1)["gan"] is True)
kiem("tài khoản CHỈ có vai xưởng: không gỡ (để lại tài khoản không vai, không ai quản) — chỉ đường Khoá",
     *chan(lambda: nd.go(QC), "bấm Khoá"))
kiem("… vai còn nguyên", vai(QC) == ["SX Vao Hop"])
kiem("tự gỡ mình: chặn", *chan(lambda: nd.go("quanly@x.com"), "chính mình"))
kiem("tài khoản ngoài app: chặn", *chan(lambda: nd.go("ketoan@congty.com"), "không thuộc app"))
kiem("thủ kho kiêm Stock User: gỡ được, vai Desk giữ nguyên", nd.go("thukho@congty.com")["da_go"] is True
     and vai("thukho@congty.com") == ["Stock User"])

print("\n-- D257: cửa đăng nhập bằng mã (sx.api.dangnhap.vao) --")
G.nap()
kiem("chỉ nhận POST, cho khách gọi, có giới hạn lượt thử",
     dn.vao.cho_khach is True and dn.vao.cach_goi == ["POST"] and dn.vao.gioi_han == (120, 600), str(dn.vao.__dict__))
lk = nd.link(QC)
k_qc = ma_cua(lk["link"])
G.la("Guest")
G.PHIEN.clear()
kq = dn.vao(k_qc)
kiem("khách + link đúng: đăng nhập ĐÚNG tài khoản của link, chuyển sang /sx, ghi một lượt dùng",
     kq == {"ok": True, "chuyen": "/sx"} and G.PHIEN == [("vao", QC)] and G.frappe.session.user == QC
     and DB["SX Ma Dang Nhap"][0]["so_lan"] == 1, str((kq, G.PHIEN)))
G.PHIEN.clear()
kq = dn.vao(k_qc)
kiem("máy ĐANG đăng nhập đúng tài khoản đó: vào thẳng, không đăng nhập lại, không đếm thêm",
     kq == {"ok": True, "chuyen": "/sx"} and G.PHIEN == [] and DB["SX Ma Dang Nhap"][0]["so_lan"] == 1)
G.la("quanly@x.com")
G.PHIEN.clear()
kq = dn.vao(k_qc)
kiem("máy đang đăng nhập tài khoản KHÁC (quản lý bấm thử): HỎI, chưa làm gì — không đăng nhập, không đăng xuất",
     kq == {"can_doi": True, "dang_dung": "Chị Quản Lý", "ten": "Hoàng Thị Quyên"} and G.PHIEN == []
     and G.frappe.session.user == "quanly@x.com" and DB["SX Ma Dang Nhap"][0]["so_lan"] == 1, str(kq))
kq = dn.vao(k_qc, doi=1)
kiem("đồng ý đổi: chỉ bỏ PHIÊN TRÊN MÁY NÀY của tài khoản đang dùng rồi mới vào",
     kq == {"ok": True, "chuyen": "/sx"} and G.PHIEN == [("xoa_phien", "sid-quanly@x.com", "quanly@x.com"), ("vao", QC)]
     and DB["SX Ma Dang Nhap"][0]["so_lan"] == 2, str(G.PHIEN))
for ten, k, chua in [("mã sai", "khong-phai-ma", "không đúng"), ("thiếu mã", "", "thiếu mã"), ("mã None", None, "thiếu mã")]:
    G.la("Guest")
    G.PHIEN.clear()
    dung, ct = chan(lambda: dn.vao(k), chua, G.AuthenticationError)
    kiem(f"{ten}: 401 + đúng câu, KHÔNG đăng nhập ai", dung and G.PHIEN == [] and G.frappe.session.user == "Guest", ct)
G.la("quanly@x.com")
nd.bat_tat(QC, 0)
G.la("Guest")
G.PHIEN.clear()
kiem("tài khoản đang khoá: 401, không đăng nhập (login_as của Frappe KHÔNG tự kiểm khoá — phải chặn ở đây)",
     chan(lambda: dn.vao(k_qc), "đang bị khoá", G.AuthenticationError)[0] and G.PHIEN == [])
G.la("quanly@x.com")
nd.bat_tat(QC, 1)
DB["Has Role"].append({"parent": QC, "parenttype": "User", "role": "SX Quan Ly"})
G.la("Guest")
G.PHIEN.clear()
kiem("link cũ + tài khoản đã thành Quản lý (gán trong Desk): 401, không đăng nhập",
     chan(lambda: dn.vao(k_qc), "đổi vai trò", G.AuthenticationError)[0] and G.PHIEN == [])
G._dat_vai(QC, ["SX Vao Hop"])
# mã một lần của Quản lý qua cùng cửa
G.la("quanly@x.com")
G.them_user("ql2@x.com", "Anh Quản Lý Hai", ["SX Quan Ly"], sdt="0900000002")
m1 = ma_cua(nd.cap_lai("ql2@x.com")["link"])
kq = dn.vao(m1)
kiem("mã MỘT LẦN, máy đang đăng nhập người khác: hỏi — và mã CHƯA bị đốt",
     kq.get("can_doi") is True and nd.tim_ma(m1)[1] == "")
G.la("Guest")
kq = dn.vao(m1)
kiem("mã một lần: khách quét → vào đúng tài khoản; quét lần hai → 401 'đã được dùng'",
     kq == {"ok": True, "chuyen": "/sx"} and G.frappe.session.user == "ql2@x.com"
     and chan(lambda: (G.la("Guest"), dn.vao(m1)), "đã được dùng", G.AuthenticationError)[0])
G.la("quanly@x.com")
m2 = ma_cua(nd.cap_lai("ql2@x.com")["link"])
G.la("ql2@x.com")
kiem("mã một lần, máy đang đăng nhập CHÍNH tài khoản đó: vào thẳng, mã còn nguyên cho lần sau",
     dn.vao(m2) == {"ok": True, "chuyen": "/sx"} and nd.tim_ma(m2)[1] == "")
G.BAY_GIO["t"] = datetime.datetime(2027, 1, 5, 8, 0, 0)
G.la("Guest")
kiem("mã một lần quá 14 ngày: 401 'hết hạn'", chan(lambda: dn.vao(m2), "hết hạn", G.AuthenticationError)[0])
kiem("… còn link lâu dài thì không có hạn", dn.vao(k_qc) == {"ok": True, "chuyen": "/sx"})

print("\n-- D257: trang /vao chỉ là khung — không đọc mã, không đăng nhập --")
G.nap()
G.la("Guest")
G.frappe.form_dict = G.D({"k": ma_cua(nd.cap_link(QC)["link"])})
G.PHIEN.clear()
ctx = G.VAO.get_context(G.D())
kiem("khách mở trang (hoặc Zalo dựng ô xem trước): KHÔNG ai được đăng nhập, không token",
     G.PHIEN == [] and ctx.csrf_token == "" and ctx.no_cache == 1 and G.frappe.session.user == "Guest"
     and DB["SX Ma Dang Nhap"][0].get("so_lan") == 0, str(ctx))
G.la("quanly@x.com")
ctx = G.VAO.get_context(G.D())
kiem("máy đang đăng nhập: bơm CSRF token của phiên đó để POST được", ctx.csrf_token == "csrf-quanly@x.com" and G.PHIEN == [])
html = open("sx/www/vao.html", encoding="utf-8").read()
kiem("trang tự chứa: không kế thừa web.html, không tải gì từ máy chủ khác, referrer no-referrer, không cho máy tìm kiếm",
     "{% extends" not in html and "</body>" in html and 'content="no-referrer"' in html and "noindex" in html
     and "src=" not in html and "href=\"http" not in html and "@import" not in html)
kiem("… POST mã về sx.api.dangnhap.vao kèm CSRF; Jinja chỉ ở đúng một chỗ (token)",
     "/api/method/sx.api.dangnhap.vao" in html and "method: 'POST'" in html and "X-Frappe-CSRF-Token" in html
     and html.count("{{") == 1 and "{%" not in html and "{#" not in html)

print("\n-- cổng: người không phải quản lý bị chặn ở MỌI method — thử trên đích hợp lệ --")
G.nap()
lk = nd.link(QC)
G.them_user("ghiso@x", "Người Ghi Sổ", ["SX Ghi So"], sdt="0900000003")
ds_method = [
    ("danh_sach", lambda: nd.danh_sach()),
    ("tao_user (nhập số)", lambda: nd.tao_user("0900111222", "Ai Đó", "SX Vao Hop")),
    ("tao_user (hồ sơ)", lambda: nd.tao_user(employee="HR-EMP-00010")),
    ("tao_user (gắn)", lambda: nd.tao_user(employee="HR-EMP-00078", xac_nhan=1)),
    ("cap_lai", lambda: nd.cap_lai("ghiso@x")),
    ("link", lambda: nd.link("ghiso@x")),
    ("doi_link", lambda: nd.doi_link("ghiso@x")),
    ("bat_tat", lambda: nd.bat_tat("ghiso@x", 0)),
    ("doi_vai_tro", lambda: nd.doi_vai_tro("ghiso@x", ["SX Vao Hop"])),
    ("go", lambda: nd.go("thukho@congty.com")),
    ("goi_y_ten", lambda: nd.goi_y_ten("0912345678")),
]
anh = (len(DB["User"]), len(DB["Has Role"]), len(DB["SX Ma Dang Nhap"]), dict(G.AUTH))
for nguoi, ten_nguoi in [(QC, "QC vào hộp"), ("thukho@congty.com", "thủ kho"), ("ketoan@congty.com", "kế toán"),
                         ("Guest", "khách")]:
    G.la(nguoi)
    sot = [ten for ten, ham in ds_method if not chan(ham, "không có quyền", G.PermissionError_)[0]]
    kiem(f"{ten_nguoi}: cả {len(ds_method)} lối đều 403", not sot, ", ".join(sot))
G.la("quanly@x.com")
kiem("… và không lối nào kịp ghi gì trước khi bị chặn",
     anh == (len(DB["User"]), len(DB["Has Role"]), len(DB["SX Ma Dang Nhap"]), dict(G.AUTH)))
hong_ql = [(ten, chan(ham)[1]) for ten, ham in ds_method]
kiem("quản lý thì cả 11 lối đều chạy (bài trên không xanh nhờ đích sai)",
     all(ct == "KHÔNG bị chặn" for _ten, ct in hong_ql), str([x for x in hong_ql if x[1] != "KHÔNG bị chặn"][:3]))

print("NGUOIDUNG-FAIL ({} ca)".format(hong) if hong else "NGUOIDUNG-OK")
sys.exit(1 if hong else 0)
