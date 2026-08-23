from flask import Flask, request, session, redirect, url_for, render_template, flash
from werkzeug.security import generate_password_hash, check_password_hash
from datetime import datetime
import smtplib
from email.mime.text import MIMEText
from email.mime.multipart import MIMEMultipart
import logging
import os
from functools import wraps
from dotenv import load_dotenv
from database import LocalDatabase

# Load environment variables
load_dotenv()

# Flask App Initialization
app = Flask(__name__, template_folder='template')
app.secret_key = os.environ.get('SECRET_KEY', 'temporary_key_for_development')

# Register is_logged_in as a template global
@app.context_processor
def inject_is_logged_in():
    return dict(is_logged_in=is_logged_in)

# Email Configuration
SMTP_SERVER = os.environ.get('SMTP_SERVER', 'smtp.gmail.com')
SMTP_PORT = int(os.environ.get('SMTP_PORT', 587))
SENDER_EMAIL = os.environ.get('SENDER_EMAIL')
SENDER_PASSWORD = os.environ.get('SENDER_PASSWORD')
ENABLE_EMAIL = os.environ.get('ENABLE_EMAIL', 'False').lower() == 'true'

# Local database (SQLite file on this machine)
db = LocalDatabase()

# Seed a demo doctor account on first run
if not db.get_user('raju@gmail.com'):
    db.add_user({
        'email': 'raju@gmail.com',
        'name': 'Raju',
        'password': generate_password_hash('doctor123'),
        'age': 45,
        'gender': 'male',
        'role': 'doctor',
        'specialization': 'Cardiologist',
    })

# Logging Configuration
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s',
    handlers=[
        logging.FileHandler("app.log"),
        logging.StreamHandler()
    ]
)
logger = logging.getLogger(__name__)

# Helper Functions
# -------------------------------
def is_logged_in():
    return 'email' in session and 'role' in session

def login_required(role=None):
    """Require a logged in session, optionally with a specific role."""
    def decorator(view):
        @wraps(view)
        def wrapper(*args, **kwargs):
            if not is_logged_in():
                flash('Please log in to continue.', 'danger')
                return redirect(url_for('login'))
            if role and session['role'] != role:
                flash('You are not authorized to access that page.', 'danger')
                return redirect(url_for('dashboard'))
            return view(*args, **kwargs)
        return wrapper
    return decorator

def parse_int(value):
    try:
        return int(value)
    except (TypeError, ValueError):
        return None

def parse_float(value):
    try:
        return float(value)
    except (TypeError, ValueError):
        return None

def get_user_role(email):
    user = db.get_user(email)
    return user['role'] if user else None

def send_email(to_email, subject, body):
    if not ENABLE_EMAIL:
        logger.info(f"[Email Skipped] Subject: {subject} to {to_email}")
        return

    try:
        msg = MIMEMultipart()
        msg['From'] = SENDER_EMAIL
        msg['To'] = to_email
        msg['Subject'] = subject
        msg.attach(MIMEText(body, 'plain'))

        server = smtplib.SMTP(SMTP_SERVER, SMTP_PORT)
        server.starttls()
        server.login(SENDER_EMAIL, SENDER_PASSWORD)
        server.sendmail(SENDER_EMAIL, to_email, msg.as_string())
        server.quit()

        logger.info(f"Email sent to {to_email}")
    except Exception as e:
        logger.error(f"Email sending failed: {e}")

def notify(message, subject="MedTrack Notification"):
    """Notifications are written to the local app log."""
    logger.info(f"[Notification] {subject}: {message}")

# Registration Route
@app.route('/register', methods=['GET', 'POST'])
def register():
    if is_logged_in():
        return redirect(url_for('dashboard'))

    if request.method == 'POST':
        name = request.form['name']
        email = request.form['email']
        password = request.form['password']
        age = request.form['age']
        gender = request.form['gender']
        role = request.form['role']

        # Check if user already exists
        existing_user = db.get_user(email)
        if existing_user:
            flash('Email already registered', 'danger')
            return redirect(url_for('register'))

        # Create new user
        user_data = {
            'email': email,
            'name': name,
            'password': generate_password_hash(password),
            'age': parse_int(age),
            'gender': gender,
            'role': role,
            'created_at': datetime.utcnow().isoformat()
        }
        if role == 'doctor':
            user_data.update({
                'specialization': request.form.get('specialization'),
                'qualifications': request.form.get('qualifications'),
                'experience_years': parse_int(request.form.get('experience_years')),
                'consultation_fee': parse_float(request.form.get('consultation_fee')),
                'clinic': request.form.get('clinic'),
                'location': request.form.get('location'),
            })
        else:
            user_data.update({
                'medical_history': request.form.get('medical_history'),
                'allergies': request.form.get('allergies'),
            })
        db.add_user(user_data)

        # Send welcome email
        send_email(email, 'Welcome to HealthCare App', 
            f"Dear {name},\n\nWelcome to our healthcare application!\n\nYour account has been successfully created.\n\nBest regards,\nHealthCare App Team")

        flash('Registration successful! Please login.', 'success')
        return redirect(url_for('login'))

    return render_template('register.html')

# Login User (Doctor/Patient)
@app.route('/login', methods=['GET', 'POST'])
def login():
    if is_logged_in():
        return redirect(url_for('dashboard'))

    if request.method == 'POST':
        email = request.form['email']
        password = request.form['password']
        role = request.form['role']
        
        user = db.get_user(email)
        if user and check_password_hash(user['password'], password) and user['role'] == role:
            session['email'] = email
            session['role'] = role
            session['name'] = user.get('name', '')
            flash('Login successful!', 'success')
            return redirect(url_for('dashboard'))
        flash('Invalid email, password, or role', 'danger')
    
    return render_template('login.html')

# Logout User
@app.route('/logout')
def logout():
    session.clear()
    flash('You have been logged out.', 'success')
    return redirect(url_for('index'))

def count_by_status(appointments, status):
    return sum(1 for appt in appointments if (appt.get('status') or '').lower() == status)

@app.route('/dashboard')
@login_required()
def dashboard():
    email = session['email']
    role = session['role']

    try:
        appointments = db.get_appointments(email, role)
        counts = {
            'pending_count': count_by_status(appointments, 'pending'),
            'confirmed_count': count_by_status(appointments, 'confirmed'),
            'completed_count': count_by_status(appointments, 'completed'),
            'cancelled_count': count_by_status(appointments, 'cancelled'),
            'total_count': len(appointments),
        }

        if role == 'doctor':
            return render_template('doctor_dashboard.html', appointments=appointments, **counts)

        doctors = db.get_doctors(
            query=request.args.get('doctor_search'),
            specialization=request.args.get('specialization'),
            location=request.args.get('location'),
        )
        return render_template(
            'patient_dashboard.html',
            appointments=appointments,
            doctors=doctors,
            specializations=db.get_specializations(),
            filters=request.args,
            **counts,
        )

    except Exception as e:
        logger.error(f"Dashboard error: {e}")
        flash('An error occurred while loading your dashboard.', 'danger')
        return redirect(url_for('login'))

# Doctor directory with search and filters
@app.route('/doctors')
@login_required()
def doctors():
    return render_template(
        'doctors.html',
        doctors=db.get_doctors(
            query=request.args.get('q'),
            specialization=request.args.get('specialization'),
            location=request.args.get('location'),
        ),
        specializations=db.get_specializations(),
        filters=request.args,
    )

# Route for booking appointments
@app.route('/book_appointment', methods=['GET', 'POST'])
@login_required('patient')
def book_appointment():
    def booking_form(form=None):
        return render_template(
            'book_appointment.html',
            doctors=db.get_doctors(),
            selected_doctor=request.args.get('doctor_email', ''),
            form=form if form is not None else {},
        )

    if request.method == 'POST':
        doctor_email = request.form['doctor_email']
        appointment_date = request.form['appointment_date']
        appointment_time = request.form.get('appointment_time')
        symptoms = request.form['symptoms']
        patient_email = session['email']
        patient_name = session['name']

        doctor = db.get_user(doctor_email)
        if not doctor or doctor['role'] != 'doctor':
            flash('Please choose a valid doctor.', 'danger')
            return booking_form(request.form)

        if appointment_date < datetime.utcnow().date().isoformat():
            flash('Please choose a date in the future.', 'danger')
            return booking_form(request.form)

        if db.slot_taken(doctor_email, appointment_date, appointment_time):
            flash('That slot is already booked. Please pick another time.', 'danger')
            return booking_form(request.form)

        try:
            db.add_appointment({
                'doctor_email': doctor_email,
                'doctor_name': doctor['name'],
                'patient_email': patient_email,
                'patient_name': patient_name,
                'appointment_date': appointment_date,
                'appointment_time': appointment_time,
                'symptoms': symptoms,
                'status': 'pending',
            })

            notification_msg = (
                f"New appointment booked with Dr. {doctor['name']} on {appointment_date} {appointment_time or ''}.\n"
                f"Patient: {patient_name}\nSymptoms: {symptoms}"
            )
            send_email(doctor_email, "New Appointment Notification", notification_msg)
            notify(notification_msg, subject="New Appointment Booked")

            flash('Appointment booked successfully.', 'success')
            return redirect(url_for('dashboard'))

        except Exception as e:
            logger.error(f"Failed to book appointment: {e}")
            flash("An error occurred while booking the appointment. Please try again.", "danger")
            return booking_form(request.form)

    return booking_form()

# Root Route
@app.route('/', methods=['GET', 'POST'])
def index():
    if request.method == 'POST':
        # Redirect to login with role
        role = request.form.get('role')
        if role in ['doctor', 'patient']:
            return redirect(url_for('login', role=role))
    return render_template('index.html')

def load_own_appointment(appointment_id):
    """Return the appointment when it belongs to the logged in user, else None."""
    appointment = db.get_appointment(appointment_id)
    if not appointment:
        return None
    owner = 'doctor_email' if session['role'] == 'doctor' else 'patient_email'
    return appointment if appointment[owner] == session['email'] else None

# Route for viewing appointments
@app.route('/view_appointment/<appointment_id>')
@login_required()
def view_appointment(appointment_id):
    appointment = load_own_appointment(appointment_id)
    if not appointment:
        flash('Appointment not found.', 'danger')
        return redirect(url_for('dashboard'))

    return render_template('view_appointment.html', appointment=appointment)

# Doctor confirms a pending appointment
@app.route('/appointment/<appointment_id>/confirm', methods=['POST'])
@login_required('doctor')
def confirm_appointment(appointment_id):
    appointment = load_own_appointment(appointment_id)
    if not appointment:
        flash('Appointment not found.', 'danger')
        return redirect(url_for('dashboard'))

    if appointment['status'] != 'pending':
        flash('Only pending appointments can be confirmed.', 'danger')
        return redirect(url_for('view_appointment', appointment_id=appointment_id))

    db.set_status(appointment_id, 'confirmed')
    message = (
        f"Your appointment with Dr. {appointment['doctor_name']} on {appointment['appointment_date']} "
        f"{appointment['appointment_time'] or ''} is confirmed."
    )
    send_email(appointment['patient_email'], 'Appointment Confirmed', message)
    notify(message, subject='Appointment Confirmed')
    flash('Appointment confirmed.', 'success')
    return redirect(url_for('view_appointment', appointment_id=appointment_id))

# Either party cancels an appointment
@app.route('/appointment/<appointment_id>/cancel', methods=['POST'])
@login_required()
def cancel_appointment(appointment_id):
    appointment = load_own_appointment(appointment_id)
    if not appointment:
        flash('Appointment not found.', 'danger')
        return redirect(url_for('dashboard'))

    if appointment['status'] in ('completed', 'cancelled'):
        flash('This appointment can no longer be cancelled.', 'danger')
        return redirect(url_for('view_appointment', appointment_id=appointment_id))

    reason = request.form.get('cancel_reason') or f"Cancelled by {session['role']}"
    db.set_status(appointment_id, 'cancelled', cancel_reason=reason)

    other_party = appointment['patient_email'] if session['role'] == 'doctor' else appointment['doctor_email']
    message = (
        f"Appointment on {appointment['appointment_date']} {appointment['appointment_time'] or ''} "
        f"was cancelled. Reason: {reason}"
    )
    send_email(other_party, 'Appointment Cancelled', message)
    notify(message, subject='Appointment Cancelled')
    flash('Appointment cancelled.', 'success')
    return redirect(url_for('view_appointment', appointment_id=appointment_id))

# Patient reschedules an appointment
@app.route('/appointment/<appointment_id>/reschedule', methods=['POST'])
@login_required('patient')
def reschedule_appointment(appointment_id):
    appointment = load_own_appointment(appointment_id)
    if not appointment:
        flash('Appointment not found.', 'danger')
        return redirect(url_for('dashboard'))

    if appointment['status'] in ('completed', 'cancelled'):
        flash('This appointment can no longer be rescheduled.', 'danger')
        return redirect(url_for('view_appointment', appointment_id=appointment_id))

    appointment_date = request.form.get('appointment_date')
    appointment_time = request.form.get('appointment_time')
    if not appointment_date:
        flash('Please choose a new date.', 'danger')
        return redirect(url_for('view_appointment', appointment_id=appointment_id))

    if appointment_date < datetime.utcnow().date().isoformat():
        flash('Please choose a date in the future.', 'danger')
        return redirect(url_for('view_appointment', appointment_id=appointment_id))

    if db.slot_taken(appointment['doctor_email'], appointment_date, appointment_time, exclude_id=appointment_id):
        flash('That slot is already booked. Please pick another time.', 'danger')
        return redirect(url_for('view_appointment', appointment_id=appointment_id))

    db.reschedule_appointment(appointment_id, appointment_date, appointment_time)
    message = (
        f"{appointment['patient_name']} moved their appointment to {appointment_date} {appointment_time or ''}."
    )
    send_email(appointment['doctor_email'], 'Appointment Rescheduled', message)
    notify(message, subject='Appointment Rescheduled')
    flash('Appointment rescheduled. Waiting for the doctor to confirm.', 'success')
    return redirect(url_for('view_appointment', appointment_id=appointment_id))

# Route for submitting diagnosis
@app.route('/submit_diagnosis/<appointment_id>', methods=['POST'])
@login_required('doctor')
def submit_diagnosis(appointment_id):
    """Submit diagnosis for an appointment"""
    try:
        appointment = load_own_appointment(appointment_id)
        if not appointment:
            flash('Appointment not found.', 'danger')
            return redirect(url_for('dashboard'))

        # Get diagnosis data
        diagnosis = request.form.get('diagnosis')
        treatment_plan = request.form.get('treatment_plan')
        prescription = request.form.get('prescription')

        if not diagnosis or not treatment_plan:
            flash('Diagnosis and treatment plan are required.', 'danger')
            return redirect(url_for('view_appointment', appointment_id=appointment_id))

        # Update appointment
        db.complete_appointment(appointment_id, diagnosis, treatment_plan, prescription)

        # Send email notification
        if ENABLE_EMAIL:
            patient_email = appointment['patient_email']
            patient_name = appointment.get('patient_name', 'Patient')
            doctor_name = session.get('name', 'your doctor')

            patient_msg = (
                f"Dear {patient_name},\n\n"
                f"Your appointment with Dr. {doctor_name} has been completed.\n\n"
                f"Diagnosis: {diagnosis}\n\n"
                f"Treatment Plan: {treatment_plan}\n\n"
            )
            send_email(patient_email, "Appointment Completed - Diagnosis Available", patient_msg)

        flash("Diagnosis submitted successfully.", "success")
        return redirect(url_for("dashboard"))

    except Exception as e:
        logger.error(f"Submit diagnosis error: {e}")
        flash("An error occurred while submitting the diagnosis. Please try again.", "danger")
        return redirect(url_for("dashboard"))

@app.route('/profile', methods=['GET', 'POST'])
@login_required()
def profile():
    email = session['email']
    try:
        user = db.get_user(email)
        if not user:
            flash('User not found', 'danger')
            return redirect(url_for('dashboard'))

        if request.method == 'POST':
            name = request.form.get('name')
            updates = {
                'name': name,
                'age': parse_int(request.form.get('age')),
                'gender': request.form.get('gender'),
            }
            if session['role'] == 'doctor':
                updates.update({
                    'specialization': request.form.get('specialization'),
                    'qualifications': request.form.get('qualifications'),
                    'experience_years': parse_int(request.form.get('experience_years')),
                    'consultation_fee': parse_float(request.form.get('consultation_fee')),
                    'clinic': request.form.get('clinic'),
                    'location': request.form.get('location'),
                })
            else:
                updates.update({
                    'medical_history': request.form.get('medical_history'),
                    'allergies': request.form.get('allergies'),
                })

            db.update_user(email, **updates)

            # Reflect name change in session
            session['name'] = name
            flash('Profile updated successfully.', 'success')
            return redirect(url_for('profile'))

        return render_template('profile.html', user=user)

    except Exception as e:
        logger.error(f"Profile error: {e}")
        flash('An error occurred. Please try again.', 'danger')
        return redirect(url_for('dashboard'))

# Health check endpoint
@app.route('/health')
def health():
    return {'status': 'healthy'}, 200

# Run the Flask app locally
if __name__ == '__main__':
    port = int(os.environ.get('PORT', 5000))
    app.run(host='127.0.0.1', port=port, debug=True)
