from odoo import models, fields, api, _
from datetime import datetime

class KTXHistory(models.Model):
    _inherit = 'ktx.history'

    x_identification_id = fields.Char(related='applicant_id.x_identification_id', string='Số CCCD', store=False)
    x_gender = fields.Selection(related='applicant_id.x_gender', string='Giới tính', store=False)
    x_birthday = fields.Date(related='applicant_id.x_birthday', string='Ngày sinh', store=False)
    x_working_company_id = fields.Many2one(related='applicant_id.x_working_company_id', string='Công ty làm việc', store=False)
    x_ktx_location = fields.Selection(related='room_id.x_ktx_location', string='Khu vực KTX đề xuất', store=False)

    def action_mass_approve_confirm(self):
        return {
            'name': _('Xác nhận duyệt hàng loạt'),
            'type': 'ir.actions.act_window',
            'res_model': 'ktx.operation.confirm',
            'view_mode': 'form',
            'target': 'new',
            'context': {
                'default_message': _('Bạn có chắc chắn muốn duyệt cho TẤT CẢ các hồ sơ đã chọn không?'),
                'default_operation_type': 'approve',
                'default_history_ids': [(6, 0, self.ids)],
            }
        }

    def action_mass_refuse_confirm(self):
        return {
            'name': _('Xác nhận từ chối hàng loạt'),
            'type': 'ir.actions.act_window',
            'res_model': 'ktx.operation.confirm',
            'view_mode': 'form',
            'target': 'new',
            'context': {
                'default_message': _('Bạn có chắc chắn muốn từ chối TẤT CẢ các hồ sơ đã chọn không?'),
                'default_operation_type': 'refuse',
                'default_history_ids': [(6, 0, self.ids)],
            }
        }

class KTXOperationConfirm(models.TransientModel):
    _name = 'ktx.operation.confirm'
    _description = 'Xác nhận Thao tác KTX'

    message = fields.Text(string='Thông báo', readonly=True)
    operation_type = fields.Selection([
        ('approve', 'Duyệt'),
        ('refuse', 'Từ chối')
    ], string='Loại thao tác')
    history_ids = fields.Many2many('ktx.history', string='Danh sách hồ sơ')

    def action_confirm(self):
        self.ensure_one()
        if self.operation_type == 'approve':
            self.history_ids.action_approve()
        elif self.operation_type == 'refuse':
            self.history_ids.action_refuse()
        return {'type': 'ir.actions.client', 'tag': 'reload'}


class HrApplicant(models.Model):
    _inherit = 'hr.applicant'

    x_interview_date = fields.Datetime(string='Ngày phỏng vấn', readonly=True)
    x_address = fields.Char(string='Địa chỉ thường trú')
    x_start_working_date = fields.Date(string='Ngày vào làm')
    x_quit_working_date = fields.Date(string='Ngày nghỉ làm')
    x_retired_is_returned = fields.Boolean(string='Vật tư (Đã trả)', default=False)
    x_retired_note = fields.Text(string='Ghi chú nghỉ việc')
    x_retired_stay_ktx = fields.Selection([
        ('yes', 'Có'),
        ('no', 'Không')
    ], string='Ở KTX (Lúc nghỉ)')

    def write(self, vals):
        # Automatically set Ngày vào làm when 'Đã bàn giao đi làm chính thức (Active)' is checked
        if 'x_is_handed_over' in vals and vals['x_is_handed_over']:
            for rec in self:
                if not rec.x_start_working_date:
                    vals['x_start_working_date'] = fields.Date.today()
        return super(HrApplicant, self).write(vals)

    @api.onchange('x_is_interviewed')
    def _onchange_x_is_interviewed_set_date(self):
        for record in self:
            if record.x_is_interviewed:
                record.x_interview_date = fields.Datetime.now()
            else:
                record.x_interview_date = False

    @api.model
    def _get_view(self, view_id=None, view_type='form', **options):
        arch, view = super()._get_view(view_id=view_id, view_type=view_type, **options)
        if view_type == 'form':
            from lxml import etree
            import ast
            import json
            
            # Odoo 16/17 trả về arch là đối tượng etree._Element chứ không phải chuỗi string
            doc = arch if isinstance(arch, etree._Element) else etree.fromstring(arch)
            
            # Hàm parse an toàn Odoo options
            def safe_parse(val):
                if not val: return {}
                try: return ast.literal_eval(val)
                except: return {}
                
            # Format Ngày phỏng vấn
            for node in doc.xpath("//field[@name='x_interview_date']"):
                opts = safe_parse(node.get('options'))
                opts['format'] = 'dd/MM/yyyy HH:mm:ss'
                node.set('options', json.dumps(opts))
                
            # Format Ngày sinh
            for node in doc.xpath("//field[@name='x_birthday']"):
                opts = safe_parse(node.get('options'))
                opts['format'] = 'dd/MM/yyyy'
                node.set('options', json.dumps(opts))
                
            arch = doc if isinstance(arch, etree._Element) else etree.tostring(doc, encoding='unicode')
        return arch, view

