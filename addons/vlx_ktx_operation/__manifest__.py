# -*- coding: utf-8 -*-
{
    'name': 'Danh sách ứng viên',
    'version': '1.0.1',
    'category': 'Human Resources/Recruitment',
    'summary': 'Quản lý danh sách ứng viên chờ duyệt và đã phỏng vấn',
    'description': """
        Module quản lý vận hành KTX:
        - Danh sách ứng viên chờ duyệt (kế thừa từ ktx.history)
        - Danh sách ứng viên đã phỏng vấn (kế thừa từ hr.applicant)
    """,
    'author': 'Antigravity',
    'depends': ['vlx_ktx', 'hr_recruitment', 'vlx_ktx_equipment', 'chinh_sach_don_hang'],
    'data': [
        'security/ir.model.access.csv',
        'views/confirm_wizard_views.xml',
        'views/waiting_approval_views.xml',
        'views/interviewed_applicant_views.xml',
        'views/retired_applicant_views.xml',
        'views/operation_menus.xml',
        'views/ktx_manager_restriction_views.xml',
        'views/action_hider.xml',
    ],
    'assets': {
        'web.assets_backend': [
            'vlx_ktx_operation/static/src/xml/list_buttons.xml',
            'vlx_ktx_operation/static/src/js/list_view_patch.js',
        ],
    },
    'installable': True,
    'application': True,
    'license': 'LGPL-3',
}
