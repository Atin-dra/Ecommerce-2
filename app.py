import os
import secrets
import sqlite3
import time
from functools import wraps
from flask import Flask, render_template, request, redirect, url_for, session, flash
from werkzeug.security import generate_password_hash, check_password_hash
from werkzeug.utils import secure_filename

app = Flask(__name__, static_folder="assets", static_url_path="/assets")
app.secret_key = os.environ.get("SECRET_KEY", "evara-prod-secret-change-in-env")
app.config["MAX_CONTENT_LENGTH"] = 5 * 1024 * 1024  # Max 5 MB image upload

UPLOAD_FOLDER = os.path.join(app.static_folder, "img", "uploads")
os.makedirs(UPLOAD_FOLDER, exist_ok=True)
ALLOWED_EXTENSIONS = {"png", "jpg", "jpeg", "webp"}

DB_NAME = "ecommerce.db"


def allowed_file(filename):
    return "." in filename and filename.rsplit(".", 1)[1].lower() in ALLOWED_EXTENSIONS


def get_db():
    conn = sqlite3.connect(DB_NAME)
    conn.row_factory = sqlite3.Row
    return conn


def init_db():
    conn = get_db()
    c = conn.cursor()
    c.executescript("""
        CREATE TABLE IF NOT EXISTS users (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            username TEXT NOT NULL,
            email TEXT UNIQUE NOT NULL,
            password TEXT NOT NULL,
            role TEXT DEFAULT 'buyer',
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        );

        CREATE TABLE IF NOT EXISTS products (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT NOT NULL,
            category TEXT NOT NULL,
            tag TEXT NOT NULL,          -- featured | popular | new
            badge TEXT DEFAULT '',
            price REAL NOT NULL,
            old_price REAL,
            stock INTEGER DEFAULT 10,
            image TEXT NOT NULL,
            image_hover TEXT NOT NULL,
            description TEXT DEFAULT '',
            seller_id INTEGER REFERENCES users(id)
        );

        CREATE TABLE IF NOT EXISTS cart (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id INTEGER NOT NULL,
            product_id INTEGER NOT NULL,
            quantity INTEGER DEFAULT 1,
            UNIQUE(user_id, product_id),
            FOREIGN KEY (user_id) REFERENCES users(id),
            FOREIGN KEY (product_id) REFERENCES products(id)
        );

        CREATE TABLE IF NOT EXISTS wishlist (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id INTEGER NOT NULL,
            product_id INTEGER NOT NULL,
            UNIQUE(user_id, product_id),
            FOREIGN KEY (user_id) REFERENCES users(id),
            FOREIGN KEY (product_id) REFERENCES products(id)
        );

        CREATE TABLE IF NOT EXISTS compare (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id INTEGER NOT NULL,
            product_id INTEGER NOT NULL,
            UNIQUE(user_id, product_id),
            FOREIGN KEY (user_id) REFERENCES users(id),
            FOREIGN KEY (product_id) REFERENCES products(id)
        );

        CREATE TABLE IF NOT EXISTS orders (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id INTEGER NOT NULL,
            total_amount REAL NOT NULL,
            address TEXT NOT NULL,
            payment_method TEXT DEFAULT 'Cash on Delivery',
            payment_status TEXT DEFAULT 'Pending',
            status TEXT DEFAULT 'Placed',
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            FOREIGN KEY (user_id) REFERENCES users(id)
        );

        CREATE TABLE IF NOT EXISTS order_items (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            order_id INTEGER NOT NULL,
            product_id INTEGER REFERENCES products(id),
            product_name TEXT NOT NULL,
            price REAL NOT NULL,
            quantity INTEGER NOT NULL,
            seller_id INTEGER REFERENCES users(id),
            item_status TEXT DEFAULT 'Placed',
            FOREIGN KEY (order_id) REFERENCES orders(id)
        );

        CREATE TABLE IF NOT EXISTS subscribers (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            email TEXT UNIQUE NOT NULL,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        );

        CREATE TABLE IF NOT EXISTS coupons (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            code TEXT UNIQUE NOT NULL,
            discount_type TEXT NOT NULL,   -- percent | fixed
            discount_value REAL NOT NULL,
            active INTEGER DEFAULT 1
        );
    """)

    # Seed products once if empty
    count = c.execute("SELECT COUNT(*) FROM products").fetchone()[0]
    if count == 0:
        seed_products = [
            ("Mushroom Pattern Shirt", "T-Shirt", "featured", "Hot", 238.85, 245.80, "assets/img/product-1-1.jpg", "assets/img/product-1-2.jpg", "Breathable cotton casual shirt with playful botanical print."),
            ("Colorful Art Pattern Shirt", "T-Shirt", "featured", "Hot", 238.85, 245.80, "assets/img/product-2-1.jpg", "assets/img/product-2-2.jpg", "Lightweight summer shirt featuring abstract geometric tones."),
            ("Classic Trail Sneakers", "Shoes", "featured", "Hot", 238.85, 245.80, "assets/img/product-3-1.jpg", "assets/img/product-3-2.jpg", "Durable beige lace-up sneakers built for all-day walking."),
            ("Floral Embroidered Trousers", "Clothing", "featured", "Hot", 238.85, 245.80, "assets/img/product-4-1.jpg", "assets/img/product-4-2.jpg", "Relaxed linen-blend pants with delicate floral cuff embroidery."),
            ("Boho Paisley Scarf Cap", "Scarf Cap", "featured", "-30%", 172.00, 245.80, "assets/img/product-5-1.jpg", "assets/img/product-5-2.jpg", "Soft patterned scarf cap ideal for breezy outings."),
            ("Dark Floral Resort Shirt", "T-Shirt", "featured", "-22%", 191.70, 245.80, "assets/img/product-6-1.jpg", "assets/img/product-6-2.jpg", "Bold evening floral short-sleeve button-down shirt."),
            ("Lavender Cat Print Blouse", "Clothing", "popular", "Hot", 185.00, 210.00, "assets/img/product-7-1.jpg", "assets/img/product-7-2.jpg", "Soft V-neck tunic blouse in muted lavender."),
            ("Colorblock Corduroy Jacket", "Clothing", "popular", "Hot", 265.00, 295.00, "assets/img/product-8-1.jpg", "assets/img/product-8-2.jpg", "Warm terracotta and slate colorblock overshirt."),
            ("Tropical Summer Set", "Clothing", "new", "New", 139.00, 160.00, "assets/img/product-9-1.jpg", "assets/img/product-9-2.jpg", "Limited quantity Deals of the Day resort wear."),
            ("Fish Print Patched Tee", "T-Shirt", "new", "Hot", 129.00, 155.00, "assets/img/product-10-1.jpg", "assets/img/product-10-2.jpg", "Vintage-inspired graphic cotton tee."),
            ("Vintage Floral Maxi Dress", "Clothing", "new", "-20%", 199.00, 248.50, "assets/img/product-11-1.jpg", "assets/img/product-11-2.jpg", "Flowing floral dress suited for vacations."),
            ("Leather Everyday Tote", "Bags", "popular", "Hot", 215.00, 248.50, "assets/img/showcase-img-1.jpg", "assets/img/showcase-img-1.jpg", "Roomy patterned tote bag for daily essentials."),
            ("Botanical Throw Pillowcase", "Pillowcase", "popular", "New", 48.00, 65.00, "assets/img/showcase-img-2.jpg", "assets/img/showcase-img-2.jpg", "Lush botanical print cushion cover."),
            ("Mustard Mini Backpack", "Bags", "new", "Hot", 145.00, 175.00, "assets/img/showcase-img-3.jpg", "assets/img/showcase-img-3.jpg", "Compact everyday backpack in warm mustard."),
        ]
        c.executemany(
            """INSERT INTO products (name, category, tag, badge, price, old_price, image, image_hover, description)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)""",
            seed_products,
        )

    # Seed coupons once if empty
    coupon_count = c.execute("SELECT COUNT(*) FROM coupons").fetchone()[0]
    if coupon_count == 0:
        c.executemany(
            "INSERT INTO coupons (code, discount_type, discount_value) VALUES (?, ?, ?)",
            [("SAVE10", "percent", 10), ("FLAT20", "fixed", 20)],
        )

    # Safely add new columns if migrating an older ecommerce.db
    prod_cols = [row["name"] for row in c.execute("PRAGMA table_info(products)").fetchall()]
    if "seller_id" not in prod_cols:
        c.execute("ALTER TABLE products ADD COLUMN seller_id INTEGER REFERENCES users(id)")
    if "stock" not in prod_cols:
        c.execute("ALTER TABLE products ADD COLUMN stock INTEGER DEFAULT 10")

    user_cols = [row["name"] for row in c.execute("PRAGMA table_info(users)").fetchall()]
    if "role" not in user_cols:
        c.execute("ALTER TABLE users ADD COLUMN role TEXT DEFAULT 'buyer'")

    order_cols = [row["name"] for row in c.execute("PRAGMA table_info(orders)").fetchall()]
    if "payment_status" not in order_cols:
        c.execute("ALTER TABLE orders ADD COLUMN payment_status TEXT DEFAULT 'Pending'")

    item_cols = [row["name"] for row in c.execute("PRAGMA table_info(order_items)").fetchall()]
    if "product_id" not in item_cols:
        c.execute("ALTER TABLE order_items ADD COLUMN product_id INTEGER REFERENCES products(id)")
    if "seller_id" not in item_cols:
        c.execute("ALTER TABLE order_items ADD COLUMN seller_id INTEGER REFERENCES users(id)")
    if "item_status" not in item_cols:
        c.execute("ALTER TABLE order_items ADD COLUMN item_status TEXT DEFAULT 'Placed'")

    conn.commit()
    conn.close()


# ---------- SECURITY HELPERS ----------
def get_csrf_token():
    if "csrf_token" not in session:
        session["csrf_token"] = secrets.token_hex(32)
    return session["csrf_token"]


def verify_csrf():
    token = request.form.get("csrf_token", "")
    return token and secrets.compare_digest(token, session.get("csrf_token", ""))


def login_required(f):
    @wraps(f)
    def wrapper(*args, **kwargs):
        if "user_id" not in session:
            flash("Please log in first.", "error")
            return redirect(url_for("login_register_page"))
        conn = get_db()
        user = conn.execute("SELECT id, role FROM users WHERE id = ?", (session["user_id"],)).fetchone()
        conn.close()
        if not user:
            session.clear()
            flash("Session expired. Please log in again.", "error")
            return redirect(url_for("login_register_page"))
        return f(*args, **kwargs)
    return wrapper


@app.context_processor
def inject_globals():
    if "user_id" in session:
        conn = get_db()
        uid = session["user_id"]
        cart_count = conn.execute("SELECT COALESCE(SUM(quantity), 0) FROM cart WHERE user_id = ?", (uid,)).fetchone()[0]
        wishlist_count = conn.execute("SELECT COUNT(*) FROM wishlist WHERE user_id = ?", (uid,)).fetchone()[0]
        compare_count = conn.execute("SELECT COUNT(*) FROM compare WHERE user_id = ?", (uid,)).fetchone()[0]
        conn.close()
        return dict(cart_count=cart_count, wishlist_count=wishlist_count, compare_count=compare_count, username=session.get("username"))
    return dict(cart_count=0, wishlist_count=0, compare_count=0, username=None)


# ---------- PAGES ----------
@app.route("/")
@app.route("/index.html")
def home():
    conn = get_db()
    featured = conn.execute("SELECT * FROM products WHERE tag = 'featured'").fetchall()
    popular = conn.execute("SELECT * FROM products WHERE tag = 'popular'").fetchall()
    new_added = conn.execute("SELECT * FROM products WHERE tag = 'new'").fetchall()
    conn.close()
    return render_template("index.html", featured=featured, popular=popular, new_added=new_added)


@app.route("/shop.html")
def shop():
    q = request.args.get("q", "").strip()
    category = request.args.get("category", "").strip()
    sort = request.args.get("sort", "newest").strip()
    conn = get_db()
    sql = "SELECT * FROM products WHERE 1=1"
    params = []
    if q:
        sql += " AND (name LIKE ? OR category LIKE ? OR description LIKE ?)"
        params.extend([f"%{q}%", f"%{q}%", f"%{q}%"])
    if category:
        sql += " AND category = ?"
        params.append(category)

    if sort == "price_asc":
        sql += " ORDER BY price ASC"
    elif sort == "price_desc":
        sql += " ORDER BY price DESC"
    else:
        sql += " ORDER BY id DESC"

    products = conn.execute(sql, params).fetchall()
    categories = [r["category"] for r in conn.execute("SELECT DISTINCT category FROM products").fetchall()]
    conn.close()
    return render_template(
        "shop.html",
        products=products,
        categories=categories,
        q=q,
        active_category=category,
        sort=sort,
    )


@app.route("/details.html")
def details():
    pid = request.args.get("id", type=int)
    conn = get_db()
    if pid:
        product = conn.execute("SELECT * FROM products WHERE id = ?", (pid,)).fetchone()
    else:
        product = conn.execute("SELECT * FROM products LIMIT 1").fetchone()
    related = conn.execute("SELECT * FROM products WHERE id != ? LIMIT 4", (product["id"],)).fetchall() if product else []
    conn.close()
    return render_template("details.html", product=product, related=related)


# ---------- AUTH ----------
@app.route("/login-register.html")
def login_register_page():
    return render_template("login-register.html")


@app.route("/register", methods=["POST"])
def register():
    username = request.form["username"].strip()
    email = request.form["email"].strip().lower()
    password = request.form["password"]
    confirm = request.form["confirm_password"]
    if password != confirm:
        flash("Passwords do not match.", "error")
        return redirect(url_for("login_register_page"))
    conn = get_db()
    try:
        conn.execute(
            "INSERT INTO users (username, email, password, role) VALUES (?, ?, ?, 'buyer')",
            (username, email, generate_password_hash(password)),
        )
        conn.commit()
        flash("Account created! You can now log in.", "success")
    except sqlite3.IntegrityError:
        flash("That email is already registered.", "error")
    finally:
        conn.close()
    return redirect(url_for("login_register_page"))


@app.route("/login", methods=["POST"])
def login():
    email = request.form["email"].strip().lower()
    password = request.form["password"]
    conn = get_db()
    user = conn.execute("SELECT * FROM users WHERE email = ?", (email,)).fetchone()
    conn.close()
    if user and check_password_hash(user["password"], password):
        session["user_id"] = user["id"]
        session["username"] = user["username"]
        session["email"] = user["email"]
        session["role"] = user["role"]
        return redirect(url_for("home"))
    flash("Invalid email or password.", "error")
    return redirect(url_for("login_register_page"))


@app.route("/logout")
def logout():
    session.clear()
    return redirect(url_for("home"))


# ---------- CART ----------
@app.route("/cart/add/<int:product_id>", methods=["POST"])
@login_required
def add_to_cart(product_id):
    qty = max(1, request.form.get("quantity", 1, type=int))
    conn = get_db()
    prod = conn.execute("SELECT stock FROM products WHERE id = ?", (product_id,)).fetchone()
    if not prod or prod["stock"] <= 0:
        conn.close()
        flash("Sorry, this product is out of stock.", "error")
        return redirect(request.referrer or url_for("shop"))

    existing = conn.execute(
        "SELECT id, quantity FROM cart WHERE user_id = ? AND product_id = ?", (session["user_id"], product_id)
    ).fetchone()
    if existing:
        new_qty = min(prod["stock"], existing["quantity"] + qty)
        conn.execute("UPDATE cart SET quantity = ? WHERE id = ?", (new_qty, existing["id"]))
    else:
        conn.execute(
            "INSERT INTO cart (user_id, product_id, quantity) VALUES (?, ?, ?)",
            (session["user_id"], product_id, min(qty, prod["stock"])),
        )
    conn.commit()
    conn.close()
    flash("Added to cart.", "success")
    return redirect(request.referrer or url_for("cart_page"))


@app.route("/cart/update/<int:item_id>", methods=["POST"])
@login_required
def update_cart(item_id):
    qty = request.form.get("quantity", 1, type=int)
    conn = get_db()
    if qty <= 0:
        conn.execute("DELETE FROM cart WHERE id = ? AND user_id = ?", (item_id, session["user_id"]))
    else:
        item = conn.execute(
            "SELECT p.stock FROM cart c JOIN products p ON c.product_id = p.id WHERE c.id = ? AND c.user_id = ?",
            (item_id, session["user_id"]),
        ).fetchone()
        if item:
            conn.execute(
                "UPDATE cart SET quantity = ? WHERE id = ? AND user_id = ?",
                (min(qty, item["stock"]), item_id, session["user_id"]),
            )
    conn.commit()
    conn.close()
    return redirect(url_for("cart_page"))


@app.route("/cart/remove/<int:item_id>")
@login_required
def remove_from_cart(item_id):
    conn = get_db()
    conn.execute("DELETE FROM cart WHERE id = ? AND user_id = ?", (item_id, session["user_id"]))
    conn.commit()
    conn.close()
    return redirect(url_for("cart_page"))


@app.route("/cart.html")
@login_required
def cart_page():
    conn = get_db()
    items = conn.execute(
        """SELECT c.id, c.quantity, p.id AS product_id, p.name, p.price, p.image, p.stock
           FROM cart c JOIN products p ON c.product_id = p.id
           WHERE c.user_id = ?""",
        (session["user_id"],),
    ).fetchall()
    conn.close()
    total = round(sum(i["price"] * i["quantity"] for i in items), 2)
    return render_template("cart.html", items=items, total=total)


# ---------- WISHLIST ----------
@app.route("/wishlist/add/<int:product_id>", methods=["POST"])
@login_required
def add_to_wishlist(product_id):
    conn = get_db()
    conn.execute(
        "INSERT OR IGNORE INTO wishlist (user_id, product_id) VALUES (?, ?)",
        (session["user_id"], product_id),
    )
    conn.commit()
    conn.close()
    flash("Saved to wishlist.", "success")
    return redirect(request.referrer or url_for("wishlist_page"))


@app.route("/wishlist/remove/<int:item_id>")
@login_required
def remove_from_wishlist(item_id):
    conn = get_db()
    conn.execute("DELETE FROM wishlist WHERE id = ? AND user_id = ?", (item_id, session["user_id"]))
    conn.commit()
    conn.close()
    return redirect(url_for("wishlist_page"))


@app.route("/wishlist.html")
@login_required
def wishlist_page():
    conn = get_db()
    items = conn.execute(
        """SELECT w.id, p.id AS product_id, p.name, p.price, p.image
           FROM wishlist w JOIN products p ON w.product_id = p.id
           WHERE w.user_id = ?""",
        (session["user_id"],),
    ).fetchall()
    conn.close()
    return render_template("wishlist.html", items=items)


# ---------- COMPARE ----------
@app.route("/compare/add/<int:product_id>", methods=["POST"])
@login_required
def add_to_compare(product_id):
    conn = get_db()
    conn.execute(
        "INSERT OR IGNORE INTO compare (user_id, product_id) VALUES (?, ?)",
        (session["user_id"], product_id),
    )
    conn.commit()
    conn.close()
    return redirect(request.referrer or url_for("compare_page"))


@app.route("/compare/remove/<int:item_id>")
@login_required
def remove_from_compare(item_id):
    conn = get_db()
    conn.execute("DELETE FROM compare WHERE id = ? AND user_id = ?", (item_id, session["user_id"]))
    conn.commit()
    conn.close()
    return redirect(url_for("compare_page"))


@app.route("/compare.html")
@login_required
def compare_page():
    conn = get_db()
    items = conn.execute(
        """SELECT cp.id, p.* FROM compare cp JOIN products p ON cp.product_id = p.id
           WHERE cp.user_id = ? LIMIT 4""",
        (session["user_id"],),
    ).fetchall()
    conn.close()
    return render_template("compare.html", items=items)


# ---------- CHECKOUT & ORDERS ----------
@app.route("/checkout.html", methods=["GET", "POST"])
@login_required
def checkout():
    conn = get_db()
    items = conn.execute(
        """SELECT c.id, c.quantity, p.id AS product_id, p.name, p.price, p.image
           FROM cart c JOIN products p ON c.product_id = p.id
           WHERE c.user_id = ?""",
        (session["user_id"],),
    ).fetchall()
    total = round(sum(i["price"] * i["quantity"] for i in items), 2)

    if request.method == "POST":
        if not verify_csrf():
            flash("Invalid security token. Please refresh and try again.", "error")
            conn.close()
            return redirect(url_for("checkout"))

        if not items:
            flash("Your cart is empty.", "error")
            conn.close()
            return redirect(url_for("cart_page"))

        address = request.form.get("address", "").strip()
        payment_method = request.form.get("payment_method", "COD").strip()
        upi_id = request.form.get("upi_id", "").strip()
        card_last4 = request.form.get("card_number", "").replace(" ", "")[-4:]
        coupon_code = request.form.get("coupon_code", "").strip().upper()

        if not address:
            flash("Please enter a delivery address.", "error")
            conn.close()
            return redirect(url_for("checkout"))

        discount = 0.0
        if coupon_code:
            coupon = conn.execute(
                "SELECT * FROM coupons WHERE code = ? AND active = 1", (coupon_code,)
            ).fetchone()
            if coupon:
                if coupon["discount_type"] == "percent":
                    discount = round(total * (coupon["discount_value"] / 100.0), 2)
                else:
                    discount = min(total, coupon["discount_value"])
                total = round(max(0.0, total - discount), 2)
            else:
                flash(f'Coupon "{coupon_code}" is invalid or expired.', "error")
                conn.close()
                return redirect(url_for("checkout"))

        if payment_method == "UPI":
            if "@" not in upi_id:
                flash("Please enter a valid UPI ID (e.g., name@upi).", "error")
                conn.close()
                return redirect(url_for("checkout"))
            method_label = f"UPI ({upi_id})"
            payment_status = "Paid"
        elif payment_method == "Card":
            if len(card_last4) < 4:
                flash("Please enter a valid card number.", "error")
                conn.close()
                return redirect(url_for("checkout"))
            method_label = f"Card (•••• {card_last4})"
            payment_status = "Paid"
        else:
            method_label = "Cash on Delivery"
            payment_status = "Pending"

        cur = conn.execute(
            """INSERT INTO orders (user_id, total_amount, address, payment_method, payment_status, status)
               VALUES (?, ?, ?, ?, ?, 'Placed')""",
            (session["user_id"], total, address, method_label, payment_status),
        )
        order_id = cur.lastrowid
        for i in items:
            prod = conn.execute(
                "SELECT seller_id FROM products WHERE id = ?", (i["product_id"],)
            ).fetchone()
            seller_id = prod["seller_id"] if prod else None
            conn.execute(
                """INSERT INTO order_items (order_id, product_id, product_name, price, quantity, seller_id, item_status)
                   VALUES (?, ?, ?, ?, ?, ?, 'Placed')""",
                (order_id, i["product_id"], i["name"], i["price"], i["quantity"], seller_id),
            )
            conn.execute(
                "UPDATE products SET stock = MAX(0, stock - ?) WHERE id = ?",
                (i["quantity"], i["product_id"]),
            )
        conn.execute("DELETE FROM cart WHERE user_id = ?", (session["user_id"],))
        conn.commit()
        conn.close()
        discount_note = f" (saved ${discount:.2f} with {coupon_code})" if discount > 0 else ""
        flash(f"Order #{order_id} placed via {method_label} ({payment_status}){discount_note}!", "success")
        return redirect(url_for("accounts"))

    conn.close()
    return render_template("checkout.html", items=items, total=total, csrf_token=get_csrf_token())


@app.route("/accounts.html")
@login_required
def accounts():
    conn = get_db()
    rows = conn.execute(
        "SELECT * FROM orders WHERE user_id = ? ORDER BY created_at DESC",
        (session["user_id"],),
    ).fetchall()

    orders = []
    for o in rows:
        order_dict = dict(o)
        items = conn.execute(
            """SELECT oi.product_id, oi.product_name, oi.quantity,
                      COALESCE(oi.product_id, p.id) AS resolved_id
               FROM order_items oi
               LEFT JOIN products p ON p.name = oi.product_name
               WHERE oi.order_id = ?""",
            (o["id"],),
        ).fetchall()
        order_dict["items"] = items
        orders.append(order_dict)

    conn.close()
    return render_template(
        "accounts.html",
        email=session.get("email"),
        orders=orders,
        csrf_token=get_csrf_token(),
    )


@app.route("/order/cancel/<int:order_id>", methods=["POST"])
@login_required
def cancel_order(order_id):
    if not verify_csrf():
        flash("Invalid security token. Please try again.", "error")
        return redirect(url_for("accounts"))

    conn = get_db()
    order = conn.execute(
        "SELECT id, status FROM orders WHERE id = ? AND user_id = ?",
        (order_id, session["user_id"]),
    ).fetchone()

    if not order:
        flash("Order not found.", "error")
    elif order["status"] != "Placed":
        flash("Only orders with status 'Placed' can be cancelled.", "error")
    else:
        items = conn.execute(
            "SELECT product_id, product_name, quantity FROM order_items WHERE order_id = ?",
            (order_id,),
        ).fetchall()
        for item in items:
            if item["product_id"]:
                conn.execute(
                    "UPDATE products SET stock = stock + ? WHERE id = ?",
                    (item["quantity"], item["product_id"]),
                )
            else:
                conn.execute(
                    "UPDATE products SET stock = stock + ? WHERE name = ?",
                    (item["quantity"], item["product_name"]),
                )

        conn.execute("UPDATE orders SET status = 'Cancelled' WHERE id = ?", (order_id,))
        conn.execute("UPDATE order_items SET item_status = 'Cancelled' WHERE order_id = ?", (order_id,))
        conn.commit()
        flash(f"Order #{order_id} has been cancelled and stock restored.", "success")

    conn.close()
    return redirect(url_for("accounts"))


# ---------- SELLER / LIST PRODUCT (SECURED) ----------
@app.route("/become-seller", methods=["POST"])
@login_required
def become_seller():
    if not verify_csrf():
        flash("Invalid security token. Please try again.", "error")
        return redirect(url_for("sell"))
    conn = get_db()
    conn.execute("UPDATE users SET role = 'seller' WHERE id = ?", (session["user_id"],))
    conn.commit()
    conn.close()
    session["role"] = "seller"
    flash("Your account is now verified as a Seller!", "success")
    return redirect(url_for("sell"))


@app.route("/sell.html", methods=["GET", "POST"])
@login_required
def sell():
    conn = get_db()
    user = conn.execute("SELECT role FROM users WHERE id = ?", (session["user_id"],)).fetchone()
    role = user["role"] if user else "buyer"

    if request.method == "POST":
        if not verify_csrf():
            flash("Invalid security token (CSRF). Please refresh and try again.", "error")
            conn.close()
            return redirect(url_for("sell"))

        if role not in ("seller", "admin"):
            flash("You must enable Seller Mode before listing products.", "error")
            conn.close()
            return redirect(url_for("sell"))

        name = request.form.get("name", "").strip()
        category = request.form.get("category", "Clothing").strip()
        tag = request.form.get("tag", "new").strip()
        price = request.form.get("price", type=float)
        old_price = request.form.get("old_price", type=float) or None
        stock = max(0, request.form.get("stock", 10, type=int))
        badge = request.form.get("badge", "New").strip()
        description = request.form.get("description", "").strip()

        if not name or not price or price <= 0:
            flash("Please enter a valid product name and price.", "error")
            conn.close()
            return redirect(url_for("sell"))

        image_path = "assets/img/product-1-1.jpg"
        file = request.files.get("image")
        if file and file.filename:
            if not allowed_file(file.filename):
                flash("Only PNG, JPG, JPEG, and WEBP images are allowed.", "error")
                conn.close()
                return redirect(url_for("sell"))
            ext = file.filename.rsplit(".", 1)[1].lower()
            filename = secure_filename(f"u{session['user_id']}_{int(time.time())}.{ext}")
            file.save(os.path.join(UPLOAD_FOLDER, filename))
            image_path = f"assets/img/uploads/{filename}"

        conn.execute(
            """INSERT INTO products
               (name, category, tag, badge, price, old_price, stock, image, image_hover, description, seller_id)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
            (name, category, tag, badge, price, old_price, stock, image_path, image_path, description, session["user_id"]),
        )
        conn.commit()
        conn.close()
        flash(f'"{name}" is now live in the store!', "success")
        return redirect(url_for("sell"))

    my_products = conn.execute(
        "SELECT * FROM products WHERE seller_id = ? ORDER BY id DESC",
        (session["user_id"],),
    ).fetchall()

    seller_orders = conn.execute(
        """SELECT oi.id AS item_id, oi.order_id, oi.product_name, oi.price, oi.quantity,
                  oi.item_status, o.address, o.payment_method, o.payment_status, o.created_at,
                  u.username AS buyer_name
           FROM order_items oi
           JOIN orders o ON oi.order_id = o.id
           JOIN users u ON o.user_id = u.id
           WHERE oi.seller_id = ?
           ORDER BY o.created_at DESC""",
        (session["user_id"],),
    ).fetchall()

    subscribers = conn.execute(
        "SELECT id, email, created_at FROM subscribers ORDER BY created_at DESC"
    ).fetchall()

    conn.close()
    return render_template(
        "sell.html",
        my_products=my_products,
        seller_orders=seller_orders,
        subscribers=subscribers,
        role=role,
        csrf_token=get_csrf_token(),
    )


@app.route("/sell/edit/<int:product_id>", methods=["POST"])
@login_required
def edit_listing(product_id):
    if not verify_csrf():
        flash("Invalid security token. Please try again.", "error")
        return redirect(url_for("sell"))

    name = request.form.get("name", "").strip()
    price = request.form.get("price", type=float)
    stock = max(0, request.form.get("stock", 0, type=int))

    conn = get_db()
    conn.execute(
        """UPDATE products
           SET name = ?, price = ?, stock = ?
           WHERE id = ? AND seller_id = ?""",
        (name, price, stock, product_id, session["user_id"]),
    )
    conn.commit()
    conn.close()
    flash("Listing updated!", "success")
    return redirect(url_for("sell"))


@app.route("/sell/order-status/<int:item_id>", methods=["POST"])
@login_required
def update_order_status(item_id):
    if not verify_csrf():
        flash("Invalid security token. Please try again.", "error")
        return redirect(url_for("sell"))

    new_status = request.form.get("item_status", "Placed")
    if new_status not in ("Placed", "Shipped", "Delivered"):
        new_status = "Placed"

    conn = get_db()
    conn.execute(
        "UPDATE order_items SET item_status = ? WHERE id = ? AND seller_id = ?",
        (new_status, item_id, session["user_id"]),
    )

    item = conn.execute(
        "SELECT order_id FROM order_items WHERE id = ? AND seller_id = ?",
        (item_id, session["user_id"]),
    ).fetchone()
    if item:
        order_id = item["order_id"]
        statuses = [
            row["item_status"]
            for row in conn.execute(
                "SELECT item_status FROM order_items WHERE order_id = ?", (order_id,)
            ).fetchall()
        ]
        if all(s == "Delivered" for s in statuses):
            order_status = "Delivered"
        elif any(s in ("Shipped", "Delivered") for s in statuses):
            order_status = "Shipped"
        else:
            order_status = "Placed"

        conn.execute(
            "UPDATE orders SET status = ? WHERE id = ?",
            (order_status, order_id),
        )

    conn.commit()
    conn.close()
    flash(f"Order item marked as {new_status}.", "success")
    return redirect(url_for("sell"))


@app.route("/sell/delete/<int:product_id>", methods=["POST"])
@login_required
def delete_listing(product_id):
    if not verify_csrf():
        flash("Invalid security token. Please try again.", "error")
        return redirect(url_for("sell"))

    conn = get_db()
    conn.execute(
        "DELETE FROM products WHERE id = ? AND seller_id = ?",
        (product_id, session["user_id"]),
    )
    conn.commit()
    conn.close()
    flash("Listing removed.", "success")
    return redirect(url_for("sell"))


# ---------- NEWSLETTER ----------
@app.route("/subscribe", methods=["POST"])
def subscribe():
    email = request.form.get("email", "").strip().lower()
    if not email or "@" not in email:
        session["newsletter_msg"] = ("error", "Please enter a valid email address.")
        return redirect((request.referrer or url_for("home")).split("#")[0] + "#newsletter")

    conn = get_db()
    try:
        conn.execute("INSERT INTO subscribers (email) VALUES (?)", (email,))
        conn.commit()
        session["newsletter_msg"] = (
            "success",
            "Subscribed! Use promo code SAVE10 at checkout for 10% off.",
        )
    except sqlite3.IntegrityError:
        session["newsletter_msg"] = (
            "info",
            "You're already subscribed! Use promo code SAVE10 at checkout.",
        )
    finally:
        conn.close()
    return redirect((request.referrer or url_for("home")).split("#")[0] + "#newsletter")


@app.route("/sell/subscriber/delete/<int:sub_id>", methods=["POST"])
@login_required
def delete_subscriber(sub_id):
    if not verify_csrf():
        flash("Invalid security token. Please try again.", "error")
        return redirect(url_for("sell"))

    conn = get_db()
    conn.execute("DELETE FROM subscribers WHERE id = ?", (sub_id,))
    conn.commit()
    conn.close()
    flash("Subscriber removed.", "success")
    return redirect(url_for("sell"))


if __name__ == "__main__":
    init_db()
    app.run(debug=True)