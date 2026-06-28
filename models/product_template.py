from datetime import date
from dateutil.relativedelta import relativedelta

from odoo import api, fields, models, _
from odoo.exceptions import ValidationError


class ProductTemplate(models.Model):
    _inherit = 'product.template'

    is_license_product = fields.Boolean(
        string='Is License Product',
        default=False,
        tracking=True,
    )
    license_code_scheme_id = fields.Many2one(
        comodel_name='license.code.scheme',
        string='License Code Scheme',
        domain="[('company_id', 'in', [company_id, False])]",
    )
    license_expiration_type = fields.Selection(
        selection=[
            ('none', 'No Expiration'),
            ('relative', 'Relative Duration'),
            ('fixed', 'Fixed Date'),
        ],
        string='Expiration Type',
        default='none',
    )
    license_duration_value = fields.Integer(
        string='Duration',
        default=1,
    )
    license_duration_unit = fields.Selection(
        selection=[
            ('days', 'Days'),
            ('months', 'Months'),
            ('years', 'Years'),
        ],
        string='Duration Unit',
        default='years',
    )
    license_fixed_expiration_date = fields.Date(
        string='Fixed Expiration Date',
    )
    license_generation_trigger = fields.Selection(
        selection=[
            ('sale_order_confirm', 'On Sale Order Confirmation'),
            ('invoice_posted', 'On Invoice Posted'),
            ('invoice_paid', 'On Invoice Paid'),
            ('manual', 'Manual'),
        ],
        string='Generation Trigger',
        default='sale_order_confirm',
    )
    license_auto_activate = fields.Boolean(
        string='Auto-Activate License',
        default=False,
    )
    license_count = fields.Integer(
        string='License Codes',
        compute='_compute_license_count',
    )
    license_notes = fields.Text(
        string='License Notes',
    )

    def _compute_license_count(self):
        for tmpl in self:
            tmpl.license_count = self.env['license.code'].search_count([
                ('product_tmpl_id', '=', tmpl.id),
            ])

    @api.onchange('is_license_product')
    def _onchange_is_license_product(self):
        if self.is_license_product:
            self.type = 'service'

    @api.constrains(
        'is_license_product',
        'license_expiration_type',
        'license_duration_value',
        'license_duration_unit',
        'license_fixed_expiration_date',
    )
    def _check_expiration_config(self):
        for tmpl in self:
            if not tmpl.is_license_product:
                continue
            if tmpl.license_expiration_type == 'relative':
                if tmpl.license_duration_value and tmpl.license_duration_value <= 0:
                    raise ValidationError(
                        _('License duration value must be greater than 0 for relative expiration.')
                    )
            elif tmpl.license_expiration_type == 'fixed':
                if (
                    tmpl.license_fixed_expiration_date
                    and tmpl.license_fixed_expiration_date < date.today()
                ):
                    raise ValidationError(
                        _('The fixed expiration date must be in the future.')
                    )

    def _compute_expiration_date(self):
        """
        Return a computed expiration date based on the license expiration type.
        Returns None if expiration type is 'none'.
        """
        self.ensure_one()
        if self.license_expiration_type == 'none':
            return None
        if self.license_expiration_type == 'fixed':
            return self.license_fixed_expiration_date
        if self.license_expiration_type == 'relative':
            today = date.today()
            value = self.license_duration_value or 1
            unit = self.license_duration_unit or 'years'
            if unit == 'days':
                return today + relativedelta(days=value)
            elif unit == 'months':
                return today + relativedelta(months=value)
            elif unit == 'years':
                return today + relativedelta(years=value)
        return None

    def action_view_license_codes(self):
        """Open license codes filtered for this product template."""
        self.ensure_one()
        action = self.env['ir.actions.act_window']._for_xml_id(
            'product_license_management.action_license_code'
        )
        action['domain'] = [('product_tmpl_id', '=', self.id)]
        action['context'] = {
            'default_product_id': self.product_variant_ids[:1].id,
        }
        return action
