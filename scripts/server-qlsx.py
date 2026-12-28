"""Server THỬ cho bài test trình duyệt của portal /qlsx (scripts/test-qlsx.mjs) — API THẬT trên Frappe giả.

Không cần bench. Phục vụ:
  · GET  /sx-assets/<phiên bản>/*   → renderer THẬT khai ở hooks.py (sx/asset_renderer.py, D268)
  · GET  /assets/sx/sx/*            → sx/public/sx/*, giữ một năm như nginx của bench
  · GET  /qlsx                      → render CHÍNH sx/www/qlsx.html bằng jinja2 (templates/web.html giả tối thiểu) với
                                      context của CHÍNH sx/www/qlsx.py — asset_base, QLSX_CONTEXT, build handshake là bản
                                      thật. Chưa đăng nhập → 302 /login; không đủ vai → 403.
  · POST /api/method/sx.api.qlsx.*  → gọi hàm Python thật (sx/api/qlsx.py) trên dữ liệu mẫu của scripts/qlsx_gia.py;
                                      lỗi trả như Frappe (403 PermissionError, 404 DoesNotExist, 417 còn lại, kèm
                                      _server_messages) để lib/api.js đọc đúng như trên site.
  · GET  /__test/dang_nhap?u=…      → đặt cookie phiên;  /__test/dat_lai → nạp lại dữ liệu mẫu
  · POST /__test/sua  {dt, name, gia_tri | null}  → sửa / thêm / xoá một bản ghi (giả "phía sau có người vừa ghi")
  · POST /__test/cham {method, ms}  → lượt gọi KẾ TIẾP của method đó trả lời chậm `ms` (cuộc đua phản hồi cũ về muộn)
  · POST /__test/hong {method, n}   → `n` lượt gọi kế tiếp của method đó trả lỗi 500
  · POST /__test/build {build}      → đổi build máy chủ bơm vào trang (giả shell cũ do cache)
  · POST /__test/conf {…}           → đặt site_config (frappe.conf)
  · POST /__test/bang {thieu: […]}  → các DocType coi như chưa có bảng (site không cài app ns)
  · POST /__test/tran {no: 0|1}     → bản giả khotp.tran_con_lai nổ / chạy lại (mục "chưa nhập kho" không tính được)
  · GET  /__test/goi                → nhật ký lượt gọi API [{method, args, user}]
Người dùng của request = cookie `sid`. Nhiều luồng (để một lượt chậm không chặn lượt sau) nhưng phần CHẠY hàm nằm
trong một khoá — state frappe giả là biến toàn cục; chỉ khoảng ngủ "trả lời chậm" nằm ngoài khoá.

Chạy: python3 -B scripts/server-qlsx.py <port>   (test-qlsx.mjs tự bật / tắt)
"""

import json
import os
import sys
import threading
import time
import traceback
from datetime import date, datetime
from http.cookies import SimpleCookie
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, urlparse

GOC = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")
os.chdir(GOC)
sys.path.insert(0, "scripts")
import asset_gia  # noqa: E402
import fakefrappe as F  # noqa: E402
import qlsx_gia as G  # noqa: E402

import jinja2  # noqa: E402

Q = G.dung()
G.nap_du_lieu()
fr = sys.modules["frappe"]
W = F.nap("sx.www.qlsx", "sx/www/qlsx.py")
KHOA = threading.Lock()
GOI, CHAM, HONG = [], {}, {}
BUILD = {"v": None}        # None = build thật của www/qlsx.py

WEB_HTML = """<!doctype html><html lang="vi"><head><meta charset="utf-8"><title>{% block title %}{% endblock %}</title>
{% block head_include %}{% endblock %}</head><body><header class="navbar">ERPNext</header>
<div class="container"><div class="page_content">{% block page_content %}{% endblock %}</div></div>
<footer class="web-footer">chân trang</footer></body></html>"""
ENV = jinja2.Environment(loader=jinja2.ChoiceLoader([
    jinja2.DictLoader({"templates/web.html": WEB_HTML}), jinja2.FileSystemLoader("sx/www")]))
LOAI = {".js": "text/javascript", ".css": "text/css", ".svg": "image/svg+xml", ".png": "image/png",
        ".json": "application/json", ".woff2": "font/woff2"}


def _json(o):
    return json.dumps(o, ensure_ascii=False, default=lambda v: v.isoformat(sep=" ") if isinstance(v, datetime)
                      else (v.isoformat() if isinstance(v, date) else str(v))).encode("utf-8")


class H(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"

    def log_message(self, *a):
        pass

    def _tra(self, ma, than, loai="application/json", dau=None):
        than = than if isinstance(than, bytes) else str(than).encode("utf-8")
        self.send_response(ma)
        for k, v in {"Content-Type": f"{loai}; charset=utf-8", "Cache-Control": "no-store", **(dau or {}),
                     "Content-Length": len(than)}.items():
            self.send_header(k, str(v))
        self.end_headers()
        self.wfile.write(than)

    def _nguoi(self):
        c = SimpleCookie(self.headers.get("Cookie") or "")
        u = c["sid"].value if "sid" in c else "Guest"
        return u if u in G.NGUOI_DUNG else "Guest"

    def _vao(self):
        u = self._nguoi()
        if u == "Guest":
            F.vai("Guest", u="Guest")
        else:
            G.vao(u)
        return u

    def _than(self):
        n = int(self.headers.get("Content-Length") or 0)
        tho = self.rfile.read(n) if n else b""
        try:
            return json.loads(tho or b"{}")
        except ValueError:
            return {}

    def do_GET(self):
        u = urlparse(self.path)
        q = {k: v[0] for k, v in parse_qs(u.query).items()}
        if u.path.startswith("/assets/sx/sx/"):
            p = os.path.normpath(os.path.join("sx/public/sx", u.path[len("/assets/sx/sx/"):]))
            if not p.startswith(os.path.join("sx", "public", "sx")) or not os.path.isfile(p):
                return self._tra(404, "không có", "text/plain")
            with open(p, "rb") as f:
                return self._tra(200, f.read(), LOAI.get(os.path.splitext(p)[1], "application/octet-stream"),
                                 {"Cache-Control": "max-age=31536000"})
        with KHOA:                       # frappe giả chỉ có một frappe.local.request cho mọi luồng
            r = asset_gia.tra(u.path, dict(self.headers))
        if r is not None:
            return self._tra(r.status_code, asset_gia.than(r), dau=dict(r.headers))
        if u.path == "/__test/dang_nhap":
            return self._tra(200, "ok", "text/plain", {"Set-Cookie": f"sid={q.get('u', '')}; Path=/"})
        if u.path == "/__test/dat_lai":
            with KHOA:
                G.nap_du_lieu()
                GOI.clear(), CHAM.clear(), HONG.clear()
                BUILD["v"] = None
            return self._tra(200, "ok", "text/plain")
        if u.path == "/__test/goi":
            return self._tra(200, _json(GOI))
        if u.path == "/qlsx":
            with KHOA:
                self._vao()
                ctx = F.Doc()
                try:
                    W.get_context(ctx)
                except fr.Redirect:
                    return self._tra(302, "", "text/plain", {"Location": fr.local.flags.redirect_location})
                except fr.PermissionError as e:
                    return self._tra(403, f"<h1>Không có quyền</h1><p>{e}</p>", "text/html")
                if BUILD["v"]:
                    ctx["shell_build"] = BUILD["v"]
                html = ENV.get_template("qlsx.html").render(**ctx)
            return self._tra(200, html, "text/html")
        if u.path in ("/login", "/sx"):
            return self._tra(200, f"<h1 id='trang'>{u.path}</h1>", "text/html")
        return self._tra(404, "không có", "text/plain")

    def do_POST(self):
        u = urlparse(self.path)
        than = self._than()
        if u.path == "/__test/sua":
            with KHOA:
                b = F.bang(than["dt"])
                if than.get("gia_tri") is None:
                    b.pop(than["name"], None)
                else:
                    b.setdefault(than["name"], {"name": than["name"], "doctype": than["dt"]}).update(than["gia_tri"])
            return self._tra(200, "{}")
        if u.path == "/__test/cham":
            CHAM[than["method"]] = than["ms"]
            return self._tra(200, "{}")
        if u.path == "/__test/hong":
            HONG[than["method"]] = int(than.get("n", 1))
            return self._tra(200, "{}")
        if u.path == "/__test/build":
            BUILD["v"] = than.get("build")
            return self._tra(200, "{}")
        if u.path == "/__test/tran":
            with KHOA:
                G.CHUA_NHAP.pop("__no", None)
                if than.get("no"):
                    G.CHUA_NHAP["__no"] = 1
            return self._tra(200, "{}")
        if u.path == "/__test/bang":
            with KHOA:
                G.KHONG_CO_BANG.clear()
                G.KHONG_CO_BANG.update(than.get("thieu") or [])
            return self._tra(200, "{}")
        if u.path == "/__test/conf":
            with KHOA:
                G.CONF.clear()
                G.CONF.update(than)
            return self._tra(200, "{}")
        if not u.path.startswith("/api/method/"):
            return self._tra(404, "{}")
        method = u.path[len("/api/method/"):]
        ten = method.rsplit(".", 1)[-1]
        ngu = CHAM.pop(ten, 0)
        with KHOA:
            nguoi = self._vao()
            GOI.append({"method": method, "args": than, "user": nguoi})
            ma, ra = 200, None
            if HONG.get(ten):
                HONG[ten] -= 1
                ma, ra = 500, {"exc_type": "Exception", "_server_messages": json.dumps(
                    [json.dumps({"message": "Máy chủ đang bận (lỗi thử)."})])}
            elif not method.startswith("sx.api.qlsx.") or ten.startswith("_") or not callable(getattr(Q, ten, None)) \
                    or ten not in ("tong_quan", "ghi_hop_thang", "ghi_hop_ngay", "nhap_kho_thang", "nhap_kho_ngay",
                                   "luong_thang", "luong_phieu"):
                ma, ra = 404, {"exc_type": "DoesNotExistError"}
            else:
                try:
                    ra = {"message": getattr(Q, ten)(**than)}
                except Exception as e:  # noqa: BLE001
                    ma = 403 if isinstance(e, fr.PermissionError) else 404 if isinstance(e, fr.DoesNotExistError) else 417
                    if not isinstance(e, F.Loi):
                        traceback.print_exc()
                        ma = 500
                    ra = {"exc_type": type(e).__name__, "_server_messages": json.dumps(
                        [json.dumps({"message": str(e)}, ensure_ascii=False)], ensure_ascii=False)}
            than_ra = _json(ra)
        if ngu:
            time.sleep(ngu / 1000)
        return self._tra(ma, than_ra)


if __name__ == "__main__":
    cong = int(sys.argv[1]) if len(sys.argv) > 1 else 8765
    s = ThreadingHTTPServer(("127.0.0.1", cong), H)
    s.daemon_threads = True
    print(f"server-qlsx: http://127.0.0.1:{cong}/qlsx", flush=True)
    s.serve_forever()
