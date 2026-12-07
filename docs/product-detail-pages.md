# Product detail pages and expanded catalogue

The catalogue now contains twelve fictional products. Product images, names and View product links open public detail pages at `/#product/PRD-001` through `/#product/PRD-012`. Each page shows the current catalogue price, an illustration, description, features and product information. Back to catalogue preserves the current search and category selection within the page session.

## Data and API

`GET /api/products/{product_id}` is a public, read-only endpoint. It reads current catalogue fields from SQLite and editorial information from `data/product_details.json`. Unknown IDs return 404, malformed IDs return 422 and unavailable catalogue data returns a generic 503. No order, account or refund data is included. Historical order items retain their original purchase names and prices.

New products: Monitor Riser, Cable Organiser Set, Notebook and Pen Set, Laptop Sleeve, Desk Organiser and Insulated Travel Mug. Existing products and order seed items are unchanged.

## Install on an existing database

Stop the application, copy the update files into the project, then run:

```powershell
python migrate_products.py
python -m unittest discover -s tests -v
node --test tests/*.test.cjs
python -m uvicorn api:app --reload
```

The existing migration creates a database backup by default, inserts missing products and preserves existing product rows and historical order items. On the previous six-product catalogue, expect six inserted products and zero inserted order items. Do not remove or recreate your database.

Hard-refresh the browser once after installing. Confirm there are twelve products, open an existing and a new product, return to the catalogue, search for `mug`, and refresh its detail page. Recheck signed-in navigation and existing orders locally.

## Images and scope

All twelve products use local SVG illustrations. These fictional products are clearly described as demonstration items. A later photography pass should use owned or suitably licensed photos that match the listed products and maintain consistent backgrounds, lighting and crop. No external image service or paid dependency is added.

This update adds product browsing, not stock management, a shopping basket, checkout or payments.

## Validation

- 220 Python tests passed, including six-to-twelve migration preservation, current detail prices, all product assets and generic service errors.
- 45 JavaScript tests passed; application JavaScript syntax checked.
- Browser walkthrough verified twelve catalogue entries, a new product page, search, back navigation and deep-link refresh.
- Mobile-device and authenticated end-to-end checks remain part of the wider redesign review.
