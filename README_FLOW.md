# Webshop Bench & Theme1 - Architecture & Flow Guide

## 1. Quick Summary (Daily Life Example)
Socho ek **Shopping Mall** hai:
- **Bench (`webshop-bench`)**: Poora Mall ka infrastructure (bijli, security, paani, dukaano ki jagah).
- **Frappe**: Mall ki management & building framework (lift, gate, rules, database).
- **ERPNext**: Main inventory aur store ki godown management (stock, accounting, purchase).
- **Webshop**: Mall ki retail dukan ka standard counter.
- **Theme1 (`apps/theme1`)**: Dukan ka **Interior Design, Front Display, Fancy Showcase & Decor** (yeh aapka frontend aur visual storefront hai).

---

## 2. Directory Structure & Responsibilities

### Root Bench (`/home/frappe-huf/webshop-bench`)
| Folder / File | Kaam |
|---|---|
| `apps/` | Saari installed Frappe apps (frappe, erpnext, webshop, theme1). |
| `sites/` | Website configuration, database data, aur uploaded/compiled static assets. |
| `config/` | Nginx, Redis aur supervisor configurations. |
| `Procfile` | Bench ke background processes ka manifest (web server, worker, redis, socketio). |

---

## 3. Frontend Kahan Hai Aur Backend Kahan Hai?

Yeh traditional separate React/Node setup nahi hai. Frappe ek **Server-Side Rendered (SSR) Monolith** framework hai.

### Frontend Components (`apps/theme1/theme1/`):
- **Templates (HTML + Jinja):** 
  - `www/`: URL routes jaise `/shop`, `/checkout`, `/category`, `/login`.
  - `templates/generators/item/`: Product card, product configuration, variants, reviews.
  - `templates/webshop_base.html`: Website ka main wrapper aur layout.
- **Styles (CSS):**
  - `public/css/tailwind.input.css`: Source Tailwind v4 configuration & tokens.
  - `public/css/tailwind.css`: Compiled CSS jo browser me load hoti hai.
  - `public/css/theme.css`: Custom overrides aur components.
- **Client Scripting (JavaScript):**
  - `public/js/shopping_cart.js`: Cart operations (add, remove, quantity update).
  - `public/js/variant_swatches.js`: Product colors, sizes, attributes selection.
  - `public/js/whatsapp_button.js`: WhatsApp order button logic.

### Backend Components:
- **Frappe Core & ERPNext:** Database (MariaDB), authentication, REST APIs, stock handling.
- **Theme Overrides (`hooks.py` & `overrides/`):**
  - Cart calculation override (`cart.py`)
  - Item overrides (`overrides/item.py`)
  - SEO aur metadata context (`seo.py`)

---

## 4. CSS Change & Testing Workflow (Step-by-Step)

Aapko kisi alag port pe React/Vite dev server chalane ki zaroorat nahi hai.

### Step 1: Frappe Server Run Karein (Terminal 1)
Folder: `/home/frappe-huf/webshop-bench`
```bash
bench start
```
*Port:* `http://localhost:8001` (ya site URL: `webshop.mmis.space:8001`)

### Step 2: Tailwind Watcher Run Karein (Terminal 2)
Folder: `/home/frappe-huf/webshop-bench/apps/theme1`
```bash
yarn watch:css
```
Yeh command aapke `templates/` ya `www/` ya `tailwind.input.css` me ki gayi CSS classes ko detect karke foran compile karegi aur `public/css/tailwind.css` me daal degi.

### Step 3: Browser Me Refresh Karein
Browser me site open karke **Hard Refresh (`Ctrl + Shift + R`)** karein taake browser cache bypass ho jaye aur nayi CSS apply ho jaye.

### Step 4: Production Build (Jab kaam mukammal ho jaye)
```bash
cd /home/frappe-huf/webshop-bench/apps/theme1
yarn build:css
```
Agar Frappe ki cache clear karni ho:
```bash
cd /home/frappe-huf/webshop-bench
bench --site webshop.mmis.space clear-cache
```
