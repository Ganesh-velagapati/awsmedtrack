from flask import Flask, request, session, redirect, url_for, render_template, flash
from werkzeug.security import generate_password_hash, check_password_hash
from datetime import datetime
import smtplib
from email.mime.text import MIMEText
from email.mime.multipart import MIMEMultipart
import logging
import os
from dotenv import load_dotenv
from flask import jsonify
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
            'age': int(age),
            'gender': gender,
            'role': role,
            'created_at': datetime.utcnow().isoformat()
        }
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
    session.pop('email', None)
    session.pop('role', None)
    flash('You have been logged out.', 'success')
    return redirect(url_for('index'))

@app.route('/dashboard')
def dashboard():
    if not is_logged_in():
        return redirect(url_for('login'))

    email = session['email']
    role = session['role']

    try:
        if role == 'doctor':
            appointments = db.get_appointments(email, role)
            # Calculate appointment counts
            pending_count = sum(1 for appt in appointments if appt.get('status', '').lower() == 'pending')
            completed_count = sum(1 for appt in appointments if appt.get('status', '').lower() == 'completed')
            total_count = len(appointments)
            return render_template('doctor_dashboard.html', appointments=appointments, pending_count=pending_count, completed_count=completed_count, total_count=total_count)

        elif role == 'patient':
            appointments = db.get_appointments(email, role)
            # Calculate appointment counts
            pending_count = sum(1 for appt in appointments if appt.get('status', '').lower() == 'pending')
            completed_count = sum(1 for appt in appointments if appt.get('status', '').lower() == 'completed')
            total_count = len(appointments)
            # Get list of doctors for booking new appointments
            doctors = db.get_doctors()
            return render_template('patient_dashboard.html', appointments=appointments, doctors=doctors, pending_count=pending_count, completed_count=completed_count, total_count=total_count)

        return render_template('book_appointment.html')

    except Exception as e:
        logger.error(f"Dashboard error: {e}")
        flash('An error occurred while loading your dashboard.', 'danger')
        return redirect(url_for('login'))

# Route for booking appointments
@app.route('/book_appointment', methods=['GET', 'POST'])
def book_appointment():
    if not is_logged_in():
        flash('Please log in to continue.', 'danger')
        return redirect(url_for('login'))

    if request.method == 'POST':
        doctor_email = request.form['doctor_email']
        doctor_name = request.form['doctor_name']
        appointment_date = request.form['appointment_date']
        symptoms = request.form['symptoms']
        patient_email = session['email']
        patient_name = session['name']

        # Create appointment item
        appointment_data = {
            'doctor_email': doctor_email,
            'doctor_name': doctor_name,
            'patient_email': patient_email,
            'patient_name': patient_name,
            'appointment_date': appointment_date,
            'symptoms': symptoms,
            'status': 'pending',
            'created_at': datetime.utcnow().isoformat()
        }

        try:
            appointment = db.add_appointment(appointment_data)

            # Notify doctor
            notification_msg = (
                f"New appointment booked with Dr. {doctor_name} on {appointment_date}.\n"
                f"Patient: {patient_name}\nSymptoms: {symptoms}"
            )

            send_email(doctor_email, "New Appointment Notification", notification_msg)
            notify(notification_msg, subject="New Appointment Booked")

            flash('Appointment booked successfully.', 'success')
            return redirect(url_for('dashboard'))

        except Exception as e:
            logger.error(f"Failed to book appointment: {e}")
            flash("An error occurred while booking the appointment. Please try again.", "danger")
            return redirect(url_for("book_appointment"))

    # Get list of doctors for selection
    doctors = db.get_doctors()

    return render_template('book_appointment.html', doctors=doctors)

# Root Route
@app.route('/', methods=['GET', 'POST'])
def index():
    if request.method == 'POST':
        # Redirect to login with role
        role = request.form.get('role')
        if role in ['doctor', 'patient']:
            return redirect(url_for('login', role=role))
    return render_template('index.html')

# Route for viewing appointments
@app.route('/view_appointment/<appointment_id>')
def view_appointment(appointment_id):
    try:
        appointment = db.get_appointment(appointment_id)
        if not appointment:
            flash('Appointment not found.', 'danger')
            return redirect(url_for('dashboard'))

        if session['role'] == 'doctor' and appointment['doctor_email'] != session['email']:
            flash('You are not authorized to view this appointment.', 'danger')
            return redirect(url_for('dashboard'))
        elif session['role'] == 'patient' and appointment['patient_email'] != session['email']:
            flash('You are not authorized to view this appointment.', 'danger')
            return redirect(url_for('dashboard'))

        return render_template('view_appointment.html', appointment=appointment)

    except Exception as e:
        logger.error(f"Error retrieving appointment: {e}")
        flash("Error retrieving appointment.", 'danger')
        return redirect(url_for('dashboard'))

# Route for submitting diagnosis
@app.route('/submit_diagnosis/<appointment_id>', methods=['POST'])
def submit_diagnosis(appointment_id):
    """Submit diagnosis for an appointment"""
    try:
        # Validate appointment exists
        appointment = db.get_appointment(appointment_id)
        if not appointment:
            return jsonify({'error': 'Appointment not found'}), 404

        # Validate user is authorized
        if session['role'] != 'doctor' or appointment['doctor_email'] != session['email']:
            return jsonify({'error': 'Unauthorized'}), 403

        # Get diagnosis data
        diagnosis = request.form.get('diagnosis')
        treatment_plan = request.form.get('treatment_plan')
        
        if not diagnosis or not treatment_plan:
            return jsonify({'error': 'Diagnosis and treatment plan are required'}), 400

        # Update appointment
        db.complete_appointment(appointment_id, diagnosis, treatment_plan)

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
def profile():
    email = session['email']
    try:
        user = db.get_user(email)
        if not user:
            flash('User not found', 'danger')
            return redirect(url_for('dashboard'))

        if request.method == 'POST':
            # Update user profile
            name = request.form.get('name')
            age = request.form.get('age')
            gender = request.form.get('gender')
            specialization = request.form.get('specialization') if session['role'] == 'doctor' else None

            db.update_user(
                email,
                name=name,
                age=int(age) if age else None,
                gender=gender,
                specialization=specialization,
            )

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
