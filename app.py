from flask import Flask, render_template, request, redirect, url_for, session, flash, jsonify
import numpy as np
import joblib
import sqlite3
import os
import random
import hashlib
from datetime import datetime, timedelta
from cryptography.fernet import Fernet
from translations import TRANSLATIONS, LANGUAGES, get_text

# ─── Absolute paths — works both locally and on Render ────────────
BASE_DIR   = os.path.dirname(os.path.abspath(__file__))
DB_PATH    = os.path.join(BASE_DIR, "farmers.db")
KEY_PATH   = os.path.join(BASE_DIR, "secret.key")
MODEL_PATH = os.path.join(BASE_DIR, "model.pkl")

app = Flask(__name__)
app.secret_key = os.environ.get("SECRET_KEY", "crop_farmer_secret_key_2024")

ADMIN_PASSWORD = os.environ.get("ADMIN_PASSWORD", "admin123")

# ─── Reversible password encryption ───────────────────────────────
# On Render: set FERNET_KEY environment variable for persistence.
# Locally:   auto-generates and saves to secret.key file.
_env_key = os.environ.get("FERNET_KEY", "")
if _env_key:
    _fernet_key = _env_key.encode()
elif os.path.exists(KEY_PATH):
    with open(KEY_PATH, "rb") as f:
        _fernet_key = f.read()
else:
    _fernet_key = Fernet.generate_key()
    try:
        with open(KEY_PATH, "wb") as f:
            f.write(_fernet_key)
    except Exception:
        pass  # Render has read-only filesystem; key lives in memory only
fernet = Fernet(_fernet_key)

def encrypt_password(password):
    return fernet.encrypt(password.encode()).decode()

def decrypt_password(token):
    try:
        return fernet.decrypt(token.encode()).decode()
    except Exception:
        return "(unable to decrypt)"

# ─── Load trained model ───────────────────────────────────────────
try:
    model = joblib.load(MODEL_PATH)
except Exception as e:
    print(f"WARNING: Could not load model: {e}")
    model = None

DB_PATH = os.path.join(BASE_DIR, "farmers.db")

# ─── Database Setup ───────────────────────────────────────────────
def get_db():
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn

def init_db():
    conn = get_db()
    conn.execute("""
        CREATE TABLE IF NOT EXISTS farmers (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            farmer_name TEXT NOT NULL,
            email TEXT UNIQUE NOT NULL,
            aadhar TEXT UNIQUE NOT NULL,
            age INTEGER,
            education TEXT,
            phone TEXT UNIQUE NOT NULL,
            family_members INTEGER,
            city TEXT,
            village TEXT,
            country TEXT,
            land_village TEXT,
            land_city TEXT,
            password_hash TEXT,
            password_encrypted TEXT,
            language TEXT DEFAULT 'en',
            created_at TEXT DEFAULT CURRENT_TIMESTAMP
        )
    """)
    conn.execute("""
        CREATE TABLE IF NOT EXISTS otp_store (
            phone TEXT PRIMARY KEY,
            otp TEXT,
            expires_at TEXT
        )
    """)
    conn.execute("""
        CREATE TABLE IF NOT EXISTS crop_history (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            farmer_id INTEGER NOT NULL,
            year TEXT NOT NULL,
            month TEXT,
            crop_name TEXT NOT NULL,
            market_price REAL,
            result_type TEXT,
            amount REAL,
            harvest_date TEXT,
            notes TEXT,
            created_at TEXT DEFAULT CURRENT_TIMESTAMP,
            FOREIGN KEY (farmer_id) REFERENCES farmers (id)
        )
    """)
    conn.commit()
    conn.close()

    # ── Lightweight migration: add columns if upgrading from an older DB ──
    conn = get_db()
    existing_farmer_cols = [r["name"] for r in conn.execute("PRAGMA table_info(farmers)").fetchall()]
    if "password_encrypted" not in existing_farmer_cols:
        conn.execute("ALTER TABLE farmers ADD COLUMN password_encrypted TEXT")
    if "language" not in existing_farmer_cols:
        conn.execute("ALTER TABLE farmers ADD COLUMN language TEXT DEFAULT 'en'")
    existing_crop_cols = [r["name"] for r in conn.execute("PRAGMA table_info(crop_history)").fetchall()]
    if "month" not in existing_crop_cols:
        conn.execute("ALTER TABLE crop_history ADD COLUMN month TEXT")
    if "harvest_date" not in existing_crop_cols:
        conn.execute("ALTER TABLE crop_history ADD COLUMN harvest_date TEXT")
    conn.commit()
    conn.close()

init_db()

def hash_password(password):
    return hashlib.sha256(password.encode()).hexdigest()

def generate_otp():
    return str(random.randint(100000, 999999))

# ─── Language Support ──────────────────────────────────────────────

def current_lang():
    """Determine which language to use: logged-in farmer's saved choice,
    else a pending signup-page choice in session, else English."""
    if "farmer_id" in session:
        conn = get_db()
        row = conn.execute("SELECT language FROM farmers WHERE id=?", (session["farmer_id"],)).fetchone()
        conn.close()
        if row and row["language"]:
            return row["language"]
    return session.get("ui_lang", "en")

@app.context_processor
def inject_lang():
    lang_code = current_lang()
    return {
        "t": get_text(lang_code),
        "current_lang_code": lang_code,
        "available_languages": LANGUAGES,
    }

@app.route("/set-language", methods=["POST"])
def set_language():
    """Lets a farmer change the site language from the signup page (before
    account exists) or from their profile (after login, persisted to DB)."""
    lang_code = request.form.get("language", "en")
    if lang_code not in LANGUAGES:
        lang_code = "en"
    session["ui_lang"] = lang_code
    if "farmer_id" in session:
        conn = get_db()
        conn.execute("UPDATE farmers SET language=? WHERE id=?", (lang_code, session["farmer_id"]))
        conn.commit()
        conn.close()
    return redirect(request.referrer or url_for("login"))

# ─── Auth Routes ──────────────────────────────────────────────────

@app.route("/")
def home():
    if "farmer_id" not in session:
        return redirect(url_for("login"))
    return redirect(url_for("index"))

@app.route("/signup", methods=["GET", "POST"])
def signup():
    if request.method == "POST":
        data = request.form
        farmer_name = data.get("farmer_name", "").strip()
        email = data.get("email", "").strip()
        aadhar = data.get("aadhar", "").strip()
        age = data.get("age", "").strip()
        education = data.get("education", "").strip()
        phone = data.get("phone", "").strip()
        family_members = data.get("family_members", "").strip()
        city = data.get("city", "").strip()
        village = data.get("village", "").strip()
        country = data.get("country", "").strip()
        land_village = data.get("land_village", "").strip()
        land_city = data.get("land_city", "").strip()
        password = data.get("password", "")
        language = data.get("language", "en").strip()
        if language not in LANGUAGES:
            language = "en"

        # Validations
        if len(aadhar) != 12 or not aadhar.isdigit():
            return render_template("signup.html", error="Aadhar number must be exactly 12 digits.")
        if len(phone) != 10 or not phone.isdigit():
            return render_template("signup.html", error="Phone number must be exactly 10 digits.")
        if len(password) < 6:
            return render_template("signup.html", error="Password must be at least 6 characters.")

        try:
            conn = get_db()
            conn.execute("""
                INSERT INTO farmers (farmer_name, email, aadhar, age, education, phone,
                    family_members, city, village, country, land_village, land_city,
                    password_hash, password_encrypted, language)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """, (farmer_name, email, aadhar, age, education, phone,
                  family_members, city, village, country, land_village, land_city,
                  hash_password(password), encrypt_password(password), language))
            conn.commit()
            conn.close()
            session["ui_lang"] = language
            flash("✅ Registration successful! Please login.", "success")
            return redirect(url_for("login"))
        except sqlite3.IntegrityError as e:
            err_msg = str(e)
            if "email" in err_msg:
                return render_template("signup.html", error="Email already registered.")
            elif "aadhar" in err_msg:
                return render_template("signup.html", error="Aadhar number already registered.")
            elif "phone" in err_msg:
                return render_template("signup.html", error="Phone number already registered.")
            return render_template("signup.html", error="Registration failed. Try again.")

    return render_template("signup.html")

@app.route("/login", methods=["GET", "POST"])
def login():
    if request.method == "POST":
        aadhar = request.form.get("aadhar", "").strip()
        phone = request.form.get("phone", "").strip()
        password = request.form.get("password", "")

        conn = get_db()
        farmer = conn.execute("""
            SELECT * FROM farmers WHERE aadhar = ? AND phone = ? AND password_hash = ?
        """, (aadhar, phone, hash_password(password))).fetchone()
        conn.close()

        if farmer:
            # Generate OTP
            otp = generate_otp()
            expires = (datetime.now() + timedelta(minutes=5)).strftime("%Y-%m-%d %H:%M:%S")
            conn = get_db()
            conn.execute("INSERT OR REPLACE INTO otp_store (phone, otp, expires_at) VALUES (?,?,?)",
                         (phone, otp, expires))
            conn.commit()
            conn.close()

            # In production, send via SMS. For demo, show in session.
            session["pending_phone"] = phone
            session["pending_farmer_id"] = farmer["id"]
            session["demo_otp"] = otp  # Remove in production!

            print(f"\n🔐 OTP for {phone}: {otp}\n")  # Console log for demo
            return redirect(url_for("verify_otp"))
        else:
            return render_template("login.html", error="Invalid credentials. Please check your details.")

    return render_template("login.html")

@app.route("/verify-otp", methods=["GET", "POST"])
def verify_otp():
    if "pending_phone" not in session:
        return redirect(url_for("login"))

    phone = session["pending_phone"]
    demo_otp = session.get("demo_otp", "")

    if request.method == "POST":
        entered_otp = request.form.get("otp", "").strip()

        conn = get_db()
        row = conn.execute("SELECT * FROM otp_store WHERE phone=?", (phone,)).fetchone()
        conn.close()

        if row:
            otp_valid = row["otp"] == entered_otp
            not_expired = datetime.strptime(row["expires_at"], "%Y-%m-%d %H:%M:%S") > datetime.now()

            if otp_valid and not_expired:
                session["farmer_id"] = session.pop("pending_farmer_id")
                session.pop("pending_phone", None)
                session.pop("demo_otp", None)
                conn = get_db()
                conn.execute("DELETE FROM otp_store WHERE phone=?", (phone,))
                conn.commit()
                conn.close()
                return redirect(url_for("index"))
            else:
                return render_template("verify_otp.html", phone=phone, demo_otp=demo_otp,
                                       error="Invalid or expired OTP. Try again.")
        else:
            return render_template("verify_otp.html", phone=phone, demo_otp=demo_otp,
                                   error="OTP not found. Please login again.")

    return render_template("verify_otp.html", phone=phone, demo_otp=demo_otp)

@app.route("/resend-otp")
def resend_otp():
    phone = session.get("pending_phone")
    if not phone:
        return redirect(url_for("login"))
    otp = generate_otp()
    expires = (datetime.now() + timedelta(minutes=5)).strftime("%Y-%m-%d %H:%M:%S")
    conn = get_db()
    conn.execute("INSERT OR REPLACE INTO otp_store (phone, otp, expires_at) VALUES (?,?,?)",
                 (phone, otp, expires))
    conn.commit()
    conn.close()
    session["demo_otp"] = otp
    print(f"\n🔐 Resent OTP for {phone}: {otp}\n")
    flash("OTP resent successfully!", "success")
    return redirect(url_for("verify_otp"))

@app.route("/logout")
def logout():
    session.clear()
    return redirect(url_for("login"))

# ─── Forgot Password Flow ─────────────────────────────────────────

@app.route("/forgot-password", methods=["GET", "POST"])
def forgot_password():
    """Step 1: farmer enters phone + email, chooses where OTP should go."""
    if request.method == "POST":
        phone = request.form.get("phone", "").strip()
        email = request.form.get("email", "").strip()
        send_via = request.form.get("send_via", "phone")  # 'phone' or 'email'

        conn = get_db()
        farmer = conn.execute(
            "SELECT * FROM farmers WHERE phone=? AND email=?", (phone, email)
        ).fetchone()
        conn.close()

        if not farmer:
            return render_template("forgot_password.html",
                                   error="No account found with that phone number and email combination.")

        otp = generate_otp()
        expires = (datetime.now() + timedelta(minutes=5)).strftime("%Y-%m-%d %H:%M:%S")
        otp_key = f"reset:{farmer['id']}"
        conn = get_db()
        conn.execute("INSERT OR REPLACE INTO otp_store (phone, otp, expires_at) VALUES (?,?,?)",
                     (otp_key, otp, expires))
        conn.commit()
        conn.close()

        session["reset_farmer_id"] = farmer["id"]
        session["reset_demo_otp"] = otp
        session["reset_via"] = send_via

        destination = farmer["phone"] if send_via == "phone" else farmer["email"]
        # In production: send real SMS or email here.
        print(f"\n🔐 Password reset OTP for {destination} ({send_via}): {otp}\n")

        return redirect(url_for("reset_password"))

    return render_template("forgot_password.html")

@app.route("/reset-password", methods=["GET", "POST"])
def reset_password():
    """Step 2: farmer enters OTP + new password."""
    if "reset_farmer_id" not in session:
        return redirect(url_for("forgot_password"))

    farmer_id = session["reset_farmer_id"]
    demo_otp = session.get("reset_demo_otp", "")
    via = session.get("reset_via", "phone")

    if request.method == "POST":
        entered_otp = request.form.get("otp", "").strip()
        new_password = request.form.get("new_password", "")
        confirm_password = request.form.get("confirm_password", "")

        otp_key = f"reset:{farmer_id}"
        conn = get_db()
        row = conn.execute("SELECT * FROM otp_store WHERE phone=?", (otp_key,)).fetchone()
        conn.close()

        if not row:
            return render_template("reset_password.html", demo_otp=demo_otp, via=via,
                                   error="OTP not found. Please start over.")

        otp_valid = row["otp"] == entered_otp
        not_expired = datetime.strptime(row["expires_at"], "%Y-%m-%d %H:%M:%S") > datetime.now()

        if not (otp_valid and not_expired):
            return render_template("reset_password.html", demo_otp=demo_otp, via=via,
                                   error="Invalid or expired OTP. Try again.")

        if len(new_password) < 6:
            return render_template("reset_password.html", demo_otp=demo_otp, via=via,
                                   error="New password must be at least 6 characters.")

        if new_password != confirm_password:
            return render_template("reset_password.html", demo_otp=demo_otp, via=via,
                                   error="Passwords do not match.")

        conn = get_db()
        conn.execute("UPDATE farmers SET password_hash=?, password_encrypted=? WHERE id=?",
                     (hash_password(new_password), encrypt_password(new_password), farmer_id))
        conn.execute("DELETE FROM otp_store WHERE phone=?", (otp_key,))
        conn.commit()
        conn.close()

        session.pop("reset_farmer_id", None)
        session.pop("reset_demo_otp", None)
        session.pop("reset_via", None)

        flash("✅ Password reset successful! Please login with your new password.", "success")
        return redirect(url_for("login"))

    return render_template("reset_password.html", demo_otp=demo_otp, via=via)

@app.route("/resend-reset-otp")
def resend_reset_otp():
    farmer_id = session.get("reset_farmer_id")
    if not farmer_id:
        return redirect(url_for("forgot_password"))
    otp = generate_otp()
    expires = (datetime.now() + timedelta(minutes=5)).strftime("%Y-%m-%d %H:%M:%S")
    otp_key = f"reset:{farmer_id}"
    conn = get_db()
    conn.execute("INSERT OR REPLACE INTO otp_store (phone, otp, expires_at) VALUES (?,?,?)",
                 (otp_key, otp, expires))
    conn.commit()
    conn.close()
    session["reset_demo_otp"] = otp
    print(f"\n🔐 Resent password reset OTP: {otp}\n")
    flash("OTP resent successfully!", "success")
    return redirect(url_for("reset_password"))

# ─── Main App Routes ──────────────────────────────────────────────

@app.route("/dashboard")
def index():
    if "farmer_id" not in session:
        return redirect(url_for("login"))
    conn = get_db()
    farmer = conn.execute("SELECT * FROM farmers WHERE id=?", (session["farmer_id"],)).fetchone()
    conn.close()
    return render_template("index.html", farmer=farmer)

@app.route("/predict", methods=["POST"])
def predict():
    if "farmer_id" not in session:
        return redirect(url_for("login"))
    conn = get_db()
    farmer = conn.execute("SELECT * FROM farmers WHERE id=?", (session["farmer_id"],)).fetchone()
    conn.close()
    try:
        N = float(request.form["N"])
        P = float(request.form["P"])
        K = float(request.form["K"])
        temperature = float(request.form["temperature"])
        humidity = float(request.form["humidity"])
        ph = float(request.form["ph"])
        rainfall = float(request.form["rainfall"])

        if ph < 0 or ph > 14:
            return render_template("index.html", farmer=farmer, error="pH value must be between 0 and 14")

        input_data = np.array([[N, P, K, temperature, humidity, ph, rainfall]])
        prediction = model.predict(input_data)[0]
        probabilities = model.predict_proba(input_data)
        confidence = round(np.max(probabilities) * 100, 2)
        image_file = f"images/{prediction}.jpg"

        return render_template("index.html", farmer=farmer,
                               prediction_text=f"Recommended Crop: {prediction}",
                               confidence=f"Prediction Confidence: {confidence}%",
                               crop_image=image_file)
    except Exception as e:
        return render_template("index.html", farmer=farmer, error="Invalid Input! Please enter correct values.")

@app.route("/profile")
def profile():
    if "farmer_id" not in session:
        return redirect(url_for("login"))
    conn = get_db()
    farmer = conn.execute("SELECT * FROM farmers WHERE id=?", (session["farmer_id"],)).fetchone()
    history = conn.execute(
        "SELECT * FROM crop_history WHERE farmer_id=? ORDER BY year DESC, id DESC",
        (session["farmer_id"],)
    ).fetchall()
    conn.close()
    return render_template("profile.html", farmer=farmer, history=history)

@app.route("/edit-profile", methods=["GET", "POST"])
def edit_profile():
    if "farmer_id" not in session:
        return redirect(url_for("login"))

    conn = get_db()
    farmer = conn.execute("SELECT * FROM farmers WHERE id=?", (session["farmer_id"],)).fetchone()

    if request.method == "POST":
        data = request.form
        farmer_name = data.get("farmer_name", "").strip()
        email = data.get("email", "").strip()
        aadhar = data.get("aadhar", "").strip()
        age = data.get("age", "").strip()
        education = data.get("education", "").strip()
        phone = data.get("phone", "").strip()
        family_members = data.get("family_members", "").strip()
        city = data.get("city", "").strip()
        village = data.get("village", "").strip()
        country = data.get("country", "").strip()
        land_village = data.get("land_village", "").strip()
        land_city = data.get("land_city", "").strip()
        new_password = data.get("new_password", "").strip()

        if len(aadhar) != 12 or not aadhar.isdigit():
            conn.close()
            return render_template("edit_profile.html", farmer=farmer, error="Aadhar number must be exactly 12 digits.")
        if len(phone) != 10 or not phone.isdigit():
            conn.close()
            return render_template("edit_profile.html", farmer=farmer, error="Phone number must be exactly 10 digits.")

        try:
            if new_password:
                if len(new_password) < 6:
                    conn.close()
                    return render_template("edit_profile.html", farmer=farmer, error="New password must be at least 6 characters.")
                conn.execute("""
                    UPDATE farmers SET farmer_name=?, email=?, aadhar=?, age=?, education=?, phone=?,
                        family_members=?, city=?, village=?, country=?, land_village=?, land_city=?,
                        password_hash=?, password_encrypted=?
                    WHERE id=?
                """, (farmer_name, email, aadhar, age, education, phone, family_members, city,
                      village, country, land_village, land_city,
                      hash_password(new_password), encrypt_password(new_password),
                      session["farmer_id"]))
            else:
                conn.execute("""
                    UPDATE farmers SET farmer_name=?, email=?, aadhar=?, age=?, education=?, phone=?,
                        family_members=?, city=?, village=?, country=?, land_village=?, land_city=?
                    WHERE id=?
                """, (farmer_name, email, aadhar, age, education, phone, family_members, city,
                      village, country, land_village, land_city, session["farmer_id"]))
            conn.commit()
            conn.close()
            flash("✅ Profile updated successfully!", "success")
            return redirect(url_for("profile"))
        except sqlite3.IntegrityError as e:
            conn.close()
            err_msg = str(e)
            if "email" in err_msg:
                err = "That email is already used by another account."
            elif "aadhar" in err_msg:
                err = "That Aadhar number is already used by another account."
            elif "phone" in err_msg:
                err = "That phone number is already used by another account."
            else:
                err = "Update failed. Try again."
            return render_template("edit_profile.html", farmer=farmer, error=err)

    conn.close()
    return render_template("edit_profile.html", farmer=farmer)

@app.route("/add-crop-history", methods=["POST"])
def add_crop_history():
    if "farmer_id" not in session:
        return redirect(url_for("login"))

    year = request.form.get("year", "").strip()
    month = request.form.get("month", "").strip()
    crop_name = request.form.get("crop_name", "").strip()
    market_price = request.form.get("market_price", "").strip()
    result_type = request.form.get("result_type", "").strip()  # 'profit' or 'loss'
    amount = request.form.get("amount", "").strip()
    harvest_date = request.form.get("harvest_date", "").strip()
    notes = request.form.get("notes", "").strip()

    if year and crop_name:
        conn = get_db()
        conn.execute("""
            INSERT INTO crop_history (farmer_id, year, month, crop_name, market_price, result_type, amount, harvest_date, notes)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
        """, (session["farmer_id"], year, month, crop_name,
              float(market_price) if market_price else None,
              result_type,
              float(amount) if amount else None,
              harvest_date,
              notes))
        conn.commit()
        conn.close()
        flash("✅ Crop record added successfully!", "success")
    else:
        flash("⚠️ Year and Crop Name are required.", "error")

    return redirect(url_for("profile"))

@app.route("/delete-crop-history/<int:record_id>")
def delete_crop_history(record_id):
    if "farmer_id" not in session:
        return redirect(url_for("login"))
    conn = get_db()
    # Only allow deleting your own record
    conn.execute("DELETE FROM crop_history WHERE id=? AND farmer_id=?",
                 (record_id, session["farmer_id"]))
    conn.commit()
    conn.close()
    return redirect(url_for("profile"))

@app.route("/admin", methods=["GET", "POST"])
def admin():
    if not session.get("is_admin"):
        if request.method == "POST":
            entered = request.form.get("admin_password", "")
            if entered == ADMIN_PASSWORD:
                session["is_admin"] = True
                return redirect(url_for("admin"))
            else:
                return render_template("admin_login.html", error="Incorrect admin password.")
        return render_template("admin_login.html")

    search_query = request.args.get("q", "").strip()

    conn = get_db()
    if search_query:
        like = f"%{search_query}%"
        farmers = conn.execute("""
            SELECT * FROM farmers
            WHERE farmer_name LIKE ? OR email LIKE ? OR aadhar LIKE ? OR phone LIKE ?
               OR village LIKE ? OR city LIKE ? OR country LIKE ?
               OR land_village LIKE ? OR land_city LIKE ? OR education LIKE ?
            ORDER BY id DESC
        """, (like, like, like, like, like, like, like, like, like, like)).fetchall()
    else:
        farmers = conn.execute("SELECT * FROM farmers ORDER BY id DESC").fetchall()

    total = len(farmers)
    crop_history = conn.execute("""
        SELECT ch.*, f.farmer_name, f.phone, f.village, f.city
        FROM crop_history ch
        JOIN farmers f ON f.id = ch.farmer_id
        ORDER BY ch.year DESC, ch.id DESC
    """).fetchall()
    conn.close()
    return render_template("admin.html", farmers=farmers, total=total,
                           crop_history=crop_history, search_query=search_query)

@app.route("/admin/reveal-password/<int:farmer_id>")
def admin_reveal_password(farmer_id):
    if not session.get("is_admin"):
        return jsonify({"error": "unauthorized"}), 401
    conn = get_db()
    row = conn.execute("SELECT password_encrypted FROM farmers WHERE id=?", (farmer_id,)).fetchone()
    conn.close()
    if not row or not row["password_encrypted"]:
        return jsonify({"password": "(not available)"})
    return jsonify({"password": decrypt_password(row["password_encrypted"])})

@app.route("/admin/logout")
def admin_logout():
    session.pop("is_admin", None)
    return redirect(url_for("admin"))

if __name__ == "__main__":
    app.run(debug=False)
