from odoo import models, fields, api, tools

class KtxReportCapacity(models.Model):
    _name = 'ktx.report.capacity'
    _description = 'Báo cáo Năng lực KTX (SQL)'
    _auto = False
    _order = 'x_ktx_location, x_studio_loai_phong'

    x_ktx_location = fields.Selection([
        ('noi_hoang', 'Nội Hoàng Bắc Ninh'),
        ('yen_lu', 'Yên Lư Bắc Ninh'),
        ('que_vo_3', 'Quế Võ 3 Bắc Ninh')
    ], string='Khu vực KTX', readonly=True)

    x_studio_loai_phong = fields.Selection([
        ('male', 'Nam'),
        ('female', 'Nữ')
    ], string='Giới tính Phòng', readonly=True)

    vacancy = fields.Integer(string='Còn trống', readonly=True)
    max_capacity = fields.Integer(string='Sức chứa tối đa', readonly=True)

    def init(self):
        tools.drop_view_if_exists(self.env.cr, self._table)
        self.env.cr.execute("""
            CREATE OR REPLACE VIEW %s AS (
                WITH locations AS (
                    SELECT unnest(ARRAY['noi_hoang', 'yen_lu', 'que_vo_3']) as x_ktx_location
                    UNION
                    SELECT DISTINCT x_ktx_location FROM hr_applicant_category WHERE x_ktx_location IS NOT NULL
                ),
                genders AS (
                    SELECT unnest(ARRAY['male', 'female']) as gender
                ),
                possibilities AS (
                    SELECT x_ktx_location, gender FROM locations CROSS JOIN genders
                )
                SELECT
                    row_number() OVER () as id,
                    p.x_ktx_location as x_ktx_location,
                    p.gender as x_studio_loai_phong,
                    COALESCE(SUM(c.vacancy), 0) as vacancy,
                    COALESCE(SUM(c.max_capacity), 0) as max_capacity
                FROM possibilities p
                LEFT JOIN hr_applicant_category c ON c.x_ktx_location = p.x_ktx_location AND c.x_studio_loai_phong = p.gender
                GROUP BY p.x_ktx_location, p.gender
            )
        """ % self._table)
