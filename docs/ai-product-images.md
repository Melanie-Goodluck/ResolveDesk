# AI-generated product images

ResolveDesk is a portfolio demonstration with fictional products. AI-generated imagery provides a consistent, realistic catalogue without requiring physical stock or presenting these items as goods actually sold by the application.

The catalogue and product pages disclose both the origin and reason. Product image alternative text also identifies the assets as AI-generated representations of fictional demo products. These are visual concepts, not evidence of manufactured products or exact technical specifications.

Twelve separate images were created using the built-in image-generation tool, with silver/navy materials, cool light-grey studio backgrounds and soft shadows. The exact generation prompts are recorded in `product-image-prompts.json` alongside this document. Original generated PNGs are copied unchanged to `static/products/PRD-001-ai.png` through `PRD-012-ai.png`. The previous SVGs remain available in the repository. No external image host or runtime generation service is needed.

Catalogue cards, product details, the hero and order thumbnails use the local assets. Images retain their full composition with lazy loading on dynamically rendered images. The changed stylesheet and app script use a version query to avoid stale cached references. Prices, orders, authentication and refund behavior are unchanged. No database migration is required.

PNG originals prioritize fidelity; smaller responsive image derivatives are a future performance improvement. The UI does not treat generated visual details as new product specifications.
