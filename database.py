"""Local SQLite storage layer."""

import os
import sqlite3
import uuid
from datetime import datetime

DATABASE_PATH = os.environ.get('DATABASE_PATH', os.path.join(os.path.dirname(os.path.abspath(__file__)), 'medtrack.db'))

APPOINTMENT_STATUSES = ('pending', 'confirmed', 'completed', 'cancelled')

SCHEMA = """
CREATE TABLE IF NOT EXISTS users (
    email TEXT PRIMARY KEY,
    name TEXT NOT NULL,
    password TEXT NOT NULL,
    age INTEGER,
    gender TEXT,
    role TEXT NOT NULL,
    specialization TEXT,
    qualifications TEXT,
    experience_years INTEGER,
    consultation_fee REAL,
    clinic TEXT,
    location TEXT,
    medical_history TEXT,
    allergies TEXT,
    created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS appointments (
    appointment_id TEXT PRIMARY KEY,
    doctor_email TEXT NOT NULL,
    doctor_name TEXT,
    patient_email TEXT NOT NULL,
    patient_name TEXT,
    appointment_date TEXT,
    appointment_time TEXT,
    symptoms TEXT,
    status TEXT NOT NULL,
    diagnosis TEXT,
    treatment_plan TEXT,
    prescription TEXT,
    cancel_reason TEXT,
    created_at TEXT NOT NULL,
    updated_at TEXT
);
"""

# Columns added after the initial release, applied to existing databases on startup.
MIGRATIONS = {
    'users': {
        'qualifications': 'TEXT',
        'experience_years': 'INTEGER',
        'consultation_fee': 'REAL',
        'clinic': 'TEXT',
        'location': 'TEXT',
        'medical_history': 'TEXT',
        'allergies': 'TEXT',
    },
    'appointments': {
        'appointment_time': 'TEXT',
        'prescription': 'TEXT',
        'cancel_reason': 'TEXT',
    },
}

DOCTOR_FIELDS = ('specialization', 'qualifications', 'experience_years', 'consultation_fee', 'clinic', 'location')
PATIENT_FIELDS = ('medical_history', 'allergies')
COMMON_FIELDS = ('name', 'age', 'gender')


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
            for table, columns in MIGRATIONS.items():
                existing = {row['name'] for row in connection.execute(f'PRAGMA table_info({table})')}
                for column, column_type in columns.items():
                    if column not in existing:
                        connection.execute(f'ALTER TABLE {table} ADD COLUMN {column} {column_type}')

    # Users
    def get_user(self, email):
        with self._connect() as connection:
            row = connection.execute('SELECT * FROM users WHERE email = ?', (email,)).fetchone()
        return dict(row) if row else None

    def add_user(self, user_data):
        user = dict(user_data)
        user.setdefault('created_at', datetime.utcnow().isoformat())
        columns = ['email', 'name', 'password', 'age', 'gender', 'role', 'created_at']
        columns += [field for field in DOCTOR_FIELDS + PATIENT_FIELDS if field in user]
        placeholders = ', '.join('?' for _ in columns)
        with self._connect() as connection:
            connection.execute(
                f'INSERT INTO users ({", ".join(columns)}) VALUES ({placeholders})',
                tuple(user.get(column) for column in columns),
            )
        return self.get_user(user['email'])

    def update_user(self, email, **fields):
        """Update any of the common/doctor/patient profile fields that are passed."""
        allowed = COMMON_FIELDS + DOCTOR_FIELDS + PATIENT_FIELDS
        updates = {key: value for key, value in fields.items() if key in allowed and value is not None}
        if not updates:
            return self.get_user(email)
        assignments = ', '.join(f'{key} = ?' for key in updates)
        with self._connect() as connection:
            connection.execute(
                f'UPDATE users SET {assignments} WHERE email = ?', (*updates.values(), email)
            )
        return self.get_user(email)

    def get_doctors(self, query=None, specialization=None, location=None):
        sql = "SELECT * FROM users WHERE role = 'doctor'"
        params = []
        if query:
            sql += ' AND (LOWER(name) LIKE ? OR LOWER(specialization) LIKE ?)'
            params += [f'%{query.lower()}%'] * 2
        if specialization:
            sql += ' AND LOWER(specialization) = ?'
            params.append(specialization.lower())
        if location:
            sql += ' AND (LOWER(location) LIKE ? OR LOWER(clinic) LIKE ?)'
            params += [f'%{location.lower()}%'] * 2
        sql += ' ORDER BY name'
        with self._connect() as connection:
            rows = connection.execute(sql, params).fetchall()
        return [dict(row) for row in rows]

    def get_specializations(self):
        with self._connect() as connection:
            rows = connection.execute(
                "SELECT DISTINCT specialization FROM users"
                " WHERE role = 'doctor' AND specialization IS NOT NULL AND specialization != ''"
                ' ORDER BY specialization'
            ).fetchall()
        return [row['specialization'] for row in rows]

    # Appointments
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
                f'SELECT * FROM appointments WHERE {column} = ?'
                ' ORDER BY appointment_date DESC, appointment_time DESC', (email,)
            ).fetchall()
        return [dict(row) for row in rows]

    def slot_taken(self, doctor_email, appointment_date, appointment_time, exclude_id=None):
        """True when the doctor already has an active appointment at that date and time."""
        if not appointment_time:
            return False
        sql = (
            'SELECT 1 FROM appointments WHERE doctor_email = ? AND appointment_date = ?'
            " AND appointment_time = ? AND status != 'cancelled'"
        )
        params = [doctor_email, appointment_date, appointment_time]
        if exclude_id:
            sql += ' AND appointment_id != ?'
            params.append(exclude_id)
        with self._connect() as connection:
            return connection.execute(sql, params).fetchone() is not None

    def add_appointment(self, appointment_data):
        appointment = dict(appointment_data)
        appointment.setdefault('appointment_id', str(uuid.uuid4()))
        appointment.setdefault('created_at', datetime.utcnow().isoformat())
        appointment.setdefault('status', 'pending')
        with self._connect() as connection:
            connection.execute(
                'INSERT INTO appointments (appointment_id, doctor_email, doctor_name, patient_email,'
                ' patient_name, appointment_date, appointment_time, symptoms, status, created_at)'
                ' VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)',
                (appointment['appointment_id'], appointment['doctor_email'], appointment.get('doctor_name'),
                 appointment['patient_email'], appointment.get('patient_name'),
                 appointment.get('appointment_date'), appointment.get('appointment_time'),
                 appointment.get('symptoms'), appointment['status'], appointment['created_at']),
            )
        return self.get_appointment(appointment['appointment_id'])

    def set_status(self, appointment_id, status, cancel_reason=None):
        if status not in APPOINTMENT_STATUSES:
            raise ValueError(f'Unknown appointment status: {status}')
        with self._connect() as connection:
            connection.execute(
                'UPDATE appointments SET status = ?, cancel_reason = ?, updated_at = ?'
                ' WHERE appointment_id = ?',
                (status, cancel_reason, datetime.utcnow().isoformat(), appointment_id),
            )
        return self.get_appointment(appointment_id)

    def reschedule_appointment(self, appointment_id, appointment_date, appointment_time):
        with self._connect() as connection:
            connection.execute(
                "UPDATE appointments SET appointment_date = ?, appointment_time = ?, status = 'pending',"
                ' updated_at = ? WHERE appointment_id = ?',
                (appointment_date, appointment_time, datetime.utcnow().isoformat(), appointment_id),
            )
        return self.get_appointment(appointment_id)

    def complete_appointment(self, appointment_id, diagnosis, treatment_plan, prescription=None):
        with self._connect() as connection:
            connection.execute(
                "UPDATE appointments SET diagnosis = ?, treatment_plan = ?, prescription = ?,"
                " status = 'completed', updated_at = ? WHERE appointment_id = ?",
                (diagnosis, treatment_plan, prescription, datetime.utcnow().isoformat(), appointment_id),
            )
        return self.get_appointment(appointment_id)
