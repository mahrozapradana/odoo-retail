import logging
from odoo import models

_logger = logging.getLogger(__name__)

class PosSession(models.Model):
    _inherit = 'pos.session'

    def _loader_params_loyalty_reward(self):
        result = super()._loader_params_loyalty_reward()
        result['search_params']['fields'].extend([
            'has_birthday_reward'
        ])
        return result

    def _get_pos_ui_loyalty_reward(self, params):
        rewards = super()._get_pos_ui_loyalty_reward(params)
        
        # Add birthday threshold info from program
        LoyaltyProgram = self.env['loyalty.program']
        
        for reward in rewards:
            if reward.get('has_birthday_reward'):
                program = LoyaltyProgram.browse(reward['program_id'])
                if program:
                    reward['birthday_threshold'] = {
                        'min_threshold': program.min_threshold_birthday,
                        'max_threshold': program.max_threshold_birthday,
                    }
                    _logger.info('🎂 Reward %s birthday threshold: %s', reward['id'], reward['birthday_threshold'])
        
        return rewards