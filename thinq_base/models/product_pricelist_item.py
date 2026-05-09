from odoo import _, api, fields, models, tools
from odoo.tools import format_amount


class ProductPricelistItem(models.Model):
    _inherit = 'product.pricelist.item'

    extra_fee_type = fields.Selection(
        selection=[
            ('fixed', 'Fixed Price'),
            ('percentage', 'Percentage'),
        ],
        string="Extra Fee Type",
        default='fixed',
        required=True,
        help="Choose whether Extra Fee is a fixed amount or a percentage of the selected Based on price.",
    )

    def _get_extra_fee_label(self):
        self.ensure_one()
        if not self.price_surcharge:
            return ""

        if self.extra_fee_type == 'percentage':
            value = self._get_integer(abs(self.price_surcharge))
            if self.price_surcharge > 0:
                return _("+ %(amount)s %% extra fee", amount=value)
            return _("- %(amount)s %% rebate", amount=value)

        amount = format_amount(self.env, abs(self.price_surcharge), currency=self.currency_id)
        if self.price_surcharge > 0:
            return _("+ %(amount)s extra fee", amount=amount)
        return _("- %(amount)s rebate", amount=amount)

    @api.model
    def _cleanup_legacy_thinq_sale_pricelist_view(self):
        legacy_view = self.env.ref(
            'thinq_sale.product_pricelist_item_form_view_inherit_thinq_sale',
            raise_if_not_found=False,
        )
        if legacy_view:
            legacy_view.unlink()
        return True

    def _compute_price(self, product, quantity, uom, date, currency=None):
        self and self.ensure_one()
        if self.compute_price != 'formula' or self.extra_fee_type != 'percentage':
            return super()._compute_price(product, quantity, uom, date, currency=currency)

        product.ensure_one()
        uom.ensure_one()

        currency = currency or self.currency_id or self.env.company.currency_id
        currency.ensure_one()

        product_uom = product.uom_id
        if product_uom != uom:
            convert = lambda p: product_uom._compute_price(p, uom)
        else:
            convert = lambda p: p

        base_price = self._compute_base_price(product, quantity, uom, date, currency)
        price_limit = base_price
        discount = self.price_discount if self.base != 'standard_price' else -self.price_markup
        price = base_price - (base_price * (discount / 100))
        if self.price_round:
            price = tools.float_round(price, precision_rounding=self.price_round)

        if self.price_surcharge:
            price += base_price * (self.price_surcharge / 100)

        if self.price_min_margin:
            price = max(price, price_limit + convert(self.price_min_margin))

        if self.price_max_margin:
            price = min(price, price_limit + convert(self.price_max_margin))

        return price

    @api.depends(
        'compute_price', 'fixed_price', 'pricelist_id', 'percent_price', 'price_discount',
        'price_markup', 'price_surcharge', 'base', 'base_pricelist_id', 'extra_fee_type',
    )
    def _compute_price_label(self):
        super()._compute_price_label()
        for item in self.filtered(lambda rule: rule.compute_price == 'formula' and rule.extra_fee_type == 'percentage'):
            if item.base == 'pricelist' and item.base_pricelist_id:
                base_str = item.base_pricelist_id.display_name
            elif item.base == 'standard_price':
                base_str = _("product cost")
            else:
                base_str = _("sales price")

            discount_type, percentage = item._get_displayed_discount(item)
            item.price = _(
                "%(percentage)s %% %(discount_type)s on %(base)s %(extra)s",
                percentage=percentage,
                discount_type=discount_type,
                base=base_str,
                extra=item._get_extra_fee_label(),
            )

    @api.depends_context('lang')
    @api.depends(
        'base', 'compute_price', 'price_discount', 'price_markup', 'price_round',
        'price_surcharge', 'extra_fee_type',
    )
    def _compute_rule_tip(self):
        super()._compute_rule_tip()
        base_selection_vals = {elem[0]: elem[1] for elem in self._fields['base']._description_selection(self.env)}
        for item in self.filtered(lambda rule: rule.compute_price == 'formula' and rule.extra_fee_type == 'percentage'):
            base_amount = 100
            discount = item.price_discount if item.base != 'standard_price' else -item.price_markup
            discount_factor = (100 - discount) / 100
            discounted_price = base_amount * discount_factor
            if item.price_round:
                discounted_price = tools.float_round(discounted_price, precision_rounding=item.price_round)

            surcharge_amount = base_amount * (item.price_surcharge / 100)
            discount_type, displayed_discount = item._get_displayed_discount(item)

            item.rule_tip = _(
                "%(base)s with a %(discount)s %% %(discount_type)s and %(surcharge)s\n"
                "Example: %(amount)s * %(discount_charge)s + %(surcharge_amount)s -> %(total_amount)s",
                base=base_selection_vals[item.base],
                discount=displayed_discount,
                discount_type=discount_type,
                surcharge=item._get_extra_fee_label(),
                amount=format_amount(item.env, base_amount, currency=item.currency_id),
                discount_charge=discount_factor,
                surcharge_amount=format_amount(item.env, surcharge_amount, currency=item.currency_id),
                total_amount=format_amount(
                    item.env,
                    discounted_price + surcharge_amount,
                    currency=item.currency_id,
                ),
            )
