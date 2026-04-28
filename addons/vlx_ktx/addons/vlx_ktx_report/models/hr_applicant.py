from odoo import models, fields, api
from datetime import datetime

class HrApplicant(models.Model):
    _inherit = 'hr.applicant'

    x_ktx_request_age = fields.Float(
        string='Thời gian chờ (Giờ)', 
        compute='_compute_ktx_request_age',
        store=False 
    )


    x_ktx_display_alert_status = fields.Char(
        string='Trạng thái SLA',
        compute='_compute_ktx_alert_status',
        store=False
    )


    @api.depends('create_date', 'x_stay_ktx', 'x_ktx_history_ids.state', 'categ_ids')
    def _compute_ktx_alert_status(self):
        now = fields.Datetime.now()

        for record in self:
            if not record.x_stay_ktx or record.x_stay_ktx != 'yes':
                record.x_ktx_display_alert_status = False
                continue
            
            # Check for tags explicitly
            has_tags = bool(record.categ_ids)
            
            # Check for approved history
            has_approved = any(h.state == 'approved' for h in record.x_ktx_history_ids)
            
            if has_tags or has_approved:
                record.x_ktx_display_alert_status = "Đã xếp phòng"
                continue
            
            # Check for draft history
            has_draft = any(h.state == 'draft' for h in record.x_ktx_history_ids)
            if has_draft:
                record.x_ktx_display_alert_status = "Chờ xác nhận"
                continue
                
            # No history and no tags
            age = (now - record.create_date).total_seconds() / 3600.0
            if age >= 12:
                record.x_ktx_display_alert_status = "Quá 12h"
            else:
                record.x_ktx_display_alert_status = "Chưa xếp"

    @api.depends('create_date', 'x_stay_ktx', 'x_ktx_history_ids.state', 'x_ktx_history_ids.check_in_date')
    def _compute_ktx_request_age(self):
        now = fields.Datetime.now()

        for record in self:
            # Chỉ tính cho những người có nhu cầu ở KTX và chưa được duyệt vào phòng
            if record.x_stay_ktx == 'yes':
                # Tìm bản ghi history đã được duyệt (approved)
                approved_history = record.x_ktx_history_ids.filtered(lambda h: h.state == 'approved')
                if not approved_history:
                    diff = now - record.create_date
                    record.x_ktx_request_age = diff.total_seconds() / 3600.0
                else:
                    record.x_ktx_request_age = 0
            else:
                record.x_ktx_request_age = 0

    # --- Báo cáo 4.2 Helper Fields ---
    x_is_male = fields.Integer(string='Cư dân Nam', compute='_compute_personnel_flags', store=True)
    x_is_female = fields.Integer(string='Cư dân Nữ', compute='_compute_personnel_flags', store=True)
    x_is_stay_ktx = fields.Integer(string='Ở KTX', compute='_compute_personnel_flags', store=True)
    x_is_self_housing = fields.Integer(string='Tự túc (Allowance)', compute='_compute_personnel_flags', store=True)

    @api.depends('x_gender', 'x_stay_ktx', 'x_ktx_history_ids.state', 'x_ktx_history_ids.check_out_date')
    def _compute_personnel_flags(self):
        for record in self:
            record.x_is_male = 1 if record.x_gender == 'male' else 0
            record.x_is_female = 1 if record.x_gender == 'female' else 0
            record.x_is_stay_ktx = 1 if record.x_stay_ktx == 'yes' else 0
            record.x_is_self_housing = 1 if record.x_stay_ktx == 'no' else 0

    x_is_assigned_to_room = fields.Boolean(
        string='Đã có phòng thực tế', 
        compute='_compute_is_assigned_to_room', 
        store=True
    )

    @api.depends('x_stay_ktx', 'x_ktx_history_ids.state', 'x_ktx_history_ids.check_out_date', 'categ_ids')
    def _compute_is_assigned_to_room(self):
        for record in self:
            # Phải có x_stay_ktx == 'yes'
            # VÀ (có ít nhất 1 bản ghi history state='approved' và chưa check_out)
            # HOẶC (có ít nhất 1 Tag phòng - categ_ids)
            has_active_room_history = any(h.state == 'approved' and not h.check_out_date for h in record.x_ktx_history_ids)
            has_room_tag = bool(record.categ_ids)
            
            record.x_is_assigned_to_room = record.x_stay_ktx == 'yes' and (has_active_room_history or has_room_tag)

    x_ktx_is_discrepancy = fields.Boolean(
        string='Sai lệch KTX', 
        compute='_compute_ktx_discrepancy', 
        store=True
    )

    @api.depends('x_stay_ktx', 'categ_ids', 'x_ktx_history_ids.state', 'x_ktx_history_ids.check_out_date')
    def _compute_ktx_discrepancy(self):
        for record in self:
            # Nếu chọn Tự túc (no) nhưng vẫn có thẻ phòng (categ_ids)
            has_tags = bool(record.categ_ids)
            # Hoặc có bản ghi approved mà chưa check_out
            has_active_history = any(h.state == 'approved' and not h.check_out_date for h in record.x_ktx_history_ids)
            
            if record.x_stay_ktx == 'no' and (has_tags or has_active_history):
                record.x_ktx_is_discrepancy = True
            else:
                record.x_ktx_is_discrepancy = False
