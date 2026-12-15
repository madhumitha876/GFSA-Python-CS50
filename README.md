# GFSA – Global Food Sharing & Analytics

**Author:** L. Madhumitha

GFSA (Global Food Sharing & Analytics) is a Python-based food redistribution platform developed using Flask. It connects food providers with people and organizations in need, helping reduce food waste and improve food accessibility through technology.

## Video Demo

[Watch GFSA – CS50P Final Project Demo](https://youtube.com/shorts/fE8daeCYNFU?si=Nf67lsxvhXhuXfVy)

## Project Overview

GFSA is a role-based food-sharing application for providers and receivers. This implementation uses Flask, SQLite and server-rendered Jinja templates. It provides authentication, donation uploads, AI-assisted quality estimates, recipient discovery, requests, delivery status tracking, analytics, feedback and notifications.

The application does not migrate or claim to provide live Firebase Authentication, Firestore, Firebase Storage or Firebase Hosting. The original source had no live Firebase implementation. Gemini support is optional and requires an environment variable. Recipient locations are seeded examples from the original prototype, not live geocoded locations.

## Completed Features

### Phase 1: Flask and Database

- Flask application factory
- SQLAlchemy and SQLite database setup
- GFSA database models
- Secure password hashing support
- GFSA-branded splash page
- pytest test structure

### Phase 2: Authentication

- Provider and receiver registration
- Full name, email, password and confirmation validation
- Login, logout and remember-me support
- Secure password hashing
- Duplicate-email prevention
- CSRF protection
- Flask-Login session management
- Role-based route authorization
- GFSA login, signup and dashboard templates

### Phase 3: Donations and Gemini

- Provider-only donation upload workflow
- Food type, quantity, pickup time, expiry, location and notes
- JPG, PNG and WebP image validation
- 2 MB upload-size limit
- Secure stored filenames
- SQLite donation, image and quality-assessment records
- Gemini Python SDK integration through `GEMINI_API_KEY`
- Quality-check and donation-confirmation pages
- Conservative AI-estimate handling

Gemini assessments are explicitly labeled estimates and are not food-safety guarantees. A missing key or Gemini failure produces a non-approved human-review result. Listing confirmation requires an AI approval result with at least 80 percent confidence.

### Phase 4: Recipients and Tracking

- Recipient discovery
- Search by name or address
- Filter by availability and capacity
- Separate provider and receiver views
- Receiver donation requests
- SQLite request records
- Donation stages: Available, Requested, Accepted, Picked Up, Delivered and Cancelled
- Provider-only status transitions
- Tracking details and status-history records
- Provider and receiver ownership checks

The six recipient organizations shown in the app are example data carried over from the prototype. They are not live, verified locations or a real map integration.

### Phase 5: Analytics, Feedback and Notifications

- SQLite-calculated impact analytics
- Chart.js status breakdown
- Role-specific dashboard statistics
- Feedback ratings and comments
- Feedback associated with a donation and submitting user
- SQLite notification records
- Donation request and status notifications
- Mark-read and mark-all-read actions
- Analytics and notification navigation
- Private-record and ownership checks

## Architecture

The project uses a Flask application factory and modular route blueprints:

- `app/__init__.py` — application factory and route initialization
- `app/extensions.py` — SQLAlchemy and Flask-Login extensions
- `app/auth.py` — registration, login and logout
- `app/donations.py` — uploads, recipient discovery, requests and tracking
- `app/final_features.py` — analytics, feedback and notifications
- `app/models.py` — SQLite SQLAlchemy models
- `app/ai_quality.py` — optional Gemini quality-estimate service
- `app/templates/` — Jinja HTML templates
- `app/static/css/style.css` — GFSA dark green and emerald styling
- `project.py` — CS50P entry point and meaningful helper functions
- `test_project.py` — pytest test suite

## Technologies

- Python
- Flask
- Flask-Login
- Flask-SQLAlchemy
- SQLite
- SQLAlchemy
- Jinja2
- Werkzeug password hashing
- Google Gemini Python SDK
- Pillow
- pytest
- Chart.js
- HTML and CSS

## Database Models

The SQLite database includes:

- Users and roles
- Food donations
- Donation images
- Gemini quality assessments
- Recipients
- Donation requests
- Donation status history
- Deliveries
- Delivery status history
- Feedback
- Notifications

## Installation

Python 3.10 or newer is recommended.

```powershell
cd C:\Users\Madhumitha\Desktop\GFSA-Python-CS50
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
```

## Gemini Configuration

Copy `.env.example` to `.env` and set a real key only in the local environment:

```text
SECRET_KEY=replace-with-a-long-random-secret
GEMINI_API_KEY=your-key-here
```

The key must never be committed to source control. Without `GEMINI_API_KEY`, Gemini-assisted assessment is unavailable and the workflow records a human-review result.

## Execution

Run the application from the project root:

```powershell
.\.venv\Scripts\python.exe project.py
```

Open `http://127.0.0.1:5000`.

SQLite is stored in `instance/gfsa.db`. Flask creates the database and tables on startup. Uploaded images are stored under `instance/uploads`.

Debug mode is disabled by default. For local debugging only:

```powershell
$env:FLASK_DEBUG="1"
.\.venv\Scripts\python.exe project.py
```

## Main Routes

- `/signup`, `/login`, `/logout`
- `/dashboard`
- `/provider/upload`, `/provider/donations`
- `/recipients`
- `/donations/available`
- `/donations/<id>/request`
- `/donations/<id>/tracking`
- `/analytics`
- `/notifications`
- `/donations/<id>/feedback`

## CS50P Requirements

The root `project.py` file contains `main()` and multiple meaningful additional functions, including:

- `normalize_email`
- `validate_password`
- `validate_uploaded_image`
- `parse_quantity_number`
- `calculate_impact_analytics`
- `seed_demo_recipients`

The root `test_project.py` uses pytest to test the project behavior. It includes tests for at least three helper functions from `project.py`, along with authentication, uploads, Gemini mocking, recipient search, donation requests, tracking, analytics, feedback and notifications.

## Testing

Run the complete test suite from the project root:

```powershell
python -m pytest -q
```

The Gemini service is mocked in tests, so tests do not require a real API key.

## Limitations

- No live map or geocoding service is implemented.
- Recipient organizations are seeded prototype examples.
- Gemini quality checking is an estimate and requires human review.
- Firebase Authentication, Firestore, Storage and Firebase Hosting are not implemented.
- The application uses the local SQLite database instead of an external database service.
- Live cross-user delivery location updates are not implemented; status changes are stored in SQLite.
