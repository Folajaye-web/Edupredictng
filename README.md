# EduPredict (`edupredictng`) — Smarter Insights. Brighter Futures.

EduPredict is a production-oriented, multi-tenant **School Performance Management & Academic Early-Warning Platform** built with **Django 5.2**, **PostgreSQL / SQLite**, **Tailwind CSS v4**, **WhiteNoise**, and **Gunicorn**, tailored for primary and secondary schools in Nigeria.

It combines strict school-level tenant isolation, configurable grading and attendance weighting, an auditable result submission/approval workflow, and an **Empirical Academic Early-Warning Indicator** (`apps.predictions`) that surfaces at-risk learners early for teacher-led intervention.

The project is still in process and yet to be accessed by end users

---

## Core Architecture & Installed Applications

The platform is organized into six modular Django applications under `apps/` and shared environment settings under `edupredict/settings/`:

| App | Responsibility | Key Models & Services |
| :--- | :--- | :--- |
| **`apps.accounts`** | Custom email-based authentication and user profile management | `CustomUser` (`USERNAME_FIELD = 'email'`), `CustomUserManager`, `LoginForm` |
| **`apps.schools`** | Multi-tenant school boundary, RBAC, and role-dispatched dashboards | `School`, `SchoolMembership`, `Role` (`SUPER_ADMIN`, `SCHOOL_OWNER`, `TEACHER`, `STUDENT`), `SchoolIsolatedModel`, `SchoolIsolatedManager`, `TeacherProfile`, `StudentProfile` |
| **`apps.academics`** | Institutional academic calendar, class hierarchy, and allocations | `AcademicSession`, `Term`, `ClassLevel`, `ClassGroup`, `Subject`, `ClassSubject`, `StudentEnrollment`, `TeacherAssignment` |
| **`apps.grading`** | Versioned grading schemes, assessments, attendance, analytics, and result publishing | `GradingScheme`, `AssessmentComponent`, `GradeBand`, `Assessment`, `StudentScore`, `AttendanceRecord`, `SubjectResultSubmission`, `FinalizedSubjectResult`, `ResultAuditLog` |
| **`apps.predictions`** | Empirical Academic Early-Warning Indicator and intervention tracking | `AcademicFeatureExtractor`, `EmpiricalPredictionEngine`, `StudentPredictionSnapshot`, `InterventionRecord` |
| **`apps.core`** | Public landing page, dynamic CSRF origin handling, and custom error handlers | `home_view`, `DynamicCsrfOriginMiddleware`, custom `403`/`404`/`500` views |

---

## Key Capabilities

### 1. Multi-Tenant Isolation & Role-Based Access Control (`apps.schools`)
- **4 Official Roles:** `SUPER_ADMIN`, `SCHOOL_OWNER`, `TEACHER`, and `STUDENT` managed via `SchoolMembership`.
- **Strict Tenant Scoping:** All operational models inherit from `SchoolIsolatedModel` and query via `SchoolIsolatedManager.for_school(school)`, with server-side validation (`validate_school_access` and role decorators in `apps/schools/permissions.py`) blocking cross-school access and suspended schools (`403 Forbidden`).
- **4 Dedicated Dashboards:** Dispatched via `/dashboard/` (`dashboard_dispatch_view`) to:
  - **Super Admin** (`/schools/admin/dashboard/`) — Platform governance and school activation/suspension without routine exposure to student academic records.
  - **School Owner** (`/schools/owner/dashboard/`) — Staff/student management, academic structure, grading schemes, result approvals, and school-wide early-warning intelligence.
  - **Teacher** (`/schools/teacher/dashboard/`) — Scoped to assigned `ClassSubject` / `ClassGroup` cohorts for assessment entry, attendance, result submission, and early-warning interventions.
  - **Student** (`/schools/student/dashboard/`) — Read-only access strictly to published `FinalizedSubjectResult` report cards.

### 2. Versioned Grading, Attendance & Result Approval Workflow (`apps.grading`)
- **Configurable Grading Schemes:** Supports Continuous Assessment (CA), Examinations, and optional Attendance weighting with `HALF_UP` decimal precision (`Decimal` arithmetic in `apps/grading/services.py`).
- **Attendance Redistribution:** Toggling attendance grading cleanly disables/restores attendance weights while preserving `stored_original_weight` and validating total weights sum to `100.00%`.
- **Auditable Result Workflow:** `DRAFT` → `SUBMITTED` → `APPROVED` / `REJECTED` → `PUBLISHED`, with every state transition recorded in `ResultAuditLog`.
- **Analytics Engine (`apps/grading/analytics.py`):** School-wide, class-level, subject-level, and individual student performance analytics.

### 3. Empirical Academic Early-Warning Indicator (`apps.predictions`)
- **Official Engine Designation:** *Empirical Academic Early-Warning Indicator* (`v1.0.0-empirical`, feature contract `v1` in `apps/predictions/constants.py`).
- **Leakage-Free Feature Extraction (`AcademicFeatureExtractor`):** Extracts anonymized, tenant-scoped academic features (current CA averages, prior term overall average, score velocity delta, Mathematics & English gateway performance, attendance percentage) without accessing current-term final exams or PII.
- **Composite Score Projection (`EmpiricalPredictionEngine`):**
  - Returning students with prior term & current CA data: `0.55 * ca_avg + 0.45 * prior_overall_avg + 0.10 * score_velocity`, bounded to `[0.00, 100.00]`.
  - First-term or partial-data students receive provisional handling (`RiskLevel.PROVISIONAL`) with clear `DATA_QUALITY_NOTICE` disclosures.
- **Nigerian Benchmark Risk Rules:**
  - **Composite Score:** `< 50.00%` → `HIGH` risk; `50.00%–64.99%` → `MODERATE`; `>= 65.00%` → `LOW`.
  - **WAEC Gateway Subjects (Mathematics & English):** `< 40.00%` → `CRITICAL`; `< 50.00%` → `AT_RISK`; `>= 50.00%` → `ON_TRACK`.
  - **Attendance Thresholds:** `< 60.00%` → `CHRONIC`; `< 75.00%` → `CONCERN`.
  - **Momentum Drop:** Term-over-term velocity drop `> 7.50` percentage points triggers an alert.
- **Immutable Snapshots & Interventions:** Generates versioned `StudentPredictionSnapshot` records (marking prior snapshots superseded), supports teacher-logged `InterventionRecord` workflows (`PLANNED`, `IN_PROGRESS`, `COMPLETED`, `REQUIRES_REVIEW`, `REVIEWED`), and provides role-scoped CSV export (`/predictions/export/csv/`).

---

## Project Directory Structure

```text
.
├── apps/
│   ├── accounts/          # CustomUser model, login/logout/profile, sanitized migrations
│   ├── schools/           # School, SchoolMembership, RBAC permissions, role dashboards
│   ├── academics/         # Sessions, terms, class levels/groups, subjects, enrollments
│   ├── grading/           # GradingScheme, assessments, attendance, submissions, analytics
│   ├── predictions/       # EmpiricalPredictionEngine, feature extractor, interventions
│   └── core/              # Landing page, CSRF middleware, error views
├── edupredict/
│   ├── settings/
│   │   ├── base.py        # Shared config, DATABASE_URL parser, WhiteNoise static settings
│   │   ├── development.py # Local SQLite isolation & DEBUG=True
│   │   ├── staging.py     # Pre-production reverse-proxy & security verification settings
│   │   ├── production.py  # Hardened Render config (ALLOWED_HOSTS, SECRET_KEY, HSTS, logging)
│   │   └── test_postgres.py # Local PostgreSQL staging test profile
│   ├── urls.py            # Main URL router
│   └── wsgi.py            # WSGI entry point for Gunicorn
├── scripts/
│   ├── start_dev.sh       # Compiles Tailwind CSS, collects staticfiles, migrates SQLite, runs dev server
│   ├── start_prod.sh      # Cloud Run / container Gunicorn startup with .pydeps support
│   └── ensure_python.sh   # Ensures Python runtime dependencies are available
├── static/                # Source CSS (input.css/output.css) and compressed images
├── templates/             # Django HTML templates (home, accounts, dashboards, grading, predictions)
├── fixtures/              # Sample fixture data
├── manage.py              # Django management CLI
├── requirements.txt       # Python dependencies (Django, psycopg2-binary, whitenoise, python-dotenv, gunicorn)
├── package.json           # Tailwind v4 build scripts & Vite wrapper
└── Procfile               # Render web process definition (Gunicorn)
```

---

## Technology Stack

- **Backend:** Python 3.11, Django 5.2, Gunicorn (`>=21.2.0`), WhiteNoise (`>=6.12.0`)
- **Database:** SQLite (local development & in-memory `:memory:` test runner) / PostgreSQL 15+ (`psycopg2-binary`) in staging & production
- **Frontend & Styling:** Django Templates, Tailwind CSS v4 (`@tailwindcss/cli`), Vanilla JS
- **Environment & Security:** `python-dotenv`, `SECURE_PROXY_SSL_HEADER`, HSTS (`production.py`), strict `SECRET_KEY` and `ALLOWED_HOSTS` validation, `DynamicCsrfOriginMiddleware`

---

## Local Setup & Development

### 1. Prerequisites
- Python 3.10+ (3.11 recommended)
- Node.js 20+ / npm (for Tailwind CSS compilation)

### 2. Install Dependencies
```bash
pip install -r requirements.txt
npm install
```

### 3. Configure Environment
Copy `.env.example` to `.env` and adjust values as needed for local use:
```bash
cp .env.example .env
```

Key environment variables (defined in `.env.example`):
- `DJANGO_SETTINGS_MODULE` — `edupredict.settings.development` (local) | `edupredict.settings.staging` | `edupredict.settings.production`
- `SECRET_KEY` — Required non-insecure unique key in production
- `DEBUG` — `True` for local development, enforced `False` in `production.py`
- `ALLOWED_HOSTS` — Comma-separated host allowlist (wildcard `*` rejected in `production.py`)
- `DATABASE_URL` — `sqlite:///db.sqlite3` locally, or `postgresql://user:pass@host:port/dbname` in staging/production

### 4. Compile CSS, Apply Migrations & Create a Super Admin
```bash
./node_modules/.bin/tailwindcss -i static/css/input.css -o static/css/output.css --minify
python3 manage.py migrate
python3 manage.py createsuperuser
```
*(Superuser credentials are intentionally decoupled from migrations for security; provision administrative accounts using `createsuperuser`.)*

### 5. Run the Development Server
```bash
npm run dev
# Or directly:
python3 manage.py runserver 0.0.0.0:3000
```
Visit `http://localhost:3000/`.

---

## Testing & Verification

EduPredict includes a **169-test** automated regression suite covering models, multi-tenant isolation, RBAC permissions, grading calculations, attendance weighting, result approval workflows, analytics integrity, prediction snapshots, and migration safety.

```bash
# Run the full 169-test suite (uses in-memory SQLite during tests)
python3 manage.py test

# Run Django system checks
python3 manage.py check

# Verify migration consistency (no unmigrated model changes)
python3 manage.py makemigrations --check --dry-run
```

---

## Production Deployment Notes

- **Render (`Procfile`):**
  ```bash
  web: gunicorn edupredict.wsgi:application --bind 0.0.0.0:$PORT --workers 2 --threads 4 --timeout 120 --access-logfile - --error-logfile -
  ```
- **Required Production Settings (`DJANGO_SETTINGS_MODULE=edupredict.settings.production`):**
  - Provide a unique cryptographic `SECRET_KEY` (keys containing `insecure` or default placeholders raise `ImproperlyConfigured`).
  - Configure `DATABASE_URL` pointing to managed PostgreSQL.
  - Set `ALLOWED_HOSTS` (default includes `edupredictng.onrender.com`; wildcard `*` is stripped).
  - Run `python3 manage.py collectstatic --noinput` and `python3 manage.py migrate --noinput` during release build.

### 1. Clone the repository & create a virtual environment
```bash
git clone https://github.com/<your-username>/Edupredict.git
cd Edupredict
python -m venv .venv
source .venv/bin/activate   # On Windows: .venv\Scripts\activate
