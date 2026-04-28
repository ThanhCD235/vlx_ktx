# -*- coding: utf-8 -*-
{
    'name': 'Chính sách đơn hàng',
    'version': '1.0',
    'category': 'Sales',
    'summary': 'Quản lý chính sách đơn hàng',
    'description': """
        Module Chính sách đơn hàng với các menu theo quy định.
    """,
    'depends': ['base'],
    'data': [
        'security/ir.model.access.csv',
        'views/order_policy_views.xml',
        'data/policy_data.xml',
        'views/menu_views.xml',
    ],
    'installable': True,
    'application': True,
    'auto_install': False,
}
