from odoo import models, fields, api

class VlxEquipmentMassScheduleWizard(models.TransientModel):
    _name = 'vlx.equipment.mass.schedule.wizard'
    _description = 'Xếp lịch cấp đồ hàng loạt'

    date = fields.Date(
        string='Ngày cấp đồ mong muốn',
        required=True,
        default=fields.Date.context_today
    )
    
    applicant_ids = fields.Many2many(
        'hr.applicant',
        string='Nhân sự được chọn'
    )

    @api.model
    def default_get(self, fields_list):
        res = super(VlxEquipmentMassScheduleWizard, self).default_get(fields_list)
        active_ids = self.env.context.get('active_ids')
        if active_ids and 'applicant_ids' in fields_list:
            res['applicant_ids'] = [(6, 0, active_ids)]
        return res

    def action_apply(self):
        self.ensure_one()
        if not self.applicant_ids:
            return {'type': 'ir.actions.act_window_close'}

        # Tìm lịch cấp đồ cho ngày này
        Schedule = self.env['vlx.equipment.schedule']
        schedule = Schedule.search([('date', '=', self.date)], limit=1)
        
        # Nếu chưa có thì tự động tạo mới
        if not schedule:
            schedule = Schedule.create({
                'date': self.date,
                'name': f"Lịch cấp đồ {self.date}"
            })
        
        # Gán nhân sự vào lịch và tự động tạo Biên nhận nháp
        for applicant in self.applicant_ids:
            applicant.write({
                'x_equipment_schedule_id': schedule.id
            })
            
            # Kiểm tra xem đã có Biên nhận nháp chưa
            draft_receipt = applicant.x_equipment_receipt_ids.filtered(lambda r: r.state == 'draft')
            if not draft_receipt:
                # Tạo biên nhận mới
                receipt_vals = {
                    'applicant_id': applicant.id,
                }
                receipt = self.env['vlx.equipment.receipt'].create(receipt_vals)
                
                # Tự động thêm dòng Gói cơ bản nếu nhân viên được tick chọn
                if applicant.x_equipment_basic:
                    self.env['vlx.equipment.receipt.line'].create({
                        'receipt_id': receipt.id,
                        'name': 'Mùng, mền, chiếu, gối (Gói cơ bản)',
                        'quantity': 1
                    })
        
        return {
            'type': 'ir.actions.client',
            'tag': 'display_notification',
            'params': {
                'title': 'Thành công',
                'message': f'Đã xếp lịch và tạo biên nhận cho {len(self.applicant_ids)} nhân sự vào ngày {self.date}',
                'type': 'success',
                'sticky': False,
            }
        }
