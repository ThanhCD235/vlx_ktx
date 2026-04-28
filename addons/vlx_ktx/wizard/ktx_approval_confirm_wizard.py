from odoo import models, fields, api

class KtxApprovalConfirmWizard(models.TransientModel):
    _name = 'ktx.approval.confirm.wizard'
    _description = 'Xác nhận duyệt KTX'

    message = fields.Text(string='Thông báo', readonly=True)
    history_ids = fields.Many2many('ktx.history', string='Lịch sử cần duyệt')

    def action_confirm(self):
        if self.env.context.get('is_refuse'):
            return self.history_ids.with_context(skip_confirm=True).action_refuse()
        return self.history_ids.with_context(skip_confirm=True).action_approve()
