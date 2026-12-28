"""D268 — /sx và /qlsx trên iPhone cũ, phần không cần trình duyệt (phần mở trang thật ở scripts/test-maycu.mjs).

Thay cho test-importmap.py: portal không còn import map (iPhone dưới iOS 16.4 không hiểu, nên cập nhật xong máy đó vẫn chạy
tệp cũ trong bộ nhớ đệm).

A. CSS và JS không dùng thứ iOS 13.4 – 15 chưa hiểu mà thiếu là hỏng: `inset` (14.5) thì hộp thoại văng khỏi màn; một bộ chọn
   lạ trong danh sách thì trình duyệt bỏ cả luật; `gap` của khung flex (14.5) thì các ô dính liền nhau; `aspect-ratio` (15)
   thì khung ngắm quét mã cao bằng 0; `overflow-wrap: anywhere` (15.4) thì mã dài tràn khỏi ô.
B. Phiên bản nằm trong đường dẫn: import nào cũng tương đối và trỏ tới tệp có thật, không import nào mang ?v= (sinh ra bản thứ
   hai của cùng một module), trang chỉ nạp tệp qua asset_base; bốn màn của /qlsx nạp động, mỗi màn một tệp.
C. sx/asset_renderer.py: nội dung, kiểu tệp, thời hạn giữ, 304, 404; phiên bản đổi khi và chỉ khi nội dung đổi; danh sách hook
   trong Redis còn của bản trước thì tự bỏ.
D. get_context thật của www/sx.py, www/qlsx.py đưa đúng asset_base.

Chạy: python3 -B scripts/test-maycu.py   (verify.sh gọi sẵn)
"""

import os
import re
import shutil
import sys
import tempfile

os.chdir(os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
sys.path.insert(0, "scripts")
import asset_gia  # noqa: E402
import fakefrappe as F  # noqa: E402
import qlsx_gia as G  # noqa: E402
from fakefrappe import kiem  # noqa: E402

PUB, WWW = "sx/public/sx", "sx/www"


def doc(tep):
    with open(tep, encoding="utf-8") as f:
        return f.read()


def ds_tep(*duoi):
    return sorted(os.path.join(d, t) for d, _con, ten in os.walk(PUB) for t in ten if t.endswith(duoi))


def ten(tep):
    return os.path.relpath(tep, PUB) if tep.startswith(PUB) else tep


def bo_ghi_chu(s, js=False):
    """Bỏ lời ghi. JS: `//` ngay sau dấu hai chấm là địa chỉ web, không phải lời ghi."""
    s = re.sub(r"/\*.*?\*/", "", s, flags=re.S)
    return re.sub(r"(?<!:)//[^\n]*", "", s) if js else s


def luat_css(css):
    """[(các @… bao ngoài, bộ chọn, {thuộc tính: giá trị cuối}, [(thuộc tính, giá trị)])]"""
    ra, ngan = [], []
    for m in re.finditer(r"([^{}]*)([{}])", bo_ghi_chu(css)):
        if m[2] == "{":
            ngan.append(m[1].split(";")[-1].strip())
            continue
        bo_chon = ngan.pop()
        khai = [(k, v.strip()) for k, v in re.findall(r"([\w-]+)\s*:((?:[^;()]|\([^()]*(?:\([^()]*\)[^()]*)*\))+)", m[1])]
        if khai:
            ra.append((list(ngan), " ".join(bo_chon.split()), dict(khai), khai))
    return ra


def tach(bo_chon):
    """Danh sách bộ chọn, cắt ở dấu phẩy ngoài ngoặc."""
    return [x.strip() for x in re.split(r",(?![^(]*\))", bo_chon)]


# ═══════════════════════════════════════════════════════════════════════════════════════════════════════════════
print("-- A. CSS, JS: không dùng thứ iPhone cũ chưa hiểu --")
CSS, JS = ds_tep(".css"), [t for t in ds_tep(".js") if "/vendor/" not in t]
HTML = sorted(os.path.join(WWW, t) for t in os.listdir(WWW) if t.endswith(".html"))
kiem(f"có đủ tệp để soát ({len(CSS)} CSS, {len(JS)} JS, {len(HTML)} trang)", len(CSS) >= 3 and len(JS) >= 70 and len(HTML) >= 4)
INSET = r"(?<![\w-])inset(?:-(?:inline|block)(?:-(?:start|end))?)?\s*:|\.style\.inset"
co = [f"{ten(t)}: {m[0]}" for t in CSS + JS + HTML for m in re.finditer(INSET, bo_ghi_chu(doc(t), t.endswith(".js")))]
kiem("không nơi nào dùng inset: viết top / right / bottom / left", not co, co or "")
kiem("… phép này nhận ra inset thật, bỏ qua env(safe-area-inset-…), box-shadow: inset", re.search(INSET, ".a{inset:0}")
     and not re.search(INSET, "padding: env(safe-area-inset-bottom, 0px); box-shadow: inset 0 1px #fff"))

LUAT = [(t, *x) for t in CSS for x in luat_css(doc(t))]
kiem(f"đọc được các luật CSS ({len(LUAT)})", len(LUAT) > 900)
co = [f"{ten(t)}: {b}" for t, _bao, b, _d, _k in LUAT if re.search(r":(?:is|where)\(", b)]
kiem("không bộ chọn nào dùng :is() / :where() (iOS dưới 14 bỏ cả luật)", not co, co or "")
RIENG = r":(?:has\(|focus-visible|fullscreen|modal)"
co = [f"{ten(t)}: {b}" for t, _bao, b, _d, _k in LUAT if len({bool(re.search(RIENG, x)) for x in tach(b)}) > 1]
kiem(":has(), :focus-visible đứng ở luật riêng, không kéo bộ chọn thường mất theo", not co, co or "")
DON_VI = r"\d(?:[dsl]v[hw]|cq(?:w|h|i|b|min|max))\b"
co = [f"{ten(t)}: {b} {{ {k}: {v} }}" for t, _bao, b, _d, khai in LUAT for i, (k, v) in enumerate(khai)
      if re.search(DON_VI, v) and not any(k2 == k and not re.search(DON_VI, v2) for k2, v2 in khai[:i])]
kiem("dvh, cqi …: ngay trước đó có dòng cùng thuộc tính viết bằng đơn vị cũ", not co, co or "")

BIEN = dict(re.findall(r"(--[\w-]+):\s*([^;]+);", bo_ghi_chu("\n".join(map(doc, CSS)))))


def px(gia_tri):
    """gap → khe rộng nhất (px); var(--sx-s2) đổi ra số ở :root."""
    v = re.sub(r"var\((--[\w-]+)\)", lambda m: BIEN.get(m[1], "0"), gia_tri)
    return max([float(so) * (16 if dv == "rem" else 1) for so, dv in re.findall(r"([\d.]+)(rem|px|)", v)] or [0])


def thay_the(dieu_kien):
    """Mọi bộ chọn nằm trong @supports not (dieu_kien)."""
    return {x for _t, bao, b, _d, _k in LUAT if f"@supports not ({dieu_kien})" in bao for x in tach(b)}


kiem("đọc được khe đặt bằng biến", px("var(--sx-s2)") == 8 and px("var(--sx-s1) var(--sx-s3)") == 12, str(BIEN.get("--sx-s2")))
NGOAI = [x for x in LUAT if not any("@supports not" in b for b in x[1])]
FLEX = {x for _t, _bao, b, d, _k in NGOAI if re.fullmatch(r"(?:inline-)?flex", d.get("display", "")) for x in tach(b)}
LUOI = {x for _t, _bao, b, d, _k in NGOAI if d.get("display", "").endswith("grid") for x in tach(b)} - FLEX
thay = thay_the("margin-inline: 0")
# ".sx-header .sx-daybar-inner" cũng là .sx-daybar-inner: lề thay thế viết cho phần cuối của bộ chọn là đủ
thieu = [f"{ten(t)}: {x} (gap {d['gap']})" for t, _bao, b, d, _k in NGOAI if px(d.get("gap", "0")) >= 4 for x in tach(b)
         if not {x, x.split()[-1]} & LUOI and not any(y.startswith((f"{z} >", f"{z}::")) for y in thay for z in {x, x.split()[-1]})]
kiem(f"khung flex nào có gap từ 4px cũng có lề thay thế ({len(thay)} bộ chọn) trong @supports not (margin-inline: 0)",
     len(thay) > 150 and not thieu, thieu or "")
for thuoc_tinh, mau, dk in (("aspect-ratio", r".", "aspect-ratio: 1"), ("overflow-wrap", r"anywhere", "overflow-wrap: anywhere")):
    can = {x for _t, _bao, b, d, _k in NGOAI if re.search(mau, d.get(thuoc_tinh, "")) for x in tach(b)}
    thay = thay_the(dk)
    thieu = sorted(x for x in can if not any(y == x or y.startswith((f"{x}::", f"{x} >")) for y in thay))
    kiem(f"{len(can)} nơi dùng {dk.replace(': 1', '')} đều có phần thay thế trong @supports not ({dk})", len(can) >= 3 and not thieu, thieu or "")
co = [f"{ten(t)}: {m[0][:90]}" for t in JS for m in re.finditer(r"display:\s*(?:inline-)?flex[^\"'`]*[;\s]gap:[^\"'`]*|(?<![\w-])gap:[^\"'`]*display:\s*(?:inline-)?flex[^\"'`]*",
                                                              bo_ghi_chu(doc(t), True))]
co = [x for x in co if not x.startswith("lib/inthe.js")]      # khung in tem: @supports riêng ngay trong tệp
kiem("JS không viết thẳng khung flex có gap (viết ở CSS thì mới có lề thay thế; ở đây dùng khung lưới)", not co, co or "")
kiem("… khung in tem có lề thay thế của riêng nó", "@supports not (margin-inline: 0)" in doc(f"{PUB}/lib/inthe.js"))

JS_CAM = {  # cú pháp thì cả tệp không chạy, hàm thì hỏng giữa chừng
    "??= ||= &&= (14.0)": r"\?\?=|\|\|=|&&=",
    "await ngoài hàm (15.0)": r"(?m)^(?:(?:export )?(?:const|let|var) [^=\n]+= *)?await\b",
    "thuộc tính lớp (14.5), thành phần riêng của lớp, khối static (15.0, 16.4)": r"\bthis\.#\w|\bstatic\s*\{|\bstatic\s+\w+\s*[=;]",
    "nhìn lùi trong biểu thức chính quy (16.4)": r"\(\?<[=!]",
    ".at(), .findLast() (15.4), .toSorted() … (16.0), .replaceAll() (13.4)": r"\.(?:at|findLast|findLastIndex|toSorted|toReversed|toSpliced)\(",
    "Object.hasOwn, structuredClone, randomUUID (15.4), AbortSignal.timeout (16.0)": r"\bObject\.hasOwn\(|\bstructuredClone\(|\brandomUUID\(|\bAbortSignal\.(?:timeout|any)\(",
    "arrayBuffer() / text() thẳng trên tệp (14.0), replaceChildren (14.0)": r"\b(?:tep|file|blob|f)\.(?:arrayBuffer|text|stream)\(|\.replaceChildren\(",
}
for nhan, mau in JS_CAM.items():
    co = [f"{ten(t)}: {m[0]}" for t in JS for m in re.finditer(mau, bo_ghi_chu(doc(t), True))]
    kiem(f"JS không dùng {nhan}", not co, co or "")

# ═══════════════════════════════════════════════════════════════════════════════════════════════════════════════
print("-- B. Phiên bản nằm trong đường dẫn, không cần import map --")
TINH = r"""(?m)^[ \t]*(?:import|export)\b[^'"`;()]*?\bfrom\s*['"]([^'"]+)['"]|^[ \t]*import\s*['"]([^'"]+)['"]"""
DONG = r"""\bimport\(\s*(?:withV\()?['"`]([^'"`]+)"""


def toi(t, x):
    return os.path.normpath(os.path.join(os.path.dirname(t), x))


tinh = [(t, m[1] or m[2]) for t in ds_tep(".js") for m in re.finditer(TINH, bo_ghi_chu(doc(t), True))]
hong = [f"{ten(t)}: {x}" for t, x in tinh if not (x.startswith(("./", "../")) and os.path.isfile(toi(t, x)))]
kiem(f"cả {len(tinh)} câu import tĩnh đều tương đối và trỏ tới tệp có thật", len(tinh) > 250 and not hong, hong[:8] or "")
# import() động: đường dẫn viết thẳng, hay lấy từ bảng { màn: './…js' }
dong = [(t, m[1]) for t in JS for m in re.finditer(DONG, bo_ghi_chu(doc(t), True)) if "${" not in m[1]]
bang = [(t, m[1]) for t in JS for m in re.finditer(r"""^\s*'?[\w-]+'?:\s*'([^'\s]+\.js)',?""", bo_ghi_chu(doc(t), True), re.M)]
hong = [f"{ten(t)}: {x}" for t, x in dong + bang if not (x.startswith(("./", "../")) and os.path.isfile(toi(t, x)))]
kiem(f"… {len(dong)} câu import() và {len(bang)} đường dẫn trong các bảng màn / thẻ cũng vậy", len(dong) > 3 and len(bang) > 50 and not hong, hong[:8] or "")
co = [ten(t) for t in JS if re.search(r"""\?v=|['"`]/assets/sx/sx/""", bo_ghi_chu(doc(t), True))]
kiem("JS không gắn ?v=, không ghi đường dẫn tuyệt đối của app: gắn là một module chạy thành hai bản", not co, co or "")
app = doc(f"{PUB}/qlsx/app.js")
man, tren_dia = set(re.findall(r"tep: '([a-z]+)'", app)), {t[:-3] for t in os.listdir(f"{PUB}/qlsx/views")}
kiem("/qlsx: mỗi màn khai trong app.js có đúng một tệp, không tệp mồ côi", man == tren_dia and len(man) == 4 and "import(`./views/${man.tep}.js`)" in app,
     "" if man == tren_dia else f"{sorted(man)} ≠ {sorted(tren_dia)}")
co = [f"{ten(t)} → {x}" for t, x in tinh if toi(t, x).startswith((f"{PUB}/qlsx/views/", f"{PUB}/qlsx/app.js", f"{PUB}/shell.js"))]
kiem("màn của /qlsx và hai tệp gốc không bị import tĩnh từ đâu cả", not co, co or "")
DAU = "{{ asset_base or '/assets/sx/sx' }}"
for t, tep in (("sx.html", ("shell.css", "qc.css", "shell.js")), ("qlsx.html", ("shell.css", "qlsx.css", "qlsx/app.js"))):
    s = re.sub(r"\{#.*?#\}|<!--.*?-->", "", doc(f"{WWW}/{t}"), flags=re.S)
    kiem(f"{t}: không import map, nạp {', '.join(tep)} qua asset_base", "importmap" not in s and all(f'"{DAU}/{x}"' in s for x in tep)
         and "/assets/sx/sx" not in s.replace(DAU, "") and "?v=" not in s)

# ═══════════════════════════════════════════════════════════════════════════════════════════════════════════════
print("-- C. sx/asset_renderer.py --")
G.dung()
AR = sys.modules["sx.asset_renderer"]
fr = sys.modules["frappe"]
kiem("khai ở hooks.py, đúng lớp này", asset_gia.hook("page_renderer") == [AR.HOOK] and AR.HOOK == f"sx.asset_renderer.{AR.SXAssetRenderer.__name__}")
kiem("chỉ nhận /sx-assets/…, không đụng trang nào khác",
     all(asset_gia.tra(x) is None for x in ("/sx", "/qlsx", "/sx-asset", "/bc-assets/1/shell.js", "/app/sx-assets/1/shell.js", "/vao")))
base = AR.asset_base()
kiem("asset_base = /sx-assets/<12 ký tự băm>", re.fullmatch(r"/sx-assets/[0-9a-f]{12}", base) and base.endswith(AR.asset_version()), base)
sai, tat_ca = [], ds_tep(".js", ".css")
for t in tat_ca:
    r = asset_gia.tra(f"{base}/{ten(t)}")
    with open(t, "rb") as f:
        if not (r.status_code == 200 and asset_gia.than(r) == f.read() and r.headers["Content-Type"] == ("text/css" if t.endswith(".css") else "application/javascript") + "; charset=utf-8"
                and r.headers["Cache-Control"] == "public, max-age=31536000, immutable" and r.headers.get("X-Content-Type-Options") == "nosniff" and r.headers.get("ETag")):
            sai.append((ten(t), r.status_code, dict(r.headers)))
kiem(f"cả {len(tat_ca)} tệp .js, .css: đúng nội dung, đúng kiểu, được giữ một năm", not sai, sai[:3] or "")

goc_root, tam = AR.ROOT, tempfile.mkdtemp(prefix="sx-maycu-")
try:
    AR.ROOT = os.path.join(tam, "sx")
    os.makedirs(os.path.join(AR.ROOT, "lib"))

    def ghi(rel, chu):
        with open(os.path.join(AR.ROOT, rel), "w", encoding="utf-8") as f:
            f.write(chu)

    ghi("shell.js", "mot")
    ghi("lib/api.js", "hai")
    ghi("ghi-chu.md", "x")
    v1 = AR.asset_version()
    os.utime(os.path.join(AR.ROOT, "shell.js"), (1, 1))
    ghi("ghi-chu.md", "yy")
    kiem("phiên bản đứng yên khi chỉ giờ sửa đổi, khi tệp không phục vụ đổi", AR.asset_version() == v1)
    ban = {"đầu": v1}
    for viec, lam in {
        "sửa một tệp, cỡ không đổi": lambda: ghi("lib/api.js", "ba!"),
        "thêm tệp": lambda: ghi("lib/them.js", "x"),
        "đổi tên tệp": lambda: os.rename(os.path.join(AR.ROOT, "lib/them.js"), os.path.join(AR.ROOT, "lib/ten.js")),
        "đổi chỗ nội dung hai tệp": lambda: (ghi("shell.js", "ba!"), ghi("lib/api.js", "mot")),
        "xoá tệp": lambda: os.remove(os.path.join(AR.ROOT, "lib/ten.js")),
    }.items():
        cu = AR.asset_version()
        lam()
        ban[viec] = AR.asset_version()
        kiem(f"phiên bản đổi khi {viec}", ban[viec] != cu, ban[viec])
    kiem("… mỗi nội dung một phiên bản", len(set(ban.values())) == len(ban), str(ban))
    r = asset_gia.tra(f"/sx-assets/{v1}/lib/api.js")
    kiem("tab đang giữ phiên bản cũ: nhận nội dung đang có trên máy chủ, không được giữ lại",
         r.status_code == 200 and r.data == b"mot" and r.headers["Cache-Control"] == "no-cache", str(dict(r.headers)))
    r = asset_gia.tra(f"/sx-assets/{AR.asset_version()}/lib/api.js")
    kiem("… phiên bản đang chạy: cùng nội dung, giữ một năm", r.data == b"mot" and "immutable" in r.headers["Cache-Control"], str(dict(r.headers)))
    for etag in (r.headers["ETag"], f'W/{r.headers["ETag"]}'):
        b = asset_gia.tra(f"/sx-assets/{AR.asset_version()}/lib/api.js", {"If-None-Match": etag})
        kiem(f"máy khách đang giữ đúng bản đó ({etag[:4]}…) → 304, không gửi lại thân", b.status_code == 304 and not asset_gia.than(b), str(b.status_code))
    with open(os.path.join(tam, "ngoai.js"), "w") as f:
        f.write("bí mật")
    la = {}
    for x in ("khong-co.js", "../ngoai.js", "lib/../../ngoai.js", "/etc/passwd", f"{tam}/ngoai.js", "ghi-chu.md", "lib", "lib/", "", "SHELL.JS", "./shell.js"):
        r = asset_gia.tra(f"/sx-assets/{AR.asset_version()}/{x}")
        if r.status_code != 404 or "bí mật" in r.data.decode() or r.headers.get("Cache-Control") != "no-cache":
            la[x] = (r.status_code, r.data, dict(r.headers))
    kiem("tệp không có, thoát khỏi thư mục, loại khác → 404, không được giữ lại", not la and asset_gia.tra("/sx-assets/shell.js").status_code == 404, str(la))

    # Tệp đổi đúng lúc đang trả, ngay trước hay ngay sau khi máy chủ hỏi phiên bản: nội dung mới không được nằm một năm dưới địa chỉ cũ
    bam, sai = AR.asset_version, []
    for luc in ("ngay trước", "ngay sau"):
        cu, v2 = doc(os.path.join(AR.ROOT, "shell.js")), bam()

        def chen(luc=luc):
            v = bam()
            ghi("shell.js", f"chen {luc}")
            return v if luc == "ngay sau" else bam()

        AR.asset_version = chen
        r = asset_gia.tra(f"/sx-assets/{v2}/shell.js")
        AR.asset_version = bam
        if r.data.decode() != cu and r.headers["Cache-Control"] != "no-cache":
            sai.append((luc, r.data, r.headers["Cache-Control"]))
    kiem("tệp đổi đúng lúc đang trả: nội dung mới không được giữ lại dưới phiên bản cũ", not sai, sai or "")
finally:
    AR.ROOT = goc_root
    shutil.rmtree(tam)

lay_hook = fr.get_hooks
for nhan, ds, con in (("danh sách hook trong Redis chưa có renderer: tự bỏ nó và danh sách địa chỉ đã trả 404", ["bc.asset_renderer.BCAssetRenderer"], [None, None, "giu"]),
                      ("… đã có thì không đụng tới Redis", [AR.HOOK], ["a", "b", "giu"])):
    for k, v in (("app_hooks", "a"), ("website_404", "b"), ("khac", "giu")):
        fr.cache.set_value(k, v)
    fr.get_hooks = lambda *_a, ds=ds, **_k: ds
    d = AR.asset_base()
    sau = [fr.cache.get_value(k) for k in ("app_hooks", "website_404", "khac")]
    kiem(nhan, d == base and sau == con, str(sau))
fr.get_hooks = lay_hook

# ═══════════════════════════════════════════════════════════════════════════════════════════════════════════════
print("-- D. get_context thật của www/sx.py, www/qlsx.py --")
G.nap_du_lieu()
for tep, bien, shell in (("sx", "SHELL_BUILD", "shell.js"), ("qlsx", "QLSX_BUILD", "qlsx/app.js")):
    W = F.nap(f"sx.www.{tep}", f"{WWW}/{tep}.py")
    G.vao("ql@x")
    ctx = F.Doc()
    W.get_context(ctx)
    kiem(f"/{tep}: asset_base là phiên bản đang chạy; dấu bản của trang khớp dấu bản trong {shell}",
         ctx.asset_base == base and ctx.shell_build == getattr(W, bien) and f"const BUILD = '{getattr(W, bien)}';" in doc(f"{PUB}/{shell}"), f"{ctx.asset_base} {ctx.shell_build}")

F.ket_thuc("MAYCU")
