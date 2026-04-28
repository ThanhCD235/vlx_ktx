from odoo import models, fields, api

class HrApplicantZone(models.Model):
    _inherit = 'hr.applicant'

    # BỎ TOÀN BỘ LOGIC GHI ĐÈ Ở ĐÂY!
    # LÝ DO: vlx_ktx_report KHÔNG ĐƯỢC PHÉP can thiệp vào logic tạo Lịch sử hay Onchange Tags.
    # Tất cả logic này đã được quản lý tập trung và bảo mật rất nghiêm ngặt bên trong module vlx_ktx.
    # Việc để lại đây sẽ gây conflict (tự động gắn tag, tự tạo history) khiến N8N và UI bị lỗi.
