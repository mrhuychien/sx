"""Phần của Frappe / werkzeug mà sx/asset_renderer.py cần (D268), cho các bài test chạy ngoài bench.

    import fakefrappe as F, asset_gia
    F.cai()                                  # hay bất cứ frappe giả nào đã nằm trong sys.modules
    AR = asset_gia.cai()                     # nạp BẢN THẬT của sx/asset_renderer.py — gọi TRƯỚC khi nạp sx/www/sx.py, qlsx.py
    r = asset_gia.tra("/sx-assets/…/shell.js", {"If-None-Match": …})

`tra` đi đúng đường của Frappe (website/path_resolver.py): lấy tên lớp ở `page_renderer` trong hooks.py THẬT, lớp nào nhận địa
chỉ thì lớp đó trả lời, không lớp nào nhận thì None (Frappe đi tiếp tới các trang www). Đổi tên lớp mà quên hooks.py là mọi
tệp 404 ở đây, y như trên site.

werkzeug: máy có thật thì dùng bản thật; không có thì bản thay thế dưới đây, chỉ đủ phần asset_renderer.py dùng tới.
"""

import importlib.util
import os
import runpy
import sys
import types

GOC = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")


class Dau(dict):
    """Header: tên không phân biệt hoa thường."""

    def _khoa(self, k):
        return next((x for x in self if x.lower() == k.lower()), k)

    def __getitem__(self, k):
        return super().__getitem__(self._khoa(k))

    def __setitem__(self, k, v):
        super().__setitem__(self._khoa(k), v)

    def get(self, k, mac_dinh=None):
        return super().get(self._khoa(k), mac_dinh)


class Response:
    def __init__(self, response=b"", status=200, headers=None, mimetype=None):
        self.data = response if isinstance(response, bytes) else str(response).encode("utf-8")
        self.status_code = status
        self.headers = Dau({"Content-Type": f"{mimetype or 'text/plain'}; charset=utf-8"})
        for k, v in (headers or {}).items():
            self.headers[k] = v

    def set_etag(self, etag, weak=False):
        self.headers["ETag"] = f'{"W/" if weak else ""}"{etag}"'

    def make_conditional(self, request):
        gui = [x.strip().removeprefix("W/") for x in (request.headers.get("If-None-Match") or "").split(",")]
        if self.status_code == 200 and self.headers["ETag"].removeprefix("W/") in gui:
            self.status_code = 304
        return self

    def get_app_iter(self, _environ):
        return [] if self.status_code == 304 else [self.data]


class KhoNho:
    """frappe.cache — chỉ phần xoá / đặt / đọc một khoá."""

    def __init__(self):
        self.du = {}

    def set_value(self, k, v):
        self.du[k] = v

    def get_value(self, k):
        return self.du.get(k)

    def delete_value(self, ds):
        for k in [ds] if isinstance(ds, str) else ds:
            self.du.pop(k, None)


def hook(ten):
    """Danh sách khai ở hooks.py thật — như frappe.get_hooks(ten)."""
    return list(runpy.run_path(os.path.join(GOC, "sx/hooks.py")).get(ten) or [])


def cai():
    """Bổ phần còn thiếu vào frappe đang nằm trong sys.modules rồi nạp sx/asset_renderer.py thật. Trả module đó."""
    fr = sys.modules["frappe"]
    if importlib.util.find_spec("werkzeug") is None:
        wz = types.ModuleType("werkzeug")
        wz.__path__ = []
        wz.wrappers = types.ModuleType("werkzeug.wrappers")
        wz.wrappers.Response = Response
        sys.modules.update({"werkzeug": wz, "werkzeug.wrappers": wz.wrappers})

    class BaseRenderer:       # website/page_renderers/base_renderer.py
        def __init__(self, path=None, http_status_code=None):
            self.path = path.strip("/ ")
            self.http_status_code = http_status_code or 200

    for ten in ("frappe.website", "frappe.website.page_renderers", "frappe.website.page_renderers.base_renderer"):
        sys.modules[ten] = types.ModuleType(ten)
    sys.modules["frappe.website.page_renderers.base_renderer"].BaseRenderer = BaseRenderer
    fr.get_hooks = hook
    fr.cache = KhoNho()
    if not hasattr(fr, "local"):
        fr.local = types.SimpleNamespace()
    sp = importlib.util.spec_from_file_location("sx.asset_renderer", os.path.join(GOC, "sx/asset_renderer.py"))
    mo = importlib.util.module_from_spec(sp)
    sys.modules["sx.asset_renderer"] = mo
    sp.loader.exec_module(mo)
    return mo


def tra(duong, dau=None):
    """Trả lời một yêu cầu GET như Frappe → Response, hoặc None khi không renderer nào trong hooks.py nhận địa chỉ này."""
    fr = sys.modules["frappe"]
    fr.local.request = types.SimpleNamespace(method="GET", path=duong, headers=Dau(dau or {}), environ={
        "REQUEST_METHOD": "GET", **({"HTTP_IF_NONE_MATCH": dau["If-None-Match"]} if "If-None-Match" in (dau or {}) else {})})
    for ten in hook("page_renderer"):
        mo_dun, lop = ten.rsplit(".", 1)
        r = getattr(sys.modules[mo_dun], lop)(duong)
        if r.can_render():
            return r.render()
    return None


def than(r):
    """Thân thật sự gửi đi (werkzeug bỏ thân của trả lời 304 ở bước này, `r.data` thì vẫn còn)."""
    return b"".join(r.get_app_iter({"REQUEST_METHOD": "GET"}))
