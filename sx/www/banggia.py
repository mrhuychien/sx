"""Trang IN bảng đơn giá công khoán — /banggia?ten=<bảng> (trống = bảng áp dụng hôm nay). D247.

Mở từ thẻ "Bảng đơn giá khoán" (màn Quản lý) hoặc nút "In bảng giá" trên form SX Bang Don Gia. Dữ liệu: sx.api.banggia
(cùng hàm với tệp Excel). Chưa đăng nhập → /login rồi quay lại đúng trang; không có quyền → 403.
"""
from urllib.parse import quote

import frappe

from sx.api.banggia import _guard_bg, du_lieu

no_cache = 1
sitemap = 0


def get_context(context):
    ten = (frappe.form_dict.get("ten") or "").strip() or None
    if not frappe.session.user or frappe.session.user == "Guest":
        tro_lai = "/banggia" + (f"?ten={quote(ten)}" if ten else "")
        frappe.local.flags.redirect_location = "/login?redirect-to=" + quote(tro_lai, safe="")
        raise frappe.Redirect
    _guard_bg()
    context.no_cache = 1
    d = du_lieu(ten)
    for k, v in d.items():
        context[k] = v
    context.title = f"Bảng đơn giá công khoán — {d['ten']}"
    context.url_excel = f"/api/method/sx.api.banggia.xuat_excel?ten={quote(d['ten'])}"
    return context
