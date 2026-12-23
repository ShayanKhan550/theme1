// theme1 full shopping cart override (v16 safe)

(function () {

    // Wait until frappe is ready
    frappe.ready(function () {

        // Ensure namespace exists
        window.webshop = window.webshop || {};
        webshop.webshop = webshop.webshop || {};
        webshop.webshop.shopping_cart = webshop.webshop.shopping_cart || {};

        const shopping_cart = webshop.webshop.shopping_cart;

        function show_cart_alert(message, type = "error") {
            let alert = document.getElementById("cart-page-alert");
            if (!alert) {
                alert = document.createElement("div");
                alert.id = "cart-page-alert";
                alert.setAttribute("role", "alert");
                document.querySelector("main")?.prepend(alert);
            }

            const isError = type === "error";
            alert.className = "alert mb-6 " + (isError ? "alert-danger" : "alert-success");
            alert.textContent = message;
            alert.classList.remove("hidden");
            alert.scrollIntoView({ behavior: "smooth", block: "start" });
        }

        function get_server_message(data) {
            if (!data) return "";
            if (data._server_messages) {
                try {
                    const messages = JSON.parse(data._server_messages).map((message) => {
                        try {
                            return JSON.parse(message).message || message;
                        } catch {
                            return message;
                        }
                    });
                    return messages.join(" ");
                } catch {
                    return data._server_messages;
                }
            }
            return data.exception || data.exc || data.message?.message || data.message || "";
        }

        /* ==========================================================
           GUEST CART HELPERS
        ========================================================== */

        function get_guest_cart() {
            return JSON.parse(localStorage.getItem("guest_cart") || "[]");
        }

        function set_guest_cart(cart) {
            localStorage.setItem("guest_cart", JSON.stringify(cart));
        }

        function get_guest_cart_count() {
            let cart = get_guest_cart();
            return cart.reduce((t, i) => t + parseFloat(i.qty || 0), 0);
        }

        /* ==========================================================
           UPDATE CART
        ========================================================== */

        shopping_cart.update_cart = function (opts) {

            // 🟢 GUEST
            // if (frappe.session.user === "Guest") {

            //     let cart = get_guest_cart();
            //     let existing = cart.find(i => i.item_code === opts.item_code);

            //     if (existing) {
            //         existing.qty += parseFloat(opts.qty);
            //     } else {
            //         cart.push({
            //             item_code: opts.item_code,
            //             qty: parseFloat(opts.qty)
            //         });
            //     }

            //     set_guest_cart(cart);
            //     shopping_cart.set_cart_count(true);

            //     if (opts.callback) {
            //         opts.callback({ message: { guest: true } });
            //     }

                 
            // }

            // 🟢 LOGGED-IN
            return frappe.call({
                type: "POST",
                method: "theme1.theme1.shopping_cart.cart.update_cart",
                args: {
                    item_code: opts.item_code,
                    qty: opts.qty,
                    with_items: opts.with_items || 0
                },
                btn: opts.btn,
                callback: function (r) {
                    shopping_cart.set_cart_count(true);
                    if (opts.callback) opts.callback(r);
                }
            });
        };

        /* ==========================================================
           CART COUNT
        ========================================================== */

        shopping_cart.set_cart_count = function (animate = false) {
            $(".btremovecouponcode").off('click');
            $(".btremovecouponcode").on("click", function() {
                var btn = this;
                 frappe.call({
                    type: "POST",
                    method: "theme1.theme1.shopping_cart.cart.remove_coupon_code",
                    btn: btn,
                    callback: function(r) {
                        if (r && r.message){
                            window.location.reload();
                        }
                    }
                });
            });
            $(".btcoupon").off('click');
            $(".btcoupon").on("click", function() {
                var btn = this;
                frappe.call({
                    type: "POST",
                    method: "theme1.theme1.shopping_cart.cart.apply_coupon_code",
                    btn: btn,
                    args : {
                        applied_code : $('.txtcoupon').val(),
                        applied_referral_sales_partner: $('.txtreferral_sales_partner').val()
                    },
                    callback: function(r) {
                        if (r && r.message){
                            location.reload();
                        }
                    }
                });
            });
            $(".btnplaceorder").off('click');
            $(".btnplaceorder").on("click", function() {
                const checkoutForm = document.getElementById("checkout_form");
                const placeOrderButton = this;

                if (!checkoutForm) {
                    show_cart_alert("Checkout form is missing. Please refresh the page and try again.");
                    return;
                }

                if (!checkoutForm.checkValidity()) {
                    show_cart_alert("Please fill all required contact and shipping information before placing the order.");
                    checkoutForm.reportValidity();
                    const firstInvalid = checkoutForm.querySelector(":invalid");
                    if (firstInvalid) {
                        firstInvalid.focus({ preventScroll: true });
                    }
                    return;
                }

                // Replace this with your actual cart array
                let cartItemsArray = window.cartItems || [];
                if (!cartItemsArray.length) {
                    show_cart_alert("Your cart is empty. Please add an item before placing the order.");
                    return;
                }

                checkoutForm.querySelectorAll('input[name="cart_items"]').forEach((input) => input.remove());
                let hiddenInput = document.createElement("input");
                hiddenInput.type = "hidden";
                hiddenInput.name = "cart_items";
                hiddenInput.value = JSON.stringify(cartItemsArray);
                checkoutForm.appendChild(hiddenInput);
                
                const csrf_token = frappe.csrf_token;
                    placeOrderButton.disabled = true;
                    fetch("/api/method/theme1.cart.place_order", {
                        method: "POST",
                        credentials: "include",  
                        headers: {
                            "X-Frappe-CSRF-Token": csrf_token
                        },
                        body: new FormData(checkoutForm)
                    })
                    .then(res => res.json())
                    .then(data => {
                        if (data.exc || data.exception) {
                            show_cart_alert(get_server_message(data) || "Could not place the order. Please review the form and try again.");
                            return;
                        }

                        if (data.message && data.message.success) {
                            show_cart_alert("Your order was created successfully.", "success");

                            window.location.href = '/thank-you?name=' + encodeURIComponent(data.message.name) + '&token=' + encodeURIComponent(data.message.receipt_token || '');
                        } else {
                            console.error(data);
                            show_cart_alert(get_server_message(data) || "Could not place the order. Please review the form and try again.");
                        }
                    })
                    .catch(err => {
                        console.error(err);
                        show_cart_alert("Could not reach the server. Please check your connection and try again.");
                    })
                    .finally(() => {
                        placeOrderButton.disabled = false;
                    });
            });
             $(".cart-items").off('click', '.remove-cart-item');
            $(".cart-items").on("click", ".remove-cart-item", (e) => {
                const $remove_cart_item_btn = $(e.currentTarget);
                var item_code = $remove_cart_item_btn.data("item-code");

                shopping_cart.shopping_cart_update({
                    item_code: item_code,
                    qty: 0
                });
            });
            $(".cart-items").off('click', '.number-spinner button');

            $(".cart-items").on('click', '.number-spinner button', function () {
                var btn = $(this),
                    input = btn.closest('.number-spinner').find('input'),
                    oldValue = input.val().trim(),
                    newVal = 0;

                if (btn.attr('data-dir') == 'up') {
                    newVal = parseInt(oldValue) + 1;
                } else {
                    if (oldValue > 1) {
                        newVal = parseInt(oldValue) - 1;
                    }
                }
                input.val(newVal);

                let notes = input.closest("td").siblings().find(".notes").text().trim();
                var item_code = input.attr("data-item-code");
                shopping_cart.shopping_cart_update({
                    item_code,
                    qty: newVal,
                    additional_notes: notes
                });
            });
            let count = 0;
            if (frappe.session.user === "Guest") {
                count = get_guest_cart_count();
            } else {
                count = frappe.get_cookie("cart_count") || 0;
            }

            const $cart = $('.cart-icon');
            const $badge = $cart.find("#cart-count");

            if (parseInt(count) > 0) {

                $cart.show();

                if ($badge.length) {
                    $badge.text(count);
                } else {
                    $cart.append(`<span id="cart-count">${count}</span>`);
                }

                if (animate) {
                    $cart.addClass("cart-animate");
                    setTimeout(() => {
                        $cart.removeClass("cart-animate");
                    }, 500);
                }

            } else {
                $cart.hide();
            }
        };

        /* ==========================================================
           ADD TO CART BUTTON
        ========================================================== */

        $('.page_content').off('click', '.btn-add-to-cart-list');

        $('.page_content').on('click', '.btn-add-to-cart-list', function (e) {

            const $btn = $(this);
            const item_code = $btn.data('item-code');

            $btn.prop('disabled', true);

            shopping_cart.update_cart({
                item_code: item_code,
                qty: 1,
                btn: $btn,
                callback: function () {
                    $btn.prop('disabled', false);
                }
            });

        });

        // Initialize count on load
        shopping_cart.set_cart_count();

    });

})();
