from odoo import _, api, fields, models
from odoo.tools.float_utils import float_compare, float_is_zero
from odoo.exceptions import UserError
import random

STATES = [
    ('draft', 'Draft'),
    ('in_progress', 'In Progress'),
    ('done', 'Done'),
    ('cancel', 'Cancelled'),
]

SUB_STATES = [
    ('count', 'Counting'),
    ('recount', 'Recounting'),
    ('waiting', 'Different Detected'),
    ('final', 'Final'),
]

TYPES = [
    ('random', 'Random Sample'),
    ('move', 'Moving Only Sample'),
    ('full', 'Full Stock Opname'),
]

class StockInventoryAdjustment(models.Model):
    _name = 'stock.inventory.adjustment'
    _inherit = ['mail.thread', 'mail.activity.mixin']
    _description = 'Inventory Adjustment'
    _order = 'id desc, name desc'

    name = fields.Char(string='Name', required=True, default=lambda self: _('New'), tracking=True, copy=False)
    adjustment_date = fields.Datetime(string='Date', required=True, default=lambda self: fields.Datetime.now())
    company_id = fields.Many2one('res.company', string='Company',
                    default=lambda self: self.env.company, required=True, tracking=True)
    location_ids = fields.Many2many('stock.location', 'stock_inventory_adj_location_rel',
                    'inventory_id', 'location_id', string='Locations',
                    domain="[('usage', '=', 'internal'), ('company_id', '=', company_id), ('is_missing_location','=',False), ('scrap_location','=',False)]",
                    required=True, tracking=True)
    type = fields.Selection(TYPES, string='Type', required=True)
    product_ids = fields.Many2many('product.product', 'stock_inventory_adj_product_rel',
                    'inventory_id', 'product_id', string='Products',
                    domain="[('id', 'in', available_product_ids)]", tracking=True)
    available_product_ids = fields.Many2many('product.product', compute='_compute_available_product_ids', store=False)
    date_from = fields.Datetime('From')
    date_to = fields.Datetime('To')
    state = fields.Selection(STATES, string='Status', default=STATES[0][0], required=True, tracking=True, copy=False)
    sub_state = fields.Selection(SUB_STATES, string='Sub Status', tracking=True, copy=False)
    note = fields.Text('Note', tracking=True)
    hide_zero_stock = fields.Boolean('Exclude Zero Stock?', default=True, tracking=True)
    count_ids = fields.One2many('stock.inventory.adjustment.count', 'adjustment_id', string='Count List')
    adjustment_count = fields.Integer(compute='_count_adjustment')
    different_ids = fields.One2many('stock.inventory.adjustment.different', 'adjustment_id', string='Different List')
    different_count = fields.Integer(compute='_count_different')
    move_ids = fields.One2many('stock.move', 'adjustment_id', string='Moves')
    move_count = fields.Integer(compute='_count_move')
    random_count = fields.Integer('Random Count')

    @api.onchange('random_count', 'location_ids')
    def _onchange_random_count(self):
        if self.random_count:
            # ambil product berdasarkan location (via stock.quant)
            location_ids = self.location_ids.ids
            all_locations = self.env['stock.location'].search_read([
                ('id','child_of',location_ids),('usage','=','internal'),
                ('is_missing_location','=',False),('scrap_location','=',False)
                ],['id'])
            all_locations = [ml['id'] for ml in all_locations]
            quants = self.env['stock.quant'].search([
                ('location_id', 'in', all_locations),
            ])

            product_ids = list(set(quants.mapped('product_id').ids))

            # jika jumlah product kurang dari random_count, ambil semua
            if len(product_ids) <= self.random_count:
                selected_products = product_ids
            else:
                selected_products = random.sample(product_ids, self.random_count)

            self.product_ids = [(6, 0, selected_products)]
        else:
            self.product_ids = [(5, 0, 0)]

    def unlink(self):
        if self.state not in ('cancel', 'draft'):
            raise UserError(_('You can only delete record in Cancel or Draft status!'))
        return super(StockInventoryAdjustment, self).unlink()

    @api.depends('count_ids')
    def _count_adjustment(self):
        for rec in self:
            rec.adjustment_count = len(rec.count_ids)
    
    @api.depends('different_ids')
    def _count_different(self):
        for rec in self:
            rec.different_count = len(rec.different_ids)

    @api.depends('move_ids')
    def _count_move(self):
        for rec in self:
            rec.move_count = len(rec.move_ids)

    def action_view_moves(self):
        return {
            'type': 'ir.actions.act_window',
            'name': _('Stock Movements'),
            'res_model': 'stock.move',
            'view_mode': 'list,form',
            'views': [
                (self.env.ref('stock.view_move_tree').id, 'list'),
                (self.env.ref('stock.view_move_form').id, 'form'),
            ],
            'domain': [('id','in',self.move_ids.ids)]
        }

    def action_view_count_list(self):
        """View count list with custom button"""
        self.ensure_one()
        return {
            'type': 'ir.actions.act_window',
            'name': 'Count List',
            'res_model': 'stock.inventory.adjustment.count',
            'view_mode': 'list',
            'view_id': self.env.ref('thinq_inventory_adjustment.stock_inventory_adjustment_count_view_list').id,
            'search_view_id': self.env.ref('thinq_inventory_adjustment.stock_inventory_adjustment_count_view_search').id,
            'domain': [('adjustment_id', '=', self.id)],
            'context': {
                'default_adjustment_id': self.id,
                'adjustment_id': self.id,
            },
        }

    def action_view_different_list(self):
        action = self.env.ref('thinq_inventory_adjustment.stock_inventory_adjustment_different_action').read()[0]
        action['domain'] = [('id','in',self.different_ids.ids)]
        return action

    def action_view_recount_list(self):
        action = self.env.ref('thinq_inventory_adjustment.stock_inventory_adjustment_recount_action').read()[0]
        action['domain'] = [('id','in',self.different_ids.ids)]
        return action

    def action_view_final_list(self):
        action = self.env.ref('thinq_inventory_adjustment.stock_inventory_adjustment_final_action').read()[0]
        action['domain'] = [('id','in',self.count_ids.ids)]
        return action

    @api.depends('location_ids')
    def _compute_available_product_ids(self):
        StockQuant = self.env['stock.quant']
        for rec in self:
            if rec.location_ids:
                quant_domain = [
                    ('location_id', 'child_of', rec.location_ids.ids),
                    ('location_id.usage', '=', 'internal'),
                    ('location_id.is_missing_location', '=', False),
                    ('location_id.scrap_location', '=', False),
                ]
                if rec.hide_zero_stock:
                    quant_domain += [('quantity', '>', 0)]
                groups = StockQuant.read_group(
                    domain= quant_domain,
                    fields=['product_id'],
                    groupby=['product_id'],
                )
                rec.available_product_ids = [g['product_id'][0] for g in groups]
            else:
                rec.available_product_ids = []

    @api.onchange('type')
    def _onchange_type(self):
        if self.type != 'random':
            self.product_ids = [(5, 0, 0)]  # clear products
            self.random_count = 0
        if self.type != 'move':
            # clear daterange
            self.date_from = False
            self.date_to = False

    def action_in_progress(self):
        if self.state == 'draft':
            self.state = 'in_progress'
            self._generate_sequence()

    def action_cancel(self):
        if self.state == 'in_progress':
            self.state = 'cancel'

    def action_draft(self):
        if self.state == 'cancel':
            self.state = 'draft'
            self.sub_state = False
    
    def _generate_sequence(self):
        if self.name in (_('New'), False, '', '/'):
            self.name = self.env['ir.sequence'].sudo().next_by_code('stock.inventory.adjustment')

    def action_start_counting(self):
        self._generate_count_list()
        self.sub_state = 'count'
        return self.action_view_count_list()

    def action_confirm_different(self):
        if self.state == 'in_progress':
            self.sub_state = 'final'
    
    def action_recount(self):
        if self.state == 'in_progress':
            self.sub_state = 'recount'
            return self.action_view_recount_list()
    
    def action_confirm_recount(self):
        if self.state == 'in_progress':
            for line in self.different_ids:
                if line.counted_qty != line.count_id.counted_qty:
                    line.count_id.write({'counted_qty': line.counted_qty})
            self.action_proceed() # proses cek qty ada disini

    def action_proceed(self):
        if self.state == 'in_progress':
            different = self._check_different()
            if different:
                self.sub_state = 'waiting'
            else:
                self.sub_state = 'final'
    
    def _check_different(self):
        count_different_ids = self.count_ids.filtered(lambda x:x.different_qty)
        if count_different_ids:
            different_list = []
            for line in count_different_ids:
                different_list.append({
                    'adjustment_id': self.id,
                    'product_id': line.product_id.id,
                    'location_id': line.location_id.id,
                    'on_hand': line.on_hand,
                    'counted_qty': line.counted_qty,
                    'count_id': line.id,
                })
            self.different_ids.unlink()
            self.env['stock.inventory.adjustment.different'].create(different_list)
            return True
        return False

    def _generate_count_list(self):
        lines = []
        Quant = self.env['stock.quant']
        location_ids = self.location_ids.ids
        all_locations = self.env['stock.location'].search_read([
            ('id','child_of',location_ids),('usage','=','internal'),
            ('is_missing_location','=',False),('scrap_location','=',False)
            ],['id'])
        all_locations = [ml['id'] for ml in all_locations]
        quant_domain = []
        if self.type == 'random':
            product_ids = self.product_ids.ids
            quant_domain = [
                ('product_id', 'in', product_ids), 
                ('location_id', 'in', all_locations)
            ]
        elif self.type == 'move':
            MoveLine = self.env['stock.move.line']
            move_domain = [
                ('state', '=', 'done'),
                ('date', '>=', self.date_from),
                ('date', '<=', self.date_to),
                '|',
                    ('location_id', 'in', all_locations),
                    ('location_dest_id', 'in', all_locations),
            ]
            moved_lines = MoveLine.read_group(
                domain=move_domain,
                fields=['product_id'],
                groupby=['product_id'],
                lazy=False
            )
            product_ids = [ml['product_id'][0] for ml in moved_lines]
            quant_domain += [('product_id', 'in', product_ids)]
        elif self.type == 'full':
            quant_domain += [('location_id','in',all_locations)]
            all_quants = Quant.read_group(
                domain=quant_domain,
                fields=['product_id'],
                groupby=['product_id'],
                lazy=False
            )
            product_ids = [q['product_id'][0] for q in all_quants]
        if self.hide_zero_stock:
            quant_domain += [('quantity', '>', 0)]
        quants = Quant.read_group(
            domain=quant_domain,
            fields=['product_id', 'location_id', 'quantity'],
            groupby=['product_id', 'location_id'],
            lazy=False,
        )

        quant_map = {}
        for q in quants:
            pid = q['product_id'][0]
            lid = q['location_id'][0]
            quant_map[(pid, lid)] = q['quantity']
        for pid in product_ids:
            for loc in all_locations:
                available = quant_map.get((pid, loc))
                if available:
                    lines.append({
                        'adjustment_id': self.id,
                        'product_id': pid,
                        'location_id': loc,
                        'on_hand': available,
                        'generated': True,
                        'counted_qty': 0
                    })

        self.count_ids.unlink()
        self.env['stock.inventory.adjustment.count'].create(lines)

    def action_done(self):
        final_lines = self.count_ids.filtered(lambda x:x.different_qty != 0)
        move_vals = []
        context = self.env.context
        if context.get('adjustment_posting', False):
            # self.env.user.has_group('thinq_inventory_adjustment.group_internal_audit') or (self.env.user.has_group('thinq_inventory_adjustment.group_internal_audit') and self.env.user.has_group('thinq_inventory_adjustment.group_non_internal_audit')):
            # difference negative maupun positif lgsg di trigger journal dan movementnya
            for line in final_lines:
                if float_compare(line.different_qty, 0, precision_rounding=line.product_id.uom_id.rounding) > 0:
                    move_vals.append(
                        self._prepare_move_vals(line.different_qty,
                                                line.product_id.with_company(self.company_id).property_stock_inventory,
                                                line.location_id, line))
                else:
                    move_vals.append(
                        self._prepare_move_vals(-line.different_qty,
                                                line.location_id,
                                                line.product_id.with_company(self.company_id).property_stock_inventory,
                                                line))
        elif context.get('adjustment', False):
            #self.env.user.has_group('thinq_inventory_adjustment.group_non_internal_audit')
            # hanya mindahin different yg minus ke Missing, untuk difference positive ditreat seperti biasa (journal dan movement)
            for line in final_lines:
                missing_location_id = self.env['stock.location'].search([('warehouse_id','=',line.location_id.warehouse_id.id),('is_missing_location','=',True)],limit=1)
                if not missing_location_id:
                    raise UserError(_('"Missing Location" not found. Please contact your Administrator to configure the Missing Location!'))
                if float_compare(line.different_qty, 0, precision_rounding=line.product_id.uom_id.rounding) > 0:
                    move_vals.append(
                        self._prepare_move_vals(line.different_qty,
                                                line.product_id.with_company(self.company_id).property_stock_inventory,
                                                line.location_id, line))
                else:
                    move_vals.append(
                        self._prepare_move_vals(-line.different_qty,
                                                line.location_id,
                                                missing_location_id,
                                                line))
        moves = self.env['stock.move'].with_context(inventory_mode=False).create(move_vals)
        moves._action_done()
        self.state = 'done'

    def _prepare_move_vals(self, qty, location_id, location_dest_id, line, package_id=False, package_dest_id=False):
        self.ensure_one()
        name = _('Inventory Adjustment - %s' % self.name)
        return {
            'adjustment_line_id': line.id,
            'name': name,
            'product_id': line.product_id.id,
            'product_uom': line.product_id.uom_id.id,
            'product_uom_qty': qty,
            'company_id': self.company_id.id or self.env.company.id,
            'state': 'confirmed',
            'location_id': location_id.id,
            'location_dest_id': location_dest_id.id,
            # 'restrict_partner_id':  self.owner_id.id,
            'is_inventory': True,
            'picked': True,
            'move_line_ids': [(0, 0, {
                'adjustment_line_id': line.id,
                'product_id': line.product_id.id,
                'product_uom_id': line.product_id.uom_id.id,
                'quantity': qty,
                'location_id': location_id.id,
                'location_dest_id': location_dest_id.id,
                'company_id': self.company_id.id or self.env.company.id,
                # 'lot_id': self.lot_id.id,
                'package_id': package_id.id if package_id else False,
                'result_package_id': package_dest_id.id if package_dest_id else False,
                # 'owner_id': self.owner_id.id,
            })]
        }
