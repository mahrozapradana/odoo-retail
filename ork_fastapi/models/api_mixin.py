import uuid
from odoo import api, fields, models


class APIMixin(models.AbstractModel):
    _name = 'api.mixin'
    _description = 'API ID Mixin'

    api_id = fields.Char(
        string="API ID",
        compute='_compute_api_id',
        store=True,
        precompute=True,
        index=True,
        copy=False,
        readonly=True,
    )

    def _compute_api_id(self):
        """Generate UUID for records without api_id"""
        for record in self:
            if not record.api_id:
                record.api_id = uuid.uuid4().hex
