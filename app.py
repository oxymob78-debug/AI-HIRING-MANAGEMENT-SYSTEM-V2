import os
import re
from datetime import datetime
from functools import wraps

from flask import (
    Flask,
    flash,
    redirect,
    render_template,
    request,
    session,
    url_for,
)
from flask_sqlalchemy import SQLAlchemy
import pdfplumber
from docx import Document
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.metrics.pairwise import cosine_similarity
from werkzeug.security import check_password_hash, generate_password_hash

app = Flask(__name__)
app.secret_key = os.environ.get("SECRET_KEY", "change_this_secret_key_in_prod")

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
DB_PATH = os.path.join(BASE_DIR, "hiring_saas.db")
UPLOAD_FOLDER = os.path.join(BASE_DIR, "uploads")
os.makedirs(UPLOAD_FOLDER, exist_ok=True)

app.config["SQLALCHEMY_DATABASE_URI"] = f"sqlite:///{DB_PATH}"
app.config["SQLALCHEMY_TRACK_MODIFICATIONS"] = False
app.config["UPLOAD_FOLDER"] = UPLOAD_FOLDER

db = SQLAlchemy(app)


# ----------------------------
# DATABASE MODELS
# ----------------------------
class Company(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(120), nullable=False)
    slug = db.Column(db.String(120), unique=True, nullable=False)
    industry = db.Column(db.String(120), default="Technology")
    website_url = db.Column(db.String(250), nullable=True)
    storage_mode = db.Column(db.String(20), default="demo_local")  # 'demo_local' or 'client_byod'
    client_db_uri = db.Column(db.String(300), nullable=True)
    client_storage_info = db.Column(db.String(300), nullable=True)
    is_active = db.Column(db.Boolean, default=True)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)


class User(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    full_name = db.Column(db.String(120), nullable=False)
    email = db.Column(db.String(150), unique=True, nullable=False)
    password_hash = db.Column(db.String(255), nullable=False)
    # 'superadmin' | 'hr' | 'applicant'
    role = db.Column(db.String(30), nullable=False, default="applicant")
    company_id = db.Column(db.Integer, db.ForeignKey("company.id"), nullable=True)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)

    company = db.relationship("Company", backref=db.backref("users", lazy=True))


class Job(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    company_id = db.Column(db.Integer, db.ForeignKey("company.id"), nullable=False)
    title = db.Column(db.String(150), nullable=False)
    category = db.Column(db.String(80), default="General")
    job_type = db.Column(db.String(50), default="Full-Time")
    location = db.Column(db.String(120), default="Remote / Hybrid")
    requirements_text = db.Column(db.Text, nullable=False)
    is_open = db.Column(db.Boolean, default=True)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)

    company = db.relationship("Company", backref=db.backref("jobs", lazy=True))


class Application(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    company_id = db.Column(db.Integer, db.ForeignKey("company.id"), nullable=False)
    job_id = db.Column(db.Integer, db.ForeignKey("job.id"), nullable=False)
    applicant_user_id = db.Column(db.Integer, db.ForeignKey("user.id"), nullable=True)

    full_name = db.Column(db.String(120), nullable=False)
    email = db.Column(db.String(150), nullable=False)
    phone = db.Column(db.String(40), nullable=False)
    whatsapp = db.Column(db.String(40), nullable=True)
    qualification = db.Column(db.String(150), nullable=True)
    experience_years = db.Column(db.String(40), nullable=True)
    about_self = db.Column(db.Text, nullable=True)

    cv_filename = db.Column(db.String(255), nullable=True)
    cv_stored_location = db.Column(db.String(300), nullable=True)
    match_score = db.Column(db.Float, default=0.0)
    status = db.Column(db.String(50), default="Submitted")
    created_at = db.Column(db.DateTime, default=datetime.utcnow)

    company = db.relationship("Company", backref=db.backref("applications", lazy=True))
    job = db.relationship("Job", backref=db.backref("applications", lazy=True))


# ----------------------------
# HELPERS
# ----------------------------
def make_slug(text):
    slug = re.sub(r"[^a-z0-9]+", "-", (text or "").lower()).strip("-")
    return slug or "company"


def extract_resume_text(filepath):
    text = ""
    if not filepath or not os.path.exists(filepath):
        return text
    lower = filepath.lower()
    if lower.endswith(".pdf"):
        try:
            with pdfplumber.open(filepath) as pdf:
                for page in pdf.pages:
                    text += (page.extract_text() or "") + " "
        except Exception as e:
            print("PDF Error:", e)
    elif lower.endswith(".docx"):
        try:
            doc = Document(filepath)
            text = " ".join(p.text for p in doc.paragraphs)
        except Exception as e:
            print("DOCX Error:", e)
    return text.strip()


def compute_match_score(job_requirements, candidate_text):
    if not job_requirements or not candidate_text.strip():
        return 0.0
    try:
        vec = TfidfVectorizer(stop_words="english")
        mat = vec.fit_transform([job_requirements, candidate_text])
        return round(float(cosine_similarity(mat[0:1], mat[1:2])[0][0]) * 100, 1)
    except Exception:
        return 0.0


def portal_login_required(expected_role, login_endpoint):
    def decorator(f):
        @wraps(f)
        def wrapped(*args, **kwargs):
            if "user_id" not in session:
                flash("Please log in to this portal first.", "warning")
                return redirect(url_for(login_endpoint))
            if session.get("role") != expected_role:
                flash(f"This portal is strictly for {expected_role} accounts.", "danger")
                return redirect(url_for(login_endpoint))
            return f(*args, **kwargs)
        return wrapped
    return decorator


def seed_initial_data():
    comp_a = Company.query.filter_by(slug="apex-cloud").first()
    if not comp_a:
        comp_a = Company(
            name="Apex Cloud Solutions",
            slug="apex-cloud",
            industry="Cloud & AI",
            website_url="https://apexcloud.example.com",
            storage_mode="demo_local",
        )
        db.session.add(comp_a)
        db.session.flush()

    comp_b = Company.query.filter_by(slug="nova-fintech").first()
    if not comp_b:
        comp_b = Company(
            name="Nova FinTech Labs",
            slug="nova-fintech",
            industry="FinTech",
            website_url="https://novafintech.example.com",
            storage_mode="client_byod",
            client_db_uri="postgresql://hr_user:***@db.novafintech.local:5432/hiring",
            client_storage_info="s3://nova-fintech-cvs/prod/",
        )
        db.session.add(comp_b)
        db.session.flush()

    default_users = [
        ("Platform Owner", "owner@platform.local", "Owner@123", "superadmin", None),
        ("Apex HR Lead", "hr@apexcloud.local", "HrApex@123", "hr", comp_a.id),
        ("Nova HR Lead", "hr@novafintech.local", "HrNova@123", "hr", comp_b.id),
        ("Demo Applicant", "applicant@demo.local", "App@123", "applicant", None),
    ]
    for full_name, email, raw_pw, role, company_id in default_users:
        if not User.query.filter_by(email=email).first():
            db.session.add(User(
                full_name=full_name,
                email=email,
                password_hash=generate_password_hash(raw_pw),
                role=role,
                company_id=company_id,
            ))

    if Job.query.count() == 0:
        db.session.add_all([
            Job(
                company_id=comp_a.id,
                title="AI & Python Engineer",
                category="Engineering",
                job_type="Full-Time",
                location="Remote",
                requirements_text="Python, Flask, machine learning, APIs, Git",
            ),
            Job(
                company_id=comp_b.id,
                title="Financial Data Analyst",
                category="Analytics",
                job_type="Hybrid",
                location="On-site",
                requirements_text="Python, SQL, data analysis, finance, reporting",
            ),
        ])

    db.session.commit()


# ----------------------------
# HOME & LOGOUT
# ----------------------------
@app.route("/")
def home():
    companies = Company.query.filter_by(is_active=True).all()
    jobs = Job.query.filter_by(is_open=True).all()
    return render_template("index.html", companies=companies, jobs=jobs)


@app.route("/logout")
def logout():
    session.clear()
    return redirect(url_for("home"))


# ----------------------------
# PORTAL 1: SUPER ADMIN (OWNER)
# ----------------------------
@app.route("/superadmin/login", methods=["GET", "POST"])
def superadmin_login():
    if request.method == "POST":
        email = request.form.get("email", "").strip().lower()
        password = request.form.get("password", "")
        user = User.query.filter_by(email=email, role="superadmin").first()
        if user and check_password_hash(user.password_hash, password):
            session.clear()
            session["user_id"] = user.id
            session["role"] = "superadmin"
            session["full_name"] = user.full_name
            return redirect(url_for("superadmin_dashboard"))
        flash("Invalid Super Admin email or password.", "danger")
    return render_template("superadmin_login.html")


@app.route("/superadmin/dashboard", methods=["GET", "POST"])
@portal_login_required("superadmin", "superadmin_login")
def superadmin_dashboard():
    if request.method == "POST":
        comp_name = request.form.get("company_name", "").strip()
        comp_slug = make_slug(request.form.get("company_slug") or comp_name)
        industry = request.form.get("industry", "General").strip()
        website_url = request.form.get("website_url", "").strip()
        storage_mode = request.form.get("storage_mode", "demo_local")
        client_db_uri = request.form.get("client_db_uri", "").strip() or None
        client_storage_info = request.form.get("client_storage_info", "").strip() or None

        hr_name = request.form.get("hr_name", "").strip()
        hr_email = request.form.get("hr_email", "").strip().lower()
        hr_password = request.form.get("hr_password", "").strip()

        if not comp_name or not hr_email or not hr_password:
            flash("Company name, HR email, and HR password are required.", "danger")
        elif Company.query.filter_by(slug=comp_slug).first():
            flash(f"Company slug '{comp_slug}' already exists. Choose another.", "danger")
        elif User.query.filter_by(email=hr_email).first():
            flash(f"User email '{hr_email}' is already registered.", "danger")
        else:
            new_comp = Company(
                name=comp_name,
                slug=comp_slug,
                industry=industry,
                website_url=website_url,
                storage_mode=storage_mode,
                client_db_uri=client_db_uri,
                client_storage_info=client_storage_info,
            )
            db.session.add(new_comp)
            db.session.flush()

            new_hr = User(
                full_name=hr_name or f"{comp_name} HR",
                email=hr_email,
                password_hash=generate_password_hash(hr_password),
                role="hr",
                company_id=new_comp.id,
            )
            db.session.add(new_hr)
            db.session.commit()
            flash(f"Demo/Client company '{comp_name}' and HR account '{hr_email}' created!", "success")
            return redirect(url_for("superadmin_dashboard"))

    companies = Company.query.order_by(Company.created_at.desc()).all()
    hr_users = User.query.filter_by(role="hr").all()
    return render_template(
        "superadmin_dashboard.html",
        companies=companies,
        hr_users=hr_users,
        total_jobs=Job.query.count(),
        total_apps=Application.query.count(),
    )


# ----------------------------
# PORTAL 2: INDIVIDUAL COMPANY HR
# ----------------------------
@app.route("/hr/login", methods=["GET", "POST"])
def hr_login():
    if request.method == "POST":
        email = request.form.get("email", "").strip().lower()
        password = request.form.get("password", "")
        user = User.query.filter_by(email=email, role="hr").first()

        if user and check_password_hash(user.password_hash, password) and user.company:
            session.clear()
            session["user_id"] = user.id
            session["role"] = "hr"
            session["company_id"] = user.company.id
            session["full_name"] = user.full_name
            return redirect(url_for("hr_dashboard", company_slug=user.company.slug))

        flash("Invalid HR email or password. (Use e.g. hr@apexcloud.local / HrApex@123)", "danger")
    return render_template("hr_login.html")


@app.route("/hr/<company_slug>/dashboard", methods=["GET", "POST"])
@portal_login_required("hr", "hr_login")
def hr_dashboard(company_slug):
    company = Company.query.filter_by(slug=company_slug).first_or_404()
    if session.get("company_id") != company.id:
        flash("Access denied: you can only view your own company's HR dashboard.", "danger")
        my_comp = Company.query.get(session.get("company_id"))
        if my_comp:
            return redirect(url_for("hr_dashboard", company_slug=my_comp.slug))
        return redirect(url_for("hr_login"))

    if request.method == "POST":
        title = request.form.get("title", "").strip()
        category = request.form.get("category", "General").strip()
        job_type = request.form.get("job_type", "Full-Time").strip()
        location = request.form.get("location", "Remote").strip()
        requirements_text = request.form.get("requirements_text", "").strip()
        if title and requirements_text:
            db.session.add(Job(
                company_id=company.id,
                title=title,
                category=category,
                job_type=job_type,
                location=location,
                requirements_text=requirements_text,
            ))
            db.session.commit()
            flash("New job posted to your company portal.", "success")
            return redirect(url_for("hr_dashboard", company_slug=company.slug))

    jobs = Job.query.filter_by(company_id=company.id).order_by(Job.created_at.desc()).all()
    applications = Application.query.filter_by(company_id=company.id).order_by(Application.created_at.desc()).all()
    return render_template(
        "hr_dashboard.html",
        company=company,
        jobs=jobs,
        applications=applications,
    )


# ----------------------------
# PORTAL 3: APPLICANTS (CANDIDATES)
# ----------------------------
@app.route("/applicant/signup", methods=["GET", "POST"])
def applicant_signup():
    if request.method == "POST":
        full_name = request.form.get("full_name", "").strip()
        email = request.form.get("email", "").strip().lower()
        password = request.form.get("password", "")
        if not full_name or not email or not password:
            flash("Please fill in your name, email, and password.", "danger")
        elif User.query.filter_by(email=email).first():
            flash("An account with this email already exists. Please log in.", "warning")
            return redirect(url_for("applicant_login"))
        else:
            user = User(
                full_name=full_name,
                email=email,
                password_hash=generate_password_hash(password),
                role="applicant",
            )
            db.session.add(user)
            db.session.commit()
            session.clear()
            session["user_id"] = user.id
            session["role"] = "applicant"
            session["full_name"] = user.full_name
            return redirect(url_for("applicant_dashboard"))
    return render_template("applicant_signup.html")


@app.route("/applicant/login", methods=["GET", "POST"])
def applicant_login():
    if request.method == "POST":
        email = request.form.get("email", "").strip().lower()
        password = request.form.get("password", "")
        user = User.query.filter_by(email=email, role="applicant").first()
        if user and check_password_hash(user.password_hash, password):
            session.clear()
            session["user_id"] = user.id
            session["role"] = "applicant"
            session["full_name"] = user.full_name
            return redirect(url_for("applicant_dashboard"))
        flash("Invalid applicant email or password.", "danger")
    return render_template("applicant_login.html")


@app.route("/applicant/dashboard")
@portal_login_required("applicant", "applicant_login")
def applicant_dashboard():
    my_apps = Application.query.filter_by(applicant_user_id=session["user_id"]).order_by(Application.created_at.desc()).all()
    open_jobs = Job.query.filter_by(is_open=True).all()
    return render_template("applicant_dashboard.html", applications=my_apps, open_jobs=open_jobs)


with app.app_context():
    db.create_all()
    seed_initial_data()

if __name__ == "__main__":
    app.run(debug=True)