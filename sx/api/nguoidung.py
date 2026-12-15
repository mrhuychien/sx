"""Tạo tài khoản portal cho QC bằng SỐ ĐIỆN THOẠI (D81).

Xưởng không có email. Bắt mỗi công nhân lập một hộp thư chỉ để đăng nhập là bắt một
việc không ai làm, nên tài khoản định danh bằng số điện thoại: số đó vừa là tên đăng
nhập, vừa là thứ họ vốn đã nhớ. Frappe bắt buộc User phải có email, nên email được
sinh ra từ chính số đó (`0912345678@<tên miền>`) — chỉ để cho đủ chỗ, không ai gửi
thư tới đó.

═══ MẬT KHẨU VÀ QR ĐĂNG NHẬP ═══
Thẻ in ra có ba thứ: số điện thoại (tên đăng nhập), mật khẩu, và một QR đăng nhập.
  · QR = đường vào NHANH cho lần đầu: quét là vào thẳng portal, không phải gõ gì.
  · Mật khẩu = đường vào LÂU DÀI, dùng mãi.
QR chỉ dùng ĐƯỢC MỘT LẦN và có hạn. Tờ giấy có QR đăng nhập là giấy tờ tuỳ thân: rơi
ra ngoài thì ai nhặt được cũng vào được. Một lần + có hạn giới hạn thiệt hại, và còn
để lại dấu — QC bảo "quét không vào" nghĩa là có người quét trước rồi.
Quét xong mà máy mất phiên thì QC đăng nhập bằng số điện thoại + mật khẩu, hoặc quản
lý cấp QR mới.

═══ LINK ĐĂNG NHẬP MỘT CHẠM (D257) — làm như màn Tài khoản của app ns ═══
In thẻ rồi đưa tận tay là việc của một xưởng có máy in cạnh quản lý. Thực tế quản lý gửi Zalo. Từ D257:
  · Tài khoản CHỈ CÓ VAI Ở XƯỞNG (QC, ghi sổ, thủ kho… — không phải Quản lý, không kiêm vai nào ngoài app; kèm vai xem
    phiếu lương "NS Cong Nhan" thì vẫn được) có một LINK / QR DÙNG NHIỀU LẦN: bấm là vào /sx. Quản lý xem lại đúng link
    đó bất cứ lúc nào (chép gửi Zalo, in thẻ), nên mã lưu thêm bản MÃ HOÁ (ô Password → bảng __Auth) cạnh bản băm để tra.
  · Lộ link / gửi nhầm → "Đổi link": link cũ chết ngay + đăng xuất mọi máy, mật khẩu giữ nguyên. Mất hết → "Cấp lại":
    mật khẩu mới + link mới. Khoá tài khoản → link không vào được.
  · Tài khoản Quản lý và tài khoản kiêm vai ngoài xưởng KHÔNG BAO GIỜ có link lâu dài (link = mật khẩu: ai cầm link là
    vào được mọi thứ tài khoản đó mở được) — vẫn như trước: mật khẩu + QR một lần. Kiểm lại LÚC ĐĂNG NHẬP, không tin
    lúc cấp (vai có thể được thêm sau).
  · Chọn người từ danh sách NHÂN VIÊN (họ tên + số điện thoại lấy từ hồ sơ), tạo một lượt nhiều người. Số đã có tài
    khoản xem phiếu lương (app ns tạo) → GẮN THÊM vai xưởng vào chính tài khoản đó (hỏi lại trước) thay vì báo "số đã
    có tài khoản" rồi bắt vào Desk. Chỉ gắn vào tài khoản xem lương; tài khoản có vai khác thì không đụng.
  · Đổi vai trò, gỡ vai xưởng khỏi tài khoản dùng chung — ngay tại màn này.
Trang /vao không đăng nhập bằng GET nữa (Zalo tự mở link để dựng ô xem trước — GET là đốt mất mã một lần, hoặc trao
phiên cho máy chủ của app chat): trang chỉ là khung, máy người dùng POST mã về sx.api.dangnhap.vao.

═══ CHỈ TẠO ĐƯỢC ROLE CỦA APP NÀY ═══
Danh sách role gán được bị đóng cứng trong ROLE_CHO_PHEP. Quản lý xưởng tạo được QC,
thủ kho, người ghi sổ — KHÔNG tạo được System Manager. Một màn "tạo user" mà gán được
role tuỳ ý là một cửa leo thang quyền, dù người bấm là ai.

═══ KIỂU TÀI KHOẢN (D197) ═══
Frappe tự tính kiểu tài khoản mỗi lần lưu User (User.set_system_user): có role nào vào
được Desk thì System User, không thì Website User. Role SX ở xưởng (trừ Quản lý) không
vào Desk, nên tài khoản của QC, thủ kho, ghi sổ… là WEBSITE USER — vẫn dùng portal /sx
bình thường. Danh sách vì thế lọc theo ROLE của app, KHÔNG lọc theo kiểu tài khoản (lọc
System User là bỏ sót đúng những người cần quản lý nhất).
"""

import hashlib
import re
import secrets

import frappe
from frappe import _
from frappe.utils import add_days, cint, get_url, now_datetime

from sx.config.roles import (BAO_VE, CO_DIEN, GHI_SO, HANH_CHINH, QC, QC_GOI, QC_TET, QUAN_LY, THU_KHO,
                             VAO_HOP, guard_card)

# Role gán được từ màn này. QUAN_LY có trong danh sách vì xưởng cần người thay ca,
# nhưng không có role nào của Frappe lõi — xem docstring.
# W42 (D171, C24): Cơ điện, Hành chính – Văn thư, Bảo vệ — đọc tài liệu được phân phối (W43: ghi sổ).
ROLE_CHO_PHEP = {
    VAO_HOP: "QC vào hộp",
    GHI_SO: "Ghi sổ",
    THU_KHO: "Thủ kho",
    QC_TET: "QC vào hộp Tết",
    QUAN_LY: "Quản lý",
    CO_DIEN: "Cơ điện",
    HANH_CHINH: "Hành chính – Văn thư",
    BAO_VE: "Bảo vệ",
    # D197: QC chế biến / QC đóng gói (module QC) cũng là người ở xưởng, không vào Desk — trước đây phải tạo tay trên
    # Desk và không hiện ở danh sách này.
    QC: "QC chế biến",
    QC_GOI: "QC đóng gói",
}

# D257 ── link đăng nhập lâu dài ──
# Vai ở xưởng: tài khoản chỉ gồm các vai này mới có link một chạm. Quản lý đứng ngoài — vai đó mở được mọi màn, kể cả
# chính màn cấp tài khoản này.
ROLE_XUONG = frozenset(r for r in ROLE_CHO_PHEP if r != QUAN_LY)
# Vai "đi kèm vô hại": công nhân xem phiếu lương của CHÍNH MÌNH (app ns). Tên vai của app khác — chỉ là một chuỗi, site
# không cài ns thì không ai giữ vai này.
ROLE_KEM = frozenset({"NS Cong Nhan"})
TK_HE_THONG = ("Administrator", "Guest")
DT_MA = "SX Ma Dang Nhap"
TRANG_VAO = "/vao"
# Ô của app ns trên hồ sơ nhân viên: tài khoản xem lương của người đó (đọc mềm — có thì dùng, không thì tìm theo SĐT).
F_TK_NS = "ns_tai_khoan"

# Mã QR sống bao lâu. Đủ để in thẻ hôm nay, phát cho ca sau; không đủ để một tờ giấy
# rơi trong xưởng ba tháng vẫn còn mở được cửa.
SO_NGAY_MA = 14

# Bỏ 0 O o, 1 l I i: mật khẩu này người ta CHÉP TAY từ tờ giấy, đọc nhầm một ký tự
# là gọi điện hỏi lại quản lý.
#
# Viết THẲNG từng bảng chữ, không dựng bằng .upper()/.lower() từ một chuỗi chung:
# .lower() của "…KLM…" đẻ lại đúng chữ `l` vừa loại ra. Đã dính thật lúc viết hàm này,
# và bài test bắt được.
CHU_HOA = "ABCDEFGHJKLMNPQRSTUVWXYZ"      # không I, không O
CHU_THUONG = "abcdefghjkmnpqrstuvwxyz"    # không i, không l, không o
CHU_SO = "23456789"                       # không 0, không 1
KHO_KY_TU = CHU_HOA + CHU_THUONG + CHU_SO


def _ten_mien():
    """Tên miền ghép vào email giả. Lấy từ SX Settings nếu có khai."""
    from sx.utils import get_settings

    tm = (get_settings().get("ten_mien_user") or "").strip().lstrip("@")
    return tm or "sx.local"


def _so_long(sdt):
    """SĐT về dạng 0xxxxxxxxx; không hợp lệ → None (KHÔNG throw) — để so với số ghi trên hồ sơ / tài khoản sẵn có."""
    so = re.sub(r"[^0-9+]", "", str(sdt or ""))
    if so.startswith("+84"):
        so = "0" + so[3:]
    elif so.startswith("84") and len(so) >= 11:
        so = "0" + so[2:]
    so = so.lstrip("+")
    return so if re.fullmatch(r"0\d{9,10}", so) else None


def chuan_sdt(sdt):
    """Chuẩn hoá số điện thoại VN về dạng 0xxxxxxxxx, hoặc throw.

    Nhận cả '+84 912 345 678', '84912345678', '0912.345.678' — người ta lưu danh bạ
    mỗi người một kiểu, mà cùng một người thì phải ra cùng một tài khoản.
    """
    so = _so_long(sdt)
    if not so:
        frappe.throw(
            _("Số điện thoại '{0}' không hợp lệ. Cần 10 số bắt đầu bằng 0 "
              "(ví dụ 0912345678).").format(sdt)
        )
    return so


def mat_khau_moi(n=10):
    """Mật khẩu ngẫu nhiên ĐỌC ĐƯỢC: có đủ chữ hoa/thường/số, không có ký tự dễ nhìn
    nhầm, và không có ký tự đặc biệt (bàn phím điện thoại phải chuyển bảng mới gõ)."""
    rd = secrets.SystemRandom()
    # Ép có đủ ba loại rồi mới bốc phần còn lại: bốc ngẫu nhiên trơn thì thỉnh thoảng
    # ra mật khẩu toàn chữ thường, và chính sách mật khẩu của site có thể chặn.
    ds = [rd.choice(CHU_HOA), rd.choice(CHU_THUONG), rd.choice(CHU_SO)]
    ds += [rd.choice(KHO_KY_TU) for _ in range(max(0, n - len(ds)))]
    rd.shuffle(ds)
    return "".join(ds)


def _bam(ma):
    return hashlib.sha256(str(ma).encode("utf-8")).hexdigest()


def _kiem_quyen():
    """Chỉ quản lý xưởng. guard_card đã cho super roles đi qua."""
    guard_card("nguoidung")


def _email_cua(sdt):
    return f"{sdt}@{_ten_mien()}"


def _moi_user():
    """Mọi tài khoản thật của site (trừ Administrator / Guest) — đủ cột để dựng danh sách và tra theo số điện thoại."""
    return frappe.get_all(
        "User",
        filters={"name": ("not in", list(TK_HE_THONG))},
        fields=["name", "full_name", "username", "mobile_no", "enabled", "last_login", "user_type"],
        order_by="full_name asc",
        limit_page_length=0,
    )


def _ban_do_so(users):
    """{số điện thoại đã chuẩn hoá: tài khoản}. Tin theo thứ tự: tên đăng nhập → ô Mobile No (viết kiểu nào cũng nhận:
    "+84 912…", "0912.345.678" — tài khoản tạo tay trên Desk) → email giả <số>@<tên miền> của app này."""
    ra = {}
    duoi = "@" + _ten_mien()
    for lay in (lambda u: u.get("username"), lambda u: u.get("mobile_no"),
                lambda u: u.get("name")[:-len(duoi)] if str(u.get("name") or "").endswith(duoi) else None):
        for u in users:
            so = _so_long(lay(u))
            if so:
                ra.setdefault(so, u.get("name"))
    return ra


def _tim_user(sdt):
    """Tài khoản sẵn có của số điện thoại này (xem _ban_do_so)."""
    return _ban_do_so(_moi_user()).get(sdt)


def _roles_cua(users=None):
    """{tài khoản: {vai,...}} — vai GÁN TRỰC TIẾP (Has Role của User), không tính All / Guest / Desk User Frappe tự cộng.
    `users` bỏ trống = mọi tài khoản."""
    loc = {"parenttype": "User"}
    if users is not None:
        if not users:
            return {}
        loc["parent"] = ("in", list(users))
    ra = {u: set() for u in (users or [])}
    for r in frappe.get_all("Has Role", filters=loc, fields=["parent", "role"], limit_page_length=0):
        ra.setdefault(r.parent, set()).add(r.role)
    return ra


def _nhan(roles):
    return ", ".join(ROLE_CHO_PHEP[r] for r in sorted(roles) if r in ROLE_CHO_PHEP)


# ───────────────────────────────────────── ai được có link lâu dài ──


def duoc_link(user, roles=None):
    """Tài khoản này được có LINK ĐĂNG NHẬP LÂU DÀI không: giữ ít nhất một vai ở xưởng và KHÔNG giữ vai nào ngoài
    (vai xưởng + vai xem phiếu lương). Quản lý, System Manager, tài khoản kiêm vai kế toán / kho ERPNext… → không.

    Hỏi ở HAI chỗ: lúc cấp link và lúc đăng nhập (sx.api.dangnhap.vao) — vai có thể được thêm sau khi link đã gửi."""
    if not user or user in TK_HE_THONG:
        return False
    if roles is None:
        roles = _roles_cua([user]).get(user, set())
    return bool(roles & ROLE_XUONG) and roles <= (ROLE_XUONG | ROLE_KEM)


def ly_do_khong_link(roles):
    """Câu nói cho quản lý vì sao tài khoản này không có link một chạm (None = có)."""
    if QUAN_LY in roles:
        return _("Tài khoản Quản lý không có link đăng nhập một chạm — đăng nhập bằng số điện thoại + mật khẩu.")
    ngoai = sorted(roles - ROLE_XUONG - ROLE_KEM)
    if ngoai:
        return _("Tài khoản còn vai trò ngoài xưởng ({0}) nên không có link đăng nhập một chạm — đăng nhập bằng "
                 "mật khẩu đang dùng.").format(", ".join(ngoai))
    if not (roles & ROLE_XUONG):
        return _("Tài khoản không giữ vai trò nào ở xưởng.")
    return None


def _co_cot_link():
    """Site đã migrate các ô link lâu dài của SX Ma Dang Nhap chưa (D257). Chưa → mọi chỗ lùi về QR một lần như trước,
    không chết màn Tài khoản chỉ vì deploy quên migrate."""
    try:
        return bool(frappe.db.has_column(DT_MA, "lau_dai"))
    except Exception:
        return False


# ─────────────────────────────────────────────── cấp mã đăng nhập ──


def dia_chi(ma):
    return f"{get_url()}{TRANG_VAO}?k={ma}"


def _cap_ma(user):
    """Sinh mã MỘT LẦN, lưu BĂM, trả link đầy đủ để nhét vào QR.

    Huỷ mọi mã cũ CHƯA DÙNG của người này (kể cả link lâu dài): cấp thẻ mới mà thẻ cũ vẫn mở được cửa thì
    thu hồi thẻ cũ không còn nghĩa gì.
    """
    _xoa_ma(user, chi_chua_dung=True)
    ma = secrets.token_urlsafe(32)
    het = add_days(now_datetime(), SO_NGAY_MA)
    doc = frappe.get_doc({
        "doctype": DT_MA,
        "nguoi_dung": user,
        "ma_bam": _bam(ma),
        "het_han": het,
        "nguoi_tao": frappe.session.user,
    })
    doc.flags.ignore_permissions = True
    doc.insert()
    return {"link": dia_chi(ma), "het_han": str(het), "lau_dai": False}


def cap_link(user, moi=False):
    """Link LÂU DÀI của `user`: {link, lau_dai, moi, so_lan, lan_cuoi}. Người gọi đã kiểm quyền VÀ đã hỏi duoc_link.

    Đã có và không đòi mới → trả ĐÚNG link cũ (thẻ đã in, tin Zalo đã gửi vẫn dùng được). `moi=True` (đổi link, cấp
    lại mật khẩu) hoặc bản mã hoá không đọc lại được (đổi encryption_key của site) → mã mới, mã cũ chết ngay."""
    ten = frappe.db.get_value(DT_MA, {"nguoi_dung": user, "lau_dai": 1}, "name")
    if ten and not moi:
        from frappe.utils.password import get_decrypted_password

        ma = get_decrypted_password(DT_MA, ten, "ma", raise_exception=False)
        if ma:
            cu = frappe.db.get_value(DT_MA, ten, ["so_lan", "lan_cuoi"], as_dict=True) or {}
            return {"link": dia_chi(ma), "lau_dai": True, "moi": False, "het_han": None,
                    "so_lan": cint(cu.get("so_lan")), "lan_cuoi": str(cu.get("lan_cuoi")) if cu.get("lan_cuoi") else None}
    _xoa_ma(user, chi_chua_dung=True)        # link cũ + mã một lần chưa quét: một người một đường vào
    ma = secrets.token_urlsafe(24)
    doc = frappe.get_doc({
        "doctype": DT_MA,
        "nguoi_dung": user,
        "ma_bam": _bam(ma),
        "ma": ma,
        "lau_dai": 1,
        "so_lan": 0,
        "nguoi_tao": frappe.session.user,
    })
    doc.flags.ignore_permissions = True
    doc.insert()
    return {"link": dia_chi(ma), "lau_dai": True, "moi": True, "het_han": None, "so_lan": 0, "lan_cuoi": None}


def _cap(user, moi=False):
    """Đường vào bằng QR của `user`: đủ điều kiện → link lâu dài; không (Quản lý, kiêm vai ngoài, site chưa migrate)
    → mã một lần như trước D257."""
    if _co_cot_link() and duoc_link(user):
        return cap_link(user, moi=moi)
    return _cap_ma(user)


def _xoa_ma(user, chi_chua_dung=False):
    """Xoá mã của một người. Xoá từng doc chứ không db.delete với bộ lọc 'is not set':
    dạng lọc đó chỉ chắc chắn chạy ở get_all. Link lâu dài không bao giờ có da_dung_luc nên `chi_chua_dung` cũng
    xoá nó — chỉ mã một lần ĐÃ quét được giữ lại làm dấu vết."""
    loc = {"nguoi_dung": user}
    if chi_chua_dung:
        loc["da_dung_luc"] = ("is", "not set")
    for ten in frappe.get_all(DT_MA, filters=loc, pluck="name"):
        frappe.delete_doc(DT_MA, ten, force=True, ignore_permissions=True)


def tim_ma(ma):
    """Tra mã trong QR / link, KHÔNG đánh dấu gì. Trả ({ten, user, lau_dai}, "") hoặc (None, lý do).

    Lý do để trang /vao nói đúng chuyện gì đã xảy ra, vì "mã sai" và "mã đã có người quét" dẫn tới hai việc khác
    nhau. Mọi điều kiện kiểm LẠI ở đây, lúc dùng — không tin lúc cấp."""
    ma = str(ma or "").strip()
    if not ma:
        return None, "trong"
    if len(ma) > 200:
        return None, "sai"
    ten = frappe.db.get_value(DT_MA, {"ma_bam": _bam(ma)}, "name")
    if not ten:
        return None, "sai"
    doc = frappe.get_doc(DT_MA, ten)
    lau_dai = bool(cint(doc.get("lau_dai")))
    if not lau_dai:
        if doc.da_dung_luc:
            return None, "da_dung"
        if doc.het_han and now_datetime() > doc.het_han:
            return None, "het_han"
    if not cint(frappe.db.get_value("User", doc.nguoi_dung, "enabled")):
        return None, "khoa"
    if lau_dai and not duoc_link(doc.nguoi_dung):
        return None, "doi_vai"
    return {"ten": ten, "user": doc.nguoi_dung, "lau_dai": lau_dai}, ""


def ghi_dung(ban_ghi):
    """Ghi nhận một lần vào bằng mã: mã một lần → ĐÁNH DẤU ĐÃ DÙNG (chết luôn); link lâu dài → đếm lượt + lần cuối."""
    if ban_ghi["lau_dai"]:
        so = cint(frappe.db.get_value(DT_MA, ban_ghi["ten"], "so_lan")) + 1
        frappe.db.set_value(DT_MA, ban_ghi["ten"], {"so_lan": so, "lan_cuoi": now_datetime()},
                            update_modified=False)
    else:
        frappe.db.set_value(DT_MA, ban_ghi["ten"], "da_dung_luc", now_datetime(), update_modified=False)


def doi_ma_lay_user(ma):
    """Đổi mã lấy user và ghi nhận đã dùng (tim_ma + ghi_dung). Sai / hết hạn → (None, lý do)."""
    ban_ghi, ly_do = tim_ma(ma)
    if not ban_ghi:
        return None, ly_do
    ghi_dung(ban_ghi)
    return ban_ghi["user"], ""


def _dang_xuat_het(user):
    """Đăng xuất mọi máy của `user` (phiên Frappe sống tới hết hạn nếu không tự xoá). Tự cấp lại cho chính mình thì
    giữ phiên đang bấm — không thì quản lý vừa thấy mật khẩu mới đã bị văng ra."""
    from frappe.sessions import clear_sessions

    clear_sessions(user=user, keep_current=(user == frappe.session.user), force=True)


# ───────────────────────────────────────────────── hồ sơ nhân viên ──


def _co_nhan_vien():
    try:
        return bool(frappe.db.table_exists("Employee"))
    except Exception:
        return False


def _cot_nv():
    meta = frappe.get_meta("Employee")
    return ["name", "employee_name", "department", "status"] + [
        c for c in ("cell_number", F_TK_NS) if meta.has_field(c)]


def _tk_cua_nv(e, theo_so, co):
    """Tài khoản phần mềm của một nhân viên: ô tài khoản xem lương của app ns (nếu site có và tài khoản còn tồn tại),
    không thì tài khoản mang số điện thoại ghi trên hồ sơ."""
    tk = e.get(F_TK_NS)
    if tk and tk in co:
        return tk
    return theo_so.get(_so_long(e.get("cell_number")))


def _khong_gan(user, roles, sdt="", bat=True):
    """Vì sao KHÔNG gắn thêm vai xưởng vào tài khoản sẵn có này được từ màn Tài khoản (None = gắn được).

    Chỉ gắn vào tài khoản XEM PHIẾU LƯƠNG của công nhân (đúng một loại vai: NS Cong Nhan). Gắn được vào tài khoản bất
    kỳ là một cửa chiếm tài khoản: thêm vai xưởng cho tài khoản kế toán → nó thành "tài khoản của app" → Cấp lại mật
    khẩu → đăng nhập bằng tài khoản kế toán. Tài khoản không vai nào (khách của portal khác…) cũng không đụng."""
    if not (roles and roles <= ROLE_KEM):
        ten = frappe.db.get_value("User", user, "full_name") or user
        khac = sorted(roles - ROLE_KEM)
        return _("{0} đang là tài khoản của {1} ({2}){3}. Màn này chỉ gắn thêm vai trò xưởng vào tài khoản xem "
                 "phiếu lương của công nhân — tài khoản khác thì thêm vai trò trong Desk (User → Roles).").format(
            sdt or user, ten, user,
            _(", giữ vai trò: {0}").format(", ".join(khac)) if khac else _(", chưa có vai trò nào"))
    if not cint(bat):
        return _("Tài khoản xem phiếu lương của {0} đang bị khoá — nhờ phòng nhân sự mở khoá trước rồi gắn vai trò "
                 "xưởng.").format(sdt or user)
    return None


def _nhan_vien(users, vai):
    """Nhân viên ĐANG LÀM để chọn khi tạo tài khoản, kèm chuyện tài khoản của từng người:
      moi        — chưa có tài khoản nào, hồ sơ có số điện thoại → tạo mới
      gan        — đã có tài khoản xem phiếu lương → gắn thêm vai xưởng vào tài khoản đó
      co         — đã có tài khoản xưởng (không chọn được; sửa ở dòng của người đó)
      khong_gan  — số / tài khoản của người này đang giữ vai khác → làm trong Desk
      thieu_sdt  — hồ sơ chưa có số điện thoại hợp lệ → thêm số vào hồ sơ, hoặc tạo bằng "Nhập số"."""
    if not _co_nhan_vien():
        return []
    theo_so = _ban_do_so(users)
    co = {u.get("name") for u in users}
    bat = {u.get("name"): u.get("enabled") for u in users}
    ra = []
    for e in frappe.get_all("Employee", filters={"status": "Active"}, fields=_cot_nv(),
                            order_by="employee_name asc", limit_page_length=0):
        so = _so_long(e.get("cell_number"))
        tk = _tk_cua_nv(e, theo_so, co)
        ghi_chu = None
        if tk:
            roles = vai.get(tk, set())
            if roles & set(ROLE_CHO_PHEP):
                tt = "co"
            else:
                ghi_chu = _khong_gan(tk, roles, so, bat.get(tk))
                tt = "khong_gan" if ghi_chu else "gan"
        else:
            tt = "moi" if so else "thieu_sdt"
        ra.append({"employee": e.get("name"), "ten": e.get("employee_name") or e.get("name"),
                   "bo_phan": e.get("department") or "", "sdt": so or "", "user": tk, "trang_thai": tt,
                   "ghi_chu": ghi_chu})
    return ra


# ─────────────────────────────────────────────────────── API card ──


def _dong(u, roles, nv=None):
    app = sorted(roles & set(ROLE_CHO_PHEP))
    link = duoc_link(u.get("name"), roles)
    return {
        "user": u.get("name"),
        "ten": u.get("full_name") or u.get("name"),
        "sdt": u.get("username") or u.get("mobile_no") or "",
        "roles": app,
        "nhan_roles": _nhan(app),
        "bat": bool(cint(u.get("enabled"))),
        "lan_cuoi": str(u.get("last_login")) if u.get("last_login") else None,
        # D257
        "link": link,
        "khong_link": None if link else ly_do_khong_link(roles),
        "luong": bool(roles & ROLE_KEM),                   # cũng là tài khoản xem phiếu lương (app ns)
        "go_duoc": bool(roles - set(ROLE_CHO_PHEP)),       # còn vai khác → gỡ vai xưởng thì tài khoản vẫn dùng tiếp
        "he_thong": "System Manager" in roles,             # sửa trong Desk, không sửa ở màn này
        "toi": u.get("name") == frappe.session.user,
        "employee": (nv or {}).get("employee"),
        "bo_phan": (nv or {}).get("bo_phan") or "",
    }


@frappe.whitelist()
def danh_sach():
    """Tài khoản portal đang có, kèm role SX và lần đăng nhập gần nhất. Mọi tài khoản giữ role của app — System
    lẫn Website User (D197: tài khoản chỉ có role xưởng là Website User, xem docstring).

    D257: kèm danh sách nhân viên đang làm (để chọn người khi tạo) và cờ từng tài khoản có link một chạm không."""
    _kiem_quyen()
    users = _moi_user()
    vai = _roles_cua()
    nhan_vien = _nhan_vien(users, vai)
    nv_cua = {}
    for e in nhan_vien:
        if e["user"]:
            nv_cua.setdefault(e["user"], e)
    ra = [_dong(u, vai[u.name], nv_cua.get(u.name)) for u in users
          if vai.get(u.name, set()) & set(ROLE_CHO_PHEP)]      # tài khoản không thuộc app này -> không bày ra đây
    return {
        "rows": ra,
        "roles": [{"ma": k, "ten": v} for k, v in ROLE_CHO_PHEP.items()],
        "nhan_vien": nhan_vien,
        "co_link": _co_cot_link(),
    }


def _the(user, mat_khau=None, ma=None, **them):
    """Dữ liệu một thẻ đăng nhập (màn kết quả, màn link, trang in thẻ)."""
    u = frappe.db.get_value("User", user, ["full_name", "username", "mobile_no"], as_dict=True) or {}
    app = sorted(_roles_cua([user]).get(user, set()) & set(ROLE_CHO_PHEP))
    return {
        "user": user,
        "ten": u.get("full_name") or user,
        "sdt": u.get("username") or u.get("mobile_no") or "",
        "roles": app,
        "nhan_role": _nhan(app),
        "mat_khau": mat_khau,
        **(ma or {}),
        **them,
    }


def _nv(employee):
    """Hồ sơ nhân viên để tạo tài khoản — phải có và đang làm."""
    if not _co_nhan_vien():
        frappe.throw(_("Site không có danh sách nhân viên (Employee) — tạo bằng cách nhập số điện thoại."))
    e = frappe.db.get_value("Employee", employee, _cot_nv(), as_dict=True)
    if not e:
        frappe.throw(_("Không có nhân viên {0}.").format(employee))
    if e.get("status") != "Active":
        frappe.throw(_("{0} ({1}) không còn ở trạng thái đang làm — không tạo tài khoản xưởng.").format(
            e.get("employee_name") or employee, employee))
    return e


def _dat_vai(user, them=(), bo=()):
    """Thêm / bỏ vai của app trên một tài khoản rồi KIỂM LẠI kết quả.

    Tài khoản gán vai theo Hồ sơ vai trò (Role Profile) thì Frappe tự đặt lại vai theo hồ sơ mỗi lần lưu
    (User.populate_role_profile_roles) — vai vừa thêm biến mất mà không báo gì. Kiểm lại rồi dừng, không báo "xong"
    cho một việc chưa xảy ra."""
    doc = frappe.get_doc("User", user)
    doc.flags.ignore_permissions = True
    if them:
        doc.add_roles(*them)
    if bo:
        doc.remove_roles(*bo)
    sau = _roles_cua([user]).get(user, set())
    if (set(them) - sau) or (set(bo) & sau):
        frappe.throw(_("Không đổi được vai trò của {0}: tài khoản này nhận vai trò theo Hồ sơ vai trò (Role Profile) "
                       "— đổi trong Desk (User → Role Profile).").format(user))
    return sau


@frappe.whitelist()
def tao_user(sdt=None, ho_ten=None, role=VAO_HOP, employee=None, xac_nhan=0):
    """Tạo tài khoản portal. Trả mật khẩu (hiện một lần) + link / QR đăng nhập.

    · `employee` (D257): chọn từ danh sách nhân viên — họ tên + số điện thoại lấy từ hồ sơ (`sdt` ghi đè số của hồ sơ).
    · Không `employee`: nhập tay số điện thoại + họ tên như trước (người không có hồ sơ nhân viên).
    · Số / người đó ĐÃ CÓ tài khoản xem phiếu lương → trả {can_xac_nhan: True, …} — chưa đổi gì; gọi lại với
      xac_nhan=1 thì GẮN THÊM vai xưởng vào chính tài khoản đó (mật khẩu giữ nguyên)."""
    _kiem_quyen()
    if role not in ROLE_CHO_PHEP:
        frappe.throw(_("Role '{0}' không cấp được từ màn này.").format(role))

    users = _moi_user()
    tk = None
    if employee:
        e = _nv(employee)
        ten = e.get("employee_name") or employee
        tk = e.get(F_TK_NS) if e.get(F_TK_NS) in {u.get("name") for u in users} else None
        so = chuan_sdt(sdt) if str(sdt or "").strip() else _so_long(e.get("cell_number"))
        if not so and not tk:
            frappe.throw(_("Hồ sơ {0} ({1}) chưa có số điện thoại hợp lệ — thêm số vào hồ sơ nhân viên, hoặc tạo "
                           "bằng cách nhập số điện thoại.").format(ten, employee))
    else:
        so = chuan_sdt(sdt)
        ten = (ho_ten or "").strip() or so
    tk = tk or _ban_do_so(users).get(so)

    if tk:
        roles = _roles_cua([tk]).get(tk, set())
        if roles & set(ROLE_CHO_PHEP):
            frappe.throw(
                _("Số {0} đã có tài khoản xưởng ({1}). Muốn thêm vai trò thì bấm ⋯ → Đổi vai trò ở dòng của người "
                  "đó; quên mật khẩu thì bấm 'Cấp lại'.").format(so or tk, _nhan(roles))
            )
        ly_do = _khong_gan(tk, roles, so, frappe.db.get_value("User", tk, "enabled"))
        if ly_do:
            frappe.throw(ly_do)
        if not cint(xac_nhan):
            return {"can_xac_nhan": True, "user": tk, "sdt": so or "",
                    "ten": frappe.db.get_value("User", tk, "full_name") or tk,
                    "nhan_role": ROLE_CHO_PHEP[role]}
        _dat_vai(tk, them=[role])
        return _the(tk, None, _cap(tk), gan=True)

    mk = mat_khau_moi()
    doc = frappe.get_doc({
        "doctype": "User",
        "email": _email_cua(so),
        "username": so,
        "mobile_no": so,
        "first_name": ten,
        "enabled": 1,
        # Không đặt user_type: Frappe tự tính lúc lưu (role vào Desk → System User, không thì Website User — D197).
        "send_welcome_email": 0,
        "new_password": mk,
        "roles": [{"role": role}],
    })
    doc.flags.ignore_permissions = True
    doc.insert()
    return _the(doc.name, mk, _cap(doc.name), gan=False)


@frappe.whitelist()
def cap_lai(user, doi_mat_khau=1):
    """Cấp lại: mật khẩu mới + link / QR mới, đăng xuất mọi máy.

    Mật khẩu cũ KHÔNG đọc lại được (Frappe lưu băm, đúng như phải thế), nên "in lại
    thẻ y hệt" là việc không làm được. Mất thẻ thì cấp mật khẩu mới. Link cũ cũng chết: người bấm Cấp lại là người
    đang nghi thẻ / link đã lọt ra ngoài.
    """
    _kiem_quyen()
    _kiem_user_cua_app(user)
    mk = None
    if cint(doi_mat_khau):
        mk = mat_khau_moi()
        u = frappe.get_doc("User", user)
        u.new_password = mk
        u.flags.ignore_permissions = True
        u.save()
    ma = _cap(user, moi=True)
    _dang_xuat_het(user)
    return _the(user, mk, ma)


def _can_link(user):
    """Chốt cho link lâu dài: site đã migrate + tài khoản đủ điều kiện — không thì nói rõ vì sao."""
    if not _co_cot_link():
        frappe.throw(_("Site chưa có các ô link lâu dài của SX Ma Dang Nhap — chạy bench --site … migrate rồi "
                       "bench restart."))
    roles = _roles_cua([user]).get(user, set())
    if not duoc_link(user, roles):
        frappe.throw(ly_do_khong_link(roles))


@frappe.whitelist()
def link(user):
    """Link đăng nhập một chạm của một tài khoản xưởng (chép gửi Zalo / hiện QR cho quét / in thẻ). Đã có thì trả ĐÚNG
    link cũ — thẻ đã in, tin đã gửi vẫn dùng được; chưa có thì tạo."""
    _kiem_quyen()
    _kiem_user_cua_app(user)
    _can_link(user)
    return _the(user, None, cap_link(user))


@frappe.whitelist()
def doi_link(user):
    """Đổi link (gửi nhầm người / lộ link): link + QR cũ hết dùng ngay VÀ đăng xuất mọi máy đang dùng tài khoản —
    người nhận nhầm đã bấm link cũ cũng bị đá ra. Mật khẩu giữ nguyên."""
    _kiem_quyen()
    _kiem_user_cua_app(user)
    _can_link(user)
    ma = cap_link(user, moi=True)
    _dang_xuat_het(user)
    return _the(user, None, ma)


@frappe.whitelist()
def bat_tat(user, bat):
    """Khoá / mở lại tài khoản. Khoá thì huỷ luôn mã QR một lần chưa dùng và đăng xuất mọi máy; link lâu dài giữ
    nguyên nhưng không vào được cho tới khi mở lại (tim_ma kiểm `enabled`)."""
    _kiem_quyen()
    _kiem_user_cua_app(user)
    if user == frappe.session.user:
        frappe.throw(_("Không tự khoá tài khoản của chính mình."))
    bat = cint(bat)
    frappe.db.set_value("User", user, "enabled", bat)
    if not bat:
        _xoa_ma_mot_lan(user)
        _dang_xuat_het(user)
    return {"user": user, "bat": bool(bat)}


def _xoa_ma_mot_lan(user):
    """Xoá mọi mã MỘT LẦN của một người (đã quét lẫn chưa quét), giữ link lâu dài."""
    cot = ["name"] + (["lau_dai"] if _co_cot_link() else [])
    for r in frappe.get_all(DT_MA, filters={"nguoi_dung": user}, fields=cot):
        if not cint(r.get("lau_dai")):
            frappe.delete_doc(DT_MA, r.get("name"), force=True, ignore_permissions=True)


def _ds_role(roles):
    if isinstance(roles, str):
        try:
            roles = frappe.parse_json(roles)
        except Exception:
            roles = [r for r in roles.split(",")]
    return [str(r).strip() for r in (roles or []) if str(r).strip()]


@frappe.whitelist()
def doi_vai_tro(user, roles):
    """Đặt lại các VAI CỦA APP trên một tài khoản (thêm cái thiếu, bỏ cái thừa). Vai ngoài app không đụng.

    Phải còn ít nhất một vai — bỏ hết là việc của Khoá (thôi dùng) hoặc Gỡ (tài khoản còn dùng cho việc khác).
    Không tự đổi vai của chính mình: quản lý lỡ bỏ vai Quản lý của mình là tự khoá ngoài cửa."""
    _kiem_quyen()
    _kiem_user_cua_app(user)
    if user == frappe.session.user:
        frappe.throw(_("Không tự đổi vai trò của chính mình — nhờ một quản lý khác."))
    moi = set(_ds_role(roles))
    la = sorted(moi - set(ROLE_CHO_PHEP))
    if la:
        frappe.throw(_("Role '{0}' không cấp được từ màn này.").format(la[0]))
    if not moi:
        frappe.throw(_("Chọn ít nhất một vai trò. Thôi không dùng nữa thì bấm Khoá."))
    co = _roles_cua([user]).get(user, set()) & set(ROLE_CHO_PHEP)
    sau = _dat_vai(user, them=sorted(moi - co), bo=sorted(co - moi))
    if not duoc_link(user, sau):
        _xoa_link(user)          # thành Quản lý / kiêm vai ngoài → link một chạm đã gửi phải chết theo
    return _the(user)


def _xoa_link(user):
    if not _co_cot_link():
        return
    for ten in frappe.get_all(DT_MA, filters={"nguoi_dung": user, "lau_dai": 1}, pluck="name"):
        frappe.delete_doc(DT_MA, ten, force=True, ignore_permissions=True)


@frappe.whitelist()
def go(user):
    """Gỡ MỌI vai xưởng khỏi một tài khoản còn dùng cho việc khác (xem phiếu lương…): hết vào /sx, tài khoản vẫn sống.

    Tài khoản chỉ có vai xưởng thì không gỡ — gỡ xong còn lại một tài khoản không vai, không ai quản. Việc đó là Khoá."""
    _kiem_quyen()
    _kiem_user_cua_app(user)
    if user == frappe.session.user:
        frappe.throw(_("Không tự gỡ vai trò của chính mình."))
    roles = _roles_cua([user]).get(user, set())
    if not (roles - set(ROLE_CHO_PHEP)):
        frappe.throw(_("Tài khoản {0} chỉ dùng cho xưởng — thôi dùng thì bấm Khoá (mở lại được), không gỡ.").format(user))
    _dat_vai(user, bo=sorted(roles & set(ROLE_CHO_PHEP)))
    _xoa_ma(user, chi_chua_dung=True)
    return {"user": user, "da_go": True}


def _kiem_user_cua_app(user):
    """Chỉ đụng được tài khoản CÓ role của app này.

    Không có bước này thì màn 'tạo user cho QC' đổi được mật khẩu của Administrator.
    """
    if not frappe.db.exists("User", user):
        frappe.throw(_("Không có tài khoản {0}.").format(user))
    co = frappe.get_all(
        "Has Role", filters={"parent": user, "parenttype": "User", "role": ("in", list(ROLE_CHO_PHEP))},
        limit=1)
    if not co:
        frappe.throw(
            _("Tài khoản {0} không thuộc app sản xuất — không sửa được từ màn này.")
            .format(user)
        )
    if "System Manager" in frappe.get_roles(user) and user != frappe.session.user:
        frappe.throw(
            _("Tài khoản {0} có quyền System Manager. Sửa nó phải làm trong Desk, "
              "không làm từ màn này.").format(user)
        )


@frappe.whitelist()
def goi_y_ten(sdt):
    """Gợi ý họ tên từ danh sách Employee theo số điện thoại — khỏi gõ lại."""
    _kiem_quyen()
    so = chuan_sdt(sdt)
    # So 9 số cuối: danh bạ mỗi nơi lưu một kiểu (+84 / 0 / có dấu chấm), phần đuôi
    # mới là thứ chắc chắn giống nhau.
    duoi = so[-9:]
    if not frappe.get_meta("Employee").has_field("cell_number"):
        return {"ten": None}
    e = frappe.get_all(
        "Employee", filters={"cell_number": ("like", f"%{duoi}")},
        fields=["name", "employee_name"], limit=1)
    return {"ten": e[0].employee_name, "employee": e[0].name} if e else {"ten": None}
