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
