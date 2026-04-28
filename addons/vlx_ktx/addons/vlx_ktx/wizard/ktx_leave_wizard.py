from odoo import models, fields, api, _
from odoo.exceptions import UserError

class KtxLeaveWizard(models.TransientModel):
    _name = 'ktx.leave.wizard'
    _description = 'Xác nhận rời KTX'

    applicant_ids = fields.Many2many('hr.applicant', string='Ứng viên')

    def action_confirm_leave(self):
        """Xóa triệt để Lịch sử, Phòng (Tag) và Khu vực KTX"""
        for applicant in self.applicant_ids:
            # 1. Xóa lịch sử vào ra KTX (ktx.history)
            history = self.env['ktx.history'].search([('applicant_id', '=', applicant.id)])
            if history:
                history.unlink()
            
            # Phải chỉ xóa các tag phòng (x_ktx_location = True)
            ktx_tags = applicant.categ_ids.filtered(lambda t: t.x_ktx_location)
            commands = [(3, tag.id) for tag in ktx_tags]
            vals = {
                'categ_ids': commands,
                'x_ktx_location': False,
            }
            applicant.sudo().write(vals)
            
        return {'type': 'ir.actions.client', 'tag': 'reload'}

class HrApplicant(models.Model):
    _inherit = 'hr.applicant'

    def action_open_leave_ktx_wizard(self):
        # 1. Kiểm tra quyền hạn
        group_id = 'vlx_ktx.group_vlx_hr_ktx_manager'
        if not (self.env.user.has_group(group_id) or self.env.is_admin()):
            raise UserError(_("Bạn không có quyền thực hiện hành động này."))

        # 2. Kiểm tra xem ứng viên có trong KTX không
        # Nếu không có Tag (Phòng) VÀ không có Khu vực thì coi như không ở KTX
        for record in self:
            has_room = any(tag.x_ktx_location for tag in record.categ_ids)
            if not has_room and not record.x_ktx_location:
                display_name = record.partner_name or record.name or _("Ứng viên")
                raise UserError(_("Ứng viên %s hiện không có thông tin cư trú trong KTX.") % display_name)

        # 3. Mở Wizard xác nhận
        return {
            'name': _('Xác nhận rời KTX'),
            'type': 'ir.actions.act_window',
            'res_model': 'ktx.leave.wizard',
            'view_mode': 'form',
            'target': 'new',
            'context': {
                'default_applicant_ids': self.ids,
            }
        }