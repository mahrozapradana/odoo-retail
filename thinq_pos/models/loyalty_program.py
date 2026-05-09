from odoo import api, fields, models
from odoo.exceptions import ValidationError

class LoyaltyProgramInherit(models.Model):
    _inherit = 'loyalty.program'

    is_api = fields.Boolean('Used in API?', default=False)
    amount_from = fields.Monetary('Total Sales From')
    amount_to = fields.Monetary('Total Sales To')
    check_partner_birthday = fields.Boolean('Check Partner Birthday')
    
    # New fields untuk threshold
    min_threshold_birthday = fields.Integer(
        'Days Before Birthday',
        default=2,
        help='Number of days before birthday when promo becomes active (e.g., 2 means H-2)'
    )
    max_threshold_birthday = fields.Integer(
        'Days After Birthday', 
        default=2,
        help='Number of days after birthday when promo is still active (e.g., 2 means H+2)'
    )

    promotion_class_id = fields.Many2one(
        'pos.promotion.class',
        string='Promotion Class',
        help='Menunjukkan Kelas Promotion. Promosi dalam satu kelas yang sama dapat bersifat tiering. '
             'Promosi berbeda kelas tidak dapat digabung menjadi satu.'
    )    
    
    # @api.model
    # def _get_compatible_programs(self, order):
    #     # Override untuk memastikan hanya promosi dari kelas yang sama yang bisa digabung

    #     programs = super()._get_compatible_programs(order)
        
    #     # Jika order sudah memiliki program loyalty dengan promotion_class tertentu
    #     # hanya tampilkan program dengan kelas yang sama
    #     existing_programs = order.applied_coupon_ids.mapped('program_id')
    #     if existing_programs:
    #         existing_classes = existing_programs.mapped('promotion_class')
    #         # Filter hanya yang kelasnya sama
    #         if existing_classes:
    #             main_class = existing_classes[0]  # Ambil kelas pertama
    #             programs = programs.filtered(lambda p: p.promotion_class == main_class)
        
    #     return programs

    # Override field asli
    total_order_count = fields.Integer(
        "Total Order Count", 
        compute="_compute_total_order_count", 
        store=True,
    )

    has_birthday_reward = fields.Boolean(
        string='Has Birthday Reward',
        compute='_compute_has_birthday_reward',
        store=False
    )

    @api.depends('reward_ids.has_birthday_reward')
    def _compute_has_birthday_reward(self):
        for program in self:
            program.has_birthday_reward = any(
                reward.has_birthday_reward for reward in program.reward_ids
            )

    @api.onchange('check_partner_birthday')
    def _onchange_check_partner_birthday(self):
        if self.check_partner_birthday:
            for reward in self.reward_ids:
                reward.description = "Birthday Gift"
            # Set default threshold values if not set
            if not self.min_threshold_birthday:
                self.min_threshold_birthday = 2
            if not self.max_threshold_birthday:
                self.max_threshold_birthday = 2

    @api.model
    def get_birthday_threshold(self, program_id=None):
        """
        Fungsi helper untuk mendapatkan threshold birthday dari program
        Dipanggil dari JS untuk validasi birthday range
        
        Returns:
            dict: {'min_threshold': int, 'max_threshold': int}
        """
        if program_id:
            program = self.browse(program_id)
            return {
                'min_threshold': program.min_threshold_birthday or 0,
                'max_threshold': program.max_threshold_birthday or 0,
            }
        
        # Default values jika tidak ada program_id
        return {
            'min_threshold': 2,
            'max_threshold': 2,
        }

    @api.constrains('min_threshold_birthday', 'max_threshold_birthday')
    def _check_birthday_threshold(self):
        """Validasi threshold values"""
        for record in self:
            if record.check_partner_birthday:
                if record.min_threshold_birthday < 0:
                    raise ValidationError(_('Days Before Birthday cannot be negative'))
                if record.max_threshold_birthday < 0:
                    raise ValidationError(_('Days After Birthday cannot be negative'))
                # if record.min_threshold_birthday == 0 and record.max_threshold_birthday == 0:
                #     raise ValidationError(_('At least one threshold must be greater than 0'))

    @api.model
    def _load_pos_data_fields(self, config_id):
        """Load threshold fields ke POS"""
        fields = super()._load_pos_data_fields(config_id)
        fields.extend(['min_threshold_birthday', 'max_threshold_birthday'])
        return fields

    def _get_birthday_threshold(self):
        """Return birthday threshold settings"""
        self.ensure_one()
        return {
            'min': self.min_threshold_birthday,
            'max': self.max_threshold_birthday
        }