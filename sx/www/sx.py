"""www page controller portal /sx (v3) — bơm SX_CONTEXT (views/cards theo role)."""

import json

import frappe

from sx.asset_renderer import asset_base
from sx.config.roles import (
    ROLE_VIEWS,
    allowed_views,
    co_so,
    is_super,
    landing_view,
    vai_tro_hien,
    view_cards,
)

# Build marker chống "shell cũ" (LUẬT VÀNG #2 — frappe-portal-spa)
SHELL_BUILD = "sx-186"

# Lấy từ ROLE_VIEWS: thêm role mới ở một chỗ, trang /sx cho vào ngay. Chép tay
# danh sách này là cách tạo ra người dùng có role, có tab, mà mở /sx thì bị đá ra.
ALLOWED_ROLES = set(ROLE_VIEWS) | {"System Manager", "Administrator"}


def get_context(context):
    if frappe.session.user == "Guest":
        frappe.local.flags.redirect_location = "/login?redirect-to=/sx"
        raise frappe.Redirect

    roles = set(frappe.get_roles())
    if roles.isdisjoint(ALLOWED_ROLES):
        frappe.throw(
            frappe._("Bạn không có quyền vào portal sản xuất."), frappe.PermissionError
        )

    # W43: tab Sổ chỉ hiện với người được giao ít nhất một sổ (định nghĩa sổ trên site) — hỏi một lần.
    cs = co_so(roles)
    context.no_cache = 1
    # D268: JS / CSS ở /sx-assets/<băm nội dung>/… — no_cache=1 giữ HTML /sx luôn render tươi nên đổi mã là đổi địa chỉ
    # ngay lần mở đầu, còn giữa hai lần cập nhật thì máy dùng lại mọi tệp đang giữ.
    context.asset_base = asset_base()
    context.shell_build = SHELL_BUILD
    context.sx_context = json.dumps(
        {
            "user": frappe.session.user,
            # Cho menu tài khoản trên header (D96): ai đang cầm máy, vai trò gì.
            # Một điện thoại hay bị chuyền tay giữa hai QC — phải nhìn là biết
            # đang đăng nhập bằng tài khoản ai trước khi ghi số.
            "fullName": frappe.utils.get_fullname(frappe.session.user),
            "vaiTro": vai_tro_hien(roles),
            "deskAccess": frappe.db.get_value(
                "User", frappe.session.user, "user_type") == "System User",
            "isQuanLy": is_super(roles),
            "views": allowed_views(roles, cs),
            "viewCards": view_cards(roles, cs),
            "landing": landing_view(roles, cs),
            "build": SHELL_BUILD,
            "csrfToken": frappe.sessions.get_csrf_token(),
        }
    )
    context.sx_boot = _boot_nhung(landing_view(roles, cs))
    return context


def _boot_nhung(man):
    """Boot của HÔM NAY nhúng thẳng vào HTML (D120).

    Trước đây trình duyệt phải tải xong HTML → shell.js + các module → MỚI gọi
    get_boot → chờ server lần nữa → mới vẽ được gì. Nhúng sẵn là bỏ hẳn một vòng
    hỏi-đáp, và vòng đó bắt đầu muộn (sau khi tải module). Hỏng thì trả "null":
    shell tự gọi get_boot như cũ, trang không được chết vì phần tăng tốc này.
    """
    try:
        from sx.api.portal import VIEW_PHAN, get_boot

        # D121: chỉ kèm danh mục của màn MỞ ĐẦU — màn khác tự tải khi được mở.
        boot = get_boot(phan=VIEW_PHAN.get(man, []))
        # </script> trong chuỗi dữ liệu sẽ đóng thẻ script sớm — thoát "</".
        return frappe.as_json(boot, indent=None).replace("</", "<\\/")
    except Exception:
        frappe.log_error(title="sx: nhúng boot vào /sx hỏng", message=frappe.get_traceback())
        return "null"
