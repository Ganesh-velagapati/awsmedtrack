"""Local SQLite storage layer replacing DynamoDB."""

import os
import sqlite3
import uuid
from datetime import datetime

DATABASE_PATH = os.environ.get('DATABASE_PATH', os.path.join(os.path.dirname(os.path.abspath(__file__)), 'medtrack.db'))

SCHEMA = """
CREATE TABLE IF NOT EXISTS users (
    email TEXT PRIMARY KEY,
    name TEXT NOT NULL,
    password TEXT NOT NULL,
    age INTEGER,
    gender TEXT,
    role TEXT NOT NULL,
    specialization TEXT,
    created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS appointments (
    appointment_id TEXT PRIMARY KEY,
    doctor_email TEXT NOT NULL,
    doctor_name TEXT,
    patient_email TEXT NOT NULL,
    patient_name TEXT,
    appointment_date TEXT,
    symptoms TEXT,
    status TEXT NOT NULL,
    diagnosis TEXT,
    treatment_plan TEXT,
    created_at TEXT NOT NULL,
    updated_at TEXT
);
"""


class LocalDatabase:
    """SQLite-backed data access used by the Flask app."""

    def __init__(self, path=DATABASE_PATH):
        self.path = path
        self.init_db()

    def _connect(self):
        connection = sqlite3.connect(self.path)
        connection.row_factory = sqlite3.Row
        return connection

    def init_db(self):
        with self._connect() as connection:
            connection.executescript(SCHEMA)

    def get_user(self, email):
        with self._connect() as connection:
            row = connection.execute('SELECT * FROM users WHERE email = ?', (email,)).fetchone()
        return dict(row) if row else None

    def add_user(self, user_data):
        user = dict(user_data)
        user.setdefault('created_at', datetime.utcnow().isoformat())
        user.setdefault('specialization', None)
        with self._connect() as connection:
            connection.execute(
                'INSERT INTO users (email, name, password, age, gender, role, specialization, created_at)'
                ' VALUES (?, ?, ?, ?, ?, ?, ?, ?)',
                (user['email'], user['name'], user['password'], user.get('age'), user.get('gender'),
                 user['role'], user.get('specialization'), user['created_at']),
            )
        return user

    def update_user(self, email, name=None, age=None, gender=None, specialization=None):
        user = self.get_user(email)
        if not user:
            return None
        updated = {
            'name': name if name is not None else user['name'],
            'age': age if age is not None else user['age'],
            'gender': gender if gender is not None else user['gender'],
            'specialization': specialization if specialization is not None else user['specialization'],
        }
        with self._connect() as connection:
            connection.execute(
                'UPDATE users SET name = ?, age = ?, gender = ?, specialization = ? WHERE email = ?',
                (updated['name'], updated['age'], updated['gender'], updated['specialization'], email),
            )
        return self.get_user(email)

    def get_doctors(self):
        with self._connect() as connection:
            rows = connection.execute("SELECT * FROM users WHERE role = 'doctor' ORDER BY name").fetchall()
        return [dict(row) for row in rows]

    def get_appointment(self, appointment_id):
        with self._connect() as connection:
            row = connection.execute(
                'SELECT * FROM appointments WHERE appointment_id = ?', (appointment_id,)
            ).fetchone()
        return dict(row) if row else None

    def get_appointments(self, email, role):
        column = 'doctor_email' if role == 'doctor' else 'patient_email' if role == 'patient' else None
        if not column:
            return []
        with self._connect() as connection:
            rows = connection.execute(
                f'SELECT * FROM appointments WHERE {column} = ? ORDER BY created_at DESC', (email,)
            ).fetchall()
        return [dict(row) for row in rows]

    def add_appointment(self, appointment_data):
        appointment = dict(appointment_data)
        appointment.setdefault('appointment_id', str(uuid.uuid4()))
        appointment.setdefault('created_at', datetime.utcnow().isoformat())
        appointment.setdefault('status', 'pending')
        with self._connect() as connection:
            connection.execute(
                'INSERT INTO appointments (appointment_id, doctor_email, doctor_name, patient_email,'
                ' patient_name, appointment_date, symptoms, status, created_at)'
                ' VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)',
                (appointment['appointment_id'], appointment['doctor_email'], appointment.get('doctor_name'),
                 appointment['patient_email'], appointment.get('patient_name'),
                 appointment.get('appointment_date'), appointment.get('symptoms'),
                 appointment['status'], appointment['created_at']),
            )
        return appointment

    def complete_appointment(self, appointment_id, diagnosis, treatment_plan):
        with self._connect() as connection:
            connection.execute(
                "UPDATE appointments SET diagnosis = ?, treatment_plan = ?, status = 'completed',"
                ' updated_at = ? WHERE appointment_id = ?',
                (diagnosis, treatment_plan, datetime.utcnow().isoformat(), appointment_id),
            )
        return self.get_appointment(appointment_id)
