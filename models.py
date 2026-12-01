from datetime import datetime
from flask_sqlalchemy import SQLAlchemy

db = SQLAlchemy()


class User(db.Model):
    __tablename__ = 'users'

    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(120), nullable=False)
    email = db.Column(db.String(120), unique=True, nullable=False)
    password = db.Column(db.String(200), nullable=False)
    role = db.Column(db.String(20), nullable=False)  # 'admin', 'examiner', 'student'
    roll_no = db.Column(db.String(50), nullable=True)
    department = db.Column(db.String(100), nullable=True)
    contact_details = db.Column(db.String(100), nullable=True)
    status = db.Column(db.String(30), default='Active', nullable=False)  # 'Active', 'Deactivated'

    examiner_profile = db.relationship('ExaminerProfile', backref='user', uselist=False, cascade='all, delete-orphan')
    bookings = db.relationship('Booking', backref='student', lazy=True, cascade='all, delete-orphan')


class ExaminerProfile(db.Model):
    __tablename__ = 'examiner_profiles'

    examiner_id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey('users.id'), unique=True, nullable=False)
    name = db.Column(db.String(120), nullable=False)
    contact_details = db.Column(db.String(100), nullable=True)
    status = db.Column(db.String(30), default='Pending', nullable=False)  # 'Pending', 'Approved', 'Deactivated'

    examinations = db.relationship('Examination', backref='examiner', lazy=True)
    slots = db.relationship('ExaminationSlot', backref='examiner', lazy=True)


class Course(db.Model):
    __tablename__ = 'courses'

    course_id = db.Column(db.Integer, primary_key=True)
    course_code = db.Column(db.String(30), unique=True, nullable=False)
    course_name = db.Column(db.String(150), nullable=False)
    description = db.Column(db.Text, nullable=True)
    status = db.Column(db.String(20), default='Active', nullable=False)  # 'Active', 'Inactive'

    examinations = db.relationship('Examination', backref='course', lazy=True, cascade='all, delete-orphan')


class Examination(db.Model):
    __tablename__ = 'examinations'

    exam_id = db.Column(db.Integer, primary_key=True)
    course_id = db.Column(db.Integer, db.ForeignKey('courses.course_id'), nullable=False)
    examiner_id = db.Column(db.Integer, db.ForeignKey('examiner_profiles.examiner_id'), nullable=False)
    examination_name = db.Column(db.String(150), nullable=False)
    examination_type = db.Column(db.String(50), nullable=False)  # 'Viva', 'Practical', 'Project Demo', 'Assessment'
    duration = db.Column(db.Integer, nullable=False)  # in minutes
    maximum_marks = db.Column(db.Integer, nullable=False)
    exam_date = db.Column(db.String(20), nullable=False)
    slot_creation_start_date = db.Column(db.String(20), nullable=False)
    slot_creation_end_date = db.Column(db.String(20), nullable=False)
    slot_booking_start_date = db.Column(db.String(20), nullable=False)
    slot_booking_end_date = db.Column(db.String(20), nullable=False)
    status = db.Column(db.String(30), default='Draft', nullable=False)  # 'Draft', 'Slot Creation', 'Booking Open', 'Closed', 'Completed'

    slot_creation_open = db.Column(db.Boolean, default=False)
    booking_open = db.Column(db.Boolean, default=False)
    results_published = db.Column(db.Boolean, default=False)

    rubrics = db.relationship('ExaminationRubric', backref='examination', lazy=True, cascade='all, delete-orphan')
    slots = db.relationship('ExaminationSlot', backref='examination', lazy=True, cascade='all, delete-orphan')


class ExaminationRubric(db.Model):
    __tablename__ = 'examination_rubrics'

    rubric_id = db.Column(db.Integer, primary_key=True)
    exam_id = db.Column(db.Integer, db.ForeignKey('examinations.exam_id'), nullable=False)
    criterion_name = db.Column(db.String(150), nullable=False)
    maximum_marks = db.Column(db.Integer, nullable=False)
    weightage = db.Column(db.Integer, default=0)
    description = db.Column(db.Text, nullable=True)


class ExaminationSlot(db.Model):
    __tablename__ = 'examination_slots'

    slot_id = db.Column(db.Integer, primary_key=True)
    exam_id = db.Column(db.Integer, db.ForeignKey('examinations.exam_id'), nullable=False)
    examiner_id = db.Column(db.Integer, db.ForeignKey('examiner_profiles.examiner_id'), nullable=False)
    date = db.Column(db.String(20), nullable=False)
    start_time = db.Column(db.String(20), nullable=False)
    end_time = db.Column(db.String(20), nullable=False)
    maximum_student_capacity = db.Column(db.Integer, default=1, nullable=False)
    available_seats = db.Column(db.Integer, default=1, nullable=False)
    status = db.Column(db.String(20), default='Available', nullable=False)  # 'Available', 'Full', 'Cancelled', 'Completed'

    bookings = db.relationship('Booking', backref='slot', lazy=True, cascade='all, delete-orphan')


class Booking(db.Model):
    __tablename__ = 'bookings'

    booking_id = db.Column(db.Integer, primary_key=True)
    student_id = db.Column(db.Integer, db.ForeignKey('users.id'), nullable=False)
    slot_id = db.Column(db.Integer, db.ForeignKey('examination_slots.slot_id'), nullable=False)
    booking_date = db.Column(db.String(30), default=lambda: datetime.now().strftime('%Y-%m-%d %H:%M'))
    status = db.Column(db.String(20), default='Booked', nullable=False)  # 'Booked', 'Cancelled', 'Completed'

    evaluated = db.Column(db.Boolean, default=False)
    total_marks = db.Column(db.Float, nullable=True)
    remarks = db.Column(db.Text, nullable=True)

    rubric_marks = db.relationship('EvaluationMark', backref='booking', lazy=True, cascade='all, delete-orphan')


class EvaluationMark(db.Model):
    __tablename__ = 'evaluation_marks'

    id = db.Column(db.Integer, primary_key=True)
    booking_id = db.Column(db.Integer, db.ForeignKey('bookings.booking_id'), nullable=False)
    rubric_id = db.Column(db.Integer, db.ForeignKey('examination_rubrics.rubric_id'), nullable=False)
    marks_awarded = db.Column(db.Float, nullable=False)

    rubric = db.relationship('ExaminationRubric')