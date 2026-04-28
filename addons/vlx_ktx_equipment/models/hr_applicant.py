from odoo import models, fields, api

class HrApplicant(models.Model):
    _inherit = 'hr.applicant'

    x_equipment_status = fields.Selection([
        ('unprovisioned', 'Chưa cấp đồ'),
        ('provisioned', 'Đã cấp đồ')
    ], string='Trạng thái cấp đồ', default='unprovisioned', compute='_compute_equipment_status', store=True)

    x_equipment_date = fields.Date(
        string='Ngày cấp đồ',
        compute='_compute_equipment_date',
        inverse='_inverse_equipment_date',
        store=True
    )

    x_equipment_schedule_id = fields.Many2one(
        'vlx.equipment.schedule',
        string='Lịch cấp đồ (HT)'
    )

    @api.depends('x_equipment_schedule_id.date')
    def _compute_equipment_date(self):
        for record in self:
            record.x_equipment_date = record.x_equipment_schedule_id.date

    def _inverse_equipment_date(self):
        for record in self:
            if record.x_equipment_date:
                # Tìm hoặc tạo lịch cho ngày này
                Schedule = self.env['vlx.equipment.schedule']
                schedule = Schedule.search([('date', '=', record.x_equipment_date)], limit=1)
                if not schedule:
                    schedule = Schedule.create({
                        'date': record.x_equipment_date,
                        'name': f"Lịch cấp đồ {record.x_equipment_date}"
                    })
                record.x_equipment_schedule_id = schedule.id

                # TỰ ĐỘNG TẠO BIÊN NHẬN NẾU CHƯA CÓ
                draft_receipt = record.x_equipment_receipt_ids.filtered(lambda r: r.state == 'draft')
                if not draft_receipt:
                    receipt = self.env['vlx.equipment.receipt'].create({'applicant_id': record.id})
                    # Nếu có tick gói cơ bản thì thêm dòng vật tư luôn
                    if record.x_equipment_basic:
                        self.env['vlx.equipment.receipt.line'].create({
                            'receipt_id': receipt.id,
                            'name': 'Mùng, mền, chiếu, gối (Gói cơ bản)',
                            'quantity': 1
                        })
            else:
                record.x_equipment_schedule_id = False

    x_equipment_basic = fields.Boolean(
        string='Gói cơ bản (Mùng, mền, chiếu, gối)',
        default=False
    )

    x_equipment_other = fields.Char(
        string='Đồ khác'
    )
    
    x_equipment_receipt_ids = fields.One2many(
        'vlx.equipment.receipt',
        'applicant_id',
        string='Biên nhận cấp đồ'
    )

    @api.depends('x_equipment_receipt_ids.state')
    def _compute_equipment_status(self):
        for record in self:
            confirmed_receipts = record.x_equipment_receipt_ids.filtered(lambda r: r.state == 'confirmed')
            if confirmed_receipts:
                record.x_equipment_status = 'provisioned'
            else:
                record.x_equipment_status = 'unprovisioned'
