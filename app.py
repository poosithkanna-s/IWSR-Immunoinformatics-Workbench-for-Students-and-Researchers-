import os
import json
import math
from datetime import datetime, timezone
from flask import (Flask, Response, abort, jsonify, render_template, request,
                   redirect, url_for)
from flask_login import (LoginManager, login_user, logout_user,
                         login_required, current_user)
from flask_wtf.csrf import CSRFProtect
from flask_limiter import Limiter
from flask_limiter.util import get_remote_address
from models import db, Analysis, User, ExplainCall
from analysis import analyze, storable, MIN_SEQUENCE_LENGTH
from reports import build_pdf, regions_csv, profile_csv
import comparison
import llm

# Read settings from a local .env file if present (never committed).
try:
    from dotenv import load_dotenv
    load_dotenv()
except ImportError:
    pass

app = Flask(__name__)
if os.environ.get("APP_ENV") == "production":
    from werkzeug.middleware.proxy_fix import ProxyFix
    app.wsgi_app = ProxyFix(app.wsgi_app, x_for=1)
app.config["SQLALCHEMY_DATABASE_URI"] = os.environ.get("DATABASE_URL", "sqlite:///immunology.db")
db.init_app(app)

# ---- Security configuration ----
SECRET = os.environ.get("SECRET_KEY")
if not SECRET and os.environ.get("APP_ENV") == "production":
    raise RuntimeError("SECRET_KEY must be set in production")
app.config["SECRET_KEY"] = SECRET or "dev-only-change-me"
app.config["SESSION_COOKIE_SECURE"] = os.environ.get("APP_ENV") == "production"
app.config["SESSION_COOKIE_HTTPONLY"] = True
app.config["SESSION_COOKIE_SAMESITE"] = "Lax"
app.config["MAX_CONTENT_LENGTH"] = 1 * 1024 * 1024

csrf = CSRFProtect(app)
limiter = Limiter(
    get_remote_address,
    app=app,
    default_limits=["200 per hour"],
    storage_uri="memory://",
)


def parse_lab(value):
    """Convert a lab value to a float; reject nan, inf, negatives, huge values."""
    x = float(value or 0)
    if not math.isfinite(x) or x < 0 or x > 100000:
        raise ValueError
    return x


@app.after_request
def security_headers(resp):
    resp.headers["X-Content-Type-Options"] = "nosniff"
    resp.headers["X-Frame-Options"] = "DENY"
    resp.headers["Referrer-Policy"] = "same-origin"
    if request.endpoint != "static":
        resp.headers["Cache-Control"] = "no-store"
    return resp


# ---- Login setup ----
login_manager = LoginManager(app)
login_manager.login_view = "login"


@login_manager.user_loader
def load_user(user_id):
    return db.session.get(User, int(user_id))


# Pages reachable without logging in. Everything else requires login.
PUBLIC_ENDPOINTS = {"login", "register", "privacy", "static"}


@app.before_request
def require_login():
    if request.endpoint is None or request.endpoint in PUBLIC_ENDPOINTS:
        return None
    if not current_user.is_authenticated:
        return redirect(url_for("login"))
    return None


with app.app_context():
    db.create_all()

# Each condition and the symptoms that point towards it
CONDITIONS = {
    'SLE': ['photosensitivity', 'malar rash', 'hair loss', 'joint pain'],
    'Rheumatoid arthritis': ['joint pain', 'joint swelling', 'fever'],
    "Sjögren's syndrome": ['dry eyes', 'dry mouth', 'joint pain'],
    'Celiac disease': ['diarrhea', 'bloating', 'fatigue'],
    'Primary immunodeficiency': ['recurrent infections', 'fatigue'],
    'Allergic disorder': ['wheezing', 'hives', 'skin rash'],
}

# The 20 standard amino-acid one-letter codes
VALID_AA = set('ACDEFGHIKLMNPQRSTVWY')
HYDROPHOBIC = set('AILMFWVY')
HYDROPHILIC = set('DERKHNQST')


def clean_sequence(raw):
    """Drop FASTA header lines (starting with '>'), remove all whitespace, uppercase."""
    lines = [line for line in raw.splitlines() if not line.strip().startswith('>')]
    return ''.join(''.join(lines).split()).upper()


@app.route('/')
def home():
    return render_template('index.html')


@app.route('/diagnosis', methods=['GET', 'POST'])
def diagnosis():
    results = None
    error = None

    if request.method == 'POST':
        symptoms = request.form.getlist('symptoms')

        # Lab values: an empty box counts as 0
        try:
            ana = parse_lab(request.form.get('ana'))
            dsdna = parse_lab(request.form.get('dsdna'))
            rf = parse_lab(request.form.get('rf'))
            crp = parse_lab(request.form.get('crp'))
        except ValueError:
            error = 'Please enter valid numerical laboratory values.'

        if not error:
            rows = []

            for name, clues in CONDITIONS.items():
                score = 0
                factors = []

                # 15 points for every symptom that matches this condition
                for symptom in symptoms:
                    if symptom in clues:
                        score += 15
                        factors.append(symptom.title())

                # Extra points from lab values
                if name == 'SLE':
                    if ana >= 80:
                        score += 25
                        factors.append('Raised ANA titre')
                    if dsdna >= 10:
                        score += 30
                        factors.append('Raised anti-dsDNA')

                elif name == 'Rheumatoid arthritis':
                    if rf >= 20:
                        score += 25
                        factors.append('Raised RF')
                    if crp >= 10:
                        score += 15
                        factors.append('Raised CRP')

                elif name == 'Allergic disorder':
                    ige = request.form.get('ige')
                    if ige:
                        try:
                            if parse_lab(ige) >= 150:
                                score += 20
                                factors.append('Raised IgE')
                        except ValueError:
                            pass

                score = min(score, 100)
                rows.append({
                    'name': name,
                    'score': score,
                    'factors': factors or ['No strong matching feature'],
                })

            # Highest score first
            results = sorted(rows, key=lambda row: row['score'], reverse=True)

    return render_template('diagnosis.html', results=results, error=error)


@app.route('/antigen', methods=['GET', 'POST'])
def antigen():
    result = None
    error = None
    analysis_id = None
    explain_remaining = None

    if request.method == 'POST':
        seq = clean_sequence(request.form.get('sequence', ''))

        if not seq:
            error = 'Enter a protein sequence.'
        elif len(seq) > 5000:
            error = 'For this small demonstration, sequences are limited to 5000 residues.'
        elif set(seq) - VALID_AA:
            error = 'Invalid amino-acid sequence. Use standard one-letter amino-acid codes.'
        elif len(seq) < MIN_SEQUENCE_LENGTH:
            error = f'Enter at least {MIN_SEQUENCE_LENGTH} residues for a meaningful analysis.'
        else:
            result = analyze(seq)
            if current_user.is_authenticated:
                entry = Analysis(
                    kind="antigen",
                    input_text=seq,
                    result_json=json.dumps(storable(result)),
                    user_id=current_user.id,
                )
                db.session.add(entry)
                db.session.commit()
                analysis_id = entry.id
                if llm.is_configured():
                    explain_remaining = _explain_remaining(current_user.id)

    return render_template('antigen.html', result=result, error=error,
                           analysis_id=analysis_id, explain_remaining=explain_remaining)


@app.route('/interaction', methods=['GET', 'POST'])
@limiter.limit("30 per hour", methods=["POST"])
def interaction():
    """Sequence comparison (alignment). The URL is kept so existing links still work."""
    result = None
    error = None
    mode = 'global'

    if request.method == 'POST':
        seq_a = clean_sequence(request.form.get('seq_a', ''))
        seq_b = clean_sequence(request.form.get('seq_b', ''))
        mode = request.form.get('mode', 'global')
        if mode not in comparison.MODES:
            mode = 'global'

        if not seq_a or not seq_b or set(seq_a + seq_b) - VALID_AA:
            error = 'Enter two valid protein sequences using standard amino-acid codes.'
        elif min(len(seq_a), len(seq_b)) < comparison.MIN_LENGTH:
            error = f'Each sequence needs at least {comparison.MIN_LENGTH} residues.'
        elif max(len(seq_a), len(seq_b)) > comparison.MAX_LENGTH:
            error = f'Each sequence is limited to {comparison.MAX_LENGTH} residues for comparison.'
        else:
            result = comparison.compare(seq_a, seq_b, mode)

    return render_template('interaction.html', result=result, error=error, mode=mode)


@app.route('/history')
@login_required
def history():
    rows = db.session.execute(
        db.select(Analysis)
        .filter_by(user_id=current_user.id)
        .order_by(Analysis.created_at.desc())
        .limit(50)
    ).scalars().all()
    return render_template('history.html', rows=rows)


@app.route('/register', methods=['GET', 'POST'])
@limiter.limit("10 per hour", methods=["POST"])
def register():
    if current_user.is_authenticated:
        return redirect(url_for('home'))
    error = None
    if request.method == 'POST':
        email = request.form.get('email', '').strip().lower()
        password = request.form.get('password', '')
        if not request.form.get('agree'):
            error = 'Confirm that you are 18 or older and accept the Privacy Notice.'
        elif '@' not in email:
            error = 'Enter a valid email address.'
        elif len(password) < 8:
            error = 'Password must be at least 8 characters.'
        elif db.session.execute(db.select(User).filter_by(email=email)).scalar():
            error = 'An account with this email already exists.'
        else:
            user = User(email=email)
            user.set_password(password)
            db.session.add(user)
            db.session.commit()
            login_user(user)
            return redirect(url_for('home'))
    return render_template('register.html', error=error)


@app.route('/login', methods=['GET', 'POST'])
@limiter.limit("5 per minute", methods=["POST"])
def login():
    if current_user.is_authenticated:
        return redirect(url_for('home'))
    error = None
    if request.method == 'POST':
        email = request.form.get('email', '').strip().lower()
        password = request.form.get('password', '')
        user = db.session.execute(db.select(User).filter_by(email=email)).scalar()
        if user and user.check_password(password):
            login_user(user)
            return redirect(url_for('home'))
        error = 'Incorrect email or password.'
    return render_template('login.html', error=error)


@app.route('/logout')
def logout():
    logout_user()
    return redirect(url_for('home'))


@app.route('/account/delete', methods=['GET', 'POST'])
@login_required
def delete_account():
    error = None
    if request.method == 'POST':
        if not current_user.check_password(request.form.get('password', '')):
            error = 'Incorrect password.'
        else:
            user_id = current_user.id
            logout_user()
            db.session.execute(db.delete(ExplainCall).filter_by(user_id=user_id))
            db.session.execute(db.delete(Analysis).filter_by(user_id=user_id))
            db.session.execute(db.delete(User).filter_by(id=user_id))
            db.session.commit()
            return redirect(url_for('home'))
    return render_template('delete_account.html', error=error)


@app.route('/privacy')
def privacy():
    return render_template('privacy.html', llm_enabled=llm.is_configured(),
                           llm_provider=llm.provider_name())


def _owned_antigen_analysis(analysis_id):
    """Return (row, result) for the user's own antigen analysis, or 404.

    Other users' ids return 404, not 403, so their existence is not revealed.
    """
    row = db.session.get(Analysis, analysis_id)
    if row is None or row.user_id != current_user.id or row.kind != "antigen":
        abort(404)
    try:
        return row, analyze(row.input_text)
    except ValueError:
        abort(404)


def _download(body, content_type, filename):
    return Response(body, content_type=content_type, headers={
        "Content-Disposition": f'attachment; filename="{filename}"',
    })


@app.route('/export/<int:analysis_id>.pdf')
@login_required
@limiter.limit("30 per hour")
def export_pdf(analysis_id):
    row, result = _owned_antigen_analysis(analysis_id)
    return _download(build_pdf(row, result), "application/pdf", f"iwsr-analysis-{row.id}.pdf")


@app.route('/export/<int:analysis_id>.csv')
@login_required
@limiter.limit("60 per hour")
def export_regions_csv(analysis_id):
    row, result = _owned_antigen_analysis(analysis_id)
    return _download(regions_csv(row, result), "text/csv; charset=utf-8",
                     f"iwsr-analysis-{row.id}-regions.csv")


@app.route('/export/<int:analysis_id>/profile.csv')
@login_required
@limiter.limit("60 per hour")
def export_profile_csv(analysis_id):
    row, result = _owned_antigen_analysis(analysis_id)
    return _download(profile_csv(row, result), "text/csv; charset=utf-8",
                     f"iwsr-analysis-{row.id}-per-residue.csv")



# ---------------------------------------------------------------- assistant
def _utc_day_start():
    now = datetime.now(timezone.utc)
    return now.replace(hour=0, minute=0, second=0, microsecond=0, tzinfo=None)


def _explain_used_today(user_id=None):
    query = db.select(db.func.count(ExplainCall.id)).where(ExplainCall.created_at >= _utc_day_start())
    if user_id is not None:
        query = query.where(ExplainCall.user_id == user_id)
    return db.session.execute(query).scalar() or 0


def _explain_remaining(user_id):
    return max(0, llm.daily_limit() - _explain_used_today(user_id))


@app.route('/explain', methods=['POST'])
@login_required
@limiter.limit("10 per minute")
def explain_results():
    if not llm.is_configured():
        return jsonify(error="The explanation assistant is not available on this site."), 503

    payload = request.get_json(silent=True)
    if not isinstance(payload, dict):
        return jsonify(error="Invalid request."), 400
    try:
        analysis_id = int(payload.get("analysis_id"))
    except (TypeError, ValueError):
        return jsonify(error="Missing analysis."), 400

    row, result = _owned_antigen_analysis(analysis_id)      # 404 unless it is the user's own
    try:
        question = llm.sanitize_question(payload.get("question"))
    except ValueError as exc:
        return jsonify(error=str(exc)), 400

    remaining = _explain_remaining(current_user.id)
    if llm.is_refused(question):                             # answered in code, costs nothing
        return jsonify(answer=llm.REFUSAL, refused=True, remaining=remaining)
    if remaining <= 0:
        return jsonify(error="You have used today's questions. Please try again tomorrow.",
                       remaining=0), 429
    if _explain_used_today() >= llm.global_daily_limit():
        return jsonify(error="The assistant has reached its daily limit for all users. "
                             "Please try again tomorrow."), 429

    try:
        answer = llm.explain(question, result)
    except llm.LlmError as exc:
        app.logger.warning("Assistant call failed: %s", exc)
        return jsonify(error="The assistant could not answer right now. "
                             "This did not use up a question.", remaining=remaining), 502

    db.session.add(ExplainCall(user_id=current_user.id))
    db.session.commit()
    return jsonify(answer=answer, refused=False, remaining=max(0, remaining - 1))


if __name__ == '__main__':
    app.run(debug=os.environ.get("APP_ENV") != "production")
