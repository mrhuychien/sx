"""Frappe GIẢ cho phần tài khoản xưởng (D81, D257) — dùng chung cho scripts/test-nguoidung.py (gọi hàm thẳng) và
scripts/server-nguoidung.py (bài test trình duyệt gọi qua HTTP).

Nạp BẢN THẬT của sx/config/roles.py (cổng guard_card thật), sx/api/nguoidung.py, sx/api/dangnhap.py, sx/www/vao.py
trên một "DB" là dict. Giả đúng những hành vi của Frappe v16 mà phần này dựa vào (đã đối chiếu source):
  · User.insert / save: tên = email; kiểu tài khoản TỰ TÍNH theo vai (User.set_system_user); username / mobile_no
    không trùng; tài khoản có Hồ sơ vai trò (role_profiles) thì MỖI LẦN LƯU vai bị đặt lại theo hồ sơ
    (User.populate_role_profile_roles) — thêm vai bằng add_roles là mất ngay.
  · add_roles / remove_roles: sửa bảng con rồi save().
  · Ô Password (SX Ma Dang Nhap.ma): lưu vào __Auth, trên bản ghi chỉ còn dấu *; get_decrypted_password đọc lại.
  · frappe.get_roles: vai gán trực tiếp + "All", "Guest" (+ "Desk User" cho System User) — code nào nhầm get_roles
    với Has Role là lộ ngay.
  · login_manager.login_as KHÔNG kiểm tài khoản bật hay tắt (đúng như Frappe) — ai gọi phải tự kiểm.
  · sessions.clear_sessions(user, keep_current, force) / delete_session(sid, user, reason): ghi lại để test soi.

Dùng:
    import nguoidung_gia as G
    G.dung()            # cài frappe giả + nạp module thật → G.ND, G.DN, G.VAO, G.R
    G.nap()             # dữ liệu mẫu (xem nap); G.nap(rong=True) = DB trống chỉ có quản lý
"""

import datetime
import importlib.util
import json
import os
import re
import sys
import types

GOC = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")

DB = {}
AUTH = {}              # (doctype, name, field) → giá trị gốc của ô Password
XOA = []               # (doctype, name) đã delete_doc
PHIEN = []             # nhật ký phiên: ("vao", user) | ("xoa_het", user, keep_current) | ("xoa_phien", sid, user)
KHONG_COT = set()      # (doctype, cột) coi như CHƯA migrate
KHONG_BANG = set()     # doctype coi như chưa có bảng
KHONG_FIELD = set()    # (doctype, field) meta không có
HO_SO = {}             # tên Role Profile → [vai]
CONF = {"ten_mien_user": ""}
BAY_GIO = {"t": datetime.datetime(2026, 12, 15, 8, 0, 0)}
VAO_DESK = {"SX Quan Ly", "System Manager", "Accounts User", "Production Manager"}
SO = {"n": 0}
ND = DN = VAO = R = None


class D(dict):
    def __getattr__(self, k):
        if k.startswith("__"):
            raise AttributeError(k)
        return self.get(k)

    def __setattr__(self, k, v):
        self[k] = v


class Throw(Exception):
    """frappe.throw — .loai là lớp lỗi Frappe (AuthenticationError → 401, PermissionError → 403…)."""

    def __init__(self, msg, loai=None):
        super().__init__(msg)
        self.loai = loai


class AuthenticationError(Exception):
    http_status_code = 401


class PermissionError_(Exception):
    http_status_code = 403


class DoesNotExistError(Exception):
    http_status_code = 404


def _khop(row, f):
    for k, v in (f or {}).items():
        cur = row.get(k)
        if isinstance(v, (tuple, list)) and len(v) == 2:
            op, val = v
            if op == "in" and cur not in val:
                return False
            if op == "not in" and cur in val:
                return False
            if op == "like" and not re.fullmatch(str(val).replace("%", ".*"), str(cur or "")):
                return False
            if op == "is" and val == "not set" and cur:
                return False
            if op == "is" and val == "set" and not cur:
                return False
            if op == "<" and not (cur is not None and cur < val):
                return False
        elif cur != v and not (v in (0, 1) and cur in (None, 0, 1) and int(cur or 0) == v):
            return False
    return True


def get_all(dt, filters=None, fields=None, pluck=None, order_by=None, limit=None, **kw):
    rows = [r for r in DB.get(dt, []) if _khop(r, filters)]
    if order_by:
        cot, _, chieu = order_by.partition(" ")
        rows = sorted(rows, key=lambda r: str(r.get(cot) or ""), reverse=chieu.strip().lower() == "desc")
    if limit:
        rows = rows[:limit]
    if pluck:
        return [r.get(pluck) for r in rows]
    return [D({k: r.get(k) for k in (fields or r.keys())}) for r in rows]


def get_value(dt, filters=None, fieldname="name", as_dict=False, **kw):
    if isinstance(filters, str):
        filters = {"name": filters}
    rows = get_all(dt, filters=filters)
    if not rows:
        return None
    if as_dict or isinstance(fieldname, (list, tuple)):
        ds = [fieldname] if isinstance(fieldname, str) else list(fieldname or rows[0].keys())
        return D({k: rows[0].get(k) for k in ds})
    return rows[0].get(fieldname)


def set_value(dt, name, field, val=None, **kw):
    for r in DB.get(dt, []):
        if r.get("name") == name:
            if isinstance(field, dict):
                r.update(field)
            else:
                r[field] = val


def _vai_truc_tiep(user):
    return [h["role"] for h in DB["Has Role"] if h["parent"] == user and h.get("parenttype") == "User"]


def _kieu_tai_khoan(u):
    u["user_type"] = "System User" if set(_vai_truc_tiep(u["name"])) & VAO_DESK else "Website User"


def _dat_vai(user, roles):
    DB["Has Role"][:] = [h for h in DB["Has Role"] if not (h["parent"] == user and h.get("parenttype") == "User")]
    for r in roles:
        DB["Has Role"].append({"parent": user, "parenttype": "User", "role": r})


class Doc(D):
    """Giữ THAM CHIẾU tới hàng gốc: lưu trong Frappe là ghi xuống DB, nên bản giả cũng ghi xuyên xuống."""

    def __init__(self, d, goc=None):
        super().__init__(d)
        self.__dict__["_goc"] = goc
        self.__dict__["flags"] = types.SimpleNamespace()

    def get(self, k, default=None):
        return dict.get(self, k, default)

    def _ghi_xuong(self):
        goc = self.__dict__["_goc"]
        if goc is not None:
            goc.update({k: v for k, v in self.items() if k != "roles"})

    def insert(self):
        dt = self["doctype"]
        bang = DB.setdefault(dt, [])
        if dt == "User":
            self["name"] = self["email"]
            for cot in ("name", "username", "mobile_no"):
                if self.get(cot) and any(r.get(cot) == self[cot] for r in bang):
                    raise Throw(f"User: {cot} {self[cot]} đã tồn tại (unique)")
            self.setdefault("full_name", self.get("first_name"))
            self.setdefault("last_login", None)
            mk = self.pop("new_password", None)
            if mk:
                AUTH[("User", self["name"], "password")] = mk
            roles = [r["role"] for r in self.pop("roles", None) or []]
            hang = dict(self)
            bang.append(hang)
            self.__dict__["_goc"] = hang
            _dat_vai(self["name"], roles)
            _kieu_tai_khoan(hang)
            self["user_type"] = hang["user_type"]
            return self
        SO["n"] += 1
        self.setdefault("name", f"{dt}-{SO['n']:04d}")
        if dt == "SX Ma Dang Nhap":
            if any(r.get("ma_bam") == self.get("ma_bam") for r in bang):
                raise Throw("SX Ma Dang Nhap: ma_bam trùng (unique)")
            if self.get("ma"):
                AUTH[(dt, self["name"], "ma")] = self["ma"]
                self["ma"] = "*" * 10
        hang = dict(self)
        bang.append(hang)
        self.__dict__["_goc"] = hang
        return self

    def save(self):
        if self.get("doctype", "User") != "User" and "email" not in self:
            self._ghi_xuong()
            return self
        mk = self.pop("new_password", None)
        if mk:
            AUTH[("User", self["name"], "password")] = mk
        self._ghi_xuong()
        goc = self.__dict__["_goc"]
        # User.populate_role_profile_roles: có hồ sơ vai trò → vai = đúng các vai của hồ sơ, mỗi lần lưu
        if goc.get("role_profiles"):
            moi = []
            for hs in goc["role_profiles"]:
                moi += [r for r in HO_SO.get(hs, []) if r not in moi]
            _dat_vai(goc["name"], moi)
        _kieu_tai_khoan(goc)
        return self

    def add_roles(self, *roles):
        co = _vai_truc_tiep(self["name"])
        _dat_vai(self["name"], co + [r for r in roles if r not in co])
        self.save()

    def remove_roles(self, *roles):
        _dat_vai(self["name"], [r for r in _vai_truc_tiep(self["name"]) if r not in roles])
        self.save()

    def db_set(self, f, v, **kw):
        self[f] = v
        self._ghi_xuong()


def _get_doc(x, n=None):
    if isinstance(x, dict):
        return Doc(x)
    goc = next((r for r in DB.get(x, []) if r.get("name") == n), None)
    if goc is None:
        raise Throw(f"{x} {n} không tồn tại", DoesNotExistError)
    d = Doc(goc, goc)
    d["doctype"] = x
    return d


def _delete_doc(dt, n, **kw):
    XOA.append((dt, n))
    DB[dt] = [r for r in DB.get(dt, []) if r.get("name") != n]
    for k in [k for k in AUTH if k[0] == dt and k[1] == n]:
        del AUTH[k]


def _get_roles(user=None):
    user = user or frappe.session.user
    ra = _vai_truc_tiep(user) + ["All", "Guest"]
    if get_value("User", user, "user_type") == "System User":
        ra.append("Desk User")
    return ra


class _LoginManager:
    def login_as(self, user):
        PHIEN.append(("vao", user))
        frappe.session.user = user
        frappe.session.sid = f"sid-{user}-{len(PHIEN)}"


def _clear_sessions(user=None, keep_current=False, force=False):
    PHIEN.append(("xoa_het", user, bool(keep_current)))


def _delete_session(sid=None, user=None, reason="Session Expired", **kw):
    PHIEN.append(("xoa_phien", sid, user))


def _whitelist(allow_guest=False, methods=None, **kw):
    def boc(f):
        f.cho_khach = bool(allow_guest)
        f.cach_goi = list(methods or [])
        f.la_whitelist = True
        return f

    return boc


def _rate_limit(limit=None, seconds=None, **kw):
    def boc(f):
        f.gioi_han = (limit, seconds)
        return f

    return boc


def _throw(msg, exc=None, *a, **k):
    raise Throw(msg, exc)


frappe = types.ModuleType("frappe")


def dung():
    """Cài frappe giả vào sys.modules và nạp module THẬT của sx. Gọi một lần đầu chương trình."""
    global ND, DN, VAO, R
    os.chdir(GOC)
    frappe.get_all = get_all
    frappe.get_doc = _get_doc
    frappe.delete_doc = _delete_doc
    frappe.db = types.SimpleNamespace(
        get_value=get_value, set_value=set_value,
        exists=lambda dt, f=None: bool(get_value(dt, f, "name")),
        commit=lambda: None,
        has_column=lambda dt, c: (dt, c) not in KHONG_COT,
        table_exists=lambda dt: dt not in KHONG_BANG,
    )
    frappe.throw = _throw
    frappe.msgprint = lambda *a, **k: None
    frappe.whitelist = _whitelist
    frappe.session = types.SimpleNamespace(user="quanly@x.com", sid="sid-quanly")
    frappe.local = types.SimpleNamespace(login_manager=_LoginManager())
    frappe.get_roles = _get_roles
    frappe.get_meta = lambda dt: types.SimpleNamespace(has_field=lambda f: (dt, f) not in KHONG_FIELD)
    frappe.get_cached_doc = lambda *a, **k: D({})
    frappe.get_cached_value = lambda dt, n, f: get_value(dt, n, f)
    frappe.parse_json = lambda s: json.loads(s) if isinstance(s, str) else s
    frappe.AuthenticationError = AuthenticationError
    frappe.PermissionError = PermissionError_
    frappe.DoesNotExistError = DoesNotExistError
    frappe.form_dict = D()
    frappe._ = lambda s: s
    frappe.conf = D()
    utils = types.ModuleType("frappe.utils")
    utils.now_datetime = lambda: BAY_GIO["t"]
    utils.add_days = lambda d, n: d + datetime.timedelta(days=n)
    utils.cint = lambda v: int(v) if str(v).strip().lstrip("-").isdigit() else (1 if v is True else 0)
    utils.get_url = lambda *a: "https://test.rongvanghoanggia.com" + (a[0] if a else "")
    utils.nowdate = lambda: str(BAY_GIO["t"].date())
    frappe.utils = utils
    pw = types.ModuleType("frappe.utils.password")
    pw.get_decrypted_password = lambda dt, n, f="password", raise_exception=True: AUTH.get((dt, n, f))
    ss = types.ModuleType("frappe.sessions")
    ss.clear_sessions = _clear_sessions
    ss.delete_session = _delete_session
    ss.get_csrf_token = lambda: f"csrf-{frappe.session.user}"
    frappe.sessions = ss
    rl = types.ModuleType("frappe.rate_limiter")
    rl.rate_limit = _rate_limit
    for ten, m in [("frappe", frappe), ("frappe.utils", utils), ("frappe.utils.password", pw),
                   ("frappe.sessions", ss), ("frappe.rate_limiter", rl)]:
        sys.modules[ten] = m

    sx = types.ModuleType("sx")
    sx.__path__ = []
    sxu = types.ModuleType("sx.utils")
    sxu.get_settings = lambda: D(CONF)
    cfg = types.ModuleType("sx.config")
    cfg.__path__ = []
    api = types.ModuleType("sx.api")
    api.__path__ = []
    www = types.ModuleType("sx.www")
    www.__path__ = []
    for ten, m in [("sx", sx), ("sx.utils", sxu), ("sx.config", cfg), ("sx.api", api), ("sx.www", www)]:
        sys.modules[ten] = m

    def nap_module(ten, tep):
        spec = importlib.util.spec_from_file_location(ten, tep)
        m = importlib.util.module_from_spec(spec)
        sys.modules[ten] = m
        spec.loader.exec_module(m)
        return m

    R = nap_module("sx.config.roles", "sx/config/roles.py")
    ND = nap_module("sx.api.nguoidung", "sx/api/nguoidung.py")
    DN = nap_module("sx.api.dangnhap", "sx/api/dangnhap.py")
    VAO = nap_module("sx.www.vao", "sx/www/vao.py")
    nap(rong=True)
    return sys.modules[__name__]


def them_user(email, ten, roles=(), sdt=None, mobile=None, bat=1, ho_so=None, lan_cuoi=None):
    u = {"name": email, "email": email, "full_name": ten, "username": sdt, "mobile_no": mobile if mobile is not None else sdt,
         "enabled": bat, "last_login": lan_cuoi, "role_profiles": list(ho_so or [])}
    DB["User"].append(u)
    _dat_vai(email, list(roles))
    _kieu_tai_khoan(u)
    return u


def them_nv(ma, ten, sdt="", bo_phan="Đóng gói - RVHG", trang_thai="Active", tk_ns=None):
    DB["Employee"].append({"name": ma, "employee_name": ten, "cell_number": sdt, "department": bo_phan,
                           "status": trang_thai, "ns_tai_khoan": tk_ns})


def la(user):
    """Đổi người đang đăng nhập (phiên của request)."""
    frappe.session.user = user
    frappe.session.sid = f"sid-{user}"


def nap(rong=False):
    """Đặt lại DB. rong=True: chỉ có quản lý. Mặc định: bộ mẫu của một xưởng thật —
      tài khoản:  quanly@x.com (Quản lý, người đang bấm) · sep@congty.com (System Manager) · ngoai@congty.com (không vai)
                  ketoan@congty.com (Accounts User, mobile "0933 000 111") · 0911000111@sx.local (Thông — tài khoản xem
                  lương do ns tạo) · 0911000222@sx.local (xem lương, ĐANG KHOÁ) · 0944000555@cus.local (khách portal
                  khác, không vai) · 0955000666@sx.local (QC vào hộp sẵn có, đã vào 10/12) · thukho@congty.com (SX Thu
                  Kho + Stock User — kiêm vai ngoài) · hoso@congty.com (vai theo Hồ sơ vai trò "Thủ kho")
      nhân viên:  00001 Nga (+84 912 345 678, chưa có gì) · 00002 Bình (không SĐT) · 00005 Kế Toán (số của ketoan@)
                  00010 Hoa · 00011 Đào Văn Dũng · 00012 Phạm Thị Em (chưa có gì) · 00020 Quyên (= QC sẵn có)
                  00078 Thông (ns_tai_khoan) · 00079 Khoá (tài khoản lương đang khoá) · 00080 trùng số khách portal
                  00090 đã nghỉ (Left)."""
    DB.clear()
    DB.update({"User": [], "Has Role": [], "SX Ma Dang Nhap": [], "Employee": []})
    AUTH.clear()
    XOA.clear()
    PHIEN.clear()
    KHONG_COT.clear()
    KHONG_BANG.clear()
    KHONG_FIELD.clear()
    HO_SO.clear()
    CONF["ten_mien_user"] = ""
    SO["n"] = 0
    BAY_GIO["t"] = datetime.datetime(2026, 12, 15, 8, 0, 0)
    them_user("quanly@x.com", "Chị Quản Lý", ["SX Quan Ly"], lan_cuoi=datetime.datetime(2026, 12, 15, 7, 0, 0))
    la("quanly@x.com")
    if rong:
        return
    HO_SO["Thủ kho"] = ["SX Thu Kho", "Stock User"]
    them_user("sep@congty.com", "Sếp", ["System Manager"])
    them_user("ngoai@congty.com", "Người ngoài", [])
    them_user("ketoan@congty.com", "Lê Kế Toán", ["Accounts User"], mobile="0933 000 111")
    them_user("0911000111@sx.local", "Đào Quang Thông", ["NS Cong Nhan"], sdt="0911000111")
    them_user("0911000222@sx.local", "Vũ Thị Khoá", ["NS Cong Nhan"], sdt="0911000222", bat=0)
    them_user("0944000555@cus.local", "Đại lý ABC", [], sdt="0944000555")
    them_user("0955000666@sx.local", "Hoàng Thị Quyên", ["SX Vao Hop"], sdt="0955000666",
              lan_cuoi=datetime.datetime(2026, 12, 10, 6, 30, 0))
    them_user("thukho@congty.com", "Trịnh Thủ Kho", ["SX Thu Kho", "Stock User"], mobile="0966000777")
    them_user("hoso@congty.com", "Bùi Hồ Sơ", ["SX Thu Kho", "Stock User"], ho_so=["Thủ kho"])
    DB["Has Role"].append({"parent": "Trang SX", "parenttype": "Page", "role": "SX Vao Hop"})   # vai gắn cho Page
    them_nv("HR-EMP-00001", "Nguyễn Thị Nga", "+84 912 345 678")
    them_nv("HR-EMP-00002", "Trần Văn Bình", "")
    them_nv("HR-EMP-00005", "Lê Kế Toán", "0933000111", "Kế toán - RVHG")
    them_nv("HR-EMP-00010", "Đặng Thị Hoa", "0977.111.222")
    them_nv("HR-EMP-00011", "Đào Văn Dũng", "0977111333", "Cơ điện - RVHG")
    them_nv("HR-EMP-00012", "Phạm Thị Em", "0977111444")
    them_nv("HR-EMP-00020", "Hoàng Thị Quyên", "0955000666")
    them_nv("HR-EMP-00078", "Đào Quang Thông", "0911 000 111", "Công nhật - RVHG", tk_ns="0911000111@sx.local")
    them_nv("HR-EMP-00079", "Vũ Thị Khoá", "0911000222")
    them_nv("HR-EMP-00080", "Cao Văn Trùng", "0944000555")
    them_nv("HR-EMP-00090", "Người Đã Nghỉ", "0988000999", trang_thai="Left")
