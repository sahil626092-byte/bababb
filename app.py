from flask import Flask, render_template, request, redirect, url_for, session, flash, jsonify
import razorpay
import sqlite3
import os
from werkzeug.security import generate_password_hash, check_password_hash
from datetime import datetime

app = Flask(__name__)
app.secret_key = "sabana_mug_store_secret_2024"

# =========================================================
# ⚙️ RAZORPAY CONFIG
# =========================================================
RAZORPAY_KEY_ID = "rzp_test_U8JCIxfDCcwkw0"
RAZORPAY_KEY_SECRET = "ePy6JR6aN299EU83Gqfh38JG"
client = razorpay.Client(auth=(RAZORPAY_KEY_ID, RAZORPAY_KEY_SECRET))

DB_FILE = "database.db"

def db():
    con = sqlite3.connect(DB_FILE)
    con.row_factory = sqlite3.Row
    return con

def get_setting(key, default=""):
    con = db()
    try:
        r = con.execute("SELECT value FROM settings WHERE key=?", (key,)).fetchone()
        return r["value"] if r else default
    finally: con.close()

def set_setting(key, value):
    con = db()
    try:
        con.execute("INSERT INTO settings(key, value) VALUES(?, ?) ON CONFLICT(key) DO UPDATE SET value=excluded.value", (key, value))
        con.commit()
    finally: con.close()

def init_db():
    con = db()
    try:
        con.execute("""CREATE TABLE IF NOT EXISTS products (
            id INTEGER PRIMARY KEY AUTOINCREMENT, name TEXT NOT NULL, price REAL NOT NULL,
            description TEXT, image_url TEXT, enabled INTEGER DEFAULT 1)""")
        con.execute("""CREATE TABLE IF NOT EXISTS settings (key TEXT PRIMARY KEY, value TEXT)""")
        con.execute("""CREATE TABLE IF NOT EXISTS admin (id INTEGER PRIMARY KEY, username TEXT UNIQUE, password TEXT)""")
        con.execute("""CREATE TABLE IF NOT EXISTS orders (
            id INTEGER PRIMARY KEY AUTOINCREMENT, order_id TEXT, customer_name TEXT,
            customer_phone TEXT, customer_address TEXT, product_details TEXT,
            amount REAL, status TEXT DEFAULT 'pending', created_at TEXT)""")
        
        con.execute("INSERT OR IGNORE INTO admin(id, username, password) VALUES(1, 'admin', ?)", (generate_password_hash("admin123"),))
        
        defaults = {
            "site_name": "SABANA MUG STORE",
            "hero_badge": "✦ PREMIUM COLLECTION ✦",
            "hero_title": "Elevate Your",
            "hero_title_highlight": "Coffee Experience",
            "hero_desc": "Discover our exclusive range of handcrafted ceramic mugs. Perfect for your morning brew or as a thoughtful gift.",
            "hero_btn": "Shop Now",
            "hero_image": "https://images.unsplash.com/photo-1514228742587-6b1558fcca3d?auto=format&fit=crop&w=1920&q=80",
            "products_title": "Bestselling Mugs",
            "products_subtitle": "OUR COLLECTION",
            "footer_text": "We craft premium quality mugs designed to make your everyday coffee moments special.",
            "contact_email": "support@sabanamugstore.com",
            "contact_phone": "+91 98765 43210",
            "contact_address": "Mumbai, India"
        }
        for k, v in defaults.items():
            con.execute("INSERT OR IGNORE INTO settings(key, value) VALUES(?, ?)", (k, v))
            
        cur = con.execute("SELECT COUNT(*) c FROM products").fetchone()
        if cur["c"] == 0:
            con.execute("INSERT INTO products(name, price, description, image_url) VALUES(?, ?, ?, ?)", 
                        ("Magic Color Mug", 499, "Add hot water and watch the magic happen.", "https://images.unsplash.com/photo-1577937927133-66ef06acdf18?auto=format&fit=crop&w=600&q=80"))
        con.commit()
    finally: con.close()

with app.app_context():
    init_db()

# =========================================================
# 🏠 PUBLIC ROUTES (Flipkart Flow)
# =========================================================
@app.route('/')
def home():
    con = db()
    products = con.execute("SELECT * FROM products WHERE enabled=1").fetchall()
    con.close()
    content = {k: get_setting(k) for k in ["site_name", "hero_badge", "hero_title", "hero_title_highlight", "hero_desc", "hero_btn", "hero_image", "products_title", "products_subtitle", "footer_text", "contact_email", "contact_phone", "contact_address"]}
    return render_template('index.html', products=products, content=content, key_id=RAZORPAY_KEY_ID)

# --- CART LOGIC ---
@app.route('/add-to-cart/<int:pid>')
def add_to_cart(pid):
    cart = session.get('cart', [])
    if pid not in cart:
        cart.append(pid)
    session['cart'] = cart
    flash("Item added to cart!")
    return redirect(url_for('home'))

@app.route('/cart')
def cart():
    cart_ids = session.get('cart', [])
    con = db()
    products = []
    total = 0
    if cart_ids:
        placeholders = ','.join('?' for _ in cart_ids)
        products = con.execute(f"SELECT * FROM products WHERE id IN ({placeholders})", cart_ids).fetchall()
        total = sum(p['price'] for p in products)
    con.close()
    return render_template('cart.html', products=products, total=total, site_name=get_setting("site_name"))

@app.route('/remove-from-cart/<int:pid>')
def remove_from_cart(pid):
    cart = session.get('cart', [])
    if pid in cart:
        cart.remove(pid)
    session['cart'] = cart
    return redirect(url_for('cart'))

# --- CHECKOUT LOGIC ---
@app.route('/checkout')
def checkout():
    cart_ids = session.get('cart', [])
    if not cart_ids:
        return redirect(url_for('cart'))
    con = db()
    placeholders = ','.join('?' for _ in cart_ids)
    products = con.execute(f"SELECT * FROM products WHERE id IN ({placeholders})", cart_ids).fetchall()
    total = sum(p['price'] for p in products)
    con.close()
    return render_template('checkout.html', products=products, total=total, key_id=RAZORPAY_KEY_ID, site_name=get_setting("site_name"))

@app.route('/process-order', methods=['POST'])
def process_order():
    data = request.get_json()
    name = data.get('name')
    phone = data.get('phone')
    address = data.get('address')
    
    cart_ids = session.get('cart', [])
    if not cart_ids: return jsonify({"error": "Cart is empty"}), 400
    
    con = db()
    placeholders = ','.join('?' for _ in cart_ids)
    products = con.execute(f"SELECT * FROM products WHERE id IN ({placeholders})", cart_ids).fetchall()
    total = sum(p['price'] for p in products)
    con.close()
    
    try:
        order = client.order.create({
            "amount": int(total * 100), "currency": "INR", "receipt": f"order_{int(datetime.now().timestamp())}",
        })
        
        # Save Order
        product_names = ", ".join([f"{p['name']} (₹{p['price']})" for p in products])
        con = db()
        con.execute("INSERT INTO orders(order_id, customer_name, customer_phone, customer_address, product_details, amount, status, created_at) VALUES(?,?,?,?,?,?,?,?)",
                    (order['id'], name, phone, address, product_names, total, 'pending', datetime.now().isoformat()))
        con.commit()
        con.close()
        
        # Clear Cart
        session['cart'] = []
        
        return jsonify({"order_id": order["id"], "amount": total})
    except Exception as e:
        return jsonify({"error": str(e)}), 500

@app.route('/success')
def success(): return render_template('success.html', site_name=get_setting("site_name"))

@app.route('/policy/<policy_type>')
def policy(policy_type):
    return render_template('policies.html', type=policy_type, site_name=get_setting("site_name"),
                           email=get_setting("contact_email"), phone=get_setting("contact_phone"), address=get_setting("contact_address"))

# =========================================================
# 🔐 ADMIN ROUTES
# =========================================================
@app.route('/admin/login', methods=['GET', 'POST'])
def admin_login():
    if request.method == 'POST':
        username = request.form.get('username')
        password = request.form.get('password')
        con = db()
        admin = con.execute("SELECT * FROM admin WHERE username=?", (username,)).fetchone()
        con.close()
        if admin and check_password_hash(admin["password"], password):
            session['admin_logged_in'] = True
            return redirect(url_for('admin_dashboard'))
        flash("Invalid credentials!")
    return render_template('admin_login.html')

@app.route('/admin/logout')
def admin_logout():
    session.clear()
    return redirect(url_for('admin_login'))

@app.route('/admin')
def admin_dashboard():
    if not session.get('admin_logged_in'): return redirect(url_for('admin_login'))
    con = db()
    products = con.execute("SELECT * FROM products ORDER BY id DESC").fetchall()
    orders = con.execute("SELECT * FROM orders ORDER BY id DESC").fetchall()
    con.close()
    settings = {k: get_setting(k) for k in ["site_name", "hero_badge", "hero_title", "hero_title_highlight", "hero_desc", "hero_btn", "hero_image", "products_title", "products_subtitle", "footer_text", "contact_email", "contact_phone", "contact_address"]}
    return render_template('admin.html', products=products, orders=orders, settings=settings)

@app.route('/admin/product/add', methods=['POST'])
def add_product():
    if not session.get('admin_logged_in'): return redirect(url_for('admin_login'))
    con = db()
    con.execute("INSERT INTO products(name, price, description, image_url) VALUES(?, ?, ?, ?)",
                (request.form.get('name'), float(request.form.get('price')), request.form.get('description'), request.form.get('image_url')))
    con.commit(); con.close()
    flash("Product added successfully!")
    return redirect(url_for('admin_dashboard'))

@app.route('/admin/product/delete/<int:pid>')
def delete_product(pid):
    if not session.get('admin_logged_in'): return redirect(url_for('admin_login'))
    con = db(); con.execute("DELETE FROM products WHERE id=?", (pid,)); con.commit(); con.close()
    flash("Product deleted!")
    return redirect(url_for('admin_dashboard'))

@app.route('/admin/settings/update', methods=['POST'])
def update_settings():
    if not session.get('admin_logged_in'): return redirect(url_for('admin_login'))
    for key in request.form.keys():
        if key in ["site_name", "hero_badge", "hero_title", "hero_title_highlight", "hero_desc", "hero_btn", "hero_image", "products_title", "products_subtitle", "footer_text", "contact_email", "contact_phone", "contact_address"]:
            set_setting(key, request.form.get(key))
    flash("Website Content Updated Successfully!")
    return redirect(url_for('admin_dashboard'))

if __name__ == '__main__':
    app.run(debug=True)
