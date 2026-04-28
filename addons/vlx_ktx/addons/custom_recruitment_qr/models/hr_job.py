import re
import logging
from odoo import models, fields, api, _
from odoo.exceptions import UserError
from datetime import datetime

_logger = logging.getLogger(__name__)


class HrJob(models.Model):
    _inherit = 'hr.job'

    def action_open_qr_scanner(self):
        self.ensure_one()
        return {
            'type': 'ir.actions.client',
            'tag': 'custom_recruitment_qr.cccd_scanner_action',
            'target': 'new',
            'name': 'Quét CCCD',
            'context': {
                'active_id': self.id,
                'active_model': 'hr.job',
            }
        }

    @api.model
    def process_cccd_data(self, job_id, barcode_data):
        job = False
        if job_id:
            job = self.browse(job_id)
            if not job.exists():
                job = False

        # Format: Số CCCD | Số CMND cũ | Họ tên | Ngày sinh | Giới tính | Địa chỉ | Ngày cấp
        parts = barcode_data.split('|')
        
        if len(parts) >= 6:
            so_cccd_raw = parts[0]
            so_cccd = re.sub(r'\D', '', so_cccd_raw)
            
            ho_ten = parts[2].strip()
            ngay_sinh_str = parts[3].strip()
            gioi_tinh = parts[4].strip()
            dia_chi = parts[5].strip()

            if len(so_cccd) != 12:
                return {
                    'type': 'ir.actions.client',
                    'tag': 'display_notification',
                    'params': {
                        'title': 'Lỗi QR',
                        'message': f'Số CCCD sau khi lọc chỉ có {len(so_cccd)} số. Nguyên bản nhận được: "{so_cccd_raw}"',
                        'type': 'danger',
                        'sticky': False,
                    }
                }

            # Xử lý Ngày sinh
            ngay_sinh = False
            if len(ngay_sinh_str) == 8:
                try:
                    ngay_sinh = datetime.strptime(ngay_sinh_str, '%d%m%Y').date()
                except ValueError:
                    pass

            # Xử lý Giới tính
            gender_val = False
            if gioi_tinh.lower() == 'nam':
                gender_val = 'male'
            elif gioi_tinh.lower() == 'nữ' or gioi_tinh.lower() == 'nu':
                gender_val = 'female'

            Applicant = self.env['hr.applicant']
            
            # Tìm ứng viên bằng sudo để không bị record rules lọc
            applicant_sudo = Applicant.sudo().search(
                [('x_identification_id', '=', so_cccd)], limit=1
            )
            
            if applicant_sudo:
                # ── PHÂN QUYỀN ──────────────────────────────────────────────
                is_admin = self.env.user.has_group('base.group_system')
                is_sale = self.env.user.has_group('vlx_ktx.group_vlx_sale_staff')
                
                recruiter = applicant_sudo.user_id
                recruiter_uid = recruiter.id if recruiter else False
                current_uid = self.env.uid
                is_owner = bool(recruiter_uid) and (recruiter_uid == current_uid)
                
                # Debug log
                _logger.warning(
                    '[QR BLOCK CHECK] user=%s(uid=%s), recruiter=%s(uid=%s), is_admin=%s, is_sale=%s, is_owner=%s',
                    self.env.user.name, current_uid,
                    recruiter.name if recruiter else 'N/A', recruiter_uid,
                    is_admin, is_sale, is_owner
                )
                
                if not is_admin and not is_sale and not is_owner:
                    ten_sale = recruiter.name if recruiter else 'không xác định'
                    _logger.warning('[QR BLOCK] BLOCKED! user=%s cannot access applicant of %s', self.env.user.name, ten_sale)
                    raise UserError(
                        f'Ứng viên này đã tồn tại trong hệ thống và đang được chăm sóc bởi {ten_sale}. '
                        f'Bạn không có quyền xem dữ liệu này, vui lòng liên hệ đồng nghiệp để phối hợp.'
                    )
                
                _logger.warning('[QR BLOCK] ALLOWED! user=%s accessing applicant', self.env.user.name)
                applicant = applicant_sudo
            else:
                # Ứng viên mới → tạo mới
                candidate = self.env['hr.candidate'].create({
                    'partner_name': ho_ten,
                })
                applicant = Applicant.create({
                    'candidate_id': candidate.id,
                    'x_identification_id': so_cccd,
                    'x_birthday': ngay_sinh,
                    'x_gender': gender_val,
                    'x_hometown': dia_chi,
                    'job_id': job.id if job else False,
                })
                # Force-write Recruiter = người quét SAU create
                # (vì Odoo 18 compute user_id từ job_id.user_id → ghi đè)
                applicant.sudo().write({'user_id': self.env.uid})
                _logger.warning('[QR CREATE] Created applicant id=%s, forced user_id=%s (%s)',
                    applicant.id, self.env.uid, self.env.user.name)
            
            # Trả về action mở form ứng viên
            return {
                'type': 'ir.actions.act_window',
                'name': 'Hồ sơ Ứng viên',
                'res_model': 'hr.applicant',
                'res_id': applicant.id,
                'view_mode': 'form',
                'views': [[False, 'form']],
                'target': 'current',
            }
        
        # Nếu chuỗi quét không đúng định dạng CCCD
        return {
            'type': 'ir.actions.client',
            'tag': 'display_notification',
            'params': {
                'title': 'Lỗi QR',
                'message': 'Định dạng mã QR không phải của CCCD!',
                'type': 'danger',
                'sticky': False,
            }
        }
