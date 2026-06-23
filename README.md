# 🌾 Crop Recommendation System — with Farmer Login & OTP

## What's New
A full farmer authentication system was added in front of your existing
crop-recommendation model:

**Signup → Login (name + Aadhar + phone + password) → OTP verification → Dashboard**

---

## How to Run

```
cd crop_project
pip install flask numpy scikit-learn joblib cryptography --break-system-packages
python app.py
```

Open: **http://127.0.0.1:5000**

A database file `farmers.db` (SQLite) is created automatically on first run —
this stores all farmer details permanently.

---

## Flow

1. **First-time farmer** → `/signup`
   Collects: Farmer Name, Email, Aadhar (12-digit), Age, Education,
   Phone (10-digit), Family Members, Village, City, Country, Land Village,
   Land City, Password.
   - Aadhar, phone, and email must each be unique.

2. **Returning farmer** → `/login`
   Enter Aadhar + Phone + Password (password field has a 👁️ show/hide toggle).
   On success, an OTP is generated and (in this demo) shown on-screen
   and printed to the console — in production this would be sent via SMS.

3. **OTP screen** → `/verify-otp`
   Enter the 6-digit OTP. OTP expires after 5 minutes. "Resend OTP" available.

4. Once verified → redirected to the **Dashboard** (your original crop
   prediction page), now showing the farmer's name in the top bar, with
   a **Profile** page showing all their saved details (Aadhar masked).

---

## Where Data is Stored — 100% LOCAL

All farmer details are saved in **`farmers.db`**, a SQLite file sitting right
next to `app.py` on your own computer. This is **local storage, not cloud** —
nothing is sent anywhere over the internet. The file persists permanently:
data survives server restarts and is fully under your control.

If you ever want to inspect it directly:
```
python -c "
import sqlite3
conn = sqlite3.connect('farmers.db')
conn.row_factory = sqlite3.Row
for r in conn.execute('SELECT * FROM farmers').fetchall():
    print(dict(r))
"
```

---

## Important: Real OTP / SMS Sending

This demo **does not send actual SMS** — the OTP is shown on the page itself
(labeled "Demo Mode") and printed in your terminal, so you can test the full
flow without a paid SMS account.

To send **real SMS OTPs**, sign up for an SMS gateway (e.g. Twilio, Fast2SMS,
MSG91 — popular in India) and replace this section in `app.py`:

```python
print(f"OTP for {phone}: {otp}")   # ← replace this with real SMS API call
```

with their API call, for example with Fast2SMS:
```python
import requests
requests.post("https://www.fast2sms.com/dev/bulkV2", headers={"authorization": "YOUR_API_KEY"},
    json={"route": "otp", "variables_values": otp, "numbers": phone})
```

---

## Admin Panel — View All Registered Farmers

Go to **http://127.0.0.1:5000/admin** in your browser.

- It will ask for an **admin password**: `admin123`
  (change this in `app.py` → look for `ADMIN_PASSWORD = "admin123"`)
- Once entered, you'll see a table of every registered farmer with all
  their details and a live count at the top — no commands needed.
- **Search bar** at the top lets you search by name, email, Aadhar, phone,
  village, city, country, or education — type anything and matching farmers
  show instantly (e.g. typing "Ramesh" shows every farmer named Ramesh;
  typing a village name shows everyone from that village).
- **Password column** — each farmer's password is stored encrypted (not
  plain text, for safety) but admin can click "👁️ Reveal" next to any
  farmer's password to decrypt and view it on demand.
- Click "Admin Logout" to require the password again next time.

This page is separate from farmer login/OTP — it's only for you (the
project owner) to check registrations.

---

## Forgot Password

On the login page, click **"🔑 Forgot Password?"**

1. Enter your registered **Phone Number** + **Email** (must match what you signed up with)
2. Choose whether the OTP should go to Phone or Email (in this demo, it's shown
   on-screen + printed in the terminal either way — see SMS/Email note above)
3. Enter the OTP + your new password (twice, to confirm)
4. Password is updated immediately — login with the new password

---

## Crop History — Profit/Loss Tracking

On your **Profile page** (`/profile`), there's a new **"My Crop History"**
section where you can log, for each year:
- Crop name grown
- Market price (₹ per quintal) at the time
- Whether it was a Profit or Loss
- The amount (₹)
- Optional notes

All saved records show in a table on your profile, and you can delete any
record with the 🗑️ icon.

**Admin visibility:** On the `/admin` page, there's now a second tab —
**"🌾 Crop History & Market Prices"** — showing every farmer's crop records
across all years, with the farmer's name/phone attached, so you (the admin)
can see what crop each farmer grew, what price it sold at, and whether they
profited or lost money.

---

## Edit Profile

On the Profile page, click **"✏️ Edit Profile"** to update any of your
details (name, email, age, education, address, land location, etc.) —
including your **password**. If you change your password here, it takes
effect immediately: your old password stops working and you must use the
new one to log in next time.

---

## Multi-Language Support (10 Languages)

The whole website — signup, login, OTP screens, dashboard, profile, forgot
password — can be displayed in any of these languages:

English, हिंदी (Hindi), తెలుగు (Telugu), தமிழ் (Tamil), ಕನ್ನಡ (Kannada),
മലയാളം (Malayalam), मराठी (Marathi), বাংলা (Bengali), ગુજરાતી (Gujarati),
ਪੰਜਾਬੀ (Punjabi)

- On the **Signup page**, there's a language dropdown at the top — pick
  your language and the whole signup form switches immediately. Your choice
  is saved with your account.
- After logging in, every page (Dashboard, Profile, Edit Profile, etc.)
  automatically shows in your saved language.
- You can change your language anytime — it's saved per-farmer in the
  database (`language` column).
- All translations live in `translations.py` — to add an 11th language,
  copy an existing language block in that file and translate the values.

---

## Database Schema

**farmers** table: id, farmer_name, email, aadhar, age, education, phone,
family_members, city, village, country, land_village, land_city,
password_hash, created_at

**farmers** table: id, farmer_name, email, aadhar, age, education, phone,
family_members, city, village, country, land_village, land_city,
password_hash (for secure login checks), password_encrypted (reversible,
viewable by admin only), language, created_at

**otp_store** table: phone, otp, expires_at (temporary, cleared after use —
also reused for password-reset OTPs with key prefix `reset:<farmer_id>`)

**crop_history** table: id, farmer_id, year, month, crop_name, market_price,
result_type (profit/loss), amount, harvest_date, notes, created_at

---

## File Changes Summary

| File | Change |
|---|---|
| `app.py` | Rewritten — added signup/login/OTP/session auth + DB |
| `templates/signup.html` | New — registration form |
| `templates/login.html` | New — login form |
| `templates/verify_otp.html` | New — OTP entry screen |
| `templates/profile.html` | New — farmer profile view |
| `templates/admin_login.html` | New — admin password gate |
| `templates/admin.html` | Updated — added Crop History tab, search bar, password reveal |
| `templates/forgot_password.html` | New — phone+email entry, choose OTP via phone/email (translated) |
| `templates/reset_password.html` | New — OTP entry + set new password (translated) |
| `templates/profile.html` | Updated — added "My Crop History" (with month/harvest date) + Edit Profile link |
| `templates/edit_profile.html` | New — update any farmer detail, including password |
| `translations.py` | New — all UI text in 10 Indian languages |
| `templates/index.html` | Updated — added top navbar with farmer name |
| `model.pkl`, `train_model.py`, `crop_recommendation.csv` | Unchanged |
