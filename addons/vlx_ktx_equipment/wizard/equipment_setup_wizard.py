from odoo import models, fields, api

class EquipmentSetupWizard(models.TransientModel):
    _name = 'equipment.setup.wizard'
    _description = 'Cấu hình vật tư KTX'

    applicant_id = fields.Many2one('hr.applicant', string='Ứng viên', required=True)
    basic_package = fields.Boolean(string='Gói cơ bản (Mùng, mền, chiếu, gối)')
    other_items = fields.Char(string='Đồ khác (Ghi chú)')
    
    line_ids = fields.One2many('equipment.setup.wizard.line', 'wizard_id', string='Chi tiết số lượng')

    @api.model
    def default_get(self, fields_list):
        res = super(EquipmentSetupWizard, self).default_get(fields_list)
        active_id = self.env.context.get('active_id')
        if active_id:
            applicant = self.env['hr.applicant'].browse(active_id)
            res['applicant_id'] = applicant.id
            res['basic_package'] = applicant.x_equipment_basic
            res['other_items'] = applicant.x_equipment_other
            
            # Find Draft Receipt to load lines
            draft_receipt = applicant.x_equipment_receipt_ids.filtered(lambda r: r.state == 'draft')
            if draft_receipt:
                lines = []
                for line in draft_receipt[-1].line_ids:
                    lines.append((0, 0, {
                        'name': line.name,
                        'quantity': line.quantity
                    }))
                res['line_ids'] = lines
        return res

    def action_save(self):
        self.ensure_one()
        # Save simple fields
        self.applicant_id.x_equipment_basic = self.basic_package
        self.applicant_id.x_equipment_other = self.other_items

        # Build or Update Receipt
        draft_receipt = self.applicant_id.x_equipment_receipt_ids.filtered(lambda r: r.state == 'draft')
        if not draft_receipt:
            draft_receipt = self.env['vlx.equipment.receipt'].create({
                'applicant_id': self.applicant_id.id
            })
        else:
            draft_receipt = draft_receipt[-1]
            draft_receipt.line_ids.unlink() # clear existing
        
        # Populate new lines
        receipt_lines = []
        if self.basic_package:
            receipt_lines.append((0, 0, {'name': 'Mùng, mền, chiếu, gối', 'quantity': 1}))
        if self.other_items:
            receipt_lines.append((0, 0, {'name': f'Đồ khác: {self.other_items}', 'quantity': 1}))
            
        for line in self.line_ids:
            receipt_lines.append((0, 0, {'name': line.name, 'quantity': line.quantity}))
            
        draft_receipt.write({'line_ids': receipt_lines})

class EquipmentSetupWizardLine(models.TransientModel):
    _name = 'equipment.setup.wizard.line'
    _description = 'Chi tiết Số lượng vật tư wizard'

    wizard_id = fields.Many2one('equipment.setup.wizard', ondelete='cascade')
    name = fields.Char(string='Tên vật dụng', required=True)
    quantity = fields.Integer(string='Số lượng', default=1, required=True)
