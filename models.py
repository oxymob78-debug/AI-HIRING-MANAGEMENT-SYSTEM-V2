import os
from datetime import datetime
from flask_sqlalchemy import SQLAlchemy
from werkzeug.security import generate_password_hash

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
DB_PATH = os.path.join(BASE_DIR, "hiring_saas.db")
UPLOAD_FOLDER = os.path.join(BASE_DIR, "uploads")
os.makedirs(UPLOAD_FOLDER, exist_ok=True)

db = SQLAlchemy()


class Company(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(120), nullable=False)
    slug = db.Column(db.String(120), unique=True, nullable=False)
    industry = db.Column(db.String(120), default="Technology")
    website_url = db.Column(db.String(250), nullable=True)
    storage_mode = db.Column(db.String(20), default="demo_local")
    client_db_uri = db.Column(db.String(300), nullable=True)
    client_storage_info = db.Column(db.String(300), nullable=True)
    is_active = db.Column(db.Boolean, default=True)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)


class User(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    full_name = db.Column(db.String(120), nullable=False)
    email = db.Column(db.String(150), unique=True, nullable=False)
    password_hash = db.Column(db.String(255), nullable=False)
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


def init_db(app):
    app.config["SQLALCHEMY_DATABASE_URI"] = f"sqlite:///{DB_PATH}"
    app.config["SQLALCHEMY_TRACK_MODIFICATIONS"] = False
    app.config["UPLOAD_FOLDER"] = UPLOAD_FOLDER
    
    if "sqlalchemy" not in app.extensions:
        db.init_app(app)

    with app.app_context():
        db.create_all()

        # Seed default accounts only once if missing
        comp_a = Company.query.filter_by(slug="apex-cloud").first()
        if not comp_a:
            comp_a = Company(
                name="Apex Cloud Solutions",
                slug="apex-cloud",
                industry="Cloud & AI",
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
                storage_mode="client_byod",
                client_db_uri="postgresql://hr_user:***@db.novafintech.local:5432/hiring",
                client_storage_info="s3://nova-fintech-cvs/prod/",
            )
            db.session.add(comp_b)
            db.session.flush()

        defaults = [
            ("Platform Owner", "owner@platform.local", "Owner@123", "superadmin", None),
            ("Apex HR Lead", "hr@apexcloud.local", "HrApex@123", "hr", comp_a.id),
            ("Nova HR Lead", "hr@novafintech.local", "HrNova@123", "hr", comp_b.id),
            ("Demo Applicant", "applicant@demo.local", "App@123", "applicant", None),
        ]
        for name, email, pw, role, cid in defaults:
            if not User.query.filter_by(email=email).first():
                db.session.add(User(
                    full_name=name,
                    email=email,
                    password_hash=generate_password_hash(pw),
                    role=role,
                    company_id=cid,
                ))
        db.session.commit()