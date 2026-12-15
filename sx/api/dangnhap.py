"""Đăng nhập bằng mã trong QR / link — đích của trang /vao (D81, D257).

Hai loại mã, cùng một cửa:
  · Mã MỘT LẦN (thẻ in, 14 ngày) — mọi tài khoản của app, kể cả Quản lý. Quét xong là chết.
  · Link LÂU DÀI (gửi Zalo / QR trên màn) — chỉ tài khoản chỉ có vai ở xưởng (sx.api.nguoidung.duoc_link).

═══ AN TOÀN ═══
  · KHÔNG đăng nhập bằng GET. Zalo (và mọi app chat) tự mở link để dựng ô xem trước: đăng nhập bằng GET thì mã một
    lần bị ô xem trước đốt mất, còn link lâu dài thì trao phiên cho máy chủ của app chat. Trang /vao chỉ là khung;
    JavaScript trên máy người dùng mới POST mã về `vao`.
  · Mọi điều kiện kiểm lại LÚC DÙNG (nguoidung.tim_ma): mã khớp, chưa dùng / chưa hết hạn (mã một lần), tài khoản đang
    bật, vẫn chỉ có vai xưởng (link lâu dài — vai có thể được thêm sau khi link đã gửi).
  · Máy đang đăng nhập tài khoản KHÁC → hỏi trước khi đổi (quản lý bấm thử link trên máy mình không bị văng khỏi tài
    khoản của mình, và mã một lần chưa bị đốt). Đồng ý mới đăng xuất phiên trên máy đó rồi vào.
  · Giới hạn lượt thử theo IP chỉ để chặn gõ dồn — cả xưởng dùng chung một IP Wi-Fi nên để rộng. Mã 144–256 bit, đoán
    mò không nổi.
Đăng nhập xong là phiên Frappe bình thường (hết hạn theo System Settings → Session Expiry); hết phiên thì bấm lại link
(lâu dài) hoặc đăng nhập bằng số điện thoại + mật khẩu.
"""

import frappe
from frappe import _
from frappe.rate_limiter import rate_limit
from frappe.utils import cint

from sx.api.nguoidung import ghi_dung, tim_ma

TRANG_PORTAL = "/sx"

LY_DO = {
    "trong": "Đường dẫn thiếu mã. Quét lại QR trên thẻ, hoặc bấm lại đúng link quản lý gửi.",
    "sai": "Mã này không đúng. Có thể quản lý đã đổi link / cấp thẻ mới, hoặc quét nhầm mã khác.",
    "da_dung": "Mã đã được dùng rồi. Mã trên thẻ này chỉ dùng được MỘT LẦN — "
               "nếu bạn chưa từng quét thẻ này thì báo quản lý cấp lại.",
    "het_han": "Mã đã hết hạn. Nhờ quản lý cấp lại.",
    "khoa": "Tài khoản đang bị khoá. Liên hệ quản lý.",
    "doi_vai": "Link này không còn dùng được vì tài khoản đã đổi vai trò. Đăng nhập bằng số điện thoại + mật khẩu, "
               "hoặc báo quản lý.",
}


def _ten(user):
    return frappe.db.get_value("User", user, "full_name") or user


@frappe.whitelist(allow_guest=True, methods=["POST"])
@rate_limit(limit=120, seconds=600)
def vao(k=None, doi=0):
    """Người dùng mở link / quét QR → trang /vao POST mã về đây. Cổng của method này là CHÍNH MÃ (tim_ma, dòng đầu).

    Trả {ok, chuyen} (đã đăng nhập, sang portal) hoặc {can_doi, dang_dung, ten} — máy đang đăng nhập tài khoản KHÁC:
    trang hỏi lại, đồng ý thì gọi lại với doi=1 (đăng xuất tài khoản đang dùng TRÊN MÁY NÀY rồi vào). Mã sai / hết
    hạn / tài khoản khoá → 401 kèm đúng lý do."""
    ban_ghi, ly_do = tim_ma(k)
    if not ban_ghi:
        frappe.throw(_(LY_DO.get(ly_do, LY_DO["sai"])), frappe.AuthenticationError)
    user = ban_ghi["user"]
    hien = frappe.session.user
    if hien == user:
        # Đang đăng nhập đúng tài khoản này rồi: vào thẳng, khỏi đốt mã một lần — mã vẫn còn cho lần sau.
        return {"ok": True, "chuyen": TRANG_PORTAL}
    if hien and hien != "Guest":
        if not cint(doi):
            return {"can_doi": True, "dang_dung": _ten(hien), "ten": _ten(user)}
        # Chỉ bỏ PHIÊN TRÊN MÁY NÀY của tài khoản đang dùng (không đăng xuất máy khác của họ)
        from frappe.sessions import delete_session

        delete_session(frappe.session.sid, hien, reason="Đổi sang tài khoản khác bằng link đăng nhập xưởng")
    frappe.local.login_manager.login_as(user)
    ghi_dung(ban_ghi)
    return {"ok": True, "chuyen": TRANG_PORTAL}
