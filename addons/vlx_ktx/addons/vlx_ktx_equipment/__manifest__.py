{
    'name': 'Quản lý Vật tư Lao động (KTX)',
    'version': '1.0.0',
    'category': 'Human Resources',
    'summary': 'Quản lý thiết bị/vật tư cấp cho người lao động, lập lịch, biên nhận và chữ ký.',
    'author': 'Việc Làm Xanh',
    'depends': [
        'base', 
        'hr_recruitment',
        'vlx_ktx'
    ],
    'data': [
        'security/vlx_equipment_security.xml',
        'security/ir.model.access.csv',
        'views/equipment_schedule_views.xml',
        'views/equipment_receipt_views.xml',
        'views/hr_applicant_views.xml',
        'wizard/mass_schedule_wizard_views.xml',
        'views/menu_views.xml',
    ],
    'installable': True,
    'auto_install': False,
    'application': True,
    'license': 'LGPL-3',
}
