# sx — Portal Sản Xuất RVHG (v3)

Custom app Frappe/ERPNext v16: số hoá + **truy xuất nguồn gốc** sản xuất RVHG — 2 nhánh
**bánh đậu xanh** (8 loại ruột) và **bột đậu** (8 công thức). Pipeline lệch ngày, BOM 3 tầng,
**công nhân 0 chạm** — 2 QC nhập toàn bộ số liệu. Truy xuất mức **ngày × loại**, FIFO tự động
toàn tuyến (không ai chọn lô).

- **Bản thiết kế giao diện**: [`docs/design/`](docs/design/) — file gốc + đã áp tới đâu
- Spec đầy đủ: [`docs/CODER-PACK.md`](docs/CODER-PACK.md) (v3 — thay thế hoàn toàn v1/v2)
- Site đích: `a.rongvanghoanggia.com`
- Phương pháp: nextcode + skills `frappe-app-build-profile` / `nextcode-build` /
  `frappe-portal-spa` / `frappe-app-shipping-gotchas`

## Kiến trúc nhanh

```
QC#1 (chiều D-1) : SX Xuat Dau  → sinh lô rang R (nhập thẳng kg, D6)
D → D+1          : rang → nghiền                              (0 thao tác — D18)
QC#1 (cuối ngày) : báo mẻ (child SX Bao Me: nấu đường hoán + trộn bột bánh/bột đậu) + báo cán
QC#2             : SX Bang Vao Hop (lương khoán: người × loại công việc) + CHỐT NGÀY
Chốt ngày        : chot_ngay → T1 TỰ NHẬP BỘT lô R rang hôm trước (Manufacture: trừ đỗ
                              FIFO Kho NVL → bột Kho BTP, batch = lô R). Đỗ CHỈ trừ ở đây (D7)
                            → T2 (topo-sort: đường hoán → bột bánh/bột đậu, WO+SE,
                              bột nền FIFO lô R cũ nhất)
                            → T3 (WO+SE TP cho dòng CÓ SKU, bột bánh/bột đậu FIFO)
                            → SalaryProduct (mọi dòng, kể cả chưa gắn SKU)
Truy xuất            : TP → bột bánh/bột đậu → lô R → lô đậu NCC (+ đường hoán → lô đường NCC)
```

9 role, 5 view (`ghiso` / `vaohop` / `nhapkho` / `qc` / `quanly`) — mỗi view lắp từ CARD theo
`sx/config/roles.py`. Portal `/sx` card-based. Numpad phím
to, mã lô hiển thị **cực to** để ghi thẻ tay (D13), chốt ngày modal 2 bước.

## ⚠️ Tính độc lập (spec §2.1 — rủi ro đã cân nhắc, chủ đầu tư chấp nhận)

Người nhập số liệu sản xuất là **QC** — vai trò kép. Hai điều kiện giảm thiểu bắt buộc:
1. **2 QC tách vai:** `ghiso@rvhg` (ghi số) ≠ `vaohop@rvhg` (vào hộp + chốt ngày). Không tài
   khoản chung. Mọi DocType `SX *` bật `track_changes` (bằng chứng ai nhập gì).
2. **Người thẩm tra hồ sơ bên app `iso` (làm sau) KHÔNG được là người đã nhập số bên `sx`.**

Lộ trình dài hạn: chuyển dần từng card về đúng tổ sản xuất — chỉ cần sửa `sx/config/roles.py`
(ROLE_VIEWS / VIEW_CARDS / CARD_ROLES), KHÔNG sửa UI, KHÔNG sửa từng method API.

## Cài vào SITE MỚI — thứ tự đầy đủ

Bỏ sót một bước ở đây thì triệu chứng hiện ra ở tận bước sau và trông không liên quan
gì tới nguyên nhân, nên làm đúng thứ tự.

```bash
# 0. ERPNext phải có trước (required_apps = frappe + erpnext)
cd ~/frappe-bench
bench get-app https://github.com/mrhuychien/sx
bench --site $SITE install-app sx
bench build --app sx
```

**1. Dữ liệu nền — dựng TRƯỚC khi seed** (trên Desk):

| Cần có | Ghi chú |
|---|---|
| Company | |
| 4 Warehouse | NVL · BTP · TP · Xưởng |
| `SX Settings` | Công ty + 4 kho + `Tên miền cho email tài khoản` (bỏ trống = `sx.local`, **đừng dùng tên miền thật đang nhận thư**) |

Thiếu `SX Settings` thì seed dừng và nói thiếu ô nào — nó không đoán.

**2. Seed định mức** (Item + BOM tầng 1/2) — xem mục dưới.

**3. Module QC (BM.08.01 / BM.08.02)** — mở `SX QC Setting` trên Desk:

- **`Nhóm hàng bắt buộc có COA vi sinh`** — khai bằng Item Group thật trên site (dừa sấy /
  sữa bột / phụ liệu bột). **Bỏ trống thì luật COA KHÔNG chạy**, cố ý: đoán vài tên nhóm
  thì hoặc chặn nhầm hàng tốt, hoặc cho qua đúng thứ cần chặn.
- Ngưỡng có sẵn mặc định an toàn (rang ≥ 255 °C, trần vận hành 270, vòng quay 6,2–7,0,
  thùng bột quá hạn 0, ghi muộn 45 phút, sự cố quá hạn 7 ngày). Kiểm lại cho khớp nhà máy.
- **Một ngày ba lượt** (D95, không chia ca): hạn chót *Đầu sáng* 08:30 · *Trưa* 14:00 ·
  *Cuối chiều* 20:00. Khung của mỗi lượt bắt đầu từ hạn chót lượt trước, nên làm Trưa lúc
  07:00 cũng bị gắn cờ — đó là ghi sớm cho xong, không phải kiểm trưa.
- **Ngưỡng rang lạc để TRỐNG** cho tới khi thẩm định xong. Trống thì hệ thống chỉ ghi số,
  không tự sinh sự cố — bịa ngưỡng ra để "có cho đủ" là sinh báo động giả mỗi ngày rồi
  không ai đọc sổ sự cố nữa.

**4. Gán role.** 9 role ship sẵn qua fixtures; gán cho đúng người:

`SX Ghi So` · `SX Vao Hop` · `SX Thu Kho` · `SX Quan Ly` ·
`SX QC` · `SX QC Packing` · `ISO Manager` · `Production Manager` · `Warehouse`

Frappe cộng dồn role nên ai kiêm nhiều vai thì gán nhiều role — không chỗ nào trong code
giả định "mỗi người đúng một role". Tài khoản cho người ở xưởng tạo bằng **số điện thoại**
qua `Quản lý → Tài khoản portal` (xem mục dưới), không tạo tay trên Desk.

**5. Còn phải làm tay** — không có thì màn tương ứng trống hoặc chốt ngày bị chặn:

- **BOM tầng 3 + Item TP + bao bì** → chặn chốt ngày nhánh thành phẩm
- **Activity Type + `SX Bang Don Gia`** → không có thì bảng vào hộp trống
- Manufacturing Settings: Backflush = BOM, Overproduction 5%, **giữ tắt** *Validate
  Components Quantities Per BOM*
- Nhập mua NVL (Purchase Receipt / hoá đơn mua có trừ kho): duyệt phiếu thì app tự tạo lô mã
  `{viết tắt NCC}-{prefix mã hàng}-{DDMMYY ngày nhập}` (D227); QC ghi **Lô NCC** (số trên bao bì) + NSX / HSD để
  truy ngược về NCC (điều kiện FIFO truy xuất)
- Tồn đầu — chạy thử thì dùng `seed_ton_dau` ở mục dưới

**6. Kiểm lại:** mở `/sx` bằng một tài khoản đã gán role, thấy đúng số tab của vai đó.

## Deploy (sau mỗi lần pull code mới)

```bash
cd ~/frappe-bench/apps/sx && git pull && cd ~/frappe-bench
bench --site site1.local migrate      # CHỈ khi bản mới đổi DocType / patch / fixtures
bench restart                         # nạp lại Python — chỉ web + worker, KHÔNG đụng Redis
```

- **Không cần `bench build`.** App không đóng gói JS: `/assets/sx` là liên kết thẳng tới
  `sx/public`, sửa file là có ngay. `bench build` chỉ cần **một lần** lúc cài site mới.
- **Đừng dùng `sudo supervisorctl restart all`**: lệnh đó khởi động lại cả Redis cache — nơi
  giữ phiên đăng nhập đang chạy. `bench restart` thì không đụng Redis.
- Màn `/sx` tự báo khi máy đang chạy bản cũ (số build trên góc) — kéo xuống để tải lại.

**Vì sao trước đây mỗi lần deploy là người dùng bị đăng xuất (D105).** Role của app nằm
trong fixtures; Frappe nạp fixtures ở MỌI lần `migrate` bằng cách xoá rồi tạo lại từng
role. Tạo lại role là Frappe tính lại kiểu tài khoản (System / Website User) của mọi người
giữ role đó, và ai bị đổi kiểu là bị xoá hết phiên (`frappe/core/doctype/user/user.py`).
Từ D105 role không còn là fixture: `sx.setup.dam_bao_role` chạy sau install / migrate và
chỉ **tạo role còn thiếu**, không đụng role đã có — nên chỉnh Desk access cho một role
trên site cũng được giữ nguyên qua các lần deploy.

Muốn biết chắc ai bị đăng xuất và vì sao — Frappe ghi lý do vào Activity Log:

```bash
bench --site site1.local mariadb -e "select creation, subject from \`tabActivity Log\`
  where operation='Logout' order by creation desc limit 20;"
```

## Seed định mức (Item + BOM tầng 1/2) — ship sẵn trong app

Định mức đi kèm app (`sx/seed/rvhg_v6.json`, sinh tự động từ
`docs/RVHG_dinh_muc_BOM_v6.xlsx` — **16/16 câu hỏi đã chốt**). Sau khi có Company +
3 Warehouse + `SX Settings`:

```bash
bench --site $SITE execute sx.seed.seed_all                            # xem trước (mặc định)
bench --site $SITE execute sx.seed.seed_all --kwargs "{'dry_run': 0}"  # ghi thật
```

Tạo **49 Item** (14 đã có trên site → chỉ bù custom field; 35 tạo mới) + **21 BOM tầng 1/2**
(đúng thứ tự phụ thuộc: bột nền + đường hoán → bột bánh/bột đậu), submit +
active/default, điền `custom_co_me_chuan_kg` cho 19 loại được báo mẻ (BOM **đã có sẵn** mà thiếu
cỡ mẻ thì seed **bù + ghi cảnh báo**; nếu đã có số khác workbook thì giữ số trên site và cảnh
báo). **Idempotent** — chạy lại an toàn, không ghi đè số đã sửa tay. Seed **chặn ngay** nếu
Custom Field của app chưa sync (`bench migrate` trước), và **cảnh báo** khi item có sẵn đang tắt
`has_batch_no` / lệch `is_stock_item` / lệch ĐVT. BOM **không** ship qua `fixtures/` (import theo alphabet +
full validate + submittable → dễ chết `install-app`).

Tên item lấy theo tên **thật trên ERPNext** (cột A workbook), đã áp các quyết định đã chốt:
Sữa dừa = Bột sữa dừa, Đường kính VN = **Đường nghệ an**, Đường TQ = **Đường Gluco China**,
hương liệu quy **1 lít = 1 kg** (ĐVT Kg).

## Ai làm được gì

| | Ghi sổ | Ghi hộp | Nhập kho | QC | Quản lý |
|---|---|---|---|---|---|
| **SX Ghi So** | ✓ xuất đậu, báo mẻ, báo cán, sự cố | | | | |
| **SX Vao Hop** (QC vào hộp) | | ✓ chấm hộp, ăn ca | ✓ **lập + sửa phiếu NHÁP** | | |
| **SX Thu Kho** | | | ✓ đếm lại, **DUYỆT**, huỷ phiếu đã duyệt | | |
| **SX QC** (QC chế biến) | | | | ✓ đi lượt, **chốt lượt**, ghi xử lý sự cố | |
| **SX QC Packing** (QC đóng gói) | | | | ✓ ghi mục đóng gói — **không chốt lượt** | |
| **Production Manager** | | | | ✓ đọc, ghi xử lý sự cố | |
| **ISO Manager** | | | | ✓ **đóng sự cố**, ký đã xem xét, dashboard | |
| **Warehouse** | | | | ✓ kiểm nguyên liệu đầu vào trên Purchase Invoice | |
| **SX Quan Ly** | ✓ | ✓ | ✓ | ✓ | ✓ chốt ngày, dashboard, truy xuất, tài khoản |

Thêm hai tab cho mọi vai: **📚 Tài liệu** (W42 — thấy tài liệu phân phối cho mình) và **📒 Sổ** (W43 — chỉ hiện khi
được giao ít nhất một sổ; quyền ghi / xác nhận / xem theo từng sổ). Vai mới C24 `SX Co Dien`, `SX Hanh Chinh`,
`SX Bao Ve` chỉ có hai tab này — xem mục D171, D172. Mua hàng (`Purchase User`) có tab Sổ để lập phiếu đánh giá nhà
cung cấp BM.07.01 (D173). Biên bản (D174): ai có ô ký thấy "Chờ tôi ký" ở đầu màn Tài liệu và tab Biên bản ở đó.

**Quản lý sản xuất có màn riêng `/qlsx`** (D254) — chỉ đọc: ghi hộp, nhập kho, phiếu lương khoán / nhật. Vào được:
`Production Manager`, `SX Quan Ly`, `System Manager`, và **thủ kho** (D255 — vai `SX Thu Kho`, vai site "Thủ kho", hoặc hồ sơ
vai trò "Thủ kho").

**QC chế biến ≠ QC vào hộp** — hai người, hai việc, hai role. Ai làm cả hai thì gán cả hai.

**Ghi được ≠ chốt được**: QC đóng gói ghi mục 11–13 trên bản nháp của người khác, nhưng
người chốt lượt phải là người đã đi hết lượt đó.

**Người ghi không tự duyệt**: QC không duyệt phiếu nhập kho mình lập; QC không đóng được
phiếu sự cố. Cả giá trị của mấy bước đó nằm ở chỗ người duyệt khác người lập.

**Báo sự cố là việc của tổ Ghi sổ**, không nằm trên màn của QC — màn Ghi hộp chỉ còn
đúng việc chấm hộp.

**QC không tự duyệt được phiếu mình lập** — cả giá trị của bước kiểm đếm nằm ở chỗ
người duyệt khác người lập. QC **xoá được phiếu nháp của chính mình** (chưa có gì vào
kho); huỷ phiếu **đã duyệt** là thu hồi chứng từ kho nên chỉ thủ kho/quản lý.

Ma trận này có bài kiểm riêng: `scripts/test-quyen.py`, `verify.sh` gọi sẵn. Nó cũng
chốt rằng **mọi method whitelist đều có guard** — thêm một method quên `guard_card`
là mở một cửa hậu im lặng.

## Menu tài khoản (nút chữ viết tắt trên header)

Cạnh nút chọn mùa có nút tài khoản — chữ viết tắt tên người đang đăng nhập. Điện thoại
xưởng hay chuyền tay giữa hai QC, nên **ai đang cầm máy phải nhìn thấy được ở mọi màn**.
Bấm vào: tên, số điện thoại, vai trò; *Đổi mật khẩu*; *Mở Desk* (chỉ người có quyền
Desk); *Đăng xuất*.

**Đăng xuất khi còn thao tác chưa gửi** (mất mạng lúc ghi) thì không đăng xuất trơn:
chọn *gửi ngay rồi đăng xuất*, hoặc *bỏ các thao tác đó* qua hai bước xác nhận. Lý do:
hàng chờ ngoại tuyến nằm trong trình duyệt chứ không nằm trong tài khoản. Từ D96 mỗi thao
tác xếp hàng ghi tên người xếp, và app **không bao giờ gửi thao tác của người này dưới tên
người khác** — người sau đăng nhập vào cùng máy sẽ thấy nó bị giữ lại, chờ đúng chủ đăng
nhập lại để gửi. Đăng xuất cũng xoá bản số liệu lưu trên máy của người vừa ra.

## Tài khoản cho QC (`Quản lý → Tài khoản portal`)

Xưởng không có email, nên tài khoản định danh bằng **số điện thoại** — số đó vừa là
tên đăng nhập, vừa là thứ họ vốn đã nhớ.

**Từ D257** (xem mục D257 phía dưới để biết đủ): chọn người từ danh sách nhân viên (hoặc nhập số) → app tự đặt mật
khẩu và cấp **link / mã QR đăng nhập** → gửi link qua Zalo hoặc **IN THẺ**. Bấm link / quét QR là vào thẳng portal.

- **Tài khoản chỉ có vai ở xưởng: link dùng được NHIỀU lần**, quản lý xem lại được bằng nút 🔗 LINK, đổi được khi lộ.
- **Quản lý và tài khoản kiêm vai khác: mã QR dùng MỘT lần**, hết hạn sau 14 ngày. Tờ giấy có QR đăng nhập là giấy
  tờ tuỳ thân: rơi ra ngoài thì ai nhặt được cũng vào được. Một lần + có hạn giới hạn thiệt hại, và còn để lại dấu —
  "quét không vào" nghĩa là có người quét trước.
- **Mật khẩu** in cùng trên thẻ, dùng mãi, **chỉ hiện đúng một lần** ngay sau khi tạo (Frappe lưu băm, không ai
  đọc lại được). Lỡ đóng thì bấm **Cấp lại** — mật khẩu mới, link / thẻ mới.
- Chỉ gán được **role của app này** (QC vào hộp / Ghi sổ / Thủ kho / Quản lý / QC vào hộp Tết / Cơ điện / Hành
  chính – Văn thư / Bảo vệ / QC chế biến / QC đóng gói). Không tạo được System Manager, và không sửa được tài khoản
  không thuộc app.
- Tài khoản chỉ có vai ở xưởng (không vào Desk) Frappe tự xếp là **Website User** — vẫn dùng portal bình thường;
  danh sách hiện mọi tài khoản giữ vai của app, cả tài khoản đã khoá (D197).
- Tên miền ghép vào email giả khai ở `SX Settings → Tên miền cho email tài khoản`
  (bỏ trống = `sx.local`). **Đừng dùng tên miền thật đang nhận thư.**

## Nhập kho thành phẩm CHƯA có BOM — sổ nợ BOM (D97)

Trước D97 một mã hàng mới chưa kịp làm định mức là thủ kho **không duyệt được** phiếu
nhập, hàng đứng ngoài kho, và người ta tìm cách lách. Giờ:

| Dòng trên phiếu | Lúc duyệt |
|---|---|
| **có BOM** | như cũ: Work Order + Manufacture, trừ bột + bao bì |
| **chưa có BOM** | vẫn **nhập kho** (Material Receipt, có lô theo ngày) nhưng **CHƯA trừ nguyên liệu** — ghi một dòng vào **sổ nợ BOM** (`SX No BOM`) |

Màn nhập kho gắn nhãn *chưa có BOM* ngay trên dòng, và câu xác nhận lúc duyệt nói rõ
mã nào sẽ ghi nợ — thủ kho không phát hiện sau qua một dòng lạ.

**Sổ nợ BOM** (card trên màn Nhập kho và Quản lý, tự ẩn khi không nợ gì) gom theo mã hàng:

- **Hạch toán bù** — khi mã đó đã có BOM. Trừ bột + bao bì theo BOM × số đã nhập, mỗi lần
  nhập một phiếu kho riêng. Kiểm tồn gộp trước; thiếu thì không ghi gì cả.
- **Bỏ qua** — từng dòng, **bắt buộc lý do** — khi thật sự không có tiêu hao (hàng trả
  về nhập lại…).
- Chỉ **Quản lý** xử lý; thủ kho xem được.
- Huỷ phiếu nhập thì nợ → *Đã huỷ*; nợ đã bù thì huỷ luôn phiếu trừ bù.

**Hai cái giá phải trả, biết trước để không bất ngờ:**

1. **Tồn bột / bao bì trên sổ cao hơn thực tế** đúng bằng phần đang nợ, cho tới khi bù.
   Nợ quá 7 ngày card tô đỏ.
2. **Lô thành phẩm nhập tạm không truy ngược được tới đúng lô bột** đã dùng: lúc bù,
   nguyên liệu trừ theo FIFO ở ngày bù chứ không phải ngày sản xuất. Và nếu mã hàng chưa
   có giá vốn nào, lô đó vào kho **giá 0** (không bịa giá) — card ghi rõ để kế toán biết.

BTP (báo mẻ) **vẫn bắt buộc BOM** — không phải vì cứng nhắc: số kg của một mẻ được tính
từ cỡ mẻ ghi trên BOM, không có BOM thì không có con số nào để ghi.

## Vào hộp mã CHƯA có đơn giá — sổ nợ đơn giá (D99)

QC ghi được mã chưa khai giá từ trước (chặn giữa xưởng là dừng chuyền), nhưng chốt Vào
hộp xong thì lương khoán mã đó nằm trong phiếu lương tháng ở **0 đồng** và không ai nhớ
phải bù. Giờ lúc **chốt Vào hộp**, mỗi (ngày, mã hàng, cách làm) không tra được giá ghi
một dòng vào **sổ nợ đơn giá** (`SX No Don Gia`), và hộp cảnh báo sau khi chốt nói rõ mã nào.

**Sổ nợ đơn giá** (card màn Quản lý, tự ẩn khi không nợ gì) gom theo mã + cách làm:

- **Khai giá ở `SX Bang Don Gia`** — đúng **bảng áp dụng cho ngày sản xuất** (card ghi tên
  bảng). Giá ở bảng hiệu lực *sau* ngày đó không được tính: chốt lại ngày đó sẽ tra bảng
  cũ, hai con số sẽ lệch. Không có ô gõ giá tay ở card — một nguồn giá duy nhất.
- **Áp giá** — điền giá vào đúng những dòng 0 đồng của ngày đó trong phiếu lương tháng
  (và bảng vào hộp đã chốt, tổng lương phiếu ngày) — không phải huỷ chốt cả ngày.
  Dòng đã có giá không bị đè.
- Phiếu lương **đã duyệt** thì không áp (báo tên phiếu) — huỷ duyệt trước. Ngược lại,
  **không duyệt được phiếu lương** còn dòng đang nợ giá: duyệt là khoá cứng 0 đồng.
- **Bỏ qua** — từng ngày, **bắt buộc lý do** (hàng mẫu, làm thử…) — giữ 0 đồng.
- Huỷ chốt Vào hộp / huỷ chốt ngày: nợ đang mở → *Đã huỷ*; chốt lại tra giá từ đầu.
- Chỉ **Quản lý** xem và xử lý.
- **Bỏ hàng loạt nợ trước một mốc** (vd. cả tháng trước), từ đó chỉ tính nợ từ mốc: lệnh bench
  `sx.api.nogia.bo_no_truoc` — xem D229.

## Thẻ Phiếu lương trên màn Quản lý (D110)

Thẻ **💰 Phiếu lương** (gập sẵn, sau thẻ Chốt ngày), chỉ Quản lý. ‹ › đổi tháng; tổng
thực nhận / lương SP / số phiếu đã duyệt; ô tìm tên; mỗi người một dòng (thực nhận, lương
SP, ngày công, nhãn *đã duyệt* / *nợ giá*). Bấm một người → các khoản (cộng → tổng thu
nhập → trừ → thực nhận), sản phẩm trong tháng gộp theo mã (số lượng × đơn giá), từng ngày
(ăn ca/đêm, hệ số Chủ nhật), lỗi phạt; nút **Mở trên Desk để sửa / duyệt**.

Chỉ đọc: số lấy nguyên từ phiếu (không tính lại), phiếu đã huỷ không tính. Sửa / duyệt
vẫn trên Desk (`sx/api/luong.py`).

## Lịch tháng ở tab Ghi hộp / Ghi sổ / Nhập kho (D108)

Cuối mỗi tab có thẻ **📅 … cả tháng** (gập sẵn, bấm để mở — nhớ trạng thái mở theo tab).
Ô ngày chỉ hiện **một con số**; ô trống = chưa ghi; viền xanh = đã chốt; ‹ › đổi tháng.

| Tab | Ô ngày | Bấm vào ngày |
|---|---|---|
| Ghi hộp | số hộp (khoán + công nhật) | theo mã (tách khoán / công nhật), theo người, trạng thái chốt — nút **Mở ngày này để sửa** |
| Ghi sổ | số mẻ trộn | báo mẻ (mẻ, kg), báo cán, rang đỗ, số sự cố — nút **Mở ngày này để sửa** |
| Nhập kho | số đã nhập (chỉ phiếu **đã duyệt**) | theo mã, từng phiếu |

Phiếu ngày / bảng / phiếu nhập đã huỷ không tính. Chỉ đọc; ai vào được tab nào thì xem
được lịch tab đó (`sx/api/lich.py`).

## Huỷ phiếu nhập kho đã duyệt (D104)

Màn Nhập kho → **Phiếu đã duyệt gần đây** → bấm một phiếu → xem chi tiết. Thủ kho /
quản lý có hai nút (QC chỉ xem):

- **HUỶ & LẬP LẠI** — huỷ rồi lập ngay phiếu nháp mới chép sẵn các dòng (cùng ngày), sửa
  số sai rồi duyệt lại. Dùng cho lý do hay gặp nhất: đếm sai một dòng. Ẩn khi đang có
  phiếu nháp khác (mỗi lúc chỉ một phiếu nháp).
- **HUỶ PHIẾU** — chỉ huỷ.

Cả hai **bắt buộc lý do** (ghi vào phiếu). Huỷ = rút hàng khỏi kho TP, trả lại bột +
bao bì đã trừ, nợ BOM / nợ vào hộp của phiếu → *Đã huỷ*, số "chờ nhận" hiện lại.
**Kiểm trước** hàng còn đủ trong kho (theo lô; mã không lô theo tồn mã): đã bán / xuất
bớt thì không huỷ, báo rõ mã, lô, còn bao nhiêu — phải huỷ chứng từ xuất trước. Duyệt lại
trong ngày ra **đúng mã lô cũ** (lô của phiếu đã huỷ không còn hàng thì được dùng lại),
không thành `…-2`.

## Không cho gửi đơn có ngày giờ ở tương lai (D272)

- **Hỏi**: "do 1 đơn gửi nhầm. em hãy chặn điều này xảy ra trong tương lai, ko cho gửi đơn khi ngày giờ lớn hơn ngày giờ hiện tại"
  — đơn mang giờ 19:58:09 làm các đơn gửi trước giờ đó, lấy cùng lô, đều báo lô âm (D271).
- **Luật**: lúc Submit mà ngày giờ ghi sổ sau giờ máy chủ thì chặn, báo giờ của phiếu, giờ hiện tại và cách sửa. Áp cho hoá đơn bán,
  phiếu giao, phiếu POS, phiếu kho (chuyển / nhập / xuất), phiếu nhập mua, hoá đơn mua, phiếu kiểm kê kho (Stock Reconciliation).
- **Cho phép**: ghi lùi ngày; lưu nháp; lệch tới **1 phút** (đồng hồ máy người lập, phiếu app làm tròn giây).
- Phiếu không tick *Edit Posting Date and Time* thì ERPNext tự lấy giờ lúc gửi, không bao giờ dính.
- **Không làm**: không đụng đơn tương lai đã gửi từ trước — phải huỷ tay. Không áp cho phiếu thu chi, bút toán (không có giờ).
- **Giới hạn**: "hiện tại" là giờ máy chủ theo múi giờ của site; đồng hồ máy chủ sai thì chặn sai — lời báo có ghi giờ đó.
- **Mã**: `sx/api/gio_ghi_so.py`, `hooks.py`. Build **sx-190**. **Test**: `test-gioghiso.py`, thử phá **19/19**. **Chưa thử trên bench thật.**
- **Deploy**: `git pull` → `bench --site <site> clear-cache` (hook mới — D271) → `bench restart`.

## Lô còn hàng mà ERPNext vẫn báo lô âm — soi cả lịch sử của lô (D271)

- **Hỏi**: sau D270 gửi phiếu chuyển kho vẫn báo *"The Batch H24D-HSD260927 … has negative stock … as of 30-12-2026 19:58:09. Please
  add a stock quantity of 58"* — cùng số, cùng giờ với lần trước.
- **Vì sao**: lúc xuất một lô, ERPNext cộng dồn **mọi dòng sổ của lô từ đầu**; có lúc nào âm là chặn, dù nay lô thừa hàng. Giờ
  trong câu lỗi là giờ của dòng làm âm, có khi là dòng cũ. D270 chỉ so số còn ở hai thời điểm (giờ phiếu, hiện tại) nên lọt:
  1. phiếu đặt tay giờ ghi sổ, lô nhập kho **sau** giờ đó — coi nhầm là "lô hết hạn chọn tay" rồi để nguyên;
  2. lô đủ ở cả hai thời điểm nhưng **ở giữa** có lúc thấp hơn; hay sổ lô **từng âm trong quá khứ** (huỷ phiếu nhập cũ: ERPNext chỉ
     xét số còn cuối nên cho huỷ) — từ đó mọi phiếu xuất lô ấy đều bị chặn;
  3. **gói lô** người lập chọn bằng nút Chọn lô mà không đủ — D270 không đụng tới.
- **Luật**: số còn của lô = số xuất được mà không lúc nào âm (`pos_lo.xuat_duoc`, đúng phép của ERPNext). Lô kẹt thì lấy lô khác,
  hết lô khác thì lô chờ; lời báo ghi rõ *"Lô … trên sổ còn … nhưng không lấy đủ được"*. Áp cho phiếu chuyển kho, hoá đơn, phiếu
  giao, đóng ca POS và trừ nợ lô chờ. Gói lô chọn tay không đủ (phiếu chuyển): giữ phần còn lấy được, thiếu mới lấy lô khác.
- **Không làm**: không sửa sổ của lô đã âm. Lô hết hạn chọn tay mà không đủ vẫn để ERPNext báo.
- **Giới hạn**: chưa xem được sổ thật nên chưa biết H24 D rơi vào ca nào trong ba ca. Còn lỗi thì chạy lệnh soi (chỉ đọc):
  `bench --site <site> execute sx.api.pos_lo.soi --kwargs "{'phieu': 'MAT-STE-…'}"`.
- **Mã**: `pos_lo.py` (`xuat_duoc`, `_con_ket`, `_trong_goi`, `_tat_han`, `_ket`, `soi`), `utils.lich_su_lo`, `lo_cho.tra_no`. Build
  **sx-189** (chỉ để nhận ra bản đang chạy).
- **Test**: `test-chuyenkho.py` — sổ giả nay soi lịch sử như ERPNext, dựng lại được đúng nguyên câu lỗi với code D270; câu SQL chạy
  trên sqlite; chạy ngẫu nhiên có phiếu ghi lùi giờ. Thử phá **35/35**, bộ D270 **50/50**. **Chưa thử trên bench thật.**
- **Deploy**: `git pull` → `bench --site <site> clear-cache` → `bench restart`. **Phải có `clear-cache` (hoặc `migrate`)**: Frappe
  giữ danh sách hook ở cache Redis (`frappe.get_hooks` → `app_hooks`), `bench restart` không xoá. Thiếu bước này thì màn hình đã
  hiện số bản mới mà hook `before_validate` của D270 vẫn chưa chạy — phiếu báo lỗi y như cũ. Lệnh `soi` có báo.

## Phiếu chuyển kho thiếu lô / thiếu hàng — như hoá đơn bán (D270)

- **Hỏi**: "app sx xử lý các phiếu chuyển kho cũng có cơ chế giống sales invoice (lô âm, kho âm...)". Ca thật 30/12: chuyển kho báo
  *"The Batch … has negative stock in the warehouse … Please add a stock quantity of 58"* — dòng gắn một lô mà lô đó thiếu 58.
- **Dùng**: lập phiếu chuyển kho (Stock Entry *Material Transfer*) như thường rồi Submit. Máy tự:
  - lô trên dòng không đủ → lấy hết lô đó rồi **sang lô khác**, HSD gần trước; gửi xong báo cam đã ghi những lô nào;
  - các lô cộng lại vẫn thiếu → phần thiếu ghi vào **lô chờ**, đi theo phiếu sang kho nhận. Kho đi thành nợ, thấy số âm ở *Tồn
    kho thật* và thẻ *Bán thiếu — lô chờ* (ghi rõ phiếu chuyển nào, sang kho nào);
  - lô mới về kho đi (duyệt phiếu nhập TP, chuyển kho tới, hay bấm trừ tay ở thẻ) → **phần lô chờ ở kho nhận tự đổi thành đúng lô
    đó**, hết nợ. Kho nhận đã bán / chuyển tiếp phần đó thì trừ tiếp ở kho nhận, qua bao nhiêu kho cũng vậy.
- **Luật**:
  - Chia lô: mọi mã có lô. Lô chờ: chỉ thành phẩm; tắt chung ở SX Settings → "Bán thiếu hàng: ghi vào lô chờ".
  - Không lấy thay lô **đang thu hồi**. Lô chưa duyệt xuất xưởng vẫn chuyển được. Lô chọn tay đã hết hạn mà còn đủ thì đi đúng lô đó.
  - Chuyển vào / ra **kho hàng trả về, kho cách ly**: không chia, không lô chờ — thiếu thì ERPNext báo như cũ.
  - Lô chờ nằm ở kho nhận **không bán, không chuyển thẳng được**: bán phần hàng đó thì kho nhận có nợ riêng. Tồn sổ − nợ ở mỗi
    kho luôn đúng số hộp thật (test chạy ngẫu nhiên hơn 1.000 bước, đối chiếu từng bước).
  - Kiểm kê kho nhận trước khi lô mới về (lô chờ đã đổi sang lô theo HSD đếm được): lúc lô về chỉ trừ ở kho đi, không cộng kho
    nhận lần hai.
  - Huỷ phiếu chuyển → gỡ các phiếu trả nợ của nó, rồi phiếu nhập tạm. Lô thật đã đi khỏi kho nhận thì ERPNext chặn huỷ như cũ.
- **Không làm**: phiếu xuất dùng, sản xuất, *Material Transfer for Manufacture*; mã có số serial. Không sửa phiếu đã gửi từ trước.
- **Vì sao hook ở `before_validate`** (hoá đơn ở `before_submit`): đọc mã ERPNext 16.15.1, lúc gửi Stock Entry thì `validate` đã tự
  dựng gói lô cho dòng để trống lô (`make_serial_and_batch_bundle_for_outward`) — sau đó mới chia là muộn. Số trong gói phải tròn
  đúng như `transfer_qty`, lệch là ERPNext chia lại lô của gói.
- **Mã**: `pos_lo.py` (`chia_chuyen`, `_dong_chia`, `_cho_trong_goi`, `_chia`), `lo_cho.py` (`_chuyen_tra`, `tra_no`,
  `truoc_huy_chuyen`; dấu mới `sx-lo-cho:bo|…`), `hooks.py`, `cards/locho.js`. Build **sx-188**.
- **Test**: `test-chuyenkho.py` (mới — hai file thật qua đúng hook trên kho giả), `test-locho.*`, `test-poslo.py`. Thử phá **51/51**.
- **Chưa thử trên bench thật**: gói lô nhiều lô đi qua phiếu chuyển của ERPNext, và huỷ phiếu chuyển đã đổi lô. Nên thử một phiếu nhỏ.
- **Deploy**: `git pull` → `bench --site <site> migrate` (chỉ để cập nhật dòng ghi chú ở SX Settings) → `bench restart`.

## iPhone cũ: các màn QC và hộp thoại còn sót (D269)

- **Hỏi**: "chữa tiếp sáu cổng còn lại như đã làm với bc". `/sx`, `/qlsx` đã làm ở D268; lần này đo lại mọi màn, mở từng hộp
  thoại một.
- **Trước đây hỏng gì**:
  - Điện thoại nào cũng vậy: thanh dưới của một lượt kiểm rộng hơn màn 12px, vuốt là cả trang lắc ngang.
  - iPhone SE đời đầu (màn 320px): hộp *Lập phiếu khắc phục* phải kéo ngang mới thấy đủ lựa chọn; sổ tiếp nhận rộng hơn màn;
    tên mục kiểm bị hai nút ép còn hơn 50px.
  - iPhone dưới iOS 14.5: trong hộp thoại, ô nhập dính liền dòng gợi ý dưới nó; nhãn lô dính nút bỏ lô; tên nhóm biểu mẫu
    dính con số bên cạnh; bảng chọn mùa có biểu tượng dính chữ.
- **Giờ thế nào**: chữa ở `qc.css`, `shell.css`. Hàng lựa chọn dài quá bề ngang máy thì tự xuống dòng. Máy chủ không đổi gì.
- **Khi viết thêm mã**: lề thay thế kiểu `.khung > * + * { margin-top }` hụt ở hai chỗ. Con có lề trên riêng thì lề riêng đè mất
  nó: dùng `.khung > :not(:last-child) { margin-bottom }`. Chữ trần đứng cạnh một ô thì không khớp: đặt lề vào chính ô đó.
- **Test**: `test-maycu.mjs` đo 17 màn × 3 cỡ máy (thêm một lượt kiểm, tiếp nhận, sự cố, khắc phục, xuất báo cáo) và ba hộp thoại
  chọn mùa, ghi xử lý sự cố, lập phiếu khắc phục. Mục kiểm lấy từ `sx/qc/muc.py` thật. Thử phá thêm **8/8** kiểu phá đều làm
  test đỏ.
- Build **sx-187**. Chưa thử trên bench thật và iPhone thật. Deploy: `git pull` → `bench restart` (không migrate, không build).

## Cổng chạy đúng trên iPhone cũ (D268)

- **Hỏi**: các cổng Frappe phải chạy đúng trên iPhone cũ, theo cách đã làm ở cổng bc và pkd.
- **Trước đây hỏng gì**: `/sx`, `/qlsx` dựa vào import map để lấy bản mới của các tệp dùng chung. iPhone dưới iOS 16.4 không
  hiểu import map: cập nhật xong, máy đó chạy lẫn tệp mới với tệp cũ còn trong bộ nhớ đệm. Dưới iOS 14.5 thì hộp thoại không
  phủ màn hình (`inset`) và các ô trong hàng dính liền nhau (`gap` của khung flex).
- **Giờ thế nào**:
  - Phiên bản nằm trong **đường dẫn**: trang nạp mọi tệp từ `/sx-assets/<phiên bản>/…` (`sx/asset_renderer.py`), phiên bản là
    băm nội dung của chính các tệp đó. Import tương đối trong JS tự mang theo, nên cập nhật xong thì **lần mở đầu đã là bản
    mới** trên mọi máy; giữa hai lần cập nhật không phải tải lại tệp nào.
  - Hộp thoại, nền, ô ngày viết bằng `top / right / bottom / left`. Khung flex có `gap` có thêm lề thay thế trong
    `@supports not (margin-inline: 0)` ở cuối `shell.css`, `qc.css`, `qlsx.css`: chỉ máy cũ mới đọc, máy mới không đổi gì.
  - Khung quét mã vẫn đúng khổ trên iOS dưới 15; mã dài vẫn xuống dòng trên iOS dưới 15.4.
  - Máy dưới iOS 13.4 không đọc được mã của portal: trang nói đúng lý do, không bảo tải lại nữa.
- **Khi viết thêm mã**:
  - import luôn **tương đối** (`'../lib/dom.js'`), không gắn `?v=`: gắn là một module chạy thành hai bản. Thêm tệp mới thì không
    phải khai ở đâu nữa.
  - Đừng dời tệp khỏi `sx/public/sx`: tab mở từ trước lần cập nhật còn xin tệp ở `/assets/sx/sx/…`.
  - Khung flex mới có `gap` thì thêm lề thay thế ở cuối tệp CSS đó; `test-maycu.py` nêu tên khung nào còn thiếu.
- **Giới hạn**: cần iOS 13.4 trở lên. Quét mã bằng máy ảnh còn tuỳ máy có cho trang web dùng máy ảnh không.
- **Mã**: `sx/asset_renderer.py`, `page_renderer` trong `hooks.py`, `www/sx.py`, `www/qlsx.py` (`asset_base`). Build **sx-186**,
  **qlsx-3**.
- **Test**: `test-maycu.py` (thay `test-importmap.py`) soát CSS / JS / import và chạy renderer thật; `test-maycu.mjs` mở
  hai cổng bằng Chromium với CSS như iPhone cũ đọc được, không có import map: cập nhật rồi mở lại, hộp thoại, khe giữa các ô ở
  12 màn × 3 cỡ máy, máy dưới 13.4. Thử phá **52/52** kiểu phá đều làm test đỏ.
- **Chưa thử trên bench thật và iPhone thật.** Deploy: `git pull` → `bench restart` (không migrate, không build). Trang tự bỏ
  danh sách hook cũ trong Redis nên không cần `clear-cache`.

## Ghi hộp: lịch sử sửa + mốc gửi nhóm (D267)

- **Hỏi**: "em thêm cho a lịch sử chỉnh sửa vào phần ghi hộp để theo dõi lịch sử nhé. lịch sử nên theo dõi kiểu gì nhỉ. quy trình
  là ghi hộp sau đó cuối ngày copy gửi vào nhóm, ai khiếu kiện gì thì sửa lại".
- **Kiểu theo dõi đã chọn**: theo **từng số đổi**, chia bằng **mốc đã gửi nhóm**. Câu hỏi lúc khiếu nại là "lúc gửi số của tôi
  bao nhiêu, ai đổi, đổi lúc nào" — nên mặc định chỉ bày phần sửa **sau khi gửi**, không bày cả trăm dòng ghi trong ngày.
- **Dùng**: màn Ghi hộp → **Lịch sử sửa** (cạnh hai nút Copy; ngày đã chốt / ngày cũ cũng mở được):
  - mỗi dòng: công nhân, mã hàng · cách làm (hoặc ăn ca / ăn đêm / làm theo giờ), giờ sửa · người sửa, ~~120~~ → 110;
  - vạch xanh **✓ Copy gửi nhóm 18:05 · ai · cả ngày / phần thay đổi**;
  - lọc **Sau khi gửi / Sửa, xoá / Tất cả** (chưa gửi thì mở ra ở Sửa, xoá); tìm tên không cần dấu.
- **Luật**:
  - Bấm *Copy sản lượng gửi nhóm* hoặc *Copy thay đổi* là ghi mốc (máy không biết có dán vào Zalo thật hay không). Copy lại khi
    chưa đổi gì thì không thêm mốc. Ghi mốc lỗi (mất mạng) thì vẫn copy được và báo.
  - Đường nào sửa bảng vào hộp cũng vào lịch sử: màn Ghi hộp, vào hộp Tết, ghi cho công khoán chung, sửa ở Desk.
  - Cộng gộp theo người × mã × cách làm × QC ghi: hai dòng 50 + 70, sửa 50 thành 40 thì ghi 120 → 110.
  - Quyền xem như màn Ghi hộp (D113): quản lý thấy hết; QC thấy phần **mình ghi** (kể cả khi quản lý sửa), việc mình làm, ăn
    ca / giờ. Quản lý copy = gửi cả bảng; QC copy = gửi phần của mình — "sau khi gửi" tính theo đúng phần đó.
  - Chỉ thêm, không ai sửa / xoá được dòng lịch sử (kể cả ở Desk). Xoá hết dòng, xoá cả bảng thì lịch sử vẫn còn.
  - Lịch sử lỗi thì **không chặn** ghi hộp, chỉ ghi Error Log.
- **Không làm**: không bắt ghi lý do khi sửa; không có nút trả về số cũ.
- **Giới hạn**: chỉ có vết **từ lúc cập nhật bản này** — số ghi trước đó không có. Sửa lúc mất mạng thì giờ ghi là giờ máy chủ nhận.
- **Mã**: `sx/api/lichsughop.py` (hook `sau_luu` / `truoc_xoa`, API `da_gui` / `danh_sach`), DocType **SX Lich Su Ghi Hop**,
  `components/lichsughop.js`, `cards/vaohop.js`, `hooks.py`. Build **sx-185**.
- **Test**: `test-ghihop.py` (hook + quyền), `test-lichsughop.mjs` (Chromium thật). Thử phá **51/51** kiểu phá đều làm test đỏ.
- **Chưa thử trên bench thật.** Deploy: `git pull` → `bench --site <site> migrate` (có DocType mới) → `bench restart` → tải lại trang.

## Ghi hộp: xoá sản lượng phải xác nhận lại (D266)

- **Hỏi**: "Khi xóa sản lượng thì cần 1 bước confirm xác nhận lại tránh trường hợp vô tình hóa đi mất".
- **Dùng**: màn Ghi hộp → *Bản ghi hôm nay* → bấm **✕** → hộp hỏi lại: tên người, mã hàng / cách làm, số lượng → **XOÁ … sp**
  mới xoá; **Không xoá**, ✕ hoặc chạm ra ngoài thì giữ nguyên.
- **Luật**:
  - Mọi dòng có ✕ ở bảng ghi đều hỏi: hộp của công nhân, ★ Công nhật, ★ Công khoán chung, dòng **làm theo giờ** (ghi rõ mức
    đơn giá đang xoá — người có hai mức là hai dòng).
  - Nút XOÁ khoá **nửa giây** lúc vừa hiện: chạm đúp vào ✕ không lọt qua bước hỏi.
  - Đang hỏi mà bảng vừa được nạp lại: máy tìm lại đúng dòng đã hỏi; dòng không còn thì báo, không xoá dòng khác.
- **Không làm**: không có nút khôi phục dòng đã xoá; sửa số lượng không hỏi lại. Vào hộp Tết đã có hỏi lại từ trước.
- **Mã**: `cards/vaohop.js` (`hoiXoa`, `xoaDong`, `boGio`). Máy chủ không đổi. Build **sx-184**.
- **Test**: `test-khoanchung.mjs`, `test-giocong.mjs` (Chromium thật). Thử phá 12/12 kiểu phá đều làm test đỏ.
- **Chưa thử trên bench thật.** Deploy: `git pull` → `bench restart` → tải lại trang (không đổi DocType, không cần migrate).

## Bán POS không cần lô — máy gán lô lúc đóng ca (D265)

- **Hỏi**: "Có cách nào xử lý khi bán pos không cần lô nữa được không? phức tạp kinh" → "Làm POS không cần lô".
- **Dùng**:
  - **Lúc bán**: chọn hàng, gõ số lượng, thu tiền. Không ô lô, không bảng chọn lô, không báo lô âm. Bán quá **tổng** tồn
    của cửa hàng thì POS vẫn báo hết hàng như cũ.
  - **Đóng ca**: máy tự gán lô cho hoá đơn gộp. Không đủ lô thì ca vẫn đóng được, phần thiếu vào **lô chờ** (D261), báo
    cam "Đóng ca — thiếu lô": mã, kho, số thiếu, phiếu nhập tạm. Nhập / chuyển hàng về kho đó thì tự trừ (D261, D263).
- **Vì sao làm được**: phiếu POS không ghi sổ kho; hàng chỉ ra khỏi sổ lúc đóng ca (POS Invoice Merge Log → Sales Invoice
  gộp). Mã hàng vẫn quản lý lô, chỉ quầy không phải chọn.
- **Luật**:
  - Thứ tự lô lúc đóng ca: lô **tồn cũ** `-TONCU` trước (hàng cũ chưa rõ hạn — D191), rồi **hạn gần trước**. Bỏ lô đang thu
    hồi, chưa duyệt xuất xưởng, hết hạn, lô chờ. Một dòng lấy nhiều lô được. Số còn = số nhỏ hơn giữa giờ ghi sổ hoá đơn
    và hiện tại.
  - Thiếu lô thì vào lô chờ kể cả khi **tắt** "Bán thiếu hàng: ghi vào lô chờ" và kể cả mã không phải thành phẩm — khách đã
    cầm hàng về. Mỗi (mã, kho) **một** phiếu nhập tạm. Huỷ lần đóng ca thì phiếu nhập tạm huỷ theo.
  - **Khách trả hàng ở quầy**: phiếu trả cũng không lô; lúc đóng ca hàng về **đúng lô của hoá đơn gốc**. Dòng gốc bán lúc
    chưa có lô / không tìm được → lô tồn cũ của mã. Phiếu gốc bán có lô (trước bản này) vẫn trả về lô đó.
  - Màn POS mở từ trước lúc cập nhật còn gửi lô lên: máy bỏ lô. Dòng đã chọn nhiều lô (gói lô) thì giữ.
  - Ca **vắt qua** lúc kiểm kê bật lô: phiếu lập trước lúc bật vẫn theo D198 / D200; phiếu lập sau thì theo đây — câu chặn
    "Không gán được lô … không lô nào ở kho đủ" không còn.
  - Hoá đơn bán, phiếu giao cho đại lý: **chọn lô như cũ**. Mã có số serial: không đụng.
  - Tắt: SX Settings → **"Bán POS không cần chọn lô"** (mặc định bật), tải lại màn POS. Tắt giữa ca: phiếu không lô đã bán
    vẫn đóng ca được.
- **Mất gì**:
  - Truy xuất khách lẻ chỉ **gần đúng**: lô ghi theo hạn gần, không phải hộp khách cầm thật.
  - Quầy **không còn chặn bán lô thu hồi / chưa duyệt xuất xưởng** (không biết lô). Hàng thu hồi phải **chuyển ra khỏi kho
    cửa hàng** (kho cách ly / trả về).
- **Giới hạn**:
  - Trong ca, hàng đã bán ở quầy chưa trừ khỏi lô nào: hoá đơn / phiếu giao xuất từ **chính kho cửa hàng** lúc đó thấy lô
    còn nhiều hơn thật; lấy mất thì tới lúc đóng ca phần thiếu vào lô chờ.
  - Bán lẻ mã **Product Bundle**: thành phần có lô vẫn do ERPNext tự chọn như trước, không qua phần này.
  - ERPNext version-16 bản mới hơn 16.15.1: mở lại phiếu POS **nháp** rồi bấm vào dòng hàng thì màn POS tự đọc cờ lô của mã,
    có thể hiện lại ô lô. Bản đang chạy (16.15.1) không có chuyện này.
- **Mã**: `sx/va_erpnext.py` (bản vá 3: `get_item_details` trả lời phiếu POS "mã không lô"; bản vá 1 nhận thêm tham số của
  ERPNext bản sau), `sx/api/pos_lo.py` (`bo_lo_pos`, `truoc_kiem_gop`, `_dong_ca`, `_lo_tra`, `_tra_pos`), `sx/api/lo_cu.py`
  (`_gan_lo` chỉ còn phiếu lập trước lúc bật lô), `sx/api/banhang.py`, `sx/hooks.py` (`before_validate` của POS Invoice, Sales
  Invoice), SX Settings `pos_khong_lo`. Portal không đổi, build vẫn **sx-183**.
- **Test**: `test-poslo.py` (**129**), `test-vaerpnext.py` (**40**), `test-kiemke.py` (ca vắt qua lúc bật lô, chạy `pos_lo` thật),
  `test-banlo.py`. Điều kiện của ERPNext 16.15.1 chép nguyên văn: đòi lô ở phiếu POS, dựng gói lô, tìm gói lô gốc khi trả
  hàng. **Thử phá: 67/67 kiểu phá đều làm test đỏ.**
- **Chưa thử trên bench thật**: bán một phiếu, trả một phiếu, đóng ca, huỷ đóng ca. Thử ở một quầy trước.
- **Deploy**: `git pull` → `bench --site <site> migrate` → `bench restart` → **tải lại màn POS ở mọi quầy**. Ca đang mở không
  phải đóng trước.

## Thẻ "Tồn kho thành phẩm" ở tab Nhập kho — cảnh báo đang âm kho (D264)

- **Hỏi**: "đưa báo cáo tồn kho vào tab Nhập kho trên app sản xuất kèm cảnh báo đang âm kho".
- **Dùng**: portal `/sx` → **Nhập kho** → thẻ đầu tiên.
  - Có mã đang âm → **ô đỏ "⚠ ĐANG ÂM KHO"** hiện ngay, không phải bấm: tên, số âm, kho, thiếu từ ngày nào (kể 5 dòng thiếu
    nhiều nhất, còn lại ghi "… và n dòng nữa"). Không âm thì không có ô đỏ.
  - Bên dưới là bảng tồn **gập sẵn**: mỗi mã × kho một dòng, tồn thật ở bên phải; dòng đang nợ ghi thêm *sổ − nợ lô chờ*,
    từ ngày, chứng từ bán thiếu. Tìm theo tên / mã (không cần dấu), chọn kho, chỉ mã đang âm / nợ, **↻ NẠP LẠI** tại chỗ.
- **Luật**:
  - Tồn thật = tồn sổ − nợ lô chờ, cùng một hàm (`sx/api/ton_kho.py: tinh`) với báo cáo Desk D262 — hai nơi không lệch số.
  - Chỉ **thành phẩm** (`items_tp`), mọi kho; mã còn nợ lô chờ thì luôn kể dù đã ngừng dùng.
  - Sổ kho ERPNext âm sẵn (không phải do bán thiếu) cũng báo, ghi "sổ kho ERPNext đang âm" — loại này máy không tự trừ.
  - Lỗi lúc mở thì nói "Không tải được tồn kho" + THỬ LẠI (ẩn đi thì tưởng không mã nào âm); nạp lại lỗi thì giữ số cũ.
  - Quyền: card `tonkho` — **Thủ kho + Quản lý**; `danh_sach` gọi `guard_card` ở dòng đầu. Chỉ đọc. Không lọc theo User
    Permission kho / mã của Frappe.
- **Không làm**: không có nguyên liệu / bán thành phẩm (xem ở báo cáo Desk); không gửi thông báo khi vừa âm; không đổi số của
  màn POS / tồn kho chuẩn ERPNext.
- **Giới hạn**: tồn hiện tại, không theo lô, không xem lùi ngày.
- **Mã**: `sx/api/ton_kho.py` (mới, chuyển phần tính từ báo cáo D262), `sx/config/roles.py`, `sx/public/sx/cards/tonkho.js`
  (mới), `shell.js`, `shell.css`. Build **sx-183**.
- **Test**: khối D264 trong `test-locho.py` + `test-tonkho.mjs` (**28**, Chromium 360px). **Thử phá: 51/51 kiểu phá đều làm
  test đỏ.**
- **Chưa thử trên bench thật.**
- **Deploy**: `git pull` → `bench --site <site> migrate` → `bench restart` → tải lại trang (chung với D263).

## Tự trừ nợ lô chờ khi CHUYỂN KHO (D263)

- **Hỏi**: "làm tự trừ nợ cả khi chuyển kho cho anh" — trước đó chỉ phiếu nhập kho TP tự trừ, hàng chuyển về phải bấm tay.
- **Dùng**: không phải làm gì thêm. Submit phiếu **chuyển kho** (Stock Entry *Material Transfer*) đưa hàng về kho đang nợ →
  máy trừ ngay vào đúng các lô vừa chuyển tới, nợ cũ trước, báo xanh "Đã trừ vào lô vừa chuyển tới…".
- **Luật**:
  - Chỉ trừ nợ của **đúng kho nhận** và đúng mã; tối đa bằng số vừa chuyển tới của từng lô (hàng có sẵn ở kho thì không
    đụng) và không quá số lô đang có. Chuyển qua kho trung chuyển (*Add to Transit*) thì trừ ở phiếu nhận cuối.
  - Lô **đang thu hồi / chưa duyệt xuất xưởng / hết hạn** không tự trừ — báo cam tên lô, nợ để mở.
  - Lô đọc từ sổ cái của chính phiếu, nên dòng để trống lô (ERPNext tự chọn) hay một dòng nhiều lô đều đúng.
  - Lỗi khi trừ → quay lui riêng phần trừ, báo cam; phiếu chuyển vẫn duyệt, trừ tay ở thẻ "Bán thiếu — lô chờ".
  - **Huỷ phiếu chuyển** → huỷ các phiếu xuất trả lấy từ nó **trước** (`before_cancel`), nợ mở lại. Để tới `on_cancel` là
    muộn: ERPNext đã rút hàng khỏi lô vừa xuất trả → lô âm → không huỷ được.
  - Mã chưa từng bán thiếu (chuyển nguyên liệu hằng ngày) thì dừng ngay sau một truy vấn Batch, không đọc sổ nợ.
- **Không làm**: phiếu nhập mua, Material Receipt / Manufacture lập thẳng trên ERPNext vẫn trừ tay ở thẻ; không trừ lùi cho
  các phiếu chuyển **đã duyệt trước** bản này — bấm ở thẻ một lần.
- **Mã**: `sx/api/lo_cho.py` (`tra_sau_chuyen`, `truoc_huy_chuyen`, `_lo_vao`, `_tu_tra`), `sx/hooks.py` (Stock Entry
  `on_submit`, `before_cancel`), chữ ở `cards/locho.js`. Build **sx-183**.
- **Test**: khối D263 trong `test-locho.py` (nay **103** cả D264). **Thử phá: 20/20 kiểu phá đều làm test đỏ.**
- **Chưa thử trên bench thật**: gói lô phía nhận của phiếu chuyển trong cùng lần Submit; huỷ phiếu chuyển đã trừ nợ.
- **Deploy**: `git pull` → `bench --site <site> migrate` → `bench restart` → tải lại trang.

## Báo cáo "Tồn kho thật" trên Desk — thấy số âm khi bán thiếu (D262)

- **Hỏi**: "khi xuất âm kho → xem tồn kho không thấy âm mà xem thấy tồn kho bằng 0" → "làm báo cáo tồn kho thật".
- **Vì sao hiện 0**: D261 cố ý không cho sổ kho âm (nhập tạm vào lô chờ rồi xuất ngay) — mọi màn tồn kho của ERPNext đọc
  sổ nên thấy 0. Phần thiếu nằm ở nợ lô chờ.
- **Dùng**: Desk → trang **Sản xuất** → nhóm **Kho thành phẩm** → **Tồn kho thật** (hoặc gõ "Tồn kho thật" ở thanh tìm;
  đường dẫn `/desk/query-report/SX Ton Kho That`). Mỗi dòng một mã × kho: **Tồn sổ** · **Nợ lô chờ** · **Tồn thật** (âm thì
  đỏ) · nợ từ ngày · chứng từ đã bán thiếu (số còn nợ). Lọc theo kho (kho nhóm lấy cả kho con), mã, nhóm hàng, chỉ mã đang nợ.
- **Luật**:
  - Tồn thật = tồn sổ − nợ. Tồn sổ là `Bin.actual_qty` (đúng số ERPNext đang hiện); nợ lấy từ `lo_cho.so_no` — cùng nguồn
    với thẻ "Bán thiếu — lô chờ". Trừ nợ vào lô mới thì tồn thật không đổi (sổ bớt bao nhiêu, nợ bớt bấy nhiêu).
  - Thiếu nhiều nhất lên đầu, rồi mã còn nợ mà chưa âm, rồi phần còn lại theo tên. Dòng 0 / 0 không hiện.
  - Quyền: vai *SX Quan Ly, System Manager, Production Manager, Stock User, Stock Manager* (sửa ở *Role Permission for Page
    and Report*). User Permission theo kho / mã vẫn lọc dòng như báo cáo chuẩn (ô tổng phía trên thì đếm trước khi lọc).
- **Không làm**: không sửa Stock Balance / các màn tồn chuẩn của ERPNext (vẫn hiện số sổ); không có dòng Tổng cuối bảng
  (cộng lẫn Hộp với Kg).
- **Giới hạn**: chỉ tồn HIỆN TẠI, không xem lùi ngày; theo mã × kho, không theo lô (phần thiếu chưa thuộc lô nào).
- **Mã**: `sx/sx/report/sx_ton_kho_that/` (`.json`, `.py`, `.js`), `sx/translations/vi.csv`, link ở
  `sx/sx/workspace/sx/sx.json`. Không đổi portal (build vẫn **sx-182**).
- **Test**: thêm khối D262 trong `test-locho.py` (nay **84**; báo cáo thật trên `so_no` thật, kho giả) + `test-workspace.py`.
  **Thử phá: 41/41 kiểu phá đều làm test đỏ.**
- **Chưa thử trên bench thật**: nạp Report khi migrate, mở báo cáo trên Desk.
- **Deploy**: `git pull` → `bench --site <site> migrate` (nạp báo cáo + link) → `bench restart` → tải lại trang.

## Bán thiếu hàng → "lô chờ", trừ vào lô nhập kho sau (D261)

- **Hỏi**: "Khi 1 mã hàng kho thiếu hàng thì cho phép xuất âm, số lượng sẽ trừ vào lô nhập sau này được ko" — chọn
  **cách B**: không cần biết HSD của phần thiếu, phần đó trừ vào lô nhập sau.
- **Vì sao không cho lô âm thật** (đọc mã ERPNext v16): huỷ BẤT KỲ chứng từ nào chạm một lô đang âm đều bị chặn —
  `SerialBatchBundle.delink → validate_serial_and_batch_inventory → validate_batch_inventory` ném *"Batch No … has
  negative stock"* bất kể cờ *Allow Negative Stock for Batch* (đúng câu lỗi của ca D259). Cờ *Allow Negative Stock* của
  mã thì giá vốn chạy theo số âm. Nên ở đây **sổ kho không bao giờ âm**.
- **Dùng**: không phải làm gì thêm. Lập hoá đơn bán trừ kho / phiếu giao như thường:
  1. Dòng thành phẩm có lô mà các lô bán được cộng lại **không đủ** → lúc Submit máy lấy hết phần đang có (như D222), phần
     **thiếu** ghi vào lô chờ `{prefix}-CHO` của mã: một phiếu **nhập tạm** (Material Receipt) đúng phần thiếu vào lô
     chờ, ghi sổ sớm hơn chứng từ 1 giây; dòng bán mang một gói lô gồm các lô thật + lô chờ. Lô chờ luôn về 0.
  2. Kho **hết sạch** lô bán được: dòng **để trống lô** cũng gửi được (chốt chọn lô W06 chỉ cho để trống lúc này) — cả
     dòng vào lô chờ. Kho còn hàng thì vẫn phải chọn lô theo thùng như cũ.
  3. Gửi xong báo cam **"Bán thiếu — lô chờ"**: dòng nào, lô nào, bao nhiêu vào lô chờ, số phiếu nhập tạm.
  4. **Duyệt phiếu nhập kho thành phẩm** của mã → máy tự **trừ vào lô vừa nhập** cho các phần thiếu còn nợ ở cùng kho,
     nợ cũ trước: mỗi phần một phiếu **xuất trả nợ** (Material Issue) từ lô mới, ghi sổ lúc duyệt, báo xanh. Lỗi khi trừ
     thì chỉ báo cam — phiếu nhập vẫn duyệt, nợ còn mở.
  5. Phiếu chuyển kho về kho đang nợ cũng tự trừ (D263). Đường khác (nhập mua, trừ tự động bị lỗi): portal `/sx` → **Quản lý** → thẻ **"Bán thiếu
     — lô chờ"** (cột trái, gập sẵn; dòng gập nhắc số mã nợ / số mã trừ được ngay / nợ cũ nhất) → **TRỪ VÀO LÔ ĐANG
     CÓ** → xem trước (lô mới nhất trước) → xác nhận hai lần.
- **Luật**:
  - Chỉ hoá đơn bán **trừ kho** và phiếu giao, không phiếu trả hàng. Phiếu POS: lúc bán không, lúc **đóng ca** thì hoá đơn
    gộp thiếu lô cũng ghi vào lô chờ (D265 — mọi mã có lô, không theo ô tắt ở dưới). Còn lại chỉ mã thành phẩm có quản lý lô, không mã đang tạm tắt lô (D198).
  - Lô đang **thu hồi / chưa duyệt xuất xưởng** không lấp chỗ thiếu — thiếu vào lô chờ (lô người lập CHỌN thì vẫn lấy
    trước, chốt thu hồi chặn đúng lý do như D222). Số sót trên lô chờ không tính là hàng bán được.
  - Huỷ hoá đơn / phiếu giao → huỷ các phiếu xuất trả nợ của nó (lô mới nhận lại hàng) rồi phiếu nhập tạm — hook
    `on_cancel` đứng trước `lo_cu.bat_lai_lo`. Huỷ phiếu nhập kho TP → huỷ các phiếu xuất trả lấy từ nó **trước** (nợ
    mở lại), và bước kiểm "hàng còn trong kho" (D104) cộng phần đó vào số còn.
  - Liên kết nằm ở **dòng đầu ô Ghi chú** của Stock Entry: `sx-lo-cho:nhap|<loại>|<số>|<dòng>` và
    `sx-lo-cho:tra|<phiếu nhập tạm>|<nguồn>|<số nguồn>` (trừ tay: `tay|<người bấm>`). Nợ = nhập tạm − đã xuất trả,
    tính lại mỗi lần đọc — không thêm DocType / Custom Field.
  - Truy xuất: phiếu xuất trả nợ tính là **bán cho khách của chứng từ giao trước** (thẻ ghi "giao trước khi kho có
    hàng, trừ lô chờ"). Lô chờ cố ý **không HSD**: không nằm ở thẻ Lô cũ chưa có HSD, dọn lô bỏ qua, ghi HSD bị từ chối.
  - Tắt: SX Settings → **"Bán thiếu hàng: ghi vào lô chờ, trừ vào lô nhập sau"** (mặc định bật) — tắt thì như cũ
    (ERPNext báo lô âm); nợ cũ vẫn trừ được ở thẻ.
  - Quyền: thẻ `locho` chỉ vai **Quản lý**; `danh_sach / xem_tra / tra` đều `guard_card("locho")` ở dòng đầu; `tra` chỉ
    nhận POST, cả hoặc không (savepoint), máy chủ tính lại lúc bấm, bắt buộc có mã + kho.
- **Không làm**: không cho lô âm thật; không tự đoán HSD cho phần đã giao; không trừ nợ từ kho khác kho đã bán (chuyển
  hàng về đúng kho rồi trừ).
- **Giới hạn**:
  - **Phiếu nhập kho TP phải ghi ĐỦ số đã làm, gồm cả số hộp đã giao trước** — phần đã giao được trừ khỏi lô mới; ghi
    thiếu phần đó thì kho bị trừ hai lần.
  - Chỉ phiếu nhập kho TP và phiếu chuyển kho (D263) tự trừ; nhập bằng đường khác thì bấm ở thẻ.
  - Giá vốn: phần thiếu xuất theo giá vốn đang có lúc bán (chưa có thì 0); lúc trừ vào lô mới, chênh giá giữa hai lần
    nằm ở tài khoản điều chỉnh kho của phiếu nhập tạm / xuất trả.
  - **Trả hàng** của dòng đã bán từ lô chờ: hàng về lô chờ (ERPNext trả theo gói lô cũ) nhưng nợ vẫn còn — xử lý tay
    (chuyển hàng trả sang lô đúng HSD, rồi trừ nợ) để không trừ hai lần.
  - Truy xuất xuôi gần đúng: lô nào trả nợ cho khách nào là theo lúc trừ (lô mới nhất trước), không phải thùng thật.
- **Mã**: `sx/api/lo_cho.py` (mới), `sx/api/pos_lo.py` (`chia_thieu`, `chia_lo`, `_cho`, `bao_chia`),
  `sx/api/banhang.py` (`kiem_lo_ban`), `sx_phieu_nhap_tp.py` (`on_submit` / `on_cancel`), `sx/api/khotp.py`
  (`_kiem_hang_con_trong_kho`), `sx/api/truyxuat.py` (`_ban`, `_se_cua`), `sx/api/lohsd.py`, `sx/utils.py`
  (`la_lo_cho`), `sx/hooks.py`, `sx_settings.json` (`cho_ban_thieu`), `sx/config/roles.py` (`locho`),
  `sx/public/sx/cards/locho.js`, `shell.js`, `views/quanly.js`, `cards/truyxuat.js`, `shell.css`. Build **sx-182**.
- **Test**: `test-locho.py` (**64**, lo_cho.py thật trên kho giả — xuất quá lô / huỷ làm lô âm thì lỗi như ERPNext:
  dấu Ghi chú, lô chờ không HSD + đuôi -2, nhập tạm sớm 1 giây, nợ FIFO, không trừ quá lô / quá nợ, kho khác không
  đụng, lỗi giữa chừng quay lui cả phần trừ mà không chặn phiếu nhập, huỷ bán / huỷ phiếu nhập đúng phiếu (SI-1 không
  đụng SI-12), 3 method web chặn người không có quyền khi CÓ nợ trừ được thật, xem trước không ghi, trừ tay tính lại
  lúc bấm) + `test-locho.mjs` (**33**, Chromium 360px: xem trước không trừ, hai bước xác nhận, lỗi đã quay lui không báo "đã trừ", trừ xong vẽ lại, nút tắt khi kho chưa có lô, chữ HTML để nguyên) + thêm ở `test-poslo.py` (91), `test-banlo.py`, `test-hsd.py`,
  `test-huyphieu.py`, `test-truyxuat.py`, `test-lohsd.py`, `test-kiemke.py`. **Thử phá: 114/114 kiểu phá đều làm test đỏ.**
- **Chưa thử trên bench thật**: lọc `remarks like 'sx-lo-cho:…%'` trên Stock Entry; gói lô gồm lô chờ vừa nhập tạm
  trong cùng lần Submit; ERPNext *Role Allowed to Create/Edit Back-dated Transactions* với phiếu nhập tạm ghi lùi 1 giây
  (nếu đặt vai mà người bán không có → báo lỗi, không gửi được).
- **Deploy**: `git pull` → `bench --site <site> migrate` (ô mới ở SX Settings) → `bench restart` → tải lại trang.

## Nút web cho việc huỷ hoá đơn bị kiểm kê khoá — thẻ trên màn Quản lý (D260)

- **Hỏi**: "làm thành nút trên web cho dễ dùng" — lệnh bench hai bước của D259 làm thành nút bấm.
- **Dùng**: portal `/sx` → **Quản lý** → thẻ **"Huỷ hoá đơn bị kiểm kê khoá"** (cột phải, gập sẵn):
  1. Chọn *Hoá đơn bán* / *Phiếu giao hàng*, gõ số hoá đơn hoặc tên khách → **TÌM** → **XEM** ở dòng cần huỷ. Cửa sổ
     xem trước kể lô trên hoá đơn, phiếu kiểm kê sẽ huỷ (mới nhất trước), phần nhập tạm từng lô — chưa ghi gì.
  2. **HUỶ &lt;số hoá đơn&gt;** → xác nhận hai lần → máy làm bước mở của D259 (nhập tạm → huỷ phiếu kiểm kê → huỷ hoá
     đơn). Xong cửa sổ báo bước tiếp và có link mở hoá đơn trên Desk để **Amend → sửa → Submit** (không làm lại thì
     bỏ qua).
  3. Hoá đơn vừa huỷ nằm ở danh sách **"Chờ khoá lại"** đầu thẻ (thẻ tự mở, dòng gập nhắc "n hoá đơn chờ KHOÁ LẠI") →
     **KHOÁ LẠI** → xem trước (hoá đơn sửa đã gửi chưa, phiếu kiểm kê lập lại với số đếm nào, phiếu nhập tạm sẽ huỷ) →
     xác nhận hai lần → phiếu kiểm kê về đúng giờ, đúng số đếm cũ; hoá đơn rời danh sách.
- **Luật**:
  - Cùng `xu_ly_mo` / `xu_ly_khoa` với lệnh bench — mọi luật D259 giữ nguyên (một lần, cả hoặc không; máy chủ soát lại
    hết lúc bấm; hoá đơn sửa còn nháp thì không khoá). Lỗi → cửa sổ hiện **"LỖI — đã quay lui, không ghi gì: …"**, nút
    vẫn còn để bấm lại sau khi sửa.
  - Danh sách chờ khoá đọc từ bình luận ghi nhớ bước mở để trên hoá đơn — kể cả hoá đơn mở bằng lệnh bench. Một chứng
    từ đọc lỗi vẫn bày ra kèm dòng lỗi (không giấu cả thẻ). XEM một hoá đơn đã mở mà còn việc → cửa sổ bước khoá.
  - Tìm: chỉ chứng từ **đã gửi**; hoá đơn bán phải tick *Update Stock*; mới nhất trước, tối đa 20; ít nhất 2 ký tự.
  - Quyền: thẻ `huylui` chỉ vai **Quản lý** (`CARD_ROLES`); năm method `sx.api.huy_lui.danh_sach / tim / xem / lam_mo /
    lam_khoa` đều `guard_card("huylui")` ở dòng đầu; hai method ghi chỉ nhận POST. Ghi bằng `ignore_permissions` sau
    cổng: quản lý không cần quyền Desk huỷ phiếu kiểm kê.
- **Không làm**: không gỡ / tạo lại hoá đơn điện tử; không tự Amend hoá đơn (sửa gì là việc người bán, trên Desk).
- **Giới hạn**:
  - Giữa HUỶ và KHOÁ LẠI **đừng bán / chuyển các lô của hoá đơn** (thẻ nhắc bằng ô đỏ ở danh sách chờ khoá).
  - ERPNext *Stock Settings → Role Allowed to Create/Edit Back-dated Transactions*: nếu đặt vai mà người quản lý không
    có, phiếu nhập tạm / phiếu kiểm kê lập lại (ghi lùi) bị chặn → báo lỗi, đã quay lui.
- **Mã**: `sx/api/huy_lui.py` (khối "TRÊN WEB": `danh_sach`, `tim`, `xem`, `lam_mo`, `lam_khoa`, `_cho_khoa`),
  `sx/config/roles.py` (`huylui`), `sx/public/sx/cards/huylui.js`, `shell.js` (`CARD_PATHS`), `views/quanly.js`
  (`COT_PHAI`). Build **sx-181**.
- **Test**: `test-huylui.py` (**100**, thêm cho web: cả 5 method chặn người không phải quản lý trên hoá đơn hợp lệ
  trước khi đọc gì; tìm theo số / tên khách, cắt khoảng trắng, mới nhất trước, bỏ hoá đơn không trừ kho / đã huỷ, tổng
  tiền đổi được sang JSON; xem chuyển bước mở → khoá → mở; danh sách chờ khoá vào / ra đúng lúc, chứng từ đọc lỗi vẫn
  bày; hoá đơn sửa nháp; thẻ chỉ của Quản lý) + `test-huylui.mjs` (**42**, Chromium thật 360px: xem trước không gọi
  làm, hai bước xác nhận, Quay lại không làm, lỗi đã quay lui không báo "đã huỷ" và giữ nút, lỗi mạng giữ hộp xác
  nhận, huỷ xong vẽ lại danh sách chờ khoá + thẻ tự mở, khoá xong hết chờ, phiếu giao hàng gửi đúng loại + link Desk
  `delivery-note`, chữ HTML trong tên khách / mã lô / lỗi để nguyên). **Thử phá: 55/55 kiểu phá đều làm test đỏ.**
- **Chưa thử trên bench thật** — như D259, cộng: lọc `or_filters` theo số / tên khách của `frappe.get_all`.
- **Deploy**: `git pull` → `bench restart` → tải lại trang (không migrate, không `bench build`).

## Huỷ hoá đơn bị phiếu kiểm kê (Stock Reconciliation) ghi sau khoá — lệnh bench hai bước (D259)

- **Hỏi**: huỷ hoá đơn bán → *"Since the stock reconciliation exists for future dates, cancel it first…"*
  (TLT-HSD180927 in MAT-RECO-2026-00038); huỷ phiếu kiểm kê đó → *"Batch No TLT-HSD180927 … has negative stock of
  quantity -40.0 in the warehouse Thành phẩm - HGC"*. "Bắt buộc phải huỷ hoá đơn làm lại."
- **Vì sao** (đọc mã ERPNext v16): phiếu Stock Reconciliation chốt cứng số của lô tại giờ của nó (= số đếm). Mọi
  chứng từ ghi lùi trước nó trên cùng lô, cùng kho — kể cả huỷ — bị chặn (`SerialandBatchBundle.
  check_future_entries_exists`). Huỷ phiếu kiểm kê thì bỏ phần nó đã cộng vào lô, mà sau đó đã bán tiếp theo số đếm →
  âm. Phiếu kiểm kê trên Desk; kiểm kê của app ghi bằng Stock Entry nên không khoá kiểu này.
- **Dùng** — trên web: thẻ **"Huỷ hoá đơn bị kiểm kê khoá"** ở màn Quản lý (D260, cùng hai bước). Bằng bench — mỗi
  bước chạy KHÔNG có `'chay': 1` để xem trước (không ghi gì), rồi thêm `'chay': 1` để làm thật:
  1. `bench --site <site> execute sx.api.huy_lui.mo --kwargs "{'hoa_don': '<số hoá đơn>'}"` — **mở**: với mỗi phiếu
     kiểm kê chặn (tìm cả chuỗi: phiếu kiểm kê ghi sau trên lô của phiếu đó cũng phải huỷ trước), từ mới tới cũ: phiếu
     **nhập tạm** đúng phần phiếu đã cộng vào từng lô / mã, ghi 1 giây sau giờ phiếu → huỷ phiếu kiểm kê; cuối cùng
     **huỷ hoá đơn**. Số đếm của từng phiếu ghi vào một bình luận trên hoá đơn (kèm lệnh bước khoá).
  2. Trên Desk: **Amend** hoá đơn → sửa → **Submit**, giữ lô cũ (lô khác mà có phiếu kiểm kê ghi sau thì vẫn bị
     chặn). Không làm lại hoá đơn thì bỏ qua.
  3. `bench --site <site> execute sx.api.huy_lui.khoa --kwargs "{'hoa_don': '<số hoá đơn>'}"` — **khoá lại**: từ cũ tới
     mới, lập lại từng phiếu kiểm kê (Amend → `<tên>-1`) ĐÚNG giờ cũ, ĐÚNG số đếm cũ, giá cũ, rồi huỷ phiếu nhập tạm.
  Phiếu giao hàng: thêm `'loai': 'Delivery Note'`.
- **Luật**:
  - Số đếm là hàng thật lúc đếm → sau khoá, **tồn từ giờ kiểm kê trở đi y như trước**. Chỉ phần chênh kiểm kê (số sổ
    lúc đó, giá trị điều chỉnh kho) tính lại theo hoá đơn đã sửa. Hàng của hoá đơn huỷ mà chưa hề rời kho (người đếm
    đã đếm nó) thì phần chênh nhỏ lại đúng bằng số đó — không bị cộng hai lần.
  - Mỗi bước **một lần, cả hoặc không**: lỗi ở đâu (hoá đơn đã thanh toán, kỳ kế toán đã khoá, phiếu nào đó không huỷ
    được…) thì quay lui hết, báo lỗi, không ghi gì; sửa xong chạy lại.
  - Phiếu kiểm kê lập lại mà mọi dòng khớp sổ (hoá đơn huỷ đúng phần chênh, không làm lại) → ERPNext không nhận phiếu
    rỗng → không lập lại, chỉ huỷ nhập tạm. Đã có người Amend phiếu kiểm kê tay → giữ phiếu đó, không lập thêm.
  - Hoá đơn sửa còn **nháp** → không khoá (khoá xong không ghi lùi trước phiếu kiểm kê được nữa): Submit hoặc xoá
    nháp trước. Chạy lại bước nào cũng an toàn (đã xong thì báo, không ghi thêm).
  - `mo` / `khoa` không có `@frappe.whitelist` — chỉ chạy bằng bench (bản web: method riêng có cổng quyền, D260). Hàm không bao giờ ném lỗi ra: `bench execute` gặp lỗi sẽ
    **gọi lại hàm lần nữa** (đọc mã `frappe/commands/utils.py`).
- **Không làm** (chỉ báo): hoá đơn nháp / đã huỷ / không tick Update Stock / không có dòng lô / không có phiếu kiểm kê
  nào ghi sau (huỷ bình thường); hoá đơn gộp từ POS (huỷ phiếu đóng ca); phiếu kiểm kê loại *Adjustment Entry*; mã có
  số serial. Không đụng hoá đơn điện tử (huỷ / điều chỉnh bên nhà cung cấp hoá đơn điện tử là việc riêng).
- **Giới hạn**:
  - **Giữa bước 1 và bước 3** các lô trong danh sách có thêm phần nhập tạm (lô mà phiếu kiểm kê đã trừ bớt thì có thêm
    phần đó): **đừng bán / chuyển chúng** — làm xong hoá đơn mới thì chạy khoá ngay.
  - Ghi lùi trước nhiều chứng từ → ERPNext tính lại giá vốn các chứng từ sau (Repost Item Valuation chạy nền).
  - Bài test chạy trên ERPNext giả viết theo mã v16 (SQL của lệnh chạy thật trên SQLite).
- **Mã**: `sx/api/huy_lui.py` (`mo` / `khoa` in báo cáo; `xu_ly_mo` / `xu_ly_khoa` trả dict; `_chuoi`, `_dong_reco`,
  `_nhap_tam`, `_lap_lai`, `_ghi_nho`).
- **Test**: `test-huylui.py` (**75** — ERPNext giả tái hiện đúng hai lỗi của ca thật; xem trước không ghi; thứ tự
  nhập tạm → huỷ kiểm kê → huỷ hoá đơn; giờ nhập tạm khi phiếu có lẻ giây; hoá đơn sửa nháp chặn khoá; lập lại đúng
  giờ / số đếm / giá / lô; tồn cuối y như trước cả khi làm lại hoá đơn, khi không làm lại, khi phiếu rỗng, với chuỗi 3
  phiếu kiểm kê (gồm phiếu chỉ chạm lô khác); quay lui khi huỷ hoá đơn lỗi, khi huỷ nhập tạm lỗi, khi gửi phiếu lập
  lại lỗi; phiếu đã Amend tay; bỏ dòng đã huỷ / phiếu kiểm kê đã huỷ / cùng giờ / kho khác; phiếu giao hàng; không ném
  lỗi). **Thử phá: 58/58 kiểu phá đều làm test đỏ.**
- **Chưa thử trên bench thật** — nhất là: `amended_from` đặt bằng code cho tên `-1`; dòng phiếu kiểm kê lập lại bằng ô
  `batch_no` (`use_serial_batch_fields`) để ERPNext tự tạo gói lô; giờ ghi sổ có phần lẻ giây; huỷ hoá đơn đã có
  thanh toán (tuỳ thiết lập *Unlink Payment on Cancellation of Invoice*).
- **Deploy**: `git pull` → `bench restart` (không migrate, không `bench build`).

## Dọn lô thành phẩm chưa có HSD: nút DỌN LÔ ĐÃ HẾT HÀNG, lô tồn cũ đứng ngoài (D258)

- **Hỏi**: "app sx dọn lô không có hạn sử dụng thế nào" → "viết code dọn lô cho tao".
- **Dùng**: thẻ *Lô cũ chưa có HSD* (màn Nhập kho + Quản lý) có thêm nút **DỌN LÔ ĐÃ HẾT HÀNG** (hiện khi còn lô đã
  hết hàng chưa có HSD). Bấm → cửa sổ **xem trước**, chưa ghi gì, chia lô chưa có HSD thành 5 nhóm:
  - **Sẽ ghi HSD ước tính** — lô đã bán hết ở MỌI kho và mã có khai hạn dùng. Mỗi dòng: `NSX (hoặc nhập) dd/mm/yyyy →
    HSD dd/mm/yyyy`. Ngay dưới nhóm là nút **DỌN n LÔ** → hai bước xác nhận → ghi.
  - **Không dọn được: mã chưa khai hạn dùng** — khai hạn dùng (Sản phẩm tự công bố) rồi dọn lại, hoặc nhập HSD tay.
  - **Để nguyên: còn hàng** — kể kho + số còn. Hàng còn thì đếm theo HSD in trên hộp (Kiểm kê kho thành phẩm — D154),
    hoặc soát bao bì rồi GHI HSD như trước.
  - **Để nguyên: sổ đang âm** — lô âm ở một kho là sổ lệch; sửa sổ trước.
  - **Để nguyên: lô tồn cũ** (`…-TONCU`).
  Mỗi nhóm vẽ 30 dòng đầu + "… và n lô nữa"; tiêu đề và nút đếm đủ.
- **Luật**:
  - **Chỉ dọn lô đã hết hàng.** Lô không còn hộp nào để soát bao bì, HSD chỉ còn để truy xuất khách đã mua → ước tính
    `NSX + hạn dùng của mã` (lô không có NSX thì lấy ngày tạo lô) là số tốt nhất có được. Lô còn hàng KHÔNG ước tính:
    một lô cũ có thể chứa hộp nhiều HSD, ghi một HSD cho cả lô là sai (D154).
  - **"Hết hàng" = sổ kho** (`ton_cac_lo`: Stock Ledger + Serial and Batch Bundle) bằng 0 ở mọi kho **và** ô `batch_qty`
    của lô không dương. Hai số lệch nhau (sổ kho hết mà `batch_qty` còn) → coi là còn hàng, dòng ghi *còn sổ lô n*.
    Âm ở bất kỳ kho nào → nhóm sổ âm, kể cả khi tổng các kho bằng 0.
  - **Ghi rõ là ước tính**: `Batch.description` được nối thêm một dòng *"HSD ước tính lúc dọn lô dd/mm/yyyy (người
    bấm): NSX|ngày nhập dd/mm/yyyy + hạn dùng của mã — lô đã hết hàng, không còn hộp để soát theo bao bì."* Ghi chú cũ
    của lô giữ nguyên.
  - **Tính lại lúc bấm**: `don` không nhận danh sách lô từ trình duyệt — máy chủ phân loại lại; lô vừa có hàng trở lại
    (khách trả, chuyển kho) giữa lúc xem và lúc bấm thì không bị ghi. Không lô nào được ghi → báo lỗi, không báo "đã ghi".
  - **Không dính mức 500 dòng** của danh sách trên thẻ: dọn làm hết mọi lô đã hết hàng trong một lần bấm.
  - **Lô tồn cũ `…-TONCU`** (D191 — hàng chưa rõ HSD ở cửa hàng / xưởng lúc mã bật lô; `la_lo_ton_cu`, kể cả đuôi
    `-2`, `-3`): **cố ý không có HSD** — lẫn nhiều HSD, còn được dùng lại để nhận hàng chưa rõ HSD; ghi một HSD thì tới
    ngày đó ERPNext coi cả lô hết hạn. Từ bản này lô tồn cũ **không còn nằm trong thẻ** (trước đây thẻ liệt kê nó kèm
    HSD gợi ý, bấm GHI HSD là ghi mất — lỗi đã sửa), `dat_hsd` từ chối kèm lý do, dọn không đụng. Thẻ có một dòng nói
    còn bao nhiêu lô tồn cũ đang có hàng và vì sao chúng không ở đây.
  - **Quyền**: như thẻ (`lohsd` — Thủ kho, Quản lý); `guard_card` ở dòng đầu cả `don_xem` lẫn `don`.
- **Không làm**: không xoá / vô hiệu lô nào; không đụng tồn kho, không sinh chứng từ; không tự ghi HSD cho lô còn hàng;
  không ghi đè HSD đã có; không chạy tự động theo lịch (phải có người xem trước rồi bấm).
- **Giới hạn**:
  - HSD ghi ra là **ước tính** — lô thật có thể in HSD khác vài ngày. Gỡ: xoá ô *Expiry Date* của lô trong Desk (dòng
    ghi chú trên lô cho biết lô nào do dọn mà có).
  - Số *"n lô đã hết hàng"* trên thẻ đếm theo `batch_qty`; dọn xét theo sổ kho. Hai số có thể lệch (lô lệch sổ, lô mã
    chưa khai hạn dùng) nên nút trên thẻ không ghi số — số đúng nằm trong cửa sổ xem trước.
  - Lô có HSD ước tính đã qua vẫn được ghi (lô cũ từ năm trước). Sau đó lô ấy như mọi lô quá hạn khác của ERPNext
    (`StockController.validate_serialized_batch`, đã đọc mã v16): chứng từ **trả hàng** (số âm) vào lô vẫn được; Stock
    Entry xuất / chuyển kho vẫn được; còn dòng số dương ở chứng từ khác (bán, nhập thường) bị chặn *"The batch … has
    already expired"*. Hàng trả về một lô đã dọn muốn bán lại thì phải kiểm kê sang lô đúng HSD.
  - Bài test trình duyệt dùng máy chủ giả; bộ ô máy chủ trả (`batch,item,ten,dvt,nsx,co_nsx,hsd,kho`) do
    `test-lohsd.py` khoá.
- **Mã**: `sx/api/lohsd.py` (`_phan_loai`, `don_xem`, `don`; `_lo_trong` / `danh_sach` / `dat_hsd` bỏ lô tồn cũ),
  `sx/utils.py` (`la_lo_ton_cu`), `sx/public/sx/cards/lohsd.js` (`moDon`). Build **sx-180**.
- **Test**: `test-lohsd.py` (**72** — thêm: tên lô tồn cũ khớp chỗ sinh mã ở `sx_kiem_ke.py`, 5 nhóm phân loại, sổ
  kho lệch `batch_qty`, xem trước không ghi, người không có quyền bị chặn trên dữ liệu hợp lệ, tính lại lúc bấm, ghi
  chú nối thêm, bấm lần hai không ghi lại, 620 lô, site không có mã thành phẩm không hỏi bảng Batch),
  `test-donlo.mjs` (**28**, Chromium thật — nút chỉ hiện khi có lô hết hàng, 5 nhóm đúng chữ, nút đếm đúng nhóm
  sẽ ghi và đứng ngay dưới nhóm đó, hai bước xác nhận, lỗi máy chủ giữ nguyên cửa sổ, dọn xong thẻ vẽ lại vẫn mở,
  máy chủ ghi 0 lô → báo lỗi, tên / mã lô / tên kho chứa HTML không chèn, 620 lô cắt 30 dòng, 360px không tràn).
  **Thử phá: 64/64 kiểu phá đều làm test đỏ** (bỏ cổng quyền, dọn lô còn hàng / lô âm / lô tồn cũ / lô nguyên liệu /
  lô đã có HSD, không ghi dấu ước tính, đè ghi chú cũ, xem trước đã ghi, bấm một lần là ghi, không tải lại thẻ…).
- **Chưa thử trên bench thật** — nhất là `ton_cac_lo` trên dữ liệu thật có lô chỉ nằm trong Serial and Batch Bundle,
  và thời gian chạy khi có vài nghìn lô (mỗi lô một lệnh ghi).
- **Deploy**: `git pull` → `bench restart` (không migrate, không `bench build`).

## Tài khoản xưởng: chọn từ nhân viên, tạo nhiều người một lượt, link đăng nhập một chạm gửi Zalo — như bên ns (D257)

- **Hỏi**: "Phần sx làm cấp tài khoản như bên ns ấy cho dễ dùng."
- **Dùng**: `/sx → Quản lý → Tài khoản portal`:
  - **Danh sách**: lọc bằng 4 nút có số đếm (*Tất cả · Đang dùng · Chưa vào lần nào · Đã khoá*), ô tìm gõ không dấu
    theo tên / số điện thoại / mã nhân viên, 30 dòng một lượt (*Xem thêm*). Mỗi dòng: tên, số, vai, lần vào cuối.
  - **+ TẠO → Chọn từ nhân viên**: chọn vai, tick một hay nhiều người đang làm (họ tên + số điện thoại lấy từ hồ sơ),
    bấm **TẠO n TÀI KHOẢN**. Người chọn được đứng trước; người không chọn được vẫn hiện kèm lý do (*chưa có số điện
    thoại*, *số đang là tài khoản khác*…). Người đã có tài khoản xưởng chỉ hiện khi gõ tìm. Một người lỗi không làm mất
    kết quả của người khác — màn kết quả ghi tên + lý do từng người chưa tạo được.
  - **+ TẠO → Nhập số điện thoại**: cho người không có hồ sơ nhân viên (thời vụ, bảo vệ thuê ngoài) — như trước.
  - **Người đã có tài khoản xem phiếu lương** (app ns): không tạo tài khoản thứ hai — app hỏi lại rồi **gắn thêm vai
    xưởng** vào chính tài khoản đó, mật khẩu giữ nguyên. Dòng của họ có nhãn *+ xem lương*.
  - **🔗 LINK**: hiện mã QR + link đăng nhập của người đó — **Sao chép link**, **Gửi qua Zalo…** (điện thoại), **In thẻ**.
    Bấm lại lúc nào cũng ra ĐÚNG link đó; màn ghi link đã được dùng mấy lần, lần cuối khi nào. **Đổi link** khi gửi
    nhầm: link cũ chết ngay, mọi máy của người đó bị đăng xuất, mật khẩu giữ nguyên.
  - **⋯**: *Cấp lại mật khẩu* (mật khẩu mới + link mới + đăng xuất mọi máy) · *Đổi vai trò* (một người giữ được nhiều
    vai) · *Khoá / Mở khoá* · *Gỡ khỏi xưởng* (chỉ cho tài khoản còn dùng việc khác, vd xem lương: bỏ vai xưởng, tài
    khoản vẫn sống).
  - **Người nhận** bấm link hoặc quét QR → vào thẳng `/sx`, không gõ gì, dùng được nhiều lần. Máy đó đang đăng nhập tài
    khoản KHÁC thì trang hỏi trước: *Đăng xuất và vào tài khoản này* / *Không — giữ tài khoản đang dùng*.
- **Luật**:
  - **Ai có link một chạm**: tài khoản giữ ít nhất một vai ở xưởng và KHÔNG giữ vai nào ngoài (vai xưởng + vai xem
    phiếu lương). **Quản lý, System Manager, tài khoản kiêm vai kế toán / kho ERPNext / vai riêng của site → không có
    link**: vẫn mật khẩu + mã QR MỘT lần 14 ngày như trước. Lý do: link nằm trong tin Zalo lâu dài, lọt ra thì thiệt
    hại phải dừng ở việc của một người thợ. Kiểm ở HAI chỗ — lúc cấp và lúc bấm link — nên thêm vai Quản lý cho một
    người thì link đã gửi của họ chết theo.
  - **Lưu**: bảng `SX Ma Dang Nhap` giữ BĂM của mã (để tra) + bản mã hoá (ô Password, nằm ở `__Auth`) để quản lý xem
    lại đúng link cũ. Mã gốc không nằm trên bản ghi.
  - **Không đăng nhập bằng GET**: trang `/vao` chỉ là khung; JavaScript của trang mới POST mã về
    `sx.api.dangnhap.vao`. Ô xem trước link của Zalo / Facebook tải trang mà không chạy JS nên không đăng nhập ai,
    không đốt mã. Đăng nhập xong trang thay địa chỉ (`location.replace`) — bấm Back không quay lại trang có mã.
  - **Khoá**: đăng xuất mọi máy, huỷ mã QR một lần; link lâu dài giữ nguyên nhưng không vào được — mở khoá là dùng tiếp
    link cũ, không phải gửi lại.
  - **Gắn vai vào tài khoản sẵn có**: CHỈ tài khoản xem phiếu lương của công nhân (đúng một loại vai `NS Cong Nhan`,
    đang bật), và phải xác nhận. Tài khoản kế toán, tài khoản không vai của portal khác, tài khoản đang khoá → từ chối
    kèm lý do, làm trong Desk. (Gắn được vào tài khoản bất kỳ là một cửa chiếm tài khoản: gắn vai xưởng → thành
    "tài khoản của app" → Cấp lại mật khẩu.)
  - **Không tự khoá / tự đổi vai / tự gỡ chính mình**; tài khoản System Manager của người khác không sửa được từ màn
    này (dòng ghi *sửa trong Desk*, không có nút). Đổi vai phải còn ít nhất một vai.
  - **Tài khoản nhận vai theo Hồ sơ vai trò (Role Profile)**: Frappe tự đặt lại vai theo hồ sơ mỗi lần lưu, nên app
    kiểm lại sau khi đổi và báo *"đổi trong Desk (User → Role Profile)"* thay vì báo xong cho việc chưa xảy ra.
  - **Site chưa migrate** (bảng chưa có ô mới): mọi thứ chạy như trước D257 — không nút Link, thẻ in QR một lần.
- **Không làm**: không tạo / sửa hồ sơ nhân viên; không ghi gì vào `Employee` (chỉ đọc tên, số, bộ phận, ô tài khoản
  xem lương `ns_tai_khoan` nếu site có); không gửi Zalo / SMS thay người (chỉ mở bảng chia sẻ của điện thoại); không
  xoá tài khoản (chỉ Khoá hoặc Gỡ); không giữ đăng nhập bằng khoá lưu trên máy như trang lương của ns — phiên Frappe
  hết hạn thì bấm lại link.
- **Giới hạn**:
  - **Link = chìa khoá**: ai có link là vào được tài khoản đó. Gửi riêng từng người, đừng thả vào nhóm chung; lộ thì
    *Đổi link*.
  - Gắn vai xưởng vào tài khoản xem lương xong thì **link xem lương của ns đã gửi trước đó hết dùng** (ns chỉ cấp link
    cho tài khoản riêng của nó). Người đó vẫn xem lương được sau khi đăng nhập bằng link xưởng hoặc mật khẩu.
  - Luật cũ giữ nguyên, chưa siết: tài khoản có vai xưởng KIÊM vai Desk khác (không phải System Manager) vẫn bị quản lý
    xưởng *Cấp lại mật khẩu* / *Khoá* được từ màn này — đã vậy từ D81.
  - Frappe chặn tạo quá 60 tài khoản một giờ (`throttle_user_limit`) — lượt tạo hàng loạt quá số đó sẽ báo lỗi ở
    người thứ 61, tạo tiếp sau.
  - `sx.api.dangnhap.vao` giới hạn 120 lượt / 10 phút cho mỗi địa chỉ mạng (cả xưởng chung một wifi là chung một địa
    chỉ) — quá thì trang bảo đợi vài phút.
  - Bản giả Frappe trong test không có: cookie thật, trình duyệt trong Zalo, `encryption_key`, hàng đợi phiên Redis.
- **Mã**: `sx/api/nguoidung.py` (`duoc_link`, `cap_link`, `tim_ma`, `ghi_dung`, `_khong_gan`, `_nhan_vien`, `_dat_vai`;
  method `danh_sach`, `tao_user(employee=, xac_nhan=)`, `link`, `doi_link`, `cap_lai`, `bat_tat`, `doi_vai_tro`, `go`),
  `sx/api/dangnhap.py` (`vao` — method duy nhất của app cho khách gọi, cổng là chính mã), `sx/www/vao.py` + `vao.html`,
  DocType `SX Ma Dang Nhap` (+ `lau_dai`, `ma`, `so_lan`, `lan_cuoi`), `sx/public/sx/cards/nguoidung.js`,
  `lib/inthe.js` (thẻ in ghi *dùng được nhiều lần* / *MỘT lần*), `shell.css`. Build **sx-179**.
- **Test**: `test-nguoidung.py` (**188** — chạy API thật trên bản giả Frappe: ai được link, vòng đời link, gắn vai,
  đổi vai, gỡ, cửa đăng nhập, 11 lối × 4 người không phải quản lý trên đích hợp lệ), `test-nguoidung.mjs` (**105** —
  Chromium thật gọi API Python thật qua `server-nguoidung.py`: nút theo loại tài khoản, lọc / tìm, link → người nhận vào
  đúng tài khoản, tick nhiều người, một người lỗi, gắn có hỏi lại, đổi vai, khoá / mở, cấp lại, gỡ, trang `/vao` hỏi
  trước khi đổi tài khoản, mã sai / hết lượt / mất mạng, chữ lạ không thành HTML, 360px không tràn), `test-quyen.py`
  (method cho khách phải nằm trong danh sách đóng và có cổng riêng), `test-inthe.mjs`. Thử phá **172 kiểu**: vòng đầu bắt 162/170, 8 ca lọt (tự cấp lại của System Manager, ô tài khoản xem lương không số / trỏ vào tài khoản đã xoá, link lâu dài lỡ có hạn, mã dài, thiếu mã vẫn gọi máy chủ, bấm Link ở dòng đang lọc, nút của chính System Manager) → thêm bài test, nay **172/172** bị bắt.
- **Chưa thử trên bench thật** — nhất là: bấm link trong trình duyệt của Zalo (cookie), `login_as` + CSRF khi máy đang
  có phiên, ô Password mã hoá của `SX Ma Dang Nhap`, `clear_sessions`.
- **Deploy** (CÓ migrate — DocType thêm ô):

  ```bash
  cd ~/frappe-bench/apps/sx && git pull && cd ~/frappe-bench
  ```

  ```bash
  bench --site <site> migrate
  ```

  ```bash
  bench restart
  ```

  Quên migrate thì màn vẫn chạy kiểu cũ (không có nút 🔗 LINK). Thử sau deploy: mở Tài khoản portal → bấm 🔗 LINK ở một
  QC → chép link → mở bằng cửa sổ ẩn danh → phải vào thẳng `/sx` bằng tài khoản QC đó.

## `/qlsx` — "Đã vào hộp, chưa nhập kho" xem theo khoảng thời gian, mặc định Tháng này (D256)

- **Hỏi**: mục *Đã vào hộp, chưa nhập kho* ở `/qlsx` cho xem theo khoảng thời gian; mặc định là **Tháng này**.
- **Dùng**: `/qlsx → Nhập kho`, thẻ *Đã vào hộp, chưa nhập kho*:
  - Ba nút bấm sẵn: **Tháng này** (mồng 1 → hôm nay, mặc định) · **Tháng trước** (trọn tháng) · **30 ngày** (30 ngày
    tới hôm nay — đúng con số màn Nhập kho của thủ kho ở `/sx`).
  - Hai ô **Từ ngày / Đến ngày** để tự chọn; đổi một ô là số tải lại ngay. Chọn ngược (từ sau đến) thì báo tại chỗ,
    không gọi máy chủ, số đang xem giữ nguyên. Không chọn được ngày tương lai; tối đa **366 ngày** một lần.
  - Thẻ **luôn hiện** — khoảng không còn mã nào thì ghi rõ *"Không có mã nào vào hộp trong … mà chưa nhập kho"* (trước
    D256 thẻ biến mất khi hết hàng kẹt, nay phải còn để đổi khoảng). Danh sách mở sẵn khi ≤ 10 mã.
  - Khoảng đang xem nằm trên địa chỉ (`#/nhap-kho?tu=2026-11-01&den=2026-11-30`): bấm ngày khác trên lịch, đổi tháng,
    bấm 🔄 Nạp dữ liệu, tải lại trang hay gửi link cho người khác đều giữ nguyên khoảng. "Tháng này" thì địa chỉ không
    mang ngày — sang tháng sau mở lại vẫn là tháng đang chạy.
- **Tổng quan** (thẻ Nhập kho + dòng "Cần xem") cũng tính theo **tháng này** — cùng con số với mặc định của màn Nhập
  kho; lời báo ghi rõ *"… vào hộp tháng này mà chưa nhập kho"*. Tổng quan không có nút đổi khoảng.
- **Luật**:
  - Con số = hộp QC **chấm trong khoảng** − số thủ kho **đã nhận từ ngày đầu khoảng TỚI NAY** (không dừng ở ngày cuối
    khoảng). Vì thế "Tháng trước" trả lời câu *"hàng chấm tháng trước đến giờ còn kẹt bao nhiêu"* — hàng chấm 20/11 mà
    06/12 mới nhập kho thì **không** còn là "chưa nhập". Đây vẫn là hàm `khotp.tran_con_lai` của màn Nhập kho, không
    tính lại ở `/qlsx`.
  - Khoảng xem **không** đi theo tháng đang lật trên lịch (lịch là số đã nhập; đây là việc còn kẹt).
  - Khoảng sai (ngày bậy, từ sau đến, dài quá 366 ngày) → máy chủ **dừng và nói rõ**, không lặng lẽ đổi sang khoảng
    khác. Địa chỉ gõ tay sai thì trình duyệt tự về Tháng này, không trắng màn.
- **Cần biết khi đọc số**:
  - **Đầu tháng**, mặc định "Tháng này" chỉ có vài ngày: hàng chấm cuối tháng trước chưa nhập **không hiện** ở mặc định
    và ở Tổng quan — bấm «30 ngày» hoặc «Tháng trước» để thấy.
  - Hàng chấm **trước** ngày đầu khoảng mà nhập kho **trong** khoảng vẫn bị trừ vào số của khoảng (hàm chỉ biết "nhận
    từ ngày đầu khoảng trở đi", không biết phiếu nhập thuộc mẻ chấm nào) → con số của khoảng ngắn có thể **thấp hơn
    thật**. Khoảng rộng hơn thì đỡ lệch. Màn của thủ kho (30 ngày) cũng chịu đúng giới hạn này từ trước.
  - Mặc định của `/qlsx` (tháng này) **khác** màn Nhập kho của thủ kho ở `/sx` (30 ngày) — hai số chỉ trùng khi bấm
    «30 ngày».
- **Không làm**: không đổi màn Nhập kho của thủ kho ở `/sx`; không nhớ khoảng đã chọn giữa các lần mở (mở lại là Tháng
  này, trừ khi mở bằng địa chỉ có khoảng); Tổng quan không chọn khoảng.
- **Mã**: `sx/api/qlsx.py` (`nhap_kho_thang(nam, thang, tu=None, den=None)`, `_khoang_chua_nhap`, `_chua_nhap(tu, den)`,
  `SO_NGAY_CHO_NHAP_TOI_DA`), `sx/public/sx/qlsx/views/nhapkho.js` (`theChuaNhap`, `khoangSan`, `khoangCua`),
  `qlsx/chung.js` (`congNgay`, `dauThang`, `soNgay`), `qlsx.css`. Build portal lên **qlsx-2** (đổi JS/CSS — máy đang mở
  bản cũ sẽ tự báo và tải lại).
- **Test**: `test-qlsx.py` (**179**: mặc định tháng này, 30 ngày, tháng trước rỗng, một ngày, thiếu một đầu, không theo
  tháng trên lịch, từ sau đến, ngày bậy, 366 / 367 ngày, chưa qua cổng thì không hỏi kho), `test-qlsx.mjs` (**191**:
  nút bấm sẵn, tự chọn ngày, báo lỗi tại chỗ không gọi máy chủ, giữ khoảng khi đổi ngày / nạp lại / mở bằng địa chỉ,
  địa chỉ hỏng, không tính được, khoảng vắt năm ghi kèm năm, 360px không tràn). Thử phá **33/33** bị bắt.
- **Giới hạn**: bản giả của `khotp.tran_con_lai` trong test tính "chấm trong khoảng − nhận từ đầu khoảng" nhưng không có
  mốc tính nợ (D230), hàng Tết… — luật thật có test riêng ở thẻ Nhập kho. Ô ngày là ô chọn ngày của trình duyệt: hiện
  ngày / tháng theo ngôn ngữ máy người dùng.
- **Chưa thử trên bench thật.** **Deploy**: `git pull` → `bench restart` (không migrate; chưa deploy D254 thì thêm
  `bench --site <site> clear-website-cache`). Build **qlsx-2**, `/sx` giữ **sx-178**.

## Thủ kho xem được `/qlsx` — theo vai hoặc theo hồ sơ vai trò "Thủ kho" (D255)

- **Hỏi**: cấp thêm quyền cho hồ sơ vai trò (Role Profile) **Thủ kho** xem màn `/qlsx`.
- **Dùng**: người là thủ kho mở `<site>/qlsx` là vào — thấy đủ bốn màn như quản lý sản xuất (Tổng quan, Ghi hộp, Nhập
  kho, **Lương**). Vẫn **chỉ đọc**: duyệt phiếu nhập kho vẫn làm ở `/sx → Nhập kho`.
- **Luật** — "thủ kho" trên site có thể được gán theo ba cách, **cách nào cũng vào được**:
  1. **Hồ sơ vai trò tên "Thủ kho"** (Desk → User → ô *Role Profiles*). So tên không phân biệt dấu / hoa thường /
     khoảng trắng thừa, nhưng phải **trùng cả tên**: "Thủ kho nguyên liệu" không phải "Thủ kho".
  2. **Vai tự tạo trên site tên "Thủ kho"** (vai này trên site đã có quyền đọc phiếu lương công nhật của app ns).
  3. **Vai của app `SX Thu Kho`** — vai "Thủ kho" gán ở `Quản lý → Tài khoản portal`.
  - Hỏi **vai trước**, không có mới hỏi bảng hồ sơ — người có vai không tốn thêm lượt đọc nào.
  - Luật ẩn lương bộ phận văn phòng (D254) áp cho thủ kho y như người khác.
  - Menu tài khoản của người vào bằng cách 1 / 2 (không giữ vai nào của app) ghi vai "Thủ kho"; lối sang `/sx` chỉ
    hiện khi họ có vai của app.
- **Cần biết**: vào `/qlsx` là thấy **phiếu lương công khoán và công nhật của xưởng** (trừ bộ phận đang ẩn). Không muốn
  thủ kho thấy lương thì phải tách quyền theo màn — chưa làm.
- **Không làm**: không sửa hồ sơ vai trò trên site (không thêm vai vào Role Profile — app chỉ **đọc** xem ai đang mang
  hồ sơ đó); không migrate; thủ kho nguyên liệu (`Warehouse`) không được vào.
- **Thêm hồ sơ / bớt**: sửa `HO_SO_QLSX` và `VAI_QLSX` ở `sx/config/roles.py` rồi `bench restart`.
- **Mã**: `sx/config/roles.py` (`VAI_QLSX` thêm `SX Thu Kho` + "Thủ kho"; `HO_SO_QLSX`), `sx/api/qlsx.py`
  (`ho_so_cua` đọc bảng con `User Role Profile` + ô cũ `role_profile_name` của User — đã đối chiếu
  `frappe/core/doctype/user/user.json` và `role_profile/role_profile.py` bản v16; `duoc_vao`), `sx/www/qlsx.py`.
- **Test**: `test-qlsx.py` (**169** — thêm: ba cách gán đều gọi được cả 7 method, ô cũ gõ "THỦ  KHO", hồ sơ "Thủ kho
  nguyên liệu" / hồ sơ khác bị chặn, rút hồ sơ là hết vào, site thiếu bảng hồ sơ / thiếu ô cũ không nổ, có vai thì
  không hỏi bảng hồ sơ, thủ kho vẫn không mở được phiếu văn phòng, menu ghi đúng vai), `test-qlsx.mjs` (**167** — bốn
  kiểu thủ kho mở trang thật, thấy màn Lương; thủ kho nguyên liệu 403). Thử phá **19/19** bị bắt.
- **Giới hạn**: bộ test dùng Frappe giả — tên bảng `User Role Profile` lấy từ mã nguồn Frappe v16 chứ **chưa chạy trên
  bench thật**. Hồ sơ vừa gán / vừa rút có hiệu lực ngay lần tải trang kế (không cache).
- **Deploy**: `git pull` → `bench restart` (không migrate; chưa deploy D254 thì thêm
  `bench --site <site> clear-website-cache`). Build giữ **qlsx-1** / **sx-178**.

## Portal `/qlsx` — màn chỉ đọc cho quản lý sản xuất: Ghi hộp, Nhập kho, Phiếu lương (D254)

- **Hỏi**: quản lý sản xuất cần **một chỗ riêng** mở ra là nắm được ghi hộp, nhập kho thành phẩm và phiếu lương công
  khoán / công nhật — không phải lần qua các tab nhập liệu của `/sx` hay sang app Nhân sự.
- **Dùng**: mở `<site>/qlsx` (điện thoại hay máy tính). Bốn màn, thanh chuyển ở dưới; góc trên có **🔄 Nạp dữ liệu**
  (lấy số mới, giữ nguyên chỗ đang xem) và menu tài khoản (lối sang `/sx`, Đăng xuất).
  - **Tổng quan** — chọn ngày (‹ › / lịch / *Hôm nay*). Khối **Cần xem**: ngày ghi hộp lỗi đồng bộ lương, phiếu nhập
    kho chờ thủ kho duyệt, mã đã vào hộp mà chưa nhập kho, dòng kho nhận vượt số chấm, dòng ghi hộp 0 đồng chờ đơn giá,
    phiếu lương khoán còn dòng chưa có giá — bấm vào là tới đúng màn. Ba thẻ: Ghi hộp (ngày + luỹ kế tháng), Nhập kho
    (ngày + tháng + hàng chưa nhập), Phiếu lương tháng (khoán / nhật: số phiếu, đã duyệt, thực nhận).
  - **Ghi hộp** — lịch tháng (số hộp từng ngày; chấm đỏ = lỗi đồng bộ lương, viền xanh = đã vào phiếu lương), tổng tháng, bấm một ngày
    ra: theo mã hàng (Tay / Máy), theo người (mở ra từng dòng: sản phẩm, cách làm, số hộp, tiền; giờ làm; ăn ca / ăn
    đêm), công nhật làm ghi hộp (chỉ số hộp, không tính tiền khoán). Dưới cùng: cả tháng theo người và theo mã.
  - **Nhập kho** — phiếu **chờ thủ kho duyệt** (mọi tháng, cũ nhất trước), hàng **đã vào hộp chưa nhập kho**, lịch
    tháng (ngày có phiếu nháp tô vàng), phiếu của ngày (số lập / số đếm từng mã, người lập, người duyệt), tổng theo mã.
  - **Lương** — nút chuyển **Công khoán / Công nhật**, chọn tháng, tổng (số phiếu, đã duyệt, thu nhập, thực nhận), ô
    tìm theo tên (gõ không dấu được), bấm một người mở phiếu: khoán vẽ đúng như công nhân tự xem trên `/sx`; nhật có
    các khoản cộng / trừ, bảng chấm công từng ngày (công, thêm giờ), lỗi phạt.
- **Ai vào được**: `Production Manager`, `SX Quan Ly`, `System Manager`, Administrator (`VAI_QLSX` —
  `sx/config/roles.py`). Cấp cho một người: Desk → User → thêm role **Production Manager**. Người khác mở `/qlsx` gặp
  trang "không có quyền"; chưa đăng nhập thì về trang đăng nhập rồi quay lại. **Từ D255 thủ kho cũng vào được.**
- **Luật**:
  - **Chỉ đọc.** Không nút ghi / duyệt / sửa nào; cả 7 method của `sx/api/qlsx.py` không có lệnh ghi (test soi cây cú
    pháp + so toàn bộ DB trước / sau). Muốn sửa thì sang `/sx` hoặc app Nhân sự.
  - Mỗi method tự chốt quyền ở **dòng đầu** (`_guard_qlsx`) — ẩn màn ở trình duyệt không phải là khoá.
  - **Lương công nhật của bộ phận văn phòng không hiện** — cả trong danh sách lẫn khi gọi thẳng tên phiếu (trả lời y
    như phiếu không tồn tại). Mặc định ẩn bộ phận có chữ "Văn phòng" (không phân biệt dấu / hoa thường). Đổi ở
    `site_config.json`, khoá `sx_qlsx_an_bo_phan`:
    ```bash
    bench --site site1.local set-config -p sx_qlsx_an_bo_phan '["Văn phòng", "Kế toán"]'   # ẩn thêm
    bench --site site1.local set-config -p sx_qlsx_an_bo_phan '[]'                          # hiện hết
    ```
    Màn Lương ghi rõ đang ẩn bộ phận nào để người xem biết tổng **không gồm** các phiếu đó.
  - **Tiền lấy từ chứng từ, không tính lại**: tiền ghi hộp = tiền sản phẩm + tiền giờ như bảng ghi hộp đã lưu (chưa
    nhân hệ số Chủ nhật, chưa cộng ăn ca / chuyên cần — số đó nằm ở phiếu lương); lương = số trên phiếu.
  - Nhập kho: **đã vào kho** chỉ tính phiếu đã duyệt, theo **số đếm** của thủ kho; phiếu nháp hiện riêng là "chờ duyệt".
  - "Đã vào hộp chưa nhập kho" dùng lại đúng hàm của màn Nhập kho (`khotp.tran_con_lai`); việc còn kẹt luôn tính tới
    hôm nay dù đang xem ngày cũ. **Từ D256**: xem theo khoảng thời gian, mặc định **tháng này** (lúc làm D254 là 30
    ngày tính tới hôm nay — nay là nút «30 ngày»).
  - Site **không cài app ns**: mục Công nhật báo "chưa có dữ liệu", các màn khác chạy bình thường (đọc mềm bảng
    `SalaryDay`).
- **Không làm**: không tự làm mới theo giờ (bấm 🔄); không xuất Excel / in; không có lối tắt từ `/sx` sang `/qlsx`
  (gõ thẳng địa chỉ hoặc ghim lên màn hình chính) — `/qlsx` thì có lối sang `/sx`; không có mục sổ sách / QC / sự cố
  (vẫn ở `/sx`).
- **Giới hạn**: tìm tên ở màn Lương lọc trên danh sách tháng đã tải (không hỏi lại máy chủ); phiếu công nhật ẩn theo
  **tên bộ phận ghi trên phiếu** — phiếu không ghi bộ phận thì vẫn hiện; bộ test chạy trên bộ giả Frappe nên hàm
  `khotp.tran_con_lai` và câu SQL đếm nợ được **thay bằng bản giả** (hai hàm đó có test riêng ở thẻ Nhập kho).
- **Mã**: `sx/api/qlsx.py` (7 method: `tong_quan`, `ghi_hop_thang`, `ghi_hop_ngay`, `nhap_kho_thang`,
  `nhap_kho_ngay`, `luong_thang`, `luong_phieu`), `sx/www/qlsx.py` + `qlsx.html` (import map, build **qlsx-1**),
  `sx/public/sx/qlsx/` (`app.js` vỏ + router, `chung.js`, `views/tongquan|ghihop|nhapkho|luong.js`),
  `sx/public/sx/qlsx.css` (tiền tố `sx-q-`). `sx/api/luong.py` tách `doc_thang` / `doc_chi_tiet` (không chốt quyền) để
  `/qlsx` dùng chung phần đọc phiếu khoán — hai method cũ của thẻ Phiếu lương vẫn chốt như trước.
- **Test**: `test-qlsx.py` (**148** — ma trận 19 vai × 7 method, chốt quyền dòng đầu, không ghi, từng con số của ghi
  hộp / nhập kho / lương, ẩn văn phòng kể cả gọi thẳng tên, site không có ns, trang www), `test-qlsx.mjs` (**160**,
  Chromium thật gọi API Python thật: 4 màn ở 360px, nút Nạp dữ liệu — phản hồi cũ về muộn bị bỏ, lỗi thì giữ màn, mất
  mạng; điều hướng, địa chỉ lạ tự tải lại đúng một lần, lệch build báo đỏ, không lời gọi ghi nào, chống chèn mã, bố
  cục 1280px), `test-importmap.py` (kiểm cả hai trang), `test-quyen.py` (thêm `_guard_qlsx`). Thử phá **88/88** bị bắt.
- **Chưa thử trên bench thật.** **Deploy**: `git pull` → `bench --site <site> clear-website-cache` → `bench restart`.
  Không migrate (không đổi DocType); build `/sx` giữ **sx-178**. Bước `clear-website-cache` cần vì `/qlsx` là **trang
  mới**: ai đã thử mở địa chỉ này trước khi deploy thì Frappe còn nhớ "không có trang" trong cache.

## Bỏ người khỏi ngày / xoá ngày khi phiếu lương của họ ĐÃ DUYỆT còn tính ngày đó: dừng, không còn "êm" (D253)

- **Chỗ hở** (nêu ở D250, còn lại sau D252): bỏ một người khỏi bảng ghi hộp — hoặc xoá cả phiếu ngày — trong lúc phiếu
  lương tháng của họ **đang duyệt**: `_go_luong_khoan` chỉ trả một dòng nhật ký *"đã duyệt — KHÔNG gỡ được"* mà **không
  nơi nào đọc** (cả hai chỗ gọi đều bỏ giá trị trả về). Kết quả: bảng không còn người đó nhưng phiếu đã chốt vẫn trả
  tiền ngày ấy, và tên họ rời `salary_products_json` của ngày nên về sau huỷ duyệt cũng không còn dấu để gỡ.
- **Sửa** (`sx/api/chot.py` `_go_luong_khoan`, `sx/api/dongbo.py` `go_het`): phiếu **đang sống** của người sắp bị gỡ mà
  **đã duyệt và còn dòng của ngày đó** (dòng sản phẩm, làm theo giờ, hoặc chỉ dòng ngày / ăn ca) → **dừng**, lời báo nêu
  việc đang làm, tên phiếu, người, ngày và ngày đó đang tính gì: `PL-… (Tên — ngày 20/09: TP-A 5 × 1.000 đ; ăn ca)`
  (tối đa 5 phiếu, còn lại đếm), kèm hai lối ra: **huỷ duyệt** phiếu đó (app Nhân sự → Bảng lương tháng → ↩ Huỷ duyệt)
  rồi làm lại, hoặc **trả lại** ngày đó trên bảng ghi hộp đúng như trên phiếu (khi đó D252 thấy khớp và bỏ qua).
  - Kiểm **hết danh sách trước** rồi mới gỡ người đầu tiên — không có cảnh gỡ được nửa số người rồi mới vấp.
  - **Lưu bảng ghi hộp** (`dong_bo_vaohop`): lỗi nằm trong savepoint của lần đồng bộ → ngày đó báo **lỗi đồng bộ** với
    lời trên, lương / tổng của ngày giữ như trước (người vừa thêm trong cùng lần lưu cũng chưa được ghi nhận); sửa xong
    bấm *Thử lại* hoặc lưu lại bảng.
  - **Xoá phiếu ngày** (`go_het`): kiểm lương **trước khi rút chứng từ kho** (`chi_kiem=True`) — vướng thì việc xoá
    dừng khi chưa rút gì; không vướng mới rút kho rồi gỡ lương như cũ.
  - Phiếu đã duyệt **không có gì** của ngày đó → không có gì để gỡ, không chặn. Phiếu nháp → gỡ như cũ.
- **Đổi hành vi cần biết**: trước D253 hai việc trên luôn "qua" (và để lệch ngầm); nay có thể bị chặn vào cuối tháng,
  sau khi lương đã duyệt. Đó là chủ ý — cùng nguyên tắc với D252: số đã chốt chỉ đổi khi người làm lương huỷ duyệt.
- Test: `test-nogia.py` (hàm gỡ THẬT: +11 — dừng + lời báo, việc đang làm, `chi_kiem`, phiếu không có ngày đó, chỉ dòng
  ăn ca, hai người một nháp một duyệt, 6 phiếu cùng vướng, bản sửa đã duyệt lại), `test-dongbo.py` (+4: đồng bộ báo lỗi +
  lùi trọn; xoá ngày dừng trước khi rút kho; thứ tự kiểm → rút → gỡ) — đột biến **17/17**.
- **Chưa thử trên bench thật.** **Deploy**: `git pull` → `bench restart` (không migrate, build giữ **sx-178**).

## Lưu lại bảng ghi hộp khi có người phiếu lương ĐÃ DUYỆT: ngày không đổi thì bỏ qua người đó (D252)

- **Chỗ vướng** (phát hiện khi làm D251, 08/12/2026): `_phieu_luong_thang` dừng hẳn với **bất kỳ ai** trên bảng có phiếu
  tháng đã duyệt — nên bảng ghi hộp của một ngày chỉ lưu lại được khi **mọi người** làm khoán ngày đó đều đang có phiếu
  nháp. Sửa tay / máy cho **một** người (đã ↩ Huỷ duyệt phiếu của họ) vẫn bị chặn bởi phiếu đã duyệt của những người làm
  cùng ngày → phải huỷ duyệt cả loạt phiếu không liên quan.
- **Sửa** (`sx/api/chot.py`): trước khi tìm / tạo phiếu nháp cho từng người, `_khop_phieu_da_duyet` xét phiếu **đã duyệt**
  của đúng người + tháng + năm:
  - không có → lối thường (ghi vào phiếu nháp);
  - có, và ngày đang lưu **giống hệt** ngày đó trên phiếu → **bỏ qua người này**, không đụng phiếu; tên phiếu vẫn nằm
    trong `salary_products_json` của ngày (không thì người đó bị coi là đã rời ngày và đi vào nhánh "gỡ");
  - có, mà **khác** → dừng cả lần lưu như trước, nay **nêu chỗ khác** (*phiếu → bảng*): `SEN · Máy: 50 × 1.000 đ → 60 ×
    1.000 đ; ăn ca: 1 → 0` (tối đa 4 chỗ, còn lại đếm), kèm tên phiếu, tên người, ngày, và chỗ huỷ duyệt.
- **"Giống hệt" là so những gì `_thay_ngay` sẽ ghi**: từng (mã, cách làm) → số lượng + đơn giá (bảng tách dòng 30 + 20
  được gộp trước khi so; dòng 0 hộp không tính); các dòng làm theo giờ (số giờ, đơn giá / giờ); ăn ca, ăn đêm. Không phụ
  thuộc thứ tự dòng; lệch < 1e-6 không tính. Phiếu đã duyệt có **dòng nhập tay** của ngày đó (thêm mã, hoặc một dòng
  trùng mã + cách làm) thì **không khớp** — lưu lại sẽ xoá dòng đó nên phải dừng.
- **Hệ quả cần biết**: bảng ghi hộp **tra lại đơn giá mỗi lần lưu**. Nếu bảng đơn giá đã đổi cho mã mà người đã duyệt
  làm trong ngày, lần lưu sẽ dừng với lời báo `… 50 × 1.000 đ → 50 × 1.200 đ` — đúng ý: số trên bảng sắp lệch số đã
  chốt. Khi đó hoặc huỷ duyệt phiếu ấy (để nhận giá mới), hoặc giữ nguyên bảng ngày đó.
- **Không đổi**: phiếu đã duyệt vẫn **không bao giờ** bị sửa qua lối này; `_phieu_luong_thang` giữ nguyên (vẫn dừng nếu
  còn gọi tới với phiếu đã duyệt). Việc **bỏ hẳn một người** khỏi ngày trong lúc phiếu họ đang duyệt: lúc làm D252 còn
  để lệch ngầm — đã chặn ở **D253**.
- Test `scripts/test-luongduyet.py` (32 kiểm: hàm THẬT của `chot.py` + controller `SXPhieuLuong` thật — sửa người còn
  nháp khi người khác đã duyệt; mười kiểu khác nhau đều dừng kèm lời tả; dòng nhập tay; tháng / năm khác, phiếu đã huỷ
  duyệt để sửa; hàm so) — đã vào `scripts/verify.sh`; đột biến **30/30**. `test-giocong.py` tiêm hàm mới ở dạng "không
  có phiếu đã duyệt".
- **Chưa thử trên bench thật.** **Deploy**: `git pull` → `bench restart` (không migrate, build giữ **sx-178**).

## Tính lại giá phiếu lương khoán NHÁP theo bảng đơn giá — có xem trước (D251)

- **Hỏi** (08/12/2026): *"Khi sửa đơn giá, phiếu lương nháp có tự cập nhật theo bảng giá mới không?"* — **Không**, và cố
  ý: giá chốt vào bảng ghi hộp lúc lưu ngày đó, sửa bảng đơn giá chỉ ảnh hưởng những lần lưu **sau** (docstring `SX Bang
  Don Gia`). Muốn đổi giá một mã cho cả tháng phải mở lại từng ngày có mã đó. → *"làm thêm cho tôi nút đó"*.
- **Nút ở đâu**: app Nhân sự (ns) → Bảng lương tháng → tab Công khoán → **💱 Tính lại giá** (chỉ quản trị viên). Bên sx
  chỉ có luật tính: `sx/api/tinhlaigia.py` → `tinh_lai(names, ghi=False, chenh=None)`. **Không whitelist** — ns kiểm
  quyền rồi gọi trong tiến trình (`ns.api.xu_ly_luong.tinh_lai_gia`).
- **Luật** (mỗi ý có bài test):
  - chỉ phiếu **NHÁP**. Phiếu đã duyệt không đụng, nhưng nếu đang lệch giá bảng thì **liệt kê riêng** (tên, chênh) để
    biết phải ↩ Huỷ duyệt phiếu nào; phiếu đã huỷ → bỏ qua;
  - từng dòng sản phẩm tra giá bằng **chính hàm của bảng ghi hộp** (`don_gia_ap_dung(ngày của dòng)` + `tra_don_gia`):
    bảng có hiệu lực cho **ngày của dòng** (không phải bảng mới nhất), ưu tiên giá riêng theo cách làm, giá tạm 1 đồng =
    chưa có giá → lưu lại bảng ghi hộp ngày đó cũng ra đúng số này;
  - giá **tăng hay giảm** đều tính; lệch do sai số dấu phẩy động (< 1e-6) không tính là đổi;
  - dòng đang **0 đồng** (nợ đơn giá) không đụng — đó là việc của **Áp giá** (đóng luôn sổ nợ). Chỉ đếm ra, tách mã *đã
    có giá* (áp được) khỏi mã *chưa có giá*;
  - dòng đang có giá mà bảng nay **không tra ra giá** (xoá dòng giá / đổi thành giá tạm) → **giữ giá đang ghi**, báo ra —
    không tự biến tiền công đã chấm thành 0;
  - dòng **làm theo giờ** không thuộc bảng đơn giá — không đụng (kể cả dữ liệu cũ còn dính mã hàng);
  - số "mới" do **chính `validate` của phiếu** tính trong bộ nhớ (hệ số Chủ nhật / ngày lễ, thưởng thâm niên… đều vào);
    chênh báo ra là chênh **thực nhận**, không phải chênh lương sản phẩm; lúc ghi là `doc.save()` nên ra đúng số đã xem;
  - **xem trước rồi mới ghi**: `ghi=False` không ghi gì (không lưu, không savepoint). `ghi=True` phải kèm `chenh` = tổng
    chênh thực nhận đã thấy; tính lại ra số khác (bảng giá / phiếu vừa đổi) hoặc không kèm số → **dừng, không ghi gì**;
  - lúc ghi, **bảng ghi hộp** của các ngày đó nhận giá mới ở dòng của đúng *người + mã + cách làm* (không đụng dòng
    người khác, dòng công nhật, dòng khoán chung, bảng đã huỷ), tổng bảng và `SX Ngay San Xuat.tong_luong_sp` (gồm cả
    tiền làm theo giờ) tính lại — báo cáo theo ngày khớp phiếu lương, như Áp giá;
  - mỗi phiếu một **savepoint** (lỗi giữa chừng lùi cả phiếu lẫn dòng bảng ghi hộp của người đó, phiếu khác vẫn ghi) và
    một **bình luận** trên phiếu: mã nào, giá cũ → mới, số sản phẩm, thực nhận cũ → mới (đã thoát HTML);
  - phiếu mà `validate` không tính được (vd còn dòng lạc tháng) → nêu lỗi ở phiếu đó, không vào số chênh.
- **Không làm**: không tự chạy khi lưu bảng đơn giá (đổi tiền công hàng loạt phải có người nhìn số rồi bấm); không đụng
  phiếu đã duyệt; không điền dòng 0 đồng.
- **Giới hạn đã biết**: phép so "số đã xem" là so **tổng** chênh — hai thay đổi bù trừ đúng bằng nhau giữa lúc xem và lúc
  ghi sẽ lọt (chấp nhận: cả hai đều là giá bảng hiện hành). Dòng nhập tay trên phiếu (ngày không có bảng ghi hộp) vẫn
  được tính lại, chỉ là không có bảng nào để sửa theo.
- **Liên quan — lưu lại bảng ghi hộp của một ngày** vẫn là cách đổi tay / máy, sản lượng, người. Lúc làm D251 lối đó
  còn vướng: một người trong ngày có phiếu đã duyệt là cả lần lưu dừng — đã gỡ ở **D252** (ngày của người đó không đổi
  thì bỏ qua). Tính lại giá không đi lối đó (làm từng phiếu).
- Test `scripts/test-tinhlaigia.py` (46 kiểm, chạy trên `sx/utils.py` + controller `SXPhieuLuong` + `tinhlaigia.py`
  THẬT, "CSDL" giả có savepoint chụp / lùi thật) — đã vào `scripts/verify.sh`; đột biến **41/41**.
- **Chưa thử trên bench thật.** Lần đầu: tick MỘT phiếu nháp, xem trước, ghi, mở phiếu + bảng ghi hộp ngày đó đối
  chiếu rồi mới làm cả tháng.
- **Deploy**: `git pull` → `bench restart` (không migrate, không build — build giữ **sx-178**). Cập nhật **cùng lúc** với
  app ns (nút nằm bên ns; ns gặp sx bản cũ sẽ báo "cần bản D251").

## Phiếu lương đã HUỶ DUYỆT ĐỂ SỬA (app ns): gỡ ngày / áp giá đi theo bản đang sống (D250)

- **Bối cảnh** (08/12/2026): app Nhân sự (ns) có nút **↩ Huỷ duyệt** trên Bảng lương tháng — phiếu lương khoán đã
  duyệt bị **huỷ** (docstatus 2, giữ làm vết) và sinh **bản nháp sửa đổi** tên `<tên>-1` (`amended_from`), để sửa
  hình thức làm (tay / máy), sản lượng, giá rồi duyệt lại. Bên sx việc ghi lương của ngày vẫn tìm phiếu theo *người +
  tháng* (`_phieu_luong_thang`) nên ghi thẳng vào bản nháp mới — không phải sửa.
- **Chỗ hỏng nếu không sửa**: `SX Ngay San Xuat.salary_products_json` lưu **TÊN phiếu** lúc ghi lương. Sau khi huỷ
  duyệt, tên đó trỏ vào phiếu chết:
  - bỏ một người khỏi bảng ghi hộp của ngày → `_go_luong_khoan` thấy phiếu "không phải nháp", ghi nhật ký *đã duyệt —
    không gỡ được* và **để nguyên ngày đó trong bản nháp mới** → duyệt lại vẫn trả tiền ngày đã bỏ;
  - **Áp giá** (sổ nợ đơn giá) báo *phiếu lương … đã duyệt* dù phiếu sống đang là nháp.
- **Sửa**: `nogia.phieu_luong_song(ten)` — phiếu chưa huỷ → chính nó (không dò lại: site có trùng nháp vẫn đúng phiếu
  đã ghi); phiếu **đã huỷ** → phiếu còn sống của đúng *người + tháng + năm* đó, nháp trước, đã duyệt sau; không còn →
  `None`; tên rỗng → `None` (không để `frappe.db.get_value(dt, None)` trả dòng đầu bảng). Dùng ở `_go_luong_khoan`,
  `nogia._phieu_cua_ngay` (áp giá) và link *Phiếu lương sản lượng* của màn lịch.
- **Lời báo** khi ghi lương / áp giá vào phiếu ĐÃ DUYỆT nay chỉ đúng chỗ làm: *app Nhân sự → Bảng lương tháng → ↩ Huỷ
  duyệt, rồi lưu lại bảng ghi hộp ngày này*.
- **Cách sửa lương khoán đã duyệt** (cho người làm lương): ① Nhân sự → Bảng lương tháng → tick phiếu → **↩ Huỷ duyệt**
  (ghi lý do); ② đổi tay / máy, sản lượng, người: sửa **bảng ghi hộp** của ngày đó rồi lưu — phiếu nháp tự cập nhật;
  đổi **giá**: sửa bảng đơn giá rồi bấm **💱 Tính lại giá** ở Bảng lương tháng (D251 — xem trước rồi ghi; trước
  D251 phải lưu lại bảng ghi hộp của từng ngày); ③ duyệt lại ở Bảng lương tháng.
- **Đã xử lý ở D253** (lúc làm D250 còn để ngỏ): bỏ một người khỏi ngày **trong lúc phiếu của họ còn đang duyệt** thì
  ngày đó vẫn nằm trên phiếu (chỉ ghi nhật ký) và tên người đó rời khỏi danh sách của ngày — huỷ duyệt sau đó không tự
  gỡ. Làm đúng thứ tự ①→② ở trên thì không dính.
- Test `test-nogia.py` (+24: phiếu sống / đã huỷ / huỷ hai lần / tháng, năm, người khác / tên rỗng; áp giá vào bản
  nháp mới, phiếu chết không bị đụng; `_go_luong_khoan` THẬT gỡ đúng ngày ở bản nháp mới, phiếu rỗng thì xoá, bản đã
  duyệt lại thì không gỡ) — đột biến 14/14.
- **Deploy**: `git pull` → `bench restart` (không migrate, không build — build giữ **sx-178**). Nên cập nhật cùng lúc
  với app ns có nút Huỷ duyệt.

## Công nhân ghi gộp cả tháng — ngày công = số suất ăn ca (D249)

- **Hỏi** (03/12/2026): "nhân sự HR-EMP-00064 là công nhân rang đỗ ăn theo sản lượng. Cuối tháng tổng hợp ghi 1 lần
  sản lượng và ăn ca. Nhân sự này tính số lượng ăn ca bằng số ngày công để xét chuyên cần". Phiếu lương khoán đếm ngày
  công theo SỐ DÒNG ngày (có ăn ca = 1 công, chỉ ăn đêm = ½) — người ghi gộp chỉ có một dòng cuối tháng nên ngày công
  ra 1, mất chuyên cần dù làm đủ tháng.
- **Cấu hình**: SX Settings → mục **Công nhân ghi gộp cả tháng** (dưới bảng thêm công nhật của D248), mỗi dòng một
  nhân viên. CHỈ người trong bảng này đổi cách tính; mọi công khoán khác giữ nguyên (một dòng có 2 suất ăn ca vẫn là
  1 công). HR-EMP-00064 được ghi sẵn lúc migrate (patch `d249_ghi_gop_thang`, in tên ra để đối chiếu).
- **Cách tính** với người trong bảng (`sx_phieu_luong.cong_cua_dong`, tính ở server lúc lưu phiếu):
  - **Ngày công = tổng số suất ăn ca** của các dòng (ghi 26 suất → 26 công; ghi làm hai lần 15 + 11 cũng 26). Dòng chỉ
    có ăn đêm: ½ công mỗi suất. Không chặn trên theo ngày sản xuất — ghi bao nhiêu suất là bấy nhiêu công.
  - **Chuyên cần, hỗ trợ ngày công** xét trên ngày công đó, theo đúng các mức đang có (so với *Ngày sản xuất* của
    phiếu). Tiền ăn không đổi (vẫn số suất × đơn giá).
  - **Không nhân hệ số Chủ nhật 1,2** cho dòng của người này: ngày trên dòng chỉ là ngày GHI — ghi rơi vào Chủ nhật
    (31/01/2027) mà nhân hệ số thì sản lượng cả tháng tăng 20%. Sản lượng làm ngày Chủ nhật của người ghi gộp vì thế
    cũng không có hệ số (không biết phần nào làm ngày nào). Muốn có hệ số Chủ nhật thì bỏ người đó khỏi bảng và ghi
    theo từng ngày như công khoán khác.
  - **Thiếu đúng 1 công khi xưởng chạy cả tháng** (ngày SX > 29): coi như nghỉ 1 ngày Chủ nhật → mức 300.000 (D246),
    ghi vào thứ mấy cũng vậy — không biết nghỉ ngày nào nên xét theo hướng có lợi cho người lao động. Tháng cao điểm
    đủ 100% suất mới được mức 1.000.000.
- **Phiếu nháp đang có** của HR-EMP-00064 (vd tháng 11 chưa duyệt) được tính lại ngay lúc migrate — in `ngày công cũ →
  mới, chuyên cần cũ → mới` cho từng phiếu. Phiếu đã duyệt không đụng. Thêm người sau này ở SX Settings: mở phiếu nháp
  của họ bấm Lưu (hoặc chốt lại ngày) là tính lại.
- Test `test-ghigop.py` (ngày công = suất / tiền ăn không đổi / hai dòng gộp / chỉ ăn đêm / người ngoài bảng không
  đổi; các mức chuyên cần, tháng cao điểm, hỗ trợ ngày công; hệ số 1 kể cả ghi vào Chủ nhật; bảng trống / dòng trống /
  site chưa migrate; patch: ghi một lần, chạy lại, thiếu nhân viên, lưu lỗi không chết migrate, tính lại phiếu nháp;
  DocType) — 37 kiểm tra, đột biến 17/17.
- **Đổi DocType** (bảng con mới SX Cong Nhan Ghi Gop, ô mới ở SX Settings, có patch): `git pull` → `bench --site
  site1.local migrate` → `bench restart`. Không đổi giao diện (build giữ **sx-178**).

## Thêm công nhật vào bảng ghi hộp công khoán — Đào Quang Thông (D248)

- **Hỏi** (03/12/2026): "thêm công nhân bên công nhật vào phần ghi hộp công khoán — Đào Quang Thông, HR-EMP-00078 ·
  Công nhật". Màn Ghi hộp chỉ hiện người thuộc nhóm công khoán (SX Settings → *Nguồn / Giá trị nhóm công khoán*); anh
  Thông là công nhật nên không có tên để ghi hộp.
- **Cấu hình**: SX Settings → mục **Công nhật thêm vào bảng ghi hộp** (ngay dưới bảng ẩn của D235), mỗi dòng một nhân
  viên. Người trong bảng này, dù không thuộc nhóm công khoán:
  - hiện ở màn Ghi hộp như công khoán (ghi hộp, làm theo giờ), có trong bảng mã quét và danh sách in thẻ QR — lấy ở
    MỘT chỗ (`portal._nhan_vien_vao_hop`, một truy vấn: Active VÀ (nhóm công khoán HOẶC được thêm)), xếp tên và tính
    tên ngắn chung với công khoán;
  - vẫn là công nhật trên Employee (bộ phận không đổi) — lương công nhật (app ns) không đổi gì;
  - đã nghỉ việc thì không hiện; vừa ở bảng thêm vừa ở bảng ẩn (D235) thì **ẩn thắng**.
  - Thôi không ghi hộp cho họ nữa: xoá dòng. QC tải lại app là thấy.
- **Đào Quang Thông** được ghi sẵn vào bảng lúc migrate (patch `d248_cong_nhat_ghi_hop`): chỉ ghi khi site có
  HR-EMP-00078 và mã đó đúng tên *Đào Quang Thông* (mã mang tên khác thì in ra, không thêm — không đưa nhầm người vào
  bảng trả lương khoán); chạy lại không thêm trùng. Người sau thêm tay ở SX Settings, không cần patch.
- **Lương** — người này có HAI phiếu một tháng: phiếu công nhật (`SalaryDay`, app ns) và phiếu khoán (`SX Phieu
  Luong`, tự lập lúc chốt ngày có hộp của họ; app ns và trang Tính lương của ketoan đã hiện phiếu khoán theo phiếu,
  không theo bộ phận).
  - **Bảo hiểm**: phiếu khoán của người trong bảng thêm **không lấy mức bảo hiểm trên hồ sơ** (để 0) — mức đó phiếu
    công nhật đã trừ, lấy nữa là trừ hai lần một tháng. Cần trừ ở phiếu khoán thì tích *Nhập tay bảo hiểm* trên phiếu.
    Gỡ khỏi bảng thì phiếu nháp lấy lại mức hồ sơ ở lần tính sau.
  - **Ăn ca / ngày công**: phiếu khoán tính tiền ăn, ngày công (→ chuyên cần, hỗ trợ ngày công) theo chấm ăn ở màn
    Ghi hộp. Ăn ca của công nhật đã chấm bên công nhật — **đừng chấm ăn thêm ở màn Ghi hộp** cho người này, không thì
    tiền ăn tính hai nơi. (Chưa chặn bằng máy: ngày làm khoán cả ngày có thể muốn chấm ăn ở đây.)
- Test `test-themghihop.py` (danh sách: hoặc / không mất công khoán / một truy vấn / thứ tự / tên ngắn trùng / đã nghỉ /
  dòng trống / chưa migrate / cùng bảng ẩn / chưa cấu hình nhóm; mã quét, in thẻ QR; bảo hiểm: 0, nhập tay, phiếu lập
  trước khi thêm, gỡ khỏi bảng, công khoán thường không đổi; patch: ghi một lần, chạy lại, sai tên, thiếu nhân viên,
  lưu lỗi không chết migrate; DocType) — 46 kiểm tra, đột biến 16/16.
- **Đổi DocType** (bảng con mới SX Cong Nhat Ghi Hop, ô mới ở SX Settings, có patch): `git pull` → `bench --site
  site1.local migrate` → `bench restart`. Migrate in `D248: đã thêm Đào Quang Thông (HR-EMP-00078)…`; QC tải lại app
  là thấy anh Thông ở màn Ghi hộp. Không đổi giao diện (build giữ **sx-178**).

## Xuất bảng đơn giá công khoán: Excel + bản in (D247)

- **Hỏi** (02/12/2026): "viết chức năng xuất bảng đơn giá công khoán". Bảng đơn giá (`SX Bang Don Gia`) chỉ sửa được
  trên form Desk — không có chỗ xem gọn cả bảng, gửi đi hay in dán bảng tin.
- **Ở đâu**: màn **Quản lý → thẻ 💲 Bảng đơn giá khoán** (gập sẵn, cạnh Phiếu lương). Mở ra chọn bảng — mặc định bảng
  **đang áp dụng hôm nay** (đúng bảng màn Ghi hộp tra giá, `sx.utils.bang_don_gia`), chọn được bảng cũ / bảng sắp áp
  dụng → **⬇️ Xuất Excel** · **🖨️ In bảng giá** (tab mới) · *Sửa giá trên Desk*. Trên Desk: form **SX Bang Don Gia →
  Xuất bảng giá → Xuất Excel / In bảng giá** (form đang sửa dở thì nhắc Lưu trước — xuất đọc bảng đã lưu).
- **Excel** (`sx.api.banggia.xuat_excel?ten=…` → `Bang-don-gia-khoan-<bảng>.xlsx`): tiêu đề (công ty, bảng, hiệu lực,
  số dòng / mã / dòng chưa có giá, giờ xuất, ghi chú bảng); cột STT · Mã hàng · Tên hàng · Nhóm hàng · Cách làm · Đơn
  giá (đ/hộp) · Ghi chú; đơn giá là **số** (`#,##0` — cộng, lọc được); lọc sẵn, cố định dòng tiêu đề, in vừa ngang A4
  (lặp dòng tiêu đề mỗi trang); cuối bảng đơn giá làm theo giờ mức 1 / mức 2 (SX Settings).
- **Bản in** (`/banggia?ten=…`): A4 dọc, chia theo nhóm hàng, "Giá chung" / "chưa có giá", khung đơn giá làm theo giờ,
  chú thích, ký Người lập · Kế toán · Giám đốc duyệt; thanh nút Tải Excel / In ở trên (không in ra).
- **Thứ tự**: nhóm hàng → tên hàng → giá chung trước các cách làm, theo **bảng chữ cái tiếng Việt** (đ sau d, ă â sau a,
  ô ơ sau o, dấu thanh xét sau chữ cái) — không theo mã Unicode ("Bánh đậu xanh" đứng trước "Bánh trung thu").
- **Giá tạm** (≤ 1 đồng — D224: khai cách làm trước, nhập giá sau) không phải giá: bản in ghi "chưa có giá", Excel để
  trống ô đơn giá + ghi chú đỏ; thẻ nhắc số dòng chưa có giá trước khi xuất.
- Tên công ty: SX Settings → Công ty (tên đầy đủ của Company). Tên trên site viết tắt thì đặt `ns_in_ten_cong_ty` trong
  site_config (ô dùng chung với mẫu in phiếu lương của app ns).
- **Quyền**: quản lý (thẻ `banggia` — `CARD_ROLES`), System Manager, hoặc ai đọc được SX Bang Don Gia trên Desk
  (`_guard_bg`). Chưa đăng nhập → đăng nhập rồi quay lại đúng bảng; còn lại → 403. Chỉ đọc.
- Test: `scripts/test-banggia.py` (chọn bảng, xếp, giá tạm, Excel đọc lại bằng openpyxl, quyền, trang in),
  `scripts/test-banggia.mjs` (thẻ trong Chromium 360px + nút trên form Desk). Đột biến 22/22 bị bắt.
- **Cập nhật**: `git pull` → `bench --site site1.local migrate` (xoá cache: nút trên form Desk + trang `/banggia`) →
  `bench restart` → tải lại `/sx` (Ctrl+Shift+R). Build **sx-178**.

## Chuyên cần: xưởng chạy cả tháng, nghỉ 1 ngày Chủ nhật vẫn 300.000 (D246 — quy chế 09/TB-HGC)

- **Hỏi** (01/12/2026): rà soát quy chế lương — thưởng 2026 (Thông báo 09/TB-HGC ngày 02/11/2026, áp dụng 01/11/2026).
  §2: "Trong tháng người lao động nghỉ 01 ngày vào chủ nhật hoặc ½ ngày vào ngày bình thường thì vẫn được thưởng chuyên
  cần". Chủ xưởng xác nhận: xưởng chạy cả tháng mà chỉ nghỉ 1 ngày Chủ nhật → **300.000**, cả tháng cao điểm (mức
  1.000.000 đòi đủ 100% các ngày cả Chủ nhật). Trước D246: thiếu ≥ 1 công là rơi xuống 200.000.
- **Quy tắc** (`SXPhieuLuong._chuyen_can`): ngày SX > 29, thiếu đúng 1 công (ngày SX − ngày công ≤ 1), và **ngày thường đi
  đủ**: công ngày thường ≥ ngày SX − số Chủ nhật / ngày tính như Chủ nhật trong tháng (`so_ngay_he_so`; công một dòng: ăn
  ca = 1, chỉ ăn đêm = ½) → mức *xưởng chạy > 29 ngày* (300.000). Nghỉ 1 ngày thường, nghỉ Chủ nhật + ½ ngày thường
  ("hoặc", không phải "và"), nghỉ 2 Chủ nhật, xưởng chạy ≤ 29 ngày → như cũ. Thiếu ≤ ½ công vẫn mức cao (1.000.000 tháng
  cao điểm) như cũ. Giới hạn: tháng 31 ngày xưởng chạy 30 mà ngày nghỉ của xưởng là Chủ nhật thì không tách được ngày
  công nhân nghỉ là thường hay Chủ nhật — tính có lợi cho công nhân.
- Cùng đợt (đã xác nhận, không đổi cách tính): tháng 2 không có hỗ trợ ngày công (vướng Tết nguyên đán); **Tháng cao
  điểm** là chỗ chọn tháng — hết đợt thưởng đặc biệt thì ghi **0** (để trống = mặc định 11,12,1); đơn giá khoán /
  lương cơ bản do người dùng tự cài. Lương công nhật (app ns) áp cùng quy tắc chuyên cần. Mô tả các ô SX Settings ghi rõ.
- `scripts/test-chuyencan.py` (controller thật). **Cập nhật**: `git pull` → `bench --site site1.local migrate` (mô tả
  SX Settings) → `bench restart`; phiếu khoán nháp tính lại ở lần lưu kế tiếp — tính ngay cả tháng: lệnh
  `ns.quy_che.tinh_lai_thang` của app ns.

## Ô "Ngày tính như Chủ nhật" và tham số lương dùng chung cho lương công nhật (D245)

- **Hỏi** (30/11/2026): công nhật tính mấy ngày nghỉ lễ như Chủ nhật.
- Lương công nhật (`SalaryDay`) không tính trong app SX: app **ns** tính ở máy chủ (P1 — `ns/salaryday.py`, port Client
  Script). Từ 30/11/2026 P1 coi Chủ nhật + **mọi ngày ở ô SX Settings → "Ngày tính như Chủ nhật"** là ngày làm thêm (công
  × hệ số) — **cùng ô** lương khoán dùng (D241), đọc bằng đúng hàm `doc_ngay_he_so` của app này. P1 cũng đọc hệ số, ăn
  ca / ăn đêm, chuyên cần, ngày công chuẩn, hỗ trợ, thâm niên, tháng cao điểm từ SX Settings (từ khi có P1, SPEC ns §7).
- **Nay** (chỉ mô tả, không đổi cách tính của app SX): mô tả ô *Ngày tính như Chủ nhật*, *Hệ số ngày Chủ nhật / ngày lễ*
  và hai mục *Ăn ca / ăn đêm…*, *Tham số tính lương khoán* ghi rõ lương công nhật (app ns, khi bật tính ở máy chủ) dùng
  chung — đổi ở đây là đổi cho cả hai loại lương. Thêm ngày lễ (30/04, 01/05, 02/09, Tết `dd/mm/yyyy`) = sửa ô đó.
- **Cập nhật** (đổi mô tả DocType SX Settings): `git pull` → `bench --site site1.local migrate` → `bench restart`.

## Phiếu lương khoán lấy bảo hiểm từ hồ sơ công nhân (D244)

- **Hỏi** (30/11/2026): phiếu lương công khoán không load phần bảo hiểm từ công nhân ra để trừ.
- **Vì sao**: phiếu lương sản lượng được tạo lúc chốt ngày (`chot._phieu_luong_thang`) chỉ với nhân viên / tháng / năm;
  ô **Bảo hiểm (khấu trừ)** là ô nhập tay, không chỗ nào đọc hồ sơ → quên gõ là công nhân không bị trừ. Lương công nhật
  (SalaryDay) thì fetch mức trừ từ hồ sơ về `baohiem` từ trước.
- **Nay**: bảo hiểm = **mức trừ / tháng trên hồ sơ công nhân** (Nhân viên → *Bảo hiểm*, field `custom_bảo_hiểm` — cùng ô
  công nhật đang dùng), lấy lại **mỗi lần phiếu được tính** (chốt ngày, lưu, duyệt): hồ sơ đổi mức thì phiếu nháp của
  tháng theo ngay lần tính sau; phiếu **đã duyệt** giữ số lúc duyệt. Trừ vào Tổng khấu trừ và Thực nhận như trước.
  - Tháng cần khác hồ sơ (vd tháng không trừ): trên phiếu tích **Nhập tay bảo hiểm** rồi sửa ô Bảo hiểm — giữ đúng số gõ,
    kể cả 0, các lần chốt ngày sau không ghi đè. Bỏ tích là lấy lại theo hồ sơ. Ô Bảo hiểm chỉ sửa được khi đã tích.
  - Site không có field `custom_bảo_hiểm` trên Employee: phiếu giữ số đang có (không tự về 0, không lỗi khi chốt ngày).
- **Patch** `sx.patches.d244_bao_hiem_tu_ho_so` (một lần, khi migrate) cho **phiếu nháp** đang có: bảo hiểm 0 mà hồ sơ có
  mức → tính lại (lưu lại); đã gõ tay **đúng** mức hồ sơ → không đụng; gõ tay **khác** mức hồ sơ → giữ số, đánh dấu *Nhập
  tay bảo hiểm*. Phiếu đã duyệt / đã huỷ không đụng (tháng đã chốt thiếu bảo hiểm phải huỷ duyệt rồi sửa — việc của người
  làm lương); phiếu lỗi khi lưu được in ra, không dừng migrate.
- Test `test-baohiem.py` (phiếu mới lấy mức hồ sơ, hồ sơ đổi mức, hồ sơ 0 / trống, Nhập tay giữ 0 và giữ số, bỏ tích,
  site thiếu field, DocType, patch: phân loại, không ghi đè số gõ tay, không đụng phiếu duyệt / huỷ, phiếu lỗi, chạy lại
  vô hại). Kiểm đột biến 10/10. `test-giocong.py` / `test-ngayle.py`: frappe giả thêm `get_meta` (site không có field).
- **Cập nhật** (đổi DocType SX Phieu Luong + patch): `git pull` → `bench --site site1.local migrate` → `bench restart`.

## Ghi hộp: tin "Copy thay đổi" ghi rõ đổi gì so với lần gửi trước (D243)

- **Hỏi** (29/11/2026): phần copy thay đổi thêm phần thay đổi gì so với bản trước.
- **Nay** tin "Copy thay đổi" (D242) ghi kèm số / chữ của lần gửi trước, nét thường, ngay sau số mới in đậm:
  ```
  SẢN LƯỢNG 29/11/2026 — CẬP NHẬT

  𝗔𝗻 · ăn ca + ăn đêm
      - Bánh sen (M): 𝟭𝟰𝟬 (trước: 120)
      - Bánh TT (T): 𝟱 (thêm)

  𝗕𝗶̀𝗻𝗵 · ăn ca ×2 (trước: ăn ca)
      - Bánh TT (T): bỏ (trước: 30)

  𝗖𝘂́𝗰 · ăn ca
      - Bánh TT (T): 𝟯𝟬 (thêm)

  𝗗𝘂̃𝗻𝗴 · bỏ hết
      - Làm theo giờ: bỏ (trước: 3 giờ)

  𝗘𝗺 · ăn ca (mới)
      - Bánh sen (T): 𝟭𝟬

  — Tổng: 𝟭𝟴𝟱 sản phẩm (trước: 150)
  — Suất ăn: ăn ca 𝟱 · ăn đêm 𝟭 (trước: ăn ca 3 · ăn đêm 1)
  ```
  - Dòng **đổi số**: "số mới (trước: số cũ)"; dòng **mới**: "(thêm)"; dòng **không còn**: "bỏ (trước: số cũ)", xếp sau
    các dòng đang có; dòng **giữ nguyên** ghi như cũ, không thêm gì (người đọc vẫn thấy đủ số hiện tại của mình).
  - **Chấm ăn** đổi ghi ở dòng tên: "ăn ca ×2 (trước: ăn ca)", thêm → "(thêm)", bỏ → "bỏ chấm ăn (trước: …)".
  - **Người mới** có trong tin: tên kèm "(mới)"; **người không còn gì**: "bỏ hết (trước: chấm ăn cũ nếu có)" + từng dòng
    cũ "bỏ (trước: …)" (thay cho dòng "Bỏ hết số đã gửi…" của D242).
  - Dòng **Tổng** / **Suất ăn** (chỉ khi đổi) kèm số trước.
  - So từng dòng theo nhãn (tên hàng + cách làm viết tắt, hay "Làm theo giờ"); hai dòng cùng nhãn ghép theo thứ tự.
    "Trước" = lần copy cuối (đầy đủ hay thay đổi) trên máy này. Bản nhớ lưu từ D242 dùng được luôn (cùng khuôn chữ).
- Hàm thuần `tachKhoi` (đọc lại một khối: chấm ăn + các dòng nhãn / số), `khoiCoDoi` (khối kèm đổi gì).
- Test `test-copydoi.mjs` cập nhật + phần D243 (đọc khối, nhãn có ": ", dòng lạ; đổi / thêm / bỏ dòng, giờ, số nghìn;
  chấm ăn thêm / bỏ / đổi / giữ; dòng trùng nhãn; người mới / bỏ hết; bản nhớ D242; bản nhớ thiếu số không ra NaN;
  Chromium: clipboard đúng khuôn mới). Kiểm đột biến 22/23 — sống 1 tương đương (tách " · " đầu / cuối dòng tên chỉ
  khác khi tên người có " · ").
- Không đổi DocType: `git pull` → `bench restart` → tải lại trang (Ctrl+Shift+R). Build **sx-177**.

## Ghi hộp: nút "Copy thay đổi" — chỉ gửi người đổi từ lần copy trước (D242)

- **Hỏi** (25/11/2026): copy sản lượng gửi nhóm xong lại có thay đổi (một vài người) mà copy lại cả tin thì loãng —
  thêm nút copy thay đổi, chỉ copy sản lượng của người được thay đổi.
- **Nay**: cạnh *Copy sản lượng gửi nhóm* có nút **Copy thay đổi**. Tin:
  ```
  SẢN LƯỢNG 25/11/2026 — CẬP NHẬT

  𝗔𝗻 · ăn ca + ăn đêm
      - Bánh sen (M): 𝟭𝟰𝟬

  𝗗𝘂̃𝗻𝗴
      - Bỏ hết số đã gửi — không còn sản lượng, suất ăn

  𝗘𝗺
      - Bánh sen (T): 𝟭𝟬

  — Tổng: 𝟭𝟴𝟬 sản phẩm
  ```
  - Chỉ người **đổi** so với lần copy trước: sửa số / thêm sản phẩm / đổi giờ / đổi chấm ăn → ghi NGUYÊN khối mới của
    người đó (đọc là có đủ số mới, không phải ghép với tin cũ); người **mới có** → khối của họ; người **không còn gì**
    (vd chấm nhầm người rồi chuyển sang người khác) → "Bỏ hết số đã gửi". Xếp theo tên, khuôn như tin đầy đủ (D239).
  - Dòng **Tổng** chỉ khi tổng sản phẩm đổi; dòng **Suất ăn** chỉ khi suất ăn ca / ăn đêm đổi.
  - Không có gì đổi → báo "Chưa có gì thay đổi so với lần copy lúc …", không chép.
  - Copy (đầy đủ hay thay đổi) xong là **nhớ lại** — lần sau chỉ tính đổi từ lần này.
- Dưới hai nút: "Đã copy lúc 17:05 — đổi từ đó: An, Dũng, Em." (quá 5 người thì "… (N người)"); nút ghi số người đổi:
  **Copy thay đổi (3)**. Cập nhật mỗi lần lưu.
- **Nhớ ở đâu**: trên **máy** đang dùng (bộ nhớ trình duyệt), theo **người dùng + ngày** — mỗi QC thấy và copy phần mình
  ghi (D113) nên mỗi người một bản nhớ; giữ 14 ngày gần nhất. Copy ở máy này mà gửi thay đổi ở máy khác (hay đã dọn bộ
  nhớ trình duyệt, cửa sổ ẩn danh) thì máy kia báo "Máy này chưa copy tin ngày … — bấm Copy sản lượng gửi nhóm trước".
  Máy không cho chép mà hiện ô chép tay → vẫn tính là đã copy.
- Hàm thuần `khoiSanLuong` (tin theo từng người — tin đầy đủ ghép từ đây, không đổi một ký tự), `thayDoi`,
  `vanBanThayDoi`, `anhChup`.
- Test `test-copydoi.mjs` (hàm thuần: sửa số, chỉ ăn ca / ăn đêm, chuyển người, bỏ người, người mới, bỏ hết, bản nhớ
  thiếu số; Chromium thật: chưa copy, copy đầy đủ → nhớ, tải lại có dữ liệu mới → chỉ người đổi, bấm lại khi chưa đổi,
  sửa ngay trên màn, người khác / ngày khác cùng máy, giữ 14 ngày, bản nhớ hỏng / thiếu / bị xoá, ô chép tay, bộ nhớ
  bị chặn). Kiểm đột biến 34/34. `test-copy`, `test-giocong`, `test-khoanchung` giữ nguyên tin đầy đủ.
- Không đổi DocType: `git pull` → `bench restart` → tải lại trang (Ctrl+Shift+R). Build **sx-176**.

## Ngày 27/7 và 24/11 tính như Chủ nhật — ô "Ngày tính như Chủ nhật" ở SX Settings (D241)

- **Hỏi** (24/11/2026): ngày 24/11 và 27/7 công nhân đi làm được tính như đi làm Chủ nhật.
- **Nay**: lương sản phẩm ngày (cả tiền làm theo giờ — D225) nhân **hệ số ngày Chủ nhật / ngày lễ** (SX Settings, mặc
  định 1,2) vào: Chủ nhật, và các ngày ở ô mới **SX Settings → Ngày tính như Chủ nhật** = `01/01, 27/07, 24/11`
  (trước D241 chỉ Chủ nhật và 1/1, gõ cứng). Tiền ăn không nhân — như Chủ nhật.
  - Ghi `dd/mm` = ngày đó **mọi năm**; `dd/mm/yyyy` = **riêng năm đó** (ngày lễ âm lịch đổi ngày dương mỗi năm, vd Tết
    `17/02/2026`); cách nhau dấu phẩy. Chủ nhật luôn tính, không cần ghi. Gõ sai (24/111, 31/04, năm 2 số) → SX
    Settings không cho lưu, nói rõ mục sai. Ô trống = `01/01, 27/07, 24/11`.
  - Thêm / bỏ ngày là sửa **cả danh sách** trong ô (ghi một ngày mới vào ô là danh sách chỉ còn ngày đó).
  - Đổi danh sách áp cho phiếu lương khi phiếu được tính lại (chốt ngày, lưu phiếu). Phiếu đã duyệt giữ nguyên.
- **Patch** `sx.patches.d241_ngay_nhu_chu_nhat` (một lần, khi migrate): ô đang trống thì điền `01/01, 27/07, 24/11`;
  tính lại (lưu lại) **phiếu lương nháp** có ngày đi làm rơi vào ngày tính như Chủ nhật mà hệ số chưa đúng — vd 24/11 đã
  chốt trước khi cập nhật. Phiếu đã duyệt / đã huỷ không đụng; phiếu lỗi khi lưu được in ra, không dừng migrate.
- Chỉ **lương khoán** (phiếu lương sản lượng). **Lương công nhật không tính trong app SX**: dòng ★ Công nhật ở màn Ghi
  hộp chỉ đếm số hộp (không gắn người, không đơn giá, không tiền — D101), nên hệ số cho công nhật phải áp ở nơi đang
  tính lương công nhật.
  → **D245** (30/11/2026): lương công nhật tính ở app **ns** (P1) dùng CHUNG ô này — xem mục D245.
- Test `test-ngayle.py` (đọc ô: mọi năm / riêng năm, dấu ngăn, mục sai, 29/02; ngày hưởng hệ số; phiếu lương: 24/11 thứ
  Ba nhân 1,2 cả tiền giờ, tiền ăn không nhân, ô trống / khoảng trắng về mặc định, danh sách riêng, hệ số 1,5; SX
  Settings chặn lưu; patch: điền ô, chỉ phiếu nháp cần tính, phiếu lỗi không dừng; cấu hình). Kiểm đột biến 28/28.
- **Cập nhật** (đổi DocType SX Settings): `git pull` → `bench --site site1.local migrate` → `bench restart`.

## Hoá đơn bán: mục "Kiểm tra phương tiện vận chuyển (BM.09.01)" thu gọn — bấm vào mới mở (D240)

- **Hỏi** (24/11/2026): thu gọn phần Kiểm tra phương tiện vận chuyển (BM.09.01) trong Sales Invoice, bấm vào mới xổ ra.
- **Nay**: Section Break `custom_section_kiem_xe` của Sales Invoice có `collapsible = 1` (fixtures Custom Field). Mở
  hoá đơn: mục gập lại, chỉ còn dòng tiêu đề; bấm tiêu đề để mở / gập. Frappe 16 gập lại mỗi lần form vẽ lại (mở hoá
  đơn, sau khi lưu) — kể cả khi đã ghi kiểm xe.
- Không tự mở theo điều kiện (`collapsible_depends_on` trống). Frappe chỉ tự mở mục thu gọn khi trong mục có ô **bắt
  buộc** còn trống (`layout.refresh_section_collapse`) — ô kiểm xe không đặt bắt buộc; bắt kiểm xe vẫn ở lúc Duyệt
  (chưa kiểm → chặn, báo "Chưa kiểm xe (BM.09.01)…"). Thêm "bắt buộc" cho một ô kiểm xe là mục mở sẵn ở mọi hoá đơn mới.
- Sau bảng hàng của Sales Invoice (ERPNext v16.15.1) là Section Break chuẩn `section_break_30` (phần tổng) → gập mục
  kiểm xe chỉ ẩn các ô kiểm xe, không ẩn ô chuẩn nào.
- Phiếu nhập mua (Purchase Receipt) giữ nguyên: mục kiểm xe vẫn mở sẵn.
- Test `test-kiemxe.py` (mục thu gọn, không tự mở theo điều kiện, không ô nào trong mục bắt buộc).
- **Cập nhật**: `git pull` → `bench --site site1.local migrate` (nạp lại fixtures) → tải lại trang hoá đơn
  (Ctrl+Shift+R).

## Ghi hộp: tin "Copy sản lượng gửi nhóm" dễ đọc trên Zalo — tên, số in đậm; mỗi sản phẩm một dòng (D239)

- **Hỏi** (17/11/2026): tin copy gửi nhóm Zalo — tên công nhân in đậm; mỗi sản phẩm một dòng, thụt đầu dòng, gạch đầu
  dòng; giữa các công nhân có khoảng cách; chữ to dễ nhìn, số lượng in đậm.
- **Nay**:
  ```
  SẢN LƯỢNG 17/11/2026

  𝗔𝗻 · ăn ca + ăn đêm
      - Bánh đậu xanh sen (M): 𝟭.𝟮𝟬𝟬
      - Làm theo giờ: 𝟯 giờ

  𝗕𝗶̀𝗻𝗵 · ăn ca ×2
      - Bánh TT (T): 𝟯𝟬

  Đ𝘂̛́𝗰
      - Làm theo giờ: 𝟱,𝟱 giờ

  — Tổng: 𝟭.𝟮𝟯𝟬 sản phẩm
  — Suất ăn: ăn ca 𝟯 · ăn đêm 𝟭
  ```
  - Mỗi người một khối: tên **đậm** (kèm chấm ăn như D231), dưới là từng sản phẩm / dòng giờ một dòng — thụt 4 dấu
    cách KHÔNG NGẮT (NBSP: dấu cách thường liền nhau có nơi hiển thị gộp làm một) + `- `; số **đậm**. Các khối cách
    nhau một dòng trống; tiêu đề và phần tổng cũng cách một dòng trống. Tổng sản phẩm, tổng suất ăn: số đậm.
  - Giữ nguyên: xếp tên A → Z, cách làm viết tắt (D232), giờ chỉ ghi tổng không ghi mức (D233), bỏ công nhật / công
    khoán chung (D213), người chỉ có chấm ăn vẫn có khối (D231).
- **In đậm thế nào**: tin copy là chữ trơn và Zalo không có cú pháp in đậm → dùng bộ chữ đậm có sẵn trong Unicode
  (Mathematical Sans-Serif Bold — cách các bài đăng Facebook / Zalo vẫn làm; hàm `dam`). Chữ Việt: tách dấu, chữ gốc
  đổi sang chữ đậm, dấu giữ nguyên; tên gõ dấu rời (Unicode tổ hợp) ra y như tên dựng sẵn. Giới hạn:
  - **đ / Đ** và **chữ HOA có dấu** (Á, Ú, Ư…) giữ nét thường: đ không có bản đậm; dấu trên chữ hoa đậm đè lên đầu
    chữ ("Út" đọc ra "Ưt" khi chụp thử). Nên "Đức" = Đ thường + "ức" đậm, "Út" = Ú thường + "t" đậm.
  - Dấu trên chữ đậm đặt theo phông của từng máy — có máy dấu hơi lệch; máy rất cũ có thể hiện ô vuông thay chữ đậm.
  - Ô tìm tin nhắn có thể không tìm ra tên in đậm (chữ đậm Unicode là ký tự khác chữ thường).
- **Chữ to**: cỡ chữ không đi theo chữ copy (clipboard chỉ mang chữ trơn) — người gửi chọn trong Zalo trên điện thoại:
  **giữ nút Gửi** rồi chọn cỡ chữ (giao diện tuỳ bản Zalo). Báo "Đã copy" nhắc việc này và đứng 6 giây (toast thường
  3,5 giây — `toast(…, kind, thoiGian)`); ô chép tay (máy không cho copy) cũng nhắc.
- Test `test-copy.mjs` (hàm `dam`: mã từng chữ, HOA / thường / số, đ / Đ, chữ HOA có dấu, dấu rời, tên đủ thanh đọc
  ngược NFKC ra đúng tên gốc; khuôn tin đủ trường hợp; Chromium thật: clipboard giữ chữ đậm + NBSP + dòng trống, lời
  nhắc còn sau 4,5 giây, máy chặn copy → ô chép tay đúng nguyên tin), `test-giocong.mjs`, `test-khoanchung.mjs` (soi
  nội dung qua NFKC — số in đậm không lách được phép soi "không lộ mức giá").
- Không đổi DocType: `git pull` → `bench restart` → tải lại trang (Ctrl+Shift+R). Build **sx-175**.

## Icon SX vào trang chủ của người đã tự sắp xếp lưới icon (D238)

- **Hỏi** (10/11/2026): sau D237 vẫn không thấy icon SX. Site: Frappe **16.16.0**, ERPNext 16.15.1; dòng Desktop Icon
  "SX" đã có trong DB, không ẩn, link /desk/sx.
- **Vì sao**: Frappe 16.16 chỉ có kiểu lưới icon, và trang chủ /desk vẽ theo **Desktop Layout riêng của từng người**
  nếu đã có (người từng kéo thả / sửa lưới; bố cục là bản chép danh sách icon lúc lưu) — chỉ người CHƯA có bố cục mới
  dùng danh sách icon chuẩn. Icon chuẩn thêm sau (SX) không tự vào bố cục đã lưu.
- **Sửa**: patch `sx.patches.d238_icon_sx_vao_bo_cuc` (chạy MỘT lần khi migrate, sau khi nạp icon): thêm icon SX vào
  **cuối** bố cục đã lưu của người có quyền (`roles.co_quyen_app_desk` — người dùng Desk có vai SX, Administrator),
  giữ nguyên mọi sắp xếp khác. Người không có quyền: không đụng (bố cục đã lưu không qua lọc quyền). Đã có icon SX thì
  thôi; bố cục hỏng / rỗng bỏ qua. Ghi đúng khuôn Frappe tự lưu, không đổi `modified`. Sau đó bố cục là của người dùng.
- **Cách tay** (không cần chờ cập nhật): ở trang chủ Desk bấm ảnh đại diện → **Reset Desktop Layout** — mất sắp xếp
  riêng, lưới về mặc định có icon SX.
- Test `test-workspace.py` (thêm vào cuối, idx đúng, giữ thứ tự cũ, Administrator, không quyền / Website User không
  đụng, đã có không thêm, bố cục hỏng, khuôn ASCII, không đổi modified, chạy lại không ghi, thiếu icon / thiếu Desktop
  Layout không làm gì, patch ở post_model_sync).
- **Cập nhật**: `git pull` → `bench --site site1.local migrate` → `bench restart` → tải lại Desk (Ctrl+Shift+R).

## Icon SX trên trang chủ Desk — cả kiểu lưới icon (D237)

- **Hỏi** (10/11/2026): sau D236 không thấy icon SX ngoài trang chủ Desk.
- **Vì sao**: D236 chỉ khai ô màn Apps (`add_to_apps_screen`). Desk v16 có hai kiểu trang chủ:
  - **Apps** (mặc định ở bản 16 mới): đọc `add_to_apps_screen` lúc chạy — cần `bench restart` sau khi pull thì hooks
    mới có hiệu lực.
  - **Lưới icon** (Desktop Icons — bản 16 đời đầu luôn là kiểu này; bản mới khi Desktop Settings → Desktop Page =
    Desktop Icons): icon là dòng **Desktop Icon**, Frappe chỉ tự tạo **lúc cài app**. App SX cài từ trước nên không có
    icon dù đã migrate.
- **Sửa**: app ship icon `sx/desktop_icon/sx.json` — loại App, nhãn "SX", logo SX, bấm mở trang chủ /desk/sx. Migrate
  tự nạp (bản mới chỉ nạp khi đang ở kiểu lưới icon — kiểu Apps đã có ô từ D236). Ai thấy: cùng `co_quyen_app_desk`
  (Frappe kiểm quyền icon App bằng has_permission của app). Tên tệp đúng `scrub(tên).json` nên bộ dọn icon thừa của
  Frappe không xoá.
- Bản 16 đời đầu: người từng tự kéo thả sắp xếp lưới icon có thể không thấy icon chuẩn mới (Frappe chỉ ghép icon
  chuẩn cho người chưa có bố cục riêng) — khi đó thêm icon SX vào lưới của mình bằng tay.
- Test: `test-workspace.py` (thư mục chỉ có JSON, tên tệp đúng đường bộ dọn tìm, loại App + nhãn = app_title, mở đúng
  route, logo, icon chuẩn không ẩn, chỉ ô có trong schema).
- **Cập nhật**: `git pull` → `bench --site site1.local migrate` → `bench restart` → tải lại Desk (Ctrl+Shift+R).

## Trang chủ app SX trên Desk — mọi chức năng một chỗ (D236)

- **Hỏi** (10/11/2026): khi vào app SX có trang chủ hiện toàn bộ link chức năng — trang chủ ở **Desk** (không phải
  portal /sx).
- **Vào**: màn Apps của Desk có ô **Sản xuất** (logo SX) → trang chủ **/desk/sx** (workspace "SX", tiêu đề "Sản
  xuất"; gõ /app/sx cũng tới — Frappe v16 tự chuyển /app → /desk).
- **Trang chủ**:
  - Dải shortcut: **Mở portal sản xuất** (/sx), Phiếu ngày sản xuất, Bảng vào hộp, Phiếu nhập kho thành phẩm, Phiếu
    lương, Vòng kiểm QC, Phiếu sự cố, Cài đặt SX.
  - **Tất cả chức năng** — 10 nhóm, đủ **49 DocType** của app (module SX + QC, trừ bảng con), nhãn tiếng Việt: Sản
    xuất hằng ngày · Kho thành phẩm · Lương khoán · QC chế biến · Xuất xưởng, lưu mẫu, truy xuất · Thiết bị, kiểm
    nghiệm, PRP · ISO, hồ sơ, biên bản · Tài liệu · Sổ ghi theo dòng · Cài đặt, tài khoản.
  - Mỗi người chỉ thấy link mình có quyền đọc (Frappe tự lọc); nhóm không còn link nào thì ẩn.
- **Ai thấy**: vai SX có Desk — Quản lý SX, Trưởng Ban ISO, QLSX, thủ kho NL (Warehouse), Mua hàng, Kinh doanh — và
  System Manager (`roles.VAI_APP_DESK`, một nguồn cho cả workspace lẫn ô trên màn Apps). QC, ghi sổ, thủ kho TP không
  vào Desk — vẫn dùng portal /sx như cũ.
- **Không đổi**: trang vào sau đăng nhập (route /desk/… khớp mẫu Desk của v16 nên vẫn vào /desk); logo thanh điều
  hướng Desk (không khai hook `app_logo_url`); portal /sx.
- Workspace **chuẩn của app** — `sx/sx/workspace/sx/sx.json`, nạp khi migrate. Sửa bố cục trên site (kéo thả, thêm
  khối) thì Frappe bản mới lưu thành bản tuỳ biến riêng, cập nhật app không mất; workspace tên "SX" tự tạo trên site
  trước đây (nếu có) được thay bằng bản này. Thêm DocType mới vào app thì thêm link vào tệp này (test báo nếu quên).
- Test `test-workspace.py` (tệp đúng chỗ để migrate nạp, tên ASCII, ô bắt buộc v16, content là list; card / shortcut
  khớp nhãn, không trùng, link_count; đủ mọi DocType, không lặp, không trỏ bảng con; vai workspace = ô màn Apps; ai
  thấy ô SX; route khớp mẫu Desk, logo SVG, không khai app_logo_url). Kiểm thêm bằng `validate_fixtures.py` (repo
  claude-skills): 0 lỗi.
- **Cập nhật**: `git pull` → `bench --site site1.local migrate` → `bench restart` (hook màn Apps mới có hiệu lực) →
  tải lại Desk. Portal không đổi (build giữ **sx-174**).

## Ẩn công khoán khỏi bảng ghi hộp — Hà, Lập, Phúc tính lương kiểu khác (D235)

- **Hỏi** (10/11/2026): ẩn Hà, Lập, Phúc khỏi bảng ghi hộp — họ cũng là công khoán nhưng tính lương kiểu khác.
- **Cấu hình**: SX Settings → mục **Công khoán ẩn khỏi bảng ghi hộp**, mỗi dòng một nhân viên (chọn Employee, họ tên tự
  điền). Người trong bảng này:
  - không hiện ở màn Ghi hộp — không ghi hộp, làm theo giờ, chấm ăn ở đó;
  - không có trong bảng mã quét (quét thẻ của họ không ra ai) và danh sách in thẻ QR — lọc ở MỘT chỗ
    (`portal._nhan_vien_vao_hop`), ba nơi luôn khớp nhau;
  - vẫn là công khoán trên Employee, chỉ ẩn khỏi bảng ghi hộp. Tên ngắn của người còn lại tính trên danh sách còn lại
    (hai người tên Hà, ẩn một thì người kia hiện "Hà").
  - Hiện lại: xoá dòng. QC tải lại app là thấy (có mạng thì danh sách lấy mới mỗi lần mở app).
- **Lệnh** điền bảng theo tên — gọi trần là xem trước:
  ```
  bench --site site1.local execute sx.api.portal.an_ghi_hop --kwargs "{'ten': 'Hà, Lập, Phúc'}"              # xem trước
  bench --site site1.local execute sx.api.portal.an_ghi_hop --kwargs "{'ten': 'Hà, Lập, Phúc', 'chay': 1}"    # ghi
  ```
  - Tên = tên đang hiện trên màn Ghi hộp ("Hà"; trùng tên thì "Hà Nguyễn"), họ tên đầy đủ, mã nhân viên hoặc mã chấm
    công; không phân biệt hoa thường, dấu cách thừa, bộ gõ.
  - Khớp NGUYÊN tên, không đoán: một tên trùng nhiều người thì in từng người (tên đang hiện, họ tên, mã) để gõ lại; tên
    không thấy (vd thiếu dấu "Phuc") thì báo. Còn một tên như vậy là **không ghi ai** — tránh ẩn lệch, ẩn nhầm.
  - Báo luôn người sắp ẩn mà **tháng này đã được ghi** (dòng ghi hộp, ngày chấm ăn / làm theo giờ, phiếu lương): phần
    đó VẪN tính lương khoán. Không muốn tính thì **dọn trước khi ẩn** — màn Ghi hộp, từng ngày đó xoá dòng / bỏ chấm
    của họ (phiếu lương tự đồng bộ theo); ẩn rồi thì màn Ghi hộp không còn nút chấm ăn của họ.
  - Chạy lại an toàn (đã ẩn thì không thêm trùng). Ghi bằng lưu SX Settings nên có lịch sử phiên bản (ai ẩn ai, lúc
    nào). Không có nút trên màn hình (không whitelist).
- Test `test-anghihop.py` (lọc: màn Ghi hộp, mã quét, in thẻ QR, dòng trống, chưa migrate; lệnh: xem trước / ghi /
  chạy lại, hoa thường / dấu tổ hợp / họ tên / mã, trùng tên, thiếu dấu, gõ một đoạn họ tên, người ngoài nhóm, không
  whitelist; dữ liệu tháng này: dòng hộp, chấm ăn, giờ mức 2, phiếu lương, bỏ tháng trước).
- **Đổi DocType** (bảng con mới SX Cong Khoan An, ô mới ở SX Settings): `git pull` → `bench --site site1.local
  migrate` → `bench restart` → chạy lệnh xem trước → ghi. Không đổi giao diện (build giữ **sx-174**).

## Phiếu lương ghi rõ từng ngày: làm sản phẩm nào, số lượng, đơn giá, thành tiền (D234)

- **Hỏi** (09/11/2026): phiếu lương cần làm rõ một ngày làm được những sản phẩm nào, đơn giá, thành tiền bao nhiêu.
- **Thẻ Phiếu lương** (màn Quản lý → bấm tên người): mục **Từng ngày** thành một bảng *Sản phẩm · SL · Đơn giá ·
  Thành tiền*, mỗi ngày một nhóm dòng:
  ```
  01/11 · Chủ nhật · ăn ca
  Bánh đậu xanh sen · Máy     110     1.200     132.000
  Làm theo giờ            2,5 giờ    33.000      82.500
  Cộng ngày (lương SP 214.500 × 1,2 + tiền ăn 20.000)   277.400
  ```
  - Sản phẩm gộp theo mã + cách làm + đơn giá trong ngày (QC ghi nhiều lần cùng mã thì cộng một dòng), giữ thứ tự ghi;
    làm theo giờ xuống cuối, mỗi mức một dòng (D233), giá cao trước. Dòng chưa có giá ghi **⚠ chưa có giá**, không
    hiện "0" như giá thật.
  - **Cộng ngày** = thu nhập ngày của phiếu. Có hệ số (Chủ nhật / 1-1) hay tiền ăn thì ghi phép tính bên cạnh; ngày
    chỉ chấm ăn chỉ có dòng cộng ngày. Mọi số lấy nguyên từ phiếu (server), thẻ không tự tính lại.
  - Vừa màn điện thoại (không kéo ngang); đầu cột dính trên cùng khi cuộn tới cuối tháng. Mục *Sản phẩm trong tháng*
    (gộp cả tháng) giữ như cũ.
- **Desk** (SX Phieu Luong):
  - Lưới *Chi tiết sản lượng* có thêm cột **Đơn giá** (trước chỉ xem được khi mở từng dòng). Để vừa khổ lưới (tổng ≤ 10
    phần), bỏ cột *Mã hàng* khỏi lưới, giữ *Tên hàng* — đọc rõ sản phẩm (dòng giờ ghi "Làm theo giờ"); xem / sửa mã
    thì mở dòng. Cột: Ngày · Tên hàng · Cách làm · Số lượng · Số giờ · Đơn giá · Thành tiền.
  - Lưu phiếu thì dòng chi tiết **xếp theo ngày** (trong ngày sản phẩm trước, giờ sau, còn lại giữ thứ tự ghi) —
    trước đây chốt lại một ngày cũ là dòng của ngày đó nhảy xuống cuối lưới. Phiếu nháp đang có tự xếp lại ở lần
    đồng bộ / lưu tới; phiếu đã duyệt giữ nguyên. Bản in mặc định cũng theo thứ tự này.
  - Lưới *Theo ngày*: *Tiền ăn* gọn một phần để cột *Thu nhập ngày* vừa khổ lưới.
  - Ai từng tự chọn cột cho hai lưới này (nút ⚙ trên lưới) thì Frappe giữ lựa chọn đó — vào ⚙ chọn lại / khôi phục
    mặc định để thấy cột mới.
- Test `test-phieuluong.mjs` (mới — Chromium thật + CSS thật ở màn 360px: đúng cột, giờ lẻ, chưa có giá, phép tính cộng
  ngày, ngày chỉ chấm ăn, số lớn, tên hàng lạ không chèn HTML, không kéo ngang, đầu cột dính), `test-luong.py` (sản
  phẩm của đúng ngày, gộp trong ngày, cùng mã khác cách làm, thứ tự, khớp lương SP ngày, không cộng hai lần vào tháng),
  `test-giocong.py` (xếp theo ngày sau khi chốt lại ngày cũ / thêm tay, idx, không đổi tiền), `test-giocong.mjs`.
- **Đổi DocType** (lưới hai bảng con của phiếu lương): `git pull` → `bench --site site1.local migrate` →
  `bench restart`. Build **sx-174**.

## Làm theo giờ thêm mức 30.000đ/giờ — tin gửi nhóm chỉ ghi tổng giờ, Ghi hộp + Quản lý hiện rõ mức (D233)

- **Hỏi** (08/11/2026): đã có làm theo giờ 33.000/giờ (D225), nay phát sinh thêm làm theo giờ **30.000/giờ**. Copy gửi
  nhóm chỉ ghi giờ làm, **không ghi 33 hay 30** (tránh tị nạnh); màn ghi công và quản lý mới hiện rõ mức.
- **Ghi** (màn Ghi hộp): bấm tên công nhân (hoặc +) → màn chọn mã có **hai nút** — **⏱ LÀM THEO GIỜ 33.000 đ / giờ**
  và **⏱ LÀM THEO GIỜ 30.000 đ / giờ** → bàn số *Số giờ*, đầu bàn số ghi mức ("⏱ Làm theo giờ · 30.000 đ/giờ"),
  tiền = số giờ × mức đó.
  - Mỗi mức một số giờ riêng cho cả ngày; một người có thể có cả hai mức. Bảng ghi hiện **mỗi mức một dòng**
    ("⏱ Làm theo giờ · 30.000 đ/giờ" — 3 giờ): bấm số để sửa, ✕ bỏ đúng mức đó.
  - Chân bảng chia theo đơn giá, giá cao trước: `làm theo giờ 6 giờ (1 người: 3 giờ × 33.000 đ, 3 giờ × 30.000 đ)`.
    Thẻ tên công nhân ghi tổng giờ mọi mức.
  - Cộng mọi mức một ngày không quá 24 giờ — máy báo "Một ngày không quá 24 giờ (cộng mọi mức)", server cũng chặn.
- **Copy sản lượng gửi nhóm**: giờ mọi mức **gộp một mục, không ghi đơn giá** — `An (Bánh đậu xanh sen: 100, Làm theo
  giờ: 6 giờ)`. Trong tin không có 33.000 hay 30.000.
- **Quản lý thấy rõ mức**:
  - Thẻ Phiếu lương: mỗi mức một dòng — "Làm theo giờ — 3 giờ × 33.000 đ", "Làm theo giờ — 3 giờ × 30.000 đ"; từng
    ngày ghi tổng giờ.
  - Lịch tháng (khối Theo người): "làm theo giờ 3 giờ × 33.000 đ", "làm theo giờ 3 giờ × 30.000 đ"; chip ngày ghi
    tổng giờ.
  - Desk: bảng chấm theo người của bảng vào hộp có thêm cột *Làm theo giờ mức 2 (giờ)*.
- **Phiếu lương**: chốt ngày ghi **mỗi mức một dòng** chi tiết Làm theo giờ (số giờ × đơn giá mức đó). Vẫn như D225:
  cộng vào lương SP của ngày (Chủ nhật / 1-1 nhân 1,2, vào thâm niên); chốt lại thì ghi đè. Người chỉ có giờ mức 2
  vẫn có dòng lương.
- **Đơn giá**: SX Settings → *Đơn giá làm theo giờ — mức 2 / giờ*, bỏ trống = **30.000** (mức 1 vẫn là ô cũ, mặc định
  33.000). Mỗi mức chốt giá lúc ghi giờ lần đầu, giữ qua các lần lưu sau — đổi giá chỉ áp cho giờ ghi từ đó; bỏ giờ
  (✕) thì bỏ luôn giá đã chốt của mức đó.
- Lưu ở bảng chấm theo người: thêm `so_gio_2`, `don_gia_gio_2`; `tien_gio` = tiền cả hai mức (tổng tiền bảng và lương
  SP của ngày ở màn Quản lý đã cộng đủ). Máy vẫn chỉ gửi khoá vừa đổi (D225) — máy bản cũ chỉ biết mức 1 thì không xoá
  giờ mức 2.
- Test `test-giocong.mjs` (Chromium: hai nút, bàn số mức 2, chỉ gửi `so_gio_2`, hai dòng có mức, chân bảng chia theo
  giá, trần 24 giờ cộng hai mức, ✕ đúng mức, copy không có đơn giá, giá đã chốt khác giá hiện hành, server bản cũ,
  thẻ phiếu lương), `test-giocong.py` (chốt ngày → hai dòng lương, Chủ nhật ×1,2, người chỉ có mức 2, chốt lại ghi
  đè), `test-ghihop.py` (chốt giá từng mức, máy bản cũ, đổi giá giữ giá chốt, trần 24 giờ, bỏ giờ), `test-lich.py`,
  `test-luong.py`, `test-copy.mjs`.
- **Đổi DocType** (bảng chấm theo người, SX Settings): `git pull` → `bench --site site1.local migrate` →
  `bench restart`. Build **sx-173**.

## Ghi hộp: "Copy sản lượng gửi nhóm" kèm cách làm viết tắt — Tay → T, Máy → M (D232)

- **Hỏi** (06/11/2026): phần copy sản lượng gửi nhóm thêm hình thức làm, vd Máy → M, Tay → T.
- **Nay** mỗi dòng sản phẩm có cách làm viết tắt trong ngoặc ngay sau tên hàng:
  `An (Bánh sen (T): 50, Bánh sen (M): 70, Bánh TT: 5) · ăn ca`. Dòng không có cách làm giữ như cũ.
- Viết tắt = chữ đầu mỗi từ, viết hoa (`viTatCachLam`): Tay → T, Máy (hay "máy" chữ thường như site cũ — D224) → M,
  cách làm nhiều chữ ra nhiều chữ ("Máy hỗ trợ" → MHT). Lấy theo tên khai ở SX Cach Lam, không gõ cứng hai chữ.
- Test `test-copy.mjs` (văn bản: T / M / "máy", cùng mã hai cách làm, dòng không cách làm; hàm viết tắt; Chromium thật:
  clipboard có "(M)").
- Không đổi DocType: `git pull` → `bench restart`. Build **sx-172**.

## Ghi hộp: "Copy sản lượng gửi nhóm" kèm ăn ca / ăn đêm (D231)

- **Hỏi** (06/11/2026): thêm phần ăn ca, ăn đêm (số lượng) vào tin copy sản lượng ở màn Ghi hộp.
- **Nay** tin gửi nhóm:
  ```
  SẢN LƯỢNG 06/11/2026
  An (Bánh đậu xanh sen (M): 120) · ăn ca + ăn đêm
  Bình (Bánh TT (T): 30) · ăn ca ×2
  Cúc · ăn ca
  Dũng (Làm theo giờ: 3 giờ)
  — Tổng: 150 sản phẩm
  — Suất ăn: ăn ca 4 · ăn đêm 1
  ```
  - Mỗi người: sau sản lượng là phần chấm ăn, **cùng chữ với thẻ tên trên màn** ("ăn ca", "ăn ca ×2", "ăn ca + ăn
    đêm" — một hàm `nhanAn` dùng chung). Người không chấm ăn thì không thêm gì.
  - Người **chỉ có chấm ăn** (chưa có hộp / giờ) vẫn có dòng — tin để mỗi người đối chiếu mình được chấm ăn chưa.
  - Dòng cuối **— Suất ăn: ăn ca N · ăn đêm M**, khớp ô *Suất ăn* dưới bảng (tổng cả ngày). Không ai được chấm ăn thì
    không có dòng này — tin y như cũ.
  - Công nhật / công khoán chung vẫn không có trong tin (D213), không chấm ăn.
  - Chưa có hộp mà đã chấm ăn thì vẫn copy được; chưa có gì thì báo "Chưa có sản lượng hay suất ăn nào của công nhân
    để copy."
- Chấm ăn là của cả ngày (mọi QC cùng chấm — như giờ làm D225), nên QC chỉ thấy phần hộp mình ghi (D113) vẫn có đủ
  chấm ăn của mọi người trong tin.
- Test `test-copy.mjs` (văn bản: chấm ăn từng người, ×2, người chỉ có chấm ăn, làm theo giờ, xếp theo tên, tổng suất
  không cộng mã giả, không chấm ăn thì như cũ; có gì để copy; Chromium thật: bấm nút đọc clipboard, thẻ tên cùng chữ),
  `test-khoanchung.mjs` (câu báo khi chỉ còn công khoán chung).
- Không đổi DocType: `git pull` → `bench restart`. Build **sx-171**.

## Bỏ nợ vào hộp tháng trước — chỉ tính từ đầu tháng 11 (D230)

- **Hỏi** (04/11/2026): viết lệnh bỏ nợ vào hộp tháng trước, chỉ tính từ đầu tháng 11.
- **Lệnh** (chạy trên site; gọi trần là xem trước, không ghi gì):
  ```
  bench --site site1.local execute sx.api.khotp.bo_no_vh_truoc                                   # xem trước, mốc = đầu tháng này
  bench --site site1.local execute sx.api.khotp.bo_no_vh_truoc --kwargs "{'chay': 1}"            # làm thật
  bench --site site1.local execute sx.api.khotp.bo_no_vh_truoc --kwargs "{'tu_ngay': '2026-11-01', 'chay': 1}"   # mốc tự chọn
  ```
  - Mọi khoản nợ vào hộp **Chờ chấm** ghi ngày **trước mốc** → **Bỏ qua**, lý do *"Bỏ nợ vào hộp trước 01/11/2026 — chỉ
    tính nợ vào hộp từ 01/11/2026 (D230)"* (giữ số còn nợ làm dấu vết). Nợ đã chấm bù / bỏ qua / huỷ giữ nguyên.
  - **Đặt mốc** ở SX Settings: ô *Tính nợ vào hộp từ ngày* + *Hàng chấm trước mốc chưa nhập kho (mang sang)* (chỉ đọc —
    chỉ lệnh này đặt). Rồi **đối soát lại ngay** nợ từ mốc theo luật mới.
- **Vì sao không chỉ Bỏ qua**: sổ nợ vào hộp là sổ **gộp theo mã** trong cửa sổ 30 ngày (D101). Phần kho nhận vượt tháng
  trước (vd. nhập lại tồn sau kiểm kê, 9.940 hộp) vẫn nằm trong cửa sổ: mỗi lần nhập kho tháng 11 lại sinh nợ, và đối
  soát lấy hộp chấm tháng 11 trả nợ tháng 10 trước — nợ tháng 11 không bao giờ về 0.
- **Từ mốc** — mọi chỗ tính "đã chấm − đã nhận" (danh sách *Vừa vào hộp — chưa nhập kho*, nút tải, phần vượt lúc duyệt
  phiếu nhập, đối soát nợ) dùng chung một luật (`khotp._cua_so`): cửa sổ 30 ngày chạm vào trước mốc thì **bắt đầu ở
  mốc** — chứng từ trước mốc không tính nữa — **cộng phần mang sang**:
  - **Mang sang** = hàng đã chấm trước mốc mà chưa nhập kho (đúng danh sách chờ nhập kho của hôm trước mốc), giữ theo
    **ngày chấm** và **hết hạn như hàng chấm thường** (30 ngày). Nhờ vậy hàng chấm 31/10 mà 01/11 mới nhập kho **không**
    thành nợ — cắt cứng ở mốc thì thành nợ, QC chấm bù là trả lương hai lần.
  - Phiếu nhập ghi ngày **trước mốc** (duyệt muộn) không sinh nợ. *Ghi cho công khoán* chỉ ghi vào ngày từ mốc.
  - Cửa sổ nằm hẳn sau mốc (từ 01/12) → như cũ, mốc hết tác dụng.
- **Giới hạn** (báo cáo chỉ ra): mã có phần nhập vượt lớn chưa ai chấm (nhập lại tồn) thì hàng chấm cuối tháng chưa nhập
  kho của mã đó đã bị sổ gộp tính là "trả nợ cũ" → không mang sang được; nhập kho từ mốc sẽ hiện nợ đúng phần đó. Báo
  cáo đánh dấu *"← mã vừa bỏ nợ cũ … xem lại, đúng thì Bỏ qua, ĐỪNG chấm bù"*. Cố ý lệch về phía **hiện nợ** (thấy, Bỏ
  qua được) chứ không về phía im lặng.
- Báo cáo in: mốc (và mốc cũ), nợ bỏ theo mã + ngày, phần mang sang theo mã + ngày chấm, nợ từ mốc còn lại theo mã (sau
  đối soát lại). Chặn: ngày sai dạng / sau hôm nay, site chưa migrate. Chạy lại an toàn; đặt mốc mới (tháng sau) thì
  phần mang sang cũ còn hạn mà chưa nhập được mang tiếp.
- Không có nút trên màn hình (không whitelist).
- Test `test-novaohop.py` (D230: dựng lại đúng tình huống — nhập lại tồn 9.940, sản xuất thường vẫn bị ghi nợ, hàng
  chấm 30–31/10 nhập 01/11, nợ chấm sót tháng 10 bị chấm tháng 11 trả mất, nợ đã Bỏ qua, phiếu huỷ, Tết nháp, chấm
  03/10 không bao giờ nhập; xem trước / làm thật / đối soát lại / chạy lại / mốc mới; luật mới: phiếu trước mốc, đúng
  mốc, phần mang sang hết hạn, chờ nhập kho + chia HSD, Ghi cho công khoán; cửa sổ quanh mốc, dữ liệu mang sang hỏng).
- **Thêm ô** (SX Settings): `git pull` → `bench --site site1.local migrate` → `bench restart` → chạy lệnh xem trước →
  làm thật.

## Bỏ nợ đơn giá vào hộp tháng trước — chỉ tính nợ từ đầu tháng này (D229)

- **Hỏi** (04/11/2026): viết lệnh bỏ nợ đơn giá của ghi hộp tháng trước, chỉ tính nợ từ đầu tháng này.
- **Lệnh** (chạy trên site; gọi trần là xem trước, không ghi gì):
  ```
  bench --site site1.local execute sx.api.nogia.bo_no_truoc                                   # xem trước, mốc = đầu tháng này
  bench --site site1.local execute sx.api.nogia.bo_no_truoc --kwargs "{'chay': 1}"            # làm thật
  bench --site site1.local execute sx.api.nogia.bo_no_truoc --kwargs "{'tu_ngay': '2026-11-01', 'chay': 1}"   # mốc tự chọn
  ```
  - Mọi khoản nợ **Chờ giá** của ngày sản xuất **trước mốc** → **Bỏ qua**, lý do *"Bỏ nợ trước 01/11/2026 — chỉ tính nợ
    đơn giá từ 01/11/2026 (D229)"*, ghi người / lúc xử lý như bấm Bỏ qua ở thẻ. Nợ đã áp giá / đã bỏ qua / đã huỷ giữ
    nguyên; nợ từ mốc trở đi (kể cả đúng ngày mốc) không đụng.
  - **Đặt mốc** ở SX Settings → ô mới *Tính nợ đơn giá từ ngày* (chỉ đọc — chỉ lệnh này đặt, để mốc luôn đi kèm việc bỏ
    nợ cũ). Từ đó đồng bộ lương của ngày **trước mốc** (lưu lại / sửa / xoá dòng bảng vào hộp, Ghi cho công khoán, THỬ
    LẠI, job 5 phút) **không thêm / sửa / huỷ nợ đơn giá** — nợ đã bỏ không mọc lại (không có mốc thì ngày còn thiếu giá
    mà đồng bộ lại là khoản đã Bỏ qua sinh thành nợ Chờ giá mới). Ngày từ mốc trở đi vẫn ghi nợ như D99.
  - Báo cáo in mốc (và mốc cũ), số khoản / mã / hộp, từng mã · cách làm kèm các ngày, số nợ còn giữ từ mốc.
  - Chặn: `tu_ngay` sai dạng (phải `YYYY-MM-DD` — `01/11/2026` Frappe đọc thành 11/01), mốc sau hôm nay (là bỏ luôn nợ
    của ngày đang làm), site chưa migrate ô mốc. Chạy lại an toàn: hết nợ trước mốc thì chỉ đặt lại mốc.
- **Lương**: các dòng đó **giữ 0 đồng** trong phiếu lương (như Bỏ qua từng khoản); phiếu lương tháng trước hết bị chặn
  duyệt vì nợ giá. Muốn trả khoản nào thì sửa phiếu lương trên Desk. Thẻ Sổ nợ đơn giá (màn Quản lý) chỉ còn nợ từ mốc.
- Không có nút trên màn hình (không whitelist): bỏ nợ hàng loạt là quyết định về lương, chạy bằng bench.
- Test `test-nogia.py` (D229: xem trước không ghi gì, đúng các khoản chờ giá trước mốc, nợ đã xử lý / từ mốc không đụng,
  lưu qua validate, đặt mốc + xoá cache, phiếu lương tháng trước duyệt được — tháng này vẫn chặn, thẻ sổ nợ, chạy lại,
  mốc tự chọn, chặn ngày sai dạng / tương lai / chưa migrate, báo cáo), `test-dongbo.py` (ngày trước mốc: lương vẫn ghi,
  không sinh nợ, nợ sẵn có để nguyên; ngày đúng mốc tính như thường).
- **Thêm ô** (SX Settings): `git pull` → `bench --site site1.local migrate` → `bench restart` → chạy lệnh xem trước →
  làm thật.

## Kiểm kê thành phẩm: mã không đếm GIỮ NGUYÊN — kiểm một số mã (D228)

- **Hỏi** (04/11/2026): kiểm kê ở màn Nhập kho — hôm nay chỉ kiểm một số mã, các mã không đếm muốn giữ nguyên hiện trạng.
  Trước đây chốt luôn **đặt lại toàn kho** (D188): mã có tồn mà không đếm bị đưa về 0 — đếm sót một mã là xoá mất hàng
  đang có (rồi phải nhập lại).
- **Nay** mỗi phiếu kiểm kê thành phẩm có lựa chọn **Mã không đếm khi chốt**:
  - **Giữ nguyên** (mặc định phiếu mới): chốt chỉ đặt lại các mã **đã đếm** (kể cả mã bấm **Không còn** — về 0 vì đã
    đếm là hết). Mã không đếm không vào kế hoạch: không chứng từ kho, không chuyển lô, không bật quản lý lô, không bị
    chặn vì có chứng từ sau lúc bắt đầu kiểm kê — tồn giữ nguyên như sổ.
  - **Về 0 — đặt lại toàn kho**: như D188 — dùng khi kiểm toàn kho.
- **Chọn** ở màn bắt đầu kiểm kê (hai nút chọn ngay trên nút KIỂM KÊ CHỈ SỐ LƯỢNG / KÈM HẠN SỬ DỤNG; lần bắt đầu sau lại
  mặc định Giữ nguyên), **đổi được** trên phiếu đang đếm tới lúc chốt (`sx.api.kiemke.dat_khong_dem`). Dòng mã chưa đếm
  ghi "chưa đếm — giữ nguyên" / "chưa đếm — chốt về 0" theo lựa chọn; xem trước báo "N mã có tồn mà không đếm — GIỮ
  NGUYÊN" (kèm tên), hộp xác nhận chốt nói "Đặt lại các mã đã đếm theo số đếm — mã không đếm giữ nguyên"; biên bản ghi
  phạm vi ("Chỉ các mã đã đếm — mã không đếm giữ nguyên tồn" / "Đặt lại toàn kho"). Huỷ chốt, mở lại (D196) giữ lựa chọn.
- Phiếu đang đếm lập trước D228 (ô trống) vẫn là **Về 0** như cũ — thẻ hiện rõ, bấm Giữ nguyên nếu cần. Kiểm kê bán
  thành phẩm không có lựa chọn này (lô chưa cân luôn giữ nguyên).
- Test `test-kiemke.py` (D228: chỉ mã đã đếm vào kế hoạch, mã không đếm giữ tồn — kể cả mã không lô không bị bật lô,
  không chặn vì chứng từ sau lúc bắt đầu, đổi Về 0 ra đúng D188, biên bản, huỷ chốt giữ lựa chọn, phiếu cũ = Về 0, bán
  thành phẩm; các phần D154 → D227 mở phiếu "Về 0"), `test-sohsd.mjs` (chọn lúc bắt đầu, đổi trên phiếu, chữ trên dòng
  mã / xem trước / hộp xác nhận).
- **Thêm ô** (SX Kiem Ke: Mã không đếm khi chốt): `git pull` → `bench --site site1.local migrate` → `bench restart`.
  Build **sx-170**.

## Mã lô nguyên liệu mua = viết tắt NCC + mã hàng + ngày nhập (D227)

- **Hỏi** (03/11/2026): lô tự tạo theo số lô NCC (D226) không ổn — tạo số lô theo ngày nhập hàng: viết tắt của NCC, tên
  sản phẩm và ngày nhập. **Đã làm**: mã lô `{viết tắt NCC}-{prefix mã hàng}-{DDMMYY}`, vd Công ty TNHH Hương liệu ABC
  giao Hương cốm ngày 03/11/2026 → **`HLABC-HC-031126`**. Không cần ghi số lô NCC mới duyệt được nữa.
- **Viết tắt NCC**: ô mới *Viết tắt (mã lô)* trên NCC (ngay dưới tên). Trống thì lần duyệt phiếu nhập đầu tiên app rút
  gọn tên NCC — bỏ dấu, bỏ "Công ty / TNHH / Cổ phần / Thương mại / Dịch vụ / Sản xuất…", lấy chữ đầu mỗi từ, giữ
  nguyên cụm viết hoa sẵn (ABC) — rồi **lưu vào ô đó**; sửa được (lô đã tạo giữ tên cũ). Hai NCC trùng chữ thì NCC sau
  thêm số (`HLABC2`). Tối đa 8 ký tự.
- **Prefix mã hàng**: ô *Prefix mã lô* của Item — cùng ô lô sản xuất đang dùng (D102/D103): trống thì rút gọn mã hàng
  (Hương cốm → `HC`, Bơ → `BO`) và lưu lại; hai mã trùng chữ thì mã sau thêm số (`HC2`).
- **Ngày nhập** = ngày ghi sổ của phiếu nhập mua / hoá đơn mua.
- **Cùng NCC + cùng mã + cùng ngày** = một lô (nhiều dòng / nhiều phiếu trong ngày nhập vào lô đó), trừ khi số lô NCC
  hoặc HSD khác nhau (một bên chưa ghi thì vẫn tính là cùng) → lô riêng `-2`, `-3`…. Ngày khác = lô khác.
- **Số lô NCC** (ô Lô NCC, không bắt buộc) + NSX / HSD lô NCC vẫn ghi vào lô — truy ngược về NCC, sổ BM.07.03 vẫn có cột
  số lô NCC. Ngày sai vẫn chặn như D226.
- **Màn Tiếp nhận NL**: dòng mã có lô hiện trước "Duyệt phiếu sẽ tạo lô **HLABC-HC-031126** … — ghi mã này lên bao"
  (chỉ xem, chưa ghi viết tắt / prefix; trùng lô cùng ngày thì lúc duyệt còn thêm `-2`).
- Test `test-lomua.py` (viết tắt NCC, cùng ngày / khác lô NCC / khác HSD / khác ngày, trùng chữ NCC / mã, xem trước,
  site chưa migrate), `test-tiepnhanqc.py`, `test-tiepnhanqc.mjs`.
- **Thêm custom field** (Supplier: Viết tắt (mã lô); đổi nhãn Item: Prefix mã lô): `git pull` →
  `bench --site site1.local migrate` → `bench restart`. Build **sx-169**.

## Nhập mua nguyên liệu: duyệt phiếu tự tạo lô từ ô Lô NCC (+ NSX / HSD) (D226)

- **D227 đổi cách đặt tên**: mã lô không còn = số lô NCC mà là viết tắt NCC + mã hàng + ngày nhập, và không bắt ghi số
  lô NCC nữa — xem mục D227. Phần dưới giữ làm lịch sử.
- **Hỏi** (03/11/2026): nhập hoá đơn mua báo "Serial No / Batch No are mandatory for Item Hương cốm". Nguyên nhân: mã
  nguyên liệu quản lý theo lô (seed bật *Has Batch No*, tắt *Automatically Create New Batch* — mã lô phải là số lô
  NCC, không để ERPNext đặt mã) mà dòng hàng chưa chọn Batch No. **Đã chốt**: app tự tạo lô từ ô Lô NCC.
- **Duyệt** phiếu nhập mua / hoá đơn mua có trừ kho (`before_submit` → `sx/api/lo_mua.py`, trước on_submit của ERPNext
  — nơi lập bundle lô từ ô Batch No). Dòng mã có lô chưa chọn Batch No / bundle mà có **Lô NCC**:
  - cùng mã + cùng số lô NCC + HSD khớp (một bên chưa có HSD cũng tính khớp) → **nhập thêm vào lô đó**, điền HSD /
    NSX / ô Lô NCC còn trống — kể cả lô tạo tay trên Desk đặt tên đúng số lô;
  - chưa có → **tạo lô tên = số lô NCC**; tên đã dùng (lô của mã khác, cùng mã mà khác HSD, lô đã tắt) thì `-2`,
    `-3`… như lô tồn đầu `TD-`. Lô ghi NSX / HSD lô NCC, NCC, chứng từ nguồn và ô *Lô NCC (số lô trên bao bì)* (chỉ
    đọc) — chuyến sau tìm đúng lô qua ô này. Không ghi NSX thì NSX của lô để trống (ERPNext mặc định ngày tạo lô =
    ngày nhận hàng, không phải NSX in trên bao bì);
  - duyệt xong báo lại từng dòng: lô nào, tạo mới hay nhập thêm.
- **Chặn**, báo một lần đủ các dòng bằng tiếng Việt (thay cho lỗi tiếng Anh từng mã): dòng mã có lô chưa có Lô NCC;
  HSD không sau NSX (gõ đảo hai ô?); HSD đã qua ngày nhập (ERPNext cũng chặn lô hết hạn); NSX sau ngày nhập; mã tích
  *Has Expiry Date* (không có Shelf Life) mà chưa ghi HSD. Đã chặn thì chưa tạo lô nào.
- **Không đụng**: dòng đã chọn Batch No / có bundle, mã không lô, mã serial, hàng không giữ kho, dòng nhận chuyển nội
  bộ, mã bật *Automatically Create New Batch* mà không ghi Lô NCC (ERPNext tự sinh), hoá đơn mua không trừ kho, phiếu
  trả hàng NCC. Lưu nháp không tạo lô (xoá phiếu nháp không để lại lô rác); duyệt hỏng ở bước sau thì lô rút theo.
- **Màn Tiếp nhận NL** (QC, điện thoại): dưới Lô NCC thêm hai ô ngày **NSX**, **HSD**; dòng mã có lô ghi "duyệt phiếu
  sẽ tạo lô theo số lô NCC + NSX / HSD này", dòng đã chọn lô thì hiện lô đó. Ngày lạ bị chặn khi lưu. Desk: dòng hàng
  phiếu nhập mua / hoá đơn mua có *NSX lô NCC*, *HSD lô NCC* ngay sau *Lô NCC* — thủ kho gõ thẳng cũng được. NSX /
  HSD tính là ô QC như Lô NCC (đã ghi thì dòng phải có kết luận tiếp nhận). Phiếu sự cố của lô Không đạt / Cách ly
  gắn đúng lô vừa tạo (W11).
- Sổ BM.07.03: cột NSX / HSD lấy theo bao bì QC ghi trên dòng trước, thiếu mới lấy của lô.
- Test `test-lomua.py` (tạo / dùng lại / trùng tên / lô tạo tay / ngày sai / chứng từ không xét / site chưa migrate),
  `test-tiepnhanqc.py` (ghi ngày, ngày lạ, duyệt → lô + phiếu sự cố gắn lô, BM.07.03), `test-tiepnhanqc.mjs`,
  `test-tiepnhan.py`, `test-kiemxe.py`.
- **Thêm custom field** (dòng phiếu nhập mua / hoá đơn mua, Batch): `git pull` → `bench --site site1.local migrate` →
  `bench restart`. Build **sx-168**.

## Công khoán làm theo giờ (33.000đ/giờ) — QC ghi ở màn Ghi hộp, tính như lương sản phẩm (D225)

- **Hỏi** (02/11/2026): thỉnh thoảng công khoán ra làm việc tính theo giờ như công nhật (33.000đ/giờ) thì tính thế
  nào. **Đã chốt**: tính **như lương sản phẩm** (Chủ nhật / 1-1 nhân 1,2; vào thưởng thâm niên 5%); **QC ghi ở màn
  Ghi hộp**.
- **Ghi**: bấm tên công nhân (hoặc + ở dòng của người đó) → màn chọn mã có nút **⏱ LÀM THEO GIỜ** → bàn số **Số
  giờ** (giờ lẻ dùng phím phẩy: 2,5) → XONG, hoặc + GHI TIẾP để ghi thêm hộp cho cùng người. Bàn số hiện tiền (số
  giờ × đơn giá) và hai ô ăn ca / ăn đêm như khi chấm hộp.
  - Mỗi người **một số giờ cho cả ngày**: bảng ghi hiện dòng "⏱ Làm theo giờ · 2,5 giờ" — bấm số để sửa, ✕ để bỏ.
    Người chỉ làm theo giờ (không hộp) cũng tính là đã nhập; chân bảng ghi tổng giờ; copy gửi nhóm kèm
    "Làm theo giờ: 2,5 giờ". Công nhật / công khoán chung không có lối này (không phải một người).
  - Lưu ở bảng chấm theo người của bảng vào hộp (cạnh ăn ca): `so_gio`, `don_gia_gio`, `tien_gio`. Máy chỉ gửi
    **khoá vừa đổi** — hai QC cùng chấm một người (người ghi giờ, người chấm ăn) không đè số của nhau; máy bản cũ
    không biết số giờ thì không xoá giờ.
- **Đơn giá**: SX Settings → *Đơn giá làm theo giờ (công khoán) / giờ*, mặc định **33.000**. Chốt lúc ghi giờ lần
  đầu và giữ qua các lần lưu sau — đổi đơn giá chỉ áp cho giờ ghi từ đó. Một ngày tối đa 24 giờ.
- **Phiếu lương**: chốt ngày (đồng bộ lương) ghi một dòng chi tiết **Làm theo giờ** (số giờ × đơn giá) vào ngày đó —
  cộng vào lương SP của ngày như tiền hộp, nên Chủ nhật nhân 1,2 và tính vào thâm niên. Người chỉ làm theo giờ vẫn
  có dòng lương. Chốt lại ngày thì ghi đè, không cộng dồn. Tổng lương SP của ngày (màn Quản lý) gồm tiền giờ. Thẻ
  Phiếu lương: dòng "Làm theo giờ — 2,5 giờ × 33.000 đ", từng ngày ghi số giờ; lịch tháng (khối Theo người) ghi giờ.
- Desk: phiếu lương — ô *Mã hàng* hết bắt buộc trên form (dòng giờ không có mã), server vẫn chặn dòng sản phẩm
  thiếu mã; cột *Số giờ* trên lưới chi tiết.
- Test `test-giocong.py` (chốt ngày → phiếu lương: người chỉ làm theo giờ, hệ số Chủ nhật, thâm niên, chốt lại ghi
  đè, kiểm dòng), `test-giocong.mjs` (Chromium: nút, bàn số giờ lẻ, chỉ gửi khoá vừa đổi, sửa / bỏ, công nhật,
  copy, thẻ phiếu lương), `test-ghihop.py` (gộp theo khoá, giữ đơn giá, trần 24 giờ), `test-luong.py`,
  `test-dongbo.py`, `test-lich.py`.
- **Đổi DocType** (bảng chấm theo người, chi tiết phiếu lương, SX Settings): `git pull` →
  `bench --site site1.local migrate` → `bench restart`. Build **sx-167**.

## Bảng giá vào hộp: mọi thành phẩm hai cách làm Tay / Máy — giá tạm 1 đồng, nhập giá thật sau (D224)

- **Hỏi** (02/11/2026): phần ghi hộp — các sản phẩm có hai hình thức làm Tay và Máy; viết seed cho nhanh, tạm để giá
  1 đồng rồi nhập tay sau.
- **Lệnh seed** (`sx/seed/don_gia.py`), chạy một lần trên site — gọi trần là xem trước, như cả `sx.seed`:
  ```
  bench --site site1.local execute sx.seed.don_gia.tay_may                                   # xem trước, không ghi gì
  bench --site site1.local execute sx.seed.don_gia.tay_may --kwargs "{'dry_run': 0}"         # ghi, hiệu lực từ hôm nay
  bench --site site1.local execute sx.seed.don_gia.tay_may --kwargs "{'dry_run': 0, 'tu_ngay': '2026-11-03'}"
  ```
  - Tạo cách làm **Tay**, **Máy** (SX Cach Lam) nếu chưa có — đang tắt thì bật lại; site có sẵn "máy" chữ thường thì
    dùng đúng tên đó.
  - Lập **bảng giá mới hiệu lực từ `tu_ngay`** (mặc định hôm nay), chép đủ dòng của bảng đang dùng — tra giá chỉ đọc
    một bảng nên bảng mới phải đủ. Bảng cũ giữ nguyên, ngày trước đó vẫn tính giá cũ. Đã có bảng đúng ngày đó thì sửa
    bảng đó.
  - Mỗi thành phẩm hai dòng **Tay**, **Máy**, xếp theo tên hàng: dòng thiếu thêm giá **1 đồng**, dòng đã có giữ nguyên
    giá. **Giá chung** và cách làm khác của thành phẩm bỏ khỏi bảng mới — QC ghi hộp phải chọn Tay hoặc Máy; báo cáo in
    lại giá cũ để đối chiếu khi nhập giá thật. Dòng của mã không phải thành phẩm giữ nguyên.
  - **Dừng, không ghi gì** khi bảng vào hộp chưa chốt (hoặc sổ nợ đơn giá đang chờ giá) từ `tu_ngay` trở đi còn dòng
    thành phẩm không cách làm / cách làm khác: đổi bảng là các dòng đó hết giá để tra. Báo cáo liệt kê và gợi ý
    `tu_ngay` là ngày sau đó.
  - Chạy lại an toàn: đủ rồi thì không ghi gì; có thành phẩm mới thì chỉ thêm mã mới, giữ giá đã nhập.
- **Giá 1 đồng = giá tạm, coi như CHƯA có giá** (`sx.utils.GIA_TAM`). Bảng vào hộp lưu giá ngay lúc ghi, ngày đã chốt
  không tự tính lại — để 1 đồng là giá thật thì ngày nào chốt trước khi nhập giá, công nhân bị tính 1 đồng/hộp. Nay:
  - màn Ghi hộp vẫn hiện Tay / Máy để chọn, ghi "**chưa có giá**" (bàn số: "⚠ chưa khai đơn giá"); thẻ Sổ nợ vào hộp
    → Ghi cho công khoán cũng vậy;
  - dòng ghi tính 0 đồng, báo "Thiếu đơn giá"; chốt ngày thì vào **Sổ nợ đơn giá** theo mã + cách làm;
  - nhập giá thật ở SX Bang Don Gia (sửa 1 → giá thật) rồi bấm **Áp giá** ở màn Quản lý; ngày chưa chốt thì lưu lại
    bảng vào hộp là tính lại;
  - cách làm có dòng giá tạm thì không rơi về giá chung — rơi về là trả nhầm giá mà không ai biết để áp lại.
- Các bài kiểm thử trình duyệt tìm Chromium ở `/opt/pw-browsers/chromium` — máy chạy thử đổi bản Chromium thì bài ghim
  số bản cũ lặng lẽ bỏ qua.
- Test `test-taymay.py` (seed: xem trước / ghi, bảng mới đủ dòng, giữ giá đã nhập, cách làm có sẵn, dừng khi mất giá,
  chạy lại; bảng ra qua `kiem_dong` thật), `test-dongia.py` (giá tạm khi tra giá, danh mục màn Ghi hộp),
  `test-novaohop.py`, `test-khoanchung.mjs` (Chromium: "chưa có giá" ở hai màn chọn cách làm).
- Không đổi DocType: `git pull` → `bench restart` → chạy lệnh seed (xem trước rồi ghi). Build **sx-166**.

## Ô lô ERPNext tự điền: một lô không đủ số thì lấy lô HSD gần nhất, không phải lô cuối (D223)

- **Thấy** (23/10/2026, khung *Đã chia lô* của D222): đơn 600 hộp *Bánh đậu xanh hương vị sen Hộp lễ 100g* — dòng mang
  lô **LS-HSD100727** (HSD 10/07/2027, còn 558), lấy thêm LS-HSD100627 (10/06, còn 11) + LS-HSD250627 (25/06, còn 31).
  Đủ 600 = hết cả ba lô, nhưng lô trên dòng lại là lô HSD **xa nhất**.
- **Nguyên nhân — ERPNext** (`get_item_details.update_stock`, 16.15.1): dòng chưa có lô thì ERPNext đi lần các lô
  (thứ tự ở Stock Settings) trừ dần số cần và **ghi đè ô lô mỗi vòng** → dòng mang lô **cuối cùng** cần tới. Gặp khi số
  lượng đã có lúc điền lô: hoá đơn / phiếu giao lập từ đơn hàng, lưu hoá đơn có dòng chưa chọn lô. Đơn 300 hộp thì lô
  10/07 đủ → ERPNext ghi **cả 300 vào lô 10/07, không báo gì**; hai lô cũ vẫn nằm trên sổ dù kho đã xuất theo HSD →
  sổ lô lệch kho thật.
- **Vá** (`sx/va_erpnext.py`, bản vá 2, cùng chỗ bọc của D205): dòng cần hơn một lô thì ô lô = **lô HSD gần nhất còn
  hàng** (trừ phần các dòng khác của phiếu đã lấy, như ERPNext); lúc gửi, D221 / D222 chia phần thiếu theo HSD → đơn 600
  ghi 10/06 11 + 25/06 31 + 10/07 558; đơn 300 ghi 10/06 11 + 25/06 31 + 10/07 258. Giá theo lô (nếu có) theo lô mới.
  Không đụng: lô người lập đã chọn, dòng mà một lô đủ số, mã có số serial. Bản vá lỗi thì giữ lô ERPNext chọn, ghi
  Error Log — không làm hỏng việc chọn mã.
- Khung *Đã chia lô* đổi chữ "Lô đang chọn" → "**Lô trên dòng**" (lô thường do ERPNext điền, không phải người lập chọn).
  Từ nay đơn nào một dòng cần hơn một lô cũng hiện khung này sau khi gửi.
- Dòng mà **một lô đủ số** thì ERPNext lấy lô đầu tiên theo Stock Settings → *Pick Serial / Batch Based On*: để
  **Expiry** thì cũng là lô HSD gần nhất (FIFO là lô tạo trước — lô tạo cùng lúc ở kiểm kê thì không theo HSD).
- Test `test-vaerpnext.py` (chạy nguyên văn mã ERPNext 16.15.1): trước vá tái hiện đúng đơn 600 / đơn 300; sau vá lô HSD
  gần nhất, Stock Settings xếp FIFO vẫn theo HSD, trừ lô các dòng khác, phiếu giao kèm đơn hàng, giá theo lô, các ca
  không đụng, bản vá lỗi.
- Không đổi DocType, không đổi hooks: `git pull` → `bench restart`.

## Hoá đơn bán / phiếu giao: một dòng phải gộp nhiều lô mới đủ — tự chia như POS (D222)

- **Hỏi** (23/10/2026): làm Sales Invoice cũng bị như POS (D221) — tồn đủ ở 2 lô mà báo lô âm.
- **Nguyên nhân**: giống POS. Hoá đơn bán trừ kho / phiếu giao trên Desk cũng chỉ có **một ô lô** mỗi dòng: chọn mã là
  ERPNext tự điền lô HSD gần nhất còn hàng — lúc số lượng còn là 1 — gõ số lượng lớn hơn thì dòng vẫn giữ lô đó; người
  lập chọn tay cũng chỉ một lô. Gửi → ERPNext trừ cả dòng vào đúng một lô → *Batch … has negative stock*.
- **Sửa**: hook chia lô của D221 (`sx/api/pos_lo.py`) chạy thêm ở `before_submit` của **Sales Invoice có Update Stock**
  và **Delivery Note** — sau chốt thiếu lô (W06), trước chốt thu hồi / xuất xưởng. Khác phiếu POS:
  - **Lô người lập chọn luôn lấy trước**, kể cả lô đang thu hồi / chưa duyệt xuất xưởng — khi đó chốt bán chặn đúng lý
    do, không lặng lẽ đổi lô của thùng hàng đã giao (W06, W26). Các lô thêm vào: HSD gần trước, lô bị khoá sau cùng.
  - **Gửi xong báo lại** (khung cam *Đã chia lô*): từng dòng — số bán, lô đang chọn chỉ còn bao nhiêu, các lô đã ghi
    kèm HSD — để đối chiếu với lô trên thùng hàng đã giao. Sai lô: huỷ chứng từ, chọn lại lô cho dòng rồi gửi lại.
  - Chứng từ **đặt tay ngày giờ ghi sổ** (ghi lùi): số còn từng lô lấy số nhỏ hơn giữa lúc ghi sổ và hiện tại — lô đã
    bán bớt sau lúc đó, lô nhập sau lúc đó không lấy (ERPNext kiểm cả phần sau ngày ghi sổ).
- Không xét: hoá đơn không trừ kho, trả hàng. **Hoá đơn gộp từ POS lúc đóng ca** đi đường riêng — D265.
- Test `test-poslo.py` thêm: hoá đơn / phiếu giao chia đúng, các loại không xét, lô người lập chọn bị khoá vẫn trước
  (phiếu POS thì xuống cuối), ghi lùi ngày, lời báo sau khi gửi, thứ tự hook (chia lô sau `tam_tat_lo` + W06, báo lại
  trước `bat_lai_lo` — D198 vẫn đứng cuối).
- Đổi hooks, không đổi DocType: `git pull` → `bench --site site1.local migrate` (xoá cache hooks) → `bench restart`.

## POS: một dòng phải gộp nhiều lô mới đủ — báo lô âm dù các lô cộng lại thừa đủ (D221)

> Từ D265 quầy không chọn lô nữa — phần này chỉ còn chạy khi **tắt** SX Settings → "Bán POS không cần chọn lô".

- **Hỏi** (22/10/2026): mã còn tồn 2 lô, bán bằng POS một số lượng mà phải gộp 2 lô mới đủ → POS báo lô âm.
- **Nguyên nhân — cách màn POS của ERPNext 16 gắn lô**: mỗi dòng giỏ hàng mang **một** lô (ô `batch_no`). Lô được chọn
  lúc thêm mã vào giỏ — khi số lượng còn là 1 — là lô HSD gần nhất còn hàng; tăng số lượng thì dòng **vẫn giữ lô đó**.
  Màn POS chỉ kiểm **tổng** tồn của mã, không kiểm từng lô, nên vẫn cho thanh toán. Lúc ghi phiếu, ERPNext dựng gói lô
  **một lô** cho cả số lượng của dòng → *Batch … has negative stock … Please add a stock quantity of N* (N = số bán −
  số còn của lô đó).
- **Sửa** (`sx/api/pos_lo.py`, hook `before_submit` của POS Invoice, đứng đầu — trước khi ERPNext dựng gói lô): dòng
  có lô mà lô đó không đủ → lấy hết phần còn của lô đang gắn, phần thiếu lấy lần lượt các lô khác theo HSD gần trước;
  ghi thành **một gói lô nhiều lô** cho dòng — y như khi thu ngân tự chọn nhiều lô trong hộp chọn lô của POS. Dòng,
  giá, tiền, hoá đơn in không đổi; đóng ca gộp hoá đơn mang nguyên gói lô sang hoá đơn bán.
  - Số còn từng lô tính đúng như ERPNext khi tự chọn lô: đã trừ phiếu POS khác chưa đóng ca, hàng giữ chỗ; bỏ lô hết
    hạn. Nhiều dòng cùng mã trên một phiếu: dòng sau trừ phần các dòng trước đã lấy. Bán theo thùng tính theo hộp.
  - Lô đang thu hồi (W26) / chưa duyệt xuất xưởng BM.08.04 (W08) xếp **sau cùng** — chỉ đụng tới khi các lô bán được
    không đủ, và khi đó chốt bán báo đúng lý do (lô thu hồi / chưa duyệt) thay cho "lô âm".
  - Các lô cộng lại vẫn không đủ → để nguyên, ERPNext báo lô âm như cũ (thiếu hàng thật → kiểm kê / nhập bù). Phiếu
    trả hàng, dòng thu ngân đã tự chọn lô bằng hộp chọn lô: không đụng.
  - Lô còn **nhiều hơn** số bán mà vẫn báo âm → không phải lỗi này, xem D207 (điểm âm trong lịch sử lô).
- Chỉ phiếu POS (POS Settings → *Invoice Type* = POS Invoice, như đang dùng). Hoá đơn bán / phiếu giao lập ở Desk:
  xem D222.
- `sx.api.xuatxuong.lo_chua_duyet` — lô chưa duyệt xuất xưởng — tách ra dùng chung cho chốt bán (`kiem_ban`) và chia lô.
- Test `test-poslo.py` (chia lô: lô đang gắn trước, HSD gần trước, lô bị khoá sau cùng, không đủ thì để nguyên, nhiều
  dòng / nhiều kho, thùng / kg lẻ; gói lô gắn đúng phiếu / dòng / ngày giờ, để nháp; dòng sau khi chia đúng là dòng
  ERPNext không dựng gói một lô nữa — điều kiện chép nguyên văn 16.15.1), `test-xuatxuong.py` (lô chưa duyệt; nhiều
  dòng chặn đúng dòng).
- Đổi hooks, không đổi DocType: `git pull` → `bench --site site1.local migrate` (xoá cache hooks) → `bench restart`.

## Vào hộp Tết: dòng trùng HSD cũng tự gộp (D220)

- Như màn Nhập kho (D218): chọn / quét mã luôn mở **dòng mới**; LƯU mà HSD trùng một dòng đang có của mã thì **cộng vào
  dòng đó** — bàn số nói trước "cộng vào dòng đang có 60 → 84", lưu xong báo "Cộng vào dòng HSD …: 60 + 24 = 84"; thùng /
  hộp cộng theo từng đơn vị. Sửa HSD một dòng sang trùng dòng khác thì hai dòng gộp làm một. Trước đây trùng HSD bị chặn.
- Hàm cộng thùng / hộp dùng chung hai màn: `congChiTiet` (`cards/nhapkhotp.js`) — đơn vị cùng tên mà khác hệ số để riêng
  (giữ đúng tổng), bên chưa có cách chia thì chia tạm theo bảng quy đổi, không chia khớp thì để ở đơn vị kho.
- Test `test-sohsd.mjs` (màn Tết: dòng mới, nói trước, cộng, sửa-gộp, LƯU mỗi lô một dòng; congChiTiet), `test-tet.py`.
- Không đổi DocType: `git pull` → `bench restart`. Build **sx-165**.

## Kiểm kê chỉ số lượng — HSD tự chia (lô còn hạn ngắn nhất xuất trước); kiểm kê cũ thành "kiểm kê kèm hạn sử dụng" (D219)

- **Hỏi**: thêm kiểm kê mới chỉ cần nhập số lượng, HSD tự tính theo nguyên tắc lô còn hạn ngắn nhất xuất trước; kiểm kê
  cũ đổi tên thành "kiểm kê kèm hạn sử dụng".
- **Thẻ Kiểm kê kho, kho thành phẩm** — chưa có phiếu đang đếm thì chọn một trong hai:
  - **KIỂM KÊ CHỈ SỐ LƯỢNG** (mới): mỗi mã bấm **ĐẾM**, gõ số thùng / hộp — bàn số không có ô HSD. Thẻ bày ngay HSD tự
    chia ("→ HSD tự chia: 18/06/27: 40 · 08/06/27: 15"). Quét hộp cũng mở bàn số chỉ số lượng.
  - **KIỂM KÊ KÈM HẠN SỬ DỤNG**: kiểm kê như trước (D154) — đếm theo từng HSD in trên hộp.
  Tên thẻ khi đang đếm nói rõ cách đếm; phiếu giữ cách đếm từ lúc bắt đầu tới lúc chốt (cả khi huỷ chốt, mở lại — D196).
- **Cách chia HSD** (`sx/kiem_ke.chia_fefo`, tính lúc xem trước / chốt trên đúng tồn các lô dùng làm số sổ sách): mỗi
  mã, hàng còn lại là các lô **hạn dài nhất** — lấy từ HSD muộn nhất lùi dần, mỗi HSD tối đa số sổ đang có; phần thiếu
  rơi vào lô hạn ngắn nhất (coi như đã xuất trước). Đếm **nhiều hơn** sổ thì phần dư vào HSD **sớm nhất** đang có (sổ đã
  cho xuất hàng hạn ngắn trước — hộp dư là hộp sổ tưởng đã xuất; không làm hàng "trẻ" hơn thật). Tồn chưa rõ HSD (lô cũ,
  không lô) coi như cũ nhất. Rồi chốt đi đúng đường của kiểm kê kèm HSD (D188: đặt lại toàn kho, mỗi mã mỗi HSD một lô,
  mã không đếm về 0; chuyển lô / thiếu / thừa).
- Mã mà sổ **không có lô nào có HSD** (ngoài sổ, chưa quản lý lô, lô chưa ghi HSD) thì không chia được: dòng mã hiện
  "+ HSD" kèm lời nhắc — đếm mã đó kèm HSD ngay trên phiếu. Mã chia được mà biết chắc HSD thì vẫn bấm "kèm HSD" được.
  Còn mã chỉ số lượng không chia được thì chốt bị chặn, nói tên mã.
- Xem trước / biên bản: mã chỉ số lượng ghi HSD tự chia; biên bản ghi cách đếm, dòng HSD đánh dấu "(tự chia)".
- DocType **SX Kiem Ke** thêm ô **Cách đếm** (`cach_dem`: Kèm hạn sử dụng / Chỉ số lượng; phiếu cũ = kèm HSD). API mới
  `sx.api.kiemke.ghi_so`; `bat_dau` nhận `cach_dem`.
- Test `test-kiemke.py` (chia: ít / đúng / dư so với sổ, lô thu hồi / âm / chưa HSD, không chia được; phiếu: mở theo cách
  đếm, ghi_so, thẻ bày số chia, xem trước, chặn chốt, đếm kèm HSD trên phiếu chỉ số lượng, chặn trộn hai cách, chốt ra
  đúng tồn theo HSD, biên bản nháp / đã chốt, huỷ chốt giữ cách đếm, phiếu bán thành phẩm không có cách đếm),
  `test-sohsd.mjs` (hai nút bắt đầu, ĐẾM không ô HSD, số tự chia, sửa về 0, quét hộp, mã không tự chia, xem trước).
- **Đổi DocType**: `git pull` → `bench --site site1.local migrate` → `bench restart`. Build **sx-164**.

## Nhập kho thành phẩm: nhiều dòng cùng lô (cùng mã, cùng HSD) — tự gộp vào phiếu (D218)

- **Hỏi**: màn Nhập kho cho nhập nhiều dòng trùng lô (trùng HSD), app tự gộp vào phiếu.
- **Trước**: cùng mã + cùng HSD là một lô (W05) nên bàn số chặn "Mã này đã có dòng HSD …", duyệt thì chặn "Dòng x và y …
  cùng một lô" — phải tự cộng tay.
- **Giờ** (`cards/nhapkhotp.js`):
  - Chọn / quét một mã luôn mở **dòng mới** (trước: mở sửa dòng HSD mặc định) — hàng một lô nằm vài chồng thì đếm chồng
    nào ghi chồng đó.
  - LƯU mà HSD trùng một dòng đang có của mã → **cộng vào dòng đó**. Bàn số nói trước ("cộng vào dòng đang có 245 → 365"),
    lưu xong báo "Cộng vào dòng HSD 09/01/27: 245 + 120 = 365". Thùng / hộp cộng theo từng đơn vị (20 thùng 5 hộp + 10
    thùng = 30 thùng 5 hộp); dòng chưa có cách chia thì chia tạm từ tổng.
  - Sửa một dòng sang HSD trùng dòng khác → hai dòng gộp làm một, cộng cả số lập lẫn số đếm.
  - **Thủ kho** thêm dòng mới vào lô đã có trên phiếu → chỉ cộng **số đếm**, số người lập giữ nguyên: lệch (+) là phần đếm
    thêm được so với phiếu. Người lập thêm thì cộng cả hai số.
  - Sửa dòng cũ: bấm số / HSD của dòng, hoặc bấm ô của dòng đó ("Đã có dòng") trên bàn số.
- **Máy chủ** (`SXPhieuNhapTP.gop_trung_lo`, chạy mỗi lần lưu / duyệt): dòng trùng (mã, HSD) còn lọt lên (máy chưa tải
  bản mới, tải từ vào hộp, phiếu Tết) gộp thành một dòng ở chỗ dòng đầu — số lập + số lập, số đếm + số đếm, chi tiết ĐVT
  cộng theo đơn vị, lý do lệch nối lại; HSD trống tính theo HSD mặc định của mã. Mã chưa khai hạn dùng mà dòng chưa có
  HSD thì chưa biết lô nào → để nguyên (duyệt vẫn bắt nhập HSD). Bỏ chặn "cùng một lô" lúc duyệt; duyệt ra **một** chứng
  từ kho cho mỗi lô.
- Vào hộp Tết giữ như cũ (trùng HSD vẫn báo trên bàn số).
- Test `test-lohsd.py` (gộp: số, thùng / hộp, lệch, lý do, HSD mặc định, mã khác cùng HSD, chưa biết HSD, cắt 140 ký tự,
  chi tiết hỏng; máy cũ gửi dòng trùng; duyệt một chứng từ mỗi lô), `test-sohsd.mjs` (bàn số nói trước, cộng dòng mới,
  sửa-gộp, thủ kho chỉ cộng số đếm, mã một đơn vị, không bật thì không nói "cộng vào").
- Không đổi DocType: `git pull` → `bench restart`. Build **sx-163**.

## Kiểm kê cửa hàng bằng Stock Reconciliation: phần không lô của mã đã bật lô — DỌN theo số đếm, nhắc lúc lưu phiếu (D217)

- **Hỏi**: chốt kho CH Tuệ Tĩnh bằng phiếu Stock Reconciliation trên Desk (POS đã đóng hết), Mix510 (Bánh đậu xanh Mix
  510g) đếm 31 hộp lúc 11:11 → sổ cái: một phiếu ra hai dòng **−37 / +31**, tồn sau phiếu **−17**. Mã khác: "Fetch Items
  from Warehouse" lấy về **63** mà sổ cái **33**.
- **Vì sao**:
  - Stock Reconciliation với mã có lô làm theo TỪNG LÔ: ERPNext ghi hai dòng sổ — xuất hết số lô đang có (−37), nhập
    lại đúng số đếm (+31). Một phiếu, hai dòng là bình thường.
  - Mã được kiểm kê bật lô (D189 / D191, 12/10) còn phần **KHÔNG LÔ** ở cửa hàng (chứng từ lập trước lúc bật lô ghi sổ /
    huỷ sau đó — D198): Mix510 ở CH Tuệ Tĩnh lô 37, không lô −48 → sổ cái −11. Phiếu Stock Reconciliation chỉ đặt lại các
    lô, không chạm phần không lô (cột lô bắt buộc); "Fetch Items" cũng chỉ lấy số các lô (Batch-Wise Balance History) —
    nên số lấy về (63) khác sổ cái (33 = 63 − 30), và tồn sau phiếu = số đếm + phần không lô (31 − 48 = −17).
- **Sửa** (`sx/api/lo_cu.py`):
  - **DỌN tồn không lô** (thẻ Kiểm kê → Tồn không lô còn lại): kho đã **đếm lại bằng Stock Reconciliation sau lúc bật lô**
    (phiếu đã gửi, gần nhất — `_kiem_ke_lai`) được coi như kho đã kiểm kê: phần không lô **điều chỉnh về 0** (số đếm là
    tồn thật), dòng nói phiếu nào. Trước đây cửa hàng luôn "đổi với lô" — rút hàng vừa đếm ra khỏi lô cho phần không lô:
    tổng vẫn âm, lô về 0 thì POS không bán được. Phiếu trước lúc bật lô / đã huỷ không tính.
  - **Lưu phiếu Stock Reconciliation** (`canh_bao_reco`, hook validate): mã có lô mà kho còn phần không lô → nhắc ngay
    (các lô = số Fetch, không lô, sổ cái) và chỉ DỌN sau khi gửi. Chỉ nhắc, không chặn; lỗi khi tính không làm hỏng việc
    lưu phiếu.
- **Kiểm kê cửa hàng bằng Stock Reconciliation**: (nên) DỌN trước khi đếm — cửa hàng chưa đếm lại thì đổi với lô, tổng
  không đổi, số Fetch khớp sổ cái; đếm, gửi phiếu; còn phần không lô thì DỌN lần nữa (điều chỉnh theo số đếm).
- Test `test-kiemke.py` (đếm lại sau lúc bật lô → điều chỉnh, nói phiếu gần nhất; phiếu trước lúc bật lô / đã huỷ → đổi với
  lô; DỌN nhập bù không lô, lô giữ nguyên; nhắc lúc lưu phiếu, mã không lô không nhắc, lỗi không lọt; hook),
  `test-sohsd.mjs` (dòng DỌN nói phiếu Stock Reconciliation, chữ giải thích).
- **Hook mới**: `git pull` → `bench --site site1.local migrate` → `bench restart`. Build **sx-162**.

## Kiểm kê: chứng từ ghi sổ trước lúc đếm mà vào sổ sau lúc chốt — tồn sau kiểm kê lệch (D216)

- **Hỏi**: chốt kiểm kê TX510 còn 31 hộp, xem sổ kho thì phiếu kiểm kê *cộng 31* mà tồn **vẫn âm**.
- **Vì sao**: chốt ghi phần **chênh** (số đếm − sổ lúc bấm chốt) bằng phiếu nhập / xuất điều chỉnh. Chứng từ ghi sổ
  TRƯỚC lúc đếm mà vào sổ SAU lúc chốt thì số đếm đã tính hàng đó, phần chênh thì không — sổ tính thêm lần nữa. Hay gặp
  nhất: **đóng ca POS sau lúc chốt** — phiếu POS chỉ vào sổ kho lúc đóng ca, hoá đơn gộp ghi sổ lúc phiếu POS cuối của ca
  (ERPNext `POS Invoice Merge Log.merge_pos_invoice_into`), nên hàng bán từ sáng (trước lúc đếm) bị trừ lần hai; hoá đơn /
  phiếu chuyển nhập muộn ghi ngày cũ cũng vậy. Vd sổ lúc chốt 0, đếm 31 → kiểm kê +31; đóng ca trừ 40 → −9.
- **Chặn lúc chốt** (`SXKiemKe._pos_chua_dong`, thành phẩm): còn phiếu POS **chưa đóng ca** (đã gửi, chưa gộp hoá đơn) bán ở
  kho kiểm kê mã trong phiếu, lập TRƯỚC lúc đếm mã đó (dòng đếm sớm nhất; mã chưa đếm — lúc bắt đầu; có thời điểm chốt
  sổ D195 — thời điểm đó: `moc_dem`) → không chốt được, nói mã / số / ca POS: **đóng ca trước rồi chốt**. Phiếu POS lập
  sau lúc đếm thì khớp (số đếm còn hàng đó, sổ chưa trừ) — không chặn.
- **"Chứng từ sau lúc đếm"** (`_giao_dich_sau_dem`) nay xét giờ GHI SỔ: chứng từ vào sổ sau lúc đếm mà ghi sổ trước lúc
  đếm (đóng ca sau lúc đếm — dòng hoá đơn gộp theo giờ phiếu POS gốc, `gio_pos`; hoá đơn nhập muộn) không bắt đếm lại —
  số đếm và sổ lúc chốt đều đã có nó. Dòng của phiếu POS sau lúc đếm vẫn chặn như cũ.
- **Soát phiếu đã chốt** (lệnh bench, `sx/api/sau_kiem_ke.py`): phiếu chốt gần nhất của kho thành phẩm (hoặc `phieu` /
  `kho`), từng mã: sổ lúc chốt → đếm, tồn hiện nay (phần không lô), chứng từ ghi lùi (ghi sổ trước lúc đếm, vào sổ hoặc
  bị huỷ sau lúc chốt; hoá đơn gộp POS theo giờ từng phiếu POS), phần bù, chứng từ thật sau lúc đếm, kho khác đang âm.
  `chay=1` ghi **phiếu bù**: mỗi chứng từ một phiếu nhập / xuất điều chỉnh đúng lô, ngược số, ghi sổ cùng giờ chứng từ đó
  (đứng ngay sau nó), giá nhập = giá lô của dòng chứng từ; gắn số kiểm kê và vào `ds_se` (huỷ chốt thì huỷ theo). Không
  bù, chỉ báo: phần **không lô** của mã đã bật lô (thẻ Kiểm kê → Tồn không lô còn lại → **DỌN**, D198), Stock
  Reconciliation (đặt lại tồn). Chạy lại an toàn: đã bù không bù lần hai; chứng từ đã bù mà sau đó bị huỷ → huỷ phiếu bù.
  Mỗi chứng từ một điểm lưu. Phiếu chưa phải phiếu chốt mới nhất của kho → không soát (phiếu sau đã tính các chứng từ đó).

```bash
cd ~/frappe-bench
bench --site site1.local execute sx.api.sau_kiem_ke.soat                               # xem trước, mọi mã
bench --site site1.local execute sx.api.sau_kiem_ke.soat --kwargs "{'ma': 'TX510'}"    # một mã
bench --site site1.local execute sx.api.sau_kiem_ke.soat --kwargs "{'chay': 1}"        # ghi phiếu bù
# chứng từ mà hàng THẬT ra / vào kho sau lúc đếm (chỉ ghi nhầm ngày cũ) → không bù: thêm 'bo': ['ACC-SINV-…']
```

- Test `test-kiemke.py` (chặn ca POS: trước / sau lúc đếm, trả hàng, đã gộp, kho khác, phiếu huỷ; chứng từ ghi lùi lúc
  chốt; mốc đếm; phân tích theo giờ phiếu POS, phiếu huỷ, phiếu của chính kiểm kê, Stock Reconciliation, không lô / bỏ /
  đã bù; xem trước, báo cáo, lọc mã, ghi phiếu bù đúng lô / giờ / giá, chạy lại, phiếu bù thừa, điểm lưu khi lỗi),
  `test-tonlo-sql.py` (câu truy vấn chứng từ đổi sổ sau lúc chốt chạy thật trên SQLite).
- Không đổi DocType, không đổi giao diện: `git pull` → `bench restart` (lệnh bench chạy được ngay sau `git pull`).

## Nhập kho: danh sách "Vừa vào hộp — chưa nhập kho" gập sẵn (D215)

- Danh sách mã đã chấm vào hộp mà chưa nhập kho (màn Nhập kho) **gập sẵn** như khối phiếu đã duyệt (D214): dòng gập
  *Vừa vào hộp — chưa nhập kho (N mã)* + nhắc — chưa có phiếu nháp: *bấm mở, chọn mã để lập phiếu*; đang có phiếu nháp:
  *đã ghi vào phiếu k/N mã* (đủ thì chữ xanh). Bấm mới xổ; bên trong y như cũ (bấm mã để ghi số, ⇩ TẢI TẤT CẢ VÀO
  PHIẾU, số còn lại, HSD).
- Đang ghi phiếu nháp (thêm mã, sửa / xoá dòng — khung chờ nhận vẽ lại mỗi lần) thì **giữ nguyên** mở / gập như người
  dùng để. Vừa lập phiếu bằng cách bấm một mã trong danh sách (cả màn vẽ lại thành phiếu nháp) thì danh sách **mở sẵn
  một lần** để ghi tiếp mã khác. Mở lại màn thì gập. Không có mã nào chờ: vẫn một dòng chữ như cũ.
- Test `test-gapno.mjs` (Chromium: gập mặc định, lập phiếu từ mã → mở sẵn một lần, thêm mã vẫn mở + nhắc đổi, người
  dùng gập rồi xoá dòng vẫn gập, mở lại màn thì gập, không có mã chờ), `test-sohsd.mjs` (các ca nhập kho cũ giữ
  nguyên).
- Không đổi DocType: `git pull` → `bench restart`. Build **sx-161**.

## Nhập kho: danh sách phiếu đã duyệt gập sẵn, chia trang (D214)

- **Trước**: thẻ Nhập kho chỉ hiện **5 phiếu đã duyệt mới nhất**, luôn xổ sẵn; phiếu cũ hơn không xem được ở portal.
- **Giờ**: khối **Phiếu đã duyệt — N phiếu** GẬP sẵn (cùng kiểu thẻ sổ nợ D208) — dòng gập nói tổng số phiếu và phiếu
  mới nhất; bấm mới xổ. **10 phiếu / trang**, mới nhất trước; nút **‹ Mới hơn · Trang x/y · Cũ hơn ›** (đầu / cuối thì
  khoá nút đó; ít hơn một trang thì không có nút). Sang trang vẫn giữ khối mở. Bấm một phiếu ở trang nào cũng mở chi
  tiết để xem / huỷ như cũ (D104). Mở lại màn thì gập, về trang 1.
- Máy chủ: `sx.api.khotp.ds_phieu_nhap(trang, moi_trang)` — chỉ phiếu đã duyệt, `creation desc`; trang ngoài khoảng
  (vừa huỷ bớt phiếu) kéo về trang gần nhất; cỡ trang tối đa 50. `phieu_gan_day` giữ lại cho máy còn bản cũ.
- Test `test-huyphieu.py` (chia trang: lọc đúng, thứ tự, trang cuối, kéo trang, chặn cỡ, quyền), `test-gapno.mjs`
  (Chromium: gập mặc định, sang trang giữ mở + hỏi đúng trang, nút khoá đúng, bấm phiếu mở chi tiết, ít hơn một trang
  / chưa có phiếu), `test-sohsd.mjs`.
- Không đổi DocType: `git pull` → `bench restart`. Build **sx-160**.

## Ghi hộp: "Copy sản lượng gửi nhóm" bỏ ★ Công khoán chung (D213)

- Tin *Copy sản lượng gửi nhóm* ở màn Ghi hộp **không còn dòng ★ Công khoán chung** (như dòng ★ Công nhật): tin là để
  từng công nhân khoán đối chiếu số của mình; dòng chung không phải một người. **Tổng** trong tin chỉ cộng phần của
  người. Chỉ còn dòng chung / công nhật (chưa ghi cho công nhân nào) thì báo *Chưa có dòng công khoán của công nhân nào
  để copy*, không chép tin rỗng.
- Danh sách và tổng ở màn Ghi hộp, báo cáo, phiếu lương: không đổi.
- **D212 đã gỡ**: D212 hiểu nhầm yêu cầu thành "thêm dòng chung vào tin copy" (và cho QC thấy dòng chung người khác ghi,
  chỉ xem) — làm ngược ý. D213 gỡ toàn bộ D212 (máy chủ không trả `chung_khac` nữa, màn Ghi hộp như trước D212).
- Test `test-khoanchung.mjs` (văn bản gửi nhóm không có dòng chung, tổng 120 thay 150; bấm Copy thật trong Chromium;
  chỉ còn dòng chung thì báo, không chép).
- Không đổi DocType: `git pull` → `bench restart`. Build **sx-159**.

## Kiểm kê bán thành phẩm: bỏ cảnh báo "N ngày chưa chốt" sai — báo theo trạng thái đồng bộ (D211)

- **Lỗi** (tìm ra khi rà code các màn để tìm chỗ chậm): thẻ Kiểm kê, kho **bán thành phẩm**, lúc nào cũng báo *N ngày
  sản xuất chưa chốt Ghi sổ / Vào hộp … Chốt … trước rồi cân* — kể cả khi mọi ngày đã khớp kho.
- **Nguyên nhân**: cảnh báo đọc cờ `chot_ghiso` / `chot_vaohop` của phiếu ngày. Từ D123 không còn bước chốt (số liệu
  tự đồng bộ vào kho sau mỗi lần lưu) nên không ai đặt hai cờ đó nữa → ngày nào cũng bị coi là "chưa chốt", và câu
  nhắc bảo đi làm một bước không còn tồn tại.
- **Sửa** (`sx/api/kiemke.py` `_canh_bao`): báo theo **trạng thái đồng bộ thật** (`can_dong_bo_gs/vh`,
  `loi_dong_bo_gs/vh` — như nhãn trên thanh ngày): *N ngày Ghi sổ / Vào hộp chưa đồng bộ vào kho (dd/mm…)* + cách xử
  lý — đang chờ thì đợi vài phút; có LỖI thì xem lịch **Đồng bộ kho & lương** (màn Quản lý), sửa rồi THỬ LẠI. Ngày
  sau hôm nay, phiếu ngày đã huỷ: không nhắc. Cùng hàm dùng cho XEM TRƯỚC khi chốt kiểm kê.
- Test `test-kiemke.py` (ngày đã đồng bộ không bị báo; chờ / lỗi đồng bộ báo đúng chỗ xử lý; không câu nào còn bảo
  "chốt"), `test-sohsd.mjs`.
- Không đổi DocType: `git pull` → `bench restart`.

## Đo tốc độ tải: thêm `?do=1` vào địa chỉ (D210)

- Thấy chậm thì mở màn đó với `?do=1`, ví dụ `…/sx?do=1#/nhapkho`. Vẽ xong màn thì hiện **bảng đo** ở chân màn →
  bấm **CHÉP** rồi dán gửi. Chuyển sang màn khác thì bảng cập nhật cho màn đó. Không có `?do=1` thì không đo gì.
- Bảng có:
  - **Trang HTML** (lần mở trang đầu): nhận xong sau bao lâu; máy chủ xử lý bao lâu, trong đó SQL bao nhiêu câu, bao
    lâu.
  - **Màn vẽ đủ** sau bao lâu.
  - **JS/CSS**: số tệp — tải mới / hỏi lại máy chủ (304) / lấy từ bộ nhớ đệm của máy; tệp chậm nhất.
  - **API**: từng lời gọi, chậm nhất trước — tổng · máy chủ · SQL (số câu, thời gian) · cỡ.
  - **Thẻ**: vẽ xong lúc nào, nạp mã bao lâu; thẻ lỗi ghi LỖI.
- Đọc bảng: *tổng* ≫ *máy chủ* → đường truyền; *máy chủ* ≫ *SQL* → xử lý Python; SQL **nhiều câu** → truy vấn lặp
  từng dòng; SQL **ít câu mà lâu** → câu nặng / thiếu chỉ mục; JS/CSS lần nào cũng "tải mới" → bộ nhớ đệm không ăn.
- Máy chủ: hook `before_request` / `after_request` (`sx/do_toc.py`) — CHỈ khi trình duyệt xin đo (header `X-Sx-Do`
  từ portal, hoặc `?do=1` trên trang): đo thời gian, đếm SQL (bọc `execute_query` của đúng yêu cầu đó, gỡ ra ngay
  sau), ghi header `Server-Timing`. Yêu cầu bình thường không đo, không thêm gì. Hook không bao giờ ném lỗi.
- Test `test-dotoc.py` (không xin thì không đo; đếm cả câu SQL lỗi; gỡ bộ đếm; không có request / db / response vẫn
  không lỗi), `test-dotoc.mjs` (Chromium: không `?do=1` thì không gửi header, không bảng; có thì đủ dòng, đúng số,
  CHÉP được, chuyển màn không lẫn số màn trước, tự chờ thẻ còn đang vẽ).
- Đổi hooks: `git pull` → `bench --site site1.local migrate` (xoá cache hooks) → `bench restart`. Build **sx-157**.

## Thẻ Kiểm kê kho gập sẵn — bấm mới xổ (D209)

- Thẻ **Kiểm kê kho** (màn Nhập kho, Quản lý) gập thành một dòng như các thẻ sổ nợ (D208): tên thẻ theo kho đang
  chọn (thành phẩm / bán thành phẩm / kho xưởng) + dòng nhắc —
  - đang có phiếu đếm dở: **xanh** *Đang đếm dở phiếu KK-… — Đã đếm X/Y mã* (bán thành phẩm: *Đã cân X/Y lô*), kèm
    *⚠ N lưu ý trước khi chốt* (đỏ) nếu có;
  - không có phiếu: thành phẩm *N mã còn hàng chưa ghi HSD* (đỏ) hoặc *N mã đang có hàng — lô nào cũng đã có HSD*;
    bán thành phẩm *N mã · M lô trên sổ*; rồi *chốt gần nhất dd/mm/yy* (bỏ qua phiếu đã huỷ chốt).
- Bấm dòng đó mới xổ ra chọn kho, BẮT ĐẦU KIỂM KÊ, danh sách mã, biên bản đã chốt, nút dọn tồn âm / tồn không lô. Đang
  đếm thì mọi lần vẽ lại (lưu một dòng, Không còn, Đếm lại, đổi kho, gõ tìm, đổi thời điểm chốt sổ) **vẫn mở**, con
  trỏ vẫn ở ô tìm. Mở lại màn thì gập — dòng nhắc vẫn nói đang đếm dở để biết mà mở.
- Thẻ vẽ cả khối bằng chuỗi HTML nên dùng bản chuỗi của khung gập: `khungNoHtml` trong `components/gapno.js`.
- Test: `test-gapno.mjs` thêm ca Kiểm kê (Chromium: gập mặc định, BẮT ĐẦU / gõ tìm vẫn mở, mở lại màn thì gập, dòng
  nhắc theo từng trạng thái); `test-sohsd.mjs` (DOM giả) kiểm dòng gập trước / sau BẮT ĐẦU — các ca cũ giữ nguyên.
- Không đổi DocType: `git pull` → `bench restart`. Build **sx-156**.

## Thẻ sổ nợ và Lô cũ chưa có HSD gập sẵn — bấm mới xổ danh sách (D208)

- **Trước**: thẻ Sổ nợ BOM, Sổ nợ đơn giá, Nợ vào hộp và Lô cũ chưa có HSD (màn Quản lý, Ghi hộp, Nhập kho) xổ hết
  danh sách — mỗi mã một khối, mỗi lần nhập một dòng, 56 lô cũ mỗi lô một ô ngày — đẩy cả màn xuống.
- **Giờ**: mỗi thẻ gập thành **một dòng**: tiêu đề như cũ (số mã / số lô) + dòng nhắc việc gấp nhất —
  **xanh** = làm được ngay (mã đã có BOM → hạch toán bù; mã đã có giá → áp giá; lô đã điền sẵn HSD gợi ý → soát rồi
  GHI), **đỏ** = nợ quá hạn (BOM / đơn giá quá 7 ngày, vào hộp quá 3 ngày), lô giá vốn 0, lô mã chưa khai hạn dùng;
  rồi *cũ nhất N ngày*. Bấm dòng đó (hoặc Enter) mới xổ danh sách, bấm lần nữa gập lại.
- Đang làm trong thẻ (Bỏ qua, Hạch toán bù, Áp giá, GHI HSD, + Lô đã hết hàng) thì thẻ vẽ lại **vẫn mở**. Ghi cho công
  khoán vẽ lại cả màn Ghi hộp — thẻ Nợ vào hộp mở sẵn ngay sau đó để ghi tiếp mã khác. Mở lại màn / tải lại trang
  thì gập như mặc định. Hết nợ thì thẻ vẫn tự ẩn như cũ.
- Khung gập dùng chung `components/gapno.js` (`<details>` gốc như hộp nhắc QC D186 — bàn phím, trình đọc màn hình
  hiểu sẵn); thêm vào import map của `sx.html`.
- Test `test-gapno.mjs` (Chromium + CSS thật: gập mặc định, cao một dòng, nhắc đúng chữ đúng màu, bấm / Enter mở, mũi
  xoay, vẽ lại sau thao tác vẫn mở, mở sẵn đúng một lần sau Ghi cho công khoán, hết nợ tự ẩn, điện thoại 360px không
  tràn ngang); `test-khoanchung.mjs` mở thẻ trước khi bấm nút trong danh sách.
- Không đổi DocType: `git pull` → `bench restart`. Build **sx-155**.

## Lệnh dọn âm trong lịch sử lô — lô còn hàng mà POS vẫn báo "has negative stock" (D207)

- **Lỗi** (14/10/2026, POS CH Tuệ Tĩnh): *The Batch TH170-TONCU of the item TH170 has negative stock in the warehouse
  … as of 12-10-2026 14:36:08. Please add a stock quantity of 3.0 …* — lô hiện còn 63.
- **Nguyên nhân — cách ERPNext 16 kiểm lô**: mỗi lần xuất một lô, ERPNext cộng dồn **mọi** dòng của lô ở kho đó từ
  đầu tới nay theo (giờ ghi sổ, giờ tạo); một điểm âm trong **quá khứ** là chặn, dù hôm nay lô còn hàng. Điểm âm như
  thế do chứng từ **ghi lùi giờ** (ngày kiểm kê bật lô: hoá đơn bán ghi lúc 14:36 còn lô tồn cũ vào sổ muộn hơn) hoặc
  huỷ phiếu nhập cũ (ERPNext không kiểm khi huỷ phiếu nhập). Chữa nhanh: Stock Settings → tick *Allow Negative Stock
  for Batch* — ERPNext bỏ qua điểm âm cũ (giờ ghi phiếu vẫn kiểm lô đủ hàng như thường).
- **Lệnh dọn** (`sx/api/lo_am.py`, chạy bằng bench, không gọi từ web): mỗi (mã, kho, lô) có điểm âm, âm sâu nhất −N
  → **phiếu nhập N** vào lô ghi 1 giây trước điểm âm đầu + **phiếu xuất N** ghi đúng lúc lô hết âm lần cuối. Giữa hai
  phiếu lô có thêm N → hết điểm âm; sau đó y như cũ → **tồn hiện tại không đổi**. Giá nhập = giá vốn hiện tại của mã
  ở kho, phiếu xuất ERPNext tự tính → chênh giá trị gần như 0. Diễn giải của từng phiếu ghi rõ lô, điểm âm, chứng từ
  gây âm, lần chạy. Lệnh **in báo cáo tiếng Việt** (không in JSON — bench in giá trị trả về thành `\uXXXX` khó đọc):
  từng lô — điểm âm, chứng từ gây âm, tồn tới hôm nay, cặp phiếu sẽ ghi / đã ghi (✓) / lỗi (✗); lô không dọn kèm lý
  do; dòng **Bước tiếp**.
  ```
  bench --site site1.local execute sx.api.lo_am.don                          # xem trước, không ghi gì
  bench --site site1.local execute sx.api.lo_am.don --kwargs "{'chay': 1}"   # làm thật
  # chỉ một mã / kho / lô: thêm 'item': 'TH170', 'kho': '<tên kho>', 'lo': 'TH170-TONCU' vào kwargs
  ```
- **Không dọn, chỉ báo** (*Không dọn — phải xử lý tay*): lô **đang âm tới hiện tại** (thiếu hàng thật — kiểm kê lại
  / nhập bù tay; kể cả lô chỉ hết âm nhờ phiếu ghi ngày tương lai); lô có phiếu **Stock Reconciliation ghi sau điểm
  âm** (ERPNext không cho ghi lùi trước phiếu đó — huỷ phiếu đó trước). Lô hết hạn vẫn dọn được (tạm bỏ HSD lúc ghi
  như D190). Mỗi lô một điểm lưu: lô nào ERPNext từ chối (khoá sổ kho, khoá kỳ kế toán…) thì cuộn lại riêng lô đó,
  in câu lỗi, lô khác vẫn dọn. Chạy lại an toàn.
- **Bước tiếp** cuối báo cáo: hết âm (chạy không lọc) → **bỏ tick lại** *Allow Negative Stock for Batch*; còn lô chưa
  dọn được → giữ tick tới khi xử lý xong, không thì các lô đó không bán được. Gọi từ code: `sx.api.lo_am.xu_ly` (cùng
  tham số, trả dict).
- Test `test-loam.py`: SQLite thật cho hai nguồn ERPNext cộng khi kiểm lô (gói lô + sổ kho cũ có batch_no), phiếu
  kho giả chặn y như ERPNext (lô hết hạn, kiểm kê ghi sau, lô không đủ lúc ghi, điểm âm lịch sử); ca TH170-TONCU thật,
  hai điểm âm (sâu trước / sâu sau), giờ lẻ giây, dòng đã huỷ / Pick List, cùng giờ ghi sổ, hết âm ở tương lai, lỗi
  một lô; báo cáo in (xem trước / làm thật / đã sạch); chạy lại không sinh thêm phiếu; cuối cùng bán thử được mà không
  cần tick.
- Không đổi DocType: `git pull` → `bench restart` → chạy lệnh trên.

## Ghi hộp: xoá bản ghi báo "Cannot delete or cancel … is linked with SX No Don Gia" (D206)

- **Lỗi**: màn Ghi hộp xoá bản ghi → *Cannot delete or cancel because SX Bang Vao Hop VH-2026-00004 is linked with SX
  No Don Gia NG-2026-0009*.
- **Nguyên nhân**: xoá dòng cuối của ngày là xoá luôn bảng vào hộp nháp (D106). Từ D202, mã chưa khai giá được ghi
  đúng vào **sổ nợ đơn giá**, và dòng nợ trỏ vào bảng (ô `bang_vao_hop`) → Frappe không cho xoá bảng còn bị trỏ tới.
  Trước D202 sổ nợ không ghi được (lỗi D202) nên chưa ai gặp.
- **Sửa**: bảng vào hộp sắp bị xoá (`on_trash` của controller — Frappe chạy trước khi kiểm tra liên kết; đủ mọi
  đường xoá: màn Ghi hộp, Vào hộp Tết, Desk) → `sx.api.nogia.go_lien_ket_no_gia`: nợ **đang chờ giá → Đã huỷ** (không
  còn dòng nào để trả); mọi nợ trỏ vào bảng **bỏ liên kết**, nợ đã áp giá / bỏ qua giữ nguyên trạng thái làm dấu vết
  (ngày, mã, số hộp vẫn còn). Xoá phiếu ngày cũng vậy (nợ trỏ vào ô `ngay_sx`).
- Test `test-novaohop.py` (QC xoá dòng cuối khi bảng có nợ đơn giá — mô phỏng đúng thứ tự xoá của Frappe: on_trash rồi
  kiểm tra liên kết), `test-nogia.py`, `test-dongbo.py`.
- Không đổi DocType: `git pull` → `bench restart`.

## POS: thêm mã có lô vào giỏ bị lỗi 'NoneType' object has no attribute 'get' — vá ERPNext tại chỗ (D205)

- **Lỗi** (14/10/2026, CH Tuệ Tĩnh, mã TH170): vào POS bán hàng →
  `erpnext/stock/get_item_details.py update_stock: doc.get("selling_price_list")` →
  *AttributeError: 'NoneType' object has no attribute 'get'*.
- **Nguyên nhân — lỗi của ERPNext** (16.15.1; bản 16.50 vẫn còn): Stock Settings bật *Auto Create Serial and Batch
  Bundle For Outward* thì với phiếu POS, mã **có lô**, ERPNext tự chọn lô; trong vòng chọn lô nó đọc bảng giá từ
  *phiếu* mà không xét có phiếu hay không. Lệnh `get_item_details` gọi từ màn POS chỉ kèm `ctx` (không kèm phiếu) →
  sập. Mã chưa bật lô không đi vào đoạn này nên trước kiểm kê 12/10 không ai gặp; từ khi kiểm kê bật lô cho thành
  phẩm (D189) thì mã nào có lô cũng dính.
- **Vá** (`sx/va_erpnext.py`, không sửa code ERPNext): hook `before_request` / `before_job` bọc `update_stock` một
  lần mỗi tiến trình — không kèm phiếu thì đưa vào **phiếu tạm rỗng mang bảng giá đang bán** (đúng như có phiếu mà
  phiếu chưa có dòng). ERPNext chọn lô như thường (theo cách chọn ở Stock Settings), tra giá theo lô theo bảng giá
  đó. Có phiếu thật thì không đụng. Hook không bao giờ ném lỗi ra (hỏng thì ghi Error Log) — nó chạy trước mọi yêu cầu.
- Test `test-vaerpnext.py` chạy **nguyên văn** mã `update_stock` của ERPNext 16.15.1: trước vá tái hiện đúng lỗi;
  sau vá tự chọn lô, giá theo lô theo đúng bảng giá, có phiếu thật thì để nguyên; nhánh số serial cũng hết sập; vá
  một lần, không bọc chồng; vá hỏng không làm hỏng yêu cầu.
- Chưa cập nhật kịp mà cần bán ngay: Stock Settings → bỏ tick *Auto Create Serial and Batch Bundle For Outward* → POS
  hết lỗi nhưng thu ngân phải **tự chọn lô** cho từng mã có lô. Cập nhật xong thì tick lại.
- Cập nhật: `git pull` → `bench --site site1.local migrate` (xoá cache hooks) → `bench restart`.

## Nhãn "⚠ lỗi đồng bộ" trên thanh ngày bấm được — xem lỗi, cách xử lý, THỬ LẠI tại chỗ (D204)

- **Trước**: nhãn chỉ nói *⚠ lỗi đồng bộ — xem lịch ở Quản lý* — người đang ở chính màn Quản lý không biết lịch ở đâu
  (thẻ "Đồng bộ kho & lương" nằm dưới các sổ nợ), bấm vào nhãn thì chỉ mở bảng chọn ngày.
- **Giờ**: nhãn ghi *⚠ lỗi đồng bộ — bấm xem*; bấm → hộp **Lỗi đồng bộ** của ngày đang xem:
  - từng phần lỗi (**Báo mẻ → kho**, **Vào hộp → phiếu lương**) với câu lỗi nguyên văn;
  - **Cách xử lý** theo loại lỗi: thiếu giá vốn → KHAI GIÁ VỐN; phiếu lương đã duyệt → huỷ duyệt rồi thử lại; mã bán
    thành phẩm chưa có BOM → tạo BOM; kho không đủ hàng / tồn âm → kiểm tra phiếu nhập mua, chuyển kho, số báo mẻ;
    lỗi lô; lỗi *not subscriptable* → cập nhật bản D202; lỗi khác → sửa số liệu hoặc thử lại, còn lỗi thì chụp gửi;
  - **quản lý**: nút **KHAI GIÁ VỐN** (khi lỗi giá vốn) và **THỬ LẠI** (như ở lịch). Còn lỗi thì hộp vẽ lại câu lỗi
    mới; hết lỗi thì đóng hộp, thanh ngày hết đỏ. Người khác: thấy lỗi + cách xử lý, không có nút (báo quản lý, hoặc
    sửa rồi lưu lại số liệu là tự chạy lại).
- Nhãn lỗi nổi **trên** ô chọn ngày trong suốt (CSS `sx-day-tag-nut`); bấm chỗ khác trong khối ngày vẫn mở bảng chọn
  ngày như cũ.
- Hộp lỗi (`components/dongbo.js`) dùng chung hộp KHAI GIÁ VỐN của thẻ lịch → `cards/lichchot.js` thêm vào import map
  của `sx.html` (import tĩnh phải có trong map, không thì máy dùng bản cũ trong cache).
- Test `test-loidongbo.mjs` (cách xử lý theo từng loại câu lỗi; Chromium thật với CSS thật của thanh ngày: bấm trúng
  nhãn chứ không trúng ô date; hộp lỗi: nút theo quyền, THỬ LẠI gọi đúng phiếu ngày, vẽ lại khi còn lỗi, đóng khi hết).
- Không đổi DocType: `git pull` → `bench restart`. Build **sx-154**.

## Sổ nợ vào hộp: nút "Ghi cho công khoán" — dòng ★ Công khoán chung (D203)

- **Yêu cầu**: ở phần Nợ vào hộp (màn Ghi hộp) có nút ghi luôn số nợ cho công khoán, khi không rõ công nhân nào đóng
  số hộp đó. Chọn cách **dòng chung, không gắn tên**: tính sản lượng và tiền khoán theo đơn giá, không vào phiếu lương
  của ai — tổ tự chia; báo cáo hiện một dòng "Công khoán chung" riêng; ghi xong nợ tự trừ.
- **Thẻ Sổ nợ vào hộp**: mỗi mã có nút **★ Ghi N hộp cho công khoán** (QC vào hộp, quản lý). N = số nợ còn lại của mã,
  làm tròn lên hộp nguyên. Bấm → hộp xác nhận nói rõ ghi vào **ngày đang xem** trên thanh ngày; mã có nhiều mức giá
  (cách làm) thì chọn cách làm (hiện đơn giá và thành tiền), chỉ một mức thì tự chọn; mã chưa khai giá vẫn ghi được
  (tạm 0 đồng, vào Sổ nợ đơn giá như dòng khoán thường) → **GHI** → bảng vào hộp ngày đó có thêm một dòng
  **★ Công khoán chung**, nợ của mã về 0, cả màn vẽ lại.
- **Server** `sx.api.khotp.ghi_no_khoan_chung(ngay_sx, item, so_hop, cach_lam)`: đối soát nợ trước rồi mới đọc số;
  số trên màn khác số nợ hiện tại (vừa có người chấm bù / kho vừa nhận thêm) → dừng, bảo mở lại thẻ — không ghi một con
  số người bấm chưa thấy. Chặn ngày chưa tới, ngày quá xa khoản nợ (ngoài khoảng đối soát 30 ngày). Ghi xong mà nợ
  không về 0 → báo lỗi, rút lại cả lần ghi (không để bấm lần hai trả khoán hai lần cho cùng số hộp). Mất mạng: báo
  phải có mạng, KHÔNG xếp hàng gửi sau (gửi muộn là có thể trả khoán cho số vừa có người chấm bù).
- **Dòng chung** (`SX Bang Vao Hop Item.khoan_chung`, mã giả `KHOAN_CHUNG` ở màn hình như `CONG_NHAT` của D101): không
  gắn người; tính tiền khoán theo bảng đơn giá; **không ghi phiếu lương** (D69/D123 bỏ qua dòng này); không chấm ăn ca.
  Màn Ghi hộp: xếp sau các công nhân, trước công nhật; ghi "tính khoán, tổ tự chia"; sửa số / xoá được, không có nút +;
  không tính vào "Đã nhập N người"; dòng Tổng tách "công khoán chung N · công nhật M"; tin "Copy sản lượng gửi nhóm"
  KHÔNG có dòng ★ Công khoán chung (D213). Ghi nhầm: xoá dòng đó ở màn Ghi hộp → nợ hiện lại.
- **Báo cáo**: Quản lý → Năng suất vào hộp có dòng **★ Công khoán chung — tổ tự chia** (số hộp + tiền) cuối bảng;
  Lịch → chi tiết ngày: dòng riêng trong khối "Theo người", chip "công khoán chung N hộp" (không tính là một người);
  Truy xuất: tên "Công khoán chung".
- **Sửa kèm (đối soát nợ vào hộp)**: phần nợ đã **Bỏ qua** (hàng trả về nhập lại…) nay được trừ khỏi "kho đã nhận" khi
  đối soát. Trước đây phần đó nằm mãi trong phần thiếu: chấm bù đủ số nợ còn mở mà nợ không giảm.
- Test: `test-novaohop.py` (dòng chung trong bảng, phiếu lương, sổ nợ đơn giá, mã giả ở API lưu bảng, ghi từ sổ nợ —
  số lệch, ngày, quyền, cách làm, nợ không về 0, đối soát trước, Bỏ qua trong / ngoài khoảng), `test-lich.py`,
  `test-truyxuat.py`, `test-khoanchung.mjs` (Chromium thật: hai thẻ, bấm nút, đọc lời gọi API).
- Có trường mới (DocType): `git pull` → `bench --site site1.local migrate` → `bench restart`. Build **sx-153**.

## Sửa lỗi ghi phiếu lương ở Ghi hộp: 'SXBangVaoHopItem' object is not subscriptable (D202)

- **Lỗi**: màn Ghi hộp báo *⚠ Lỗi ghi phiếu lương: 'SXBangVaoHopItem' object is not subscriptable*. Ngày nào bảng vào hộp
  có **mã chưa khai đơn giá** (hoặc cách làm chưa có giá) là dính.
- **Nguyên nhân**: hàm gom mã thiếu đơn giá để ghi sổ nợ đơn giá (`sx/api/nogia.py` `gom_thieu_gia`, từ D99) đọc dòng
  bảng vào hộp bằng `r["san_pham"]` — dòng bảng con của Frappe không đọc kiểu đó được (chỉ `r.get(...)` / `r.san_pham`).
  Lỗi giữa chừng nên cả lần đồng bộ phiếu lương của ngày bị rút lại (D123: ghi lương + nợ giá chung một điểm lưu):
  **phiếu lương khoán ngày đó không được ghi / cập nhật**, sổ nợ đơn giá cũng không. Số chấm trên bảng vào hộp vẫn còn
  nguyên, không mất gì. Test cũ dùng dòng giả kiểu dict (đọc `r["…"]` được) nên không bắt được.
- **Sửa**: đọc dòng bằng `r.get(...)`. Đã rà mọi chỗ khác đọc dòng bảng con bằng `r["…"]` — không còn chỗ nào.
- **Bản vá** `d202_dong_bo_lai_vao_hop` (chạy lúc migrate): ngày đang mang đúng câu lỗi này được **ghi lại phiếu lương
  ngay** (bằng mã đã sửa) — không phải bấm Thử lại từng ngày. Ngày lỗi khác không đụng. Còn ngày nào báo lỗi khác thì
  vẫn như cũ: thẻ **Lịch** (Quản lý) → bấm ngày → **THỬ LẠI**.
- Test: `test-nogia.py` và `test-dongbo.py` dùng dòng giả **giống dòng bảng con của Frappe** (không đọc `r["…"]` được);
  `test-dongbo.py` chạy hàm gom nợ giá **thật** thay hàm giả; bản vá: ghi lại lương + nợ giá ngày dính lỗi, không đụng
  ngày lỗi khác.
- Không đổi giao diện. Cập nhật: `git pull` → `bench --site site1.local migrate` → `bench restart`.

## Lập lại hoá đơn bán từ các phiếu POS đã huỷ — ca cũ không sửa đổi được nữa (D201)

- **Tình huống**: ca POS ngày 12/10 không đóng được, thu ngân đã huỷ hết phiếu POS ngày 12 để làm lại. Sửa đổi (Amend)
  phiếu POS thì ERPNext báo *POS Opening Entry … is outdated* ("ca đã hết hiệu lực"): ERPNext v16 chỉ cho lập / sửa
  phiếu POS khi ca đang mở là ca mở trong ngày. Lập phiếu mới trên màn POS thì thành ngày 13.
- **Lệnh** `sx.api.pos_huy.lap_lai` (chạy bằng bench, không có nút trên web): gộp các phiếu POS **đã huỷ** của một ngày
  thành hoá đơn bán (Sales Invoice) đúng như đóng ca sẽ làm — dùng chính mã gộp của ERPNext: mỗi (POS Profile, khách) một
  hoá đơn gộp, ghi sổ lúc phiếu POS cuối, trừ kho, thu tiền theo từng hình thức thanh toán, thuế như phiếu POS. Dòng giữ
  số phiếu POS gốc → phiếu lập trước lúc kiểm kê bật lô ghi không lô (D198), phiếu sau lúc bật lô theo lô (D200).
  - chỉ lấy phiếu huỷ **từ đầu ngày hôm nay** (phiếu huỷ trước đó là huỷ thật — không lập lại; đổi bằng `huy_tu`);
  - phiếu đã có hoá đơn lập lại (đã gửi) thì bỏ qua — chạy lại an toàn; phiếu trả hàng: liệt kê, không làm;
  - mỗi hoá đơn một điểm lưu: hoá đơn lỗi thì bỏ hoá đơn đó, báo lỗi, các hoá đơn khác vẫn lập.

```bash
cd ~/frappe-bench
bench --site site1.local execute sx.api.pos_huy.lap_lai --kwargs "{'ngay': '2026-10-12'}"             # xem trước
bench --site site1.local execute sx.api.pos_huy.lap_lai --kwargs "{'ngay': '2026-10-12', 'chay': 1}"   # làm thật
# chỉ một cửa hàng: thêm 'pos_profile': '<tên POS Profile>'
```

- **Ca POS ngày 12** vẫn phải đóng trên Desk (không còn phiếu nào): POS Opening Entry ngày 12 → tạo POS Closing Entry →
  nhập tiền đếm được → Gửi. Đóng xong mới mở ca mới cho hôm nay được.
- Sau đó: thẻ **Kiểm kê kho → Tồn không lô còn lại của mã đã bật lô → DỌN** (quản lý), in cho kế toán.
- Test `test-kiemke.py` (xem trước: nhóm theo POS Profile + khách, bỏ qua phiếu huỷ trước hôm nay / trả hàng; làm thật:
  hoá đơn gộp đã gửi, giờ phiếu cuối, dòng giữ số phiếu POS, tiền theo hình thức thanh toán, ghi không lô cho phiếu trước
  lúc bật lô; nhóm lỗi quay về điểm lưu; chạy lại không lập trùng; hoá đơn nháp không tính).
- Không đổi giao diện, không cần migrate: `git pull` → `bench restart`.

## Đóng ca POS vắt qua lúc kiểm kê bật lô: lô không đủ thì nhập bù lô tồn cũ (D200)

- **Lỗi**: đóng ca POS ngày 12/10 báo *Hoá đơn gộp từ POS — chưa gán được lô … Dòng 1: Bánh đậu xanh thượng hạng Hộp tre
  675g (phiếu POS ACC-PSINV-2026-01737, kho CH Bạch Đằng - HGC) — không lô nào ở kho đủ 8*.
- **Nguyên nhân**: ca có cả phiếu POS lập trước lúc bật lô (không lô) lẫn phiếu sau lúc bật lô (máy POS bắt chọn lô) nên
  mã không tắt lô được (D198) — phải ghi theo lô. Lúc bật lô, tồn KHÔNG lô của cửa hàng vào lô tồn cũ đúng theo SỔ — sổ
  chưa trừ các phiếu POS trong ca (chưa đóng ca), và cửa hàng có thể đã bán âm từ trước. Cửa hàng thực bán nhiều hơn sổ
  thì lô thiếu; lô thì ERPNext không cho âm (bật *Allow Negative Stock* cũng không được).
- **Sửa** (`sx/api/lo_cu.py`): hoá đơn gộp từ POS **vắt qua lúc bật lô** (có phiếu POS lập trước lúc bật lô):
  - dòng không lô: lấy lô đủ số (lô tồn cũ trước, rồi HSD sớm nhất); không lô nào đủ → **nhập bù phần thiếu vào lô tồn
    cũ** của cửa hàng; lô của các dòng đã chọn lô trên POS bị lấy quá tồn → nhập bù phần thiếu vào đúng lô đó;
  - phiếu POS lập trước lúc bật lô bán ở **chính kho đã kiểm kê**: số đếm đã trừ phần đó → nhập bù đủ số vào lô tồn cũ
    rồi bán ra (không trừ hai lần — trước đây chặn);
  - phiếu nhập bù: Material Receipt ghi sổ **1 giây trước giờ hoá đơn gộp**, theo giá vốn, ghi chú như phiếu dọn tồn không
    lô (có số hoá đơn) → hiện ở thẻ **Kiểm kê kho → Tồn không lô còn lại của mã đã bật lô → Đã dọn**, in cho kế toán.
    Huỷ lần đóng ca (huỷ hoá đơn gộp) thì phiếu nhập bù huỷ theo.
  - hoá đơn gộp chỉ có phiếu POS lập **sau** lúc bật lô mà lô không đủ: không nhập bù (bán quá tồn lô là sai thật) —
    chặn, nói lô nào còn bao nhiêu.
  - hoá đơn gộp ghi sổ **trước** lúc bật lô mà có phiếu POS đã chọn lô (phiếu lập trong lúc kiểm kê bị huỷ chốt rồi chốt
    lại): không ghi được theo lô ở giờ đó — chặn, nói phiếu POS và cách làm.
- **Làm**: `git pull` → `bench restart` → mở POS Closing Entry bị lỗi → **Retry**.
- Test `test-kiemke.py` (cửa hàng thiếu lô → nhập bù đúng phần thiếu; ca chỉ có dòng đã chọn lô; kho đã kiểm kê → nhập
  bù đủ số; lô tồn cũ chưa có → tạo; huỷ hoá đơn gộp → huỷ phiếu nhập bù; phiếu sau lúc bật lô bán quá tồn → chặn;
  hoá đơn trước lúc bật lô có phiếu đã chọn lô → chặn).
- Không đổi giao diện: `git pull` → `bench restart`.

## Sửa hoá đơn cũ mà dòng mang lô — ERPNext báo lô âm ở ngày cũ (D199)

- **Lỗi**: sửa (Amend) hoá đơn ngày 14/8 (thêm thuế), gửi thì báo *Batch No H24D-HSD240627 of an Item H24 D has negative
  stock of quantity -30.0 in the warehouse Thành phẩm - HGC*.
- **Nguyên nhân**: bản sửa giữ ngày 14/8 (ERPNext giữ ngày của hoá đơn sửa đổi). Sửa dòng hàng trên Desk thì hộp chọn lô
  của ERPNext tự điền lô HSD sớm nhất — lô do kiểm kê 12/10 tạo, chỉ có hàng từ lúc bật lô — nên ghi sổ ngày 14/8 thì
  lô âm. D198 thấy dòng đã có lô nên để nguyên.
- **Sửa** (`sx/api/lo_cu.py`): lúc gửi chứng từ ghi sổ trước lúc kiểm kê bật lô, dòng của mã đã bật lô mà mang lô (ô Batch
  No, gói lô nháp) → **bỏ lô** (xoá gói lô nháp), ghi sổ không lô như D198; báo lại đã bỏ lô nào ở dòng nào. Gói lô đã
  gửi, hoặc lúc huỷ chứng từ: không đụng.
- **Làm**: `git pull` → `bench restart` → mở lại bản sửa (đang nháp) → **Gửi** lại. Hộp chọn lô có hiện khi sửa dòng
  thì đóng đi hoặc để nguyên — lúc gửi app tự bỏ lô.
- Test `test-kiemke.py` (bản sửa 14/8 có gói lô nháp + ô Batch No → bỏ lô, xoá gói, ghi không lô, báo lại; gói đã gửi;
  lúc huỷ).
- Không đổi giao diện: `git pull` → `bench restart`.

## Chứng từ lập trước lúc kiểm kê bật lô: đóng ca POS, sửa hoá đơn cũ; dọn tồn không lô còn lại (D198)

- **Lỗi**: sau lần kiểm kê bật quản lý lô cho mã (D189, D191): (1) **không đóng được ca POS** — các phiếu POS lập trước
  lúc bật lô, lúc đóng ca mới gộp thành hoá đơn trừ kho, dòng không có lô; (2) **huỷ hoá đơn cũ (vd tháng 8) để sửa**
  rồi gửi lại thì báo cần có lô.
- **Nguyên nhân**: từ lúc bật lô mọi phiếu xuất của mã phải có lô. ERPNext đòi lô (tự chọn lô thì ở giờ ghi sổ của
  chứng từ lô chưa có hàng — hoá đơn gộp từ POS ghi sổ đúng giờ phiếu POS), chặn thiếu lô của app (W06) báo "Chưa chọn
  lô". Chứng từ lập khi mã chưa có lô thì không có lô nào đúng để chọn.
- **Sửa** (`sx/api/lo_cu.py`, hook của Sales Invoice / Delivery Note):
  - chứng từ trừ kho mà mọi dòng của mã đã bật lô đều **không lô và ghi sổ trước lúc bật lô** (hoá đơn gộp từ POS: xét
    giờ từng phiếu POS) → lúc gửi / huỷ, mã **tạm tắt lô rồi bật lại ngay**, cùng giao dịch → ghi sổ không lô, đúng như
    lúc lập. Lúc bật lô của mã đọc từ phiếu kiểm kê đã chốt (lúc bấm chốt).
  - hoá đơn gộp từ POS **lẫn** phiếu lập sau lúc bật lô (đã có lô, hoặc máy POS còn nhớ mã chưa có lô) → không tắt lô
    được; **gán lô** cho dòng không lô (từ D265: chỉ dòng của phiếu lập **trước** lúc bật lô; phiếu lập sau xem D265): lô tồn cũ trước, rồi HSD sớm nhất (bỏ lô thu hồi, lô hết hạn), một lô đủ số cả
    dòng theo tồn lúc ghi sổ. Riêng phiếu POS lập trước lúc bật lô mà bán ở **chính kho đã kiểm kê**: số đếm đã trừ phần
    đó, gán lô là trừ hai lần → chặn, nói cách tách (huỷ lần đóng ca, huỷ các phiếu POS lập sau lúc bật lô, đóng ca lại,
    lập lại các phiếu đó).
  - chứng từ lập **sau** lúc bật lô vẫn phải chọn lô như thường (W06 không đổi).
- **Phần không lô còn lại**: ghi sổ muộn như vậy để lại tồn KHÔNG lô khác 0 sau lúc bật lô. Thẻ **Kiểm kê kho** → nút
  **Tồn không lô còn lại của mã đã bật lô** → xem từng (mã, kho), chứng từ gây ra → **DỌN TỒN KHÔNG LÔ** (quản lý):
  - kho đã kiểm kê: **điều chỉnh** phần không lô về 0 (số đếm là tồn thật lúc chốt — bút toán điều chỉnh kho, báo kế
    toán);
  - kho khác (cửa hàng…): **đổi với lô** — âm thì lấy từ lô tồn cũ (thiếu thì lô HSD sớm nhất), dương thì vào lô tồn cũ;
    không đổi tổng tồn. Lô không đủ thì báo dòng còn âm.
  - in danh sách cho kế toán; lần dọn trước bấm in lại được. Muốn huỷ thì huỷ các phiếu kho trên Desk.
- **Làm sau khi cập nhật**: đóng ca POS lại (POS Closing Entry bị lỗi → *Retry*), huỷ / sửa / gửi lại các hoá đơn cũ như
  thường; xong hết rồi mới **DỌN** tồn không lô (chứng từ cũ gửi sau lúc dọn lại để ra phần mới — dọn lại được).
- Site tắt tồn âm: chứng từ ghi lùi trước lúc bật lô làm phiếu "xuất tồn không lô" của lần chốt âm tạm — ERPNext báo
  *Insufficient Stock* chỉ vào phiếu kho của kiểm kê. Bật tạm *Allow Negative Stock* (Stock Settings) lúc đóng ca / gửi
  lại, chờ ERPNext tính lại giá (Repost Item Valuation) xong rồi tắt.
- Test `test-kiemke.py` (lúc bật lô từ nhật ký chốt; hoá đơn tháng 8 huỷ / gửi lại; Delivery Note; hoá đơn gộp POS —
  giờ từng phiếu POS, ca lẫn gán lô, kho đã kiểm kê chặn, tồn lô lúc ghi sổ; thứ tự hook; dọn tồn không lô, in),
  `test-sohsd.mjs` (nút, xem, chỉ quản lý dọn, xác nhận, in lại).
- Không đổi DocType: `git pull` → `bench restart`. Build **sx-152**.

## Sửa thẻ Tài khoản portal không hiện danh sách tài khoản (D197)

- **Lỗi**: thẻ *Quản lý → Tài khoản portal* không hiện (hoặc hiện thiếu) các tài khoản QC vào hộp, thủ kho, ghi sổ… —
  nên cũng không có nút **CẤP LẠI** / **khoá** của họ. Tài khoản mới tạo hiện ra một lúc rồi mất khi tải lại thẻ.
- **Nguyên nhân**: Frappe (v15/v16) tự tính kiểu tài khoản mỗi lần lưu User — có role vào được Desk thì *System User*,
  không thì *Website User*. Vai ở xưởng (trừ Quản lý) không vào Desk, nên tài khoản của họ là Website User; danh sách
  lại chỉ lấy System User. Test cũ dùng Frappe giả không tính lại kiểu tài khoản nên không thấy.
- **Sửa** (`sx/api/nguoidung.py`): danh sách lấy mọi tài khoản giữ vai của app (System lẫn Website User, cả tài khoản
  đã khoá), bỏ lọc theo kiểu tài khoản. Tạo tài khoản không đặt kiểu nữa (Frappe tự tính).
- **Thêm vai** gán được ở thẻ: **QC chế biến** (`SX QC`) và **QC đóng gói** (`SX QC Packing`) — người ở xưởng, không
  vào Desk; trước đây phải tạo tay trên Desk và không hiện ở danh sách. ISO Manager / Production Manager vẫn tạo trên
  Desk (quyền rộng).
- Test `test-nguoidung.py`: Frappe giả nay tính kiểu tài khoản như Frappe thật; tài khoản Website User hiện trong danh
  sách, cấp lại được; tài khoản đã khoá vẫn hiện; vai QC chế biến / đóng gói.
- Không đổi giao diện: `git pull` → `bench restart`.

## Kiểm kê: huỷ chốt, mở lại phiếu đang đếm — giữ nguyên số đã đếm (D196)

- **Khi nào**: chốt nhầm, hoặc chốt khi chưa đếm xong (mã chưa đếm đã bị đưa về 0 — D188).
- **Ở đâu**: thẻ **Kiểm kê kho** → danh sách *Kiểm kê đã chốt* → nút **↺ Huỷ chốt …, mở lại đếm tiếp** (thủ kho / quản
  lý; chỉ phiếu chốt **mới nhất** của kho — lần chốt sau tính trên số của lần trước). Ghi **lý do** (bắt buộc) → xác
  nhận 2 bước.
- **Làm gì**: huỷ phiếu — mọi chứng từ kho của lần chốt huỷ theo thứ tự ngược, mã đã bật quản lý lô trở lại không lô, tồn
  kho về như trước lúc chốt; lý do ghi vào phiếu cũ. Rồi mở **phiếu đang đếm mới** với đúng các dòng đã đếm (số, người
  đếm, lúc đếm), lúc bắt đầu và thời điểm chốt sổ — đếm tiếp rồi chốt lại.
- **Không huỷ được khi**: sau lúc chốt, mã vừa bật lô đã bán / xuất theo lô (báo chứng từ — huỷ các chứng từ đó trước);
  kho đang có phiếu đang đếm khác; đã chốt phiếu khác sau phiếu này. ERPNext còn tự chặn nếu kỳ kho đã khoá sổ, hoặc
  (site tắt tồn âm) huỷ làm lô âm vì hàng của lô đó đã bán.
- **Chốt lại**: có chứng từ kho sau lúc đếm (vd đã bán trong lúc phiếu bị chốt nhầm) thì app bắt đếm lại mã đó — hoặc đặt
  **thời điểm chốt sổ** (D195) đúng lúc đã đếm.
- Trên Desk (System Manager) vẫn làm được: Huỷ (Cancel) phiếu rồi **Sửa đổi (Amend)** — bản sửa đổi nay là phiếu đang đếm
  sạch (không mang giờ chốt, chứng từ, bảng lô, tổng của lần chốt cũ).
- Mã API `kiemke.huy_chot`; `SXKiemKe.validate` dọn các ô kết quả của phiếu đang đếm. Test `test-kiemke.py` (huỷ + mở lại,
  từng điều kiện chặn, chốt lại, Amend), `test-sohsd.mjs` (nút, hộp lý do, xác nhận).
- Không đổi DocType: `git pull` → `bench restart`. Build **sx-151**.

## Kiểm kê: chỉnh thời điểm chốt sổ — sổ sách tính tới lúc đó, chứng từ ghi lùi về lúc đó (D195)

- **Ở đâu**: thẻ **Kiểm kê kho**, phiếu đang đếm → dòng **Chốt sổ tại: …** → **✎ Đổi** (thủ kho / quản lý). Chọn ngày
  giờ (không quá hiện tại) → **LƯU THỜI ĐIỂM**; **BỎ — CHỐT THEO LÚC BẤM** = như cũ. Ngày kiểm kê theo ngày đã chọn.
- **Đổi thời điểm không đụng số đã đếm** — chỉ tính lại số sổ sách (ERPNext) **tới** thời điểm đó: thẻ, xem trước, biên
  bản nháp đều theo số đó.
- **Chốt**: chứng từ kho của kiểm kê ghi lùi (ngày giờ ghi sổ = thời điểm chốt; ERPNext tính lại các chứng từ sau đó).
  Biên bản ghi *Chốt sổ tại …* và *Bấm chốt …*.
- **Nên đặt đúng lúc đếm** (kho đứng yên). App chặn, nói rõ chứng từ, khi:
  - thời điểm ở tương lai; rơi vào sổ kho đã khoá (Stock Settings → Stock Frozen Up To / số ngày; Stock Closing Entry);
    Stock Settings chỉ cho một vai ghi lùi trước chứng từ đã có mà người chốt không có vai đó — cùng điều kiện ERPNext,
    báo trước bằng tiếng Việt;
  - mã có chứng từ kho **giữa lúc đếm và thời điểm chốt** (trước hay sau đều vậy): số đếm không phải tồn tại thời điểm
    đó → đếm lại mã đó, hoặc đổi thời điểm; mã chưa đếm (sắp về 0) tính từ lúc bắt đầu kiểm kê;
  - chứng từ **sau thời điểm chốt** rút từ lô mà chốt giảm (vd bán từ lô cũ mà chốt chuyển hết lô đó sang lô HSD — chốt
    lùi xong lô đó âm), hoặc phiếu Stock Reconciliation sau thời điểm chốt (đặt lại tồn, đè phần chốt).
- **Mã chưa quản lý lô (chốt bật lô — D189)**: sau thời điểm chốt mã vẫn bán / nhập KHÔNG lô (lúc đó mã chưa có lô), bật
  lô lùi về trước các chứng từ đó thì phần không lô kẹt. Nên chốt **hai nhịp**: phần chênh lệch (đếm − sổ) ghi lùi về
  thời điểm chốt, không lô; chuyển tồn vào lô theo HSD + bật lô làm **lúc bấm chốt**, với tồn hiện tại = số đếm chạy tiếp
  các chứng từ sau thời điểm chốt — hàng bán / xuất trừ vào HSD sớm nhất trước (FEFO, HSD còn hạn trước), hàng nhập theo
  HSD của phiếu nhập thành phẩm, nhập không rõ HSD (chuyển về, trả lại…) vào lô tồn cũ. Xem trước liệt kê từng mã sẽ
  chia ra sao. Sau thời điểm chốt bán nhiều hơn số đếm → chặn. Tồn ở cửa hàng / xưởng (D191) xử lý lúc bấm, số hiện tại.
- Site **tắt** tồn âm (Stock Settings → Allow Negative Stock): ERPNext kiểm từng dòng của phiếu ghi lùi — chuyển lô / xuất
  ở thời điểm chốt mà sau đó tồn của mã có lúc xuống thấp hơn số đó thì ERPNext có thể chặn giữa lúc chốt (cuộn lại hết,
  không ghi gì). Khi đó chọn thời điểm muộn hơn, hoặc để trống.
- Mã `SXKiemKe._td / kiem_thoi_diem / _lech_quanh_thoi_diem / _xung_dot_sau / _bat_lui / cac_luot`,
  `sx.kiem_ke.phan_lo_sau`, API `dat_thoi_diem`. Test `test-kiemke.py` (chia HSD, sổ tại thời điểm, từng điều kiện chặn,
  chốt ghi lùi, hai nhịp, lô tồn cũ, huỷ), `test-sohsd.mjs` (dòng chốt sổ, hộp đổi / bỏ, xem trước, xác nhận).
- **DocType đổi** (thêm ô *Thời điểm chốt sổ*): `git pull` → `bench --site site1.local migrate` → `bench restart`. Build
  **sx-150**.

## Sửa số tồn sai trên kiểm kê khi mã có phiếu Stock Reconciliation (D194)

- **Lỗi**: thẻ kiểm kê / xem trước cho số sổ sách khác ERPNext — vd *Bánh đậu Sầu riêng 170g*: ERPNext tồn 6.265, thẻ
  hiện −6.331. App cộng `actual_qty` của sổ cái kho; phiếu **Stock Reconciliation** (nhập tồn đầu kỳ, kiểm kê trên
  ERPNext) lại ghi `actual_qty = 0` và đặt số tồn ở `qty_after_transaction` — cộng `actual_qty` là mất cả phần đó.
- **Sửa** (`sx_kiem_ke._so_lo`, dùng chung cho thẻ kiểm kê, xem trước, chốt, biên bản, dọn tồn âm D193, lô chờ duyệt
  BM.08.04): tổng của mã = `qty_after_transaction` của dòng sổ cái cuối (đúng cách ERPNext tính — Bin, Stock Balance);
  theo lô vẫn cộng từ Serial and Batch Entry / `batch_no` cũ; phần chênh tổng − các lô là tồn không lô
  (`sx.kiem_ke.gop_ton_lo`). Kiểm "chứng từ sau lúc đếm" nay tính cả Stock Reconciliation ("đặt lại tồn").
- **Phiếu kiểm kê đã CHỐT trước bản này** (và lần dọn tồn âm nếu đã bấm) tính chênh lệch từ số sổ sai ở các mã có
  Stock Reconciliation — huỷ trên Desk rồi làm lại. Phiếu đang đếm chỉ cần tải lại thẻ: số đếm giữ nguyên.
- Test mới `scripts/test-tonlo-sql.py` chạy THẬT câu truy vấn trên SQLite (tồn đầu bằng Stock Reconciliation, lô theo
  bundle, lô kiểu cũ, phiếu đã huỷ, cùng giờ ghi sổ) — test giả khác thay `_so_lo` bằng số dựng sẵn nên không thấy lỗi
  này. Có trong `verify.sh`.
- Không đổi giao diện: `git pull` → `bench restart`.

## Dọn tồn âm thành phẩm ở Kho Xưởng sản xuất (D193)

- **Vì sao âm**: trước đây thành phẩm được chuyển từ Xưởng sản xuất sang Kho TP bằng **phiếu chuyển kho** mà không ghi
  sản xuất vào Xưởng — Kho TP nhận đúng số, chỉ Xưởng âm (vd −20.093). Số âm không có thật.
- **Ở đâu**: thẻ **Kiểm kê kho** (thành phẩm) → nút **Tồn âm thành phẩm ở Kho Xưởng sản xuất**. Chỉ đúng kho đặt ở SX
  Settings → *Kho Xưởng sản xuất* (`kho_xuong`; chưa đặt thì báo, không lấy kho khác thay). Cửa hàng, Kho TP (kiểm kê
  lo) và mọi kho khác **không đụng**; kho thuộc công ty khác thì báo.
- **Xem**: từng dòng âm của thành phẩm (mã × lô, HSD), giá vốn của kho, giá trị; tổng số mã, số dòng, số lượng, giá trị.
  Phần dương giữ nguyên. Thủ kho xem được; **chỉ quản lý dọn** (bút toán điều chỉnh kho).
- **DỌN** (xác nhận 2 bước): phiếu **Material Receipt** đưa từng dòng âm về 0 theo giá vốn của kho (chưa có giá vốn thì
  giá 0). Dòng có lô bù đúng lô đó (lô hết hạn: tạm bỏ HSD lúc ghi như D190); dòng âm không lô của mã đang quản lý lô
  (dữ liệu cũ): tạm tắt lô của mã trong lúc ghi, ghi xong bật lại ngay (cùng giao dịch, như D189). Ghi chú phiếu:
  "Dọn tồn âm thành phẩm [DA-ddmmyy-hhmmss] ở …".
- **Cho kế toán**: dọn xong tự mở **danh sách in** (kho, mã, lô, số, giá vốn, giá trị, tổng, số phiếu, chỗ ký người lập /
  kế toán / quản lý); các lần dọn trước bấm để in lại. Đối ứng là tài khoản điều chỉnh kho — ghi nhận phần sản xuất trước
  đây chưa vào sổ; nguyên liệu đã dùng cho số đó chưa trừ, kiểm kê kho nguyên liệu sẽ thấy thiếu tương ứng.
- Muốn bỏ: huỷ các phiếu nhập đó trên Desk.
- Mã `sx/api/tonam.py`, tờ in `sx/sx/doctype/sx_kiem_ke/don_am.html`; `tam_bo_hsd` / `tra_hsd` (D190) tách thành hàm
  dùng chung. Test `test-kiemke.py` (chỉ kho xưởng, chỉ dòng âm của thành phẩm, quyền, lô hết hạn, mã có lô lẫn âm không
  lô, giá vốn, danh sách in), `test-sohsd.mjs` (nút, xem, xác nhận, in).
- Build **sx-149**. Không đổi DocType: `git pull` → `bench restart`.

## Sửa giải thích tồn âm ở Xưởng khi kiểm kê bật lô (D192)

- Số âm của thành phẩm ở Xưởng sản xuất (vd −20.093) là do trước đây chuyển thành phẩm từ Xưởng sang Kho TP bằng phiếu
  chuyển kho mà không ghi sản xuất vào Xưởng — không phải hàng xuất nhầm kho như D191 đoán. Kho TP nhận đúng số nên phần
  thiếu khi kiểm kê Kho TP **không** bù trừ số âm này.
- Kiểm kê bật lô vẫn đưa số âm đó về 0 (Xưởng thật không còn hàng) — nay xem trước và biên bản ghi rõ là **điều chỉnh
  kho**, để kế toán biết: ghi nhận phần sản xuất chưa từng vào sổ; nguyên liệu tương ứng chưa trừ, kiểm kê nguyên liệu sẽ
  thấy thiếu. README D191 sửa theo.
- Không đổi giao diện: `git pull` → `bench restart`.

## Kiểm kê bật lô: tồn của mã ở cửa hàng / xưởng xử lý luôn, không chặn nữa (D191)

- **Hỏi**: "sao chặn ở kho khác? kiểm kê chỉ tính kho thành phẩm" — thẻ báo mã chưa quản lý lô còn tồn ở CH Bạch Đằng
  54, CH Tuệ Tĩnh 102, Xưởng sản xuất −20.093 nên chưa bật lô được (D189 chặn).
- **Vì sao dính kho khác**: trong ERPNext, "quản lý theo lô" là của **mã hàng**, không phải của từng kho. Bật lô cho mã
  để Kho TP có lô theo HSD là bật luôn ở mọi kho: từ đó cửa hàng, xưởng xuất / bán mã đó cũng phải chọn lô. Hàng không lô
  còn ở cửa hàng mà không xử lý thì kẹt (không bán được); tồn âm không lô ở xưởng thì không bù được nữa.
- **Nay chốt xử lý luôn** (không đổi số hàng thật ở các kho đó):
  - kho đang **có hàng** (cửa hàng 54, 102): xuất ra lúc mã còn tắt lô, bật lô, rồi nhập lại **nguyên số** vào **lô tồn
    cũ** `{mã lô}-TONCU` (chưa rõ HSD) **ngay tại kho đó**, cùng giá vốn của kho đó. Lô tồn cũ đánh dấu như hàng tồn
    cũ — cửa hàng vẫn bán được (chọn lô đó), không cần phiếu xuất xưởng BM.08.04;
  - kho đang **âm** (Xưởng −20.093): tồn âm không có thật — **đưa về 0** bằng phiếu nhập điều chỉnh (giá vốn kho đó)
    trước khi bật lô. Số âm này do **trước đây chuyển thành phẩm từ Xưởng sang Kho TP bằng phiếu chuyển kho** mà không
    ghi sản xuất vào Xưởng (D192): hàng vào Kho TP đúng số, chỉ Xưởng âm. Đưa về 0 là ghi nhận phần sản xuất chưa từng
    vào sổ — **bút toán điều chỉnh kho (tăng giá trị kho Xưởng về 0): báo kế toán**. Nguyên liệu đã dùng làm số hàng đó
    cũng chưa trừ sổ — kiểm kê kho nguyên liệu sẽ thấy thiếu tương ứng. Từ nay nhập thành phẩm qua màn **Nhập kho**
    (ra lô theo HSD, trừ nguyên liệu theo BOM / sổ nợ BOM), không chuyển từ Xưởng nữa — mã đã bật lô mà chuyển từ Xưởng
    (không có lô ở đó) ERPNext sẽ báo lỗi.
  - Chỉ còn chặn kho của **công ty khác** (phiếu kho của kiểm kê không ghi sang được) — điều chỉnh kho đó về 0 trước.
- **Báo trước**: dòng mã trên thẻ ghi từng kho sẽ làm gì; xem trước liệt kê; hộp xác nhận ghi riêng các kho âm đưa
  về 0; biên bản có bảng "Tồn ở kho khác của mã bật lô" (kho, số, việc, tên lô tồn cũ).
- Huỷ phiếu kiểm kê: chứng từ huỷ ngược, tồn mọi kho và cờ lô về như trước (như D189).
- Test `test-kiemke.py` (cửa hàng → lô tồn cũ tại chỗ, xưởng âm → về 0, kho công ty khác → chặn / để không lô, giá vốn
  từng kho, huỷ trả lại mọi kho), `test-sohsd.mjs` (ghi chú trên dòng mã, hộp xác nhận).
- Build **sx-148**. Không đổi DocType: `git pull` → `bench restart`.

## Kiểm kê: đếm thấy hàng đã quá HSD thì chốt vẫn ghi được vào lô của HSD đó (D190)

- **Lỗi tìm ra khi làm D189** (chưa ai gặp vì chưa chốt kiểm kê có hàng hết hạn): ERPNext v16 chặn **nhập** vào lô đã
  hết hạn ở mọi phiếu kho trừ xuất / chuyển kho (`StockController.validate_serialized_batch`: "Row #…: The batch … has
  already expired"). Kiểm kê đếm thấy hộp quá HSD thì phải nhập vào lô HSD đó (chuyển từ lô cũ / thừa / bù âm) → bấm
  chốt là văng lỗi tiếng Anh, không chốt được cả phiếu. Test giả trước đây không mô phỏng chặn này nên không thấy.
- **Sửa**: lúc ghi phiếu nhập của kiểm kê, lô đích đã hết hạn được **tạm bỏ HSD**, ghi xong **trả lại ngay** (cùng giao
  dịch — lỗi giữa chừng thì cuộn lại cả). Hàng hết hạn vào sổ đúng lô, đúng HSD, để rồi xử lý / huỷ theo quy trình.
  Repack vẫn không đụng lô hết hạn (đi đường xuất + nhập như D154).
- Test `test-kiemke.py`: phiếu kho giả nay chặn nhập vào lô hết hạn như ERPNext; phần "hàng hết hạn trong kho" kiểm
  thêm HSD của lô được trả lại đúng sau chốt.
- Không đổi giao diện: `git pull` → `bench restart`.

## Kiểm kê: mã chưa quản lý theo lô đếm theo HSD như mã khác — chốt bật lô cho mã (D189)

- **Hỏi**: thẻ kiểm kê báo "mã không quản lý theo lô — không ghi HSD được" ở các mã như Thỏi vàng Rồng 200g, Túi 250g,
  Tứ Vị 1,2 kg, Khoai môn H24… — không đếm được. Các mã này tạo trên Desk mà quên tích **Has Batch No**, đã có chứng
  từ kho nên **ERPNext cấm bật lại** (Item.cant_change: "As there are existing submitted transactions…"); từ D103 nhập
  kho mã đó đi không lô (mất truy xuất).
- **Nay**: các mã đó là dòng đếm bình thường (+ HSD / Không còn), ghi chú "chốt sẽ bật lô". Chốt kiểm kê **chuyển mã
  sang quản lý lô**:
  1. tồn **không lô** của mã ở Kho TP về 0 — xuất hết phần dương / nhập bù phần âm (mã bán khi chưa nhập kho đang âm),
     hai phiếu này ghi lúc mã còn tắt lô;
  2. **bật Has Batch No** cho mã (ghi thẳng DB: tồn không lô vừa về 0 nên không còn hàng nào kẹt — đúng điều ERPNext
     lo);
  3. số đếm vào **lô theo HSD** (`…-HSDddmmyy`) ở phiếu nhập của kiểm kê, **cùng giá vốn đang chạy** của mã.
  Từ sau chốt, nhập kho / bán các mã đó theo lô như mọi mã khác. Mã chưa quản lý lô có tồn ở Kho TP mà không đếm
  (về 0) cũng được bật lô luôn — lần nhập kho sau ra lô theo HSD.
- **Mã có lô mà còn tồn KHÔNG gắn lô** (dữ liệu cũ) — trước đây chặn chốt, bảo sửa trên Desk — nay chốt dọn luôn: tạm
  tắt lô, đưa phần đó về 0 / vào lô theo số đếm, bật lại.
- **Chặn**: mã chưa quản lý lô **còn tồn ở kho khác** (vd kho hàng trả về) mà có số đếm — bật lô thì phần đó không xuất /
  nhập được nữa. Dòng mã báo ngay "còn tồn ở kho khác (Kho …: n)"; đưa hàng về Kho TP rồi đếm, hoặc điều chỉnh tồn kho
  đó về 0. Mã đó mà không đếm / Không còn thì chỉ về 0 ở Kho TP, vẫn để không lô (xem trước báo). **D191: bỏ chặn này —
  chốt xử lý luôn tồn ở kho khác; chỉ còn chặn kho của công ty khác.**
- **Xem trước / biên bản**: dòng mã ghi "bật quản lý lô" / "tồn không lô về 0", cảnh báo liệt kê các mã; hộp xác nhận
  ghi số mã bật lô; biên bản ghi "Đã bật quản lý theo lô cho mã: …", bảng lô ghi "nhận … từ tồn không lô".
- **Huỷ phiếu** (Desk): chứng từ huỷ ngược, cờ lô trả đúng như cũ (ds_se ghi từng lần đổi cờ). Không cho huỷ nếu sau
  chốt mã vừa bật lô đã có chứng từ kho khác (nhập / bán theo lô) — về lại không lô thì hàng theo lô đó kẹt.
- Test `test-kiemke.py` (mã dương / âm / còn tồn kho khác / có lô lẫn tồn không lô, thứ tự chứng từ, cờ lô, giá vốn,
  huỷ), `test-sohsd.mjs` (dòng mã, bàn số, xem trước, hộp xác nhận).
- Build **sx-147**. Không đổi DocType: `git pull` → `bench restart`.

## Kiểm kê thành phẩm: chốt = đặt lại toàn bộ Kho TP, mỗi loại mỗi HSD một lô (D188)

- **D228**: nay chọn được **giữ nguyên mã không đếm** (mặc định phiếu mới); đặt lại toàn kho như dưới là lựa chọn "Về 0".
- **Yêu cầu**: chốt kiểm kê coi như **đặt lại (reset) lô toàn bộ kho thành phẩm** — thủ kho nhập bao nhiêu thùng /
  hộp loại gì, HSD nào; chốt xong Kho TP đúng bằng số đếm, mỗi (loại, HSD) đúng **một lô**.
- **Cách đếm không đổi** (màn Nhập kho → Kiểm kê kho thành phẩm): từng loại bấm **+ HSD**, nhập số thùng / hộp theo
  HSD in trên hộp; loại không còn hộp nào bấm **Không còn**.
- **Chốt giờ đặt lại toàn kho**:
  - Thành phẩm có tồn trong Kho TP mà **không đếm** → **về 0** (xuất thiếu toàn bộ) — trước đây giữ nguyên. Dòng mã
    trên thẻ ghi "chưa đếm — chốt về 0"; XEM TRƯỚC liệt kê các mã đó ("chưa đếm → về 0") kèm cảnh báo, hộp xác nhận
    ghi số mã về 0; biên bản ghi "chưa đếm — về 0". Lô đang thu hồi vẫn để riêng, không đụng; hàng không phải thành
    phẩm để trong Kho TP không đụng.
  - **Mỗi loại, mỗi HSD một lô** — lô chuẩn `…-HSDddmmyy`. Lô cũ chưa có HSD **và lô đã ghi HSD mà không phải lô
    chuẩn** (trước đây được giữ nguyên) gộp sang lô chuẩn bằng Repack: giá vốn đi theo hàng, truy xuất ngược từ lô
    HSD về lô cũ vẫn còn. Lấy hàng cho một HSD: trước hết lô cũ ghi đúng HSD đó, rồi tới lô cũ theo ngày như D154.
  - Mã không quản lý lô mà có tồn, không đếm (hoặc Không còn) → về 0 bằng phiếu xuất không lô (trước đây chặn chốt).
- **Chặn chốt mới**: mã chưa đếm (sắp về 0) có chứng từ kho **sau lúc bắt đầu kiểm kê** (nhập kho, trả hàng…) — hàng
  đó có thể đang nằm trong kho mà chưa ai đếm. Đếm mã đó (hoặc bấm Không còn) rồi chốt.
- **BM.08.04 không chặn chốt nữa**: HSD của hàng làm từ ngày áp dụng BM.08.04 mà chưa duyệt xuất xưởng — chốt vẫn đưa
  hàng vào lô theo HSD (đặt lại kho phải chốt được) nhưng lô đó **không đánh dấu tồn cũ** → **chưa bán được** tới khi
  QC kiểm, Trưởng Ban ISO duyệt BM.08.04. XEM TRƯỚC báo trước các lô đó. Màn QC → Xuất xưởng, mục **Lô chờ kiểm** nay
  có cả lô đang nằm trong Kho TP mà chưa bán được (nguồn "đang trong kho, chưa bán được").
- Test: `test-kiemke.py` (gộp lô có HSD không chuẩn về lô chuẩn, mã chưa đếm về 0 kể cả mã không lô, chặn chứng từ
  sau lúc bắt đầu, lô chưa duyệt BM.08.04 không đánh dấu, biên bản, huỷ phiếu trả lại tồn), `test-xuatxuong.py` (lô
  chờ kiểm từ tồn kho), `test-sohsd.mjs` (chữ trên thẻ, xem trước, hộp xác nhận).
- Build **sx-146**. Không đổi DocType: `git pull` → `bench restart`.

## Bỏ phần chỉ còn để đọc phiếu cũ: T11, ca Sáng / Chiều, mục 5 – 6 bản cũ, ô độ ẩm khi nhận (D187)

- Rà soát app theo sổ đăng ký tài liệu 21/9/2026: các phần dưới không còn trên bản giấy hiện hành, app chỉ giữ để đọc /
  in phiếu ghi trong lúc chạy thử — nay **bỏ hẳn**:
  - **Vòng kiểm BM.08.01**: T11 "Cân: quả chuẩn" (HD.08.01 bỏ T11), mục 5 "Thùng ủ, vải ủ sạch, khô" (bản 08/10 — nay
    mục 5 theo HD.08.02), mục 6 một bộ nam châm (nay NC-01 / NC-02 M1 / M2). Bộ mục bản 1–3 của giai đoạn chạy thử gộp
    thành **một bộ mục hiện hành** (`sx/qc/muc.py` `PHIEN_BAN = 1`); cơ chế phiên bản (`tu` / `den`) giữ nguyên cho
    lần sửa bản giấy sau.
  - **Ô ca Sáng / Chiều** (phiếu trước D95) trên SX QC Round, SX Su Co; tham số `ca` của API vòng kiểm; bảng đổi tên
    lượt cũ "Đầu ca / Giữa ca / Cuối ca" (`DOI_TEN_CU` — patch d95 vẫn giữ bảng riêng của nó).
  - **Độ ẩm khi nhận** (BM.07.03 sửa đổi 01: không đo độ ẩm khi nhận đỗ, lạc — độ ẩm vào KH.KN.01): ô *Độ ẩm (%)* trên
    dòng phiếu nhập mua / hoá đơn mua, ngưỡng *Độ ẩm tối đa* ở SX QC Setting, luật ép Cách ly theo độ ẩm, ô độ ẩm trên
    màn Tiếp nhận NL, chữ "độ ẩm" trong mô tả phiếu sự cố và sổ BM.07.03.
- **Phiếu đã ghi**: patch `d187_bo_phan_cu` đưa mọi phiếu vòng kiểm về bộ mục bản 1 — phiếu ghi trước 09/10/2026 nay
  hiện / in theo bộ mục hiện hành (mục có từ 08–09/10 để trống; không còn hàng T11, nam châm cũ); xoá custom field độ
  ẩm, dọn ngưỡng cũ. Frappe không xoá cột trong cơ sở dữ liệu khi bỏ field: số cũ còn nằm đó, app không đọc, không hiện.
- Dữ liệu mẫu (D177) không còn chia bộ mục theo ngày. Test vòng kiểm, nam châm, tiếp nhận viết lại theo một bộ mục;
  `scripts/fakefrappe.py`: `get_meta().has_field` đọc DocType JSON của app, `db.delete`, `db.set_value` theo bộ lọc.
- Build **sx-145**. Có đổi DocType, custom field, patch: `git pull` → `bench --site site1.local migrate` →
  `bench restart`.

## In tem QR trạm động vật gây hại ra giấy có QR; thông báo màn QC gập một dòng (D186)

- **Lỗi**: in tem QR trạm (màn Động vật gây hại → 🖨 IN TEM QR TRẠM) thì giấy không có QR. QR vẽ bằng bảng ô có
  **màu nền** đen; trình duyệt mặc định **không in màu nền** (ô "Đồ hoạ nền / Background graphics" tắt sẵn) — trên
  màn hình thấy, in ra trắng trơn. Thẻ quét công nhân, thẻ đăng nhập dính cùng lỗi (chung hàm vẽ).
- **Sửa** (`lib/inthe.js`): QR vẽ bằng hình **SVG** — là nội dung nên luôn in, nét ở mọi độ phân giải, không cần bật
  gì. Thử trên Chromium (in mặc định): bản cũ không quét được mã nào, bản mới quét ra đúng URL từng trạm. Test
  `test-inthe.mjs`: hình khớp đúng từng ô của mã, viền trắng 4 ô, ba loại tem / thẻ không còn dựa vào màu nền.
- **Thông báo gập** (`components/qcui.js` → `veNhac`): hộp nhắc việc ở màn QC Hôm nay, Xem xét, Sổ và thẻ trên màn
  Quản lý giờ là **một dòng**: "🔔 8 việc cần chú ý · 1 mức cao" + việc quan trọng nhất ("… · và 7 việc khác"). Bấm
  mới mở danh sách (mỗi việc vẫn bấm sang màn của nó). Có việc mức cao thì dòng viền đỏ, chữ đếm đỏ. Không có việc
  nào thì không hiện gì, như trước.
- Build **sx-144**. Không đổi DocType: `git pull` → `bench restart`. In lại tem trạm sau khi cập nhật.

## Dòng "Phần mềm đang thử nghiệm — có dữ liệu mẫu" xuống chân trang, có ở mọi trang (D185)

- Bỏ khung trên đầu tờ in. Dòng nhận biết giờ ở **chân trang**:
  - **In từ app / mở gói zip rồi in** (Chrome, Edge, Cốc Cốc bản từ cuối 2024): ô lề dưới của **mọi trang**
    (`@page { @bottom-center }`), không đè lên bảng. Trình duyệt khác có thể không in kiểu chân trang này.
  - **Trên màn hình** (cửa sổ in, tệp trong gói zip): thanh nhỏ dưới đáy cửa sổ; tự ẩn khi in để không in hai lần.
  - **Xuất PDF** (wkhtmltopdf không đọc ô lề `@page`): chân trang mọi trang qua tuỳ chọn `footer-center` — cả bìa
    mục lục, cả tờ CSV sổ sự cố.
  - **Xuất Excel**: hàng cuối mỗi sheet (cả Mục lục) + chân trang khi in Excel; Mục lục không còn dòng đó trên đầu.
- Trước đây dòng chỉ ở đầu trang 1 của mỗi tờ; giờ trang nào cũng có — tờ rời vẫn tự nói nó từ đâu ra.
- Khi nào hiện: như D183 (cờ `sx_du_lieu_mau` bật, hoặc còn dữ liệu mẫu). Đầu trang in chung `sx/qc/_dau_trang.html`;
  tệp xuất `sx/qc/xuat_bao_cao.py` (bỏ khối `.sx-ban-thu` khi đọc tờ in, khổ giấy bỏ qua `@page` chỉ có ô lề).
- Không đổi DocType, không đổi JS: `git pull` → `bench restart`. Test: `test-dulieumau.py`, `test-xuatbc.py`.

## Dòng nhận biết trên tờ in: "Phần mềm đang thử nghiệm — có dữ liệu mẫu" (D184)

- Dòng trên đầu mọi tờ in và đầu Mục lục tệp xuất Excel / PDF (từ D185: chân trang) của site có dữ liệu mẫu đổi
  từ "Bản in từ site thử — có dữ liệu mẫu, không phải hồ sơ chính thức" thành **"Phần mềm đang thử nghiệm — có dữ
  liệu mẫu"** (`MI.BAN_THU`).
- Giữ "có dữ liệu mẫu": chỉ ghi "Phần mềm đang thử nghiệm" thì hồ sơ máy sinh in ra đọc như hồ sơ thật ghi trong lúc
  chạy thử phần mềm — dòng này có đúng một việc là tách hai thứ đó ra.
- Khi nào hiện: như D183 (cờ `sx_du_lieu_mau` bật, hoặc còn dữ liệu mẫu). Không đổi DocType, không đổi JS: `git pull` →
  `bench restart`. Test: `test-dulieumau.py`, `test-xuatbc.py`.

## Dữ liệu mẫu chạy được trên site1.local khi dùng làm site thử (D183)

- Lệnh dữ liệu mẫu (D177) **không còn chặn theo tên site** — trước đây `site1.local` luôn bị coi là site thật. Chốt
  duy nhất là cờ `sx_du_lieu_mau` trong site_config: bật cờ là xác nhận site đó là site thử.
- Trên site1.local (site thử):

  ```bash
  bench --site site1.local set-config sx_du_lieu_mau 1
  bench --site site1.local execute sx.seed.du_lieu_mau.tao                              # XEM TRƯỚC
  bench --site site1.local execute sx.seed.du_lieu_mau.tao --kwargs "{'dry_run': 0}"    # GHI
  bench --site site1.local execute sx.seed.du_lieu_mau.xoa --kwargs "{'dry_run': 0}"    # XOÁ khi xong
  ```

  Lệnh không gửi thư (tắt thư trong lúc chạy); ngày đã có số liệu thì bỏ qua, như D177.
- Dòng nhận biết trên đầu mọi tờ in / tệp xuất (D179; chữ từ D184: "Phần mềm đang thử nghiệm — có dữ liệu mẫu") giờ
  còn **chừng nào còn dữ liệu mẫu** (còn hai tài khoản mẫu `qc.mau@sx.local`, `iso.mau@sx.local`), kể cả khi đã tắt
  cờ — tắt cờ không biến hồ sơ mẫu thành tờ in "sạch". Muốn tờ in sạch: chạy `xoa` (xoá dữ liệu mẫu + hai tài khoản)
  rồi tắt cờ. Báo cáo của lệnh `tao` nói rõ điều này.
- Không đổi DocType, không đổi JS: `git pull` → `bench restart`. Test: `test-dulieumau.py`, `test-xuatbc.py`.

## Nạp bộ nhận bản đã ký số, tên tệp tự đặt — khớp theo mã / tên, xem lại trước khi tải (D182)

- **Lỗi**: chọn tệp zip tài liệu **đã ký số** (tên tệp tự đặt) → app chỉ nhận tên y hệt sổ đăng ký
  (`QT_01_Quan_ly_chung_he_thong_an_toan_thuc_pham.pdf`), nên không nhận tệp nào.
- **Giờ** (`lib/ghep.js`) khớp lần lượt: đúng tên → cùng tên khi bỏ dấu, hoa / thường, dấu câu, đuôi `_signed`,
  "(đã ký)", "ký số" → **mã tài liệu trong tên tệp** (QT.01, BM.PRP.04, SĐ.02, KH.HACCP.01-PL…; viết "QT 01", "qt-1"
  cũng được; mã đứng trước, mã dài được ưu tiên; mã một chữ như PRP, SLM chỉ tính ở đầu tên) → tên gần giống, chỉ là
  **gợi ý**: ít nhất 80 % số chữ của tên tệp có trong tên tài liệu, và hơn hẳn ứng viên khác ("Biên bản họp giao ban
  tháng 9" không bị gợi ý sang "Biên bản họp Ban ISO"). Ảnh chỉ ghép với ảnh. Mỗi tài liệu nhận một tệp (tệp thứ hai
  báo "trùng"); tệp của tài liệu đã có trên app → bỏ qua.
- **Bảng xem lại** — chỉ hiện khi có tệp không khớp đúng tên: đếm từng loại; dòng gợi ý / trùng / chưa khớp mở sẵn,
  mỗi dòng một ô chọn tài liệu ("— Không tải tệp này —"); khớp tên, khớp mã gập lại (bấm mở để soát, đổi). Chọn một tài
  liệu đã gán cho tệp khác → tệp kia thôi nhận. **TẢI n TỆP LÊN** / **CHỌN TỆP KHÁC**. Khớp đúng tên hết (như
  `tai_lieu_pdf.zip`) → tải luôn, không hỏi.
- Tệp gửi lên dưới tên trong sổ đăng ký (server kiểm tên), nội dung là bản đã ký. Dòng "Còn thiếu" ghi theo mã + tên
  tài liệu. API `tinh_trang_nap` / `nap_bo`: mỗi tệp cần nạp có thêm `ma` (chỉ tài liệu), `ten`.
- **Zip** (`lib/zip.js`): đọc được ZIP64, zip có dữ liệu chèn trước, tên không cờ UTF-8 (zip của Windows — bảng mã
  tiếng Việt), tên kiểu máy Mac (dấu tổ hợp → chuẩn NFC); bỏ `__MACOSX/`, `._…`, `.DS_Store`, `Thumbs.db`. Lỗi đọc zip
  nằm lại trên màn, không chỉ chớp qua một thông báo.
- Máy chủ chặn vì gửi quá lớn (mã 413, `max_file_size` trong site_config / nginx) → báo rõ "Dữ liệu gửi lên quá lớn
  so với giới hạn của máy chủ" thay vì "Có lỗi xảy ra" (`lib/api.js`, mọi màn).
- Build **sx-143**. Không đổi DocType: `git pull` → `bench restart`. Test: `test-tailieu.mjs` (bộ khớp với danh mục
  thật 88 tệp, zip khó, bảng xem lại), `test-tailieu.py`, `test-hangcho.mjs` (413).

## Sửa lỗi NẠP DANH MỤC "max characters allowed is 140"; test kiểm ô như frappe (D181)

- **Lỗi**: bấm NẠP DANH MỤC báo `SX Ho So Danh Muc …: 'Tên hồ sơ / văn bản' (Hồ sơ vận hành trước audit 17/9: Kế
  hoạch kiểm nghiệm …) will get truncated, as max characters allowed is 140`. Dòng hồ sơ vận hành trong sổ đăng ký có
  tên dài 190 ký tự, ô Tên hồ sơ (Data) chỉ nhận 140 — frappe chặn, cả lần nạp quay lui, **không ghi gì**.
- **Sửa**: tên hồ sơ lấy phần trước dấu ":" — "Hồ sơ vận hành trước audit 17/9"; phần liệt kê sang **Ghi chú**
  ("Gồm: Kế hoạch kiểm nghiệm (KH.KN.01); BM.06.01 …"), dòng "Nạp từ bộ tài liệu — tệp …" giữ nguyên (bước tải tệp dò
  theo nó). Hàm chung `TL.gon` / `TL.ten_va_chi_tiet` (`sx/qc/tai_lieu.py`).
- **Rà cùng loại**, sửa luôn hai chỗ:
  - Chức danh ghép từ nhiều vai (tài khoản có cả chục vai) có thể quá 140 ký tự → hỏng lúc tạo yêu cầu "Đã đọc,
    hiểu", ký đề nghị BM.01.01, ký biên bản. Giờ cắt gọn ở ranh giới chức danh + "…".
  - Lệnh dữ liệu mẫu (D177): dòng cát "Rang khô đưa dùng" ghi chữ tự do vào ô chọn **Cảm quan khi nhận** (chỉ nhận
    Đạt / Không đạt) — site thử sẽ báo lỗi phần nhật ký cát. Giờ ghi "Đạt".
- **Vì sao test không bắt được**: frappe giả (`scripts/fakefrappe.py`) trước đây lưu mọi giá trị. Giờ insert / save /
  submit kiểm như `Document._validate` của frappe v16 theo DocType JSON của app: ô bắt buộc, ô Select đúng lựa chọn,
  độ dài ô varchar (Data, Link, Select… = 140 hoặc `length`), cả dòng bảng con; `set_value` / `db_set` kiểm độ dài.
  Chạy lại cả 23 bài test dùng frappe giả: chỉ lộ ra đúng các lỗi trên.
- Không đổi DocType, không đổi JS (build vẫn **sx-142**): `git pull` → `bench restart`. Rồi Tài liệu → Ban hành →
  📦 NẠP BỘ TÀI LIỆU → **NẠP DANH MỤC** lại.

## Nạp bộ tài liệu lần đầu gọn lại: một nút danh mục, chọn thẳng tai_lieu_pdf.zip (D180)

Màn 📦 NẠP BỘ TÀI LIỆU (Tài liệu → Ban hành, `#/tailieu/nap`) trước đây bắt Ban ISO tự tìm và chọn 3 tệp kỹ thuật
`.json`, giải nén `tai_lieu_pdf.zip` rồi chọn cả 88 tệp, tải lại trang giữa chừng là mất chỗ dở (phải bấm lại bước 1
mới tải tiếp được), nút NẠP BỘ thì nằm đó mãi kể cả khi đã nạp xong. Giờ:

- **Danh mục đi kèm app** — sổ đăng ký 21/9/2026, BM.01.03, Phụ lục 3 chuyển từ `scripts/du_lieu/seed_*.json` vào
  `sx/qc/seed/` (`tai_lieu.json`, `tai_lieu_ngoai.json`, `phan_phoi.json`). Bước ① chỉ còn một nút **NẠP DANH MỤC**,
  không chọn tệp nào. Ô "Tạo yêu cầu Đã đọc, hiểu" mặc định tắt (đã phổ biến bản giấy 22/9).
- Bước ② nút **📦 CHỌN TỆP tai_lieu_pdf.zip** (từ D182: **📦 CHỌN TỆP ZIP / PDF**; nút của app, không còn ô "Choose
  Files" của trình duyệt) — **chọn thẳng
  tệp zip, không cần giải nén**: app mở zip ngay trên máy (`lib/zip.js`, không thư viện ngoài), khớp tên, tải lần lượt
  những tệp còn thiếu (≤ 10 MB/tệp, kiểm chữ ký đầu tệp như cũ). Vẫn chọn được các tệp PDF, PNG rời. Chọn zip khi chưa
  nạp danh mục → app tự nạp danh mục luôn.
- **Mở màn là thấy đã tới đâu** (`tinh_trang_nap`, chỉ đọc): x/y tài liệu nội bộ, bên ngoài, nơi nhận, đợt 21/9, x/88
  tệp (chưa nạp danh mục cũng ghi 0/88, không 0/0) và tên các tệp còn thiếu. Tải lại trang, mở lại hôm sau vẫn đúng
  chỗ dở.
- Nạp đủ → "✓ Đã nạp đủ bộ tài liệu", nút 📦 NẠP BỘ ở tab Ban hành / Tất cả **ẩn đi**.
- Zip có mật khẩu, ZIP64, trình duyệt quá cũ → báo rõ; khi đó giải nén rồi chọn các tệp như trước.
- `nap_bo(payload)` vẫn nhận một bộ seed khác `{tai_lieu, ngoai, phan_phoi}` (bench / test); bỏ trống = bộ đi kèm app.
- Build **sx-141**, **sx-142** (D180b: nút CHỌN TỆP, 0/88). Không đổi DocType: `git pull` → `bench restart` (không cần
  migrate). Test: `test-tailieu.py`, `test-tailieu.mjs` (zip thật: nén / không nén, thư mục, tệp lạ, tệp quá 10 MB, zip
  hỏng).

## Dữ liệu mẫu bỏ ghi chú từng bản ghi; tờ in site thử có một dòng nhận biết (D179)

- Bản ghi do lệnh dữ liệu mẫu (D177) sinh ra **không còn** ghi chú "Dữ liệu mẫu (site thử)", tiền tố "[Dữ liệu mẫu]" ở
  phiếu sự cố, chữ "(mẫu)" ở tên người làm / chỗ phơi / vị trí tủ mẫu — màn hình tập huấn trông như ghi thật. Hai tài
  khoản mẫu tên gọn **QC Mẫu**, **Ban ISO Mẫu** (tài khoản tạo trước D179 tự đổi tên khi chạy lại `tao`).
- Thay vào đó, **site bật cờ `sx_du_lieu_mau`** (chỉ site thử) in **một dòng** trên đầu mọi tờ in — "Bản in từ site
  thử — có dữ liệu mẫu, không phải hồ sơ chính thức" (D184 đổi thành "Phần mềm đang thử nghiệm — có dữ liệu mẫu") — và ở
  đầu Mục lục / bìa của tệp xuất Excel / PDF. Tờ giấy rời khỏi máy
  vẫn tự nói nó từ site thử. Site không cờ, không còn dữ liệu mẫu → không bao giờ hiện (`sx/qc/mau_in.py`, macro
  đầu trang chung; D183: còn dữ liệu mẫu thì vẫn hiện dù đã tắt cờ).
- Site thử đã chạy lệnh trước D179: xoá rồi sinh lại — cùng hạt nên ra đúng số cũ, chỉ bỏ ghi chú:
  `… execute sx.seed.du_lieu_mau.xoa --kwargs "{'dry_run': 0}"` rồi `… execute sx.seed.du_lieu_mau.tao --kwargs "{'dry_run': 0}"`.
- Không đổi DocType, không đổi JS. Test: `test-dulieumau.py`, phần site thử trong `test-xuatbc.py`.

## Truy xuất: lượt lệch theo luật sự cố, cát / vải ủ ngày rang, phiếu BM.08.04 của lô (D178)

Hồ sơ một lô (thẻ Truy xuất ở màn Quản lý, màn ISO) và phụ lục diễn tập BM.02.04:

- **Lượt QC "đạt hết" phải là đạt hết thật.** Trước đây màn chỉ dò chữ "Không đạt" — lượt rang 235 °C, nam châm bắt
  mạt kim loại, thùng bột quá hạn, dị vật trên rây, thử nhanh lạc dương tính vẫn hiện "✓ đạt hết" (phiếu sự cố nằm
  riêng bên dưới). Giờ chỗ lệch tính bằng **đúng luật sinh sự cố** của vòng kiểm (`sx/qc/su_co.phat_hien`) — hiện
  "Lệch: …" bằng câu đọc được, lệch mức Cao ghi "Lệch mức CAO". Lượt nháp: tính trên những gì đã ghi.
- **Ngày rang** có thêm hai dòng PRP của công đoạn rang – ủ:
  - 🔥 **Cát rang** (BM.08.03): cát trong máy đã dùng bao nhiêu ngày tới hôm đó, nguồn cát, kết quả kim loại nặng của
    lần đổi sang nguồn đó; quá số ngày tối đa (Setting) / sổ không có cát đang dùng hôm đó thì báo đỏ. Xưởng chưa dùng
    sổ cát thì không hiện gì.
  - 🧺 **Vải ủ** (BM.08.05): lần giặt gần nhất tới hôm đó (theo luật chu kỳ của sổ), cách mấy ngày, đun sôi mấy phút,
    QC đã ký chưa, quá chu kỳ chưa. Chưa khai vải thì không hiện gì.
- **Khối 🧾 Kiểm tra xuất xưởng BM.08.04** của lô thành phẩm: mọi phiếu theo (sản phẩm, HSD), cũ trước — trạng thái,
  kết luận, QC kiểm / người duyệt và giờ, mục Không đạt, phiếu sự cố, ý kiến duyệt. Lô chưa có phiếu: ghi rõ.
- **Diễn tập BM.02.04**: ảnh chụp lúc kết thúc lưu thêm phiếu BM.08.04; phụ lục in "lệch: …", cát / vải ngày rang và
  mục "4. Kiểm tra xuất xưởng" (truy xuôi thành mục 5). Ảnh chụp diễn tập cũ in như trước.
- Build **sx-140**. Không đổi DocType: `git pull` → `bench restart` (không cần migrate). Test: `test-truyxuat.py`.

## Dữ liệu QC mẫu 22/9 → nay cho site THỬ (D177)

Để tập huấn QC / Ban ISO, xem màn ISO, thử xuất báo cáo Excel / PDF với số liệu đủ một tháng. **Chỉ chạy trên site
thử**: hồ sơ do máy sinh nằm cạnh hồ sơ thật là hồ sơ giả — tờ in ra không khác tờ QC ghi. Lệnh tự dừng nếu site chưa
bật cờ `sx_du_lieu_mau` trong site_config (cả xem trước lẫn xoá). Từ D183 không chặn theo tên site: **site1.local dùng
làm site thử** thì bật cờ rồi chạy thẳng (`bench --site site1.local set-config sx_du_lieu_mau 1`), khỏi dựng site riêng.

**Dựng site thử từ bản sao lưu** (trong `~/frappe-bench`; site thật vẫn chạy bình thường):

```bash
bench --site site1.local backup --with-files            # 3 tệp mới nhất trong sites/site1.local/private/backups/
bench new-site sx-thu.local --admin-password '<mk>' --db-root-password '<mk root MariaDB>'
bench --site sx-thu.local restore sites/site1.local/private/backups/<…>-database.sql.gz \
  --with-public-files sites/site1.local/private/backups/<…>-files.tar \
  --with-private-files sites/site1.local/private/backups/<…>-private-files.tar --db-root-password '<mk root>'
bench --site sx-thu.local migrate
bench --site sx-thu.local set-config mute_emails 1      # site thử có người dùng thật: không gửi thư
bench --site sx-thu.local scheduler disable             # không chạy việc nền (nhắc, đồng bộ) trên bản chép
bench --site sx-thu.local set-config sx_du_lieu_mau 1   # cờ dữ liệu mẫu — CHỈ site thử
```

Mở site thử bằng đúng tên `sx-thu.local`: máy tính thêm dòng `<IP máy chủ> sx-thu.local` vào tệp hosts (máy chủ có
nginx thì `bench setup nginx` rồi `sudo systemctl reload nginx`). Đăng nhập như site thật (bản sao mang theo tài khoản).

**Chạy** (gọi trần = xem trước, như seed định mức):

```bash
bench --site sx-thu.local execute sx.seed.du_lieu_mau.tao                              # XEM TRƯỚC: in kế hoạch
bench --site sx-thu.local execute sx.seed.du_lieu_mau.tao --kwargs "{'dry_run': 0}"    # GHI
bench --site sx-thu.local execute sx.seed.du_lieu_mau.xoa --kwargs "{'dry_run': 0}"    # XOÁ toàn bộ dữ liệu mẫu
```

Tham số: `tu` (mặc định `'2026-09-22'`), `den` (mặc định hôm nay), `su_co` (số phiếu sự cố mẫu, mặc định 2), `phan`
(`'luot,su_co,cat,vai,xuat'` — chọn phần), `chu_nhat` (1 = Chủ nhật cũng làm), `hat` (đổi số ngẫu nhiên).

- **Ngày nào đã có thì thôi**: ngày đã có lượt kiểm (thật hay mẫu) không sinh lượt; sổ cát chỉ sinh trước dòng thật đầu
  tiên trong kỳ; tuần đã có lần giặt vải, lô đã có phiếu xuất xưởng / mẫu lưu thì bỏ qua. Chạy lại không đẻ thêm gì.
- **BM.08.01**: thứ Hai → thứ Bảy, ba lượt (thứ Hai lượt Tuần thay Đầu sáng; hôm nay chỉ lượt đã qua giờ), ghi đủ mọi mục
  áp dụng, số trong ngưỡng SX QC Setting; bột thứ Ba / Năm / Bảy (thứ Năm sáng làm vị có lạc → B1, B2, trưa thử nhanh lạc
  B7 âm tính); T4 theo từng vật BM.PRP.05; bộ mục theo **phiên bản của ngày đó** (bản 1 trước 08/10, 2 ngày 08/10, 3 từ
  09/10 — tờ tháng 9 không có ô NC-02); Ban ISO mẫu xem xét các tuần đã qua.
- **BM.08.02**: 2 phiếu sự cố sinh đúng luật từ lượt kiểm (lưới sàng không đạt, thùng bột quá hạn) — QC mẫu ghi xử lý,
  Ban ISO mẫu đóng sáng hôm sau.
- **BM.08.03** nhật ký cát: nhập + rang khô đưa dùng (máy chưa có cát), bổ sung mỗi 6 ngày rang (app tự đếm), vệ sinh
  thùng / khay thứ Bảy, thay cát khi đủ số ngày tối đa ở Setting. **BM.08.05**: giặt định kỳ mỗi tuần đúng ngày giặt ở
  Setting (trống = thứ Bảy), QC ký, Ban ISO xem tháng đã qua; danh mục vải trống thì khai 4 vải mẫu V01-A … V02-B.
- **BM.08.04 + sổ lưu mẫu**: lô của phiếu nhập kho **đã duyệt** trong kỳ chưa có phiếu: lấy mẫu lưu, QC kiểm (A theo gợi
  ý hồ sơ lô, B2 cân quanh khối lượng trên quy cách), Ban ISO duyệt — giờ đặt trước lúc thủ kho duyệt phiếu nhập (đúng
  luồng thật). Lô mà hồ sơ gợi ý Không đạt (vd sự cố chưa quyết định) thì bỏ, không bấm Đạt đè lên.
- **Không sinh**: sản lượng (báo mẻ, phiếu kho, nhập kho — chỉ đọc phiếu nhập để biết lô), tiếp nhận NL, kiểm xe, thiết
  bị đo (hạn đầu 31/10/2026), động vật gây hại, sổ ghi theo dòng, biên bản, kiểm nghiệm.
- Ghi qua đúng API của màn QC (dữ liệu mẫu qua mọi luật như QC bấm thật), rồi chỉnh giờ (bắt đầu / hoàn tất lượt, giờ
  từng ô, ký, duyệt) về đúng ngày, trong khung lượt. Mọi bản ghi của hai tài khoản mẫu `qc.mau@sx.local`,
  `iso.mau@sx.local` (không mật khẩu, tên "QC Mẫu", "Ban ISO Mẫu") — `xoa` xoá đúng theo hai tài khoản đó, kể cả dòng
  con, rồi xoá hai tài khoản. Từ D179 bản ghi không mang ghi chú "dữ liệu mẫu" (xem mục D179).
- Code: `sx/seed/du_lieu_mau.py` (không whitelist — chỉ chạy bằng `bench execute`). Không đổi DocType, không đổi JS:
  site thật **không cần** migrate / build gì. Test: `test-dulieumau.py`.

## Màn ISO riêng, xuất báo cáo Excel / PDF cho đoàn, bản scan tài liệu (D176)

**Lên main 10/10/2026 cùng đợt D171–D176.** Có DocType mới, ô mới → phải
`bench --site site1.local migrate`.

- **Màn ISO** (tab dưới 🛡️ ISO, `#/iso`) — Trưởng Ban ISO mở app là vào đây; quản lý cũng thấy. Tab: Tổng quan ·
  Xem xét tháng · Báo cáo · **Xuất báo cáo** · Hồ sơ đánh giá · Biên bản · Truy xuất · Tài liệu (sang thư viện). Các màn
  con dùng lại đúng màn cũ (một chỗ code, `sx/public/sx/views/iso.js`).
- **Màn QC giữ việc nhập liệu**: người có màn ISO không còn tab Xem xét / Truy xuất ở QC. Đường cũ `#/qc/attp`,
  `#/qc/review`, `#/qc/bienban/<x>`… (hộp nhắc, thẻ Tổng quan, trang đã đánh dấu) tự chuyển sang `#/iso/…`; người không
  có màn ISO (QLSX, QC mở biên bản phải ký) vẫn xem trong QC như cũ.
- **Xuất báo cáo cho đoàn kiểm tra** (`#/iso/xuat`): chọn biểu mẫu (theo nhóm của danh mục hồ sơ BM.01.04, ô tìm, chọn
  cả nhóm; mỗi biểu mẫu ghi sẽ ra tờ nào) + kỳ (chọn nhanh tháng / quý / năm, tối đa 24 tháng) + ghi chú đoàn → **Excel**
  hoặc **PDF**. Nội dung là chính bản in của từng biểu mẫu — cùng tờ trong gói zip (`qc_hoso._in`), không có bản số liệu
  thứ hai để lệch với giấy.
  - Excel: sheet **Mục lục** (kỳ, người xuất, ghi chú; mỗi biểu mẫu → các tờ, bấm sang sheet; kỳ trống / in lỗi ghi rõ)
    + mỗi tờ in một sheet dựng lại đúng bảng: ô gộp, tiêu đề đậm, ô chắc là số thì thành số; chữ "=…" giữ là chữ (không
    thành công thức trong Excel của đoàn); thiết lập in A4 ngang / dọc theo tờ.
  - PDF: một tệp — bìa mục lục có số trang + bookmark từng biểu mẫu; mỗi biểu mẫu dựng đúng khổ tờ in (A4 ngang / dọc,
    lề theo `@page`), bảng rộng thu nhỏ cho vừa. Dùng wkhtmltopdf của Frappe (như in PDF trên Desk) — máy chủ thiếu thì
    lần xuất PDF báo Lỗi kèm lý do, Excel vẫn xuất được.
  - Dựng **nền** (job hàng `long`): lần xuất hiện ngay ở "Các lần xuất" — Đang chờ / Đang tạo → Xong (**TẢI VỀ**) / Lỗi
    (lý do, LÀM LẠI). Hàng đợi máy chủ không chạy thì sau 20 giây có **CHẠY NGAY**. Một biểu mẫu in lỗi không làm hỏng cả
    tệp. Mỗi lần xuất được giữ lại (DocType `SX Xuat Bao Cao`): ai, lúc nào, kỳ, biểu mẫu, cho đoàn nào; xoá được (cả tệp).
  - Luật dựng ở `sx/qc/xuat_bao_cao.py` (hàm thuần), API `sx/api/qc_xuatbc.py` (Trưởng Ban ISO, quản lý).
- **Bản scan tài liệu** (thư viện `#/tailieu`): mỗi tài liệu có ô **bản scan bản gốc đã ký, đóng dấu** (PDF / ảnh
  ≤ 10 MB). Trưởng Ban ISO gắn / thay / bỏ ở chi tiết tài liệu (ghi người + giờ gắn); ai xem được tài liệu thì mở được bản
  scan. Tab Tất cả: đếm bản scan "đã có / cần có", lọc **Chưa có bản scan**, thẻ ghi có / chưa có. Ban hành bản mới thì
  bản scan cũ vào lịch sử cùng bản cũ (Ban ISO mở được), bản mới chờ scan mới; lịch sử không sửa tay được.
- Build **sx-139**. Deploy (cùng đợt D171–D176): `git pull` → `bench --site site1.local migrate` → `bench restart`.
- Test: `test-xuatbc.py` (Excel thật bằng openpyxl — máy test thiếu thì `pip install --user openpyxl`; PDF giả lập),
  `test-iso.mjs`, phần bản scan trong `test-tailieu.py` / `test-tailieu.mjs`.

## Sửa lỗi migrate ở patch d161 (D175)

- Patch `d161_rang_240_280` đổi công đoạn "9 Trộn" → "9 Nấu đường, trộn" bằng
  `frappe.rename_doc(..., ignore_permissions=True)`. Hàm `frappe.rename_doc` công khai của Frappe (v15, v16)
  **không có** tham số `ignore_permissions` (chỉ hàm bên trong `frappe.model.rename_doc` có), nên `bench migrate`
  **dừng ở patch d161** với `TypeError: rename_doc() got an unexpected keyword argument 'ignore_permissions'`.
  Đã bỏ tham số đó — migrate chạy bằng Administrator nên không cần; `force=True` giữ nguyên; tắt thông báo và việc
  dựng lại tìm kiếm (không đẩy việc vào hàng đợi giữa lúc migrate).
- Bài test cũ thay `frappe.rename_doc` bằng hàm giả nhận mọi tham số (`**k`) nên lỗi lọt qua. Hàm giả giờ có
  **đúng chữ ký v16** — truyền tham số lạ là test đỏ như trên site. Đã rà mọi lời gọi hàm Frappe / ERPNext trong app
  với chữ ký bản v16: chỉ có chỗ này sai.
- Lần migrate hỏng đã rollback patch d161 (Frappe chỉ ghi Patch Log khi patch chạy xong; patch chạy lại vô hại) nên
  chỉ cần: `git pull` → `bench --site site1.local migrate` → `bench restart`. Lần này chạy lại d161 rồi d162 … d169,
  đồng bộ fixtures và các hook sau migrate.
- Kiểm sau migrate (`bench --site site1.local console`):
  `frappe.db.exists("Patch Log", {"patch": "sx.patches.d169_bo_thau_rua_be"})` có;
  `frappe.db.exists("SX QC Cong Doan", "9 Nấu đường, trộn")` có (trừ khi site đã tự đặt tên khác cho công đoạn 9);
  `frappe.db.get_single_value("SX QC Setting", "rang_nhiet_min")` là 240 (hoặc số site đã tự chỉnh).

## Khung Biên bản — họp Ban ISO, xem xét lãnh đạo, đánh giá nội bộ, thẩm tra, HACCP, thu hồi, diễn tập (D174 — W45)

**Lên main 10/10/2026 cùng đợt D171–D176** (C22 định để sau đợt Orion kiểm tra lại; đưa lên sớm theo yêu cầu). Có DocType mới → phải `bench --site site1.local migrate`.

- **18 phiếu giấy là dữ liệu, không phải 18 màn**: `SX Mau Bien Ban` (phần + ô ký + vai lập / xem), seed
  `sx/qc/seed/bien_ban.json` (soạn từ `seed_bieu_mau_giay.json`), patch `d174_bien_ban` tạo mẫu còn thiếu (mẫu Ban ISO
  đã sửa trên Desk không đè). Kiểu phần: **Văn bản** (ô), **Bảng** (dòng in sẵn chỉ là gợi ý — sửa, thêm, xóa),
  **Danh sách kiểm** (câu in sẵn không sửa / bỏ được, kết luận ≤ 3 lựa chọn là nút), **Kéo dữ liệu** (bản chụp lúc lập),
  **Việc giao**. Hàm kéo / hàm tính là khóa cố định trong `sx/qc/bien_ban.py` (`NGUON`, `TINH`) — không chạy biểu thức.
- **Biên bản** `SX Bien Ban` (`BB-.YYYY.-.####`, số riêng theo mẫu: `01/BB-ISO`, `01/KHTHSP`, `01/2026`…): Nháp → Chờ ký
  → Đã ký đủ; người đang tới lượt ký **trả lại** (bắt ghi ý kiến) → sửa, gửi lại (chữ ký vòng trước, bản scan bỏ). Lúc
  lập, các phần của mẫu được chép vào biên bản — sửa mẫu không đổi biên bản cũ. Desk chỉ đọc; ký đủ là khóa (cả API).
- **Ký** (C23): theo thứ tự ô; ô "người lập" (Thư ký, Người lập, Chuyên gia), ô có vai (Trưởng Ban ISO = ISO Manager,
  Giám đốc = SX Quan Ly, QLSX, QC, Thủ kho, Hành chính), ô trưởng đoàn = người trưởng đoàn trong kế hoạch ĐGNB; **một
  người không ký hai ô**. **Ký tay** (in, ký, tải scan — chưa có scan thì không khóa): BM.02.01, 02.02 (Giám đốc gửi ra
  ngoài), BM.PRP.02 (nhà thầu), BM.03.04 khi tích "có đơn vị PCCC bên ngoài".
- **Kéo dữ liệu** (bản chụp, "Kéo lại" chỉ khi Nháp / Trả lại): sự cố, khiếu nại trong kỳ (từ sau biên bản cùng mẫu
  lần trước), BM.01.07 quá hạn / chờ kiểm tra, nhắc mức cao, việc giao chưa xong của biên bản trước (họp Ban ISO kèm
  hành động BM.01.10), BM.01.12 tháng trước (họp đầu tháng — tích ô), kết quả BM.01.09, thay đổi tài liệu, rủi ro cấp
  độ 1, kiểm nghiệm trong năm, công đoạn theo dây chuyền, oPRP hiện hành, diễn tập truy xuất, lô thu hồi (đã bán theo
  khách, đã thu về), dấu hiệu động vật theo trạm.
- **Việc giao**: ký đủ thì mỗi dòng (và mỗi ô hạn: thẩm tra lại, diễn tập lại, kiểm lại sau dịch vụ…) thành một
  `SX Viec Dinh Ky` "Một lần" (hạn, người, hồ sơ = số biên bản) → hộp nhắc sẵn có. Việc định kỳ năm có ô hồ sơ đúng mã
  biên bản đóng việc (BM.01.10, BM.01.09, BM.04.02, BM.03.04, BM.02.05, BM.14.01) tự ghi "đã làm" khi biên bản ký đủ.
- **Dòng Không phù hợp** (KPH / Không / Không đạt / cần điều chỉnh) → nút **LẬP BM.01.07** (nguồn theo mẫu: Đánh giá
  nội bộ, Thẩm tra — nguồn mới của BM.01.07 —, Xem xét của lãnh đạo, Khác), gắn ngược vào phiếu liên quan.
- **Đánh giá nội bộ**: BM.01.05 (chuyên gia chọn theo tài khoản + bộ phận công tác; chặn chuyên gia đánh giá bộ phận
  mình, Trưởng Ban ISO làm trưởng đoàn; Giám đốc ký = chỉ định trưởng đoàn) → BM.01.06 (chỉ chuyên gia của kế hoạch đã
  duyệt; "Chép câu hỏi từ đợt trước"; giấy không có ô ký — app cho chuyên gia ký xác nhận) → BM.01.08 tự gom Lưu ý →
  BM.01.09 tự đếm KPH / Lưu ý theo bộ phận. BM.04.02 lập từ BM.04.01 đã duyệt; BM.02.02 từ BM.02.01; BM.02.05 từ 02.03.
- **BM.HACCP.01**: chọn dây chuyền → kéo danh mục công đoạn. Patch thêm 4 công đoạn bột theo sơ đồ 11 công đoạn
  KH.HACCP.02 mục 5.5 (bột đậu xanh / đậu đen bán thành phẩm, lưu kho, xuất hàng) và đổi thứ tự 7 công đoạn cũ theo sơ
  đồ (chỉ khi thứ tự vẫn của D130). Mốc bánh = danh mục lúc migrate (coi như đã xác nhận giấy 22/9/2026, lưu ở
  `SX QC Setting.so_do_moc`); danh mục một dây chuyền đổi sau lần xác nhận → hộp nhắc. Bột chưa xác nhận → nhắc ngay.
- **Màn**: QC → Xem xét → **Biên bản** (`#/qc/bienban`); mọi vai: Tài liệu → "Chờ tôi ký" + tab Biên bản
  (`#/tailieu/bienban`). In chung `sx/qc/bien_ban.html` (đầu trang W42, "Ký trên phần mềm: Họ tên, giờ" / ô trống ký
  tay). Gói hồ sơ: mỗi biên bản ký đủ trong kỳ một tệp; BM.01.04 có 18 dòng mới.
- **Nhắc** (mảng mới "Biên bản" ở Tổng quan ATTP): biên bản chờ bạn ký, chờ ký quá 3 ngày, họp Ban ISO quá 7 ngày chưa
  có biên bản, sơ đồ dây chuyền phải xác nhận lại. Biên bản năm nhắc qua 6 việc định kỳ patch tạo theo Lịch biểu mẫu
  21/9/2026: xem xét lãnh đạo 31/12/2026, ĐGNB 30/11/2026, thẩm tra 15/12/2026, diễn tập PCCC 30/11/2026, diễn tập truy
  xuất 24/9/2027, QT.14 24/9/2027.
- **Dữ liệu cần nhập / kiểm sau migrate**: ô ký "Đội trưởng Đội PCCC cơ sở" (BM.03.04) giao vai Hành chính, "Thủ kho /
  Kế toán bán hàng" (BM.02.05) giao vai Thủ kho — đổi vai trên Desk (SX Mau Bien Ban) nếu người khác ký; vai lập họp Ban
  ISO = thành viên Ban ISO theo QĐ 21/9/2026 + Hành chính. Tên công đoạn bánh trên app khác tên trong KH.HACCP.01 mục
  5.5 (vd 11 "Ép khuôn" ↔ "Cán lại") — biên bản BM.HACCP.01 đầu tiên ghi "khác sơ đồ" rồi sửa qua BM.01.01.

## Danh mục có hạn, T4 theo vật, BM.01.04, đánh giá nhà cung cấp BM.07.01 (D173 — W44)

**Lên main 10/10/2026 cùng đợt D171–D176** (C22 định để sau đợt Orion kiểm tra lại; đưa lên sớm theo yêu cầu).

- **5 danh mục trên khung Sổ** (`sx/qc/seed/so.json`, patch `d173_danh_muc_ncc` tạo sổ còn thiếu):

  | Sổ | Ghi | Xác nhận | Xem | Hàm riêng / ghi chú |
  |---|---|---|---|---|
  | BM.PRP.04 hóa chất | Cơ điện | Trưởng Ban ISO ("duyệt") | QC, QC gói, QLSX | MSDS (tệp), hạn hồ sơ báo trước 30 ngày |
  | BM.PRP.05 kính, nhựa giòn | Cơ điện | Trưởng Ban ISO | QC, QC gói, QLSX | nối mục T4 lượt Tuần (dưới) |
  | BM.PRP.07 khám sức khỏe, tập huấn | Hành chính | — | **không ai khác** | `suc_khoe`: hạn khám lại = ngày khám + 12 tháng khi để trống; nhân viên chọn từ Employee (người đã nghỉ không có trong danh sách, hiện họ tên); **dữ liệu cá nhân** (`rieng_tu`): chỉ Hành chính, Trưởng Ban ISO, Giám đốc xem — hộp nhắc chung chỉ ghi số mục + ngày hạn, không ghi tên |
  | BM.05.01 bên quan tâm | Ban ISO, QLSX | Giám đốc ("phê duyệt") | — | bản in gom theo 4 nhóm (cột `nhom_theo`), đánh số lại trong nhóm |
  | BM.05.02 rủi ro | Ban ISO, QLSX | Giám đốc | — | `rr_abcd`: chọn A, B, C, D (1–4), app tính **RR = A + B + C + D**, cấp độ 1 = 12–16, 2 = 10–11, 3 ≤ 9 (ô gõ tay bị tính đè, phiếu ghi không cho nhập) |

  Việc định kỳ "xác định lại bên quan tâm, rủi ro" hằng năm, hạn **15/12/2026** (Lịch biểu mẫu: T12/26, cùng tháng xem
  xét lãnh đạo), nhắc trước 30 ngày. Khung Sổ thêm: `nhom_theo` (gom bản in theo cột Select), `rieng_tu`, Link
  `Employee`, cột app tính (`TINH_COT`). Chọn thiết bị (BM.06.05) giờ bỏ đúng thiết bị đã thanh lý (bộ lọc cũ không
  chạy vì thiếu ô).
- **T4 lượt Tuần theo vật**: danh mục BM.PRP.05 có vật đang dùng → mục T4 "Đèn, kính có bảo vệ" mở danh sách vật, QC
  tích ✓ Đạt / ✕ Không từng vật (Không đạt ghi lý do). Lưu vào bảng con `vat_kinh` (`SX QC Round Vat`: dòng danh mục,
  mã, tên chép lại lúc tích) qua `save_round` khóa `vat_kinh:<dòng>` (mỗi vật một giờ ghi — hai máy, ngoại tuyến không
  đè nhau); **T4 = Không đạt nếu có vật Không đạt, Đạt khi mọi vật Đạt**, server tính, ô T4 gửi thẳng bị bỏ qua. Hoàn
  tất: **mỗi vật Không đạt một phiếu sự cố** PRP. Tờ BM.08.01 ghi từng vật (Đ / K). Danh mục trống → T4 tích một lần
  như cũ.
- **BM.01.04 Danh mục hồ sơ** (= `SX Ho So Danh Muc`): thêm **thời gian lưu**, **người lưu** (Vị trí lưu dùng ô cũ);
  nút **🖨 IN BM.01.04** ở màn Hồ sơ đánh giá theo cột giấy (tên hồ sơ, ký hiệu, vị trí lưu, thời gian lưu, người lưu,
  ghi ở đâu app / giấy, ghi chú; dòng tiêu đề nhóm; ngày cập nhật; không ô ký như giấy). Tệp `00-MUC-LUC.html` của gói
  zip dùng chung mẫu (thêm cờ, hạn, đường dẫn trong gói); dòng BM.01.04 trong gói trỏ tới chính tệp mục lục. Patch
  thêm dòng hồ sơ còn thiếu của biểu mẫu W29–W44 và **điền thời gian lưu, người lưu theo BM.01.04 giấy 21/9/2026 vào
  dòng còn trống** (dòng Ban ISO đã ghi giữ nguyên). Biên bản huỷ mẫu, CV 21 chưa có trên giấy → Ban ISO tự điền.
- **BM.07.01 Phiếu đánh giá nhà cung cấp** — DocType `SX Danh Gia NCC` (`DGNCC-.YYYY.-.####`), thẻ **BM.07.01** trong
  màn Sổ (`#/so/BM.07.01`, màn `views/danhgiancc.js`; Mua hàng `Purchase User` giờ có tab Sổ):
  - **Phần A** 7 mục như giấy, **tự điền** từ hồ sơ NCC (Supplier → hồ sơ NCC): còn hạn → Có + số, ngày, hiệu lực;
    hết hạn / không có → Không; mục không áp dụng (theo loại 1 / 2, nhập khẩu / trong nước; cát rang chỉ hợp đồng +
    ĐKKD) → KAD khóa; mục 6 (đỗ, lạc, dầu) người chấm chọn. Mục 1–6 áp dụng mà không Có / hết hiệu lực → thiếu phần A.
  - **Phần B** chọn mức như giấy: I 10 / 5 / 0, II 10 / 5 / 0, III 10 / 4, IV 10 / 6 / 0, V 2 / 0 (theo mục A7). Đánh
    giá lại: **gợi ý điểm I** từ lô 12 tháng (BM.07.03 trên phiếu nhập mua / hoá đơn mua trừ kho + phiếu sự cố sau nhận
    gắn lô): 0 % → 10, < 10 % → 5, ≥ 10 % → 0.
  - **Kết luận app tính**: Chấp nhận = đủ A, 30–42, I ≥ 5; Xem xét = 20–29; Loại bỏ = < 20, I < 5 hoặc thiếu A.
  - **Luồng**: Mua hàng lập, chấm, gửi → vật tư loại 1: QC cùng chấm, ký → Giám đốc (SX Quan Ly) duyệt (phiếu Xem
    xét: chọn Chấp nhận / Không chấp nhận) hoặc trả lại kèm ý kiến. Người chấm không tự ký QC / tự duyệt. Duyệt Chấp
    nhận → **hạn đánh giá lại = ngày duyệt + 12 tháng**. Duyệt xong là khóa (cả Desk); Desk chỉ đọc.
  - **C26** (`sx/qc/ncc.py`): từ **ngày áp dụng** (SX QC Setting → Đánh giá nhà cung cấp; patch điền ngày triển khai),
    tích "Đã duyệt" NCC phải có phiếu BM.07.01 **Chấp nhận còn hạn**. NCC duyệt trước ngày đó không bị chặn, chỉ nhắc
    đánh giá lại (hạn lần đầu ở Setting, mặc định **31/12/2026** — Lịch: T12/26). Mua của NCC chưa duyệt vẫn chỉ cảnh báo.
  - **Nhắc** (mảng Nhà cung cấp): quá / sắp đến hạn đánh giá lại (30 ngày), NCC duyệt trước C26 chưa có phiếu, phiếu
    Chấp nhận chưa vào BM.07.02, phiếu Loại bỏ mà NCC vẫn đang duyệt, phiếu chờ QC ký / chờ Giám đốc duyệt.
  - **In** `sx/qc/bm0701.html` theo giấy lần BH 02 (ô ☑, điểm ở dòng mức đã chọn, ba ô "Ký trên phần mềm"); gói hồ sơ
    zip: mỗi phiếu đã duyệt trong kỳ một tệp.
- **Mặc định đã chọn (§5 chưa trả lời)**: hạn xem xét BM.05.01 / 05.02 theo Lịch biểu mẫu (T12/2026), không theo
  "tháng 3" của bản tóm tắt; PRP.04 / PRP.05 do Trưởng Ban ISO duyệt từng dòng; BM.05.01 thêm cột app "cách đáp ứng";
  BM.05.02 thêm cột "loại" (hoạt động / bối cảnh bên ngoài / nội bộ); phân loại BM.07.01 gợi ý từ loại NCC (nguyên
  liệu, phụ gia, bao bì tiếp xúc, cát rang → loại 1); "Mã NCC trên phần mềm" = mã Supplier (NCC phải có trên hệ thống,
  chưa tích Đã duyệt, trước khi đánh giá); lô Cách ly không tính là không đạt khi gợi ý điểm I (ghi riêng trong gợi ý).
- Build **sx-137**. Deploy: `git pull` → `bench --site site1.local migrate` → `bench restart`.

## Sổ ghi theo dòng: BM.06.05, BM.PRP.06, BM.03.01, BM.03.02, BM.03.03 (D172 — W43)

**Lên main 10/10/2026 cùng đợt D171–D176** (C22 định để sau đợt Orion kiểm tra lại; đưa lên sớm theo yêu cầu). Một khung chung cho các sổ giấy "mỗi lần một dòng" —
thêm sổ mới chỉ khai định nghĩa (Desk → `SX So`), không sửa code màn hình.

- **Định nghĩa sổ** `SX So` (`field:ma`): mã, tên, kiểu **Ghi theo dòng** (sổ sự kiện) / **Danh mục** (mỗi dòng một
  đối tượng), mảng ở Tổng quan ATTP (`mang`), cột (`SX So Cot`: khóa, nhãn, kiểu Data / Date / Datetime / Time / Int /
  Float / Select / MultiSelect / Check / Text / Link / Attach / User, lựa chọn, bắt buộc, cột hạn + báo trước, hiện ở
  danh sách), vai ghi / xác nhận / chỉ xem / xem xét cuối tháng (Table MultiSelect role), nhãn bước xác nhận, xem xét
  cuối tháng, nhắc khi quá N ngày không ghi, dòng hướng dẫn in đầu sổ, hàm riêng `tinh_toan` (khóa có tên trong code,
  không chạy biểu thức người gõ). Controller chặn định nghĩa sai (khóa có dấu / trùng, Select không lựa chọn, Link
  ngoài danh sách cho phép, cột hạn không phải ngày) và chặn bỏ / đổi khóa cột đã có dữ liệu.
- **Dòng sổ** `SX So Dong` (`SOD-.YYYY.-.#####`): dữ liệu JSON kiểm theo cột (đúng kiểu, đủ ô bắt buộc — ô tích bắt
  buộc là phải tích, đúng lựa chọn, không nhận khóa lạ), tóm tắt + hạn gần nhất tự lập; người ghi + giờ, xác nhận
  (người + giờ + ý kiến, C23), lịch sử sửa `SX So Dong Sua` (trước / sau, nối thêm). **Ghi theo dòng**: người ghi sửa
  trong ngày khi chưa xác nhận, xác nhận xong là khóa; ghi nhầm → Ngừng có lý do (người ghi trong ngày, hoặc Trưởng
  Ban ISO), dòng vẫn trên sổ, bản in gạch. **Danh mục**: người có quyền ghi sửa được, mọi lần sửa có vết; dòng đã xác
  nhận bị sửa thì về chờ xác nhận lại; bỏ = Ngừng, không xóa. Người xác nhận không phải người ghi / người sửa gần nhất.
  Trạng thái, người ký chỉ đổi qua app — Desk chỉ đọc. Xem xét cuối tháng: `SX So Xem` (mỗi lần bấm một bản ghi);
  dòng ghi bù sau lần xem → tháng đó lại chờ xem.
- **Quyền**: theo định nghĩa sổ cộng siêu quyền; Trưởng Ban ISO xem mọi sổ, xem xét tháng mọi sổ có xem xét. Tab
  **📒 Sổ** (`#/so`, `#/so/<mã>`) có trong `ROLE_VIEWS` của mọi vai (đứng ngay trước Tài liệu), nhưng chỉ hiện với
  người được giao ít nhất một sổ (`sx.qc.so.co_so` — trang `/sx` và `get_boot` hỏi một lần). Cơ điện, Hành chính, Bảo
  vệ mở app vào Sổ (C24). QC vào qua ô **📒 Sổ khác** ở màn QC Hôm nay.
- **Màn** `#/so`: danh sách sổ mình có quyền (dòng tháng này / đang dùng, chờ xác nhận, hạn, tháng chưa xem, BM.06.05:
  thiết bị chờ kiểm lại, máy quá hạn bảo dưỡng). `#/so/<mã>`: tháng ◀ ▶ (Ghi theo dòng) hoặc "hiện cả dòng đã ngừng"
  (Danh mục), tìm không dấu, **+ GHI DÒNG** — phiếu sinh từ cột (ô chữ, giờ, tích, chọn, bàn số của `qcui.js`; nhiều
  lựa chọn bấm chip; Link / User chọn từ danh sách server lọc sẵn), bấm dòng → chi tiết, SỬA, ✓ XÁC NHẬN, NGỪNG DÒNG,
  tải bản ký tay (scan) / tệp kèm (tệp riêng tư, tải qua `sx.api.qc_so.tep` có kiểm quyền), lịch sử sửa; **ĐÃ XEM
  THÁNG**; **🖨 IN SỔ** — `sx/qc/so.html`: đầu trang chung (W42), dòng hướng dẫn, cột như giấy (ô nhiều lựa chọn ≤ 12
  mục vẽ thành lưới — 12 tháng kế hoạch BM.03.03), ô xác nhận "Ký trên phần mềm: Họ tên, giờ", khối xem xét cuối tháng.
- **5 sổ** (`sx/qc/seed/so.json`, patch `d172_so` chỉ tạo sổ còn thiếu — không đè định nghĩa Ban ISO đã sửa trên
  site; tự gọi `dam_bao_role` trước vì role C24 do after_migrate tạo SAU patch):

  | Sổ | Kiểu | Ghi | Xác nhận | Xem xét tháng | Ghi chú |
  |---|---|---|---|---|---|
  | BM.06.05 bảo dưỡng, sửa chữa | Ghi theo dòng | Cơ điện | QC, QC đóng gói ("QC kiểm trước chạy") | Trưởng Cơ điện (SX Co Dien), QLSX, ISO | mảng Thiết bị đo; QLSX xem |
  | BM.PRP.06 khách, nhà thầu | Ghi theo dòng | Bảo vệ, QLSX | — | Trưởng Ban ISO | khách khai sức khỏe = ô tích bắt buộc |
  | BM.03.01 thiết bị PCCC | Danh mục | Hành chính, Cơ điện | — | — | + cột app: ngày kiểm gần nhất, hạn kiểm / nạp (báo trước 30 ngày), số tem / giấy |
  | BM.03.02 dịch bệnh | Ghi theo dòng | Hành chính | — | Trưởng Ban ISO | ghi khi phát sinh |
  | BM.03.03 kiểm định an toàn | Danh mục | Hành chính, QLSX | — | — | 12 cột tháng → ô nhiều lựa chọn; + cột app như BM.03.01 |

  Cột "QC kiểm trước chạy (ký)" của BM.06.05 thành **bước xác nhận**; cột "TT" của sổ giấy là số thứ tự bản in; giờ
  dừng / bàn giao / vào / ra là ô giờ.
- **BM.06.05 + danh mục thiết bị BM.06.01** (hàm riêng `bao_duong`): `SX Thiet Bi Do` thêm loại **Thiết bị sản xuất**
  (BM.06.01 là "Danh mục thiết bị sản xuất và thiết bị đo") — không hiệu chuẩn, không hạn kiểm / quá hạn / sự cố; chu
  kỳ của máy là chu kỳ **bảo dưỡng** (trống = 6 tháng, QT.06). Patch tạo sẵn 3 máy có mã trong BM.06.01 (máy rang M1
  TBSX-2024-00003, M2 TBSX-2024-00002, máy rang lạc TBSX-2026-00001); máy chưa cấp mã (M3, máy hút ẩm…) QC / Ban ISO
  khai ở màn Thiết bị đo. Cột "Thiết bị" chọn từ danh mục; cột "Cần hiệu chuẩn / kiểm lại" chọn **thiết bị đo** (đồng
  hồ nhiệt, nam châm, lưới) — bản in ghi kèm BM.06.02 / 06.03 / 06.04; sửa chính một thiết bị đo mà chưa chọn thì app tự
  điền. Có thiết bị phải kiểm lại mà **chưa có phiếu kiểm từ ngày sửa** → nhắc mức **cao** ở mảng Thiết bị đo (QT.06:
  kiểm lại trước khi dùng) tới khi ghi phiếu BM.06.02–04; QC vẫn xác nhận được máy (màn báo kèm). Máy sản xuất quá chu kỳ
  chưa có dòng "Bảo dưỡng" (mốc: lần bảo dưỡng gần nhất, chưa có thì ngày khai máy) → nhắc. Màn Thiết bị đo hiện thẻ
  máy với hạn bảo dưỡng + nút SỔ BẢO DƯỠNG; bản in BM.06.01 có cả máy.
- **Nhắc** (mảng theo `mang` của sổ; thẻ mới **Sổ khác** ở Tổng quan ATTP cho sổ chung): cột hạn đã quá / còn ≤ số
  ngày báo trước; quá N ngày không ghi (sổ có đặt N — 5 sổ đầu đều 0, ghi khi phát sinh); dòng chờ xác nhận quá 2
  ngày; tháng đã qua ngày 5 chưa xem xét. Gói hồ sơ cho đoàn đánh giá (W27): mỗi sổ có trong `BIEU_MAU` (Select +
  patch thêm dòng danh mục hồ sơ), sổ Ghi theo dòng in theo tháng có dòng, Danh mục in bản hiện hành.
- **Giấy chưa có** (Ban ISO bổ sung mẫu khi sửa đổi): BM.03.01, BM.03.03 cột Ngày kiểm gần nhất, Hạn kiểm / nạp tiếp,
  Số tem / giấy kiểm định; BM.06.05 ghi rõ thiết bị đo phải kiểm lại (giấy chỉ ghi số BM). Mẫu BM.06.05 ghi người xem xét
  cuối tháng là Trưởng bộ phận Cơ điện, Lịch biểu mẫu ghi QLSX — app cho cả hai (bỏ bớt ở "Vai xem xét cuối tháng").
- Build **sx-136**. Deploy: `git pull` → `bench --site site1.local migrate` → `bench restart`.

## Thư viện tài liệu: đề nghị BM.01.01, đợt ban hành, xác nhận đã đọc, BM.01.02 / 01.03 / 01.13 (D171 — W42)

**Lên main 10/10/2026 cùng đợt D171–D176** (C22 định để sau đợt Orion kiểm tra lại; đưa lên sớm theo yêu cầu). Thay sổ đăng ký Excel, thư mục bản mềm, phát bản giấy, ký
nhận giấy. Căn cứ QT.01 phần kiểm soát tài liệu; QĐ ban hành 21/9/2026 (Phụ lục 1, Phụ lục 3).

- **Màn `#/tailieu`** (tab 📚 Tài liệu, cuối thanh dưới; lối vào thêm ở tab Xem xét của QC). Mọi vai có tài khoản app
  vào được: thêm `tailieu` vào `ROLE_VIEWS` mọi vai + `MOI_VIEW`; Mua hàng / Kinh doanh (role chuẩn `Purchase User`,
  `Sales User`) và Thủ kho NL (`Warehouse`) chỉ có tab này. Vai mới (C24): `SX Co Dien`, `SX Hanh Chinh`, `SX Bao Ve`
  (desk 0), gán được ở màn Người dùng.
  - **Của tôi**: "Cần đọc" trên cùng — 📄 MỞ ĐỌC (thẻ `<a>` trỏ thẳng tệp, mở tab mới) ghi giờ mở; xong mới bật
    **ĐÃ ĐỌC, HIỂU** (C28, thay ký nhận giấy). Dưới là tài liệu phân phối cho vai mình theo nhóm, ô tìm mã / tên / mã
    biểu mẫu; biểu mẫu có màn app → ✍ GHI TRÊN APP. QC mở HD.08.01 trong 2 lần bấm.
  - **Tất cả** (Ban ISO, siêu quyền): mọi trạng thái, nội bộ / bên ngoài, các lần ban hành trước (PDF cũ); sửa tên,
    nơi nhận, biểu mẫu kèm, "phải xác nhận đọc"; thêm tài liệu bên ngoài; ✓ ĐÃ SOÁT XÉT (BM.01.03); in BM.01.02, 01.03.
  - **Đề nghị** BM.01.01 (`SX De Nghi Tai Lieu`, `DNTL-.YYYY.-.###`): SX Quan Ly, ISO, QLSX, QC, QC đóng gói, Cơ điện,
    Hành chính lập → **ký gửi** → Trưởng Ban ISO xem xét (đồng ý / trả lại có lý do) → Giám đốc (SX Quan Ly) duyệt.
    Người đề nghị không tự duyệt; đã gửi chỉ sửa khi bị trả lại; đã duyệt / hủy là khóa; trạng thái không sửa được
    trên Desk. Ký điện tử (C23) = người + giờ + chức danh; nhật ký nối thêm, không sửa đè; in BM.01.01 có
    "Ký trên phần mềm: Họ tên, dd/mm/yyyy hh:mm".
  - **Ban hành** (`SX Dot Ban Hanh`, `DBH-.YYYY.-.##` = QĐ + Phụ lục 1): lập đợt, KÉO ĐỀ NGHỊ ĐÃ DUYỆT, thêm tài liệu
    (mới / sửa đổi / ban hành lại / hủy bỏ / giữ nguyên), tải PDF đã ký từng dòng, tải QĐ đã ký (scan), **BAN HÀNH**
    (Trưởng Ban ISO / Giám đốc): kiểm số QĐ, QĐ scan, PDF từng dòng nội bộ; rồi trong một giao dịch: bản cũ vào lịch
    sử (hết hiệu lực từ ngày hiệu lực của đợt), bản mới Hiện hành, Hủy bỏ → Hết hiệu lực, tài liệu mới được tạo (nơi
    nhận theo dòng); yêu cầu đọc cho người thuộc nơi nhận; đợt khóa (chỉ thêm hồ sơ: biên bản phổ biến có chữ ký…).
    Tiến độ đọc x/y, người chưa đọc; in **BM.01.13** (đọc trên phần mềm có giờ, chưa đọc / không tài khoản → ô ký tay).
- **DocType** (module QC): `SX Tai Lieu` (+ bảng `SX Tai Lieu Bieu Mau`, `… Tep`, `… Noi Nhan`, `… Lan`), `SX Noi Nhan`
  (+ `SX Noi Nhan Vai`), `SX De Nghi Tai Lieu`, `SX Dot Ban Hanh` (+ `SX Dot Ban Hanh Muc`), `SX Tai Lieu Doc`. Bản
  Hiện hành / Hết hiệu lực: lần BH, ngày, PDF, trạng thái, đợt, lịch sử chỉ đổi qua ban hành (cờ `frappe.flags`), kể
  cả trên Desk. Xác nhận đọc đã bấm: không sửa, không xóa. Mã duy nhất trong các tài liệu có mã.
- **Quyền xem (C27)**: người thường thấy tài liệu Hiện hành phân phối cho nơi nhận của mình (theo role của nơi nhận;
  "Toàn bộ người lao động" = mọi tài khoản app → Chính sách ATTP); Ban ISO, siêu quyền thấy hết, cả bản cũ. Tệp là tệp
  riêng tư, tải qua `sx.api.qc_tailieu.tai_tep` (GET, kiểm quyền) — `mo` (POST) ghi giờ mở.
- **Nạp bộ tài liệu (một lần)** — Tài liệu → Ban hành → 📦 NẠP BỘ: (1) NẠP DANH MỤC — bộ đi kèm app, `sx/qc/seed/`
  (D180; trước đó phải chọn 3 tệp `seed_*.json`); (2) chọn `tai_lieu_pdf.zip` (không cần giải nén — D180) hoặc các PDF,
  PNG → app khớp tên, tải (≤ 10 MB, kiểm chữ ký đầu tệp, bỏ qua tệp đã có). Tạo 79 tài liệu sổ đăng ký
  + PLK, BCSX ("Biểu mẫu trên phần mềm", C25) + 21 tài liệu bên ngoài (mã = số hiệu, nhóm A/B/C, soát xét 21/9/2026),
  10 nơi nhận theo Phụ lục 3, đợt 21/9/2026 "Đã ban hành" (không tạo yêu cầu đọc — đã phổ biến giấy 22/9; bật được),
  4 hồ sơ của đợt, hồ sơ vận hành trước audit 17/9 vào danh mục hồ sơ. Chạy lại không nhân đôi, không đè chỗ Ban ISO
  đã sửa (phân phối…). Ghi sổ, Vào hộp không có trong Phụ lục 3: chỉ thấy Chính sách ATTP tới khi Ban ISO phân phối
  thêm.
- **Đầu trang in chung**: `sx/qc/_dau_trang.html` (macro) + `sx/qc/mau_in.py` (`sx_dau_trang`, đăng ký Jinja ở
  `hooks.py`) — khối 3 cột như giấy: tên công ty (SX QC Setting → "Tên công ty trên đầu trang in", trống = CÔNG TY CỔ
  PHẦN HOÀNG GIANG) · tên biểu mẫu · mã / kèm / lần BH / ngày BH lấy từ thư viện (mã biểu mẫu nằm trong tài liệu khác:
  BM.08.05 → HD.08.02). Thay dòng `.ma` của mọi mẫu `sx/qc/*.html` và `dien_tap.html`; thư viện chưa có mã thì in lần BH
  ghi sẵn trước đây (hoặc chấm để ghi tay).
- **Nhắc** (mảng mới "Tài liệu" ở Tổng quan ATTP, route `#/tailieu`): đợt quá 7 ngày còn người chưa xác nhận đọc (theo
  đợt), đề nghị chờ xem xét / duyệt quá 7 ngày, tài liệu bên ngoài quá 12 tháng chưa soát xét, đợt nháp thiếu PDF.
  "Cần đọc" của từng người ở đầu màn Tài liệu. Không gửi email / Zalo (C29).
- Danh mục hồ sơ: thêm BM.01.02, BM.01.03, BM.01.13 (`BIEU_MAU` + Select; patch `d171_thu_vien_tai_lieu` thêm 3 dòng
  app lập) — gói zip có danh mục lúc tải và BM.01.13 của các đợt trong kỳ.
- Build **sx-135**. Deploy: `git pull` → `bench --site site1.local migrate` → `bench restart`; rồi Ban ISO
  nạp bộ tài liệu.

## Báo cáo tháng là BM.01.12 "Báo cáo phân tích dữ liệu tháng" (D170 — W41)

- Bản in báo cáo tháng (`sx.api.qc_baocao.in_bao_cao`) và màn `#/qc/baocao` đổi tiêu đề "Báo cáo an toàn thực phẩm
  tháng" / "Báo cáo ATTP tháng" thành **"Báo cáo phân tích dữ liệu tháng MM/YYYY"**; dòng mã in **"BM.01.12 · Lần BH
  01 · QT.01 mục 5.7"** — ghi cứng tới khi có đầu trang chung (W42) thì thay. Ô ký như giấy: **Trưởng Ban ISO (lập)**,
  **Giám đốc (đã xem)**. Nội dung, số liệu không đổi.
- Build **sx-134**. Không cần migrate (chỉ template, JS) — `bench restart` hoặc tải lại trang.

## Nước tại vòi, không bể; T10 khóa kho, tủ hóa chất (D169 — W39)

- Nước máy lấy thẳng tại vòi, không có bể chứa (PRP lần BH 02, SSOP 1). BM.08.01 lượt tuần: **T1** "Nước tại vòi
  trong, không mùi; vòi, ống không rò" (thay "Bể nước sạch, có nắp"), **T10** "Khóa kho, tủ hóa chất ngoài giờ" (thay
  "Khoá cửa, kho"). Giữ fieldname `t1_be_nuoc`, `t10_khoa` — phiếu cũ đọc nguyên, in ra chữ mới; nhãn Desk sinh lại.
- Patch `d169_bo_thau_rua_be`: việc định kỳ **thau rửa bể** (nếu site có khai) → **Ngừng** (`ngung=1`), không xoá —
  lần đã làm vẫn là hồ sơ. Nhận theo tên, không dấu: có thau / súc / rửa / vệ sinh và "bể", "bể nước", "bể chứa",
  "bồn nước"; không đụng bể ngâm, nước thải, bể phốt, bồn rửa tay. Migrate in ra việc nào đã ngừng; ngừng nhầm thì
  bỏ tích Ngừng ở màn Việc định kỳ.
- Cần `bench --site site1.local migrate` (nhãn, patch) rồi `bench restart`.

## Lưu bột, mối hàn túi: oPRP → PRP; rang lạc oPRP-7 (D168 — W38)

- Quyết định 09/10/2026: bánh chỉ còn **oPRP-1, oPRP-2** (số 3, 4 để trống); bột **oPRP-5 … oPRP-9**. Lưu bột 2 ngày
  và mối hàn túi, nắp hộp bột là **PRP**.
- BM.08.01: bước **8 Kho bột** và **12 Đóng gói** bỏ nhãn oPRP-3 / oPRP-4 (màn QC, tờ in, nhãn Desk sinh lại). Các mục
  thùng bột quá 2 ngày / hở nắp, mối hàn túi kín, B4 mối hàn túi 40 g, B8 nhiệt độ hàn khai `loai="PRP"` → lỗi ghi
  **sự cố PRP** (không mã oPRP); khối lượng tịnh, nhãn HSD (bước 12) → **Khác**. Rang lạc B2a/B2b/B2c → **oPRP-7**
  (`OPRP_NHIET`); `OPRP_GOI` bỏ.
- Mục kiểm, tần suất, ngưỡng không đổi; rây < 0,2 mm mỗi lượt giữ nguyên. Phiếu sự cố cũ giữ loại / mã đã ghi.
- Việc giao ghi "Khác"; làm theo §3 (lưu bột, mối hàn **là PRP**) nên ghi loại PRP — Select loại sự cố đã có PRP,
  cùng cách thùng ủ, vải ủ (D129).
- Cần `bench --site site1.local migrate` (nhãn bước, mô tả trường) rồi `bench restart`.

## In Sổ lưu mẫu SLM và sổ tiếp nhận BM.07.03 theo tháng; vào gói hồ sơ (D167 — W36)

- **Sổ lưu mẫu SLM** (lần BH 02, 21/9/2026) — `sx.api.qc.in_so_luu_mau(thang)`, A4 ngang, đúng 14 cột giấy: sản phẩm /
  vị, quy cách (dòng đầu ô Quy cách của bộ tự công bố), NSX, số lô (= HSD), ngày lưu, số lượng, vị trí, người lưu, ngày
  hủy dự kiến, tình trạng sử dụng mẫu, ngày hủy, người hủy, Trưởng Ban ISO xác nhận. Bảng 1: mẫu **lấy trong tháng** —
  mọi trạng thái (đang lưu, chờ huỷ, đã lấy ra "Lấy ra ngày: lý do", đang giữ "GIỮ — chưa hủy (lý do)"). Bảng 2: mẫu
  tháng trước **huỷ / lấy ra trong tháng**. Huỷ qua đợt: người hủy = QC đề xuất đợt (QĐ.01 mục 5.5: QC huỷ), xác nhận =
  Trưởng Ban ISO xác nhận đợt. Nút in: màn Lưu mẫu (ô chọn tháng), màn Xem xét tháng.
- **Sổ BM.07.03** (lần sửa đổi 01) — `sx.api.qc_tiepnhan.in_bm0703(thang)`, A4 ngang, đúng 12 cột giấy, **một dòng mỗi
  lô** từ phần QC của phiếu nhập mua / hoá đơn mua có trừ kho **đã duyệt** (dòng có kết luận tiếp nhận): ngày, vật tư,
  NCC, số lô NCC, ĐVT, số lượng, NSX / HSD (theo lô), COA lô / KN năm (ô Giấy tờ lô), nội dung kiểm (cảm quan,
  aflatoxin…), kết luận, người kiểm, ghi chú / xử lý (kho cách ly, phiếu sự cố, xe không đạt). Nút in: màn Tiếp nhận NL
  (ô chọn tháng), màn Xem xét tháng.
- Danh mục hồ sơ: thêm `SLM`, `BM.07.03` vào `BIEU_MAU` + Select của `SX Ho So Danh Muc`; patch
  `d167_ho_so_slm_bm0703` thêm hai dòng (app lập) nếu chưa có → gói zip có bản in từng tháng của kỳ.
- Cần `bench --site site1.local migrate` (Select mới, patch) rồi `bench restart`.

## Kiểm nghiệm nước, nguyên liệu, bao bì, thẩm tra vải ủ theo KH.KN.01; việc định kỳ 2 năm (D166 — W35)

- **Việc kiểm nghiệm định kỳ** = việc định kỳ (`SX Viec Dinh Ky`) có ô mới **"Kiểm nghiệm KH.KN.01 — mẫu của"** (Nước /
  Nguyên liệu / Khác). Patch `d166_viec_kiem_nghiem` tạo nếu chưa có (so theo tên, bỏ qua hoa thường / khoảng trắng)
  theo **KH.KN.01 lần BH 01**: nước sản xuất (mẫu nước tại vòi, QCVN 01-1:2024/BYT) — năm; đỗ xanh nhập khẩu (mẫu gộp
  ≥ 10 bao: aflatoxin B1, tổng, độ ẩm, kim loại nặng, BVTV, phosphine, ochratoxin A) — năm; lạc nhân (aflatoxin) — năm;
  dầu thực vật (peroxide, acid) — năm; thôi nhiễm bao bì tiếp xúc (QCVN 12-1/12-3) — **2 năm**; thẩm tra vải ủ (nấm
  men, nấm mốc bột sau nghiền, HD.08.02 mục 9) — 3 việc *Một lần* hạn 31/10, 30/11, 31/12/2026. Hạn lần đầu của việc
  năm = hạn đầu kiểm nghiệm ở SX QC Setting (KH.KN.01: "lần gửi mẫu đầu tiên trước 31/10/2026"); bao bì chưa biết lần
  gần nhất → **để trống**.
- Khác danh sách giao việc (theo KH.KN.01): nước ghi "nước sản xuất" (mẫu tại vòi); đỗ xanh nhập khẩu đủ chỉ tiêu của
  KH.KN.01; lạc nhân và dầu thực vật là **hai việc riêng** (chỉ tiêu khác nhau).
- **Màn Kiểm nghiệm** thêm khối **Nước · nguyên liệu · khác (KH.KN.01)**: trạng thái, tần suất, hạn, chỉ tiêu, phiếu gần
  nhất; **GỬI MẪU** gắn việc (mẫu của lấy theo việc, chỉ tiêu điền sẵn) → app ghi **lần làm** của việc (ngày gửi, phiếu)
  và dời hạn sang kỳ sau tính từ hạn cũ (chưa đặt hạn → từ ngày gửi); việc *Một lần* thì ngừng. Xoá phiếu (ghi nhầm) /
  đổi việc của phiếu → lần làm bỏ theo, hạn trả lại. Chờ kết quả → **GHI KẾT QUẢ**; Không đạt → phiếu sự cố nói tên việc.
  Bản in KH.KN.01 thêm bảng các việc này đúng cột giấy (đối tượng, chỉ tiêu, tần suất, căn cứ, gửi gần nhất, kết quả, lần
  kế tiếp).
- **Việc định kỳ**: thêm chu kỳ **2 năm**; **hạn để trống được** khi chưa biết → hiện "Chưa đặt hạn", hộp nhắc nói "N
  việc chưa đặt hạn" (không im lặng). Việc kiểm nghiệm không bấm "Đã làm" ở màn Việc định kỳ — nút chuyển sang màn
  Kiểm nghiệm (phiếu gửi mẫu là bằng chứng).
- **Hộp nhắc**: việc kiểm nghiệm vào mảng **Kiểm nghiệm** (Tổng quan ATTP): quá hạn gửi mẫu — mức cao; đến hạn trong số
  ngày nhắc trước (30); chưa đặt hạn. Thẻ "Việc định kỳ" không đếm việc kiểm nghiệm nữa.
- Cần `bench --site site1.local migrate` (ô mới, patch) rồi `bench restart`.

## Kiểm xe BM.09.01: năm mục QT.09, QC kiểm ngẫu nhiên, Trưởng Ban ISO xem tháng (D165 — W34)

- **Năm mục** theo QT.09 lần BH 01 mục 5.2, đúng cột giấy: *Sạch khô · Mùi · Kín/che · Hàng chung · Sàn* (mỗi mục có
  dòng yêu cầu 5.1 bên dưới), thêm ô **Đơn vị vận chuyển**, ô tài xế đổi thành **Lái xe (ký xác nhận)**, ô ghi chú thành
  **Xử lý / ghi chú kiểm xe**. Ghi trên hoá đơn bán trừ kho / phiếu nhập mua như D139. Duyệt chứng từ còn đòi **tên lái
  xe**; xe nhận nguyên liệu **Không đạt** phải ghi **xử lý** mới duyệt được (giấy: "K ở bất kỳ mục nào: ghi xử lý").
- **Phiên bản bộ mục** như `muc.py` (ô ẩn `custom_xe_phien_ban`): chuyến ghi trước D165 giữ **bốn mục cũ** (patch
  `d165_kiem_xe_phien_ban` đánh dấu phiên bản 1) — Desk hiện bốn ô cũ, tờ in in bảng riêng "bộ mục cũ". Chứng từ mới →
  năm mục.
- **Chép chứng từ (Duplicate) không mang kết quả kiểm xe theo**: mọi ô kiểm xe `no_copy` — chuyến mới phải kiểm lại xe
  (trước đây chép hoá đơn tuần trước là có sẵn "Đạt" + người kiểm). *Amend* vẫn giữ (cùng chuyến).
- **QC kiểm ngẫu nhiên ≥ 1 chuyến/tuần** (QT.09 mục 4): màn QC → Hôm nay → **🚚 Kiểm xe** (`#/qc/kiemxe`): mỗi tuần thứ
  Hai – Chủ nhật một dòng (vàng: tuần này chưa chuyến nào QC kiểm; đỏ: tuần đã hết mà không chuyến nào); các chuyến
  trong tháng; mở chuyến → xem năm mục người kiểm ghi, hàng + HSD → **QC ĐÃ KIỂM XE NÀY** (ô *QC kiểm* = người + giờ,
  kèm nhận xét). Chỉ chuyến trong **2 ngày** kể từ ngày chuyến (kiểm lúc xếp / nhận hàng — không ký bù chuyến tuần
  trước để xoá nhắc). Đóng dấu nhầm: người đóng dấu bỏ được trong ngày, Ban ISO bỏ được khi tháng chưa xem. Xe nguyên
  liệu: QC ghi kiểm xe trên màn **Tiếp nhận NL** là tính luôn *QC kiểm*.
- **Hộp nhắc**: "Tuần này N chuyến hàng, chưa chuyến nào QC kiểm xe"; tuần trước đã lỡ thì nhắc tới hết tuần này;
  "Kiểm xe BM.09.01 tháng MM chưa được Trưởng Ban ISO xem" (sau ngày 5 tháng sau). Tổng quan ATTP thêm mảng **Kiểm tra
  xe** (số tuần đã hết có QC kiểm / số tuần có chuyến, chuyến, xe không đạt); danh mục hồ sơ BM.09.01 lấy cờ từ mảng này.
- **Trưởng Ban ISO**: nút **ĐÃ XEM THÁNG** cuối màn Kiểm xe — ký mọi chuyến **đã duyệt** của tháng; chuyến duyệt sau đó
  làm tháng hiện lại "chưa xem". Dấu QC kiểm và dấu xem tháng là ô chỉ đọc, ghi được sau duyệt; ghi bằng
  `db.set_value` (không chạy lại luật hoá đơn; `modified` đổi để Desk đang mở bản cũ không lưu đè).
- **Bản in BM.09.01** (nút trên màn Kiểm xe và ở Xem xét tháng, gói hồ sơ zip): đúng cột giấy *Ngày · Biển số · Đơn vị VC
  · Hàng, số lượng, HSD · 5 mục (Đ/K) · Đạt · Xử lý · Người kiểm · Lái xe ký*; dòng *QC kiểm* ghi dưới người kiểm; chỉ
  chuyến đã duyệt; chân tờ: Trưởng Ban ISO xem từng tháng.
- Cần `bench --site site1.local migrate` (ô mới, patch) rồi `bench restart`.

## Nhật ký cát mỗi việc một dòng; rework thêm ô QLSX, giờ (D164 — W32)

- **Nhật ký cát BM.08.03** theo HD.08.03 (viết lại 07/10): bỏ "mỗi ngày có rang một dòng", giờ là **mỗi việc một
  dòng** — *Nhập cát* · *Rang khô đưa dùng* (thay toàn bộ) · *Bổ sung* · *Loại cát* · *Vệ sinh thùng, khay*. Cột giấy:
  ngày, việc, nguồn + số BM.07.03, khối lượng kg, thùng số / nhãn ngày, số ngày đã dùng + lý do loại, người làm / QC
  ghi. Nhập phải có nguồn; nhập, đưa dùng, bổ sung phải có kg; loại phải có lý do (nút chọn nhanh: đủ số ngày, màu sẫm,
  khét, vụn cháy, bụi…); vệ sinh nói thùng hay khay. Màn #/qc/cat: thẻ *Cát đang dùng*, 5 nút việc, các dòng của tháng.
- **Số ngày đã dùng** app đếm như trước nhưng theo **ngày có rang** (lượt kiểm ghi nhiệt độ rang ở máy nào đó, cả lượt
  đang dở) kể từ dòng *Rang khô đưa dùng* gần nhất; **bổ sung không tính lại ngày**; *Loại cát* → không có cát đang
  dùng tới khi ghi cát mới. Số ngày ghi vào dòng bổ sung / loại (giấy: "khi bổ sung hoặc loại, ghi số ngày đã dùng").
  Bổ sung / loại khi máy không có cát → chặn. Dòng đưa dùng **đầu sổ** khai cát đã dùng mấy ngày trước đó. Đưa cát mới
  mà chưa ghi loại cát cũ → nhắc (không chặn).
- **Đổi nguồn** = nhập cát của NCC khác lần nhập trước → nhắc kiểm kim loại nặng (trước khi dùng) + lưu lọ mẫu như cũ;
  đưa dùng / bổ sung cát nguồn đó khi chưa có kết quả Đạt → báo. Số ngày tối đa vẫn để 0 = chỉ đếm (C19).
- **Hộp nhắc**: bỏ nhắc "ngày có rang chưa ghi nhật ký" (không còn dòng hằng ngày); thêm "có rang mà nhật ký cát không
  có cát đang dùng" (7 ngày qua). Sàng lại hằng ngày vẫn ghi BM.08.01 mục 4.
- **Dòng cũ giữ nguyên** (patch `d164_cat_theo_viec`): đánh dấu *sổ cũ*, gán việc tương ứng — thay cát → *Rang khô đưa
  dùng*, vệ sinh → *Vệ sinh thùng, khay*, còn lại để trống (ngày có rang). Số ngày đếm tiếp từ dòng cũ cuối cùng.
- Xem xét tháng: chỉ dòng cát **sổ cũ** mới làm ra "ngày sản xuất" (dòng nhập / vệ sinh có thể rơi vào ngày nghỉ); mục
  nhật ký cát đếm theo việc + số ngày cát cuối kỳ. Bản in BM.08.03 đúng 7 cột giấy + dòng "Trưởng Ban ISO xem xét cuối
  tháng".
- **Rework BM.15.01**: thêm **QLSX quyết định** (người có vai QLSX / Giám đốc + giờ) và **giờ bắt đầu – kết thúc**.
  Chọn người không có vai QLSX → chặn; giờ kết thúc trước giờ bắt đầu → chặn; QLSX quyết định sau giờ bắt đầu → cảnh báo
  (QT.15: quyết định trước khi làm). Túi hở, hộp in sai (QC đóng gói tự quyết) để trống. Bản in thêm hai cột.
- Cần `bench --site site1.local migrate` (ô mới, patch) rồi `bench restart`.

## Sổ giặt vải ủ BM.08.05 (D163 — W29)

- Màn QC → Hôm nay → **🧺 Sổ giặt vải ủ** (`#/qc/vaiu`, ngay sau nhật ký cát), theo HD.08.02 lần BH 01. **Mỗi việc
  một dòng** (`SX Giat Vai`): *Giặt định kỳ* (1 lần/tuần) · *Giặt ngoài lịch* · *Nhập vải mới* · *Loại vải* — đúng cột
  giấy: ngày, việc, mã vải (V01-A…) hoặc số lượng, lý do, **đun sôi giờ sôi lại → giờ vớt (phút)**, phơi tại, khô hẳn
  cất lúc, người làm, QC ký.
- Người giặt có thể không có tài khoản: **QC ghi hộ** (ô *Người làm* điền sẵn người giặt trong cài đặt) và **ký**
  (*LƯU VÀ KÝ* hoặc *Lưu, ký sau*). App tính số phút đun = giờ vớt − giờ sôi lại (vớt qua nửa đêm vẫn đúng); giặt mà
  **dưới 10 phút → QC không ký được**, màn báo đỏ "đun lại cho đủ 10 phút" ngay khi gõ giờ. Ký giặt còn cần chỗ phơi và
  giờ cất (vải khô hẳn mới cất). Nhập / loại vải không bắt đun; đã ghi giờ đun thì cũng phải đủ 10 phút.
- Giặt định kỳ chọn sẵn **toàn bộ vải đang dùng**. Dòng đã QC ký hoặc Trưởng Ban ISO đã xem thì **khoá** (Ban ISO sửa /
  xoá trên Desk); người ghi xoá được dòng mình ghi trong ngày khi chưa ký.
- **Danh mục vải** (tab thứ hai, `SX Vai U`, tên = mã vải): QLSX / Ban ISO khai vải (thùng tự đọc từ mã: V01-A → 01),
  đổi *Đang dùng ↔ Dự phòng*. **App không khai sẵn vải** (C31: số thùng, số vải HD.08.02 còn để trống). *Nhập vải mới*
  với mã chưa có → app thêm vào danh mục (Dự phòng). *Loại vải* → vải chuyển **Đã loại** (không xoá — mã vải nằm trong
  hồ sơ 2 năm); loại tay ở danh mục bị chặn. Vải thay mới **khâu lại đúng mã** của thùng (HD.08.02 mục 8): ghi *Nhập
  vải mới* với mã đó → vải về Dự phòng. Sửa / xoá dòng nhập, loại thì danh mục tính lại theo dòng mới nhất.
- **Trưởng Ban ISO**: nút **ĐÃ XEM THÁNG MM/YYYY** + nhận xét — ký mọi dòng chưa xem của tháng (dòng ghi bù sau đó lại
  thành "chưa xem"). Bản in **🖨 IN BM.08.05** theo tháng, đúng cột giấy, dòng "Trưởng Ban ISO xem xét cuối tháng".
- **Hộp nhắc** (mảng mới *Vải ủ* ở Tổng quan ATTP): quá 7 ngày chưa có dòng Giặt định kỳ (quá 14 ngày: mức cao) —
  **chỉ khi đã khai ít nhất một vải Đang dùng**; hôm nay là ngày giặt cố định mà chưa ghi; dòng chờ QC ký quá 1 ngày;
  tháng đã qua ngày 5 của tháng sau mà Trưởng Ban ISO chưa xem.
- *SX QC Setting → Vải ủ*: ngày giặt cố định (thứ), nơi giặt, người giặt — để trống được (QLSX / Ban ISO điền khi chốt).
  **Giặt, đun sôi sau mỗi lần dùng**: bật khi thẩm tra (nấm men, nấm mốc bột sau nghiền — HD.08.02 mục 9) không đạt →
  nhắc khi quá 2 ngày chưa giặt, tính cả giặt ngoài lịch. Việc gửi mẫu thẩm tra 3 tháng đầu khai ở W35 (kiểm nghiệm).
- BM.08.05 vào danh mục hồ sơ cho đoàn đánh giá (patch `d163_vai_u`, chỉ thêm khi chưa có mã) và gói zip (mỗi tháng
  một tệp). Kiểm vải hằng ngày vẫn ghi BM.08.01 mục 5 — không ghi hai nơi.
- Cần `bench --site site1.local migrate` (3 DocType mới, ô cài đặt, patch) rồi `bench restart`.

## Bỏ đo độ ẩm khi nhận đỗ, lạc (D162 — W40)

- Quyết định 09/10/2026: tiếp nhận đỗ xanh, đỗ đen, lạc **chỉ cảm quan** (khô, không mốc); không đo độ ẩm, không mua
  máy đo ẩm — độ ẩm vào kiểm nghiệm năm (KH.KN.01).
- Ô **Độ ẩm (%)** trên dòng phiếu nhập mua / hoá đơn mua **ẩn** (fixtures; số đã ghi trước đây giữ nguyên). Màn
  *Tiếp nhận NL* của QC chỉ hiện ô độ ẩm khi site đặt ngưỡng, hoặc dòng đã có số cũ.
- *SX QC Setting → Độ ẩm tối đa* không còn mặc định 13%: **trống = không kiểm**. Patch `d162_bo_do_am`: còn đúng 13%
  thì để trống; site đã đặt số khác thì giữ. Luật "độ ẩm vượt ngưỡng → Cách ly" giữ lại cho site tự bật với nhóm hàng
  khác (đặt ngưỡng + hiện lại ô bằng Customize Form).
- Seed Thiết bị đo không có máy đo độ ẩm — không phải bỏ gì.
- Cần `bench --site site1.local migrate` (fixtures ẩn ô, patch) rồi `bench restart`.

## Rang đỗ 240–280 °C, bỏ aflatoxin từng lô đỗ / lạc (D161 — W37)

- Ngưỡng rang đỗ theo quyết định 09/10/2026: **≥ 240 °C** (dưới là sự cố oPRP-1 mức Cao), trần vận hành **280 °C**
  (vượt thì cảnh báo, không sự cố). Đổi ở mã (`sx/qc/nguong.py`), mặc định *SX QC Setting*, chữ gợi ý ô nhiệt độ
  rang (cả máy 2, 3) và số dự phòng trên màn QC.
- Patch `d161_rang_240_280`: site còn **đúng 255 / 270 cũ** thì đổi sang 240 / 280 (từng ô riêng); số site đã tự
  chỉnh thì giữ.
- *Nhóm hàng phải có kết quả aflatoxin khi tiếp nhận*: patch bỏ các nhóm **đỗ / đậu / lạc** — không kiểm aflatoxin
  từng lô nữa, chuyển vào kiểm nghiệm năm (KH.KN.01). Nhóm khác site đã khai thì giữ.
- Công đoạn 9 mang tên đúng QT.08 / KH.HACCP.01: **"9 Nấu đường, trộn"** (bản tạo sẵn là "9 Trộn"; đổi bằng Rename,
  phiếu sự cố cũ trỏ theo; site đã tự đặt tên khác thì giữ).
- Cần `bench --site site1.local migrate` (chạy patch, cập nhật mặc định / chữ gợi ý) rồi `bench restart`.

## Tiếp nhận nguyên liệu trên điện thoại cho QC (D160 — W33)

- QC chế biến (vai **SX QC**, không có Desk) kiểm tiếp nhận ngay trên app: màn QC → **Hôm nay** → nút
  **📦 Tiếp nhận NL** (`#/qc/tiepnhan`). Danh sách **phiếu nhập mua nháp 14 ngày** (cả hoá đơn mua có trừ kho —
  đường cũ): *Chờ kiểm* trước, *Đã kiểm đủ — chờ thủ kho duyệt* sau. NCC dịch vụ không hiện.
- Mở một phiếu: thông tin NCC (loại, nguồn, đã duyệt BM.07.02, phiếu kiểm nghiệm năm còn hạn) → **kiểm xe BM.09.01**
  cùng lúc với hàng (biển số, tài xế, các mục, kết luận — mục nào Không đạt thì kết luận Không đạt) → từng dòng: lô
  NCC, CQ/CO, COA vi sinh (báo khi nhóm hàng bắt buộc), aflatoxin (khi nhóm hàng phải có), độ ẩm, cảm quan, kết luận
  → ghi chú QC → ảnh hàng / giấy tờ / xe (nén trên máy, tối đa 8 ảnh một phiếu) → **LƯU KẾT QUẢ KIỂM**.
- Ghi **đúng các ô QC có sẵn** của phiếu (không đụng số lượng, đơn giá, kho) và lưu bằng `doc.save()` — luật chạy
  **y như trên Desk**: xe không đạt / thiếu COA / thiếu giấy tờ / thiếu aflatoxin → ép **Cách ly** và đưa vào kho cách
  ly; "Đạt" mà cảm quan Không đạt → chặn. Lời cảnh báo của luật hiện ngay trên đầu phiếu sau khi lưu.
- Chỉ phiếu **nháp**: thủ kho duyệt phiếu trên Desk như cũ (duyệt đòi đủ kết luận, sinh phiếu sự cố cho lô Không đạt /
  Cách ly). Phiếu đã duyệt chỉ xem + thêm ảnh. Ảnh xem qua app (file riêng tư của phiếu mua QC không mở thẳng được).
- *Đã kiểm đủ* = có người kiểm + mọi dòng có kết luận + đã kiểm xe (khi phải kiểm): luật W10 tự ép Cách ly ngay lúc kho
  lập phiếu (vd đỗ thiếu aflatoxin), nên dòng có kết luận chưa chắc đã được QC nhìn.
- **Cách tạm** cho site chưa cập nhật bản này: gán thêm role **Stock User** cho tài khoản QC để vào Desk ghi phần QC
  trên phiếu nhập mua (rộng quyền hơn cần — bỏ role đó sau khi cập nhật).
- Không có DocType mới — không cần migrate cho phần này; `bench restart` để nạp API mới.

## BM.08.04 theo phiếu giấy lần BH 01 (D159 — W31)

- Phiếu kiểm tra xuất xưởng mới theo đúng bản giấy **BM.08.04 lần BH 01 (21/9/2026)**: đầu phiếu thêm **quy cách**
  (điền sẵn dòng đầu "Quy cách đóng gói" của sản phẩm tự công bố), **ngày nghiền bột đậu**, **ngày rang đỗ**.
- **A. Hồ sơ của lô** A1–A5 (Đ / K, riêng A4 có KAD). App tra hồ sơ và ghi **gợi ý + căn cứ** dưới từng mục —
  **QC vẫn tự bấm** (chỉ A5 mẫu lưu chấm sẵn như trước):
  - A1: số lượt BM.08.01 đã hoàn tất ở ngày SX, **mọi** ngày nghiền, ngày rang (đủ 3 lượt chính — lượt Tuần tính là
    đầu sáng, lượt Bổ sung không bù). Ngày nghiền / rang tra từ chứng từ kho của **phiếu ngày NSX đã chốt Ghi sổ**:
    lô bột nền (= lô R) đã dùng → ngày rang (phiếu xuất đỗ), ngày phiếu kho sinh ra lô R. Chưa chốt ngày đó thì QC
    tự ghi ngày rồi bấm **↻ TRA LẠI HỒ SƠ LÔ**.
  - A2: phiếu sự cố liên quan lô — gắn lô, của các phiếu BM.08.04 của lô, sự cố vòng kiểm các ngày SX / nghiền /
    rang (không tính diễn tập). Còn phiếu **chưa quyết định xử lý sản phẩm** → gợi ý Không đạt, ghi số phiếu.
  - A3: nguyên liệu mua về đi vào các phiếu kho ngày SX (truy xuất ngược) — có lô Không đạt / Cách ly → gợi ý
    Không đạt; lô chưa có kết luận tiếp nhận → không gợi ý. Bao bì QC tự đối chiếu.
  - A4: bánh, Chè đậu đen cốt dừa, vị có lạc → KAD; bột vị không lạc theo B7 ngày SX (âm tính / dương tính /
    không chuyển đổi sau Chè → KAD).
- **B. Kiểm thành phẩm** B1–B6 × **5 mẫu ở 5 thùng**: chạm ô đổi — → Đ → K; B2 chạm ô mở bàn số ghi **số cân (g)**.
  Có mẫu K thì dòng tự thành Không đạt (gửi "Đạt" với mẫu K bị chặn); đủ 5 Đ thì gợi Đạt.
- **C. Kết luận** ba lựa chọn: **Cho xuất xưởng** (= "Đạt" cũ ở mọi chỗ chặn; phải đạt toàn bộ A và B) / **Giữ lại
  chờ xử lý** / **Không cho xuất**. Hai lựa chọn sau **luôn có phiếu sự cố BM.08.02**: QC chọn phiếu có sẵn, không
  thì app lập lúc **gửi duyệt** (Giữ lại mức Thường, Không cho xuất mức Cao) — số phiếu in ngay ở dòng kết luận.
  Không có mục Không đạt mà vẫn chọn hai kết luận này thì phải ghi lý do.
- Lô **Giữ lại** vẫn bị chặn nhập kho / bán như chưa duyệt; xử lý xong hiện lại ở *Lô chờ kiểm*, kiểm lại trên
  **phiếu mới**. Lô **Không cho xuất**: lô huỷ, không rework (QT.15) — không lập được phiếu mới (duyệt nhầm thì
  Trưởng Ban ISO thu hồi duyệt).
- **Ô ký thứ ba — Quản lý sản xuất** (tài khoản + giờ): nút *KÝ — QUẢN LÝ SẢN XUẤT* khi phiếu đã gửi / đã duyệt;
  không bắt buộc để duyệt. Phiếu bị trả lại / rút về sửa thì chữ ký QLSX xoá.
- Mẫu in A4 theo bố cục giấy (đầu phiếu, bảng A, bảng B 5 mẫu, C ba ô đánh dấu, ba ô ký).
- **Phiếu cũ** (8 mục tạm) giữ nguyên mục đã ghi, mở bằng form cũ, in bố cục cũ. Patch `d159_xuat_xuong_lan_bh01`
  đổi kết luận cũ: **Đạt → Cho xuất xưởng**, **Không đạt → Không cho xuất**.
- Cần `bench --site site1.local migrate` (ô mới ở SX Kiem Tra Xuat Xuong + bảng con, đổi lựa chọn kết luận, chạy
  patch) rồi `bench restart`.

## BM.08.01 bản 3: thùng ủ gỗ, ba nam châm (D158 — W30)

- Lượt mở từ bản này mang bộ mục **bản 3**; lượt đã mở trước giữ bộ cũ (tờ in các ngày trước không đổi).
- **Mục 5** theo bản giấy 09/10/2026 / HD.08.02: "Thùng ủ gỗ, vải ủ: sạch, khô, không mốc, không đọng nước, phủ
  kín; vải nguyên vẹn, đúng mã thùng; ủ ≤ 48 giờ" — chỉ lượt **Đầu sáng** (và lượt Tuần) như bản giấy và HD.08.01
  bảng 3; bản 2 hỏi mục 5 ở cả ba lượt.
- **Mục 6** tách ba nam châm: **NC-01** (máy vỡ đỗ), **NC-02 M1**, **NC-02 M2** (sau máy nghiền và rây RY-01). Mỗi
  nam châm: Đ/K "đã tháo, lau sạch, còn hút" · vật bắt được · có mạt kim loại. NC-02 đi theo máy nghiền đang chạy:
  một máy thì chỉ NC-02 M1; "+ THÊM MÁY NGHIỀN BỘT M2" (ở mục 6 hay mục 7 đều được) mở cả NC-02 M2 lẫn rây M2; tắt
  bước 7 (hôm không nghiền) thì không hỏi NC-02.
- Sự cố ghi đúng nam châm: K → oPRP mức Thường "Mục 6 nam châm NC-02 M2: Không đạt…"; mạt kim loại → oPRP mức Cao
  "Nam châm NC-01 bắt được mạt kim loại (vật: …)". Bước 6 mang nhãn **oPRP-2** như bản giấy (trước đây K ở nam châm
  vào loại "Khác"). Vật bắt được mà không phải kim loại → cảnh báo ghi tên nam châm.
- Tờ in ngày: phiếu bản 3 in ba dòng nam châm (dòng M2 chỉ khi máy M2 chạy); phiếu cũ in đúng một dòng như lúc ghi.
- **Dữ liệu cần nhập trên site (không phải code):** màn QC → Thiết bị đo (BM.06.01) khai hai nam châm **NC-02 M1**,
  **NC-02 M2**: nam châm thanh 11.000 Gauss, thay khi < 5.000 Gauss, lắp 06/10/2026, vị trí sau máy nghiền M1 / M2.
  NC-03 chỉ là đề xuất — không khai.
- Cần `bench --site site1.local migrate` (thêm ô mới vào SX QC Round) rồi `bench restart`.

## Sửa lỗi migrate ở danh mục hồ sơ (D157 — W46)

- Ô *Biểu mẫu app* (Select) của **SX Ho So Danh Muc** thiếu `BM.01.07` và `BC.THANG`, trong khi patch D150, D151
  thêm đúng hai dòng đó. Frappe kiểm Select ngay cả trong patch, nên `bench migrate` sau D150 **dừng ở patch
  d150** với lỗi `Biểu mẫu app cannot be "BM.01.07"`; màn Hồ sơ đánh giá cũng không lưu được dòng chọn hai mã này.
  Đã thêm hai mã. Test mới: các lựa chọn của ô này phải **bằng đúng** bảng `BIEU_MAU` (`sx/qc/ho_so.py`) — từ nay
  thêm biểu mẫu vào `BIEU_MAU` mà quên DocType là test đỏ.
- Migrate dừng ở một patch thì các patch sau nó (d151, d152…) và bước đồng bộ custom field (fixtures) của lần đó
  cũng chưa chạy. Patch chỉ được ghi "đã chạy" khi chạy xong, nên chỉ cần: `git pull` →
  `bench --site site1.local migrate` → `bench restart`.
- Kiểm sau migrate (`bench --site site1.local console`):
  `frappe.get_all("SX Ho So Danh Muc", filters={"bieu_mau": ("in", ["BM.01.07", "BC.THANG"])}, pluck="ma")` ra
  `BM.01.07` và `BC ATTP tháng`; `frappe.db.exists("Patch Log", {"patch": "sx.patches.d152_bu_ngay_xuat_xuong"})` có.

## Kiểm kê bán thành phẩm: tạo lô mới ngay lúc cân (D156)

- Màn kiểm kê **Bán thành phẩm / Kho xưởng** → ô **+ LÔ KHÁC / MỚI** của mã → **+ TẠO LÔ MỚI**: dùng khi cân thấy
  hàng mà hệ thống chưa có lô (thẻ ghi mã lạ, hoặc bao / thùng không có thẻ).
- Form: **Mã lô ghi trên thẻ** (đang tìm mã nào mà không thấy thì điền sẵn mã đó; chữ thường / khoảng trắng tự sửa)
  và **Ngày làm** (tự đọc từ mã nếu mã có ddmmyy, vd R-280926 → 28/09/26; không cho ngày sau hôm nay) → **TIẾP — CÂN
  LÔ NÀY** → bàn số kg → **LƯU**. Lô (Batch, NSX = ngày làm, ghi chú "tạo lúc kiểm kê KK-…") chỉ được tạo lúc LƯU số
  cân — bỏ ngang giữa chừng không đẻ lô rác.
- Bỏ trống mã thì app đặt **`{prefix}-KK{ngày làm}`** (vd `BBS-KK071026`; KK = sinh ở kiểm kê — không bao giờ trùng
  mã lô sản xuất làm cùng ngày) rồi hiện cửa sổ **Ghi mã này ra thẻ hàng** để chép ra thẻ. Lô thứ hai cùng ngày →
  `-2`; lô -KK chưa dùng (phiếu trước bỏ ngang) thì dùng lại đúng mã đã chép.
- Mã gõ trùng lô đang có của chính mã → cân vào lô đó; trùng lô của mã khác, lô thu hồi, lô bị khoá, ký tự lạ → báo.
- Chốt: lô mới là phần THỪA (sổ 0) → Material Receipt vào đúng lô đó, như mọi lô cân thấy mà sổ không có.
- Không cần migrate: `git pull` rồi `bench restart` (số build sx-124).

## Kiểm kê bán thành phẩm theo lô, thủ kho chốt luôn (D155)

- **Thủ kho chốt được kiểm kê** (cả thành phẩm lẫn bán thành phẩm) — không phải chờ quản lý. Bỏ phiếu đang đếm
  vẫn chỉ quản lý hoặc người lập (bỏ là mất số người khác đã đếm).
- Thẻ kiểm kê có thêm hàng chọn kho: **Thành phẩm** (Kho TP — đếm theo HSD như D154) · **Bán thành phẩm** (Kho BTP)
  · **Kho xưởng** (đỗ ủ / đỗ vỡ — chỉ hiện khi SX Settings có Kho xưởng riêng). Máy nhớ kho đang kiểm; mỗi kho một
  phiếu riêng, mở song song được.
- **Bán thành phẩm cân TỪNG LÔ (kg)**: mã xếp theo chuyền (đỗ → bột nền → đường hoán → bột bánh → bột đậu), mỗi lô
  trên sổ một ô **CÂN** (mã lô, ngày lô, số sổ). Bấm → bàn số kg có dấu phẩy, ô bên phải đọc lại sổ và lệch theo số
  đang gõ. Lô hết thật → **LÔ HẾT · 0** (LƯU khi chưa gõ số bị chặn — bấm nhầm là xoá sạch lô); lô cân nhầm → mở lại,
  **BỎ SỐ CÂN**. Cân thấy hàng của lô sổ kho này không có → **+ LÔ KHÁC** (các lô của mã, mới nhất trước, tìm theo mã
  lô); mã không có trên sổ → **+ MÃ KHÁC**. Mã không quản lý lô cân cả mã. **Không còn** = mọi lô trên sổ của mã cân 0.
- **Chốt**: lô đã cân thì số cân **thay số sổ của lô đó**; lô chưa cân **giữ nguyên** (khác thành phẩm — ở đó số đếm
  thay cả mã). Thiếu → Material Issue đúng lô, thừa / bù lô âm → Material Receipt đúng lô (giá vốn đang chạy của mã).
  Không chuyển lô, không đổi HSD, không đánh dấu "tồn cũ".
- **Không cho chốt khi**: lô đã cân có chứng từ kho **sau lúc cân** (xét theo từng lô — xưởng vẫn chạy lô khác thì
  không sao; lô bị chặn thì bấm lô đó cân lại); dòng thiếu lô của mã quản lý lô / dòng có lô của mã không lô (sửa trên
  Desk); lô đang thu hồi (để riêng). Tồn không gắn lô của mã có lô hiện riêng, không cân được — sửa trên Desk.
- **Nhắc** (không chặn) ở Kho BTP: ngày sản xuất chưa chốt **Ghi sổ** (mẻ chưa vào sổ — bột bánh / bột đậu chưa nhập,
  bột nền / đường hoán chưa trừ) hoặc chưa chốt **Vào hộp** (bột đã vào hộp chưa trừ sổ): chốt ngày trước rồi cân.
- Biên bản bán thành phẩm: từng lô cân thật / sổ sách / chênh lệch, điều chỉnh từng lô, chứng từ kho, chỗ ký.
- Cần `bench --site site1.local migrate` (thêm ô *Loại hàng* trên SX Kiem Ke, ô *Lô* trên dòng đếm — phiếu cũ tự là
  Thành phẩm) rồi `bench restart` (số build sx-123).

## Kiểm kê kho thành phẩm theo HSD (D154)

- **Màn Nhập kho → thẻ "Kiểm kê kho thành phẩm"** (có cả ở màn Quản lý). Bấm **BẮT ĐẦU KIỂM KÊ** → app mở một phiếu
  kiểm kê (`SX Kiem Ke`, số KK-năm-###) và bày mọi thành phẩm đang có trong Kho TP: sổ sách, phần chưa có HSD, phần
  theo từng HSD, lô đang thu hồi (để riêng, không đếm).
- **Đếm**: đi từng mã, bấm **+ HSD** → cùng bàn số với Nhập kho (tab thùng / hộp + ô HSD in trên hộp; nút HSD nhanh
  là các HSD đang có trên sổ, không điền sẵn — phải đọc trên hộp). Mỗi HSD một dòng; bấm dòng để sửa, sửa về 0 là bỏ
  dòng; trùng HSD thì chặn. Mã không còn hộp nào → **Không còn**; đếm thấy mã không có trên sổ → **+ MÃ KHÁC**; hàng
  hết hạn vẫn đếm được. Mỗi lần LƯU ghi thẳng vào phiếu trên server — tải lại trang, đổi máy, hai người cùng đếm đều được.
- **Chốt — thủ kho hoặc quản lý** (D155; trước đó chỉ quản lý): **XEM TRƯỚC & CHỐT** cho thấy từng mã sổ → đếm, chuyển bao
  nhiêu từ lô cũ sang lô theo HSD, thiếu / thừa, số chứng từ kho sẽ sinh. Chốt thì số đếm **thay toàn bộ tồn của mã
  trong Kho TP** (mã chưa đếm giữ nguyên — **D188: nay chốt đặt lại toàn kho, mã chưa đếm về 0, mỗi mã mỗi HSD một
  lô**):
  - lô cũ chưa có HSD (và phần dư của lô có HSD mà đếm ít hơn) chuyển sang lô theo HSD (`…-HSDddmmyy`) bằng Stock
    Entry **Repack** — mỗi mã một phiếu, giá vốn đi theo hàng; truy xuất ngược từ lô HSD về lô cũ rồi về ngày sản
    xuất vẫn còn. Ghép HSD với lô cũ theo ngày: hộp làm ngày D chỉ nằm được trong lô nhập từ ngày D;
  - phần **thiếu** → Material Issue, phần **thừa** → Material Receipt (giá vốn đang chạy của mã) — chênh lệch vào tài
    khoản điều chỉnh kho;
  - lô đang thu hồi không đụng; hàng hết hạn mà phải chuyển lô thì đi xuất + nhập (ERPNext không cho Repack đụng lô
    hết hạn; phiếu nhập vào lô hết hạn ERPNext cũng chặn — D190 tạm bỏ HSD lúc ghi).
- **Không cho chốt khi**: mã đã đếm có chứng từ kho **sau lúc đếm** (bán, nhập, huỷ phiếu…) — bấm **Đếm lại** mã đó;
  HSD của hàng làm **từ ngày áp dụng BM.08.04** mà chưa duyệt xuất xưởng (đó không phải hàng tồn cũ — hàng chưa nhập
  kho thì nhập qua màn Nhập kho; **D188: không chặn nữa** — lô vào kho, chưa bán được tới khi duyệt); mã không quản
  lý theo lô / có tồn không gắn lô (**D189: nay chốt chuyển mã sang quản lý lô**). Còn phiếu nhập kho nháp thì nhắc
  (hàng đó chưa vào sổ — đếm vào là thành thừa).
- **Lô theo HSD nhận hàng tồn cũ** được đánh dấu `Batch.custom_kiem_ke` → bán **không cần phiếu xuất xưởng** BM.08.04
  (như tồn cũ trước ngày áp dụng). Truy xuất: lô cũ ghi "Kiểm kê KK-… — chuyển sang lô theo HSD"; thu hồi lô cũ hay
  lô nguyên liệu tới được cả khách mua lô HSD mới.
- **Biên bản kiểm kê**: bấm phiếu đã chốt (hoặc **In bản nháp** khi đang đếm) → A4: số đếm theo HSD, sổ sách, chênh
  lệch, điều chỉnh từng lô, số chứng từ kho, chỗ ký người kiểm kê / kế toán / quản lý.
- Huỷ phiếu đã chốt: trên Desk (SX Kiem Ke → Cancel) — các chứng từ kho huỷ theo thứ tự ngược, tồn về như trước (hàng
  của lô mới đã bán thì ERPNext không cho huỷ).
- Cần `bench --site site1.local migrate` (doctype SX Kiem Ke + custom field) rồi `bench restart`.

## Nhập kho: chọn sản phẩm là vào bàn số một màn (D153)

- Màn **Nhập kho thành phẩm** giờ như *Vào hộp Tết*: chọn sản phẩm (TÌM SẢN PHẨM, QUÉT HỘP, hay bấm mã ở
  "Vừa vào hộp") là vào thẳng **một bàn số**: tab **THÙNG / HỘP** (mỗi tab một số, tổng tự cộng theo hệ số
  quy đổi), ô **HSD in trên hộp** với nút +3T / +6T / +9T / +12T / *mặc định*, phím số, nút **LƯU · tổng**.
  Không còn cửa sổ số lượng rồi cửa sổ HSD riêng.
- Bấm **số** hay bấm **HSD** của một dòng trên phiếu đều mở cùng bàn số đó. Thủ kho sửa thì chỉ đổi số
  ĐẾM (dòng phụ "phiếu ghi N" để so); người lập sửa thì đổi cả số lập. Sửa về 0 là bỏ dòng.
- **Mỗi (mã, HSD) một dòng = một lô** (W05): chọn lại mã đã có dòng HSD mặc định → mở sửa dòng đó; dòng
  HSD khác của mã hiện thành ô "HSD dd/mm/yy · số ✎" ngay trên bàn số, bấm để chuyển sang sửa dòng đó;
  lưu trùng HSD một dòng khác thì báo ngay trên bàn số, không đợi tới lúc duyệt. Bỏ cửa sổ "sửa dòng nào
  / + DÒNG HSD KHÁC".
- Số > 0 thì phải có HSD, và HSD phải sau ngày nhập — trước đây thiếu HSD bị chặn lúc duyệt, giờ chặn ngay
  trên bàn số. Mã chưa khai hạn dùng thì ô HSD trống, gõ theo bao bì.
- *Vào hộp Tết* dùng chung bàn số này (`moSoHsd` trong `cards/nhapkhotp.js`), có thêm ô dòng khác và chặn
  trùng HSD (hai dòng một lô thì thủ kho không duyệt được phiếu Tết).
- Bàn số vừa một màn điện thoại (390×844 trở lên không phải cuộn); màn thấp hơn thì cuộn, nút LƯU dính đáy.
- Không cần migrate: `git pull` rồi `bench restart` (để số build mới sx-121 có hiệu lực).

## Chốt quyết định 09/10/2026, sửa patch D137 (D152)

- **Đã chốt**: người kiểm đồng hồ nhiệt theo *Đào tạo nội bộ* (W17 f — patch đặt vào SX QC Setting nếu còn
  trống); đóng sự cố không bắt buộc phiếu khắc phục; chu kỳ nam châm, lưới sàng 12 tháng; diễn tập truy xuất
  12 tháng. Ba mục sau đúng như app đang chạy — chỉ bỏ chữ "tạm".
- **Sửa lỗi D137 (W08)**: patch đặt "Áp dụng BM.08.04 từ ngày" kiểm `table_exists("SX Settings")`, nhưng SX
  Settings là doctype Single (không có bảng riêng) nên patch không làm gì → ngày áp dụng trống → hàng thành
  phẩm tồn từ trước W08 bị chặn bán. Đã sửa; **patch D152 chạy bù** (đặt = ngày cập nhật nếu còn trống) cho
  site đã chạy D137. Đã tự khai ngày thì để nguyên. Frappe giả trong test giờ cho doctype Single "không có
  bảng" như thật.

## Báo cáo tháng, chỉ tiêu ATTP (D151 — W25)

- Màn QC → tab **Xem xét** → nút **Báo cáo** (`#/qc/baocao`): chọn tháng (mặc định tháng trước; số liệu
  tính tới hết hôm qua) → chỉ tiêu ATTP năm (Đạt / Không đạt theo tháng và lũy kế năm), bảng **chỉ số từ
  đầu năm** (T01 → tháng báo cáo + lũy kế), nút **🖨 IN BÁO CÁO THÁNG** (A4 ngang, cho họp xem xét của lãnh
  đạo: chỉ tiêu, chỉ số, sự cố, khiếu nại, hành động khắc phục, kết quả kiểm nghiệm, việc đang treo, chỗ ký
  Ban ISO / Giám đốc).
- **Chỉ số** app tự tính: lượt kiểm hoàn tất (3 lượt / ngày sản xuất), ghi đúng khung giờ, ngày thiếu lượt,
  lượt nhập lại từ giấy, sự cố (bỏ diễn tập), sự cố mức Cao, sự cố đóng đúng hạn, khiếu nại, mẫu kiểm nghiệm
  đạt, lô xuất xưởng được duyệt, rework, dấu hiệu động vật gây hại, phiếu khắc phục đúng hạn; tại ngày lập:
  thiết bị đo còn hạn, sản phẩm có kết quả kiểm nghiệm đạt còn hạn, NCC đã duyệt. Tỷ lệ lũy kế cộng tử / mẫu
  (không lấy trung bình các tháng); tháng không có việc là 0; hồ sơ site chưa có thì "—".
- **Chỉ tiêu** (`SX Chi Tieu ATTP`): Ban ISO / quản lý đặt theo văn bản mục tiêu ATTP — chỉ số nào, ≥ / ≤,
  mục tiêu, năm; mỗi chỉ số một chỉ tiêu mỗi năm, ngừng được. App **không có chỉ tiêu mặc định**.
- Gói hồ sơ cho đoàn có thư mục báo cáo tháng (mỗi tháng trong kỳ một báo cáo; patch d151).

## Phiếu hành động khắc phục BM.01.07 (D150 — W24)

- Màn QC → tab **Sự cố** → nút **Khắc phục** (`#/qc/khacphuc`, doctype `SX Khac Phuc`, số CAR-YYYY-###).
  Lập từ phiếu sự cố (nút **+ LẬP PHIẾU KHẮC PHỤC** trong phiếu sự cố — lấy sẵn mô tả, nguyên nhân, hành
  động đã ghi) hoặc lập tay (đánh giá nội bộ, đoàn đánh giá, xem xét lãnh đạo…). Số phiếu tự ghi vào ô
  "Số CAR" của sự cố; mỗi sự cố tối đa một phiếu chưa đóng. Ô Số CAR gõ tay cũ vẫn hiện trên phiếu cũ.
- Ba bước: **Mở** (nguyên nhân gốc, hành động khắc phục, người thực hiện, hạn) → **Chờ kiểm tra** (bấm
  *ĐÃ THỰC HIỆN* — phải có nguyên nhân, hành động, kết quả, ngày xong) → **Đóng**: Trưởng Ban ISO / người
  được giao **kiểm tra hiệu lực**. *Chưa hiệu lực* → phiếu về Mở, đếm số lần làm lại, ghi làm gì tiếp.
  Người làm không tự ghi kết luận / tự đóng (chặn cả Desk); rút lại được khi Ban ISO chưa kiểm.
- Đóng phiếu sự cố **không** đòi phiếu khắc phục, kể cả sự cố mức Cao (chốt 09/10/2026) — hai phiếu độc lập.
- Hộp nhắc + Tổng quan ATTP (thẻ thứ 14 *Hành động khắc phục*): phiếu quá hạn (mức cao), phiếu chờ kiểm
  tra hiệu lực quá 7 ngày. In **BM.01.07** từng phiếu; gói hồ sơ cho đoàn có thư mục BM.01.07 (patch d150
  thêm dòng vào danh mục).

## Hồ sơ cho đoàn đánh giá (D149 — W27)

- Màn QC → tab **Xem xét** → nút **Hồ sơ đánh giá** (`#/qc/hoso`, doctype `SX Ho So Danh Muc`): danh mục
  hồ sơ / văn bản — mã, tên, nhóm, **căn cứ pháp lý**, thay thế văn bản nào, ngày ban hành, hạn, nằm ở đâu:
  **App lập** (gói tự in từ dữ liệu app), **Tệp đính kèm** (bản scan PDF / ảnh / Word / Excel ≤ 10 MB, tệp
  riêng tư) hoặc **Bản giấy** (ghi nơi lưu). Ban ISO / quản lý thêm, sửa, ngừng, xoá.
- Patch tạo sẵn theo nguồn pháp lý đổi ngày 08/10/2026: **CV 21/CV-HGC (thay CV 10)**, **TCCS 01 — ban
  hành theo QĐ 11**, **TCCS 03 — theo QĐ 12**, bản tự công bố 16 sản phẩm (W28) và mọi biểu mẫu app đang
  lập (BM.08.01–08.04, BM.11.01, BM.15.01, BM.06.01–06.04, KH.KN.01, BM.07.02, BM.09.01, BM.PRP.01/03,
  diễn tập truy xuất BM.02.04, biên bản huỷ mẫu). Văn bản khác (giấy chứng nhận, giấy phép…) Ban ISO nhập —
  công cụ lập danh mục bản gốc không có trong repo nên app không đoán.
- **Cờ Đỏ**: hết hạn; bắt buộc mà chưa có bản scan; mảng hồ sơ app đang Đỏ ở Tổng quan ATTP; sản phẩm chưa
  có số tự công bố. **Cờ Vàng**: sắp hết hạn (≤ 60 ngày); văn bản cũ đã có bản thay thế (CV 10) mà chưa
  Ngừng; mảng đang Vàng; sản phẩm chưa ghi TCCS hoặc TCCS chưa có văn bản trong danh mục; bản giấy chưa ghi
  nơi lưu.
- **⬇ TẢI GÓI ZIP** (kỳ mặc định 3 tháng, tối đa 24 tháng): `00-MUC-LUC.html` (căn cứ, chỗ tìm từng hồ
  sơ, cờ kèm lý do, chỗ ký) + mỗi hồ sơ một thư mục: bản in app trong kỳ (tờ ngày BM.08.01 theo tháng, sổ
  sự cố CSV, nhật ký cát…) và bản scan. Tờ nào in lỗi thì mục lục ghi "Không in được", gói vẫn tải được.

## Tổng quan ATTP (D148 — W22)

- Màn QC → tab **Xem xét** (Trưởng Ban ISO, quản lý / Giám đốc) giờ mở vào **Tổng quan ATTP**
  (`#/qc/attp`); *Xem xét tháng* là nút thứ hai ngay trên đầu. Card QC ở màn Quản lý có nút
  **TỔNG QUAN ATTP**.
- 14 thẻ, mỗi mảng hồ sơ một thẻ: vòng kiểm BM.08.01, sự cố BM.08.02, hành động khắc phục BM.01.07 (D150),
  khiếu nại BM.11.01, xuất xưởng
  BM.08.04, truy xuất / thu hồi, thiết bị đo BM.06, kiểm nghiệm KH.KN.01, cát rang BM.08.03, động vật
  gây hại, nhà cung cấp BM.07.02, lưu mẫu, rework BM.15.01, việc định kỳ. Mỗi thẻ: **đèn Đỏ / Vàng /
  Xanh**, con số chính, vài dòng số liệu **30 ngày tới hôm qua**, các việc đang treo; bấm thẻ sang đúng
  màn. Thẻ đỏ lên đầu.
- Đèn lấy từ **chính hộp nhắc** (mỗi mục nhắc gắn mảng): có việc mức cao → Đỏ, có việc treo → Vàng,
  không có → Xanh — tổng quan và hộp nhắc không thể nói hai điều. Thêm ba luật hộp nhắc chưa có:
  khiếu nại quá hạn xử lý (cùng số ngày với phiếu sự cố) → Đỏ, đang mở → Vàng; **lô đang thu hồi →
  Đỏ**; chưa diễn tập truy xuất / quá 12 tháng (chốt 09/10) / lần gần nhất chưa đạt 98% → Vàng; NCC chưa duyệt hoặc
  thiếu hồ sơ → Vàng (không bao giờ Đỏ — W09 chỉ cảnh báo).
- Mảng nào site chưa có dữ liệu / chưa migrate thì thẻ hiện "chưa có số liệu", các thẻ khác vẫn đủ.

## Nhập lại bản giấy, lượt Bổ sung (D147 — W23)

- **Nhập lại từ bản giấy** (mở một ngày cũ, như trước): cuối màn lượt có khối *Nhập lại từ bản giấy* —
  **giờ kiểm thực tế** theo tờ giấy (**bắt buộc** trước khi hoàn tất: giờ hoàn tất trên app là giờ nhập,
  không phải giờ kiểm) và **📷 chụp ảnh bản giấy** (tuỳ chọn, một ảnh, tệp riêng tư gắn lượt; gửi lại là
  thay, gửi được cả sau khi hoàn tất). Tờ ngày BM.08.01 có dòng *Giờ kiểm thực tế* (📷 = có ảnh).
- **Lượt Bổ sung** (màn Hôm nay → **+ LƯỢT BỔ SUNG**): sau mất điện / sự cố máy, đi thêm một lượt —
  **phải chọn lý do** (Mất điện / Sự cố máy / Khác + chi tiết). Bộ mục như lượt Trưa, không khung giờ,
  một ngày mở được nhiều lượt bổ sung (lượt còn dở thì bấm lại là mở lại nó).
- Lượt bổ sung **không thay** lượt nào: ba ô lượt, "đã làm x/3", ngày thiếu lượt (Xem xét tháng, hộp
  nhắc) chỉ đếm Đầu sáng / Trưa / Cuối chiều; Xem xét có thêm số lượt bổ sung. Tờ ngày in thêm cột
  *Bổ sung giờ mở · lý do*.

## Lịch việc định kỳ cho hồ sơ giấy (D146 — W21)

- Màn QC → Hôm nay → **📅 Việc định kỳ** (`#/qc/lichviec`, doctype `SX Viec Dinh Ky`): việc năm / quý /
  tháng / một lần — hạn lần tới, nhắc trước bao nhiêu ngày (mặc định 14), phụ trách, hồ sơ liên quan.
- Patch tạo sẵn hai việc tài liệu nêu: **thử khôi phục dữ liệu app** (hạn 30/11/2026) và **thay bóng đèn
  bẫy côn trùng** (31/03/2027), hằng năm, nhắc trước 30 ngày. Ban ISO / QC thêm việc khác.
- **ĐÃ LÀM**: ghi ngày, người, ghi chú / số biên bản; hạn **kỳ sau tính từ hạn cũ** (làm muộn vẫn giữ tháng
  cũ năm sau); việc một lần làm xong thì ngừng nhắc.
- Hộp nhắc màn Hôm nay: mỗi việc quá hạn một dòng **mức cao**, sắp đến hạn mức thường.

## Phiếu rework BM.15.01 (D145 — W19)

- Màn QC → Hôm nay → **♻ Rework** (`#/qc/rework`, doctype `SX Rework`): hàng đem rework (thuộc sản phẩm
  nào trong bộ tự công bố, lô / HSD, kg, lý do) → mẻ nhận (sản phẩm, mẻ / lô, ngày SX, khối lượng mẻ
  **tính cả phần rework**), gắn phiếu sự cố nếu có, kết quả.
- **Chặn** (cả Desk): rework **> 10% khối lượng mẻ** (nói rõ tối đa bao nhiêu kg); hàng **CÓ LẠC** đưa vào
  sản phẩm **KHÔNG LẠC** (cờ "Có lạc" của bộ tự công bố W28). Sữa bột vào sản phẩm không sữa: chỉ cảnh báo.
  Màn hình tính trước tỷ lệ + dị ứng, khoá nút khi vi phạm.
- Phiếu sự cố có quyết định **"Rework (BM.15.01)"** chỉ đóng được khi đã có phiếu rework gắn với nó.
- In **BM.15.01** theo tháng. Lập: QC, QLSX, Ban ISO; người lập xoá được trong ngày, Ban ISO lúc nào cũng được.

## Kế hoạch kiểm nghiệm KH.KN.01 (D144 — W18)

- Màn QC → Hôm nay → **🧪 Kiểm nghiệm** (`#/qc/kiemnghiem`): mỗi sản phẩm trong bộ tự công bố (W28,
  bỏ sản phẩm ngừng sản xuất) gửi mẫu **ít nhất 1 lần / năm** — lần sau = lần gửi gần nhất + 12 tháng;
  chưa gửi lần nào → hạn **31/10/2026** (*SX QC Setting → Hạn gửi mẫu lần đầu*).
- **GỬI MẪU** (`SX Kiem Nghiem`): ngày gửi, mẫu (lô / HSD), đơn vị kiểm nghiệm, chỉ tiêu; **GHI KẾT QUẢ**
  sau: Đạt / Không đạt, ngày, số phiếu. **Không đạt → phiếu sự cố** (nguồn Kết quả kiểm nghiệm, mức Cao).
  Trạng thái từng sản phẩm: Đạt / Đến hạn (30 ngày) / Quá hạn / Chờ kết quả / Không đạt — kiểm lại.
- **Cát rang chỉ kiểm khi đổi nguồn**: kế hoạch lấy các lần đổi nguồn còn thiếu kết quả kim loại nặng từ
  nhật ký cát (W20); **GỬI MẪU CÁT** gắn với lần đổi nguồn đó, kết quả chép sang nhật ký cát (phiếu sự
  cố do nhật ký cát lập — một phiếu). Mẫu nguyên liệu / nước / khác: **+ GỬI MẪU KHÁC**.
- Hộp nhắc: sản phẩm quá hạn, Không đạt chưa kiểm lại (cao); đến hạn 30 ngày; gửi mẫu ≥ 21 ngày chưa có
  kết quả. In **KH.KN.01** (năm): từng sản phẩm, TCCS, tháng dự kiến, các lần gửi, kết quả.

## Thiết bị đo, hiệu chuẩn BM.06.01–06.04 (D143 — W17)

- Màn QC → Hôm nay → **🌡 Thiết bị đo** (`#/qc/thietbi`): danh mục theo loại (đồng hồ nhiệt, nam châm,
  lưới sàng / rây, cân, khác) — `SX Thiet Bi Do`. Patch tạo sẵn **LS-01-M1/M2/M3** (lưới sàng từng máy
  rang) và **RY-01** (rây kiểm). Đồng hồ nhiệt, nam châm, cân: Ban ISO / QC thêm (hộp nhắc báo loại
  nào chưa khai).
- **GHI KIỂM TRA** (`SX Kiem Thiet Bi`), tiêu chí theo loại: đồng hồ nhiệt — 1–2 điểm đo so chuẩn (0 °C
  nước đá được), sai số > cho phép (mặc định ± 2 °C) → Không đạt; nam châm — bề mặt, lực hút (Gauss nếu
  có); lưới sàng / rây — không rách, mắt lưới, khung; cân — kiểm định bên ngoài phải có số giấy + hạn.
  Tiêu chí hỏng mà ghi Đạt → app ép Không đạt.
- **Hạn kiểm**: lần kiểm gần nhất + chu kỳ (mặc định 12 tháng — đồng hồ nhiệt 1 lần/năm theo tài liệu;
  nam châm, lưới sàng 12 tháng — chốt 09/10/2026, sửa từng thiết bị), hoặc hạn ghi trên giấy hiệu chuẩn; **cân
  theo hạn giấy kiểm định gần nhất** (kiểm nội bộ bằng quả chuẩn không kéo dài hạn). Chưa kiểm lần nào
  → hạn **31/10/2026** (*SX QC Setting → Hạn kiểm lần đầu*).
- **Không đạt hoặc quá hạn → NGỪNG DÙNG + phiếu sự cố BM.08.02** (nguồn Thiết bị đo, mức Cao): Không đạt
  lập ngay; quá hạn do lịch chạy nền mỗi ngày quét — một phiếu gộp cho các thiết bị mới quá hạn, không
  lập lại cho cùng hạn. Kiểm lại Đạt → dùng lại. Hộp nhắc: quá hạn / không đạt (cao), đến hạn 30 ngày.
- In **BM.06.01** (danh mục), **BM.06.02 / 06.03 / 06.04** (các lần kiểm trong năm).
- **Người kiểm đồng hồ nhiệt (W17 f) — chốt 09/10/2026: Đào tạo nội bộ** (patch D152 đặt vào *SX QC
  Setting → Người kiểm đồng hồ nhiệt*): app chỉ lưu biên bản đào tạo ở bảng ngay dưới. Đổi sang "Giữ chứng
  chỉ" thì người tự kiểm đồng hồ nhiệt (nội bộ) phải có chứng chỉ còn hạn trong bảng, không thì app chặn ghi.
  C20 (cân phối trộn): muốn theo dõi thì thêm ở màn Thiết bị đo, loại Cân — không cần sửa app.

## Số đo theo máy rang M1–M3, máy gói bột (D142 — W16)

- Máy rang đỗ mang mã **M1 / M2 / M3** (tài liệu 08/10): nhiệt độ, vòng quay lồng rang ghi theo
  từng máy trên lượt kiểm (đã có từ D100 — nay nhãn là mã máy: màn lượt, tờ in BM.08.01, câu sự cố,
  nhãn trên Desk). Chỉ đổi nhãn — fieldname giữ nguyên, phiếu cũ đọc nguyên. Máy nghiền vẫn M1 / M2.
- **Ba máy gói bột chưa có mã (chờ Cơ điện, C10)** → vẫn "máy 1/2/3". Có mã thì điền
  `MA_MAY["goi_bot"]` trong `sx/qc/muc.py` (rồi `python3 scripts/gen-qc-doctype.py`), nhãn đổi theo.
- Màn lượt: dòng **Lượt trước** ghi theo từng máy rang đang chạy ("M1 262 °C · 6,5 v/ph | M2 …").
- Màn **Xem xét**: bảng **Số đo theo máy** của tháng — mỗi máy rang × (nhiệt độ, vòng quay), mỗi
  máy gói bột × nhiệt độ hàn: số lần đo, thấp – cao, số lần dưới / trên ngưỡng (tô đỏ). Chỉ tính ô
  áp dụng ở lượt đó: máy đang chạy, bước Rang không nghỉ, hôm có làm bột (`sx/qc/so_do.py`).

## Nhật ký cát rang BM.08.03, xem xét tháng theo ngày sản xuất (D141 — W20, W12)

- Màn QC → Hôm nay → **♨ Nhật ký cát rang** (`#/qc/cat`, doctype `SX Nhat Ky Cat`): mỗi ngày có rang
  **một dòng** — nguồn cát (NCC loại *Cát rang*), có thay cát không, đã vệ sinh thùng / khay, cảm quan
  cát, ghi chú. Ghi lại một ngày đã có = sửa dòng đó. Ghi bù ngày cũ được (không ghi trước ngày).
- **App tự đếm số ngày cát đã dùng**: số dòng nhật ký kể từ lần thay cát gần nhất (tính cả hôm đó).
  Dòng đầu sổ khai tay cát đang dùng đã được mấy ngày. Ghi bù / sửa ngày / xoá một dòng → cả chuỗi sau
  tự tính lại. **Số ngày tối đa chưa chốt (C19)** → chỉ đếm, không nhắc; khi chốt thì điền *SX QC
  Setting → Cát dùng tối đa bao nhiêu ngày*, hộp nhắc tự báo thay cát.
- **Đổi nguồn cát** (chọn NCC khác cát đang dùng — app tự đánh dấu thay cát): màn báo đỏ, hộp nhắc QC
  nhắc **kiểm kim loại nặng** (chưa gửi mẫu = mức cao) và **lưu lọ mẫu** tới khi dòng đó có kết quả Đạt
  + tích lọ mẫu (nút *GHI KẾT QUẢ* — QC hoặc Ban ISO, kể cả sau khi tháng đã ký). Kết quả **Không đạt
  → tự lập phiếu sự cố** (nguồn Nhật ký cát, mức Cao, công đoạn 3 Rang).
- Ngày có lượt kiểm ghi **nhiệt độ rang** mà chưa có dòng nhật ký cát → hộp nhắc (hôm nay, và các ngày
  thiếu trong 7 ngày qua). Nguồn chưa là NCC Cát rang được duyệt → chỉ báo.
- **Xem xét tháng (Ban ISO)**: tỷ lệ "Lượt đã làm" chia cho **ngày sản xuất** (có phiếu ngày sản xuất,
  có lượt kiểm, hoặc có nhật ký cát — tới hôm nay), không còn chia cho mọi ngày lịch. Lưới tháng: ngày
  sản xuất thiếu lượt **✗ đỏ**, ngày không sản xuất "–" nhạt; cột **Sự cố** (đếm, bỏ diễn tập) và cột
  **Cát** (✓ có nhật ký, ↻ thay cát). Mục **Nhật ký cát rang** của tháng: số ngày ghi, số lần thay, ngày
  thiếu vệ sinh, cảm quan không đạt, đổi nguồn + kim loại nặng + lọ mẫu; **🖨 NHẬT KÝ CÁT (BM.08.03)**.
  Nút **ĐÃ XEM XÉT ĐẾN …** ký cả lượt kiểm lẫn dòng nhật ký cát; dòng đã ký chỉ Ban ISO sửa / xoá.

## Động vật gây hại theo trạm, BM.PRP.03 / BM.PRP.01 (D140 — W15)

- Danh mục **trạm** `SX Tram Dong Vat`: patch tạo sẵn **R01–R21** (bẫy chuột) và **C01–C19** (bẫy /
  đèn côn trùng). **Ban ISO khai khu + vị trí** từng trạm trên Desk theo sơ đồ đặt trạm (chưa khai
  khu thì mỗi trạm tự là một khu). Thêm trạm: R22…, C20…; bỏ trạm: tích *Ngừng dùng*.
- Màn QC → Hôm nay → **🐀 Động vật gây hại**: **QUÉT TEM TRẠM** (camera) hoặc **gõ mã** (`r5` = R05)
  → chọn loại dấu hiệu, số lượng, xử lý tại chỗ, ngày (ghi bù từ giấy được). Chỉ ghi **khi thấy**
  dấu hiệu — tuần nào trạm không có dòng nào thì trên sổ là "Không". Ghi nhầm: người ghi xoá được
  trong ngày, Ban ISO xoá lúc nào cũng được.
- **🖨 IN TEM QR TRẠM**: tem chứa URL `…/sx#/qc/dvgh/R05` — giơ camera điện thoại là mở thẳng phiếu
  của trạm đó (quét trong app cũng nhận). In 100%, quét thử một tem trước khi dán.
- **Nhắc gọi dịch vụ**: cùng **khu** có dấu hiệu **hai tuần liền** (tuần từ thứ Hai) → dòng đỏ trong
  hộp nhắc màn Hôm nay + đầu màn 🐀. Sáng thứ Hai chưa ai ghi thì cặp hai tuần vừa qua vẫn được
  nhắc. Đã ghi theo trạm thì nhắc cũ theo số trạm ở lượt tuần (T2) tự tắt. App chưa từng có nhắc
  "phun định kỳ" — không có gì để bỏ.
- **🖨 IN BM.PRP.03** (một tuần: từng trạm Có / Không, ngày, loại, xử lý, chỗ ký) và **🖨 IN BM.PRP.01**
  (tháng: lưới trạm × tuần, mọi chuỗi ≥ 2 tuần liền theo khu). Nút ‹ › trên đầu màn đổi tuần /
  tháng cần in.

## Kiểm xe BM.09.01 trên hoá đơn bán trừ kho và chuyến nhận nguyên liệu (D139 — W14)

- Mục **Kiểm tra phương tiện vận chuyển** trên **Sales Invoice** (bán trừ kho — nhà máy không dùng
  Delivery Note) và **Purchase Receipt** (chuyến nhận nguyên liệu): biển số, tài xế, 4 mục (thùng
  sạch / khô / không mùi lạ; không chở chung hoá chất; không dấu hiệu côn trùng / động vật gây hại;
  thùng kín / có bạt), kết luận, người kiểm (tự ghi).
- Mục nào Không đạt → kết luận **tự Không đạt** (báo). Đủ 4 mục Đạt → tự Đạt.
- **Bán**: chưa kiểm xe / thiếu biển số → không duyệt được hoá đơn; xe Không đạt → chặn ("không xếp
  hàng lên xe này"). **Nhận nguyên liệu** (NCC thực phẩm, phụ gia, bao bì tiếp xúc thực phẩm): chưa
  kiểm → không duyệt phiếu nhập; xe Không đạt → không chặn (hàng đã tới) mà **mọi dòng chuyển Cách
  ly** → vào kho cách ly. Hoá đơn không trừ kho, phiếu trả hàng, NCC loại khác: không bắt.
- Tắt ở *SX QC Setting → Bắt kiểm xe BM.09.01*. Màn QC → Xem xét → **🖨 KIỂM XE THÁNG (BM.09.01)**.

## Nhà cung cấp được duyệt BM.07.02, tiếp nhận nguyên liệu trên phiếu nhập mua (D138 — W09, W10)

- **Supplier** (Desk) có mục *Duyệt nhà cung cấp*: **loại NCC** (nguyên liệu thực phẩm, phụ gia /
  hương liệu, bao bì tiếp xúc thực phẩm, bao bì ngoài, **cát rang**, dịch vụ), **nguồn** (trong nước /
  nhập khẩu), bảng **hồ sơ** (`SX Ho So NCC`: loại giấy, số, hết hạn, bản chụp) và ô **Đã duyệt**.
- **Bộ hồ sơ theo loại** (`sx/qc/ncc.py`, `HO_SO_CAN` — bản tạm, chờ bản BM.07.02): thực phẩm /
  phụ gia = ĐKKD + giấy ATTP (hoặc HACCP / ISO 22000) + công bố; bao bì tiếp xúc = ĐKKD + phiếu kiểm
  nghiệm bao bì; bao bì ngoài = ĐKKD; **cát rang = hợp đồng hoặc đơn hàng + ĐKKD**; dịch vụ: không.
- Tích **Đã duyệt**: chỉ Ban ISO / người được giao, và chỉ khi hồ sơ đủ + còn hạn (chặn cả Desk).
  Mua của NCC chưa duyệt / chưa phân loại / hồ sơ hết hạn: đơn mua, phiếu nhập mua, hoá đơn mua
  **chỉ cảnh báo, không chặn**. Màn QC → Xem xét → **🖨 NCC ĐƯỢC DUYỆT (BM.07.02)**.
- **Tiếp nhận BM.07.03 chuyển sang phiếu nhập mua** (Purchase Receipt có đủ ô QC như hoá đơn mua;
  hoá đơn mua có trừ kho vẫn kiểm như cũ). Luật giấy tờ theo NCC, ghi vào ô *Giấy tờ lô*:
  **nhập khẩu** → COA từng lô; **trong nước** → phiếu kiểm nghiệm năm của NCC còn hạn (hoặc COA lô);
  thiếu → **ép Cách ly**. **Aflatoxin**: nhóm hàng khai ở *SX QC Setting → Nhóm hàng phải có kết
  quả aflatoxin* (trống = chưa áp). **Cát rang**: không đòi giấy tờ thực phẩm.
- Lô **Không đạt / Cách ly → tự nhập Kho cách ly** (SX Settings). NCC loại thực phẩm thì **mọi dòng**
  phải có kết luận tiếp nhận mới duyệt được phiếu (NCC chưa phân loại: chưa bắt, để chuyển tiếp).
  Phiếu sự cố lô không đạt gắn đúng lô NCC. Truy xuất: thẻ lô hiện NCC đã duyệt chưa + giấy tờ lô.

## Kiểm tra xuất xưởng theo lô BM.08.04 (D137 — W08)

- DocType **SX Kiem Tra Xuat Xuong**: một phiếu = một lô thành phẩm = (sản phẩm, HSD). Màn QC →
  tab **Xuất xưởng** (thay tab Lưu mẫu; bên trong hai nút *Kiểm xuất xưởng* / *Lưu mẫu*).
- **Lô chờ kiểm** = hàng đã vào hộp chưa nhập kho + dòng phiếu nhập kho nháp (gồm hộp Tết). QC
  bấm **KIỂM BM.08.04** → phiếu tự tra hồ sơ lô (lượt BM.08.01 ngày NSX, sự cố mở, mẫu lưu) và
  chấm sẵn mục 1 / 8 khi có căn cứ → chấm 8 mục (Đạt / Không đạt / KAD + ghi chú / số đo), số
  mẫu, kết luận → **GỬI DUYỆT**.
- **Duyệt / trả lại**: Trưởng Ban ISO hoặc người được giao (*SX QC Setting → Được duyệt phiếu kiểm
  tra xuất xưởng*), **không phải QC đã kiểm lô đó** (kể cả khi người đó có role Ban ISO). Trả lại
  bắt buộc ý kiến. Phiếu đã duyệt bị khoá. Duyệt **Không đạt** → tự lập phiếu sự cố (nguồn Kiểm
  tra xuất xưởng, mức Cao); lô kiểm lại sau rework thì lập phiếu mới.
- **Chặn nhập kho**: thủ kho không duyệt được phiếu nhập kho có lô chưa duyệt Đạt; màn nhập kho
  báo trạng thái BM.08.04 từng dòng trước khi bấm duyệt. **Chặn bán**: hoá đơn trừ kho / phiếu
  giao / POS lô thành phẩm chưa duyệt → chặn (kiểm cả lô ERPNext tự chọn).
- **Tồn cũ không bị chặn**: *SX Settings → Áp dụng BM.08.04 từ ngày* (patch `d137_xuat_xuong` đặt
  bằng ngày cập nhật) — phiếu nhập trước ngày đó, lô tạo trước ngày đó không cần phiếu. Tắt khẩn
  cấp: *Chặn nhập kho / bán lô chưa duyệt xuất xưởng*.
- Hộp nhắc QC: phiếu chờ duyệt (chờ từ hôm qua thì mức CAO). Mẫu in A4 BM.08.04 có chỗ ký.
- ~~8 mục kiểm là tạm~~ — từ D159 (W31) theo bản giấy lần BH 01, xem mục *BM.08.04 theo phiếu giấy lần BH 01*.

## Hàng trả về vào kho riêng, khoá xuất lô thu hồi (D136 — W26)

- **SX Settings**: *Kho hàng trả về*, *Kho cách ly* (patch `d136_kho_tra_ve` tạo hai kho cạnh kho
  thành phẩm nếu chưa khai; công ty đã có kho cùng tên thì dùng lại).
- **Hàng trả về**: Sales Invoice trả hàng có trừ kho / Delivery Note trả hàng → mọi dòng hàng tồn
  kho tự nhập *Kho hàng trả về* (báo cho người lập). **Bán thẳng từ kho trả về bị chặn** — QC
  đánh giá rồi chuyển kho (Stock Entry) mới bán lại.
- **Thu hồi lô**: thẻ lô trong Truy xuất → **⛔ Thu hồi lô này** (Ban ISO / quản lý / người được
  giao, bắt buộc lý do; không chọn phiếu có sẵn thì tự lập phiếu sự cố mức Cao gắn lô). Batch có
  cờ *Đang thu hồi*; đầu thẻ Truy xuất liệt kê các lô đang thu hồi, thẻ lô có dải đỏ.
- **Khoá xuất**: Sales Invoice trừ kho, Delivery Note, POS Invoice chứa lô thu hồi → chặn (phiếu
  trả hàng thì qua). Stock Entry: chỉ cho **chuyển vào kho trả về / kho cách ly** hoặc **xuất huỷ**
  (Material Issue); đưa vào sản xuất, đóng gói lại, chuyển kho khác → chặn. Kiểm cả lô chọn qua
  bundle và lô ERPNext **tự chọn** (kiểm lại ở on_submit, cuộn lại cả chứng từ).
- **Gỡ thu hồi**: bắt buộc lý do, ghi nối lịch sử; trên Desk chỉ Ban ISO / người được giao đổi được
  cờ (hook Batch.validate).

## Sổ khiếu nại khách hàng BM.11.01 trên Issue (D135 — W13)

- Khiếu nại = **Issue** của ERPNext có tích *Là khiếu nại khách hàng* (custom field module QC:
  người khiếu nại / liên hệ, kênh, sản phẩm, **HSD**, lô, số lượng, phân loại, mức độ, kết
  luận, xử lý với khách, phiếu sự cố). Issue dùng việc khác thì app không đụng tới.
- **Gắn lô theo HSD**: nhập sản phẩm + HSD in trên hộp → app tự tìm lô (đổi HSD / sản phẩm thì
  tìm lại); không có lô khớp thì vẫn ghi, màn hình báo "chưa rõ lô".
- Màn QC → **Sự cố** → nút **Khiếu nại KH**: ghi khiếu nại (khách trong danh mục hoặc ghi tay
  tên + số điện thoại), danh sách mở / đã đóng, quá 7 ngày chưa đóng thì gắn "quá hạn",
  **🖨 IN SỔ BM.11.01** (tháng này, A4 ngang, chỗ ký).
- Phân loại **dị vật / vi sinh / dị ứng** hoặc mức Cao → tự lập **phiếu sự cố điều tra**
  (nguồn Khiếu nại, gắn lô); loại khác thì tích "Lập phiếu sự cố" hoặc bấm sau.
- **Đóng** (Resolved / Closed): Trưởng Ban ISO / người được giao, phải có kết luận + xử lý với
  khách — chặn cả Desk. ERPNext tự đóng Issue "Replied" sau N ngày thì khiếu nại được giữ mở.
- Khiếu nại đang mở → **giữ mẫu lưu** của đúng lô / đúng sản phẩm + HSD (W07); thẻ lô trong
  Truy xuất có mục "Khiếu nại khách hàng của lô này".

## Phiếu sự cố BM.08.02: gắn lô, diễn tập, nguồn mới, quyền đóng (D134 — W11)

- **Lô liên quan**: bảng `ds_lo` (`SX Su Co Lo`) thay ô "Lô thành phẩm" một lô của D133 (patch
  `d134_su_co_lo` chép sang). Màn QC → Sự cố: gõ tên sản phẩm, **HSD** (05/04/2027, 5/4/27)
  hoặc mã lô để gắn; lô thành phẩm hiện bằng HSD, lô nguyên liệu bằng mã lô. Ô "lô ảnh
  hưởng" cũ thành ghi chú tự do. Phiếu đang mở → mẫu lưu của các lô này được giữ (W07);
  thẻ lô trong Truy xuất liệt kê phiếu gắn lô.
- **Cờ Diễn tập**: phiếu lập để diễn tập vẫn xử lý / đóng như thật nhưng không vào số liệu
  (dashboard đếm riêng `so_dien_tap`), không giữ mẫu. QC tích lúc lập; sau đó chỉ người được
  đóng phiếu đổi được (bật cờ cho phiếu thật = giấu sự cố).
- **Nguồn mới** (chọn tay khi lập): Khiếu nại, Kiểm tra xuất xưởng, Hàng trả về, Kiểm xe, Động
  vật gây hại, Thiết bị đo, Kết quả kiểm nghiệm, Nhật ký cát, Đánh giá nội bộ, Phát hiện khác.
  "Vòng kiểm QC", "Tiếp nhận NL", "Nhật ký chuyền" chỉ hệ thống gắn.
- **Chỉ người có quyền mới đóng / mở lại** — chặn ở controller nên cả **Desk**: Trưởng Ban ISO,
  quản trị, hoặc người được giao ở *SX QC Setting → Được đóng / mở lại phiếu sự cố*. Trước đây
  trên Desk ai có quyền ghi (QC, QLSX, tổ Ghi sổ) đổi Trạng thái = Đóng là xong.
- Mẫu in BM.08.02 và CSV sự cố có lô liên quan + dấu diễn tập.

## Lưu mẫu 1 năm từ NSX, gắn lô, giữ mẫu sự cố, huỷ tháng có Ban ISO (D133 — W07)

- **Hạn lưu = NSX + 12 tháng** (SX QC Setting → "Lưu mẫu bao nhiêu tháng"; ô số ngày cũ
  180 không còn dùng). Mẫu không gắn lô thì tính từ ngày lấy. Patch `d133_luu_mau_mot_nam`
  nâng hạn của mẫu **đang lưu** lên ngày lấy + 12 tháng (không rút ngắn hạn nào).
- **Gắn mẫu với lô**: form *Lấy mẫu* — chọn sản phẩm rồi bấm lô theo **HSD** in trên hộp
  (mã lô ẩn, như W05); NSX / HSD lấy từ lô, hạn lưu tự tính. Lô không có trong hệ thống
  thì ghi tay HSD như cũ.
- **Giữ mẫu**: mẫu của lô có phiếu sự cố / khiếu nại **đang mở** tự được giữ — phiếu gắn
  đúng lô (ô mới *Lô thành phẩm* trên SX Su Co) hoặc ô "lô ảnh hưởng" ghi HSD / mã lô
  (05/04/2027, 05/04/27, 05.04.2027…). Ngoài ra bấm **🔒 GIỮ LẠI** (bắt buộc lý do) cho khiếu
  nại / điều tra chưa có phiếu. Mẫu đang giữ không vào đợt huỷ, không huỷ được (cả Desk).
- **Huỷ hằng tháng có Ban ISO xác nhận**: QC **không huỷ lẻ** nữa — bấm **ĐỀ XUẤT HUỶ n MẪU
  ĐẾN HẠN** → đợt `SX QC Dot Huy Mau` (mẫu chuyển *Chờ huỷ*, vẫn trong tủ, vẫn lấy ra được
  nếu có khiếu nại). Trưởng Ban ISO **XÁC NHẬN ĐÃ HUỶ** (mẫu → Đã huỷ; mẫu vừa bị giữ tự
  trả về tủ) hoặc **TRẢ LẠI** (bắt buộc lý do). **🖨 BIÊN BẢN** in A4 có cột kết quả từng
  mẫu + chỗ ký. Ban ISO vẫn huỷ lẻ được một mẫu (hỏng, mốc — trước hạn thì bắt lý do).
- Nhắc việc QC: mẫu đến hạn chưa đề xuất, đợt chờ Ban ISO xác nhận.

## Truy xuất: cân bằng lô, diễn tập, bán phải chọn lô, bột nền quá hạn (D132 — W06)

- **Bảng cân bằng lô** (thẻ lô trong Truy xuất): sản xuất / nhập = đã bán (trừ trả lại) +
  xuất khác + tồn. Chuyển kho không tính. **Đạt ≥ 98%**. Có đếm thực tế (diễn tập) thì
  tính theo số đếm + mẫu lưu đã lấy (lấy mẫu không trừ kho).
- **Diễn tập truy xuất** (BM.02.04): nút **⏱ DIỄN TẬP TRUY XUẤT** — đồng hồ chạy (giờ bắt đầu
  do server ghi), tra như khi có khiếu nại thật, tới lô cần truy bấm **KẾT THÚC DIỄN TẬP Ở LÔ
  NÀY**, ghi tồn đếm thực tế (nếu có) → lưu `SX Dien Tap Truy Xuat` (thời gian, cân bằng,
  số khách / lô NCC, ảnh chụp kết quả) và mở **bản in A4 — Phụ lục BM.02.04**. "Lần trước"
  để in lại. Ban ISO dùng ở màn QC → tab **Truy xuất** (mới; tab Xem xét cũng hiện cho Ban
  ISO — trước đây chỉ quản lý thấy).
- **Bán phải chọn lô**: hoá đơn bán trừ kho (Sales Invoice có Update Stock) / phiếu giao —
  dòng thành phẩm có quản lý lô mà chưa chọn lô (HSD) thì **không submit được** (ERPNext tự
  chọn lô FIFO = lô máy đoán). Mã thành phẩm không quản lý lô: chỉ cảnh báo. Tắt ở SX Settings
  → "Bắt chọn lô khi bán thành phẩm". Trả hàng không xét.
- **Nhắc bột nền quá 2 ngày** (hộp nhắc QC, mức cao): lô nhóm `BTP-Bot` còn tồn trên sổ kho
  quá 2 ngày kể từ ngày làm ra lô.
- Chưa làm (chờ W08 / W10): nối lô NCC với BM.07.03 trên phiếu nhập mua, hiện BM.08.04.

## Lô thành phẩm theo HSD (D131 — W05)

- **Mỗi (sản phẩm, HSD) một lô.** Mã lô `{prefix}-HSD{DDMMYY}` — hai phiếu nhập cùng mã
  cùng HSD vào CÙNG lô. Người dùng không thấy mã lô: truy xuất, nhập kho nói bằng **HSD**
  (thứ in trên hộp).
- **NSX = HSD − hạn dùng** (bộ tự công bố, D127) — ngày làm ra hộp, không phải ngày nhập
  kho. Mã chưa khai hạn dùng thì NSX = ngày nhập như cũ. Truy xuất khớp "vào hộp" ĐÚNG
  ngày NSX cho lô theo HSD (lô cũ vẫn khớp theo cửa sổ ngày).
- **Tách dòng theo HSD**: "Vừa vào hộp" chia phần còn lại theo ngày đóng hộp (mới nhất
  trước — phần đã nhận là hàng đóng trước), mỗi ngày → một HSD → một dòng. Nút *Tải tất cả*
  và bấm một mã đều ra đủ dòng theo HSD. Thêm mã đã có dòng → mở bàn số, dòng HSD khác
  của mã là ô bấm trên đó (D153). Hai dòng cùng mã cùng HSD → bàn số chặn ngay; duyệt cũng
  chặn, bảo gộp.
- **Lô cũ chưa có HSD**: thẻ *Lô cũ chưa có HSD* (màn Nhập kho + Quản lý, tự ẩn khi hết) —
  liệt kê lô thành phẩm không HSD (còn tồn trước), HSD điền sẵn = NSX + hạn dùng; thủ kho
  soát theo bao bì rồi **GHI HSD**. Không ghi đè HSD đã có, không nhận HSD trước NSX.
  Hàng còn trong kho thì nên **kiểm kê** (D154): đếm theo HSD in trên hộp — một lô cũ có thể
  chứa hộp nhiều HSD, ghi một HSD cho cả lô là sai.
  Lô **đã hết hàng** thì bấm **DỌN LÔ ĐÃ HẾT HÀNG** (D258) — ghi HSD ước tính một lượt, có xem trước. Lô **tồn cũ**
  `…-TONCU` (D191) không nằm trong thẻ: cố ý không có HSD.

## Danh mục sản phẩm tự công bố (D127 — W28)

DocType **SX San Pham Cong Bo** (Desk → *SX San Pham Cong Bo*): 16 sản phẩm theo bộ tự
công bố — số bản, tên, loại (Bánh / Bột / Chè), TCCS áp dụng, **hạn sử dụng (tháng)**,
quy cách, cờ **có lạc / có sữa bột / có dừa**. Mỗi mã hàng gắn về một sản phẩm qua ô
**"Sản phẩm tự công bố"** trên Item (form sản phẩm có tab *Mã hàng* liệt kê mã đã gắn).

- `bench migrate` tạo sẵn 16 bản theo danh sách 08/10/2026: 8 bánh 01–08/2023 (9 tháng),
  Bột đậu xanh dinh dưỡng 09/2021, Chè đậu đen cốt dừa 10/2021 (có dừa, có lạc), 6 bột
  01–06/HOANGGIANG/2026 (12 tháng). **14 tên để "điền tên"** — Ban ISO sửa theo bản công
  bố, điền TCCS, quy cách, cờ dị ứng, rồi **gắn mã hàng** (patch không tự gắn: gắn sai là
  QC bật ô thử lạc cho nhầm vị).
- **HSD mặc định** lúc nhập kho / vào hộp Tết = ngày + **số tháng** của sản phẩm (cộng
  theo lịch: 31/05 + 9 tháng = 28/02). Mã chưa gắn sản phẩm thì vẫn theo "Shelf Life In
  Days" như cũ; không khai gì thì bắt nhập HSD theo bao bì.
- **QC**: vị bột gắn sản phẩm *có lạc* thì tự bật phần lạc (B1, B2, B7) — cộng thêm danh
  sách "Vị bột có lạc" trong SX QC Setting, không thay nó.

## Bỏ CHỐT — kho và lương tự đồng bộ (D123)

Không còn nút **Chốt Ghi sổ / Chốt Vào hộp / Huỷ chốt**. Báo mẻ, báo cán, bảng vào hộp
**sửa / xoá lúc nào cũng được**, kể cả ngày cũ.

- **Lưu báo mẻ** → vài giây sau hệ thống tự đưa chứng từ kho tầng 2 về khớp: báo thêm mẻ
  thì ghi **thêm phần chênh** (cùng lô của mã trong ngày), bớt mẻ thì rút chứng từ mới
  nhất của mã đó rồi ghi lại phần thiếu; mã không đổi không bị đụng.
- **Lưu bảng vào hộp** (Ghi hộp, Vào hộp Tết, Desk) → tự ghi đè ngày đó trong phiếu lương
  tháng, gỡ người không còn trong bảng, đối chiếu sổ nợ đơn giá.
- **Lịch "Đồng bộ kho & lương"** (màn Quản lý, thay lịch chốt): ô ngày có nhãn KHO / LƯƠNG —
  xanh = đã khớp, cam = đang chạy, **đỏ = lỗi** (thiếu tồn, thiếu giá vốn, bột đã dùng để
  nhập TP nên không rút được, phiếu lương đã duyệt…). Bấm ngày xem lỗi, **KHAI GIÁ VỐN**,
  **THỬ LẠI**. Đầu thẻ đếm số ngày đang lỗi.
- Chạy nền ngay sau khi lưu; lưới an toàn: job mỗi 5 phút (`scheduler_events`). Ngày đang
  lỗi không tự thử lại — sửa số liệu (lưu lại là xoá lỗi) hoặc bấm Thử lại.
- Cần worker + scheduler của bench đang chạy (`bench start` / supervisor như thường lệ).
- **Patch `d123_bo_chot`**: mở lại ngày / bảng đã chốt (chứng từ đã sinh GIỮ NGUYÊN, ghi vào
  sổ cái đồng bộ); ngày có số liệu chưa từng chốt trong 3 ngày gần đây thì tự đồng bộ,
  cũ hơn thì hiện đỏ "ngày cũ chưa từng chốt" chờ quản lý xem lại rồi bấm Thử lại.
- Cần `bench --site site1.local migrate`.

## Vào hộp Tết (D122) — một màn, một lần lưu

Vai trò mới **`SX QC Tet`** ("QC vào hộp Tết", không vào Desk) → tab **🧧 Vào hộp Tết**.
Quản lý tạo tài khoản ở thẻ Tài khoản portal (chọn vai "QC vào hộp Tết"); quản lý cũng
vào được tab này.

1. **+ THÊM MÃ HÀNG** (hoặc **QUÉT HỘP**) → nhập số theo **thùng + hộp**.
2. **HSD** tự điền = ngày + Shelf Life của mã; mã chưa khai thì hỏi ngay; bấm ô HSD để sửa
   theo HSD in trên hộp.
3. **LƯU — TẠO PHIẾU NHẬP KHO** (một lần) → cùng lúc:
   - **phiếu nhập kho NHÁP** (nguồn "Tết", mỗi dòng có HSD) — **thủ kho đếm và duyệt** ở
     màn Nhập kho như mọi phiếu; duyệt mới vào kho, có lô + HSD để truy xuất;
   - **sản lượng công nhật** vào bảng vào hộp của ngày (không tính khoán theo người).
- Phiếu nháp ghi nhầm: bấm ✕ ở "Phiếu Tết gần đây" (hoặc thủ kho xoá nháp) → xoá luôn
  dòng công nhật đi kèm. Phiếu đã duyệt thì thủ kho huỷ ở màn Nhập kho.
- Ngày đã chốt Vào hộp thì không ghi Tết vào ngày đó được.
- Màn Nhập kho: phiếu Tết có nhãn 🧧; nhiều phiếu nháp thì duyệt lần lượt (cũ trước).
  Hàng Tết đang chờ duyệt không hiện lại ở "vừa vào hộp, chưa nhập kho".
- Cần `bench --site site1.local migrate` (thêm cột `nguon` cho phiếu nhập + tạo role).

**D124 — chỉ hàng Tết, một bàn số.** Danh sách chọn/quét chỉ bày mã thuộc *SX Settings →
Nhóm Hàng Tết* (kể cả nhóm con); để trống thì tự lấy Item Group có tên chứa "Tết"; không có
nhóm nào thì bày mọi thành phẩm kèm dòng nhắc. Chọn mã là vào thẳng bàn số: tab THÙNG /
HỘP (mỗi tab một số, tổng tự cộng), ô HSD điền sẵn theo Shelf Life với nút +3/+6/+9/+12
tháng — bấm LƯU một lần là xong dòng. Server cũng chặn mã không phải hàng Tết.

## Tốc độ tải trang (D120)

- **Trình duyệt:** các thẻ trên một màn tải SONG SONG (trước: nối đuôi, 8 thẻ = 8 lần
  chờ); dữ liệu khởi động nhúng sẵn trong HTML; Google Fonts không còn chặn hiển thị.
- **Server:** bỏ truy vấn lặp theo từng mã / từng lô — BOM, tồn Bin, tồn theo lô, quy
  đổi ĐVT, nợ vào hộp, nợ giá phiếu lương đều đọc gộp một lần; nhớ tạm trong một
  request (`sx.utils.nho`, xoá khi BOM / Item / bảng đơn giá đổi). Lưu đồ tầng 1
  (tab Ghi sổ) từ ~12 truy vấn MỖI lô xuống ~8 truy vấn cho cả màn.
- **Index** cho các cột lọc nhiều (ngày, trạng thái nợ, `Stock Entry.custom_lo_rang`…)
  — cần `bench --site site1.local migrate` một lần.
- `scripts/test-tocdo.py` đếm truy vấn với dữ liệu nhỏ và lớn — phải bằng nhau.
- **D121 — danh mục theo màn:** `get_boot` chỉ còn phần nhẹ theo ngày; danh mục báo
  mẻ / vào hộp / mã quét tải MỘT lần khi màn cần nó mở (`portal.danh_muc`). Màn Quản lý
  không còn dựng danh mục nó không dùng. Thủ kho giờ có bảng mã quét (trước không có
  nên nút quét ở Nhập kho không tra được).
- **D121 — sổ nợ vào hộp chỉ đọc:** trừ nợ chạy lúc QC lưu / chốt bảng vào hộp (hook
  `SX Bang Vao Hop`), không còn ghi database mỗi lần mở thẻ.

## Giao diện máy tính (D119)

Thanh điều hướng **luôn ở đáy màn hình** (cả điện thoại lẫn máy tính). Từ 900px bề ngang:
thanh ngày nằm **trên header**. Màn **Quản lý** theo bản thiết kế: hai cột từ 1100px
(trái: QC treo việc, sổ nợ, lịch Chốt ngày — phải: Truy xuất, Phiếu lương, Tài khoản),
dưới là Tồn BTP theo luồng và khu **Theo dõi** (KPI, biểu đồ sản lượng + liên kết nhanh,
các bảng dạng lưới), chữ/nút gọn hơn cho chuột. Các màn nhập liệu giữ cỡ chữ và vùng
chạm lớn. Font Be Vietnam Pro.

## Chốt ngày bằng lịch tháng (D117)

Màn Quản lý: thẻ **📅 Chốt ngày** (thay thẻ chốt theo ô ngày cũ). Mỗi ô ngày có hai chấm
**GS** (Ghi sổ) và **VH** (Vào hộp): cam = có số liệu chưa chốt, xanh = đã chốt, xám =
không có gì. Đầu thẻ đếm số ngày còn chưa chốt. Bấm một ngày → xem nhanh báo mẻ, báo cán,
rang đỗ, vào hộp (theo mã, theo người) → thấy ổn bấm **CHỐT GHI SỔ / CHỐT VÀO HỘP** ngay
dưới (huỷ chốt cũng ở đó). Thiếu giá vốn thì hiện bước khai giá trước (D116).

## Mã nguyên liệu chưa có giá vốn (D116)

Lỗi ERPNext "Valuation Rate for the Item …, is required to do accounting entries" xảy ra
khi một mã (hay gặp: vani, màu, phụ gia) **chưa từng nhập mua có đơn giá** và Item cũng
chưa khai Valuation Rate — thường vì kho cho tồn âm nên dùng trước khi nhập.

- Bấm **CHỐT GHI SỔ**: nếu có mã như vậy, hiện cửa sổ **Khai giá vốn** liệt kê hết các mã,
  nhập giá ước tính mỗi đơn vị kho (điền sẵn theo giá mua / giá chuẩn trên Item nếu có) →
  **LƯU GIÁ & CHỐT TIẾP**. Giá ghi vào `Item.valuation_rate` (có comment lưu vết), chỉ
  cho mã đang thiếu; nhập mua có giá sau này sẽ thay giá này.
- **Bán thành phẩm không bao giờ bị hỏi giá** (D118): bột nền / đỗ ủ / đỗ vỡ tính từ giá
  đỗ theo hao hụt thật của phiếu rang → tách vỏ → nghiền gần nhất; đường hoán, bột bánh,
  bột đậu tính theo BOM từ giá nguyên liệu (lồng nhiều tầng). Chỉ hỏi nguyên liệu mua
  ngoài thật sự thiếu giá (đỗ xanh, vani…). Giá tự tính ghi vào Item.valuation_rate kèm
  comment "TỰ TÍNH", trong cùng giao dịch với lần chốt.
- Duyệt nhập kho TP gặp mã thiếu giá (bao bì…) thì báo rõ tên mã, nhờ quản lý khai.
- Trên Desk: Item → ô **Valuation Rate**. Tốt nhất vẫn là nhập mua (Purchase Invoice) có giá.

## Truy xuất nguồn gốc 2 chiều (D115) — thẻ "Truy xuất" ở màn Quản lý

**Tìm lô:** quét mã vạch hộp (hoặc chọn sản phẩm) + nhập **HSD in trên hộp** → ra lô.
HSD lệch (in sai 1 ngày) thì gợi ý các lô HSD ±7 ngày. Hoặc gõ mã lô (đủ hoặc một phần)
của bất kỳ thứ gì: lô TP, lô bột, lô đỗ / đường NCC. Bấm mã lô bất kỳ trong kết quả là
truy tiếp lô đó.

**Một lô thành phẩm hiện:**
- ⬅ **Nguồn gốc nguyên liệu**: bột bánh → bột nền (ngày rang, loại đỗ) → đỗ vỡ → đỗ ủ →
  lô đỗ NCC, đường, …; mỗi lô mua về kèm **nhà cung cấp, hoá đơn, lô NCC, kết luận tiếp
  nhận (BM.07.03)**. Theo đúng lô ghi trên phiếu kho (FIFO lúc sinh phiếu).
- 🏭 **Quá trình**: từng ngày (rang, làm bột, vào hộp, nhập kho) — ai vào hộp bao nhiêu
  hộp, lượt QC và mục **Không đạt**, sự cố.
- ➡ **Đi đâu**: bán cho ai (Delivery Note / Sales Invoice, có trả lại), xuất khác, còn tồn.
- 👥 **Khách đã nhận**, 🧪 **mẫu lưu**, ⚠ sự cố ghi theo lô.

**Một lô nguyên liệu / bán thành phẩm** (thu hồi): đi xuôi tới MỌI lô thành phẩm làm từ
nó, rồi gộp danh sách khách đã nhận — đây là danh sách phải gọi khi thu hồi.

**Giới hạn — màn hình nói ra, không giấu:**
- Thành phẩm không gắn bảng vào hộp nào → người vào hộp khớp **theo ngày**: các ngày đóng
  mã đó từ lần nhập kho trước (tối đa 7 ngày) tới ngày nhập lô.
- Lô nhập lúc **chưa có BOM** (sổ nợ BOM): nguyên liệu trừ bù FIFO ở ngày hạch toán, không
  phải đúng lô bột đã dùng.
- Phần "bán cho ai" chỉ có khi bán bằng Delivery Note / Sales Invoice trên ERPNext **có
  chọn lô**. Lô mua phải nhập bằng Purchase Invoice/Receipt có lô (README mục cài đặt).
- Lô TP nhập trước D114 không có HSD → tìm bằng mã lô.

Ô "nhập mã batch TP" cũ ở màn Quản lý đã thay bằng thẻ này. Không cần migrate.

## Hạn sử dụng (HSD) lô thành phẩm lúc nhập kho (D114)

- Mỗi dòng phiếu nhập kho có ô **HSD** (dưới tên sản phẩm). Mặc định = **ngày phiếu +
  "Shelf Life In Days"** của mã hàng (Item → tab Inventory); hiện chữ "· mặc định".
  Bấm vào để sửa theo HSD in trên bao bì (có nút nhanh +3/+6/+9/+12 tháng) — từ D153 là
  cùng bàn số với số thùng / hộp.
- Duyệt phiếu ghi vào lô ERPNext: `Batch.manufacturing_date` = ngày phiếu,
  `Batch.expiry_date` = HSD của dòng. Xem / lọc cận date ở Desk → Batch.
- Mã **chưa khai Shelf Life** mà thủ kho cũng chưa gõ HSD → **không duyệt được**, báo
  rõ dòng nào. Cách gỡ lâu dài: khai Shelf Life In Days cho mã đó một lần.
- HSD phải sau ngày nhập. Sửa số đếm, "Tải tất cả vào phiếu", "Huỷ & lập lại" đều giữ HSD.
- Lô nhập TRƯỚC D114 không có HSD — nếu cần thì sửa tay trên Desk (Batch → Expiry Date).
- Cần `bench --site site1.local migrate` (thêm cột `hsd` vào SX Phieu Nhap TP Item).

## Nhiều QC cùng ghi vào hộp (D113)

- **Mỗi QC chỉ thấy và sửa dòng mình ghi**; tổng trên màn Ghi hộp và lịch tháng của QC
  cũng chỉ là phần của họ. **Quản lý** thấy / sửa mọi dòng (mỗi dòng ghi tên người nhập).
- **Lưu kiểu gộp**: máy gửi các dòng của mình kèm mã dòng + danh sách mã đã biết; server
  chỉ xoá / sửa dòng của người gửi mà máy đó đã biết. Trước D113 máy gửi cả bảng và server
  thay hết — QC này lưu là **mất dòng của QC kia** mà không báo gì.
- Ăn ca gộp theo từng công nhân, chỉ gửi phần vừa đổi.
- Mất mạng: hàng chờ gửi lại không làm nhân đôi dòng; lưu vào hàng chờ không xoá trắng màn.
- Dòng cũ (trước D113): patch gán người ghi = người tạo bảng.
- Đánh đổi đã chọn: hai QC không thấy nhau nên có thể chấm trùng một người — phân công
  mỗi QC một nhóm người / một dãy bàn.

## Công nhật và nợ vào hộp (D101)

Xưởng có hai kiểu làm ra hộp: **công khoán** (trả theo hộp) và **công nhật** (trả theo
ngày). Trước D101 chỉ công khoán có chỗ chấm, và thủ kho **bị chặn** duyệt phiếu nhập
vượt số đã chấm (D70) — hàng công nhật đóng thì không bao giờ nhập kho được cho gọn.

**1. Công nhật chấm ở màn Ghi hộp.** Nút **★ Chấm hộp CÔNG NHẬT**: chọn mã → số hộp,
y như chấm một người. Dòng đó:
- tính vào tổng sản lượng và vào **trần nhập kho**;
- **không** tính lương khoán, không đơn giá, không nợ đơn giá, không chấm ăn ca;
- không gắn tên ai (DB: `cong_nhat = 1`, `nhan_vien` rỗng).

Vào hộp vì thế là **số đếm đầy đủ** của xưởng: khoán + công nhật.

**2. Kho nhận vượt số chấm → ghi nợ, không chặn.** Thủ kho duyệt phiếu nhập nhiều hơn số
đã chấm (khoán + công nhật, cùng khoảng 30 ngày như trần cũ) thì phiếu vẫn qua, hàng vẫn
vào kho; phần vượt thành một dòng **sổ nợ vào hộp** (`SX No Vao Hop`). Màn nhập kho nói
trước khi bấm duyệt. Mã chưa chấm lần nào cũng tính (trần 0).

**3. Nợ tự trừ khi chấm bù.** Card *Nợ vào hộp* (màn Ghi hộp cho QC, màn Quản lý): QC
chấm bù cho đúng người, hoặc dòng Công nhật nếu công nhật đóng — mở card là nợ tự trừ,
nợ cũ trả trước. **Không có nút "đã chấm bù"** bấm tay. Quản lý **Bỏ qua** được từng dòng
(bắt buộc lý do — hàng trả về nhập lại…). Huỷ phiếu nhập → nợ của phiếu *Đã huỷ*.

Nợ là **sổ gộp theo mã**, không theo ngày: chấm hôm nay cho hàng chưa chuyển kho cũng trừ
nợ hôm qua, rồi khi hàng đó vào kho sẽ sinh nợ mới. Tổng nợ luôn bằng đúng phần kho nhận
vượt số chấm.

**Bỏ hết nợ trước một mốc** (vd. tháng trước), từ đó chỉ tính từ mốc: lệnh bench
`sx.api.khotp.bo_no_vh_truoc` — xem D230.

## Module QC — kiểm tra chất lượng (BM.08.01 / BM.08.02)

Nằm gọn trong module `qc` để sau muốn tách thành app riêng chỉ là chuyển thư mục.
Chi tiết ở [`sx/qc/README.md`](sx/qc/README.md); ở đây chỉ nói cái cần biết khi cài.

| Màn | Việc |
|---|---|
| `#/qc` | ba thẻ lượt trong ngày (Đầu sáng / Trưa / Cuối chiều) kèm khung giờ, hộp nhắc việc đang treo |
| `#/qc/round/:id` | làm một lượt — một trang dài theo trình tự công đoạn, tự lưu, thanh đáy cố định |
| `#/qc/incidents` | sổ sự cố, ghi xử lý tại chỗ; nút **Đóng** chỉ hiện với Ban ISO |
| `#/qc/luumau` | **tủ lưu mẫu** (D100): lấy mẫu theo lô, mẫu đến hạn huỷ đứng đầu, tìm theo lô khi có khiếu nại |
| `#/qc/history` | dải tuần — chỗ thiếu tự lộ ra, kèm nút in tờ ngày A4 |
| `#/qc/review` | lưới tháng × lượt + KPI + ký *đã xem xét* + in cả tháng + xuất CSV |

Ba luật nằm trong code chứ không nằm trong lời dặn:

1. **Ghi tại chỗ** — server đặt giờ bắt đầu / hoàn tất, mỗi giá trị kèm giờ trên máy QC.
   Ghi muộn **không bị chặn**, chỉ gắn cờ: chặn thì người ta ghi bừa cho kịp giờ, mà đó
   mới là thứ phá hồ sơ.
2. **Để trống, không điền bù** — mục áp dụng mà bỏ trống thì phải có lý do trong ghi chú.
   Ép đủ ô là dạy người ta bấm *Đạt* cho xong.
3. **Lệch → sự cố** — Không đạt hoặc vượt ngưỡng thì lúc hoàn tất tự lập phiếu sự cố,
   gắn hai chiều với lượt. Không có nút bỏ qua.

Sự cố của tổ Ghi sổ (hỏng máy, mất điện…) **cũng vào cùng sổ** `SX Su Co` từ D87 — một sổ
cho cả nhà máy, vì hai sổ nghĩa là hai chỗ phải nhớ đi xem, và cái không ai nhớ thì không
ai đóng. Patch `d87_gop_su_co` chuyển dữ liệu cũ sang lúc `migrate`, chạy lại không nhân
đôi; bảng con cũ giữ nguyên để đối chiếu.

**Kiểm nguyên liệu đầu vào (BM.07.03)** gắn vào **Purchase Invoice** (không phải Purchase
Receipt — kho nguyên liệu ở đây nhập thẳng bằng hoá đơn mua). Kết luận nằm ở **từng dòng
hàng** vì một hoá đơn có thể ba mặt hàng ba lô. Lô *Không đạt* / *Cách ly* tự thành phiếu
sự cố khi duyệt hoá đơn.

## Bảng đơn giá khoán (`SX Bang Don Gia`)

Đơn giá khoán phụ thuộc **mã hàng × cách làm** (làm tay / máy hỗ trợ…). Dòng để trống
cách làm là **giá chung** cho mã đó.

- **Một bảng là đủ.** Giá đổi thì sửa ngay trên bảng đó, lưu là áp dụng — không phải
  lập lại mỗi tháng, và không phải submit.
- Muốn **giữ giá cũ để đối chiếu** thì lập bảng thứ hai với `Hiệu lực từ ngày` mới.
  Ngày sản xuất nào dùng bảng có hiệu lực gần nhất **trước** ngày đó. Chấm bù cho một
  ngày cũ hơn mọi bảng thì dùng bảng sớm nhất, không để rơi về "không có giá".
- **Thêm nhiều mã cùng lúc:** nhiều mã chỉ khác vị nhưng gia công y hệt nhau. Mục
  *Thêm nhiều mã cùng lúc* cho chọn cả cụm, điền một đơn giá, bấm Lưu — mỗi mã thành
  một dòng. Mã đã có thì cập nhật giá, không tạo dòng trùng.
- Số tiền **đã chấm không bị sửa theo**: bảng vào hộp lưu đơn giá và thành tiền ngay
  lúc ghi; sửa bảng giá chỉ ảnh hưởng những lần chấm sau đó.

## Nạp tồn đầu để chạy thử (`seed_ton_dau`)

Site mới chưa có tồn NVL thì chốt ngày sẽ chặn "không đủ tồn kho". Lệnh này nạp
tồn đầu cho **mọi NVL + bao bì xuất hiện trong BOM**, số lượng suy thẳng từ định mức
(cộng nhu cầu 1 mẻ của từng BOM active rồi nhân số mẻ) nên tỉ lệ giữa các NVL đúng
theo công thức thật:

```bash
SITE=site1.local
bench --site $SITE execute sx.seed.seed_ton_dau                              # xem trước (mặc định)
bench --site $SITE execute sx.seed.seed_ton_dau --kwargs "{'dry_run': 0}"    # ghi thật, 20 mẻ
bench --site $SITE execute sx.seed.seed_ton_dau --kwargs "{'so_me': 50, 'dry_run': 0}"
```

- **Gọi trần = xem trước** — in bảng dự kiến, không ghi gì. Cả module dùng chung một
  quy ước này; gõ giá trị không hiểu được (`'true'`, `'yes'`) thì lệnh DỪNG chứ không
  đoán, vì đoán sai ở đây là chứng từ kho đã submit.
- **Không bịa giá vốn.** Giá lấy theo thứ tự: giá vốn đang chạy của kho (Bin) →
  `Item.valuation_rate` → giá mua gần nhất. Không có gì cả thì lệnh dừng và liệt kê
  item để đi khai giá. Đang dựng site thử mà chấp nhận giá bịa thì thêm
  `'gia_mac_dinh': 1000`.
- **Item có lô: ghi đúng phần thiếu.** Phiếu kiểm kê đặt số lượng cho RIÊNG lô ghi
  trong dòng, nên lô `TD-` chỉ nhận `mục tiêu − tồn các lô khác`; tổng kho ra đúng
  mục tiêu chứ không cộng dồn.
- **Item đã đủ tồn thì bỏ qua**, chỉ nâng item đang thiếu lên mức mục tiêu — chạy trên
  site có số thật cũng không thổi bay tồn đang đúng.
- Sinh **1 Stock Reconciliation** (purpose *Stock Reconciliation*, chênh lệch vào Stock
  Adjustment). Không dùng *Opening Stock* vì purpose đó đòi tài khoản Temporary Opening
  mà nhiều site chưa lập.
- Item có lô tự tạo lô `TD-DDMMYY` (chạy lại thì tái dùng lô cũ, không đẻ thêm).
- Item chưa có `valuation_rate` lẫn giá mua gần nhất thì tạm dùng `gia_mac_dinh`
  (mặc định 1000) và **liệt kê rõ item nào** — sửa giá thật trên Item rồi chạy lại.

Cách này thay cho việc bật **Allow Negative Stock**: tồn âm làm giá vốn trôi và che mất
FIFO theo lô, tức là che đúng phần cần test.

**Còn phải làm tay:** Activity Type + đơn giá (**bắt buộc — không có thì bảng vào hộp trống**),
BOM **tầng 3 + Item TP + bao bì** + map `custom_activity_type` cho từng SKU (CH-13 chốt: chủ
đầu tư tự tạo trên ERPNext; chưa có thì vẫn ghi được lương khoán, chỉ **chưa sinh lệnh SX
nhánh TP** — D23), Manufacturing Settings, tồn đầu, 2 user tablet — xem `docs/CODER-PACK.md` §8.

## Thay đổi 28/07 (sau khi chạy thử trên site)

- **D17 — bỏ BTP "Hỗn hợp màu đỏ/vàng":** màu + nước cho thẳng vào BOM đường hoán khoai
  môn/cốm theo đúng tỉ lệ. Bớt 2 item + 2 BOM + 2 lần báo mẻ/ngày.
- **D20 — đơn giá khoán lấy từ Activity Type:** bỏ hẳn bảng giá riêng
  (`SX Don Gia Vao Hop`). Activity Type là *loại công việc* ("Vào hộp 300"), map từ Item
  qua `custom_activity_type` — nhiều SKU cùng quy cách dùng chung một loại. Một nguồn giá
  duy nhất; đổi giá chỉ sửa ở Activity Type.
- **D19 — bảng vào hộp gọn lại:** chỉ hiện công nhân **nhóm công khoán** (cấu hình ở
  `SX Settings`, chưa điền thì tự dò nhóm có tên chứa "khoán"), và chỉ hiện **tên gọi**
  — trùng tên mới thêm họ ("Nga Trương" / "Nga Nguyễn"), trùng cả họ thì viết tắt tên đệm
  ("Nga Trương T."). Tên đầy đủ xem được khi rê chuột.
- **D18 — bỏ card "Nhập bột":** chốt ngày tự nhập bột cho lô R **rang hôm trước**
  (đã qua khâu nghiền). QC không bấm; kho + truy xuất + trừ đỗ giữ nguyên. Lô R còn đọng
  (rang lâu mà chưa vào kho) hiện ở dashboard quản lý để phát hiện bất thường.
- **D21 — bỏ "phương thức" (Thủ công / Máy hỗ trợ):** đơn giá vốn theo Activity Type nên
  phương thức không ảnh hưởng lương.
- **D23 — bảng vào hộp ghi theo LOẠI CÔNG VIỆC, không phải theo SKU:** chạm công nhân → chọn
  **Activity Type** (hiện kèm đơn giá + số SKU) → nhập số lượng. SKU chỉ là chi tiết bên trong:
  loại **0 SKU** → ghi thẳng (chỉ tính lương, không sinh lệnh SX tầng 3); **1 SKU** → tự gán;
  **≥2 SKU** → hỏi thêm 1 bước. Nhờ vậy portal chạy được ngay cả khi Item TP + BOM tầng 3
  (Phase 0) chưa nhập — trước đây picker rỗng nên QC không ghi được gì.
- **D22 — lương khoán ghi thẳng vào `SalaryProduct`** (app lam-luong, GATE-B đã chốt):
  1 phiếu/người/**tháng** (PLK), child `luongkhoan` **1 dòng/ngày** với 6 slot
  `sp/sl/dg/tt` (`sp` = tên Activity Type). Chốt ngày **upsert đúng dòng ngày đó** và để phiếu
  ở **DRAFT** (`status = "Nháp"`) cho bộ phận lương duyệt cuối tháng — chốt lại = ghi đè, không
  cộng dồn. Huỷ ngày chỉ **gỡ dòng ngày đó**, các ngày khác giữ nguyên. Không đụng chuyên cần /
  bảo hiểm (ăn ca / ăn đêm từ 29/07 do QC chấm — xem D30).

## Thay đổi 29/07

- **D24 — huỷ chốt ngày để sửa:** chốt xong mới phát hiện sai thì bấm **HUỶ CHỐT NGÀY** trên
  thẻ Chốt ngày. Hệ thống thu hồi **toàn bộ** chứng từ kho của ngày đó (lệnh SX + phiếu kho
  tầng 3 → tầng 2 → phiếu nhập bột, hoàn lại đỗ) và **gỡ dòng lương khoán của ngày đó** khỏi
  phiếu lương tháng, rồi tự tạo lại **phiếu nháp giữ nguyên số liệu** để sửa. Sửa xong **phải
  chốt lại** thì kho + lương mới ghi lại. Không có đường nào sửa số đã chốt mà kho/lương
  không đổi theo.
- **D25 — thanh chọn ngày:** ◀ ▶ / chọn ngày / *Hôm nay* ngay trên đầu portal. Mọi thẻ (ghi số
  lẫn vào hộp) đọc theo ngày đang chọn, có nhãn `🔒 đã chốt` / `✎ ngày cũ`. Thẻ Xuất đậu giờ
  **liệt kê các phiếu đã ghi trong ngày** và huỷ được phiếu ghi nhầm (chỉ khi chưa nhập bột —
  đã nhập bột thì phải huỷ chốt ngày đó trước, vì đỗ đã trừ kho).
- **D26 — bảng vào hộp gộp theo người:** dòng của cùng một công nhân xếp liền nhau (sắp ở
  controller nên bản in và Desk cũng vậy), nhiều dòng thì có dòng *Cộng*. **Bấm vào số lượng
  để sửa tại chỗ** khi chưa chốt.
- **D27 — nút Copy sản lượng gửi nhóm:** copy ra text dán thẳng vào nhóm chat —
  `Khanh (Vào hộp 170: 29, Vào hộp 300: 50)`, mỗi người 1 dòng, kèm ngày + tổng. Công nhân tự
  theo dõi và đối chiếu.

- **D33 — dọn màn nhập liệu, chuyển việc theo dõi + chốt sổ sang Quản lý:**
  - **Chốt ngày** rời màn *Vào hộp* → sang màn **Quản lý**. QC#2 giờ chỉ nhập bảng vào hộp;
    người chốt sổ là quản lý. Vừa gọn màn nhập liệu, vừa siết đúng hướng §2.1 —
    **người nhập số không còn là người chốt sổ**. ⚠️ Đây là đảo lại D9: tài khoản
    `SX Vao Hop` KHÔNG chốt ngày được nữa, phải dùng tài khoản quản lý.
  - **Lưu đồ tồn BTP** rời màn *Ghi số* → sang **Quản lý**, thêm chặng đầu *Đỗ ở xưởng*.
  - Màn Quản lý giờ là **thẻ (chốt ngày + lưu đồ) ở trên, dashboard theo dõi ở dưới** —
    chốt ngày là việc làm mỗi ngày nên không để nó nằm dưới đáy sau 6 bảng thống kê.
  - Bỏ bảng *Tồn BTP hiện tại* ở dashboard vì thẻ lưu đồ đã hiện đủ và rõ hơn; banner
    cảnh báo tồn âm vẫn giữ.
  - Kết quả: màn *Ghi số* còn 4 thẻ, màn *Vào hộp* còn 2.
- **D32 — lưu đồ tồn bán thành phẩm 2 nhánh bánh / bột đậu:** thẻ **Tồn bán thành phẩm
  theo luồng** vẽ cả 2 dây chuyền tầng 2/3, mỗi chặng liệt kê từng loại kèm tồn thật:
  - *Bánh đậu xanh*: Bột nền + Đường hoán → **Bột bánh (8 loại)** → TP bánh hộp
  - *Bột đậu*: Bột nền → **Bột đậu (8 công thức)** → TP túi/hộp
  - Vẽ **cùng nhịp với lưu đồ tầng 1**: mỗi chặng là một ô *nhãn → số tổng to → chi tiết*,
    mũi tên nối các chặng, ô còn hàng thì nổi lên, ô hết hàng mờ đi
  - **Loại tồn 0 không hiện** (D34): 8 loại bột bánh mà ngày thường chỉ chạy 2-3 loại, liệt kê
    cả 8 thì phần đang có hàng chìm nghỉm. Tồn **âm vẫn hiện** và viền ô đỏ — đó là lỗi số
    liệu cần thấy ngay, không phải thứ để lọc đi
  - Bột bánh / bột đậu hiện thêm **quy ra số mẻ** (theo cỡ mẻ chuẩn của BOM) — nhìn là biết
    còn đủ mấy mẻ nữa
  - **Chỉ đọc, không có nút.** Tầng 2/3 không bấm công đoạn được: bột bánh/bột đậu sinh khi
    báo mẻ và bị trừ lúc TP vào hộp (backflush — D8)
- **D31 — thẻ ghi sổ chạy theo LƯU ĐỒ sản xuất, có tồn bán thành phẩm:** thay thẻ *Xuất đậu*
  bằng thẻ **Luồng sản xuất**. QC bấm **XUẤT KHO ĐỖ** → sinh phiếu chuyển kho *Nguyên liệu →
  Xưởng sản xuất* (đỗ FIFO theo lô NCC) và ra mã lô R để ghi thẻ. Mỗi lô hiện thành một dãy ô
  **Đỗ ở xưởng → Đỗ ủ → Đỗ vỡ → Bột nền**, mỗi ô ghi **tồn thật đọc từ kho**, ô nào còn hàng thì
  có nút công đoạn kế tiếp:
  - **Luộc + rang** → Đỗ ủ · **Tách vỏ** → Đỗ vỡ · **Nghiền bột** → Bột nền
  - Mỗi nút: *Hoàn tất cả lô* (lấy hết tồn) hoặc *Nhập số cụ thể* (kg vào + kg ra cân thật),
    hao hụt từng công đoạn được ghi nhận
  - Chứng từ sinh ra là **Stock Entry Repack** — không cần BOM cho các chặng này, vì hao hụt
    mỗi mẻ mỗi khác
  - Batch: `{lô R}-U` (đỗ ủ) · `{lô R}-V` (đỗ vỡ) · `{lô R}` (bột nền, giữ quy ước cũ) —
    Batch trong Frappe là duy nhất toàn hệ thống nên các chặng phải có hậu tố riêng
  - ⚠️ **Chốt ngày KHÔNG còn tự nhập bột** (đảo lại D18): đỗ giờ nằm ở kho Xưởng dưới dạng
    đỗ ủ/đỗ vỡ, tự nhập sẽ trừ sai item + sai kho. Chốt ngày **cảnh báo** lô nào chưa nghiền
    xong để QC không bỏ quên.
  - Cần chạy `sx.seed.seed_btp_dau` (tạo Item Đỗ ủ / Đỗ vỡ) và điền **SX Settings → Kho Xưởng
    sản xuất**; để trống thì dùng luôn Kho BTP.
- **D30 — chấm ăn ca / ăn đêm ngay trên bảng vào hộp:** nút **🍚 Chấm ăn ca / ăn đêm** mở danh
  sách công nhân công khoán, mỗi người 2 ô tick **Ca** / **Đêm** (có nút *Tất cả ăn ca* / *Bỏ
  hết*). Chốt ngày đổ thẳng vào **đúng dòng ngày** của phiếu lương khoán. Đơn giá lấy từ
  `SX Settings` → *Tiền ăn ca / Tiền ăn đêm*, QC **không nhập tiền**. Người chỉ được chấm ăn mà
  không vào hộp vẫn ra dòng lương. Chốt lại = ghi đè (bỏ tick rồi chốt lại thì về 0) — tức là
  **từ nay ăn ca/ăn đêm do QC chấm, bên lương không điền tay nữa**, điền tay sẽ bị chốt ngày ghi đè.
  Ghi theo đúng kiểu field bên app lương: ô **tick** thì đánh dấu 1/0 (tiền để bên lương quy đổi),
  ô **số tiền** thì ghi tiền và cộng vào `thunhapngay`.
- **D29 — danh sách chứng từ đã tạo:** thẻ Chốt ngày (khi ngày đã chốt) liệt kê **mọi chứng từ
  ngày đó sinh ra** — phiếu ngày, phiếu nhập bột, lệnh sản xuất, phiếu kho, lô (batch), bảng vào
  hộp, phiếu lương khoán — theo đúng thứ tự sinh, kèm mô tả 1 dòng (sản phẩm × số lượng, loại
  phiếu, lô + kg) và **link mở thẳng trên Desk**. Bản đã huỷ hiện mờ + gắn nhãn *đã huỷ*.
  Link chỉ hiện với người thật sự có quyền đọc chứng từ đó (QC không có DocPerm trên
  WO/SE/Batch nên chỉ thấy mã, không thấy link chết).
- **D28 — lỗi `Value missing for Stock Entry: Stock Entry Type`:** ERPNext v16 chỉ nhận
  `Stock Entry Type` có `purpose = Manufacture` **và tick `Is Standard`**; site thiếu bản ghi
  đó thì mọi phiếu kho sinh ra đều trống loại phiếu. App giờ tự dò (is_standard → cùng
  purpose → bản tên "Manufacture") và nếu vẫn không có thì báo **đúng chỗ phải tạo**, kiểm
  **trước khi** sinh chứng từ nên không còn bị nuốt thành "check Error Log". Tạo bản ghi
  chuẩn bằng 1 lệnh (idempotent, đã nằm sẵn trong `seed_all`):

  ```bash
  bench --site a.rongvanghoanggia.com execute sx.seed.seed_stock_entry_type
  bench --site a.rongvanghoanggia.com restart   # core cache bản ghi này
  ```

## Trạng thái build v3 (P0→P7)

- ✅ P0/P1 scaffold + DocType (6 + 4 child) + controllers
- ✅ P2 fixtures (3 role, custom fields, validator 0 ERROR)
- ✅ P3 config/roles.py + api (mfg / tang1 / portal / chot)
- ✅ P4 portal card-based (7 card, 3 view) · P5 Print Formats
- ✅ P6 verify: `bash scripts/verify.sh` + `validate_shipped_docs.py` 0 ERROR + review đối kháng
  - ⚠️ **Đừng dùng `node --check file.js`** cho code portal: file `.js` bị parse kiểu CommonJS
    và V8 lazy-parse thân hàm → **bỏ sót** lỗi cú pháp trong thân hàm (đã lọt lên site thật
    một lần). `scripts/verify.sh` copy sang `.mjs` rồi mới check → parse đúng ES module.
- ⏳ P7 deploy + Phase 0 data + Acceptance test (spec §10) — cần chạy TRÊN SITE

## Gate — đã đóng hết

- **GATE-A** (định mức) = workbook v6 + chủ đầu tư tự nhập Phase 0 (§8).
- **GATE-B** (schema SalaryProduct) = **đã chốt 28/07** theo field list thật lấy từ console;
  `sx/api/chot.py` map cứng đúng schema (xem D22 ở trên).
- **GATE-C** (kho tầng 1) = phương án B (D7): đậu trừ tại Nhập bột.

Còn lại chỉ là dữ liệu Phase 0 nhập tay + acceptance test §10 chạy trên site.

## Ghi chú kỹ thuật quan trọng

- WO sinh từ code luôn `use_multi_level_bom=0` — BOM 3 tầng, multi-level sẽ explode ngược phá
  kiến trúc (gotcha #11 kho skills).
- RM batch pick FIFO qua `use_serial_batch_fields=1` + `batch_no` (bundle tự sinh khi submit,
  đối chiếu source erpnext v16, gotcha #12). `sx/api/mfg.py` là helper dùng chung T1/T2/T3.
- Nước (`is_stock_item=0`) tự động bị loại khỏi Manufacture SE (`get_bom_items_as_dict`
  `include_non_stock_items=False`) — không sinh ledger, không vỡ. Vẫn để trong BOM cân bằng
  khối lượng (D15).
- `chot_ngay` bọc try/except + rollback + báo đúng bước hỏng; huỷ ngược đọc `ds_wo_se` đảo
  thứ tự (gotcha #13). `on_cancel_ngay` thu hồi cả `SX Nhap Bot` **do chính nó tạo** (có trong
  `ds_wo_se`), không đụng phiếu người dùng tự tạo. Validate nghiệp vụ
  (đã chốt / thiếu tồn / thiếu đơn giá) chạy NGOÀI try để lỗi nổi lên nguyên văn cho QC.
- Batch bột nền T1 idempotent (dùng lại đúng lô R khi huỷ + nhập lại) — giữ mắt xích truy xuất.
- ⚠️ **Phase 0:** GIỮ Manufacturing Settings › "Validate Components Quantities Per BOM" **TẮT**.
  Bật nó sẽ vỡ ngày FIFO trừ 1 NVL qua >1 lô (core v16 chỉ khớp dòng RM đầu, không cộng các
  dòng đã tách theo lô).

## Acceptance test

Kịch bản pipeline lệch ngày 9 bước trong `docs/CODER-PACK.md` §10 — pass hết trên site dev
mới coi là xong.
