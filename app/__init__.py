import os
import secrets

from flask import Flask, render_template, request, session, abort
from flask_login import login_required, current_user

from app.extensions import db, login_manager
from app.ai_quality import assess_food_quality


def create_app(test_config=None):
    app = Flask(__name__, instance_relative_config=True)
    app.config.from_mapping(
        SECRET_KEY=os.environ.get("SECRET_KEY", secrets.token_hex(32)),
        SQLALCHEMY_DATABASE_URI=build_sqlite_uri(app.instance_path),
        SQLALCHEMY_TRACK_MODIFICATIONS=False,
        SESSION_COOKIE_HTTPONLY=True,
        SESSION_COOKIE_SAMESITE="Lax",
        UPLOAD_FOLDER=os.path.join(app.instance_path, "uploads"),
        MAX_CONTENT_LENGTH=2 * 1024 * 1024,
        QUALITY_CHECK_SERVICE=assess_food_quality,
    )

    if test_config is not None:
        app.config.update(test_config)
    else:
        app.config.from_pyfile("config.py", silent=True)

    os.makedirs(app.instance_path, exist_ok=True)
    os.makedirs(app.config["UPLOAD_FOLDER"], exist_ok=True)

    db.init_app(app)
    login_manager.init_app(app)

    from app import models  # noqa: F401

    @login_manager.user_loader
    def load_user(user_id):
        return db.session.get(models.User, int(user_id))

    with app.app_context():
        db.create_all()
        feedback_columns = db.session.execute(
            db.text("PRAGMA table_info(feedback)")
        ).fetchall()
        if feedback_columns and not any(row[1] == "user_id" for row in feedback_columns):
            db.session.execute(db.text(
                "ALTER TABLE feedback ADD COLUMN user_id INTEGER"
            ))
            db.session.commit()

    from app.auth import auth_bp
    app.register_blueprint(auth_bp)
    from app.donations import donations_bp
    app.register_blueprint(donations_bp)
    from app.final_features import final_features_bp
    app.register_blueprint(final_features_bp)

    @app.before_request
    def protect_post_requests():
        if request.method == "POST":
            supplied_token = request.form.get("csrf_token")
            session_token = session.get("csrf_token")
            if not supplied_token or not session_token or not secrets.compare_digest(supplied_token, session_token):
                abort(400, "Invalid or missing CSRF token.")

    @app.context_processor
    def inject_csrf_token():
        if "csrf_token" not in session:
            session["csrf_token"] = secrets.token_hex(32)
        return {"csrf_token": session["csrf_token"]}

    @app.route("/")
    def index():
        return render_template("index.html")

    @app.route("/dashboard")
    @login_required
    def dashboard():
        donations = models.Donation.query
        if current_user.role == "provider":
            donations = donations.filter_by(provider_id=current_user.id)
        else:
            donation_ids = [item.donation_id for item in current_user.donation_requests]
            donations = donations.filter(models.Donation.id.in_(donation_ids)) if donation_ids else donations.filter(db.false())
        user_donations = donations.all()
        from project import calculate_impact_analytics
        stats = calculate_impact_analytics(user_donations)
        unread = models.Notification.query.filter_by(
            user_id=current_user.id,
            is_read=False,
        ).count()
        return render_template(
            "dashboard.html",
            stats=stats,
            unread_notifications=unread,
        )

    return app


def build_sqlite_uri(instance_path):
    database_path = os.path.join(instance_path, "gfsa.db")
    return f"sqlite:///{database_path.replace(os.sep, '/')}"
