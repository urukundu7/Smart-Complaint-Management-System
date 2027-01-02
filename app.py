from flask import Flask, render_template,request,redirect,url_for,session,flash
import sqlite3
import psycopg
import redis
import os
import random
import re
import secrets
from flask_wtf.csrf import generate_csrf, validate_csrf
from wtforms.validators import ValidationError
from flask_limiter import Limiter
from flask_limiter.util import get_remote_address
from werkzeug.security import generate_password_hash, check_password_hash
from werkzeug.utils import secure_filename
from datetime import datetime,timedelta
from reportlab.platypus import SimpleDocTemplate, Table
from reportlab.lib import colors
from openpyxl import Workbook
from openpyxl.styles import Font,PatternFill,Alignment
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

from dotenv import load_dotenv

load_dotenv()
import base64
import json
from email.mime.text import MIMEText

from google.oauth2.credentials import Credentials
from google.auth.transport.requests import Request
from google_auth_oauthlib.flow import InstalledAppFlow
from googleapiclient.discovery import build

app = Flask(__name__)
app.secret_key=os.getenv("SECRET_KEY")

@app.context_processor
def inject_csrf_token():
    return dict(csrf_token=generate_csrf)


app.config["SESSION_COOKIE_HTTPONLY"] = True
app.config["SESSION_COOKIE_SAMESITE"] = "Lax"
app.config["SESSION_COOKIE_SECURE"] = (
    os.getenv("SESSION_COOKIE_SECURE", "False").lower() == "true"
)

limiter = Limiter(
    get_remote_address,
    app=app,
    storage_uri=os.getenv("RATELIMIT_STORAGE_URI"),
    default_limits=[]
)

redis_url = os.getenv("RATELIMIT_STORAGE_URI")

redis_client = (
    redis.from_url(redis_url, decode_responses=True)
    if redis_url else None
)

# app.config["MAIL_SERVER"] = "smtp.gmail.com"
# app.config["MAIL_PORT"] = 587
# app.config["MAIL_USE_TLS"] = True
# app.config["MAIL_USERNAME"] = os.getenv("MAIL_USERNAME")
# app.config["MAIL_PASSWORD"] = os.getenv("MAIL_PASSWORD")
# app.config["MAIL_DEFAULT_SENDER"] = os.getenv("MAIL_USERNAME")

class PostgreSQLCursor:
    def __init__(self, cursor):
        self.cursor = cursor

    def execute(self, query, params=None):
        query = query.replace("LIMIT?", "LIMIT ?")
        query = query.replace("OFFSET?", "OFFSET ?")
        query = query.replace("?", "%s")

        if params is None:
            return self.cursor.execute(query)

        return self.cursor.execute(query, params)

    def __getattr__(self, name):
        return getattr(self.cursor, name)


class PostgreSQLConnection:
    def __init__(self, connection):
        self.connection = connection

    def cursor(self):
        return PostgreSQLCursor(self.connection.cursor())

    def commit(self):
        self.connection.commit()

    def close(self):
        self.connection.close()


def get_db_connection():
    database_url = os.getenv("DATABASE_URL")

    if not database_url:
        raise RuntimeError("DATABASE_URL not found in .env")

    connection = psycopg.connect(database_url)

    return PostgreSQLConnection(connection)

def create_database():
    conn = sqlite3.connect("scms.db")
    cursor = conn.cursor()

    cursor.execute("""
    CREATE TABLE IF NOT EXISTS users(
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        fullname TEXT,
        email TEXT,
        phone TEXT,
        password TEXT,
        role TEXT DEFAULT 'user',
        photo TEXT
    )
    """)

    cursor.execute("""
    CREATE TABLE IF NOT EXISTS registration_otps(
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    fullname TEXT,
    email TEXT UNIQUE,
    phone TEXT,
    password TEXT,
    otp_hash TEXT,
    expires_at TEXT
)
""")

    cursor.execute("""
CREATE TABLE IF NOT EXISTS complaints(
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    title TEXT,
    description TEXT,
    location TEXT,
    status TEXT,
    email TEXT,
    created_at TEXT,
    photo TEXT
)
""")

    conn.commit()
    conn.close()


@app.route('/')
def home():
    return render_template('index.html')

# @app.route('/login',methods=['GET','POST'])
# def login():
#     if request.method=='POST':
#         email = request.form['email']
#         password = request.form['password']
#         conn = sqlite3.connect("scms.db")
#         cursor = conn.cursor()

#         cursor.execute("SELECT * FROM users WHERE email=?", (email,))
#         user=cursor.fetchone()
#         if user and check_password_hash(user[4], password):
#            session['user'] = email
#            session['fullname']=user[1]
#            session['role']=user[5]
#            print("ROLE = ",session['role'])

#            if session['role'] == "admin":
#               return redirect(url_for('admin_dashboard'))
#            else:
#               return redirect(url_for('dashboard'))

#         else:
#            return render_template('login.html',error="Invalid Email or Password")
#     return render_template('login.html',error=None)


@app.route('/login', methods=['GET', 'POST'])
def login():
    if request.method == 'POST':
        try:
            validate_csrf(request.form.get('csrf_token'))
        except ValidationError:
            return render_template(
                'login.html',
                error="Invalid security token. Please refresh the page and try again."
            )

        email = request.form['email']
        password = request.form['password']

        conn = get_db_connection()
        cursor = conn.cursor()

        cursor.execute("SELECT * FROM users WHERE email=?", (email,))
        user = cursor.fetchone()

        if user:

            stored_password = user[4]

            # New hashed password
            if stored_password.startswith(("scrypt:", "pbkdf2:")):
                password_valid = check_password_hash(stored_password, password)

            # Old normal text password
            else:
                password_valid = (stored_password == password)

                # Convert old password into hash
                if password_valid:
                    hashed_password = generate_password_hash(password)

                    cursor.execute(
                        "UPDATE users SET password=? WHERE email=?",
                        (hashed_password, email)
                    )
                    conn.commit()

            if password_valid:
                if user[5] == "admin":
                     conn.close()
                     return redirect(url_for('admin_login'))

                session['user'] = email
                session['fullname'] = user[1]
                session['role'] = user[5]

                print("ROLE = ", session['role'])

                conn.close()

                if session['role'] == "admin":
                    return redirect(url_for('admin_dashboard'))
                else:
                    return redirect(url_for('dashboard'))

        conn.close()
        return render_template(
            'login.html',
            error="Invalid Email or Password"
        )

    return render_template('login.html', error=None)

# @app.route('/admin-login', methods=['GET', 'POST'])
# def admin_login():

#     if request.method == 'POST':

#         email = request.form['email']
#         password = request.form['password']

#         conn = sqlite3.connect("scms.db")
#         cursor = conn.cursor()

#         cursor.execute(
#             "SELECT * FROM users WHERE email=? AND password=? AND role='admin'",
#             (email, password)
#         )

#         admin = cursor.fetchone()
#         conn.close()

#         if admin:
#             session['user'] = email
#             session['fullname'] = admin[1]
#             session['role'] = admin[5]

#             return redirect(url_for('admin_dashboard'))

#         else:
#             return render_template(
#                 'admin_login.html',
#                 error="Invalid Admin Email or Password"
#             )

#     return render_template('admin_login.html', error=None)

@app.route('/admin-login', methods=['GET', 'POST'])
@limiter.limit("5 per minute", methods=["POST"])
def admin_login():

    if request.method == 'POST':

        try:
            validate_csrf(request.form.get('csrf_token'))
        except ValidationError:
            return render_template(
                'admin_login.html',
                error="Invalid security token. Please refresh the page."
            )

        email = request.form['email'].strip().lower()
        password = request.form['password']

        conn = get_db_connection()
        cursor = conn.cursor()

        cursor.execute(
            """SELECT id, fullname, email, phone, password, role
               FROM users
               WHERE LOWER(email)=?""",
            (email,)
        )

        admin = cursor.fetchone()
        conn.close()

        if admin and check_password_hash(admin[4], password):

            if admin[5] == "admin":

                otp = str(secrets.randbelow(900000) + 100000)

                session.clear()

                # Store OTP details in Valkey
                otp_key = f"admin_otp:{secrets.token_urlsafe(32)}"

                try:
                    redis_client.hset(
                        otp_key,
                        mapping={
                            "admin_id": str(admin[0]),
                            "otp_hash": generate_password_hash(otp),
                            "attempts": "0"
                        }
                    )

                    redis_client.expire(otp_key, 300)

                except Exception as e:
                    print("ADMIN OTP STORAGE ERROR:", repr(e))

                    return render_template(
                        'admin_login.html',
                        error="Security storage unavailable. Please try again."
                    )

                session['pending_admin_otp_key'] = otp_key

                try:
                    send_admin_otp(admin[2], otp)

                except Exception as e:
                    print("ADMIN OTP ERROR:", repr(e))

                    redis_client.delete(otp_key)
                    session.clear()

                    return render_template(
                        'admin_login.html',
                        error="Unable to send OTP. Please try again."
                    )

                return redirect(url_for('verify_admin_otp'))

            else:
                return render_template(
                    'admin_login.html',
                    error="This account does not have Admin access."
                )

        return render_template(
            'admin_login.html',
            error="Invalid Admin Email or Password"
        )

    return render_template('admin_login.html', error=None)


def is_valid_email(email):

    pattern = r'^[a-zA-Z0-9._%+-]+@[a-zA-Z0-9.-]+\.[a-zA-Z]{2,}$'

    return re.fullmatch(pattern, email) is not None

def send_registration_otp(email, otp):

    SCOPES = ["https://www.googleapis.com/auth/gmail.send"]

    token_json = os.getenv("GMAIL_TOKEN_JSON")

    if token_json:
        creds = Credentials.from_authorized_user_info(
        json.loads(token_json),
        SCOPES
    )
    else:
        creds = Credentials.from_authorized_user_file(
        "token.json",
        SCOPES
    )

    if creds.expired and creds.refresh_token:
        creds.refresh(Request())

    if not creds.valid:
        raise Exception("Gmail authorization is invalid.")

    service = build("gmail", "v1", credentials=creds)

    body = f"""
Hello,

Your Smart CMS registration verification OTP is:

{otp}

This OTP is valid for 5 minutes.

Please do not share this OTP with anyone.

Thank you,
Smart CMS Team
"""

    msg = MIMEText(body)
    msg["to"] = email
    msg["subject"] = "Smart CMS - Email Verification OTP"

    raw_message = base64.urlsafe_b64encode(
        msg.as_bytes()
    ).decode()

    service.users().messages().send(
        userId="me",
        body={"raw": raw_message}
    ).execute()

def send_admin_otp(email, otp):

    SCOPES = ["https://www.googleapis.com/auth/gmail.send"]

    token_json = os.getenv("GMAIL_TOKEN_JSON")

    if token_json:
        creds = Credentials.from_authorized_user_info(
            json.loads(token_json),
            SCOPES
        )
    else:
        creds = Credentials.from_authorized_user_file(
            "token.json",
            SCOPES
        )

    if creds.expired and creds.refresh_token:
        creds.refresh(Request())

    if not creds.valid:
        raise Exception("Gmail authorization is invalid.")

    service = build("gmail", "v1", credentials=creds)

    body = f"""
Hello Admin,

Your Smart CMS Admin Login OTP is:

{otp}

This OTP is valid for 5 minutes.

Please do not share this OTP with anyone.

Thank you,
Smart CMS Team
"""

    msg = MIMEText(body)
    msg["to"] = email
    msg["subject"] = "Smart CMS - Admin Login Verification OTP"

    raw_message = base64.urlsafe_b64encode(
        msg.as_bytes()
    ).decode()

    service.users().messages().send(
        userId="me",
        body={"raw": raw_message}
    ).execute()

@app.route('/verify-admin-otp', methods=['GET', 'POST'])
def verify_admin_otp():

    otp_key = session.get('pending_admin_otp_key')

    if not otp_key:
        return redirect(url_for('admin_login'))

    try:
        otp_data = redis_client.hgetall(otp_key)

    except Exception as e:
        print("ADMIN OTP STORAGE ERROR:", repr(e))
        session.clear()

        return redirect(url_for('admin_login'))

    if not otp_data:
        session.clear()
        return redirect(url_for('admin_login'))

    if request.method == 'POST':

        try:
            validate_csrf(request.form.get('csrf_token'))
        except ValidationError:
            return render_template(
                'verify_admin_otp.html',
                error="Invalid security token. Please refresh the page."
            )

        entered_otp = request.form.get('otp', '').strip()

        attempts = int(otp_data.get('attempts', 0))
        otp_hash = otp_data.get('otp_hash', '')

        if not entered_otp.isdigit() or len(entered_otp) != 6:

            attempts = redis_client.hincrby(otp_key, 'attempts', 1)

            if attempts >= 5:
                redis_client.delete(otp_key)
                session.clear()

                return redirect(url_for('admin_login'))

            return render_template(
                'verify_admin_otp.html',
                error="Please enter a valid 6-digit OTP."
            )

        if not check_password_hash(otp_hash, entered_otp):

            attempts = redis_client.hincrby(otp_key, 'attempts', 1)

            if attempts >= 5:
                redis_client.delete(otp_key)
                session.clear()

                return redirect(url_for('admin_login'))

            return render_template(
                'verify_admin_otp.html',
                error="Invalid OTP. Please try again."
            )

        admin_id = otp_data.get('admin_id')

        conn = get_db_connection()
        cursor = conn.cursor()

        cursor.execute(
            "SELECT fullname, email, role FROM users WHERE id=?",
            (admin_id,)
        )

        admin = cursor.fetchone()
        conn.close()

        if not admin or admin[2] != 'admin':
            redis_client.delete(otp_key)
            session.clear()

            return redirect(url_for('admin_login'))

        redis_client.delete(otp_key)

        session.clear()
        session['user'] = admin[1]
        session['fullname'] = admin[0]
        session['role'] = 'admin'

        return redirect(url_for('admin_dashboard'))

    return render_template('verify_admin_otp.html')

def generate_registration_otp():

    otp = str(secrets.randbelow(900000) + 100000)

    return otp

def save_registration_otp(fullname, email, phone, password, otp):

    otp_hash = generate_password_hash(otp)

    expires_at = datetime.now() + timedelta(minutes=5)

    conn = get_db_connection()
    cursor = conn.cursor()

    cursor.execute("""
    INSERT INTO registration_otps
    (fullname, email, phone, password, otp_hash, expires_at)
    VALUES (?, ?, ?, ?, ?, ?)
    ON CONFLICT (email)
    DO UPDATE SET
        fullname = EXCLUDED.fullname,
        phone = EXCLUDED.phone,
        password = EXCLUDED.password,
        otp_hash = EXCLUDED.otp_hash,
        expires_at = EXCLUDED.expires_at
""", (
    fullname,
    email,
    phone,
    password,
    otp_hash,
    expires_at.isoformat()
))

    conn.commit()
    conn.close()

# @app.route('/register', methods=['GET', 'POST'])
# def register():

#     if request.method == 'POST':

#         fullname = request.form['fullname'].strip()
#         email = request.form['email'].strip().lower()
#         phone = request.form['phone'].strip()

#         if not is_valid_email(email):
#              return "Invalid email format. Please enter a valid email address."
#         password = generate_password_hash(request.form['password'])

#         role = "user"
#         conn = sqlite3.connect("scms.db")
#         cursor = conn.cursor()

#         cursor.execute(
#         "SELECT id FROM users WHERE LOWER(email) = ?",
#          (email,)
#          )

#         existing_user = cursor.fetchone()

#         if existing_user:
#             conn.close()
#             flash("This email is already registered. Please login.","error")
#             return render_template("register.html")
#             conn.close()

#         if email == "adminscms39944042@gmail.com" and password == "399440428900":
#             role = "admin"

#         conn = sqlite3.connect("scms.db")
#         cursor = conn.cursor()

#         cursor.execute("""
#         INSERT INTO users(fullname, email, phone, password, role)
#         VALUES (?, ?, ?, ?, ?)
#         """, (fullname, email, phone, password, role))

#         conn.commit()
#         conn.close()

#         return redirect(url_for('login', registered='success'))

#     return render_template('register.html')

@app.route('/register', methods=['GET', 'POST'])
def register():

    if request.method == 'POST':
        try:
            validate_csrf(request.form.get('csrf_token'))
        except ValidationError:
            return render_template(
                'register.html',
                error="Invalid security token. Please refresh the page and try again."
            )

        fullname = request.form['fullname'].strip()
        email = request.form['email'].strip().lower()
        phone = request.form['phone'].strip()
        password = request.form['password']
        confirm_password = request.form['confirm_password']

        # Email validation
        if not is_valid_email(email):
            flash("Invalid email format.", "error")
            return render_template("register.html")

        # Phone validation
        if not re.fullmatch(r'(\+91[\s-]?)?[6-9][0-9]{9}', phone):
            flash("Please enter a valid Indian phone number.", "error")
            return render_template("register.html")

        # Password validation
        if len(password) < 8:
            flash("Password must contain at least 8 characters.", "error")
            return render_template("register.html")

        if password != confirm_password:
            flash("Passwords do not match.", "error")
            return render_template("register.html")

        # Check duplicate email
        conn = get_db_connection()
        cursor = conn.cursor()

        cursor.execute(
            "SELECT id FROM users WHERE LOWER(email) = ?",
            (email,)
        )

        existing_user = cursor.fetchone()
        conn.close()

        if existing_user:
            flash("This email is already registered. Please login.", "error")
            return render_template("register.html")

        # Generate and save OTP
        password_hash = generate_password_hash(password)
        otp = generate_registration_otp()

        save_registration_otp(
            fullname,
            email,
            phone,
            password_hash,
            otp
        )

        # Send OTP email
        try:
            send_registration_otp(email, otp)

        except Exception as e:
            print("OTP EMAIL ERROR:", repr(e))
            flash("Unable to send OTP. Please check your email and try again.", "error")
            return render_template("register.html")

        session['registration_email'] = email

        session['registration_expiry'] = (
        datetime.now() + timedelta(minutes=5)
        ).timestamp()

        session['registration_resend_count'] = 0
        session['registration_last_resend'] = 0

        return redirect(url_for('verify_registration_otp'))

    return render_template('register.html')


@app.route('/resend-registration-otp', methods=['POST'])
def resend_registration_otp():

    email = session.get('registration_email')

    if not email:
        flash("Please start registration again.", "error")
        return redirect(url_for('register'))

    resend_count = session.get('registration_resend_count', 0)

    # Maximum 3 resend attempts
    if resend_count >= 3:
        return render_template(
            'verify_registration_otp.html',
            error="Maximum resend attempts reached. Please register again."
        )

    # 30-second cooldown
    current_time = datetime.now().timestamp()
    last_resend = session.get('registration_last_resend', 0)

    if current_time - last_resend < 30:
        return render_template(
            'verify_registration_otp.html',
            error="Please wait 30 seconds before requesting another OTP."
        )

    conn = get_db_connection()
    cursor = conn.cursor()

    cursor.execute(
    "SELECT expires_at FROM registration_otps WHERE email = ?",
    (email,)
    )
    pending_user = cursor.fetchone()

    current_expiry = datetime.fromisoformat(pending_user[0])

    if not pending_user:
       conn.close()
       session.pop('registration_email', None)
       return redirect(url_for('register'))

    current_expiry = datetime.fromisoformat(pending_user[0])

    if datetime.now() < current_expiry:
        conn.close()
        return render_template(
        'verify_registration_otp.html',
        error="Your current OTP is still valid. Please wait until it expires."
    )

    # Generate new OTP
    otp = generate_registration_otp()
    otp_hash = generate_password_hash(otp)

    new_expiry = datetime.now() + timedelta(minutes=5)

    try:
        send_registration_otp(email, otp)

        cursor.execute("""
            UPDATE registration_otps
            SET otp_hash = ?, expires_at = ?
            WHERE email = ?
        """, (otp_hash, new_expiry.isoformat(), email))

        conn.commit()

    except Exception:
        conn.close()
        return render_template(
            'verify_registration_otp.html',
            error="Unable to send OTP. Please try again."
        )

    conn.close()

    session['registration_expiry'] = new_expiry.timestamp()
    session['registration_resend_count'] = resend_count + 1
    session['registration_last_resend'] = current_time

    return redirect(url_for('verify_registration_otp'))


@app.route('/verify-registration-otp', methods=['GET', 'POST'])
def verify_registration_otp():

    email = session.get('registration_email')

    if not email:
        flash("Please start registration again.", "error")
        return redirect(url_for('register'))

    if request.method == 'POST':

        entered_otp = request.form.get('otp', '').strip()

        conn = get_db_connection()
        cursor = conn.cursor()

        cursor.execute("""
            SELECT fullname, email, phone, password, otp_hash, expires_at
            FROM registration_otps
            WHERE email = ?
        """, (email,))

        pending_user = cursor.fetchone()

        if not pending_user:
            conn.close()
            flash("OTP details not found. Please register again.", "error")
            session.pop('registration_email', None)
            return redirect(url_for('register'))

        fullname, email, phone, password, otp_hash, expires_at = pending_user

        # Check OTP expiry
        expiry_time = datetime.fromisoformat(expires_at)

        # if datetime.now() > expiry_time:
        #     cursor.execute(
        #         "DELETE FROM registration_otps WHERE email = ?",
        #         (email,)
        #     )
        #     conn.commit()
        #     conn.close()

        #     session.pop('registration_email', None)

        #     return render_template(
        #         'verify_registration_otp.html',
        #         error="OTP expired. Please register again."
        #     )

        if datetime.now() > expiry_time:
            conn.close()
            return render_template(
        'verify_registration_otp.html',
        error="OTP expired. Please click Resend OTP."
    )

        # Verify OTP
        if not check_password_hash(otp_hash, entered_otp):
            conn.close()

            return render_template(
                'verify_registration_otp.html',
                error="Invalid OTP. Please try again."
            )

        # Check duplicate email again
        cursor.execute(
            "SELECT id FROM users WHERE LOWER(email) = ?",
            (email,)
        )

        if cursor.fetchone():
            cursor.execute(
                "DELETE FROM registration_otps WHERE email = ?",
                (email,)
            )
            conn.commit()
            conn.close()

            session.pop('registration_email', None)

            flash("This email is already registered. Please login.", "error")
            return redirect(url_for('register'))

        # Create account only after OTP verification

        # cursor.execute("""
        #     INSERT INTO users(fullname, email, phone, password, role)
        #     VALUES (?, ?, ?, ?, ?)
        # """, (fullname, email, phone, password, "user"))

        # Assign role based on registered email

        if email.lower() == "adminscms39944042@gmail.com":
            role = "admin"
        else:
            role = "user"

        # Create account only after OTP verification
        cursor.execute("""
            INSERT INTO users(fullname, email, phone, password, role)
            VALUES (?, ?, ?, ?, ?)
        """, (fullname, email, phone, password, role))

        cursor.execute(
            "DELETE FROM registration_otps WHERE email = ?",
            (email,)
        )

        conn.commit()
        conn.close()

        session.pop('registration_email', None)

        return redirect(url_for('login', registered='success'))

    return render_template('verify_registration_otp.html')


@app.route('/dashboard')
def dashboard():

    if 'user' not in session:
        return redirect(url_for('login'))
    if session['role']=='admin':
        return redirect(url_for('admin_dashboard'))

    search=request.args.get("search",'')
    status=request.args.get('status','')

    conn = get_db_connection()
    cursor = conn.cursor()

    # Total Complaints
    cursor.execute("SELECT COUNT(*) FROM complaints")
    total = cursor.fetchone()[0]

    # Pending Complaints
    cursor.execute("SELECT COUNT(*) FROM complaints WHERE status='Pending'")
    pending = cursor.fetchone()[0]

    # In Progress Complaints
    cursor.execute("SELECT COUNT(*) FROM complaints WHERE status='In Progress'")
    progress = cursor.fetchone()[0]

    # Resolved Complaints
    cursor.execute("SELECT COUNT(*) FROM complaints WHERE status='Resolved'")
    resolved = cursor.fetchone()[0]

    # Complaint List
    if search and status:
       cursor.execute("""
    SELECT id, title, description, status, created_at,email
    FROM complaints
    WHERE title LIKE ? AND status = ?
    """, ('%' + search + '%', status))

    elif search:
       cursor.execute("""
    SELECT id, title, description, status, created_at,email
    FROM complaints
    WHERE title LIKE ?
    """, ('%' + search + '%',))

    elif status:
      cursor.execute("""
    SELECT id, title, description, status, created_at,email
    FROM complaints
    WHERE status = ?
    """, (status,))

    else:
      cursor.execute("""
    SELECT id, title, description, status, created_at, photo, email
    FROM complaints
    ORDER BY id DESC
    """)

    complaints = cursor.fetchall()
    for complaint in complaints:
        print(complaint)

    conn.close()

    return render_template(
        'dashboard.html',
        complaints=complaints,
        total=total,
        pending=pending,
        progress=progress,
        resolved=resolved
    )

@app.route('/profile')
def profile():
    conn = get_db_connection()
    cursor = conn.cursor()

    cursor.execute("SELECT fullname, email, phone,photo FROM users WHERE email=?", (session['user'],))
    user = cursor.fetchone()

    conn.close()
    return render_template('profile.html',user=user)

@app.route('/my-complaints')
def my_complaints():
    conn = get_db_connection()
    cursor=conn.cursor()
    cursor.execute("""
    SELECT id, title, description, status, created_at
    FROM complaints
    WHERE email=?

    """,(session['user'],))
    complaints=cursor.fetchall()
    conn.close()
    return render_template('my_complaints.html',complaints=complaints)

@app.route('/edit-profile',methods=['GET','POST'])
def edit_profile():

    if request.method =='POST':
        fullname=request.form['fullname']
        email=request.form['email']
        phone=request.form['phone']
        photo=request.files['photo']

        filename = ""

        if photo and photo.filename:
           upload_folder = os.path.join(app.root_path, "static", "uploads")

           os.makedirs(upload_folder, exist_ok=True)

           filename = secure_filename(photo.filename)

           photo.save(os.path.join(upload_folder, filename))
           conn = get_db_connection()
           cursor = conn.cursor()
           cursor.execute("""
           UPDATE users
           SET fullname=?, email=?, phone=?,photo=?
           WHERE email=?
           """, (fullname, email, phone,filename,session['user']))
           conn.commit()
           conn.close()
           return redirect(url_for('profile'))
    conn=get_db_connection()
    cursor=conn.cursor()

    cursor.execute(
    "SELECT fullname, email, phone FROM users WHERE email=?",
    (session['user'],)
    )

    user = cursor.fetchone()

    conn.close()
    return render_template('edit_profile.html',user=user)

@app.route('/delete/<int:id>')
def delete(id):

    if 'user' not in session:
        return redirect(url_for('login'))

    conn = get_db_connection()
    cursor = conn.cursor()

    if session.get('role') == "admin":
        cursor.execute("DELETE FROM complaints WHERE id=?", (id,))
    else:
        cursor.execute(
            "DELETE FROM complaints WHERE id=? AND email=?",
            (id, session['user'])
        )

    conn.commit()
    conn.close()

    if session.get('role') == "admin":
        return redirect('/admin-dashboard')
    else:
        return redirect('/dashboard')

@app.route('/logout')
def logout():
    session.clear()
    return redirect(url_for('login'))

@app.route('/change-password', methods=['GET', 'POST'])
def change_password():

    if 'user' not in session:
        return redirect(url_for('login'))

    if request.method == 'POST':

        current_password = request.form['current_password']
        new_password = request.form['new_password']
        confirm_password = request.form['confirm_password']

        if new_password != confirm_password:
            return "New Password and Confirm Password do not match"

        conn = get_db_connection()
        cursor = conn.cursor()

        cursor.execute(
            "SELECT password FROM users WHERE email=?",
            (session['user'],)
        )

        user = cursor.fetchone()

        if user[0] != current_password:
            conn.close()
            return "Current Password is incorrect"

        cursor.execute(
            "UPDATE users SET password=? WHERE email=?",
            (new_password, session['user'])
        )

        conn.commit()
        conn.close()

        return "Password Changed Successfully"

    return render_template('change_password.html')

# @app.route('/forgot-password', methods=['GET', 'POST'])
# def forgot_password():

#     if request.method == 'POST':
#         return "Working"

#     return render_template('forgot_password.html')

@app.route('/forgot-password', methods=['GET', 'POST'])
def forgot_password():

    if request.method == 'POST':

        email = request.form['email']

        conn = get_db_connection()
        cursor = conn.cursor()

        cursor.execute(
            "SELECT * FROM users WHERE email=?",
            (email,)
        )

        user = cursor.fetchone()
        conn.close()

        if user:

            otp = random.randint(100000, 999999)

            session['reset_otp'] = str(otp)
            session['reset_email'] = email

            SCOPES = ["https://www.googleapis.com/auth/gmail.send"]

            token_json = os.getenv("GMAIL_TOKEN_JSON")

            if token_json:
                creds = Credentials.from_authorized_user_info(
                    json.loads(token_json),
                    SCOPES
                )
            else:
                creds = Credentials.from_authorized_user_file(
                    "token.json",
                    SCOPES
                )

            if creds.expired and creds.refresh_token:
                creds.refresh(Request())

            if not creds.valid:
                raise Exception("Gmail authorization is invalid.")

            msg = MIMEText(f"""
Hello,

Your Password Reset OTP is:

{otp}

This OTP is valid for 5 minutes.

Please do not share this OTP with anyone.

Thank you,
Smart CMS
""")

            msg["to"] = email
            msg["subject"] = "Password Reset OTP"

            raw_message = base64.urlsafe_b64encode(
                msg.as_bytes()
            ).decode()

            service = build(
                "gmail",
                "v1",
                credentials=creds
            )

            service.users().messages().send(
                userId="me",
                body={"raw": raw_message}
            ).execute()

            return redirect(url_for('verify_otp'))

        return "Email Not Found"

    return render_template('forgot_password.html')

@app.route('/verify-otp', methods=['GET', 'POST'])
def verify_otp():

    if request.method == 'POST':

        otp = request.form['otp']
        print("Enter OTP=",otp)
        print("Saved OTP=",session.get('reset_otp'))

        if otp == session.get('reset_otp'):
            return redirect(url_for('reset_password',email=session['reset_email']))
        else:
            return render_template(
                'verify_otp.html',
                error="Invalid OTP"
            )

    return render_template(
        'verify_otp.html',
        error=None
    )

@app.route('/reset-password/<email>', methods=['GET', 'POST'])
def reset_password(email):

    if request.method == 'POST':

        new_password = request.form['new_password']
        confirm_password = request.form['confirm_password']

        if new_password != confirm_password:
            return "New Password and Confirm Password do not match"

        conn = get_db_connection()
        cursor = conn.cursor()

        cursor.execute(
            "UPDATE users SET password=? WHERE email=?",
            (new_password, email)
        )

        conn.commit()
        conn.close()

        from flask import redirect,url_for

        flash("Password Reset Successfully Please Login.")

        return redirect(url_for('login'))

    return render_template(
        'reset_password.html',
        email=email
    )

@app.route('/export-pdf')
def export_pdf():

    if session.get('role') != 'admin':
        return redirect(url_for('login'))
    conn = get_db_connection()
    cursor = conn.cursor()

    cursor.execute("""
    SELECT id, title, location, status, created_at
    FROM complaints
    """)

    complaints = cursor.fetchall()

    conn.close()

    pdf = SimpleDocTemplate("complaints_report.pdf")

    data = [
     ["ID", "Title", "Location", "Status", "Date"]
]
    for complaint in complaints:
      data.append(list(complaint))

      table = Table(data)

      from reportlab.platypus import TableStyle

    table.setStyle(TableStyle([
    ('BACKGROUND', (0, 0), (-1, 0), colors.blue),
    ('TEXTCOLOR', (0, 0), (-1, 0), colors.white),
    ('GRID', (0, 0), (-1, -1), 1, colors.black),
    ('ALIGN', (0, 0), (-1, -1), 'CENTER'),
    ('BOTTOMPADDING', (0, 0), (-1, 0), 10),
     ]))

    pdf.build([table])

    return "PDF Created Successfully"

@app.route('/export-excel')
def export_excel():

    if session.get('role') != 'admin':
        return redirect(url_for('login'))

    conn = get_db_connection()
    cursor = conn.cursor()

    cursor.execute("""
    SELECT id, title, location, status, created_at
    FROM complaints
    """)

    complaints = cursor.fetchall()

    conn.close()

    workbook = Workbook()
    sheet = workbook.active
    sheet.title = "Complaints Report"

    sheet["A1"] = "Smart CMS - Complaints Report"
    sheet.merge_cells("A1:E1")

    sheet["A1"].font = Font(
    bold=True,
    size=16,
    color="FFFFFF"
    )

    sheet["A1"].fill = PatternFill(
    start_color="1E3A8A",
    end_color="1E3A8A",
    fill_type="solid"
    )

    sheet["A1"].alignment = Alignment(horizontal="center")

    sheet["A2"] = "ID"
    sheet["B2"] = "Title"
    sheet["C2"] = "Location"
    sheet["D2"] = "Status"
    sheet["E2"] = "Date"

    header_fill = PatternFill(
    start_color="2563EB",
    end_color="2563EB",
    fill_type="solid"
    )

    header_font = Font(
    bold=True,
    color="FFFFFF"
    )

    header_alignment = Alignment(
    horizontal="center"
    )

    for cell in sheet[2]:
       cell.fill = header_fill
       cell.font = header_font
       cell.alignment = header_alignment

    row = 3

    for complaint in complaints:
       sheet.cell(row=row, column=1).value = complaint[0]
       sheet.cell(row=row, column=2).value = complaint[1]
       sheet.cell(row=row, column=3).value = complaint[2]
       sheet.cell(row=row, column=4).value = complaint[3]
       sheet.cell(row=row, column=5).value = complaint[4]

       sheet.cell(row=row, column=1).alignment = Alignment(horizontal="center")
       sheet.cell(row=row, column=2).alignment = Alignment(horizontal="center")
       sheet.cell(row=row, column=3).alignment = Alignment(horizontal="center")
       sheet.cell(row=row, column=4).alignment = Alignment(horizontal="center")
       sheet.cell(row=row, column=5).alignment = Alignment(horizontal="center")

       row += 1

       sheet.column_dimensions["A"].width = 10
       sheet.column_dimensions["B"].width = 25
       sheet.column_dimensions["C"].width = 20
       sheet.column_dimensions["D"].width = 18
       sheet.column_dimensions["E"].width = 22

    workbook.save("complaints_report.xlsx")

    return "Excel File Created Successfully"

@app.route('/delete-user/<int:id>')
def delete_user(id):

    if session.get('role') != 'admin':
        return redirect(url_for('login'))

    conn = get_db_connection()
    cursor = conn.cursor()

    cursor.execute("DELETE FROM users WHERE id=?", (id,))

    conn.commit()
    conn.close()

    return redirect(url_for('users'))

@app.route('/users')
def users():

    if session.get('role') != 'admin':
       return redirect(url_for('login'))

    conn = get_db_connection()
    cursor = conn.cursor()
    search=request.args.get("search","")

    if search:
       cursor.execute("""
    SELECT id, fullname, email, phone, role
    FROM users
    WHERE fullname LIKE ? OR email LIKE ?
    """, ('%' + search + '%', '%' + search + '%'))
    else:
       cursor.execute("""
    SELECT id, fullname, email, phone, role
    FROM users
    """)

    users = cursor.fetchall()
    total_users=len(users)

    conn.close()

    return render_template("users.html", users=users, total_users=total_users)

@app.route('/complaints')
def complaints():

    if 'user' not in session:
        return redirect(url_for('login'))

    if session['role'] != 'admin':
        return redirect(url_for('dashboard'))

    conn = get_db_connection()
    cursor = conn.cursor()

    cursor.execute("""
    SELECT id, title, description, location, status, created_at, photo
    FROM complaints
    ORDER BY id DESC
    """)

    complaints = cursor.fetchall()

    conn.close()

    return render_template(
        "complaints.html",
        complaints=complaints
    )

@app.route('/admin-dashboard')
def admin_dashboard():


    if session.get('role') != 'admin':
       return redirect(url_for('login'))

    conn = get_db_connection()

    page = request.args.get('page', 1, type=int)
    per_page = 10
    offset = (page - 1) * per_page

    search=request.args.get("search")
    status=request.args.get("status")
    complaint_id = request.args.get("complaint_id")
    cursor = conn.cursor()

    # Total Users
    cursor.execute("SELECT COUNT(*) FROM users")
    total_users = cursor.fetchone()[0]

    # Total Complaints
    cursor.execute("SELECT COUNT(*) FROM complaints")
    total_complaints = cursor.fetchone()[0]

    # Pending Complaints
    cursor.execute("SELECT COUNT(*) FROM complaints WHERE status='Pending'")
    pending = cursor.fetchone()[0]

    # In Progress Complaints
    cursor.execute("SELECT COUNT(*) FROM complaints WHERE status='In Progress'")
    in_progress = cursor.fetchone()[0]

    # Resolved Complaints
    cursor.execute("SELECT COUNT(*) FROM complaints WHERE status='Resolved'")
    resolved = cursor.fetchone()[0]

    if complaint_id:
       cursor.execute("""
    SELECT id, title, status, created_at, photo
    FROM complaints
    WHERE id=?
    """, (complaint_id,))

    elif search and status:
       cursor.execute("""
    SELECT id, title, status, created_at,photo
    FROM complaints
    WHERE title LIKE ? AND status=?
    ORDER BY id DESC
    """, ('%' + search + '%', status))

    elif search:
      cursor.execute("""
      SELECT id, title, status, created_at,photo
      FROM complaints
      WHERE title LIKE ?
      ORDER BY id DESC
      """, ('%' + search + '%',))

    elif status:
        cursor.execute("""
    SELECT id, title, status, created_at,photo
    FROM complaints
    WHERE status=?
    ORDER BY id DESC
    """, (status,))

    else:
       cursor.execute("""
    SELECT id, title, status, created_at,photo
    FROM complaints
    ORDER BY id DESC
    LIMIT? OFFSET?
    """,(per_page,offset))

    complaints = cursor.fetchall()

    cursor.execute("SELECT COUNT(*) FROM complaints")
    total_complaints = cursor.fetchone()[0]

    total_pages = (total_complaints + per_page - 1) // per_page

    plt.figure(figsize=(5, 4))

    bars=plt.bar(
    ["Pending", "In Progress", "Resolved"],
    [pending, in_progress, resolved],
    color=["orange", "blue", "green"],
    width=0.4
    )

    plt.title("Complaint Status Overview")
    plt.ylim(0, max(pending, in_progress, resolved) + 2)
    plt.grid(axis="y", linestyle="--", alpha=0.4)
    for bar in bars:
        height = bar.get_height()
        plt.text(
        bar.get_x() + bar.get_width() / 2,
        height,
        str(int(height)),
        ha="center",
        va="bottom",
        fontsize=10,
        fontweight="bold"
    )

    plt.savefig("static/chart.png",dpi=300,bbox_inches="tight")
    plt.close('all')

    conn.close()

    return render_template(
        "admin_dashboard.html",
        total_users=total_users,
        total_complaints=total_complaints,
        pending=pending,
        resolved=resolved,
        complaints=complaints,

        page=page,
        total_pages=total_pages
    )

@app.route('/admin-profile')
def admin_profile():

    if session.get('role') != 'admin':
       return redirect(url_for('login'))

    return render_template('admin_profile.html')

@app.route('/edit/<int:id>', methods=['GET', 'POST'])
def edit(id):
    conn = get_db_connection()
    cursor = conn.cursor()

    cursor.execute("SELECT title, description FROM complaints WHERE id=? AND email=?", (id,session['user']))
    complaint = cursor.fetchone()
    if complaint is None:
        conn.close()
        return "Access Denied"
    if request.method == 'POST':
        title = request.form['title']
        description = request.form['description']
        cursor.execute("""
        UPDATE complaints
        SET title=?, description=?
        WHERE id=?
        """, (title, description, id))
        conn.commit()
        conn.close()

        return redirect('/dashboard')
    conn.close()
    return render_template('edit.html',complaint=complaint)

@app.route('/status/<int:id>', methods=['POST'])
def update_status(id):

    if session.get('role') != 'admin':
       return redirect(url_for('login'))

    status = request.form.get('status')

    if status not in ['Pending', 'In Progress', 'Resolved']:
        return redirect(request.referrer or url_for('dashboard'))

    conn = get_db_connection()
    cursor = conn.cursor()

    cursor.execute(
        "SELECT email, title FROM complaints WHERE id=?",
        (id,)
    )

    user = cursor.fetchone()

    if user is None:
        conn.close()
        return redirect(request.referrer or url_for('dashboard'))

    cursor.execute(
        "UPDATE complaints SET status=? WHERE id=?",
        (status, id)
    )

    conn.commit()
    conn.close()

    SCOPES = ["https://www.googleapis.com/auth/gmail.send"]

    token_json = os.getenv("GMAIL_TOKEN_JSON")

    if token_json:
        creds = Credentials.from_authorized_user_info(
            json.loads(token_json),
            SCOPES
        )
    else:
        creds = Credentials.from_authorized_user_file(
            "token.json",
            SCOPES
        )

    if creds.expired and creds.refresh_token:
        creds.refresh(Request())

    if not creds.valid:
        raise Exception("Gmail authorization is invalid.")

    msg = MIMEText(f"""
Hello,

Your complaint status has been successfully updated.

Complaint Details:

Complaint ID: {id}
Complaint Title: {user[1]}
Updated Status: {status}

Please log in to your Smart CMS account to view your complaint details.

Thank you for using Smart CMS.

Best Regards,
Smart CMS
""")

    msg["to"] = user[0]
    msg["subject"] = "Complaint Status Update - Smart CMS"

    raw_message = base64.urlsafe_b64encode(
        msg.as_bytes()
    ).decode()

    service = build(
        "gmail",
        "v1",
        credentials=creds
    )

    service.users().messages().send(
        userId="me",
        body={"raw": raw_message}
    ).execute()

    return redirect(request.referrer or url_for('dashboard'))
@app.route('/complaint', methods=['GET','POST'])
def complaint():
    if request.method=='POST':
        title = request.form['title']
        description = request.form['description']
        location = request.form['location']
        photo=request.files['photo']

        filename = ""
        if photo and photo.filename:
          filename = secure_filename(photo.filename)
          upload_folder = os.path.join(app.root_path, "static", "uploads")
          os.makedirs(upload_folder, exist_ok=True)
          photo.save(os.path.join(upload_folder, filename))

        email=session['user']
        created_at = datetime.now().strftime("%d-%m-%Y %H:%M")

        print("Title:", title)
        print("Description:", description)
        conn = get_db_connection()
        cursor = conn.cursor()

        cursor.execute("""
        INSERT INTO complaints (title, description,location,email,status,created_at,photo)
        VALUES (?, ?, ?, ?, ?, ?, ?)
        """, (title, description,location,email,"Pending",created_at,filename))
        conn.commit()
        conn.close()



        return redirect(url_for('dashboard'))
    return render_template('complaint.html')

@app.route('/complaint/<int:id>')
def complaint_details(id):

    conn = get_db_connection()
    cursor = conn.cursor()

    cursor.execute("""
    SELECT id, title, description,location, status, created_at, photo
    FROM complaints
    WHERE id=?
    """, (id,))

    complaint = cursor.fetchone()

    conn.close()

    return render_template("complaint_details.html", complaint=complaint)

if __name__ == '__main__':
    app.run(host="0.0.0.0",port=5000,debug=True)
