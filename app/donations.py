import os
import secrets

from flask import Blueprint, abort, current_app, flash, redirect, render_template, request, send_from_directory, url_for
from flask_login import current_user, login_required
from werkzeug.utils import secure_filename

from app.extensions import db
from app.models import (
    Donation,
    DonationImage,
    DonationRequest,
    DonationStatusHistory,
    Notification,
    QualityAssessment,
    Recipient,
)
from project import seed_demo_recipients, validate_uploaded_image


donations_bp = Blueprint("donations", __name__)


def add_notification(user_id, title, message):
    db.session.add(Notification(
        user_id=user_id,
        title=title,
        message=message,
    ))


@donations_bp.route("/uploads/<path:filename>")
@login_required
def uploaded_image(filename):
    image = DonationImage.query.filter(DonationImage.image_path.endswith(filename)).first()
    if image is None:
        abort(403)
    donation = image.donation
    authorized = donation.provider_id == current_user.id
    authorized = authorized or any(
        request.receiver_id == current_user.id for request in donation.requests
    )
    if not authorized and donation.status != "Available":
        abort(403)
    return send_from_directory(current_app.config["UPLOAD_FOLDER"], filename)


def provider_required(view):
    @login_required
    def wrapped(*args, **kwargs):
        if current_user.role != "provider":
            abort(403)
        return view(*args, **kwargs)
    wrapped.__name__ = view.__name__
    return wrapped


@donations_bp.route("/provider/upload", methods=["GET", "POST"])
@provider_required
def upload():
    if request.method == "POST":
        fields = {
            "food_type": request.form.get("food_type", "").strip(),
            "quantity": request.form.get("quantity", "").strip(),
            "pickup_time": request.form.get("pickup_time", "").strip(),
            "expiry_duration": request.form.get("expiry_duration", "").strip(),
            "location": request.form.get("location", "").strip(),
            "additional_notes": request.form.get("additional_notes", "").strip(),
        }

        required = ("food_type", "quantity", "pickup_time", "expiry_duration", "location")
        missing = [name for name in required if not fields[name]]
        if missing:
            flash("Complete all required food and pickup details.", "error")
            return render_template("donation_upload.html", form=fields), 400

        image_info, image_error = validate_uploaded_image(
            request.files.get("food_image"),
            max_bytes=current_app.config["MAX_CONTENT_LENGTH"],
        )
        if image_error:
            flash(image_error, "error")
            return render_template("donation_upload.html", form=fields), 400

        donation = Donation(provider_id=current_user.id, status="quality_check", **fields)
        db.session.add(donation)
        db.session.flush()

        extension = image_info["filename"].rsplit(".", 1)[-1].lower()
        stored_name = secure_filename(f"{secrets.token_hex(16)}.{extension}")
        stored_path = os.path.join(current_app.config["UPLOAD_FOLDER"], stored_name)
        request.files["food_image"].save(stored_path)

        db.session.add(DonationImage(donation_id=donation.id, image_path=stored_path))

        quality_input = {
            **fields,
            "image_path": stored_path,
            "mime_type": image_info["mime_type"],
        }
        quality = current_app.config["QUALITY_CHECK_SERVICE"](quality_input)

        confidence = max(0.0, min(100.0, float(quality.get("confidence_percentage", 0))))
        assessment = QualityAssessment(
            donation_id=donation.id,
            quality_assessment=str(quality.get("quality_assessment", "Assessment unavailable")),
            confidence_percentage=confidence,
            gfsa_approval=bool(quality.get("gfsa_approval")) and confidence >= 80,
            responsible_person_info=str(
                quality.get("responsible_person_info", "Human review required")
            ),
        )
        db.session.add(assessment)
        db.session.commit()

        flash(str(quality.get("limitation", "AI-assisted estimate only.")), "warning")
        return redirect(url_for("donations.quality_check", donation_id=donation.id))

    return render_template("donation_upload.html", form={})


@donations_bp.route("/donations/<int:donation_id>/quality-check")
@login_required
def quality_check(donation_id):
    donation = db.get_or_404(Donation, donation_id)
    if donation.provider_id != current_user.id:
        abort(403)
    return render_template("quality_check.html", donation=donation)


@donations_bp.route("/donations/<int:donation_id>/confirm", methods=["POST"])
@login_required
def confirm(donation_id):
    donation = db.get_or_404(Donation, donation_id)
    if donation.provider_id != current_user.id:
        abort(403)
    if not donation.quality_assessment or not donation.quality_assessment.gfsa_approval:
        flash("This estimate is not approved. Human review is required before listing.", "error")
        return redirect(url_for("donations.quality_check", donation_id=donation.id))

    donation.status = "Available"
    db.session.add(DonationStatusHistory(
        donation_id=donation.id,
        status="Available",
        changed_by_id=current_user.id,
    ))
    db.session.commit()
    flash("The donation has been listed for redistribution.", "success")
    return redirect(url_for("donations.confirmation", donation_id=donation.id))


@donations_bp.route("/donations/<int:donation_id>/confirmation")
@login_required
def confirmation(donation_id):
    donation = db.get_or_404(Donation, donation_id)
    if donation.provider_id != current_user.id:
        abort(403)
    if donation.status not in ("Available", "Requested", "Accepted", "Picked Up", "Delivered"):
        return redirect(url_for("donations.quality_check", donation_id=donation.id))
    return render_template("donation_confirmation.html", donation=donation)


@donations_bp.route("/donations/<int:donation_id>/cancel", methods=["POST"])
@login_required
def cancel(donation_id):
    donation = db.get_or_404(Donation, donation_id)
    if donation.provider_id != current_user.id:
        abort(403)
    donation.status = "Cancelled"
    db.session.add(DonationStatusHistory(
        donation_id=donation.id,
        status="Cancelled",
        changed_by_id=current_user.id,
    ))
    db.session.commit()
    flash("The donation listing was cancelled.", "success")
    return redirect(url_for("dashboard"))


@donations_bp.route("/provider/donations")
@provider_required
def provider_donations():
    donations = Donation.query.filter_by(provider_id=current_user.id).order_by(Donation.created_at.desc()).all()
    return render_template("provider_donations.html", donations=donations)


@donations_bp.route("/donations/available")
@login_required
def available():
    if current_user.role != "receiver":
        abort(403)
    donations = Donation.query.filter_by(status="Available").order_by(Donation.created_at.desc()).all()
    return render_template("available_donations.html", donations=donations)


@donations_bp.route("/donations/<int:donation_id>/request", methods=["POST"])
@login_required
def request_donation(donation_id):
    if current_user.role != "receiver":
        abort(403)
    donation = db.get_or_404(Donation, donation_id)
    if donation.status != "Available":
        flash("This donation is no longer available.", "error")
        return redirect(url_for("donations.available"))

    existing = DonationRequest.query.filter_by(
        donation_id=donation.id,
        receiver_id=current_user.id,
    ).first()
    if existing:
        flash("You already requested this donation.", "warning")
        return redirect(url_for("donations.tracking", donation_id=donation.id))

    db.session.add(DonationRequest(
        donation_id=donation.id,
        receiver_id=current_user.id,
        status="Requested",
    ))
    add_notification(
        donation.provider_id,
        "New donation request",
        f"{current_user.full_name} requested {donation.food_type}.",
    )
    donation.status = "Requested"
    db.session.add(DonationStatusHistory(
        donation_id=donation.id,
        status="Requested",
        changed_by_id=current_user.id,
    ))
    db.session.commit()
    flash("Your donation request was submitted.", "success")
    return redirect(url_for("donations.tracking", donation_id=donation.id))


@donations_bp.route("/donations/<int:donation_id>/tracking")
@login_required
def tracking(donation_id):
    donation = db.get_or_404(Donation, donation_id)
    request_record = DonationRequest.query.filter_by(
        donation_id=donation.id,
        receiver_id=current_user.id,
    ).first()
    if donation.provider_id != current_user.id and request_record is None:
        abort(403)
    history = DonationStatusHistory.query.filter_by(donation_id=donation.id).order_by(
        DonationStatusHistory.changed_at.asc()
    ).all()
    return render_template(
        "tracking.html",
        donation=donation,
        request_record=request_record,
        history=history,
    )


@donations_bp.route("/donations/<int:donation_id>/status/<status>", methods=["POST"])
@provider_required
def update_status(donation_id, status):
    donation = db.get_or_404(Donation, donation_id)
    if donation.provider_id != current_user.id:
        abort(403)

    allowed = {
        "Accepted": ("Requested",),
        "Picked Up": ("Accepted",),
        "Delivered": ("Picked Up",),
        "Cancelled": ("Available", "Requested", "Accepted", "Picked Up"),
    }
    if status not in allowed or donation.status not in allowed[status]:
        flash("That status change is not allowed.", "error")
        return redirect(url_for("donations.tracking", donation_id=donation.id))

    donation.status = status
    if status == "Accepted":
        for donation_request in donation.requests:
            donation_request.status = "Accepted"
            add_notification(
                donation_request.receiver_id,
                "Donation request accepted",
                f"Your request for {donation.food_type} was accepted.",
            )
    elif status == "Picked Up":
        add_notification(
            current_user.id,
            "Donation picked up",
            f"{donation.food_type} was marked as picked up.",
        )
        for donation_request in donation.requests:
            add_notification(
                donation_request.receiver_id,
                "Donation picked up",
                f"{donation.food_type} was marked as picked up.",
            )
    elif status == "Delivered":
        add_notification(
            current_user.id,
            "Donation delivered",
            f"{donation.food_type} was marked as delivered.",
        )
        for donation_request in donation.requests:
            add_notification(
                donation_request.receiver_id,
                "Donation delivered",
                f"{donation.food_type} was delivered.",
            )
    elif status == "Cancelled":
        for donation_request in donation.requests:
            add_notification(
                donation_request.receiver_id,
                "Donation cancelled",
                f"The listing for {donation.food_type} was cancelled.",
            )
    db.session.add(DonationStatusHistory(
        donation_id=donation.id,
        status=status,
        changed_by_id=current_user.id,
    ))
    db.session.commit()
    flash(f"Donation status updated to {status}.", "success")
    return redirect(url_for("donations.tracking", donation_id=donation.id))


@donations_bp.route("/recipients")
@login_required
def recipients():
    query = request.args.get("q", "").strip()
    status_filter = request.args.get("status", "").strip()
    capacity_filter = request.args.get("capacity", "").strip()

    recipients_query = Recipient.query
    if query:
        search = f"%{query}%"
        recipients_query = recipients_query.filter(
            db.or_(Recipient.name.ilike(search), Recipient.address.ilike(search))
        )
    if status_filter:
        recipients_query = recipients_query.filter_by(status=status_filter)
    if capacity_filter:
        recipients_query = recipients_query.filter(Recipient.capacity.ilike(f"%{capacity_filter}%"))

    if Recipient.query.count() == 0:
        seed_demo_recipients(current_app._get_current_object())
    recipients_list = recipients_query.order_by(Recipient.name.asc()).all()
    statuses = [row.status for row in Recipient.query.with_entities(Recipient.status).distinct()]
    return render_template(
        "recipients.html",
        recipients=recipients_list,
        statuses=sorted(statuses),
        filters={"q": query, "status": status_filter, "capacity": capacity_filter},
    )
