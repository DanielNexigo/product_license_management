import logging

from odoo import api, fields, models, _
from odoo.exceptions import UserError, ValidationError

_logger = logging.getLogger(__name__)


class AccountMove(models.Model):
    _inherit = 'account.move'

    license_code_ids = fields.Many2many(
        comodel_name='license.code',
        string='License Codes',
        compute='_compute_license_code_ids',
    )
    license_code_count = fields.Integer(
        string='# License Codes',
        compute='_compute_license_code_count',
    )

    def _compute_license_code_ids(self):
        for move in self:
            codes = self.env['license.code'].search([
                ('invoice_id', '=', move.id),
            ])
            move.license_code_ids = codes

    def _compute_license_code_count(self):
        for move in self:
            move.license_code_count = self.env['license.code'].search_count([
                ('invoice_id', '=', move.id),
            ])

    def action_post(self):
        result = super().action_post()
        for move in self:
            if move.move_type not in ('out_invoice', 'out_refund'):
                continue
            for line in move.invoice_line_ids:
                if not line.product_id:
                    continue
                tmpl = line.product_id.product_tmpl_id
                if (
                    tmpl.is_license_product
                    and tmpl.license_generation_trigger == 'invoice_posted'
                ):
                    line._generate_license_codes_from_invoice()
        return result

    def write(self, vals):
        """Detect payment_state changes to trigger license code generation."""
        old_payment_states = {}
        if 'payment_state' in vals:
            for move in self:
                old_payment_states[move.id] = move.payment_state

        result = super().write(vals)

        if 'payment_state' in vals:
            new_payment_state = vals['payment_state']
            if new_payment_state in ('paid', 'in_payment'):
                for move in self:
                    old_state = old_payment_states.get(move.id)
                    if old_state == new_payment_state:
                        # No change, skip
                        continue
                    if move.move_type not in ('out_invoice', 'out_refund'):
                        continue
                    for line in move.invoice_line_ids:
                        if not line.product_id:
                            continue
                        tmpl = line.product_id.product_tmpl_id
                        if (
                            tmpl.is_license_product
                            and tmpl.license_generation_trigger == 'invoice_paid'
                        ):
                            line._generate_license_codes_from_invoice()

        return result

    def action_view_license_codes(self):
        """Open license codes for this invoice."""
        self.ensure_one()
        action = self.env['ir.actions.act_window']._for_xml_id(
            'product_license_management.action_license_code'
        )
        action['domain'] = [('invoice_id', '=', self.id)]
        action['context'] = {
            'default_invoice_id': self.id,
            'default_partner_id': self.partner_id.id,
        }
        return action


class AccountMoveLine(models.Model):
    _inherit = 'account.move.line'

    license_code_ids = fields.One2many(
        comodel_name='license.code',
        inverse_name='invoice_line_id',
        string='License Codes',
        copy=False,
    )

    def _generate_license_codes_from_invoice(self):
        """Generate license codes from an invoice line."""
        self.ensure_one()
        product = self.product_id
        tmpl = product.product_tmpl_id

        if not tmpl.is_license_product:
            return self.env['license.code']

        move = self.move_id
        qty = self.quantity
        if qty != int(qty):
            raise ValidationError(
                _(
                    'Fractional quantities are not allowed for license products. '
                    'Invoice line "%s" has quantity %s.',
                    self.name,
                    qty,
                )
            )
        qty = int(qty)

        existing_count = len(
            self.license_code_ids.filtered(lambda c: c.state != 'cancelled')
        )
        codes_to_create = qty - existing_count

        if codes_to_create <= 0:
            _logger.info(
                'No new license codes needed for invoice line %s (existing=%d, qty=%d)',
                self.id,
                existing_count,
                qty,
            )
            return self.env['license.code']

        scheme = tmpl.license_code_scheme_id
        if not scheme:
            raise UserError(
                _(
                    'No license code scheme configured for product "%s". '
                    'Please set a License Code Scheme on the product.',
                    tmpl.display_name,
                )
            )

        expiration_date = tmpl._compute_expiration_date()
        partner = move.partner_id

        auto_activate = tmpl.license_auto_activate
        state = 'active' if auto_activate else 'assigned'

        created_codes = self.env['license.code']
        for _i in range(codes_to_create):
            code_str = scheme.generate_code(product, partner, self)
            vals = {
                'name': code_str,
                'product_id': product.id,
                'partner_id': partner.id,
                'invoice_id': move.id,
                'invoice_line_id': self.id,
                'company_id': move.company_id.id,
                'source': 'invoice',
                'state': state,
                'generated_date': fields.Datetime.now(),
            }
            if auto_activate:
                vals['activation_date'] = fields.Datetime.now()
            if expiration_date:
                vals['expiration_date'] = expiration_date
            code = self.env['license.code'].create(vals)
            created_codes |= code

        _logger.info(
            'Generated %d license codes from invoice line %s (product: %s)',
            len(created_codes),
            self.id,
            tmpl.display_name,
        )
        return created_codes
