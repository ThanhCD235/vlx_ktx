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

    room_id = fields.Many2one('hr.applicant.category', string="Chọn phòng KTX", required=True)

    applicant_id = fields.Many2one('hr.applicant', string='Ứng viên')
    x_gender = fields.Selection(related='applicant_id.x_gender', string='Giới tính (Lấy từ NV đầu tiên)', readonly=True)
    x_is_passed = fields.Boolean(related='applicant_id.x_is_passed', string='Đậu')
    x_is_failed = fields.Boolean(related='applicant_id.x_is_failed', string='Không Đậu')


    @api.onchange('applicant_id')
    def _onchange_applicant_id(self):
        """Cập nhật danh sách lọc khi đổi ứng viên trên giao diện"""
        if self.applicant_id.x_working_company_id and self.applicant_id.x_working_company_id.location_id:
            locs = self.env['ktx.site'].search([('x_ktx_location', '=', self.applicant_id.x_working_company_id.location_id)])
        else:
            locs = self.env['ktx.site'].search([])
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
            applicant = self.env['hr.applicant'].browse(active_ids[0]).exists()
            if applicant:
                res['applicant_id'] = applicant.id
                
                # 1. Tính toán danh sách KTX được phép ngay khi mở
                if applicant.x_working_company_id and applicant.x_working_company_id.location_id:
                    allowed_sites = self.env['ktx.site'].search([('x_ktx_location', '=', applicant.x_working_company_id.location_id)])
                else:
                    allowed_sites = self.env['ktx.site'].search([])
                res['allowed_location_ids'] = [(6, 0, allowed_sites.ids)]
                
                # 2. Gán vị trí KTX hiện tại (nếu có)
                if applicant.x_selected_location_id:
                    res['location_id'] = applicant.x_selected_location_id.id
        return res

    # Kết hợp với Domain trong XML để cực kỳ ổn định:
    # <field name="room_id" domain="[('x_ktx_location', '=', location_id), ('x_studio_loai_phong', '=', parent_gender)]" />

    def action_confirm_assign(self):
        active_ids = self.env.context.get('active_ids')
        if not active_ids:
            return {'type': 'ir.actions.act_window_close'}

        applicants = self.env['hr.applicant'].browse(active_ids)
        selected_room = self.room_id

        errors = []
        is_manager = self.env.user.has_group('vlx_ktx.group_vlx_hr_ktx_manager') or self.env.is_admin()
        
        # --- 1. KIỂM TRA ĐĂNG KÝ KTX ---
        for app in applicants.filtered(lambda a: a.x_stay_ktx != 'yes'):
            errors.append(f"Ứng viên '{app.partner_name or app.name}' không đăng ký ở KTX.")

        drafts_to_refuse = self.env['ktx.history']
        # --- 2. KIỂM TRA ĐÃ CÓ PHÒNG HOẶC ĐANG CHỜ DUYỆT ---
        for app in applicants.filtered(lambda a: a.x_stay_ktx == 'yes'):
            has_room = any(tag.x_ktx_location for tag in app.categ_ids)
            if has_room:
                errors.append(f"Ứng viên '{app.partner_name or app.name}' đã được xếp vào phòng rồi.")
            else:
                existing_request = self.env['ktx.history'].search([
                    ('applicant_id', '=', app.id),
                    ('state', '=', 'draft')
                ], limit=1)
                if existing_request:
                    if not is_manager:
                        errors.append(f"Ứng viên '{app.partner_name or app.name}' đang ở chế độ chờ duyệt vào phòng, không được gửi trùng lặp.")
                    else:
                        drafts_to_refuse |= existing_request

        # --- 3. KIỂM TRA KHU VỰC VÀ GIỚI TÍNH ---
        for app in applicants:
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

        # In tất cả lỗi của từng ứng viên
        if errors:
            error_msg = "\n".join(f"- {e}" for e in errors)
            raise UserError(f"Không thể xếp phòng vì các lỗi sau:\n\n{error_msg}")

        # Kiểm tra số lượng chỗ trống tổng thể
        if len(applicants) > selected_room.vacancy:
            raise UserError(f"Phòng {selected_room.name} chỉ còn {selected_room.vacancy} chỗ, bạn chọn {len(applicants)} người là quá tải!")

        # --- BƯỚC 2: TẠO YÊU CẦU DUYỆT ---
        
        if drafts_to_refuse:
            drafts_to_refuse.action_refuse()
            
        # Thực hiện việc quản lý KTX History tập trung tại Wizard thay vì rải rác ở write()
        for app in applicants:
            history = self.env['ktx.history'].create({
                'applicant_id': app.id,
                'room_id': selected_room.id,
                'state': 'draft',
                'user_action_name': self.env.user.name,
                'notes': f'Yêu cầu xếp phòng từ {"Quản lý" if is_manager else "Sale"}: {self.env.user.name}'
            })
            if is_manager:
                history.action_approve()
            
            # Cập nhật thông tin phòng hiển thị lên Form applicant
            app.write({
                'x_selected_location_id': self.location_id.id,
                'x_proposed_zone_id': self.room_id.id
            })
                
                
        # --- BƯỚC 3: THÔNG BÁO VÀ ĐÓNG WIZARD (Chỉ return 1 lần ở cuối) ---
        
        msg = f"Đã xếp phòng {selected_room.name} thành công." if is_manager else "Đã gửi yêu cầu xếp phòng vào Lịch sử KTX để chờ duyệt."
        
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