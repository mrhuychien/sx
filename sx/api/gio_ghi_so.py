"""Không cho GỬI chứng từ có ngày giờ ghi sổ ở tương lai (D272).

Ca thật 30/12/2026: một đơn gửi nhầm mang giờ 19:58:09 trong khi mới hơn 19 giờ. ERPNext cho gửi, rồi mọi đơn gửi SAU đó mà
lấy cùng lô đều báo "negative stock … as of 19:58:09": nó cộng cả đơn tương lai vào lịch sử lô (D271).

Chạy ở before_validate, đứng đầu: trước khi pos_lo.chia_chuyen kịp lập phiếu nhập tạm. Không tick "Edit Posting Date and Time"
thì validate của ERPNext, ngay sau đây, tự đặt lại thành lúc gửi — giờ đang có trên phiếu không tính. Bản nháp vẫn lưu được."""

from datetime import timedelta

import frappe
from frappe import _
from frappe.utils import cint, get_datetime, now_datetime

# Đồng hồ máy người lập lệch vài chục giây, và phiếu app tự lập làm tròn lên một giây, thì không tính là tương lai.
DU = timedelta(minutes=1)


def chan(doc, method=None):
    """Hook before_validate của các chứng từ bán / mua / kho."""
    if cint(doc.get("docstatus")) != 1 or not doc.get("posting_date"):
        return
    # Nhập từ tệp / khôi phục: ERPNext giữ nguyên ngày giờ dù không tick (validate_posting_time)
    if not (cint(doc.get("set_posting_time")) or frappe.flags.in_import or doc.flags.from_restore):
        return
    luc, nay = get_datetime(f"{doc.posting_date} {doc.get('posting_time') or '00:00:00'}"), now_datetime()
    if luc <= nay + DU:
        return
    frappe.throw(
        _("Không gửi được: ngày giờ ghi sổ của phiếu là <b>{0}</b>, sau giờ hiện tại ({1}).").format(_vn(luc), _vn(nay))
        + "<br><br>" + _("Bỏ tick <b>Edit Posting Date and Time</b> để ghi sổ đúng lúc gửi, hoặc sửa lại ngày giờ rồi gửi lại."),
        title=_("Ngày giờ ở tương lai"))


def _vn(t):
    return t.strftime("%d/%m/%Y %H:%M:%S")
