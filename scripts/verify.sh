#!/usr/bin/env bash
# Kiểm tra cú pháp trước khi push. Chạy: bash scripts/verify.sh
#
# ⚠️ KHÔNG dùng `node --check file.js` cho code portal: file .js được parse ở chế
# độ CommonJS + V8 lazy-parse thân hàm → BỎ SÓT lỗi trong thân hàm (đã dính thật:
# "Identifier 'ten' has already been declared" lọt lên site). Phải parse ĐÚNG kiểu
# ES module bằng cách đổi đuôi .mjs.
set -u
cd "$(dirname "$0")/.."
loi=0

python3 -m py_compile $(find sx -name '*.py') && echo "PY-OK" || { echo "PY-FAIL"; loi=1; }

tmp=$(mktemp -d)
trap 'rm -rf "$tmp"' EXIT
n=0
for f in $(find sx/public -name '*.js' | sort); do
  cp "$f" "$tmp/t.mjs"
  if ! out=$(node --check "$tmp/t.mjs" 2>&1); then
    echo "JS-FAIL $f"; echo "$out" | head -5; loi=1
  fi
  n=$((n + 1))
done
[ $loi -eq 0 ] && echo "JS-OK ($n file, parse kiểu ES module)"

# Mỗi thư mục doctype phải đủ BA file. Thiếu `<ten>.py` thì py_compile không kêu
# (không có file để compile) mà `bench migrate` chết ngay ở bước sync với
# "ModuleNotFoundError" — đã dính thật ở D56.
python3 - <<'PYEOF'
import glob, os, sys
loi = []
# Quét MỌI module (sx/<module>/doctype), không chỉ module SX — thêm module mới
# mà quên là migrate chết trên site nhà máy chứ không chết ở đây.
for base in sorted(glob.glob("sx/*/doctype")):
    if not os.path.exists(os.path.join(os.path.dirname(base), "__init__.py")):
        loi.append(f"DOCTYPE-FAIL {base}: module thiếu __init__.py")
    for d in sorted(os.listdir(base)):
        p = os.path.join(base, d)
        if not os.path.isdir(p) or d == "__pycache__":
            continue
        for f in ("__init__.py", f"{d}.json", f"{d}.py"):
            if not os.path.exists(os.path.join(p, f)):
                loi.append(f"DOCTYPE-FAIL {base}/{d}: thiếu {f}")
# Module khai trong thư mục phải có trong modules.txt, và ngược lại.
khai = {x.strip() for x in open("sx/modules.txt", encoding="utf-8") if x.strip()}
tren_dia = {os.path.basename(os.path.dirname(b)).upper() for b in glob.glob("sx/*/doctype")}
if not {k.upper() for k in khai} >= tren_dia:
    loi.append(f"DOCTYPE-FAIL modules.txt thiếu: {tren_dia - {k.upper() for k in khai}}")
print("\n".join(loi) if loi else "DOCTYPE-OK")
sys.exit(1 if loi else 0)
PYEOF
[ $? -ne 0 ] && loi=1

# Bộ lọc fixtures trong hooks.py phải khớp nội dung fixtures/*.json — lệch thì lần
# `bench export-fixtures` sau lặng lẽ xoá bản ghi khỏi file (đã dính thật ở D56).
python3 scripts/soat-fixtures.py || loi=1

# Bàn số (moSoHsd, trước D153 là openSoLuong) dựng ô nhập TỪ `chi_tiet`. Đưa chi_tiet
# của cột này kèm tổng của cột kia là ghi đè mất số thủ kho vừa đếm (đã dính thật ở
# D72). Bắt buộc hai tham số lấy từ CÙNG một cặp helper. Không thấy lời gọi nào (đổi
# tên hàm) cũng là hỏng — bài kiểm xanh vì không còn gì để kiểm thì vô dụng.
python3 - <<'PYEOF'
import re, sys
f = "sx/public/sx/cards/nhapkhotp.js"
src = open(f, encoding="utf-8").read()
loi = []
goi = list(re.finditer(r"(?<!function )\bmoSoHsd\(\{(.*?)\n\s*\}\)", src, re.S))
if not goi:
    loi.append(f"CAP-COT-FAIL {f}: không thấy lời gọi moSoHsd nào — đổi tên thì sửa luôn bài kiểm này")
for m in goi:
    than = m.group(1)
    dong = src[:m.start()].count("\n") + 1
    ct = re.search(r"chi_tiet:\s*([^,\n]+)", than)
    tg = re.search(r"tong:\s*([^,\n]+)", than)
    if not ct or not tg:
        loi.append(f"CAP-COT-FAIL {f}:{dong}: thiếu chi_tiet hoặc tong")
        continue
    a, b = ct.group(1), tg.group(1)
    # Cùng dùng helper vai trò, hoặc chi_tiet là null (dòng mới) -> hợp lệ.
    if "ctCua" in a and "soCua" in b:
        continue
    if a.strip() in ("null", "null,"):
        continue
    loi.append(f"CAP-COT-FAIL {f}:{dong}: chi_tiet={a.strip()} / tong={b.strip()} "
               "— phải cùng cặp ctCua/soCua")
print("\n".join(loi) if loi else "CAP-COT-OK")
sys.exit(1 if loi else 0)
PYEOF
[ $? -ne 0 ] && loi=1

# Bàn số một màn thùng / hộp + HSD (D153) của Nhập kho và Vào hộp Tết: gõ, đổi tab, HSD,
# trùng lô, cột đếm / cột lập, và giữ đúng TỔNG khi bảng quy đổi ĐVT đổi sau lúc ghi
# phiếu. Nạp module THẬT ra chạy trên DOM giả, không chép logic.
node scripts/test-sohsd.mjs > /tmp/sx-sohsd.log 2>&1 \
  && tail -1 /tmp/sx-sohsd.log \
  || { cat /tmp/sx-sohsd.log; loi=1; }

# seed_ton_dau submit chứng từ kho THẬT và không có nút hoàn tác: số học lô, giá vốn
# và cờ dry_run phải đúng trước khi ai đó gõ lệnh đó trên site nhà máy.
python3 scripts/test-seed.py > /tmp/sx-seed.log 2>&1 \
  && tail -1 /tmp/sx-seed.log \
  || { cat /tmp/sx-seed.log; loi=1; }

# Cắt lệch vùng ô ngắm trông y hệt "camera mờ": soi mãi không ăn, không lỗi nào hiện
# ra. Sai lặng lẽ thì phải chặn bằng test.
node scripts/test-quet.mjs > /tmp/sx-quet.log 2>&1 \
  && tail -1 /tmp/sx-quet.log \
  || { cat /tmp/sx-quet.log; loi=1; }

# Toàn bộ việc quét trên iPhone dựa vào bộ đọc đóng gói trong repo. Nó hỏng thì triệu
# chứng là "soi mãi không ăn", không lỗi nào hiện ra — phải chặn bằng test.
node scripts/test-mavach.mjs > /tmp/sx-mavach.log 2>&1 \
  && tail -1 /tmp/sx-mavach.log \
  || { cat /tmp/sx-mavach.log; loi=1; }

# Bảng đơn giá sai là tiền lương sai, mà sai âm thầm: màn hình vẫn ghi được sản lượng
# bình thường, chỉ có con số tiền là khác.
python3 scripts/test-dongia.py > /tmp/sx-dongia.log 2>&1 \
  && tail -1 /tmp/sx-dongia.log \
  || { cat /tmp/sx-dongia.log; loi=1; }

# D224: seed bảng giá Tay / Máy — lập bảng mới từ ngày chọn (bảng cũ giữ nguyên), đủ dòng mã khác, không đè giá đã
# nhập, dừng khi bảng vào hộp chưa chốt còn dòng sẽ mất giá. Giá tạm 1 đồng = chưa có giá (test-dongia).
python3 scripts/test-taymay.py > /tmp/sx-taymay.log 2>&1 \
  && tail -1 /tmp/sx-taymay.log \
  || { cat /tmp/sx-taymay.log; loi=1; }

# D225: công khoán làm theo giờ (33.000đ/giờ) — chốt ngày ghi phiếu lương NHƯ lương sản phẩm (hệ số Chủ nhật, thâm
# niên), người chỉ làm theo giờ vẫn có dòng lương; màn Ghi hộp gõ giờ lẻ, chỉ gửi khoá vừa đổi (Chromium thật).
python3 scripts/test-giocong.py > /tmp/sx-giocong.log 2>&1 \
  && tail -1 /tmp/sx-giocong.log \
  || { cat /tmp/sx-giocong.log; loi=1; }
node scripts/test-giocong.mjs > /tmp/sx-giocong-js.log 2>&1 \
  && tail -1 /tmp/sx-giocong-js.log \
  || { cat /tmp/sx-giocong-js.log; loi=1; }

# D226: duyệt phiếu nhập mua / hoá đơn mua có trừ kho → tự tạo lô nguyên liệu từ ô Lô NCC (+ NSX / HSD): đúng số lô NCC,
# chuyến sau cùng lô nhập vào lô cũ, trùng số khác mã / khác HSD thành lô riêng; thiếu lô / ngày sai báo đủ một lần và
# không tạo lô nào. Màn Tiếp nhận NL ghi NSX / HSD: test-tiepnhanqc.
python3 scripts/test-lomua.py > /tmp/sx-lomua.log 2>&1 \
  && tail -1 /tmp/sx-lomua.log \
  || { cat /tmp/sx-lomua.log; loi=1; }

# Màn tạo tài khoản là chỗ DUY NHẤT app cấp quyền cho người khác, và mã QR trên thẻ
# là thứ ai cầm cũng vào được. Hỏng ở đây không hiện ra như một lỗi.
python3 scripts/test-nguoidung.py > /tmp/sx-nd.log 2>&1 \
  && tail -1 /tmp/sx-nd.log \
  || { cat /tmp/sx-nd.log; loi=1; }

# D257: màn Tài khoản xưởng + trang /vao trên Chromium thật, API Python thật. Bắt cái bài .py không thấy:
# nút bày sai người, tick 3 tạo 2, mật khẩu hiện rồi mất, bấm link đăng nhập nhầm tài khoản đang dùng trên máy.
node scripts/test-nguoidung.mjs > /tmp/sx-nd-js.log 2>&1 \
  && tail -1 /tmp/sx-nd-js.log \
  || { cat /tmp/sx-nd-js.log; loi=1; }

# D268: cổng trên iPhone cũ. Hỏng ở đây KHÔNG thấy trên máy của người viết: máy đời mới hiểu inset, gap của khung flex, import
# map… nên vẫn đẹp; iPhone cũ thì hộp thoại văng khỏi màn, ô dính nhau, hay cập nhật xong vẫn chạy tệp cũ.
python3 -B scripts/test-maycu.py > /tmp/sx-maycu.log 2>&1 \
  && tail -1 /tmp/sx-maycu.log \
  || { cat /tmp/sx-maycu.log; loi=1; }
node scripts/test-maycu.mjs > /tmp/sx-maycu-js.log 2>&1 \
  && tail -1 /tmp/sx-maycu-js.log \
  || { cat /tmp/sx-maycu-js.log; loi=1; }

# Module QC: sót một luật sinh sự cố thì lượt vẫn hoàn tất, màn hình vẫn xanh,
# chỉ là chỗ không đạt kia không thành phiếu và không ai đi xử lý.
python3 scripts/test-qc.py > /tmp/sx-qc.log 2>&1 \
  && tail -1 /tmp/sx-qc.log \
  || { cat /tmp/sx-qc.log; loi=1; }

# Bàn số điền sẵn số hiện tại ở MỌI chỗ gọi. Phím đầu gõ nối vào đuôi thì tồn 120
# gõ 50 ra 12050 — không lỗi nào hiện ra, chỉ là số vô lý đi thẳng vào sổ kho.
node scripts/test-numpad.mjs > /tmp/sx-np.log 2>&1 \
  && tail -1 /tmp/sx-np.log \
  || { cat /tmp/sx-np.log; loi=1; }

# D97 cố tình NỚI cái chặn "phải có BOM mới nhập kho". Nới sai thì hàng vào kho
# mà khoản nợ nguyên liệu biến mất, hoặc bù hai lần — cả hai đều im lặng.
python3 scripts/test-nobom.py > /tmp/sx-nb.log 2>&1 \
  && tail -1 /tmp/sx-nb.log \
  || { cat /tmp/sx-nb.log; loi=1; }

# D99: mã chưa có đơn giá vẫn chốt được — nợ lương phải được ghi, áp giá phải đúng
# ngày / đúng mã / không đụng phiếu lương đã duyệt. Hỏng thì công nhân mất tiền
# trong im lặng.
python3 scripts/test-nogia.py > /tmp/sx-ng.log 2>&1 \
  && tail -1 /tmp/sx-ng.log \
  || { cat /tmp/sx-ng.log; loi=1; }

# D101 nới chặn "không nhập quá số chấm" và thêm dòng công nhật. Hỏng thì hoặc hộp
# chấm sót biến mất khỏi sổ, hoặc công nhật lọt vào lương khoán — cả hai im lặng.
python3 scripts/test-novaohop.py > /tmp/sx-nvh.log 2>&1 \
  && tail -1 /tmp/sx-nvh.log \
  || { cat /tmp/sx-nvh.log; loi=1; }

# D102: thiếu prefix mã lô thì dùng mã hàng. Quay về chặn là thủ kho lại không
# duyệt được phiếu nhập của mã mới; bỏ qua prefix đã điền là mã lô ngắn bị thay.
python3 scripts/test-prefix.py > /tmp/sx-px.log 2>&1 \
  && tail -1 /tmp/sx-px.log \
  || { cat /tmp/sx-px.log; loi=1; }

# D104: huỷ phiếu nhập kho đã duyệt là THU HỒI chứng từ kho thật. Hỏng thì huỷ
# được cả khi hàng đã bán (tồn âm), hoặc huỷ không ai nói vì sao.
python3 scripts/test-huyphieu.py > /tmp/sx-hp.log 2>&1 \
  && tail -1 /tmp/sx-hp.log \
  || { cat /tmp/sx-hp.log; loi=1; }

# D108: lịch tháng chỉ đọc nhưng dễ tin — ô trống mà đã ghi, hay số của phiếu đã
# huỷ / chưa duyệt, là người ta đi ghi lại lần hai hoặc tin một con số không có thật.
python3 scripts/test-lich.py > /tmp/sx-lich.log 2>&1 \
  && tail -1 /tmp/sx-lich.log \
  || { cat /tmp/sx-lich.log; loi=1; }

# D109: ảnh lưu mẫu nén trên máy. Nén không tới thì ảnh 4 MB đi thẳng lên server
# (chậm, bị từ chối, đầy ổ); nén quá tay thì không đọc được chữ HSD — lý do chụp.
node scripts/test-anh.mjs > /tmp/sx-anh.log 2>&1 \
  && tail -1 /tmp/sx-anh.log \
  || { cat /tmp/sx-anh.log; loi=1; }

# D110: thẻ phiếu lương chỉ đọc nhưng là TIỀN LƯƠNG — phiếu đã huỷ lọt vào tổng,
# hay người ngoài quản lý mở được, đều là sai người ta tin và đọc to.
python3 scripts/test-luong.py > /tmp/sx-luong.log 2>&1 \
  && tail -1 /tmp/sx-luong.log \
  || { cat /tmp/sx-luong.log; loi=1; }
# D241: ngày tính như Chủ nhật (SX Settings, mặc định 1/1, 27/7, 24/11) — 24/11 thứ Ba vẫn nhân hệ số; ô gõ sai bị
# chặn lưu, ô trống về mặc định; patch tính lại đúng phiếu nháp cần tính, không đụng phiếu đã duyệt.
python3 scripts/test-ngayle.py > /tmp/sx-ngayle.log 2>&1 \
  && tail -1 /tmp/sx-ngayle.log \
  || { cat /tmp/sx-ngayle.log; loi=1; }
# D244: phiếu lương khoán lấy bảo hiểm từ hồ sơ công nhân (Employee.custom_bảo_hiểm) mỗi lần tính; "Nhập tay bảo hiểm"
# giữ số gõ tay (kể cả 0); site thiếu field không nổ / không về 0; patch không ghi đè số gõ tay, không đụng phiếu đã duyệt.
python3 scripts/test-baohiem.py > /tmp/sx-baohiem.log 2>&1 \
  && tail -1 /tmp/sx-baohiem.log \
  || { cat /tmp/sx-baohiem.log; loi=1; }
# D246: chuyên cần theo quy chế 09/TB-HGC — xưởng chạy cả tháng, chỉ nghỉ 1 ngày Chủ nhật (/ ngày như Chủ nhật) vẫn
# 300.000 (cả tháng cao điểm); nghỉ ngày thường, nghỉ Chủ nhật + ½ ngày, xưởng không chạy cả tháng thì không.
python3 scripts/test-chuyencan.py > /tmp/sx-chuyencan.log 2>&1 \
  && tail -1 /tmp/sx-chuyencan.log \
  || { cat /tmp/sx-chuyencan.log; loi=1; }
# D234: thẻ phiếu lương — từng ngày làm được gì, số lượng, đơn giá, thành tiền, cộng ngày. Chromium thật + CSS thật ở
# màn 360px: đúng cột, dòng chưa có giá không đọc như "0 đồng", không phải kéo ngang, đầu cột dính khi cuộn.
node scripts/test-phieuluong.mjs > /tmp/sx-phieuluong.log 2>&1 \
  && tail -1 /tmp/sx-phieuluong.log \
  || { cat /tmp/sx-phieuluong.log; loi=1; }
# D247: xuất bảng đơn giá khoán (Excel + bản in). Xuất nhầm bảng (không phải bảng đang áp dụng / bảng vừa chọn), dòng
# giá tạm in thành "1 đ" hay "0 đ" thay vì "chưa có giá", sót đơn giá giờ, người không phải quản lý tải được bảng giá.
python3 scripts/test-banggia.py > /tmp/sx-banggia.log 2>&1 \
  && tail -1 /tmp/sx-banggia.log \
  || { cat /tmp/sx-banggia.log; loi=1; }
node scripts/test-banggia.mjs > /tmp/sx-banggia-js.log 2>&1 \
  && tail -1 /tmp/sx-banggia-js.log \
  || { cat /tmp/sx-banggia-js.log; loi=1; }

# D111: nút copy sản lượng từng hỏng im lặng (hàm ngoài render gọi biến trong render).
# Bấm đúng nút trong Chromium thật và đọc lại clipboard.
node scripts/test-copy.mjs > /tmp/sx-copy.log 2>&1 \
  && tail -1 /tmp/sx-copy.log \
  || { cat /tmp/sx-copy.log; loi=1; }
# D242: "Copy thay đổi" — chỉ khối của người đổi từ lần copy trước (người bỏ hẳn cũng báo), dòng tổng / suất ăn chỉ khi
# đổi; nhớ lần copy theo máy + người dùng + ngày (14 ngày), bộ nhớ hỏng / bị chặn thì copy đầy đủ vẫn chạy.
node scripts/test-copydoi.mjs > /tmp/sx-copydoi.log 2>&1 \
  && tail -1 /tmp/sx-copydoi.log \
  || { cat /tmp/sx-copydoi.log; loi=1; }

# D203: dòng ★ Công khoán chung (tiền khoán không gắn người) ở màn Ghi hộp + nút "Ghi cho công khoán"
# ở thẻ Sổ nợ vào hộp — bấm thật trong Chromium, đọc lại lời gọi API (số, cách làm, ngày, mã giả).
# D266: ✕ ở Bản ghi hôm nay hỏi lại một bước — thoát ra không lưu gì, xoá đúng dòng đã hỏi (dòng giờ: test-giocong.mjs).
node scripts/test-khoanchung.mjs > /tmp/sx-kc.log 2>&1 \
  && tail -1 /tmp/sx-kc.log \
  || { cat /tmp/sx-kc.log; loi=1; }

# D204: nhãn "⚠ lỗi đồng bộ" trên thanh ngày bấm được (nổi trên ô date trong suốt) → hộp lỗi:
# câu lỗi + cách xử lý + THỬ LẠI / KHAI GIÁ VỐN cho quản lý. CSS thật + bấm thật trong Chromium.
node scripts/test-loidongbo.mjs > /tmp/sx-ldb.log 2>&1 \
  && tail -1 /tmp/sx-ldb.log \
  || { cat /tmp/sx-ldb.log; loi=1; }

# D208: thẻ Sổ nợ BOM / Sổ nợ đơn giá / Nợ vào hộp / Lô cũ chưa có HSD GẬP sẵn — dòng tóm tắt nói việc gấp,
# bấm mới xổ; thao tác trong thẻ vẽ lại vẫn mở. CSS thật + bấm thật trong Chromium.
node scripts/test-gapno.mjs > /tmp/sx-gapno.log 2>&1 \
  && tail -1 /tmp/sx-gapno.log \
  || { cat /tmp/sx-gapno.log; loi=1; }

# D210: đo tốc độ tải (?do=1) — hook máy chủ ghi Server-Timing (thời gian, số câu + thời gian SQL) CHỈ khi được xin,
# không bao giờ ném lỗi, gỡ bộ đếm sau mỗi yêu cầu; bảng đo của portal trong Chromium thật (máy chủ giả).
python3 scripts/test-dotoc.py > /tmp/sx-dotoc.log 2>&1 \
  && tail -1 /tmp/sx-dotoc.log \
  || { cat /tmp/sx-dotoc.log; loi=1; }
node scripts/test-dotoc.mjs > /tmp/sx-dotoc-js.log 2>&1 \
  && tail -1 /tmp/sx-dotoc-js.log \
  || { cat /tmp/sx-dotoc-js.log; loi=1; }

# D205: vá ERPNext trong tiến trình (sx/va_erpnext.py) — chạy ĐÚNG mã update_stock của ERPNext 16.15.1:
# trước vá sập ở POS (mã có lô, không kèm phiếu), sau vá chọn lô như thường; có phiếu thật thì không đụng.
# D223: dòng cần hơn một lô → ERPNext điền lô CUỐI cần tới (đơn 600: lô HSD xa nhất); sau vá là lô HSD gần nhất.
python3 scripts/test-vaerpnext.py > /tmp/sx-va.log 2>&1 \
  && tail -1 /tmp/sx-va.log \
  || { cat /tmp/sx-va.log; loi=1; }

# D207: dọn âm trong lịch sử lô (bench sx.api.lo_am.don) — cộng dồn đúng hai nguồn ERPNext kiểm âm lô, nhập N trước
# điểm âm đầu + xuất N lúc lô hết âm; phiếu giả chặn y như ERPNext (lô hết hạn, kiểm kê ghi sau, âm lịch sử).
python3 scripts/test-loam.py > /tmp/sx-loam.log 2>&1 \
  && tail -1 /tmp/sx-loam.log \
  || { cat /tmp/sx-loam.log; loi=1; }

# D259: huỷ hoá đơn / phiếu giao bị phiếu Stock Reconciliation ghi sau khoá (lệnh bench sx.api.huy_lui mo / khoa) —
# SQL chạy thật trên SQLite, ERPNext giả kiểm đúng các luật của v16 (ghi lùi trước phiếu kiểm kê, lô âm, phiếu rỗng).
python3 scripts/test-huylui.py > /tmp/sx-huylui.log 2>&1 \
  && tail -1 /tmp/sx-huylui.log \
  || { cat /tmp/sx-huylui.log; loi=1; }

# D261: bán thiếu hàng → lô chờ (nhập tạm đúng phần thiếu, sổ không âm), trừ vào lô nhập kho sau, huỷ theo chứng từ /
# phiếu nhập, trừ tay trên thẻ Quản lý — sx/api/lo_cho.py thật trên kho giả (xuất quá lô / huỷ làm lô âm thì lỗi).
# D272: không cho gửi chứng từ có ngày giờ ghi sổ ở tương lai.
python3 scripts/test-gioghiso.py > /tmp/sx-gioghiso.log 2>&1 \
  && tail -1 /tmp/sx-gioghiso.log \
  || { cat /tmp/sx-gioghiso.log; loi=1; }
# D270: phiếu chuyển kho thiếu lô / thiếu hàng — chia lô, phần thiếu theo lô chờ sang kho nhận rồi đổi lại đúng lô khi hàng về.
python3 scripts/test-chuyenkho.py > /tmp/sx-chuyenkho.log 2>&1 \
  && tail -1 /tmp/sx-chuyenkho.log \
  || { cat /tmp/sx-chuyenkho.log; loi=1; }
python3 scripts/test-locho.py > /tmp/sx-locho.log 2>&1 \
  && tail -1 /tmp/sx-locho.log \
  || { cat /tmp/sx-locho.log; loi=1; }

# D221: phiếu POS bán một dòng mà phải gộp nhiều lô mới đủ — ERPNext gắn mỗi dòng MỘT lô rồi báo lô âm lúc thanh toán.
# Chia sang các lô khác thành một gói lô (lô đang gắn trước, HSD gần trước, lô thu hồi / chưa duyệt xuất xưởng sau
# cùng); dòng sau khi chia đúng là dòng ERPNext không dựng gói một lô nữa.
# D222: hoá đơn bán trừ kho / phiếu giao cũng chia — lô người lập chọn luôn trước, ghi lùi ngày, gửi xong báo lại.
# D265: POS không cần lô — phiếu POS gửi không lô, đóng ca mới gán (tồn cũ, hạn gần; thiếu → lô chờ), trả hàng về lô gốc.
python3 scripts/test-poslo.py > /tmp/sx-poslo.log 2>&1 \
  && tail -1 /tmp/sx-poslo.log \
  || { cat /tmp/sx-poslo.log; loi=1; }

# D113: hai QC ghi vào hộp cùng ngày. Trước D113 lần lưu của người này XOÁ dòng của
# người kia (ghi đè cả bảng) mà không ai biết.
# D267: lịch sử sửa ghi hộp — mỗi số đổi một dòng (ai, từ bao nhiêu thành bao nhiêu), mốc copy gửi nhóm, xoá cả bảng vẫn còn
# vết, QC chỉ thấy phần mình, lịch sử lỗi không chặn ghi hộp. Bài .mjs: nút Lịch sử sửa trong Chromium thật.
python3 scripts/test-ghihop.py > /tmp/sx-ghihop.log 2>&1 \
  && tail -1 /tmp/sx-ghihop.log \
  || { cat /tmp/sx-ghihop.log; loi=1; }
node scripts/test-lichsughop.mjs > /tmp/sx-lichsughop.log 2>&1 \
  && tail -1 /tmp/sx-lichsughop.log \
  || { cat /tmp/sx-lichsughop.log; loi=1; }

# D235: công khoán ẩn khỏi bảng ghi hộp (tính lương kiểu khác) — một chỗ lọc cho màn Ghi hộp, mã quét, in thẻ QR;
# lệnh ẩn theo TÊN không ẩn nhầm (trùng tên, thiếu dấu, gõ một đoạn) và báo dữ liệu tháng này của người sắp ẩn.
python3 scripts/test-anghihop.py > /tmp/sx-anghihop.log 2>&1 \
  && tail -1 /tmp/sx-anghihop.log \
  || { cat /tmp/sx-anghihop.log; loi=1; }

# D248: công nhật thêm vào bảng ghi hộp (Đào Quang Thông) — "nhóm công khoán HOẶC được thêm", không làm mất công khoán;
# cùng có ở mã quét / in thẻ QR; ẩn (D235) thắng; phiếu khoán của họ không trừ bảo hiểm lần hai; patch không thêm nhầm.
python3 scripts/test-themghihop.py > /tmp/sx-themghihop.log 2>&1 \
  && tail -1 /tmp/sx-themghihop.log \
  || { cat /tmp/sx-themghihop.log; loi=1; }

# D249: công nhân ghi gộp cả tháng (rang đỗ) — ngày công = số suất ăn ca CHỈ cho người trong bảng, tiền ăn không đổi,
# dòng gộp không nhân hệ số Chủ nhật, chuyên cần không phụ thuộc ngày ghi; patch tính lại phiếu nháp, không chết migrate.
python3 scripts/test-ghigop.py > /tmp/sx-ghigop.log 2>&1 \
  && tail -1 /tmp/sx-ghigop.log \
  || { cat /tmp/sx-ghigop.log; loi=1; }

# D251: tính lại đơn giá trên phiếu lương khoán NHÁP theo bảng đơn giá hiện tại (nút ở app Nhân sự) — xem trước không
# ghi, ghi đúng số đã xem, không đụng phiếu đã duyệt / dòng 0 đồng / dòng người khác, mất giá thì giữ giá đang ghi.
python3 scripts/test-tinhlaigia.py > /tmp/sx-tinhlaigia.log 2>&1 \
  && tail -1 /tmp/sx-tinhlaigia.log \
  || { cat /tmp/sx-tinhlaigia.log; loi=1; }
# D252: lưu lại bảng ghi hộp khi có người phiếu tháng ĐÃ DUYỆT — ngày không đổi thì bỏ qua, có đổi mới dừng
python3 scripts/test-luongduyet.py > /tmp/sx-luongduyet.log 2>&1 \
  && tail -1 /tmp/sx-luongduyet.log \
  || { cat /tmp/sx-luongduyet.log; loi=1; }

# Điện thoại xưởng chuyền tay giữa hai QC; hàng chờ nằm trong trình duyệt chứ không
# trong tài khoản. Gửi nhầm thao tác của người trước dưới tên người sau thì nhật ký
# ghi sai người mà không lỗi nào hiện ra.
node scripts/test-hangcho.mjs > /tmp/sx-hc.log 2>&1 \
  && tail -1 /tmp/sx-hc.log \
  || { cat /tmp/sx-hc.log; loi=1; }

# Hộp nhắc hỏng theo hai hướng và cả hai đều kết thúc ở chỗ không ai đọc nó nữa:
# nhắc thừa thì mắt tự bỏ qua vùng đó, nhắc thiếu thì mất đúng thứ nó sinh ra để bắt.
python3 scripts/test-nhac.py > /tmp/sx-nhac.log 2>&1 \
  && tail -1 /tmp/sx-nhac.log \
  || { cat /tmp/sx-nhac.log; loi=1; }

# "Có sản xuất bột" từng bật lên không dính (chỉ đổi biến trong trình duyệt) và lượt
# đang dở không nhận được phần bột. Cả hai đều im lặng — phần B cứ thế không ai ghi.
python3 scripts/test-qcbot.py > /tmp/sx-qcbot.log 2>&1 \
  && tail -1 /tmp/sx-qcbot.log \
  || { cat /tmp/sx-qcbot.log; loi=1; }

# D100 quyết định MỤC NÀO HIỆN RA trên lượt kiểm: vị có lạc, máy 2/3, nhiệt độ
# hàn. Mục không hiện thì không ai ghi, không in, không sinh sự cố — và sai về
# phía ẩn ở phần lạc là bỏ bước kiểm dị ứng mà hồ sơ trông vẫn đủ.
python3 scripts/test-qcmay.py > /tmp/sx-qcmay.log 2>&1 \
  && tail -1 /tmp/sx-qcmay.log \
  || { cat /tmp/sx-qcmay.log; loi=1; }

# BM.07.03 là một CỔNG. Nới nhầm thì lô dừa sấy không COA đi thẳng vào bánh và
# hồ sơ vẫn ghi "Đạt"; siết nhầm thì thủ kho bỏ trống ô QC cho xong việc, tức là
# cổng tự mở.
python3 scripts/test-tiepnhan.py > /tmp/sx-tn.log 2>&1 \
  && tail -1 /tmp/sx-tn.log \
  || { cat /tmp/sx-tn.log; loi=1; }

# D87 đụng vào luồng ĐANG CHẠY THẬT (tổ Ghi sổ bấm "+ Ghi sự cố" mỗi ca). Hỏng thì
# hoặc sự cố không được ghi trong im lặng, hoặc migrate chạy lại nhân đôi cả sổ.
python3 scripts/test-sucogop.py > /tmp/sx-scg.log 2>&1 \
  && tail -1 /tmp/sx-scg.log \
  || { cat /tmp/sx-scg.log; loi=1; }

# Phân quyền hỏng không hiện ra như một lỗi: nới nhầm thì mọi thứ vẫn chạy, chỉ là
# QC bấm được nút đáng lẽ không được bấm.
python3 scripts/test-quyen.py > /tmp/sx-quyen.log 2>&1 \
  && tail -1 /tmp/sx-quyen.log \
  || { cat /tmp/sx-quyen.log; loi=1; }

# D236: trang chủ app SX trên Desk (workspace "SX" + ô trên màn Apps). Tệp workspace nạp khi migrate KHÔNG qua
# validate — card / shortcut lệch nhãn, DocType mới thiếu link, route lệch mẫu Desk v16 đều hỏng im lặng.
python3 scripts/test-workspace.py > /tmp/sx-workspace.log 2>&1 \
  && tail -1 /tmp/sx-workspace.log \
  || { cat /tmp/sx-workspace.log; loi=1; }

# D114: lô thành phẩm vào kho PHẢI có HSD. Hỏng thì im lặng — duyệt vẫn qua, lô
# vẫn có số, chỉ là không ai biết hộp nào sắp hết hạn cho tới khi khách trả về.
python3 scripts/test-hsd.py > /tmp/sx-hsd.log 2>&1 \
  && tail -1 /tmp/sx-hsd.log \
  || { cat /tmp/sx-hsd.log; loi=1; }

# D115: truy xuất hỏng là hỏng IM LẶNG — cây vẫn đẹp, chỉ thiếu đúng nhánh / đúng
# khách cần gọi lúc thu hồi.
python3 scripts/test-truyxuat.py > /tmp/sx-tx.log 2>&1 \
  && tail -1 /tmp/sx-tx.log \
  || { cat /tmp/sx-tx.log; loi=1; }

# D116: mã chưa có giá vốn — báo hết một lần bằng tiếng Việt TRƯỚC khi sinh phiếu
# kho, khai giá chỉ cho mã đang thiếu.
python3 scripts/test-giavon.py > /tmp/sx-gv.log 2>&1 \
  && tail -1 /tmp/sx-gv.log \
  || { cat /tmp/sx-gv.log; loi=1; }

# D120: chậm kiểu N+1 chỉ lộ ra khi dữ liệu đã nhiều. Đếm truy vấn với dữ liệu nhỏ
# và lớn — phải bằng nhau.
python3 scripts/test-tocdo.py > /tmp/sx-tocdo.log 2>&1 \
  && tail -1 /tmp/sx-tocdo.log \
  || { cat /tmp/sx-tocdo.log; loi=1; }

# D122: vào hộp Tết — một lần lưu ra phiếu nháp + công nhật; không được nửa chừng.
python3 scripts/test-tet.py > /tmp/sx-tet.log 2>&1 \
  && tail -1 /tmp/sx-tet.log \
  || { cat /tmp/sx-tet.log; loi=1; }

# D123: bỏ chốt — kho + lương tự đồng bộ ngầm. Hỏng là hỏng IM LẶNG (kho lệch báo mẻ
# mà không ai bấm gì để thấy), nên kiểm kỹ phần chênh / rút / lỗi từng mã.
python3 scripts/test-dongbo.py > /tmp/sx-dongbo.log 2>&1 \
  && tail -1 /tmp/sx-dongbo.log \
  || { cat /tmp/sx-dongbo.log; loi=1; }

# D127 (W28): hạn dùng theo bộ tự công bố. Cộng ngày thay vì tháng thì HSD lệch bao
# bì vài ngày — truy xuất theo HSD in trên hộp không ra lô nào, và không lỗi nào hiện ra.
python3 scripts/test-congbo.py > /tmp/sx-congbo.log 2>&1 \
  && tail -1 /tmp/sx-congbo.log \
  || { cat /tmp/sx-congbo.log; loi=1; }

# D129 (W01/W02): bộ mục bản 2. Phiếu cũ bị chen mục mới / mất mục cũ, hay dị vật
# trên rây không thành sự cố — đều im lặng.
python3 scripts/test-qcv2.py > /tmp/sx-qcv2.log 2>&1 \
  && tail -1 /tmp/sx-qcv2.log \
  || { cat /tmp/sx-qcv2.log; loi=1; }

# D130 (W04): công đoạn thành danh mục, đổi tên lan sang phiếu cũ. Thiếu một tên đang
# có trên phiếu cũ là phiếu đó không lưu lại được; vòng kiểm sinh sự cố tên cũ là lỗi
# giữa lúc QC hoàn tất lượt.
python3 scripts/test-congdoan.py > /tmp/sx-congdoan.log 2>&1 \
  && tail -1 /tmp/sx-congdoan.log \
  || { cat /tmp/sx-congdoan.log; loi=1; }

# D131 (W05): lô thành phẩm theo HSD. Hai ngày đóng hộp dồn một dòng là nửa số hộp
# mang HSD sai; NSX lấy ngày nhập là "quá trình" khớp nhầm ngày — đều im lặng.
python3 scripts/test-lohsd.py > /tmp/sx-lohsd.log 2>&1 \
  && tail -1 /tmp/sx-lohsd.log \
  || { cat /tmp/sx-lohsd.log; loi=1; }

# D258: nút DỌN LÔ ĐÃ HẾT HÀNG trên thẻ Lô cũ chưa có HSD — xem trước 5 nhóm, hai bước xác nhận, dọn xong thẻ vẽ lại,
# lô tồn cũ đứng ngoài. CSS thật + bấm thật trong Chromium (máy chủ giả theo bộ ô test-lohsd.py khoá).
node scripts/test-donlo.mjs > /tmp/sx-donlo.log 2>&1 \
  && tail -1 /tmp/sx-donlo.log \
  || { cat /tmp/sx-donlo.log; loi=1; }
node scripts/test-huylui.mjs > /tmp/sx-huylui-js.log 2>&1 \
  && tail -1 /tmp/sx-huylui-js.log \
  || { cat /tmp/sx-huylui-js.log; loi=1; }
node scripts/test-locho.mjs > /tmp/sx-locho-js.log 2>&1 \
  && tail -1 /tmp/sx-locho-js.log \
  || { cat /tmp/sx-locho-js.log; loi=1; }
node scripts/test-tonkho.mjs > /tmp/sx-tonkho-js.log 2>&1 \
  && tail -1 /tmp/sx-tonkho-js.log \
  || { cat /tmp/sx-tonkho-js.log; loi=1; }

# D132 (W06): bán trừ kho thành phẩm phải chọn đúng lô. ERPNext tự chọn lô khi bỏ
# trống — hoá đơn vẫn qua, truy xuất xuôi gọi nhầm khách lúc thu hồi.
python3 scripts/test-banlo.py > /tmp/sx-banlo.log 2>&1 \
  && tail -1 /tmp/sx-banlo.log \
  || { cat /tmp/sx-banlo.log; loi=1; }

# D133 (W07): lưu mẫu. Hạn tính sai, mẫu lô đang khiếu nại lọt vào đợt huỷ, QC tự huỷ
# được hay biên bản ghi "đã huỷ" cả mẫu đã lấy ra — đều im lặng tới đúng ngày cần mẫu.
python3 scripts/test-luumau.py > /tmp/sx-luumau.log 2>&1 \
  && tail -1 /tmp/sx-luumau.log \
  || { cat /tmp/sx-luumau.log; loi=1; }

# D134 (W11): phiếu sự cố. Desk tự đóng phiếu, bật cờ diễn tập cho phiếu thật, lô gắn
# không điền HSD — đều là cửa hậu / lỗi im lặng.
python3 scripts/test-sucolo.py > /tmp/sx-sucolo.log 2>&1 \
  && tail -1 /tmp/sx-sucolo.log \
  || { cat /tmp/sx-sucolo.log; loi=1; }

# D135 (W13): sổ khiếu nại trên Issue. Lô tìm nhầm sản phẩm, người tiếp nhận tự đóng,
# dị vật không ra phiếu sự cố — đều không có lỗi nào hiện lên màn hình.
python3 scripts/test-khieunai.py > /tmp/sx-khieunai.log 2>&1 \
  && tail -1 /tmp/sx-khieunai.log \
  || { cat /tmp/sx-khieunai.log; loi=1; }

# D136 (W26): hàng trả về + lô thu hồi. Lô thu hồi lọt qua bundle / qua lô ERPNext tự
# chọn / qua Stock Entry, hay hàng trả về lẫn vào kho bán — đều im lặng.
python3 scripts/test-thuhoi.py > /tmp/sx-thuhoi.log 2>&1 \
  && tail -1 /tmp/sx-thuhoi.log \
  || { cat /tmp/sx-thuhoi.log; loi=1; }

# D137 (W08): kiểm tra xuất xưởng BM.08.04. Người kiểm tự duyệt, lô chưa duyệt vẫn nhập
# kho / bán được, hay chặn nhầm cả kho tồn cũ — đều là cổng cuối mở toang hoặc đóng sập.
python3 scripts/test-xuatxuong.py > /tmp/sx-xuatxuong.log 2>&1 \
  && tail -1 /tmp/sx-xuatxuong.log \
  || { cat /tmp/sx-xuatxuong.log; loi=1; }

# D138 (W09, W10): NCC được duyệt + tiếp nhận trên phiếu nhập mua. Tự duyệt NCC, chặn
# nhầm mua hàng, lô nhập khẩu không COA "Đạt", lô cách ly nhập chung kho — đều im lặng.
python3 scripts/test-ncc.py > /tmp/sx-ncc.log 2>&1 \
  && tail -1 /tmp/sx-ncc.log \
  || { cat /tmp/sx-ncc.log; loi=1; }

# D139 (W14): kiểm xe BM.09.01. Bán bằng xe không đạt, mục hỏng mà kết luận Đạt, xe nhận
# hàng bẩn mà lô vẫn vào kho dùng — đều im lặng. D165 (W34): năm mục có phiên bản (chuyến cũ giữ bốn mục),
# tuần không chuyến nào QC kiểm, ký bù chuyến cũ, tháng Trưởng Ban ISO chưa xem.
python3 scripts/test-kiemxe.py > /tmp/sx-kiemxe.log 2>&1 \
  && tail -1 /tmp/sx-kiemxe.log \
  || { cat /tmp/sx-kiemxe.log; loi=1; }
node scripts/test-kiemxe.mjs > /tmp/sx-kiemxe-js.log 2>&1 \
  && tail -1 /tmp/sx-kiemxe-js.log \
  || { cat /tmp/sx-kiemxe-js.log; loi=1; }

# D140 (W15): động vật gây hại theo trạm. Khu dấu hiệu hai tuần liền không ai nhắc, chuỗi
# giữa tháng rơi khỏi BM.PRP.01, mã quét ở máy lệch mã ở server — đều im lặng.
python3 scripts/test-dongvat.py > /tmp/sx-dongvat.log 2>&1 \
  && tail -1 /tmp/sx-dongvat.log \
  || { cat /tmp/sx-dongvat.log; loi=1; }

# D186: QR của tem trạm / thẻ quét / thẻ đăng nhập vẽ bằng màu nền thì trình duyệt mặc định
# không in — màn hình thấy QR, giấy trắng trơn. QR phải là hình SVG, khớp đúng từng ô.
node scripts/test-inthe.mjs > /tmp/sx-inthe.log 2>&1 \
  && tail -1 /tmp/sx-inthe.log \
  || { cat /tmp/sx-inthe.log; loi=1; }

# D141 (W20, W12): nhật ký cát rang + xem xét tháng theo ngày sản xuất. Số ngày cát không
# tính lại khi ghi bù / xoá, đổi nguồn không nhắc kim loại nặng, tỷ lệ lượt chia cho ngày
# lịch — đều im lặng.
python3 scripts/test-cat.py > /tmp/sx-cat.log 2>&1 \
  && tail -1 /tmp/sx-cat.log \
  || { cat /tmp/sx-cat.log; loi=1; }
# D164 (W32): màn nhật ký cát mỗi việc một dòng — ô theo việc, đổi nguồn báo trước khi lưu, dòng sổ cũ chỉ xem.
node scripts/test-cat.mjs > /tmp/sx-cat-js.log 2>&1 \
  && tail -1 /tmp/sx-cat-js.log \
  || { cat /tmp/sx-cat-js.log; loi=1; }

# D142 (W16): số đo theo máy rang M1–M3 / máy gói bột. Số của máy đã tắt lọt vào thống kê,
# nhãn Desk lệch nhãn màn hình, field đọc không có trên phiếu — đều im lặng.
python3 scripts/test-somay.py > /tmp/sx-somay.log 2>&1 \
  && tail -1 /tmp/sx-somay.log \
  || { cat /tmp/sx-somay.log; loi=1; }

# D143 (W17): thiết bị đo BM.06. Hạn tính sai, cân bị kiểm nội bộ kéo dài hạn kiểm định, hỏng
# mà vẫn Đạt, quá hạn không ngừng dùng / không phiếu sự cố, phiếu sự cố lặp mỗi ngày — đều im lặng.
python3 scripts/test-thietbi.py > /tmp/sx-thietbi.log 2>&1 \
  && tail -1 /tmp/sx-thietbi.log \
  || { cat /tmp/sx-thietbi.log; loi=1; }

# D144 (W18): kế hoạch kiểm nghiệm KH.KN.01. Hạn 1 lần / năm tính sai, sản phẩm chưa gửi không có
# hạn, Không đạt không thành sự cố, mẫu cát không chép sang nhật ký / sự cố trùng — đều im lặng.
# D166 (W35): nước, nguyên liệu, bao bì, thẩm tra vải ủ là việc kiểm nghiệm định kỳ — gửi mẫu không dời hạn,
# xoá phiếu mà việc vẫn "đã làm", việc chưa đặt hạn im lặng.
python3 scripts/test-kiemnghiem.py > /tmp/sx-kiemnghiem.log 2>&1 \
  && tail -1 /tmp/sx-kiemnghiem.log \
  || { cat /tmp/sx-kiemnghiem.log; loi=1; }
node scripts/test-kiemnghiem.mjs > /tmp/sx-kiemnghiem-js.log 2>&1 \
  && tail -1 /tmp/sx-kiemnghiem-js.log \
  || { cat /tmp/sx-kiemnghiem-js.log; loi=1; }

# D145 (W19): phiếu rework BM.15.01. Quá 10% mẻ, hàng có lạc vào sản phẩm không lạc, đóng sự cố
# quyết định rework mà chưa có phiếu — đều im lặng.
python3 scripts/test-rework.py > /tmp/sx-rework.log 2>&1 \
  && tail -1 /tmp/sx-rework.log \
  || { cat /tmp/sx-rework.log; loi=1; }

# D146 (W21): lịch việc định kỳ. Hạn trôi theo ngày làm, việc một lần nhắc mãi, thiếu hai việc
# tài liệu nêu — đều im lặng.
python3 scripts/test-lichviec.py > /tmp/sx-lichviec.log 2>&1 \
  && tail -1 /tmp/sx-lichviec.log \
  || { cat /tmp/sx-lichviec.log; loi=1; }

# D147 (W23): nhập lại bản giấy, lượt Bổ sung. Lượt nhập lại không giờ kiểm thật, mất điện lần hai
# không mở được lượt, lượt bổ sung đếm thay lượt chính / không lý do — đều im lặng.
python3 scripts/test-bosung.py > /tmp/sx-bosung.log 2>&1 \
  && tail -1 /tmp/sx-bosung.log \
  || { cat /tmp/sx-bosung.log; loi=1; }

# D148 (W22): tổng quan ATTP. Đèn lệch hộp nhắc, mục nhắc mới quên gắn mảng, lô thu hồi / khiếu nại
# quá hạn không đỏ, một mảng lỗi làm trống cả màn — đều im lặng.
python3 scripts/test-attp.py > /tmp/sx-attp.log 2>&1 \
  && tail -1 /tmp/sx-attp.log \
  || { cat /tmp/sx-attp.log; loi=1; }

# D149 (W27): hồ sơ cho đoàn đánh giá. Văn bản hết hạn / thiếu scan không cờ, CV 10 đã bị thay vẫn
# "đang dùng", TCCS không có văn bản ban hành, một tờ in lỗi làm hỏng cả gói zip — đều im lặng.
python3 scripts/test-hoso.py > /tmp/sx-hoso.log 2>&1 \
  && tail -1 /tmp/sx-hoso.log \
  || { cat /tmp/sx-hoso.log; loi=1; }

# D150 (W24): phiếu hành động khắc phục BM.01.07. Người làm tự đóng / tự ghi có hiệu lực, phiếu rỗng
# báo đã thực hiện, một sự cố hai phiếu, phiếu quá hạn không lên nhắc — đều im lặng.
python3 scripts/test-khacphuc.py > /tmp/sx-khacphuc.log 2>&1 \
  && tail -1 /tmp/sx-khacphuc.log \
  || { cat /tmp/sx-khacphuc.log; loi=1; }

# D151 (W25): báo cáo tháng, chỉ tiêu ATTP. Lũy kế tỷ lệ lấy trung bình, tháng không việc thành "—",
# lượt bổ sung / diễn tập lọt vào số liệu, so sánh chỉ tiêu ngược, một hồ sơ lỗi hỏng cả báo cáo — đều im lặng.
python3 scripts/test-baocao.py > /tmp/sx-baocao.log 2>&1 \
  && tail -1 /tmp/sx-baocao.log \
  || { cat /tmp/sx-baocao.log; loi=1; }

# D154: kiểm kê kho thành phẩm theo HSD. Chốt sinh chứng từ kho THẬT: lô cũ không về 0, số sau chốt khác
# số đếm, Repack trộn giá vốn nhiều mã, lô thu hồi bị chuyển (lách khoá xuất), chốt khi đã có chứng từ sau
# lúc đếm, hàng mới chưa duyệt BM.08.04 thành "tồn cũ", huỷ không trả tồn — đều im lặng.
python3 scripts/test-kiemke.py > /tmp/sx-kiemke.log 2>&1 \
  && tail -1 /tmp/sx-kiemke.log \
  || { cat /tmp/sx-kiemke.log; loi=1; }

# D194: tồn theo (mã, lô) của kiểm kê chạy THẬT trên SQLite — Stock Reconciliation ghi actual_qty = 0, cộng actual_qty
# là sai số (tồn 6.265 hiện −6.331). Test giả ở trên thay _so_lo bằng số dựng sẵn nên không bắt được lỗi SQL.
python3 scripts/test-tonlo-sql.py > /tmp/sx-tonlo.log 2>&1 \
  && tail -1 /tmp/sx-tonlo.log \
  || { cat /tmp/sx-tonlo.log; loi=1; }

# D158 (W30): BM.08.01 bản 3 — ba nam châm NC-01, NC-02 M1 / M2, mục 5 theo HD.08.02. Phiếu cũ chen dòng mới,
# sự cố không ghi nam châm nào, NC-02 bắt ghi khi máy nghiền không chạy — đều im lặng.
python3 scripts/test-namcham.py > /tmp/sx-namcham.log 2>&1 \
  && tail -1 /tmp/sx-namcham.log \
  || { cat /tmp/sx-namcham.log; loi=1; }

# D159 (W31): màn BM.08.04 lần BH 01 — 5 ô mẫu × 6 chỉ tiêu trên điện thoại. Chạm ô không đổi, mẫu K mà dòng
# vẫn Đạt, số cân không lên payload, số phiếu sự cố gửi kèm Cho xuất xưởng, phiếu cũ mở bằng form mới — im lặng.
node scripts/test-xuatxuong.mjs > /tmp/sx-xuatxuong-js.log 2>&1 \
  && tail -1 /tmp/sx-xuatxuong-js.log \
  || { cat /tmp/sx-xuatxuong-js.log; loi=1; }

# D160 (W33): QC kiểm tiếp nhận trên điện thoại. Ghi đè số lượng / kho, bỏ qua luật ép Cách ly khi lưu từ app,
# QC sửa phiếu đã duyệt, người ngoài QC ghi được — đều là cổng nguyên liệu mở mà không ai thấy.
python3 scripts/test-tiepnhanqc.py > /tmp/sx-tiepnhanqc.log 2>&1 \
  && tail -1 /tmp/sx-tiepnhanqc.log \
  || { cat /tmp/sx-tiepnhanqc.log; loi=1; }
node scripts/test-tiepnhanqc.mjs > /tmp/sx-tiepnhanqc-js.log 2>&1 \
  && tail -1 /tmp/sx-tiepnhanqc-js.log \
  || { cat /tmp/sx-tiepnhanqc-js.log; loi=1; }

# D161 (W37): rang đỗ 240–280 °C. Ngưỡng lệch giữa mã / cài đặt / màn QC, patch đè số site tự chỉnh, nhóm
# đỗ / lạc còn trong luật aflatoxin (mọi lô đỗ tự Cách ly) — đều lặng lẽ.
python3 scripts/test-rangdo.py > /tmp/sx-rangdo.log 2>&1 \
  && tail -1 /tmp/sx-rangdo.log \
  || { cat /tmp/sx-rangdo.log; loi=1; }

# D163 (W29): sổ giặt vải ủ BM.08.05. QC ký được lần đun chưa đủ 10 phút, loại vải tay ở danh mục (mất dòng sổ),
# xoá dòng loại mà vải vẫn Đã loại, nhắc giặt khi chưa khai vải nào — đều lặng lẽ.
python3 scripts/test-vaiu.py > /tmp/sx-vaiu.log 2>&1 \
  && tail -1 /tmp/sx-vaiu.log \
  || { cat /tmp/sx-vaiu.log; loi=1; }
node scripts/test-vaiu.mjs > /tmp/sx-vaiu-js.log 2>&1 \
  && tail -1 /tmp/sx-vaiu-js.log \
  || { cat /tmp/sx-vaiu-js.log; loi=1; }

# D171 (W42): thư viện tài liệu. Ban hành không đẩy bản cũ vào lịch sử, bản Hiện hành sửa tay được, người đề nghị
# tự duyệt, "Đã đọc, hiểu" bấm được khi chưa mở tệp, người ngoài nơi nhận tải được tệp riêng tư, nạp bộ hai lần
# ra hai bộ — đều lặng lẽ.
python3 scripts/test-tailieu.py > /tmp/sx-tailieu.log 2>&1 \
  && tail -1 /tmp/sx-tailieu.log \
  || { cat /tmp/sx-tailieu.log; loi=1; }
node scripts/test-tailieu.mjs > /tmp/sx-tailieu-js.log 2>&1 \
  && tail -1 /tmp/sx-tailieu-js.log \
  || { cat /tmp/sx-tailieu-js.log; loi=1; }

# D172 (W43): khung Sổ ghi theo dòng. Dòng đã xác nhận sửa được, người ghi tự xác nhận, ô lạ / sai kiểu lọt vào sổ,
# Bảo vệ đọc được sổ bảo dưỡng, sửa máy rang mà không nhắc hiệu chuẩn lại đồng hồ nhiệt — đều lặng lẽ.
python3 scripts/test-so.py > /tmp/sx-so.log 2>&1 \
  && tail -1 /tmp/sx-so.log \
  || { cat /tmp/sx-so.log; loi=1; }
node scripts/test-so.mjs > /tmp/sx-so-js.log 2>&1 \
  && tail -1 /tmp/sx-so-js.log \
  || { cat /tmp/sx-so-js.log; loi=1; }

# D173 (W44): đánh giá nhà cung cấp BM.07.01. Biên 20 / 29 / 30, điểm chất lượng < 5, thiếu hồ sơ phần A tính sai là
# NCC không đủ điều kiện vẫn vào BM.07.02; người chấm tự duyệt, tích Đã duyệt không có phiếu Chấp nhận (C26).
python3 scripts/test-danhgiancc.py > /tmp/sx-danhgiancc.log 2>&1 \
  && tail -1 /tmp/sx-danhgiancc.log \
  || { cat /tmp/sx-danhgiancc.log; loi=1; }
node scripts/test-danhgiancc.mjs > /tmp/sx-danhgiancc-js.log 2>&1 \
  && tail -1 /tmp/sx-danhgiancc-js.log \
  || { cat /tmp/sx-danhgiancc-js.log; loi=1; }

# D174 (W45): khung Biên bản. Ký sai thứ tự, một người ký hai ô, khóa khi chưa có bản ký tay, sửa sau khi ký đủ, bản
# chụp số liệu đổi theo dữ liệu nguồn, chuyên gia tự đánh giá bộ phận mình — đều làm biên bản mất giá trị.
python3 scripts/test-bienban.py > /tmp/sx-bienban.log 2>&1 \
  && tail -1 /tmp/sx-bienban.log \
  || { cat /tmp/sx-bienban.log; loi=1; }
node scripts/test-bienban.mjs > /tmp/sx-bienban-js.log 2>&1 \
  && tail -1 /tmp/sx-bienban-js.log \
  || { cat /tmp/sx-bienban-js.log; loi=1; }

# D176: màn ISO riêng + xuất báo cáo cho đoàn. Tệp Excel phải là đúng tờ in (ô gộp, số, chữ "=…" không thành công
# thức), PDF đúng khổ từng tờ, bìa đúng số trang; một biểu mẫu in lỗi không làm hỏng cả tệp; người có màn ISO mở
# đường cũ #/qc/attp… phải sang #/iso, màn QC của họ chỉ còn tab nhập liệu.
python3 scripts/test-xuatbc.py > /tmp/sx-xuatbc.log 2>&1 \
  && tail -1 /tmp/sx-xuatbc.log \
  || { cat /tmp/sx-xuatbc.log; loi=1; }
node scripts/test-iso.mjs > /tmp/sx-iso-js.log 2>&1 \
  && tail -1 /tmp/sx-iso-js.log \
  || { cat /tmp/sx-iso-js.log; loi=1; }

# D177: dữ liệu QC mẫu cho site thử. Lọt lên site thật = hồ sơ ISO giả cạnh hồ sơ thật; ghi xen ngày đã có, giờ lượt là
# giờ chạy lệnh, số ngoài ngưỡng tự đẻ sự cố, xoá sót dòng con / xoá nhầm bản ghi thật — đều làm bẩn số liệu.
python3 scripts/test-dulieumau.py > /tmp/sx-dulieumau.log 2>&1 \
  && tail -1 /tmp/sx-dulieumau.log \
  || { cat /tmp/sx-dulieumau.log; loi=1; }

# D254: portal /qlsx — màn CHỈ ĐỌC của quản lý sản xuất (ghi hộp, nhập kho, phiếu lương khoán / công nhật). Bảng / phiếu
# đã huỷ lọt vào tổng, phiếu nháp bị đếm là "đã vào kho", lương văn phòng lộ ra (ở danh sách hoặc gõ thẳng tên phiếu),
# người không phải quản lý gọi được API, site không có app ns thì nổ. Bài .mjs chạy Chromium thật trên API Python thật:
# lệch shape method ↔ màn, nút Nạp dữ liệu (lỗi giữ màn, phản hồi cũ về muộn), 360px không kéo ngang, shell cũ.
python3 scripts/test-qlsx.py > /tmp/sx-qlsx.log 2>&1 \
  && tail -1 /tmp/sx-qlsx.log \
  || { cat /tmp/sx-qlsx.log; loi=1; }
node scripts/test-qlsx.mjs > /tmp/sx-qlsx-js.log 2>&1 \
  && tail -1 /tmp/sx-qlsx-js.log \
  || { cat /tmp/sx-qlsx-js.log; loi=1; }

exit $loi
