import os
from flask import abort, Flask, flash, redirect, render_template, request, session, url_for
from werkzeug.security import check_password_hash
from models import Application, Company, Job, User, db, init_db

BASE_DIR = os.path.dirname(os.path.abspath(__file__))

app = Flask(
    __name__,
    template_folder=os.path.join(BASE_DIR, "templates", "hr"),
    static_folder=os.path.join(BASE_DIR, "static"),
)
app.secret_key = os.environ.get("HR_SECRET_KEY", "hr_isolated_secret_key_change_in_prod")
app.config["SESSION_COOKIE_NAME"] = "hr_session"
app.config["SESSION_COOKIE_HTTPONLY"] = True
app.config["SESSION_COOKIE_SAMESITE"] = "Lax"
app.config["SESSION_COOKIE_SECURE"] = False
init_db(app)
init_db(app)


def get_current_hr_company():
    """Return the logged-in HR user's Company object, or None if unauthorized."""
    if session.get("role") != "hr" or not session.get("company_id"):
        return None
    return Company.query.get(session["company_id"])


def get_owned_job(job_id, company_id):
    """Fetch a job and block access if it belongs to another company."""
    job = Job.query.get_or_404(job_id)
    if job.company_id != company_id:
        abort(403)
    return job


def get_owned_application(app_id, company_id):
    """Fetch an application and block access if it belongs to another company."""
    application = Application.query.get_or_404(app_id)
    if application.company_id != company_id:
        abort(403)
    return application


@app.route("/", methods=["GET", "POST"])
def login():
    if session.get("role") == "hr" and session.get("company_id"):
        return redirect(url_for("dashboard"))

    if request.method == "POST":
        email = request.form.get("email", "").strip().lower()
        password = request.form.get("password", "")
        user = User.query.filter_by(email=email, role="hr").first()

        if user and check_password_hash(user.password_hash, password) and user.company_id:
            session.clear()
            session["user_id"] = user.id
            session["role"] = "hr"
            session["company_id"] = user.company_id
            session["full_name"] = user.full_name
            return redirect(url_for("dashboard"))

        flash("Invalid HR email or password.", "danger")

    return render_template("login.html")


@app.route("/dashboard", methods=["GET", "POST"])
def dashboard():
    company = get_current_hr_company()
    if not company:
        session.clear()
        return redirect(url_for("login"))

    if request.method == "POST":
        title = request.form.get("title", "").strip()
        category = request.form.get("category", "General").strip()
        job_type = request.form.get("job_type", "Full-Time").strip()
        location = request.form.get("location", "Remote").strip()
        requirements_text = request.form.get("requirements_text", "").strip()

        if title and requirements_text:
            new_job = Job(
                company_id=company.id,
                title=title,
                category=category,
                job_type=job_type,
                location=location,
                requirements_text=requirements_text,
            )
            db.session.add(new_job)
            db.session.commit()
            flash(f"Job '{title}' published to {company.name}.", "success")
            return redirect(url_for("dashboard"))

        flash("Job title and requirements are required.", "danger")

    jobs = (
        Job.query.filter_by(company_id=company.id)
        .order_by(Job.created_at.desc())
        .all()
    )
    applications = (
        Application.query.filter_by(company_id=company.id)
        .order_by(Application.created_at.desc())
        .all()
    )

    return render_template(
        "dashboard.html",
        company=company,
        jobs=jobs,
        applications=applications,
    )


@app.route("/jobs/<int:job_id>/edit", methods=["GET", "POST"])
def edit_job(job_id):
    company = get_current_hr_company()
    if not company:
        session.clear()
        return redirect(url_for("login"))

    job = get_owned_job(job_id, company.id)

    if request.method == "POST":
        title = request.form.get("title", "").strip()
        requirements_text = request.form.get("requirements_text", "").strip()

        if not title or not requirements_text:
            flash("Job title and requirements cannot be empty.", "danger")
            return redirect(url_for("edit_job", job_id=job.id))

        job.title = title
        job.category = request.form.get("category", job.category).strip()
        job.job_type = request.form.get("job_type", job.job_type).strip()
        job.location = request.form.get("location", job.location).strip()
        job.requirements_text = requirements_text
        job.is_open = request.form.get("is_open") == "on"

        db.session.commit()
        flash(f"Updated '{job.title}' for {company.name}.", "success")
        return redirect(url_for("dashboard"))

    return render_template("edit_job.html", company=company, job=job)


@app.route("/jobs/<int:job_id>/delete", methods=["POST"])
def delete_job(job_id):
    company = get_current_hr_company()
    if not company:
        session.clear()
        return redirect(url_for("login"))

    job = get_owned_job(job_id, company.id)

    # Remove applications tied to this specific job before deleting the job
    Application.query.filter_by(job_id=job.id, company_id=company.id).delete()
    db.session.delete(job)
    db.session.commit()

    flash(f"Deleted job '{job.title}' from {company.name}.", "success")
    return redirect(url_for("dashboard"))


@app.route("/applications/<int:app_id>/status", methods=["POST"])
def update_application_status(app_id):
    company = get_current_hr_company()
    if not company:
        session.clear()
        return redirect(url_for("login"))

    application = get_owned_application(app_id, company.id)
    new_status = request.form.get("status", "").strip()
    allowed_statuses = {"Submitted", "Shortlisted", "Interview", "Rejected"}

    if new_status in allowed_statuses:
        application.status = new_status
        db.session.commit()
        flash(f"Updated {application.full_name}'s status to {new_status}.", "success")

    return redirect(url_for("dashboard"))


@app.route("/logout")
def logout():
    session.clear()
    return redirect(url_for("login"))


if __name__ == "__main__":
    app.run(port=5001, debug=True)