// side b. product page interactions
document.addEventListener("DOMContentLoaded", () => {
    // get the main image and thumbnails
    const mainImage = document.getElementById("mainProductImage");
    const thumbnails = document.querySelectorAll(".product-thumbnail");

    // change the main image when a thumbnail is clicked
    thumbnails.forEach(thumbnail => {
        thumbnail.addEventListener("click", () => {
            if (mainImage) mainImage.src = thumbnail.dataset.image;
            thumbnails.forEach(item => item.classList.remove("active"));
            thumbnail.classList.add("active");
        });
    });

    // get the product form controls
    const form = document.getElementById("productForm");
    const quantityInput = document.getElementById("productQuantity");
    const decreaseButton = document.getElementById("decreaseQuantity");
    const increaseButton = document.getElementById("increaseQuantity");
    const variantSelect = document.getElementById("productVariant");
    const stockMessage = document.getElementById("stockMessage");
    const cartMessage = document.getElementById("cartMessage");
    let addButton = null;
    if (form) {
        addButton = form.querySelector(".product-add-cart");
    }

    if (!form || !quantityInput || !decreaseButton || !increaseButton) return;

    // each variant has its own stock. if no variants exist, use product stock.
    const productStock = Number(quantityInput.max) || 0;

    // get stock for the selected option
    function availableStock() {
        if (!variantSelect) return productStock;
        if (!variantSelect.value) return 0;
        const option = variantSelect.options[variantSelect.selectedIndex];
        return Math.max(0, Number(option.dataset.stock) || 0);
    }

    // update the quantity limits and stock message
    function updateStock() {
        const stock = availableStock();
        const waitingForVariant = variantSelect && !variantSelect.value;
        quantityInput.max = String(stock);
        quantityInput.value = String(Math.min(Math.max(1, Number(quantityInput.value) || 1), Math.max(1, stock)));
        increaseButton.disabled = stock === 0 || Number(quantityInput.value) >= stock;
        decreaseButton.disabled = stock === 0 || Number(quantityInput.value) <= 1;
        // explain why the cart button is disabled
        if (addButton) {
            addButton.disabled = stock === 0;
            if (waitingForVariant) {
                addButton.textContent = "Select an option first";
            } else if (stock === 0) {
                addButton.textContent = "Out of stock";
            } else {
                addButton.textContent = "Add to Cart";
            }
        }
        if (stockMessage) {
            if (waitingForVariant) {
                stockMessage.textContent = "No option selected. Please choose an option above.";
            } else if (stock === 0) {
                stockMessage.textContent = "Out of stock.";
            } else {
                stockMessage.textContent = stock + " available";
            }
        }
    }

    // decrease the quantity
    decreaseButton.addEventListener("click", () => {
        quantityInput.value = String(Math.max(1, Number(quantityInput.value) - 1));
        updateStock();
    });

    // increase the quantity
    increaseButton.addEventListener("click", () => {
        quantityInput.value = String(Math.min(availableStock(), Number(quantityInput.value) + 1));
        updateStock();
    });

    // reset the quantity when the option changes
    if (variantSelect) variantSelect.addEventListener("change", () => {
        quantityInput.value = "1";
        if (cartMessage) cartMessage.textContent = "";
        updateStock();
    });

    // allow the form to post to flask; browser validates required variant.

    updateStock();
});
