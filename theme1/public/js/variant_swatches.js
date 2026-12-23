function getCardProductData(card) {
  const itemCode = card.dataset.itemCode;
  if (window.productsMap?.[itemCode]) return window.productsMap[itemCode];

  const dataElement = card.querySelector(".product-variant-data");
  if (!dataElement) return null;

  try {
    const serializedData = dataElement.content?.textContent || dataElement.textContent;
    const productData = JSON.parse(serializedData);
    window.productsMap = window.productsMap || {};
    window.productsMap[itemCode] = productData;
    return productData;
  } catch (error) {
    console.error("Failed to read product variant data:", error);
    return null;
  }
}

function initializeVariantSwatches(root = document) {
  const cards = [];
  if (root.matches?.(".product-card")) cards.push(root);
  root.querySelectorAll?.(".product-card").forEach(card => cards.push(card));

  cards.forEach(card => {
    if (card.dataset.variantSwatchesReady === "1") return;

    const productData = getCardProductData(card);
    if (!productData?.has_variants || !productData.variants?.length) return;

    card.dataset.variantSwatchesReady = "1";
    const selectedAttrs = {};
    selectDefaultVariant(card, productData, selectedAttrs);

    card.querySelectorAll(".attribute-btn").forEach(btn => {
      btn.addEventListener("click", async () => {
        const attrName = btn.dataset.attributeName;
        const attrValue = btn.dataset.attributeValue;
        selectedAttrs[attrName] = attrValue;
        highlightSelected(card, attrName, attrValue);

        const matchingVariant = updateVariantDisplay(card, productData, selectedAttrs);
        if (!matchingVariant) {
          clearSelectedVariant(card, "Unavailable");
        }

        await fetchVariant(card, productData, selectedAttrs);
      });
    });
  });
}

function selectDefaultVariant(card, productData, selectedAttrs) {
  const defaultVariant = productData.variants.find(variant => variant.available !== false)
    || productData.variants[0];

  if (defaultVariant?.attributes) {
    Object.entries(defaultVariant.attributes).forEach(([attrName, attrValue]) => {
      selectedAttrs[attrName] = attrValue;
      highlightSelected(card, attrName, attrValue);
    });
  } else {
    card.querySelectorAll("[data-attribute]").forEach(attrGroup => {
      const firstBtn = attrGroup.querySelector(".attribute-btn");
      if (!firstBtn) return;

      selectedAttrs[firstBtn.dataset.attributeName] = firstBtn.dataset.attributeValue;
      highlightSelected(card, firstBtn.dataset.attributeName, firstBtn.dataset.attributeValue);
    });
  }

  updateVariantDisplay(card, productData, selectedAttrs);
  fetchVariant(card, productData, selectedAttrs);
}

async function fetchVariant(card, productData, selectedAttrs) {
  const selectionSignature = JSON.stringify(selectedAttrs);
  card.dataset.variantSelection = selectionSignature;

  const formData = new FormData();
  formData.append("item_code", productData.item_code);
  formData.append("selected_attributes", selectionSignature);
  formData.append("cmd", "theme1.theme1.variant_selector.utils.get_next_attribute_and_values");

  try {
    const response = await fetch("/", {
      method: "POST",
      headers: { "X-Frappe-CSRF-Token": window.frappe?.csrf_token || "" },
      body: formData,
    });
    const data = await response.json();

    if (card.dataset.variantSelection !== selectionSignature) return;
    applyVariantResponse(card, data.message);
  } catch (error) {
    console.error("Failed to fetch variant:", error);
  }
}

function applyVariantResponse(card, message) {
  const addToCartBtn = card.querySelector(".add-to-cart");
  if (!addToCartBtn) return;

  if (message?.exact_match?.length) {
    const variantCode = message.exact_match[0];
    const productData = getCardProductData(card);
    const selectedVariant = productData?.variants?.find(
      variant => variant.item_code === variantCode
    );
    const physicallyOutOfStock = selectedVariant?.available === false;
    const outOfStock = physicallyOutOfStock
      || (message.available_qty <= 0 && !message.product_info?.allow_items_not_in_stock);

    addToCartBtn.dataset.itemCode = variantCode;
    addToCartBtn.dataset.item = outOfStock ? "" : variantCode;
    addToCartBtn.dataset.addToCart = outOfStock ? "" : "1";
    setButtonState(addToCartBtn, {
      text: outOfStock ? "Out of Stock" : "Add to Cart",
      style: outOfStock ? "out-of-stock" : "active",
    });
    return;
  }

  clearSelectedVariant(card, message?.next_attribute ? "Select Options" : "Unavailable");
}

function clearSelectedVariant(card, text) {
  const addToCartBtn = card.querySelector(".add-to-cart");
  if (!addToCartBtn) return;

  addToCartBtn.dataset.itemCode = "";
  addToCartBtn.dataset.item = "";
  addToCartBtn.dataset.addToCart = "";
  setButtonState(addToCartBtn, { text, style: "muted" });
}

function setButtonState(btn, { text, style }) {
  btn.textContent = text;
  btn.disabled = style !== "active";
  btn.classList.remove(
    "opacity-50", "cursor-not-allowed",
    "bg-gray-400", "bg-[var(--webshop-primary)]"
  );

  if (style === "active") {
    btn.classList.add("bg-[var(--webshop-primary)]");
  } else if (style === "out-of-stock") {
    btn.classList.add("bg-gray-400", "opacity-50", "cursor-not-allowed");
  } else {
    btn.classList.add("opacity-50", "cursor-not-allowed");
  }
}

function highlightSelected(card, attrName, attrValue) {
  const container = Array.from(card.querySelectorAll("[data-attribute]")).find(
    group => group.dataset.attribute === attrName
  );
  if (!container) return;

  container.querySelectorAll(".attribute-btn").forEach(button => {
    button.classList.remove(
      "bg-[var(--webshop-primary)]", "text-white",
      "ring-2", "ring-[var(--webshop-primary)]"
    );
    button.setAttribute("aria-pressed", "false");
  });

  const selectedButton = Array.from(container.querySelectorAll(".attribute-btn")).find(
    button => button.dataset.attributeValue === attrValue
  );
  if (!selectedButton) return;

  selectedButton.setAttribute("aria-pressed", "true");
  if (["colour", "color"].includes(attrName.toLowerCase())) {
    selectedButton.classList.add("ring-2", "ring-[var(--webshop-primary)]");
  } else {
    selectedButton.classList.add("bg-[var(--webshop-primary)]", "text-white");
  }
}

function updateVariantDisplay(card, productData, selectedAttrs) {
  const matchingVariant = productData.variants.find(variant => {
    const variantAttributes = variant.attributes || {};
    return Object.keys(selectedAttrs).length === Object.keys(variantAttributes).length
      && Object.entries(selectedAttrs).every(([name, value]) => variantAttributes[name] === value);
  });
  if (!matchingVariant) return null;

  const addToCartBtn = card.querySelector(".add-to-cart");
  if (addToCartBtn) {
    addToCartBtn.dataset.itemCode = matchingVariant.item_code;
    addToCartBtn.dataset.item = matchingVariant.available === false
      ? ""
      : matchingVariant.item_code;
    addToCartBtn.dataset.addToCart = matchingVariant.available === false ? "" : "1";
    setButtonState(addToCartBtn, {
      text: matchingVariant.available === false ? "Out of Stock" : "Add to Cart",
      style: matchingVariant.available === false ? "out-of-stock" : "active",
    });
  }

  updatePrice(card, matchingVariant.item_code, matchingVariant);

  const imageElement = card.querySelector("img.product-image");
  if (imageElement && matchingVariant.image) imageElement.src = matchingVariant.image;

  const linkElement = card.querySelector(".product-link");
  if (linkElement && matchingVariant.route) linkElement.href = `/${matchingVariant.route.replace(/^\//, "")}`;

  return matchingVariant;
}

function updatePrice(card, itemCode, itemData) {
  const priceElement = card.querySelector(".product-original-price");
  if (!priceElement) return;

  const priceInfo = window.priceMap?.[itemCode];
  const formatted = itemData.price_str
    || priceInfo?.price_str
    || [priceInfo?.currency, priceInfo?.price_list_rate].filter(value => value !== undefined && value !== "").join(" ");

  if (formatted) priceElement.textContent = formatted;
}

function startVariantSwatches() {
  initializeVariantSwatches();

  const observer = new MutationObserver(mutations => {
    mutations.forEach(mutation => {
      mutation.addedNodes.forEach(node => {
        if (node.nodeType === Node.ELEMENT_NODE) initializeVariantSwatches(node);
      });
    });
  });
  observer.observe(document.body, { childList: true, subtree: true });
}

if (document.readyState === "loading") {
  document.addEventListener("DOMContentLoaded", startVariantSwatches, { once: true });
} else {
  startVariantSwatches();
}
