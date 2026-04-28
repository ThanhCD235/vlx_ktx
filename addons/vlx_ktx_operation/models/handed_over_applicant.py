from odoo import models, fields, api, _

class HandedOverApplicant(models.Model):
    """Proxy model for applicants who have started working, used to define view-specific actions."""
    _name = 'handed_over_applicant'
    _inherit = 'hr.applicant'
    _table = 'hr_applicant'
    _description = 'Ứng viên đã đi làm'

    def action_cho_nghi_lam(self):
        # Trigger the existing server action
        action = self.env.ref('vlx_ktx_operation.action_quit_job_operation')
        if action:
            action.with_context(active_ids=self.ids, active_model=self._name).run()
        return {'type': 'ir.actions.client', 'tag': 'reload'}
