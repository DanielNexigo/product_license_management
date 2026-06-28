{
    'name': 'Product License Management',
    'version': '19.0.1.1.0',
    'category': 'Sales/Sales',
    'summary': 'Manage license codes for products in sales, purchasing and invoicing',
    'description': """
        Extends Odoo product master with license product capabilities.
        Generates, manages and tracks license codes linked to customers,
        sales orders, purchase orders, invoices and products.
    """,
    'author': 'Custom',
    'depends': [
        'base',
        'product',
        'sale_management',
        'purchase',
        'account',
        'mail',
    ],
    'data': [
        'security/license_security.xml',
        'security/ir.model.access.csv',
        'data/ir_sequence_data.xml',
        'data/ir_cron_data.xml',
        'views/license_code_scheme_views.xml',
        'views/license_code_views.xml',
        'views/product_template_views.xml',
        'views/res_partner_views.xml',
        'views/sale_order_views.xml',
        'views/purchase_order_views.xml',
        'views/menu_views.xml',
    ],
    'installable': True,
    'application': False,
    'license': 'LGPL-3',
}
