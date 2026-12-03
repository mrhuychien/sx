"""Phiếu lương sản lượng — ĐỘC LẬP, không dùng phiếu lương của app khác (D69).

Trước D69, chốt ngày ghi thẳng vào `SalaryProduct` của app lam-luong: ghi đè nguyên
dòng của ngày đó (sp1..sp6 / sl1..sl6 / dg1..dg6 / tt1..tt6 + tienanca + andem).
Ba vấn đề với cách đó, và cả ba đều là lý do bỏ:
  · Trần 6 loại/ngày. Từ D68 QC ghi theo MÃ HÀNG, một người một ngày dễ quá 6 mã.
  · Toàn bộ công thức nằm trong Client Script — chỉ chạy khi mở form trên Desk. Ghi
    bằng API thì không công thức nào chạy, số trên phiếu là số ai đó phải tự tính.
  · Ghi đè dữ liệu của app khác bằng ignore_permissions là chỗ hỏng ngầm chực chờ.

Phiếu này giữ NGUYÊN mọi quy tắc tính của bảng lương đang dùng (chép từ Client
Script), chỉ khác: tính ở SERVER lúc validate, nên gọi bằng API hay bấm trên Desk
đều ra một kết quả.

═══ QUY TẮC (giữ nguyên từ bảng lương hiện hành) ═══
  tiền ăn ngày   = ăn ca × đơn giá ăn ca + ăn đêm × đơn giá ăn đêm
  lương SP ngày  = Σ (số lượng × đơn giá) các dòng chi tiết của ngày — dòng làm theo giờ (D225): số giờ × đơn giá
  thu nhập ngày  = lương SP ngày × HỆ SỐ + tiền ăn        (hệ số 1.2 nếu Chủ nhật / ngày tính như Chủ nhật:
                   SX Settings → "Ngày tính như Chủ nhật", mặc định 1/1, 27/7, 24/11 — D241)
  ngày công      = số ngày có ăn ca  +  0,5 × số ngày chỉ có ăn đêm
                   công nhân GHI GỘP cả tháng (SX Settings → "Công nhân ghi gộp cả tháng", D249 — vd rang đỗ: cuối
                   tháng ghi một dòng sản lượng + số suất ăn ca): ngày công = TỔNG số suất ăn ca (dòng chỉ ăn đêm:
                   0,5 × số suất); dòng không nhân hệ số Chủ nhật; thiếu đúng 1 công coi như nghỉ Chủ nhật (D246)
  chuyên cần     = ngưỡng thường nếu ngày công > 25 hoặc ≥ (ngày SX − 0,5)
                   ngày SX > 29 và thiếu < 1 công -> mức cao (tháng cao điểm cao hơn)
                   ngày SX > 29, chỉ nghỉ 1 ngày Chủ nhật (/ ngày tính như Chủ nhật), ngày thường đủ -> mức cao
                   thường (300.000) cả tháng cao điểm — D246, quy chế 09/TB-HGC §2
  hỗ trợ ngày công = (ngày công chuẩn − ngày công) × đơn giá, chỉ khi ngày SX < chuẩn
                     và thiếu < 1 công. Tháng 2 không tính (Tết nguyên đán — chủ xưởng xác nhận 01/12/2026).
  thưởng thâm niên = 5% × (lương SP tháng này + 2 tháng liền trước)
  tổng thu nhập  = lương SP + tiền ăn + hỗ trợ + chuyên cần + hỗ trợ ngày công + thâm niên
  bảo hiểm       = mức trừ / tháng trên HỒ SƠ công nhân (Employee → "Bảo hiểm" — như lương công nhật), lấy lại mỗi
                   lần phiếu được tính; tích "Nhập tay bảo hiểm" thì giữ số gõ trên phiếu (D244). Công nhật được
                   thêm vào bảng ghi hộp (D248): 0 — bảo hiểm đã trừ ở phiếu lương công nhật của họ
  thực nhận      = tổng thu nhập − (tiền phạt + bảo hiểm)

Mọi con số cấu hình nằm ở SX Settings, không hardcode: đổi mức ăn ca giữa năm là
chuyện thường, mà sửa code để đổi một con số thì lần sau không ai dám đổi.
"""

import calendar
import re
from datetime import date

import frappe
from frappe import _
from frappe.model.document import Document
from frappe.utils import cint, flt, getdate

from sx.utils import get_settings

# D241: ngày công nhân đi làm được tính NHƯ đi làm Chủ nhật (lương SP ngày × hệ số). Trước D241 chỉ có 1/1 gõ cứng;
# chủ xưởng thêm 27/7 và 24/11 (hỏi 24/11/2026). Danh sách ở SX Settings → "Ngày tính như Chủ nhật"; ô trống = mặc định.
NGAY_NHU_CHU_NHAT = "01/01, 27/07, 24/11"

# D244: mức trừ bảo hiểm / tháng nằm trên HỒ SƠ công nhân — Employee → "Bảo hiểm" (custom field có sẵn của site; lương
# công nhật SalaryDay fetch ô này về `baohiem` từ trước). Trước D244 phiếu khoán để ô Bảo hiểm trống — phải gõ tay từng
# phiếu, quên là công nhân không bị trừ (hỏi 30/11/2026: "phiếu lương công khoán không load phần bảo hiểm").
F_BAO_HIEM_HO_SO = "custom_bảo_hiểm"


def _cau_hinh():
    """Đọc tham số lương từ SX Settings, có mặc định = mức đang dùng thực tế."""
    s = get_settings()

    def lay(field, mac_dinh):
        v = s.get(field)
        return flt(v) if v not in (None, "") else mac_dinh

    thang_cao = str(s.get("thang_cao_diem") or "11,12,1")
    return {
        "an_ca": lay("tien_an_ca", 20000),
        "an_dem": lay("tien_an_dem", 10000),
        "he_so_le": lay("he_so_ngay_le", 1.2),
        "ngay_he_so": doc_ngay_he_so(str(s.get("ngay_nhu_chu_nhat") or "").strip() or NGAY_NHU_CHU_NHAT),
        "cc_dat": lay("chuyen_can_dat", 200000),
        "cc_du": lay("chuyen_can_du", 300000),
        "cc_du_cao_diem": lay("chuyen_can_du_cao_diem", 1000000),
        "ngay_cong_chuan": lay("ngay_cong_chuan", 22),
        "ho_tro_moi_ngay": lay("ho_tro_ngay_cong", 70000),
        "tham_nien": lay("ty_le_tham_nien", 0.05),
        "thang_cao_diem": {
            cint(x) for x in thang_cao.replace(" ", "").split(",") if x.strip().isdigit()
        },
    }


def doc_ngay_he_so(chuoi):
    """Ô "Ngày tính như Chủ nhật" (SX Settings) → (mọi năm {(ngày, tháng)}, riêng năm {date}, mục sai [chuỗi]).

    Mỗi mục `dd/mm` = ngày đó MỌI năm, `dd/mm/yyyy` = riêng năm đó (ngày lễ âm lịch đổi ngày dương mỗi năm); dấu ngăn
    ngày / - . đều được; các mục cách nhau dấu phẩy, chấm phẩy, khoảng trắng hay xuống dòng. Ngày không có thật (31/04,
    30/02, 29/02/2027) là mục sai — SX Settings chặn lưu; lúc tính lương mục sai bị bỏ qua. 29/02 mọi năm: chỉ năm nhuận."""
    hang_nam, rieng, sai = set(), set(), []
    for muc in re.split(r"[,;\s]+", str(chuoi or "")):
        if not muc:
            continue
        m = re.fullmatch(r"(\d{1,2})[/.-](\d{1,2})(?:[/.-](\d{4}))?", muc)
        try:
            if not m:
                raise ValueError(muc)
            ngay, thang = int(m[1]), int(m[2])
            if m[3]:
                rieng.add(date(int(m[3]), thang, ngay))
            else:
                date(2000, thang, ngay)          # ngày có thật không — năm 2000 nhuận nên 29/02 qua
                hang_nam.add((ngay, thang))
        except ValueError:
            sai.append(muc)
    return hang_nam, rieng, sai


def bao_hiem_ho_so(employee):
    """Mức trừ bảo hiểm / tháng trên hồ sơ công nhân (D244). None khi site không có field đó hoặc không có mã nhân viên
    — phiếu khi đó giữ nguyên số đang có (không tự về 0)."""
    if not employee or not frappe.get_meta("Employee").has_field(F_BAO_HIEM_HO_SO):
        return None
    return flt(frappe.db.get_value("Employee", employee, F_BAO_HIEM_HO_SO))


def cong_nhat_ghi_hop():
    """D248: mã Employee của công nhật được thêm vào bảng ghi hộp (SX Settings → "Công nhật thêm vào bảng ghi hộp").
    Họ có HAI phiếu lương một tháng — công nhật (SalaryDay, app ns) và phiếu khoán này; khoản tính một lần mỗi tháng
    (bảo hiểm) nằm ở phiếu công nhật."""
    return {r.get("employee") for r in (get_settings().get("them_ghi_hop") or []) if r.get("employee")}


def cong_nhan_ghi_gop():
    """D249: mã Employee của công nhân ăn theo sản lượng được ghi GỘP cả tháng một lần (SX Settings → "Công nhân ghi gộp
    cả tháng") — hỏi 03/12/2026: công nhân rang đỗ HR-EMP-00064, "cuối tháng tổng hợp ghi 1 lần sản lượng và ăn ca …
    tính số lượng ăn ca bằng số ngày công để xét chuyên cần"."""
    return {r.get("employee") for r in (get_settings().get("ghi_gop_thang") or []) if r.get("employee")}


def cong_cua_dong(r, gop=False):
    """Công của MỘT dòng ngày. Thường: có ăn ca = 1, chỉ ăn đêm = 0,5. Ghi gộp cả tháng (D249): dòng mang số suất của
    nhiều ngày → công = số suất ăn ca; dòng chỉ có ăn đêm = 0,5 × số suất (cùng quy tắc, nhân theo số suất)."""
    ca, dem = cint(r.an_ca), cint(r.an_dem)
    if gop:
        return ca if ca > 0 else 0.5 * dem if dem > 0 else 0
    return 1 if ca > 0 else 0.5 if dem > 0 else 0


def so_ngay_he_so(thang, nam, ngay_he_so=None):
    """Số ngày hưởng hệ số (Chủ nhật + ngày tính như Chủ nhật) trong tháng — D246. Tháng / năm hỏng → None."""
    try:
        so_ngay = calendar.monthrange(cint(nam), cint(thang))[1]
    except Exception:
        return None
    return sum(1 for d in range(1, so_ngay + 1) if _la_ngay_he_so(date(cint(nam), cint(thang), d), ngay_he_so))


def _la_ngay_he_so(ngay, ngay_he_so=None):
    """Ngày hưởng hệ số: Chủ nhật, và các ngày tính như Chủ nhật (`doc_ngay_he_so`; không truyền → mặc định
    1/1, 27/7, 24/11). Trước D241: Chủ nhật và 1/1 gõ cứng — ngày khác do chủ xưởng / bộ phận lương quyết."""
    d = getdate(ngay)
    hang_nam, rieng, _sai = ngay_he_so or doc_ngay_he_so(NGAY_NHU_CHU_NHAT)
    return d.weekday() == 6 or (d.day, d.month) in hang_nam or d in rieng


class SXPhieuLuong(Document):
    def validate(self):
        self.validate_ky()
        cf = _cau_hinh()
        cf["gop"] = bool(self.employee) and self.employee in cong_nhan_ghi_gop()      # D249
        self.tinh_chi_tiet(cf)
        self.tinh_theo_ngay(cf)
        self.tinh_phat()
        self.lay_bao_hiem()
        self.tinh_tong(cf)
        if self.docstatus == 0:
            self.trang_thai = "Nháp"

    def validate_ky(self):
        if not 1 <= cint(self.thang) <= 12:
            frappe.throw(_("Tháng phải từ 1 đến 12."))
        trung = frappe.db.exists(
            "SX Phieu Luong",
            {"employee": self.employee, "thang": self.thang, "nam": self.nam,
             "docstatus": ("<", 2), "name": ("!=", self.name)},
        )
        if trung:
            frappe.throw(
                _("{0} đã có phiếu lương tháng {1}/{2}: {3}. Mỗi người một phiếu "
                  "mỗi tháng.").format(self.ten_nhan_vien or self.employee,
                                       self.thang, self.nam, trung)
            )
        # Dòng lạc tháng là dấu hiệu nhập nhầm — bắt ngay, đừng để nó lặng lẽ
        # cộng vào lương tháng này.
        for r in list(self.dong) + list(self.chi_tiet):
            d = getdate(r.ngay)
            if d.month != cint(self.thang) or d.year != cint(self.nam):
                frappe.throw(
                    _("Ngày {0} không thuộc tháng {1}/{2}.").format(
                        frappe.utils.formatdate(r.ngay), self.thang, self.nam)
                )

    def tinh_chi_tiet(self, cf):
        """Thành tiền từng dòng. Dòng làm theo giờ (D225) = số giờ × đơn giá / giờ — công khoán ra làm việc tính giờ,
        trả như lương sản phẩm của ngày đó (hệ số ngày lễ, thâm niên). Dòng sản phẩm phải có mã hàng (ô Mã hàng hết
        bắt buộc trên form vì dòng làm theo giờ không có mã)."""
        for r in self.chi_tiet:
            if cint(r.get("theo_gio")):
                if flt(r.get("so_gio")) <= 0:
                    frappe.throw(_("Dòng chi tiết {0}: làm theo giờ mà chưa có số giờ.").format(r.idx))
                r.san_pham, r.cach_lam, r.so_luong = None, None, 0
                r.ten_san_pham = _("Làm theo giờ")      # cột Tên hàng trên lưới Desk
                r.thanh_tien = flt(r.don_gia) * flt(r.so_gio)
                continue
            if not r.san_pham:
                frappe.throw(_("Dòng chi tiết {0}: chưa chọn mã hàng.").format(r.idx))
            r.so_gio = 0
            r.thanh_tien = flt(r.don_gia) * cint(r.so_luong)
        # D234: lưới Chi tiết đọc theo NGÀY — một ngày làm những gì, đơn giá, thành tiền. Chốt lại một ngày cũ thì
        # _thay_ngay xoá dòng của ngày đó rồi thêm lại ở CUỐI danh sách; xếp theo ngày, trong ngày sản phẩm trước, làm
        # theo giờ sau, còn lại giữ thứ tự ghi (sắp xếp ổn định).
        self.chi_tiet = sorted(self.chi_tiet, key=lambda r: (getdate(r.ngay), cint(r.get("theo_gio"))))
        for i, r in enumerate(self.chi_tiet, start=1):
            r.idx = i

    def tinh_theo_ngay(self, cf):
        """Σ chi tiết về từng ngày, rồi áp hệ số ngày lễ."""
        THU = ["Thứ 2", "Thứ 3", "Thứ 4", "Thứ 5", "Thứ 6", "Thứ 7", "Chủ nhật"]
        sp_theo_ngay = {}
        for r in self.chi_tiet:
            k = str(getdate(r.ngay))
            sp_theo_ngay[k] = sp_theo_ngay.get(k, 0) + flt(r.thanh_tien)

        co_dong = {str(getdate(r.ngay)) for r in self.dong}
        # Ngày có sản lượng mà chưa có dòng ngày -> tự thêm, nếu không lương sản
        # phẩm của ngày đó rơi mất mà bảng vẫn trông đầy đủ.
        for k in sorted(set(sp_theo_ngay) - co_dong):
            self.append("dong", {"ngay": k, "an_ca": 0, "an_dem": 0})

        for r in self.dong:
            d = getdate(r.ngay)
            r.thu = THU[d.weekday()]
            r.tien_an = (cint(r.an_ca) * cf["an_ca"] + cint(r.an_dem) * cf["an_dem"])
            r.luong_sp = flt(sp_theo_ngay.get(str(d), 0))
            # D249: dòng ghi gộp cả tháng — ngày trên dòng chỉ là ngày GHI (cuối tháng), không phải ngày làm; rơi vào
            # Chủ nhật (31/01/2027) mà nhân hệ số là sản lượng cả tháng tăng 20%.
            r.he_so = cf["he_so_le"] if not cf.get("gop") and _la_ngay_he_so(d, cf["ngay_he_so"]) else 1.0
            r.thu_nhap_ngay = r.luong_sp * flt(r.he_so) + flt(r.tien_an)
        self.dong = sorted(self.dong, key=lambda r: getdate(r.ngay))
        for i, r in enumerate(self.dong, start=1):
            r.idx = i

    def lay_bao_hiem(self):
        """D244: bảo hiểm khấu trừ = mức trên hồ sơ công nhân, lấy lại MỖI lần phiếu được tính (chốt ngày, lưu, duyệt):
        hồ sơ đổi mức thì phiếu nháp của tháng theo ngay lần tính sau; phiếu đã duyệt giữ số lúc duyệt. Tích "Nhập tay
        bảo hiểm" (bao_hiem_tay) thì giữ đúng số gõ trên phiếu, kể cả 0 — vd tháng không trừ.
        D248: công nhật được thêm vào bảng ghi hộp → 0 (đã trừ ở phiếu công nhật)."""
        if cint(self.get("bao_hiem_tay")):
            return
        # D248: công nhật được thêm vào bảng ghi hộp — mức trên hồ sơ đã trừ ở phiếu lương công nhật (SalaryDay lấy
        # cùng ô hồ sơ); lấy nữa ở đây là trừ HAI lần một tháng. Cần trừ ở phiếu này thì tích "Nhập tay bảo hiểm".
        if self.employee and self.employee in cong_nhat_ghi_hop():
            self.bao_hiem = 0
            return
        muc = bao_hiem_ho_so(self.employee)
        if muc is not None:
            self.bao_hiem = muc

    def tinh_phat(self):
        for r in self.phat:
            r.thanh_tien = flt(r.so_luong) * flt(r.gia_tien)
        self.tien_phat = sum(flt(r.thanh_tien) for r in self.phat)

    def tinh_tong(self, cf):
        self.luong_san_pham = sum(
            flt(r.thu_nhap_ngay) - flt(r.tien_an) for r in self.dong)
        self.tien_an = sum(flt(r.tien_an) for r in self.dong)

        # Ngày công: có ăn ca = 1 công; chỉ ăn đêm = nửa công. Ghi gộp cả tháng (D249): = tổng số suất ăn ca.
        self.ngay_cong = sum(cong_cua_dong(r, cf.get("gop")) for r in self.dong)

        self.chuyen_can = self._chuyen_can(cf)
        self.ho_tro_ngay_cong = self._ho_tro_ngay_cong(cf)
        self._tham_nien(cf)

        self.tong_khau_tru = flt(self.tien_phat) + flt(self.bao_hiem)
        self.tong_tien = (
            flt(self.luong_san_pham) + flt(self.tien_an) + flt(self.ho_tro)
            + flt(self.chuyen_can) + flt(self.ho_tro_ngay_cong)
            + flt(self.thuong_tham_nien)
        )
        self.luong_thuc_nhan = flt(self.tong_tien) - flt(self.tong_khau_tru)

    def _chuyen_can(self, cf):
        ngay_sx = flt(self.ngay_san_xuat)
        cong = flt(self.ngay_cong)
        muc = 0.0
        if cong > 25 or (ngay_sx and cong >= ngay_sx - 0.5):
            muc = cf["cc_dat"]
        # Tháng xưởng chạy gần như không nghỉ mà vẫn đi đủ -> mức cao hơn hẳn.
        # Điều kiện này ĐÈ lên mức thường, đúng thứ tự của bảng lương đang dùng.
        if ngay_sx > 29 and ngay_sx - cong < 1:
            muc = (cf["cc_du_cao_diem"] if cint(self.thang) in cf["thang_cao_diem"]
                   else cf["cc_du"])
        # D246 — quy chế 09/TB-HGC §2 "nghỉ 01 ngày vào chủ nhật … vẫn được thưởng chuyên cần" (chủ xưởng xác nhận
        # 01/12/2026: xưởng chạy cả tháng mà chỉ nghỉ 1 ngày Chủ nhật → 300.000, cả tháng cao điểm — mức 1.000.000 đòi
        # đủ 100% cả Chủ nhật). Thiếu đúng 1 công, và ngày thường đi đủ (ngày SX − số Chủ nhật / ngày như Chủ nhật).
        elif ngay_sx > 29 and ngay_sx - cong <= 1 and self._nghi_chi_chu_nhat(cf, ngay_sx, cong):
            muc = cf["cc_du"]
        return muc

    def _nghi_chi_chu_nhat(self, cf, ngay_sx, cong):
        """Phần công thiếu nằm hết ở ngày Chủ nhật / ngày tính như Chủ nhật: công ngày thường ≥ ngày SX − số ngày đó
        trong tháng (xưởng chạy cả tháng thì chạy cả các ngày đó). Công một dòng: ăn ca = 1, chỉ ăn đêm = 0,5."""
        n_cn = so_ngay_he_so(self.thang, self.nam, cf["ngay_he_so"])
        if n_cn is None:
            return False
        # D249: công Chủ nhật đếm theo DÒNG (tối đa 1 / dòng) cả với người ghi gộp — dòng gộp mang công của cả tháng
        # chứ không phải của ngày ghi; đếm theo số suất thì ghi gộp vào Chủ nhật là mất mức này. Hệ quả: người ghi gộp
        # thiếu đúng 1 công luôn được coi như nghỉ Chủ nhật (không biết nghỉ ngày nào), ghi vào thứ mấy cũng vậy.
        cong_cn = sum(cong_cua_dong(r) for r in self.dong if _la_ngay_he_so(r.ngay, cf["ngay_he_so"]))
        return cong - cong_cn >= ngay_sx - n_cn

    def _ho_tro_ngay_cong(self, cf):
        """Xưởng chạy ÍT ngày hơn chuẩn mà công nhân đi đủ -> bù cho phần thiếu.

        Đây là bù do THIẾU VIỆC, không phải do người ta nghỉ, nên chỉ tính khi
        người ta đi gần như đủ số ngày xưởng chạy."""
        if cint(self.thang) == 2:
            return 0.0   # tháng 2 không tính, theo quy tắc đang dùng
        ngay_sx = flt(self.ngay_san_xuat)
        cong = flt(self.ngay_cong)
        chuan = cf["ngay_cong_chuan"]
        if not (ngay_sx and ngay_sx < chuan and ngay_sx - cong < 1):
            return 0.0
        thieu = chuan - cong - (0.5 if abs(ngay_sx - cong - 0.5) < 1e-9 else 0)
        return max(0.0, thieu) * cf["ho_tro_moi_ngay"]

    def _tham_nien(self, cf):
        if not cint(self.tinh_thuong_tham_nien):
            self.tham_nien_thang_nay = 0
            self.tham_nien_thang_truoc = 0
            self.tham_nien_thang_truoc_nua = 0
            self.thuong_tham_nien = 0
            return
        ty = cf["tham_nien"]

        def luong_sp(lui):
            th, na = cint(self.thang) - lui, cint(self.nam)
            while th < 1:
                th += 12
                na -= 1
            return flt(frappe.db.get_value(
                "SX Phieu Luong",
                {"employee": self.employee, "thang": th, "nam": na,
                 "docstatus": ("<", 2)},
                "luong_san_pham"))

        self.tham_nien_thang_nay = flt(self.luong_san_pham) * ty
        self.tham_nien_thang_truoc = luong_sp(1) * ty
        self.tham_nien_thang_truoc_nua = luong_sp(2) * ty
        self.thuong_tham_nien = (flt(self.tham_nien_thang_nay)
                                 + flt(self.tham_nien_thang_truoc)
                                 + flt(self.tham_nien_thang_truoc_nua))

    def before_submit(self):
        # D99: còn dòng nợ đơn giá mà duyệt là khoá cứng nó ở 0 đồng.
        from sx.api.nogia import chan_duyet_phieu_luong
        chan_duyet_phieu_luong(self)
        self.trang_thai = "Đã duyệt"

    def on_cancel(self):
        self.db_set("trang_thai", "Đã huỷ", update_modified=False)
