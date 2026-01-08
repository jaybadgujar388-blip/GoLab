from flask import Flask, render_template, request, redirect, session
import sqlite3, os
from functools import wraps

app = Flask(__name__)
app.secret_key = "secret123"

BASE_DIR = os.path.dirname(os.path.abspath(__file__))


def db():
    return sqlite3.connect(os.path.join(BASE_DIR, "database.db"))


# ================= AUTH DECORATOR =================
def login_required(f):
    @wraps(f)
    def wrapper(*args, **kwargs):
        if "username" not in session:
            return redirect("/")
        return f(*args, **kwargs)
    return wrapper


# ================= DATABASE SETUP =================
con = db()
cur = con.cursor()

cur.execute("""
    SELECT username, role
    FROM users
    WHERE TRIM(username)=?
      AND TRIM(password)=?
      AND role=?
""", (u.strip(), p.strip(), role))


cur.execute("""
CREATE TABLE IF NOT EXISTS labs (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    name TEXT,
    address TEXT
)
""")

cur.execute("""
CREATE TABLE IF NOT EXISTS tests (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    name TEXT UNIQUE
)
""")

cur.execute("""
CREATE TABLE IF NOT EXISTS lab_tests (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    lab_id INTEGER,
    test_id INTEGER,
    price INTEGER
)
""")

cur.execute("""
CREATE TABLE IF NOT EXISTS bookings (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    lab_id INTEGER,
    patient_name TEXT,
    phone TEXT,
    booking_date TEXT,
    tests TEXT,
    total_price INTEGER,
    username TEXT
)
""")

# Default users
cur.execute("INSERT OR IGNORE INTO users VALUES (NULL,'admin','admin','admin')")
cur.execute("INSERT OR IGNORE INTO users VALUES (NULL,'patient','1234','patient')")

# Master test list
TESTS = [
    "Complete Blood Count (CBC)", "Hemoglobin (Hb)", "WBC Count",
    "RBC Count", "Platelet Count", "Blood Sugar (Fasting)",
    "Blood Sugar (PP)", "HbA1c", "Lipid Profile",
    "Liver Function Test (LFT)", "Kidney Function Test (KFT)",
    "Thyroid Profile (T3 T4 TSH)", "Vitamin D", "Vitamin B12",
    "CRP", "ESR", "Uric Acid", "Creatinine", "Calcium",
    "Electrolytes", "Urine Routine", "Urine Culture",
    "Dengue Test", "Malaria Test", "Typhoid (Widal)"
]

for t in TESTS:
    cur.execute("INSERT OR IGNORE INTO tests(name) VALUES(?)", (t,))

con.commit()


# ================= LOGIN =================
@app.route("/", methods=["GET", "POST"])
def login():
    if request.method == "POST":
        u = request.form["username"]
        p = request.form["password"]
        role = request.form["role"]

        cur = db().cursor()
        cur.execute(
            "SELECT * FROM users WHERE username=? AND password=? AND role=?",
            (u, p, role)
        )
        user = cur.fetchone()

        if user:
            session["username"] = u
            session["role"] = role
            return redirect("/admin/home" if role == "admin" else "/patient/home")

        return render_template("login.html", error="Invalid credentials")

    return render_template("login.html")


# ================= REGISTER =================
@app.route("/register", methods=["GET", "POST"])
def register():
    if request.method == "POST":
        u = request.form["username"]
        p = request.form["password"]
        r = request.form["role"]

        try:
            con = db()
            cur = con.cursor()
            cur.execute(
                "INSERT INTO users(username,password,role) VALUES(?,?,?)",
                (u, p, r)
            )
            con.commit()
            return redirect("/")
        except:
            return render_template("register.html", error="Username already exists")

    return render_template("register.html")


# ================= DASHBOARDS =================
@app.route("/admin/home")
@login_required
def admin_home():
    if session.get("role") != "admin":
        return redirect("/")
    return render_template("admin_home.html")


@app.route("/patient/home")
@login_required
def patient_home():
    if session.get("role") != "patient":
        return redirect("/")
    return render_template("patient_home.html")


# ================= LAB LIST =================
@app.route("/labs")
@login_required
def labs():
    con = db()
    cur = con.cursor()

    cur.execute("SELECT * FROM labs")
    labs = cur.fetchall()

    data = []
    for lab in labs:
        cur.execute("""
            SELECT t.name, lt.price
            FROM lab_tests lt
            JOIN tests t ON t.id = lt.test_id
            WHERE lt.lab_id=?
        """, (lab[0],))

        tests = cur.fetchall()

        data.append({
            "id": lab[0],
            "name": lab[1],
            "address": lab[2],
            "tests": tests
        })

    return render_template("labs.html", labs=data)


# ================= ADD LAB =================
@app.route("/add_lab", methods=["GET", "POST"])
@login_required
def add_lab():
    if session.get("role") != "admin":
        return redirect("/")

    con = db()
    cur = con.cursor()

    cur.execute("SELECT * FROM tests")
    tests = cur.fetchall()

    if request.method == "POST":
        name = request.form["name"]
        address = request.form["address"]

        cur.execute("INSERT INTO labs(name,address) VALUES(?,?)", (name, address))
        lab_id = cur.lastrowid

        for t in tests:
            price = request.form.get(f"price_{t[0]}")
            if price:
                cur.execute(
                    "INSERT INTO lab_tests(lab_id,test_id,price) VALUES(?,?,?)",
                    (lab_id, t[0], int(price))
                )

        con.commit()
        return redirect("/labs")

    return render_template("add_lab.html", tests=tests)


# ================= BOOK TEST =================
@app.route("/book/<int:lab_id>", methods=["GET", "POST"])
@login_required
def book(lab_id):
    con = db()
    cur = con.cursor()

    cur.execute("SELECT * FROM labs WHERE id=?", (lab_id,))
    lab = cur.fetchone()

    cur.execute("""
        SELECT t.id, t.name, lt.price
        FROM lab_tests lt
        JOIN tests t ON t.id = lt.test_id
        WHERE lt.lab_id=?
    """, (lab_id,))
    tests = cur.fetchall()

    if request.method == "POST":
        patient = request.form["patient_name"]
        phone = request.form["phone"]
        date = request.form["booking_date"]
        selected = request.form.getlist("tests")

        total = 0
        chosen = []

        for t in tests:
            if str(t[0]) in selected:
                total += t[2]
                chosen.append(f"{t[1]} (₹{t[2]})")

        cur.execute("""
            INSERT INTO bookings
            (lab_id, patient_name, phone, booking_date, tests, total_price, username)
            VALUES (?,?,?,?,?,?,?)
        """, (lab_id, patient, phone, date, ", ".join(chosen), total, session["username"]))

        con.commit()
        return redirect("/bookings")

    return render_template("book.html", lab=lab, tests=tests)


# ================= BOOKINGS =================
@app.route("/bookings")
@login_required
def bookings():
    con = db()
    cur = con.cursor()

    cur.execute("""
        SELECT b.id, l.name, b.patient_name, b.phone,
               b.booking_date, b.tests, b.total_price
        FROM bookings b
        JOIN labs l ON l.id = b.lab_id
        ORDER BY b.id DESC
    """)

    data = cur.fetchall()
    return render_template("bookings.html", bookings=data)


# ================= LOGOUT =================
@app.route("/logout")
def logout():
    session.clear()
    return redirect("/")

# DEBUG: show users in DB
con = db()
cur = con.cursor()
print("USERS TABLE:")
for row in cur.execute("SELECT username, password, role FROM users"):
    print(row)
con.close()


if __name__ == "__main__":
    app.run(debug=True)
