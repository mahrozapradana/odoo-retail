# -*- coding: utf-8 -*-
{
    'name': "FastAPI Wrapper",
    'summary': "Odoo FastAPI Wrapper",
    'author': "OurKernel",
    "maintainers": ["gustitammam"],
    # 'website': "https://ourkernel.com",
    'category': 'Tools',
    'version': '18.0.1.0.0',
    "license": "LGPL-3",
    'depends': [
        'base',
        'fastapi_auth_jwt',
    ],
    'data': [
        'security/res_groups.xml',
        'views/auth_jwt_validator_views.xml',
    ],
}
