import logging

from odoo import api, fields, models, _
from odoo.exceptions import UserError, ValidationError

_logger = logging.getLogger(__name__)


class SaleOrder(models.Model):
    _inherit = 'sale.order'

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
        for order in self:
            codes = self.env['license.code'].search([
                ('sale_order_id', '=', order.id),
            ])
            order.license_code_ids = codes

    def _compute_license_code_count(self):
        for order in self:
            order.license_code_count = self.env['license.code'].search_count([
                ('sale_order_id', '=', order.id),
            ])

    def action_confirm(self):
        result = super().action_confirm()
        for order in self:
            for line in order.order_line:
                tmpl = line.product_id.product_tmpl_id
                if (
                    tmpl.is_license_product
                    and tmpl.license_generation_trigger == 'sale_order_confirm'
                ):
                    line._generate_license_codes()
        return result

    def action_cancel(self):
        result = super().action_cancel()
        for order in self:
            codes_to_cancel = self.env['license.code'].search([
                ('sale_order_id', '=', order.id),
                ('state', 'in', ['draft', 'generated', 'assigned']),
            ])
            if codes_to_cancel:
                codes_to_cancel.write({'state': 'cancelled'})
                for code in codes_to_cancel:
                    code.message_post(
                        body=_('License code cancelled because sale order %s was cancelled.', order.name),
                        subtype_xmlid='mail.mt_note',
                    )
        return result

    def action_view_license_codes(self):
        """Open license codes for this sale order."""
        self.ensure_one()
        action = self.env['ir.actions.act_window']._for_xml_id(
            'product_license_management.action_license_code'
        )
        action['domain'] = [('sale_order_id', '=', self.id)]
        action['context'] = {
            'default_sale_order_id': self.id,
            'default_partner_id': self.partner_id.id,
        }
        return action


class SaleOrderLine(models.Model):
    _inherit = 'sale.order.line'

    license_code_ids = fields.One2many(
        comodel_name='license.code',
        inverse_name='sale_order_line_id',
        string='License Codes',
        copy=False,
    )
    license_code_count = fields.Integer(
        string='# License Codes',
        compute='_compute_license_code_count',
    )
    license_codes_display = fields.Char(
        string='License Code(s)',
        compute='_compute_license_codes_display',
        store=False,
    )

    def _compute_license_code_count(self):
        for line in self:
            line.license_code_count = len(line.license_code_ids)

    @api.depends('license_code_ids', 'license_code_ids.name', 'license_code_ids.state')
    def _compute_license_codes_display(self):
        for line in self:
            active_codes = line.license_code_ids.filtered(
                lambda c: c.state not in ('cancelled', 'revoked')
            )
            line.license_codes_display = '\n'.join(active_codes.mapped('name')) if active_codes else ''

    def _generate_license_codes(self):
        """Generate license codes for this order line."""
        self.ensure_one()
        product = self.product_id
        tmpl = product.product_tmpl_id

        if not tmpl.is_license_product:
            return self.env['license.code']

        qty = self.product_uom_qty
        if qty != int(qty):
            raise ValidationError(
                _(
                    'Fractional quantities are not allowed for license products. '
                    'Line "%s" has quantity %s.',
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
                'No new license codes needed for line %s (existing=%d, qty=%d)',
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
        order = self.order_id
        partner = order.partner_id

        auto_activate = tmpl.license_auto_activate
        state = 'active' if auto_activate else 'assigned'

        created_codes = self.env['license.code']
        for _i in range(codes_to_create):
            code_str = scheme.generate_code(product, partner, self)
            vals = {
                'name': code_str,
                'product_id': product.id,
                'partner_id': partner.id,
                'sale_order_id': order.id,
                'sale_order_line_id': self.id,
                'company_id': order.company_id.id,
                'source': 'sale',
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
            'Generated %d license codes for sale order line %s (product: %s)',
            len(created_codes),
            self.id,
            tmpl.display_name,
        )
        return created_codes
