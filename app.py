import os
import sqlite3
import razorpay
from datetime import datetime
from flask import Flask, render_template, request, redirect, url_for, session, flash, jsonify
from werkzeug.security import generate_password_hash, check_password_hash
from dotenv import load_dotenv # Railway environment variables ke liye

# .env file load karein (Local testing ke liye)
load_dotenv()

# =========================================================
# 🚀 1. APP CONFIGURATION & SECURITY
# =========================================================
app = Flask(__name__)
# =========================================================
# 🌐 13. GLOBAL CONTEXT PROCESSOR (Cart Badge & User Info)
# =========================================================
@app.context_processor
def inject_global_data():
    # Calculate total items in cart
    cart = session.get('cart', {})
    cart_count = sum(cart.values()) if cart else 0
    
    return dict(
        global_cart_count=cart_count,
        current_user=session.get('user_name'),
        site_name_global=get_setting("site_name")
    )
# Production me secret key env variable se aani chahiye
app.secret_key = os.environ.get("SECRET_KEY", "baba_sabana_mug_store_secret_key_2024")
app.config['SESSION_COOKIE_SECURE'] = False # True karein agar HTTPS par deploy karein
app.config['SESSION_COOKIE_HTTPONLY'] = True
app.config['SESSION_COOKIE_SAMESITE'] = 'Lax'

# =========================================================
# 💳 2. RAZORPAY CONFIGURATION (Environment Variables)
# =========================================================
RAZORPAY_KEY_ID = os.environ.get("RAZORPAY_KEY_ID", "rzp_test_U8JCIxfDCcwkw0")
RAZORPAY_KEY_SECRET = os.environ.get("RAZORPAY_KEY_SECRET", "ePy6JR6aN299EU83Gqfh38JG")
client = razorpay.Client(auth=(RAZORPAY_KEY_ID, RAZORPAY_KEY_SECRET))

# =========================================================
# 🗄️ 3. DATABASE CONNECTION & SCHEMA MANAGEMENT
# =========================================================
# Railway par data save rakhne ke liye absolute path use karein
DB_PATH = os.environ.get("DB_PATH", "sabana_store.db")

def get_db():
    """Database connection banata hai (Production-ready with error handling)"""
    try:
        con = sqlite3.connect(DB_PATH, timeout=10, check_same_thread=False)
        con.row_factory = sqlite3.Row
        # SQLite Performance Boost
        con.execute("PRAGMA journal_mode=WAL")
        con.execute("PRAGMA synchronous=NORMAL")
        return con
    except sqlite3.Error as e:
        print(f"❌ Database connection error: {e}")
        return None

def close_db(con):
    """Database connection close karta hai"""
    if con:
        con.close()

def init_db():
    """Saari tables, indexes, aur default data initialize karta hai"""
    con = get_db()
    if not con: return
    
    try:
        # 1. Users Table (Authentication)
        con.execute("""CREATE TABLE IF NOT EXISTS users (
            id INTEGER PRIMARY KEY AUTOINCREMENT, 
            name TEXT NOT NULL, 
            email TEXT UNIQUE NOT NULL, 
            password TEXT NOT NULL, 
            phone TEXT,
            created_at TEXT NOT NULL
        )""")
        
        # 2. Admin Table (Super Admin)
        con.execute("""CREATE TABLE IF NOT EXISTS admin (
            id INTEGER PRIMARY KEY AUTOINCREMENT, 
            username TEXT UNIQUE NOT NULL, 
            password TEXT NOT NULL
        )""")
        
        # 3. Products Table (E-commerce Inventory)
        con.execute("""CREATE TABLE IF NOT EXISTS products (
            id INTEGER PRIMARY KEY AUTOINCREMENT, 
            name TEXT NOT NULL, 
            price REAL NOT NULL, 
            description TEXT, 
            image_url TEXT, 
            stock INTEGER DEFAULT 10, 
            category TEXT DEFAULT 'General',
            enabled INTEGER DEFAULT 1,
            created_at TEXT NOT NULL
        )""")
        
        # 4. Settings Table (Dynamic Website Content)
        con.execute("""CREATE TABLE IF NOT EXISTS settings (
            key TEXT PRIMARY KEY, 
            value TEXT
        )""")
        
        # 5. Orders Table (With Foreign Key to Users)
        con.execute("""CREATE TABLE IF NOT EXISTS orders (
            id INTEGER PRIMARY KEY AUTOINCREMENT, 
            order_id TEXT UNIQUE NOT NULL, 
            user_id INTEGER, 
            customer_name TEXT, 
            customer_phone TEXT, 
            customer_address TEXT, 
            total_amount REAL, 
            status TEXT DEFAULT 'Pending', 
            created_at TEXT NOT NULL,
            FOREIGN KEY(user_id) REFERENCES users(id)
        )""")
        
        # 6. Order Items Table (Relation for multiple products in one order)
        con.execute("""CREATE TABLE IF NOT EXISTS order_items (
            id INTEGER PRIMARY KEY AUTOINCREMENT, 
            order_id TEXT NOT NULL, 
            product_id INTEGER NOT NULL, 
            product_name TEXT, 
            quantity INTEGER NOT NULL, 
            price REAL NOT NULL,
            FOREIGN KEY(order_id) REFERENCES orders(order_id)
        )""")

        # 7. Reviews Table
        con.execute("""CREATE TABLE IF NOT EXISTS reviews (
            id INTEGER PRIMARY KEY AUTOINCREMENT, 
            product_id INTEGER NOT NULL, 
            user_id INTEGER NOT NULL, 
            user_name TEXT, 
            rating INTEGER CHECK(rating >= 1 AND rating <= 5), 
            comment TEXT, 
            created_at TEXT NOT NULL
        )""")

        # 8. Wishlist Table
        con.execute("""CREATE TABLE IF NOT EXISTS wishlist (
            id INTEGER PRIMARY KEY AUTOINCREMENT, 
            user_id INTEGER NOT NULL, 
            product_id INTEGER NOT NULL,
            UNIQUE(user_id, product_id)
        )""")

        # Indexes for Fast Search
        con.execute("CREATE INDEX IF NOT EXISTS idx_products_category ON products(category)")
        con.execute("CREATE INDEX IF NOT EXISTS idx_orders_user ON orders(user_id)")
        con.execute("CREATE INDEX IF NOT EXISTS idx_reviews_product ON reviews(product_id)")

        # Insert Default Admin (admin / admin123)
        hashed_admin_pw = generate_password_hash("admin123")
        con.execute("INSERT OR IGNORE INTO admin (id, username, password) VALUES (1, 'admin', ?)", (hashed_admin_pw,))

        # Insert Default Settings
        defaults = {
            "site_name": "SABANA MUG STORE",
            "hero_title": "Elevate Your",
            "hero_title_highlight": "Coffee Experience",
            "contact_email": "support@sabanamugstore.com",
            "contact_phone": "+91 98765 43210",
            "contact_address": "Mumbai, India"
        }
        for k, v in defaults.items():
            con.execute("INSERT OR IGNORE INTO settings (key, value) VALUES (?, ?)", (k, v))

        con.commit()
        print("✅ Database Schema & Default Data Initialized Successfully!")
        
    except Exception as e:
        print(f"❌ DB Initialization Error: {e}")
        con.rollback()
    finally:
        close_db(con)

# App start hote hi Database init karein
with app.app_context():
    init_db()

# =========================================================
# 🔧 4. UTILITY FUNCTIONS
# =========================================================
def get_setting(key, default=""):
    con = get_db()
    if not con: return default
    try:
        r = con.execute("SELECT value FROM settings WHERE key=?", (key,)).fetchone()
        return r["value"] if r else default
    except:
        return default
    finally:
        close_db(con)

def set_setting(key, value):
    con = get_db()
    if not con: return
    try:
        con.execute("INSERT INTO settings(key, value) VALUES(?, ?) ON CONFLICT(key) DO UPDATE SET value=excluded.value", (key, value))
        con.commit()
    finally:
        close_db(con)

# =========================================================
# 🔐 5. AUTHENTICATION ROUTES (User Registration & Login)
# =========================================================
@app.route('/register', methods=['GET', 'POST'])
def register():
    if request.method == 'POST':
        name = request.form.get('name', '').strip()
        email = request.form.get('email', '').strip().lower()
        password = request.form.get('password', '')
        phone = request.form.get('phone', '').strip()
        
        # Server-side Validation
        if not name or not email or not password or not phone:
            flash("All fields are required!", "danger")
            return redirect(url_for('register'))
            
        if len(phone) != 10 or not phone.isdigit():
            flash("Phone number must be exactly 10 digits.", "danger")
            return redirect(url_for('register'))

        con = get_db()
        try:
            # Check if user already exists
            existing_user = con.execute("SELECT id FROM users WHERE email=?", (email,)).fetchone()
            if existing_user:
                flash("Email already registered! Please login.", "warning")
                return redirect(url_for('login'))
                
            # Secure Password Hashing
            hashed_password = generate_password_hash(password)
            
            con.execute(
                "INSERT INTO users (name, email, password, phone, created_at) VALUES (?, ?, ?, ?, ?)",
                (name, email, hashed_password, phone, datetime.now().isoformat())
            )
            con.commit()
            flash("Registration successful! Please login to continue.", "success")
            return redirect(url_for('login'))
            
        except Exception as e:
            print(f"Registration Error: {e}")
            flash("An error occurred during registration. Try again.", "danger")
            con.rollback()
        finally:
            close_db(con)
            
    return render_template('register.html', site_name=get_setting("site_name"))

@app.route('/login', methods=['GET', 'POST'])
def login():
    if request.method == 'POST':
        email = request.form.get('email', '').strip().lower()
        password = request.form.get('password', '')
        
        if not email or not password:
            flash("Email and Password are required.", "danger")
            return redirect(url_for('login'))

        con = get_db()
        try:
            user = con.execute("SELECT * FROM users WHERE email=?", (email,)).fetchone()
            
            # Secure Password Check
            if user and check_password_hash(user['password'], password):
                session.clear() # Clear old session for security
                session['user_id'] = user['id']
                session['user_name'] = user['name']
                session['user_email'] = user['email']
                session['user_phone'] = user['phone']
                session.permanent = True # Session persist karne ke liye
                flash("Welcome back!", "success")
                return redirect(url_for('home'))
            else:
                flash("Invalid email or password.", "danger")
        except Exception as e:
            print(f"Login Error: {e}")
            flash("An error occurred during login.", "danger")
        finally:
            close_db(con)
            
    return render_template('login.html', site_name=get_setting("site_name"))

@app.route('/logout')
def logout():
    session.clear()
    flash("You have been logged out successfully.", "success")
    return redirect(url_for('home'))
    # =========================================================
# 🛍️ 6. PRODUCT CATALOG, SEARCH & WISHLIST ROUTES
# =========================================================
@app.route('/')
def home():
    query = request.args.get('q', '').strip()
    category = request.args.get('category', '')
    min_price = request.args.get('min_price', '')
    max_price = request.args.get('max_price', '')
    
    con = get_db()
    products = []
    categories = []
    
    if con:
        try:
            # Fetch Categories for Filter Dropdown
            categories = con.execute("SELECT DISTINCT category FROM products WHERE enabled=1").fetchall()
            
            # Base Query
            sql = "SELECT * FROM products WHERE enabled=1"
            params = []
            
            # Apply Search
            if query:
                sql += " AND (name LIKE ? OR description LIKE ?)"
                params.extend([f'%{query}%', f'%{query}%'])
                
            # Apply Category Filter
            if category:
                sql += " AND category = ?"
                params.append(category)
                
            # Apply Price Filter
            if min_price:
                sql += " AND price >= ?"
                params.append(float(min_price))
            if max_price:
                sql += " AND price <= ?"
                params.append(float(max_price))
                
            # Sort by Newest
            sql += " ORDER BY id DESC"
            
            products = con.execute(sql, params).fetchall()
        except Exception as e:
            print(f"Product Fetch Error: {e}")
            flash("Could not load products.", "danger")
        finally:
            close_db(con)

    content = {k: get_setting(k) for k in [
        "site_name", "hero_badge", "hero_title", "hero_title_highlight", 
        "hero_desc", "hero_btn", "hero_image", "products_title", 
        "products_subtitle", "footer_text", "contact_email", 
        "contact_phone", "contact_address"
    ]}
    
    return render_template(
        'index.html', 
        products=products, 
        categories=categories,
        content=content, 
        key_id=RAZORPAY_KEY_ID, 
        query=query,
        selected_category=category
    )

@app.route('/product/<int:pid>')
def product_detail(pid):
    con = get_db()
    product = None
    reviews = []
    in_wishlist = False
    
    if con:
        try:
            product = con.execute("SELECT * FROM products WHERE id=? AND enabled=1", (pid,)).fetchone()
            if not product:
                return "Product not found", 404
            
            # Fetch Reviews
            reviews = con.execute("SELECT * FROM reviews WHERE product_id=? ORDER BY id DESC", (pid,)).fetchall()
            
            # Check if in wishlist
            if 'user_id' in session:
                w = con.execute("SELECT id FROM wishlist WHERE user_id=? AND product_id=?", (session['user_id'], pid)).fetchone()
                if w: in_wishlist = True
                
        except Exception as e:
            print(f"Product Detail Error: {e}")
        finally:
            close_db(con)
            
    return render_template('product_detail.html', product=product, reviews=reviews, in_wishlist=in_wishlist, site_name=get_setting("site_name"))

# --- WISHLIST SYSTEM ---
@app.route('/wishlist/add/<int:pid>')
def add_to_wishlist(pid):
    if 'user_id' not in session:
        flash("Please login to add to wishlist.", "warning")
        return redirect(url_for('login'))
        
    con = get_db()
    if con:
        try:
            con.execute("INSERT OR IGNORE INTO wishlist (user_id, product_id) VALUES (?, ?)", (session['user_id'], pid))
            con.commit()
            flash("Added to wishlist!", "success")
        except Exception as e:
            print(f"Wishlist Error: {e}")
        finally:
            close_db(con)
    return redirect(request.referrer or url_for('home'))

@app.route('/wishlist')
def wishlist():
    if 'user_id' not in session:
        return redirect(url_for('login'))
        
    con = get_db()
    items = []
    if con:
        try:
            items = con.execute("""
                SELECT p.* FROM products p 
                JOIN wishlist w ON p.id = w.product_id 
                WHERE w.user_id = ?
            """, (session['user_id'],)).fetchall()
        finally:
            close_db(con)
            
    return render_template('wishlist.html', items=items, site_name=get_setting("site_name"))

# =========================================================
# 🛒 7. SHOPPING CART SYSTEM (Session Based)
# =========================================================
@app.route('/cart')
def cart():
    cart_data = session.get('cart', {})
    items = []
    total = 0
    total_items = 0
    
    if cart_data:
        con = get_db()
        if con:
            try:
                for pid_str, qty in cart_data.items():
                    p = con.execute("SELECT * FROM products WHERE id=?", (int(pid_str),)).fetchone()
                    if p:
                        subtotal = p['price'] * qty
                        items.append({"product": p, "qty": qty, "subtotal": subtotal})
                        total += subtotal
                        total_items += qty
            except Exception as e:
                print(f"Cart Error: {e}")
            finally:
                close_db(con)
                
    return render_template('cart.html', items=items, total=total, total_items=total_items, site_name=get_setting("site_name"))

@app.route('/add-to-cart/<int:pid>', methods=['POST', 'GET'])
def add_to_cart(pid):
    # Validate Product Exists
    con = get_db()
    if con:
        product = con.execute("SELECT id FROM products WHERE id=? AND enabled=1", (pid,)).fetchone()
        close_db(con)
        if not product:
            flash("Product not available.", "danger")
            return redirect(url_for('home'))
            
    cart = session.get('cart', {})
    pid_str = str(pid)
    cart[pid_str] = cart.get(pid_str, 0) + 1
    session['cart'] = cart
    
    flash("Item added to cart successfully!", "success")
    return redirect(request.referrer or url_for('cart'))

@app.route('/update-cart', methods=['POST'])
def update_cart():
    data = request.get_json()
    if not data: return jsonify({"error": "Invalid data"}), 400
    
    pid = str(data.get('pid'))
    qty = int(data.get('qty', 1))
    action = data.get('action', 'set') # 'set', 'increment', 'decrement'
    
    cart = session.get('cart', {})
    
    if pid in cart:
        if action == 'increment':
            cart[pid] += 1
        elif action == 'decrement':
            cart[pid] = max(0, cart[pid] - 1)
        else:
            cart[pid] = max(0, qty)
            
        if cart[pid] == 0:
            cart.pop(pid)
            
        session['cart'] = cart
        
        # Calculate new total for that item and whole cart
        return jsonify({"success": True, "new_qty": cart.get(pid, 0)})
    
    return jsonify({"error": "Item not in cart"}), 404

@app.route('/remove-from-cart/<int:pid>')
def remove_from_cart(pid):
    cart = session.get('cart', {})
    cart.pop(str(pid), None)
    session['cart'] = cart
    flash("Item removed from cart.", "success")
    return redirect(url_for('cart'))
    # =========================================================
# 💳 8. CHECKOUT & ORDER PROCESSING ROUTES
# =========================================================
@app.route('/checkout')
def checkout():
    """Checkout page render karta hai"""
    cart_data = session.get('cart', {})
    if not cart_data: 
        flash("Your cart is empty.", "warning")
        return redirect(url_for('cart'))
        
    items = []
    total = 0
    con = get_db()
    
    if con:
        try:
            for pid_str, qty in cart_data.items():
                p = con.execute("SELECT * FROM products WHERE id=?", (int(pid_str),)).fetchone()
                if p:
                    items.append({"product": p, "qty": qty, "subtotal": p['price'] * qty})
                    total += p['price'] * qty
        except Exception as e:
            print(f"Checkout Error: {e}")
            flash("Error loading cart.", "danger")
            return redirect(url_for('cart'))
        finally:
            close_db(con)
            
    # Pre-fill user details if logged in
    user_details = {
        "name": session.get('user_name', ''),
        "email": session.get('user_email', ''),
        "phone": session.get('user_phone', '')
    }
            
    return render_template(
        'checkout.html', 
        items=items, 
        total=total, 
        key_id=RAZORPAY_KEY_ID, 
        site_name=get_setting("site_name"), 
        contact_email=get_setting("contact_email"),
        user_details=user_details
    )

@app.route('/process-order', methods=['POST'])
def process_order():
    """Order ko database me save karta hai aur Razorpay order banata hai"""
    data = request.get_json()
    if not data:
        return jsonify({"error": "Invalid request"}), 400
        
    # Strict Server-Side Validation
    name = data.get('name', '').strip()
    phone = data.get('phone', '').strip()
    email = data.get('email', '').strip()
    address = data.get('address', '').strip()
    payment_method = data.get('payment_method', 'Razorpay')
    
    if not name or not phone or not email or not address:
        return jsonify({"error": "All fields are required"}), 400
        
    if len(phone) != 10 or not phone.isdigit():
        return jsonify({"error": "Phone number must be exactly 10 digits"}), 400
        
    if '@' not in email or '.' not in email:
        return jsonify({"error": "Invalid email format"}), 400

    cart_data = session.get('cart', {})
    if not cart_data:
        return jsonify({"error": "Cart is empty"}), 400

    con = get_db()
    if not con:
        return jsonify({"error": "Database error"}), 500

    try:
        # 1. Calculate Total and Details
        product_names = []
        total = 0
        for pid_str, qty in cart_data.items():
            p = con.execute("SELECT * FROM products WHERE id=?", (int(pid_str),)).fetchone()
            if p:
                product_names.append(f"{p['name']} x{qty}")
                total += p['price'] * qty
                
        details = ", ".join(product_names)
        user_id = session.get('user_id') # None if guest
        
        # 2. Generate Internal Order ID
        internal_order_id = f"ORD_{int(datetime.now().timestamp())}"
        
        # 3. Handle COD vs Razorpay
        if payment_method == 'COD':
            # Save COD Order directly
            con.execute("""
                INSERT INTO orders (order_id, user_id, customer_name, customer_phone, customer_address, total_amount, status, created_at) 
                VALUES (?, ?, ?, ?, ?, ?, ?, ?)
            """, (internal_order_id, user_id, name, phone, address, total, 'COD Pending', datetime.now().isoformat()))
            
            # Save Order Items
            for pid_str, qty in cart_data.items():
                p = con.execute("SELECT * FROM products WHERE id=?", (int(pid_str),)).fetchone()
                if p:
                    con.execute("""
                        INSERT INTO order_items (order_id, product_id, product_name, quantity, price) 
                        VALUES (?, ?, ?, ?, ?)
                    """, (internal_order_id, p['id'], p['name'], qty, p['price']))
                    
            con.commit()
            session['cart'] = {} # Clear cart
            
            return jsonify({"success": True, "redirect_url": url_for('success', order_id=internal_order_id, method='cod')})
            
        else:
            # Create Razorpay Order
            razorpay_order = client.order.create({
                "amount": int(total * 100), # Amount in paise
                "currency": "INR", 
                "receipt": internal_order_id, 
                "notes": {"phone": phone, "email": email}
            })
            
            # Save Order with 'Pending' status
            con.execute("""
                INSERT INTO orders (order_id, user_id, customer_name, customer_phone, customer_address, total_amount, status, created_at) 
                VALUES (?, ?, ?, ?, ?, ?, ?, ?)
            """, (internal_order_id, user_id, name, phone, address, total, 'Pending', datetime.now().isoformat()))
            
            # Save Order Items
            for pid_str, qty in cart_data.items():
                p = con.execute("SELECT * FROM products WHERE id=?", (int(pid_str),)).fetchone()
                if p:
                    con.execute("""
                        INSERT INTO order_items (order_id, product_id, product_name, quantity, price) 
                        VALUES (?, ?, ?, ?, ?)
                    """, (internal_order_id, p['id'], p['name'], qty, p['price']))
            
            # Store Razorpay ID for verification
            con.execute("UPDATE orders SET order_id=? WHERE order_id=?", (razorpay_order['id'], internal_order_id))
            con.commit()
            
            return jsonify({
                "order_id": razorpay_order["id"], 
                "amount": total, 
                "internal_id": internal_order_id
            })

    except Exception as e:
        print(f"Order Processing Error: {e}")
        con.rollback()
        return jsonify({"error": "Failed to process order. Please try again."}), 500
    finally:
        close_db(con)

# =========================================================
# 🎉 9. SUCCESS PAGE ROUTE
# =========================================================
@app.route('/success')
def success():
    """Payment successful hone ke baad dikhne wala page"""
    order_id = request.args.get('order_id', '')
    method = request.args.get('method', 'razorpay')
    
    # Clear cart upon success
    session['cart'] = {}
    
    order_details = None
    if order_id:
        con = get_db()
        if con:
            try:
                order_details = con.execute("SELECT * FROM orders WHERE order_id=?", (order_id,)).fetchone()
            except:
                pass
            finally:
                close_db(con)

    return render_template('success.html', 
                           site_name=get_setting("site_name"), 
                           order_id=order_id,
                           method=method,
                           order=order_details)
    
# =========================================================
# 🚚 10. ORDER TRACKING SYSTEM
# =========================================================
@app.route('/track-order', methods=['GET', 'POST'])
def track_order():
    orders = None
    phone = ''
    
    if request.method == 'POST':
        phone = request.form.get('phone', '').strip()
        
        if len(phone) == 10 and phone.isdigit():
            con = get_db()
            if con:
                try:
                    # Fetch all orders for this phone number
                    orders = con.execute("SELECT * FROM orders WHERE customer_phone=? ORDER BY id DESC", (phone,)).fetchall()
                except Exception as e:
                    print(f"Track Error: {e}")
                finally:
                    close_db(con)
        else:
            flash("Please enter a valid 10-digit phone number.", "warning")
            
    return render_template('track_order.html', orders=orders, phone=phone, site_name=get_setting("site_name"))

# =========================================================
# ⭐ 11. REVIEWS & RATINGS SYSTEM
# =========================================================
@app.route('/product/<int:pid>/review', methods=['POST'])
def add_review(pid):
    if 'user_id' not in session:
        flash("Please login to submit a review.", "warning")
        return redirect(url_for('login'))
        
    rating = request.form.get('rating')
    comment = request.form.get('comment', '').strip()
    
    if not rating or not comment:
        flash("Please provide both rating and comment.", "danger")
        return redirect(url_for('product_detail', pid=pid))
        
    con = get_db()
    if con:
        try:
            # Check if user bought this product (Optional but good for trust)
            # For now, allowing all logged-in users to review
            
            # Check if user already reviewed
            existing = con.execute("SELECT id FROM reviews WHERE product_id=? AND user_id=?", (pid, session['user_id'])).fetchone()
            if existing:
                flash("You have already reviewed this product.", "warning")
            else:
                con.execute("INSERT INTO reviews (product_id, user_id, user_name, rating, comment, created_at) VALUES (?, ?, ?, ?, ?, ?)",
                            (pid, session['user_id'], session['user_name'], int(rating), comment, datetime.now().isoformat()))
                con.commit()
                flash("Thank you for your review!", "success")
        except Exception as e:
            print(f"Review Error: {e}")
            flash("Could not submit review.", "danger")
        finally:
            close_db(con)
            
    return redirect(url_for('product_detail', pid=pid))

# =========================================================
# 👑 12. ADMIN DASHBOARD & MANAGEMENT
# =========================================================
@app.route('/admin/login', methods=['GET', 'POST'])
def admin_login():
    if request.method == 'POST':
        username = request.form.get('username', '').strip()
        password = request.form.get('password', '')
        
        con = get_db()
        if con:
            try:
                admin = con.execute("SELECT * FROM admin WHERE username=?", (username,)).fetchone()
                if admin and check_password_hash(admin['password'], password):
                    session['admin_logged_in'] = True
                    session['admin_name'] = admin['username']
                    flash("Welcome to Admin Dashboard.", "success")
                    return redirect(url_for('admin_dashboard'))
                else:
                    flash("Invalid admin credentials.", "danger")
            finally:
                close_db(con)
                
    return render_template('admin_login.html', site_name=get_setting("site_name"))

@app.route('/admin/logout')
def admin_logout():
    session.pop('admin_logged_in', None)
    session.pop('admin_name', None)
    return redirect(url_for('admin_login'))

@app.route('/admin')
def admin_dashboard():
    if not session.get('admin_logged_in'): 
        return redirect(url_for('admin_login'))
        
    con = get_db()
    products, orders, users, stats = [], [], [], {}
    
    if con:
        try:
            products = con.execute("SELECT * FROM products ORDER BY id DESC").fetchall()
            orders = con.execute("SELECT * FROM orders ORDER BY id DESC").fetchall()
            users = con.execute("SELECT * FROM users ORDER BY id DESC").fetchall()
            
            # Dashboard Stats
            total_orders = con.execute("SELECT COUNT(*) c FROM orders").fetchone()['c']
            total_revenue = con.execute("SELECT COALESCE(SUM(total_amount), 0) s FROM orders WHERE status != 'Cancelled'").fetchone()['s']
            total_users = con.execute("SELECT COUNT(*) c FROM users").fetchone()['c']
            
            stats = {
                'total_orders': total_orders,
                'total_revenue': round(total_revenue, 2),
                'total_users': total_users
            }
        except Exception as e:
            print(f"Admin Dashboard Error: {e}")
        finally:
            close_db(con)
            
    settings = {k: get_setting(k) for k in ["site_name", "hero_badge", "hero_title", "hero_title_highlight", "hero_desc", "hero_btn", "hero_image", "products_title", "products_subtitle", "footer_text", "contact_email", "contact_phone", "contact_address"]}
    
    return render_template('admin.html', products=products, orders=orders, users=users, stats=stats, settings=settings)

# --- ADMIN PRODUCT MANAGEMENT ---
@app.route('/admin/product/add', methods=['POST'])
def admin_add_product():
    if not session.get('admin_logged_in'): return redirect(url_for('admin_login'))
    
    name = request.form.get('name')
    price = float(request.form.get('price', 0))
    description = request.form.get('description')
    image_url = request.form.get('image_url')
    category = request.form.get('category', 'General')
    
    con = get_db()
    if con:
        try:
            con.execute("INSERT INTO products (name, price, description, image_url, category, created_at) VALUES (?, ?, ?, ?, ?, ?)",
                        (name, price, description, image_url, category, datetime.now().isoformat()))
            con.commit()
            flash("Product added successfully!", "success")
        except Exception as e:
            flash("Error adding product.", "danger")
        finally:
            close_db(con)
            
    return redirect(url_for('admin_dashboard'))

@app.route('/admin/product/delete/<int:pid>')
def admin_delete_product(pid):
    if not session.get('admin_logged_in'): return redirect(url_for('admin_login'))
    
    con = get_db()
    if con:
        try:
            con.execute("DELETE FROM products WHERE id=?", (pid,))
            con.commit()
            flash("Product deleted.", "success")
        except Exception as e:
            flash("Error deleting product.", "danger")
        finally:
            close_db(con)
            
    return redirect(url_for('admin_dashboard'))

# --- ADMIN ORDER MANAGEMENT ---
@app.route('/admin/order/update/<string:order_id>', methods=['POST'])
def admin_update_order(order_id):
    if not session.get('admin_logged_in'): return redirect(url_for('admin_login'))
    
    new_status = request.form.get('status')
    con = get_db()
    if con:
        try:
            con.execute("UPDATE orders SET status=? WHERE order_id=?", (new_status, order_id))
            con.commit()
            flash(f"Order {order_id} marked as {new_status}.", "success")
        except Exception as e:
            flash("Error updating order status.", "danger")
        finally:
            close_db(con)
            
    return redirect(url_for('admin_dashboard'))

@app.route('/admin/settings/update', methods=['POST'])
def admin_update_settings():
    if not session.get('admin_logged_in'): return redirect(url_for('admin_login'))
    
    for key in request.form.keys():
        if key in ["site_name", "hero_badge", "hero_title", "hero_title_highlight", "hero_desc", "hero_btn", "hero_image", "products_title", "products_subtitle", "footer_text", "contact_email", "contact_phone", "contact_address"]:
            set_setting(key, request.form.get(key))
            
    flash("Website Content Updated Successfully!", "success")
    return redirect(url_for('admin_dashboard'))
