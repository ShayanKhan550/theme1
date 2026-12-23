$(document).ready(function () {
    fetch("/api/method/theme1.cart.get_whatsapp_settings", {
        method: "GET",
        headers: {
            "Content-Type": "application/json",
            "X-Frappe-CSRF-Token": frappe.csrf_token
        }
    })
    .then(res => res.json())
    .then(data => {
        const whatsappNumber = data?.message?.whatsapp_number;
        if (!whatsappNumber) return;

        injectStyles();

        const path = window.location.pathname;
        const isDetailPage = !!document.querySelector(
            ".product-page, .product-page-content, .webshop-product-page, .product-details"
        ) || path.startsWith("/item") || path.startsWith("/product") || path.startsWith("/products");

        // ── ITEM DETAIL PAGE ─────────────────────────────────────────
        if (isDetailPage) {
            const itemCode =
                document.querySelector("[data-item-code]")?.dataset?.itemCode ||
                document.querySelector("[data-item-code]")?.getAttribute("data-item-code") ||
                document.querySelector("[data-item]")?.dataset?.item ||
                document.querySelector("[data-item]")?.getAttribute("data-item");

            if (itemCode) {
                fetch(`/api/method/theme1.cart.get_item_whatsapp_status?item_code=${encodeURIComponent(itemCode)}`, {
                    headers: { "X-Frappe-CSRF-Token": frappe.csrf_token }
                })
                .then(res => res.json())
                .then(data => {
                    const isWhatsAppEnabled = !!data?.message?.shop_on_whatsapp;
                    if (!isWhatsAppEnabled) {
                        return;
                    }

                    const detailContainers = document.querySelectorAll(
                        ".product-details, .webshop-product-details, .product-page-content, .webshop-simple-product-cart, .item-cart"
                    );
                    detailContainers.forEach((container) => {
                        container.setAttribute("data-shop-on-whatsapp", "1");
                    });

                    document.querySelectorAll(".webshop-product-purchase-row").forEach((row) => {
                        row.classList.add("hidden");
                        row.style.display = "none";
                    });

                    const whatsappProductUrl = data.message.whatsapp_product_url;
                    addDetailPageButton(whatsappNumber, whatsappProductUrl);
                });
            } else {
                console.warn("Could not find item_code on detail page.");
            }
        }

        // ── SHOP LISTING PAGE ────────────────────────────────────────
        if (path.startsWith("/shop")) {
            // Run once on initial load
            addButtonToAllCards(whatsappNumber);

            let observerTimeout = null;
            const container = document.querySelector(
                ".product-list, .items-container, #product-list, .erpnext-webshop"
            ) || document.body;

            const observer = new MutationObserver(() => {
                // Debounce — wait 300ms after last DOM change before running
                clearTimeout(observerTimeout);
                observerTimeout = setTimeout(() => {
                    addButtonToAllCards(whatsappNumber);
                }, 300);
            });

            observer.observe(container, { childList: true, subtree: true });
        }
    })
    .catch(err => console.error("WhatsApp button error:", err));
});


// ── DETAIL PAGE BUTTON ────────────────────────────────────────────────────────
function addDetailPageButton(whatsappNumber, whatsappProductUrl = null) {
    if (document.querySelector(".whatsapp-shop-btn")) return;

    let finalUrl;

    if (whatsappProductUrl) {
        finalUrl = whatsappProductUrl;
    } else {
        const itemName =
            document.querySelector("h1.product-title, .item-title h1, h1")
                ?.innerText?.trim() || document.title;
        const itemUrl = window.location.href;
        const price =
            document.querySelector(".product-price, .item-price, .price-info")
                ?.innerText?.trim() || "";

        const message = encodeURIComponent(
            `Hi! I'm interested in ordering:\n\n*${itemName}*\n${price ? "Price: " + price + "\n" : ""}Link: ${itemUrl}\n\nPlease help me place an order.`
        );

        finalUrl = `https://wa.me/${whatsappNumber}?text=${message}`;
    }

    const btn = buildButton(finalUrl, "full");

    const wrapper = document.createElement("div");
    wrapper.style.cssText = "width: 100%; margin-top: 10px;";
    wrapper.appendChild(btn);

    const addToCart = document.querySelector(".add-to-cart, #add-to-cart-btn");

    if (addToCart) {
        const cartRow = addToCart.closest(".cart-row, .btn-row, .quantity-and-cart, .product-cart")
            || addToCart.parentElement;
        cartRow.insertAdjacentElement("afterend", wrapper);
    } else {
        const fallback = document.querySelector(
            ".webshop-simple-product-cart, .item-cart, .product-actions, .cart-area, .page-content"
        );
        if (fallback) fallback.appendChild(wrapper);
    }
}


// ── LISTING CARDS BUTTON ──────────────────────────────────────────────────────
function addButtonToAllCards(whatsappNumber) {
    // Only process cards that don't already have the button
    const cards = [...document.querySelectorAll(".product-card")]
        .filter(card => !card.querySelector(".whatsapp-card-btn"));

    if (!cards.length) return;

    // Collect unique item codes
    const itemCodes = [...new Set(
        cards.map(card => card.dataset?.itemCode).filter(Boolean)
    )];

    if (!itemCodes.length) return;

    // Mark cards immediately to prevent duplicate calls while fetch is in-flight
    cards.forEach(card => {
        if (card.dataset?.itemCode && itemCodes.includes(card.dataset.itemCode)) {
            card.dataset.whatsappPending = "true";
        }
    });

    fetch("/api/method/theme1.cart.get_items_whatsapp_status", {
        method: "POST",
        headers: {
            "Content-Type": "application/json",
            "X-Frappe-CSRF-Token": frappe.csrf_token
        },
        body: JSON.stringify({ item_codes: JSON.stringify(itemCodes) })
    })
    .then(res => res.json())
    .then(data => {
        const statusMap = data?.message || {};

        cards.forEach(card => {
            // Remove pending marker
            delete card.dataset.whatsappPending;

            const itemCode = card.dataset?.itemCode;
            const itemData = statusMap[itemCode];

            // Skip if shop_on_whatsapp is not enabled
            if (!itemCode || !itemData?.shop_on_whatsapp) {
                card.removeAttribute("data-shop-on-whatsapp");
                return;
            }

            card.setAttribute("data-shop-on-whatsapp", "1");

            // Double-check button wasn't added during the fetch
            if (card.querySelector(".whatsapp-card-btn")) return;

            const itemName =
                card.querySelector(".product-title, .item-name, .card-title, h3, h4")
                    ?.innerText?.trim() || "";

            if (!itemName) return;

            let finalUrl;

            if (itemData.whatsapp_product_url) {
                finalUrl = itemData.whatsapp_product_url;
            } else {
                const itemLink = card.querySelector("a.product-url");
                const itemUrl = itemLink
                    ? window.location.origin + itemLink.getAttribute("href")
                    : window.location.href;

                const message = encodeURIComponent(
                    `Hi! I'm interested in ordering:\n\n*${itemName}*\nLink: ${itemUrl}\n\nPlease help me place an order.`
                );

                finalUrl = `https://wa.me/${whatsappNumber}?text=${message}`;
            }

            const btn = buildButton(finalUrl, "card");
            const addToCart = card.querySelector(".add-to-cart, #add-to-cart-btn");

            if (addToCart) {
                addToCart.insertAdjacentElement("afterend", btn);
            } else {
                card.appendChild(btn);
            }
        });
    })
    .catch(err => {
        // Clean up pending markers on error
        cards.forEach(card => delete card.dataset.whatsappPending);
        console.error("WhatsApp cards error:", err);
    });
}


// ── SHARED BUTTON BUILDER ─────────────────────────────────────────────────────
function buildButton(url, variant = "full") {
    const btn = document.createElement("a");
    btn.href = url;
    btn.target = "_blank";
    btn.rel = "noopener noreferrer";
    btn.className = variant === "card" ? "whatsapp-card-btn" : "whatsapp-shop-btn";
    btn.innerHTML = `
        <svg xmlns="http://www.w3.org/2000/svg" width="18" height="18" viewBox="0 0 24 24" fill="white">
            <path d="M17.472 14.382c-.297-.149-1.758-.867-2.03-.967-.273-.099-.471-.148-.67.15-.197.297-.767.966-.94 1.164-.173.199-.347.223-.644.075-.297-.15-1.255-.463-2.39-1.475-.883-.788-1.48-1.761-1.653-2.059-.173-.297-.018-.458.13-.606.134-.133.298-.347.446-.52.149-.174.198-.298.298-.497.099-.198.05-.371-.025-.52-.075-.149-.669-1.612-.916-2.207-.242-.579-.487-.5-.669-.51-.173-.008-.371-.01-.57-.01-.198 0-.52.074-.792.372-.272.297-1.04 1.016-1.04 2.479 0 1.462 1.065 2.875 1.213 3.074.149.198 2.096 3.2 5.077 4.487.709.306 1.262.489 1.694.625.712.227 1.36.195 1.871.118.571-.085 1.758-.719 2.006-1.413.248-.694.248-1.289.173-1.413-.074-.124-.272-.198-.57-.347z"/>
            <path d="M12 0C5.373 0 0 5.373 0 12c0 2.123.554 4.116 1.522 5.848L.057 23.5l5.797-1.522A11.933 11.933 0 0012 24c6.627 0 12-5.373 12-12S18.627 0 12 0zm0 22c-1.891 0-3.659-.52-5.17-1.424l-.37-.22-3.44.903.92-3.352-.242-.386A9.96 9.96 0 012 12C2 6.477 6.477 2 12 2s10 4.477 10 10-4.477 10-10 10z"/>
        </svg>
        ${variant === "card" ? "WhatsApp" : "Shop on WhatsApp"}
    `;
    return btn;
}


// ── STYLES ────────────────────────────────────────────────────────────────────
function injectStyles() {
    if (document.getElementById("whatsapp-btn-styles")) return;
    const style = document.createElement("style");
    style.id = "whatsapp-btn-styles";
    style.textContent = `
        .whatsapp-shop-btn {
            display: inline-flex;
            align-items: center;
            gap: 8px;
            background-color: #25D366;
            color: #fff !important;
            border: none;
            padding: 10px 20px;
            border-radius: 6px;
            font-size: 15px;
            font-weight: 600;
            cursor: pointer;
            text-decoration: none !important;
            justify-content: center;
            transition: background 0.2s, transform 0.1s;
            box-shadow: 0 2px 8px rgba(37,211,102,0.3);
            width: 100%;
            margin-top: 0;
        }
        .whatsapp-shop-btn:hover {
            background-color: #1ebe5d;
            transform: translateY(-1px);
        }
        .whatsapp-card-btn {
            display: inline-flex;
            align-items: center;
            justify-content: center;
            gap: 6px;
            background-color: #25D366;
            color: #fff !important;
            border: none;
            padding: 8px 14px;
            border-radius: 6px;
            font-size: 13px;
            font-weight: 600;
            cursor: pointer;
            text-decoration: none !important;
            margin-top: 8px;
            width: 100%;
            transition: background 0.2s, transform 0.1s;
            box-shadow: 0 2px 6px rgba(37,211,102,0.3);
        }
        .whatsapp-card-btn:hover {
            background-color: #1ebe5d;
            transform: translateY(-1px);
        }
        .whatsapp-card-btn svg,
        .whatsapp-shop-btn svg {
            flex-shrink: 0;
        }
    `;
    document.head.appendChild(style);
}
