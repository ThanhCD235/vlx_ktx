{
    'name': 'Quản lý KTX Việc Làm Xanh',
    'version': '1.0.6',
    'category': 'Human Resources',
    'summary': 'Sắp xếp phòng KTX hàng loạt cho ứng viên',
    'author': 'Thành - Việc Làm Xanh', # Thêm thông tin tác giả cho chuyên nghiệp
    'depends': [
        'base', 
        'hr_recruitment',
        'chinh_sach_don_hang'
    ],
    'data': [
        'security/vlx_security.xml',
        'security/ir.model.access.csv',
        'data/ktx_location_data.xml',
        'wizard/assign_room_wizard_view.xml',
        'views/ktx_tag_menu.xml',
        'views/ktx_site_views.xml',
        'views/recruitment_job_views.xml',
        'wizard/room_info_wizard_view.xml',
        'wizard/room_evict_wizard_view.xml',
        'wizard/bulk_room_create_wizard_view.xml',
        'wizard/ktx_approval_confirm_wizard_view.xml',
        'wizard/swap_room_wizard_view.xml',
        'views/vlx_sale_restriction_views.xml',
    ],
    'assets': {
        'web.assets_backend': [
            'vlx_ktx/static/src/scss/ktx_room_tags.scss',
            'vlx_ktx/static/src/scss/recruitment_helper_fix.scss',
            'vlx_ktx/static/src/js/auto_expand.js',
            'vlx_ktx/static/src/js/ktx_searchpanel_cascade.js',
            'vlx_ktx/static/src/js/ktx_group_rows.js',
            'vlx_ktx/static/src/xml/ktx_group_rows.xml',
            'vlx_ktx/static/src/xml/recruitment_helper_override.xml',
        ],
    },
    'installable': True,
    'auto_install': False,
    'application': True, # Chỉnh thành True để dễ tìm thấy trong danh sách Apps
    'license': 'LGPL-3',
}