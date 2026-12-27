import os
import pdfplumber
from docx import Document
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.metrics.pairwise import cosine_similarity
from werkzeug.utils import secure_filename
from flask import Flask, flash, redirect, render_template, request, session, url_for
from werkzeug.security import check_password_hash, generate_password_hash
from models import Application, Company, Job, User, db, init_db
from datetime import datetime

app = Flask(__name__, template_folder="templates/applicant")
app.secret_key = "dev_applicant_secret_key_change_later"
app.config["SESSION_COOKIE_NAME"] = "applicant_session"
app.config["SESSION_COOKIE_HTTPONLY"] = True
app.config["SESSION_COOKIE_SAMESITE"] = "Lax"
app.config["SESSION_COOKIE_SECURE"] = False
init_db(app)

@app.route("/")
def home():
    return render_template("home.html", company=None, companies=[], jobs=[])

@app.route("/careers/<slug>")
def company_careers(slug):
    company = Company.query.filter_by(slug=slug, is_active=True).first_or_404()
    session["active_company_slug"] = company.slug
    jobs = (
        Job.query.filter_by(company_id=company.id, is_open=True)
        .order_by(Job.created_at.desc())
        .all()
    )
    return render_template("home.html", company=company, companies=[company], jobs=jobs)


@app.route("/signup", methods=["GET", "POST"])
def signup():
    if request.method == "POST":
        full_name = request.form.get("full_name", "").strip()
        email = request.form.get("email", "").strip().lower()
        password = request.form.get("password", "")
        if not full_name or not email or not password:
            flash("All fields are required.", "danger")
        elif User.query.filter_by(email=email).first():
            flash("Email already registered. Please log in.", "warning")
            return redirect(url_for("login"))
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
            return redirect(url_for("dashboard"))
    return render_template("signup.html")


@app.route("/login", methods=["GET", "POST"])
def login():
    if request.method == "POST":
        email = request.form.get("email", "").strip().lower()
        password = request.form.get("password", "")
        user = User.query.filter_by(email=email, role="applicant").first()
        if user and check_password_hash(user.password_hash, password):
            active_slug = session.get("active_company_slug")
            next_job_id = session.pop("next_job_id", None)
            session.pop("user_id", None)
            session.pop("role", None)
            session.pop("full_name", None)
            session["user_id"] = user.id
            session["role"] = "applicant"
            session["full_name"] = user.full_name
            if active_slug:
                session["active_company_slug"] = active_slug
            if next_job_id:
                return redirect(url_for("apply_job", job_id=next_job_id))
            return redirect(url_for("dashboard"))
        flash("Invalid applicant email or password.", "danger")
    return render_template("login.html")


@app.route("/dashboard")
def dashboard():
    if session.get("role") != "applicant" or not session.get("user_id"):
        return redirect(url_for("login"))

    user = User.query.get(session["user_id"])
    if user and hasattr(Application, "applicant_id"):
        applications = (
            Application.query.filter_by(applicant_id=user.id)
            .order_by(Application.created_at.desc())
            .all()
        )
        if not applications and hasattr(Application, "email") and user.email:
            applications = (
                Application.query.filter(Application.email.ilike(user.email))
                .order_by(Application.created_at.desc())
                .all()
            )
    else:
        applications = []

    applied_job_ids = [a.job_id for a in applications if getattr(a, "job_id", None)]

    # Keep tenant isolation: show open jobs ONLY for the company portal they entered from
    active_slug = session.get("active_company_slug")
    active_company = (
        Company.query.filter_by(slug=active_slug, is_active=True).first()
        if active_slug
        else None
    )

    if active_company:
        jobs = (
            Job.query.filter(
                Job.company_id == active_company.id,
                Job.is_open.is_not(False),
            )
            .order_by(Job.created_at.desc())
            .all()
        )
        companies = [active_company]
    elif applied_job_ids:
        jobs = (
            Job.query.filter(Job.id.in_(applied_job_ids))
            .order_by(Job.created_at.desc())
            .all()
        )
        applied_company_ids = list({j.company_id for j in jobs if getattr(j, "company_id", None)})
        companies = (
            Company.query.filter(Company.id.in_(applied_company_ids)).all()
            if applied_company_ids
            else []
        )
    else:
        jobs = []
        companies = []

    return render_template(
        "dashboard.html",
        user=user,
        jobs=jobs,
        companies=companies,
        applications=applications,
    )

@app.route("/logout")
def logout():
    session.clear()
    return redirect(url_for("home"))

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


@app.route("/apply/<int:job_id>", methods=["GET", "POST"])
def apply_job(job_id):
    job = Job.query.get_or_404(job_id)
    company = job.company

    if session.get("role") != "applicant":
        if company:
            session["active_company_slug"] = company.slug
        session["next_job_id"] = job.id
        flash("Please log in or sign up as an applicant before applying.", "warning")
        return redirect(url_for("login"))

    if request.method == "POST":
        full_name = request.form.get("full_name", "").strip()
        email = request.form.get("email", "").strip()
        phone = request.form.get("phone", "").strip()
        whatsapp = request.form.get("whatsapp", "").strip() or phone
        qualification = request.form.get("qualification", "").strip()
        experience_years = request.form.get("experience_years", "").strip()
        about_self = request.form.get("about_self", "").strip()
        cv_file = request.files.get("cv_file")

        if not full_name or not email or not phone or not cv_file or not cv_file.filename:
            flash("Please complete all required fields and attach your CV (.pdf or .docx).", "danger")
            return redirect(url_for("apply_job", job_id=job.id))

        # Route storage based on company's storage_mode (Demo Local vs Client BYOD)
        company_folder = os.path.join(app.config["UPLOAD_FOLDER"], company.slug)
        os.makedirs(company_folder, exist_ok=True)
        safe_name = f"{datetime.utcnow().strftime('%Y%m%d%H%M%S')}_{secure_filename(cv_file.filename)}"
        saved_path = os.path.join(company_folder, safe_name)
        cv_file.save(saved_path)

        if company.storage_mode == "client_byod" and company.client_storage_info:
            stored_location = f"{company.client_storage_info.rstrip('/')}/{safe_name}"
        else:
            stored_location = f"uploads/{company.slug}/{safe_name}"

        resume_text = extract_resume_text(saved_path)
        combined_profile = f"{qualification} {experience_years} {about_self} {resume_text}"
        score = compute_match_score(job.requirements_text, combined_profile)

        application = Application(
            company_id=company.id,
            job_id=job.id,
            applicant_user_id=session["user_id"],
            full_name=full_name,
            email=email,
            phone=phone,
            whatsapp=whatsapp,
            qualification=qualification,
            experience_years=experience_years,
            about_self=about_self,
            cv_filename=safe_name,
            cv_stored_location=stored_location,
            match_score=score,
            status="Submitted",
        )
        db.session.add(application)
        db.session.commit()

        flash(f"Application submitted to {company.name}! AI Match Score: {score}%", "success")
        return redirect(url_for("dashboard"))

    return render_template("apply.html", job=job, company=company)

if __name__ == "__main__":
    app.run(port=5000, debug=True)