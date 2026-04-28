from odoo import models, fields, api
from odoo.exceptions import UserError

class AssignRoomWizard(models.TransientModel):
    _name = 'assign.room.wizard'
    _description = 'Wizard Xếp Phòng KTX'

    # location_id = fields.Selection([
    #     ('noi_hoang', 'Nội Hoàng Bắc Ninh'),
    #     ('yen_lu', 'Yên Lư Bắc Ninh'),
    #     ('que_vo_3', 'Quế Võ 3 Bắc Ninh')
    # ], string='Khu vực KTX', required=True)

    # Đổi từ Selection sang Many2one để Odoo cho phép dùng Domain (Lọc)
    location_id = fields.Many2one('ktx.site', string='KTX', required=True)
    # Trường mới để lưu danh sách ID khu vực được phép (dùng để lọc)
    allowed_location_ids = fields.Many2many('ktx.site', string="KTX hợp lệ")
    # Dùng để lọc phòng (so khớp mã)
    location_id_code = fields.Selection(related='location_id.x_ktx_location', store=False)

    room_id = fields.Many2one('hr.applicant.category', string="Chọn phòng KTX", required=False)

    applicant_id = fields.Many2one('hr.applicant', string='Ứng viên')
    x_gender = fields.Selection(related='applicant_id.x_gender', string='Giới tính (Lấy từ NV đầu tiên)', readonly=True)
    x_is_passed = fields.Boolean(related='applicant_id.x_is_passed', string='Đậu')
    x_is_failed = fields.Boolean(related='applicant_id.x_is_failed', string='Không Đậu')
    is_proposal = fields.Boolean(string='Là đề xuất', default=False)


    @api.onchange('applicant_id')
    def _onchange_applicant_id(self):
        """Cập nhật danh sách lọc khi đổi ứng viên trên giao diện"""
        area = self.applicant_id.x_working_company_id.location_id or self.applicant_id.x_ktx_location
        if area:
            locs = self.env['ktx.site'].search([('x_ktx_location', '=', area)])
        else:
            locs = self.env['ktx.site'].search([('id', '=', False)])
        
        # Lọc thêm theo Khu vực của Quản lý nếu là Area Manager
        if self.env.user.x_ktx_location_ids:
            loc_codes = self.env.user.x_ktx_location_ids.mapped('code')
            locs = locs.filtered(lambda l: l.x_ktx_location in loc_codes)
            
        self.allowed_location_ids = [(6, 0, locs.ids)]


    allowed_room_ids = fields.Many2many(
        'hr.applicant.category',
        compute='_compute_allowed_room_ids',
        store=False
    )

    @api.depends('location_id', 'x_gender', 'x_is_passed', 'x_is_failed')
    def _compute_allowed_room_ids(self):
        for rec in self:
            domain = [('vacancy', '>', 0)]
            if rec.location_id:
                domain += [('x_ktx_site_id', '=', rec.location_id.id)]
            if rec.x_gender:
                domain += [('x_studio_loai_phong', 'in', [rec.x_gender, False])]
                
            if rec.x_is_passed:
                domain += [('x_sub_zone_gender', 'in', ['male', 'female', 'other'])]
            elif not rec.x_is_failed:
                domain += [('x_sub_zone_gender', '=', 'waiting')]
            else:
                domain = [('id', '=', False)]
                
            rec.allowed_room_ids = self.env['hr.applicant.category'].search(domain)

    
    # @api.model
    # def default_get(self, fields_list):
    #     res = super(AssignRoomWizard, self).default_get(fields_list)
    #     active_ids = self.env.context.get('active_ids')
        
    #     if active_ids:
    #         # Lấy record thật từ DB
    #         applicant = self.env['hr.applicant'].browse(active_ids[0]).exists()
    #         if applicant:
    #             res.update({
    #                 'location_id': applicant.x_ktx_location,
    #             })
    #     return res

    @api.model
    def default_get(self, fields_list):
        res = super(AssignRoomWizard, self).default_get(fields_list)
        active_ids = self.env.context.get('active_ids')
        
        if active_ids:
            applicants = self.env['hr.applicant'].browse(active_ids).exists()
            if applicants:
                # Kiểm tra đăng ký KTX ngay lập tức
                non_ktx_apps = applicants.filtered(lambda a: a.x_stay_ktx != 'yes')
                if non_ktx_apps:
                    names = ", ".join(non_ktx_apps.mapped(lambda a: a.partner_name or a.name))
                    raise UserError(f"Ứng viên sau đây không đăng ký ở KTX: {names}. Vui lòng kiểm tra lại.")

                first_app = applicants[0]
                res['applicant_id'] = first_app.id
                
                # Xác định Khu vực chung dựa trên Công ty làm việc (ưu tiên) hoặc x_ktx_location
                company_areas = applicants.mapped('x_working_company_id.location_id')
                ktx_areas = applicants.mapped('x_ktx_location')
                all_areas = list(set([a for a in (company_areas + ktx_areas) if a]))
                
                area_to_filter = all_areas[0] if len(all_areas) == 1 else False
                
                # 1. Tính toán danh sách KTX được phép
                domain = []
                if area_to_filter:
                    domain.append(('x_ktx_location', '=', area_to_filter))
                else:
                    # Nếu không xác định được khu vực chung, không cho hiện KTX nào để tránh chọn nhầm
                    domain.append(('id', '=', False))
                
                # Lọc theo quyền hạn của Quản lý Khu vực (nếu có)
                if self.env.user.x_ktx_location_ids:
                    loc_codes = self.env.user.x_ktx_location_ids.mapped('code')
                    domain.append(('x_ktx_location', 'in', loc_codes))
                
                allowed_sites = self.env['ktx.site'].search(domain)
                res['allowed_location_ids'] = [(6, 0, allowed_sites.ids)]
                
                # 2. Gán mặc định KTX nếu ứng viên đầu tiên đã có chọn từ trước
                if first_app.x_selected_location_id:
                    res['location_id'] = first_app.x_selected_location_id.id
                elif len(allowed_sites) == 1:
                    res['location_id'] = allowed_sites[0].id
        return res

    # Kết hợp với Domain trong XML để cực kỳ ổn định:
    # <field name="room_id" domain="[('x_ktx_location', '=', location_id), ('x_studio_loai_phong', '=', parent_gender)]" />

    def action_confirm_assign(self):
        active_ids = self.env.context.get('active_ids')
        if not active_ids:
            return {'type': 'ir.actions.act_window_close'}

        applicants = self.env['hr.applicant'].browse(active_ids)
        selected_room = self.room_id
        selected_site = self.location_id

        if not self.is_proposal and not selected_room:
             raise UserError("Vui lòng chọn phòng trước khi xác nhận.")

        errors = []
        is_manager = self.env.user.has_group('vlx_ktx.group_vlx_hr_ktx_manager') or self.env.is_admin()
        
        # --- 1. KIỂM TRA ĐĂNG KÝ KTX ---
        for app in applicants.filtered(lambda a: a.x_stay_ktx != 'yes'):
            errors.append(f"Ứng viên '{app.partner_name or app.name}' không đăng ký ở KTX.")

        drafts_to_refuse = self.env['ktx.history']
        # --- 2. KIỂM TRA ĐÃ CÓ PHÒNG HOẶC ĐANG CHỜ DUYỆT ---
        for app in applicants.filtered(lambda a: a.x_stay_ktx == 'yes'):
            # Kiểm tra xem có phòng chưa (qua tag) hoặc có đang ở trạng thái chờ xếp phòng/đã có phòng không
            active_history = self.env['ktx.history'].search([
                ('applicant_id', '=', app.id),
                ('state', 'in', ['waiting_room', 'approved'])
            ], order='create_date desc', limit=1)
            
            if active_history:
                site_name = active_history.site_id.name or active_history.room_id.x_ktx_site_id.name or "KTX"
                errors.append(f"ứng viên '{app.partner_name or app.name}' đã được ở tòa '{site_name}', không được gửi thêm yêu cầu")
            else:
                existing_request = self.env['ktx.history'].search([
                    ('applicant_id', '=', app.id),
                    ('state', '=', 'draft')
                ], limit=1)
                if existing_request:
                    errors.append(f"ứng viên '{app.partner_name or app.name}' đã được gửi yêu cầu xếp tòa, không được gửi trùng llặp")

        # --- 3. KIỂM TRA KHU VỰC VÀ GIỚI TÍNH ---
        for app in applicants:
            if selected_room:
                app_loc = app.x_working_company_id.location_id if app.x_working_company_id else app.x_ktx_location
                if app_loc and app_loc != selected_room.x_ktx_location:
                    errors.append(f"Ứng viên '{app.partner_name or app.name}' không cùng khu vực với phòng.")
                # Sử dụng logic kiểm tra tập trung đồng nhất với Tab Hồ sơ
                check_result = selected_room.check_gender_compatibility(app)
                if check_result is not True:
                    errors.append(check_result)

                # Ràng buộc Khu(Chờ) vs Khu(Nam, Nữ, Khác) dựa vào tab Chờ kết quả
                if app.x_is_passed and selected_room.x_sub_zone_gender == 'waiting':
                    errors.append(f"Ứng viên {app.partner_name or app.name} không thuộc Khu(Chờ) vì đã đạt phỏng vấn.")
                elif not app.x_is_passed and not app.x_is_failed and selected_room.x_sub_zone_gender in ['male', 'female', 'other']:
                    errors.append(f"Ứng viên {app.partner_name or app.name} không thuộc Khu(Nam, Nữ, Khác) vì chưa có kết quả phỏng vấn.")
                elif app.x_is_failed:
                    errors.append(f"Ứng viên {app.partner_name or app.name} đã đánh giá Không Đậu phỏng vấn nên không thể xếp phòng.")
            elif self.is_proposal and selected_site:
                # Nếu chỉ đề xuất Tòa, kiểm tra xem Tòa có cùng khu vực với ứng viên không
                app_loc = app.x_working_company_id.location_id if app.x_working_company_id else app.x_ktx_location
                if app_loc and app_loc != selected_site.x_ktx_location:
                    errors.append(f"Ứng viên '{app.partner_name or app.name}' thuộc khu vực {app_loc}, không khớp với KTX {selected_site.name} ({selected_site.x_ktx_location}).")

        # In tất cả lỗi của từng ứng viên
        if errors:
            error_msg = "\n".join(f"- {e}" for e in errors)
            raise UserError(f"Không thể xếp phòng vì các lỗi sau:\n\n{error_msg}")

        # Kiểm tra số lượng chỗ trống tổng thể (chỉ khi có phòng)
        if selected_room and len(applicants) > selected_room.vacancy:
            raise UserError(f"Phòng {selected_room.name} chỉ còn {selected_room.vacancy} chỗ, bạn chọn {len(applicants)} người là quá tải!")

        # --- BƯỚC 2: TẠO YÊU CẦU DUYỆT ---
        
        if drafts_to_refuse:
            drafts_to_refuse.action_refuse()
            
        # Thực hiện việc quản lý KTX History tập trung tại Wizard thay vì rải rác ở write()
        user = self.env.user
        title = ""
        if self.env.is_admin() or user.has_group('base.group_system') or user.has_group('base.group_erp_manager'):
            title = "Admin"
        elif user.x_ktx_site_ids:
            site_names = user.x_ktx_site_ids.mapped('name')
            title = f"Quản lý tòa {', '.join(site_names)}"
        elif user.x_ktx_location_ids:
            location_names = user.x_ktx_location_ids.mapped('name')
            title = f"Quản lý Khu vực KTX {', '.join(location_names)}"
        elif user.has_group('vlx_ktx.group_vlx_hr_ktx_manager') or user.has_group('vlx_ktx.group_vlx_hr_ktx_area_manager'):
            title = "Quản lý KTX"
        elif user.has_group('vlx_ktx.group_vlx_sale_staff'):
            title = "Nhân viên Sale"
        else:
            title = "Người dùng"
            
        action_text = "Được đề xuất Phòng/Khu từ" if self.is_proposal else "Được Xếp phòng/khu từ"
        notes = f"{action_text} {title}: {user.name}"

        for app in applicants:

            history = self.env['ktx.history'].create({
                'applicant_id': app.id,
                'room_id': selected_room.id if selected_room else False,
                'site_id': selected_site.id if selected_site else False,
                'state': 'draft',
                'user_action_name': self.env.user.name,
                'notes': notes
            })
            
            if self.env.is_admin() or is_manager:
                # Admin và Quản lý tự động duyệt CẢ HAI (Đề xuất Tòa & Xếp phòng)
                history.with_context(skip_confirm=True).action_approve()
            
            # Cập nhật thông tin phòng hiển thị lên Form applicant
            app.write({
                'x_selected_location_id': self.location_id.id,
                'x_proposed_zone_id': self.room_id.id
            })
                
                
        # --- BƯỚC 3: THÔNG BÁO VÀ ĐÓNG WIZARD (Chỉ return 1 lần ở cuối) ---
        
        if self.env.is_admin():
            if self.is_proposal:
                msg = "Đã đưa ứng viên vào tòa thành công"
            else:
                msg = "Đã đưa ứng viên vào phòng thành công"
        else:
            msg = f"Đã xếp phòng {selected_room.name} thành công." if (is_manager and not self.is_proposal) else "Đã gửi yêu cầu xếp phòng vào Lịch sử KTX để chờ duyệt."
        
        return {
            'type': 'ir.actions.client',
            'tag': 'display_notification',
            'params': {
                'title': 'Thành công',
                'message': msg,
                'type': 'success',
                'sticky': False,
                'next': {'type': 'ir.actions.act_window_close'}
            }
        }