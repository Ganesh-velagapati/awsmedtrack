"""Ad-hoc smoke test for the local MedTrack flows (not committed)."""
import os
import re
import sys

os.environ['DATABASE_PATH'] = '/tmp/smoke_medtrack.db'
if os.path.exists('/tmp/smoke_medtrack.db'):
    os.remove('/tmp/smoke_medtrack.db')

import app as app_module

app_module.app.config['TESTING'] = True
client = app_module.app.test_client()


def check(name, cond, extra=''):
    print(('PASS' if cond else 'FAIL'), name, extra if not cond else '')
    if not cond:
        sys.exit(1)


# anonymous access
r = client.get('/login?role=patient')
check('login role prefilled', b'value="patient" selected' in r.data)

r = client.get('/profile')
check('anon profile redirects', r.status_code == 302 and '/login' in r.headers['Location'])

# register patient
r = client.post('/register', data={
    'name': 'Pat', 'email': 'pat@example.com', 'password': 'pw', 'age': '30',
    'gender': 'male', 'role': 'patient', 'medical_history': 'asthma', 'allergies': 'peanuts'
}, follow_redirects=True)
check('patient register', b'Registration successful' in r.data)

# register doctor
r = client.post('/register', data={
    'name': 'Who', 'email': 'who@example.com', 'password': 'pw', 'age': '50',
    'gender': 'female', 'role': 'doctor', 'specialization': 'Neurology',
    'qualifications': 'MBBS', 'experience_years': '12', 'consultation_fee': '250',
    'clinic': 'City Clinic', 'location': 'Hyderabad'
}, follow_redirects=True)
check('doctor register', b'Registration successful' in r.data)

# patient login
client.post('/login', data={'email': 'pat@example.com', 'password': 'pw', 'role': 'patient'})
r = client.get('/dashboard')
check('patient dashboard lists doctors', b'Neurology' in r.data and b'City Clinic' in r.data)

r = client.get('/doctors?q=neuro')
check('doctor search', b'Dr. Who' in r.data)
r = client.get('/doctors?specialization=Cardiologist')
check('doctor filter excludes', b'Dr. Who' not in r.data)

r = client.get('/book_appointment?doctor_email=who@example.com')
check('booking page preselects', b'selected' in r.data and b'appointment_time' in r.data)

r = client.post('/book_appointment', data={
    'doctor_email': 'who@example.com', 'appointment_date': '2099-01-01',
    'appointment_time': '10:00', 'symptoms': 'headache'}, follow_redirects=True)
check('book appointment', b'booked successfully' in r.data)

# duplicate slot
r = client.post('/book_appointment', data={
    'doctor_email': 'who@example.com', 'appointment_date': '2099-01-01',
    'appointment_time': '10:00', 'symptoms': 'headache again'}, follow_redirects=True)
check('duplicate slot blocked', b'already booked' in r.data)

# past date
r = client.post('/book_appointment', data={
    'doctor_email': 'who@example.com', 'appointment_date': '2000-01-01',
    'appointment_time': '10:00', 'symptoms': 'x'}, follow_redirects=True)
check('past date blocked', b'date in the future' in r.data)
check('rejected booking keeps input', b'headache again' not in r.data and b'>x</textarea>' in r.data)

appt_id = re.search(rb'/view_appointment/([0-9a-f-]+)', client.get('/dashboard').data).group(1).decode()

r = client.get('/view_appointment/' + appt_id)
check('patient sees no diagnosis form', b'Record Diagnosis' not in r.data)
check('patient sees reschedule', b'Reschedule' in r.data)

# patient cannot submit diagnosis
r = client.post('/submit_diagnosis/' + appt_id, data={'diagnosis': 'x', 'treatment_plan': 'y'}, follow_redirects=True)
check('patient blocked from diagnosis', b'not authorized' in r.data)

# reschedule
r = client.post('/appointment/%s/reschedule' % appt_id,
                data={'appointment_date': '2099-02-02', 'appointment_time': '11:30'},
                follow_redirects=True)
check('reschedule', b'rescheduled' in r.data and b'2099-02-02' in r.data)

client.get('/logout')

# doctor flow
client.post('/login', data={'email': 'who@example.com', 'password': 'pw', 'role': 'doctor'})
r = client.get('/dashboard')
check('doctor sees pending appointment', b'Pat' in r.data and b'Pending' in r.data)

r = client.post('/appointment/%s/confirm' % appt_id, follow_redirects=True)
check('confirm', b'Appointment confirmed' in r.data and b'Confirmed' in r.data)

r = client.post('/submit_diagnosis/' + appt_id, data={
    'diagnosis': 'Migraine', 'treatment_plan': 'Rest', 'prescription': 'Ibuprofen 200mg'},
    follow_redirects=True)
check('diagnosis submitted', b'Diagnosis submitted' in r.data)

r = client.get('/view_appointment/' + appt_id)
check('prescription persisted', b'Ibuprofen 200mg' in r.data and b'Completed' in r.data)

# doctor profile update
r = client.post('/profile', data={
    'name': 'Who', 'age': '51', 'gender': 'female', 'specialization': 'Neurology',
    'qualifications': 'MBBS, MD', 'experience_years': '13', 'consultation_fee': '300',
    'clinic': 'Metro Clinic', 'location': 'Chennai'}, follow_redirects=True)
check('doctor profile update', b'Metro Clinic' in r.data and b'MBBS, MD' in r.data)

# doctor cannot reschedule
r = client.post('/appointment/%s/reschedule' % appt_id,
                data={'appointment_date': '2099-03-03'}, follow_redirects=True)
check('doctor blocked from reschedule', b'not authorized' in r.data)

client.get('/logout')

# other patient cannot view appointment
client.post('/register', data={'name': 'Eve', 'email': 'eve@example.com', 'password': 'pw',
                               'age': '22', 'gender': 'female', 'role': 'patient'})
client.post('/login', data={'email': 'eve@example.com', 'password': 'pw', 'role': 'patient'})
r = client.get('/view_appointment/' + appt_id, follow_redirects=True)
check('cross-user access blocked', b'Appointment not found' in r.data)

# patient profile update
r = client.post('/profile', data={'name': 'Eve', 'age': '23', 'gender': 'female',
                                  'medical_history': 'none', 'allergies': 'dust'},
                follow_redirects=True)
check('patient profile update', b'dust' in r.data)

# cancel flow on a fresh appointment
r = client.post('/book_appointment', data={
    'doctor_email': 'who@example.com', 'appointment_date': '2099-04-04',
    'appointment_time': '09:00', 'symptoms': 'cough'}, follow_redirects=True)
new_id = re.findall(rb'/view_appointment/([0-9a-f-]+)', client.get('/dashboard').data)[-1].decode()
r = client.post('/appointment/%s/cancel' % new_id, data={'cancel_reason': 'travel'}, follow_redirects=True)
check('cancel', b'Appointment cancelled' in r.data and b'travel' in r.data)

print('ALL SMOKE TESTS PASSED')
