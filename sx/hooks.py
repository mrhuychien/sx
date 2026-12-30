app_name = "sx"
app_title = "SX"
app_publisher = "Rong Vang Hoang Gia"
app_description = "Portal San Xuat RVHG - so hoa + truy xuat nguon goc banh & bot dau xanh"
app_email = "mrhuychien@gmail.com"
app_license = "MIT"
required_apps = ["frappe", "erpnext"]

# D236: ô SX trên màn Apps của Desk — bấm vào là tới TRANG CHỦ SX (workspace "SX", sx/sx/workspace/sx/sx.json): lối vào
# portal /sx + mọi chức năng trên Desk. Route /desk/…: khớp mẫu Desk của Frappe v16 (frappe.apps.DESK_APP_PATTERN), nên
# trang vào sau đăng nhập không đổi (vẫn /desk). Logo chỉ khai ở đây, KHÔNG khai hook app_logo_url (Frappe lấy hook đó
# làm logo thanh điều hướng chung của cả Desk).
add_to_apps_screen = [
    {
        "name": "sx",
        "logo": "/assets/sx/images/sx-logo.svg",
        "title": "Sản xuất",
        "route": "/desk/sx",
        "has_permission": "sx.config.roles.co_quyen_app_desk",
    }
]

# D205: vá lỗi ERPNext trong tiến trình (sx/va_erpnext.py) — áp một lần mỗi tiến trình web / worker.
# D210: sx.do_toc đo thời gian máy chủ + SQL CHỈ khi trình duyệt xin đo (?do=1 / X-Sx-Do) → header Server-Timing.
before_request = ["sx.va_erpnext.va", "sx.do_toc.bat_dau"]
after_request = ["sx.do_toc.ket_thuc"]
before_job = ["sx.va_erpnext.va"]

# ═══ DocType Events ═══
doc_events = {
    # D120: BOM / Item đổi giữa request -> bỏ bộ nhớ tạm get_bom_active / items_tp.
    "BOM": {"on_submit": "sx.utils.xoa_nho", "on_cancel": "sx.utils.xoa_nho",
            "on_update_after_submit": "sx.utils.xoa_nho"},
    "Item": {"on_update": "sx.utils.xoa_nho"},
    "SX Bang Don Gia": {"on_update": "sx.utils.xoa_nho", "on_trash": "sx.utils.xoa_nho"},
    # D121: QC chấm (lưu / chốt bảng vào hộp) -> trừ nợ vào hộp ngay lúc đó, thay vì
    # mỗi lần mở thẻ sổ nợ.
    # D123: lưu / xoá bảng -> ngày đó cần đồng bộ lương (không còn chốt Vào hộp).
    # D267: mỗi số đổi trên bảng -> một dòng lịch sử (mọi đường ghi: màn Ghi hộp, Tết, công khoán chung, Desk).
    "SX Bang Vao Hop": {"on_update": ["sx.api.khotp.doi_soat_sau_cham",
                                      "sx.api.dongbo.sau_luu_bang", "sx.api.lichsughop.sau_luu"],
                        "on_submit": "sx.api.khotp.doi_soat_sau_cham",
                        "on_trash": ["sx.api.dongbo.sau_luu_bang", "sx.api.lichsughop.truoc_xoa"]},
    "SX Nhap Bot": {
        "on_submit": "sx.api.tang1.on_submit_nhap_bot",
        "on_cancel": "sx.api.tang1.on_cancel_nhap_bot",
    },
    # BM.07.03 — kiểm nguyên liệu đầu vào. W10 (D138): chuyển sang phiếu nhập mua
    # (Purchase Receipt); hoá đơn mua có trừ kho (đường cũ) vẫn kiểm như trước.
    # W09 (D138): mua của NCC chưa duyệt BM.07.02 → chỉ cảnh báo.
    # W14 (D139): kiểm xe BM.09.01 — chạy TRƯỚC tiep_nhan: xe không đạt ép dòng Cách ly,
    # tiep_nhan mới đưa dòng Cách ly vào kho cách ly.
    # D226/D227: duyệt phiếu → dòng mã có lô chưa chọn Batch No thì tự tạo lô {viết tắt NCC}-{prefix mã hàng}-{DDMMYY
    # ngày nhập}; số lô NCC + NSX / HSD ghi vào lô. before_submit = trước on_submit của ERPNext (lập bundle lô từ ô Batch
    # No); đứng SAU kiem_xe (xe chặn thì khỏi tạo lô).
    # D272: không cho gửi chứng từ có ngày giờ ghi sổ ở tương lai — ĐẦU before_validate của mọi chứng từ bán / mua / kho.
    "Purchase Receipt": {
        "before_validate": "sx.api.gio_ghi_so.chan",
        "validate": ["sx.qc.kiem_xe.validate", "sx.qc.tiep_nhan.validate", "sx.qc.ncc.canh_bao_mua"],
        "before_submit": ["sx.qc.kiem_xe.before_submit", "sx.api.lo_mua.tao_lo"],
        "on_submit": "sx.qc.tiep_nhan.on_submit",
    },
    "Purchase Invoice": {
        "before_validate": "sx.api.gio_ghi_so.chan",
        "validate": ["sx.qc.tiep_nhan.validate", "sx.qc.ncc.canh_bao_mua"],
        "before_submit": "sx.api.lo_mua.tao_lo",
        "on_submit": "sx.qc.tiep_nhan.on_submit",
    },
    "Purchase Order": {"validate": "sx.qc.ncc.canh_bao_mua"},
    "Supplier": {"validate": "sx.qc.ncc.validate_supplier"},
    # W13 (D135): sổ khiếu nại BM.11.01 trên Issue — tự tìm lô theo (sản phẩm, HSD),
    # đóng / mở lại chỉ Ban ISO hoặc người được giao (chặn cả Desk).
    "Issue": {"validate": "sx.qc.khieu_nai.validate"},
    # W06 (D132): bán trừ kho thành phẩm phải chọn đúng lô (HSD) — truy xuất xuôi.
    # W26 (D136): hàng trả về nhập kho riêng; lô thu hồi bị khoá xuất — kiểm cả lúc
    # on_submit vì lô do ERPNext tự chọn chỉ có bundle trong on_submit.
    # W08 (D137): lô thành phẩm chưa duyệt kiểm tra xuất xưởng BM.08.04 → không bán.
    # D198: chứng từ lập TRƯỚC lúc mã được kiểm kê bật lô (phiếu POS gộp lúc đóng ca, hoá đơn cũ huỷ / sửa) ghi sổ
    # KHÔNG lô như lúc lập — tạm tắt lô đứng ĐẦU before_submit / before_cancel, bật lại đứng CUỐI on_submit / on_cancel.
    # D222: dòng bán quá số còn của lô đang chọn → chia sang các lô khác (như POS, D221) — sau chốt thiếu lô, trước chốt
    # thu hồi / xuất xưởng (xét đúng các lô sẽ ghi); gửi xong báo lại các dòng đã chia (on_submit, sau các chốt).
    "Sales Invoice": {"before_validate": ["sx.api.gio_ghi_so.chan", "sx.api.pos_lo.truoc_kiem_gop"],
                      "validate": ["sx.api.thuhoi.kho_tra_ve", "sx.qc.kiem_xe.validate"],
                      "before_submit": ["sx.api.lo_cu.tam_tat_lo", "sx.api.banhang.kiem_lo_ban", "sx.api.pos_lo.chia_lo",
                                        "sx.api.thuhoi.kiem_xuat", "sx.api.xuatxuong.kiem_ban",
                                        "sx.qc.kiem_xe.before_submit"],
                      "on_submit": ["sx.api.thuhoi.kiem_xuat", "sx.api.xuatxuong.kiem_ban", "sx.api.pos_lo.bao_chia",
                                    "sx.api.lo_cu.bat_lai_lo"],
                      "before_cancel": "sx.api.lo_cu.tam_tat_lo",
                      "on_cancel": ["sx.api.lo_cho.huy_theo", "sx.api.lo_cu.bat_lai_lo"]},
    "Delivery Note": {"before_validate": "sx.api.gio_ghi_so.chan",
                      "validate": "sx.api.thuhoi.kho_tra_ve",
                      "before_submit": ["sx.api.lo_cu.tam_tat_lo", "sx.api.banhang.kiem_lo_ban", "sx.api.pos_lo.chia_lo",
                                        "sx.api.thuhoi.kiem_xuat", "sx.api.xuatxuong.kiem_ban"],
                      "on_submit": ["sx.api.thuhoi.kiem_xuat", "sx.api.xuatxuong.kiem_ban", "sx.api.pos_lo.bao_chia",
                                    "sx.api.lo_cu.bat_lai_lo"],
                      "before_cancel": "sx.api.lo_cu.tam_tat_lo",
                      "on_cancel": ["sx.api.lo_cho.huy_theo", "sx.api.lo_cu.bat_lai_lo"]},
    # D261: bán thiếu hàng → phần thiếu vào lô chờ (pos_lo.chia_lo + sx.api.lo_cho). Huỷ chứng từ → huỷ phiếu xuất trả nợ
    # (lô mới nhận lại) rồi phiếu nhập tạm của nó — đứng trước bat_lai_lo (D198: bật lại lô đứng CUỐI).
    # D221: dòng POS bán quá số còn của lô đang gắn → chia sang các lô khác (một gói lô nhiều lô) — đứng ĐẦU, để chốt
    # thu hồi / xuất xưởng xét đúng các lô sẽ ghi.
    "POS Invoice": {"before_validate": ["sx.api.gio_ghi_so.chan", "sx.api.pos_lo.bo_lo_pos"],
                    "before_submit": ["sx.api.pos_lo.chia_lo", "sx.api.thuhoi.kiem_xuat", "sx.api.xuatxuong.kiem_ban"],
                    "on_submit": ["sx.api.thuhoi.kiem_xuat", "sx.api.xuatxuong.kiem_ban"]},
    # D263: chuyển kho đưa hàng vào kho đang nợ lô chờ → tự trừ nợ (sau chốt thu hồi); huỷ phiếu chuyển → gỡ phần đã trừ
    # TRƯỚC khi ERPNext rút hàng (before_cancel — on_cancel thì lô đã âm, không huỷ được).
    # D270: phiếu chuyển kho mà kho đi thiếu → chia lô, phần thiếu vào lô chờ, như hoá đơn. Ở before_validate vì validate
    # của ERPNext lúc gửi đã tự dựng gói lô cho dòng để trống lô.
    "Stock Entry": {"before_validate": ["sx.api.gio_ghi_so.chan", "sx.api.pos_lo.chia_chuyen"],
                    "before_submit": "sx.api.thuhoi.kiem_xuat",
                    "on_submit": ["sx.api.thuhoi.kiem_xuat", "sx.api.pos_lo.bao_chia", "sx.api.lo_cho.tra_sau_chuyen"],
                    "before_cancel": "sx.api.lo_cho.truoc_huy_chuyen",
                    "on_cancel": "sx.api.lo_cho.huy_theo"},
    "Batch": {"validate": "sx.api.thuhoi.kiem_sua_batch"},
    # D217: Stock Reconciliation chỉ đặt lại các LÔ — mã có lô mà kho còn phần không lô thì nhắc (không chặn).
    "Stock Reconciliation": {"before_validate": "sx.api.gio_ghi_so.chan",
                             "validate": "sx.api.lo_cu.canh_bao_reco"},
}

# D123: lưới an toàn của đồng bộ ngầm — ngày còn dấu "cần đồng bộ" (job nền lỡ,
# worker vừa khởi động lại…) được làm trong vòng 5 phút.
scheduler_events = {
    "cron": {"*/5 * * * *": ["sx.api.dongbo.chay_tat_ca"]},
    # W17 (D143): thiết bị đo quá hạn kiểm → ngừng dùng + phiếu sự cố (một phiếu gộp mỗi ngày).
    "daily": ["sx.qc.thiet_bi.quet_qua_han"],
}

# W42 (D171): đầu trang in chung — template gọi sx_dau_trang(mã, tên) qua macro sx/qc/_dau_trang.html (mã, lần BH
# tra trong thư viện tài liệu).
jinja = {"methods": ["sx.qc.mau_in.sx_dau_trang"]}

# Tạo role còn thiếu — chỉ TẠO, không sửa role đã có (D105).
after_install = ["sx.setup.dam_bao_role", "sx.api.mfg.bat_lo_he_thong"]
after_migrate = ["sx.setup.dam_bao_role", "sx.api.mfg.bat_lo_he_thong"]

# ═══ Fixtures ═══
fixtures = [
    # Role KHÔNG còn là fixture (D105): fixtures bị xoá-tạo-lại mỗi lần migrate,
    # và tạo lại role là Frappe đăng xuất người giữ role đó. Xem sx.setup.dam_bao_role.
    # Hai module: SX (cũ) và QC (D85+). Để "=" "SX" thì lần export-fixtures sau
    # lặng lẽ xoá sạch custom field của QC khỏi file.
    {"doctype": "Custom Field", "filters": [["module", "in", ["SX", "QC"]]]},
    {"doctype": "Print Format", "filters": [["module", "in", ["SX", "QC"]]]},
]

# www/sx.html tu serve /sx
website_route_rules = []
# D268: JS / CSS của /sx, /qlsx theo đường dẫn mang phiên bản /sx-assets/<phiên bản>/… (sx/asset_renderer.py)
page_renderer = ["sx.asset_renderer.SXAssetRenderer"]
