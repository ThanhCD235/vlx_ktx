from odoo import models, fields, api, _
from datetime import datetime

class KTXHistory(models.Model):
    _inherit = 'ktx.history'

    x_identification_id = fields.Char(related='applicant_id.x_identification_id', string='Số CCCD', store=False)
    x_gender = fields.Selection(related='applicant_id.x_gender', string='Giới tính', store=False)
    x_birthday = fields.Date(related='applicant_id.x_birthday', string='Ngày sinh', store=False)
    x_working_company_id = fields.Many2one(related='applicant_id.x_working_company_id', string='Công ty làm việc', store=False)
    x_ktx_location = fields.Selection(related='site_id.x_ktx_location', string='Khu vực KTX', store=True)
    x_site_location_id = fields.Many2one('ktx.location', related='site_id.x_location_id', string='Khu vực KTX (ID)', store=True)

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

    def action_leave_zone_history_confirm(self):
        return {
            'name': _('Xác nhận Cho rời khu'),
            'type': 'ir.actions.act_window',
            'res_model': 'ktx.operation.confirm',
            'view_mode': 'form',
            'target': 'new',
            'context': {
                'default_message': _('Bạn có chắc chắn muốn cho ứng viên rời khu và XÓA yêu cầu này không? Dữ liệu trên thẻ ứng viên sẽ được reset lại.'),
                'default_operation_type': 'leave_zone',
                'default_history_ids': [(6, 0, self.ids)],
            }
        }

    def action_assign_room_history_confirm(self):
        from odoo.exceptions import UserError
        if not self: return
        site_ids = self.mapped('site_id')
        if len(site_ids) > 1:
            raise UserError("Vui lòng chỉ chọn các ứng viên thuộc CÙNG MỘT Tòa KTX để xếp chung phòng.")
        if not site_ids:
            raise UserError("Các hồ sơ này chưa được đề xuất vào Tòa KTX nào.")
        return {
            'name': _('Xếp Phòng KTX'),
            'type': 'ir.actions.act_window',
            'res_model': 'assign.room.history.wizard',
            'view_mode': 'form',
            'target': 'new',
            'context': {
                'default_history_ids': [(6, 0, self.ids)],
                'default_site_id': site_ids[0].id,
            }
        }

class KTXOperationConfirm(models.TransientModel):
    _name = 'ktx.operation.confirm'
    _description = 'Xác nhận Thao tác KTX'

    message = fields.Text(string='Thông báo', readonly=True)
    operation_type = fields.Selection([
        ('approve', 'Duyệt'),
        ('refuse', 'Từ chối'),
        ('leave_zone', 'Cho Rời Khu')
    ], string='Loại thao tác')
    history_ids = fields.Many2many('ktx.history', string='Danh sách hồ sơ')

    def action_confirm(self):
        self.ensure_one()
        if self.operation_type == 'approve':
            self.history_ids.action_approve()
        elif self.operation_type == 'refuse':
            self.history_ids.action_refuse()
        elif self.operation_type == 'leave_zone':
            applicants = self.history_ids.mapped('applicant_id')
            self.history_ids.unlink()
            applicants.sudo().write({
                'x_selected_location_id': False,
                'x_proposed_zone_id': False,
                'x_ktx_location': False,
            })
        return {'type': 'ir.actions.client', 'tag': 'reload'}

class AssignRoomHistoryWizard(models.TransientModel):
    _name = 'assign.room.history.wizard'
    _description = 'Wizard Xếp Phòng (Từ Lịch sử)'

    history_ids = fields.Many2many('ktx.history', string='Hồ sơ')
    site_id = fields.Many2one('ktx.site', string='Tòa KTX')
    room_id = fields.Many2one('hr.applicant.category', string='Phòng KTX', required=True)

    allowed_room_ids = fields.Many2many(
        'hr.applicant.category',
        compute='_compute_allowed_room_ids',
        store=False
    )

    @api.depends('history_ids', 'site_id')
    def _compute_allowed_room_ids(self):
        for rec in self:
            domain = [('vacancy', '>', 0)]
            if rec.site_id:
                domain += [('x_ktx_site_id', '=', rec.site_id.id)]

            if not rec.history_ids:
                rec.allowed_room_ids = self.env['hr.applicant.category'].search(domain)
                continue

            applicants = rec.history_ids.mapped('applicant_id')
            genders = list(set(applicants.mapped('x_gender')))
            
            if len(genders) == 1 and genders[0]:
                domain += [('x_studio_loai_phong', 'in', [genders[0], False])]

            passed = all(app.x_is_passed for app in applicants)
            if passed:
                domain += [('x_sub_zone_gender', 'in', ['male', 'female', 'other'])]
            else:
                domain += [('x_sub_zone_gender', '=', 'waiting')]

            rec.allowed_room_ids = self.env['hr.applicant.category'].search(domain)

    def action_confirm_assign(self):
        from odoo.exceptions import UserError
        if not self.history_ids or not self.room_id: return
        
        selected_room = self.room_id
        applicants = self.history_ids.mapped('applicant_id')
        errors = []
        for app in applicants:
            check_result = selected_room.check_gender_compatibility(app)
            if check_result is not True:
                errors.append(check_result)
        
        if len(applicants) > selected_room.vacancy:
            errors.append(f"Phòng chỉ còn {selected_room.vacancy} chỗ, bạn chọn {len(applicants)} người.")

        if errors:
            raise UserError("\n".join(errors))

        for history in self.history_ids:
            history.write({
                'room_id': selected_room.id,
                'notes': f"(Quản lý KTX xếp: {self.env.user.name})"
            })
            
        self.history_ids.with_context(skip_confirm=True).action_approve()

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
    x_interview_status = fields.Selection([
        ('passed', 'Đậu'),
        ('failed', 'Không đậu'),
        ('waiting', 'Chờ kết quả')
    ], string='Trạng thái', compute='_compute_x_interview_status', store=True)

    x_room_status_display = fields.Char(string='Phòng', compute='_compute_x_room_status_display')

    @api.depends('categ_ids', 'x_ktx_location', 'x_stay_ktx')
    def _compute_x_room_status_display(self):
        for rec in self:
            if rec.x_stay_ktx == 'no':
                rec.x_room_status_display = 'Không'
            else:
                has_room = any(tag.x_ktx_location for tag in rec.categ_ids)
                if has_room or rec.x_ktx_location:
                    rec.x_room_status_display = 'Đã có'
                else:
                    rec.x_room_status_display = 'Chưa'

    @api.depends('x_is_passed', 'x_is_failed', 'x_is_interviewed')
    def _compute_x_interview_status(self):
        for rec in self:
            if not rec.x_is_interviewed:
                rec.x_interview_status = False
            elif rec.x_is_passed:
                rec.x_interview_status = 'passed'
            elif rec.x_is_failed:
                rec.x_interview_status = 'failed'
            else:
                rec.x_interview_status = 'waiting'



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

class IrActionsActions(models.Model):
    _inherit = 'ir.actions.actions'

    @api.model
    def get_bindings(self, model_name):
        res = super(IrActionsActions, self).get_bindings(model_name)
        if model_name in ['hr.applicant', 'ktx.history']:
            is_admin = self.env.is_admin()
            is_duyet = self.env.user.has_group('vlx_ktx.group_vlx_hr_ktx_manager')
            is_khuvuc = self.env.user.has_group('vlx_ktx.group_vlx_hr_ktx_area_manager')
            has_location = bool(self.env.user.x_ktx_location_ids)
            has_site = bool(self.env.user.x_ktx_site_ids)

            hidden_ids = []

            # 1. Ẩn Xếp phòng KTX đối với: Quản lý KTX/Khu vực CỤ THỂ (có x_ktx_location_ids), KHÔNG có Tòa (x_ktx_site_ids), và KHÔNG phải Quản lý Duyệt/Admin
            if not is_admin and not is_duyet and is_khuvuc and has_location and not has_site:
                action_to_hide = self.env.ref('vlx_ktx_operation.action_assign_room_operation', raise_if_not_found=False)
                action_to_hide_2 = self.env.ref('vlx_ktx.action_assign_room_server', raise_if_not_found=False)
                if action_to_hide: hidden_ids.append(action_to_hide.id)
                if action_to_hide_2: hidden_ids.append(action_to_hide_2.id)
                
            # 2. (Tùy chọn) Ẩn Đề xuất KTX đối với Quản lý Tòa (Site Manager) nếu cần thiết, dựa trên logic cũ
            if not is_admin and not is_duyet and is_khuvuc and has_site:
                action_propose = self.env.ref('vlx_ktx_operation.action_propose_room_operation', raise_if_not_found=False)
                if action_propose: hidden_ids.append(action_propose.id)

            if hidden_ids and 'action' in res:
                # Lọc bỏ các action thuộc diện cấm khỏi danh sách
                res['action'] = [a for a in res['action'] if a.get('id') not in hidden_ids]
        return res
