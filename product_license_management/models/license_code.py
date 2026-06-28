import logging
from datetime import datetime

from odoo import api, fields, models, _
from odoo.exceptions import UserError, ValidationError

_logger = logging.getLogger(__name__)


class LicenseCode(models.Model):
    _name = 'license.code'
    _description = 'License Code'
    _rec_name = 'name'
    _order = 'create_date desc'
    _inherit = ['mail.thread', 'mail.activity.mixin']
    _check_company_auto = True

    name = fields.Char(
        string='License Code',
        required=True,
        copy=False,
        readonly=True,
        index=True,
    )
    product_id = fields.Many2one(
        comodel_name='product.product',
        string='Product Variant',
        ondelete='restrict',
    )
    product_tmpl_id = fields.Many2one(
        comodel_name='product.template',
        string='Product',
        related='product_id.product_tmpl_id',
        store=True,
        readonly=True,
    )
    partner_id = fields.Many2one(
        comodel_name='res.partner',
        string='Customer',
        ondelete='restrict',
        tracking=True,
    )
    commercial_partner_id = fields.Many2one(
        comodel_name='res.partner',
        string='Commercial Partner',
        related='partner_id.commercial_partner_id',
        store=True,
        readonly=True,
    )
    sale_order_id = fields.Many2one(
        comodel_name='sale.order',
        string='Sales Order',
        ondelete='set null',
        copy=False,
    )
    sale_order_line_id = fields.Many2one(
        comodel_name='sale.order.line',
        string='Sales Order Line',
        ondelete='set null',
        copy=False,
    )
    purchase_order_id = fields.Many2one(
        comodel_name='purchase.order',
        string='Purchase Order',
        ondelete='set null',
        copy=False,
    )
    purchase_order_line_id = fields.Many2one(
        comodel_name='purchase.order.line',
        string='Purchase Order Line',
        ondelete='set null',
        copy=False,
    )
    invoice_id = fields.Many2one(
        comodel_name='account.move',
        string='Invoice',
        ondelete='set null',
        copy=False,
    )
    invoice_line_id = fields.Many2one(
        comodel_name='account.move.line',
        string='Invoice Line',
        ondelete='set null',
        copy=False,
    )
    company_id = fields.Many2one(
        comodel_name='res.company',
        string='Company',
        default=lambda self: self.env.company,
    )
    currency_id = fields.Many2one(
        comodel_name='res.currency',
        string='Currency',
        related='company_id.currency_id',
        readonly=True,
    )
    state = fields.Selection(
        selection=[
            ('draft', 'Draft'),
            ('generated', 'Generated'),
            ('assigned', 'Assigned'),
            ('active', 'Active'),
            ('expired', 'Expired'),
            ('revoked', 'Revoked'),
            ('cancelled', 'Cancelled'),
        ],
        string='Status',
        default='draft',
        tracking=True,
    )
    generated_date = fields.Datetime(
        string='Generated Date',
        readonly=True,
        copy=False,
    )
    activation_date = fields.Datetime(
        string='Activation Date',
        readonly=True,
        copy=False,
        tracking=True,
    )
    expiration_date = fields.Date(
        string='Expiration Date',
        tracking=True,
    )
    revoked_date = fields.Datetime(
        string='Revoked Date',
        readonly=True,
        copy=False,
    )
    revoked_reason = fields.Text(
        string='Revocation Reason',
    )
    source = fields.Selection(
        selection=[
            ('sale', 'Sale'),
            ('invoice', 'Invoice'),
            ('manual', 'Manual'),
            ('import', 'Import'),
        ],
        string='Source',
        default='manual',
    )
    note = fields.Text(
        string='Internal Notes',
    )
    active = fields.Boolean(
        string='Active',
        default=True,
    )

    _name_company_uniq = models.Constraint(
        'UNIQUE(name, company_id)',
        'License code must be unique per company.',
    )

    def _compute_display_name(self):
        for record in self:
            record.display_name = record.name or _('New License Code')

    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            if vals.get('name') and vals.get('state', 'draft') == 'draft':
                vals['state'] = 'generated'
                if not vals.get('generated_date'):
                    vals['generated_date'] = fields.Datetime.now()
        records = super().create(vals_list)
        return records

    @api.constrains('product_id')
    def _check_product_is_license(self):
        for record in self:
            if record.product_id and not record.product_id.product_tmpl_id.is_license_product:
                raise ValidationError(
                    _(
                        'Product "%s" is not a license product. '
                        'Please enable "Is License Product" on the product.',
                        record.product_id.display_name,
                    )
                )

    def action_activate(self):
        """Activate the license code."""
        for record in self:
            if record.state not in ('generated', 'assigned'):
                raise UserError(
                    _('Only Generated or Assigned license codes can be activated.')
                )
            record.write({
                'state': 'active',
                'activation_date': fields.Datetime.now(),
            })
            record.message_post(
                body=_('License code activated.'),
                subtype_xmlid='mail.mt_note',
            )
        return True

    def action_revoke(self):
        """Revoke the license code."""
        for record in self:
            if record.state not in ('active', 'assigned', 'generated'):
                raise UserError(
                    _('Only Active, Assigned or Generated license codes can be revoked.')
                )
            record.write({
                'state': 'revoked',
                'revoked_date': fields.Datetime.now(),
            })
            record.message_post(
                body=_('License code revoked.'),
                subtype_xmlid='mail.mt_note',
            )
        return True

    def action_cancel(self):
        """Cancel the license code."""
        for record in self:
            if record.state == 'active':
                raise UserError(
                    _('Active license codes cannot be cancelled directly. Revoke them first.')
                )
            record.write({'state': 'cancelled'})
            record.message_post(
                body=_('License code cancelled.'),
                subtype_xmlid='mail.mt_note',
            )
        return True

    def action_reset_generated(self):
        """Reset to generated state (manager only)."""
        if not self.env.user.has_group('product_license_management.group_license_manager'):
            raise UserError(
                _('Only License Managers can reset license codes.')
            )
        for record in self:
            record.write({
                'state': 'generated',
                'activation_date': False,
                'revoked_date': False,
                'revoked_reason': False,
            })
            record.message_post(
                body=_('License code reset to Generated state.'),
                subtype_xmlid='mail.mt_note',
            )
        return True

    @api.model
    def _cron_expire_license_codes(self):
        """Scheduled action: set expired codes to 'expired' state."""
        today = fields.Date.today()
        expired_codes = self.search([
            ('state', 'in', ['active', 'assigned', 'generated']),
            ('expiration_date', '<', today),
            ('expiration_date', '!=', False),
        ])
        if expired_codes:
            _logger.info(
                'Expiring %d license codes with expiration_date < %s',
                len(expired_codes),
                today,
            )
            for code in expired_codes:
                code.write({'state': 'expired'})
                code.message_post(
                    body=_('License code automatically expired (expiration date: %s).', code.expiration_date),
                    subtype_xmlid='mail.mt_note',
                )
        return True
