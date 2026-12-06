import os
import sys
import types
import uuid
from datetime import datetime
from flask import Flask, request, redirect, url_for, session, jsonify, render_template_string

# Python 3.13 compatibility fix for razorpay
if "pkg_resources" not in sys.modules:
    pkg_mod = types.ModuleType("pkg_resources")
    pkg_mod.get_distribution = lambda name: None
    pkg_mod.DistributionNotFound = Exception
    sys.modules["pkg_resources"] = pkg_mod

import razorpay

app = Flask(__name__)
app.secret_key = os.environ.get("SECRET_KEY", "sabana_mug_store_super_secret_2026")

# Owner mode unlock secret (?owner=sabana2026)
OWNER_SECRET_KEY = os.environ.get("OWNER_KEY", "sabana2026")

# Razorpay Keys (Reads from Railway Environment Variables, or uses your Test Keys)
RAZORPAY_KEY_ID = os.environ.get("RAZORPAY_KEY_ID", "rzp_test_U8JCIxfDCcwkw0")
RAZORPAY_KEY_SECRET = os.environ.get("RAZORPAY_KEY_SECRET", "ePy6JR6aN299EU83Gqfh38JG")

razorpay_client = razorpay.Client(auth=(RAZORPAY_KEY_ID, RAZORPAY_KEY_SECRET))

# Editable Site Configuration (Live editable via Owner Mode)
SITE_CONFIG = {
    "brand_name": "SABANA",
    "brand_sub": "MUG STORE",
    "top_banner": "Free Delivery above ₹499 • 7-Day Easy Replacement • 100% Breakage-Safe Packaging",
    "hero_badge": "HANDCRAFTED CERAMIC & PREMIUM COLLECTION",
    "hero_title": "Sip Your Coffee in Royal Style.",
    "hero_subtitle": "Premium microwave-safe ceramic & matte finish mugs crafted for your daily chai and coffee. Fast delivery across India.",
    "hero_image": "https://images.unsplash.com/photo-1514228742587-6b1558fcca3d?auto=format&fit=crop&w=900&q=80",
    "support_phone": "+91 98765 43210",
    "support_whatsapp": "+91 98765 43210",
    "support_email": "support@sanamugstore.store",
    "hq_address": "Sabana Mug Store HQ, Gwalior - Morena Road, Madhya Pradesh, India - 476001",
    "return_policy": "7-Day Easy Replacement & Refund Guarantee on any transit damage or manufacturing defect. 100% Buyer Protection.",
    "footer_year": "© 2026 Sabana Mug Store. All Rights Reserved."
}

# Initial Products List (Live editable via Owner Mode)
PRODUCTS = [
    {
        "id": "mug-1",
        "name": "Royal Amber Ceramic Coffee Mug (350ml)",
        "price": 499,
        "mrp": 799,
        "image": "https://images.unsplash.com/photo-1514228742587-6b1558fcca3d?auto=format&fit=crop&w=800&q=80",
        "description": "High-fired glossy ceramic mug with ergonomic comfort grip for daily tea & coffee."
    },
    {
        "id": "mug-2",
        "name": "Matte Black Morning Brew Mug (400ml)",
        "price": 549,
        "mrp": 899,
        "image": "https://images.unsplash.com/photo-1577937927133-66ef06acdf18?auto=format&fit=crop&w=800&q=80",
        "description": "Minimalist matte finish mug, microwave & dishwasher safe, packed in breakage-safe box."
    },
    {
        "id": "mug-3",
        "name": "Artisan Speckled Clay Tea Mug (320ml)",
        "price": 449,
        "mrp": 699,
        "image": "https://images.unsplash.com/photo-1517256064527-09c73fc73e38?auto=format&fit=crop&w=800&q=80",
        "description": "Hand-glazed speckled stoneware mug that keeps your beverage warm longer."
    },
    {
        "id": "mug-4",
        "name": "Classic Ivory Couple Mug Set (Pack of 2)",
        "price": 799,
        "mrp": 1299,
        "image": "https://images.unsplash.com/photo-1509042239860-f550ce710b93?auto=format&fit=crop&w=800&q=80",
        "description": "Gift-ready premium ceramic mug pair with gold-rimmed finish and velvet box."
    }
]

ORDERS = []


def is_owner():
    return bool(session.get("is_owner", False))


def get_cart():
    return session.get("cart", {})


def save_cart(cart):
    session["cart"] = cart
    session.modified = True


def get_product(pid):
    for p in PRODUCTS:
        if p["id"] == pid:
            return p
    return None


def calc_cart_summary():
    cart = get_cart()
    items = []
    subtotal = 0
    total_mrp = 0
    count = 0
    for pid, qty in cart.items():
        p = get_product(pid)
        if p and int(qty) > 0:
            q = int(qty)
            line_total = p["price"] * q
            line_mrp = p.get("mrp", p["price"]) * q
            subtotal += line_total
            total_mrp += line_mrp
            count += q
            items.append({
                "product": p,
                "qty": q,
                "line_total": line_total
            })
    shipping = 0 if (subtotal == 0 or subtotal >= 499) else 49
    total = subtotal + shipping
    savings = max(0, total_mrp - subtotal)
    return items, subtotal, shipping, total, count, savings


HTML_TEMPLATE = """
<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="UTF-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1.0" />
  <title>{{ cfg.brand_name }} {{ cfg.brand_sub }} - Official Store</title>
  <script src="https://cdn.tailwindcss.com"></script>
  <script src="https://checkout.razorpay.com/v1/checkout.js"></script>
  <style>
    html { scroll-behavior: smooth; }
    .no-scrollbar::-webkit-scrollbar { display: none; }
    .no-scrollbar { -ms-overflow-style: none; scrollbar-width: none; }
  </style>
</head>
<body class="bg-stone-100 text-stone-900 font-sans antialiased">

  <!-- Top Trust Strip -->
  <div class="bg-stone-950 text-amber-200 text-xs sm:text-sm py-2 px-4 text-center font-medium tracking-wide">
    {{ cfg.top_banner }}
  </div>

  <!-- Sticky Navbar -->
  <header class="sticky top-0 z-40 bg-white/95 backdrop-blur border-b border-stone-200 shadow-sm">
    <div class="max-w-6xl mx-auto px-4 py-3 flex items-center justify-between gap-3">
      <a href="/" class="flex items-center gap-2">
        <div class="w-9 h-9 rounded-xl bg-amber-600 text-white font-black flex items-center justify-center text-lg shadow">
          {{ cfg.brand_name[:1] }}
        </div>
        <div>
          <span class="font-extrabold text-lg sm:text-xl tracking-tight text-stone-900">{{ cfg.brand_name }}</span>
          <span class="block text-[10px] font-bold tracking-widest text-amber-700 uppercase -mt-1">{{ cfg.brand_sub }}</span>
        </div>
      </a>

      <nav class="hidden md:flex items-center gap-6 text-sm font-semibold text-stone-700">
        <a href="#products-section" class="hover:text-amber-600 transition">Shop Mugs</a>
        <a href="#trust-section" class="hover:text-amber-600 transition">7-Day Return Policy</a>
        <a href="#support-hq" class="hover:text-amber-600 transition">HQ & Support</a>
      </nav>

      <div class="flex items-center gap-2">
        {% if is_owner %}
          <span class="bg-emerald-100 text-emerald-800 border border-emerald-300 text-xs font-bold px-2.5 py-1 rounded-full">
            Owner Mode ON
          </span>
          <a href="/owner-logout" class="text-xs font-semibold text-red-600 hover:underline px-1">Exit</a>
        {% endif %}
        <a href="#checkout-section" class="bg-amber-600 hover:bg-amber-700 text-white font-bold text-xs sm:text-sm px-4 py-2.5 rounded-xl shadow flex items-center gap-2 transition">
          <span>🛒 Cart ({{ cart_count }})</span>
          <span class="bg-amber-800/60 px-2 py-0.5 rounded-lg">₹{{ total }}</span>
        </a>
      </div>
    </div>
  </header>

  {% if msg %}
  <div class="max-w-6xl mx-auto px-4 mt-4">
    <div class="bg-emerald-50 border border-emerald-300 text-emerald-900 px-4 py-3 rounded-xl text-sm font-semibold flex justify-between items-center">
      <span>✅ {{ msg }}</span>
      <a href="/" class="text-xs underline">Dismiss</a>
    </div>
  </div>
  {% endif %}

  <!-- OWNER FULL SITE EDITOR PANEL -->
  {% if is_owner %}
  <section class="max-w-6xl mx-auto px-4 mt-6">
    <div class="bg-amber-50 border-2 border-amber-400 rounded-2xl p-5 shadow-md space-y-6">
      <div class="flex flex-wrap items-center justify-between gap-2 border-b border-amber-200 pb-3">
        <div>
          <h2 class="text-lg font-extrabold text-stone-900">⚙️ Owner Control Panel (Edit Everything Live)</h2>
          <p class="text-xs text-stone-600">Edit Hero Banner, Images, Texts, Support Contact, HQ Address, Return Policy & Products.</p>
        </div>
        <a href="#orders-panel" class="bg-stone-900 text-white text-xs font-bold px-3 py-2 rounded-lg">View Orders ({{ orders|length }})</a>
      </div>

      <!-- 1. Edit Website Text, Banner Image, Support & HQ -->
      <form method="POST" action="/owner/update-site" class="grid grid-cols-1 md:grid-cols-2 gap-4 bg-white p-4 rounded-xl border border-amber-200">
        <h3 class="md:col-span-2 font-bold text-sm text-amber-800 uppercase tracking-wider">1. Edit Interface, Hero Banner & HQ Support Details</h3>
        
        <div>
          <label class="block text-xs font-bold text-stone-700 mb-1">Brand Name</label>
          <input type="text" name="brand_name" value="{{ cfg.brand_name }}" class="w-full border rounded-lg px-3 py-2 text-sm" required />
        </div>
        <div>
          <label class="block text-xs font-bold text-stone-700 mb-1">Brand Subtitle</label>
          <input type="text" name="brand_sub" value="{{ cfg.brand_sub }}" class="w-full border rounded-lg px-3 py-2 text-sm" required />
        </div>
        <div class="md:col-span-2">
          <label class="block text-xs font-bold text-stone-700 mb-1">Top Offer Strip Text</label>
          <input type="text" name="top_banner" value="{{ cfg.top_banner }}" class="w-full border rounded-lg px-3 py-2 text-sm" required />
        </div>
        <div>
          <label class="block text-xs font-bold text-stone-700 mb-1">Hero Badge Text</label>
          <input type="text" name="hero_badge" value="{{ cfg.hero_badge }}" class="w-full border rounded-lg px-3 py-2 text-sm" required />
        </div>
        <div>
          <label class="block text-xs font-bold text-stone-700 mb-1">Hero Main Heading</label>
          <input type="text" name="hero_title" value="{{ cfg.hero_title }}" class="w-full border rounded-lg px-3 py-2 text-sm" required />
        </div>
        <div class="md:col-span-2">
          <label class="block text-xs font-bold text-stone-700 mb-1">Hero Banner Image URL (Paste any image link)</label>
          <input type="url" name="hero_image" value="{{ cfg.hero_image }}" class="w-full border rounded-lg px-3 py-2 text-sm" required />
        </div>
        <div class="md:col-span-2">
          <label class="block text-xs font-bold text-stone-700 mb-1">Hero Subtitle / Description</label>
          <textarea name="hero_subtitle" rows="2" class="w-full border rounded-lg px-3 py-2 text-sm" required>{{ cfg.hero_subtitle }}</textarea>
        </div>

        <div>
          <label class="block text-xs font-bold text-stone-700 mb-1">Customer Support Phone</label>
          <input type="text" name="support_phone" value="{{ cfg.support_phone }}" class="w-full border rounded-lg px-3 py-2 text-sm" required />
        </div>
        <div>
          <label class="block text-xs font-bold text-stone-700 mb-1">WhatsApp Support Number</label>
          <input type="text" name="support_whatsapp" value="{{ cfg.support_whatsapp }}" class="w-full border rounded-lg px-3 py-2 text-sm" required />
        </div>
        <div>
          <label class="block text-xs font-bold text-stone-700 mb-1">Support Email</label>
          <input type="email" name="support_email" value="{{ cfg.support_email }}" class="w-full border rounded-lg px-3 py-2 text-sm" required />
        </div>
        <div>
          <label class="block text-xs font-bold text-stone-700 mb-1">Footer Copyright Text</label>
          <input type="text" name="footer_year" value="{{ cfg.footer_year }}" class="w-full border rounded-lg px-3 py-2 text-sm" required />
        </div>
        <div class="md:col-span-2">
          <label class="block text-xs font-bold text-stone-700 mb-1">HQ Office Address</label>
          <input type="text" name="hq_address" value="{{ cfg.hq_address }}" class="w-full border rounded-lg px-3 py-2 text-sm" required />
        </div>
        <div class="md:col-span-2">
          <label class="block text-xs font-bold text-stone-700 mb-1">7-Day Return Policy Details</label>
          <textarea name="return_policy" rows="2" class="w-full border rounded-lg px-3 py-2 text-sm" required>{{ cfg.return_policy }}</textarea>
        </div>

        <div class="md:col-span-2">
          <button type="submit" class="bg-stone-900 hover:bg-stone-800 text-white font-bold text-sm px-5 py-2.5 rounded-xl">
            Save Website & HQ Changes
          </button>
        </div>
      </form>

      <!-- 2. Add New Product Form -->
      <form method="POST" action="/owner/add-product" class="grid grid-cols-1 md:grid-cols-4 gap-3 bg-white p-4 rounded-xl border border-amber-200">
        <h3 class="md:col-span-4 font-bold text-sm text-amber-800 uppercase tracking-wider">2. Add New Mug Product</h3>
        <input type="text" name="name" placeholder="Mug Name (e.g. Royal Gold Mug)" class="border rounded-lg px-3 py-2 text-sm" required />
        <input type="number" name="price" placeholder="Selling Price ₹ (e.g. 499)" class="border rounded-lg px-3 py-2 text-sm" required />
        <input type="number" name="mrp" placeholder="MRP ₹ (e.g. 799)" class="border rounded-lg px-3 py-2 text-sm" required />
        <input type="url" name="image" placeholder="Image URL (https://...)" class="border rounded-lg px-3 py-2 text-sm" required />
        <input type="text" name="description" placeholder="Short product details..." class="md:col-span-3 border rounded-lg px-3 py-2 text-sm" required />
        <button type="submit" class="bg-amber-600 hover:bg-amber-700 text-white font-bold text-sm px-4 py-2 rounded-lg">
          + Add Product
        </button>
      </form>
    </div>
  </section>
  {% endif %}

  <!-- HERO BANNER SECTION -->
  <section class="max-w-6xl mx-auto px-4 pt-6 pb-4">
    <div class="bg-gradient-to-br from-stone-900 via-stone-800 to-amber-950 text-white rounded-3xl p-6 sm:p-10 shadow-xl grid grid-cols-1 lg:grid-cols-12 gap-8 items-center">
      <div class="lg:col-span-7 space-y-4">
        <span class="inline-block bg-amber-500/20 border border-amber-400/40 text-amber-300 text-xs font-bold px-3 py-1 rounded-full tracking-wider">
          {{ cfg.hero_badge }}
        </span>
        <h1 class="text-3xl sm:text-5xl font-black leading-tight tracking-tight">
          {{ cfg.hero_title }}
        </h1>
        <p class="text-stone-300 text-sm sm:text-base max-w-xl leading-relaxed">
          {{ cfg.hero_subtitle }}
        </p>
        <div class="flex flex-wrap gap-3 pt-2">
          <a href="#products-section" class="bg-amber-500 hover:bg-amber-400 text-stone-950 font-extrabold px-6 py-3 rounded-xl text-sm shadow-lg transition">
            Explore Collection ↓
          </a>
          <a href="#support-hq" class="bg-white/10 hover:bg-white/20 text-white font-semibold px-5 py-3 rounded-xl text-sm border border-white/15 transition">
            Contact HQ & Support
          </a>
        </div>
        <!-- Mini Trust Tags -->
        <div class="grid grid-cols-3 gap-2 pt-4 border-t border-white/10 text-xs text-stone-300">
          <div>🔄 <strong class="text-white">7-Day</strong> Replacement</div>
          <div>💳 <strong class="text-white">UPI / Card / COD</strong></div>
          <div>🛡️ <strong class="text-white">Safe</strong> Packaging</div>
        </div>
      </div>
      <div class="lg:col-span-5">
        <div class="relative rounded-2xl overflow-hidden border-4 border-white/10 shadow-2xl aspect-[4/3] bg-stone-800">
          <img src="{{ cfg.hero_image }}" alt="Featured Mug" class="w-full h-full object-cover" />
          <div class="absolute bottom-3 left-3 right-3 bg-black/70 backdrop-blur-md px-4 py-2.5 rounded-xl flex items-center justify-between text-xs">
            <span class="font-bold text-amber-300">★ 4.9/5 Rated Store</span>
            <span class="text-stone-200">Verified Indian Brand</span>
          </div>
        </div>
      </div>
    </div>
  </section>

  <!-- HORIZONTAL FEATURED SCROLL STRIP (FLIPKART STYLE) -->
  <section class="max-w-6xl mx-auto px-4 py-4">
    <div class="flex items-center justify-between mb-3">
      <h2 class="text-lg sm:text-xl font-extrabold text-stone-900">🔥 Trending Best-Sellers</h2>
      <span class="text-xs font-semibold text-stone-500">Swipe horizontally →</span>
    </div>
    <div class="flex gap-4 overflow-x-auto no-scrollbar pb-2 snap-x">
      {% for p in products %}
      <div class="min-w-[240px] sm:min-w-[270px] snap-start bg-white rounded-2xl border border-stone-200 p-3 shadow-sm hover:shadow-md transition flex flex-col justify-between">
        <div>
          <div class="relative h-40 rounded-xl overflow-hidden bg-stone-100 mb-3">
            <img src="{{ p.image }}" alt="{{ p.name }}" class="w-full h-full object-cover" />
            <span class="absolute top-2 left-2 bg-emerald-600 text-white text-[10px] font-bold px-2 py-0.5 rounded-md">
              7-Day Return
            </span>
          </div>
          <h3 class="font-bold text-sm text-stone-900 line-clamp-1">{{ p.name }}</h3>
          <div class="flex items-baseline gap-2 mt-1">
            <span class="text-base font-black text-stone-900">₹{{ p.price }}</span>
            {% if p.mrp and p.mrp > p.price %}
              <span class="text-xs text-stone-400 line-through">₹{{ p.mrp }}</span>
              <span class="text-xs font-bold text-emerald-600">
                {{ (((p.mrp - p.price) * 100) // p.mrp) }}% OFF
              </span>
            {% endif %}
          </div>
        </div>
        <form method="POST" action="/buy-now/{{ p.id }}" class="mt-3">
          <button type="submit" class="w-full bg-amber-600 hover:bg-amber-700 text-white font-bold text-xs py-2.5 rounded-xl transition">
            ⚡ Buy Now
          </button>
        </form>
      </div>
      {% endfor %}
    </div>
  </section>

  <!-- ALL PRODUCTS CATALOG GRID -->
  <section id="products-section" class="max-w-6xl mx-auto px-4 py-6">
    <div class="flex flex-wrap items-end justify-between gap-2 mb-5">
      <div>
        <h2 class="text-2xl font-black text-stone-900">Our Premium Mug Collection</h2>
        <p class="text-xs sm:text-sm text-stone-600">Every order comes with 7-Day Easy Replacement & Breakage-Safe Box</p>
      </div>
    </div>

    <div class="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 gap-6">
      {% for p in products %}
      <div class="bg-white rounded-2xl border border-stone-200 overflow-hidden shadow-sm hover:shadow-lg transition flex flex-col justify-between">
        <div>
          <div class="relative h-60 bg-stone-100 overflow-hidden">
            <img src="{{ p.image }}" alt="{{ p.name }}" class="w-full h-full object-cover hover:scale-105 transition duration-300" />
            <div class="absolute top-3 left-3 flex gap-1.5">
              <span class="bg-stone-900/85 text-white text-[11px] font-bold px-2.5 py-1 rounded-lg">✔ Verified</span>
              <span class="bg-amber-500 text-stone-950 text-[11px] font-extrabold px-2.5 py-1 rounded-lg">7-Day Return</span>
            </div>
          </div>

          <div class="p-5">
            <h3 class="font-extrabold text-lg text-stone-900 leading-snug">{{ p.name }}</h3>
            <p class="text-xs text-stone-600 mt-1.5 leading-relaxed">{{ p.description }}</p>

            <div class="flex items-baseline gap-2.5 mt-4">
              <span class="text-2xl font-black text-stone-900">₹{{ p.price }}</span>
              {% if p.mrp and p.mrp > p.price %}
                <span class="text-sm text-stone-400 line-through">₹{{ p.mrp }}</span>
                <span class="text-xs font-extrabold text-emerald-600 bg-emerald-50 px-2 py-0.5 rounded">
                  Save ₹{{ p.mrp - p.price }}
                </span>
              {% endif %}
            </div>
            <p class="text-[11px] text-stone-500 mt-1">Inclusive of all taxes • Free Delivery on ₹499+</p>
          </div>
        </div>

        <div class="px-5 pb-5 space-y-2">
          <div class="grid grid-cols-2 gap-2">
            <form method="POST" action="/add-to-cart/{{ p.id }}">
              <button type="submit" class="w-full bg-stone-900 hover:bg-stone-800 text-white font-bold text-xs sm:text-sm py-3 rounded-xl transition">
                + Add to Cart
              </button>
            </form>
            <form method="POST" action="/buy-now/{{ p.id }}">
              <button type="submit" class="w-full bg-amber-600 hover:bg-amber-700 text-white font-extrabold text-xs sm:text-sm py-3 rounded-xl shadow transition">
                ⚡ Buy Now
              </button>
            </form>
          </div>

          <!-- Owner Edit / Delete Controls for Each Product -->
          {% if is_owner %}
          <div class="pt-3 border-t border-stone-200 mt-3">
            <button type="button" onclick="toggleEdit('edit-{{ p.id }}')" class="w-full text-xs font-bold bg-amber-100 text-amber-900 py-1.5 rounded-lg mb-2">
              ✏️ Edit This Product
            </button>
            <form id="edit-{{ p.id }}" method="POST" action="/owner/edit-product/{{ p.id }}" class="hidden space-y-2 bg-stone-50 p-3 rounded-xl border">
              <input type="text" name="name" value="{{ p.name }}" class="w-full border rounded px-2.5 py-1.5 text-xs" required />
              <div class="grid grid-cols-2 gap-2">
                <input type="number" name="price" value="{{ p.price }}" placeholder="Price" class="w-full border rounded px-2.5 py-1.5 text-xs" required />
                <input type="number" name="mrp" value="{{ p.mrp }}" placeholder="MRP" class="w-full border rounded px-2.5 py-1.5 text-xs" required />
              </div>
              <input type="url" name="image" value="{{ p.image }}" class="w-full border rounded px-2.5 py-1.5 text-xs" required />
              <textarea name="description" rows="2" class="w-full border rounded px-2.5 py-1.5 text-xs" required>{{ p.description }}</textarea>
              <button type="submit" class="w-full bg-emerald-600 text-white font-bold text-xs py-2 rounded-lg">Save Changes</button>
            </form>
            <form method="POST" action="/owner/delete-product/{{ p.id }}" onsubmit="return confirm('Delete this product?');">
              <button type="submit" class="w-full text-xs font-bold text-red-600 hover:bg-red-50 py-1.5 rounded-lg">
                🗑️ Delete Product
              </button>
            </form>
          </div>
          {% endif %}
        </div>
      </div>
      {% endfor %}
    </div>
  </section>

  <!-- FLIPKART STYLE 2-STEP CHECKOUT SECTION (CART -> ADDRESS -> PAYMENT OPTIONS) -->
  <section id="checkout-section" class="max-w-6xl mx-auto px-4 py-8">
    <div class="bg-white rounded-3xl border border-stone-200 shadow-lg overflow-hidden">
      <div class="bg-stone-900 text-white px-6 py-4 flex flex-wrap items-center justify-between gap-2">
        <h2 class="text-lg sm:text-xl font-black">🛍️ Secure Checkout & Delivery</h2>
        <span class="text-xs text-amber-300 font-semibold">100% Safe Payments via Razorpay & COD</span>
      </div>

      {% if not cart_items %}
      <div class="p-10 text-center space-y-3">
        <p class="text-stone-500 text-sm">Your shopping cart is currently empty.</p>
        <a href="#products-section" class="inline-block bg-amber-600 text-white font-bold text-sm px-5 py-2.5 rounded-xl">
          Browse Mugs & Buy Now
        </a>
      </div>
      {% else %}
      <div class="p-6 grid grid-cols-1 lg:grid-cols-12 gap-8">
        
        <!-- Left Column: Cart Items + Step 1 Delivery Address + Step 2 Payment Options -->
        <div class="lg:col-span-7 space-y-6">
          
          <!-- Cart Items List -->
          <div class="space-y-3">
            <h3 class="font-extrabold text-sm uppercase tracking-wider text-stone-500">Order Items ({{ cart_count }})</h3>
            {% for item in cart_items %}
            <div class="flex items-center justify-between gap-3 bg-stone-50 p-3 rounded-2xl border border-stone-200">
              <div class="flex items-center gap-3">
                <img src="{{ item.product.image }}" class="w-16 h-16 rounded-xl object-cover border" />
                <div>
                  <h4 class="font-bold text-sm text-stone-900">{{ item.product.name }}</h4>
                  <p class="text-xs font-extrabold text-amber-700">₹{{ item.product.price }} × {{ item.qty }} = ₹{{ item.line_total }}</p>
                  <span class="text-[10px] text-emerald-700 font-bold">✔ 7-Day Replacement Eligible</span>
                </div>
              </div>
              <div class="flex items-center gap-1.5">
                <form method="POST" action="/update-cart/{{ item.product.id }}">
                  <input type="hidden" name="op" value="dec" />
                  <button class="w-7 h-7 rounded-lg bg-white border font-bold text-sm">-</button>
                </form>
                <span class="px-2 text-sm font-bold">{{ item.qty }}</span>
                <form method="POST" action="/update-cart/{{ item.product.id }}">
                  <input type="hidden" name="op" value="inc" />
                  <button class="w-7 h-7 rounded-lg bg-white border font-bold text-sm">+</button>
                </form>
              </div>
            </div>
            {% endfor %}
          </div>

          <!-- STEP 1: FLIPKART-STYLE DELIVERY ADDRESS FORM -->
          <div class="border-2 border-amber-500/40 rounded-2xl p-5 bg-amber-50/30 space-y-4">
            <div class="flex items-center justify-between">
              <h3 class="font-black text-base text-stone-900 flex items-center gap-2">
                <span class="bg-amber-600 text-white w-6 h-6 rounded-full text-xs flex items-center justify-center">1</span>
                Delivery Address Details
              </h3>
              {% if address_saved %}
                <span class="text-xs font-bold text-emerald-700 bg-emerald-100 px-2.5 py-1 rounded-full">✔ Address Saved</span>
              {% endif %}
            </div>

            <form method="POST" action="/save-address" class="grid grid-cols-1 sm:grid-cols-2 gap-3">
              <div>
                <label class="block text-xs font-bold text-stone-700 mb-1">Full Name *</label>
                <input type="text" name="full_name" value="{{ addr.get('full_name', '') }}" placeholder="Enter customer full name" class="w-full bg-white border border-stone-300 rounded-xl px-3 py-2.5 text-sm" required />
              </div>
              <div>
                <label class="block text-xs font-bold text-stone-700 mb-1">10-Digit Mobile Number *</label>
                <input type="tel" name="phone" value="{{ addr.get('phone', '') }}" placeholder="e.g. 9876543210" pattern="[0-9]{10}" class="w-full bg-white border border-stone-300 rounded-xl px-3 py-2.5 text-sm" required />
              </div>
              <div>
                <label class="block text-xs font-bold text-stone-700 mb-1">Pincode *</label>
                <input type="text" name="pincode" value="{{ addr.get('pincode', '') }}" placeholder="e.g. 476001" pattern="[0-9]{6}" class="w-full bg-white border border-stone-300 rounded-xl px-3 py-2.5 text-sm" required />
              </div>
              <div>
                <label class="block text-xs font-bold text-stone-700 mb-1">City / District *</label>
                <input type="text" name="city" value="{{ addr.get('city', '') }}" placeholder="e.g. Gwalior / Morena" class="w-full bg-white border border-stone-300 rounded-xl px-3 py-2.5 text-sm" required />
              </div>
              <div>
                <label class="block text-xs font-bold text-stone-700 mb-1">State *</label>
                <input type="text" name="state" value="{{ addr.get('state', '') }}" placeholder="e.g. Madhya Pradesh" class="w-full bg-white border border-stone-300 rounded-xl px-3 py-2.5 text-sm" required />
              </div>
              <div>
                <label class="block text-xs font-bold text-stone-700 mb-1">Landmark (Optional)</label>
                <input type="text" name="landmark" value="{{ addr.get('landmark', '') }}" placeholder="Near Temple / School / Road" class="w-full bg-white border border-stone-300 rounded-xl px-3 py-2.5 text-sm" />
              </div>
              <div class="sm:col-span-2">
                <label class="block text-xs font-bold text-stone-700 mb-1">Full House No., Building, Street, Area *</label>
                <textarea name="street" rows="2" placeholder="House/Flat No., Colony, Village/Street..." class="w-full bg-white border border-stone-300 rounded-xl px-3 py-2 text-sm" required>{{ addr.get('street', '') }}</textarea>
              </div>
              <div class="sm:col-span-2">
                <button type="submit" class="w-full bg-stone-900 hover:bg-stone-800 text-white font-extrabold text-sm py-3 rounded-xl shadow transition">
                  Deliver Here & Choose Payment Method →
                </button>
              </div>
            </form>
          </div>

          <!-- STEP 2: PAYMENT OPTIONS (SHOWS AFTER ADDRESS IS SAVED) -->
          <div id="payment-options-box" class="border-2 {% if address_saved %}border-emerald-500 bg-white{% else %}border-stone-200 bg-stone-50 opacity-60{% endif %} rounded-2xl p-5 space-y-4">
            <h3 class="font-black text-base text-stone-900 flex items-center gap-2">
              <span class="bg-emerald-600 text-white w-6 h-6 rounded-full text-xs flex items-center justify-center">2</span>
              Select Payment Option
            </h3>

            {% if not address_saved %}
              <p class="text-xs text-stone-600">Please fill and save your Delivery Address above first to unlock all payment options.</p>
            {% else %}
              <div class="bg-stone-50 p-3 rounded-xl border text-xs text-stone-700">
                <strong>Delivering to:</strong> {{ addr.full_name }} ({{ addr.phone }}) — {{ addr.street }}, {{ addr.city }}, {{ addr.state }} - {{ addr.pincode }}
              </div>

              <div class="space-y-2.5">
                <label class="flex items-center justify-between p-3.5 rounded-xl border-2 border-amber-500 bg-amber-50/40 cursor-pointer">
                  <div class="flex items-center gap-3">
                    <input type="radio" name="pay_method" value="RAZORPAY" checked class="w-4 h-4 accent-amber-600" />
                    <div>
                      <span class="font-extrabold text-sm text-stone-900 block">UPI / QR / Credit & Debit Card / NetBanking / Wallets</span>
                      <span class="text-xs text-stone-600">Google Pay, PhonePe, Paytm, Visa, Mastercard, RuPay (Instant Confirmation)</span>
                    </div>
                  </div>
                  <span class="text-xs font-extrabold bg-emerald-100 text-emerald-800 px-2 py-1 rounded">Razorpay</span>
                </label>

                <label class="flex items-center justify-between p-3.5 rounded-xl border border-stone-300 bg-white cursor-pointer">
                  <div class="flex items-center gap-3">
                    <input type="radio" name="pay_method" value="COD" class="w-4 h-4 accent-amber-600" />
                    <div>
                      <span class="font-extrabold text-sm text-stone-900 block">Cash on Delivery (COD)</span>
                      <span class="text-xs text-stone-600">Pay with Cash or UPI when the mug arrives at your doorstep</span>
                    </div>
                  </div>
                  <span class="text-xs font-bold bg-stone-100 text-stone-700 px-2 py-1 rounded">Pay on Delivery</span>
                </label>
              </div>

              <button type="button" onclick="proceedToPay()" class="w-full bg-amber-600 hover:bg-amber-700 text-white font-black text-base py-3.5 rounded-xl shadow-lg transition">
                Place Order & Pay ₹{{ total }} →
              </button>
            {% endif %}
          </div>
        </div>

        <!-- Right Column: Price Details & Buyer Protection Card -->
        <div class="lg:col-span-5 space-y-4">
          <div class="bg-stone-50 rounded-2xl border border-stone-200 p-5 space-y-3">
            <h3 class="font-extrabold text-sm uppercase tracking-wider text-stone-500 border-b pb-2">Price Details</h3>
            <div class="flex justify-between text-sm">
              <span>Price ({{ cart_count }} items)</span>
              <span class="font-semibold">₹{{ subtotal }}</span>
            </div>
            {% if savings > 0 %}
            <div class="flex justify-between text-sm text-emerald-700 font-semibold">
              <span>Total Discount</span>
              <span>- ₹{{ savings }}</span>
            </div>
            {% endif %}
            <div class="flex justify-between text-sm">
              <span>Delivery Charges</span>
              <span class="font-semibold {% if shipping == 0 %}text-emerald-700{% endif %}">
                {% if shipping == 0 %}FREE{% else %}₹{{ shipping }}{% endif %}
              </span>
            </div>
            <div class="border-t border-stone-300 pt-3 flex justify-between text-lg font-black text-stone-900">
              <span>Total Payable</span>
              <span>₹{{ total }}</span>
            </div>
            {% if savings > 0 %}
            <p class="text-xs font-bold text-emerald-700 bg-emerald-50 p-2 rounded-lg text-center">
              🎉 You are saving ₹{{ savings }} on this order!
            </p>
            {% endif %}
          </div>

          <!-- Trust & Policy Assurance Box -->
          <div class="bg-white rounded-2xl border border-stone-200 p-5 space-y-3 text-xs text-stone-600">
            <div class="flex items-start gap-2.5">
              <span class="text-lg">🔄</span>
              <div>
                <strong class="text-stone-900 block">7-Day Easy Replacement Policy</strong>
                <span>Received a damaged or wrong mug? Get an instant free replacement within 7 days.</span>
              </div>
            </div>
            <div class="flex items-start gap-2.5">
              <span class="text-lg">🔒</span>
              <div>
                <strong class="text-stone-900 block">100% Safe & Encrypted Checkout</strong>
                <span>Official Razorpay payment security + Cash on Delivery available across India.</span>
              </div>
            </div>
          </div>
        </div>

      </div>
      {% endif %}
    </div>
  </section>

  <!-- TRUST & 7-DAY RETURN POLICY BANNER -->
  <section id="trust-section" class="max-w-6xl mx-auto px-4 py-4">
    <div class="bg-white rounded-3xl border border-stone-200 p-6 sm:p-8 shadow-sm">
      <div class="grid grid-cols-1 md:grid-cols-3 gap-6">
        <div class="space-y-1.5">
          <div class="text-2xl">🛡️</div>
          <h3 class="font-extrabold text-base text-stone-900">7-Day Replacement & Refund</h3>
          <p class="text-xs text-stone-600 leading-relaxed">{{ cfg.return_policy }}</p>
        </div>
        <div class="space-y-1.5">
          <div class="text-2xl">📦</div>
          <h3 class="font-extrabold text-base text-stone-900">3-Layer Bubble & Foam Box</h3>
          <p class="text-xs text-stone-600 leading-relaxed">Every ceramic mug is drop-tested in heavy corrugated packaging so it reaches you scratch-free.</p>
        </div>
        <div class="space-y-1.5">
          <div class="text-2xl">🏢</div>
          <h3 class="font-extrabold text-base text-stone-900">Verified Indian Store HQ</h3>
          <p class="text-xs text-stone-600 leading-relaxed">Direct customer care on Call, WhatsApp & Email from our registered headquarters in India.</p>
        </div>
      </div>
    </div>
  </section>

  <!-- OWNER ORDERS DASHBOARD (VISIBLE IN OWNER MODE OR WHEN ORDERS EXIST) -->
  {% if is_owner %}
  <section id="orders-panel" class="max-w-6xl mx-auto px-4 py-6">
    <div class="bg-white rounded-3xl border-2 border-stone-900 p-6 shadow-md">
      <h2 class="text-xl font-black text-stone-900 mb-4">📦 Received Customer Orders ({{ orders|length }})</h2>
      {% if not orders %}
        <p class="text-sm text-stone-500">No orders placed yet. Place a test order to see full customer address & payment details here.</p>
      {% else %}
        <div class="space-y-3">
          {% for o in orders|reverse %}
          <div class="p-4 rounded-2xl bg-stone-50 border border-stone-200 text-xs sm:text-sm space-y-1">
            <div class="flex flex-wrap justify-between font-bold text-stone-900">
              <span>Order #{{ o.order_id }} • {{ o.date }}</span>
              <span class="text-emerald-700">₹{{ o.amount }} ({{ o.payment_method }} - {{ o.status }})</span>
            </div>
            <p><strong>Customer:</strong> {{ o.customer.full_name }} | <strong>Phone:</strong> {{ o.customer.phone }}</p>
            <p><strong>Address:</strong> {{ o.customer.street }}, {{ o.customer.landmark }}, {{ o.customer.city }}, {{ o.customer.state }} - {{ o.customer.pincode }}</p>
            <p><strong>Items:</strong> {{ o.items }}</p>
          </div>
          {% endfor %}
        </div>
      {% endif %}
    </div>
  </section>
  {% endif %}

  <!-- FOOTER WITH HQ, CONTACT, SUPPORT EMAIL & 2026 COPYRIGHT -->
  <footer id="support-hq" class="bg-stone-950 text-stone-300 mt-10">
    <div class="max-w-6xl mx-auto px-4 py-12 grid grid-cols-1 md:grid-cols-3 gap-8">
      <div class="space-y-3">
        <h3 class="text-xl font-black text-white">{{ cfg.brand_name }} <span class="text-amber-400">{{ cfg.brand_sub }}</span></h3>
        <p class="text-xs text-stone-400 leading-relaxed">{{ cfg.return_policy }}</p>
        <div class="flex flex-wrap gap-2 pt-2 text-[11px] font-bold">
          <span class="bg-stone-900 border border-stone-800 px-2.5 py-1 rounded">✔ Razorpay Verified</span>
          <span class="bg-stone-900 border border-stone-800 px-2.5 py-1 rounded">✔ 7-Day Return</span>
        </div>
      </div>

      <div class="space-y-2.5 text-xs">
        <h4 class="text-sm font-extrabold text-white uppercase tracking-wider">Customer Care & Support</h4>
        <p>📞 <strong>Call Support:</strong> <a href="tel:{{ cfg.support_phone }}" class="text-amber-400 hover:underline">{{ cfg.support_phone }}</a></p>
        <p>💬 <strong>WhatsApp Support:</strong> <span class="text-amber-400">{{ cfg.support_whatsapp }}</span></p>
        <p>✉️ <strong>Support Email:</strong> <a href="mailto:{{ cfg.support_email }}" class="text-amber-400 hover:underline">{{ cfg.support_email }}</a></p>
        <p class="text-stone-400 pt-1">Support Hours: Mon – Sat (10:00 AM – 7:00 PM IST)</p>
      </div>

      <div class="space-y-2.5 text-xs">
        <h4 class="text-sm font-extrabold text-white uppercase tracking-wider">Registered Headquarters (HQ)</h4>
        <p class="leading-relaxed text-stone-300">📍 {{ cfg.hq_address }}</p>
        <p class="text-stone-400 pt-2">Accepted Payments: UPI, GPay, PhonePe, Paytm, Credit/Debit Cards, NetBanking & Cash on Delivery.</p>
      </div>
    </div>

    <div class="border-t border-stone-800 py-4 px-4 text-center text-xs text-stone-400">
      {{ cfg.footer_year }} • Built for Trusted Shopping in India
    </div>
  </footer>

  <script>
    function toggleEdit(id) {
      const el = document.getElementById(id);
      if (el) el.classList.toggle("hidden");
    }

    async function proceedToPay() {
      const selected = document.querySelector('input[name="pay_method"]:checked');
      const method = selected ? selected.value : "RAZORPAY";

      if (method === "COD") {
        const res = await fetch("/place-cod-order", { method: "POST" });
        const data = await res.json();
        if (data.ok) {
          alert("🎉 Order Placed Successfully via Cash on Delivery! Order ID: " + data.order_id);
          window.location.href = "/?msg=Order+Placed+Successfully+(COD)";
        } else {
          alert(data.error || "Could not place COD order.");
        }
        return;
      }

      // Razorpay Online Payment (UPI, Cards, NetBanking, Wallets)
      const res = await fetch("/create-razorpay-order", { method: "POST" });
      const data = await res.json();
      if (!res.ok || !data.order_id) {
        alert(data.error || "Unable to initiate Razorpay checkout.");
        return;
      }

      const options = {
        key: data.key_id,
        amount: data.amount,
        currency: "INR",
        name: data.brand_name,
        description: "Mug Store Order Payment",
        order_id: data.order_id,
        prefill: {
          name: data.customer_name,
          contact: data.customer_phone
        },
        theme: { color: "#d97706" },
        handler: async function (response) {
          const verifyRes = await fetch("/verify-razorpay-payment", {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify(response)
          });
          const verifyData = await verifyRes.json();
          if (verifyData.ok) {
            alert("🎉 Payment Successful! Order Confirmed. Order ID: " + verifyData.order_id);
            window.location.href = "/?msg=Payment+Successful!+Order+Confirmed";
          } else {
            alert("Payment verification failed.");
          }
        }
      };
      const rzp = new Razorpay(options);
      rzp.on("payment.failed", function (resp) {
        alert("Payment Failed: " + resp.error.description);
      });
      rzp.open();
    }
  </script>
</body>
</html>
"""


@app.route("/")
def home():
    owner_param = request.args.get("owner", "")
    if owner_param and owner_param == OWNER_SECRET_KEY:
        session["is_owner"] = True
        return redirect(url_for("home", msg="Owner Edit Mode Activated"))

    msg = request.args.get("msg", "")
    items, subtotal, shipping, total, count, savings = calc_cart_summary()
    addr = session.get("delivery_address", {})
    address_saved = bool(addr.get("full_name") and addr.get("phone") and addr.get("pincode") and addr.get("street"))

    return render_template_string(
        HTML_TEMPLATE,
        cfg=SITE_CONFIG,
        products=PRODUCTS,
        is_owner=is_owner(),
        cart_items=items,
        subtotal=subtotal,
        shipping=shipping,
        total=total,
        cart_count=count,
        savings=savings,
        addr=addr,
        address_saved=address_saved,
        orders=ORDERS,
        msg=msg
    )


@app.route("/owner-logout")
def owner_logout():
    session.pop("is_owner", None)
    return redirect(url_for("home", msg="Exited Owner Mode"))


@app.route("/owner/update-site", methods=["POST"])
def update_site():
    if not is_owner():
        return redirect(url_for("home"))
    for key in SITE_CONFIG:
        if key in request.form:
            SITE_CONFIG[key] = request.form.get(key, "").strip()
    return redirect(url_for("home", msg="Website Interface & HQ Details Updated!"))


@app.route("/owner/add-product", methods=["POST"])
def add_product():
    if not is_owner():
        return redirect(url_for("home"))
    name = request.form.get("name", "").strip()
    price = int(request.form.get("price", 499))
    mrp = int(request.form.get("mrp", price + 200))
    image = request.form.get("image", "").strip()
    description = request.form.get("description", "").strip()
    if name and image:
        PRODUCTS.append({
            "id": "mug-" + uuid.uuid4().hex[:6],
            "name": name,
            "price": price,
            "mrp": mrp,
            "image": image,
            "description": description
        })
    return redirect(url_for("home", msg="New Mug Added!"))


@app.route("/owner/edit-product/<pid>", methods=["POST"])
def edit_product(pid):
    if not is_owner():
        return redirect(url_for("home"))
    p = get_product(pid)
    if p:
        p["name"] = request.form.get("name", p["name"]).strip()
        p["price"] = int(request.form.get("price", p["price"]))
        p["mrp"] = int(request.form.get("mrp", p.get("mrp", p["price"])))
        p["image"] = request.form.get("image", p["image"]).strip()
        p["description"] = request.form.get("description", p["description"]).strip()
    return redirect(url_for("home", msg="Product Updated!"))


@app.route("/owner/delete-product/<pid>", methods=["POST"])
def delete_product(pid):
    if not is_owner():
        return redirect(url_for("home"))
    global PRODUCTS
    PRODUCTS = [p for p in PRODUCTS if p["id"] != pid]
    cart = get_cart()
    if pid in cart:
        del cart[pid]
        save_cart(cart)
    return redirect(url_for("home", msg="Product Deleted!"))


@app.route("/add-to-cart/<pid>", methods=["POST"])
def add_to_cart(pid):
    if get_product(pid):
        cart = get_cart()
        cart[pid] = int(cart.get(pid, 0)) + 1
        save_cart(cart)
    return redirect(url_for("home", msg="Added to Cart") + "#checkout-section")


@app.route("/buy-now/<pid>", methods=["POST"])
def buy_now(pid):
    if get_product(pid):
        cart = get_cart()
        if pid not in cart:
            cart[pid] = 1
            save_cart(cart)
    return redirect(url_for("home") + "#checkout-section")


@app.route("/update-cart/<pid>", methods=["POST"])
def update_cart(pid):
    cart = get_cart()
    op = request.form.get("op")
    if pid in cart:
        if op == "inc":
            cart[pid] = int(cart[pid]) + 1
        elif op == "dec":
            cart[pid] = int(cart[pid]) - 1
            if cart[pid] <= 0:
                del cart[pid]
        save_cart(cart)
    return redirect(url_for("home") + "#checkout-section")


@app.route("/save-address", methods=["POST"])
def save_address():
    session["delivery_address"] = {
        "full_name": request.form.get("full_name", "").strip(),
        "phone": request.form.get("phone", "").strip(),
        "pincode": request.form.get("pincode", "").strip(),
        "city": request.form.get("city", "").strip(),
        "state": request.form.get("state", "").strip(),
        "landmark": request.form.get("landmark", "").strip(),
        "street": request.form.get("street", "").strip(),
    }
    session.modified = True
    return redirect(url_for("home") + "#payment-options-box")


@app.route("/place-cod-order", methods=["POST"])
def place_cod_order():
    items, _, _, total, _, _ = calc_cart_summary()
    addr = session.get("delivery_address", {})
    if not items or not addr.get("full_name"):
        return jsonify({"ok": False, "error": "Cart or Address missing"}), 400

    order_id = "COD-" + uuid.uuid4().hex[:8].upper()
    summary = ", ".join([f"{i['product']['name']} (x{i['qty']})" for i in items])
    ORDERS.append({
        "order_id": order_id,
        "date": datetime.now().strftime("%d %b %Y, %I:%M %p"),
        "customer": addr,
        "items": summary,
        "amount": total,
        "payment_method": "Cash on Delivery",
        "status": "Confirmed"
    })
    session["cart"] = {}
    session.modified = True
    return jsonify({"ok": True, "order_id": order_id})


@app.route("/create-razorpay-order", methods=["POST"])
def create_razorpay_order():
    items, _, _, total, _, _ = calc_cart_summary()
    addr = session.get("delivery_address", {})
    if total <= 0 or not addr.get("full_name"):
        return jsonify({"error": "Cart or Delivery Address missing"}), 400

    try:
        rzp_order = razorpay_client.order.create({
            "amount": int(total * 100),
            "currency": "INR",
            "payment_capture": 1
        })
        return jsonify({
            "key_id": RAZORPAY_KEY_ID,
            "order_id": rzp_order["id"],
            "amount": int(total * 100),
            "brand_name": f"{SITE_CONFIG['brand_name']} {SITE_CONFIG['brand_sub']}",
            "customer_name": addr.get("full_name", ""),
            "customer_phone": addr.get("phone", "")
        })
    except Exception as e:
        return jsonify({"error": str(e)}), 500


@app.route("/verify-razorpay-payment", methods=["POST"])
def verify_razorpay_payment():
    data = request.get_json() or {}
    items, _, _, total, _, _ = calc_cart_summary()
    addr = session.get("delivery_address", {})

    try:
        razorpay_client.utility.verify_payment_signature({
            "razorpay_order_id": data.get("razorpay_order_id"),
            "razorpay_payment_id": data.get("razorpay_payment_id"),
            "razorpay_signature": data.get("razorpay_signature")
        })
    except Exception:
        return jsonify({"ok": False}), 400

    order_id = data.get("razorpay_payment_id", "RZP-" + uuid.uuid4().hex[:8].upper())
    summary = ", ".join([f"{i['product']['name']} (x{i['qty']})" for i in items])
    ORDERS.append({
        "order_id": order_id,
        "date": datetime.now().strftime("%d %b %Y, %I:%M %p"),
        "customer": addr,
        "items": summary,
        "amount": total,
        "payment_method": "Razorpay Online (UPI/Card/NetBanking)",
        "status": "Paid"
    })
    session["cart"] = {}
    session.modified = True
    return jsonify({"ok": True, "order_id": order_id})


if __name__ == "__main__":
    port = int(os.environ.get("PORT", 8080))
    app.run(host="0.0.0.0", port=port)
