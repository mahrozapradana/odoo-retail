# -*- coding: utf-8 -*-
{
    'name': "Validation Flow",
    'summary': "Setup dynamic validation flows for various models",
    'author': "OurKernel",
    "maintainers": ["gustitammam"],
    # 'website': "https://ourkernel.com",
    'category': 'Extra Tools',
    'version': '18.0.1.0.0',
    "license": "AGPL-3",
    'depends': [
        'base',
        'base_tier_validation_server_action',
        'base_tier_validation_correction',
    ],
    'data': [
        'security/res_groups.xml',
        'security/ir.model.access.csv',

        'views/tier_definition_flow_views.xml',
        'views/tier_definition_views.xml',
        'views/tier_validation_history_views.xml',

        'wizards/wiz_validation_restart_views.xml',

        'views/tier_validation_tmpls.xml',

        'views/action_menu.xml',
        'views/menu.xml',
    ],
    "assets": {
        "web.assets_backend": [
            "/ork_validation_flow/static/src/components/tier_review_widget/tier_review_widget.xml",
        ],
    },
}
