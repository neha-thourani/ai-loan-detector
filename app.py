from flask import Flask, render_template, request, redirect, url_for, session, flash
from pymongo import MongoClient
from bson.objectid import ObjectId
import pickle
import numpy as np
import bcrypt
import smtplib
from email.mime.text import MIMEText
from email.mime.multipart import MIMEMultipart
from datetime import datetime
import os

app = Flask(__name__)
app.secret_key = os.environ.get('SECRET_KEY', 'loanrisk-secret-2024')

# Connect to MongoDB
client = MongoClient('mongodb://localhost:27017/')
db = client['loandefault']
collection = db['applications']
users_col = db['users']

# Load the trained model
with open('model/loan_model.pkl', 'rb') as f:
    model = pickle.load(f)

# --- Email config (Gmail) ---
GMAIL_USER = "hassaanbinumertxm@gmail.com"
GMAIL_PASS = "sjvbnmrxndxbrufc"

# --- Bank admin credentials ---
BANK_ADMINS = {
    'hbl_admin':        {'password': 'hbl1234',        'bank': 'HBL'},
    'meezan_admin':     {'password': 'meezan1234',     'bank': 'Meezan Bank'},
    'bankislami_admin': {'password': 'bankislami1234', 'bank': 'Bank Islami'},
}

BANKS = ['HBL', 'Meezan Bank', 'Bank Islami']

def send_email(to_email, subject, body_html):
    try:
        msg = MIMEMultipart('alternative')
        msg['Subject'] = subject
        msg['From'] = GMAIL_USER
        msg['To'] = to_email
        msg.attach(MIMEText(body_html, 'html'))
        with smtplib.SMTP_SSL('smtp.gmail.com', 465) as server:
            server.login(GMAIL_USER, GMAIL_PASS)
            server.sendmail(GMAIL_USER, to_email, msg.as_string())
            print(f"DEBUG - Email sent successfully to {to_email}")
    except Exception as e:
        print(f"Email error: {e}")

def get_risk_level(prediction, probability):
    if prediction == 0:
        if probability < 0.3:
            return 'Low'
        else:
            return 'Moderate'
    else:
        if probability > 0.60:
            return 'High'
        else:
            return 'Moderate'

def login_required(f):
    from functools import wraps
    @wraps(f)
    def decorated(*args, **kwargs):
        if 'user_id' not in session:
            return redirect(url_for('login'))
        return f(*args, **kwargs)
    return decorated

def admin_required(f):
    from functools import wraps
    @wraps(f)
    def decorated(*args, **kwargs):
        if 'user_id' not in session or not session.get('is_admin'):
            return redirect(url_for('login'))
        return f(*args, **kwargs)
    return decorated

# ─── AUTH ROUTES ─────────────────────────────────────────────

@app.route('/register', methods=['GET', 'POST'])
def register():
    if request.method == 'POST':
        email = request.form['email'].strip().lower()
        username = request.form['username'].strip()
        password = request.form['password']
        confirm = request.form['confirm_password']

        if password != confirm:
            flash('Passwords do not match.', 'error')
            return redirect(url_for('register'))
        if users_col.find_one({'email': email}):
            flash('Email already registered.', 'error')
            return redirect(url_for('register'))
        if users_col.find_one({'username': username}):
            flash('Username already taken.', 'error')
            return redirect(url_for('register'))

        hashed = bcrypt.hashpw(password.encode(), bcrypt.gensalt())
        users_col.insert_one({
            'email': email,
            'username': username,
            'password': hashed,
            'is_admin': False,
            'created_at': datetime.utcnow()
        })
        flash('Account created! Please log in.', 'success')
        return redirect(url_for('login'))
    return render_template('register.html')


@app.route('/login', methods=['GET', 'POST'])
def login():
    if request.method == 'POST':
        username = request.form['username'].strip()
        password = request.form['password']

        # Check bank admin credentials first
        if username in BANK_ADMINS:
            admin_info = BANK_ADMINS[username]
            if password == admin_info['password']:
                session['user_id'] = username
                session['username'] = username
                session['email'] = ''
                session['is_admin'] = True
                session['bank'] = admin_info['bank']
                return redirect(url_for('admin_dashboard'))
            else:
                flash('Invalid username or password.', 'error')
                return render_template('login.html')

        # Regular user login
        user = users_col.find_one({'username': username})
        stored = user['password'] if user else None
        if stored and isinstance(stored, str):
            stored = stored.encode()
        if user and stored and bcrypt.checkpw(password.encode(), stored):
            session['user_id'] = str(user['_id'])
            session['username'] = user['username']
            session['email'] = user['email']
            session['is_admin'] = user.get('is_admin', False)
            session['bank'] = None
            return redirect(url_for('home'))
        flash('Invalid username or password.', 'error')
    return render_template('login.html')


@app.route('/logout')
def logout():
    session.clear()
    return redirect(url_for('login'))


# ─── USER ROUTES ─────────────────────────────────────────────

@app.route('/home')
@login_required
def home():
    user_apps = list(collection.find({'user_id': session['user_id']}).sort('submitted_at', -1))
    total = len(user_apps)
    approved = sum(1 for a in user_apps if a.get('admin_decision') == 'Approved')
    pending = sum(1 for a in user_apps if a.get('admin_decision') == 'Pending')
    return render_template('home.html', username=session.get('username'),
                           total=total, approved=approved, pending=pending)

@app.route('/')
@login_required
def index():
    return redirect(url_for('home'))

@app.route('/select_bank')
@login_required
def select_bank():
    return render_template('select_bank.html', banks=BANKS, username=session.get('username'))

@app.route('/apply/<bank>')
@login_required
def apply(bank):
    if bank not in BANKS:
        return redirect(url_for('select_bank'))
    return render_template('index.html', username=session.get('username'), bank=bank)

@app.route('/about')
@login_required
def about():
    return render_template('about.html', username=session.get('username'))

@app.route('/predict', methods=['POST'])
@login_required
def predict():
    bank = request.form.get('bank', '')
    if bank not in BANKS:
        return redirect(url_for('select_bank'))

    age = int(request.form['age'])
    income = float(request.form['income'])
    loan_amount = float(request.form['loan_amount'])
    credit_score = int(request.form['credit_score'])
    months_employed = int(request.form['months_employed'])
    num_credit_lines = int(request.form['num_credit_lines'])
    interest_rate = float(request.form['interest_rate'])
    loan_term = int(request.form['loan_term'])
    dti_ratio = float(request.form['dti_ratio'])
    education = int(request.form['education'])
    employment_type = int(request.form['employment_type'])
    marital_status = int(request.form['marital_status'])
    has_mortgage = int(request.form['has_mortgage'])
    has_dependents = int(request.form['has_dependents'])
    loan_purpose = int(request.form['loan_purpose'])
    has_cosigner = int(request.form['has_cosigner'])

    features = np.array([[age, income, loan_amount, credit_score,
                          months_employed, num_credit_lines, interest_rate,
                          loan_term, dti_ratio, education, employment_type,
                          marital_status, has_mortgage, has_dependents,
                          loan_purpose, has_cosigner]])

    prediction = model.predict(features)[0]
    proba = model.predict_proba(features)[0][1]
    print(f"DEBUG - Prediction: {prediction}, Probability: {proba}")
    risk_level = get_risk_level(prediction, proba)

    application = {
        'user_id': session['user_id'],
        'username': session['username'],
        'user_email': session['email'],
        'bank': bank,
        'age': age, 'income': income, 'loan_amount': loan_amount,
        'credit_score': credit_score, 'months_employed': months_employed,
        'num_credit_lines': num_credit_lines, 'interest_rate': interest_rate,
        'loan_term': loan_term, 'dti_ratio': dti_ratio,
        'education': education, 'employment_type': employment_type,
        'marital_status': marital_status, 'has_mortgage': has_mortgage,
        'has_dependents': has_dependents, 'loan_purpose': loan_purpose,
        'has_cosigner': has_cosigner,
        'risk_level': risk_level,
        'admin_decision': 'Pending',
        'submitted_at': datetime.utcnow()
    }
    inserted = collection.insert_one(application)

    return render_template('result.html',
                           risk_level=risk_level,
                           bank=bank,
                           app_id=str(inserted.inserted_id),
                           username=session.get('username'))


@app.route('/my_applications')
@login_required
def my_applications():
    apps = list(collection.find({'user_id': session['user_id']}).sort('submitted_at', -1))
    return render_template('my_applications.html', applications=apps, username=session.get('username'))


# ─── ADMIN ROUTES ─────────────────────────────────────────────

@app.route('/admin')
@admin_required
def admin_dashboard():
    bank = session.get('bank')
    search = request.args.get('search', '').strip()
    query = {'bank': bank}
    if search:
        query['username'] = {'$regex': search, '$options': 'i'}
    apps = list(collection.find(query).sort('submitted_at', -1))

    total = len(apps)
    pending = sum(1 for a in apps if a.get('admin_decision') == 'Pending')
    approved = sum(1 for a in apps if a.get('admin_decision') == 'Approved')
    rejected = sum(1 for a in apps if a.get('admin_decision') == 'Rejected')
    high_risk = sum(1 for a in apps if a.get('risk_level') == 'High')
    moderate_risk = sum(1 for a in apps if a.get('risk_level') == 'Moderate')
    low_risk = sum(1 for a in apps if a.get('risk_level') == 'Low')

    return render_template('admin_dashboard.html',
                           applications=apps,
                           total=total, pending=pending,
                           approved=approved, rejected=rejected,
                           high_risk=high_risk, moderate_risk=moderate_risk, low_risk=low_risk,
                           search=search, bank=bank)


@app.route('/admin/decide/<id>/<decision>')
@admin_required
def admin_decide(id, decision):
    if decision not in ('Approved', 'Rejected'):
        return redirect(url_for('admin_dashboard'))

    app_doc = collection.find_one({'_id': ObjectId(id)})
    if not app_doc:
        return redirect(url_for('admin_dashboard'))

    # Ensure this admin can only act on their bank's applications
    if app_doc.get('bank') != session.get('bank'):
        flash('Unauthorized action.', 'error')
        return redirect(url_for('admin_dashboard'))

    collection.update_one({'_id': ObjectId(id)}, {'$set': {
        'admin_decision': decision,
        'decided_at': datetime.utcnow(),
        'decided_by': session['username']
    }})

    user_email = app_doc.get('user_email', '')
    username = app_doc.get('username', 'Applicant')
    loan_amount = app_doc.get('loan_amount', 0)
    risk_level = app_doc.get('risk_level', '')
    bank = app_doc.get('bank', '')

    if decision == 'Approved':
        subject = "✅ Your Loan Application Has Been Approved"
        color = "#2563eb"
        icon = "✅"
        msg_body = f"We are pleased to inform you that your loan application has been <strong>approved</strong>."
    else:
        subject = "❌ Your Loan Application Has Been Rejected"
        color = "#ef4444"
        icon = "❌"
        msg_body = f"We regret to inform you that your loan application has been <strong>rejected</strong> after review."

    html_body = f"""
    <div style="font-family: Arial, sans-serif; max-width: 560px; margin: auto; background: #f0f6ff; padding: 32px; border-radius: 12px;">
      <div style="background: #1a3a6b; padding: 20px 28px; border-radius: 8px 8px 0 0; text-align:center;">
        <span style="font-size:32px;">{icon}</span>
        <h2 style="color:white; margin:8px 0 0;">LoanRisk AI — Decision Notice</h2>
        <p style="color:#93c5fd; font-size:13px; margin-top:4px;">{bank}</p>
      </div>
      <div style="background: white; padding: 28px; border-radius: 0 0 8px 8px; border: 1px solid #bfdbfe;">
        <p style="color:#1e3a5f;">Dear <strong>{username}</strong>,</p>
        <p style="color:#334155; margin-top:12px;">{msg_body}</p>
        <div style="background:{color}15; border-left: 4px solid {color}; padding: 14px 18px; margin: 20px 0; border-radius: 4px;">
          <p style="margin:0; color:{color}; font-weight:bold;">Decision: {decision}</p>
          <p style="margin:4px 0 0; color:#64748b; font-size:14px;">Loan Amount: ${loan_amount:,.0f} &nbsp;|&nbsp; Risk Level: {risk_level} &nbsp;|&nbsp; Bank: {bank}</p>
        </div>
        <p style="color:#94a3b8; font-size:13px; margin-top:20px;">This is an automated notification from LoanRisk AI. Please do not reply to this email.</p>
      </div>
    </div>
    """
    print(f"DEBUG - Sending to: '{user_email}', Subject: '{subject}'")
    send_email(user_email, subject, html_body)

    flash(f'Application {decision.lower()} and email sent to {user_email}.', 'success')
    return redirect(url_for('admin_dashboard'))


@app.route('/admin/delete/<id>')
@admin_required
def admin_delete(id):
    app_doc = collection.find_one({'_id': ObjectId(id)})
    if app_doc and app_doc.get('bank') == session.get('bank'):
        collection.delete_one({'_id': ObjectId(id)})
    return redirect(url_for('admin_dashboard'))


@app.route('/admin/user_metrics/<username>')
@admin_required
def user_metrics(username):
    bank = session.get('bank')
    apps = list(collection.find({'username': username, 'bank': bank}).sort('submitted_at', -1))
    if not apps:
        flash('No applications found for that user.', 'error')
        return redirect(url_for('admin_dashboard'))
    return render_template('user_metrics.html', applications=apps, target_username=username)


@app.route('/admin/edit/<id>', methods=['GET', 'POST'])
@admin_required
def admin_edit(id):
    app_doc = collection.find_one({'_id': ObjectId(id)})
    if not app_doc or app_doc.get('bank') != session.get('bank'):
        return redirect(url_for('admin_dashboard'))
    if request.method == 'POST':
        collection.update_one({'_id': ObjectId(id)}, {'$set': {
            'admin_decision': request.form.get('admin_decision', app_doc['admin_decision'])
        }})
        return redirect(url_for('admin_dashboard'))
    return render_template('edit.html', app=app_doc)


if __name__ == '__main__':
    app.run(debug=True)
