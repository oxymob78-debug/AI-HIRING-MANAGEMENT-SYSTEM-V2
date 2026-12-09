@"
# AI Hiring Management System

A multi-portal hiring and recruitment SaaS platform built with Python, Flask, and SQLite. It provides isolated role-based portals for Applicants, Company HR teams, and the Super Admin while sharing a centralized database.

## Portals & Ports

| Portal | Entry File | Local URL | Default Credentials |
| :--- | :--- | :--- | :--- |
| **Applicant Portal** | `applicant_app.py` | `http://127.0.0.1:5000` | Register via `/signup` |
| **Company HR Portal** | `hr_app.py` | `http://127.0.0.1:5001` | `hr@apexcloud.local` / `HrApex@123` <br> `hr@novafintech.local` / `HrNova@123` |
| **Super Admin Portal** | `superadmin_app.py` | `http://127.0.0.1:5002` | `owner@platform.local` / `Owner@123` |

## Project Structure

```text
AI-HIRING-SYSTEM/
├── applicant_app.py        # Candidate signup, dashboard, and job application portal
├── hr_app.py               # Company HR portal for posting jobs and reviewing applicants
├── superadmin_app.py       # Platform owner portal for managing companies and HR accounts
├── models.py               # Shared SQLAlchemy models and database initialization
├── static/
│   └── style.css           # Shared styling across portals
└── templates/
    ├── applicant/          # Candidate portal templates
    ├── hr/                 # Company HR portal templates
    └── superadmin/         # Super Admin portal templates
