# Healthcare App (MedTrack)

A Flask-based healthcare application that allows patients to book appointments with doctors and track their medical history. It runs entirely on your local machine — no AWS account, DynamoDB, or SNS required. Data is stored in a local SQLite file.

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

- User registration and authentication
- Patient appointment booking
- Doctor dashboard for managing appointments
- Diagnosis and treatment plan submission
- Profile management for both doctors and patients
- Optional email notifications (disabled by default; set `ENABLE_EMAIL=True` and SMTP credentials to enable). Other notifications are written to `app.log`.

## Project Structure

- `app.py`: Main Flask application
- `database.py`: Local SQLite storage layer
- `template/`: HTML templates
- `static/`: CSS, JavaScript, and other static files
- `requirements.txt`: Python dependencies
- `.env`: Environment variables

## Notes

- `medtrack.db` holds all local data; delete the file to reset the app.
- Use a real random `SECRET_KEY` and app-specific passwords if you enable email.
