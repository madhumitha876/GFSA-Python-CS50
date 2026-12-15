from flask import Blueprint, abort, flash, redirect, render_template, request, url_for
from flask_login import current_user, login_required

from app.extensions import db
from app.models import Donation, Feedback, Notification, User
from project import calculate_impact_analytics


final_features_bp = Blueprint("final_features", __name__)


def add_notification(user_id, title, message):
    db.session.add(Notification(
        user_id=user_id,
        title=title,
        message=message,
    ))


@final_features_bp.route("/analytics")
@login_required
def analytics():
    if current_user.role == "provider":
        donations = Donation.query.filter_by(provider_id=current_user.id).all()
        receiver_ids = {
            request.receiver_id
            for donation in donations
            for request in donation.requests
        }
    else:
        donation_ids = [
            request.donation_id
            for request in current_user.donation_requests
        ]
        donations = Donation.query.filter(Donation.id.in_(donation_ids)).all() if donation_ids else []
        receiver_ids = {current_user.id}

    analytics_data = calculate_impact_analytics(donations)
    analytics_data["active_receivers"] = len(receiver_ids)
    return render_template("analytics.html", analytics=analytics_data)


@final_features_bp.route("/notifications")
@login_required
def notifications():
    notifications_list = Notification.query.filter_by(user_id=current_user.id).order_by(
        Notification.created_at.desc()
    ).all()
    return render_template("notifications.html", notifications=notifications_list)


@final_features_bp.route("/notifications/<int:notification_id>/read", methods=["POST"])
@login_required
def mark_notification_read(notification_id):
    notification = db.get_or_404(Notification, notification_id)
    if notification.user_id != current_user.id:
        abort(403)
    notification.is_read = True
    db.session.commit()
    return redirect(url_for("final_features.notifications"))


@final_features_bp.route("/notifications/read-all", methods=["POST"])
@login_required
def mark_all_notifications_read():
    Notification.query.filter_by(user_id=current_user.id, is_read=False).update(
        {"is_read": True}
    )
    db.session.commit()
    flash("All notifications marked as read.", "success")
    return redirect(url_for("final_features.notifications"))


@final_features_bp.route("/donations/<int:donation_id>/feedback", methods=["GET", "POST"])
@login_required
def feedback(donation_id):
    donation = db.get_or_404(Donation, donation_id)
    request_record = next(
        (item for item in donation.requests if item.receiver_id == current_user.id),
        None,
    )
    if donation.provider_id != current_user.id and request_record is None:
        abort(403)

    existing = Feedback.query.filter_by(
        donation_id=donation.id,
        user_id=current_user.id,
    ).first()

    if request.method == "POST":
        try:
            rating = int(request.form.get("rating", ""))
        except (TypeError, ValueError):
            rating = 0
        comments = request.form.get("comments", "").strip()

        if rating < 1 or rating > 5:
            flash("Choose a rating from 1 to 5.", "error")
            return render_template(
                "feedback.html",
                donation=donation,
                existing=existing,
            ), 400
        if len(comments) > 1000:
            flash("Comments must be 1000 characters or fewer.", "error")
            return render_template(
                "feedback.html",
                donation=donation,
                existing=existing,
            ), 400
        if existing:
            flash("You have already submitted feedback for this donation.", "warning")
            return redirect(url_for("final_features.feedback", donation_id=donation.id))

        db.session.add(Feedback(
            donation_id=donation.id,
            user_id=current_user.id,
            rating=rating,
            comments=comments,
        ))
        db.session.commit()
        flash("Thank you for your feedback.", "success")
        return redirect(url_for("final_features.feedback", donation_id=donation.id))

    feedback_list = Feedback.query.filter_by(donation_id=donation.id).order_by(
        Feedback.created_at.desc()
    ).all()
    return render_template(
        "feedback.html",
        donation=donation,
        existing=existing,
        feedback_list=feedback_list,
    )
