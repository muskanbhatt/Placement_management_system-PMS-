import os
import sqlite3
from flask import Flask, render_template, request, redirect, session, flash, url_for
from werkzeug.utils import secure_filename
from datetime import datetime
from functools import wraps # For login required decorator

# --- 1. App Initialization ---
app = Flask(__name__)
app.secret_key = 'a-strong-secret-key-for-sqlite-version'
DB = 'placement_system.db'

UPLOAD_FOLDER = 'static/uploads'
ALLOWED_EXTENSIONS = {'pdf', 'doc', 'docx'}
os.makedirs(UPLOAD_FOLDER, exist_ok=True)
app.config['UPLOAD_FOLDER'] = UPLOAD_FOLDER

# --- 2. Database Helper ---
def get_db():
    conn = sqlite3.connect(DB)
    conn.row_factory = sqlite3.Row
    return conn

def allowed_file(filename):
    return '.' in filename and filename.rsplit('.', 1)[1].lower() in ALLOWED_EXTENSIONS

# --- Decorator for Student Authentication ---
def login_required(f):
    @wraps(f)
    def decorated_function(*args, **kwargs):
        if 'student_id' not in session:
            flash("You must be logged in to access this page.", "warning")
            return redirect(url_for('login'))
        return f(*args, **kwargs)
    return decorated_function

# --- Decorator for Admin Authentication ---
def admin_login_required(f):
    @wraps(f)
    def decorated_function(*args, **kwargs):
        if 'admin_id' not in session:
            flash("You must be logged in as an admin to access this page.", "warning")
            return redirect(url_for('admin_login'))
        return f(*args, **kwargs)
    return decorated_function

# --- 3. Create Tables ---
def init_db():
    conn = get_db()
    c = conn.cursor()

    c.execute('''CREATE TABLE IF NOT EXISTS student (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        name TEXT NOT NULL,
        email TEXT UNIQUE NOT NULL,
        password TEXT NOT NULL,
        date_of_birth TEXT,
        year_of_graduation INTEGER,
        university_roll_number TEXT UNIQUE,
        university_mail_id TEXT UNIQUE,
        cgpa REAL,
        branch TEXT,
        profile_verified TEXT DEFAULT 'Pending'
    )''')

    c.execute('''CREATE TABLE IF NOT EXISTS skill (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        name TEXT UNIQUE NOT NULL
    )''')

    c.execute('''CREATE TABLE IF NOT EXISTS student_skills (
        student_id INTEGER,
        skill_id INTEGER,
        PRIMARY KEY (student_id, skill_id),
        FOREIGN KEY (student_id) REFERENCES student(id),
        FOREIGN KEY (skill_id) REFERENCES skill(id)
    )''')

    c.execute('''CREATE TABLE IF NOT EXISTS document (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        document_type TEXT NOT NULL,
        file_path TEXT NOT NULL,
        upload_date TEXT DEFAULT CURRENT_TIMESTAMP,
        student_id INTEGER,
        FOREIGN KEY (student_id) REFERENCES student(id)
    )''')

    # Project Table (already defined, ensuring it's present)
    c.execute('''CREATE TABLE IF NOT EXISTS project (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        title TEXT NOT NULL,
        description TEXT,
        project_link TEXT,
        start_date TEXT,
        end_date TEXT,
        status TEXT,
        technologies_used TEXT,
        student_id INTEGER,
        FOREIGN KEY (student_id) REFERENCES student(id)
    )''')

    c.execute('''CREATE TABLE IF NOT EXISTS admin (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        username TEXT UNIQUE,
        password TEXT,
        role TEXT DEFAULT 'Junior Admin',
        email TEXT UNIQUE,
        last_login TEXT,
        is_active INTEGER DEFAULT 1
    )''')

    c.execute('''CREATE TABLE IF NOT EXISTS company (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        name TEXT NOT NULL,
        position TEXT NOT NULL,
        description TEXT,
        salary TEXT,
        location TEXT,
        min_cgpa REAL,
        allowed_branches TEXT,
        application_deadline TEXT,
        date_posted TEXT DEFAULT CURRENT_TIMESTAMP,
        status TEXT DEFAULT 'Open'
    )''')

    c.execute('''CREATE TABLE IF NOT EXISTS application (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        student_id INTEGER,
        company_id INTEGER,
        application_date TEXT DEFAULT CURRENT_TIMESTAMP,
        status TEXT DEFAULT 'Applied',
        FOREIGN KEY (student_id) REFERENCES student(id),
        FOREIGN KEY (company_id) REFERENCES company(id)
    )''')

    # Default admin
    c.execute('SELECT * FROM admin LIMIT 1')
    if not c.fetchone():
        c.execute('INSERT INTO admin (username, password, email, role) VALUES (?, ?, ?, ?)',
                  ('admin', 'admin123', 'admin@college.edu', 'Super Admin'))

    # Default skills
    c.execute('SELECT * FROM skill LIMIT 1')
    if not c.fetchone():
        skills = [('Python',), ('Java',), ('SQL',), ('Data Science',), ('Web Development',)]
        c.executemany('INSERT INTO skill (name) VALUES (?)', skills)

    conn.commit()
    conn.close()

init_db()

# --- 4. Jinja Filter for datetime ---
@app.template_filter('format_datetime')
def format_datetime(value, format='%Y-%m-%d %H:%M'):
    if value:
        try:
            # Handle both date-only and full ISO format
            if 'T' in value:
                dt = datetime.fromisoformat(value)
            else:
                dt = datetime.strptime(value, '%Y-%m-%d')
            return dt.strftime(format)
        except ValueError:
            return value
    return 'N/A'

# --- 5. Routes ---

@app.route('/')
def home():
    return render_template('home.html')

@app.route('/register', methods=['GET', 'POST'])
def register():
    if request.method == 'POST':
        conn = get_db()
        c = conn.cursor()
        try:
            c.execute('INSERT INTO student (name, email, password) VALUES (?, ?, ?)',
                      (request.form['name'], request.form['email'], request.form['password']))
            conn.commit()
            flash("Registered successfully! Please log in.", "success")
            return redirect('/login')
        except sqlite3.IntegrityError:
            flash("Email already exists!", "danger")
        finally:
            conn.close()
    return render_template('register.html')

@app.route('/login', methods=['GET', 'POST'])
def login():
    if request.method == 'POST':
        conn = get_db()
        c = conn.cursor()
        c.execute('SELECT * FROM student WHERE email=? AND password=?',
                  (request.form['email'], request.form['password']))
        user = c.fetchone()
        conn.close()
        if user:
            session['student_id'] = user['id']
            flash("Logged in!", "success")
            return redirect('/dashboard')
        else:
            flash("Invalid credentials", "danger")
    return render_template('login.html')

@app.route('/admin_login', methods=['GET', 'POST'])
def admin_login():
    if request.method == 'POST':
        conn = get_db()
        c = conn.cursor()
        c.execute('SELECT * FROM admin WHERE username=? AND password=?',
                  (request.form['username'], request.form['password']))
        admin = c.fetchone()
        if admin:
            if not admin['is_active']:
                flash("Account inactive. Contact Super Admin.", "danger")
            else:
                session['admin_id'] = admin['id']
                session['admin_role'] = admin['role']
                c.execute('UPDATE admin SET last_login=? WHERE id=?',
                          (datetime.utcnow().isoformat(), admin['id']))
                conn.commit()
                conn.close()
                return redirect('/admin_dashboard')
        else:
            flash("Invalid admin credentials", "danger")
    return render_template('admin_login.html')

@app.route('/dashboard')
@login_required
def dashboard():
    conn = get_db()
    c = conn.cursor()
    
    student_id = session['student_id']

    c.execute("SELECT * FROM student WHERE id=?", (student_id,))
    student = c.fetchone()
    
    c.execute("SELECT * FROM company WHERE status='Open' ORDER BY date_posted DESC")
    companies = c.fetchall()
    
    c.execute('SELECT company_id FROM application WHERE student_id=?', (student_id,))
    applied = [row['company_id'] for row in c.fetchall()]

    # Fetch student projects
    c.execute("SELECT * FROM project WHERE student_id=? ORDER BY start_date DESC", (student_id,))
    projects = c.fetchall()
    
    conn.close()
    return render_template('dashboard.html', student=student, companies=companies, applied=applied, projects=projects)

# --- Project Management Routes ---

@app.route('/add_project', methods=['GET', 'POST'])
@login_required
def add_project():
    if request.method == 'POST':
        student_id = session['student_id']
        title = request.form['title']
        description = request.form['description']
        project_link = request.form.get('project_link')
        technologies_used = request.form.get('technologies_used')
        start_date = request.form.get('start_date')
        end_date = request.form.get('end_date')
        status = request.form.get('status')

        conn = get_db()
        c = conn.cursor()
        try:
            c.execute('''INSERT INTO project (title, description, project_link, technologies_used, start_date, end_date, status, student_id)
                         VALUES (?, ?, ?, ?, ?, ?, ?, ?)''',
                      (title, description, project_link, technologies_used, start_date, end_date, status, student_id))
            conn.commit()
            flash(f"Project '{title}' added successfully!", "success")
            return redirect(url_for('dashboard'))
        except Exception as e:
            flash(f"An error occurred while adding the project: {e}", "danger")
        finally:
            conn.close()
            
    return render_template('add_project.html')

@app.route('/edit_project/<int:project_id>', methods=['GET', 'POST'])
@login_required
def edit_project(project_id):
    conn = get_db()
    c = conn.cursor()
    student_id = session['student_id']

    # Fetch the project to edit and ensure it belongs to the logged-in student
    c.execute("SELECT * FROM project WHERE id=? AND student_id=?", (project_id, student_id))
    project = c.fetchone()

    if not project:
        flash("Project not found or you do not have permission to edit it.", "danger")
        conn.close()
        return redirect(url_for('dashboard'))

    if request.method == 'POST':
        title = request.form['title']
        description = request.form['description']
        project_link = request.form.get('project_link')
        technologies_used = request.form.get('technologies_used')
        start_date = request.form.get('start_date')
        end_date = request.form.get('end_date')
        status = request.form.get('status')
        
        try:
            c.execute('''UPDATE project SET 
                         title=?, description=?, project_link=?, technologies_used=?, start_date=?, end_date=?, status=?
                         WHERE id=? AND student_id=?''',
                      (title, description, project_link, technologies_used, start_date, end_date, status, project_id, student_id))
            conn.commit()
            flash(f"Project '{title}' updated successfully!", "success")
            return redirect(url_for('dashboard'))
        except Exception as e:
            flash(f"An error occurred while updating the project: {e}", "danger")
        finally:
            conn.close()
        
    conn.close()
    # If GET request, render the form with existing data
    return render_template('edit_project.html', project=project)

@app.route('/delete_project/<int:project_id>')
@login_required
def delete_project(project_id):
    conn = get_db()
    c = conn.cursor()
    student_id = session['student_id']

    # Ensure the project belongs to the student before deleting
    c.execute("SELECT title FROM project WHERE id=? AND student_id=?", (project_id, student_id))
    project = c.fetchone()

    if project:
        c.execute('DELETE FROM project WHERE id=? AND student_id=?', (project_id, student_id))
        conn.commit()
        flash(f"Project '{project['title']}' deleted successfully.", "success")
    else:
        flash("Project not found or you do not have permission to delete it.", "danger")

    conn.close()
    return redirect(url_for('dashboard'))


# --- Existing Routes (Unchanged or slightly adjusted for decorators) ---

@app.route('/apply/<int:company_id>')
@login_required
def apply(company_id):
    conn = get_db()
    c = conn.cursor()
    
    c.execute('SELECT * FROM application WHERE student_id=? AND company_id=?',
              (session['student_id'], company_id))
    if not c.fetchone():
        c.execute('INSERT INTO application (student_id, company_id) VALUES (?, ?)',
                  (session['student_id'], company_id))
        conn.commit()
        flash("Application submitted successfully!", "success")
    else:
        flash("Already applied to this company.", "info")
    conn.close()
    return redirect('/dashboard')

@app.route('/add_company', methods=['GET', 'POST'])
@admin_login_required
def add_company():
    if request.method == 'POST':
        conn = get_db()
        c = conn.cursor()
        deadline = request.form.get('application_deadline')
        c.execute('''INSERT INTO company (name, position, description, salary, location, min_cgpa, allowed_branches, application_deadline)
                     VALUES (?, ?, ?, ?, ?, ?, ?, ?)''',
                  (request.form['name'], request.form['position'], request.form.get('description'),
                   request.form.get('salary'), request.form.get('location'), request.form.get('min_cgpa'),
                   request.form.get('allowed_branches'), deadline))
        conn.commit()
        conn.close()
        flash("Company added!", "success")
        return redirect('/admin_dashboard')
    return render_template('add_company.html')

@app.route('/delete_company/<int:company_id>')
@admin_login_required
def delete_company(company_id):
    conn = get_db()
    c = conn.cursor()
    c.execute('DELETE FROM company WHERE id=?', (company_id,))
    c.execute('DELETE FROM application WHERE company_id=?', (company_id,))
    conn.commit()
    conn.close()
    flash("Company deleted successfully.", "success")
    return redirect('/admin_dashboard')

@app.route('/admin_dashboard')
@admin_login_required
def admin_dashboard():
    conn = get_db()
    c = conn.cursor()
    
    c.execute('SELECT * FROM company')
    companies = c.fetchall()
    
    c.execute('''SELECT application.id as app_id, student.name as student_name, company.name as company_name,
                  application.status, application.application_date
                  FROM application
                  JOIN student ON student.id = application.student_id
                  JOIN company ON company.id = application.company_id''')
    applications = c.fetchall()
    conn.close()
    return render_template('admin_dashboard.html', companies=companies, applications=applications)

@app.route('/logout')
def logout():
    session.clear()
    flash("Logged out.", "info")
    return redirect('/')

# --- Run App ---
if __name__ == '__main__':
    app.run(debug=True)
