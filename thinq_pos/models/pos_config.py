from odoo import api, fields, models, _
from odoo.exceptions import UserError, ValidationError
import logging
import re

_logger = logging.getLogger(__name__)

class PosConfig(models.Model):
    _inherit = 'pos.config'

    pos_code = fields.Char('POS Code', required=True, help="Unique code for this POS, e.g. KCMT-123")

    street = fields.Char('Street')
    street2 = fields.Char('Street 2')
    city_id = fields.Many2one('res.city', string='City')
    state_id = fields.Many2one('res.country.state', 'State')
    zip = fields.Char('ZIP')
    country_id = fields.Many2one(
        'res.country', 'Country',
        default=lambda self: self._get_default_country()
    )
    phone = fields.Char('Phone')
    pos_restrict_price_control_product = fields.Boolean('Restrict Price by Product')
    osl_sequence_id = fields.Many2one(
        'ir.sequence',
        string='OSL Sequence',
        copy=False
    )

    def _create_osl_sequence(self):
        for rec in self:
            if not rec.osl_sequence_id:
                prefix = f"OSL/{rec.pos_code}/%(y)s%(month)s"

                seq = self.env['ir.sequence'].create({
                    'name': f'POS OSL {rec.name}',
                    'code': f'pos.order.osl.{rec.id}',
                    'prefix': prefix,
                    'padding': 4,
                    'use_date_range': True,
                    'company_id': False,
                })

                rec.osl_sequence_id = seq

    def _get_available_product_domain(self):
        domain = super()._get_available_product_domain()
        if not self.warehouse_id or not self.warehouse_id.lot_stock_id:
            return domain
        pos_hide_zero_stock = self.env['ir.config_parameter'].sudo().get_param('thinq_pos.hide_zero_stock')
        if pos_hide_zero_stock:
            Product = self.env['product.product']
            StockQuant = self.env['stock.quant']
            product_data = Product.search_read(
                domain,
                fields=['id', 'is_storable', 'route_ids']
            )
            if not product_data:
                return domain
            product_ids = [p['id'] for p in product_data]
            stock_location = self.warehouse_id.lot_stock_id
            quant_data = StockQuant.read_group(
                [
                    ('product_id', 'in', product_ids),
                    ('location_id', 'child_of', stock_location.id),
                ],
                ['product_id', 'quantity:sum', 'reserved_quantity:sum'],
                ['product_id']
            )
            quant_map = {
                q['product_id'][0]: q['quantity'] - q['reserved_quantity']
                for q in quant_data
            }
            mto_route = self.env.ref('stock.route_warehouse0_mto', raise_if_not_found=False)
            mto_route_id = mto_route.id if mto_route else False
            hide_ids = []
            for p in product_data:
                pid = p['id']
                is_storable = p.get('is_storable', False)
                available_qty = quant_map.get(pid, 0.0)
                route_ids = p.get('route_ids', [])
                is_mto = mto_route_id and mto_route_id in route_ids
                if is_storable and not is_mto and available_qty <= 0:
                    hide_ids.append(pid)
            visible_ids = list(set(product_ids) - set(hide_ids))
            if visible_ids:
                domain = [
                    *self.env['product.product']._check_company_domain(self.company_id),
                    ('id', 'in', visible_ids)
                ]
        return domain

    def _get_default_country(self):
        """Set default country to Indonesia"""
        indonesia = self.env['res.country'].search([('code', '=', 'ID')], limit=1)
        return indonesia.id if indonesia else False

    @api.model
    def default_get(self, fields_list):
        res = super().default_get(fields_list)
        if 'country_id' in fields_list and not res.get('country_id'):
            indonesia = self.env['res.country'].search([('code', '=', 'ID')], limit=1)
            if indonesia:
                res['country_id'] = indonesia.id
        return res

    # Sinkronisasi dengan city_id (sama seperti res.partner)
    @api.onchange('city_id')
    def _onchange_city_id(self):
        if self.city_id:
            # Auto-fill state_id dan country_id dari city
            if self.city_id.state_id:
                self.state_id = self.city_id.state_id
                if self.city_id.country_id:
                    self.country_id = self.city_id.country_id
            else:
                # Jika city ga punya state, kosongkan state tapi tetap Indonesia
                self.state_id = False
                if not self.country_id:
                    indonesia = self.env['res.country'].search([('code', '=', 'ID')], limit=1)
                    if indonesia:
                        self.country_id = indonesia
        else:
            # Clear state, tapi tetap pertahankan Indonesia sebagai default country
            self.state_id = False
            if not self.country_id:
                indonesia = self.env['res.country'].search([('code', '=', 'ID')], limit=1)
                if indonesia:
                    self.country_id = indonesia

    def _format_phone_display_id(self, phone):
        """
        Indonesia display format:
        6281319228668 / +6281319228668 / 0813-1922-8668
        → +62 813-1922-8668
        """
        if not phone:
            return phone

        phone = phone.strip()

        # Extract digits only
        digits = re.sub(r'\D', '', phone)

        # Strip Indonesia country code ONLY if it exists
        if phone.startswith('+62') or digits.startswith('62'):
            digits = digits[2:]

        # Strip leading local 0
        digits = digits.lstrip('0')

        # Indonesia mobile numbers are usually >= 9 digits
        if len(digits) >= 9:
            return f"+62 {digits[:3]}-{digits[3:7]}-{digits[7:]}"

        # Fallback (safe)
        return f"+62 {digits}"

    def _auto_format_phone_dynamic(self, phone, country_code):
        """
        Auto format phone number sesuai country.
        Always replaces any old country code with the new one.
        Fully dynamic: works with any length of country code.
        """
        if not phone or not country_code:
            return phone

        # Hilangkan spasi dan strip
        phone = phone.strip().replace(' ', '').replace('-', '')

        # Hilangkan semua karakter kecuali digits dan leading +
        phone_digits = re.sub(r'\D', '', phone)
        has_plus = phone.startswith('+')

        if has_plus:
            # Ambil semua country codes dari res.country
            all_codes = self.env['res.country'].sudo().search([]).mapped('phone_code')
            all_codes = sorted([str(c) for c in all_codes], key=lambda x: -len(x))  # convert to str and sort by length

            for code in all_codes:
                if phone_digits.startswith(code):
                    phone_digits = phone_digits[len(code):]  # remove old code
                    break


        # Jika diawali 0, hapus 0
        if phone_digits.startswith('0'):
            phone_digits = phone_digits[1:]

        # Tambahkan +<country_code> baru di depan
        return f'+{country_code}{phone_digits}'

    @api.onchange('phone', 'country_id')
    def _onchange_phone(self):
        if not self.phone or not self.country_id:
            return

        if self.country_id.code == 'ID':
            # UI only
            self.phone = self._format_phone_display_id(self.phone)
        else:
            self.phone = self._auto_format_phone_dynamic(
                self.phone, self.country_id.phone_code
            )

    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            # ensure country exists first
            if not vals.get('country_id'):
                indonesia = self.env['res.country'].search([('code', '=', 'ID')], limit=1)
                if indonesia:
                    vals['country_id'] = indonesia.id

            country = self.env['res.country'].browse(vals['country_id'])

            if vals.get('phone'):
                vals['phone'] = self._auto_format_phone_dynamic(
                    vals['phone'],
                    country.phone_code
                )

        return super().create(vals_list)

    def write(self, vals):
        for record in self:
            # determine country (vals > existing record)
            country = None
            if vals.get('country_id'):
                country = self.env['res.country'].browse(vals['country_id'])
            else:
                country = record.country_id

            if 'phone' in vals and vals['phone']:
                vals['phone'] = record._auto_format_phone_dynamic(
                    vals['phone'],
                    country and country.phone_code
                )

        return super().write(vals)

    @api.constrains('phone')
    def _check_unique_phone(self):
        """Validasi unique phone dan format"""
        def count_digits(s):
            return len(re.findall(r'\d', s))

        def clean_phone_number(s):
            """Auto-correct: hapus whitespace di sekitar tanda -"""
            cleaned = re.sub(r'\s*-\s*', '-', s)
            return cleaned.strip()

        phone_pattern = re.compile(r'^[\+\d\-\(\)\s]+$')

        def plus_sign_valid(s):
            plus_count = s.count('+')
            if plus_count == 0:
                return True
            if plus_count == 1 and s.strip().startswith('+'):
                return True
            return False

        def dash_valid(s):
            """Tidak boleh ada - di awal/akhir, tidak boleh --, dan tidak boleh - tanpa angka di kiri/kanan."""
            if s.startswith('-') or s.endswith('-'):
                return False
            if '--' in s:
                return False
            for i, c in enumerate(s):
                if c == '-':
                    if i == 0 or i == len(s) - 1:
                        return False
                    if not (s[i-1].isdigit() and s[i+1].isdigit()):
                        return False
            return True

        for record in self:
            if record.phone:
                phone = clean_phone_number(record.phone)
                
                if not phone_pattern.match(phone):
                    raise ValidationError(_('Phone number may only contain numbers, spaces, "+", "(", ")", and "-". Invalid format: "%s"') % record.phone)
                if not plus_sign_valid(phone):
                    raise ValidationError(_('Phone number: "+" sign is only allowed at the beginning. Invalid format: "%s"') % record.phone)
                if not dash_valid(phone):
                    raise ValidationError(_('Phone number: "-" is only allowed between digits and not at the start/end or doubled. Invalid format: "%s"') % record.phone)
                if count_digits(phone) < 8:
                    raise ValidationError(_('Phone number must contain at least 8 digits.'))
            
                # Cek duplicate dengan POS config lain
                existing_pos_phone = self.search([
                    ('phone', '=', record.phone),
                    ('id', '!=', record.id)
                ])
                if existing_pos_phone:
                    pos_name = existing_pos_phone[0].name or 'Unknown POS'
                    raise ValidationError(_('Phone number "%s" is already used by POS "%s".') % (record.phone, pos_name))
                
                # Cek duplicate dengan res.partner
                existing_partner_phone = self.env['res.partner'].search([
                    ('phone', '=', record.phone)
                ])
                if existing_partner_phone:
                    partner_name = existing_partner_phone[0].name or 'Unknown Partner'
                    raise ValidationError(_('Phone number "%s" is already used by partner "%s".') % (record.phone, partner_name))
                
                # Cek duplicate dengan hr.employee work_phone
                existing_employee_phone = self.env['hr.employee'].search([
                    ('work_phone', '=', record.phone)
                ])
                if existing_employee_phone:
                    employee_name = existing_employee_phone[0].name or 'Unknown Employee'
                    raise ValidationError(_('Phone number "%s" is already used by employee "%s".') % (record.phone, employee_name))

    def format_currency(self, amount, currency=None):
        """Format amount sesuai currency Odoo (IDR/others)"""
        try:
            if not currency:
                currency = self.env.company.currency_id
                
            symbol = currency.symbol or ''
            currency_name = currency.name or ''
            
            # Untuk IDR/Rupiah, gunakan format Indonesia
            if currency_name in ['IDR'] or symbol in ['Rp', 'IDR']:
                # Format Indonesia: Rp. 1.000,00
                # 1000000.50 -> 1,000,000.50 -> 1.000.000,50 -> Rp. 1.000.000,50
                formatted_number = f"{amount:,.2f}"  # 1,000,000.50
                formatted_number = formatted_number.replace(",", "TEMP").replace(".", ",").replace("TEMP", ".")
                formatted = f"Rp. {formatted_number}"
            else:
                # Format internasional: $ 1,000.00
                formatted = f"{symbol} {amount:,.2f}"
            return formatted
        except Exception:
            return f"{symbol} {amount}"

    def use_coupon_code(self, *args, **kwargs):
        """Override to add validation before applying coupon"""
        code = args[0] if len(args) > 0 else kwargs.get('code')
        
        loyalty_card = self.env['loyalty.card'].search([('code', '=', code)], limit=1)
        if not loyalty_card:
            raise UserError('Invalid coupon code')
        
        program = loyalty_card.program_id

        today = fields.Date.context_today(self)
        if program.date_to and program.date_to < today:
            error_message = f"Coupon cannot be applied:\nPromo expired (End date: {program.date_to})"
            raise UserError(error_message)

        points_display_value = 0
        if loyalty_card.points_display:
            try:
                import re
                numbers = re.findall(r'\d+', loyalty_card.points_display)
                if numbers:
                    points_display_value = float(numbers[0])
                else:
                    points_display_value = 0
            except (ValueError, TypeError):
                points_display_value = 0

        if points_display_value <= 0:
            error_message = "Coupon cannot be applied:\nPromo sudah pernah digunakan"
            raise UserError(error_message)
        
        conditional_rules = program.rule_ids.filtered(lambda r: r.minimum_qty > 0 or r.minimum_amount > 0)
        
        if conditional_rules:
            rule = conditional_rules[0]
            
            total_qty, total_amount = self._get_current_order_totals()
            
            validation_errors = []
            
            if rule.minimum_qty and total_qty < rule.minimum_qty:
                validation_errors.append(f"Minimum {rule.minimum_qty} items required. Current: {int(total_qty)}")

            if rule.minimum_amount and total_amount < rule.minimum_amount:
                currency = self.currency_id or self.env.company.currency_id
                validation_errors.append(
                    f"Minimum purchase {self.format_currency(rule.minimum_amount, currency)} required. Current: {self.format_currency(total_amount, currency)}"
                )

            if validation_errors:
                error_message = 'Coupon cannot be applied:\n' + '\n'.join(validation_errors)
                raise UserError(error_message)

        result = super().use_coupon_code(*args, **kwargs)
        
        if isinstance(result, dict):
            result['program_date_to'] = program.date_to and program.date_to.strftime('%Y-%m-%d') or None
        
        return result
    
    def _get_current_order_totals(self):
        """Ambil total_qty dan amount_total dari context frontend"""
        total_qty = 0
        total_amount = 0

        try:
            context = self.env.context
            if 'amount_total' in context and 'total_qty' in context:
                total_qty = context['total_qty']
                total_amount = context['amount_total']
                return total_qty, total_amount

            if 'order_totals' in context:
                order_totals = context['order_totals']
                total_qty = order_totals.get('qty', 0)
                total_amount = order_totals.get('amount', 0)
                return total_qty, total_amount

        except Exception as e:
            _logger.error(f"Error extracting order totals: {e}")

        return total_qty, total_amount

    # nama POS gabole sama
    @api.constrains('name')
    def _check_unique_pos_name(self):
        for rec in self:
            if not rec.name:
                continue
            name_norm = rec.name.strip().casefold()
            candidates = self.with_context(force_company=False).search([('name', 'ilike', rec.name)])
            for c in candidates:
                if c.id == rec.id:
                    continue
                if c.name and c.name.strip().casefold() == name_norm:
                    raise ValidationError(_("POS Name '%s' is already used in another POS configuration (any company). Please use a unique name.") % rec.name)

    # kode POS gabole sama
    @api.constrains('pos_code')
    def _check_unique_pos_code(self):
        for rec in self:
            if not rec.pos_code:
                continue
            code_norm = rec.pos_code.strip().casefold()
            candidates = self.with_context(force_company=False).search([('pos_code', 'ilike', rec.pos_code)])
            for c in candidates:
                if c.id == rec.id:
                    continue
                if c.pos_code and c.pos_code.strip().casefold() == code_norm:
                    raise ValidationError(_("POS Code '%s' is already used in another POS configuration (any company). Please use a unique code.") % rec.pos_code)

    def _get_birthday_threshold_programs(self):
        """Get birthday programs with threshold settings"""
        LoyaltyProgram = self.env['loyalty.program']
        programs = LoyaltyProgram.search([
            ('reward_ids.has_birthday_reward', '=', True)
        ])
        
        result = {}
        for program in programs:
            for reward in program.reward_ids.filtered(lambda r: r.has_birthday_reward):
                result[reward.id] = {
                    'min_threshold': program.min_threshold_birthday,
                    'max_threshold': program.max_threshold_birthday,
                    'program_id': program.id,
                }
        
        return result