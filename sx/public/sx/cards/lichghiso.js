// Card lịch tháng của tab Ghi sổ (D108) — xem components/lichthang.js.
import { renderLich } from '../components/lichthang.js';

export function render(api) {
  return renderLich(api, { loai: 'ghiso', tieuDe: 'Ghi sổ cả tháng', moNgay: true });
}
