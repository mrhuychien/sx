"""www page controller portal /qlsx — màn CHỈ ĐỌC của quản lý sản xuất (D254).

Trang riêng, không phải một tab của /sx: quản lý sản xuất (Production Manager) không nhập liệu, không duyệt — họ cần
một chỗ mở ra là thấy ghi hộp, nhập kho, phiếu lương. Dữ liệu: sx/api/qlsx.py (mọi method tự chốt quyền lần nữa).
D255: thủ kho cũng vào được (theo vai hoặc theo hồ sơ vai trò "Thủ kho") — cổng là sx.api.qlsx.duoc_vao.
"""

import json

import frappe

from sx.api.qlsx import duoc_vao
from sx.asset_renderer import asset_base
from sx.config.roles import ROLE_VIEWS, vai_tro_hien

# Build marker chống "shell cũ" (LUẬT VÀNG #2 — frappe-portal-spa). PHẢI khớp BUILD trong public/sx/qlsx/app.js.
QLSX_BUILD = "qlsx-3"

no_cache = 1
sitemap = 0


def get_context(context):
    if frappe.session.user == "Guest":
        frappe.local.flags.redirect_location = "/login?redirect-to=/qlsx"
        raise frappe.Redirect

    roles = set(frappe.get_roles())
    if not duoc_vao(roles):
        frappe.throw(frappe._("Bạn không có quyền vào màn Quản lý sản xuất."), frappe.PermissionError)

    context.no_cache = 1
    context.asset_base = asset_base()            # D268: /sx-assets/<băm nội dung>
    context.shell_build = QLSX_BUILD
    context.qlsx_context = json.dumps(
        {
            "user": frappe.session.user,
            "fullName": frappe.utils.get_fullname(frappe.session.user),
            # Người vào bằng vai / hồ sơ "Thủ kho" của site (không giữ vai nào của app) vẫn có một dòng nói mình là ai.
            "vaiTro": vai_tro_hien(roles) or [frappe._("Thủ kho")],
            "homNay": frappe.utils.nowdate(),
            # Có vào được portal nhập liệu /sx không — để hiện lối sang (QLSX có: màn QC / Sổ / Tài liệu).
            "coSx": bool(roles & (set(ROLE_VIEWS) | {"System Manager", "Administrator"})),
            "build": QLSX_BUILD,
            "csrfToken": frappe.sessions.get_csrf_token(),
        }
    ).replace("</", "<\\/")
    return context
