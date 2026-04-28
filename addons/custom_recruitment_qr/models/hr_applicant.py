from odoo import models, fields, api, _
from odoo.exceptions import UserError


class HrApplicant(models.Model):
    _inherit = 'hr.applicant'

    # Field ẩn dùng để điều khiển readonly trên form
    x_recruiter_locked = fields.Boolean(
        string='Recruiter Locked',
        compute='_compute_recruiter_locked',
    )

    def _compute_recruiter_locked(self):
        """Recruiter chỉ được sửa bởi Admin hệ thống"""
        is_admin = self.env.user.has_group('base.group_system')
        for rec in self:
            rec.x_recruiter_locked = not is_admin

    @api.depends('job_id')
    def _compute_user_id(self):
        """Override: KHÓA CỨNG Recruiter — không cho Odoo tự ghi đè khi có giá trị"""
        for applicant in self:
            if not applicant.user_id:
                if applicant.job_id and applicant.job_id.user_id:
                    applicant.user_id = applicant.job_id.user_id
                else:
                    applicant.user_id = self.env.user
            # Nếu đã có user_id → GIỮ NGUYÊN, KHÔNG GHI ĐÈ

    def write(self, vals):
        """Chặn thay đổi Recruiter (user_id) ngoại trừ Admin hệ thống"""
        if 'user_id' in vals and not self.env.user.has_group('base.group_system'):
            # Kiểm tra xem user_id có thực sự thay đổi không
            for rec in self:
                if rec.user_id and rec.user_id.id != vals['user_id']:
                    raise UserError(
                        _('Bạn không có quyền thay đổi Recruiter. '
                          'Chỉ Admin hệ thống mới được phép thay đổi trường này.')
                    )
        return super().write(vals)
