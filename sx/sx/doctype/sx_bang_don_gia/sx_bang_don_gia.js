// D247: xuất bảng đơn giá công khoán ra Excel / bản in ngay trên form (sx/api/banggia.py, trang /banggia).
// Xuất đọc bảng ĐÃ LƯU trong máy chủ — form đang sửa dở thì nhắc lưu trước, khỏi in ra giá cũ mà tưởng giá mới.
frappe.ui.form.on("SX Bang Don Gia", {
	refresh(frm) {
		if (frm.is_new()) return;
		// Excel tải thẳng ở tab này (tệp đính kèm — trang không rời đi, khỏi để lại tab trắng); bản in mở tab mới.
		const mo = (url, tab_moi) => {
			if (frm.is_dirty()) {
				frappe.msgprint(__("Bảng đang có thay đổi chưa lưu — bấm Lưu trước rồi xuất."));
				return;
			}
			if (tab_moi) window.open(url, "_blank");
			else window.location.href = url;
		};
		const ten = encodeURIComponent(frm.doc.name);
		frm.add_custom_button(__("Xuất Excel"),
			() => mo(`/api/method/sx.api.banggia.xuat_excel?ten=${ten}`, false), __("Xuất bảng giá"));
		frm.add_custom_button(__("In bảng giá"), () => mo(`/banggia?ten=${ten}`, true), __("Xuất bảng giá"));
	},
});
