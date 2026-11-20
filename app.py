import os
from flask import Flask, render_template, request, redirect, url_for, session, send_from_directory
import pdfplumber
from docx import Document
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.metrics.pairwise import cosine_similarity

app = Flask(__name__)
app.secret_key = "super_secret_key_for_fyp_saas"

UPLOAD_FOLDER = 'uploads'
os.makedirs(UPLOAD_FOLDER, exist_ok=True)
app.config['UPLOAD_FOLDER'] = UPLOAD_FOLDER

USERS = []         # Registered applicants
JOBS = []          # Job postings with categories & job types
APPLICATIONS = []  # Submissions and scores

def extract_resume_text(filepath):
    text = ""
    if filepath.endswith('.pdf'):
        try:
            with pdfplumber.open(filepath) as pdf:
                for page in pdf.pages:
                    text += page.extract_text() or ""
        except Exception as e:
            print("PDF Error:", e)
    elif filepath.endswith('.docx'):
        try:
            doc = Document(filepath)
            for para in doc.paragraphs:
                text += para.text + "\n"
        except Exception as e:
            print("Docx Error:", e)
    return text

def calculate_match_score(job_desc, candidate_text):
    if not candidate_text.strip():
        return 0.0
    
    # 1. TF-IDF Cosine Similarity Score
    documents = [job_desc, candidate_text]
    try:
        vectorizer = TfidfVectorizer(stop_words='english').fit_transform(documents)
        vectors = vectorizer.toarray()
        cosine_score = cosine_similarity([vectors[0]], [vectors[1]])[0][0]
    except Exception:
        cosine_score = 0.0

    # 2. Keyword / Word Overlap Score (Jaccard Similarity)
    job_words = set(job_desc.lower().split())
    cand_words = set(candidate_text.lower().split())
    
    stop_words = {'the', 'and', 'to', 'a', 'of', 'in', 'for', 'is', 'on', 'that', 'by', 'this', 'with', 'i', 'you'}
    job_words = job_words - stop_words
    cand_words = cand_words - stop_words

    if job_words:
        intersection = job_words.intersection(cand_words)
        keyword_score = len(intersection) / len(job_words)
    else:
        keyword_score = 0.0

    # 3. Hybrid Final Score (40% TF-IDF + 60% Exact Keyword Match)
    final_score = (cosine_score * 0.4) + (keyword_score * 0.6)
    percentage = round(final_score * 100, 2)
    return max(percentage, 5.0) if candidate_text.strip() else 0.0

# --- ROUTES ---

@app.route('/')
def home():
    return render_template('index.html', jobs=JOBS)

@app.route('/uploads/<filename>')
def uploaded_file(filename):
    return send_from_directory(app.config['UPLOAD_FOLDER'], filename)

@app.route('/signup', methods=['POST'])
def applicant_signup():
    name = request.form['name']
    email = request.form['email']
    phone = request.form['phone']
    password = request.form['password']
    
    if any(u['email'] == email for u in USERS):
        return render_template('index.html', jobs=JOBS, signup_error="Email already registered. Please login instead.", show_modal='signup')
    
    USERS.append({'name': name, 'email': email, 'phone': phone, 'password': password})
    session['applicant_logged_in'] = True
    session['applicant_email'] = email
    session['applicant_name'] = name
    return redirect(url_for('applicant_dashboard'))

@app.route('/login', methods=['POST'])
def applicant_login():
    email = request.form['email']
    password = request.form['password']
    
    user = next((u for u in USERS if u['email'] == email and u['password'] == password), None)
    if user:
        session['applicant_logged_in'] = True
        session['applicant_email'] = user['email']
        session['applicant_name'] = user['name']
        return redirect(url_for('applicant_dashboard'))
    else:
        return render_template('index.html', jobs=JOBS, login_error="Account not found or incorrect password. Please sign up first!", show_modal='login')

@app.route('/dashboard')
def applicant_dashboard():
    if not session.get('applicant_logged_in'):
        return redirect(url_for('home'))
    
    email = session.get('applicant_email')
    my_applications = [a for a in APPLICATIONS if a['email'] == email]
    return render_template('applicant_dashboard.html', name=session.get('applicant_name'), jobs=JOBS, applications=my_applications)

@app.route('/apply/<int:job_id>', methods=['GET', 'POST'])
def apply(job_id):
    if not session.get('applicant_logged_in'):
        return redirect(url_for('home'))
        
    job = next((j for j in JOBS if j['id'] == job_id), None)
    if not job:
        return "Job not found!", 404

    if request.method == 'POST':
        experience_answer = request.form['experience_answer']
        why_join = request.form['why_join']
        expected_salary = request.form['expected_salary']
        work_type = job.get('job_type', 'Full-Time')
        
        cv_file = request.files['cv']
        if cv_file:
            filename = cv_file.filename
            filepath = os.path.join(app.config['UPLOAD_FOLDER'], filename)
            cv_file.save(filepath)

            resume_text = extract_resume_text(filepath)
            full_candidate_profile = f"{resume_text}\n{experience_answer}\n{why_join}"
            
            score = calculate_match_score(job['description'], full_candidate_profile)

            if score < 50:
                status = f"Not Eligible ({score}% Match - Score is less than 50%)"
            else:
                status = "Under Review"

            application = {
                'job_id': job_id,
                'job_title': job['title'],
                'name': session.get('applicant_name'),
                'email': session.get('applicant_email'),
                'experience_answer': experience_answer,
                'why_join': why_join,
                'expected_salary': expected_salary,
                'work_type': work_type,
                'cv_filename': filename,
                'score': score,
                'status': status
            }
            global APPLICATIONS
            APPLICATIONS = [a for a in APPLICATIONS if not (a['email'] == session.get('applicant_email') and a['job_id'] == job_id)]
            APPLICATIONS.append(application)
            return redirect(url_for('applicant_dashboard'))

    return render_template('apply.html', job=job)

@app.route('/logout')
def applicant_logout():
    session.clear()
    return redirect(url_for('home'))

@app.route('/admin/login', methods=['GET', 'POST'])
def admin_login():
    if request.method == 'POST':
        if request.form['username'] == 'admin' and request.form['password'] == 'hr123':
            session['admin_logged_in'] = True
            return redirect(url_for('admin_dashboard'))
        else:
            return render_template('admin_login.html', error="Invalid Credentials")
    return render_template('admin_login.html')

@app.route('/admin/dashboard', methods=['GET', 'POST'])
def admin_dashboard():
    if not session.get('admin_logged_in'):
        return redirect(url_for('admin_login'))

    if request.method == 'POST':
        title = request.form['title']
        category = request.form['category']
        job_type = request.form['job_type']
        description = request.form['description']
        min_qual = request.form['min_qual']
        min_exp = request.form['min_exp']
        
        new_job = {
            'id': len(JOBS) + 1,
            'title': title,
            'category': category,
            'job_type': job_type,
            'description': description,
            'min_qual': min_qual,
            'min_exp': min_exp
        }
        JOBS.append(new_job)
        return redirect(url_for('admin_dashboard'))

    ranked_applications = sorted(APPLICATIONS, key=lambda x: x['score'], reverse=True)
    return render_template('admin.html', jobs=JOBS, applications=ranked_applications)

@app.route('/admin/edit/<int:job_id>', methods=['GET', 'POST'])
def edit_job(job_id):
    if not session.get('admin_logged_in'):
        return redirect(url_for('admin_login'))
    
    job = next((j for j in JOBS if j['id'] == job_id), None)
    if not job:
        return "Job not found!", 404

    if request.method == 'POST':
        job['title'] = request.form['title']
        job['category'] = request.form['category']
        job['job_type'] = request.form['job_type']
        job['description'] = request.form['description']
        job['min_qual'] = request.form['min_qual']
        job['min_exp'] = request.form['min_exp']
        return redirect(url_for('admin_dashboard'))

    return render_template('edit_job.html', job=job)

@app.route('/admin/logout')
def admin_logout():
    session.pop('admin_logged_in', None)
    return redirect(url_for('admin_login'))

if __name__ == '__main__':
    app.run(host='0.0.0.0', port=5000, debug=True)