from datetime import datetime, timezone

from flask_login import UserMixin
from werkzeug.security import check_password_hash, generate_password_hash

from app.extensions import db


class User(UserMixin, db.Model):
    id = db.Column(db.Integer, primary_key=True)
    full_name = db.Column(db.String(120), nullable=False)
    email = db.Column(db.String(255), unique=True, nullable=False, index=True)
    password_hash = db.Column(db.String(255), nullable=False)
    role = db.Column(db.String(20), nullable=False)
    created_at = db.Column(db.DateTime, nullable=False, default=lambda: datetime.now(timezone.utc))

    donations = db.relationship("Donation", back_populates="provider")
    donation_requests = db.relationship("DonationRequest", back_populates="receiver")
    notifications = db.relationship("Notification", back_populates="user")
    feedback = db.relationship("Feedback", back_populates="user")

    def set_password(self, password):
        self.password_hash = generate_password_hash(password)

    def check_password(self, password):
        return check_password_hash(self.password_hash, password)


class Donation(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    provider_id = db.Column(db.Integer, db.ForeignKey("user.id"), nullable=False)
    food_type = db.Column(db.String(120), nullable=False)
    quantity = db.Column(db.String(120), nullable=False)
    pickup_time = db.Column(db.String(120), nullable=False)
    expiry_duration = db.Column(db.String(120), nullable=False)
    location = db.Column(db.String(255), nullable=False)
    additional_notes = db.Column(db.Text)
    status = db.Column(db.String(30), nullable=False, default="draft")
    created_at = db.Column(db.DateTime, nullable=False, default=lambda: datetime.now(timezone.utc))

    provider = db.relationship("User", back_populates="donations")
    images = db.relationship("DonationImage", back_populates="donation")
    quality_assessment = db.relationship(
        "QualityAssessment", back_populates="donation", uselist=False
    )
    delivery = db.relationship("Delivery", back_populates="donation", uselist=False)
    feedback = db.relationship("Feedback", back_populates="donation")
    requests = db.relationship("DonationRequest", back_populates="donation")
    status_history = db.relationship("DonationStatusHistory", back_populates="donation")


class DonationRequest(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    donation_id = db.Column(db.Integer, db.ForeignKey("donation.id"), nullable=False)
    receiver_id = db.Column(db.Integer, db.ForeignKey("user.id"), nullable=False)
    status = db.Column(db.String(30), nullable=False, default="Requested")
    created_at = db.Column(db.DateTime, nullable=False, default=lambda: datetime.now(timezone.utc))

    donation = db.relationship("Donation", back_populates="requests")
    receiver = db.relationship("User", back_populates="donation_requests")
    __table_args__ = (
        db.UniqueConstraint("donation_id", "receiver_id", name="unique_donation_request"),
    )


class DonationStatusHistory(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    donation_id = db.Column(db.Integer, db.ForeignKey("donation.id"), nullable=False)
    status = db.Column(db.String(30), nullable=False)
    changed_by_id = db.Column(db.Integer, db.ForeignKey("user.id"), nullable=True)
    changed_at = db.Column(db.DateTime, nullable=False, default=lambda: datetime.now(timezone.utc))

    donation = db.relationship("Donation", back_populates="status_history")


class DonationImage(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    donation_id = db.Column(db.Integer, db.ForeignKey("donation.id"), nullable=False)
    image_path = db.Column(db.String(500), nullable=False)
    created_at = db.Column(db.DateTime, nullable=False, default=lambda: datetime.now(timezone.utc))

    donation = db.relationship("Donation", back_populates="images")


class QualityAssessment(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    donation_id = db.Column(
        db.Integer, db.ForeignKey("donation.id"), nullable=False, unique=True
    )
    quality_assessment = db.Column(db.String(120), nullable=False)
    confidence_percentage = db.Column(db.Float, nullable=False)
    gfsa_approval = db.Column(db.Boolean, nullable=False)
    responsible_person_info = db.Column(db.String(255), nullable=False)
    created_at = db.Column(db.DateTime, nullable=False, default=lambda: datetime.now(timezone.utc))

    donation = db.relationship("Donation", back_populates="quality_assessment")


class Recipient(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(120), nullable=False)
    address = db.Column(db.String(255), nullable=False)
    distance = db.Column(db.String(30))
    capacity = db.Column(db.String(120))
    status = db.Column(db.String(30), nullable=False, default="Available")

    deliveries = db.relationship("Delivery", back_populates="recipient")


class Delivery(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    donation_id = db.Column(
        db.Integer, db.ForeignKey("donation.id"), nullable=False, unique=True
    )
    recipient_id = db.Column(db.Integer, db.ForeignKey("recipient.id"), nullable=False)
    status = db.Column(db.String(30), nullable=False, default="Listed")
    vehicle = db.Column(db.String(120))
    vehicle_plate = db.Column(db.String(50))
    estimated_arrival = db.Column(db.String(120))
    created_at = db.Column(db.DateTime, nullable=False, default=lambda: datetime.now(timezone.utc))

    donation = db.relationship("Donation", back_populates="delivery")
    recipient = db.relationship("Recipient", back_populates="deliveries")
    status_history = db.relationship("DeliveryStatus", back_populates="delivery")


class DeliveryStatus(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    delivery_id = db.Column(db.Integer, db.ForeignKey("delivery.id"), nullable=False)
    status = db.Column(db.String(30), nullable=False)
    changed_at = db.Column(db.DateTime, nullable=False, default=lambda: datetime.now(timezone.utc))

    delivery = db.relationship("Delivery", back_populates="status_history")


class Feedback(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    donation_id = db.Column(db.Integer, db.ForeignKey("donation.id"), nullable=False)
    user_id = db.Column(db.Integer, db.ForeignKey("user.id"), nullable=False)
    rating = db.Column(db.Integer, nullable=False)
    comments = db.Column(db.Text)
    created_at = db.Column(db.DateTime, nullable=False, default=lambda: datetime.now(timezone.utc))

    donation = db.relationship("Donation", back_populates="feedback")
    user = db.relationship("User", back_populates="feedback")
    __table_args__ = (
        db.UniqueConstraint("donation_id", "user_id", name="unique_donation_feedback"),
    )


class Notification(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey("user.id"), nullable=False)
    title = db.Column(db.String(120), nullable=False)
    message = db.Column(db.String(500), nullable=False)
    is_read = db.Column(db.Boolean, nullable=False, default=False)
    created_at = db.Column(db.DateTime, nullable=False, default=lambda: datetime.now(timezone.utc))

    user = db.relationship("User", back_populates="notifications")
