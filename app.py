import os
import random
import string
from flask import Flask, render_template, request, redirect, url_for, flash, session
from flask_login import LoginManager, login_user, logout_user, login_required, current_user
from models import db, User, Product, Order, SiteSetting

app = Flask(__name__)
app.config["SECRET_KEY"] = os.environ.get("SECRET_KEY", "sabana-mug-store-secret-2026")
app.config["SQLALCHEMY_DATABASE_URI"] = os.environ.get("DATABASE_URL", "sqlite:///sabana_store_v2.db")
app.config["SQLALCHEMY_TRACK_MODIFICATIONS"] = False

ADMIN_MOBILE = os.environ.get("ADMIN_MOBILE", "9999999999")
ADMIN_PASSWORD = os.environ.get("ADMIN_PASSWORD", "admin123")

db.init_app(app)
login_manager = LoginManager(app)
login_manager.login_view = "login"

DEFAULT_SETTINGS = {
    "announcement_text": "Free shipping on orders above ₹999 • 100% Breakage-Safe Packaging • Easy Replacement",
    "brand_name": "SABANA",
    "brand_tagline": "MUG STORE",
    "hero_badge": "SABANA ORIGINALS",
    "hero_title": "Elevate Your Daily Coffee Ritual",
    "hero_subtitle": "Handcrafted ceramic mugs built for warmth, style, and everyday comfort.",
    "hero_image": "https://images.unsplash.com/photo-1514228742587-6b1558fcca3d?auto=format&fit=crop&w=1400&q=80",
    "hero_cta": "Shop Mugs",
    "slide2_title": "Artisan Glazes & Bold Designs",
    "slide2_subtitle": "Limited batch stoneware and matte finishes crafted for coffee & tea lovers.",
    "slide2_image": "https://images.unsplash.com/photo-1577937927133-66ef06acdf18?auto=format&fit=crop&w=1400&q=80",
    "products_heading": "Featured Coffee & Tea Mugs",
    "products_subheading": "Choose quantity and order directly with instant confirmation.",
    "trust_heading": "Why 10,000+ Coffee Lovers Trust Sabana",
    "trust_card1_title": "High-Fired Ceramic Strength",
    "trust_card1_desc": "Every mug is kiln-fired at 1250°C so your coffee stays hot longer without cracking or staining.",
    "trust_card2_title": "3-Layer Foam Drop Protection",
    "trust_card2_desc": "Shipped in custom shock-proof boxes. Free replacement within 48 hours if damaged.",
    "trust_card3_title": "Real-Time Order Tracking",
    "trust_card3_desc": "Track your parcel anytime using your Order ID or mobile number with full transparency.",
    "footer_about": "Elevate your daily coffee & tea ritual with handcrafted, food-safe ceramic mugs.",
    "support_phone": "+91 98765 43210",
    "support_email": "support@sanamugstore.store",
    "whatsapp_number": "919876543210",
}


@login_manager.user_loader
def load_user(user_id):
    try:
        return db.session.get(User, int(user_id))
    except Exception:
        return None


def get_settings():
    settings = dict(DEFAULT_SETTINGS)
    try:
        for row in SiteSetting.query.all():
            settings[row.key] = row.value
    except Exception:
        pass
    return settings


def get_cart():
    return session.get("cart", {})


@app.context_processor
def inject_globals():
    cart = get_cart()
    cart_count = sum(int(qty) for qty in cart.values())
    return {
        "site": get_settings(),
        "cart_count": cart_count,
    }


def seed_initial_data():
    db.create_all()
    for k, v in DEFAULT_SETTINGS.items():
        if not SiteSetting.query.filter_by(key=k).first():
            db.session.add(SiteSetting(key=k, value=v))

    admin = User.query.filter_by(mobile=ADMIN_MOBILE).first()
    if not admin:
        db.session.add(User(mobile=ADMIN_MOBILE, name="Store Admin", is_admin=True))
    elif not admin.is_admin:
        admin.is_admin = True

    db.session.commit()


with app.app_context():
    seed_initial_data()


@app.route("/")
def index():
    products = Product.query.order_by(Product.id.desc()).all()
    return render_template("index.html", products=products)


@app.route("/add-to-cart/<int:product_id>", methods=["POST"])
def add_to_cart(product_id):
    product = db.get_or_404(Product, product_id)
    qty = max(1, int(request.form.get("quantity", 1)))
    action = request.form.get("action", "cart")

    cart = get_cart()
    pid = str(product.id)
    cart[pid] = int(cart.get(pid, 0)) + qty
    session["cart"] = cart
    session.modified = True

    if action == "buy_now":
        return redirect(url_for("checkout"))

    flash(f"{product.name} added to your cart!", "success")
    return redirect(url_for("index") + "#products")


@app.route("/cart")
def cart():
    raw_cart = get_cart()
    items = []
    subtotal = 0
    for pid, qty in raw_cart.items():
        product = db.session.get(Product, int(pid))
        if product:
            line_total = product.price * int(qty)
            subtotal += line_total
            items.append({"product": product, "qty": int(qty), "line_total": line_total})
    shipping = 0 if (subtotal >= 999 or subtotal == 0) else 79
    return render_template("cart.html", items=items, subtotal=subtotal, shipping=shipping, total=subtotal + shipping)


@app.route("/cart/update/<int:product_id>", methods=["POST"])
def update_cart(product_id):
    cart = get_cart()
    pid = str(product_id)
    op = request.form.get("op")
    if pid in cart:
        if op == "inc":
            cart[pid] = int(cart[pid]) + 1
        elif op == "dec":
            cart[pid] = int(cart[pid]) - 1
            if cart[pid] <= 0:
                del cart[pid]
        elif op == "remove":
            del cart[pid]
    session["cart"] = cart
    session.modified = True
    return redirect(url_for("cart"))


@app.route("/checkout", methods=["GET", "POST"])
def checkout():
    raw_cart = get_cart()
    items = []
    subtotal = 0
    for pid, qty in raw_cart.items():
        product = db.session.get(Product, int(pid))
        if product:
            line_total = product.price * int(qty)
            subtotal += line_total
            items.append({"product": product, "qty": int(qty), "line_total": line_total})

    if not items:
        flash("Your cart is empty. Please choose a mug first.", "error")
        return redirect(url_for("index"))

    shipping = 0 if subtotal >= 999 else 79
    total = subtotal + shipping

    if request.method == "POST":
        customer_name = request.form.get("customer_name", "").strip()
        mobile = request.form.get("mobile", "").strip()
        address = request.form.get("address", "").strip()
        city = request.form.get("city", "").strip()
        pincode = request.form.get("pincode", "").strip()
        payment_method = request.form.get("payment_method", "Cash on Delivery")

        if not all([customer_name, mobile, address, city, pincode]):
            flash("Please fill all delivery details.", "error")
            return redirect(url_for("checkout"))

        summary = ", ".join([f"{i['product'].name} (x{i['qty']})" for i in items])
        order_num = "SAB" + "".join(random.choices(string.digits, k=6))

        order = Order(
            order_number=order_num,
            user_id=current_user.id if current_user.is_authenticated else None,
            customer_name=customer_name,
            mobile=mobile,
            address=address,
            city=city,
            pincode=pincode,
            payment_method=payment_method,
            items_summary=summary,
            total_amount=total,
            status="Confirmed",
        )
        db.session.add(order)
        db.session.commit()

        session["cart"] = {}
        session.modified = True
        flash(f"Order placed successfully! Your Order ID is {order_num}", "success")
        return redirect(url_for("track_order", order_id=order_num))

    return render_template("checkout.html", items=items, subtotal=subtotal, shipping=shipping, total=total)


@app.route("/track-order", methods=["GET", "POST"])
def track_order():
    query = (request.form.get("query") or request.args.get("order_id") or "").strip()
    orders = []
    if query:
        orders = Order.query.filter(
            (Order.order_number.ilike(f"%{query}%")) | (Order.mobile == query)
        ).order_by(Order.id.desc()).all()
    elif current_user.is_authenticated:
        orders = Order.query.filter_by(mobile=current_user.mobile).order_by(Order.id.desc()).all()
    return render_template("track_order.html", orders=orders, query=query)


@app.route("/login", methods=["GET", "POST"])
def login():
    if request.method == "POST":
        action = request.form.get("action")
        if action == "admin_pass":
            pwd = request.form.get("password", "").strip()
            if pwd == ADMIN_PASSWORD:
                admin = User.query.filter_by(mobile=ADMIN_MOBILE).first()
                if not admin:
                    admin = User(mobile=ADMIN_MOBILE, name="Store Admin", is_admin=True)
                    db.session.add(admin)
                    db.session.commit()
                login_user(admin)
                flash("Welcome to Full Editable Admin Panel!", "success")
                return redirect(url_for("admin_dashboard"))
            flash("Wrong Admin Password.", "error")
            return redirect(url_for("login"))

        elif action == "send_otp":
            mobile = request.form.get("mobile", "").strip()
            if len(mobile) < 10:
                flash("Please enter a valid 10-digit mobile number.", "error")
                return redirect(url_for("login"))
            otp = str(random.randint(1000, 9999))
            session["pending_mobile"] = mobile
            session["pending_otp"] = otp
            session["otp_step"] = "verify"
            flash(f"OTP sent to {mobile}. (OTP: {otp})", "success")
            return redirect(url_for("login"))

        elif action == "verify_otp":
            entered_otp = request.form.get("otp", "").strip()
            if entered_otp == session.get("pending_otp"):
                mobile = session.get("pending_mobile")
                user = User.query.filter_by(mobile=mobile).first()
                if not user:
                    user = User(mobile=mobile, is_admin=(mobile == ADMIN_MOBILE))
                    db.session.add(user)
                    db.session.commit()
                login_user(user)
                session.pop("otp_step", None)
                session.pop("pending_otp", None)
                return redirect(url_for("admin_dashboard") if user.is_admin else url_for("index"))
            flash("Invalid OTP.", "error")
            return redirect(url_for("login"))

        elif action == "reset":
            session.pop("otp_step", None)
            session.pop("pending_otp", None)
            return redirect(url_for("login"))

    return render_template(
        "login.html",
        step=session.get("otp_step", "mobile"),
        pending_mobile=session.get("pending_mobile", ""),
        demo_otp=session.get("pending_otp", ""),
    )


@app.route("/logout")
@login_required
def logout():
    logout_user()
    flash("Logged out.", "success")
    return redirect(url_for("index"))


@app.route("/admin")
@login_required
def admin_dashboard():
    if not current_user.is_admin:
        flash("Admin login required.", "error")
        return redirect(url_for("login"))
    products = Product.query.order_by(Product.id.desc()).all()
    orders = Order.query.order_by(Order.id.desc()).all()
    return render_template("admin.html", products=products, orders=orders)


@app.route("/admin/settings", methods=["POST"])
@login_required
def admin_save_settings():
    if not current_user.is_admin:
        return redirect(url_for("index"))
    for key in DEFAULT_SETTINGS.keys():
        if key in request.form:
            row = SiteSetting.query.filter_by(key=key).first()
            if row:
                row.value = request.form[key]
            else:
                db.session.add(SiteSetting(key=key, value=request.form[key]))
    db.session.commit()
    flash("All website texts & settings saved!", "success")
    return redirect(url_for("admin_dashboard"))


@app.route("/admin/product/add", methods=["POST"])
@login_required
def admin_add_product():
    if not current_user.is_admin:
        return redirect(url_for("index"))
    name = request.form.get("name", "").strip()
    price = float(request.form.get("price", 0) or 0)
    orig = request.form.get("original_price", "").strip()
    original_price = float(orig) if orig else None
    badge = request.form.get("badge", "").strip()
    image_url = request.form.get("image_url", "").strip()
    description = request.form.get("description", "").strip()

    if name and price > 0:
        db.session.add(Product(
            name=name,
            price=price,
            original_price=original_price,
            badge=badge,
            image_url=image_url,
            description=description,
        ))
        db.session.commit()
        flash("New mug added!", "success")
    return redirect(url_for("admin_dashboard"))


@app.route("/admin/product/edit/<int:product_id>", methods=["POST"])
@login_required
def admin_edit_product(product_id):
    if not current_user.is_admin:
        return redirect(url_for("index"))
    p = db.get_or_404(Product, product_id)
    p.name = request.form.get("name", p.name).strip()
    p.price = float(request.form.get("price", p.price) or p.price)
    orig = request.form.get("original_price", "").strip()
    p.original_price = float(orig) if orig else None
    p.badge = request.form.get("badge", p.badge).strip()
    p.image_url = request.form.get("image_url", p.image_url).strip()
    p.description = request.form.get("description", p.description).strip()
    db.session.commit()
    flash("Mug updated!", "success")
    return redirect(url_for("admin_dashboard"))


@app.route("/admin/product/delete/<int:product_id>", methods=["POST"])
@login_required
def admin_delete_product(product_id):
    if not current_user.is_admin:
        return redirect(url_for("index"))
    p = db.get_or_404(Product, product_id)
    db.session.delete(p)
    db.session.commit()
    flash("Product deleted.", "success")
    return redirect(url_for("admin_dashboard"))


@app.route("/admin/products/clear-all", methods=["POST"])
@login_required
def admin_clear_products():
    if not current_user.is_admin:
        return redirect(url_for("index"))
    Product.query.delete()
    db.session.commit()
    flash("All products removed!", "success")
    return redirect(url_for("admin_dashboard"))


@app.route("/admin/order/status/<int:order_id>", methods=["POST"])
@login_required
def admin_order_status(order_id):
    if not current_user.is_admin:
        return redirect(url_for("index"))
    order = db.get_or_404(Order, order_id)
    order.status = request.form.get("status", order.status)
    db.session.commit()
    flash(f"Order {order.order_number} updated to {order.status}.", "success")
    return redirect(url_for("admin_dashboard"))


if __name__ == "__main__":
    port = int(os.environ.get("PORT", 5000))
    app.run(host="0.0.0.0", port=port)
