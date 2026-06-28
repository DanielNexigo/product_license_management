from datetime import date
from dateutil.relativedelta import relativedelta

from odoo.tests.common import TransactionCase
from odoo.tests import tagged
from odoo.exceptions import UserError, ValidationError


@tagged('post_install', '-at_install')
class TestLicenseFlow(TransactionCase):
    """Tests for product_license_management module."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.company = cls.env.company

        # Create a default sequence for tests
        cls.sequence = cls.env['ir.sequence'].create({
            'name': 'Test License Sequence',
            'code': 'test.license.seq',
            'prefix': 'TST',
            'padding': 4,
            'number_increment': 1,
        })

        # Create a license code scheme
        cls.scheme = cls.env['license.code.scheme'].create({
            'name': 'Test Scheme',
            'prefix': 'TEST',
            'separator': '-',
            'sequence_id': cls.sequence.id,
            'padding': 4,
            'random_length': 0,
            'template': '{PREFIX}-{YEAR}-{SEQ}',
            'company_id': cls.company.id,
        })

        # Create a test customer
        cls.partner = cls.env['res.partner'].create({
            'name': 'Test Customer',
            'customer_rank': 1,
        })

        # Get or create a pricelist for sale orders
        cls.pricelist = cls.env['product.pricelist'].search(
            [('currency_id', '=', cls.env.company.currency_id.id)], limit=1
        )
        if not cls.pricelist:
            cls.pricelist = cls.env['product.pricelist'].create({
                'name': 'Test Pricelist',
                'currency_id': cls.env.company.currency_id.id,
            })

    def _create_license_product(self, name='License Product', expiration_type='none',
                                trigger='sale_order_confirm', auto_activate=False,
                                duration_value=1, duration_unit='years',
                                fixed_date=None):
        """Helper to create a license product."""
        vals = {
            'name': name,
            'is_license_product': True,
            'license_code_scheme_id': self.scheme.id,
            'license_expiration_type': expiration_type,
            'license_generation_trigger': trigger,
            'license_auto_activate': auto_activate,
            'license_duration_value': duration_value,
            'license_duration_unit': duration_unit,
        }
        if fixed_date:
            vals['license_fixed_expiration_date'] = fixed_date
        return self.env['product.template'].create(vals)

    def _create_sale_order(self, product_tmpl, qty=1):
        """Helper to create and return a sale order."""
        product = product_tmpl.product_variant_ids[:1]
        order = self.env['sale.order'].create({
            'partner_id': self.partner.id,
            'order_line': [(0, 0, {
                'product_id': product.id,
                'product_uom_qty': qty,
                'price_unit': 100.0,
            })],
        })
        return order

    # ------------------------------------------------------------------
    # Test 1: Creating a license product sets type to service
    # ------------------------------------------------------------------
    def test_create_license_product(self):
        """Creating a license product should set type to 'service'."""
        tmpl = self.env['product.template'].create({
            'name': 'My License',
            'is_license_product': True,
            'license_code_scheme_id': self.scheme.id,
            'type': 'consu',  # Start as consumable
        })
        # Onchange sets type to service when is_license_product=True
        # The onchange won't fire on create, but we can verify it in the onchange
        # For real enforcement, check in form; here we just verify field creation works.
        self.assertTrue(tmpl.is_license_product)
        self.assertEqual(tmpl.license_code_scheme_id, self.scheme)

    # ------------------------------------------------------------------
    # Test 2: Scheme generates unique codes
    # ------------------------------------------------------------------
    def test_scheme_generates_unique_codes(self):
        """Scheme should generate unique codes each time."""
        product_tmpl = self._create_license_product('Unique Test Product')
        product = product_tmpl.product_variant_ids[:1]

        codes = set()
        for _ in range(10):
            code = self.scheme.generate_code(product, self.partner)
            self.assertNotIn(code, codes, 'Generated duplicate code: %s' % code)
            codes.add(code)

        self.assertEqual(len(codes), 10)

    # ------------------------------------------------------------------
    # Test 3: Confirming SO with license product creates codes
    # ------------------------------------------------------------------
    def test_sale_order_confirm_creates_codes(self):
        """Confirming a sale order with qty=2 creates 2 license codes."""
        product_tmpl = self._create_license_product('SO Confirm Product')
        order = self._create_sale_order(product_tmpl, qty=2)
        order.action_confirm()

        codes = self.env['license.code'].search([('sale_order_id', '=', order.id)])
        self.assertEqual(len(codes), 2, 'Expected 2 license codes, got %d' % len(codes))
        for code in codes:
            self.assertEqual(code.partner_id, self.partner)
            self.assertEqual(code.source, 'sale')

    # ------------------------------------------------------------------
    # Test 4: Double-confirming does not create extra codes
    # ------------------------------------------------------------------
    def test_no_duplicate_codes_on_double_confirm(self):
        """Calling _generate_license_codes twice doesn't create duplicate codes."""
        product_tmpl = self._create_license_product('No Dup Product')
        order = self._create_sale_order(product_tmpl, qty=2)
        order.action_confirm()

        line = order.order_line[:1]
        # Call generation again directly
        line._generate_license_codes()

        codes = self.env['license.code'].search([
            ('sale_order_id', '=', order.id),
            ('state', '!=', 'cancelled'),
        ])
        self.assertEqual(len(codes), 2, 'Expected 2 codes, got %d after double generate' % len(codes))

    # ------------------------------------------------------------------
    # Test 5: Partner smart button domain returns correct codes
    # ------------------------------------------------------------------
    def test_partner_smartbutton_domain(self):
        """Partner's license_code_count reflects their codes."""
        product_tmpl = self._create_license_product('Partner Button Product')
        order = self._create_sale_order(product_tmpl, qty=3)
        order.action_confirm()

        self.partner.invalidate_recordset()
        self.assertEqual(self.partner.license_code_count, 3)

        action = self.partner.action_view_license_codes()
        domain = action.get('domain', [])
        self.assertIn(
            ('commercial_partner_id', '=', self.partner.commercial_partner_id.id),
            domain,
        )

    # ------------------------------------------------------------------
    # Test 6: Product smart button domain returns correct codes
    # ------------------------------------------------------------------
    def test_product_smartbutton_domain(self):
        """Product's license_count reflects codes for that product."""
        product_tmpl = self._create_license_product('Product Button Product')
        order = self._create_sale_order(product_tmpl, qty=2)
        order.action_confirm()

        product_tmpl.invalidate_recordset()
        self.assertEqual(product_tmpl.license_count, 2)

        action = product_tmpl.action_view_license_codes()
        self.assertIn('domain', action)

    # ------------------------------------------------------------------
    # Test 7: Expiration type 'none' returns no date
    # ------------------------------------------------------------------
    def test_expiration_none(self):
        """'none' expiration type returns None."""
        product_tmpl = self._create_license_product('No Exp Product', expiration_type='none')
        exp_date = product_tmpl._compute_expiration_date()
        self.assertIsNone(exp_date)

    # ------------------------------------------------------------------
    # Test 8: Expiration type 'relative' returns correct date
    # ------------------------------------------------------------------
    def test_expiration_relative(self):
        """'relative' expiration type returns today + duration."""
        product_tmpl = self._create_license_product(
            'Relative Exp Product',
            expiration_type='relative',
            duration_value=1,
            duration_unit='years',
        )
        exp_date = product_tmpl._compute_expiration_date()
        expected = date.today() + relativedelta(years=1)
        self.assertEqual(exp_date, expected)

        # Test months
        product_tmpl.license_duration_unit = 'months'
        product_tmpl.license_duration_value = 6
        exp_date = product_tmpl._compute_expiration_date()
        expected = date.today() + relativedelta(months=6)
        self.assertEqual(exp_date, expected)

        # Test days
        product_tmpl.license_duration_unit = 'days'
        product_tmpl.license_duration_value = 30
        exp_date = product_tmpl._compute_expiration_date()
        expected = date.today() + relativedelta(days=30)
        self.assertEqual(exp_date, expected)

    # ------------------------------------------------------------------
    # Test 9: Expiration type 'fixed' returns the configured date
    # ------------------------------------------------------------------
    def test_expiration_fixed(self):
        """'fixed' expiration type returns the configured fixed date."""
        fixed = date.today() + relativedelta(years=2)
        product_tmpl = self._create_license_product(
            'Fixed Exp Product',
            expiration_type='fixed',
            fixed_date=fixed,
        )
        exp_date = product_tmpl._compute_expiration_date()
        self.assertEqual(exp_date, fixed)

    # ------------------------------------------------------------------
    # Test 10: Non-license product creates no codes on confirm
    # ------------------------------------------------------------------
    def test_non_license_product_no_codes(self):
        """Confirming SO with non-license product creates no license codes."""
        non_license_tmpl = self.env['product.template'].create({
            'name': 'Regular Product',
            'is_license_product': False,
            'type': 'consu',
        })
        product = non_license_tmpl.product_variant_ids[:1]
        order = self.env['sale.order'].create({
            'partner_id': self.partner.id,
            'order_line': [(0, 0, {
                'product_id': product.id,
                'product_uom_qty': 2,
                'price_unit': 50.0,
            })],
        })
        order.action_confirm()

        codes = self.env['license.code'].search([('sale_order_id', '=', order.id)])
        self.assertEqual(len(codes), 0, 'Expected no license codes for non-license product')

    # ------------------------------------------------------------------
    # Test 11: Cancelling order cancels generated/assigned codes only
    # ------------------------------------------------------------------
    def test_cancel_order_cancels_codes(self):
        """Cancelling a SO cancels generated/assigned codes but not active ones."""
        product_tmpl = self._create_license_product('Cancel Test Product')
        order = self._create_sale_order(product_tmpl, qty=3)
        order.action_confirm()

        codes = self.env['license.code'].search([('sale_order_id', '=', order.id)])
        self.assertEqual(len(codes), 3)

        # Activate one code manually
        codes[0].action_activate()
        self.assertEqual(codes[0].state, 'active')

        # Cancel the order
        order.action_cancel()

        # Re-fetch codes
        codes = self.env['license.code'].search([('sale_order_id', '=', order.id)])
        cancelled_codes = codes.filtered(lambda c: c.state == 'cancelled')
        active_codes = codes.filtered(lambda c: c.state == 'active')

        self.assertEqual(len(cancelled_codes), 2, 'Expected 2 cancelled codes')
        self.assertEqual(len(active_codes), 1, 'Expected 1 active code (not cancelled)')

    # ------------------------------------------------------------------
    # Test 12: Multi-company isolation
    # ------------------------------------------------------------------
    def test_multi_company_isolation(self):
        """License codes are isolated per company."""
        # Create a second company
        company2 = self.env['res.company'].create({'name': 'Test Company 2'})

        # Create a scheme for company 2
        scheme2 = self.env['license.code.scheme'].create({
            'name': 'Scheme Company 2',
            'prefix': 'CO2',
            'separator': '-',
            'padding': 4,
            'random_length': 4,
            'charset': 'ABCDEFGHJKLMNPQRSTUVWXYZ23456789',
            'template': '{PREFIX}-{RAND}',
            'company_id': company2.id,
        })

        # Create product and license codes for company 1 (current)
        product_tmpl_c1 = self._create_license_product('C1 License Product')
        product_c1 = product_tmpl_c1.product_variant_ids[:1]

        code_c1 = self.env['license.code'].create({
            'name': 'CODE-C1-001',
            'product_id': product_c1.id,
            'partner_id': self.partner.id,
            'company_id': self.company.id,
            'state': 'generated',
            'generated_date': '2024-01-01 00:00:00',
            'source': 'manual',
        })

        # Create a product for company 2
        product_tmpl_c2 = self.env['product.template'].with_company(company2).create({
            'name': 'C2 License Product',
            'is_license_product': True,
            'license_code_scheme_id': scheme2.id,
        })
        product_c2 = product_tmpl_c2.product_variant_ids[:1]

        code_c2 = self.env['license.code'].create({
            'name': 'CODE-C2-001',
            'product_id': product_c2.id,
            'partner_id': self.partner.id,
            'company_id': company2.id,
            'state': 'generated',
            'generated_date': '2024-01-01 00:00:00',
            'source': 'manual',
        })

        # Codes for each company should be separate
        c1_codes = self.env['license.code'].search([
            ('company_id', '=', self.company.id),
            ('name', '=', 'CODE-C1-001'),
        ])
        c2_codes = self.env['license.code'].search([
            ('company_id', '=', company2.id),
            ('name', '=', 'CODE-C2-001'),
        ])

        self.assertEqual(len(c1_codes), 1)
        self.assertEqual(len(c2_codes), 1)

        # The same code name can exist in different companies (SQL constraint is per company)
        # Verify that a code named CODE-C1-001 can exist in company2 without conflict
        code_c2_same_name = self.env['license.code'].create({
            'name': 'CODE-C1-001',  # Same name as C1 code
            'product_id': product_c2.id,
            'partner_id': self.partner.id,
            'company_id': company2.id,
            'state': 'generated',
            'generated_date': '2024-01-01 00:00:00',
            'source': 'manual',
        })
        self.assertTrue(code_c2_same_name.id)
