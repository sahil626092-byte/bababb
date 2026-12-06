import os
import sys
import types
import uuid
from flask import Flask, request, redirect, url_for, render_template_string, session, jsonify

# Python 3.13 compatibility fix for razorpay
if "pkg_resources" not in sys.modules:
    pkg_mod = types.ModuleType("pkg_resources")
    pkg_mod.get_distribution = lambda name: types.SimpleNamespace(version="1.4.2")
    sys.modules["pkg_resources"] = pkg_mod
    pkg_mod.DistributionNotFound = Exception


import razorpay

app = Flask(__name__)
app.secret_key = os.environ.get("SECRET_KEY", "sabana_mug_store_secret_2026")

# Owner mode unlock secret (?owner=sabana2026)
OWNER_SECRET_KEY = os.environ.get("OWNER_KEY", "sabana2026")

# Aapki Razorpay Test Keys
RAZORPAY_KEY_ID = os.environ.get("RAZORPAY_KEY_ID", "rzp_test_U8JCIxfDCcwkw0")
RAZORPAY_KEY_SECRET = os.environ.get("RAZORPAY_KEY_SECRET", "ePy6JR6aN299EU83Gqfh38JG")

PRODUCTS = [
    {
        "id": "mug-1",
        "name": "Royal Amber Ceramic Coffee Mug",
        "price": 499,
        "image": "https://images.unsplash.com/photo-1514228742587-6b1558fcca3d?auto=format&fit=crop&w=900&q=80",
        "description": "High-fired glossy ceramic mug with comfortable grip for daily tea & coffee."
    },
    {
        "id": "mug-2",
        "name": "Matte Black Morning Brew Mug",
        "price": 549,
        "image": "https://images.unsplash.com/photo-1577937927133-66ef06acdf18?auto=format&fit=crop&w=900&q=80",
        "description": "Minimalist matte finish mug, microwave safe and packed in breakage-safe box."
    }
]

ORDERS = []


def is_owner():
    return bool(session.get("is_owner"))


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
    for pid, qty in cart.items():
        p = get_product(pid)
        if p and int(qty) > 0:
            q = int(qty)
            line_total = p["price"] * q
            subtotal += line_total
            items.append({
                "product": p,
                "qty": q,
                "line_total": line_total
            })
    shipping = 0 if (subtotal == 0 or subtotal >= 999) else 79
    total = subtotal + shipping
    count = sum(i["qty"] for i in items)
    return items, subtotal, shipping, total, count


HTML_TEMPLATE = """
<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="UTF-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1.0" />
  <title>Sabana Mug Store</title>
  <script src="https://cdn.tailwindcss.com"></script>
  <script src="https://checkout.razorpay.com/v1/checkout.js"></script>
</head>
<body class="bg-stone-50 text-stone-900 min-h-screen flex flex-col">

  <!-- Top Announcement -->
  <div class="bg-stone-900 text-amber-200 text-xs text-center py-2 px-3">
    Free shipping above ₹999 • 100% Breakage-Safe Packaging • Instant Razorpay Checkout
  </div>

  <!-- Navbar -->
  <header class="bg-white border-b border-stone-200 sticky top-0 z-30">
    <div class="max-w-6xl mx-auto px-4 py-3.5 flex items-center justify-between gap-3">
      <a href="/" class="flex items-baseline gap-2">
        <span class="text-xl font-black tracking-tight text-stone-900">SABANA</span>
        <span class="text-xs font-semibold uppercase tracking-widest text-amber-700">Mug Store</span>
      </a>

      <div class="flex items-center gap-3">
        {% if owner %}
          <span class="text-xs font-bold bg-amber-100 text-amber-900 px-2.5 py-1 rounded-full">
            Owner Edit Mode ON
          </span>
          <a href="/owner/logout" class="text-xs font-semibold text-stone-600 hover:text-stone-900 underline">
            Exit Owner
          </a>
        {% endif %}

        <a href="#cart-section" class="bg-amber-700 hover:bg-amber-800 text-white text-sm font-bold px-4 py-2 rounded-xl transition">
          Cart ({{ cart_count }}) • ₹{{ cart_total }}
        </a>
      </div>
    </div>
  </header>

  <!-- Flash Message -->
  {% if msg %}
    <div class="max-w-6xl mx-auto w-full px-4 mt-4">
      <div class="bg-emerald-50 border border-emerald-200 text-emerald-900 text-sm font-medium px-4 py-3 rounded-xl flex justify-between items-center">
        <span>{{ msg }}</span>
        <a href="/" class="text-xs underline ml-4">Dismiss</a>
      </div>
    </div>
  {% endif %}

  <!-- Hero Section -->
  <section class="max-w-6xl mx-auto w-full px-4 pt-8 pb-6">
    <div class="bg-stone-900 text-white rounded-3xl p-6 sm:p-10 flex flex-col md:flex-row items-center justify-between gap-6">
      <div class="space-y-3 max-w-xl">
        <span class="inline-block text-xs font-bold uppercase tracking-wider bg-amber-500/20 text-amber-300 px-3 py-1 rounded-full">
          Handcrafted Ceramic Collection
        </span>
        <h1 class="text-3xl sm:text-4xl font-black leading-tight">
          Sabana Mug Store
        </h1>
        <p class="text-stone-300 text-sm sm:text-base">
          Quality mugs for your morning chai and coffee. Order directly with secure Razorpay payment.
        </p>
        <div class="pt-2">
          <a href="#products-section" class="inline-block bg-amber-600 hover:bg-amber-500 text-white font-bold text-sm px-6 py-3 rounded-xl transition">
            Browse Mugs
          </a>
        </div>
      </div>
      <img src="https://images.unsplash.com/photo-1514228742587-6b1558fcca3d?auto=format&fit=crop&w=800&q=80"
           alt="Sabana Mugs"
           class="w-full md:w-72 h-48 object-cover rounded-2xl border border-stone-700" />
    </div>
  </section>

  <!-- OWNER ONLY: Add New Product Directly On Website -->
  {% if owner %}
  <section class="max-w-6xl mx-auto w-full px-4 py-4">
    <div class="bg-amber-50 border-2 border-amber-300 rounded-2xl p-5 space-y-4">
      <div class="flex items-center justify-between">
        <h2 class="text-lg font-extrabold text-amber-950">+ Add New Product (Visible Only to You)</h2>
      </div>
      <form method="POST" action="/product/add" class="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-5 gap-3">
        <input type="text" name="name" required placeholder="Mug Name"
               class="bg-white border border-amber-300 rounded-xl px-3.5 py-2 text-sm" />
        <input type="number" name="price" min="1" required placeholder="Price (₹)"
               class="bg-white border border-amber-300 rounded-xl px-3.5 py-2 text-sm" />
        <input type="url" name="image" required placeholder="Image URL (https://...)"
               class="bg-white border border-amber-300 rounded-xl px-3.5 py-2 text-sm" />
        <input type="text" name="description" required placeholder="Short Description"
               class="bg-white border border-amber-300 rounded-xl px-3.5 py-2 text-sm" />
        <button type="submit" class="bg-stone-900 hover:bg-stone-800 text-white font-bold text-sm rounded-xl px-4 py-2">
          Add Product
        </button>
      </form>
    </div>
  </section>
  {% endif %}

  <!-- Products Grid -->
  <section id="products-section" class="max-w-6xl mx-auto w-full px-4 py-6">
    <h2 class="text-2xl font-extrabold text-stone-900 mb-5">Our Mugs</h2>

    <div class="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 gap-6">
      {% for p in products %}
      <div class="bg-white border border-stone-200 rounded-2xl overflow-hidden shadow-sm flex flex-col justify-between">
        <div>
          <img src="{{ p.image }}" alt="{{ p.name }}" class="w-full h-52 object-cover bg-stone-100" />
          <div class="p-4 space-y-2">
            <div class="flex items-start justify-between gap-2">
              <h3 class="font-bold text-lg text-stone-900 leading-snug">{{ p.name }}</h3>
              <span class="font-extrabold text-lg text-amber-800 whitespace-nowrap">₹{{ p.price }}</span>
            </div>
            <p class="text-sm text-stone-600">{{ p.description }}</p>
          </div>
        </div>

        <div class="p-4 pt-0 space-y-3">
          <form method="POST" action="/cart/add/{{ p.id }}" class="flex gap-2">
            <button type="submit" class="w-full bg-stone-900 hover:bg-stone-800 text-white font-bold text-sm py-2.5 rounded-xl transition">
              Add to Cart
            </button>
          </form>

          <!-- OWNER ONLY: Edit & Delete Right Below Each Product -->
          {% if owner %}
          <div class="pt-3 border-t border-stone-200 space-y-2">
            <div class="flex items-center justify-between">
              <button type="button" onclick="toggleEdit('{{ p.id }}')"
                      class="text-xs font-bold bg-amber-600 hover:bg-amber-700 text-white px-3 py-1.5 rounded-lg">
                Edit Product
              </button>
              <form method="POST" action="/product/delete/{{ p.id }}" onsubmit="return confirm('Delete this mug?');">
                <button type="submit" class="text-xs font-bold bg-red-600 hover:bg-red-700 text-white px-3 py-1.5 rounded-lg">
                  Delete
                </button>
              </form>
            </div>

            <form id="edit-form-{{ p.id }}" method="POST" action="/product/edit/{{ p.id }}"
                  class="hidden bg-stone-50 border border-stone-200 rounded-xl p-3 space-y-2 mt-2">
              <input type="text" name="name" value="{{ p.name }}" required
                     class="w-full bg-white border rounded-lg px-2.5 py-1.5 text-xs" placeholder="Name" />
              <input type="number" name="price" value="{{ p.price }}" min="1" required
                     class="w-full bg-white border rounded-lg px-2.5 py-1.5 text-xs" placeholder="Price" />
              <input type="url" name="image" value="{{ p.image }}" required
                     class="w-full bg-white border rounded-lg px-2.5 py-1.5 text-xs" placeholder="Image URL" />
              <textarea name="description" rows="2" required
                        class="w-full bg-white border rounded-lg px-2.5 py-1.5 text-xs" placeholder="Description">{{ p.description }}</textarea>
              <button type="submit" class="w-full bg-emerald-700 hover:bg-emerald-800 text-white font-bold text-xs py-2 rounded-lg">
                Save Changes
              </button>
            </form>
          </div>
          {% endif %}
        </div>
      </div>
      {% endfor %}
    </div>
  </section>

  <!-- Cart & Razorpay Checkout Section -->
  <section id="cart-section" class="max-w-6xl mx-auto w-full px-4 py-8">
    <div class="bg-white border border-stone-200 rounded-3xl p-6 shadow-sm">
      <h2 class="text-2xl font-extrabold text-stone-900 mb-4">Your Cart &amp; Razorpay Payment</h2>

      {% if cart_items %}
        <div class="divide-y divide-stone-100 mb-6">
          {% for item in cart_items %}
          <div class="py-3 flex flex-wrap items-center justify-between gap-3">
            <div>
              <div class="font-bold text-stone-900">{{ item.product.name }}</div>
              <div class="text-xs text-stone-500">₹{{ item.product.price }} each</div>
            </div>
            <div class="flex items-center gap-2">
              <form method="POST" action="/cart/update/{{ item.product.id }}">
                <input type="hidden" name="op" value="dec" />
                <button class="w-7 h-7 rounded-lg border font-bold">-</button>
              </form>
              <span class="text-sm font-bold px-2">{{ item.qty }}</span>
              <form method="POST" action="/cart/update/{{ item.product.id }}">
                <input type="hidden" name="op" value="inc" />
                <button class="w-7 h-7 rounded-lg border font-bold">+</button>
              </form>
              <span class="font-bold text-sm ml-3">₹{{ item.line_total }}</span>
            </div>
          </div>
          {% endfor %}
        </div>

        <div class="bg-stone-50 rounded-2xl p-4 mb-6 space-y-1.5 text-sm">
          <div class="flex justify-between"><span>Subtotal</span><span>₹{{ subtotal }}</span></div>
          <div class="flex justify-between"><span>Shipping</span><span>{% if shipping == 0 %}FREE{% else %}₹{{ shipping }}{% endif %}</span></div>
          <div class="flex justify-between text-base font-extrabold text-stone-900 pt-2 border-t">
            <span>Total Payable</span><span>₹{{ cart_total }}</span>
          </div>
        </div>

        <div class="grid grid-cols-1 md:grid-cols-3 gap-3 mb-4">
          <input id="cust_name" type="text" placeholder="Your Full Name" required
                 class="border border-stone-300 rounded-xl px-3.5 py-2.5 text-sm" />
          <input id="cust_phone" type="tel" placeholder="10-digit Mobile Number" required
                 class="border border-stone-300 rounded-xl px-3.5 py-2.5 text-sm" />
          <input id="cust_address" type="text" placeholder="Delivery Address &amp; Pincode" required
                 class="border border-stone-300 rounded-xl px-3.5 py-2.5 text-sm" />
        </div>

        <button id="rzp-pay-btn" type="button" onclick="startRazorpayPayment()"
                class="w-full sm:w-auto bg-amber-700 hover:bg-amber-800 text-white font-extrabold text-sm px-8 py-3.5 rounded-xl transition">
          Pay ₹{{ cart_total }} with Razorpay
        </button>
      {% else %}
        <p class="text-stone-500 text-sm">Your cart is empty. Add a mug above to proceed to Razorpay payment.</p>
      {% endif %}
    </div>
  </section>

  <!-- Recent Orders Confirmation -->
  {% if orders %}
  <section class="max-w-6xl mx-auto w-full px-4 pb-10">
    <div class="bg-white border border-stone-200 rounded-2xl p-5">
      <h3 class="font-extrabold text-base text-stone-900 mb-3">Recent Paid Orders</h3>
      <div class="space-y-2 text-sm">
        {% for o in orders %}
        <div class="flex flex-wrap justify-between gap-2 bg-stone-50 p-3 rounded-xl">
          <span><strong>{{ o.name }}</strong> ({{ o.phone }}) — {{ o.items }}</span>
          <span class="font-bold text-emerald-700">₹{{ o.amount }} • Paid ({{ o.payment_id }})</span>
        </div>
        {% endfor %}
      </div>
    </div>
  </section>
  {% endif %}

  <footer class="bg-stone-900 text-stone-400 text-xs py-6 px-4 mt-auto text-center">
    Sabana Mug Store • All rights reserved
  </footer>

  <script>
    function toggleEdit(id) {
      const el = document.getElementById("edit-form-" + id);
      if (el) el.classList.toggle("hidden");
    }

    async function startRazorpayPayment() {
      const name = document.getElementById("cust_name").value.trim();
      const phone = document.getElementById("cust_phone").value.trim();
      const address = document.getElementById("cust_address").value.trim();

      if (!name || !phone || !address) {
        alert("Please fill Name, Mobile Number, and Delivery Address first.");
        return;
      }

      const res = await fetch("/create-razorpay-order", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ name, phone, address })
      });
      const data = await res.json();
      if (!res.ok || !data.order_id) {
        alert(data.error || "Could not start Razorpay payment.");
        return;
      }

      const options = {
        key: data.key_id,
        amount: data.amount,
        currency: "INR",
        name: "Sabana Mug Store",
        description: "Ceramic Mug Order",
        order_id: data.order_id,
        prefill: { name, contact: phone },
        theme: { color: "#b45309" },
        handler: async function (response) {
          const verifyRes = await fetch("/verify-razorpay-payment", {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify({
              razorpay_order_id: response.razorpay_order_id,
              razorpay_payment_id: response.razorpay_payment_id,
              razorpay_signature: response.razorpay_signature,
              name,
              phone,
              address
            })
          });
          const verifyData = await verifyRes.json();
          if (verifyRes.ok && verifyData.ok) {
            window.location.href = "/?msg=" + encodeURIComponent("Payment successful! Payment ID: " + response.razorpay_payment_id);
          } else {
            alert("Payment verification failed.");
          }
        }
      };

      const rzp = new Razorpay(options);
      rzp.on("payment.failed", function (resp) {
        alert("Payment failed: " + (resp.error && resp.error.description ? resp.error.description : "Try again"));
      });
      rzp.open();
    }
  </script>
</body>
</html>
"""


@app.route("/")
def home():
    owner_param = request.args.get("owner")
    if owner_param and owner_param == OWNER_SECRET_KEY:
        session["is_owner"] = True
        return redirect(url_for("home"))

    items, subtotal, shipping, total, count = calc_cart_summary()
    return render_template_string(
        HTML_TEMPLATE,
        products=PRODUCTS,
        owner=is_owner(),
        cart_items=items,
        subtotal=subtotal,
        shipping=shipping,
        cart_total=total,
        cart_count=count,
        orders=list(reversed(ORDERS[-10:])),
        msg=request.args.get("msg", "")
    )


@app.route("/owner/logout")
def owner_logout():
    session.pop("is_owner", None)
    return redirect(url_for("home"))


@app.route("/product/add", methods=["POST"])
def add_product():
    if not is_owner():
        return "Unauthorized", 403
    name = request.form.get("name", "").strip()
    price = int(request.form.get("price", 0) or 0)
    image = request.form.get("image", "").strip()
    description = request.form.get("description", "").strip()
    if name and price > 0 and image:
        PRODUCTS.append({
            "id": "mug-" + uuid.uuid4().hex[:8],
            "name": name,
            "price": price,
            "image": image,
            "description": description or "Handcrafted ceramic mug."
        })
    return redirect(url_for("home", msg="Product added!"))


@app.route("/product/edit/<pid>", methods=["POST"])
def edit_product(pid):
    if not is_owner():
        return "Unauthorized", 403
    p = get_product(pid)
    if p:
        p["name"] = request.form.get("name", p["name"]).strip() or p["name"]
        p["price"] = int(request.form.get("price", p["price"]) or p["price"])
        p["image"] = request.form.get("image", p["image"]).strip() or p["image"]
        p["description"] = request.form.get("description", p["description"]).strip() or p["description"]
    return redirect(url_for("home", msg="Product updated!"))


@app.route("/product/delete/<pid>", methods=["POST"])
def delete_product(pid):
    if not is_owner():
        return "Unauthorized", 403
    global PRODUCTS
    PRODUCTS = [p for p in PRODUCTS if p["id"] != pid]
    cart = get_cart()
    if pid in cart:
        del cart[pid]
        save_cart(cart)
    return redirect(url_for("home", msg="Product deleted!"))


@app.route("/cart/add/<pid>", methods=["POST"])
def cart_add(pid):
    if not get_product(pid):
        return redirect(url_for("home"))
    cart = get_cart()
    cart[pid] = int(cart.get(pid, 0)) + 1
    save_cart(cart)
    return redirect(url_for("home", msg="Added to cart!"))


@app.route("/cart/update/<pid>", methods=["POST"])
def cart_update(pid):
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
    return redirect(url_for("home"))


@app.route("/create-razorpay-order", methods=["POST"])
def create_razorpay_order():
    _, _, _, total, _ = calc_cart_summary()
    if total <= 0:
        return jsonify({"error": "Cart is empty"}), 400

    try:
        client = razorpay.Client(auth=(RAZORPAY_KEY_ID, RAZORPAY_KEY_SECRET))
        rzp_order = client.order.create({
            "amount": int(total * 100),
            "currency": "INR",
            "payment_capture": 1
        })
        return jsonify({
            "key_id": RAZORPAY_KEY_ID,
            "order_id": rzp_order["id"],
            "amount": int(total * 100)
        })
    except Exception as e:
        return jsonify({"error": str(e)}), 500


@app.route("/verify-razorpay-payment", methods=["POST"])
def verify_razorpay_payment():
    data = request.get_json(force=True)
    rzp_order_id = data.get("razorpay_order_id", "")
    rzp_payment_id = data.get("razorpay_payment_id", "")
    rzp_signature = data.get("razorpay_signature", "")

    try:
        client = razorpay.Client(auth=(RAZORPAY_KEY_ID, RAZORPAY_KEY_SECRET))
        client.utility.verify_payment_signature({
            "razorpay_order_id": rzp_order_id,
            "razorpay_payment_id": rzp_payment_id,
            "razorpay_signature": rzp_signature
        })
    except Exception:
        return jsonify({"ok": False, "error": "Signature verification failed"}), 400

    items, _, _, total, _ = calc_cart_summary()
    summary = ", ".join([f"{i['product']['name']} x{i['qty']}" for i in items])

    ORDERS.append({
        "name": data.get("name", ""),
        "phone": data.get("phone", ""),
        "address": data.get("address", ""),
        "items": summary,
        "amount": total,
        "payment_id": rzp_payment_id
    })

    session["cart"] = {}
    session.modified = True
    return jsonify({"ok": True})


if __name__ == "__main__":
    port = int(os.environ.get("PORT", 5000))
    app.run(host="0.0.0.0", port=port)
