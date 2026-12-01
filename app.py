from datetime import datetime, timedelta
import re
from flask import Flask, render_template, request, redirect, url_for, session, flash
from werkzeug.security import generate_password_hash, check_password_hash
from models import (
    db, User, ExaminerProfile, Course, Examination,
    ExaminationRubric, ExaminationSlot, Booking, EvaluationMark
)





app = Flask(__name__)
app.config['SECRET_KEY'] = 'emp-mad1-secret-key-2026'
app.config['SQLALCHEMY_DATABASE_URI'] = 'sqlite:///exam_portal.db'
app.config['SQLALCHEMY_TRACK_MODIFICATIONS'] = False

db.init_app(app)




def create_default_admin():
    admin = User.query.filter_by(role='admin').first()
    if not admin:
        admin = User(
            name='System Admin',
            email='admin@iitm.ac.in',
            password=generate_password_hash('admin'),
            role='admin',
            department='Administration',
            contact_details='044-22570000'
        )
        db.session.add(admin)
        db.session.commit()
        

with app.app_context():
    db.create_all()
    create_default_admin()



def today_str():
    return datetime.now().strftime('%Y-%m-%d')


def calculate_slot_end_time(start_time, duration):
    try:
        start = datetime.strptime(start_time, '%H:%M')
    except (TypeError, ValueError):
        return None

    if duration <= 0:
        return None

    end = start + timedelta(minutes=duration)
    if end.date() != start.date():
        return None

    return end.strftime('%H:%M')

   
def is_slot_creation_allowed(exam):
    if not exam.slot_creation_open or exam.status != 'Slot Creation':
        return False
    return True
             
def is_booking_allowed(exam):
    if not exam.booking_open or exam.status != 'Booking Open':
        return False
    return True


         









@app.route('/')
def home():
    role = session.get('role')
    if role == 'admin':
        return redirect(url_for('admin_dashboard'))
    elif role == 'examiner':
        return redirect(url_for('examiner_dashboard'))
    elif role == 'student':
        return redirect(url_for('student_dashboard'))
    return redirect(url_for('login'))         

              
@app.route('/login', methods=['GET', 'POST'])
def login():
    if request.method == 'POST':
        email = request.form.get('email', '').strip().lower()
        password = request.form.get('password', '')            

        user = User.query.filter_by(email=email).first()
        if not user or not check_password_hash(user.password, password):
            flash('Invalid email or password.', 'danger')
            return redirect(url_for('login'))          

        if user.role == 'examiner':
            profile = user.examiner_profile         
            if not profile or profile.status != 'Approved':
                status_msg = profile.status if profile else 'Pending'
                flash(f'Examiner account status is {status_msg}. Admin approval is required before login.', 'warning')
                return redirect(url_for('login'))

        if user.role == 'student' and getattr(user, 'status', 'Active') == 'Deactivated':
            flash('Your account has been deactivated. Please contact the administrator.', 'danger')
            return redirect(url_for('login'))

        session['user_id'] = user.id
        session['user_name'] = user.name
        session['role'] = user.role

        flash(f'Welcome, {user.name}!', 'success')
        return redirect(url_for('home'))

    return render_template('login.html')


@app.route('/register', methods=['GET', 'POST'])
def register():
    if request.method == 'POST':
        role = request.form.get('role')             
        name = request.form.get('name', '').strip()
        email = request.form.get('email', '').strip().lower()
        password = request.form.get('password', '')               

        roll_no = request.form.get('roll_no', '').strip()
        department = request.form.get('department', '').strip() if role == 'student' else None
        contact_details = request.form.get('contact_details', '').strip()

        if role not in ['student', 'examiner']:
            flash('Invalid role selected.', 'danger')
            return redirect(url_for('register'))

        if role == 'student' and not roll_no:
            flash('Roll number is required for student registration.', 'danger')
            return redirect(url_for('register'))

        if role == 'student' and not re.fullmatch(r'[a-zA-Z0-9]+', roll_no):
            flash('Roll number can contain letters and numbers only.', 'danger')
            return redirect(url_for('register'))

        if contact_details and not re.fullmatch(r'[0-9]{10}', contact_details):
            flash('Contact number must contain exactly 10 digits.', 'danger')
            return redirect(url_for('register'))

        if role == 'student':
            existing_roll_no = User.query.filter(
                User.role == 'student',
                db.func.lower(User.roll_no) == roll_no.lower()
            ).first()
            if existing_roll_no:
                flash('This roll number is already registered to another student.', 'danger')
                return redirect(url_for('register'))

            if contact_details and User.query.filter_by(
                role='student',
                contact_details=contact_details
            ).first():
                flash('This contact number is already registered to another student.', 'danger')
                return redirect(url_for('register'))

        if User.query.filter_by(email=email).first():
            flash('Email is already registered.', 'danger')
            return redirect(url_for('register'))

        new_user = User(
            name=name,
            email=email,
            password=generate_password_hash(password),
            role=role,

            roll_no=roll_no if role == 'student' else None,
            department=department,
            contact_details=contact_details
        )
        db.session.add(new_user)
        db.session.flush()

        if role == 'examiner':
            profile = ExaminerProfile(
                user_id=new_user.id,
                name=name,
                contact_details=contact_details,
                status='Pending'
            )
            db.session.add(profile)
            db.session.commit()
            flash('Examiner registered successfully! Please wait for Admin approval to log in.', 'info')
        else:
            db.session.commit()

            flash('Student registration successful! You can log in now.', 'success')

        return redirect(url_for('login'))

    return render_template('register.html')


@app.route('/logout')
def logout():
    session.clear()

    flash('You have been logged out.', 'info')
    return redirect(url_for('login'))







@app.route('/admin/dashboard')
def admin_dashboard():
    if session.get('role') != 'admin':
        return redirect(url_for('login'))

    stats = {
        'courses': Course.query.count(),
        'exams': Examination.query.count(),
        'examiners': ExaminerProfile.query.count(),
        'students': User.query.filter_by(role='student').count(),
        'slots': ExaminationSlot.query.count(),
        'bookings': Booking.query.count(),
    }

    search_type = request.args.get('type', 'exam')
    q = request.args.get('q', '').strip()
    results = []


    if q:
        if search_type == 'student':
            query = User.query.filter_by(role='student')
            if q.isdigit():
                results = query.filter((User.id == int(q)) | (User.roll_no.ilike(f'%{q}%')) | (User.name.ilike(f'%{q}%'))).all()

            else:
                results = query.filter((User.name.ilike(f'%{q}%')) | (User.roll_no.ilike(f'%{q}%')) | (User.email.ilike(f'%{q}%'))).all()

        elif search_type == 'examiner':
            if q.isdigit():
                results = ExaminerProfile.query.filter((ExaminerProfile.examiner_id == int(q)) | (ExaminerProfile.name.ilike(f'%{q}%'))).all()
            else:
                results = ExaminerProfile.query.filter(ExaminerProfile.name.ilike(f'%{q}%')).all()

        elif search_type == 'exam':

            if q.isdigit():
                results = Examination.query.filter((Examination.exam_id == int(q)) | (Examination.examination_name.ilike(f'%{q}%'))).all()
            else:
                results = Examination.query.filter(Examination.examination_name.ilike(f'%{q}%')).all()

        elif search_type == 'booking':
            if q.isdigit():
                results = Booking.query.filter(Booking.booking_id == int(q)).all()
            else:
                results = Booking.query.join(User).filter(User.name.ilike(f'%{q}%')).all()



    return render_template(
        'admin_dashboard.html',
        stats=stats,
        search_type=search_type,
        q=q,

        results=results
    )


@app.route('/admin/courses', methods=['GET', 'POST'])

def admin_courses():

    if session.get('role') != 'admin':
        return redirect(url_for('login'))

    if request.method == 'POST':
        course_code = request.form.get('course_code', '').strip().upper()
        course_name = request.form.get('course_name', '').strip()
        description = request.form.get('description', '').strip()

        if Course.query.filter_by(course_code=course_code).first():
            flash('Course code already exists.', 'danger')
        else:
            course = Course(
                course_code=course_code,
                course_name=course_name,
                description=description,
                status='Active'
            )
            db.session.add(course)
            db.session.commit()
            flash('Course created successfully.', 'success')
        return redirect(url_for('admin_courses'))

    courses = Course.query.order_by(Course.course_id.desc()).all()
    return render_template('admin_courses.html', courses=courses)


@app.route('/admin/courses/edit/<int:course_id>', methods=['GET', 'POST'])
def admin_edit_course(course_id):
    if session.get('role') != 'admin':

        return redirect(url_for('login'))

    course = Course.query.get_or_404(course_id)

    if request.method == 'POST':

        course.course_code = request.form.get('course_code', '').strip().upper()
        course.course_name = request.form.get('course_name', '').strip()
        course.description = request.form.get('description', '').strip()
        course.status = 'Active'
        db.session.commit()
        flash('Course updated successfully.', 'success')
        return redirect(url_for('admin_courses'))

    return render_template('admin_edit_course.html', course=course)


@app.route('/admin/courses/delete/<int:course_id>', methods=['POST'])
def admin_delete_course(course_id):
    if session.get('role') != 'admin':
        return redirect(url_for('login'))

    course = Course.query.get_or_404(course_id)
    db.session.delete(course)
    db.session.commit()
    flash('Course removed.', 'info')
    return redirect(url_for('admin_courses'))


@app.route('/admin/exams', methods=['GET', 'POST'])
def admin_exams():
    if session.get('role') != 'admin':
        return redirect(url_for('login'))

    if request.method == 'POST':
        exam = Examination(
            course_id=int(request.form.get('course_id')),
            examiner_id=int(request.form.get('examiner_id')),
            examination_name=request.form.get('examination_name', '').strip(),
            examination_type=request.form.get('examination_type'),
            duration=int(request.form.get('duration')),
            maximum_marks=int(request.form.get('maximum_marks')),
            exam_date=request.form.get('exam_date'),

            slot_creation_start_date=request.form.get('slot_creation_start_date'),
            slot_creation_end_date=request.form.get('slot_creation_end_date'),
            slot_booking_start_date=request.form.get('slot_booking_start_date'),
            slot_booking_end_date=request.form.get('slot_booking_end_date'),
            status='Draft',
            slot_creation_open=False,
            booking_open=False
        )
        db.session.add(exam)
        db.session.commit()
        flash('Examination created successfully.', 'success')
        return redirect(url_for('admin_exams'))

    exams = Examination.query.order_by(Examination.exam_id.desc()).all()
    courses = Course.query.all()
    examiners = ExaminerProfile.query.filter_by(status='Approved').all()
    return render_template('admin_exams.html', exams=exams, courses=courses, examiners=examiners)


@app.route('/admin/exams/edit/<int:exam_id>', methods=['GET', 'POST'])
def admin_edit_exam(exam_id):
    if session.get('role') != 'admin':
        return redirect(url_for('login'))

    exam = Examination.query.get_or_404(exam_id)
    if request.method == 'POST':
        old_examiner_id = exam.examiner_id
        new_examiner_id = int(request.form.get('examiner_id'))

        exam.course_id = int(request.form.get('course_id'))
        exam.examiner_id = new_examiner_id
        exam.examination_name = request.form.get('examination_name', '').strip()
        exam.examination_type = request.form.get('examination_type')
        exam.duration = int(request.form.get('duration'))
        exam.maximum_marks = int(request.form.get('maximum_marks'))
        rebalance_exam_rubrics(exam)
        exam.exam_date = request.form.get('exam_date')
        exam.status = request.form.get('status')
        exam.slot_creation_open = (exam.status == 'Slot Creation')
        exam.booking_open = (exam.status == 'Booking Open')
        exam.slot_creation_start_date = request.form.get('slot_creation_start_date')
        exam.slot_creation_end_date = request.form.get('slot_creation_end_date')
        exam.slot_booking_start_date = request.form.get('slot_booking_start_date')
        exam.slot_booking_end_date = request.form.get('slot_booking_end_date')

        
        if old_examiner_id != new_examiner_id:
            for slot in exam.slots:
                slot.examiner_id = new_examiner_id

        db.session.commit()
        flash('Examination updated successfully.', 'success')
        return redirect(url_for('admin_exams'))

    courses = Course.query.all()
    examiners = ExaminerProfile.query.filter_by(status='Approved').all()
    return render_template('admin_edit_exam.html', exam=exam, courses=courses, examiners=examiners)


@app.route('/admin/exams/delete/<int:exam_id>', methods=['POST'])
def admin_delete_exam(exam_id):
    if session.get('role') != 'admin':
        return redirect(url_for('login'))

    exam = Examination.query.get_or_404(exam_id)
    db.session.delete(exam)
    db.session.commit()
    flash('Examination removed.', 'info')
    return redirect(url_for('admin_exams'))


@app.route('/admin/exams/<int:exam_id>/complete', methods=['POST'])
def admin_complete_exam(exam_id):
    if session.get('role') != 'admin':
        return redirect(url_for('login'))

    exam = Examination.query.get_or_404(exam_id)
    exam.status = 'Completed'
    exam.slot_creation_open = False
    exam.booking_open = False
    db.session.commit()
    flash(f'{exam.examination_name} marked as completed.', 'success')
    return redirect(url_for('admin_exams'))


@app.route('/admin/exams/<int:exam_id>/toggle-slot-creation', methods=['POST'])
def admin_toggle_slot_creation(exam_id):
    if session.get('role') != 'admin':
        return redirect(url_for('login'))

    exam = Examination.query.get_or_404(exam_id)
    if exam.status == 'Completed':
        flash('A completed examination cannot be reopened.', 'warning')
        return redirect(url_for('admin_exams'))

    exam.slot_creation_open = not exam.slot_creation_open
    if exam.slot_creation_open:
        exam.booking_open = False
        exam.status = 'Slot Creation'
    else:
        exam.status = 'Closed'
    db.session.commit()
    flash(f'Slot creation {"opened" if exam.slot_creation_open else "closed"} for {exam.examination_name}.', 'info')
    return redirect(url_for('admin_exams'))


@app.route('/admin/exams/<int:exam_id>/toggle-booking', methods=['POST'])
def admin_toggle_booking(exam_id):
    if session.get('role') != 'admin':
        return redirect(url_for('login'))

    exam = Examination.query.get_or_404(exam_id)
    if exam.status == 'Completed':
        flash('A completed examination cannot be reopened.', 'warning')
        return redirect(url_for('admin_exams'))

    exam.booking_open = not exam.booking_open
    if exam.booking_open:
        exam.slot_creation_open = False
        exam.status = 'Booking Open'
    else:
        exam.status = 'Closed'
    db.session.commit()
    flash(f'Student booking {"opened" if exam.booking_open else "closed"} for {exam.examination_name}.', 'info')
    return redirect(url_for('admin_exams'))


def rebalance_exam_rubrics(exam):
    """
    Rounds each criterion's maximum marks to the nearest whole number (integer)
    and adjusts remainders so the sum across all criteria is exactly the exam's
    maximum marks (or proportional target if total weightage < 100).
    """
    if not exam.rubrics:
        return

    exam_max = float(exam.maximum_marks)
    total_w = sum((r.weightage or 0.0) for r in exam.rubrics)
    target_total = int(round(exam_max * (total_w / 100.0))) if total_w < 99.99 else int(exam.maximum_marks)

    exacts = [exam_max * (((r.weightage or 0.0)) / 100.0) for r in exam.rubrics]
    marks = [int(round(x)) for x in exacts]

    diff = target_total - sum(marks)

    if diff > 0:
        # Distribute +1 to criteria with largest positive difference (exact - rounded)
        order = sorted(range(len(marks)), key=lambda i: (exacts[i] - marks[i]), reverse=True)
        for i in range(min(diff, len(marks))):
            marks[order[i]] += 1
    elif diff < 0:
        # Deduct 1 from criteria that were rounded up the most (rounded - exact)
        order = sorted(range(len(marks)), key=lambda i: (marks[i] - exacts[i]), reverse=True)
        for i in range(min(abs(diff), len(marks))):
            marks[order[i]] = max(0, marks[order[i]] - 1)

    for i, r in enumerate(exam.rubrics):
        r.maximum_marks = int(marks[i])


@app.route('/admin/exams/<int:exam_id>/rubrics', methods=['GET', 'POST'])
def admin_rubrics(exam_id):
    if session.get('role') != 'admin':
        return redirect(url_for('login'))

    exam = Examination.query.get_or_404(exam_id)
    rebalance_exam_rubrics(exam)
    db.session.commit()

    current_weightage = int(round(sum(r.weightage or 0 for r in exam.rubrics)))
    remaining_weightage = max(0, 100 - current_weightage)

    if request.method == 'POST':
        if remaining_weightage == 0:
            flash('All weightage has already been allocated. No more criteria can be added.', 'danger')
            return redirect(url_for('admin_rubrics', exam_id=exam.exam_id))

        criterion_name = request.form.get('criterion_name', '').strip()
        try:
            weightage = int(request.form.get('weightage', ''))
        except ValueError:
            flash('Weightage must be a whole number greater than 0%.', 'danger')
            return redirect(url_for('admin_rubrics', exam_id=exam.exam_id))
        description = request.form.get('description', '').strip()

        if weightage <= 0:
            flash('Weightage must be greater than 0%.', 'danger')
            return redirect(url_for('admin_rubrics', exam_id=exam.exam_id))

        if weightage > remaining_weightage:
            flash(f'Weightage cannot exceed the remaining limit of {remaining_weightage}%.', 'danger')
            return redirect(url_for('admin_rubrics', exam_id=exam.exam_id))

        initial_marks = int(round(float(exam.maximum_marks) * (weightage / 100.0)))

        rubric = ExaminationRubric(
            exam_id=exam.exam_id,
            criterion_name=criterion_name,
            maximum_marks=initial_marks,
            weightage=weightage,
            description=description
        )
        db.session.add(rubric)
        db.session.flush()

        rebalance_exam_rubrics(exam)
        db.session.commit()
        flash('Rubric criterion added.', 'success')
        return redirect(url_for('admin_rubrics', exam_id=exam.exam_id))

    return render_template(
        'admin_rubrics.html',
        exam=exam,
        current_weightage=current_weightage,
        remaining_weightage=remaining_weightage
    )


@app.route('/admin/rubrics/edit/<int:rubric_id>', methods=['GET', 'POST'])
def admin_edit_rubric(rubric_id):
    if session.get('role') != 'admin':
        return redirect(url_for('login'))

    rubric = ExaminationRubric.query.get_or_404(rubric_id)
    exam = rubric.examination
    other_weightage = int(round(sum(r.weightage or 0 for r in exam.rubrics if r.rubric_id != rubric.rubric_id)))
    remaining_limit = max(0, 100 - other_weightage)

    if request.method == 'POST':
        criterion_name = request.form.get('criterion_name', '').strip()
        try:
            weightage = int(request.form.get('weightage', ''))
        except ValueError:
            flash('Weightage must be a whole number greater than 0%.', 'danger')
            return redirect(url_for('admin_edit_rubric', rubric_id=rubric.rubric_id))
        description = request.form.get('description', '').strip()

        if weightage <= 0:
            flash('Weightage must be greater than 0%.', 'danger')
            return redirect(url_for('admin_edit_rubric', rubric_id=rubric.rubric_id))

        if weightage > remaining_limit:
            flash(f'Weightage cannot exceed the remaining limit of {remaining_limit}%.', 'danger')
            return redirect(url_for('admin_edit_rubric', rubric_id=rubric.rubric_id))

        rubric.criterion_name = criterion_name
        rubric.weightage = weightage
        rubric.description = description
        rubric.maximum_marks = int(round(float(exam.maximum_marks) * (weightage / 100.0)))
        db.session.flush()

        rebalance_exam_rubrics(exam)
        db.session.commit()
        flash('Rubric criterion updated successfully.', 'success')
        return redirect(url_for('admin_rubrics', exam_id=exam.exam_id))

    return render_template('admin_edit_rubric.html', rubric=rubric, exam=exam, remaining_limit=remaining_limit)

    return render_template('admin_edit_rubric.html', rubric=rubric, exam=exam, remaining_limit=remaining_limit)


@app.route('/admin/rubrics/delete/<int:rubric_id>', methods=['POST'])
def admin_delete_rubric(rubric_id):
    if session.get('role') != 'admin':
        return redirect(url_for('login'))

    rubric = ExaminationRubric.query.get_or_404(rubric_id)
    exam_id = rubric.exam_id
    db.session.delete(rubric)
    db.session.commit()
    flash('Rubric criterion removed.', 'info')
    return redirect(url_for('admin_rubrics', exam_id=exam_id))


@app.route('/admin/examiners', methods=['GET', 'POST'])
def admin_examiners():
    if session.get('role') != 'admin':
        return redirect(url_for('login'))

    if request.method == 'POST':
        name = request.form.get('name', '').strip()
        email = request.form.get('email', '').strip().lower()
        password = request.form.get('password', '')
        contact_details = request.form.get('contact_details', '').strip()

        if contact_details and not re.fullmatch(r'[0-9]{10}', contact_details):
            flash('Contact number must contain exactly 10 digits.', 'danger')
            return redirect(url_for('admin_examiners'))

        if User.query.filter_by(email=email).first():
            flash('Email already exists.', 'danger')
        else:
            user = User(
                name=name,
                email=email,
                password=generate_password_hash(password),
                role='examiner',
                contact_details=contact_details
            )
            db.session.add(user)
            db.session.flush()

            profile = ExaminerProfile(
                user_id=user.id,
                name=name,
                contact_details=contact_details,
                status='Approved'
            )
            db.session.add(profile)
            db.session.commit()
            flash('Examiner added and approved.', 'success')
        return redirect(url_for('admin_examiners'))

    q = request.args.get('q', '').strip()
    search_by = request.args.get('search_by', 'name')
    if search_by not in ('name', 'id', 'email'):
        search_by = 'name'

    query = ExaminerProfile.query
    if q:
        if search_by == 'id':
            examiner_id = int(q) if q.isdigit() else -1
            query = query.filter(ExaminerProfile.examiner_id == examiner_id)
        elif search_by == 'email':
            query = query.join(User).filter(User.email.ilike(f'%{q}%'))
        else:
            query = query.filter(ExaminerProfile.name.ilike(f'%{q}%'))

    examiners = query.order_by(ExaminerProfile.examiner_id.desc()).all()
    return render_template(
        'admin_examiners.html',
        examiners=examiners,
        q=q,
        search_by=search_by
    )


@app.route('/admin/examiners/<int:examiner_id>/<action>', methods=['POST'])
def admin_examiner_status(examiner_id, action):
    if session.get('role') != 'admin':
        return redirect(url_for('login'))

    examiner = ExaminerProfile.query.get_or_404(examiner_id)
    if action == 'approve':
        examiner.status = 'Approved'
        flash(f'{examiner.name} approved as Examiner.', 'success')
    elif action == 'deactivate':
        examiner.status = 'Deactivated'
        flash(f'{examiner.name} deactivated.', 'warning')
    elif action == 'delete':
        name = examiner.name
        user = examiner.user
        for exam in list(examiner.examinations):
            db.session.delete(exam)
        for slot in list(examiner.slots):
            db.session.delete(slot)
        db.session.delete(examiner)
        if user:
            db.session.delete(user)
        db.session.commit()
        flash(f'Examiner {name} deleted successfully.', 'info')
        return redirect(url_for('admin_examiners'))

    db.session.commit()
    return redirect(url_for('admin_examiners'))


@app.route('/admin/students')
def admin_students():
    if session.get('role') != 'admin':
        return redirect(url_for('login'))

    q = request.args.get('q', '').strip()
    search_by = request.args.get('search_by', 'name')
    if search_by not in ('name', 'id', 'roll_no', 'email'):
        search_by = 'name'

    query = User.query.filter_by(role='student')
    if q:
        if search_by == 'id':
            student_id = int(q) if q.isdigit() else -1
            query = query.filter(User.id == student_id)
        elif search_by == 'roll_no':
            query = query.filter(User.roll_no.ilike(f'%{q}%'))
        elif search_by == 'email':
            query = query.filter(User.email.ilike(f'%{q}%'))
        else:
            query = query.filter(User.name.ilike(f'%{q}%'))

    students = query.order_by(User.id.desc()).all()
    return render_template(
        'admin_students.html',
        students=students,
        q=q,
        search_by=search_by
    )


@app.route('/admin/students/<int:student_id>/results')
def admin_student_results(student_id):
    if session.get('role') != 'admin':
        return redirect(url_for('login'))

    student = User.query.filter_by(id=student_id, role='student').first_or_404()
    bookings = Booking.query.join(ExaminationSlot).filter(
        Booking.student_id == student.id,
        Booking.status != 'Cancelled'
    ).order_by(ExaminationSlot.date.desc(), ExaminationSlot.start_time.asc()).all()

    return render_template(
        'admin_student_results.html',
        student=student,
        bookings=bookings
    )


@app.route('/admin/students/delete/<int:student_id>', methods=['POST'])
def admin_delete_student(student_id):
    if session.get('role') != 'admin':
        return redirect(url_for('login'))

    student = User.query.filter_by(id=student_id, role='student').first_or_404()

    # Release any booked slot seats before deletion
    for b in student.bookings:
        if b.status == 'Booked':
            b.slot.available_seats += 1
            if b.slot.status == 'Full':
                b.slot.status = 'Available'

    db.session.delete(student)
    db.session.commit()
    flash(f'Student {student.name} deleted successfully.', 'info')
    return redirect(url_for('admin_students'))


@app.route('/admin/bookings')
def admin_bookings():
    if session.get('role') != 'admin':
        return redirect(url_for('login'))

    slots = ExaminationSlot.query.order_by(ExaminationSlot.date.desc(), ExaminationSlot.start_time.asc()).all()
    bookings = Booking.query.order_by(Booking.booking_id.desc()).all()
    return render_template('admin_bookings.html', slots=slots, bookings=bookings)


@app.route('/admin/bookings/reschedule/<int:booking_id>', methods=['GET', 'POST'])
def admin_reschedule_booking(booking_id):
    if session.get('role') != 'admin':
        return redirect(url_for('login'))

    booking = Booking.query.get_or_404(booking_id)
    exam_id = booking.slot.exam_id

    available_slots = ExaminationSlot.query.filter(
        ExaminationSlot.exam_id == exam_id,
        ExaminationSlot.slot_id != booking.slot_id,
        ExaminationSlot.available_seats > 0,
        ExaminationSlot.status == 'Available'
    ).all()

    if request.method == 'POST':
        new_slot_id = int(request.form.get('new_slot_id'))
        new_slot = ExaminationSlot.query.get_or_404(new_slot_id)
        old_slot = booking.slot

        if new_slot.available_seats <= 0:
            flash('Selected slot has no available seats.', 'danger')
            return redirect(url_for('admin_reschedule_booking', booking_id=booking.booking_id))

        
        old_slot.available_seats += 1
        if old_slot.status == 'Full':
            old_slot.status = 'Available'

        
        new_slot.available_seats -= 1
        if new_slot.available_seats == 0:
            new_slot.status = 'Full'

        booking.slot_id = new_slot.slot_id
        db.session.commit()
        flash('Booking rescheduled successfully.', 'success')
        return redirect(url_for('admin_bookings'))

    return render_template('admin_reschedule.html', booking=booking, available_slots=available_slots)


@app.route('/admin/results')
def admin_results():
    if session.get('role') != 'admin':
        return redirect(url_for('login'))

    exam_id = request.args.get('exam_id', type=int)
    exams = Examination.query.order_by(Examination.exam_id.desc()).all()

    query = Booking.query.join(ExaminationSlot).join(Examination).filter(
        Booking.status != 'Cancelled'
    )
    if exam_id:
        query = query.filter(ExaminationSlot.exam_id == exam_id)

    student_results = query.order_by(
        Booking.evaluated.desc(),
        Booking.total_marks.desc(),
        Booking.booking_id.desc()
    ).all()

    return render_template(
        'admin_results.html',
        exams=exams,
        student_results=student_results,
        selected_exam_id=exam_id
    )


@app.route('/admin/results/publish/<int:exam_id>', methods=['POST'])
def admin_publish_results(exam_id):
    if session.get('role') != 'admin':
        return redirect(url_for('login'))

    exam = Examination.query.get_or_404(exam_id)
    exam.results_published = not exam.results_published
    if exam.results_published:
        exam.status = 'Completed'
    db.session.commit()
    flash(f'Results {"published" if exam.results_published else "unpublished"} for {exam.examination_name}.', 'success')
    return redirect(url_for('admin_results'))













@app.route('/examiner/dashboard')
def examiner_dashboard():
    if session.get('role') != 'examiner':
        return redirect(url_for('login'))

    user = User.query.get(session['user_id'])
    profile = user.examiner_profile

    assigned_exams = Examination.query.filter_by(examiner_id=profile.examiner_id).all()
    created_slots = ExaminationSlot.query.filter_by(examiner_id=profile.examiner_id).order_by(ExaminationSlot.date.asc()).all()

    exam_slot_status = {exam.exam_id: is_slot_creation_allowed(exam) for exam in assigned_exams}

    booked_count = 0
    pending_count = 0
    for slot in created_slots:
        for b in slot.bookings:
            if b.status != 'Cancelled':
                booked_count += 1
                if not b.evaluated:
                    pending_count += 1

    return render_template(
        'examiner_dashboard.html',
        assigned_exams=assigned_exams,
        created_slots=created_slots,
        exam_slot_status=exam_slot_status,
        booked_count=booked_count,
        pending_count=pending_count
    )


@app.route('/examiner/exams/<int:exam_id>/slots', methods=['GET', 'POST'])
def examiner_slots(exam_id):
    if session.get('role') != 'examiner':
        return redirect(url_for('login'))

    user = User.query.get(session['user_id'])
    profile = user.examiner_profile
    exam = Examination.query.get_or_404(exam_id)

    if exam.examiner_id != profile.examiner_id:
        flash('Access denied to this examination.', 'danger')
        return redirect(url_for('examiner_dashboard'))

    allowed = is_slot_creation_allowed(exam)
    booking_started = is_booking_allowed(exam)

    if request.method == 'POST':
        if not allowed:
            flash('Slot creation is currently closed for this examination.', 'danger')
            return redirect(url_for('examiner_slots', exam_id=exam.exam_id))

        slot_date = exam.exam_date
        start_time = request.form.get('start_time')
        end_time = calculate_slot_end_time(start_time, exam.duration)
        capacity = int(request.form.get('maximum_student_capacity', 1))

        if end_time is None:
            flash('Choose a valid start time that ends before midnight.', 'danger')
            return redirect(url_for('examiner_slots', exam_id=exam.exam_id))

        
        existing_slots = ExaminationSlot.query.filter_by(
            examiner_id=profile.examiner_id,
            date=slot_date
        ).filter(ExaminationSlot.status != 'Cancelled').all()

        for s in existing_slots:
            if not (end_time <= s.start_time or start_time >= s.end_time):
                flash(f'Time conflict with existing slot ({s.start_time} - {s.end_time}).', 'danger')
                return redirect(url_for('examiner_slots', exam_id=exam.exam_id))

        new_slot = ExaminationSlot(
            exam_id=exam.exam_id,
            examiner_id=profile.examiner_id,
            date=slot_date,
            start_time=start_time,
            end_time=end_time,
            maximum_student_capacity=capacity,
            available_seats=capacity,
            status='Available'
        )
        db.session.add(new_slot)
        db.session.commit()
        flash('Examination slot created.', 'success')
        return redirect(url_for('examiner_slots', exam_id=exam.exam_id))

    slots = ExaminationSlot.query.filter_by(
        exam_id=exam.exam_id,
        examiner_id=profile.examiner_id
    ).order_by(ExaminationSlot.date.asc(), ExaminationSlot.start_time.asc()).all()

    return render_template(
        'examiner_slots.html',
        exam=exam,
        slots=slots,
        allowed=allowed,
        booking_started=booking_started
    )


@app.route('/examiner/slots/update/<int:slot_id>', methods=['POST'])
def examiner_update_slot(slot_id):
    if session.get('role') != 'examiner':
        return redirect(url_for('login'))



    slot = ExaminationSlot.query.get_or_404(slot_id)
    exam = slot.examination
    
    profile = User.query.get(session['user_id']).examiner_profile
    if slot.examiner_id != profile.examiner_id:
        flash('Unauthorized slot access.', 'danger')
        return redirect(url_for('examiner_dashboard'))

    if is_booking_allowed(exam) or slot.available_seats < slot.maximum_student_capacity:
        flash('Cannot modify slot after booking has started or students have booked.', 'danger')
        return redirect(url_for('examiner_slots', exam_id=exam.exam_id))

    slot.date = exam.exam_date
    slot.start_time = request.form.get('start_time')
    slot.end_time = calculate_slot_end_time(slot.start_time, exam.duration)
    if slot.end_time is None:
        flash('Choose a valid start time that ends before midnight.', 'danger')
        return redirect(url_for('examiner_slots', exam_id=exam.exam_id))

    existing_slots = ExaminationSlot.query.filter(
        ExaminationSlot.examiner_id == profile.examiner_id,
        ExaminationSlot.date == slot.date,
        ExaminationSlot.status != 'Cancelled',
        ExaminationSlot.slot_id != slot.slot_id
    ).all()
    for existing_slot in existing_slots:
        if not (slot.end_time <= existing_slot.start_time or slot.start_time >= existing_slot.end_time):
            flash(
                f'Time conflict with existing slot ({existing_slot.start_time} - {existing_slot.end_time}).',
                'danger'
            )
            return redirect(url_for('examiner_slots', exam_id=exam.exam_id))

    new_cap = int(request.form.get('maximum_student_capacity', 1))
    slot.maximum_student_capacity = new_cap
    slot.available_seats = new_cap
    slot.status = 'Available'
    db.session.commit()
    flash('Slot updated.', 'success')
    return redirect(url_for('examiner_slots', exam_id=exam.exam_id))


@app.route('/examiner/slots/delete/<int:slot_id>', methods=['POST'])
def examiner_delete_slot(slot_id):
    if session.get('role') != 'examiner':
        return redirect(url_for('login'))

    slot = ExaminationSlot.query.get_or_404(slot_id)
    exam_id = slot.exam_id

    if slot.available_seats < slot.maximum_student_capacity:
        flash('Cannot remove a slot that already has student bookings.', 'danger')
        return redirect(url_for('examiner_slots', exam_id=exam_id))

    db.session.delete(slot)
    db.session.commit()
    flash('Slot removed.', 'info')
    return redirect(url_for('examiner_slots', exam_id=exam_id))

  


@app.route('/examiner/slots/cancel/<int:slot_id>', methods=['POST'])
def examiner_cancel_slot(slot_id):
    if session.get('role') != 'examiner':
        return redirect(url_for('login'))

    slot = ExaminationSlot.query.get_or_404(slot_id)
    slot.status = 'Cancelled'
    slot.available_seats = 0
    for b in slot.bookings:
        if b.status == 'Booked':
            b.status = 'Cancelled'
    db.session.commit()
    flash('Slot cancelled.', 'warning')
    return redirect(url_for('examiner_slots', exam_id=slot.exam_id))


@app.route('/examiner/slots/<int:slot_id>/bookings')
def examiner_slot_bookings(slot_id):
    if session.get('role') != 'examiner':
        return redirect(url_for('login'))



    slot = ExaminationSlot.query.get_or_404(slot_id)
    bookings = [b for b in slot.bookings if b.status != 'Cancelled']
    return render_template('examiner_slot_bookings.html', slot=slot, bookings=bookings)

    profile = User.query.get(session['user_id']).examiner_profile
    if slot.examiner_id != profile.examiner_id:
        flash('Unauthorized slot access.', 'danger')
        return redirect(url_for('examiner_dashboard'))

@app.route('/examiner/evaluate/<int:booking_id>', methods=['GET', 'POST'])
def examiner_evaluate(booking_id):
    if session.get('role') != 'examiner':
        return redirect(url_for('login'))

    booking = Booking.query.get_or_404(booking_id)
    exam = booking.slot.examination
    rubrics = exam.rubrics

    profile = User.query.get(session['user_id']).examiner_profile
    if booking.slot.examiner_id != profile.examiner_id:
        flash('You can only evaluate students booked into your own slots.', 'danger')
        return redirect(url_for('examiner_dashboard'))

    existing_marks = {rm.rubric_id: rm.marks_awarded for rm in booking.rubric_marks}

    if request.method == 'POST':
        remarks = request.form.get('remarks', '').strip()
        total = 0.0

        
        EvaluationMark.query.filter_by(booking_id=booking.booking_id).delete()

        if rubrics:
            for r in rubrics:
                val = float(request.form.get(f'rubric_{r.rubric_id}', 0))
                val = max(0.0, min(float(r.maximum_marks), val))
                total += val
                db.session.add(EvaluationMark(
                    booking_id=booking.booking_id,
                    rubric_id=r.rubric_id,
                    marks_awarded=val
                ))
        else:
            val = float(request.form.get('direct_marks', 0))
            total = max(0.0, min(float(exam.maximum_marks), val))

        booking.total_marks = round(total, 2)
        booking.remarks = remarks
        booking.evaluated = True
        booking.status = 'Completed'
        db.session.commit()

        flash(f'Evaluation saved for {booking.student.name}.', 'success')
        return redirect(url_for('examiner_slot_bookings', slot_id=booking.slot_id))

    return render_template(
        'examiner_evaluate.html',
        booking=booking,
        exam=exam,
        rubrics=rubrics,
        existing_marks=existing_marks
    )














@app.route('/student/dashboard')
def student_dashboard():
    if session.get('role') != 'student':
        return redirect(url_for('login'))

    student_id = session['user_id']
    q = request.args.get('q', '').strip()
    exam_type = request.args.get('exam_type', '').strip()

    query = Examination.query.join(Course)
    if q:
        query = query.filter(
            (Examination.examination_name.ilike(f'%{q}%')) |
            (Course.course_code.ilike(f'%{q}%')) |
            (Course.course_name.ilike(f'%{q}%'))
        )
    if exam_type:
        query = query.filter(Examination.examination_type == exam_type)

    exams = query.order_by(Examination.exam_date.asc()).all()

    all_bookings = Booking.query.filter_by(student_id=student_id).all()
    active_bookings = [b for b in all_bookings if b.status == 'Booked']
    booked_exam_ids = {b.slot.exam_id for b in all_bookings if b.status != 'Cancelled'}

    today = today_str()
    upcoming_bookings = [b for b in active_bookings if b.slot.date >= today]
    published_results_count = sum(
        1 for b in all_bookings
        if b.status != 'Cancelled' and b.evaluated and b.slot.examination.results_published
    )

    available_slots_count = ExaminationSlot.query.filter(
        ExaminationSlot.available_seats > 0,
        ExaminationSlot.status == 'Available'
    ).count()

    exam_booking_allowed = {exam.exam_id: is_booking_allowed(exam) for exam in exams}

    return render_template(
        'student_dashboard.html',
        exams=exams,
        q=q,
        exam_type=exam_type,
        active_bookings=active_bookings,
        upcoming_bookings=upcoming_bookings,
        booked_exam_ids=booked_exam_ids,
        published_results_count=published_results_count,
        available_slots_count=available_slots_count,
        exam_booking_allowed=exam_booking_allowed
    )


@app.route('/student/book/<int:slot_id>', methods=['POST'])
def student_book_slot(slot_id):
    if session.get('role') != 'student':
        return redirect(url_for('login'))

    student_id = session['user_id']
    slot = ExaminationSlot.query.get_or_404(slot_id)
    exam = slot.examination
                                        

    if not is_booking_allowed(exam):
        flash('Booking window is closed for this examination.', 'danger')
        return redirect(url_for('student_dashboard'))

    
    existing = Booking.query.join(ExaminationSlot).filter(
        Booking.student_id == student_id,
        ExaminationSlot.exam_id == exam.exam_id,
        Booking.status != 'Cancelled'
    ).first()


    if existing:
        flash('You have already booked a slot for this examination.', 'warning')
        return redirect(url_for('student_dashboard'))

    if slot.available_seats <= 0 or slot.status != 'Available':
        flash('This slot is already full.', 'danger')
        return redirect(url_for('student_dashboard'))

    existing_bookings = Booking.query.join(ExaminationSlot).filter(
        Booking.student_id == student_id,
        Booking.status != 'Cancelled'
    ).all()
    for existing_booking in existing_bookings:
        existing_slot = existing_booking.slot
        if (
            existing_slot.date == slot.date
            and slot.start_time < existing_slot.end_time
            and slot.end_time > existing_slot.start_time
        ):
            flash(
                f'This slot overlaps with your booking for '
                f'{existing_slot.examination.examination_name} '
                f'({existing_slot.start_time} - {existing_slot.end_time}).',
                'danger'
            )
            return redirect(url_for('student_dashboard'))

    booking = Booking(
        student_id=student_id,
        slot_id=slot.slot_id,
        status='Booked'
    )
    slot.available_seats -= 1
    if slot.available_seats == 0:
        slot.status = 'Full'

    db.session.add(booking)
    db.session.commit()
    flash('Examination slot booked successfully!', 'success')
    return redirect(url_for('student_bookings'))


@app.route('/student/bookings')
def student_bookings():
    if session.get('role') != 'student':
        return redirect(url_for('login'))

    bookings = Booking.query.filter_by(student_id=session['user_id']).order_by(Booking.booking_id.desc()).all()
    return render_template('student_bookings.html', bookings=bookings, today=today_str())
    



@app.route('/student/bookings/cancel/<int:booking_id>', methods=['POST'])
def student_cancel_booking(booking_id):
    if session.get('role') != 'student':
        return redirect(url_for('login'))

    booking = Booking.query.get_or_404(booking_id)
    if booking.student_id != session['user_id']:
        flash('Unauthorized action.', 'danger')
        return redirect(url_for('student_bookings'))

    exam = booking.slot.examination
    if today_str() > exam.slot_booking_end_date and not exam.booking_open:
        flash('Cancellation deadline has passed.', 'danger')
        return redirect(url_for('student_bookings'))

    if booking.status != 'Booked':
        flash('Only active bookings can be cancelled.', 'warning')
        return redirect(url_for('student_bookings'))

    slot = booking.slot
    slot.available_seats += 1
    if slot.status == 'Full':
        slot.status = 'Available'

    db.session.delete(booking)
    db.session.commit()
    flash('Booking cancelled successfully and removed. You can now select a new slot.', 'info')
    return redirect(url_for('student_bookings'))


@app.route('/student/results')
def student_results():
    if session.get('role') != 'student':
        return redirect(url_for('login'))

    bookings = Booking.query.filter_by(student_id=session['user_id']).order_by(Booking.booking_id.desc()).all()
    return render_template('student_results.html', bookings=bookings)


@app.route('/student/profile', methods=['GET', 'POST'])
def student_profile():
    if session.get('role') != 'student':
        return redirect(url_for('login'))

    student = User.query.get_or_404(session['user_id'])
    if request.method == 'POST':
        name = request.form.get('name', '').strip()
        roll_no = request.form.get('roll_no', '').strip()
        department = request.form.get('department', '').strip()
        contact_details = request.form.get('contact_details', '').strip()

        if not roll_no:
            flash('Roll number is required.', 'danger')
            return redirect(url_for('student_profile'))

        if contact_details and not re.fullmatch(r'[0-9]{10}', contact_details):
            flash('Contact number must contain exactly 10 digits.', 'danger')
            return redirect(url_for('student_profile'))

        duplicate_roll_no = User.query.filter(
            User.role == 'student',
            User.id != student.id,
            db.func.lower(User.roll_no) == roll_no.lower()
        ).first()
        if duplicate_roll_no:
            flash('This roll number is already registered to another student.', 'danger')
            return redirect(url_for('student_profile'))

        if contact_details and User.query.filter(
            User.role == 'student',
            User.id != student.id,
            User.contact_details == contact_details
        ).first():
            flash('This contact number is already registered to another student.', 'danger')
            return redirect(url_for('student_profile'))

        student.name = name
        student.roll_no = roll_no
        student.department = department
        student.contact_details = contact_details

                    

        new_password = request.form.get('password', '').strip()
        if new_password:
            student.password = generate_password_hash(new_password)

        session['user_name'] = student.name
        db.session.commit()
        flash('Profile updated successfully.', 'success')
        return redirect(url_for('student_profile'))

    return render_template('student_profile.html', student=student)
                        

if __name__ == '__main__':
    app.run(debug=True)



