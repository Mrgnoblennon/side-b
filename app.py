# import flask class
from flask import (
    Flask,
    render_template,
    url_for,
    request,
    abort,
    session,
    redirect,
    flash,
)
import os
import hmac
import secrets
import re
import smtplib
from order_email import send_order_confirmation
from pathlib import Path
from urllib.parse import urlsplit, quote
import cloudinary
import cloudinary.uploader
from cloudinary.exceptions import Error as CloudinaryError
from werkzeug.utils import secure_filename
from database import (
    initialise_database,
    seed_products,
    load_products,
    place_order,
    load_order,
    list_orders,
    order_stats,
    update_product,
    seed_artists,
    load_artists,
    save_artist,
    create_product,
    set_archived,
    list_categories,
    category_details,
    create_category,
    archive_category,
    add_product_variant,
    edit_product_variant,
)

# initialise flask application
app = Flask(__name__)
# set side_b_secret_key in production to keep carts valid across restarts.
app.secret_key = os.environ.get("SIDE_B_SECRET_KEY", "side-b-local-development-only")


# resolve cloudinary urls and existing local image paths
@app.template_global()
def image_url(path):
    if not path:
        return url_for("static", filename="images/placeholders/product-placeholder.png")
    path = str(path)
    parsed = urlsplit(path)
    if parsed.scheme == "https" and parsed.netloc == "res.cloudinary.com":
        return quote(path, safe=":/?&=%#,+-._~")
    return url_for("static", filename=path.lstrip("/"))


# configure cloudinary using environment variables
cloudinary.config(
    cloud_name=os.getenv("CLOUDINARY_CLOUD_NAME"),
    api_key=os.getenv("CLOUDINARY_API_KEY"),
    api_secret=os.getenv("CLOUDINARY_API_SECRET"),
    secure=True,
)


from seed_data import artists as sample_artists


@app.route("/")
# define route function that will handle reququests
def home():
    # sends a response back to the browser
    catalogue = load_artists()
    products = get_products()
    # loop through catalogue and create a new list of artists who are featured
    featured = [artist for artist in catalogue if artist.get("featured")]
    # diplay up to 4 featured artists
    featured = (featured + [artist for artist in catalogue if artist not in featured])[
        :4
    ]
    # loop through featured artists
    for artist in featured:
        # attach artist's merch to artist by looping through products to check that product's artist id matches artists id
        artist["merch"] = [
            product for product in products if product["artist_id"] == artist["id"]
        ]
    return render_template("index.html", artists=featured)


@app.route("/artists")
def artists_page():
    return render_template("artists.html", artists=load_artists())


@app.route("/artists/<slug>")
def artist_page(slug):

    # find the artist matching the url slug
    for artist in load_artists():

        # check if the artist slug matches the url
        if artist["slug"] == slug:
            # get products belonging to this artist
            artist["merch"] = [
                product
                for product in get_products()
                if product["artist_id"] == artist["id"]
            ]
            return render_template("artist.html", artist=artist)

    return "Artist not found", 404


@app.context_processor
# make the cart count available to all templates
def shared_navigation():
    return {
        "cart_count": sum(
            max(0, int(item.get("quantity", 0)))
            for item in session.get("cart", [])
            if str(item.get("quantity", "")).isdigit()
        )
    }


# initialise and seed the sqlite catalogue on first startup only.
initialise_database()
seed_products(sample_artists)
seed_artists(sample_artists)


# retrieve products and attach their artist names
def get_products(include_archived=False):
    products = load_products(include_archived=include_archived)
    # create a dictionary of artist ids and names
    artist_names = {
        artist["id"]: artist["name"] for artist in load_artists(include_archived=True)
    }
    for product in products:
        # attach the artist name to the product
        product["artist"] = artist_names.get(product["artist_id"], "Unknown Artist")
    return products


# merch shop page
@app.route("/shop")
def merch_shop():
    # filter and sort merchandise
    products = get_products()
    # only show categories that contain products
    categories = [
        c
        for c in list_categories()
        if any(p["category"].casefold() == c.casefold() for p in products)
    ]
    # get a sorted list of unique artist names
    artist_names = sorted(set(p["artist"] for p in products))
    selected_category = request.args.get("category", "All")
    selected_artist = request.args.get("artist", "All")
    selected_sort = request.args.get("sort", "default")

    if selected_category not in categories:
        selected_category = "All"
    if selected_artist not in artist_names:
        selected_artist = "All"
    if selected_sort not in ("default", "price_asc", "price_desc", "name_asc"):
        selected_sort = "default"

    if selected_category != "All":
        products = [p for p in products if p["category"] == selected_category]
    if selected_artist != "All":
        products = [p for p in products if p["artist"] == selected_artist]

    if selected_sort == "price_asc":
        products.sort(key=lambda p: float(p["price"]))
    elif selected_sort == "price_desc":
        products.sort(key=lambda p: float(p["price"]), reverse=True)
    elif selected_sort == "name_asc":
        products.sort(key=lambda p: p["name"].casefold())

    return render_template(
        "shop.html",
        products=products,
        categories=categories,
        artist_names=artist_names,
        selected_category=selected_category,
        selected_artist=selected_artist,
        selected_sort=selected_sort,
    )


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

    # return a not found error if the product does not exist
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
        "product.html", product=product, related_products=related_products
    )


# cart stores only ids and quantities; product details come from the catalogue.
def cart_details():
    catalogue = {str(p["id"]): p for p in get_products()}
    items = []
    subtotal = 0.0
    for entry in session.get("cart", []):
        product = catalogue.get(str(entry.get("product_id")))
        if not product:
            continue
        # find the selected product option
        variant = next(
            (
                v
                for v in product.get("variants", [])
                if str(v["id"]) == str(entry.get("variant_id"))
            ),
            None,
        )
        # check that a valid option has been selected
        if product.get("variants") and variant is None:
            continue
        stock = int(variant["stock"] if variant else product.get("stock", 0))
        # limit the quantity to the available stock
        quantity = min(max(1, int(entry.get("quantity", 1))), stock)
        if stock <= 0:
            continue
        price = float(product["price"])
        # add the cost of this item to the subtotal
        subtotal += price * quantity
        # combine the selected option details into a label
        label = " · ".join(
            str(variant[k])
            for k in ("size", "colour", "edition", "fit", "finish", "option")
            if variant and variant.get(k)
        )
        # add the product details and total to the cart items
        items.append(
            {
                "product": product,
                "variant": variant,
                "variant_label": label,
                "quantity": quantity,
                "stock": stock,
                "line_total": price * quantity,
                "variant_id": entry.get("variant_id", ""),
            }
        )
    return items, round(subtotal, 2)


@app.route("/cart")
# display the shopping cart
def view_cart():
    # display the shopping cart
    items, subtotal = cart_details()
    return render_template("cart.html", items=items, subtotal=subtotal)


@app.route("/cart/add", methods=["POST"])
# add a product to the cart
def add_to_cart():
    product_id = request.form.get("product_id", "")
    variant_id = request.form.get("variant", "")
    # find the matching product
    product = next((p for p in get_products() if str(p["id"]) == product_id), None)
    if not product:
        abort(404)
    # find the selected product option
    variant = next(
        (v for v in product.get("variants", []) if str(v["id"]) == variant_id), None
    )
    # check that a valid option has been selected
    if product.get("variants") and variant is None:
        flash("Please select a valid option.")
        return redirect(url_for("product_detail", product_id=product["id"]))
    try:
        # convert the submitted quantity to an integer
        quantity = int(request.form.get("quantity", "1"))
    except ValueError:
        quantity = 0
    stock = int(variant["stock"] if variant else product.get("stock", 0))
    # retrieve the current cart from the session
    cart = list(session.get("cart", []))
    # check if the same product and option are already in the cart
    existing = next(
        (
            item
            for item in cart
            if str(item["product_id"]) == product_id
            and str(item.get("variant_id", "")) == variant_id
        ),
        None,
    )
    current = int(existing["quantity"]) if existing else 0
    if quantity < 1 or current + quantity > stock:
        flash("Invalid quantity or not enough stock available.")
        return redirect(url_for("product_detail", product_id=product["id"]))
    if existing:
        existing["quantity"] += quantity
    else:
        # add a new item to the cart
        cart.append(
            {"product_id": product_id, "variant_id": variant_id, "quantity": quantity}
        )
    # save the updated cart in the session
    session["cart"] = cart
    flash("Added to cart.")
    return redirect(url_for("view_cart"))


@app.route("/cart/update", methods=["POST"])
# update or remove a cart item
def update_cart():
    product_id = request.form.get("product_id", "")
    variant_id = request.form.get("variant_id", "")
    # find the matching product
    product = next((p for p in get_products() if str(p["id"]) == product_id), None)
    if not product:
        abort(404)
    # find the selected product option
    variant = next(
        (v for v in product.get("variants", []) if str(v["id"]) == variant_id), None
    )
    # check that a valid option has been selected
    if product.get("variants") and variant is None:
        abort(400)
    try:
        # convert the submitted quantity to an integer
        quantity = int(request.form.get("quantity", "0"))
    except ValueError:
        quantity = -1
    stock = int(variant["stock"] if variant else product.get("stock", 0))
    # retrieve the current cart from the session
    cart = list(session.get("cart", []))
    # find cart entries matching the product and option
    matching = [
        item
        for item in cart
        if str(item["product_id"]) == product_id
        and str(item.get("variant_id", "")) == variant_id
    ]
    if not matching:
        abort(404)
    if quantity == 0:
        cart = [item for item in cart if item not in matching]
    # update the quantity if enough stock is available
    elif 1 <= quantity <= stock:
        matching[0]["quantity"] = quantity
    else:
        flash("Quantity must be between 1 and available stock.")
        return redirect(url_for("view_cart"))
    # save the updated cart in the session
    session["cart"] = cart
    return redirect(url_for("view_cart"))


# simulated checkout: no payment details are collected.
@app.route("/checkout", methods=["GET", "POST"])
# process the checkout form
def checkout():
    # validate customer details and save the order
    items, subtotal = cart_details()
    # prevent checkout when the cart is empty
    if not session.get("cart") or not items:
        flash("Add something to your cart before checking out.")
        return redirect(url_for("view_cart"))
    if request.method == "POST":
        customer = {
            key: request.form.get(key, "").strip()
            for key in ("name", "email", "phone", "suburb")
        }
        # validate on the server too: browser-side required/type checks can be bypassed.
        errors = []
        # validate the customer name
        if not 2 <= len(customer["name"]) <= 100 or not re.fullmatch(
            r"[\w .,'’\-]+", customer["name"], re.UNICODE
        ):
            errors.append("Enter a valid full name (2–100 characters).")
        # validate the email address
        if len(customer["email"]) > 254 or not re.fullmatch(
            r"[^\s@]+@[^\s@]+\.[^\s@]{2,}", customer["email"]
        ):
            errors.append("Enter a valid email address.")
        phone_digits = re.sub(r"\D", "", customer["phone"])
        if (
            not re.fullmatch(r"[+\d() .\-]+", customer["phone"])
            or not 8 <= len(phone_digits) <= 15
        ):
            errors.append("Enter a valid phone number (8–15 digits).")
        # validate the suburb
        if not 2 <= len(customer["suburb"]) <= 100 or not re.fullmatch(
            r"[\w .,'’\-]+", customer["suburb"], re.UNICODE
        ):
            errors.append("Enter a valid suburb (2–100 characters).")
        if errors:
            for error in errors:
                flash(error)
        else:
            try:
                # save the order using the customer details and cart
                order_id = place_order(customer, session["cart"])
            except ValueError as exc:
                flash(str(exc))
                return redirect(url_for("view_cart"))
            # save the order before sending; email failure must not undo checkout.
            email_status = "not_configured"
            try:
                # retrieve the saved order for the confirmation email
                saved_order, saved_items = load_order(order_id)
                # send the confirmation email if email is configured
                if send_order_confirmation(saved_order, saved_items):
                    email_status = "sent"
            except (OSError, ValueError, smtplib.SMTPException) as exc:
                app.logger.warning(
                    "Order %s confirmation email failed: %s", order_id, exc
                )
                email_status = "failed"
            # clear the cart after a successful order
            session.pop("cart", None)
            session["order_email_status"] = email_status
            session["last_order_id"] = order_id
            return redirect(url_for("order_confirmation", order_id=order_id))
    return render_template("checkout.html", items=items, subtotal=subtotal)


@app.route("/order/<int:order_id>")
# display the completed order
def order_confirmation(order_id):
    # only show the order confirmation to the session that placed it
    if session.get("last_order_id") != order_id:
        abort(404)
    order, items = load_order(order_id)
    if not order:
        abort(404)
    return render_template(
        "order_confirmation.html",
        order=order,
        items=items,
        email_status=session.get("order_email_status", "not_configured"),
    )


# admin access is disabled until side_b_admin_password is configured.
def admin_authenticated():
    # check if admin access is enabled and authenticated
    return (
        bool(os.environ.get("SIDE_B_ADMIN_PASSWORD"))
        and session.get("admin_authenticated") is True
    )


@app.route("/admin/login", methods=["GET", "POST"])
# handle admin login
def admin_login():
    # validate the admin password and start an admin session
    if admin_authenticated():
        return redirect(url_for("admin_orders"))
    # get the admin password from the environment
    configured_password = os.environ.get("SIDE_B_ADMIN_PASSWORD", "")
    if request.method == "POST":
        supplied = request.form.get("password", "")
        # compare the submitted password with the configured password
        if configured_password and hmac.compare_digest(supplied, configured_password):
            session.clear()
            session["admin_authenticated"] = True
            session["admin_csrf"] = secrets.token_urlsafe(32)
            return redirect(url_for("admin_orders"))
        flash("Incorrect password, or admin access has not been configured.")
    return render_template("admin_login.html", configured=bool(configured_password))


@app.route("/admin/logout", methods=["POST"])
# log the admin out
def admin_logout():
    if not admin_authenticated():
        abort(403)
    # check the security token to verify the form submission
    if not hmac.compare_digest(
        request.form.get("csrf_token", ""), session.get("admin_csrf", "")
    ):
        abort(403)
    session.clear()
    return redirect(url_for("admin_login"))


@app.route("/admin/orders")
# display all orders and order statistics
def admin_orders():
    if not admin_authenticated():
        return redirect(url_for("admin_login"))
    return render_template(
        "admin_orders.html", orders=list_orders(), stats=order_stats()
    )


@app.route("/admin/orders/<int:order_id>")
# display the details of an individual order
def admin_order_detail(order_id):
    if not admin_authenticated():
        return redirect(url_for("admin_login"))
    order, items = load_order(order_id)
    if not order:
        abort(404)
    return render_template("admin_order_detail.html", order=order, items=items)


@app.route("/admin/categories", methods=["GET", "POST"])
# display and create product categories
def admin_categories():
    if not admin_authenticated():
        return redirect(url_for("admin_login"))
    if request.method == "POST":
        # check the security token to verify the form submission
        if not hmac.compare_digest(
            request.form.get("csrf_token", ""), session.get("admin_csrf", "")
        ):
            abort(403)
        try:
            # create a category using the submitted name
            create_category(request.form.get("name", ""))
        except ValueError as exc:
            flash(str(exc))
        else:
            flash("Category created.")
        return redirect(url_for("admin_categories"))
    return render_template("admin_categories.html", categories=category_details())


@app.route("/admin/categories/archive", methods=["POST"])
# archive or restore a category
def admin_category_archive():
    if not admin_authenticated():
        return redirect(url_for("admin_login"))
    # check the security token to verify the form submission
    if not hmac.compare_digest(
        request.form.get("csrf_token", ""), session.get("admin_csrf", "")
    ):
        abort(403)
    try:
        # archive or restore the selected category
        archive_category(
            request.form.get("name", ""), request.form.get("archived") == "1"
        )
    except LookupError:
        abort(404)
    flash("Category status updated.")
    return redirect(url_for("admin_categories"))


@app.route("/admin/products")
# display and search products in the admin area
def admin_products():
    if not admin_authenticated():
        return redirect(url_for("admin_login"))
    products = get_products(include_archived=True)
    for product in products:
        # calculate the total stock across product options
        product["available_stock"] = (
            sum(int(v["stock"]) for v in product["variants"])
            if product["variants"]
            else int(product["stock"])
        )
    # get the search term from the url
    query = request.args.get("q", "").strip()
    # filter products by name or artist
    if query:
        products = [
            p
            for p in products
            if query.casefold() in p["name"].casefold()
            or query.casefold() in p["artist"].casefold()
        ]
    return render_template("admin_products.html", products=products, query=query)


@app.route("/admin/products/<int:product_id>/edit", methods=["GET", "POST"])
# edit an existing product
def admin_edit_product(product_id):
    if not admin_authenticated():
        return redirect(url_for("admin_login"))
    # find the matching product
    product = next(
        (p for p in get_products(include_archived=True) if p["id"] == product_id), None
    )
    # return a not found error if the product does not exist
    if product is None:
        abort(404)
    if request.method == "POST":
        # check the security token to verify the form submission
        if not hmac.compare_digest(
            request.form.get("csrf_token", ""), session.get("admin_csrf", "")
        ):
            abort(403)
        # collect the submitted form values
        fields = {
            key: request.form.get(key, "")
            for key in ("name", "category", "description", "colour", "price", "stock")
        }
        # store the existing stock for each product option
        variant_stock = {str(v["id"]): str(v["stock"]) for v in product["variants"]}
        try:
            # use the artist and selected category for the image folder
            folder = product_image_folder(product["artist_id"], fields["category"])
            fields["image"] = store_image(
                request.files.get("image"),
                (
                    ""
                    if request.form.get("remove_image") == "1"
                    else (product.get("image") or "")
                ),
                folder=folder,
            )
            # save the updated product details
            update_product(product_id, fields, variant_stock)
        except ValueError as exc:
            flash(str(exc))
        else:
            flash("Product updated successfully.")
            return redirect(url_for("admin_edit_product", product_id=product_id))
    return render_template(
        "admin_edit_product.html", product=product, categories=list_categories()
    )


@app.route("/admin/products/<int:product_id>/variants/new", methods=["POST"])
# add a product option
def admin_add_variant(product_id):
    if not admin_authenticated():
        return redirect(url_for("admin_login"))
    # check the security token to verify the form submission
    if not hmac.compare_digest(
        request.form.get("csrf_token", ""), session.get("admin_csrf", "")
    ):
        abort(403)
    try:
        # create a new option for the product
        add_product_variant(
            product_id,
            {
                key: request.form.get(key, "")
                for key in ("size", "edition", "fit", "finish", "option", "stock")
            },
        )
    except ValueError as exc:
        flash(str(exc))
    except LookupError:
        abort(404)
    else:
        flash("Product option added successfully.")
    return redirect(url_for("admin_edit_product", product_id=product_id))


@app.route(
    "/admin/products/<int:product_id>/variants/<variant_id>/edit", methods=["POST"]
)
# edit a product option
def admin_edit_variant(product_id, variant_id):
    if not admin_authenticated():
        return redirect(url_for("admin_login"))
    # check the security token to verify the form submission
    if not hmac.compare_digest(
        request.form.get("csrf_token", ""), session.get("admin_csrf", "")
    ):
        abort(403)
    try:
        # save changes to the selected product option
        edit_product_variant(
            product_id,
            variant_id,
            {
                key: request.form.get(key, "")
                for key in ("size", "edition", "fit", "finish", "option", "stock")
            },
        )
    except ValueError as exc:
        flash(str(exc))
    except LookupError:
        abort(404)
    else:
        flash("Product option updated successfully.")
    return redirect(url_for("admin_edit_product", product_id=product_id))


# only image types are accepted and urls are saved in the database
UPLOAD_EXTENSIONS = {".jpg", ".jpeg", ".png", ".webp", ".gif"}
app.config["MAX_CONTENT_LENGTH"] = 8 * 1024 * 1024


# build a safe folder name from a category
def image_folder_name(value):
    name = re.sub(r"[^a-z0-9]+", "-", value.strip().lower()).strip("-")
    if not name:
        raise ValueError("Enter a valid image folder name.")
    return name


# find the artist folder for a product
def product_image_folder(artist_id, category):
    for artist in load_artists(include_archived=True):
        if str(artist["id"]) == str(artist_id):
            return f"side-b/images/artists/{image_folder_name(artist['slug'])}/merch/{image_folder_name(category)}"
    raise ValueError("Select a valid artist.")


# validate and upload images to cloudinary
def store_image(upload, existing="", folder="side-b/images/uploads"):
    if not upload or not upload.filename:
        return existing
    # get the file extension from the cleaned filename
    extension = Path(secure_filename(upload.filename)).suffix.lower()
    # reject unsupported file types
    if extension not in UPLOAD_EXTENSIONS:
        raise ValueError("Upload a JPG, PNG, WebP or GIF image.")
    header = upload.stream.read(32)
    upload.stream.seek(0)
    # check that the file header matches the image extension
    valid = (
        (header.startswith(bytes.fromhex("ffd8ff")) and extension in {".jpg", ".jpeg"})
        or (
            header.startswith(bytes.fromhex("89504e470d0a1a0a")) and extension == ".png"
        )
        or (header.startswith((b"GIF87a", b"GIF89a")) and extension == ".gif")
        or (
            header.startswith(b"RIFF")
            and header[8:12] == b"WEBP"
            and extension == ".webp"
        )
    )
    if not valid:
        raise ValueError("That file is not a recognised image.")
    # check that cloudinary credentials are available
    if not all(
        os.getenv(key)
        for key in (
            "CLOUDINARY_CLOUD_NAME",
            "CLOUDINARY_API_KEY",
            "CLOUDINARY_API_SECRET",
        )
    ):
        raise ValueError("Cloudinary is not configured.")

    # upload the image without replacing existing files
    try:
        result = cloudinary.uploader.upload(
            upload.stream, folder=folder, resource_type="image", overwrite=False
        )
    except (CloudinaryError, OSError) as error:
        print(f"Cloudinary upload error: {error}")
        raise ValueError("Image upload failed. Please try again.") from error

    # return the url to save in the database
    return result["secure_url"]


@app.route("/admin/artists")
# display all artists including archived artists
def admin_artists():
    if not admin_authenticated():
        return redirect(url_for("admin_login"))
    return render_template(
        "admin_artists.html", artists=load_artists(include_archived=True)
    )


@app.route("/admin/artists/new", methods=["GET", "POST"])
@app.route("/admin/artists/<int:artist_id>/edit", methods=["GET", "POST"])
# create or edit an artist
def admin_artist_form(artist_id=None):
    if not admin_authenticated():
        return redirect(url_for("admin_login"))
    artist = next(
        (a for a in load_artists(include_archived=True) if a["id"] == artist_id), None
    )
    if artist_id is not None and artist is None:
        abort(404)
    if request.method == "POST":
        # check the security token to verify the form submission
        if not hmac.compare_digest(
            request.form.get("csrf_token", ""), session.get("admin_csrf", "")
        ):
            abort(403)
        try:
            # collect the submitted form values
            fields = {
                key: request.form.get(key, "")
                for key in ("name", "slug", "genre", "description", "biography")
            }
            fields["featured"] = request.form.get("featured") == "1"
            # use the artist slug to organise image uploads
            slug = fields["slug"].strip().lower()
            if not re.fullmatch(r"[a-z0-9]+(?:-[a-z0-9]+)*", slug) or len(slug) > 100:
                raise ValueError("Enter a valid artist slug.")
            folder = f"side-b/images/artists/{slug}"
            fields["image"] = store_image(
                request.files.get("image"),
                (
                    ""
                    if request.form.get("remove_image") == "1"
                    else (artist["image"] if artist else "")
                ),
                folder=f"{folder}/heroes",
            )
            fields["portrait"] = store_image(
                request.files.get("portrait"),
                (
                    ""
                    if request.form.get("remove_portrait") == "1"
                    else (artist["portrait"] if artist else "")
                ),
                folder=f"{folder}/portraits",
            )
            # get the current gallery images
            existing_gallery = list(artist["gallery"]) if artist else []
            # get the images selected for removal
            removed = set(request.form.getlist("remove_gallery"))
            # keep gallery images that have not been removed
            gallery = [path for path in existing_gallery if path not in removed]
            # add newly uploaded images to the gallery
            gallery.extend(
                store_image(upload, folder=f"{folder}/gallery")
                for upload in request.files.getlist("gallery")
                if upload.filename
            )
            fields["gallery"] = gallery
            # save the new or updated artist to the database
            saved_id = save_artist(fields, artist_id)
        except ValueError as exc:
            flash(str(exc))
        else:
            flash("Artist saved.")
            return redirect(url_for("admin_artists"))
    return render_template("admin_artist_form.html", artist=artist)


@app.route("/admin/products/new", methods=["GET", "POST"])
# create a new product
def admin_new_product():
    if not admin_authenticated():
        return redirect(url_for("admin_login"))
    if request.method == "POST":
        # check the security token to verify the form submission
        if not hmac.compare_digest(
            request.form.get("csrf_token", ""), session.get("admin_csrf", "")
        ):
            abort(403)
        try:
            # collect the submitted form values
            fields = {
                key: request.form.get(key, "")
                for key in (
                    "artist_id",
                    "name",
                    "category",
                    "description",
                    "price",
                    "colour",
                    "stock",
                )
            }
            # use the selected artist and category for the image folder
            folder = product_image_folder(fields["artist_id"], fields["category"])
            fields["image"] = store_image(request.files.get("image"), folder=folder)
            # save the new product to the database
            product_id = create_product(fields)
        except ValueError as exc:
            flash(str(exc))
        else:
            flash("Product created.")
            return redirect(url_for("admin_products"))
    return render_template(
        "admin_new_product.html", artists=load_artists(), categories=list_categories()
    )


@app.route("/admin/<kind>/<int:record_id>/archive", methods=["POST"])
# archive or restore an artist or product
def admin_archive(kind, record_id):
    if not admin_authenticated():
        return redirect(url_for("admin_login"))
    # only allow artists and products to be archived here
    if kind not in ("artists", "products"):
        abort(404)
    # check the security token to verify the form submission
    if not hmac.compare_digest(
        request.form.get("csrf_token", ""), session.get("admin_csrf", "")
    ):
        abort(403)
    try:
        # archive or restore the selected record
        set_archived(kind, record_id, request.form.get("archived") == "1")
    except LookupError:
        abort(404)
    flash(
        ("Archived" if request.form.get("archived") == "1" else "Restored")
        + " successfully."
    )
    return redirect(url_for("admin_artists" if kind == "artists" else "admin_products"))


# runs when everything before it is correct
if __name__ == "__main__":
    # starts the server
    app.run(debug=True, port=5001)
