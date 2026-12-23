# Theme 1: Editorial Architectural Luxury Storefront

A production-ready, high-end editorial luxury storefront theme for Frappe Webshop & ERPNext. Engineered following Frappe's official `webshop_theme` modular standard.

---

## 1. Aesthetic & Design System

- **Vibe:** Monastic Minimalism, High-Fashion Architectural Editorial, Restrained Luxury.
- **Palette:** 
  - Primary Background: `#FAF9F6` (Alabaster / Off-White)
  - Surface & Cards: `#F4F3F1` / `#FFFFFF`
  - Text & Accents: `#0F0F0F` (Charcoal Black), `#5A5A5A` (Muted Warm Gray)
  - Sub-accents: `#C2A676` (Gold Monograph), `#D3122A` (Sale Scarlet)
- **Typography:** Poppins & Playfair Display / Clean Serif-Sans contrast.
- **Layout:** Fully responsive, container-aligned, mobile 2-column product grid with slide-up quick add.

---

## 2. Architecture & File Structure

This app follows the exact same architecture as `webshop_theme` for 100% portability:

```
apps/theme1/
├── .frappe-theme.json          # Theme metadata, tokens & auto-activation manifest
├── pyproject.toml              # Modern Python packaging (flit_core)
├── package.json                # Tailwind CSS v4 compiler tooling
├── README.md                   # Installation & deployment guide
├── README_FLOW.md              # Bench SSR architecture & developer workflow
└── theme1/
    ├── hooks.py                # Frappe app lifecycle hooks, fixtures & overrides
    ├── install.py              # Universal auto-installer (works with or without app_manager)
    ├── modules.txt             # Declares Theme1 module
    ├── page_builder.py         # Dynamic getters for Website Item, Item Group & Reviews
    ├── overrides/              # Custom overrides for Item & Variant Selector
    ├── fixtures/
    │   ├── custom_field.json   # WhatsApp & Webshop custom fields
    │   └── web_page.json       # storefront-home Web Page Builder definition
    ├── public/
    │   ├── css/
    │   │   ├── tailwind.input.css  # Tailwind v4 source tokens
    │   │   ├── tailwind.css        # Pre-compiled committed production stylesheet
    │   │   ├── theme.css           # Custom theme overrides
    │   │   └── webshop.css         # Shared webshop components
    │   └── js/                 # Shopping cart drawer, variants & WhatsApp order
    ├── templates/
    │   ├── generators/item/    # Product details page (PDP) & swatches
    │   └── webshop/            # Base layouts, navbar, footer & product_card.html
    ├── theme1/
    │   └── web_template/       # 100% dynamic Web Templates for Page Builder
    │       ├── storefront_hero_slider/
    │       ├── storefront_service_highlights/
    │       ├── storefront_category_grid/
    │       ├── storefront_product_grid/
    │       ├── storefront_promotion_banner/
    │       └── storefront_testimonials/
    ├── website/doctype/web_page/templates/
    │   └── web_page.html       # Web Page template connecting Page Builder to theme
    └── www/                    # /shop, /category, /checkout, /login, /my_account
```

---

## 3. Plug-and-Play Live ERPNext Installation

You can copy this folder directly into any live ERPNext bench:

### Step 1: Copy App Folder
Copy the `theme1` folder into your live bench's `apps/` directory:
```bash
cp -r /path/to/theme1 /home/frappe/frappe-bench/apps/
```

### Step 2: Install into Python Virtual Environment
```bash
cd /home/frappe/frappe-bench
./env/bin/pip install -e apps/theme1
```

### Step 3: Install App onto Site
```bash
bench --site your-site.localhost install-app theme1
```

> **Automatic Setup:** `install.py` will automatically:
> 1. Ensure `Module Def` ("Theme1") exists.
> 2. Create the `Website Theme` record in Frappe DB.
> 3. Set `Website Settings.website_theme = "Theme1"`.
> 4. Set `Website Settings.home_page = "storefront-home"`.
> 5. Clear all caches.

### Step 4: Clear Bench Cache
```bash
bench --site your-site.localhost clear-cache
```

Your site is now live with Theme 1!

---

## 4. Frontend Compilation (Optional / Dev Only)

The production CSS is already compiled and committed in `theme1/public/css/tailwind.css`. You do **not** need Node.js or npm on your live server to run this theme.

If you wish to modify styles or Tailwind tokens during development:
```bash
cd apps/theme1
npm install
npm run build:css     # Builds minified production CSS
npm run watch:css     # Watches and recompiles on file changes
```

---

## 5. 100% Backend-Driven Data

All homepage content is driven dynamically from standard Frappe DocTypes:
- **Hero Slider:** Manage slides in **Website Slideshow** (`Home Hero Slider`).
- **Service Highlights:** Manage highlights in **Website Slideshow** (`Home Service Highlights`).
- **Categories:** Add or reorder categories in **Item Group**.
- **Product Grid:** Add featured items in **Website Item** (or via `storefront-home` Web Page block values).
- **Promotion Banner:** Configure title, description, button, and image in `storefront-home` Web Page.
- **Customer Reviews:** Real reviews pull automatically from **Item Review**.

---

## License

MIT
