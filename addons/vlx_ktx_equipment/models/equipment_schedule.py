from odoo import models, fields, api

class VlxEquipmentSchedule(models.Model):
    _name = 'vlx.equipment.schedule'
    _description = 'Lịch cấp đồ KTX'
    _order = 'date desc'

    name = fields.Char(string='Tên Lịch cấp đồ', required=True, copy=False, default='Mới')
    date = fields.Date(string='Ngày cấp', required=True, default=fields.Date.context_today)
    
    applicant_ids = fields.One2many(
        'hr.applicant',
        'x_equipment_schedule_id',
        string='Danh sách nhân sự',
        domain="[('x_stay_ktx', '=', 'yes')]"
    )
    
    staff_count = fields.Integer(
        string='Số lượng nhân sự',
        compute='_compute_staff_count',
        store=True
    )

    state = fields.Selection([
        ('todo', 'Chưa hoàn thành'),
        ('done', 'Hoàn thành')
    ], string='Trạng thái', compute='_compute_state', store=True, default='todo')

    @api.depends('applicant_ids.x_equipment_status')
    def _compute_state(self):
        for record in self:
            if not record.applicant_ids:
                record.state = 'todo'
                continue
            
            all_provisioned = all(a.x_equipment_status == 'provisioned' for a in record.applicant_ids)
            if all_provisioned:
                record.state = 'done'
            else:
                record.state = 'todo'

    @api.depends('applicant_ids')
    def _compute_staff_count(self):
        for record in self:
            record.staff_count = len(record.applicant_ids)

    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            if not vals.get('name') or vals.get('name') == 'Mới':
                date_val = vals.get('date') or fields.Date.today()
                vals['name'] = f"Lịch cấp đồ {date_val}"
        return super(VlxEquipmentSchedule, self).create(vals_list)

    def write(self, vals):
        res = super(VlxEquipmentSchedule, self).write(vals)
        if 'date' in vals:
            for record in self:
                if record.name.startswith('Lịch cấp đồ'):
                    record.name = f"Lịch cấp đồ {record.date}"
        return res
