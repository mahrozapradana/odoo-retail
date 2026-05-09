# -*- coding: utf-8 -*-
{
    'name': 'Thinq - Sales Target',
    'version': '18.0.1.0.0',
    'summary': 'Monthly sales target management and achievement tracking per branch',
    'author': 'Thinq Technology',
    'website': 'https://thinq-tech.id',
    'license': 'LGPL-3',
    'category': 'Sales',
    'depends': [
        'point_of_sale',
        'sale_management',
        'account',
        'mail',
        'thinq_base',
    ],
    'data': [
        'security/group.xml',
        'security/ir.model.access.csv',
        'views/team_report_views.xml',
        'views/sales_target_views.xml',
        'views/sale_report_views.xml',
        'views/action_menu.xml',
        'views/menu.xml',
    ],
    'assets': {
        'web.assets_backend': [
            'thinq_sale_target/static/src/sale_target_dashboard/sale_target_dashboard.js',
            'thinq_sale_target/static/src/sale_target_dashboard/sale_target_dashboard.xml',
            'thinq_sale_target/static/src/scss/sale_target_dashboard.scss',
        ],
    },
    'auto_install': False,
    'application': False,
}
