{
    'name': 'Custom Recruitment QR',
    'version': '18.0.1.0.0',
    'summary': 'Quét mã QR thẻ CCCD để tạo ứng viên hoặc tìm ứng viên',
    'description': """
        Module mở rộng chức năng tuyển dụng của Odoo bằng cách cho phép Quét mã QR từ Căn Cước Công Dân (CCCD).
    """,
    'category': 'Human Resources/Recruitment',
    'author': 'Your Company',
    'depends': ['hr_recruitment', 'vlx_ktx'],
    'data': [
        'security/ir_rule.xml',
        'views/hr_job_views.xml',
    ],
    'assets': {
        'web.assets_backend': [
            'custom_recruitment_qr/static/src/css/cccd_scanner.css',
            'custom_recruitment_qr/static/src/js/cccd_scanner.js',
            'custom_recruitment_qr/static/src/xml/cccd_scanner_templates.xml',
        ],
    },
    'installable': True,
    'application': False,
    'license': 'LGPL-3',
}
