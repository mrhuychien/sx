"""Import map của /sx và /qlsx phải là JSON HỢP LỆ và khớp file trên đĩa.

Vì sao phải có bài này: import map hỏng KHÔNG báo lỗi ở chỗ nó hỏng. Thừa một
dấu phẩy là trình duyệt vứt cả khối map, rồi mọi module nạp thẳng không có `?v` —
app vẫn chạy, chỉ là chạy bằng BẢN CŨ trong cache, và triệu chứng là "sửa rồi mà
trên máy nó vẫn thế". Đúng loại lỗi tốn cả buổi.

Chốt cho TỪNG trang:
  1. Khối importmap parse được thành JSON.
  2. Mọi module trang đó nạp TĨNH đều có khoá trong map (không thì module đó
     không bao giờ được bust cache).
  3. Không khoá nào trỏ vào file đã xoá (bẫy đọc code — đã dính thật ở D84).

Hai trang, hai map (D254):
  · /sx    — mọi file dưới public/sx TRỪ thư mục qlsx/ (code của trang kia).
  · /qlsx  — đi theo dây import: từ MỌI file trong public/sx/qlsx/ lần theo import tĩnh, kể cả import TƯƠNG ĐỐI
             ('./queue.js' — trình duyệt đổi ra đường dẫn tuyệt đối rồi mới tra map) và module dùng chung với /sx cùng
             những thứ chúng kéo theo. Thêm: không khoá thừa (map kê module trang không nạp là map nói dối người đọc), và
             view (qlsx/views/*) KHÔNG được import tĩnh từ đâu cả — chúng nạp động kèm ?v, import tĩnh là sinh ra bản
             thứ hai của cùng một file, bản đó không có ?v.

Chạy: python3 scripts/test-importmap.py
"""

import json
import os
import pathlib
import posixpath
import re
import sys

os.chdir(os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))

hong = 0
PUB = pathlib.Path("sx/public/sx")
GOC = "/assets/sx/sx/"
TREN_DIA = {f"{GOC}{p.relative_to(PUB).as_posix()}": p for p in PUB.rglob("*.js")}
IMPORT = re.compile(r"""(?:^|[\s;])(?:import|export)\s[^'"`;]*?from\s*['"]([^'"]+)['"]|(?:^|[\s;])import\s*['"]([^'"]+)['"]""",
                    re.M)


def kiem(ten, dk, ct=""):
    global hong
    if not dk:
        hong += 1
    print(f"  {'ok  ' if dk else 'HỎNG'} {ten}{(' — ' + ct) if ct else ''}")


def nap_tinh(url):
    """Các module mà file `url` import TĨNH, đã đổi ra đường dẫn tuyệt đối như trình duyệt làm."""
    ra = []
    for a, b in IMPORT.findall(TREN_DIA[url].read_text(encoding="utf-8")):
        m = a or b
        if m.startswith("/"):
            ra.append(m)
        elif m.startswith("."):
            ra.append(posixpath.normpath(posixpath.join(posixpath.dirname(url), m)))
    return ra


def doc_map(html_path):
    html = pathlib.Path(html_path).read_text(encoding="utf-8")
    khoi = re.search(r'<script type="importmap">(.*?)</script>', html, re.S)
    kiem("có khối importmap", bool(khoi))
    if not khoi:
        return None
    # {{ v }} là placeholder Jinja — thay bằng chuỗi thật rồi mới parse.
    try:
        data, loi = json.loads(khoi.group(1).replace("{{ v }}", "X")), None
    except ValueError as e:
        data, loi = None, str(e)
    kiem("importmap là JSON hợp lệ", data is not None, loi or "")
    if not data:
        return None
    imports = data.get("imports", {})
    kiem("mọi khoá đều tự trỏ về chính nó kèm ?v",
         all(v.startswith(f"{k}?v=") for k, v in imports.items()),
         ", ".join(k for k, v in imports.items() if not v.startswith(f"{k}?v=")))
    chet = sorted(set(imports) - set(TREN_DIA))
    kiem("không khoá nào trỏ vào file đã xoá", not chet, ", ".join(chet))
    # (tìm thẻ có src= — dòng ghi chú trong trang cũng nhắc tới "<script type=module>")
    mo_dun = [m.start() for m in re.finditer(r'<script type="module"\s+src=', html)]
    kiem("importmap đứng TRƯỚC mọi <script type=\"module\" src=…>", bool(mo_dun) and khoi.start() < min(mo_dun))
    return set(imports)


# ── /sx ─────────────────────────────────────────────────────────────────────
print("-- /sx (sx/www/sx.html) --")
khoa = doc_map("sx/www/sx.html")
if khoa is not None:
    thieu = []
    for url, f in sorted(TREN_DIA.items()):
        if url.startswith(f"{GOC}qlsx/"):
            continue                      # code của trang /qlsx — map riêng, kiểm ở dưới
        for m in re.findall(r"from ['\"](/assets/sx/sx/[^'\"]+)['\"]", f.read_text(encoding="utf-8")):
            if m not in khoa:
                thieu.append(f"{f.name} → {m}")
    kiem("mọi import tĩnh đều có trong map", not thieu, ", ".join(thieu))

# ── /qlsx ───────────────────────────────────────────────────────────────────
print("-- /qlsx (sx/www/qlsx.html) --")
khoa = doc_map("sx/www/qlsx.html")
if khoa is not None:
    cua_trang = sorted(u for u in TREN_DIA if u.startswith(f"{GOC}qlsx/"))
    kiem(f"trang có code riêng ({len(cua_trang)} file: shell + 4 màn + phần chung)", len(cua_trang) >= 6)
    can, xet, tu_dau = set(), list(cua_trang), {}
    while xet:
        u = xet.pop()
        for m in nap_tinh(u):
            tu_dau.setdefault(m, u)
            if m not in can:
                can.add(m)
                if m in TREN_DIA:
                    xet.append(m)
    kiem("dây import không trỏ ra file không tồn tại", not (can - set(TREN_DIA)),
         ", ".join(f"{tu_dau[m].rsplit('/', 1)[-1]} → {m}" for m in sorted(can - set(TREN_DIA))))
    thieu = sorted(can - khoa)
    kiem(f"cả {len(can)} module nạp tĩnh (kể cả kéo theo, kể cả import tương đối) đều có trong map", not thieu,
         ", ".join(f"{tu_dau[m].rsplit('/', 1)[-1]} → {m}" for m in thieu))
    kiem("map không kê module trang này không nạp", not (khoa - can), ", ".join(sorted(khoa - can)))
    view_tinh = sorted(m for m in can if m.startswith(f"{GOC}qlsx/views/") or m == f"{GOC}qlsx/app.js")
    kiem("view / shell không bị import tĩnh (chỉ nạp động kèm ?v)", not view_tinh, ", ".join(view_tinh))
    app = TREN_DIA[f"{GOC}qlsx/app.js"].read_text(encoding="utf-8")
    dong = re.findall(r"\bimport\(([^)]*)\)", app)
    dong_ok = bool(dong) and all(d.strip().startswith("withV(") for d in dong)
    kiem("mọi import() động trong shell đi qua withV (mang ?v)", dong_ok, "" if dong_ok else str(dong))
    tep_view = set(re.findall(r"tep: '([a-z]+)'", app))
    co = {p.stem for p in (PUB / "qlsx" / "views").glob("*.js")}
    kiem("mỗi màn khai trong shell có đúng một file view, không file view mồ côi", tep_view == co and len(co) == 4,
         "" if tep_view == co and len(co) == 4 else f"shell {sorted(tep_view)} ≠ đĩa {sorted(co)}")

print("IMPORTMAP-FAIL ({} ca)".format(hong) if hong else "IMPORTMAP-OK")
sys.exit(1 if hong else 0)
