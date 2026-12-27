"""Lịch sử sửa ở màn Ghi hộp (D267).

Quy trình của xưởng: ghi hộp trong ngày → cuối ngày copy tin gửi nhóm → công nhân khiếu nại thì sửa lại. Câu hỏi lúc có
khiếu nại: số của người này lúc gửi là bao nhiêu, ai đổi, đổi lúc nào, trước hay sau khi gửi. Nên ghi hai loại dòng vào
SX Lich Su Ghi Hop (chỉ thêm, không sửa, không xoá):

  · mỗi SỐ ĐỔI trên bảng vào hộp: người × mã hàng × cách làm (hoặc ăn ca / ăn đêm / giờ làm) — từ bao nhiêu thành bao
    nhiêu, ai làm. So bảng trước / sau ở hook của SX Bang Vao Hop nên đường ghi nào cũng vào (màn Ghi hộp, vào hộp Tết,
    ghi cho công khoán chung, sửa ở Desk).
  · mỗi lần COPY GỬI NHÓM: mốc để biết sửa nào là sau khi gửi.

Không dùng Version sẵn có của Frappe: bảng rỗng thì bị xoá (D106) và Version bị xoá theo; dòng ăn ca / giờ lập lại mỗi lần
lưu nên Version ghi cả bảng là "đổi"; và không có mốc gửi nhóm.
"""

import frappe
from frappe import _
from frappe.utils import cint, flt, getdate

from sx.config.roles import guard_card

CARD = "vaohop"
DT = "SX Lich Su Ghi Hop"
GUI = "Gửi nhóm"
KIEU = {"ca_ngay": "Cả ngày", "thay_doi": "Phần thay đổi"}


# ─────────────────────────────────────────────── ghi ──

def _anh(doc, chu_moi=None):
    """Bảng → {(chủ dòng, công nhân, mục, mã hàng, cách làm): số} + thông tin kèm {công nhân: tên}, {(công nhân, mục): giá}.

    Cộng gộp theo khoá, không theo mã dòng: dòng gửi lại từ hàng chờ có mã khác mà số không đổi thì không phải là sửa.
    `chu_moi` = {mã dòng: người ghi} của bản sau — dòng cũ chưa có người ghi (trước D113) được gán lúc lưu, không tính là đổi.
    """
    from sx.api.portal import _ma_gia
    from sx.sx.doctype.sx_bang_vao_hop.sx_bang_vao_hop import MUC_GIO

    so, ten, gia = {}, {}, {}
    for r in (doc.get("dong") if doc else None) or []:
        nv = _ma_gia(r) or r.get("nhan_vien") or ""
        chu = (chu_moi or {}).get(r.get("name")) or r.get("nguoi_ghi") or ""
        k = (chu, nv, "hop", r.get("san_pham") or "", r.get("cach_lam") or "")
        so[k] = so.get(k, 0) + cint(r.get("so_hop"))
        ten[nv] = r.get("ten_nhan_vien") or ten.get(nv)
    for r in (doc.get("an_ca") if doc else None) or []:
        nv = r.get("nhan_vien") or ""
        ten[nv] = r.get("ten_nhan_vien") or ten.get(nv)
        for m in ("an_ca", "an_dem"):
            so[("", nv, m, "", "")] = cint(r.get(m))
        for m, kg, _ham in MUC_GIO:
            so[("", nv, m, "", "")] = flt(r.get(m), 2)
            gia[(nv, m)] = flt(r.get(kg))
    return so, ten, gia


def _so_sanh(truoc, sau):
    """[dòng lịch sử] giữa hai bản của bảng (None = chưa có / không còn)."""
    chu_moi = {r.get("name"): r.get("nguoi_ghi") for r in (sau.get("dong") if sau else None) or [] if r.get("name")}
    a, ten_a, gia_a = _anh(truoc, chu_moi)
    b, ten_b, gia_b = _anh(sau)
    ra = []
    for k in sorted(set(a) | set(b)):
        x, y = a.get(k, 0), b.get(k, 0)
        if x == y:
            continue
        chu, nv, muc, sp, cl = k
        ra.append({"viec": "Thêm" if not x else "Xoá" if not y else "Sửa", "chu": chu, "nhan_vien": nv,
                   "ten_nhan_vien": ten_b.get(nv) or ten_a.get(nv), "muc": muc, "san_pham": sp, "cach_lam": cl,
                   "truoc": x, "sau": y, "don_gia": gia_b.get((nv, muc)) or gia_a.get((nv, muc)) or 0})
    return ra


def _them(ngay, d):
    doc = frappe.new_doc(DT)
    doc.update(dict(d, ngay=ngay, nguoi=frappe.session.user))
    doc.insert(ignore_permissions=True)


def _ghi(doc, hai_ban):
    """hai_ban() → (bảng trước, bảng sau). Lịch sử hỏng KHÔNG được làm hỏng việc ghi hộp (vd. chưa migrate): ghi Error Log
    rồi thôi."""
    try:
        ds = _so_sanh(*hai_ban())
        if not ds:
            return
        ngay = frappe.db.get_value("SX Ngay San Xuat", doc.get("ngay_sx"), "ngay")
        for d in ds:
            _them(ngay, d)
    except Exception:
        frappe.log_error(title="Lịch sử ghi hộp (D267)", message=frappe.get_traceback())


def sau_luu(doc, method=None):
    """Hook on_update của SX Bang Vao Hop."""
    def hai_ban():
        truoc = doc.get_doc_before_save()
        if not truoc and doc.get("amended_from"):
            truoc = frappe.get_doc(doc.doctype, doc.amended_from)  # bản sửa đổi: so với bản bị huỷ, không phải ghi mới
        return truoc, doc

    _ghi(doc, hai_ban)


def truoc_xoa(doc, method=None):
    """Hook on_trash: xoá dòng cuối là xoá luôn bảng (D106) — mọi số còn trong DB thành Xoá. Bảng đã huỷ thì số của nó
    không còn tính từ trước, bỏ qua."""
    if cint(doc.get("docstatus")) == 2:
        return
    _ghi(doc, lambda: (frappe.get_doc(doc.doctype, doc.name), None))


# ─────────────────────────────────────────────── API ──

@frappe.whitelist(methods=["POST"])
def da_gui(ngay, kieu="ca_ngay"):
    """Mốc copy tin gửi nhóm. Bấm copy lại mà từ lần trước của mình chưa có gì đổi thì không thêm mốc."""
    guard_card(CARD)
    from sx.api.portal import _xem_het_vao_hop

    ngay = getdate(ngay)
    if kieu not in KIEU:
        frappe.throw(_("Kiểu gửi không hợp lệ."))
    chu = "" if _xem_het_vao_hop() else frappe.session.user
    cuoi = frappe.get_all(DT, filters={"ngay": ngay}, fields=["viec", "nguoi"], order_by="creation desc", limit=1)
    if cuoi and cuoi[0].viec == GUI and cuoi[0].nguoi == frappe.session.user:
        return {"moi": False}
    _them(ngay, {"viec": GUI, "chu": chu, "ghi_chu": KIEU[kieu]})
    return {"moi": True}


def _la_sau_gui(d, moc):
    """Đã có lần gửi nào chứa số này chưa: quản lý gửi cả bảng, QC gửi phần mình; ăn ca / giờ thì ai gửi cũng có."""
    return any(m == "" or m == d.get("chu") or d.get("muc") != "hop" for m in moc)


@frappe.whitelist()
def danh_sach(ngay):
    """Lịch sử một ngày, mới nhất trước. QC thấy phần của mình + việc mình làm + ăn ca / giờ (như màn Ghi hộp — D113)."""
    guard_card(CARD)
    from sx.api.portal import _xem_het_vao_hop

    het, u = _xem_het_vao_hop(), frappe.session.user
    ds = frappe.get_all(
        DT, filters={"ngay": getdate(ngay)},
        fields=["name", "creation", "viec", "nguoi", "chu", "nhan_vien", "ten_nhan_vien", "muc", "san_pham", "cach_lam",
                "truoc", "sau", "don_gia", "ghi_chu"],
        order_by="creation asc")
    ra, moc = [], []
    for d in ds:
        chu = d.get("chu") or ""
        if d.viec == GUI:
            if het or chu in ("", u):
                moc.append(chu)
                ra.append(dict(d, sau_gui=False))
            continue
        if het or u in (chu, d.nguoi) or d.muc != "hop":
            ra.append(dict(d, sau_gui=_la_sau_gui(d, moc)))
    nguoi = sorted({d["nguoi"] for d in ra if d.get("nguoi")})
    ten = {x.name: x.full_name for x in frappe.get_all(
        "User", filters={"name": ("in", nguoi)}, fields=["name", "full_name"])} if nguoi else {}
    for d in ra:
        d["ten_nguoi"] = ten.get(d.get("nguoi")) or d.get("nguoi")
        d["luc"] = str(d.pop("creation"))[:16]
        d.pop("chu", None)
    return {"dong": ra[::-1], "xem_het": het}
