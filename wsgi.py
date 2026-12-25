from werkzeug.middleware.dispatcher import DispatcherMiddleware
from applicant_app import app as applicant_app
from hr_app import app as hr_app
from superadmin_app import app as superadmin_app

# This combines all 3 apps into ONE app
app = DispatcherMiddleware(
    applicant_app,
    {
        "/hr": hr_app,
        "/superadmin": superadmin_app,
    },
)