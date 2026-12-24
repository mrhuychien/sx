"""Nguồn cấu hình chung role → view → card (spec §6.1, §6.2).

Chuyển giao tương lai (đưa card về đúng tổ sản xuất) = sửa DUY NHẤT file này:
thêm role, map lại card. UI đọc views/viewCards từ context; API guard đọc CARD_ROLES.
Không sửa JS, không sửa từng method.
"""

import frappe
from frappe import _

QUAN_LY = "SX Quan Ly"
GHI_SO = "SX Ghi So"
VAO_HOP = "SX Vao Hop"
# D56: thủ kho là NGƯỜI THỨ HAI đếm lại hàng trước khi vào kho. Tách role riêng vì
# cả giá trị của bước này nằm ở chỗ người duyệt KHÁC người lập.
THU_KHO = "SX Thu Kho"
# D122: QC vào hộp TẾT — một màn độc lập: nhập số + HSD một lần là ra phiếu nhập kho
# nháp + sản lượng công nhật. Tách role để mùa Tết thuê thêm người mà không phải
# cho họ vào màn Ghi hộp (lương khoán của cả xưởng).
QC_TET = "SX QC Tet"

# ── Module QC (BM.08.01/02) ────────────────────────────────────────────────
# Bốn vai mới, tách khỏi "SX Vao Hop" (đang gọi là QC vào hộp): người đi kiểm
# chế biến không phải người chấm hộp. Frappe cộng dồn role nên ai kiêm cả hai
# thì gán cả hai — không chỗ nào trong code giả định "mỗi người đúng một role".
# Tên role khai LẦN NỮA trong sx/api/qc.py (module qc không import file này, để
# tách ra app riêng được). scripts/test-qc.py chốt hai bên khớp nhau.
QC = "SX QC"                      # QC chế biến — đi 3 lượt/ca
QC_GOI = "SX QC Packing"          # QC đóng gói — ghi mục 11–13, B4–B6
ISO = "ISO Manager"               # Trưởng Ban ISO — đóng sự cố, xem xét
QLSX = "Production Manager"       # QLSX — đọc, ghi xử lý sự cố
KHO_NL = "Warehouse"              # thủ kho nguyên liệu — BM.07.03 (P1)

# ── Thư viện tài liệu (W42, D171) ──────────────────────────────────────────
# C24: ba vai mới (desk 0) cho bộ phận chưa có tài khoản — Phụ lục 3 phân phối tài liệu cho họ; W43 (Sổ) cho
# họ ghi sổ. Mua hàng, Kinh doanh dùng role chuẩn ERPNext (đã có trên Desk), chỉ thêm view Tài liệu.
CO_DIEN = "SX Co Dien"
HANH_CHINH = "SX Hanh Chinh"
BAO_VE = "SX Bao Ve"
MUA_HANG = "Purchase User"
KINH_DOANH = "Sales User"

# Role của app và quyền vào Desk MẶC ĐỊNH khi tạo mới (D105).
#
# Trước D105 các role này nằm trong fixtures/role.json. Frappe nạp fixtures ở MỌI
# lần `bench migrate` bằng cách XOÁ rồi TẠO LẠI từng role (frappe/modules/
# import_file.py: delete_old_doc → insert). Role tạo lại thì Frappe coi như
# desk_access "vừa đổi" và tính lại kiểu tài khoản (System / Website User) của mọi
# người giữ role đó; người nào bị đổi kiểu là Frappe XOÁ HẾT PHIÊN của người đó
# (frappe/core/doctype/user/user.py: user_type đổi → clear_sessions). Thêm nữa,
# ai bật Desk cho một role SX trên site thì mỗi lần migrate bị fixtures đè về 0.
#
# Giờ: sx.setup.dam_bao_role chạy sau install / migrate và CHỈ TẠO role còn thiếu.
# Role đã có thì không đụng — chỉnh trên site là giữ nguyên.
# (tên role, desk_access khi tạo mới)
VAI_MAC_DINH = {
    "SX Ghi So": 0,
    "SX Vao Hop": 0,
    "SX Thu Kho": 0,
    "SX QC Tet": 0,
    "SX Quan Ly": 1,
    "SX QC": 0,
    "SX QC Packing": 0,
    "ISO Manager": 1,
    "Production Manager": 1,   # role chuẩn của ERPNext — thường đã có sẵn
    "Warehouse": 1,
    CO_DIEN: 0,
    HANH_CHINH: 0,
    BAO_VE: 0,
    MUA_HANG: 1,               # role chuẩn của ERPNext — có sẵn, chỉ tạo khi site thiếu
    KINH_DOANH: 1,
}

# Role "siêu quyền" — thấy mọi view/card
SUPER_ROLES = {QUAN_LY, "System Manager", "Administrator"}

# D254: portal /qlsx — màn CHỈ ĐỌC của quản lý sản xuất (ghi hộp, nhập kho, phiếu lương khoán / công nhật). Cổng riêng,
# không đi qua CARD_ROLES: QLSX (Production Manager) không phải vai "siêu quyền" của /sx — họ chỉ XEM, không ghi, không
# duyệt. Chốt ở sx/api/qlsx._guard_qlsx và sx/www/qlsx.py; test-qlsx.py chốt ma trận.
#
# D255: THỦ KHO cũng xem được /qlsx (vẫn chỉ đọc — duyệt phiếu nhập vẫn ở /sx). "Thủ kho" trên site có thể được gán theo
# ba cách, cách nào cũng vào được:
#   · vai của app `SX Thu Kho` (Quản lý → Tài khoản portal gán);
#   · vai tự tạo trên site tên "Thủ kho" (site đã cấp vai này quyền đọc SalaryDay của app ns);
#   · HỒ SƠ VAI TRÒ (Role Profile) tên "Thủ kho" — HO_SO_QLSX, sx/api/qlsx.duoc_vao hỏi bảng `User Role Profile`.
VAI_THU_KHO_SITE = "Thủ kho"
VAI_QLSX = {QLSX, THU_KHO, VAI_THU_KHO_SITE} | SUPER_ROLES
# Role Profile được vào /qlsx — so tên không phân biệt dấu / hoa thường / khoảng trắng thừa, nhưng phải TRÙNG CẢ TÊN
# ("Thủ kho nguyên liệu" không phải "Thủ kho").
HO_SO_QLSX = ("Thủ kho",)

# D236: trang chủ app SX trên DESK — workspace "SX" (sx/sx/workspace/sx/sx.json, khối "roles") và ô SX trên màn Apps
# (hooks.add_to_apps_screen). Là các vai của app CÓ vào Desk (VAI_MAC_DINH = 1) + quản trị; vai không vào Desk dùng
# portal /sx. Link trong trang chủ Frappe tự lọc theo quyền đọc DocType của từng người. test-workspace.py chốt khớp.
VAI_APP_DESK = {QUAN_LY, ISO, QLSX, KHO_NL, MUA_HANG, KINH_DOANH, "System Manager"}


def co_quyen_app_desk(user=None):
    """has_permission của ô SX trên màn Apps (hooks.add_to_apps_screen) và icon SX trên trang chủ Desk: người dùng
    Desk (System User) giữ một vai trong VAI_APP_DESK. Người dùng portal (Website User) không có Desk — họ vào /sx.
    `user` bỏ trống = người đang đăng nhập (Frappe gọi hook không truyền gì); patch D238 hỏi cho từng người."""
    user = user or frappe.session.user
    if user == "Administrator":
        return True
    if not set(frappe.get_roles(user)) & VAI_APP_DESK:
        return False
    return frappe.get_cached_value("User", user, "user_type") == "System User"

# Tên vai trò hiện cho NGƯỜI ĐỌC (menu tài khoản trên header). Tên role của
# Frappe là tiếng Anh / viết tắt không dấu — QC đứng giữa xưởng không cần biết
# "SX Vao Hop" là gì, họ cần đọc thấy "QC vào hộp".
NHAN_ROLE = {
    QUAN_LY: "Quản lý",
    GHI_SO: "Ghi sổ",
    VAO_HOP: "QC vào hộp",
    THU_KHO: "Thủ kho",
    QC_TET: "QC vào hộp Tết",
    QC: "QC chế biến",
    QC_GOI: "QC đóng gói",
    ISO: "Trưởng Ban ISO",
    QLSX: "Quản lý sản xuất",
    KHO_NL: "Thủ kho nguyên liệu",
    CO_DIEN: "Cơ điện",
    HANH_CHINH: "Hành chính – Văn thư",
    BAO_VE: "Bảo vệ",
    MUA_HANG: "Mua hàng",
    KINH_DOANH: "Kinh doanh",
    "System Manager": "Quản trị hệ thống",
}


def vai_tro_hien(roles=None):
    """Danh sách tên vai trò (tiếng Việt) của user — chỉ role của app này.

    Không liệt kê mọi role Frappe (Guest, All, Employee…): đọc một danh sách mười
    dòng thì không ai tìm được dòng nói mình làm gì.
    """
    roles = roles or user_roles()
    return [ten for r, ten in NHAN_ROLE.items() if r in roles]


# view nào role nào được vào. "tailieu" (W42): thư viện tài liệu — mọi vai có tài khoản app đều vào (thấy tài
# liệu phân phối cho mình, C27), luôn là tab CUỐI (allowed_views) nên màn mở đầu của mỗi vai không đổi.
# "so" (W43, D172): sổ ghi theo dòng (bảo dưỡng, khách vào xưởng, PCCC…) — mọi vai vào được, thấy sổ mình có quyền
# theo định nghĩa sổ; tab đứng ngay trước Tài liệu. Người chưa được giao sổ nào thì không hiện tab (co_so=False).
# "iso" (D176): màn riêng của Trưởng Ban ISO — tổng quan ATTP, xem xét tháng, báo cáo, xuất báo cáo cho đoàn, hồ sơ
# đánh giá, biên bản, diễn tập truy xuất. Trước đây là tab Xem xét / Truy xuất trong màn QC; màn QC giờ là màn nhập
# liệu của QC. Đứng ĐẦU danh sách của Ban ISO: mở app là vào màn của mình.
TAI_LIEU = "tailieu"
SO = "so"
ISO_VIEW = "iso"
ROLE_VIEWS = {
    GHI_SO: ["ghiso", SO, TAI_LIEU],
    VAO_HOP: ["vaohop", "nhapkho", SO, TAI_LIEU],
    THU_KHO: ["nhapkho", SO, TAI_LIEU],
    QC_TET: ["tet", SO, TAI_LIEU],
    QUAN_LY: ["ghiso", "vaohop", "nhapkho", "tet", "qc", "quanly", SO, TAI_LIEU],
    QC: ["qc", SO, TAI_LIEU],
    QC_GOI: ["qc", SO, TAI_LIEU],
    ISO: [ISO_VIEW, "qc", SO, TAI_LIEU],
    QLSX: ["qc", SO, TAI_LIEU],
    KHO_NL: [SO, TAI_LIEU],
    CO_DIEN: [SO, TAI_LIEU],
    HANH_CHINH: [SO, TAI_LIEU],
    BAO_VE: [SO, TAI_LIEU],
    MUA_HANG: [SO, TAI_LIEU],
    KINH_DOANH: [SO, TAI_LIEU],
}

MOI_VIEW = ["ghiso", "vaohop", "nhapkho", "tet", "qc", ISO_VIEW, "quanly", SO, TAI_LIEU]

# view lắp từ những card nào (thứ tự hiển thị).
# D33: hai màn NHẬP LIỆU chỉ giữ việc phải gõ. Chốt ngày (hành động chốt sổ) và lưu đồ
# tồn BTP (màn hình theo dõi) chuyển hẳn sang Quản lý — quanly giờ vừa dashboard vừa
# lắp card, không còn là view standalone.
VIEW_CARDS = {
    # lich*: lịch tháng đứng CUỐI mỗi tab nhập liệu, gập sẵn (D108).
    "ghiso": ["luutrinh", "baome", "baocan", "suco", "lichghiso"],
    # D83: màn Ghi hộp của QC chỉ còn đúng việc chấm hộp. Báo sự cố về tổ Ghi sổ.
    # novaohop (D101): kho nhận vượt số chấm — QC là người phải chấm bù.
    "vaohop": ["vaohop", "novaohop", "lichvaohop"],
    # nobom: sổ nợ BOM (D97) — thành phẩm nhập lúc chưa có định mức. Đặt ngay
    # dưới phiếu nhập để thủ kho thấy phần mình vừa nhập tạm đang nằm đâu.
    # lohsd (D131): lô thành phẩm cũ chưa có HSD — tự ẩn khi không còn lô nào.
    # kiemke (D154/D155): kiểm kê kho TP theo HSD, kho BTP / xưởng cân theo lô — thủ kho / quản lý chốt.
    # tonkho (D264): tồn thật của thành phẩm — ĐẦU tab vì có cảnh báo đang âm kho; không âm thì chỉ là một dòng gập.
    "nhapkho": ["tonkho", "nhapkhotp", "kiemke", "nobom", "lohsd", "lichnhapkho"],
    # D122: vào hộp Tết — một thẻ làm trọn: số + HSD -> phiếu nhập nháp + công nhật.
    "tet": ["vaohoptet"],
    # Màn QC là view standalone: nó tự dựng cả 5 màn con (#/qc, /round/:name,
    # /incidents, /history, /review) và tự chốt quyền trong sx/api/qc.py.
    "qc": [],
    # Màn ISO (D176) cũng standalone: tự dựng các màn con #/iso/<màn>, quyền chốt ở từng API (_guard_manager…).
    ISO_VIEW: [],
    # qcnhac đứng ĐẦU: việc QC đang treo phải đập vào mắt trước cả nút chốt ngày.
    # nogia (D99): sổ nợ đơn giá vào hộp — lương khoán đang 0 đồng chờ khai giá.
    # phieuluong (D110): xem nhanh phiếu lương tháng — gập sẵn, sau thẻ chốt ngày.
    # banggia (D247): xuất bảng đơn giá công khoán ra Excel / bản in — gập sẵn, cạnh phiếu lương.
    # truyxuat (D115): truy xuất nguồn gốc 2 chiều — thay ô "nhập mã batch" cũ.
    # lichchot (D117): chốt ngày bằng lịch tháng — bấm ngày, xem nhanh, chốt luôn.
    # Thay thẻ chotngay (vẫn giữ file: lịch dùng lại phần nút chốt của nó).
    # huylui (D260): huỷ hoá đơn bị phiếu kiểm kê khoá — gập sẵn, cột phải (tra cứu / việc thỉnh thoảng).
    # locho (D261): bán thiếu hàng — nợ lô chờ đang mở; gập sẵn, cột trái cạnh các sổ nợ (việc phải theo dõi).
    "quanly": ["qcnhac", "nobom", "nogia", "novaohop", "locho", "lohsd", "kiemke", "lichchot", "truyxuat",
               "phieuluong", "banggia", "huylui", "luutrinhbtp", "nguoidung"],
}

# card nào role nào được GỌI API (chốt bảo mật thật — không phải ẩn tab)
CARD_ROLES = {
    "xuatdau": [GHI_SO],
    "luutrinh": [GHI_SO],   # lưu đồ tầng 1 (D31) — thay card xuất đậu cũ
    "luutrinhbtp": [QUAN_LY],   # lưu đồ tồn BTP tầng 2/3 (D32) — chỉ đọc, màn Quản lý
    "baome": [GHI_SO],
    "baocan": [GHI_SO],
    "suco": [GHI_SO],
    "vaohop": [VAO_HOP],
    # D33: chốt ngày về tay QUẢN LÝ. QC#2 chỉ nhập bảng vào hộp; ai chốt sổ là người
    # khác — vừa gọn màn nhập liệu, vừa tách vai đúng §2.1 (người nhập ≠ người chốt).
    # Lập phiếu nháp: người ở xưởng. DUYỆT: chỉ THU_KHO/QUAN_LY — chốt trong
    # khotp._duoc_duyet(), không phải ở đây (card này cả hai bên đều mở được).
    "nhapkhotp": [VAO_HOP, THU_KHO, QUAN_LY],
    # D122: QC Tết lập phiếu nháp + ghi công nhật. Duyệt vẫn là thủ kho (màn Nhập kho).
    "vaohoptet": [QC_TET],
    "chotngay": [QUAN_LY],
    # Tạo tài khoản là cấp quyền cho người khác — chỉ quản lý, và danh sách role gán
    # được bị đóng cứng trong sx/api/nguoidung.py.
    "nguoidung": [QUAN_LY],
    # Hộp nhắc việc QC trên dashboard quản lý. Không chứa gì bí mật — nó chỉ
    # đếm lại những thứ chính người đó có quyền xem.
    "qcnhac": [QUAN_LY],
    # Sổ nợ BOM: thủ kho XEM (phần mình nhập tạm), quản lý XỬ LÝ. Quyền xử lý chốt
    # riêng trong khotp._duoc_xu_ly_no — card mở cho cả hai, nút thì không.
    "nobom": [THU_KHO, QUAN_LY],
    # Lô cũ chưa có HSD (D131): thủ kho soát theo bao bì, quản lý cũng ghi được.
    "lohsd": [THU_KHO, QUAN_LY],
    # Kiểm kê kho TP (D154) / bán thành phẩm (D155): thủ kho + quản lý đếm / cân và CHỐT (D155: thủ kho chốt
    # luôn — sx/api/kiemke._duoc_chot); bỏ phiếu đang đếm chỉ quản lý hoặc người lập.
    "kiemke": [THU_KHO, QUAN_LY],
    # D260: huỷ hoá đơn bị phiếu kiểm kê ghi sau khoá — huỷ / lập lại phiếu kiểm kê, phiếu nhập tạm: chỉ quản lý.
    "huylui": [QUAN_LY],
    # D261: nợ lô chờ (bán khi kho thiếu hàng) — xem + trừ tay vào lô đang có: chỉ quản lý.
    "locho": [QUAN_LY],
    # D264: tồn kho thành phẩm + cảnh báo âm — chỉ đọc. Thủ kho + quản lý (như kiểm kê), QC vào hộp không thấy.
    "tonkho": [THU_KHO, QUAN_LY],
    # Sổ nợ đơn giá (D99): áp giá là SỬA LƯƠNG của người khác — chỉ quản lý.
    "nogia": [QUAN_LY],
    # Sổ nợ vào hộp (D101): QC vào hộp XEM (để chấm bù), quản lý thêm quyền BỎ QUA
    # — chốt riêng trong khotp._duoc_bo_qua_no_vh.
    "novaohop": [VAO_HOP, QUAN_LY],
    # Lịch tháng (D108): ai vào được tab nào thì xem được lịch tab đó. Chỉ đọc.
    # Phiếu lương (D110): lương của người khác — chỉ quản lý.
    "phieuluong": [QUAN_LY],
    # Bảng đơn giá khoán (D247): XUẤT ra Excel / in — đơn giá là tiền công cả xưởng, chỉ quản lý (ai đọc được
    # SX Bang Don Gia trên Desk thì xuất được từ form Desk — chốt trong sx/api/banggia._guard_bg).
    "banggia": [QUAN_LY],
    # Truy xuất (D115): đọc xuyên mọi chứng từ (mua, sản xuất, bán, lương người
    # vào hộp) — chỉ quản lý.
    # D132 (W06): Ban ISO diễn tập truy xuất (BM.02.04) — vào qua tab Truy xuất màn QC.
    "truyxuat": [QUAN_LY, ISO],
    "lichvaohop": [VAO_HOP],
    "lichghiso": [GHI_SO],
    "lichnhapkho": [VAO_HOP, THU_KHO, QUAN_LY],
    "lichchot": [QUAN_LY],
    "quanly": [],  # chỉ super roles
}


def user_roles():
    return set(frappe.get_roles())


def is_super(roles=None):
    return bool((roles or user_roles()) & SUPER_ROLES)


def co_so(roles=None):
    """User có thấy sổ nào không (W43) — hỏi sx.qc.so (định nghĩa sổ trên site). Lỗi / chưa migrate → False."""
    roles = roles or user_roles()
    try:
        from sx.qc.so import co_so as _co_so
        return _co_so(roles, is_super(roles))
    except Exception:
        return False


def allowed_views(roles=None, co_so=True):
    """Danh sách view user được vào (super = tất cả), giữ thứ tự ổn định. `co_so=False`: bỏ tab Sổ (chưa được giao
    sổ nào — xem co_so())."""
    roles = roles or user_roles()
    if is_super(roles):
        return [v for v in MOI_VIEW if co_so or v != SO]
    out = []
    for r in roles:
        for v in ROLE_VIEWS.get(r, []):
            if v not in out:
                out.append(v)
    # Sổ rồi Tài liệu luôn đứng cuối: người giữ hai vai không bị mở app vào sổ / thư viện thay vì màn làm việc.
    cuoi = [v for v in (SO, TAI_LIEU) if v in out and (co_so or v != SO)]
    return [v for v in out if v not in (SO, TAI_LIEU)] + cuoi


def view_cards(roles=None, co_so=True):
    """{view: [card...]} user được thấy = VIEW_CARDS lọc theo card user được phép."""
    roles = roles or user_roles()
    super_ = is_super(roles)
    out = {}
    for v in allowed_views(roles, co_so):
        cards = []
        for c in VIEW_CARDS.get(v, []):
            if super_ or roles & set(CARD_ROLES.get(c, [])):
                cards.append(c)
        out[v] = cards
    return out


def landing_view(roles=None, co_so=True):
    roles = roles or user_roles()
    if is_super(roles):
        return "quanly"
    views = allowed_views(roles, co_so)
    return views[0] if views else None


def guard_card(card):
    """Chặn nếu user không được gọi API của card này (super roles luôn qua)."""
    roles = user_roles()
    if is_super(roles):
        return
    if not (roles & set(CARD_ROLES.get(card, []))):
        frappe.throw(
            _("Bạn không có quyền thao tác '{0}'.").format(card), frappe.PermissionError
        )
