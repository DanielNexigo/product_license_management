# Product License Management

## Description

This module extends the Odoo product master with license management capabilities. It allows you to:

- Mark products as "license products"
- Configure how license codes are generated (format, sequence, randomness)
- Automatically generate license codes when sales orders are confirmed or invoices are posted/paid
- Track license codes per customer, product, sale order, and invoice
- Manage license lifecycle: Generated → Assigned → Active → Expired/Revoked/Cancelled
- Automatically expire license codes using a scheduled action

## Installation

1. Copy the `product_license_management` directory to your Odoo addons path.
2. Restart the Odoo server.
3. Go to **Settings > Apps**, search for "Product License Management", and install it.

## Configuration

### 1. Create a License Code Scheme

Navigate to **Sales > Configuration > License Code Schemes** and create a scheme:

- **Name**: A descriptive name (e.g., "Standard License Scheme")
- **Prefix**: The prefix for generated codes (e.g., `LIC`)
- **Separator**: Character between code segments (e.g., `-`)
- **Sequence**: An `ir.sequence` for sequential numbering (optional)
- **Padding**: Number of digits for the sequential segment
- **Random Segment Length**: Length of a random character segment (0 to disable)
- **Random Charset**: Characters to use for random segments
- **Code Template**: Template string using placeholders:
  - `{PREFIX}` — The configured prefix
  - `{YEAR}` — Current 4-digit year
  - `{MONTH}` — Current 2-digit month
  - `{DAY}` — Current 2-digit day
  - `{SEQ}` — Sequential number (from sequence or random fallback)
  - `{RAND}` — Random string from the charset
  - `{PRODUCT}` — First 6 chars of the product internal reference
  - `{COMPANY}` — First 4 chars of the company name

**Example template**: `{PREFIX}-{YEAR}-{SEQ}` produces `LIC-2024-000001`

### 2. Configure a License Product

Open any product template and:

1. Enable **Is License Product** (this automatically sets the product type to **Service**)
2. On the **License** tab, configure:
   - **License Code Scheme**: Select the scheme for generating codes
   - **Generation Trigger**: When to auto-generate codes:
     - *On Sale Order Confirmation*
     - *On Invoice Posted*
     - *On Invoice Paid*
     - *Manual* (no automatic generation)
   - **Auto-Activate License**: Whether to immediately activate codes on generation
   - **Expiration Type**:
     - *No Expiration*
     - *Relative Duration*: e.g., 1 year from generation date
     - *Fixed Date*: A specific expiration date for all licenses

### 3. User Access

Two groups are available under **License Management**:

- **User**: Can view license codes
- **Manager**: Can create, edit, delete, and manage license codes and schemes

## Workflow

### Automatic Generation via Sales Order

1. Create a sale order with a license product line (e.g., qty = 2)
2. Confirm the sale order
3. If the product trigger is **On Sale Order Confirmation**, 2 license codes are generated automatically
4. The codes appear in the **License Codes** smart button on the sale order
5. Codes are linked to the customer and the specific order line

### Automatic Generation via Invoice

1. Post or pay an invoice containing a license product
2. Depending on the trigger configured, codes are generated at posting or payment

### Manual Creation

Navigate to **Sales > Products > License Codes** and create codes manually.

### License Lifecycle

```
Draft → Generated → Assigned → Active → Expired
                              ↓
                            Revoked
                              ↓
                          Cancelled
```

- **Draft**: Code entered but not yet formally generated
- **Generated**: Code has been created/generated
- **Assigned**: Code is linked to a customer (via sale or invoice)
- **Active**: Code has been activated (activation date recorded)
- **Expired**: Expiration date has passed (set by scheduled cron)
- **Revoked**: Manually revoked (with optional reason)
- **Cancelled**: Cancelled (e.g., when sale order is cancelled)

### Scheduled Action

A daily cron job **"Expire License Codes"** automatically transitions Active, Assigned, and Generated codes with a past expiration date to **Expired** state.

## Odoo 19 Specific Notes

- Field visibility uses the new `invisible="condition"` syntax (not `attrs=`)
- `_compute_display_name` is used instead of `name_get` (deprecated in v17+)
- The `list` tag is used in views instead of `tree` (renamed in v17)
- `@api.model_create_multi` is used for batch-safe `create` overrides
- `search_count()` is used instead of `len(search())` for memory efficiency
- The `write` override on `account.move` handles payment state detection for invoice-paid trigger
- `_for_xml_id` is used instead of the deprecated `ref()` approach for action loading

## File Structure

```
product_license_management/
├── __manifest__.py
├── __init__.py
├── models/
│   ├── __init__.py
│   ├── license_code_scheme.py
│   ├── license_code.py
│   ├── product_template.py
│   ├── product_product.py
│   ├── res_partner.py
│   ├── sale_order.py
│   └── account_move.py
├── security/
│   ├── license_security.xml
│   └── ir.model.access.csv
├── data/
│   ├── ir_sequence_data.xml
│   └── ir_cron_data.xml
├── views/
│   ├── license_code_scheme_views.xml
│   ├── license_code_views.xml
│   ├── product_template_views.xml
│   ├── res_partner_views.xml
│   ├── sale_order_views.xml
│   └── menu_views.xml
└── tests/
    ├── __init__.py
    └── test_license_flow.py
```
