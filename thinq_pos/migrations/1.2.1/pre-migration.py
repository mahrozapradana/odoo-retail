import logging

_logger = logging.getLogger(__name__)

def migrate(cr, version):
    """
    Pre-migration script to clean up problematic selection records
    that cause 'Char object has no attribute ondelete' error.
    """
    _logger.info("Starting PRE-migration cleanup for thinq_pos version 1.2.1")
    
    # Step 1: Delete all selection records for ocular_dominance field
    _logger.info("Cleaning up ir.model.fields.selection records for ocular_dominance...")
    cr.execute("""
        DELETE FROM ir_model_fields_selection 
        WHERE field_id IN (
            SELECT id FROM ir_model_fields 
            WHERE model = 'pos.order.refraction' 
            AND name LIKE '%ocular_dominance%'
        );
    """)
    _logger.info(f"Deleted {cr.rowcount} selection records from ir_model_fields_selection")
    
    # Step 2: Delete corresponding ir.model.data records
    _logger.info("Cleaning up ir.model.data records for ocular_dominance selections...")
    cr.execute("""
        DELETE FROM ir_model_data 
        WHERE module = 'thinq_pos' 
        AND model = 'ir.model.fields.selection'
        AND name LIKE '%ocular_dominance%';
    """)
    _logger.info(f"Deleted {cr.rowcount} ir.model.data records")
    
    # Step 3: Clean up any orphaned field records
    _logger.info("Cleaning up orphaned field records...")
    cr.execute("""
        DELETE FROM ir_model_data 
        WHERE module = 'thinq_pos' 
        AND model = 'ir.model.fields'
        AND name LIKE '%ocular_dominance%';
    """)
    _logger.info(f"Deleted {cr.rowcount} orphaned field records from ir.model.data")
    
    # Step 4: Clean up any display fields that might cause issues
    _logger.info("Cleaning up display field records...")
    field_patterns = [
        '%vitrum_spher_display%',
        '%vitrum_cylndr_display%', 
        '%add_display%',
        '%npd%'
    ]
    
    for pattern in field_patterns:
        cr.execute("""
            DELETE FROM ir_model_data 
            WHERE module = 'thinq_pos' 
            AND model = 'ir.model.fields'
            AND name LIKE %s;
        """, (pattern,))
        if cr.rowcount > 0:
            _logger.info(f"Deleted {cr.rowcount} records matching pattern: {pattern}")
    
    _logger.info("PRE-migration cleanup completed successfully")