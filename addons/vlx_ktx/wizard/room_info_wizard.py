from odoo import fields, models, _


class KtxRoomInfoWizard(models.TransientModel):
    _name = "ktx.room.info.wizard"
    _description = "Thong tin phong KTX"

    room_id = fields.Many2one("hr.applicant.category", string="Phong", required=True, readonly=True)
    x_ktx_site_id = fields.Many2one(
        related="room_id.x_ktx_site_id",
        string="Thuoc KTX",
        readonly=True,
    )
    x_ktx_location = fields.Selection(
        related="room_id.x_ktx_location",
        string="Khu vuc",
        readonly=True,
    )
    x_sub_zone_gender = fields.Selection(
        related="room_id.x_sub_zone_gender",
        string="Khu",
        readonly=True,
    )
    x_studio_loai_phong = fields.Selection(
        related="room_id.x_studio_loai_phong",
        string="Gioi tinh phong",
        readonly=True,
    )
    max_capacity = fields.Integer(
        related="room_id.max_capacity",
        string="Suc chua",
        readonly=True,
    )
    vacancy = fields.Integer(
        related="room_id.vacancy",
        string="Con trong",
        readonly=True,
    )
    occupancy_count = fields.Integer(
        string="Dang o",
        compute="_compute_occupancy_count",
    )
    line_ids = fields.One2many(
        "ktx.room.info.wizard.line",
        "wizard_id",
        string="Nguoi o trong phong",
        readonly=True,
    )

    def _compute_occupancy_count(self):
        for wizard in self:
            wizard.occupancy_count = len(wizard.line_ids)


class KtxRoomInfoWizardLine(models.TransientModel):
    _name = "ktx.room.info.wizard.line"
    _description = "Chi tiet nguoi o phong KTX"
    _order = "check_in_date desc, id desc"

    wizard_id = fields.Many2one(
        "ktx.room.info.wizard",
        string="Wizard",
        required=True,
        ondelete="cascade",
    )
    applicant_id = fields.Many2one(
        "hr.applicant",
        string="Nguoi o",
        readonly=True,
    )
    x_gender = fields.Selection(
        related="applicant_id.x_gender",
        string="Gioi tinh",
        readonly=True,
    )
    x_identification_id = fields.Char(
        related="applicant_id.x_identification_id",
        string="So CCCD",
        readonly=True,
    )
    x_working_company_id = fields.Many2one(
        related="applicant_id.x_working_company_id",
        string="Cong ty",
        readonly=True,
    )
    history_id = fields.Many2one(
        "ktx.history",
        string="Lich su KTX",
        readonly=True,
    )
    check_in_date = fields.Datetime(
        string="Ngay xac nhan vao phong",
        readonly=True,
    )
    def action_open_evict_wizard(self):
        """Mở wizard xác nhận rời phòng"""
        self.ensure_one()
        return {
            'name': _('Xác nhận rời phòng'),
            'type': 'ir.actions.act_window',
            'res_model': 'ktx.room.evict.wizard',
            'view_mode': 'form',
            'target': 'new',
            'context': {
                'default_applicant_id': self.applicant_id.id,
                'default_room_id': self.wizard_id.room_id.id,
            }
        }


class KtxRoomEvictWizard(models.TransientModel):
    _name = 'ktx.room.evict.wizard'
    _description = 'Xác nhận rời phòng KTX'

    applicant_id = fields.Many2one('hr.applicant', string='Người ở', readonly=True)
    room_id = fields.Many2one('hr.applicant.category', string='Phòng', readonly=True)

    def _evict_applicant(self):
        """Logic cốt lõi để gỡ ứng viên khỏi phòng"""
        self.ensure_one()
        applicant = self.applicant_id
        room = self.room_id

        # 1. Cập nhật lịch sử (ktx.history) - Đóng bản ghi đang ở
        histories = self.env['ktx.history'].search([
            ('applicant_id', '=', applicant.id),
            ('room_id', '=', room.id),
            ('state', '=', 'approved'),
            ('check_out_date', '=', False)
        ])
        for h in histories:
            h.write({
                'check_out_date': fields.Datetime.now(),
                'state': 'checked_out',
                'notes': (h.notes or '') + f'\nĐã rời phòng lúc (Thao tác nhanh): {fields.Datetime.now()}'
            })

        # 2. Gỡ Tag phòng và xóa thông tin KTX trên hồ sơ ứng viên
        # Phải lọc bỏ các tag là phòng KTX khác nếu có (mặc dù thường chỉ có 1)
        ktx_tags = applicant.categ_ids.filtered(lambda t: t.x_ktx_location)
        commands = [(3, tag.id) for tag in ktx_tags]
        
        applicant.sudo().write({
            'categ_ids': commands,
            'x_ktx_location': False,
            'x_proposed_zone_id': False,
            'x_stay_ktx': 'no',
            'x_housing_allowance': True, # Tự động bật lại phụ cấp khi rời KTX
        })

        # 3. Đồng bộ lại số liệu sức chứa phòng
        room._sync_hierarchy_stats()

    def action_evict_only(self):
        """Chỉ rời phòng"""
        self._evict_applicant()
        return {'type': 'ir.actions.client', 'tag': 'reload'}

    def action_evict_and_quit(self):
        """Rời phòng & Nghỉ việc"""
        # Lưu lại trạng thái Ở KTX trước khi bị _evict_applicant xóa
        stay_ktx = self.applicant_id.x_stay_ktx
        
        self._evict_applicant()
        
        # Lưu trữ (Archive) ứng viên - Tương đương với việc xóa khỏi job positions
        self.applicant_id.sudo().write({
            'active': False,
            'x_quit_working_date': fields.Date.today(),
            'x_retired_stay_ktx': stay_ktx
        })
        return {'type': 'ir.actions.client', 'tag': 'reload'}
