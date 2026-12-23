(function () {
  function setNavbarSearchOpen(open) {
    var panel = document.querySelector('[data-navbar-search-panel]');
    var toggle = document.querySelector('[data-navbar-search-toggle]');
    if (!panel || !toggle) return;

    panel.classList.toggle('is-open', open);
    toggle.setAttribute('aria-expanded', open ? 'true' : 'false');

    if (open) {
      var mobilePanel = document.querySelector('[data-mobile-menu-panel]');
      if (mobilePanel) mobilePanel.classList.add('hidden');
      window.requestAnimationFrame(function () {
        panel.querySelector('input[type="search"]')?.focus();
      });
    }
  }

  // Navbar product search toggle and outside-click dismissal.
  document.addEventListener('click', function (e) {
    var toggle = e.target.closest('[data-navbar-search-toggle]');
    var panel = document.querySelector('[data-navbar-search-panel]');
    if (toggle) {
      var willOpen = toggle.getAttribute('aria-expanded') !== 'true';
      setNavbarSearchOpen(willOpen);
      return;
    }

    if (panel?.classList.contains('is-open') && !e.target.closest('[data-navbar-search-panel]')) {
      setNavbarSearchOpen(false);
    }
  });

  document.addEventListener('keydown', function (e) {
    if (e.key !== 'Escape') return;
    var panel = document.querySelector('[data-navbar-search-panel]');
    if (!panel?.classList.contains('is-open')) return;
    setNavbarSearchOpen(false);
    document.querySelector('[data-navbar-search-toggle]')?.focus();
  });

  // Mobile menu toggle
  document.addEventListener('click', function (e) {
    var btn = e.target.closest('[data-mobile-menu-toggle]');
    if (!btn) return;
    var panel = document.querySelector('[data-mobile-menu-panel]');
    if (!panel) return;
    setNavbarSearchOpen(false);
    panel.classList.toggle('hidden');
  });

  // Close mobile menu when clicking a link
  document.addEventListener('click', function (e) {
    var link = e.target.closest('[data-mobile-menu-link]');
    if (!link) return;
    var panel = document.querySelector('[data-mobile-menu-panel]');
    if (!panel) return;
    panel.classList.add('hidden');
  });

  // Cart count badge (ERPNext shopping cart if available)
  function setCartCount(n) {
    var el = document.querySelector('[data-cart-count]');
    if (!el) return;
    if (!n || n <= 0) {
      el.classList.add('hidden');
      el.textContent = '';
      return;
    }
    el.classList.remove('hidden');
    el.textContent = String(n);
  }

  // Try known globals (depends on your webshop app)
  try {
    if (window.frappe && window.frappe.shopping_cart && typeof window.frappe.shopping_cart.get_cart_count === 'function') {
      window.frappe.shopping_cart.get_cart_count().then(function (r) {
        // sometimes returns {message: count}
        var count = (r && (r.message ?? r)) || 0;
        setCartCount(count);
      });
      return;
    }

    // Fallback: read from localStorage if your cart uses it (custom setups)
    var raw = localStorage.getItem('cart_items_count');
    if (raw) setCartCount(parseInt(raw, 10) || 0);
  } catch (_) {
    // ignore
  }
})();
