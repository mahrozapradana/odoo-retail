# -*- coding: utf-8 -*-
{
    'name': "Thinq - Inventory Adjustment",

    'summary': "Enhance Stock Opname process with Count, Recount, Diffrent, and Posting process",

    'description': "Enhance Stock Opname process with Count, Recount, Diffrent, and Posting process",

    'author': "Thinq Technology",
    'website': "https://thinq-tech.id",

    # Categories can be used to filter modules in modules listing
    # Check https://github.com/odoo/odoo/blob/15.0/odoo/addons/base/data/ir_module_category_data.xml
    # for the full list
    'category': 'Inventory/Inventory',
    'version': '18.0.0.0.0',
    'license': 'LGPL-3',

    # any module necessary for this one to work correctly
    'depends': ['thinq_inventory'],

    # always loaded
    'data': [
        'data/ir_sequence.xml',

        'security/security.xml',
        'security/ir.model.access.csv',

        'views/stock_inventory_adjustment_views.xml',
        'wizard/barcode_scanner_wizard_views.xml',
        'views/menu.xml',
    ],
    'assets': {
        'web.assets_backend': [
            'thinq_inventory_adjustment/static/src/js/barcode_scanner_button.js',
            'thinq_inventory_adjustment/static/src/xml/barcode_scanner_button.xml',
        ],
    },
    # only loaded in demonstration mode
    'demo': [
        # 'demo/demo.xml',
    ],
}

