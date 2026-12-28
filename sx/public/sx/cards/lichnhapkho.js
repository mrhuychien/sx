// Card lịch tháng của tab Nhập kho (D108) — xem components/lichthang.js.
import { renderLich } from '../components/lichthang.js';

export function render(api) {
  return renderLich(api, { loai: 'nhapkho', tieuDe: 'Nhập kho cả tháng', moNgay: false });
}
