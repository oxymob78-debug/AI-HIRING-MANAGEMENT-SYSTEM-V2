import re
from flask import Flask, flash, redirect, render_template, request, session, url_for
from werkzeug.security import check_password_hash, generate_password_hash
from models import Application, Company, Job, User, db, init_db

app = Flask(__name__, template_folder="templates/superadmin")
app.secret_key = "dev_superadmin_secret_key_change_later"
app.config["SESSION_COOKIE_NAME"] = "superadmin_session"
app.config["SESSION_COOKIE_HTTPONLY"] = True
app.config["SESSION_COOKIE_SAMESITE"] = "Lax"
app.config["SESSION_COOKIE_SECURE"] = False
init_db(app)


def make_slug(text):
    return re.sub(r"[^a-z0-9]+", "-", (text or "").lower()).strip("-") or "company"


@app.route("/", methods=["GET", "POST"])
def login():
    if session.get("role") == "superadmin":
        return redirect(url_for("dashboard"))
    if request.method == "POST":
        email = request.form.get("email", "").strip().lower()
        password = request.form.get("password", "")
        user = User.query.filter_by(email=email, role="superadmin").first()
        if user and check_password_hash(user.password_hash, password):
            session.clear()
            session["user_id"] = user.id
            session["role"] = "superadmin"
            session["full_name"] = user.full_name
            return redirect(url_for("dashboard"))
        flash("Invalid Super Admin credentials.", "danger")
    return render_template("login.html")


@app.route("/dashboard", methods=["GET", "POST"])
def dashboard():
    if session.get("role") != "superadmin":
        return redirect(url_for("login"))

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
            flash("Company slug already exists.", "danger")
        elif User.query.filter_by(email=hr_email).first():
            flash("HR email already registered.", "danger")
        else:
            comp = Company(
                name=comp_name,
                slug=comp_slug,
                industry=industry,
                website_url=website_url,
                storage_mode=storage_mode,
                client_db_uri=client_db_uri,
                client_storage_info=client_storage_info,
            )
            db.session.add(comp)
            db.session.flush()
            db.session.add(User(
                full_name=hr_name or f"{comp_name} HR",
                email=hr_email,
                password_hash=generate_password_hash(hr_password),
                role="hr",
                company_id=comp.id,
            ))
            db.session.commit()
            flash(f"Company '{comp_name}' created successfully.", "success")
            return redirect(url_for("dashboard"))

    return render_template(
        "dashboard.html",
        companies=Company.query.order_by(Company.created_at.desc()).all(),
        total_jobs=Job.query.count(),
        total_apps=Application.query.count(),
    )


@app.route("/logout")
def logout():
    session.clear()
    return redirect(url_for("login"))

@app.route("/delete-company/<int:company_id>", methods=["POST"])
def delete_company(company_id):
    company = Company.query.get_or_404(company_id)

    # Remove child records first if your models don't have cascade="all, delete-orphan"
    jobs = Job.query.filter_by(company_id=company.id).all()
    job_ids = [j.id for j in jobs]
    if job_ids:
        Application.query.filter(Application.job_id.in_(job_ids)).delete(synchronize_session=False)
        Job.query.filter(Job.id.in_(job_ids)).delete(synchronize_session=False)

    # If your User/HR model links to companies via company_id, clean those up too
    if hasattr(User, "company_id"):
        User.query.filter_by(company_id=company.id).delete(synchronize_session=False)

    db.session.delete(company)
    db.session.commit()
    flash(f"Removed {company.name}.", "success")
    return redirect(url_for("dashboard"))


if __name__ == "__main__":
    app.run(port=5002, debug=True)