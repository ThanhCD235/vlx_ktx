# Tìm tất cả hồ sơ ứng tuyển có tên chứa chữ 'Test' (như script import đã tạo)
applicants = env['hr.applicant'].search([('partner_name', 'ilike', 'Test')])
app_count = len(applicants)

if app_count > 0:
    # Lấy danh sách Candidate (ứng viên gốc) liên quan để xóa triệt để
    candidates = applicants.mapped('candidate_id')
    can_count = len(candidates)
    
    # Thực hiện xóa (Xóa Applicant trước, Candidate sau để tránh lỗi ràng buộc)
    applicants.unlink()
    candidates.unlink()
    
    # Lưu thay đổi vào Database
    env.cr.commit()
    print(f"Thành công: Đã xóa {app_count} hồ sơ ứng tuyển và {can_count} ứng viên mẫu.")
else:
    print("Không tìm thấy dữ liệu mẫu nào để xóa.")