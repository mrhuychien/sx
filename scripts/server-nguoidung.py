"""Server THỬ cho bài test trình duyệt của màn Tài khoản xưởng + trang /vao (scripts/test-nguoidung.mjs) — API THẬT
(sx/api/nguoidung.py, sx/api/dangnhap.py, sx/www/vao.py) trên Frappe giả của scripts/nguoidung_gia.py.

Không cần bench. Phục vụ:
  · GET  /assets/sx/sx/*                    → sx/public/sx/* (bỏ ?v=)
  · GET  /                                  → trang chủ nhỏ nạp CHÍNH cards/nguoidung.js với `call` THẬT của lib/api.js
  · GET  /vao?k=…                           → render CHÍNH sx/www/vao.html (jinja2) với context của CHÍNH sx/www/vao.py
  · GET  /sx, /login                        → trang đích giả, in ra người đang đăng nhập (để soi đã vào đúng tài khoản)
  · POST /api/method/sx.api.nguoidung.*, sx.api.dangnhap.vao → hàm Python thật. Lỗi trả như Frappe (401 / 403 / 404 /
         417 kèm _server_messages). Phiên đã đăng nhập mà thiếu / sai X-Frappe-CSRF-Token → 400 CSRFTokenError (đúng
         như Frappe: khách POST không cần token, phiên đã đăng nhập thì cần). login_as → Set-Cookie sid mới.
  · GET  /__test/dang_nhap?u=…              → đặt cookie phiên;  /__test/dat_lai → nạp lại dữ liệu mẫu
  · GET  /__test/trang_thai                 → {vai, bat, ma, phien, auth} để soi sau thao tác
  · GET  /__test/goi                        → nhật ký lượt gọi API
  · POST /__test/sua {op: …}                → sửa dữ liệu phía sau: them_user / them_nv / vai / khong_cot / khong_bang
  · POST /__test/hong {method, n, ma}       → `n` lượt gọi kế tiếp của method đó trả lỗi `ma` (mặc định 500)

Chạy: python3 -B scripts/server-nguoidung.py <port>   (test-nguoidung.mjs tự bật / tắt)
"""

import json
import os
import sys
import threading
import traceback
from datetime import date, datetime
from http.cookies import SimpleCookie
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, quote, unquote, urlparse

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import nguoidung_gia as G  # noqa: E402

import jinja2  # noqa: E402

G.dung()
G.nap()
fr = G.frappe
KHOA = threading.Lock()
GOI, HONG = [], {}
ENV = jinja2.Environment(loader=jinja2.FileSystemLoader("sx/www"))
LOAI = {".js": "text/javascript", ".css": "text/css", ".svg": "image/svg+xml", ".png": "image/png",
        ".json": "application/json", ".woff2": "font/woff2"}
DUOC_GOI = {"sx.api.nguoidung." + t: getattr(G.ND, t) for t in (
    "danh_sach", "tao_user", "cap_lai", "link", "doi_link", "bat_tat", "doi_vai_tro", "go", "goi_y_ten")}
DUOC_GOI["sx.api.dangnhap.vao"] = G.DN.vao

TRANG_CHU = """<!doctype html><html lang="vi"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1"><title>Tài khoản xưởng (thử)</title>
<link rel="stylesheet" href="/assets/sx/sx/shell.css"></head><body><div id="nd"></div>
<script>window.SX_CONTEXT = { csrfToken: %s };</script>
<script type="module">
import { render } from '/assets/sx/sx/cards/nguoidung.js';
import { call } from '/assets/sx/sx/lib/api.js';
window.LOI = [];
try {
  await render({ container: document.getElementById('nd'), call });
} catch (e) { window.LOI.push(String(e && e.message || e)); }
window.SAN_SANG = true;
</script></body></html>"""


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
        self.send_header("Content-Type", f"{loai}; charset=utf-8")
        self.send_header("Content-Length", str(len(than)))
        self.send_header("Cache-Control", "no-store")
        for k, v in (dau or {}).items():
            self.send_header(k, v)
        self.end_headers()
        self.wfile.write(than)

    def _nguoi(self):
        c = SimpleCookie(self.headers.get("Cookie") or "")
        u = unquote(c["sid"].value) if "sid" in c else "Guest"
        return u if G.get_value("User", u, "name") else "Guest"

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
                return self._tra(200, f.read(), LOAI.get(os.path.splitext(p)[1], "application/octet-stream"))
        if u.path == "/__test/dang_nhap":
            return self._tra(200, "ok", "text/plain", {"Set-Cookie": f"sid={quote(q.get('u', ''))}; Path=/"})
        if u.path == "/__test/dat_lai":
            with KHOA:
                G.nap()
                GOI.clear(), HONG.clear()
            return self._tra(200, "ok", "text/plain")
        if u.path == "/__test/goi":
            return self._tra(200, _json(GOI))
        if u.path == "/__test/trang_thai":
            with KHOA:
                ra = {
                    "vai": {x["name"]: sorted(G._vai_truc_tiep(x["name"])) for x in G.DB["User"]},
                    "bat": {x["name"]: int(x.get("enabled") or 0) for x in G.DB["User"]},
                    "ma": [{k: m.get(k) for k in ("nguoi_dung", "lau_dai", "so_lan", "da_dung_luc", "het_han")}
                           for m in G.DB["SX Ma Dang Nhap"]],
                    "phien": list(G.PHIEN),
                    "mat_khau": {k[1]: v for k, v in G.AUTH.items() if k[0] == "User"},
                }
            return self._tra(200, _json(ra))
        if u.path == "/":
            with KHOA:
                nguoi = self._nguoi()
            return self._tra(200, TRANG_CHU % json.dumps("" if nguoi == "Guest" else f"csrf-{nguoi}"), "text/html")
        if u.path == "/vao":
            with KHOA:
                G.la(self._nguoi())
                fr.form_dict = G.D(q)
                ctx = G.D()
                G.VAO.get_context(ctx)
                html = ENV.get_template("vao.html").render(**ctx)
            return self._tra(200, html, "text/html")
        if u.path in ("/login", "/sx"):
            with KHOA:
                nguoi = self._nguoi()
            return self._tra(200, f"<h1 id='trang'>{u.path}</h1><p id='nguoi'>{nguoi}</p>", "text/html")
        return self._tra(404, "không có", "text/plain")

    def do_POST(self):
        u = urlparse(self.path)
        than = self._than()
        if u.path == "/__test/sua":
            with KHOA:
                op = than.get("op")
                if op == "them_user":
                    G.them_user(than["email"], than["ten"], than.get("roles") or [], sdt=than.get("sdt"),
                                bat=than.get("bat", 1), lan_cuoi=than.get("lan_cuoi"))
                elif op == "them_nv":
                    G.them_nv(than["ma"], than["ten"], than.get("sdt", ""), than.get("bo_phan", "Đóng gói - RVHG"))
                elif op == "vai":
                    G._dat_vai(than["user"], than["roles"])
                    G._kieu_tai_khoan(next(x for x in G.DB["User"] if x["name"] == than["user"]))
                elif op == "khong_cot":
                    G.KHONG_COT.clear()
                    if than.get("bat"):
                        G.KHONG_COT.add(("SX Ma Dang Nhap", "lau_dai"))
                elif op == "khong_bang":
                    G.KHONG_BANG.clear()
                    G.KHONG_BANG.update(than.get("thieu") or [])
                else:
                    return self._tra(400, "{}")
            return self._tra(200, "{}")
        if u.path == "/__test/hong":
            HONG[than["method"]] = [int(than.get("n", 1)), int(than.get("ma", 500))]
            return self._tra(200, "{}")
        if not u.path.startswith("/api/method/"):
            return self._tra(404, "{}")
        method = u.path[len("/api/method/"):]
        ten = method.rsplit(".", 1)[-1]
        dau = {}
        with KHOA:
            nguoi = self._nguoi()
            G.la(nguoi)
            GOI.append({"method": method, "args": {k: v for k, v in than.items() if k != "k"}, "user": nguoi,
                        "co_k": bool(than.get("k"))})
            ma, ra = 200, None
            ham = DUOC_GOI.get(method)
            if HONG.get(ten) and HONG[ten][0] > 0:
                HONG[ten][0] -= 1
                ma, ra = HONG[ten][1], {"exc_type": "Exception", "_server_messages": json.dumps(
                    [json.dumps({"message": "Máy chủ đang bận (lỗi thử)."})])}
            elif ham is None:
                ma, ra = 404, {"exc_type": "DoesNotExistError"}
            elif nguoi == "Guest" and not getattr(ham, "cho_khach", False):
                ma, ra = 403, {"exc_type": "PermissionError"}
            elif nguoi != "Guest" and self.headers.get("X-Frappe-CSRF-Token") != f"csrf-{nguoi}":
                ma, ra = 400, {"exc_type": "CSRFTokenError"}
            else:
                try:
                    ra = {"message": ham(**than)}
                    if fr.session.user != nguoi:
                        dau["Set-Cookie"] = f"sid={quote(fr.session.user)}; Path=/"
                except G.Throw as e:
                    ma = getattr(e.loai, "http_status_code", 417)
                    ra = {"exc_type": getattr(e.loai, "__name__", "ValidationError").rstrip("_"),
                          "_server_messages": json.dumps([json.dumps({"message": str(e)}, ensure_ascii=False)],
                                                         ensure_ascii=False)}
                except Exception as e:  # noqa: BLE001
                    traceback.print_exc()
                    ma, ra = 500, {"exc_type": type(e).__name__}
            than_ra = _json(ra)
        return self._tra(ma, than_ra, dau=dau)


if __name__ == "__main__":
    cong = int(sys.argv[1]) if len(sys.argv) > 1 else 8766
    s = ThreadingHTTPServer(("127.0.0.1", cong), H)
    s.daemon_threads = True
    print(f"server-nguoidung: http://127.0.0.1:{cong}/", flush=True)
    s.serve_forever()
