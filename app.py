# import flask class
from flask import Flask, render_template, url_for, request, abort, session, redirect, flash
import os
import hmac
import secrets
import re
import smtplib
from order_email import send_order_confirmation
from pathlib import Path
from uuid import uuid4
from werkzeug.utils import secure_filename
from database import initialise_database, seed_products, load_products, place_order, load_order, list_orders, order_stats, update_product, seed_artists, load_artists, save_artist, create_product, set_archived, list_categories, category_details, create_category, archive_category, add_product_variant, edit_product_variant

# initialise flask application
app = Flask(__name__)
# set side_b_secret_key in production to keep carts valid across restarts.
app.secret_key = os.environ.get('SIDE_B_SECRET_KEY', 'side-b-local-development-only')


from seed_data import artists as sample_artists

@app.route("/")
# define route function that will handle reququests
def home():
    # display featured artists and their merchandise
    # sends a response back to the browser
    catalogue = load_artists()
    products = get_products()
    featured = [a for a in catalogue if a.get("featured")]
    featured = (featured + [a for a in catalogue if a not in featured])[:4]
    for artist in featured:
        artist["merch"] = [p for p in products if p["artist_id"] == artist["id"]]
    return render_template("index.html", artists=featured, hero_artist=secrets.choice(featured) if featured else None)


@app.route("/artists")
def artists_page():
    # display all active artists
    return render_template("artists.html", artists=load_artists())


@app.route("/artists/<slug>")
def artist_page(slug):

    # find the artist matching the url
    # find the artist matching the url slug
    for artist in load_artists():
        if artist["slug"] == slug:
            artist["merch"] = [p for p in get_products() if p["artist_id"] == artist["id"]]
            return render_template("artist.html", artist=artist)

    return "Artist not found", 404


@app.context_processor
def shared_navigation():
    # make the cart quantity available to all templates
    return {"cart_count": sum(max(0, int(item.get("quantity", 0))) for item in session.get("cart", []) if str(item.get("quantity", "")).isdigit())}


# initialise and seed the sqlite catalogue on first startup only.
initialise_database()
seed_products(sample_artists)
seed_artists(sample_artists)


def get_products(include_archived=False):
    # load products and attach artist names
    products = load_products(include_archived=include_archived)
    artist_names = {artist["id"]: artist["name"] for artist in load_artists(include_archived=True)}
    for product in products:
        product["artist"] = artist_names.get(product["artist_id"], "Unknown Artist")
    return products


# merch shop page
@app.route("/shop")
def merch_shop():
    # filter and sort merchandise
    products = get_products()
    categories = [c for c in list_categories() if any(p["category"].casefold() == c.casefold() for p in products)]
    artist_names = sorted(set(p["artist"] for p in products))
    # retrieve the selected filters from the url
    selected_category = request.args.get("category", "All")
    selected_artist = request.args.get("artist", "All")
    selected_sort = request.args.get("sort", "default")

    # reset invalid filter values
    if selected_category not in categories:
        selected_category = "All"
    if selected_artist not in artist_names:
        selected_artist = "All"
    if selected_sort not in ("default", "price_asc", "price_desc", "name_asc"):
        selected_sort = "default"

    # apply the selected filters
    if selected_category != "All":
        products = [p for p in products if p["category"] == selected_category]
    if selected_artist != "All":
        products = [p for p in products if p["artist"] == selected_artist]

    # sort the products by price or name
    if selected_sort == "price_asc":
        products.sort(key=lambda p: float(p["price"]))
    elif selected_sort == "price_desc":
        products.sort(key=lambda p: float(p["price"]), reverse=True)
    elif selected_sort == "name_asc":
        products.sort(key=lambda p: p["name"].casefold())

    return render_template("shop.html", products=products, categories=categories,
                           artist_names=artist_names, selected_category=selected_category,
                           selected_artist=selected_artist, selected_sort=selected_sort)

# individual product page
@app.route("/shop/<int:product_id>")
def product_detail(product_id):
    # display a product and related merchandise
    products = get_products()

    # find the product using its id
    product = next(
        (product for product in products if str(product.get("id")) == str(product_id)),
        None,
    )

    print("PRODUCT IDS:", [product.get("id") for product in products])

    if product is None:
        abort(404)

    # get other products from the same artist
    related_products = [
        item
        for item in products
        if item["artist"] == product["artist"]
        and str(item.get("id")) != str(product_id)
    ][:4]

    return render_template(
        "product.html",
        product=product,
        related_products=related_products
    )


# cart stores only ids and quantities; product details come from the catalogue.
def cart_details():
    # calculate cart quantities and totals using current stock
    catalogue = {str(p["id"]): p for p in get_products()}
    items = []
    subtotal = 0.0
    # loop through items saved in the session
    for entry in session.get("cart", []):
        product = catalogue.get(str(entry.get("product_id")))
        if not product:
            continue
        variant = next((v for v in product.get("variants", []) if str(v["id"]) == str(entry.get("variant_id"))), None)
        if product.get("variants") and variant is None:
            continue
        # get the available stock for the product or variant
        stock = int(variant["stock"] if variant else product.get("stock", 0))
        quantity = min(max(1, int(entry.get("quantity", 1))), stock)
        if stock <= 0:
            continue
        price = float(product["price"])
        subtotal += price * quantity
        label = " · ".join(str(variant[k]) for k in ("size", "colour", "edition", "fit", "finish", "option") if variant and variant.get(k))
        items.append({"product": product, "variant": variant, "variant_label": label,
                      "quantity": quantity, "stock": stock, "line_total": price * quantity,
                      "variant_id": entry.get("variant_id", "")})
    return items, round(subtotal, 2)


@app.route("/cart")
def view_cart():
    # display the shopping cart
    items, subtotal = cart_details()
    return render_template("cart.html", items=items, subtotal=subtotal)


@app.route("/cart/add", methods=["POST"])
def add_to_cart():
    # validate stock and add the selected item to the session
    product_id = request.form.get("product_id", "")
    variant_id = request.form.get("variant", "")
    product = next((p for p in get_products() if str(p["id"]) == product_id), None)
    if not product:
        abort(404)
    variant = next((v for v in product.get("variants", []) if str(v["id"]) == variant_id), None)
    if product.get("variants") and variant is None:
        flash("Please select a valid option.")
        return redirect(url_for("product_detail", product_id=product["id"]))
    try:
        quantity = int(request.form.get("quantity", "1"))
    except ValueError:
        quantity = 0
    # get the available stock for the product or variant
    stock = int(variant["stock"] if variant else product.get("stock", 0))
    cart = list(session.get("cart", []))
    existing = next((item for item in cart if str(item["product_id"]) == product_id and str(item.get("variant_id", "")) == variant_id), None)
    current = int(existing["quantity"]) if existing else 0
    # prevent quantities exceeding available stock
    if quantity < 1 or current + quantity > stock:
        flash("Invalid quantity or not enough stock available.")
        return redirect(url_for("product_detail", product_id=product["id"]))
    # increase the quantity or add a new cart item
    if existing:
        existing["quantity"] += quantity
    else:
        cart.append({"product_id": product_id, "variant_id": variant_id, "quantity": quantity})
    session["cart"] = cart
    flash("Added to cart.")
    return redirect(url_for("view_cart"))


@app.route("/cart/update", methods=["POST"])
def update_cart():
    # update or remove a cart item
    product_id = request.form.get("product_id", "")
    variant_id = request.form.get("variant_id", "")
    product = next((p for p in get_products() if str(p["id"]) == product_id), None)
    if not product:
        abort(404)
    variant = next((v for v in product.get("variants", []) if str(v["id"]) == variant_id), None)
    if product.get("variants") and variant is None:
        abort(400)
    try:
        quantity = int(request.form.get("quantity", "0"))
    except ValueError:
        quantity = -1
    # get the available stock for the product or variant
    stock = int(variant["stock"] if variant else product.get("stock", 0))
    cart = list(session.get("cart", []))
    matching = [item for item in cart if str(item["product_id"]) == product_id and str(item.get("variant_id", "")) == variant_id]
    if not matching:
        abort(404)
    # remove the item when the quantity is zero
    if quantity == 0:
        cart = [item for item in cart if item not in matching]
    elif 1 <= quantity <= stock:
        matching[0]["quantity"] = quantity
    else:
        flash("Quantity must be between 1 and available stock.")
        return redirect(url_for("view_cart"))
    session["cart"] = cart
    return redirect(url_for("view_cart"))


# simulated checkout: no payment details are collected.
@app.route("/checkout", methods=["GET", "POST"])
def checkout():
    # validate customer details and save the order
    items, subtotal = cart_details()
    if not session.get("cart") or not items:
        flash("Add something to your cart before checking out.")
        return redirect(url_for("view_cart"))
    if request.method == "POST":
        # retrieve customer details from the form
        customer = {key: request.form.get(key, "").strip() for key in ("name", "email", "phone", "suburb")}
        # validate on the server too: browser-side required/type checks can be bypassed.
        errors = []
        if not 2 <= len(customer["name"]) <= 100 or not re.fullmatch(r"[\w .,'’\-]+", customer["name"], re.UNICODE):
            errors.append("Enter a valid full name (2–100 characters).")
        if len(customer["email"]) > 254 or not re.fullmatch(r"[^\s@]+@[^\s@]+\.[^\s@]{2,}", customer["email"]):
            errors.append("Enter a valid email address.")
        # remove non numeric characters from the phone number
        phone_digits = re.sub(r"\D", "", customer["phone"])
        if not re.fullmatch(r"[+\d() .\-]+", customer["phone"]) or not 8 <= len(phone_digits) <= 15:
            errors.append("Enter a valid phone number (8–15 digits).")
        if not 2 <= len(customer["suburb"]) <= 100 or not re.fullmatch(r"[\w .,'’\-]+", customer["suburb"], re.UNICODE):
            errors.append("Enter a valid suburb (2–100 characters).")
        # display validation errors to the customer
        if errors:
            for error in errors:
                flash(error)
        else:
            try:
                order_id = place_order(customer, session["cart"])
            except ValueError as exc:
                flash(str(exc))
                return redirect(url_for("view_cart"))
            # save the order before sending; email failure must not undo checkout.
            email_status = "not_configured"
            try:
                saved_order, saved_items = load_order(order_id)
                if send_order_confirmation(saved_order, saved_items):
                    email_status = "sent"
            except (OSError, ValueError, smtplib.SMTPException) as exc:
                app.logger.warning("Order %s confirmation email failed: %s", order_id, exc)
                email_status = "failed"
            # clear the cart after a successful order
            session.pop("cart", None)
            session["order_email_status"] = email_status
            session["last_order_id"] = order_id
            return redirect(url_for("order_confirmation", order_id=order_id))
    return render_template("checkout.html", items=items, subtotal=subtotal)


@app.route("/order/<int:order_id>")
def order_confirmation(order_id):
    # display the order belonging to this session
    if session.get("last_order_id") != order_id:
        abort(404)
    order, items = load_order(order_id)
    if not order:
        abort(404)
    return render_template("order_confirmation.html", order=order, items=items, email_status=session.get("order_email_status", "not_configured"))



# admin access is disabled until side_b_admin_password is configured.
def admin_authenticated():
    # check if admin access is enabled and authenticated
    return bool(os.environ.get("SIDE_B_ADMIN_PASSWORD")) and session.get("admin_authenticated") is True


@app.route("/admin/login", methods=["GET", "POST"])
def admin_login():
    # validate the admin password and start an admin session
    if admin_authenticated():
        return redirect(url_for("admin_orders"))
    configured_password = os.environ.get("SIDE_B_ADMIN_PASSWORD", "")
    if request.method == "POST":
        supplied = request.form.get("password", "")
        if configured_password and hmac.compare_digest(supplied, configured_password):
            session.clear()
            session["admin_authenticated"] = True
            # generate a token to protect admin forms
            session["admin_csrf"] = secrets.token_urlsafe(32)
            return redirect(url_for("admin_orders"))
        flash("Incorrect password, or admin access has not been configured.")
    return render_template("admin_login.html", configured=bool(configured_password))


@app.route("/admin/logout", methods=["POST"])
def admin_logout():
    # check the security token and clear the session
    if not admin_authenticated():
        abort(403)
    if not hmac.compare_digest(request.form.get("csrf_token", ""), session.get("admin_csrf", "")):
        abort(403)
    session.clear()
    return redirect(url_for("admin_login"))


@app.route("/admin/orders")
def admin_orders():
    # display orders and statistics
    if not admin_authenticated():
        return redirect(url_for("admin_login"))
    return render_template("admin_orders.html", orders=list_orders(), stats=order_stats())


@app.route("/admin/orders/<int:order_id>")
def admin_order_detail(order_id):
    # display a selected order
    if not admin_authenticated():
        return redirect(url_for("admin_login"))
    order, items = load_order(order_id)
    if not order:
        abort(404)
    return render_template("admin_order_detail.html", order=order, items=items)



@app.route("/admin/categories", methods=["GET", "POST"])
def admin_categories():
    # display and create categories
    if not admin_authenticated():
        return redirect(url_for("admin_login"))
    if request.method == "POST":
        if not hmac.compare_digest(request.form.get("csrf_token", ""), session.get("admin_csrf", "")):
            abort(403)
        try:
            create_category(request.form.get("name", ""))
        except ValueError as exc:
            flash(str(exc))
        else:
            flash("Category created.")
        return redirect(url_for("admin_categories"))
    return render_template("admin_categories.html", categories=category_details())


@app.route("/admin/categories/archive", methods=["POST"])
def admin_category_archive():
    # archive or restore a category
    if not admin_authenticated():
        return redirect(url_for("admin_login"))
    if not hmac.compare_digest(request.form.get("csrf_token", ""), session.get("admin_csrf", "")):
        abort(403)
    try:
        archive_category(request.form.get("name", ""), request.form.get("archived") == "1")
    except LookupError:
        abort(404)
    flash("Category status updated.")
    return redirect(url_for("admin_categories"))


@app.route("/admin/products")
def admin_products():
    # display and search products including archived items
    if not admin_authenticated():
        return redirect(url_for("admin_login"))
    products = get_products(include_archived=True)
    for product in products:
        product["available_stock"] = sum(int(v["stock"]) for v in product["variants"]) if product["variants"] else int(product["stock"])
    query = request.args.get("q", "").strip()
    if query:
        products = [p for p in products if query.casefold() in p["name"].casefold() or query.casefold() in p["artist"].casefold()]
    return render_template("admin_products.html", products=products, query=query)


@app.route("/admin/products/<int:product_id>/edit", methods=["GET", "POST"])
def admin_edit_product(product_id):
    # update product details and stock
    if not admin_authenticated():
        return redirect(url_for("admin_login"))
    product = next((p for p in get_products(include_archived=True) if p["id"] == product_id), None)
    if product is None:
        abort(404)
    if request.method == "POST":
        if not hmac.compare_digest(request.form.get("csrf_token", ""), session.get("admin_csrf", "")):
            abort(403)
        fields = {key: request.form.get(key, "") for key in ("name", "category", "description", "colour", "price", "stock")}
        variant_stock = {str(v["id"]): str(v["stock"]) for v in product["variants"]}
        try:
            fields["image"] = store_image(request.files.get("image"), "" if request.form.get("remove_image") == "1" else (product.get("image") or ""))
            update_product(product_id, fields, variant_stock)
        except ValueError as exc:
            flash(str(exc))
        else:
            flash("Product updated successfully.")
            return redirect(url_for("admin_edit_product", product_id=product_id))
    return render_template("admin_edit_product.html", product=product, categories=list_categories())



@app.route("/admin/products/<int:product_id>/variants/new", methods=["POST"])
def admin_add_variant(product_id):
    # add a product option
    if not admin_authenticated():
        return redirect(url_for("admin_login"))
    if not hmac.compare_digest(request.form.get("csrf_token", ""), session.get("admin_csrf", "")):
        abort(403)
    try:
        add_product_variant(product_id, {key: request.form.get(key, "") for key in
                            ("size", "edition", "fit", "finish", "option", "stock")})
    except ValueError as exc:
        flash(str(exc))
    except LookupError:
        abort(404)
    else:
        flash("Product option added successfully.")
    return redirect(url_for("admin_edit_product", product_id=product_id))


@app.route("/admin/products/<int:product_id>/variants/<variant_id>/edit", methods=["POST"])
def admin_edit_variant(product_id, variant_id):
    # update a product option
    if not admin_authenticated():
        return redirect(url_for("admin_login"))
    if not hmac.compare_digest(request.form.get("csrf_token", ""), session.get("admin_csrf", "")):
        abort(403)
    try:
        edit_product_variant(product_id, variant_id, {key: request.form.get(key, "") for key in
                             ("size", "edition", "fit", "finish", "option", "stock")})
    except ValueError as exc:
        flash(str(exc))
    except LookupError:
        abort(404)
    else:
        flash("Product option updated successfully.")
    return redirect(url_for("admin_edit_product", product_id=product_id))


# images are saved as files, not database blobs. only image types are accepted.
UPLOAD_EXTENSIONS = {".jpg", ".jpeg", ".png", ".webp", ".gif"}
app.config["MAX_CONTENT_LENGTH"] = 8 * 1024 * 1024


def store_image(upload, existing=""):
    # validate and save uploaded images
    if not upload or not upload.filename:
        return existing
    extension = Path(secure_filename(upload.filename)).suffix.lower()
    if extension not in UPLOAD_EXTENSIONS:
        raise ValueError("Upload a JPG, PNG, WebP or GIF image.")
    # check the actual file header
    header = upload.stream.read(32)
    upload.stream.seek(0)
    valid = (header.startswith(bytes.fromhex("ffd8ff")) and extension in {".jpg", ".jpeg"}) or (
        header.startswith(bytes.fromhex("89504e470d0a1a0a")) and extension == ".png") or (
        header.startswith((b"GIF87a", b"GIF89a")) and extension == ".gif") or (
        header.startswith(b"RIFF") and header[8:12] == b"WEBP" and extension == ".webp")
    if not valid:
        raise ValueError("That file is not a recognised image.")
    # create the upload folder if needed
    folder = Path(app.static_folder) / "images" / "uploads"
    folder.mkdir(parents=True, exist_ok=True)
    # generate a unique image filename
    filename = uuid4().hex + extension
    upload.save(folder / filename)
    return "images/uploads/" + filename


@app.route("/admin/artists")
def admin_artists():
    # display artists including archived artists
    if not admin_authenticated():
        return redirect(url_for("admin_login"))
    return render_template("admin_artists.html", artists=load_artists(include_archived=True))


@app.route("/admin/artists/new", methods=["GET", "POST"])
@app.route("/admin/artists/<int:artist_id>/edit", methods=["GET", "POST"])
def admin_artist_form(artist_id=None):
    # create or edit an artist and their images
    if not admin_authenticated():
        return redirect(url_for("admin_login"))
    artist = next((a for a in load_artists(include_archived=True) if a["id"] == artist_id), None)
    if artist_id is not None and artist is None:
        abort(404)
    if request.method == "POST":
        if not hmac.compare_digest(request.form.get("csrf_token", ""), session.get("admin_csrf", "")):
            abort(403)
        try:
            fields = {key: request.form.get(key, "") for key in
                      ("name", "slug", "genre", "description", "biography")}
            fields["featured"] = request.form.get("featured") == "1"
            fields["image"] = store_image(request.files.get("image"), "" if request.form.get("remove_image") == "1" else (artist["image"] if artist else ""))
            fields["portrait"] = store_image(request.files.get("portrait"), "" if request.form.get("remove_portrait") == "1" else (artist["portrait"] if artist else ""))
            existing_gallery = list(artist["gallery"]) if artist else []
            removed = set(request.form.getlist("remove_gallery"))
            gallery = [path for path in existing_gallery if path not in removed]
            gallery.extend(store_image(upload) for upload in request.files.getlist("gallery") if upload.filename)
            fields["gallery"] = gallery
            saved_id = save_artist(fields, artist_id)
        except ValueError as exc:
            flash(str(exc))
        else:
            flash("Artist saved.")
            return redirect(url_for("admin_artists"))
    return render_template("admin_artist_form.html", artist=artist)


@app.route("/admin/products/new", methods=["GET", "POST"])
def admin_new_product():
    # create a new merchandise product
    if not admin_authenticated():
        return redirect(url_for("admin_login"))
    if request.method == "POST":
        if not hmac.compare_digest(request.form.get("csrf_token", ""), session.get("admin_csrf", "")):
            abort(403)
        try:
            fields = {key: request.form.get(key, "") for key in
                      ("artist_id", "name", "category", "description", "price", "colour", "stock")}
            fields["image"] = store_image(request.files.get("image"))
            product_id = create_product(fields)
        except ValueError as exc:
            flash(str(exc))
        else:
            flash("Product created.")
            return redirect(url_for("admin_products"))
    return render_template("admin_new_product.html", artists=load_artists(), categories=list_categories())


@app.route("/admin/<kind>/<int:record_id>/archive", methods=["POST"])
def admin_archive(kind, record_id):
    # archive or restore an artist or product
    if not admin_authenticated():
        return redirect(url_for("admin_login"))
    if kind not in ("artists", "products"):
        abort(404)
    if not hmac.compare_digest(request.form.get("csrf_token", ""), session.get("admin_csrf", "")):
        abort(403)
    try:
        set_archived(kind, record_id, request.form.get("archived") == "1")
    except LookupError:
        abort(404)
    flash(("Archived" if request.form.get("archived") == "1" else "Restored") + " successfully.")
    return redirect(url_for("admin_artists" if kind == "artists" else "admin_products"))


# runs when everything before it is correct
if __name__ == "__main__":
    # starts the server
    app.run(debug=True, port=5001)
