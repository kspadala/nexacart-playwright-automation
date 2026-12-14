"""NexaCart - e-commerce & order management application.

Server-rendered pages + JSON REST API backed by SQLite.
Run locally:  python -m app.app   (http://127.0.0.1:5000)
"""
import os
import re
import secrets
import sqlite3
from datetime import datetime, timezone

from flask import Flask, g, jsonify, render_template, request
from itsdangerous import BadSignature, SignatureExpired, URLSafeTimedSerializer
from werkzeug.security import check_password_hash, generate_password_hash

# --------------------------------------------------------------------------- #
# Business configuration
# --------------------------------------------------------------------------- #
COUPONS = {
    "SAVE10": {"percent": 10, "minimum_cents": 0, "expires_at": None},
    "EXPIRED10": {"percent": 10, "minimum_cents": 0, "expires_at": "2020-01-01"},
    "MINSPEND": {"percent": 10, "minimum_cents": 2500, "expires_at": None},
}
FREE_SHIPPING_THRESHOLD = 5000           # cents (after discount)
SHIPPING_FEE = 499                       # cents
PAYMENT_METHODS = ("card", "paypal", "cod")
MAX_QTY = 99
TOKEN_MAX_AGE = 8 * 3600
SCHEMA_VERSION = 2
PASSWORD_HASH_METHOD = "scrypt"

STATUS_FLOW = {
    "placed": ["processing", "cancelled"],
    "processing": ["shipped", "cancelled"],
    "shipped": ["delivered"],
    "delivered": [],
    "cancelled": [],
}
CANCELLABLE = ("placed", "processing")

EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
ORDER_ID_RE = re.compile(r"^NXC-(\d{6,})$")

SEED_USERS = [
    ("Demo Customer", "demo@nexacart.com", "Test@123", "customer"),
    ("Alex Morgan", "alex.morgan@nexacart.com", "Shop@2026", "customer"),
    ("Store Admin", "admin@nexacart.com", "Admin@123", "admin"),
]

# sku, name, category, description, price_cents, stock
SEED_PRODUCTS = [
    ("EL-001", "Aero Wireless Headphones", "Electronics", "Over-ear Bluetooth headphones with 40h battery.", 8999, 25),
    ("EL-002", "Pulse Smartwatch", "Electronics", "Fitness tracking, GPS and 7-day battery life.", 14900, 15),
    ("EL-003", "Nova 20K Power Bank", "Electronics", "20,000 mAh USB-C fast-charging power bank.", 2999, 60),
    ("OD-001", "Summit Daypack", "Outdoors", "25L water-resistant daypack with laptop sleeve.", 5450, 40),
    ("OD-002", "Trail Water Bottle", "Outdoors", "Insulated stainless-steel bottle, 750ml.", 1200, 100),
    ("OD-003", "Ridge Camping Lantern", "Outdoors", "Rechargeable LED lantern with dimmer.", 2499, 35),
    ("AP-001", "Linen Overshirt", "Apparel", "Relaxed-fit overshirt in washed European linen.", 4500, 30),
    ("AP-002", "Everyday Tee", "Apparel", "Heavyweight organic cotton t-shirt.", 1500, 120),
    ("AP-003", "Merino Beanie", "Apparel", "Soft ribbed beanie in merino wool.", 1850, 50),
    ("HM-001", "Ceramic Pour-over Set", "Home", "Handmade dripper, carafe and two cups.", 3900, 20),
    ("HM-002", "Oak Desk Organiser", "Home", "Solid oak organiser for desk essentials.", 3200, 22),
    ("ST-001", "Limited Edition Notebook", "Stationery", "A5 dotted notebook. Limited print run.", 999, 3),
    ("HM-003", "Retired Enamel Mug", "Home", "Classic enamel mug. Discontinued.", 750, 0),
    ("BK-001", "The London Cookbook", "Books", "Seasonal recipes inspired by London's markets.", 2495, 18),
    ("BK-002", "A Field Guide to British Birds", "Books", "Illustrated guide to common birds across Britain.", 1899, 24),
    ("BK-003", "The Practical Home Baker", "Books", "Everyday baking recipes with clear step-by-step guidance.", 2250, 12),
    ("EL-004", "Compact Bluetooth Speaker", "Electronics", "Portable speaker with a 12-hour battery.", 3999, 28),
    ("EL-005", "USB-C Charging Hub", "Electronics", "Six-port desktop charging hub with USB-C power delivery.", 3299, 16),
    ("EL-006", "Wireless Mouse", "Electronics", "Quiet ergonomic mouse with adjustable sensitivity.", 2199, 45),
    ("EL-007", "Mechanical Keyboard", "Electronics", "Compact mechanical keyboard with tactile switches.", 7499, 9),
    ("OD-004", "Insulated Travel Flask", "Outdoors", "Leak-resistant stainless steel flask, 500ml.", 1799, 32),
    ("OD-005", "Folding Picnic Blanket", "Outdoors", "Water-resistant blanket with a carry handle.", 2699, 14),
    ("OD-006", "All-weather Torch", "Outdoors", "Rechargeable torch with three brightness settings.", 1599, 0),
    ("OD-007", "Hiking Socks", "Outdoors", "Merino blend socks for long-distance walks.", 1299, 4),
    ("AP-004", "Organic Cotton Hoodie", "Apparel", "Midweight relaxed hoodie in organic cotton.", 4200, 21),
    ("AP-005", "Classic Chino Trousers", "Apparel", "Straight-fit cotton chinos for everyday wear.", 3850, 17),
    ("AP-006", "Canvas Tote Bag", "Apparel", "Reusable heavyweight canvas shopping tote.", 950, 70),
    ("AP-007", "Wool Blend Scarf", "Apparel", "Soft woven scarf in a neutral checked pattern.", 2800, 6),
    ("HM-004", "Linen Cushion Cover", "Home", "Textured linen cushion cover, 45cm square.", 1699, 26),
    ("HM-005", "Stoneware Serving Bowl", "Home", "Hand-finished stoneware bowl for everyday dining.", 2850, 11),
    ("HM-006", "Cotton Tea Towels", "Home", "Set of two absorbent cotton kitchen towels.", 1100, 38),
    ("HM-007", "Glass Water Carafe", "Home", "Simple 1-litre glass carafe with oak stopper.", 2350, 7),
    ("ST-002", "Hardcover Project Journal", "Stationery", "Lay-flat journal with numbered pages and index.", 1450, 31),
    ("ST-003", "Recycled Paper Notepad", "Stationery", "Three-pack of recycled A5 ruled notepads.", 675, 55),
    ("ST-004", "Brass Ballpoint Pen", "Stationery", "Refillable brass pen with a fine black ink refill.", 1995, 13),
    ("ST-005", "Desk Planning Pad", "Stationery", "Undated weekly desk pad with tear-off sheets.", 825, 2),
    ("BK-004", "Walking Trails of the South East", "Books", "Twenty circular routes with maps and local notes.", 1595, 19),
    ("BK-005", "A Beginner's Guide to Gardening", "Books", "Practical advice for growing plants in small spaces.", 1795, 0),
    ("EL-008", "Noise-reducing Earbuds", "Electronics", "Compact wireless earbuds with a charging case.", 5499, 3),
    ("HM-008", "Woven Storage Basket", "Home", "Handwoven cotton basket for shelves and small items.", 1399, 29),
]

SCHEMA = """
CREATE TABLE IF NOT EXISTS users(
  id INTEGER PRIMARY KEY AUTOINCREMENT, name TEXT NOT NULL,
  email TEXT NOT NULL UNIQUE COLLATE NOCASE, password_hash TEXT NOT NULL,
  role TEXT NOT NULL DEFAULT 'customer');
CREATE TABLE IF NOT EXISTS products(
  id INTEGER PRIMARY KEY AUTOINCREMENT, sku TEXT UNIQUE, name TEXT NOT NULL,
  category TEXT NOT NULL, description TEXT, price_cents INTEGER NOT NULL, stock INTEGER NOT NULL);
CREATE TABLE IF NOT EXISTS cart_items(
  user_id INTEGER NOT NULL, product_id INTEGER NOT NULL, quantity INTEGER NOT NULL,
  PRIMARY KEY(user_id, product_id));
CREATE TABLE IF NOT EXISTS orders(
  id INTEGER PRIMARY KEY AUTOINCREMENT, user_id INTEGER NOT NULL, status TEXT NOT NULL,
  subtotal_cents INTEGER NOT NULL, discount_cents INTEGER NOT NULL, shipping_cents INTEGER NOT NULL,
  total_cents INTEGER NOT NULL, coupon_code TEXT, payment_method TEXT NOT NULL,
  ship_name TEXT, ship_address TEXT, ship_city TEXT, ship_postcode TEXT, ship_country TEXT,
  created_at TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS order_items(
  id INTEGER PRIMARY KEY AUTOINCREMENT, order_id INTEGER NOT NULL, product_id INTEGER NOT NULL,
  name TEXT NOT NULL, quantity INTEGER NOT NULL, unit_price_cents INTEGER NOT NULL);
"""


class ApiError(Exception):
    def __init__(self, message, status=400, errors=None):
        super().__init__(message)
        self.message, self.status, self.errors = message, status, errors


# --------------------------------------------------------------------------- #
# Database helpers
# --------------------------------------------------------------------------- #
def connect(path):
    conn = sqlite3.connect(path, timeout=15, isolation_level=None)
    conn.row_factory = sqlite3.Row
    return conn


def seed(conn, include_demo_users=False):
    if include_demo_users:
        for name, email, pw, role in SEED_USERS:
            if not conn.execute("SELECT 1 FROM users WHERE email=?", (email,)).fetchone():
                conn.execute(
                    "INSERT INTO users(name,email,password_hash,role) VALUES(?,?,?,?)",
                    (name, email, hash_password(pw), role))
    conn.executemany(
        "INSERT OR IGNORE INTO products(sku,name,category,description,price_cents,stock) VALUES(?,?,?,?,?,?)",
        SEED_PRODUCTS)


def init_db(path, reset=False, include_demo_users=False):
    conn = connect(path)
    try:
        if reset:
            for table in ("order_items", "orders", "cart_items", "products", "users"):
                conn.execute(f"DROP TABLE IF EXISTS {table}")
            conn.execute("PRAGMA user_version=0")
        conn.executescript(SCHEMA)
        version = conn.execute("PRAGMA user_version").fetchone()[0]
        if version > SCHEMA_VERSION:
            raise RuntimeError(f"Database schema version {version} is newer than supported version {SCHEMA_VERSION}")

        # Version 1 is the original table schema; version 2 backfills the expanded seed catalog.
        if version < 1:
            conn.execute("PRAGMA user_version=1")
            version = 1
        if version < 2:
            conn.execute("BEGIN IMMEDIATE")
            try:
                seed(conn, include_demo_users=include_demo_users)
                conn.execute("PRAGMA user_version=2")
                conn.execute("COMMIT")
            except Exception:
                conn.execute("ROLLBACK")
                raise
        elif include_demo_users and not conn.execute("SELECT 1 FROM users LIMIT 1").fetchone():
            conn.execute("BEGIN IMMEDIATE")
            try:
                seed(conn, include_demo_users=True)
                conn.execute("COMMIT")
            except Exception:
                conn.execute("ROLLBACK")
                raise
    finally:
        conn.close()


def hash_password(password):
    return generate_password_hash(password, method=PASSWORD_HASH_METHOD)


def password_hash_needs_upgrade(password_hash):
    return not password_hash.startswith(f"{PASSWORD_HASH_METHOD}:")


def money(cents):
    return round(cents / 100, 2)


# --------------------------------------------------------------------------- #
# Application factory
# --------------------------------------------------------------------------- #
def create_app(db_path=None, testing=False):
    app = Flask(__name__)
    environment = os.environ.get("NEXACART_ENV", "").lower()
    local_mode = testing or environment in {"local", "development", "test"}
    secret_key = os.environ.get("NEXACART_SECRET")
    if not secret_key and not local_mode:
        raise RuntimeError("NEXACART_SECRET must be set outside local development and testing")
    app.config["DB_PATH"] = (db_path or os.environ.get("NEXACART_DB")
                             or os.path.join(os.path.dirname(__file__), "nexacart.db"))
    app.config["SECRET_KEY"] = secret_key or secrets.token_urlsafe(32)
    app.config["TESTING_MODE"] = testing
    app.config["PAYMENT_SIMULATION_ENABLED"] = local_mode and environment != "production"
    init_db(app.config["DB_PATH"], reset=testing, include_demo_users=local_mode)
    serializer = URLSafeTimedSerializer(app.config["SECRET_KEY"])

    def get_db():
        if "db" not in g:
            g.db = connect(app.config["DB_PATH"])
        return g.db

    @app.teardown_appcontext
    def close_db(_exc):
        db = g.pop("db", None)
        if db is not None:
            db.close()

    @app.errorhandler(ApiError)
    def handle_api_error(e):
        body = {"message": e.message}
        if e.errors:
            body["errors"] = e.errors
        return jsonify(body), e.status

    @app.errorhandler(404)
    def not_found(_e):
        if request.path.startswith("/api/"):
            return jsonify({"message": "Resource not found"}), 404
        return render_template("page.html", page="notfound", title="Not found"), 404

    @app.errorhandler(405)
    def not_allowed(_e):
        return jsonify({"message": "Method not allowed"}), 405

    @app.after_request
    def no_cache(resp):
        if request.path.startswith("/api/"):
            resp.headers["Cache-Control"] = "no-store"
        return resp

    # ----- auth helpers -------------------------------------------------- #
    def current_user():
        raw = request.headers.get("Authorization", "").strip()
        if raw.lower().startswith("bearer "):
            raw = raw[7:].strip()
        if not raw:
            raise ApiError("Authentication required", 401)
        try:
            uid = serializer.loads(raw, max_age=TOKEN_MAX_AGE)["uid"]
        except (BadSignature, SignatureExpired):
            raise ApiError("Invalid or expired token", 401)
        user = get_db().execute("SELECT * FROM users WHERE id=?", (uid,)).fetchone()
        if not user:
            raise ApiError("Invalid or expired token", 401)
        return user

    def user_json(u):
        return {"id": u["id"], "name": u["name"], "email": u["email"], "role": u["role"]}

    def body():
        data = request.get_json(silent=True)
        return data if isinstance(data, dict) else {}

    def as_int(value, label, lo=1, hi=MAX_QTY):
        if isinstance(value, bool) or not isinstance(value, int) or not lo <= value <= hi:
            raise ApiError(f"{label} must be a whole number between {lo} and {hi}", 400)
        return value

    # ----- pricing / items ----------------------------------------------- #
    def normalise_coupon(code):
        if code in (None, ""):
            return None
        code = str(code).strip().upper()
        if code not in COUPONS:
            raise ApiError("Invalid coupon code", 400)
        expiry = COUPONS[code]["expires_at"]
        if expiry and expiry < datetime.now(timezone.utc).date().isoformat():
            raise ApiError("Coupon has expired", 400)
        return code

    def pricing(lines, coupon):
        subtotal = sum(l["unit_price_cents"] * l["quantity"] for l in lines)
        if coupon and subtotal < COUPONS[coupon]["minimum_cents"]:
            minimum = money(COUPONS[coupon]["minimum_cents"])
            raise ApiError(f"Minimum spend of £{minimum:.2f} required", 400)
        discount = round(subtotal * COUPONS[coupon]["percent"] / 100) if coupon else 0
        shipping = 0 if (subtotal - discount) >= FREE_SHIPPING_THRESHOLD or subtotal == 0 else SHIPPING_FEE
        return {"subtotal": money(subtotal), "discount": money(discount), "shipping": money(shipping),
                "total": money(subtotal - discount + shipping), "couponCode": coupon,
                "_cents": (subtotal, discount, shipping, subtotal - discount + shipping)}

    def public_pricing(p):
        return {k: v for k, v in p.items() if not k.startswith("_")}

    def resolve_items(db, raw):
        wanted = {}
        for item in raw:
            if not isinstance(item, dict):
                raise ApiError("Invalid item", 400)
            pid = as_int(item.get("productId"), "productId", 1, 10 ** 9)
            qty = as_int(item.get("quantity"), "Quantity")
            wanted[pid] = wanted.get(pid, 0) + qty
        lines = []
        for pid, qty in wanted.items():
            p = db.execute("SELECT * FROM products WHERE id=?", (pid,)).fetchone()
            if not p:
                raise ApiError(f"Product {pid} not found", 404)
            if qty > p["stock"]:
                raise ApiError(f"Insufficient stock for {p['name']}. Only {p['stock']} left", 409)
            lines.append({"product_id": pid, "name": p["name"], "quantity": qty,
                          "unit_price_cents": p["price_cents"]})
        return lines

    # ----- serializers --------------------------------------------------- #
    def product_json(p):
        return {"id": p["id"], "sku": p["sku"], "name": p["name"], "category": p["category"],
                "description": p["description"], "price": money(p["price_cents"]), "stock": p["stock"]}

    def cart_json(db, uid, coupon=None):
        rows = db.execute(
            "SELECT p.*, c.quantity FROM cart_items c JOIN products p ON p.id=c.product_id "
            "WHERE c.user_id=? ORDER BY p.id", (uid,)).fetchall()
        items = [{"productId": r["id"], "name": r["name"], "sku": r["sku"], "unitPrice": money(r["price_cents"]),
                  "quantity": r["quantity"], "lineTotal": money(r["price_cents"] * r["quantity"]),
                  "stock": r["stock"]} for r in rows]
        lines = [{"unit_price_cents": r["price_cents"], "quantity": r["quantity"]} for r in rows]
        return {"items": items, "itemCount": sum(i["quantity"] for i in items),
                "pricing": public_pricing(pricing(lines, coupon))}

    def order_json(db, o):
        items = db.execute("SELECT * FROM order_items WHERE order_id=? ORDER BY id", (o["id"],)).fetchall()
        return {
            "orderId": f"NXC-{o['id']:06d}", "status": o["status"], "createdAt": o["created_at"],
            "items": [{"productId": i["product_id"], "name": i["name"], "quantity": i["quantity"],
                       "unitPrice": money(i["unit_price_cents"]),
                       "lineTotal": money(i["unit_price_cents"] * i["quantity"])} for i in items],
            "subtotal": money(o["subtotal_cents"]), "discount": money(o["discount_cents"]),
            "shipping": money(o["shipping_cents"]), "total": money(o["total_cents"]),
            "couponCode": o["coupon_code"], "paymentMethod": o["payment_method"],
            "shippingAddress": {"fullName": o["ship_name"], "address": o["ship_address"], "city": o["ship_city"],
                                "postcode": o["ship_postcode"], "country": o["ship_country"]},
        }

    def load_order(db, order_id):
        m = ORDER_ID_RE.match(order_id)
        row = db.execute("SELECT * FROM orders WHERE id=?", (int(m.group(1)),)).fetchone() if m else None
        if not row:
            raise ApiError("Order not found", 404)
        return row

    def restore_stock(db, order_row_id):
        for i in db.execute("SELECT product_id, quantity FROM order_items WHERE order_id=?", (order_row_id,)):
            db.execute("UPDATE products SET stock = stock + ? WHERE id=?", (i["quantity"], i["product_id"]))

    # ======================================================================= #
    # Pages
    # ======================================================================= #
    def page(name, title, **ctx):
        return render_template("page.html", page=name, title=title,
                               payment_simulation_enabled=app.config["PAYMENT_SIMULATION_ENABLED"], **ctx)

    @app.get("/")
    def shop_page():
        return page("shop", "Shop")

    @app.get("/login")
    def login_page():
        return page("login", "Log in")

    @app.get("/register")
    def register_page():
        return page("register", "Create account")

    @app.get("/product/<int:pid>")
    def product_page(pid):
        return page("product", "Product", product_id=pid)

    @app.get("/cart")
    def cart_page():
        return page("cart", "Your cart")

    @app.get("/checkout")
    def checkout_page():
        return page("checkout", "Checkout")

    @app.get("/orders")
    def orders_page():
        return page("orders", "My orders")

    @app.get("/orders/<order_id>")
    def order_page(order_id):
        return page("order", "Order details", order_id=order_id)

    @app.get("/admin")
    def admin_page():
        return page("admin", "Admin - orders")

    # ======================================================================= #
    # API: health + auth
    # ======================================================================= #
    @app.get("/api/health")
    def health():
        return jsonify({"status": "ok"})

    @app.post("/api/auth/register")
    def register():
        d = body()
        name, email, pw = (d.get("name") or "").strip(), (d.get("email") or "").strip(), d.get("password") or ""
        errors = {}
        if len(name) < 2:
            errors["name"] = "Full name is required"
        if not EMAIL_RE.match(email):
            errors["email"] = "A valid email is required"
        if len(pw) < 8:
            errors["password"] = "Password must be at least 8 characters"
        if errors:
            raise ApiError("Validation failed", 400, errors)
        db = get_db()
        if db.execute("SELECT 1 FROM users WHERE email=?", (email,)).fetchone():
            raise ApiError("An account with this email already exists", 409)
        cur = db.execute("INSERT INTO users(name,email,password_hash,role) VALUES(?,?,?,'customer')",
                         (name, email, hash_password(pw)))
        user = db.execute("SELECT * FROM users WHERE id=?", (cur.lastrowid,)).fetchone()
        return jsonify({"message": "Account created", "token": serializer.dumps({"uid": user["id"]}),
                        "user": user_json(user)}), 201

    @app.post("/api/auth/login")
    def login():
        d = body()
        email, pw = (d.get("email") or "").strip(), d.get("password") or ""
        if not email or not pw:
            raise ApiError("Email and password are required", 400)
        db = get_db()
        user = db.execute("SELECT * FROM users WHERE email=?", (email,)).fetchone()
        if not user or not check_password_hash(user["password_hash"], pw):
            raise ApiError("Invalid email or password", 401)
        if password_hash_needs_upgrade(user["password_hash"]):
            db.execute("UPDATE users SET password_hash=? WHERE id=?", (hash_password(pw), user["id"]))
        return jsonify({"message": "Login successful", "token": serializer.dumps({"uid": user["id"]}),
                        "user": user_json(user)})

    @app.get("/api/auth/me")
    def me():
        return jsonify({"user": user_json(current_user())})

    # ======================================================================= #
    # API: products
    # ======================================================================= #
    @app.get("/api/products")
    def list_products():
        db = get_db()
        sql, args = "SELECT * FROM products WHERE 1=1", []
        search, category = (request.args.get("search") or "").strip(), (request.args.get("category") or "").strip()
        if search:
            sql += " AND (name LIKE ? OR description LIKE ?)"
            args += [f"%{search}%"] * 2
        if category:
            sql += " AND category = ?"
            args.append(category)
        rows = db.execute(sql + " ORDER BY id", args).fetchall()
        cats = [r[0] for r in db.execute("SELECT DISTINCT category FROM products ORDER BY category")]
        return jsonify({"products": [product_json(r) for r in rows], "categories": cats})

    @app.get("/api/products/<int:pid>")
    def get_product(pid):
        p = get_db().execute("SELECT * FROM products WHERE id=?", (pid,)).fetchone()
        if not p:
            raise ApiError("Product not found", 404)
        return jsonify({"product": product_json(p)})

    # ======================================================================= #
    # API: cart
    # ======================================================================= #
    @app.get("/api/cart")
    def get_cart():
        u, db = current_user(), get_db()
        return jsonify(cart_json(db, u["id"], normalise_coupon(request.args.get("coupon"))))

    @app.post("/api/cart")
    def add_to_cart():
        u, db, d = current_user(), get_db(), body()
        pid = as_int(d.get("productId"), "productId", 1, 10 ** 9)
        qty = as_int(d.get("quantity", 1), "Quantity")
        p = db.execute("SELECT * FROM products WHERE id=?", (pid,)).fetchone()
        if not p:
            raise ApiError("Product not found", 404)
        row = db.execute("SELECT quantity FROM cart_items WHERE user_id=? AND product_id=?", (u["id"], pid)).fetchone()
        new_qty = (row["quantity"] if row else 0) + qty
        if p["stock"] == 0:
            raise ApiError(f"{p['name']} is out of stock", 409)
        if new_qty > p["stock"]:
            raise ApiError(f"Insufficient stock for {p['name']}. Only {p['stock']} left", 409)
        db.execute("INSERT INTO cart_items(user_id,product_id,quantity) VALUES(?,?,?) "
                   "ON CONFLICT(user_id,product_id) DO UPDATE SET quantity=excluded.quantity",
                   (u["id"], pid, new_qty))
        return jsonify({"message": "Added to cart", **cart_json(db, u["id"])}), 201

    @app.put("/api/cart/<int:pid>")
    def update_cart(pid):
        u, db = current_user(), get_db()
        qty = as_int(body().get("quantity"), "Quantity")
        if not db.execute("SELECT 1 FROM cart_items WHERE user_id=? AND product_id=?", (u["id"], pid)).fetchone():
            raise ApiError("Item not in cart", 404)
        p = db.execute("SELECT * FROM products WHERE id=?", (pid,)).fetchone()
        if qty > p["stock"]:
            raise ApiError(f"Insufficient stock for {p['name']}. Only {p['stock']} left", 409)
        db.execute("UPDATE cart_items SET quantity=? WHERE user_id=? AND product_id=?", (qty, u["id"], pid))
        return jsonify({"message": "Cart updated", **cart_json(db, u["id"])})

    @app.delete("/api/cart/<int:pid>")
    def remove_from_cart(pid):
        u, db = current_user(), get_db()
        cur = db.execute("DELETE FROM cart_items WHERE user_id=? AND product_id=?", (u["id"], pid))
        if cur.rowcount == 0:
            raise ApiError("Item not in cart", 404)
        return jsonify({"message": "Removed from cart", **cart_json(db, u["id"])})

    @app.delete("/api/cart")
    def clear_cart():
        u, db = current_user(), get_db()
        db.execute("DELETE FROM cart_items WHERE user_id=?", (u["id"],))
        return jsonify({"message": "Cart cleared", **cart_json(db, u["id"])})

    # ======================================================================= #
    # API: orders
    # ======================================================================= #
    def validate_checkout(d):
        errors, ship = {}, d.get("shipping") if isinstance(d.get("shipping"), dict) else {}
        labels = {"fullName": "Full name", "address": "Address", "city": "City",
                  "postcode": "Postcode", "country": "Country"}
        for key, label in labels.items():
            if not str(ship.get(key) or "").strip():
                errors[key] = f"{label} is required"
        pc = str(ship.get("postcode") or "").strip()
        if pc and not 3 <= len(pc) <= 10:
            errors["postcode"] = "Postcode must be 3-10 characters"
        if d.get("paymentMethod") not in PAYMENT_METHODS:
            errors["paymentMethod"] = "Payment method must be one of: " + ", ".join(PAYMENT_METHODS)
        if errors:
            raise ApiError("Validation failed", 400, errors)
        return {k: str(ship[k]).strip() for k in labels}

    @app.post("/api/orders")
    def create_order():
        u, db, d = current_user(), get_db(), body()
        ship = validate_checkout(d)
        payment_outcome = d.get("paymentOutcome", "success")
        if "paymentOutcome" in d and not app.config["PAYMENT_SIMULATION_ENABLED"]:
            raise ApiError("Payment simulation is available only in local development and testing", 400)
        if not isinstance(payment_outcome, str) or payment_outcome not in {"success", "failed", "declined"}:
            raise ApiError("Invalid simulated payment outcome", 400)
        if payment_outcome == "failed":
            raise ApiError("Simulated payment failed", 402)
        if payment_outcome == "declined":
            raise ApiError("Simulated payment was declined", 402)
        coupon = normalise_coupon(d.get("couponCode"))
        db.execute("BEGIN IMMEDIATE")
        try:
            raw, from_cart = d.get("items"), d.get("items") is None
            if from_cart:
                raw = [{"productId": r["product_id"], "quantity": r["quantity"]} for r in
                       db.execute("SELECT product_id, quantity FROM cart_items WHERE user_id=?", (u["id"],))]
            if not isinstance(raw, list) or not raw:
                raise ApiError("No items to order", 400)
            lines = resolve_items(db, raw)
            sub, disc, shipc, total = pricing(lines, coupon)["_cents"]
            cur = db.execute(
                "INSERT INTO orders(user_id,status,subtotal_cents,discount_cents,shipping_cents,total_cents,"
                "coupon_code,payment_method,ship_name,ship_address,ship_city,ship_postcode,ship_country,created_at)"
                " VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
                (u["id"], "placed", sub, disc, shipc, total, coupon, d["paymentMethod"], ship["fullName"],
                 ship["address"], ship["city"], ship["postcode"], ship["country"],
                 datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")))
            for l in lines:
                db.execute("INSERT INTO order_items(order_id,product_id,name,quantity,unit_price_cents) "
                           "VALUES(?,?,?,?,?)", (cur.lastrowid, l["product_id"], l["name"], l["quantity"],
                                                 l["unit_price_cents"]))
                db.execute("UPDATE products SET stock = stock - ? WHERE id=?", (l["quantity"], l["product_id"]))
            if from_cart:
                db.execute("DELETE FROM cart_items WHERE user_id=?", (u["id"],))
            db.execute("COMMIT")
        except Exception:
            db.execute("ROLLBACK")
            raise
        order = order_json(db, db.execute("SELECT * FROM orders WHERE id=?", (cur.lastrowid,)).fetchone())
        return jsonify({"message": "Order placed successfully", "orderId": order["orderId"], "order": order}), 201

    @app.get("/api/orders")
    def list_orders():
        u, db = current_user(), get_db()
        rows = db.execute("SELECT * FROM orders WHERE user_id=? ORDER BY id DESC", (u["id"],)).fetchall()
        return jsonify({"orders": [order_json(db, r) for r in rows]})

    @app.get("/api/orders/<order_id>")
    def get_order(order_id):
        u, db = current_user(), get_db()
        row = load_order(db, order_id)
        if row["user_id"] != u["id"] and u["role"] != "admin":
            raise ApiError("You are not authorised to view this order", 403)
        return jsonify({"order": order_json(db, row)})

    @app.post("/api/orders/<order_id>/cancel")
    def cancel_order(order_id):
        u, db = current_user(), get_db()
        db.execute("BEGIN IMMEDIATE")
        try:
            row = load_order(db, order_id)
            if row["user_id"] != u["id"]:
                raise ApiError("You are not authorised to cancel this order", 403)
            if row["status"] not in CANCELLABLE:
                raise ApiError(f"Order cannot be cancelled once it is {row['status']}", 409)
            db.execute("UPDATE orders SET status='cancelled' WHERE id=?", (row["id"],))
            restore_stock(db, row["id"])
            db.execute("COMMIT")
        except Exception:
            db.execute("ROLLBACK")
            raise
        return jsonify({"message": "Order cancelled",
                        "order": order_json(db, db.execute("SELECT * FROM orders WHERE id=?", (row["id"],)).fetchone())})

    # ======================================================================= #
    # API: admin
    # ======================================================================= #
    def admin_user():
        u = current_user()
        if u["role"] != "admin":
            raise ApiError("Admin access required", 403)
        return u

    @app.get("/api/admin/orders")
    def admin_orders():
        admin_user()
        db = get_db()
        out = []
        for r in db.execute("SELECT o.*, u.email AS email FROM orders o JOIN users u ON u.id=o.user_id "
                            "ORDER BY o.id DESC"):
            j = order_json(db, r)
            j["customerEmail"] = r["email"]
            out.append(j)
        return jsonify({"orders": out})

    @app.put("/api/admin/orders/<order_id>/status")
    def admin_update_status(order_id):
        admin_user()
        db, new = get_db(), body().get("status")
        if new not in STATUS_FLOW:
            raise ApiError("Invalid status", 400)
        db.execute("BEGIN IMMEDIATE")
        try:
            row = load_order(db, order_id)
            if new not in STATUS_FLOW[row["status"]]:
                raise ApiError(f"Cannot change order from {row['status']} to {new}", 409)
            db.execute("UPDATE orders SET status=? WHERE id=?", (new, row["id"]))
            if new == "cancelled":
                restore_stock(db, row["id"])
            db.execute("COMMIT")
        except Exception:
            db.execute("ROLLBACK")
            raise
        return jsonify({"message": "Order status updated",
                        "order": order_json(db, db.execute("SELECT * FROM orders WHERE id=?", (row["id"],)).fetchone())})

    # ======================================================================= #
    # Test-only helpers
    # ======================================================================= #
    if testing and environment != "production":
        @app.post("/api/test/reset")
        def reset():
            init_db(app.config["DB_PATH"], reset=True)
            return jsonify({"message": "Database reset"})

    return app


if __name__ == "__main__":
    os.environ.setdefault("NEXACART_ENV", "development")
    create_app().run(host="127.0.0.1", port=int(os.environ.get("PORT", 5000)), debug=False)
