"""Trang /vao?k=<mã> — đích của QR trên thẻ (D81) và của link đăng nhập một chạm (D257).

Trang KHÔNG đọc mã và KHÔNG đăng nhập: Zalo / Messenger… tự mở link để dựng ô xem trước — đăng nhập bằng GET thì ô xem
trước đốt mất mã một lần, hoặc máy chủ của app chat nhận phiên của người dùng. Ở đây chỉ dựng khung; JavaScript trên
máy người dùng POST mã về sx.api.dangnhap.vao rồi chuyển sang /sx. Sai / hết hạn / đã dùng thì hiện đúng lý do, kèm
đường vào bằng số điện thoại + mật khẩu — người đứng giữa xưởng cần biết phải làm gì tiếp, không phải một chữ "lỗi".

Trang TỰ CHỨA (không kế thừa templates/web.html): không tải gì từ máy chủ khác + referrer "no-referrer" — mã nằm trên
địa chỉ trang không rò sang ai qua header Referer. Phần <head> chung chung (không tên ai) — ô xem trước trong khung
chat không lộ gì.
"""

import frappe

no_cache = 1
sitemap = 0


def get_context(context):
    user = frappe.session.user
    context.no_cache = 1
    context.title = "Vào app xưởng"
    # Máy đang đăng nhập (quản lý bấm thử link…): POST cần CSRF token của phiên đó. Guest không cần.
    context.csrf_token = frappe.sessions.get_csrf_token() if user and user != "Guest" else ""
    return context
