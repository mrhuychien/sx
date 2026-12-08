"""Tính lại ĐƠN GIÁ trên phiếu lương khoán NHÁP theo bảng đơn giá hiện tại (D251, 08/12/2026).

Hỏi: "Khi sửa đơn giá, phiếu lương nháp có tự cập nhật theo bảng giá mới không?" — KHÔNG, và cố ý (docstring `SX Bang
Don Gia`): giá chốt vào bảng ghi hộp lúc lưu ngày đó, sửa bảng giá chỉ ảnh hưởng những lần lưu SAU. Muốn đổi giá một mã
cho cả tháng phải mở lại từng ngày có mã đó. Hàm này làm đúng việc ấy một lượt, CÓ XEM TRƯỚC:

  · chỉ phiếu NHÁP. Phiếu đã duyệt không đụng — nhưng nếu giá lệch thì liệt kê ra để người làm lương biết phải huỷ duyệt
    phiếu nào (app Nhân sự → Bảng lương tháng → ↩ Huỷ duyệt);
  · từng dòng sản phẩm tra giá theo ĐÚNG luật của bảng ghi hộp (`don_gia_ap_dung(ngày của dòng)` + `tra_don_gia`: bảng có
    hiệu lực cho ngày đó, ưu tiên đúng cách làm, giá tạm 1 đồng = chưa có giá) — nên lưu lại bảng ghi hộp ngày đó cũng ra
    đúng số này;
  · dòng đang 0 đồng (nợ đơn giá) KHÔNG đụng: đó là việc của "Áp giá" (sx.api.nogia.ap_gia — đóng luôn sổ nợ). Chỉ đếm
    và nhắc;
  · dòng đang có giá mà bảng giá nay không tra ra giá (xoá dòng giá, đổi thành giá tạm) → GIỮ giá đang ghi, báo ra —
    không tự biến tiền công đã chấm thành 0;
  · dòng làm theo giờ không thuộc bảng đơn giá — không đụng;
  · số "mới" trên bản xem trước do CHÍNH `validate` của phiếu tính (trong bộ nhớ, chưa lưu) — hệ số Chủ nhật / ngày lễ,
    thâm niên… đều đã vào; lúc ghi là `doc.save()` nên ra đúng số đã xem;
  · lúc ghi, bảng ghi hộp của các ngày đó (dòng của đúng người + mã + cách làm), tổng bảng và tổng lương sản phẩm của
    ngày được sửa theo — báo cáo theo ngày khớp phiếu lương (như Áp giá);
  · `chenh` = tổng chênh thực nhận người bấm đã thấy ở bản xem trước: lúc ghi tính lại mà ra số khác (bảng giá / phiếu
    vừa đổi) thì DỪNG, không ghi gì — không ghi một con số chưa ai nhìn;
  · mỗi phiếu một savepoint, ghi một bình luận lên phiếu (đổi mã nào, giá cũ → mới, thực nhận cũ → mới).

KHÔNG whitelist: gọi từ app Nhân sự (`ns.api.xu_ly_luong.tinh_lai_gia`) sau khi app đó kiểm quyền quản trị viên.
"""

import frappe
from frappe import _
from frappe.utils import cint, escape_html, flt, getdate

from sx.utils import don_gia_ap_dung, tra_don_gia

DT, DT_BVH, DT_BVH_ITEM, DT_NGAY = "SX Phieu Luong", "SX Bang Vao Hop", "SX Bang Vao Hop Item", "SX Ngay San Xuat"
SP = "sx_tinh_lai_gia"


def _so_dong(doc, gia_ngay):
    """Xếp từng dòng SẢN PHẨM của phiếu vào: doi [(dòng, giá cũ, giá mới)] · khong_gia [dòng] · no [(dòng, giá mới|None)]."""
    doi, khong_gia, no = [], [], []
    for r in doc.chi_tiet:
        if cint(r.get("theo_gio")) or not r.san_pham:
            continue
        k = str(getdate(r.ngay))
        if k not in gia_ngay:
            gia_ngay[k] = don_gia_ap_dung(r.ngay)
        moi = tra_don_gia(gia_ngay[k], r.san_pham, r.cach_lam)
        cu = flt(r.don_gia)
        if not cu:
            no.append((r, moi))
        elif moi is None:
            khong_gia.append(r)
        elif abs(flt(moi) - cu) > 1e-6:
            doi.append((r, cu, flt(moi)))
    return doi, khong_gia, no


def _ten_sp(r, nho):
    if r.san_pham not in nho:
        nho[r.san_pham] = r.get("ten_san_pham") or frappe.db.get_value("Item", r.san_pham, "item_name") or r.san_pham
    return nho[r.san_pham]


def _gom(doi, nho):
    """Gom các dòng đổi giá theo (mã, cách làm, giá cũ, giá mới): số lượng, số ngày, chênh tiền (chưa hệ số)."""
    g = {}
    for r, cu, moi in doi:
        x = g.setdefault((r.san_pham, r.cach_lam or "", cu, moi), {
            "san_pham": r.san_pham, "ten": _ten_sp(r, nho), "cach_lam": r.cach_lam or "", "gia_cu": cu, "gia_moi": moi,
            "so_luong": 0, "ngay": set(), "chenh": 0.0})
        x["so_luong"] += cint(r.so_luong)
        x["ngay"].add(str(getdate(r.ngay)))
        x["chenh"] += (moi - cu) * cint(r.so_luong)
    ra = []
    for x in g.values():
        x["so_ngay"] = len(x.pop("ngay"))
        ra.append(x)
    return sorted(ra, key=lambda x: (x["ten"], x["cach_lam"], x["gia_cu"]))


def _cong_ma(tong, ds):
    for x in ds:
        t = tong.setdefault((x["san_pham"], x["cach_lam"], x["gia_cu"], x["gia_moi"]),
                            {k: x[k] for k in ("san_pham", "ten", "cach_lam", "gia_cu", "gia_moi")}
                            | {"so_luong": 0, "chenh": 0.0, "so_phieu": 0})
        t["so_luong"] += x["so_luong"]
        t["chenh"] += x["chenh"]
        t["so_phieu"] += 1


def _cong_dong(tong, r, nho, **them):
    t = tong.setdefault((r.san_pham, r.cach_lam or "", tuple(sorted(them.items()))),
                        dict({"san_pham": r.san_pham, "ten": _ten_sp(r, nho), "cach_lam": r.cach_lam or "",
                              "so_luong": 0, "phieu": set()}, **them))
    t["so_luong"] += cint(r.so_luong)
    return t


def _ap_bang(employee, doi):
    """Bảng ghi hộp của các ngày vừa đổi giá: dòng của ĐÚNG người + mã + cách làm nhận giá mới; tổng bảng và tổng lương
    sản phẩm của ngày tính lại. Dòng người khác, dòng công nhật / khoán chung, dòng mã khác: không đụng."""
    theo_ngay = {}
    for r, _cu, moi in doi:
        theo_ngay.setdefault(str(getdate(r.ngay)), {})[(r.san_pham, r.cach_lam or "")] = moi
    for ngay_s, gia in theo_ngay.items():
        ngay_sx = frappe.db.get_value(DT_NGAY, {"ngay": ngay_s, "docstatus": ("<", 2)}, "name")
        ten = ngay_sx and frappe.db.get_value(DT_BVH, {"ngay_sx": ngay_sx, "docstatus": ("<", 2)}, "name")
        if not ten:
            continue                      # dòng nhập tay trên phiếu, không có bảng ghi hộp của ngày
        b = frappe.get_doc(DT_BVH, ten)
        da_doi = False
        for x in b.dong:
            moi = gia.get((x.san_pham, x.cach_lam or ""))
            if (moi is None or x.nhan_vien != employee or cint(x.get("cong_nhat")) or cint(x.get("khoan_chung"))
                    or flt(x.don_gia) == moi):
                continue
            x.don_gia = moi
            x.thanh_tien = moi * cint(x.so_hop)
            frappe.db.set_value(DT_BVH_ITEM, x.name, {"don_gia": moi, "thanh_tien": x.thanh_tien},
                                update_modified=False)
            da_doi = True
        if da_doi:
            tong = sum(flt(x.thanh_tien) for x in b.dong)
            b.db_set("tong_tien", tong, update_modified=False)
            # như dongbo.dong_bo_vaohop: tiền làm theo giờ cũng là lương sản phẩm của ngày (D225)
            frappe.db.set_value(DT_NGAY, ngay_sx, "tong_luong_sp",
                                tong + sum(flt(x.get("tien_gio")) for x in b.get("an_ca") or []),
                                update_modified=False)


def _tien(v):
    return f"{cint(round(flt(v))):,}".replace(",", ".")


def _ghi_chu(d):
    ma = "; ".join("{0}{1}: {2} → {3} ({4} sp)".format(
        x["ten"], " · " + x["cach_lam"] if x["cach_lam"] else "", _tien(x["gia_cu"]), _tien(x["gia_moi"]),
        _tien(x["so_luong"])) for x in d["doi"])
    return _("Tính lại đơn giá theo bảng đơn giá — {0}. Thực nhận {1} → {2} đ.").format(
        escape_html(ma), _tien(d["thuc_nhan_cu"]), _tien(d["thuc_nhan_moi"]))


def tinh_lai(names, ghi=False, chenh=None):
    """Xem trước (ghi=False) hoặc GHI giá mới vào các phiếu NHÁP trong `names`. Trả:

    {ghi, so_xet (phiếu nháp đã xét), phieu: [{name, employee, ten, so_dong, doi: [...], luong_sp_cu/moi,
     thuc_nhan_cu/moi, chenh, da_ghi, loi}], tong_chenh, da_ghi, ma: [gom theo mã], da_duyet: [{name, …, chenh_sp}],
     khong_gia: [...], no_gia: [...], bo_qua: [{name, ly_do}], loi: [{name, loi}]}
    """
    gia_ngay, nho = {}, {}
    ra = {"ghi": bool(ghi), "so_xet": 0, "phieu": [], "da_duyet": [], "bo_qua": [], "loi": [], "da_ghi": 0}
    ma, khong_gia, no_gia, viec = {}, {}, {}, []
    for n in names or []:
        if not n or not frappe.db.exists(DT, n):
            ra["loi"].append({"name": n, "loi": _("Không tìm thấy phiếu.")})
            continue
        doc = frappe.get_doc(DT, n)
        ai = {"name": doc.name, "employee": doc.employee, "ten": doc.get("ten_nhan_vien") or doc.employee}
        if cint(doc.docstatus) == 2:
            ra["bo_qua"].append({"name": n, "ly_do": _("Đã huỷ")})
            continue
        doi, kg, no = _so_dong(doc, gia_ngay)
        if cint(doc.docstatus) == 1:
            if doi:
                ra["da_duyet"].append(dict(ai, so_dong=len(doi), doi=_gom(doi, nho),
                                           chenh_sp=sum((m - c) * cint(r.so_luong) for r, c, m in doi)))
            continue
        ra["so_xet"] += 1
        for r in kg:
            _cong_dong(khong_gia, r, nho, gia=flt(r.don_gia))["phieu"].add(doc.name)
        for r, moi in no:
            _cong_dong(no_gia, r, nho, co_gia=moi is not None)["phieu"].add(doc.name)
        if not doi:
            continue
        d = dict(ai, so_dong=len(doi), doi=_gom(doi, nho), luong_sp_cu=flt(doc.luong_san_pham),
                 thuc_nhan_cu=flt(doc.luong_thuc_nhan), da_ghi=0, loi=None)
        for r, _cu, moi in doi:
            r.don_gia = moi
        try:
            doc.validate()                # tính trong bộ nhớ bằng chính công thức của phiếu — CHƯA lưu
        except Exception as e:
            frappe.clear_messages()
            ra["loi"].append(dict(ai, loi=str(e) or type(e).__name__))
            continue
        d.update(luong_sp_moi=flt(doc.luong_san_pham), thuc_nhan_moi=flt(doc.luong_thuc_nhan))
        d["chenh"] = d["thuc_nhan_moi"] - d["thuc_nhan_cu"]
        ra["phieu"].append(d)
        _cong_ma(ma, d["doi"])
        viec.append((doc, doi, d))

    ra["tong_chenh"] = cint(round(sum(d["chenh"] for d in ra["phieu"])))
    ra["ma"] = sorted(ma.values(), key=lambda x: (x["ten"], x["cach_lam"], x["gia_cu"]))
    for nhom, ten in ((khong_gia, "khong_gia"), (no_gia, "no_gia")):
        ra[ten] = sorted((dict(x, so_phieu=len(x.pop("phieu"))) for x in nhom.values()),
                         key=lambda x: (x["ten"], x["cach_lam"]))
    if not ghi:
        return ra

    if chenh is None or cint(round(flt(chenh))) != ra["tong_chenh"]:
        frappe.throw(_("Số tính lại đã khác lúc xem trước (chênh thực nhận lúc xem {0} đ, bây giờ {1} đ) — bảng đơn giá "
                       "hoặc phiếu vừa đổi. Chưa ghi gì; bấm Tính lại giá để xem lại.").format(
                           _tien(chenh), _tien(ra["tong_chenh"])))
    for doc, doi, d in viec:
        frappe.db.savepoint(SP)
        try:
            doc.flags.ignore_permissions = True
            doc.save()
            _ap_bang(doc.employee, doi)
            doc.add_comment("Comment", _ghi_chu(d))
            d["da_ghi"] = 1
            ra["da_ghi"] += 1
        except Exception as e:
            frappe.db.rollback(save_point=SP)
            frappe.clear_messages()
            d["loi"] = str(e) or type(e).__name__
    return ra
