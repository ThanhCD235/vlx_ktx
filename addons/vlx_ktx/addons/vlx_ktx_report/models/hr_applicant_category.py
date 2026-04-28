from odoo import models, fields, api

class HrApplicantCategory(models.Model):
    _inherit = 'hr.applicant.category'

    x_is_empty = fields.Boolean(
        string='Phòng trống hoàn toàn', 
        compute='_compute_is_empty',
        store=True
    )

    @api.depends('vacancy', 'max_capacity')
    def _compute_is_empty(self):
        for record in self:
            record.x_is_empty = (record.vacancy > 0 and record.vacancy == record.max_capacity)
