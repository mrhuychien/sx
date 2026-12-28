// Hàng chờ gửi khi mất mạng (D37) — lưu trên máy, gửi lại khi có mạng.
//
// ════════════════ QUYẾT ĐỊNH QUAN TRỌNG NHẤT: CÁI GÌ ĐƯỢC XẾP HÀNG ════════════════
//
// KHÔNG phải thao tác nào cũng xếp hàng được. Xếp hàng bừa là cách nhanh nhất để có
// tồn kho sai mà không ai biết. Chia làm hai loại:
//
// XẾP HÀNG ĐƯỢC — chỉ ghi số vào phiếu NHÁP, chưa động tới kho hay lương:
//   bao_me · bao_can · luu_bang_vao_hop · ghi_su_co
//   Mỗi lần gọi gửi TOÀN BỘ dữ liệu của ngày đó (ghi đè, không cộng dồn), nên gửi
//   lại nhiều lần vẫn ra đúng một kết quả. Đây là lý do chúng an toàn: gửi trùng
//   không nhân đôi số. Cũng vì vậy chỉ giữ BẢN CUỐI của mỗi (method + ngày).
//
// KHÔNG XẾP HÀNG ĐƯỢC — và phải báo rõ lý do, không được im lặng bỏ qua:
//   chot_ngay / huy_chot_ngay   ghi kho + lương thật, cần kiểm tồn ngay lúc chốt
//   xuat_kho_dau               sinh mã lô để QC GHI TAY ra thẻ; offline không biết
//                              mã nào, đoán sai là đứt cả chuỗi truy xuất
//   hoan_tat_cong_doan         cần tồn thật của lô để chặn làm quá tay
//
// Người dùng vẫn NHẬP được mọi thứ khi mất mạng; chỉ mấy nút ghi kho là phải chờ.
// Đó là đánh đổi đúng: nhập liệu mất mạng thì ghi lại được, còn ghi kho sai thì
// phải đi kiểm kê mới phát hiện.

const KEY = 'sx-queue-v1';
const MAX = 200;   // chặn phình vô hạn nếu mất mạng cả tuần

// method -> hàm lấy "khoá gộp": cùng khoá thì bản sau ĐÈ bản trước
const XEP_HANG_DUOC = {
  'sx.api.portal.bao_me': (a) => a.ngay_sx || '',
  'sx.api.portal.bao_can': (a) => a.ngay_sx || '',
  'sx.api.portal.luu_bang_vao_hop': (a) => a.ngay_sx || '',
  'sx.api.portal.ghi_su_co': () => null,   // mỗi sự cố là một bản ghi riêng, KHÔNG gộp
  // Vòng kiểm QC: gộp theo LƯỢT. Khác ba cái trên ở chỗ mỗi lần gọi chỉ gửi
  // những mục VỪA ĐỔI (xem GOP ngay dưới) — vì hai QC ghi chung một lượt.
  'sx.api.qc.save_round': (a) => a.name || '',
};

// Gộp hai lời gọi cùng khoá. Không khai ở đây thì bản sau ĐÈ bản trước.
//
// save_round phải GỘP chứ không đè: QC gõ mục 3, mất mạng, gõ tiếp mục 7 — đè
// thì mục 3 biến mất khỏi hàng và không bao giờ lên server, mà màn hình vẫn
// hiện số đó (nó nằm trong DOM). Người ta chỉ phát hiện lúc in tờ ngày ra thấy
// ô trống. Gộp thì cả hai cùng đi, và giờ client_ts lấy của lần gõ SAU vì đó là
// lần cuối người ta xác nhận con số đó.
const GOP = {
  'sx.api.qc.save_round': (cu, moi) => ({
    ...moi,
    values: { ...(cu.values || {}), ...(moi.values || {}) },
  }),
};

const LY_DO_CHAN = {
  'sx.api.chot.chot_ghiso':
    'Chốt Ghi sổ ghi kho thật (mẻ trộn / nấu) nên phải có mạng — số tồn phải kiểm '
    + 'ngay lúc chốt. Cứ nhập tiếp, có mạng rồi chốt.',
  'sx.api.chot.chot_vaohop':
    'Chốt Vào hộp ghi kho và lương thật nên phải có mạng. Cứ nhập tiếp, có mạng rồi chốt.',
  'sx.api.chot.huy_chot_ghiso':
    'Huỷ chốt phải thu hồi chứng từ kho nên phải có mạng.',
  'sx.api.chot.huy_chot_vaohop':
    'Huỷ chốt phải thu hồi chứng từ kho và lương nên phải có mạng.',
  'sx.api.khotp.tao_phieu_nhap':
    'Lập phiếu nhận phải ghi lên server để thủ kho thấy nên phải có mạng.',
  'sx.api.khotp.tai_tu_vao_hop':
    'Tải từ bảng vào hộp phải đọc số trên server nên phải có mạng.',
  // D203: số nợ phải đối chiếu đúng lúc ghi — xếp hàng rồi gửi sau là có thể trả khoán cho số đã có người chấm bù.
  'sx.api.khotp.ghi_no_khoan_chung':
    'Ghi cho công khoán phải đối chiếu sổ nợ trên server đúng lúc ghi nên phải có mạng. Có mạng rồi bấm lại.',
  'sx.api.khotp.sua_phieu':
    'Sửa phiếu nhận cần ghi lên phiếu trên server nên phải có mạng.',
  'sx.api.khotp.duyet_phieu':
    'Duyệt phiếu là ghi kho thật (sinh lệnh SX + trừ nguyên liệu) nên phải có mạng '
    + '— tồn phải kiểm ngay lúc duyệt.',
  'sx.api.khotp.huy_phieu':
    'Huỷ phiếu nhận phải thu hồi phiếu kho nên phải có mạng.',
  'sx.api.chot.chot_ngay':
    'Chốt ngày ghi kho và lương thật nên phải có mạng — số tồn phải kiểm ngay lúc chốt. '
    + 'Cứ nhập tiếp, có mạng rồi chốt.',
  'sx.api.chot.huy_chot_ngay':
    'Huỷ chốt phải thu hồi chứng từ kho nên phải có mạng.',
  'sx.api.tang1.xuat_kho_dau':
    'Xuất kho đỗ sinh mã lô để bạn ghi tay ra thẻ — mất mạng thì chưa biết mã nào, '
    + 'ghi sai là đứt chuỗi truy xuất. Chờ có mạng rồi bấm lại.',
  'sx.api.tang1.hoan_tat_cong_doan':
    'Hoàn tất công đoạn cần đọc tồn thật của lô để không làm quá số đang có. Chờ có mạng.',
  'sx.api.qc.dat_co_bot':
    'Bật/tắt sản xuất bột đổi luôn danh sách mục phải kiểm — cần có mạng để lấy '
    + 'danh sách mới. Cứ ghi tiếp các mục đang có, có mạng rồi bật.',
  'sx.api.qc.doi_co_bot_luot':
    'Bật/tắt phần bột đổi danh sách mục của lượt — cần có mạng để lấy danh sách '
    + 'mới. Cứ ghi tiếp các mục đang có, có mạng rồi bật.',
  'sx.api.tang1.huy_xuat_dau':
    'Huỷ phiếu xuất đỗ phải thu hồi phiếu kho nên phải có mạng.',
};

const listeners = [];

// Ai đang đăng nhập. Mỗi thao tác xếp hàng GHI TÊN NGƯỜI XẾP (D96).
//
// Vì sao: một điện thoại hay chuyền tay giữa hai QC. Hàng chờ nằm trong trình
// duyệt, không nằm trong tài khoản — nên QC A mất mạng, đăng xuất (hoặc hết phiên),
// QC B đăng nhập vào đúng máy đó, và app mở lên là gửi luôn số của A DƯỚI TÊN B.
// Không lỗi nào hiện ra; chỉ là nhật ký ghi sai người, mà trong hồ sơ QC thì "ai
// ghi" là thứ auditor hỏi đầu tiên.
function nguoiDung() {
  return (typeof window !== 'undefined' && window.SX_CONTEXT && window.SX_CONTEXT.user)
    || null;
}

function doc() {
  try {
    const raw = localStorage.getItem(KEY);
    const ds = raw ? JSON.parse(raw) : [];
    return Array.isArray(ds) ? ds : [];
  } catch (e) {
    return [];   // localStorage hỏng/đầy -> coi như rỗng, không làm app chết
  }
}

function ghi(ds) {
  try {
    localStorage.setItem(KEY, JSON.stringify(ds.slice(-MAX)));
  } catch (e) { /* hết chỗ: giữ nguyên hàng cũ, thà mất bản mới hơn mất cả hàng */ }
  listeners.forEach((fn) => fn(trangThai()));
}

export function onQueue(fn) { listeners.push(fn); fn(trangThai()); }

export function trangThai() {
  const ds = doc();
  return { so_luong: ds.length, loi: ds.filter((x) => x.loi).length };
}

export function xepHangDuoc(method) { return Object.prototype.hasOwnProperty.call(XEP_HANG_DUOC, method); }

export function lyDoChan(method) {
  return LY_DO_CHAN[method]
    || 'Thao tác này cần có mạng vì nó ghi vào kho. Chờ có mạng rồi làm lại.';
}

/** Xếp một lời gọi vào hàng. Trả số thứ tự trong hàng. */
export function xepHang(method, args) {
  const ds = doc();
  const khoa = XEP_HANG_DUOC[method](args || {});
  if (khoa !== null && khoa !== undefined) {
    // Bản sau đè bản trước cho cùng (method, ngày): mỗi lần gọi vốn gửi trọn dữ liệu
    // của ngày, giữ 5 bản nháp liên tiếp chỉ để gửi rồi ghi đè nhau là vô nghĩa.
    const i = ds.findIndex((x) => x.method === method && x.khoa === khoa);
    if (i >= 0) {
      const [cu] = ds.splice(i, 1);
      // Bản đã bị server TỪ CHỐI thì không gộp vào bản mới: lỗi nghiệp vụ cũ sẽ
      // theo sang bản mới và cả hai cùng chết. Giữ nó lại để người dùng thấy.
      if (GOP[method] && !cu.loi) args = GOP[method](cu.args || {}, args || {});
      else if (cu.loi) ds.splice(i, 0, cu);
    }
  }
  ds.push({
    id: `${Date.now()}-${Math.random().toString(36).slice(2, 8)}`,
    method,
    args: args || {},
    khoa: khoa === undefined ? null : khoa,
    luc: new Date().toISOString(),
    user: nguoiDung(),
    loi: null,
  });
  ghi(ds);
  return ds.length;
}

export function xoaHang() { ghi([]); }

/** Bỏ thao tác chờ gửi CỦA NGƯỜI ĐANG ĐĂNG NHẬP — chỉ gọi khi họ chủ động chọn bỏ
 *  lúc đăng xuất. Không đụng tới thao tác người khác xếp trên cùng máy. */
export function xoaCuaToi() {
  const toi = nguoiDung();
  ghi(doc().filter((x) => x.user && toi && x.user !== toi));
}

/** Thao tác CỦA NGƯỜI ĐANG ĐĂNG NHẬP còn chờ gửi — dùng trước khi đăng xuất. */
export function cuaToi() {
  const toi = nguoiDung();
  return doc().filter((x) => !x.user || !toi || x.user === toi);
}

export function danhSach() { return doc(); }

/** Gửi lần lượt từ đầu hàng. Dừng ngay khi mất mạng lại (giữ thứ tự nhập).
 *
 * postFn(method, args) phải THROW nếu thất bại. Lỗi mạng -> để lại trong hàng.
 * Lỗi nghiệp vụ (server từ chối) -> đánh dấu `loi` và GIỮ LẠI để người dùng thấy,
 * không xoá âm thầm: dữ liệu người ta gõ tay giữa xưởng không được phép biến mất.
 */
/** Gửi lần lượt từ đầu hàng — chỉ những thao tác CỦA NGƯỜI ĐANG ĐĂNG NHẬP. */
export async function guiLai(postFn) {
  let ds = doc();
  const ok = [];
  const loi = [];
  const toi = nguoiDung();
  for (const item of ds) {
    if (item.loi && item.user && item.user === toi
        && String(item.loi).startsWith('Của tài khoản ')) {
      item.loi = null;                    // đúng chủ đã quay lại -> gửi tiếp
    }
    if (item.loi) continue;               // đã lỗi nghiệp vụ -> chờ người xử lý
    if (item.user && toi && item.user !== toi) {
      // Của NGƯỜI KHÁC xếp trên máy này. Không gửi dưới tên mình, không xoá âm
      // thầm — đánh dấu để hiện ra, người đó đăng nhập lại thì tự gửi được.
      item.loi = `Của tài khoản ${item.user} — đăng nhập bằng tài khoản đó để gửi`;
      loi.push(item);
      continue;
    }
    if (!navigator.onLine) break;
    try {
      await postFn(item.method, item.args);
      ok.push(item.id);
    } catch (e) {
      if (!navigator.onLine || e.mat_mang) break;   // mất mạng giữa chừng -> để lại
      item.loi = e.message || 'Server từ chối';
      loi.push(item);
    }
  }
  ds = doc().filter((x) => !ok.includes(x.id));
  loi.forEach((l) => {
    const i = ds.findIndex((x) => x.id === l.id);
    if (i >= 0) ds[i].loi = l.loi;
  });
  ghi(ds);
  return { da_gui: ok.length, loi: loi.length, con_lai: ds.length };
}
