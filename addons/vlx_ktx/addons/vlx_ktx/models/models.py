import re
import unicodedata

from odoo import models, fields, api, _
from odoo.exceptions import UserError, ValidationError

KTX_LOCATION_SELECTION = [
    ('noi_hoang', 'Noi Hoang Bac Ninh'),
    ('yen_lu', 'Yen Lu Bac Ninh'),
    ('que_vo_3', 'Que Vo 3 Bac Ninh'),
]

KTX_SUB_ZONE_SELECTION = [
    ('male', 'Nam'),
    ('female', 'Nu'),
    ('waiting', 'Cho'),
    ('other', 'Khac'),
]

KTX_ROOM_GENDER_SELECTION = [
    ('male', 'Nam'),
    ('female', 'Nu'),
]


def _sanitize_ktx_location_code(value):
    normalized_value = unicodedata.normalize('NFD', (value or '').strip())
    normalized_value = normalized_value.replace('đ', 'd').replace('Đ', 'D')
    ascii_value = normalized_value.encode('ascii', 'ignore').decode('ascii')
    ascii_value = ascii_value.lower()
    ascii_value = re.sub(r'[^a-z0-9]+', '_', ascii_value).strip('_')
    return ascii_value or 'khu_vuc'


def _get_ktx_location_selection(recordset):
    selection = []
    seen_codes = set()
    env = getattr(recordset, 'env', None)
    if env:
        locations = env['ktx.location'].sudo().search([], order='name')
        for location in locations:
            code = (location.code or '').strip()
            if code and code not in seen_codes:
                selection.append((code, location.name or code))
                seen_codes.add(code)
    for code, label in KTX_LOCATION_SELECTION:
        if code not in seen_codes:
            selection.append((code, label))
            seen_codes.add(code)
    return selection


def _get_ktx_location_labels(env):
    labels = dict(KTX_LOCATION_SELECTION)
    for location in env['ktx.location'].sudo().search([]):
        if location.code:
            labels[location.code] = location.name or location.code
    return labels


def _safe_sanitize_ktx_location_code(value):
    normalized_value = unicodedata.normalize('NFD', (value or '').strip())
    normalized_value = normalized_value.replace('\u0111', 'd').replace('\u0110', 'D')
    ascii_value = normalized_value.encode('ascii', 'ignore').decode('ascii')
    ascii_value = ascii_value.lower()
    ascii_value = re.sub(r'[^a-z0-9]+', '_', ascii_value).strip('_')
    return ascii_value or 'khu_vuc'


class KtxSite(models.Model):
    _name = 'ktx.site'
    _description = 'KTX'
    _order = 'x_ktx_location, name'

    name = fields.Char(string='Ten KTX / Dia chi', required=True)
    x_ktx_location = fields.Selection(selection=_get_ktx_location_selection, string='Khu vuc')
    address = fields.Char(string='Dia chi')
    room_ids = fields.One2many('hr.applicant.category', 'x_ktx_site_id', string='Phong')
    room_count = fields.Integer(string='So phong', compute='_compute_room_stats', store=True)
    total_capacity = fields.Integer(string='Tong suc chua', compute='_compute_room_stats', store=True, group_operator='sum')
    total_vacancy = fields.Integer(string='Tong con trong', compute='_compute_room_stats', store=True, group_operator='sum')
    x_location_id = fields.Many2one('ktx.location', string='Khu vuc (ID)', compute='_compute_x_location_id', store=True)
    x_can_manage = fields.Boolean(string='Co the quan ly', compute='_compute_can_manage')

    def _compute_can_manage(self):
        is_manager = (
            self.env.user.has_group('vlx_ktx.group_vlx_hr_ktx_manager')
            or self.env.user.has_group('base.group_system')
            or self.env.is_admin()
        )
        for record in self:
            record.x_can_manage = is_manager

    @api.depends('room_ids', 'room_ids.max_capacity', 'room_ids.vacancy')
    def _compute_room_stats(self):
        for record in self:
            record.room_count = len(record.room_ids)
            record.total_capacity = sum(record.room_ids.mapped('max_capacity'))
            record.total_vacancy = sum(record.room_ids.mapped('vacancy'))

    def action_sync_all_stats(self):
        """Nút bấm thủ công để đồng bộ lại toàn bộ số liệu của Site này"""
        self.ensure_one()
        if not self.x_can_manage:
            raise UserError(_("Bạn không có quyền thực hiện tác vụ này."))
            
        # Kích hoạt recompute chuỗi
        self.modified(['room_ids'])
        self._compute_room_stats()
        self.env.flush_all()
        
        # Nếu có location, kích hoạt tiếp
        if self.x_location_id:
            self.x_location_id.action_sync_all_stats()
            
        return True

    @api.depends('x_ktx_location')
    def _compute_x_location_id(self):
        Location = self.env['ktx.location']
        for record in self:
            if record.x_ktx_location:
                location = Location.search([('code', '=', record.x_ktx_location)], limit=1)
                record.x_location_id = location.id if location else False
            else:
                record.x_location_id = False

    @api.model
    def bootstrap_sites_from_rooms(self):
        Room = self.env['hr.applicant.category'].with_context(active_test=False)
        rooms = Room.search([('x_ktx_location', '!=', False), ('x_ktx_site_id', '=', False)])
        if not rooms:
            return True

        labels = _get_ktx_location_labels(self.env)
        for location_code in sorted(set(rooms.mapped('x_ktx_location'))):
            default_name = labels.get(location_code, location_code or 'KTX')
            site = self.search([
                ('x_ktx_location', '=', location_code),
                ('name', '=', default_name),
            ], limit=1)
            if not site:
                site = self.create({
                    'name': default_name,
                    'x_ktx_location': location_code,
                })
            rooms.filtered(lambda room: room.x_ktx_location == location_code).write({
                'x_ktx_site_id': site.id,
            })
        return True

    @api.model_create_multi
    def create(self, vals_list):
        sites = super().create(vals_list)
        for site in sites:
            if site.room_ids:
                site.room_ids.write({
                    'x_ktx_site_id': site.id,
                    'x_ktx_location': site.x_ktx_location,
                })
        return sites

    def write(self, vals):
        result = super().write(vals)
        if 'x_ktx_location' in vals:
            for site in self:
                if site.room_ids:
                    site.room_ids.write({'x_ktx_location': site.x_ktx_location})
        return result

    def action_open_edit_form(self):
        self.ensure_one()
        if not self.x_can_manage:
            raise UserError(_("Ban khong co quyen sua thong tin KTX."))
        return {
            'type': 'ir.actions.act_window',
            'name': _('Thong tin KTX'),
            'res_model': 'ktx.site',
            'res_id': self.id,
            'view_mode': 'form',
            'views': [(self.env.ref('vlx_ktx.view_ktx_site_form').id, 'form')],
            'target': 'new',
            'context': {
                **self.env.context,
                'form_view_initial_mode': 'edit',
            },
        }

    def action_delete_if_empty(self):
        self.ensure_one()
        site_name = self.name
        self.unlink()
        return {
            'type': 'ir.actions.client',
            'tag': 'display_notification',
            'params': {
                'title': _('Thanh cong'),
                'message': _("Da xoa KTX '%s'.") % (site_name,),
                'type': 'success',
                'sticky': False,
                'next': {'type': 'ir.actions.client', 'tag': 'reload'},
            },
        }

    def unlink(self):
        for site in self:
            if not site.x_can_manage:
                raise UserError(_("Ban khong co quyen xoa KTX."))
            if site.room_ids:
                raise UserError(
                    _("Chi duoc xoa KTX '%s' khi khong con phong nao.") % (site.name,)
                )
        return super().unlink()


class HrApplicantCategory(models.Model):
    _inherit = 'hr.applicant.category'

    # Override constraint gốc của Odoo: tên phòng chỉ cần unique trong cùng site KTX
    # (cho phép P101 tồn tại ở nhiều tòa nhà / khu vực KTX khác nhau)
    _sql_constraints = [
        ('name_uniq', 'unique (name, x_ktx_site_id)',
         'Tên phòng này đã tồn tại trong KTX này! Vui lòng dùng tên khác hoặc chọn KTX khác.'),
    ]

    max_capacity = fields.Integer(string='Sức chứa tối đa', default=4, group_operator='sum')
    x_is_sub_zone = fields.Boolean(string='Phân Khu', default=False)

    x_ktx_location = fields.Selection(selection=_get_ktx_location_selection, string='Khu vực KTX')

    x_ktx_site_id = fields.Many2one('ktx.site', string='Site KTX')

    x_studio_loai_phong = fields.Selection([
        ('male', 'Nam'),
        ('female', 'Nữ')
    ], string='Giới tính Phòng')

    x_address = fields.Char(string='Dia chi')

    @api.onchange('x_ktx_site_id')
    def _onchange_ktx_site_id(self):
        for record in self:
            if record.x_ktx_site_id:
                record.x_ktx_location = record.x_ktx_site_id.x_ktx_location

    @api.onchange('x_ktx_location')
    def _onchange_ktx_location(self):
        for record in self:
            if record.x_ktx_site_id and record.x_ktx_site_id.x_ktx_location != record.x_ktx_location:
                record.x_ktx_site_id = False

    def check_gender_compatibility(self, applicant):
        """Logic kiểm tra giới tính tập trung: Chỉ quan tâm giới tính Phòng"""
        self.ensure_one()
        if not applicant.x_gender:
            return True

        # Zero-Trust: Luôn lấy dữ liệu mới nhất từ DB để tránh cache
        room = self.sudo().search([('id', '=', self.id)], limit=1)
        
        # Chỉ kiểm tra matching với Giới tính Phòng (x_studio_loai_phong)
        if room.x_studio_loai_phong and applicant.x_gender != room.x_studio_loai_phong:
            gender_label = "Nam" if room.x_studio_loai_phong == 'male' else "Nữ"
            return f"Ứng viên '{applicant.partner_name or applicant.name}' không cùng giới tính với Phòng {room.name} ({gender_label})."
        
        if not room.x_studio_loai_phong:
            return f"Phòng '{room.name}' chưa được cấu hình giới tính."

        return True
    x_sub_zone_gender = fields.Selection([
        ('male', 'Nam'),
        ('female', 'Nữ'),
        ('waiting', 'Chờ'),
        ('other', 'Khác')
    ], string='Khu')

    @api.onchange('x_sub_zone_gender')
    def _onchange_sub_zone_gender_auto_room(self):
        """Tự động điền Giới tính Phòng dựa trên Khu"""
        if self.x_sub_zone_gender == 'male':
            self.x_studio_loai_phong = 'male'
        elif self.x_sub_zone_gender == 'female':
            self.x_studio_loai_phong = 'female'

    # Many2many với ứng viên
    applicant_ids = fields.Many2many(
        'hr.applicant', 
        relation='hr_applicant_hr_applicant_category_rel',
        column1='hr_applicant_category_id', 
        column2='hr_applicant_id', 
        string='Ứng viên trong phòng'
    )

    vacancy = fields.Integer(
        string='Còn trống', 
        compute='_compute_vacancy',
        store=True,
        readonly=True,
        group_operator='sum'
    )
    x_room_status = fields.Selection(
        [
            ('empty', 'R\u1ed7ng'),
            ('partial', 'S\u1eafp full'),
            ('full', '\u0110\u00e3 full'),
        ],
        string='Tr\u1ea1ng th\u00e1i',
        compute='_compute_room_status',
        readonly=True,
    )
    
    def _get_occupied_count(self):
        """Đếm số lượng ứng viên thực tế đang ở trong phòng"""
        self.ensure_one()
        # Nếu là NewId (đang tạo trên giao diện), đếm từ applicant_ids
        if isinstance(self.id, models.NewId):
            return len(self.applicant_ids)
        # Nếu đã có trong DB, search_count để chính xác tuyệt đối
        return self.env['hr.applicant'].with_context(active_test=False).search_count([
            ('categ_ids', 'in', self.id)
        ])

    @api.onchange('max_capacity')
    def _onchange_max_capacity(self):
        # Tránh việc bỏ qua giá trị 0 (vẫn là một thay đổi hợp lệ cần kiểm tra)
        if self.max_capacity is not False:
            occupied = self._get_occupied_count()
            if self.max_capacity < occupied:
                # Lấy giá trị cũ từ database (trạng thái lưu cuối cùng)
                prev_capacity = self._origin.max_capacity or 4
                
                # Khôi phục ngay lập tức sức chứa và số chỗ trống trên giao diện
                self.max_capacity = prev_capacity
                self.vacancy = max(0, prev_capacity - occupied)

                return {
                    'value': {
                        'max_capacity': self.max_capacity,
                        'vacancy': self.vacancy,
                    },
                    'warning': {
                        'title': _("Cảnh báo sức chứa"),
                        'message': _("Sức chứa tối đa (%s) không thể nhỏ hơn số người thực tế đang ở trong phòng (%s). Dữ liệu đã được khôi phục.") % (self.max_capacity, occupied)
                    }
                }

    @api.constrains('max_capacity', 'applicant_ids')
    def _check_capacity_occupants(self):
        for record in self:
            occupants_count = record._get_occupied_count()
            if record.max_capacity < occupants_count:
                raise ValidationError(_(
                    "Sức chứa tối đa (%s) của phòng '%s' không thể nhỏ hơn số người thực tế đang ở (%s)."
                ) % (record.max_capacity, record.name, occupants_count))

    occupied_count = fields.Integer(string='Đang ở', compute='_compute_occupied_count', store=True)

    @api.depends('applicant_ids', 'max_capacity')
    def _compute_occupied_count(self):
        for record in self:
            record.occupied_count = record._get_occupied_count()

    capacity_usage = fields.Integer(string='Người đang ở', compute='_compute_capacity_usage', store=False)
    x_can_edit_tag = fields.Boolean(compute='_compute_can_edit_tag')

    def _compute_can_edit_tag(self):
        is_manager = self.env.user.has_group('vlx_ktx.group_vlx_hr_ktx_manager') or self.env.user.has_group('base.group_system') or self.env.is_admin()
        for record in self:
            record.x_can_edit_tag = is_manager

    @api.model_create_multi
    def create(self, vals_list):
        """Chặn quyền tạo mới nếu không phải Quản lý KTX hoặc Admin"""
        if not self.env.user.has_group('vlx_ktx.group_vlx_hr_ktx_manager') and not self.env.user.has_group('base.group_system') and not self.env.is_admin():
            raise UserError(_("Bạn không có quyền tạo Tag mới."))
        normalized_vals_list = []
        for vals in vals_list:
            normalized_vals = dict(vals)
            site_id = normalized_vals.get('x_ktx_site_id')
            if site_id:
                site = self.env['ktx.site'].browse(site_id)
                if site.exists():
                    normalized_vals['x_ktx_location'] = site.x_ktx_location
            if normalized_vals.get('x_sub_zone_gender') == 'male':
                normalized_vals['x_studio_loai_phong'] = 'male'
            elif normalized_vals.get('x_sub_zone_gender') == 'female':
                normalized_vals['x_studio_loai_phong'] = 'female'
            normalized_vals_list.append(normalized_vals)
        records = super().create(normalized_vals_list)
        # Đồng bộ số liệu ngay khi tạo phòng mới
        records._sync_hierarchy_stats()
        return records

    def _sync_hierarchy_stats(self):
        """Hàm tập trung đếm lại và đồng bộ số liệu lên Tòa nhà và Khu vực"""
        if not self:
            return
            
        # 1. Đảm bảo dữ liệu hiện tại được ghi xuống DB
        self.env.flush_all()
        
        # 2. Xử lý cấp Tòa nhà (Site)
        sites = self.mapped('x_ktx_site_id').filtered(lambda s: s.exists())
        if sites:
            sites.invalidate_recordset(['room_count', 'total_capacity', 'total_vacancy'])
            sites.modified(['room_ids'])
            
        # 3. Xử lý cấp Khu vực (Location) - CẦN THIẾT cho cả trường hợp phòng không có Site
        # Lấy location từ Site hoặc lấy trực tiếp từ trường Selection code của phòng
        locations = sites.mapped('x_location_id').filtered(lambda l: l.exists())
        
        # Tìm thêm các Location từ code x_ktx_location của những phòng không có Site
        loc_codes = set(self.filtered(lambda r: not r.x_ktx_site_id).mapped('x_ktx_location'))
        if loc_codes:
            extra_locs = self.env['ktx.location'].search([('code', 'in', list(loc_codes))])
            locations |= extra_locs
            
        if locations:
            locations.invalidate_recordset(['total_capacity', 'total_vacancy'])
            # Trigger recompute triệt để cho cấp Khu vực
            locations.modified(['site_ids', 'total_capacity', 'total_vacancy'])
            for loc in locations:
                loc._compute_totals()

        self.env.flush_all()
        self.env.invalidate_all()

    def write(self, vals):
        """HỢP NHẤT LOGIC BẢO MẬT VÀ QUẢN LÝ ỨNG VIÊN"""
        is_manager = self.env.user.has_group('vlx_ktx.group_vlx_hr_ktx_manager') or self.env.user.has_group('base.group_system') or self.env.is_admin()
        
        # 1. Chặn quyền sửa các trường cấu hình quan trọng nếu không phải Quản lý KTX hoặc Admin
        protected_fields = ['x_sub_zone_gender', 'x_studio_loai_phong', 'max_capacity']
        if any(f in vals for f in protected_fields) and not is_manager:
            raise UserError(_("Chỉ Quản lý KTX mới có quyền thay đổi cấu hình Khu/Giới tính."))

        # 2. Logic điều phối ứng viên (CHẶN N8N HOẶC TOOL BÊN NGOÀI CẬP NHẬT NGƯỢC QUA applicant_ids)
        if 'applicant_ids' in vals and not self.env.context.get('ktx_approved'):
            new_commands = []
            for cmd in vals['applicant_ids']:
                if cmd[0] in [3, 5]:  # Gỡ 1 id (3) hoặc gỡ hết (5)
                    new_commands.append(cmd)
                elif cmd[0] == 4: # Thêm ID mới -> Bị chặn nếu không qua quy trình KTX
                    continue
                elif cmd[0] == 6: # Thay thế bằng list ID mới -> Chỉ giữ lại những người cũ
                    allowed_ids = []
                    for rec in self:
                        allowed_ids.extend(rec.applicant_ids.ids)
                    new_commands.append((6, 0, allowed_ids))
                else:
                    new_commands.append(cmd)
            vals['applicant_ids'] = new_commands

        site_id = vals.get('x_ktx_site_id')
        if site_id:
            site = self.env['ktx.site'].browse(site_id)
            if site.exists():
                vals['x_ktx_location'] = site.x_ktx_location

        if vals.get('x_sub_zone_gender') == 'male':
            vals['x_studio_loai_phong'] = 'male'
        elif vals.get('x_sub_zone_gender') == 'female':
            vals['x_studio_loai_phong'] = 'female'

        result = super(HrApplicantCategory, self).write(vals)

        # Khi thay đổi các trường ảnh hưởng đến sức chứa hoặc số người
        sync_fields = ['max_capacity', 'applicant_ids', 'x_ktx_site_id']
        if any(f in vals for f in sync_fields):
            # 1. Thông báo cho Odoo rằng các bản ghi KTX liên quan đã bị "thay đổi nội bộ"
            # Điều này kích hoạt việc tính toán lại các trường stored compute của KTX và Khu vực
            sites = self.mapped('x_ktx_site_id').filtered(lambda s: s.exists())
            if sites:
                sites.modified(['room_ids'])
            
            # 2. Đồng bộ hóa logic sâu hơn
            self._sync_hierarchy_stats()

        return result

    def unlink(self):
        """Chặn quyền xóa nếu không phải Quản lý KTX hoặc Admin"""
        if not self.env.user.has_group('vlx_ktx.group_vlx_hr_ktx_manager') and not self.env.user.has_group('base.group_system') and not self.env.is_admin():
            raise UserError(_("Bạn không có quyền xóa Tag."))
        # Chặn xóa nếu phòng còn người
        for record in self:
            occupants = self.env['hr.applicant'].with_context(active_test=False).search_count([
                ('categ_ids', 'in', record.id)
            ])
            if occupants > 0:
                raise UserError(_("Không thể xóa phòng '%s' vì hiện có %d ứng viên đang ở.") % (record.name, occupants))
        return super().unlink()

    @api.depends('max_capacity', 'applicant_ids')
    def _compute_vacancy(self):
        for record in self:
            occupied_count = record._get_occupied_count()
            record.vacancy = max(0, (record.max_capacity or 0) - occupied_count)


    @api.depends('vacancy', 'max_capacity')
    def _compute_room_status(self):
        for record in self:
            max_capacity = max(record.max_capacity or 0, 0)
            vacancy = max(record.vacancy or 0, 0)
            if max_capacity and vacancy >= max_capacity:
                record.x_room_status = 'empty'
            elif vacancy <= 0:
                record.x_room_status = 'full'
            else:
                record.x_room_status = 'partial'

    def _compute_capacity_usage(self):
        for record in self:
            record.capacity_usage = self.env['hr.applicant'].with_context(active_test=False).search_count([
                ('categ_ids', 'in', record.id)
            ])

    @api.depends('name', 'vacancy')
    def _compute_display_name(self):
        context = self._context
        raw_applicant_id = context.get('active_id') or context.get('default_applicant_id')
        applicant_id = raw_applicant_id if isinstance(raw_applicant_id, int) else False
        is_wizard = context.get('active_model') == 'assign.room.wizard'

        for record in self:
            if not record.id or isinstance(record.id, models.NewId):
                record.display_name = record.name or "Phòng mới"
                continue

            base_name = record.name or ''
            if record.vacancy <= 0:
                record.display_name = f"{base_name} (Hết chỗ)"
            else:
                record.display_name = f"{base_name} (Trống: {record.vacancy})"

    @api.model
    def get_views(self, views, options=None):
        res = super(HrApplicantCategory, self).get_views(views, options)
        if self.env.user.has_group('vlx_ktx.group_vlx_sale_staff') and not self.env.user.has_group('vlx_ktx.group_vlx_hr_ktx_manager') and not self.env.is_admin():
            from lxml import etree
            for view_name, view_data in res.get('views', {}).items():
                if view_name in ['list', 'form', 'tree']:
                    arch_text = view_data.get('arch')
                    if arch_text:
                        doc = etree.fromstring(arch_text.encode('utf-8'))
                        doc.set('create', '0')
                        doc.set('delete', '0')
                        doc.set('edit', '0')
                        view_data['arch'] = etree.tostring(doc, encoding='unicode')
        return res

    @api.model
    def fields_view_get(self, view_id=None, view_type='form', toolbar=False, submenu=False):
        res = super(HrApplicantCategory, self).fields_view_get(view_id=view_id, view_type=view_type, toolbar=toolbar, submenu=submenu)
        if self.env.user.has_group('vlx_ktx.group_vlx_sale_staff') and not self.env.user.has_group('vlx_ktx.group_vlx_hr_ktx_manager') and not self.env.is_admin():
            from lxml import etree
            if view_type in ['list', 'form', 'tree']:
                doc = etree.fromstring(res['arch'].encode('utf-8'))
                doc.set('create', '0')
                doc.set('delete', '0')
                doc.set('edit', '0')
                res['arch'] = etree.tostring(doc, encoding='unicode')
        return res

    def _prepare_room_info_wizard_lines(self):
        self.ensure_one()
        active_histories = self.env['ktx.history'].with_context(active_test=False).search([
            ('room_id', '=', self.id),
            ('state', '=', 'approved'),
            ('check_out_date', '=', False),
        ], order='check_in_date desc, id desc')

        history_by_applicant = {}
        for history in active_histories:
            history_by_applicant.setdefault(history.applicant_id.id, history)

        applicants = (
            self.applicant_ids.with_context(active_test=False)
            | active_histories.mapped('applicant_id').with_context(active_test=False)
        ).sorted(lambda applicant: (applicant.partner_name or applicant.name or '').lower())

        return [
            (0, 0, {
                'applicant_id': applicant.id,
                'history_id': history_by_applicant.get(applicant.id).id if history_by_applicant.get(applicant.id) else False,
                'check_in_date': history_by_applicant.get(applicant.id).check_in_date if history_by_applicant.get(applicant.id) else False,
            })
            for applicant in applicants
        ]

    def action_open_room_info(self):
        self.ensure_one()
        wizard = self.env['ktx.room.info.wizard'].create({
            'room_id': self.id,
            'line_ids': self._prepare_room_info_wizard_lines(),
        })
        return {
            'type': 'ir.actions.act_window',
            'name': _('Thong tin phong %s') % (self.name,),
            'res_model': 'ktx.room.info.wizard',
            'res_id': wizard.id,
            'view_mode': 'form',
            'views': [(self.env.ref('vlx_ktx.view_ktx_room_info_wizard_form').id, 'form')],
            'target': 'new',
            'context': {
                **self.env.context,
                'create': False,
                'edit': False,
                'delete': False,
            },
        }

    def action_open_swap_wizard(self):
        """Mở wizard Swap phòng với danh sách ứng viên đang ở phòng này đã được pre-fill"""
        self.ensure_one()
        is_manager = (
            self.env.user.has_group('vlx_ktx.group_vlx_hr_ktx_manager')
            or self.env.user.has_group('base.group_system')
            or self.env.is_admin()
        )
        if not is_manager:
            raise UserError(_("Chỉ Quản lý KTX mới có quyền hoán đổi phòng."))

        # Lấy danh sách ứng viên đang ở phòng này
        applicants = self.applicant_ids.with_context(active_test=False)
        if not applicants:
            raise UserError(_(
                "Phòng '%s' hiện không có ứng viên nào để hoán đổi."
            ) % self.name)

        # Tạo wizard với ứng viên đã pre-fill
        wizard = self.env['swap.room.wizard'].create({
            'swap_mode': 'to_room',
            'line_ids': [(0, 0, {'applicant_id': app.id}) for app in applicants],
        })

        return {
            'type': 'ir.actions.act_window',
            'name': _('Swap phòng — %s') % self.name,
            'res_model': 'swap.room.wizard',
            'res_id': wizard.id,
            'view_mode': 'form',
            'views': [(self.env.ref('vlx_ktx.view_swap_room_wizard_form').id, 'form')],
            'target': 'new',
            'context': {
                'active_ids': applicants.ids,
                'source_room_id': self.id,
                'source_room_name': self.name,
            },
        }


    @api.model
    def search_panel_select_range(self, field_name, **kwargs):
        """Khi Khu vực được chọn, lọc KTX tương ứng. Phù hợp cho select='one'."""
        if field_name == 'x_ktx_site_id':
            category_domain = kwargs.get('category_domain', [])
            loc_id = False
            for d in category_domain:
                if isinstance(d, (list, tuple)) and d[0] == 'x_ktx_location':
                    loc_id = d[2]
                    break
            
            # Nếu có chọn Khu vực, thêm domain để Odoo tính count đúng
            if loc_id:
                from odoo.osv import expression
                domain = kwargs.get('domain', [])
                domain = expression.AND([domain, [('x_ktx_location', '=', loc_id)]])
                kwargs['domain'] = domain
        
        res = super().search_panel_select_range(field_name, **kwargs)

        # Lọc thủ công danh sách values để CHỈ hiện KTX thuộc khu vực đã chọn
        if field_name == 'x_ktx_site_id':
            loc_id = False
            category_domain = kwargs.get('category_domain', [])
            for d in category_domain:
                if isinstance(d, (list, tuple)) and d[0] == 'x_ktx_location':
                    loc_id = d[2]
                    break
            
            if loc_id:
                # Lấy danh sách ID các KTX thuộc khu vực này
                site_ids = self.env['ktx.site'].search([('x_ktx_location', '=', loc_id)]).ids
                # Chỉ giữ lại các KTX trong danh sách site_ids
                res['values'] = [v for v in res['values'] if v['id'] in site_ids]
                
        return res

class KTXHistory(models.Model):
    _name = 'ktx.history'
    _description = 'Lịch sử vào ra KTX'
    _order = 'create_date desc'

    request_date = fields.Datetime(string='Ngày yêu cầu', default=fields.Datetime.now)

    user_action_name = fields.Char(string='Người thực hiện', readonly=True)

    applicant_id = fields.Many2one('hr.applicant', string='Ứng viên', ondelete='cascade')
    room_id = fields.Many2one('hr.applicant.category', string='Phòng')
    
    x_proposed_location = fields.Selection(related='room_id.x_ktx_location', string='Khu Vực đề xuất')
    x_proposed_sub_zone = fields.Selection(related='room_id.x_sub_zone_gender', string='Khu đề xuất')
    
    check_in_date = fields.Datetime(string='Thời gian vào', readonly=True)
    check_out_date = fields.Datetime(string='Thời gian ra')
    notes = fields.Text(string='Ghi chú')
    state = fields.Selection([
        ('draft', 'Chờ duyệt'),
        ('approved', 'Đã duyệt'),
        ('refused', 'Từ chối'),
        ('checked_out', 'Đã rời phòng')
    ], string='Trạng thái', default='draft')

    @api.model
    def _prepare_create_vals(self, vals):
        # CHĂN ĐỨNG BACKDOOR TỪ N8N HOẶC EXTERNAL API:
        # Mọi Lịch sử KTX tạo mới BẮT BUỘC phải là Draft (Chờ duyệt). 
        # Không một API nào (kể cả N8N) được quyền tạo mới lịch sử rồi duyệt thẳng.
        # Nếu muốn duyệt, phải thông qua action_approve.
        if vals.get('state') == 'approved':
            vals['state'] = 'draft'

        room = self.env['hr.applicant.category'].browse(vals.get('room_id'))
        applicant = self.env['hr.applicant'].browse(vals.get('applicant_id'))

        if room and applicant:
            # Sử dụng logic kiểm tra tập trung từ model Phòng
            check_result = room.check_gender_compatibility(applicant)
            if check_result is not True:
                raise ValidationError(_("Lỗi sếp phòng: %s") % check_result)

            # 2. Kiểm tra khu vực
            if room.x_ktx_location and applicant.x_ktx_location:
                if room.x_ktx_location != applicant.x_ktx_location:
                    raise ValidationError(_("Lỗi khu vực: Phòng thuộc %s, ứng viên ở %s.") % (room.x_ktx_location, applicant.x_ktx_location))

            # 3. Kiểm tra chỗ trống (Dùng field vacancy đã compute ở trên)
            if room.vacancy <= 0:
                raise ValidationError(_("Phòng %s đã đầy!") % room.name)
            
        if vals.get('state') == 'draft':
            vals['check_in_date'] = False
        elif vals.get('state') == 'approved' and not vals.get('check_in_date'):
            # Đảm bảo nếu Quản lý tạo mà quên truyền ngày thì lấy ngày hiện tại
            vals['check_in_date'] = fields.Datetime.now()
            
        return vals

    @api.model_create_multi
    def create(self, vals_list):
        prepared_vals_list = [self._prepare_create_vals(dict(vals)) for vals in vals_list]
        return super(KTXHistory, self).create(prepared_vals_list)

    def action_approve(self):
        if not (self.env.user.has_group('vlx_ktx.group_vlx_hr_ktx_manager') or self.env.user.has_group('base.group_system') or self.env.is_admin()):
            raise UserError("Chỉ Quản lý KTX mới có quyền duyệt!")
            
        for record in self:
            if record.state != 'draft':
                continue
            if record.room_id.vacancy <= 0:
                raise ValidationError(_("Phòng %s hiện tại đã đầy!") % record.room_id.name)

            record.write({
                'state': 'approved',
                'check_in_date': fields.Datetime.now(),
                'user_action_name': self.env.user.name,
            })
            
            # CẬP NHẬT Ở ĐÂY: Gán cả Phòng (Tags) và Khu vực vào hồ sơ ứng viên
            if record.applicant_id:
                record.applicant_id.sudo().with_context(ktx_approved=True).write({
                    'categ_ids': [(4, record.room_id.id)],
                    'x_ktx_location': record.room_id.x_ktx_location # Cập nhật khu vực đồng bộ
                })

    def action_refuse(self):
        if not (self.env.user.has_group('vlx_ktx.group_vlx_hr_ktx_manager') or self.env.user.has_group('base.group_system') or self.env.is_admin()):
            raise UserError("Chỉ Quản lý KTX mới có quyền từ chối!")
        for record in self:
            record.write({
                'state': 'refused',
                'user_action_name': self.env.user.name,
            })
            # XÓA TAG PHÒNG KHỎI HỒ SƠ ỨNG VIÊN KHI TỪ CHỐI
            if record.applicant_id:
                record.applicant_id.sudo().write({'categ_ids': [(3, record.room_id.id)]})


class KtxBusRoute(models.Model):
    _name = 'ktx.bus.route'
    _description = 'Quản lý Tuyến xe đưa đón'
    
    name = fields.Char(string='Mã tuyến xe', required=True)
    location = fields.Char(string='Vị trí đón', required=True)
    active = fields.Boolean(default=True, string="Đang hoạt động")

class HrApplicant(models.Model):

    _inherit = 'hr.applicant'

    @api.model
    def get_views(self, views, options=None):
        res = super(HrApplicant, self).get_views(views, options)
        if (self.env.user.has_group('vlx_ktx.group_vlx_hr_ktx_manager') or self.env.user.has_group('vlx_ktx.group_vlx_accounting')) and not self.env.is_admin():
            from lxml import etree
            for view_name, view_data in res.get('views', {}).items():
                if view_name in ['list', 'form', 'tree', 'kanban']:
                    arch_text = view_data.get('arch')
                    if arch_text:
                        doc = etree.fromstring(arch_text.encode('utf-8'))
                        doc.set('edit', '0')
                        doc.set('create', '0')
                        doc.set('delete', '0')
                        if view_name == 'kanban':
                            doc.set('records_draggable', 'false')
                        if view_name == 'form':
                            for node in doc.xpath('//field[@name="x_working_company_id"]'):
                                import ast
                                opts = ast.literal_eval(node.get('options', '{}'))
                                opts['no_open'] = True
                                node.set('options', str(opts))
                        view_data['arch'] = etree.tostring(doc, encoding='unicode')
        return res

    @api.model
    def fields_view_get(self, view_id=None, view_type='form', toolbar=False, submenu=False):
        res = super(HrApplicant, self).fields_view_get(view_id=view_id, view_type=view_type, toolbar=toolbar, submenu=submenu)
        if (self.env.user.has_group('vlx_ktx.group_vlx_hr_ktx_manager') or self.env.user.has_group('vlx_ktx.group_vlx_accounting')) and not self.env.is_admin():
            from lxml import etree
            if view_type in ['list', 'form', 'tree', 'kanban']:
                doc = etree.fromstring(res['arch'].encode('utf-8'))
                doc.set('edit', '0')
                doc.set('create', '0')
                doc.set('delete', '0')
                if view_type == 'kanban':
                    doc.set('records_draggable', 'false')
                if view_type == 'form':
                    for node in doc.xpath('//field[@name="x_working_company_id"]'):
                        import ast
                        opts = ast.literal_eval(node.get('options', '{}'))
                        opts['no_open'] = True
                        node.set('options', str(opts))
                res['arch'] = etree.tostring(doc, encoding='unicode')
        return res

    # Thêm store=True để List view hiển thị chính xác và có thể lọc/tìm kiếm
    x_display_ktx_status = fields.Char(
        string="Trạng thái KTX", 
        compute="_compute_ktx_status", 
        store=True
    )

    # Trường compute để hiển thị trạng thái "Chờ xác nhận" ngoài Kanban
    # x_display_ktx_status = fields.Char(string="Trạng thái KTX", compute="_compute_ktx_status")

    @api.depends('x_ktx_history_ids.state', 'x_ktx_history_ids.room_id')
    def _compute_ktx_status(self):
        for app in self:
            # 1. Tìm bản ghi đang chờ duyệt
            draft = app.x_ktx_history_ids.filtered(lambda h: h.state == 'draft')
            
            # 2. Tìm bản ghi đã duyệt (approved) và chưa rời phòng
            # Lưu ý: Sửa 'confirmed' thành 'approved' cho đúng với hàm action_approve của bạn
            approved = app.x_ktx_history_ids.filtered(lambda h: h.state == 'approved' and not h.check_out_date)
            
            if draft:
                app.x_display_ktx_status = "Đang chờ xác nhận..."
            elif approved:
                # Lấy bản ghi mới nhất đã duyệt
                latest_room = approved[0].room_id.name
                app.x_display_ktx_status = f"Đã duyệt: {latest_room}"
            else:
                app.x_display_ktx_status = False

    x_is_interviewed = fields.Boolean(string="Đã phỏng vấn", default=False)

    x_vision = fields.Selection([
        ('10', '10/10'),
        ('9', '9/10'),
        ('8', 'Dưới 8/10 (Cận/Viễn)')
    ], string="Thị lực")
    
    x_has_tattoo = fields.Selection([
        ('none', 'Không có hình xăm'),
        ('small', 'Có (Kín/Nhỏ)'),
        ('visible', 'Có (Lộ/Lớn)')
    ], string="Hình xăm")

    x_physical_result = fields.Selection([
        ('pass', 'Đạt tiêu chuẩn'),
        ('fail', 'Không đạt')
    ], string="Kết quả Sàng lọc", default='pass')

    x_backup_zone_id = fields.Many2one('hr.applicant.category', string="Backup Zone")
    x_backup_categ_ids = fields.Many2many('hr.applicant.category', 'hr_applicant_ktx_backup_rel', string="Backup Rooms")

    # --- Thông tin Test Skill ---
    x_skill_notes = fields.Text(string="Ghi chú kỹ năng")
    x_iq_score = fields.Integer("Điểm IQ")
    x_skill_grade = fields.Selection([
        ('a', 'Loại A (Xuất sắc)'),
        ('b', 'Loại B (Khá)'),
        ('c', 'Loại C (Trung bình)')
    ], string="Phân loại Kỹ năng")

    #  --- phỏng vấn ---
    x_interview_attitude = fields.Selection([
        ('1', 'Kém'),
        ('2', 'Trung bình'),
        ('3', 'Tốt'),
        ('4', 'Rất tốt'),
        ('5', 'Xuất sắc')
    ], string="Thái độ", default='3')

    x_interview_experience = fields.Selection([
        ('none', 'Chưa có kinh nghiệm'),
        ('basic', 'Có kinh nghiệm cơ bản'),
        ('expert', 'Dày dạn kinh nghiệm')
    ], string="Kinh nghiệm")

    x_interview_commitment = fields.Selection([
        ('short', 'Ngắn hạn (Dưới 6 tháng)'),
        ('long', 'Cam kết lâu dài (Trên 1 năm)'),
        ('seasonal', 'Thời vụ/Theo dự án')
    ], string="Mức độ cam kết")

    x_interview_notes = fields.Text(string="Nhận xét chi tiết")

    # --- Ký cam kết & Bàn giao ---
    x_signature = fields.Binary(string="Chữ ký điện tử")
    x_commitment_image = fields.Binary(string="Ảnh chụp cam kết nội quy", attachment=True)
    x_is_handed_over = fields.Boolean(string="Đã bàn giao đi làm chính thức (Active)")

    x_is_passed = fields.Boolean(string="Đậu")
    x_is_failed = fields.Boolean(string="Không Đậu")

    @api.onchange('x_is_passed')
    def _onchange_x_is_passed(self):
        if self.x_is_passed:
            self.x_is_failed = False
        else:
            # Nếu bỏ chọn Đậu, xóa thông tin cam kết và bàn giao
            self.x_signature = False
            self.x_commitment_image = False
            self.x_is_handed_over = False

    @api.onchange('x_is_failed')
    def _onchange_x_is_failed(self):
        if self.x_is_failed:
            self.x_is_passed = False
            # Nếu chọn Không đậu, xóa thông tin cam kết và bàn giao
            self.x_signature = False
            self.x_commitment_image = False
            self.x_is_handed_over = False

    @api.onchange('x_is_interviewed')
    def _onchange_x_is_interviewed(self):
        if not self.x_is_interviewed:
            self.x_is_passed = False
            self.x_is_failed = False
            self.x_signature = False
            self.x_commitment_image = False
            self.x_is_handed_over = False

    x_working_company_id = fields.Many2one('ktx.company', string='Công ty làm việc')
    
    x_allowed_location_ids = fields.Many2many(
        'ktx.site', 
        compute='_compute_x_allowed_location_ids',
        string="KTX hợp lệ"
    )

    x_selected_location_code = fields.Selection(
        related='x_selected_location_id.x_ktx_location', 
        store=False, 
        string="Mã khu vực chọn"
    )

    x_selected_location_id = fields.Many2one(
        'ktx.site', 
        string="KTX"
    )

    @api.depends('x_working_company_id')
    def _compute_x_allowed_location_ids(self):
        for rec in self:
            if rec.x_working_company_id and rec.x_working_company_id.location_id:
                loc = rec.x_working_company_id.location_id
                rec.x_allowed_location_ids = self.env['ktx.site'].search([('x_ktx_location', '=', loc)])
            else:
                rec.x_allowed_location_ids = self.env['ktx.site'].search([])

    x_ktx_site_id = fields.Many2one(
        'ktx.site', 
        string="KTX",
        compute='_compute_x_ktx_site_id',
        store=True
    )

    @api.depends('categ_ids', 'categ_ids.x_ktx_site_id')
    def _compute_x_ktx_site_id(self):
        for rec in self:
            ktx_tags = rec.categ_ids.filtered(lambda t: t.x_ktx_site_id)
            if ktx_tags:
                rec.x_ktx_site_id = ktx_tags[0].x_ktx_site_id.id
            else:
                rec.x_ktx_site_id = False
                
    def action_confirm_residency(self):
        """Nút bấm trên Form ứng viên: Xác nhận yêu cầu hoặc mở Wizard"""
        self.ensure_one()
        if self.env.user.has_group('vlx_ktx.group_vlx_accounting') and not self.env.is_admin():
            raise UserError("Kế toán không có quyền can thiệp vào quy trình xếp phòng.")
            
        is_manager = self.env.user.has_group('vlx_ktx.group_vlx_hr_ktx_manager') or self.env.user.has_group('base.group_system') or self.env.is_admin()
        
        if not self.x_proposed_zone_id:
            raise UserError("Vui lòng chọn Phòng đề xuất trước khi Xác nhận xếp phòng.")

        has_room = any(tag.x_ktx_location for tag in self.categ_ids)
        if has_room:
            raise UserError(f"Ứng viên '{self.partner_name or self.name}' đã được xếp vào phòng rồi, không thể xếp phòng nữa!")

        # Kiểm tra yêu cầu chờ duyệt hiện tại
        existing_request = self.env['ktx.history'].search([
            ('applicant_id', '=', self.id),
            ('state', '=', 'draft')
        ], limit=1)
        
        if existing_request:
            if not is_manager:
                raise UserError(f"Ứng viên '{self.partner_name or self.name}' đang ở chế độ chờ duyệt vào phòng, không được gửi trùng lặp.")
            else:
                existing_request.action_refuse()

        # Tạo lịch sử trực tiếp (Thay vì mở Wizard)
        history = self.env['ktx.history'].create({
            'applicant_id': self.id,
            'room_id': self.x_proposed_zone_id.id,
            'state': 'draft',
            'user_action_name': self.env.user.name,
            'notes': f'Yêu cầu xếp phòng từ {"Quản lý" if is_manager else "Sale"} (Từ thẻ Cư trú): {self.env.user.name}'
        })
        
        if is_manager:
            history.action_approve()
            
        msg = f"Đã xếp phòng {self.x_proposed_zone_id.name} thành công." if is_manager else "Đã gửi Yêu cầu xếp phòng, vui lòng đợi Quản lý KTX duyệt."

        return {
            'type': 'ir.actions.client',
            'tag': 'display_notification',
            'params': {
                'title': 'Thành công',
                'message': msg,
                'type': 'success',
                'sticky': False,
                'next': {'type': 'ir.actions.client', 'tag': 'reload'}
            }
        }

    x_hometown = fields.Char(string='Quê Quán')
    x_birthday = fields.Date(string='Ngày Sinh')
    x_gender = fields.Selection([('male', 'Nam'), ('female', 'Nữ')], string='Giới tính')
    x_ktx_location = fields.Selection(selection=_get_ktx_location_selection, string='Khu vực KTX')
    x_identification_id = fields.Char(string='Số CCCD', copy=False)
    x_stay_ktx = fields.Selection([
        ('yes', 'Có'),
        ('no', 'Không')
    ], string='Có ở KTX', default='no')

    x_housing_allowance = fields.Boolean(string="Phụ cấp nhà ở", default=False)
    x_wants_bus = fields.Selection([
        ('yes', 'Có'),
        ('no', 'Không')
    ], string='Cần xe đưa đón?')
    x_bus_route_id = fields.Many2one('ktx.bus.route', string="Mã Tuyến xe",ondelete='set null')
    
    # Zone đề xuất: Lọc theo Giới tính và Công ty
    x_proposed_zone_id = fields.Many2one(
        'hr.applicant.category', 
        string="Đề xuất phòng",
        domain="["
               "('vacancy', '>', 0), "
               "('x_ktx_site_id', '=', x_selected_location_id), "
               "('x_studio_loai_phong', 'in', [x_gender, False])"
               "]"
    )

    x_allowed_room_ids = fields.Many2many(
        'hr.applicant.category',
        compute='_compute_x_allowed_room_ids',
        store=False
    )

    @api.depends('x_selected_location_id', 'x_gender', 'x_is_passed', 'x_is_failed')
    def _compute_x_allowed_room_ids(self):
        for rec in self:
            domain = [('vacancy', '>', 0)]
            if rec.x_selected_location_id:
                domain += [('x_ktx_site_id', '=', rec.x_selected_location_id.id)]
            if rec.x_gender:
                domain += [('x_studio_loai_phong', 'in', [rec.x_gender, False])]
                
            if rec.x_is_passed:
                domain += [('x_sub_zone_gender', 'in', ['male', 'female', 'other'])]
            elif not rec.x_is_failed:
                domain += [('x_sub_zone_gender', '=', 'waiting')]
            else:
                domain = [('id', '=', False)]
                
            rec.x_allowed_room_ids = self.env['hr.applicant.category'].search(domain)
    
    @api.onchange('x_stay_ktx')
    def _onchange_residency_logic(self):
        for record in self:
            if record.x_stay_ktx == 'no':
                # 1. XÓA dữ liệu khi chọn "Không"
                record.x_proposed_zone_id = False
                record.x_ktx_location = False
                safe_ids = [t.id for t in record.categ_ids if not t.x_ktx_location] if record.categ_ids else []
                record.categ_ids = [(6, 0, safe_ids)]
                record.x_housing_allowance = True
                
            elif record.x_stay_ktx == 'yes':
                # 2. Khi chọn lại "Có", chỉ tắt phụ cấp, KHÔNG khôi phục gì cả
                record.x_housing_allowance = False
                
                # Đảm bảo các trường KTX luôn trống để chọn lại từ đầu
                record.x_proposed_zone_id = False
                record.x_ktx_location = False
                safe_ids = [t.id for t in record.categ_ids if not t.x_ktx_location] if record.categ_ids else []
                record.categ_ids = [(6, 0, safe_ids)]

    def _onchange_x_stay_ktx_for_bus(self):
        if self.x_stay_ktx == 'yes':
            self.x_wants_bus = 'no'
            self.x_bus_route_id = False

    _sql_constraints = [
        ('identification_id_unique', 
         'unique(x_identification_id)', 
         'Lỗi: Số CCCD này đã tồn tại trong hệ thống! Vui lòng kiểm tra lại hồ sơ.')
    ]

    @api.onchange('x_wants_bus')
    def _onchange_x_wants_bus(self):
        if self.x_wants_bus == 'no':
            self.x_bus_route_id = False

    @api.constrains('x_identification_id')
    def _check_identification_id(self):
        for record in self:
            # Chỉ kiểm tra nếu người dùng có nhập (không trống)
            if record.x_identification_id:
                if not record.x_identification_id.isdigit() or len(record.x_identification_id) != 12:
                    raise UserError("Số CCCD phải bao gồm 12 chữ số!")
                
    
    @api.model_create_multi
    def create(self, vals_list):
        records = super(HrApplicant, self).create(vals_list)
        is_manager = self.env.user.has_group('vlx_ktx.group_vlx_hr_ktx_manager') or self.env.is_admin()
        for record in records:
            # Nếu lúc tạo có chọn Zone đề xuất, tự tạo lịch sử Chờ duyệt
            if record.x_proposed_zone_id:
                history = self.env['ktx.history'].create({
                    'applicant_id': record.id,
                    'room_id': record.x_proposed_zone_id.id,
                    'state': 'draft',
                    'notes': f'Yêu cầu xếp phòng từ {"Quản lý" if is_manager else "Sale"}: {self.env.user.name}'
                })
                if is_manager:
                    history.action_approve()
        return records
                



    x_ktx_history_ids = fields.One2many(
        'ktx.history',
        'applicant_id',
        string='Lịch sử vào ra KTX'
    )

    def write(self, vals):
        # Logic reset cascading khi lưu
        if 'x_is_interviewed' in vals and not vals['x_is_interviewed']:
            vals.update({
                'x_is_passed': False,
                'x_is_failed': False,
                'x_signature': False,
                'x_commitment_image': False,
                'x_is_handed_over': False,
            })
        
        # Nếu không đạt hoặc bỏ chọn Đạt, xóa thông tin cam kết và bàn giao
        if vals.get('x_is_failed') or ('x_is_passed' in vals and not vals['x_is_passed']):
            vals.update({
                'x_signature': False,
                'x_commitment_image': False,
                'x_is_handed_over': False,
            })

        is_manager = self.env.user.has_group('vlx_ktx.group_vlx_hr_ktx_manager') or self.env.is_admin()


        # CHẶN TUYỆT ĐỐI GÁN TAG PHÒNG TỪ N8N HAY LỖI GIAO DIỆN NẾU CHƯA DUYỆT
        if 'categ_ids' in vals and not self.env.context.get('ktx_approved'):
            is_removing = False
            new_commands = []
            
            for cmd in vals['categ_ids']:
                if cmd[0] in [3, 5]:
                    is_removing = True
                    new_commands.append(cmd)
                elif cmd[0] == 4:
                    tag_id = cmd[1]
                    room = self.env['hr.applicant.category'].browse(tag_id)
                    if room.x_ktx_location:
                        # Đây là phòng KTX. Tuyệt đối không cho tự gán thẳng!
                        continue
                    else:
                        new_commands.append(cmd)
                elif cmd[0] == 6:
                    tags = self.env['hr.applicant.category'].browse(cmd[2])
                    valid_ids = [t.id for t in tags if not t.x_ktx_location]
                    # Rất quan trọng: Nếu họ đang có phòng sẵn thì giữ lại
                    for rec in self:
                        old_ktx_tags = rec.categ_ids.filtered(lambda x: x.x_ktx_location).ids
                        valid_ids.extend(old_ktx_tags)
                    new_commands.append((6, 0, list(set(valid_ids))))
                else:
                    new_commands.append(cmd)
                    
            vals['categ_ids'] = new_commands
            
            # Chặn cả việc N8N hoặc Tool khác tự gán tên Khu Vực
            if 'x_ktx_location' in vals and vals['x_ktx_location'] and not is_removing:
                del vals['x_ktx_location']

        # 2. Xử lý CHECK-OUT: Khi gỡ Tag -> Trạng thái thành "Đã rời phòng" và XÓA KHU VỰC
        if 'categ_ids' in vals:
            # Kiểm tra xem có lệnh gỡ tag (3) hoặc gỡ tất cả (5) không
            is_removing_checkout = False
            for command in vals['categ_ids']:
                if command[0] in [3, 5]:
                    is_removing_checkout = True
                    break
            
            # CẬP NHẬT: Nếu đang thoát phòng, xóa luôn Khu vực và Zone đề xuất trong vals
            if is_removing_checkout:
                vals['x_ktx_location'] = False
                vals['x_proposed_zone_id'] = False

            for app in self:
                removed_ids = []
                for command in vals['categ_ids']:
                    if command[0] == 3: # Gỡ 1 tag cụ thể
                        removed_ids.append(command[1])
                    elif command[0] == 5: # Gỡ toàn bộ tag
                        removed_ids.extend(app.categ_ids.ids)

                if removed_ids:
                    histories = self.env['ktx.history'].search([
                        ('applicant_id', '=', app.id),
                        ('room_id', 'in', removed_ids),
                        ('state', '=', 'approved'),
                        ('check_out_date', '=', False)
                    ])
                    if histories:
                        for h in histories:
                            h.write({
                                'check_out_date': fields.Datetime.now(),
                                'state': 'checked_out',
                                'notes': (h.notes or '') + f'\nĐã rời phòng lúc: {fields.Datetime.now()}'
                            })

        # --- GỌI SUPER! ---
        res = super(HrApplicant, self).write(vals)

        # Sau khi thay đổi Tag (Phòng), cập nhật lại sức chứa cho các phòng liên quan
        if 'categ_ids' in vals:
            # Tìm tất cả các phòng có liên quan (cả phòng cũ trước khi write và phòng mới sau khi write)
            # Lưu ý: Do Many2many nên ta cần lấy tất cả IDs liên quan
            room_obj = self.env['hr.applicant.category']
            involved_room_ids = set()
            
            # 1. Thu thập IDs từ vals
            for cmd in vals['categ_ids']:
                if cmd[0] == 3: involved_room_ids.add(cmd[1])
                elif cmd[0] == 4: involved_room_ids.add(cmd[1])
                elif cmd[0] == 6: involved_room_ids.update(cmd[2])
            
            # 2. Thu thập IDs từ bản thân record (phòng hiện tại)
            for app in self:
                involved_room_ids.update(app.categ_ids.filtered(lambda r: r.x_ktx_location).ids)
            
            affected_rooms = room_obj.browse(list(involved_room_ids)).filtered(lambda r: r.exists() and r.x_ktx_location)
            if affected_rooms:
                affected_rooms._sync_hierarchy_stats()

        return res

class KtxLocation(models.Model):
    _name = 'ktx.location'
    _description = 'Danh mục Khu vực KTX'
    
    name = fields.Char(string='Tên khu vực', required=True)
    code = fields.Char(string='Mã hệ thống', required=True, help="Phải khớp với key trong Selection (VD: noi_hoang)")
    
    total_capacity = fields.Integer(string='Tổng sức chứa', compute='_compute_totals', store=True, group_operator='sum')
    total_vacancy = fields.Integer(string='Tổng còn trống', compute='_compute_totals', store=True, group_operator='sum')
    
    site_ids = fields.One2many('ktx.site', 'x_location_id', string='Các tòa KTX')

    @api.depends('site_ids', 'site_ids.total_capacity', 'site_ids.total_vacancy')
    def _compute_totals(self):
        """Tính tổng cho Khu vực bao gồm cả các phòng không có Site (Tòa nhà)"""
        Room = self.env['hr.applicant.category']
        for record in self:
            # 1. Tổng từ các Tòa nhà (vốn đã được Sites tính toán)
            site_capacity = sum(record.site_ids.mapped('total_capacity'))
            site_vacancy = sum(record.site_ids.mapped('total_vacancy'))
            
            # 2. Tìm các phòng VÃNG LAI (không có Site nhưng thuộc Khu vực này)
            standalone_rooms = Room.search([
                ('x_ktx_location', '=', record.code),
                ('x_ktx_site_id', '=', False)
            ])
            
            standalone_capacity = sum(standalone_rooms.mapped('max_capacity'))
            standalone_vacancy = sum(standalone_rooms.mapped('vacancy'))
            
            # 3. Tổng cộng cuối cùng
            record.total_capacity = site_capacity + standalone_capacity
            record.total_vacancy = site_vacancy + standalone_vacancy

    def action_sync_all_stats(self):
        """Nút bấm thủ công để đồng bộ lại toàn bộ số liệu của Khu vực này"""
        self.ensure_one()
        # Đánh dấu thay đổi để Odoo tính toán lại từ Site
        sites = self.site_ids
        if sites:
            sites.modified(['room_ids'])
            for site in sites:
                site._compute_room_stats()
        
        self.modified(['site_ids'])
        self._compute_totals()
        self.env.flush_all()
        return True

class KtxCompany(models.Model):
    _name = 'ktx.company'
    _description = 'Công ty đối tác'
    
    name = fields.Char(string='Tên công ty', required=True)

    location_id = fields.Selection(selection=_get_ktx_location_selection, string='Khu vực chính')

class IrUiMenu(models.Model):
    _inherit = 'ir.ui.menu'

    @api.model
    @api.returns('self')
    def _visible_menu_ids(self, debug=False):
        menus = super(IrUiMenu, self)._visible_menu_ids(debug=debug)
        menus_to_remove = set()
        
        if self.env.user.has_group('vlx_ktx.group_vlx_hr_ktx_manager') and not self.env.is_admin():
            hidden_menu = self.env.ref('chinh_sach_don_hang.menu_chinh_sach_don_hang_root', raise_if_not_found=False)
            if hidden_menu and hidden_menu.id in menus:
                menus_to_remove.add(hidden_menu.id)
                
        if self.env.user.has_group('vlx_ktx.group_vlx_accounting') and not self.env.is_admin():
            hidden_menu = self.env.ref('vlx_ktx_equipment.menu_vlx_equipment_root', raise_if_not_found=False)
            if hidden_menu and hidden_menu.id in menus:
                menus_to_remove.add(hidden_menu.id)
                
        if self.env.user.has_group('vlx_ktx.group_vlx_sale_staff') and not self.env.is_admin():
            hidden_menu = self.env.ref('vlx_ktx.menu_vlx_ktx_root', raise_if_not_found=False)
            if hidden_menu and hidden_menu.id in menus:
                menus_to_remove.add(hidden_menu.id)

        if menus_to_remove:
            menus = set(menus)
            menus.difference_update(menus_to_remove)
            
        return menus