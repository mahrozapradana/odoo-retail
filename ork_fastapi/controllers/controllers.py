# -*- coding: utf-8 -*-
# from odoo import http


# class OrkFastapi(http.Controller):
#     @http.route('/ork_fastapi/ork_fastapi', auth='public')
#     def index(self, **kw):
#         return "Hello, world"

#     @http.route('/ork_fastapi/ork_fastapi/objects', auth='public')
#     def list(self, **kw):
#         return http.request.render('ork_fastapi.listing', {
#             'root': '/ork_fastapi/ork_fastapi',
#             'objects': http.request.env['ork_fastapi.ork_fastapi'].search([]),
#         })

#     @http.route('/ork_fastapi/ork_fastapi/objects/<model("ork_fastapi.ork_fastapi"):obj>', auth='public')
#     def object(self, obj, **kw):
#         return http.request.render('ork_fastapi.object', {
#             'object': obj
#         })

