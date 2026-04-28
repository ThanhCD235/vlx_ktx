from odoo import models, fields, tools


class KtxReportCapacity(models.Model):
    _name = 'ktx.report.capacity'
    _description = 'Báo cáo Năng lực KTX (SQL - Room Level)'
    _auto = False
    _order = 'x_ktx_location, x_ktx_site_id, x_sub_zone_gender, name'

    # Cấp 1: Khu vực KTX
    x_ktx_location = fields.Many2one('ktx.location', string='Khu vực KTX', readonly=True)

    # Cấp 2: Tòa KTX
    x_ktx_site_id = fields.Many2one('ktx.site', string='KTX (Tòa)', readonly=True)

    # Cấp 3: Khu (Nam / Nữ / Chờ / Khác)
    x_sub_zone_gender = fields.Selection([
        ('male', 'Nam'),
        ('female', 'Nữ'),
        ('waiting', 'Chờ'),
        ('other', 'Khác'),
    ], string='Khu', readonly=True)

    # Cấp 4: Tên phòng
    name = fields.Char(string='Phòng', readonly=True)

    # Thông tin bổ sung
    x_studio_loai_phong = fields.Selection([
        ('male', 'Nam'),
        ('female', 'Nữ'),
    ], string='Giới tính Phòng', readonly=True)

    vacancy = fields.Integer(string='Còn trống', readonly=True)
    max_capacity = fields.Integer(string='Sức chứa tối đa', readonly=True)

    def init(self):
        tools.drop_view_if_exists(self.env.cr, self._table)
        self.env.cr.execute("""
            CREATE OR REPLACE VIEW %s AS (
                SELECT
                    hac.id                   AS id,
                    hac.name                 AS name,
                    kl.id                    AS x_ktx_location,
                    hac.x_ktx_site_id        AS x_ktx_site_id,
                    hac.x_sub_zone_gender    AS x_sub_zone_gender,
                    hac.x_studio_loai_phong  AS x_studio_loai_phong,
                    COALESCE(hac.vacancy, 0)      AS vacancy,
                    COALESCE(hac.max_capacity, 0) AS max_capacity
                FROM hr_applicant_category hac
                LEFT JOIN ktx_location kl ON hac.x_ktx_location = kl.code
                WHERE hac.x_ktx_location IS NOT NULL
            )
        """ % self._table)
