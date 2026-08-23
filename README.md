# Healthcare App (MedTrack)

A Flask-based doctor appointment and healthcare management platform. Patients register, search doctors by name, specialization or location, book time slots, and read the prescriptions their doctor writes; doctors manage their bookings through a pending → confirmed → completed lifecycle and record diagnosis, treatment plan and prescription.

It runs entirely on your local machine — no AWS account, DynamoDB, or SNS required. Data is stored in a local SQLite file (`medtrack.db`) and survives restarts.

## Prerequisites

- Python 3.8 or higher

## Setup Instructions

1. Create a virtual environment:
```bash
python -m venv venv
source venv/bin/activate  # On Windows: venv\Scripts\activate
```

2. Install dependencies:
```bash
pip install -r requirements.txt
```

3. (Optional) Adjust `.env` — sensible local defaults are already provided:
```
SECRET_KEY=change_me_to_a_random_string
FLASK_ENV=development
PORT=5000
DATABASE_PATH=medtrack.db
ENABLE_EMAIL=False
```

4. Run the application:
```bash
python app.py
```

Then open http://127.0.0.1:5000 in your browser. The SQLite database (`medtrack.db`) and its tables are created automatically on first run.

## Demo Account

A doctor account is seeded on first run:

- Email: `raju@gmail.com`
- Password: `doctor123`
- Role: doctor

Register your own patient account from the app to book appointments.

## Features

- Role-based registration and login for patients and doctors
- Doctor profiles: specialization, qualifications, experience, consultation fee, clinic, location
- Patient profiles: age, gender, medical history, allergies
- Doctor directory with search by name/specialization and filters for specialization and location
- Appointment booking with date and time, past-date and double-booking rejection
- Appointment lifecycle: pending, confirmed, completed, cancelled (with cancellation reason)
- Patient reschedule and cancel; doctor confirm and cancel
- Diagnosis, treatment plan and prescription recorded by the doctor and visible to the patient
- Dashboards with appointment counts and status tabs
- Optional email notifications (disabled by default; set `ENABLE_EMAIL=True` and SMTP credentials to enable). Other notifications are written to `app.log`.

## Project Structure

- `app.py`: Main Flask application
- `database.py`: Local SQLite storage layer
- `template/`: HTML templates
- `static/`: CSS, JavaScript, and other static files
- `requirements.txt`: Python dependencies
- `.env`: Environment variables

## Deploying to Render (free)

The app is a Flask server, so it needs a **Web Service** on Render, not a Static Site.

1. Render dashboard → **+ New** → **Blueprint**, pick this repo, branch `main`. `render.yaml` supplies the settings.
   Or **+ New** → **Web Service** and enter them manually: Language `Python 3`, Build `pip install -r requirements.txt`, Start `gunicorn app:app --bind 0.0.0.0:$PORT`, Instance type `Free`, and a `SECRET_KEY` environment variable.
2. Open the `https://<name>.onrender.com` URL Render gives you.

On the free instance type the filesystem is ephemeral: the SQLite database is recreated (empty, with the seeded doctor) on every deploy and after the service sleeps. Attach a Render disk or switch to a hosted Postgres for durable data.

## Notes

- `medtrack.db` holds all local data; delete the file to reset the app.
- Use a real random `SECRET_KEY` and app-specific passwords if you enable email.
