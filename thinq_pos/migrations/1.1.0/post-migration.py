from odoo import SUPERUSER_ID

def migrate(cr, version):
    """Ensure the boolean column exists when upgrading."""
    if not version:
        return

    cr.execute(
        """
        SELECT 1
        FROM information_schema.columns
        WHERE table_name = 'pos_config'
          AND column_name = 'pos_restrict_price_control_product'
        """
    )
    if not cr.fetchone():
        cr.execute(
            """
            ALTER TABLE pos_config
            ADD COLUMN pos_restrict_price_control_product boolean DEFAULT FALSE
            """
        )
        cr.execute(
            """
            UPDATE pos_config
            SET pos_restrict_price_control_product = FALSE
            WHERE pos_restrict_price_control_product IS NULL
            """
        )
