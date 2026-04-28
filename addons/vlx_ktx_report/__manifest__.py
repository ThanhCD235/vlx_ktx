{
    'name': 'Báo cáo KTX Việc Làm Xanh',
    'version': '1.0',
    'category': 'Human Resources/Reporting',
    'summary': 'Báo cáo năng lực, phòng trống và cảnh báo SLA cho KTX',
    'author': 'Thành - Việc Làm Xanh',
    'depends': ['vlx_ktx', 'hr_recruitment'],
    'data': [
        'security/ir.model.access.csv',
        'security/vlx_report_rules.xml',
        'views/ktx_capacity_report_views.xml',
        'views/ktx_empty_rooms_views.xml',
        'views/ktx_sla_alert_views.xml',
        'views/ktx_personnel_report_views.xml',
        'views/ktx_discrepancy_views.xml',
        'views/ktx_utility_views.xml',
        'views/ktx_room_actions.xml',
        'views/ktx_room_utility_stat_views.xml',
        'views/ktx_menus.xml',
        'views/vlx_sale_restriction_views.xml',
    ],


    'installable': True,
    'application': False,
    'license': 'LGPL-3',
}
