from odoo import models, fields, api, _
from odoo.exceptions import UserError

class VlxEquipmentReceipt(models.Model):
    _name = 'vlx.equipment.receipt'
    _description = 'Biên nhận & Minh chứng Cấp đồ'
    _order = 'create_date desc'

    name = fields.Char(string='Mã biên nhận', readonly=True, copy=False, default=lambda self: _('New'))
    applicant_id = fields.Many2one('hr.applicant', string='Ứng viên', required=True, ondelete='cascade')
    schedule_id = fields.Many2one(related='applicant_id.x_equipment_schedule_id', string='Lịch cấp đồ', store=True)
    schedule_date = fields.Date(related='schedule_id.date', string='Ngày cấp đồ theo lịch', store=True)
    
    # Text rules dynamically generated or static
    rules_agreed = fields.Boolean(string='Đồng ý nội quy KTX')
    rules_text = fields.Html(string='Nội quy và Quy định', default='''
        <ul>
            <li>Bảo quản tốt đồ đạc được cấp phát.</li>
            <li>Hoàn trả đúng tình trạng khi rời khỏi KTX.</li>
            <li>Chịu trách nhiệm bồi thường nếu làm hư hỏng hoặc mất mát vật tư.</li>
        </ul>
    ''')

    # Lines
    line_ids = fields.One2many('vlx.equipment.receipt.line', 'receipt_id', string='Vật dụng')

    # Media and Signature
    evidence_image = fields.Binary(string='Ảnh minh chứng (Ban đầu/Đang nhận)', attachment=True)
    digital_signature = fields.Binary(string='Chữ ký xác nhận', attachment=True)
    
    state = fields.Selection([
        ('draft', 'Chưa xác nhận'),
        ('confirmed', 'Đã xác nhận')
    ], string='Trạng thái', default='draft')

    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            if vals.get('name', _('New')) == _('New'):
                vals['name'] = self.env['ir.sequence'].next_by_code('vlx.equipment.receipt') or _('New')
        return super(VlxEquipmentReceipt, self).create(vals_list)

    def action_confirm(self):
        for record in self:
            missing_fields = []
            if not record.rules_agreed:
                missing_fields.append('- Đồng ý nội quy KTX')
            if not record.evidence_image:
                missing_fields.append('- Ảnh minh chứng')
            if not record.digital_signature:
                missing_fields.append('- Chữ ký xác nhận')
            
            if missing_fields:
                error_msg = 'Vui lòng hoàn thiện các thông tin sau để tiếp tục:\n' + '\n'.join(missing_fields)
                raise UserError(error_msg)
            
            record.state = 'confirmed'

    def action_open_confirm_popup(self):
        self.ensure_one()
        return {
            'name': 'Xác nhận & Ký biên nhận',
            'type': 'ir.actions.act_window',
            'res_model': 'vlx.equipment.receipt',
            'res_id': self.id,
            'view_mode': 'form',
            'view_id': self.env.ref('vlx_ktx_equipment.view_vlx_equipment_receipt_form_popup').id,
            'target': 'new',
        }

class VlxEquipmentReceiptLine(models.Model):
    _name = 'vlx.equipment.receipt.line'
    _description = 'Chi tiết vật dụng'

    receipt_id = fields.Many2one('vlx.equipment.receipt', string='Biên nhận', ondelete='cascade')
    name = fields.Char(string='Tên vật dụng', required=True)
    quantity = fields.Integer(string='Số lượng', default=1, required=True)
