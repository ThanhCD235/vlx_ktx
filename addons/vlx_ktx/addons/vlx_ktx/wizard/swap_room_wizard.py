from odoo import models, fields, api, _
from odoo.exceptions import UserError


class SwapRoomWizard(models.TransientModel):
    _name = 'swap.room.wizard'
    _description = 'Wizard Hoán đổi Phòng KTX'

    swap_mode = fields.Selection([
        ('to_room', 'Chuyển sang phòng (có slot trống)'),
        ('between', 'Hoán đổi 2 ứng viên với nhau'),
    ], string='Kiểu hoán đổi', default='to_room', required=True)

    # Danh sách ứng viên được chọn từ list view
    line_ids = fields.One2many(
        'swap.room.wizard.line',
        'wizard_id',
        string='Ứng viên',
    )

    # Dành cho mode 'to_room': phòng đích
    target_room_id = fields.Many2one(
        'hr.applicant.category',
        string='Phòng đích',
        domain="[('x_ktx_location', '!=', False)]",
    )
    target_room_vacancy = fields.Integer(
        related='target_room_id.vacancy',
        string='Còn trống',
        readonly=True,
    )
    target_room_status = fields.Selection(
        related='target_room_id.x_room_status',
        string='Trạng thái phòng đích',
        readonly=True,
    )
    target_room_gender = fields.Selection(
        related='target_room_id.x_studio_loai_phong',
        string='Giới tính phòng đích',
        readonly=True,
    )

    applicant_count = fields.Integer(
        compute='_compute_applicant_count',
        string='Số ứng viên',
        store=False,
    )

    # Thông tin tóm tắt để hiển thị
    summary_info = fields.Char(
        compute='_compute_summary_info',
        string='Tóm tắt',
        store=False,
    )

    @api.depends('line_ids')
    def _compute_applicant_count(self):
        for rec in self:
            rec.applicant_count = len(rec.line_ids)

    @api.depends('swap_mode', 'line_ids', 'target_room_id')
    def _compute_summary_info(self):
        for rec in self:
            if rec.swap_mode == 'to_room':
                n = len(rec.line_ids)
                room = rec.target_room_id.name if rec.target_room_id else '?'
                rec.summary_info = f"Chuyển {n} ứng viên → Phòng {room}"
            elif rec.swap_mode == 'between':
                if len(rec.line_ids) == 2:
                    a = rec.line_ids[0].partner_name or '?'
                    b = rec.line_ids[1].partner_name or '?'
                    rec.summary_info = f"Hoán đổi: {a} ↔ {b}"
                else:
                    rec.summary_info = f"Cần đúng 2 ứng viên (hiện có {len(rec.line_ids)})"
            else:
                rec.summary_info = ''

    @api.model
    def default_get(self, fields_list):
        res = super().default_get(fields_list)
        active_ids = self.env.context.get('active_ids', [])
        if not active_ids:
            return res

        applicants = self.env['hr.applicant'].browse(active_ids)
        lines = []
        for app in applicants:
            lines.append((0, 0, {'applicant_id': app.id}))
        res['line_ids'] = lines

        # Tự động đề xuất mode 'between' nếu chọn đúng 2 ứng viên và cả 2 đang có phòng
        if len(active_ids) == 2:
            both_have_room = all(
                any(t.x_ktx_location for t in app.categ_ids)
                for app in applicants
            )
            if both_have_room:
                res['swap_mode'] = 'between'

        return res

    def _check_manager(self):
        is_manager = (
            self.env.user.has_group('vlx_ktx.group_vlx_hr_ktx_manager')
            or self.env.user.has_group('base.group_system')
            or self.env.is_admin()
        )
        if not is_manager:
            raise UserError(_("Chỉ Quản lý KTX mới có quyền hoán đổi phòng."))

    def action_confirm_swap(self):
        self.ensure_one()
        self._check_manager()

        if not self.line_ids:
            raise UserError(_("Không có ứng viên nào được chọn."))

        if self.swap_mode == 'to_room':
            msg = self._do_move_to_room()
        elif self.swap_mode == 'between':
            msg = self._do_swap_between()
        else:
            raise UserError(_("Kiểu hoán đổi không hợp lệ."))

        return {
            'type': 'ir.actions.client',
            'tag': 'display_notification',
            'params': {
                'title': _('Thành công'),
                'message': msg,
                'type': 'success',
                'sticky': False,
                'next': {'type': 'ir.actions.act_window_close'},
            },
        }

    # ------------------------------------------------------------------
    # Mode 1: Chuyển n ứng viên sang phòng đích (có slot trống)
    # ------------------------------------------------------------------
    def _do_move_to_room(self):
        if not self.target_room_id:
            raise UserError(_("Vui lòng chọn phòng đích."))

        applicants = self.line_ids.mapped('applicant_id')
        target_room = self.target_room_id

        # Đếm số ứng viên chưa ở phòng đích (cần thực sự chiếm slot)
        applicants_to_move = applicants.filtered(
            lambda a: target_room.id not in a.categ_ids.ids
        )
        needed_slots = len(applicants_to_move)

        # Tính vacancy sau khi những người đang ở phòng đích không tính
        available = target_room.vacancy
        if needed_slots > available:
            raise UserError(_(
                "Phòng '%s' chỉ còn %d chỗ trống nhưng bạn cần chuyển %d ứng viên vào.\n"
                "(Nếu ứng viên đang ở phòng khác, hãy bỏ qua họ hoặc đảm bảo phòng đủ chỗ.)"
            ) % (target_room.name, available, needed_slots))

        # Kiểm tra giới tính
        if target_room.x_studio_loai_phong:
            for app in applicants_to_move:
                if app.x_gender and app.x_gender != target_room.x_studio_loai_phong:
                    gender_label = "Nam" if target_room.x_studio_loai_phong == 'male' else "Nữ"
                    raise UserError(_(
                        "Ứng viên '%s' (%s) không cùng giới tính với phòng '%s' (%s)."
                    ) % (app.partner_name or app.name,
                         "Nam" if app.x_gender == 'male' else "Nữ",
                         target_room.name, gender_label))

        now = fields.Datetime.now()
        moved_names = []

        for app in applicants:
            # Lấy phòng KTX hiện tại của ứng viên
            current_ktx_rooms = app.categ_ids.filtered(lambda r: r.x_ktx_location)

            # Checkout khỏi tất cả phòng cũ (trừ phòng đích nếu đã ở rồi)
            rooms_to_leave = current_ktx_rooms.filtered(lambda r: r.id != target_room.id)
            old_room_names = ', '.join(rooms_to_leave.mapped('name')) or 'chưa có phòng'

            for old_room in rooms_to_leave:
                self._checkout_applicant(app, old_room, now,
                                         note=f'Swap → {target_room.name}')

            # Checkin vào phòng đích (nếu chưa ở)
            if target_room.id not in app.categ_ids.ids:
                self._checkin_applicant(
                    app, target_room, now,
                    note=f'Swap từ {old_room_names} → {target_room.name}'
                )
                moved_names.append(app.partner_name or app.name)

        names_str = ', '.join(moved_names) if moved_names else 'không có thay đổi'
        return _(
            "Đã chuyển %d ứng viên vào phòng '%s'.\n(%s)"
        ) % (len(moved_names), target_room.name, names_str)

    # ------------------------------------------------------------------
    # Mode 2: Hoán đổi đúng 2 ứng viên giữa 2 phòng
    # ------------------------------------------------------------------
    def _do_swap_between(self):
        lines = self.line_ids
        if len(lines) != 2:
            raise UserError(_(
                "Chế độ 'Hoán đổi 2 ứng viên' yêu cầu chọn đúng 2 ứng viên "
                "(hiện đang chọn %d)."
            ) % len(lines))

        app_a = lines[0].applicant_id
        app_b = lines[1].applicant_id

        room_a_list = app_a.categ_ids.filtered(lambda r: r.x_ktx_location)
        room_b_list = app_b.categ_ids.filtered(lambda r: r.x_ktx_location)

        if not room_a_list:
            raise UserError(_(
                "Ứng viên '%s' hiện không ở trong phòng KTX nào."
            ) % (app_a.partner_name or app_a.name))
        if not room_b_list:
            raise UserError(_(
                "Ứng viên '%s' hiện không ở trong phòng KTX nào."
            ) % (app_b.partner_name or app_b.name))

        room_a = room_a_list[0]
        room_b = room_b_list[0]

        if room_a.id == room_b.id:
            raise UserError(_(
                "Cả hai ứng viên đang ở cùng một phòng '%s', không cần hoán đổi."
            ) % room_a.name)

        # Kiểm tra giới tính chéo
        if room_b.x_studio_loai_phong and app_a.x_gender and app_a.x_gender != room_b.x_studio_loai_phong:
            gender_b = "Nam" if room_b.x_studio_loai_phong == 'male' else "Nữ"
            raise UserError(_(
                "Ứng viên '%s' không thể vào phòng '%s' vì khác giới tính (phòng dành cho %s)."
            ) % (app_a.partner_name or app_a.name, room_b.name, gender_b))

        if room_a.x_studio_loai_phong and app_b.x_gender and app_b.x_gender != room_a.x_studio_loai_phong:
            gender_a = "Nam" if room_a.x_studio_loai_phong == 'male' else "Nữ"
            raise UserError(_(
                "Ứng viên '%s' không thể vào phòng '%s' vì khác giới tính (phòng dành cho %s)."
            ) % (app_b.partner_name or app_b.name, room_a.name, gender_a))

        now = fields.Datetime.now()

        # Bước 1: Checkout cả 2 khỏi phòng cũ
        self._checkout_applicant(app_a, room_a, now,
                                  note=f'Swap: {room_a.name} ↔ {room_b.name}')
        self._checkout_applicant(app_b, room_b, now,
                                  note=f'Swap: {room_b.name} ↔ {room_a.name}')

        # Bước 2: Checkin chéo (A vào phòng B, B vào phòng A)
        self._checkin_applicant(app_a, room_b, now,
                                 note=f'Swap từ {room_a.name} → {room_b.name}')
        self._checkin_applicant(app_b, room_a, now,
                                 note=f'Swap từ {room_b.name} → {room_a.name}')

        name_a = app_a.partner_name or app_a.name
        name_b = app_b.partner_name or app_b.name
        return _(
            "Đã hoán đổi phòng thành công!\n"
            "• %s: %s → %s\n"
            "• %s: %s → %s"
        ) % (name_a, room_a.name, room_b.name,
             name_b, room_b.name, room_a.name)

    # ------------------------------------------------------------------
    # Helpers dùng chung
    # ------------------------------------------------------------------
    def _checkout_applicant(self, app, room, now, note=''):
        """Rời phòng: cập nhật history + gỡ tag"""
        histories = self.env['ktx.history'].search([
            ('applicant_id', '=', app.id),
            ('room_id', '=', room.id),
            ('state', '=', 'approved'),
            ('check_out_date', '=', False),
        ])
        for h in histories:
            h.write({
                'check_out_date': now,
                'state': 'checked_out',
                'notes': (h.notes or '') + f'\n[Swap phòng] {note}',
            })
        # Gỡ tag phòng (dùng ktx_approved để bypass bảo mật write)
        app.sudo().with_context(ktx_approved=True).write({
            'categ_ids': [(3, room.id)],
        })

    def _checkin_applicant(self, app, room, now, note=''):
        """Vào phòng mới: tạo history draft rồi approve ngay"""
        history = self.env['ktx.history'].sudo().create({
            'applicant_id': app.id,
            'room_id': room.id,
            'state': 'draft',
            'user_action_name': self.env.user.name,
            'notes': f'[Swap phòng] {note}',
        })
        # Approve ngay (history.action_approve sẽ gán categ_ids + x_ktx_location)
        history.sudo().action_approve()

        # Cập nhật thêm x_proposed_zone_id và x_selected_location_id
        app.sudo().with_context(ktx_approved=True).write({
            'x_proposed_zone_id': room.id,
            'x_selected_location_id': room.x_ktx_site_id.id if room.x_ktx_site_id else False,
        })


class SwapRoomWizardLine(models.TransientModel):
    _name = 'swap.room.wizard.line'
    _description = 'Dòng ứng viên hoán đổi phòng'

    wizard_id = fields.Many2one(
        'swap.room.wizard',
        string='Wizard',
        required=True,
        ondelete='cascade',
    )
    applicant_id = fields.Many2one(
        'hr.applicant',
        string='Ứng viên',
        required=True,
    )
    partner_name = fields.Char(
        related='applicant_id.partner_name',
        string='Tên ứng viên',
        readonly=True,
    )
    x_gender = fields.Selection(
        related='applicant_id.x_gender',
        string='Giới tính',
        readonly=True,
    )
    x_stay_ktx = fields.Selection(
        related='applicant_id.x_stay_ktx',
        string='Ở KTX',
        readonly=True,
    )
    current_room_name = fields.Char(
        compute='_compute_current_room',
        string='Phòng hiện tại',
        store=False,
    )

    @api.depends('applicant_id', 'applicant_id.categ_ids')
    def _compute_current_room(self):
        for line in self:
            if line.applicant_id:
                ktx_rooms = line.applicant_id.categ_ids.filtered(
                    lambda r: r.x_ktx_location
                )
                line.current_room_name = (
                    ', '.join(ktx_rooms.mapped('name')) if ktx_rooms else '— Chưa có phòng —'
                )
            else:
                line.current_room_name = ''
