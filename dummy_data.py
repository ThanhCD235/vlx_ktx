import random
from datetime import datetime, timedelta

# --- CHUẨN BỊ DỮ LIỆU GỐC ---
success_count = 0
hometowns = ['An Giang', 'Cần Thơ', 'Đồng Tháp', 'Vĩnh Long', 'Tiền Giang', 'Long An']

# 1. Lấy tất cả ID của các công ty (ktx.company)
company_ids = env['ktx.company'].search([]).ids

# 2. Lấy thông tin Stages và lọc bỏ các stage theo yêu cầu
all_stages = env['hr.recruitment.stage'].search([])
stage_map = {s.name: s.id for s in all_stages}

# Loại bỏ "Ký hợp đồng" và "Bàn giao" khỏi danh sách random
excluded_names = ['Ký hợp đồng', 'Bàn giao']
filtered_stage_ids = [s.id for s in all_stages if s.name not in excluded_names]

if not filtered_stage_ids:
    print("Cảnh báo: Không tìm thấy Stage hợp lệ để random.")

# 3. Lấy ID của Job Position
job_id = 1 

# --- VÒNG LẶP TẠO DATA ---
for i in range(1, 1001):
    fake_cccd = f"0012026{i:05d}"
    days_ago = random.randint(18*365, 40*365)
    fake_birthday = (datetime.now() - timedelta(days=days_ago)).strftime('%Y-%m-%d')
    
    # Bốc ngẫu nhiên 1 Stage từ danh sách đã lọc
    current_stage_id = random.choice(filtered_stage_ids) if filtered_stage_ids else False
    
    # Tìm tên của stage vừa bốc để xử lý logic điều kiện
    current_stage_name = next((name for name, id in stage_map.items() if id == current_stage_id), "")
    
    # Khởi tạo giá trị mặc định cho các trường boolean (False)
    is_interviewed = False
    is_passed = False
    is_failed = False
    
    # --- XỬ LÝ LOGIC THEO YÊU CẦU CỦA BẠN ---
    
    # TRƯỜNG HỢP: Stage là "Cấu hình cư trú"
    # Bắt buộc: Đã phỏng vấn (is_interviewed) = True VÀ Đậu (is_passed) = True
    if current_stage_name == 'Cấu hình cư trú':
        is_interviewed = True
        is_passed = True
        is_failed = False
        
    # TRƯỜNG HỢP: Stage là "Chờ kết quả" hoặc "Chờ kết quả phỏng vấn"
    # (Lưu ý: Kiểm tra chính xác tên Stage trong hệ thống của bạn)
    elif current_stage_name in ['Chờ kết quả', 'Chờ kết quả phỏng vấn']:
        is_interviewed = True # Bắt buộc đã phỏng vấn
        # Đậu và Không đậu có thể tick hoặc không (random 50/50)
        is_passed = random.choice([True, False])
        is_failed = not is_passed if is_passed else random.choice([True, False])

    # TRƯỜNG HỢP: Stage là "Phỏng vấn"
    elif current_stage_name == 'Phỏng vấn':
        is_interviewed = random.choice([True, False])
        is_passed = False
        is_failed = False

    # CÁC TRƯỜNG HỢP KHÁC (Check-in, Sàng lọc, Test skill...)
    else:
        is_interviewed = False
        is_passed = False
        is_failed = False

    try:
        # BƯỚC 1: Tạo Candidate
        candidate_vals = {
            'partner_name': f'Nguyễn Văn Test {i}',
            'email_from': f'test_ldpt_{i}@vieclamxanh.vn',
            'partner_phone': f'090{i:07d}',
        }
        candidate = env['hr.candidate'].create(candidate_vals)
        
        # BƯỚC 2: Tạo Applicant liên kết với Candidate và áp dụng logic stage
        applicant_vals = {
            'candidate_id': candidate.id,
            'job_id': job_id,
            'stage_id': current_stage_id,
            'x_identification_id': fake_cccd,
            'x_stay_ktx': random.choice(['yes', 'no']),
            'x_hometown': random.choice(hometowns),
            'x_birthday': fake_birthday,
            'x_gender': random.choice(['male', 'female']),
            'x_working_company_id': random.choice(company_ids) if company_ids else False,
            
            # Gán các giá trị logic đã tính toán dựa trên Stage
            'x_is_interviewed': is_interviewed,
            'x_is_passed': is_passed,
            'x_is_failed': is_failed,
        }
        
        env['hr.applicant'].create(applicant_vals)
        success_count += 1
        
        # Commit mỗi 50 bản ghi để tối ưu bộ nhớ
        if i % 50 == 0:
            env.cr.commit()
            print(f"Đã tạo thành công {i}/1000 bộ hồ sơ...")
            
    except Exception as e:
        print(f"Lỗi ở ứng viên {i}: {str(e)}")
        env.cr.rollback()

# --- KẾT THÚC ---
env.cr.commit()
print(f"--- HOÀN TẤT ---")
print(f"Đã import thành công {success_count} ứng viên vào hệ thống Việc Làm Xanh.")