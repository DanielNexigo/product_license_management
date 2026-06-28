from odoo import api, fields, models


class ProductProduct(models.Model):
    _inherit = 'product.product'

    license_count = fields.Integer(
        string='License Codes',
        compute='_compute_license_count',
    )

    def _compute_license_count(self):
        for product in self:
            product.license_count = self.env['license.code'].search_count([
                ('product_id', '=', product.id),
            ])

    def action_view_license_codes(self):
        """Open license codes filtered for this product variant."""
        self.ensure_one()
        action = self.env['ir.actions.act_window']._for_xml_id(
            'product_license_management.action_license_code'
        )
        action['domain'] = [('product_id', '=', self.id)]
        action['context'] = {
            'default_product_id': self.id,
        }
        return action
