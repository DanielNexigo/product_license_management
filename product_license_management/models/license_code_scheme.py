import random
import string
import logging
from datetime import date

from odoo import api, fields, models, _
from odoo.exceptions import UserError, ValidationError

_logger = logging.getLogger(__name__)


class LicenseCodeScheme(models.Model):
    _name = 'license.code.scheme'
    _description = 'License Code Scheme'
    _rec_name = 'name'
    _order = 'name'

    name = fields.Char(
        string='Name',
        required=True,
        translate=True,
    )
    prefix = fields.Char(
        string='Prefix',
        default='LIC',
    )
    separator = fields.Char(
        string='Separator',
        default='-',
    )
    sequence_id = fields.Many2one(
        comodel_name='ir.sequence',
        string='Sequence',
        ondelete='restrict',
    )
    padding = fields.Integer(
        string='Sequence Padding',
        default=6,
    )
    random_length = fields.Integer(
        string='Random Segment Length',
        default=6,
    )
    charset = fields.Char(
        string='Random Charset',
        default='ABCDEFGHJKLMNPQRSTUVWXYZ23456789',
    )
    use_checksum = fields.Boolean(
        string='Use Checksum',
        default=False,
    )
    template = fields.Char(
        string='Code Template',
        default='{PREFIX}-{YEAR}-{SEQ}',
        help=(
            'Available placeholders: {PREFIX}, {YEAR}, {MONTH}, {DAY}, '
            '{SEQ}, {RAND}, {PRODUCT}, {COMPANY}'
        ),
    )
    company_id = fields.Many2one(
        comodel_name='res.company',
        string='Company',
        default=lambda self: self.env.company,
    )
    active = fields.Boolean(
        string='Active',
        default=True,
    )

    _name_company_uniq = models.Constraint(
        'UNIQUE(name, company_id)',
        'A license code scheme with this name already exists for this company.',
    )

    @api.constrains('template')
    def _check_template(self):
        for record in self:
            if not record.template or not record.template.strip():
                raise ValidationError(_('The code template cannot be empty.'))

    def _get_random_segment(self):
        """Generate a random string from the charset."""
        charset = self.charset or string.ascii_uppercase + string.digits
        length = self.random_length or 6
        return ''.join(random.choices(charset, k=length))

    def _get_sequence_segment(self):
        """Get the next sequence number, padded."""
        if self.sequence_id:
            return self.sequence_id.next_by_id()
        # Fallback: generate a random numeric string
        padding = self.padding or 6
        return str(random.randint(0, 10 ** padding - 1)).zfill(padding)

    def _build_code(self, product, partner=None, sale_line=None):
        """Build a single code string from the template."""
        today = date.today()
        product_code = ''
        if product and product.default_code:
            product_code = (product.default_code or '')[:6].upper()
        company_code = ''
        company = self.company_id or self.env.company
        if company and company.name:
            company_code = company.name[:4].upper()

        seq_segment = self._get_sequence_segment()
        rand_segment = self._get_random_segment() if self.random_length else ''
        sep = self.separator or '-'

        placeholders = {
            'PREFIX': self.prefix or 'LIC',
            'YEAR': str(today.year),
            'MONTH': str(today.month).zfill(2),
            'DAY': str(today.day).zfill(2),
            'SEQ': seq_segment,
            'RAND': rand_segment,
            'PRODUCT': product_code,
            'COMPANY': company_code,
        }

        template = self.template or '{PREFIX}-{YEAR}-{SEQ}'
        code = template
        for key, value in placeholders.items():
            code = code.replace('{' + key + '}', value)

        if self.use_checksum:
            checksum = sum(ord(c) for c in code) % 97
            code = code + sep + str(checksum).zfill(2)

        return code

    def generate_code(self, product, partner=None, sale_line=None):
        """
        Generate a unique license code for the given product.
        Retries up to 10 times on collision.
        """
        self.ensure_one()
        LicenseCode = self.env['license.code']
        company_id = self.company_id.id or self.env.company.id

        for attempt in range(10):
            code = self._build_code(product, partner=partner, sale_line=sale_line)
            existing = LicenseCode.search_count([
                ('name', '=', code),
                ('company_id', '=', company_id),
            ])
            if not existing:
                return code
            _logger.warning(
                'License code collision on attempt %d: %s', attempt + 1, code
            )

        raise UserError(
            _(
                'Failed to generate a unique license code after 10 attempts '
                'using scheme "%s". Please check your scheme configuration.',
                self.name,
            )
        )
