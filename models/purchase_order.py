import logging

from odoo import api, fields, models, _

_logger = logging.getLogger(__name__)


class PurchaseOrder(models.Model):
    _inherit = 'purchase.order'

    license_code_count = fields.Integer(
        string='# License Codes',
        compute='_compute_license_code_count',
    )

    def _compute_license_code_count(self):
        for order in self:
            order.license_code_count = self.env['license.code'].search_count([
                ('purchase_order_id', '=', order.id),
            ])

    def action_view_license_codes(self):
        """Open license codes linked to this purchase order."""
        self.ensure_one()
        action = self.env['ir.actions.act_window']._for_xml_id(
            'product_license_management.action_license_code'
        )
        action['domain'] = [('purchase_order_id', '=', self.id)]
        action['context'] = {
            'default_purchase_order_id': self.id,
            'default_partner_id': self.partner_id.id,
            'default_source': 'manual',
        }
        return action


class PurchaseOrderLine(models.Model):
    _inherit = 'purchase.order.line'

    license_code_ids = fields.One2many(
        comodel_name='license.code',
        inverse_name='purchase_order_line_id',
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
