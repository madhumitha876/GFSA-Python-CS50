from functools import wraps
from urllib.parse import urljoin, urlparse

from flask import Blueprint, flash, redirect, render_template, request, url_for, abort
from flask_login import login_required, login_user, logout_user, current_user

from app.extensions import db
from app.models import User
from project import normalize_email, validate_password


auth_bp = Blueprint("auth", __name__)


def role_required(*roles):
    def decorator(view):
        @wraps(view)
        @login_required
        def wrapped_view(*args, **kwargs):
            if current_user.role not in roles:
                abort(403)
            return view(*args, **kwargs)
        return wrapped_view
    return decorator


def is_safe_next_url(target):
    if not target:
        return False
    host_url = urlparse(request.host_url)
    redirect_url = urlparse(urljoin(request.host_url, target))
    return redirect_url.scheme in ("http", "https") and host_url.netloc == redirect_url.netloc


@auth_bp.route("/signup", methods=["GET", "POST"])
def signup():
    if current_user.is_authenticated:
        return redirect(url_for("dashboard"))

    if request.method == "POST":
        full_name = request.form.get("full_name", "").strip()
        email = normalize_email(request.form.get("email"))
        password = request.form.get("password", "")
        confirm_password = request.form.get("confirm_password", "")
        role = request.form.get("role", "")

        if len(full_name) < 2:
            flash("Full name must contain at least 2 characters.", "error")
        elif email is None:
            flash("Enter a valid email address.", "error")
        elif not validate_password(password):
            flash("Password must be at least 8 characters.", "error")
        elif password != confirm_password:
            flash("Password and confirm password do not match.", "error")
        elif role not in ("provider", "receiver"):
            flash("Select a valid user role.", "error")
        elif User.query.filter_by(email=email).first():
            flash("An account with this email already exists.", "error")
        else:
            user = User(full_name=full_name, email=email, role=role)
            user.set_password(password)
            db.session.add(user)
            db.session.commit()
            login_user(user)
            flash("Your GFSA account has been created.", "success")
            return redirect(url_for("dashboard"))

    return render_template("signup.html")


@auth_bp.route("/login", methods=["GET", "POST"])
def login():
    if current_user.is_authenticated:
        return redirect(url_for("dashboard"))

    if request.method == "POST":
        email = normalize_email(request.form.get("email"))
        password = request.form.get("password", "")
        remember = request.form.get("remember") == "on"

        if email is None:
            flash("Enter a valid email address.", "error")
        elif not password:
            flash("Enter your password.", "error")
        else:
            user = User.query.filter_by(email=email).first()
            if user is None or not user.check_password(password):
                flash("Invalid email or password.", "error")
            else:
                login_user(user, remember=remember)
                next_url = request.args.get("next")
                if is_safe_next_url(next_url):
                    return redirect(next_url)
                flash("Welcome back to GFSA.", "success")
                return redirect(url_for("dashboard"))

    return render_template("login.html")


@auth_bp.route("/logout", methods=["POST"])
@login_required
def logout():
    logout_user()
    flash("You have been logged out.", "success")
    return redirect(url_for("auth.login"))
