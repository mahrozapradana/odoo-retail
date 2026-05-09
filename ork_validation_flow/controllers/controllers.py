# -*- coding: utf-8 -*-
# from odoo import http


# class OrkValidationFlow(http.Controller):
#     @http.route('/ork_validation_flow/ork_validation_flow', auth='public')
#     def index(self, **kw):
#         return "Hello, world"

#     @http.route('/ork_validation_flow/ork_validation_flow/objects', auth='public')
#     def list(self, **kw):
#         return http.request.render('ork_validation_flow.listing', {
#             'root': '/ork_validation_flow/ork_validation_flow',
#             'objects': http.request.env['ork_validation_flow.ork_validation_flow'].search([]),
#         })

#     @http.route('/ork_validation_flow/ork_validation_flow/objects/<model("ork_validation_flow.ork_validation_flow"):obj>', auth='public')
#     def object(self, obj, **kw):
#         return http.request.render('ork_validation_flow.object', {
#             'object': obj
#         })

