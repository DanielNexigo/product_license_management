from odoo import api, fields, models


class ResPartner(models.Model):
    _inherit = 'res.partner'

    license_code_ids = fields.One2many(
        comodel_name='license.code',
        inverse_name='partner_id',
        string='License Codes',
    )
    license_code_count = fields.Integer(
        string='# License Codes',
        compute='_compute_license_code_count',
    )

    def _compute_license_code_count(self):
        for partner in self:
            commercial = partner.commercial_partner_id
            partner.license_code_count = self.env['license.code'].search_count([
                ('commercial_partner_id', '=', commercial.id),
            ])

    def action_view_license_codes(self):
        """Open license codes for this partner (and its contacts)."""
        self.ensure_one()
        commercial = self.commercial_partner_id
        action = self.env['ir.actions.act_window']._for_xml_id(
            'product_license_management.action_license_code'
        )
        action['domain'] = [('commercial_partner_id', '=', commercial.id)]
        action['context'] = {
            'default_partner_id': self.id,
        }
        return action
