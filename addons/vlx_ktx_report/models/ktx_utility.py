from odoo import models, fields, api, _
from odoo.exceptions import UserError
from datetime import datetime
import calendar
from dateutil.relativedelta import relativedelta
import base64
import io

try:
    import xlwt
except ImportError:
    xlwt = None

class KTXRoomInherit(models.Model):
    _inherit = 'hr.applicant.category'

    utility_reading_count = fields.Integer(string='Số kỳ điện nước', compute='_compute_utility_reading_count')

    def _compute_utility_reading_count(self):
        for room in self:
            room.utility_reading_count = self.env['ktx.utility.reading.room'].search_count([('room_id', '=', room.id)])

    def action_view_utility_readings(self):
        return {
            'name': _('Lịch sử Điện nước - Phòng %s') % self.name,
            'type': 'ir.actions.act_window',
            'res_model': 'ktx.utility.reading.room',
            'view_mode': 'list,form',
            'domain': [('room_id', '=', self.id)],
            'context': {'default_room_id': self.id},
            'target': 'current',
        }

class KTXUtilityReading(models.Model):
    _name = 'ktx.utility.reading'
    _description = 'Kỳ quyết toán Điện nước KTX'
    _order = 'reading_date desc, id desc'

    name = fields.Char(string='Tên kỳ quyết toán', compute='_compute_name', store=True)
    reading_date = fields.Date(string='Ngày ghi chỉ số', default=fields.Date.context_today, required=True)
    
    currency_id = fields.Many2one('res.currency', string='Currency', default=lambda self: self.env.company.currency_id)
    
    electric_unit_price = fields.Float(string='Đơn giá điện', default=2500, digits=(16, 0))
    water_unit_price = fields.Float(string='Đơn giá nước', default=15000, digits=(16, 0))
    
    state = fields.Selection([
        ('draft', 'Nháp'),
        ('done', 'Đã lưu')
    ], string='Trạng thái', default='draft', required=True, copy=False)
    
    room_ids = fields.Many2many('hr.applicant.category', string='Chọn phòng (Để tính tự động)')
    room_line_ids = fields.One2many('ktx.utility.reading.room', 'reading_id', string='Danh sách phòng quyết toán')
    occupant_detailed_ids = fields.Many2many('ktx.utility.reading.line', compute='_compute_occupant_detailed_ids', string='Chi tiết người ở (Toàn bộ)')

    @api.depends('room_line_ids.occupant_line_ids')
    def _compute_occupant_detailed_ids(self):
        for record in self:
            record.occupant_detailed_ids = record.room_line_ids.mapped('occupant_line_ids')
    total_cost = fields.Float(string='Tổng cộng', compute='_compute_total_cost', store=True, digits=(16, 0))

    def _check_utility_write_access(self):
        if self.env.user.has_group('base.group_system') or self.env.user.has_group('base.group_erp_manager'):
            return True
        if self.env.user.has_group('vlx_ktx.group_vlx_hr_ktx_area_manager'):
            if not self.env.user.x_ktx_site_ids:
                raise UserError('Chỉ có Quản lý Tòa nhà (Cấp 3) hoặc Admin mới được phép Ghi/Sửa/Xóa Quyết toán điện nước!')
        return True

    @api.model_create_multi
    def create(self, vals_list):
        self._check_utility_write_access()
        return super(KTXUtilityReading, self).create(vals_list)

    def write(self, vals):
        if 'state' in vals and len(vals) == 1:
            # Allow state change if there's specific workflow (though blocked by general write anyway, but safe to check)
            pass
        self._check_utility_write_access()
        return super(KTXUtilityReading, self).write(vals)

    def unlink(self):
        self._check_utility_write_access()
        return super(KTXUtilityReading, self).unlink()

    @api.depends('reading_date', 'create_date')
    def _compute_name(self):
        for record in self:
            if record.reading_date:
                if record.id and record.create_date:
                    local_dt = fields.Datetime.context_timestamp(record, record.create_date)
                else:
                    local_dt = fields.Datetime.context_timestamp(record, fields.Datetime.now())
                record.name = _('Quyết toán Điện nước - %s') % local_dt.strftime('%d/%m/%Y %H:%M:%S')
            else:
                record.name = _('Quyết toán Điện nước')

    @api.depends('room_line_ids.total_cost')
    def _compute_total_cost(self):
        for record in self:
            record.total_cost = sum(record.room_line_ids.mapped('total_cost'))

    @api.model
    def get_views(self, views, options=None):
        res = super(KTXUtilityReading, self).get_views(views, options=options)
        
        # Check if user is Level 1 or 2 manager (Not admin and no site ids)
        is_level_1_or_2 = False
        if not self.env.user.has_group('base.group_system') and not self.env.user.has_group('base.group_erp_manager'):
            if self.env.user.has_group('vlx_ktx.group_vlx_hr_ktx_area_manager'):
                if not self.env.user.x_ktx_site_ids:
                    is_level_1_or_2 = True

        for view_type in ['list', 'form']:
            if view_type in res.get('views', {}):
                from lxml import etree
                doc = etree.fromstring(res['views'][view_type]['arch'].encode('utf-8'))
                
                # Disable export for non-accounting/non-admin in list view
                if view_type == 'list' and not self.env.user.has_group('vlx_ktx.group_vlx_accounting') and not self.env.user.has_group('base.group_system'):
                    doc.set('export_xlsx', '0')
                
                # Disable create/edit for Level 1 and 2
                if is_level_1_or_2:
                    doc.set('create', '0')
                    doc.set('edit', '0')
                    doc.set('delete', '0')
                
                res['views'][view_type]['arch'] = etree.tostring(doc, encoding='unicode')
                
        return res

    def action_confirm(self):
        for record in self:
            record.write({'state': 'done'})

    def action_export_excel(self):
        self.ensure_one()
        
        # Check if xlwt is available
        if not xlwt:
            raise UserError("Thư viện xlwt không được cài đặt trên máy chủ. Vui lòng báo kỹ thuật hoặc quản trị viên hệ thống để cài 'pip install xlwt'!")
            
        workbook = xlwt.Workbook(encoding='utf-8')
        sheet = workbook.add_sheet('Bảng chia tiền quyết toán', cell_overwrite_ok=True)
        
        # Style definition
        style_header = xlwt.easyxf('font: bold 1, color black; align: horiz center, vert center; borders: top_color black, bottom_color black, right_color black, left_color black, left thin, right thin, top thin, bottom thin; pattern: pattern solid, fore_color gray25;')
        style_data = xlwt.easyxf('borders: left thin, right thin, top thin, bottom thin;')
        style_number = xlwt.easyxf('borders: left thin, right thin, top thin, bottom thin;', num_format_str='#,##0')
        style_bold = xlwt.easyxf('font: bold 1; borders: left thin, right thin, top thin, bottom thin;')
        style_bold_number = xlwt.easyxf('font: bold 1; borders: left thin, right thin, top thin, bottom thin;', num_format_str='#,##0')

        # Headers
        headers = ['STT', 'Khu vực', 'Phòng', 'Nhân viên', 'Số ngày ở', 'Tiền điện', 'Tiền nước', 'Nợ cũ', 'Tổng cộng']
        for col_idx, header in enumerate(headers):
            sheet.write(0, col_idx, header, style_header)
            
        sheet.col(0).width = 256 * 10
        sheet.col(1).width = 256 * 25
        sheet.col(2).width = 256 * 20
        sheet.col(3).width = 256 * 30
        sheet.col(4).width = 256 * 15
        sheet.col(5).width = 256 * 20
        sheet.col(6).width = 256 * 20
        sheet.col(7).width = 256 * 20
        sheet.col(8).width = 256 * 20

        # Mapping for location
        location_mapping = {
            'que_vo_3': 'Quế Võ 3 Bắc Ninh',
            'noi_hoang': 'Nội Hoàng Bắc Ninh',
            'yen_lu': 'Yên Lư Bắc Ninh'
        }

        row = 1
        total_electric = 0.0
        total_water = 0.0
        total_debt = 0.0
        total_all = 0.0
        
        # Sắp xếp các dòng theo phòng, để khi xuất Excel trông khoa học hơn
        sorted_lines = self.occupant_detailed_ids.sorted(key=lambda l: (l.room_id.display_name or '', l.applicant_id.partner_name or l.applicant_id.display_name or ''))
        
        for line in sorted_lines:
            room = line.room_line_id.room_id
            location_val = room.x_ktx_location if room and hasattr(room, 'x_ktx_location') else ''
            location_name = location_mapping.get(location_val, location_val or '')
            
            sheet.write(row, 0, row, style_data)
            sheet.write(row, 1, location_name, style_data)
            sheet.write(row, 2, room.display_name if room else '', style_data)
            sheet.write(row, 3, (line.applicant_id.partner_name or line.applicant_id.display_name) if line.applicant_id else '', style_data)
            sheet.write(row, 4, line.stay_days, style_number)
            sheet.write(row, 5, line.electric_cost, style_number)
            sheet.write(row, 6, line.water_cost, style_number)
            sheet.write(row, 7, line.previous_debt, style_number)
            sheet.write(row, 8, line.total_cost, style_number)
            
            total_electric += line.electric_cost
            total_water += line.water_cost
            total_debt += line.previous_debt
            total_all += line.total_cost
            
            row += 1
            
        # Draw bottom total
        sheet.write_merge(row, row, 0, 3, 'TỔNG CỘNG TẤT CẢ CÁC PHÒNG', style_bold)
        sheet.write(row, 4, '', style_data)
        sheet.write(row, 5, total_electric, style_bold_number)
        sheet.write(row, 6, total_water, style_bold_number)
        sheet.write(row, 7, total_debt, style_bold_number)
        sheet.write(row, 8, total_all, style_bold_number)
        
        # Save bytes
        fp = io.BytesIO()
        workbook.save(fp)
        fp.seek(0)
        file_data = fp.read()
        fp.close()

        # Create attachment
        safe_name = self.name.replace("/", "_") if self.name else "DienNuoc"
        attachment = self.env['ir.attachment'].create({
            'name': f'BangChiaTien_{safe_name}.xls',
            'type': 'binary',
            'datas': base64.b64encode(file_data),
            'res_model': self._name,
            'res_id': self.id,
            'mimetype': 'application/vnd.ms-excel'
        })

        return {
            'type': 'ir.actions.act_url',
            'url': f'/web/content/{attachment.id}?download=true',
            'target': 'self',
        }

    @api.model
    def _generate_lines_data(self, room_ids, reading_date):
        if not reading_date or not room_ids:
            return []
            
        today = fields.Date.from_string(reading_date) if isinstance(reading_date, str) else reading_date
            
        if today.day <= 5:
            reading_month = today - relativedelta(months=1)
        else:
            reading_month = today

        month_start_date = reading_month.replace(day=1)
        _, last_day = calendar.monthrange(reading_month.year, reading_month.month)
        month_end_date = reading_month.replace(day=last_day)

        # Broad search to cover timezone overlaps
        search_start_dt = fields.Datetime.to_datetime(month_start_date - relativedelta(days=2))
        search_end_dt = fields.Datetime.to_datetime(month_end_date + relativedelta(days=2))

        rooms = self.env['hr.applicant.category'].browse(room_ids)
        lines_data = []
        for room in rooms:
            last_reading = self.env['ktx.utility.reading.room'].search([
                ('room_id', '=', room.id),
                ('reading_id.state', '=', 'done')
            ], order='create_date desc, id desc', limit=1)
            
            total_days = 0
            # Only bill people who have been approved (moved in) or were in the room during the period (checked out)
            occupants = self.env['ktx.history'].search([
                ('room_id', '=', room.id),
                ('state', 'in', ['approved', 'checked_out']),
                '|', ('check_out_date', '=', False), ('check_out_date', '>=', search_start_dt)
            ])
            
            billing_start_date = month_start_date
            last_reading_lines = {}
            
            if last_reading and last_reading.reading_id.reading_date:
                last_reading_date = last_reading.reading_id.reading_date
                if last_reading_date >= month_start_date:
                    # Chặn ngày lại tại lần quyết toán gấn nhất
                    billing_start_date = last_reading_date + relativedelta(days=1)
                    # Ghi nhận Nợ Cũ từ phiếu quyết toán trước
                    for line in last_reading.occupant_line_ids:
                        if line.history_id:
                            last_reading_lines[line.history_id.id] = line.total_cost
                            
            billing_end_date = min(today, month_end_date)
            
            occupant_lines = []
            for occ in occupants:
                # Bỏ điều kiện kiểm tra categ_ids vì ktx_history đã là nguồn chính xác
                if occ.state == 'approved':
                    pass
                
                # Determine when they actually started occupying (Confirmed/Approved date or fallback to Request date)
                actual_in_dt = occ.check_in_date or occ.create_date
                if not actual_in_dt:
                    continue
                
                # Convert to local date for precise daily billing
                local_check_in = fields.Datetime.context_timestamp(self.env.user, actual_in_dt).date()
                if occ.check_out_date:
                    local_check_out = fields.Datetime.context_timestamp(self.env.user, occ.check_out_date).date()
                else:
                    local_check_out = billing_end_date
                
                # Normalize against billing period
                start_date = max(local_check_in, billing_start_date)
                end_date = min(local_check_out, billing_end_date)
                
                delta = (end_date - start_date).days + 1
                days = max(0, delta)
                
                # Cập nhật Nợ cũ nếu từng có trong tháng
                debt = last_reading_lines.get(occ.id, 0.0)
                
                occupant_id = occ.id
                # Người ở hiện tại (approved) luôn được hiển thị, người đã trả phòng chỉ hiện nếu có ngày ở hoặc có nợ
                if occupant_id:
                    if occ.state == 'checked_out' and days <= 0 and debt <= 0:
                        pass # Bỏ qua người cũ không có chi phí
                    else:
                        total_days += days
                        occupant_lines.append((0, 0, {
                            'history_id': occupant_id,
                            'stay_days': days,
                            'previous_debt': debt,
                        }))

            res_data = {
                'room_id': room.id,
                'electric_start': last_reading.electric_end if last_reading else 0.0,
                'water_start': last_reading.water_end if last_reading else 0.0,
                'total_room_days': total_days,
            }
            if occupant_lines:
                res_data['occupant_line_ids'] = occupant_lines
            
            lines_data.append(res_data)
        return lines_data

    @api.model
    def default_get(self, fields_list):
        res = super(KTXUtilityReading, self).default_get(fields_list)
        active_ids = self._context.get('active_ids', [])
        if active_ids and self._context.get('active_model') == 'hr.applicant.category':
            res['room_ids'] = [(6, 0, active_ids)]
            reading_date = res.get('reading_date') or fields.Date.context_today(self)
            
            lines_data = self._generate_lines_data(active_ids, reading_date)
            if lines_data:
                res['room_line_ids'] = [(0, 0, data) for data in lines_data]
                
        return res

    @api.onchange('room_ids', 'reading_date')
    def _onchange_room_ids(self):
        if not self.reading_date or not self.room_ids:
            return

        # Preserve manual readings
        manual_readings = {}
        for line in self.room_line_ids:
            if line.room_id:
                manual_readings[line.room_id.id] = {
                    'electric_end': line.electric_end,
                    'water_end': line.water_end,
                }

        # Force full recalculation
        room_ids = self.room_ids.ids
        lines_data = self._generate_lines_data(room_ids, self.reading_date)
        
        commands = [(5, 0, 0)]
        for data in lines_data:
            rid = data.get('room_id')
            if rid in manual_readings:
                data.update(manual_readings[rid])
            commands.append((0, 0, data))

        self.room_line_ids = commands


class KTXUtilityReadingRoom(models.Model):
    _name = 'ktx.utility.reading.room'
    _description = 'Chi tiết quyết toán Phòng'
    _order = 'id asc'

    def _check_utility_write_access(self):
        if self.env.user.has_group('base.group_system') or self.env.user.has_group('base.group_erp_manager'):
            return True
        if self.env.user.has_group('vlx_ktx.group_vlx_hr_ktx_area_manager'):
            if not self.env.user.x_ktx_site_ids:
                raise UserError('Chỉ có Quản lý Tòa nhà (Cấp 3) hoặc Admin mới được phép Ghi/Sửa/Xóa Quyết toán điện nước!')
        return True

    @api.model_create_multi
    def create(self, vals_list):
        self._check_utility_write_access()
        return super(KTXUtilityReadingRoom, self).create(vals_list)

    def write(self, vals):
        self._check_utility_write_access()
        return super(KTXUtilityReadingRoom, self).write(vals)

    def unlink(self):
        self._check_utility_write_access()
        return super(KTXUtilityReadingRoom, self).unlink()

    reading_id = fields.Many2one('ktx.utility.reading', string='Kỳ quyết toán', ondelete='cascade', required=True)
    room_id = fields.Many2one('hr.applicant.category', string='Phòng', required=True)
    x_ktx_location = fields.Selection(related='room_id.x_ktx_location', store=True, string='Khu vực')
    x_ktx_site_id = fields.Many2one(related='room_id.x_ktx_site_id', store=True, string='Tòa KTX')
    x_sub_zone_gender = fields.Selection(related='room_id.x_sub_zone_gender', store=True, string='Khu')
    x_studio_loai_phong = fields.Selection(related='room_id.x_studio_loai_phong', store=True, string='Giới tính Phòng')
    currency_id = fields.Many2one('res.currency', related='reading_id.currency_id')
    
    reading_date = fields.Date(related='reading_id.reading_date', store=True, string='Ngày ghi')
    electric_unit_price = fields.Float(related='reading_id.electric_unit_price', string='Đơn giá điện')
    water_unit_price = fields.Float(related='reading_id.water_unit_price', string='Đơn giá nước')
    state = fields.Selection(related='reading_id.state', string='Trạng thái')
    
    electric_start = fields.Float(string='Số điện đầu', digits=(16, 0))
    electric_end = fields.Float(string='Số điện cuối', digits=(16, 0))
    water_start = fields.Float(string='Số nước đầu', digits=(16, 0))
    water_end = fields.Float(string='Số nước cuối', digits=(16, 0))
    
    electric_cost = fields.Float(string='Tiền điện', compute='_compute_room_costs', store=True, digits=(16, 0))
    water_cost = fields.Float(string='Tiền nước', compute='_compute_room_costs', store=True, digits=(16, 0))
    total_room_days = fields.Float(string='Tổng ngày ở', digits=(16, 0))
    total_cost = fields.Float(string='Tổng cộng', compute='_compute_room_costs', store=True, digits=(16, 0))

    occupant_line_ids = fields.One2many('ktx.utility.reading.line', 'room_line_id', string='Chi tiết người ở')
    occupant_summary = fields.Char(string='Danh sách nhân viên', compute='_compute_occupant_summary')

    @api.depends('occupant_line_ids.applicant_id', 'occupant_line_ids.stay_days')
    def _compute_occupant_summary(self):
        for record in self:
            names = []
            for line in record.occupant_line_ids:
                if line.applicant_id:
                    name = line.applicant_id.partner_name or line.applicant_id.display_name
                    if name:
                        names.append(f"{name} ({line.stay_days} ngày)")
            record.occupant_summary = ', '.join(names) if names else 'Không có người'

    @api.depends('electric_start', 'electric_end', 'water_start', 'water_end', 'reading_id.electric_unit_price', 'reading_id.water_unit_price')
    def _compute_room_costs(self):
        for record in self:
            e_price = record.reading_id.electric_unit_price or 2500
            w_price = record.reading_id.water_unit_price or 15000
            e_usage = max(0, record.electric_end - record.electric_start)
            w_usage = max(0, record.water_end - record.water_start)
            record.electric_cost = e_usage * e_price
            record.water_cost = w_usage * w_price
            record.total_cost = record.electric_cost + record.water_cost

    @api.constrains('electric_start', 'electric_end', 'water_start', 'water_end')
    def _check_meters(self):
        for record in self:
            pass
            # if record.electric_end < record.electric_start or record.water_end < record.water_start:
            #    raise UserError(_("Số cuối không được nhỏ hơn số đầu! (Phòng %s)") % record.room_id.name)

    @api.model
    def export_data(self, fields_to_export):
        if not self.env.user.has_group('base.group_system') and not self.env.user.has_group('base.group_erp_manager'):
            if self.env.user.has_group('vlx_ktx.group_vlx_hr_ktx_area_manager'):
                raise UserError("Quản lý KTX không được phép xuất dữ liệu bằng tính năng Export mặc định. Vui lòng dùng nút Xuất Bảng Excel nếu có quyền!")
        return super(KTXUtilityReadingRoom, self).export_data(fields_to_export)

    @api.model
    def get_views(self, views, options=None):
        res = super(KTXUtilityReadingRoom, self).get_views(views, options=options)
        
        # Check if user is a KTX Manager but NOT Admin
        is_ktx_manager_not_admin = False
        if not self.env.user.has_group('base.group_system') and not self.env.user.has_group('base.group_erp_manager'):
            if self.env.user.has_group('vlx_ktx.group_vlx_hr_ktx_area_manager'):
                is_ktx_manager_not_admin = True

        for view_type in ['list', 'tree', 'form']:
            if view_type in res.get('views', {}):
                from lxml import etree
                doc = etree.fromstring(res['views'][view_type]['arch'].encode('utf-8'))
                
                # Disable standard export for KTX Managers
                if is_ktx_manager_not_admin:
                    doc.set('export_xlsx', '0')
                    doc.set('import', '0')
                
                res['views'][view_type]['arch'] = etree.tostring(doc, encoding='unicode')
                
        return res

    def action_export_excel_room(self):
        self.ensure_one()
        record = self.sudo()
        
        # Check if xlwt is available
        if not xlwt:
            raise UserError("Thư viện xlwt không được cài đặt trên máy chủ. Vui lòng báo kỹ thuật hoặc quản trị viên hệ thống để cài 'pip install xlwt'!")
            
        workbook = xlwt.Workbook(encoding='utf-8')
        sheet = workbook.add_sheet('Bảng chia tiền quyết toán', cell_overwrite_ok=True)
        
        # Style definition
        style_header = xlwt.easyxf('font: bold 1, color black; align: horiz center, vert center; borders: top_color black, bottom_color black, right_color black, left_color black, left thin, right thin, top thin, bottom thin; pattern: pattern solid, fore_color gray25;')
        style_data = xlwt.easyxf('borders: left thin, right thin, top thin, bottom thin;')
        style_number = xlwt.easyxf('borders: left thin, right thin, top thin, bottom thin;', num_format_str='#,##0')
        style_bold = xlwt.easyxf('font: bold 1; borders: left thin, right thin, top thin, bottom thin;')
        style_bold_number = xlwt.easyxf('font: bold 1; borders: left thin, right thin, top thin, bottom thin;', num_format_str='#,##0')

        # Headers
        headers = ['STT', 'Khu vực', 'Phòng', 'Nhân viên', 'Số ngày ở', 'Tiền điện', 'Tiền nước', 'Nợ cũ', 'Tổng cộng']
        for col_idx, header in enumerate(headers):
            sheet.write(0, col_idx, header, style_header)
            
        sheet.col(0).width = 256 * 10
        sheet.col(1).width = 256 * 25
        sheet.col(2).width = 256 * 20
        sheet.col(3).width = 256 * 30
        sheet.col(4).width = 256 * 15
        sheet.col(5).width = 256 * 20
        sheet.col(6).width = 256 * 20
        sheet.col(7).width = 256 * 20
        sheet.col(8).width = 256 * 20

        # Mapping for location
        location_mapping = {
            'que_vo_3': 'Quế Võ 3 Bắc Ninh',
            'noi_hoang': 'Nội Hoàng Bắc Ninh',
            'yen_lu': 'Yên Lư Bắc Ninh'
        }

        row = 1
        total_electric = 0.0
        total_water = 0.0
        total_debt = 0.0
        total_all = 0.0
        
        sorted_lines = record.occupant_line_ids.sorted(key=lambda l: l.applicant_id.partner_name or l.applicant_id.display_name or '')
        
        room = record.room_id
        location_val = room.x_ktx_location if room and hasattr(room, 'x_ktx_location') else ''
        location_name = location_mapping.get(location_val, location_val or '')
        
        for line in sorted_lines:
            sheet.write(row, 0, row, style_data)
            sheet.write(row, 1, location_name, style_data)
            sheet.write(row, 2, room.display_name if room else '', style_data)
            sheet.write(row, 3, (line.applicant_id.partner_name or line.applicant_id.display_name) if line.applicant_id else '', style_data)
            sheet.write(row, 4, line.stay_days, style_number)
            sheet.write(row, 5, line.electric_cost, style_number)
            sheet.write(row, 6, line.water_cost, style_number)
            sheet.write(row, 7, line.previous_debt, style_number)
            sheet.write(row, 8, line.total_cost, style_number)
            
            total_electric += line.electric_cost
            total_water += line.water_cost
            total_debt += line.previous_debt
            total_all += line.total_cost
            
            row += 1
            
        # Draw bottom total
        sheet.write_merge(row, row, 0, 3, 'TỔNG CỘNG TẤT CẢ CÁC PHÒNG', style_bold)
        sheet.write(row, 4, '', style_data)
        sheet.write(row, 5, total_electric, style_bold_number)
        sheet.write(row, 6, total_water, style_bold_number)
        sheet.write(row, 7, total_debt, style_bold_number)
        sheet.write(row, 8, total_all, style_bold_number)
        
        # Save bytes
        fp = io.BytesIO()
        workbook.save(fp)
        fp.seek(0)
        file_data = fp.read()
        fp.close()

        # Create attachment
        safe_name = f"{room.name or 'Phong'}_{record.reading_id.name or 'DienNuoc'}".replace("/", "_").replace(" ", "")
        attachment = self.env['ir.attachment'].sudo().create({
            'name': f'BangChiaTien_{safe_name}.xls',
            'type': 'binary',
            'datas': base64.b64encode(file_data),
            'res_model': record._name,
            'res_id': record.id,
            'mimetype': 'application/vnd.ms-excel'
        })

        return {
            'type': 'ir.actions.act_url',
            'url': f'/web/content/{attachment.id}?download=true',
            'target': 'self',
        }

class KTXUtilityReadingLine(models.Model):
    _name = 'ktx.utility.reading.line'
    _description = 'Chi tiết phân bổ điện nước theo người'

    def _check_utility_write_access(self):
        if self.env.user.has_group('base.group_system') or self.env.user.has_group('base.group_erp_manager'):
            return True
        if self.env.user.has_group('vlx_ktx.group_vlx_hr_ktx_area_manager'):
            if not self.env.user.x_ktx_site_ids:
                raise UserError('Chỉ có Quản lý Tòa nhà (Cấp 3) hoặc Admin mới được phép Ghi/Sửa/Xóa Quyết toán điện nước!')
        return True

    @api.model_create_multi
    def create(self, vals_list):
        self._check_utility_write_access()
        return super(KTXUtilityReadingLine, self).create(vals_list)

    def write(self, vals):
        self._check_utility_write_access()
        return super(KTXUtilityReadingLine, self).write(vals)

    def unlink(self):
        self._check_utility_write_access()
        return super(KTXUtilityReadingLine, self).unlink()

    room_line_id = fields.Many2one('ktx.utility.reading.room', string='Chi tiết Phòng', ondelete='cascade', required=True)
    reading_id = fields.Many2one('ktx.utility.reading', related='room_line_id.reading_id', store=True)
    history_id = fields.Many2one('ktx.history', string='Người ở', required=True)
    applicant_id = fields.Many2one('hr.applicant', related='history_id.applicant_id', string='Nhân viên', store=True)
    
    room_id = fields.Many2one('hr.applicant.category', related='room_line_id.room_id', string='Phòng')
    currency_id = fields.Many2one('res.currency', related='room_line_id.currency_id')

    stay_days = fields.Integer(string='Số ngày ở', required=True, default=0)
    previous_debt = fields.Float(string='Nợ cũ trong tháng', required=True, default=0.0, digits=(16, 0))
    
    electric_cost = fields.Float(string='Tiền điện', compute='_compute_split_cost', digits=(16, 0))
    water_cost = fields.Float(string='Tiền nước', compute='_compute_split_cost', digits=(16, 0))
    total_cost = fields.Float(string='Tổng nộp', compute='_compute_split_cost', digits=(16, 0))

    @api.depends('stay_days', 'room_line_id.electric_cost', 'room_line_id.water_cost', 'room_line_id.total_room_days', 'previous_debt')
    def _compute_split_cost(self):
        for record in self:
            if record.room_line_id.total_room_days > 0:
                ratio = record.stay_days / record.room_line_id.total_room_days
                record.electric_cost = record.room_line_id.electric_cost * ratio
                record.water_cost = record.room_line_id.water_cost * ratio
                record.total_cost = record.electric_cost + record.water_cost + record.previous_debt
            else:
                record.electric_cost = 0.0
                record.water_cost = 0.0
                record.total_cost = record.previous_debt
