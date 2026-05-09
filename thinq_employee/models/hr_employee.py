from odoo import models, fields, api, _
from odoo.exceptions import ValidationError
import re
import logging
import secrets

_logger = logging.getLogger(__name__)

class HrEmployee(models.Model):
    _inherit = 'hr.employee'

    # Override work_phone untuk required dan STORE=True untuk prevent company sync
    work_phone = fields.Char(
        required=True, 
        help="Work phone number is required",
        store=True,
        related=False,
        compute=False  
    )
    
    # Override private_country_id dengan default Indonesia
    private_country_id = fields.Many2one(
        'res.country',
        string='Country',
        default=lambda self: self._get_default_country()
    )

    @api.onchange('company_id')
    def _onchange_company_id(self):
        """Override mencegah work_phone berubah saat ganti company"""
        # simpan sblm onchange
        current_work_phone = self.work_phone
        current_mobile_phone = self.mobile_phone
        
        # Panggil onchange standard (jika ada)
        res = super(HrEmployee, self)._onchange_company_id()
        
        # force restore work_phone dan mobile_phone ke nilai semula
        self.work_phone = current_work_phone
        self.mobile_phone = current_mobile_phone
        
        return res

    def generate_random_pin(self):
        digits = '123456789'
        existing_pins = set(self.search([]).mapped('pin'))
        pin = ''
        while not pin or pin in existing_pins:
            pin = ''.join(secrets.choice(digits) for _ in range(4))
        self.pin = pin

    def send_email_pin(self):
        self.ensure_one()
        template = self.env.ref('thinq_employee.mail_template_employee_pin')
        rendered = template._generate_template(
            [self.id],
            ['subject', 'body_html', 'email_from', 'email_to'],
            find_or_create_partners=False
        )[self.id]
        mail = self.env['mail.mail'].create({
            'subject': rendered.get('subject'),
            'body_html': rendered.get('body_html'),
            'email_from': rendered.get('email_from'),
            'email_to': rendered.get('email_to'),
            'auto_delete': False,  # optional
        })
        mail.send()
        self.message_post(
            body=f"PIN has been sent to {rendered.get('email_to')}.",
            message_type="comment",
            subtype_xmlid="mail.mt_note",
        )

    def _get_default_country(self):
        """Set default country to Indonesia"""
        indonesia = self.env['res.country'].search([('code', '=', 'ID')], limit=1)
        return indonesia.id if indonesia else False

    @api.model
    def default_get(self, fields_list):
        """Override default_get untuk memastikan Indonesia terpilih sebagai default country"""
        res = super().default_get(fields_list)
        if 'private_country_id' in fields_list and not res.get('private_country_id'):
            indonesia = self.env['res.country'].search([('code', '=', 'ID')], limit=1)
            if indonesia:
                res['private_country_id'] = indonesia.id
        return res

    def _get_employee_country_code(self):
        """
            Return the phone code to use for this employee.
            Priority:
            1. private_country_id
            2. country_id
            3. user_id.country_id
            4. user_id.partner_id.country_id
        """
        country = (
            self.private_country_id
            or self.country_id
            or (self.user_id.country_id if self.user_id else None)
            or (self.user_id.partner_id.country_id if self.user_id and self.user_id.partner_id else None)
        )
        return str(country.phone_code) if country and country.phone_code else None

    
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
    
    def _auto_format_phone_dynamic(self, phone, country_code=None):
        """
            Fully dynamic phone formatting based on employee country code.
            Result format: +<country_code><number> (no spaces, no dashes)
        """
        if not phone:
            return phone

        # Resolve country code
        country_code = country_code or self._get_employee_country_code()
        if not country_code:
            return phone

        # Clean phone (remove spaces, dashes)
        phone = phone.strip().replace(' ', '').replace('-', '')

        # Hilangkan semua karakter kecuali digits dan leading +
        phone_digits = re.sub(r'\D', '', phone)
        has_plus = phone.startswith('+')

        if has_plus:
            all_codes = self.env['res.country'].sudo().search([]).mapped('phone_code')
            all_codes = sorted([str(c) for c in all_codes], key=lambda x: -len(x)) # convert to str and sort by length

            for code in all_codes:
                if phone_digits.startswith(code):
                    phone_digits = phone_digits[len(code):] # remove old code
                    break

        # Jika diawali 0, hapus 0
        if phone_digits.startswith('0'):
            phone_digits = phone_digits[1:]

        # Tambahkan +<country_code> baru di depan
        return f'+{country_code}{phone_digits}'


    @api.onchange('work_phone', 'private_country_id', 'country_id')
    def _onchange_work_phone(self):
        if not self.work_phone:
            return

        country = self.private_country_id or self.country_id
        if not country:
            return

        if country.code == 'ID':
            # UI display formatting (Indonesia only)
            self.work_phone = self._format_phone_display_id(self.work_phone)
        else:
            self.work_phone = self._auto_format_phone_dynamic(
                self.work_phone, country.phone_code
            )


    @api.onchange('mobile_phone', 'private_country_id', 'country_id')
    def _onchange_mobile_phone(self):
        if not self.mobile_phone:
            return

        country = self.private_country_id or self.country_id
        if not country:
            return

        if country.code == 'ID':
            # UI display formatting (Indonesia only)
            self.mobile_phone = self._format_phone_display_id(self.mobile_phone)
        else:
            self.mobile_phone = self._auto_format_phone_dynamic(
                self.mobile_phone, country.phone_code
            )


    @api.constrains('work_phone')
    def _check_work_phone_required(self):
        """Memastikan work_phone field wajib diisi"""
        for record in self:
            if not record.work_phone or not record.work_phone.strip():
                raise ValidationError(_('Work phone number is required and cannot be empty.'))

    def _normalize_phone(self, phone, country_code=None):
        """Normalisasi nomor telepon agar format berbeda tetap dianggap sama."""
        if not phone:
            return ''
        
        phone = phone.strip()
        digits = re.sub(r'[^\d+]', '', phone)

        # If no country_code is provided, try to get it dynamically
        if not country_code:
            country_code = self._get_employee_country_code()

        # Remove leading + if exists
        if digits.startswith('+'):
            digits = digits.lstrip('+')
            if country_code and digits.startswith(str(country_code)):
                digits = digits[len(str(country_code)):]

        # Remove leading zeros
        digits = digits.lstrip('0')

        # Prepend country code if available
        return f'+{country_code}{digits}' if country_code else digits


    def _check_unique_employee_phone_mobile(self, vals, exclude_ids=None):
        """Cek duplikat phone/mobile di res.partner dan hr.employee dengan normalisasi."""
        if self.env.context.get('skip_phone_validation'):
            return

        phone = vals.get('work_phone')
        mobile = vals.get('mobile_phone')
        employee_name = vals.get('name', '')

        # Get dynamic country code from vals if available
        country_code = None
        if hasattr(self, '_get_employee_country_code'):
            country_code = self._get_employee_country_code()
        normalized_phone = self._normalize_phone(phone, country_code) if phone else None
        normalized_mobile = self._normalize_phone(mobile, country_code) if mobile else None

        if exclude_ids is None:
            exclude_ids = []

        # Cek di res.partner (exclude partner yang terkait dengan employee yang di-exclude)
        if normalized_phone:
            # Dapatkan nama employee yang di-exclude untuk skip partner dengan nama yang sama
            excluded_names = []
            if exclude_ids:
                excluded_employees = self.env['hr.employee'].browse(exclude_ids)
                excluded_names = [emp.name for emp in excluded_employees if emp.name]
            
            # Jika sedang create dan ada nama, tambahkan ke excluded_names
            if employee_name:
                excluded_names.append(employee_name)
            
            partners = self.env['res.partner'].search([
                ('phone', '!=', False),
                ('name', 'not in', excluded_names)
            ])
            for partner in partners:
                if self._normalize_phone(partner.phone, country_code) == normalized_phone:
                    raise ValidationError(f'Nomor telepon "{phone}" sudah digunakan di contact "{partner.name}".')

        if normalized_mobile:
            # Dapatkan nama employee yang di-exclude
            excluded_names = []
            if exclude_ids:
                excluded_employees = self.env['hr.employee'].browse(exclude_ids)
                excluded_names = [emp.name for emp in excluded_employees if emp.name]
            
            # Jika sedang create dan ada nama, tambahkan ke excluded_names
            if employee_name:
                excluded_names.append(employee_name)
            
            partners = self.env['res.partner'].search([
                ('mobile', '!=', False),
                ('name', 'not in', excluded_names)
            ])
            for partner in partners:
                if self._normalize_phone(partner.mobile, country_code) == normalized_mobile:
                    raise ValidationError(f'Nomor mobile "{mobile}" sudah digunakan di contact "{partner.name}".')

        # Cek di hr.employee (exclude diri sendiri dan employee dengan nama yang sama)
        if normalized_phone:
            domain = [
                ('work_phone', '!=', False),
                ('id', 'not in', exclude_ids)
            ]
            # Jika sedang create dan ada nama, exclude employee dengan nama yang sama
            if employee_name:
                domain.append(('name', '!=', employee_name))
            
            employees = self.env['hr.employee'].search(domain)
            for employee in employees:
                if self._normalize_phone(employee.work_phone, country_code) == normalized_phone:
                    raise ValidationError(f'Nomor telepon "{phone}" sudah digunakan di employee "{employee.name}".')

        if normalized_mobile:
            domain = [
                ('mobile_phone', '!=', False),
                ('id', 'not in', exclude_ids)
            ]
            # Jika sedang create dan ada nama, exclude employee dengan nama yang sama
            if employee_name:
                domain.append(('name', '!=', employee_name))
            
            employees = self.env['hr.employee'].search(domain)
            for employee in employees:
                if self._normalize_phone(employee.mobile_phone, country_code) == normalized_mobile:
                    raise ValidationError(f'Nomor mobile "{mobile}" sudah digunakan di employee "{employee.name}".')

    def _find_related_partner(self):
        """Finds the related partner by matching the employee's name."""
        self.ensure_one()
        # cari nama partner dengan nama yang sama persis
        return self.env['res.partner'].search([('name', '=', self.name)], limit=1)

    @api.model_create_multi
    def create(self, vals_list):    
        # Auto-format phone numbers dan set default country sebelum validation
        for vals in vals_list:
            if 'work_phone' in vals and vals['work_phone']:
                vals['work_phone'] = self._auto_format_phone_dynamic(vals['work_phone'])
            if 'mobile_phone' in vals and vals['mobile_phone']:
                vals['mobile_phone'] = self._auto_format_phone_dynamic(vals['mobile_phone'])
            
            # Set default country ke Indonesia jika belum ada
            if 'private_country_id' not in vals or not vals.get('private_country_id'):
                indonesia = self.env['res.country'].search([('code', '=', 'ID')], limit=1)
                if indonesia:
                    vals['private_country_id'] = indonesia.id
            
            # Validasi duplikat sebelum create
            self._check_unique_employee_phone_mobile(vals, exclude_ids=[])
            
        # Create employee dengan context khusus untuk skip validasi di partner
        employees = super(HrEmployee, self.with_context(skip_phone_validation=True)).create(vals_list)
        
        for employee, vals in zip(employees, vals_list):
            partner = employee._find_related_partner()
            if partner:
                partner_vals = {}
                if 'work_phone' in vals:
                    partner_vals['phone'] = vals['work_phone']
                if 'mobile_phone' in vals:
                    partner_vals['mobile'] = vals['mobile_phone']
                if 'birthday' in vals:
                    partner_vals['birthday'] = vals['birthday']
                if 'private_country_id' in vals:
                    partner_vals['country_id'] = vals['private_country_id']
                if partner_vals:
                    partner.with_context(
                        skip_employee_sync=True,
                        sync_from_employee=True,
                        skip_ktp_validation=True,
                        skip_phone_validation=True  # Skip validasi phone di partner
                    ).sudo().write(partner_vals)
        return employees

    def write(self, vals):
        # Resolve country code FIRST (from vals, not self)
        country_code = None
        if 'private_country_id' in vals:
            country = self.env['res.country'].browse(vals['private_country_id'])
            country_code = country.phone_code
        elif 'country_id' in vals:
            country = self.env['res.country'].browse(vals['country_id'])
            country_code = country.phone_code
        else:
            country_code = self._get_employee_country_code()

        country_code = str(country_code) if country_code else None
        
        # Auto-format phones using the SAME country_code
        if 'work_phone' in vals and vals['work_phone']:
            vals['work_phone'] = self._auto_format_phone_dynamic(
                vals['work_phone'], country_code
            )

        if 'mobile_phone' in vals and vals['mobile_phone']:
            vals['mobile_phone'] = self._auto_format_phone_dynamic(
                vals['mobile_phone'], country_code
            )

        # Hanya lakukan validation jika ada perubahan phone/mobile
        needs_validation = False
        if 'work_phone' in vals:
            for employee in self:
                if employee.work_phone != vals['work_phone']:
                    needs_validation = True
                    break
        if 'mobile_phone' in vals and not needs_validation:
            for employee in self:
                if employee.mobile_phone != vals['mobile_phone']:
                    needs_validation = True
                    break
        
        if needs_validation:
            # Pass semua IDs yang sedang di-update untuk di-exclude dari pengecekan
            self._check_unique_employee_phone_mobile(vals, exclude_ids=self.ids)
    
        # Write dengan context untuk skip validasi di partner
        result = super(HrEmployee, self.with_context(skip_phone_validation=True)).write(vals)
        
        # Sync ke partner jika ada perubahan (bukan dari preserve company change)
        fields_to_sync = ['work_phone', 'mobile_phone', 'birthday', 'private_country_id']
        # Hanya sync jika bukan perubahan company_id saja
        should_sync = any(field in vals for field in fields_to_sync)
        
        if should_sync:
            for employee in self:
                partner = employee._find_related_partner()
                
                if partner:
                    partner_vals = {}
                    
                    if 'work_phone' in vals:
                        partner_vals['phone'] = vals['work_phone']
                    
                    if 'mobile_phone' in vals:
                        partner_vals['mobile'] = vals['mobile_phone']

                    if 'birthday' in vals:
                        partner_vals['birthday'] = vals['birthday']
                    
                    if 'private_country_id' in vals:
                        partner_vals['country_id'] = vals['private_country_id']
                    
                    if partner_vals:
                        partner.with_context(
                            sync_from_employee=True,
                            skip_ktp_validation=True,
                            skip_phone_validation=True
                        ).sudo().write(partner_vals)
        
        return result