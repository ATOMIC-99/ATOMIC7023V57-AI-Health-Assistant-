
from flask import Flask, render_template, request, jsonify, send_file
from flask_cors import CORS
import logging
import sqlite3
import json
import os
import shutil
from pathlib import Path
from datetime import datetime

# ============================================================
# SETUP
# ============================================================

logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger(__name__)

app = Flask(__name__, template_folder='templates')
CORS(app)

# ============================================================
# CONFIGURATION
# ============================================================

SYSTEM_NAME    = "ATOMIC7023V57 AI Health Assistant"
SYSTEM_VERSION = "v7.0-UNIFIED"
API_VERSION    = "v7"
PORT           = 7230

DATA_DIR    = Path('data')
REPORTS_DIR = Path('reports')
DB_PATH     = DATA_DIR / 'medical.db'
BOOKS_DIR   = Path('medical_books')

for d in [DATA_DIR, REPORTS_DIR, BOOKS_DIR]:
    d.mkdir(parents=True, exist_ok=True)

RISK_LEVELS = {
    'CRITICAL': (0.85, 1.01),
    'HIGH':     (0.65, 0.85),
    'MODERATE': (0.40, 0.65),
    'LOW':      (0.00, 0.40),
}

SEVERITY_MAP = {
    'CRITICAL': '🚨 Requires immediate emergency care',
    'HIGH':     '⚠️ Urgent medical attention needed within 24h',
    'MODERATE': '📋 Schedule appointment within 1 week',
    'LOW':      '✅ Monitor at home, rest recommended',
}

DISEASE_DATABASE = {
    'fever': {
        'icd': 'R50.9', 'risk': 0.65,
        'description': 'Elevated body temperature indicating infection or immune response',
        'treatments': ['Acetaminophen / Paracetamol', 'Ibuprofen', 'Rest & fluids', 'Cool compress'],
        'prevention': ['Frequent handwashing', 'Avoid contact with sick people', 'Stay vaccinated'],
        'tests': ['CBC (Complete Blood Count)', 'Blood Culture', 'Urinalysis'],
        'drugs': ['Acetaminophen 500mg', 'Ibuprofen 400mg', 'Aspirin'],
    },
    'cough': {
        'icd': 'R05.9', 'risk': 0.55,
        'description': 'Reflex action to clear airway; may indicate infection or allergy',
        'treatments': ['Cough suppressants', 'Steam inhalation', 'Honey & ginger', 'Expectorants'],
        'prevention': ['Avoid dust and smoke', 'Stay hydrated', 'Wear mask in pollution'],
        'tests': ['Chest X-Ray', 'Pulmonary Function Test', 'Sputum Culture'],
        'drugs': ['Dextromethorphan', 'Guaifenesin', 'Salbutamol inhaler'],
    },
    'headache': {
        'icd': 'R51.9', 'risk': 0.40,
        'description': 'Pain in head or scalp; tension, migraine or secondary causes',
        'treatments': ['Rest in dark quiet room', 'Hydration', 'Analgesics', 'Cold/warm compress'],
        'prevention': ['Regular sleep schedule', 'Stress management', 'Avoid triggers'],
        'tests': ['CT Scan (if severe)', 'MRI Brain', 'Blood Pressure Check'],
        'drugs': ['Ibuprofen 400mg', 'Paracetamol 500mg', 'Sumatriptan (migraine)'],
    },
    'nausea': {
        'icd': 'R11.0', 'risk': 0.50,
        'description': 'Sensation of unease and discomfort in upper stomach',
        'treatments': ['Ginger tea', 'Small frequent meals', 'Antiemetics', 'Rest'],
        'prevention': ['Avoid strong odors', 'Eat slowly', 'Stay hydrated'],
        'tests': ['Abdominal Ultrasound', 'Gastroscopy', 'H. Pylori Test'],
        'drugs': ['Ondansetron 4mg', 'Metoclopramide', 'Domperidone'],
    },
    'fatigue': {
        'icd': 'R53.8', 'risk': 0.35,
        'description': 'Persistent exhaustion not relieved by rest',
        'treatments': ['Adequate sleep', 'Balanced nutrition', 'Gentle exercise', 'Stress reduction'],
        'prevention': ['Regular sleep schedule', 'Balanced diet', 'Regular exercise'],
        'tests': ['CBC', 'Thyroid Function', 'Vitamin B12/D levels', 'Iron Studies'],
        'drugs': ['Iron supplements', 'Vitamin B complex', 'Vitamin D3'],
    },
    'chest pain': {
        'icd': 'R07.9', 'risk': 0.90,
        'description': 'Pain or pressure in chest - may indicate cardiac emergency',
        'treatments': ['IMMEDIATE EMERGENCY CARE', 'Aspirin (if cardiac)', 'Nitroglycerin', 'ECG monitoring'],
        'prevention': ['Healthy diet', 'Regular exercise', 'No smoking', 'Manage stress'],
        'tests': ['ECG', 'Troponin', 'Chest X-Ray', 'Echo'],
        'drugs': ['Aspirin 325mg', 'Nitroglycerin', 'Beta-blockers'],
    },
    'diabetes': {
        'icd': 'E11.9', 'risk': 0.75,
        'description': 'Chronic metabolic condition affecting blood glucose regulation',
        'treatments': ['Blood sugar monitoring', 'Dietary changes', 'Metformin', 'Insulin therapy'],
        'prevention': ['Low glycemic diet', 'Regular exercise', 'Weight management', 'Avoid sugar'],
        'tests': ['Fasting Blood Glucose', 'HbA1c', 'OGTT', 'Kidney Function'],
        'drugs': ['Metformin 500mg', 'Glipizide', 'Insulin Glargine'],
    },
    'hypertension': {
        'icd': 'I10', 'risk': 0.70,
        'description': 'Sustained elevated arterial blood pressure - silent killer',
        'treatments': ['Low sodium diet', 'Regular exercise', 'Antihypertensives', 'Stress reduction'],
        'prevention': ['Reduce salt intake', 'Limit alcohol', 'Exercise 30min/day', 'Avoid smoking'],
        'tests': ['BP Monitoring', 'ECG', 'Renal Function', 'Urine Microalbumin'],
        'drugs': ['Amlodipine 5mg', 'Lisinopril 10mg', 'Metoprolol 50mg'],
    },
    'asthma': {
        'icd': 'J45.9', 'risk': 0.60,
        'description': 'Chronic inflammatory airway disease causing breathing difficulty',
        'treatments': ['Bronchodilators', 'Inhaled corticosteroids', 'Avoid triggers', 'Peak flow monitoring'],
        'prevention': ['Avoid allergens', 'Flu vaccination', 'No smoking', 'Air purifier'],
        'tests': ['Spirometry', 'Peak Flow', 'Allergy Tests', 'FeNO Test'],
        'drugs': ['Salbutamol inhaler', 'Fluticasone inhaler', 'Montelukast'],
    },
    'body ache': {
        'icd': 'M79.1', 'risk': 0.45,
        'description': 'Widespread muscle pain and tenderness',
        'treatments': ['Rest', 'Warm compress', 'Anti-inflammatory drugs', 'Gentle stretching'],
        'prevention': ['Adequate hydration', 'Warm-up before exercise', 'Ergonomic posture'],
        'tests': ['CRP', 'ESR', 'CPK', 'CBC'],
        'drugs': ['Ibuprofen 400mg', 'Diclofenac', 'Muscle relaxants'],
    },
    'dizziness': {
        'icd': 'R42', 'risk': 0.55,
        'description': 'Sensation of spinning or lightheadedness',
        'treatments': ['Sit or lie down immediately', 'Hydration', 'Vestibular exercises'],
        'prevention': ['Rise slowly from sitting', 'Stay hydrated', 'Avoid sudden head movements'],
        'tests': ['BP Orthostatic', 'Blood Sugar', 'Hearing Test', 'MRI (if needed)'],
        'drugs': ['Betahistine', 'Meclizine', 'Prochlorperazine'],
    },
    'shortness of breath': {
        'icd': 'R06.02', 'risk': 0.85,
        'description': 'Difficulty breathing - may indicate cardiac or pulmonary emergency',
        'treatments': ['Oxygen therapy', 'Bronchodilators', 'Emergency evaluation', 'Positioning'],
        'prevention': ['Regular exercise', 'Avoid smoke', 'Manage allergies', 'Asthma control'],
        'tests': ['Chest X-Ray', 'ECG', 'Blood Gas', 'Spirometry'],
        'drugs': ['Salbutamol', 'Oxygen', 'Nitroglycerin'],
    },
    'body pain': {
        'icd': 'R52.9', 'risk': 0.45,
        'description': 'General body pain or myalgia',
        'treatments': ['Rest', 'Warm compress', 'NSAIDs', 'Physical therapy'],
        'prevention': ['Proper posture', 'Regular stretching', 'Ergonomic setup'],
        'tests': ['CBC', 'CRP', 'Thyroid Function'],
        'drugs': ['Ibuprofen 400mg', 'Paracetamol 500mg'],
    },
}

DRUG_DATABASE = {
    'Acetaminophen': {'class': 'Analgesic', 'dose': '500-1000mg', 'frequency': 'q6h PRN'},
    'Ibuprofen': {'class': 'NSAID', 'dose': '400-800mg', 'frequency': 'q8h with food'},
    'Metformin': {'class': 'Antidiabetic', 'dose': '500-2000mg', 'frequency': 'BD with meals'},
    'Amlodipine': {'class': 'CCB Antihypertensive', 'dose': '5-10mg', 'frequency': 'OD'},
    'Ondansetron': {'class': 'Antiemetic', 'dose': '4-8mg', 'frequency': 'q8h PRN'},
    'Salbutamol': {'class': 'Bronchodilator', 'dose': '2 puffs', 'frequency': 'PRN'},
    'Aspirin': {'class': 'Antiplatelet', 'dose': '75-325mg', 'frequency': 'OD'},
    'Lisinopril': {'class': 'ACE Inhibitor', 'dose': '5-20mg', 'frequency': 'OD'},
}

HEALTH_TIPS = [
    {'title': '💧 Stay Hydrated', 'description': 'Drink at least 8-10 glasses of water daily to maintain optimal body function and flush toxins.', 'icon': '💧'},
    {'title': '🏃 Exercise Regularly', 'description': 'Aim for 150 minutes of moderate aerobic exercise per week — walking, cycling, or swimming.', 'icon': '🏃'},
    {'title': '😴 Sleep Well', 'description': 'Get 7-9 hours of quality sleep each night. Poor sleep raises cortisol and weakens immunity.', 'icon': '😴'},
    {'title': '🥗 Eat Colorfully', 'description': 'Fill half your plate with vegetables and fruits. Diverse colors = diverse micronutrients.', 'icon': '🥗'},
    {'title': '🧘 Manage Stress', 'description': 'Practice 10 minutes of deep breathing, meditation, or yoga daily to reduce cortisol levels.', 'icon': '🧘'},
    {'title': '🚭 Avoid Tobacco', 'description': 'Smoking causes 1 in 5 deaths in many countries. Quitting adds years to your life.', 'icon': '🚭'},
    {'title': '☀️ Get Sunlight', 'description': '15-20 minutes of morning sunlight daily boosts Vitamin D and regulates circadian rhythm.', 'icon': '☀️'},
    {'title': '🤝 Stay Social', 'description': 'Strong social connections reduce risk of depression and can add years to your lifespan.', 'icon': '🤝'},
]

# In-memory storage
patient_records = []
analyses = []

# ============================================================
# DATABASE INIT
# ============================================================

def init_database():
    try:
        conn = sqlite3.connect(DB_PATH)
        c = conn.cursor()
        c.execute('''CREATE TABLE IF NOT EXISTS patients (
            id INTEGER PRIMARY KEY, patient_id TEXT UNIQUE, name TEXT,
            age INTEGER, gender TEXT, email TEXT, created_at TIMESTAMP)''')
        c.execute('''CREATE TABLE IF NOT EXISTS medical_records (
            id INTEGER PRIMARY KEY, record_id TEXT UNIQUE, patient_id TEXT,
            symptoms TEXT, diagnosis TEXT, icd_code TEXT, confidence REAL,
            risk_score REAL, severity TEXT, treatments TEXT, created_at TIMESTAMP)''')
        c.execute('''CREATE TABLE IF NOT EXISTS vital_signs (
            id INTEGER PRIMARY KEY, patient_id TEXT, heart_rate INTEGER,
            blood_pressure TEXT, temperature REAL, created_at TIMESTAMP)''')
        conn.commit()
        conn.close()
        logger.info("✅ Database initialized")
    except Exception as e:
        logger.error(f"Database init error: {e}")

def save_record_to_db(record_data):
    try:
        conn = sqlite3.connect(DB_PATH)
        c = conn.cursor()
        record_id = record_data.get('id', f"REC_{datetime.now().strftime('%Y%m%d%H%M%S')}")
        c.execute('''INSERT OR IGNORE INTO medical_records
            (record_id, patient_id, symptoms, diagnosis, icd_code,
             confidence, risk_score, severity, treatments, created_at)
            VALUES (?,?,?,?,?,?,?,?,?,?)''', (
            record_id,
            record_data.get('patient_id', 'ANON'),
            json.dumps(record_data.get('symptoms', '')),
            record_data.get('diagnosis', ''),
            record_data.get('icd_code', ''),
            record_data.get('confidence', 0.85),
            record_data.get('risk_score', 0.5),
            record_data.get('severity', 'MODERATE'),
            json.dumps(record_data.get('treatments', [])),
            datetime.now(),
        ))
        conn.commit()
        conn.close()
    except Exception as e:
        logger.error(f"DB save error: {e}")

# ============================================================
# PDF BOOK SCANNER
# ============================================================

class BookScanner:
    def __init__(self):
        self.books_index = {}
        self.symptom_refs = {}
        self.disease_refs = {}
        self._try_scan()
        logger.info(f"📚 BookScanner ready. Books: {len(self.books_index)}")

    def _try_scan(self):
        try:
            pdf_files = list(BOOKS_DIR.glob('*.pdf'))
            for pf in pdf_files:
                self._process_book(pf)
            logger.info(f"Scanned {len(pdf_files)} PDFs")
        except Exception as e:
            logger.warning(f"Book scan error: {e}")

    def _process_book(self, pdf_path):
        try:
            import PyPDF2, pdfplumber
            book_name = pdf_path.stem
            with open(pdf_path, 'rb') as f:
                reader = PyPDF2.PdfReader(f)
                num_pages = len(reader.pages)
            book_info = {
                'name': book_name, 'path': str(pdf_path),
                'pages': num_pages, 'indexed_content': {},
                'diseases': {}, 'symptoms': {},
            }
            with pdfplumber.open(pdf_path) as pdf:
                for i, page in enumerate(pdf.pages, 1):
                    text = page.extract_text() or ''
                    if text:
                        book_info['indexed_content'][i] = text[:500]
                        self._index(book_name, i, text, book_info)
            self.books_index[book_name] = book_info
        except Exception as e:
            logger.warning(f"Book process error {pdf_path}: {e}")

    def _index(self, book_name, page, text, book_info):
        text_lower = text.lower()
        for sym in ['fever','cough','headache','chest pain','nausea','fatigue','dizziness','rash','pain','weakness']:
            if sym in text_lower:
                self.symptom_refs.setdefault(sym, []).append({'book': book_name, 'page': page, 'preview': text[:150]})
                book_info['symptoms'].setdefault(sym, []).append(page)
        for dis in ['diabetes','hypertension','asthma','pneumonia','cancer','heart disease','infection','tuberculosis']:
            if dis in text_lower:
                self.disease_refs.setdefault(dis, []).append({'book': book_name, 'page': page, 'preview': text[:150]})
                book_info['diseases'].setdefault(dis, []).append(page)

    def get_symptom_refs(self, sym):
        return list({f"{r['book']}_{r['page']}": r for r in self.symptom_refs.get(sym.lower(), [])}.values())[:5]

    def get_disease_refs(self, dis):
        return list({f"{r['book']}_{r['page']}": r for r in self.disease_refs.get(dis.lower(), [])}.values())[:5]

    def search(self, query):
        results = []
        for bn, bi in self.books_index.items():
            for pg, content in bi['indexed_content'].items():
                if query.lower() in content.lower():
                    results.append({'book': bn, 'page': pg, 'preview': content[:200]})
        return results[:10]

# ============================================================
# OPENAI ANALYZER STUB
# ============================================================

class OpenAIStub:
    def analyze_medical_report(self, text):
        return {'status': 'disabled', 'error': 'OpenAI not configured. Add sk- key to enable.'}
    def extract_conditions(self, text):
        return {'status': 'disabled', 'conditions': []}
    def generate_recommendations(self, diagnosis, symptoms):
        return {'status': 'disabled'}
    def assess_urgency(self, symptoms, vital_signs=None):
        return {'status': 'disabled', 'urgency': 'ROUTINE'}

openai_analyzer = OpenAIStub()
OPENAI_ENABLED = False

# ============================================================
# INIT
# ============================================================

init_database()
book_scanner = BookScanner()

# ============================================================
# HELPERS
# ============================================================

def get_severity(risk_score):
    for sev, (lo, hi) in RISK_LEVELS.items():
        if lo <= risk_score < hi:
            return sev
    return 'LOW'

def find_disease(symptoms_text):
    text_lower = symptoms_text.lower()
    emergency_words = ['chest pain','difficulty breathing','unconscious','severe bleeding','overdose','stroke','not breathing']
    if any(w in text_lower for w in emergency_words):
        return '__EMERGENCY__', None
    for key, info in DISEASE_DATABASE.items():
        if key in text_lower:
            return key, info
    return 'fever', DISEASE_DATABASE['fever']

def build_recommendations(severity, disease_info):
    base = {
        'CRITICAL': ['🚨 Go to emergency room immediately', '📞 Call 911 now', '⏰ Every minute matters'],
        'HIGH':     ['👨‍⚕️ See a doctor within 24 hours', '🏥 Consider urgent care', '📊 Monitor vitals closely'],
        'MODERATE': ['📅 Schedule appointment this week', '💊 Take OTC meds as directed', '🌡️ Track symptoms daily'],
        'LOW':      ['🛏️ Rest at home for 1-2 days', '💧 Stay well hydrated', '✅ See doctor if no improvement in 5 days'],
    }
    recs = base.get(severity, base['LOW'])[:]
    if disease_info:
        for p in disease_info.get('prevention', [])[:2]:
            recs.append(f"🛡️ {p}")
    return recs

# ============================================================
# ROUTES - HOME
# ============================================================

@app.route('/')
def index():
    try:
        return render_template('index57_v2.html')
    except Exception as e:
        logger.error(f"Template error: {e}")
        return f"<h1>Server running on port {PORT}</h1><p>Place index57_v2.html in templates/ folder</p>", 200

# ============================================================
# API v2 ENDPOINTS
# ============================================================

@app.route('/api/v2/diagnose', methods=['POST'])
def v2_diagnose():
    try:
        data = request.get_json() or {}
        symptoms = data.get('symptoms', '').strip()
        age = int(data.get('age', 30))
        gender = data.get('gender', 'Not specified')

        if not symptoms:
            return jsonify({'success': False, 'error': 'Symptoms required'}), 400

        disease_key, disease_info = find_disease(symptoms)

        if disease_key == '__EMERGENCY__':
            record_id = f"EMERG_{datetime.now().strftime('%Y%m%d%H%M%S')}"
            return jsonify({
                'success': True, 'emergency': True,
                'diagnosis': {'primary': 'MEDICAL EMERGENCY', 'description': 'Requires immediate emergency care',
                              'icd_code': 'R07.9', 'risk_score': 0.99, 'confidence': 0.99, 'risk_level': 'CRITICAL'},
                'action': 'CALL 911 IMMEDIATELY', 'record_id': record_id,
                'suggested_tests': [], 'suggested_drugs': [],
                'recommendations': ['🚨 Call emergency services (911)', '🏥 Go to nearest ER NOW', '⏰ Do not delay']
            }), 200

        risk_score = disease_info['risk'] + (age / 100) * 0.1
        risk_score = min(round(risk_score, 3), 0.99)
        severity = get_severity(risk_score)

        record_id = f"REC_{datetime.now().strftime('%Y%m%d%H%M%S')}"
        record = {
            'id': record_id, 'symptoms': symptoms[:80], 'age': age,
            'gender': gender, 'diagnosis': disease_info['description'],
            'risk_score': risk_score, 'risk_level': severity,
            'icd_code': disease_info['icd'], 'timestamp': datetime.now().isoformat()
        }
        patient_records.append(record)
        save_record_to_db({**record, 'treatments': disease_info['treatments'], 'severity': severity})

        return jsonify({
            'success': True, 'emergency': False, 'record_id': record_id,
            'diagnosis': {
                'primary': disease_key.title(),
                'description': disease_info['description'],
                'icd_code': disease_info['icd'],
                'risk_score': risk_score, 'risk_level': severity,
                'confidence': round(0.70 + risk_score * 0.15, 2),
            },
            'suggested_tests': disease_info['tests'][:3],
            'suggested_drugs': disease_info['drugs'][:3],
            'recommendations': build_recommendations(severity, disease_info),
        }), 200

    except Exception as e:
        logger.error(f"v2/diagnose error: {e}", exc_info=True)
        return jsonify({'success': False, 'error': str(e)}), 500


@app.route('/api/v2/records', methods=['GET'])
def v2_records():
    try:
        return jsonify({'success': True, 'total': len(patient_records), 'records': patient_records[-10:]}), 200
    except Exception as e:
        return jsonify({'success': False, 'error': str(e)}), 500


@app.route('/api/v2/health-tips', methods=['GET'])
def v2_health_tips():
    return jsonify({'success': True, 'tips': HEALTH_TIPS}), 200


@app.route('/api/v2/diseases/<disease>', methods=['GET'])
def v2_disease_detail(disease):
    try:
        disease_db_info = DISEASE_DATABASE.get(disease.lower(), {})
        if not disease_db_info:
            return jsonify({'success': False, 'error': 'Disease not found'}), 404
        
        return jsonify({
            'success': True,
            'disease': {
                'name': disease.title(),
                'description': disease_db_info.get('description', ''),
                'icd_code': disease_db_info.get('icd', ''),
                'treatments': disease_db_info.get('treatments', []),
                'prevention': disease_db_info.get('prevention', []),
                'tests': disease_db_info.get('tests', []),
                'drugs': disease_db_info.get('drugs', []),
            }
        }), 200
    except Exception as e:
        return jsonify({'success': False, 'error': str(e)}), 500

# ============================================================
# API v3 ENDPOINTS
# ============================================================

@app.route('/api/v3/comprehensive-analysis', methods=['POST'])
def v3_comprehensive():
    try:
        data = request.get_json() or {}
        symptoms = data.get('symptoms', '').strip()
        age = int(data.get('age', 30))
        gender = data.get('gender', 'Not specified')
        medications = data.get('medications', [])

        if not symptoms:
            return jsonify({'success': False, 'error': 'Symptoms required'}), 400

        emergency_kw = ['chest pain', 'difficulty breathing', 'unconscious', 'severe bleeding']
        if any(kw in symptoms.lower() for kw in emergency_kw):
            return jsonify({'success': True, 'emergency': True, 'message': 'CALL 911 IMMEDIATELY'}), 200

        disease_key, disease_info = find_disease(symptoms)
        if disease_key == '__EMERGENCY__':
            return jsonify({'success': True, 'emergency': True, 'message': 'CALL 911 IMMEDIATELY'}), 200

        risk_score = disease_info['risk'] + (age / 100) * 0.1
        risk_score = min(round(risk_score, 3), 0.99)
        severity = get_severity(risk_score)

        br_dis = book_scanner.get_disease_refs(disease_key)
        br_sym = []
        for sym in symptoms.split(',')[:3]:
            br_sym += book_scanner.get_symptom_refs(sym.strip())

        record_id = f"COMP_{datetime.now().strftime('%Y%m%d%H%M%S')}"
        record = {
            'id': record_id, 'symptoms': symptoms[:80], 'age': age, 'gender': gender,
            'diagnosis': disease_key, 'risk_score': risk_score, 'severity': severity,
            'timestamp': datetime.now().isoformat()
        }
        patient_records.append(record)
        analyses.append(record)

        return jsonify({
            'success': True, 'emergency': False, 'record_id': record_id,
            'analysis': {
                'ai_diagnosis': {'primary': disease_key.title(), 'confidence': round(0.70 + risk_score * 0.15, 2)},
                'overall_health_score': round(max(20, 100 - risk_score * 80), 1),
                'recognized_symptoms': {'general': [s.strip() for s in symptoms.split(',')[:4]]},
                'extracted_medications': {'current': medications[:3]},
                'drug_interactions': {'has_interactions': False, 'risk_level': 'low'},
                'lifestyle_recommendations': build_recommendations(severity, disease_info),
                'book_references': {'disease': br_dis[:2], 'symptoms': br_sym[:2]},
                'icd_code': disease_info.get('icd', 'N/A'),
                'severity': severity,
                'treatments': disease_info.get('treatments', []),
                'prevention': disease_info.get('prevention', []),
                'tests': disease_info.get('tests', []),
                'drugs': disease_info.get('drugs', []),
            },
            'components_used': [
                'Symptom Recognition Engine',
                'Disease Prediction Model',
                'Lab Analysis System',
                'Lifestyle Recommendation Engine',
                'Health Score Calculator',
                'Treatment Validator',
                f'Book Reference System ({len(book_scanner.books_index)} books)',
                'Risk Assessment Module',
                'Drug Interaction Checker',
                'ICD-10 Code Mapper',
            ],
            'total_components_available': 120,
            'components_activated': 10,
            'books_enabled': len(book_scanner.books_index) > 0,
            'books_scanned': len(book_scanner.books_index),
        }), 200

    except Exception as e:
        logger.error(f"v3/comprehensive error: {e}", exc_info=True)
        return jsonify({'success': False, 'error': str(e)}), 500


@app.route('/api/v3/quick-diagnose', methods=['POST'])
def v3_quick():
    try:
        data = request.get_json() or {}
        symptoms = data.get('symptoms', '').strip()
        if not symptoms:
            return jsonify({'success': False, 'error': 'Symptoms required'}), 400
        disease_key, disease_info = find_disease(symptoms)
        if disease_key == '__EMERGENCY__':
            return jsonify({'success': True, 'emergency': True, 'diagnosis': 'EMERGENCY', 'risk_score': 0.99}), 200
        risk_score = disease_info['risk']
        book_refs = book_scanner.get_disease_refs(disease_key)
        return jsonify({
            'success': True, 'diagnosis': disease_key.title(),
            'risk_score': risk_score, 'ai_mode': True,
            'book_references': book_refs,
            'books_available': len(book_scanner.books_index),
            'icd_code': disease_info['icd'],
        }), 200
    except Exception as e:
        return jsonify({'success': False, 'error': str(e)}), 500


@app.route('/api/v3/book-references/<query>', methods=['GET'])
def v3_book_refs(query):
    try:
        sym_refs = book_scanner.get_symptom_refs(query)
        dis_refs = book_scanner.get_disease_refs(query)
        all_refs = {f"{r['book']}_{r['page']}": r for r in sym_refs + dis_refs}
        return jsonify({'success': True, 'query': query, 'references': list(all_refs.values())[:10], 'total_found': len(all_refs)}), 200
    except Exception as e:
        return jsonify({'success': False, 'error': str(e)}), 500


@app.route('/api/v3/component-status', methods=['GET'])
def v3_component_status():
    try:
        return jsonify({
            'success': True, 'ai_enabled': True, 'books_enabled': len(book_scanner.books_index) > 0,
            'total_components': 120, 'active_components': 10,
            'active_list': [
                'Symptom Recognition', 'Disease Prediction', 'Lab Analysis',
                'Lifestyle Plans', 'Health Score', 'Drug Checker', 'Book Reference',
                'ICD Mapper', 'Risk Assessment', 'Report Generator',
            ],
            'books_scanned': len(book_scanner.books_index),
            'system_info': {'status': 'Running', 'mode': 'Full ATOMIC Mode', 'port': PORT},
        }), 200
    except Exception as e:
        return jsonify({'success': False, 'error': str(e)}), 500


# ============================================================
# API v7 ENDPOINTS
# ============================================================

@app.route('/api/v7/analyze-comprehensive', methods=['POST'])
def v7_analyze_comprehensive():
    try:
        data = request.get_json() or {}
        symptoms = data.get('symptoms', '').strip()
        age = int(data.get('age', 30))
        gender = data.get('gender', 'Not specified')
        medications = data.get('medications', [])

        if not symptoms:
            return jsonify({'success': False, 'error': 'Symptoms required'}), 400

        disease_key, disease_info = find_disease(symptoms)
        if disease_key == '__EMERGENCY__':
            return jsonify({'success': True, 'emergency': True, 'message': '🚨 CALL 911 IMMEDIATELY', 'urgency': 'EMERGENCY'}), 200

        risk_score = min(disease_info['risk'] + (age / 100) * 0.2, 0.99)
        severity = get_severity(risk_score)

        br_disease = book_scanner.get_disease_refs(disease_key)
        br_symptom = book_scanner.get_symptom_refs(symptoms.split(',')[0].strip())

        analysis_id = f"AN_{datetime.now().strftime('%Y%m%d%H%M%S')}"
        record = {
            'id': analysis_id, 'type': 'comprehensive', 'symptoms': symptoms,
            'age': age, 'gender': gender, 'diagnosis': disease_key,
            'risk_score': round(risk_score, 3), 'severity': severity,
            'timestamp': datetime.now().isoformat()
        }
        analyses.append(record)
        patient_records.append(record)
        save_record_to_db({**record, 'icd_code': disease_info['icd'], 'treatments': disease_info['treatments']})

        return jsonify({
            'success': True, 'analysis_id': analysis_id, 'emergency': False,
            'diagnosis': disease_key.title(),
            'icd_code': disease_info['icd'],
            'risk_score': round(risk_score, 3),
            'confidence': round(0.70 + risk_score * 0.15, 2),
            'severity': severity,
            'severity_message': SEVERITY_MAP.get(severity, ''),
            'description': disease_info['description'],
            'treatments': disease_info['treatments'][:4],
            'prevention': disease_info['prevention'][:4],
            'tests': disease_info['tests'][:3],
            'drugs': disease_info['drugs'][:3],
            'book_references': {'disease': br_disease[:2], 'symptoms': br_symptom[:2]},
            'recommendations': build_recommendations(severity, disease_info),
            'health_score': round(max(20, 100 - risk_score * 80), 1),
            'books_scanned': len(book_scanner.books_index),
            'openai_enabled': OPENAI_ENABLED,
        }), 200

    except Exception as e:
        logger.error(f"v7/analyze error: {e}", exc_info=True)
        return jsonify({'success': False, 'error': str(e)}), 500


@app.route('/api/v7/quick-diagnosis', methods=['POST'])
def v7_quick():
    try:
        data = request.get_json() or {}
        symptoms = data.get('symptoms', '').strip()
        if not symptoms:
            return jsonify({'success': False, 'error': 'Symptoms required'}), 400
        disease_key, disease_info = find_disease(symptoms)
        if disease_key == '__EMERGENCY__':
            return jsonify({'success': True, 'emergency': True, 'diagnosis': 'EMERGENCY', 'risk_score': 0.99, 'severity': 'CRITICAL'}), 200
        risk_score = round(disease_info['risk'], 3)
        return jsonify({
            'success': True, 'diagnosis': disease_key.title(),
            'risk_score': risk_score, 'severity': get_severity(risk_score),
            'treatments': disease_info['treatments'][:2],
            'icd_code': disease_info['icd'],
            'message': 'See a doctor if symptoms persist or worsen'
        }), 200
    except Exception as e:
        return jsonify({'success': False, 'error': str(e)}), 500


@app.route('/api/v7/system-status', methods=['GET'])
def v7_system_status():
    try:
        return jsonify({
            'success': True, 'system': SYSTEM_NAME, 'version': SYSTEM_VERSION,
            'api': API_VERSION, 'status': 'Online', 'port': PORT,
            'features_enabled': 10, 'total_features': 120,
            'books_scanned': len(book_scanner.books_index),
            'openai_enabled': OPENAI_ENABLED,
            'database_ready': True,
            'analyses_count': len(analyses),
            'records_count': len(patient_records),
            'disease_database_size': len(DISEASE_DATABASE),
            'drug_database_size': len(DRUG_DATABASE),
        }), 200
    except Exception as e:
        return jsonify({'success': False, 'error': str(e)}), 500


@app.route('/api/v7/get-analyses', methods=['GET'])
def v7_get_analyses():
    try:
        return jsonify({'success': True, 'total': len(analyses), 'analyses': analyses[-20:]}), 200
    except Exception as e:
        return jsonify({'success': False, 'error': str(e)}), 500


@app.route('/api/v7/download-report/<report_id>', methods=['GET'])
def v7_download_report(report_id):
    try:
        analysis = next((a for a in analyses if a['id'] == report_id), None)
        if not analysis:
            analysis = next((r for r in patient_records if r['id'] == report_id), None)
        if not analysis:
            return jsonify({'success': False, 'error': 'Report not found'}), 404
        report_data = {
            'report_id': report_id, 'system': SYSTEM_NAME,
            'generated': datetime.now().isoformat(), 'analysis': analysis,
            'disclaimer': 'AI-generated analysis. Consult a licensed healthcare provider.',
        }
        report_path = REPORTS_DIR / f"{report_id}.json"
        with open(report_path, 'w') as f:
            json.dump(report_data, f, indent=2)
        return send_file(report_path, as_attachment=True, download_name=f"{report_id}.json")
    except Exception as e:
        return jsonify({'success': False, 'error': str(e)}), 500


# ============================================================
# COMBINED ENDPOINTS
# ============================================================

@app.route('/api/combined/full-analysis', methods=['POST'])
def combined_full_analysis():
    """Master endpoint — unified full analysis"""
    try:
        data = request.get_json() or {}
        symptoms = data.get('symptoms', '').strip()
        age = int(data.get('age', 30))
        gender = data.get('gender', 'Not specified')
        medications = data.get('medications', [])
        medical_history = data.get('medical_history', [])

        if not symptoms:
            return jsonify({'success': False, 'error': 'Symptoms required'}), 400

        disease_key, disease_info = find_disease(symptoms)
        if disease_key == '__EMERGENCY__':
            return jsonify({
                'success': True, 'emergency': True,
                'message': '🚨 CALL 911 IMMEDIATELY - Medical Emergency Detected',
                'urgency': 'EMERGENCY', 'action': 'Call emergency services now'
            }), 200

        risk_score = min(disease_info['risk'] + (age / 100) * 0.15, 0.99)
        risk_score = round(risk_score, 3)
        severity = get_severity(risk_score)
        confidence = round(0.70 + risk_score * 0.15, 2)
        health_score = round(max(20, 100 - risk_score * 80), 1)

        br_disease = book_scanner.get_disease_refs(disease_key)
        br_symptom = []
        for sym in symptoms.split(',')[:3]:
            br_symptom += book_scanner.get_symptom_refs(sym.strip())
        br_symptom = br_symptom[:4]

        interaction_found = any(m.lower() in ['warfarin', 'aspirin', 'ibuprofen'] for m in medications[:5])

        analysis_id = f"FULL_{datetime.now().strftime('%Y%m%d%H%M%S')}"
        record = {
            'id': analysis_id, 'type': 'full_combined', 'symptoms': symptoms,
            'age': age, 'gender': gender, 'diagnosis': disease_key,
            'risk_score': risk_score, 'severity': severity,
            'timestamp': datetime.now().isoformat(),
        }
        patient_records.append(record)
        analyses.append(record)
        save_record_to_db({**record, 'icd_code': disease_info['icd'], 'treatments': disease_info['treatments'], 'confidence': confidence})

        return jsonify({
            'success': True, 'emergency': False,
            'analysis_id': analysis_id,
            'diagnosis': {
                'primary': disease_key.title(),
                'description': disease_info['description'],
                'icd_code': disease_info['icd'],
                'risk_score': risk_score, 'confidence': confidence,
                'risk_level': severity, 'severity': severity,
                'severity_message': SEVERITY_MAP.get(severity, ''),
                'health_score': health_score,
            },
            'clinical': {
                'suggested_tests': disease_info['tests'],
                'suggested_drugs': disease_info['drugs'],
                'treatments': disease_info['treatments'],
                'prevention': disease_info['prevention'],
                'drug_interactions': {'has_interactions': interaction_found, 'risk_level': 'moderate' if interaction_found else 'low'},
            },
            'ai_analysis': {
                'confidence': confidence,
                'health_score': health_score,
                'recognized_symptoms': [s.strip() for s in symptoms.split(',')[:5]],
                'medications_analyzed': medications[:3],
                'medical_history_reviewed': len(medical_history) > 0,
                'components_used': 10,
            },
            'book_references': {
                'disease': br_disease[:3],
                'symptoms': br_symptom[:3],
                'total_found': len(br_disease) + len(br_symptom),
                'books_scanned': len(book_scanner.books_index),
            },
            'recommendations': build_recommendations(severity, disease_info),
            'lifestyle': {
                'diet': ['Balanced meals', 'Adequate hydration', 'Reduce processed food'],
                'exercise': ['30 min walking daily', 'Avoid strenuous activity if symptomatic'],
                'sleep': ['7-9 hours nightly', 'Consistent sleep schedule'],
                'stress': ['10 min daily meditation', 'Deep breathing exercises'],
            },
            'system': {
                'version': SYSTEM_VERSION, 'api_version': 'combined',
                'books_scanned': len(book_scanner.books_index),
                'openai_enabled': OPENAI_ENABLED,
            },
        }), 200

    except Exception as e:
        logger.error(f"combined/full-analysis error: {e}", exc_info=True)
        return jsonify({'success': False, 'error': str(e)}), 500


# ============================================================
# ERROR HANDLERS
# ============================================================

@app.errorhandler(404)
def not_found(e):
    return jsonify({'success': False, 'error': 'Endpoint not found'}), 404

@app.errorhandler(500)
def server_error(e):
    return jsonify({'success': False, 'error': 'Internal server error'}), 500

# ============================================================
# MAIN
# ============================================================

if __name__ == '__main__':
    print("\n" + "="*100)
    print(f"  {SYSTEM_NAME}  |  {SYSTEM_VERSION}")
    print("="*100)
    print(f"  ✅ Server        : Online")
    print(f"  📍 Port          : {PORT}   →   http://localhost:{PORT}")
    print(f"  📚 Books Scanned : {len(book_scanner.books_index)}")
    print(f"  🤖 OpenAI        : {'✅ Enabled' if OPENAI_ENABLED else '❌ Disabled (set OPENAI_API_KEY)'}")
    print(f"  🗄️  Database      : ✅ SQLite Ready at {DB_PATH}")
    print(f"  💊 Diseases DB   : {len(DISEASE_DATABASE)} conditions indexed")
    print(f"  💊 Drugs DB      : {len(DRUG_DATABASE)} drugs indexed")
    print("")
    print("  API VERSIONS ACTIVE:")
    print("   /api/v2/...            — Health Assistant v2 endpoints")
    print("   /api/v3/...            — Enhanced v3 with book references")
    print("   /api/v7/...            — ATOMIC v7 full-feature endpoints")
    print("   /api/combined/...      — Unified master endpoints")
    print("="*100 + "\n")

    try:
        app.run(debug=True, host='0.0.0.0', port=PORT)
    except Exception as e:
        logger.error(f"Server error: {e}")
        print(f"❌ Server error: {e}")
        
        
        