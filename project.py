import re
import os
from io import BytesIO

from PIL import Image
from werkzeug.utils import secure_filename

from app import create_app
from app.extensions import db
from app.models import Recipient


def normalize_email(email):
    """Normalize a user email address and reject invalid input."""
    if not isinstance(email, str):
        return None

    normalized = email.strip().lower()
    if not re.fullmatch(r"[^@\s]+@[^@\s]+\.[^@\s]+", normalized):
        return None
    return normalized


def validate_password(password):
    """Return whether a password satisfies the application's minimum rules."""
    return isinstance(password, str) and len(password) >= 8


def parse_quantity_number(quantity):
    """Extract a positive leading numeric quantity for analytics."""
    if not isinstance(quantity, str):
        return 0
    match = re.search(r"(\d+(?:\.\d+)?)", quantity)
    if not match:
        return 0
    return float(match.group(1))


def calculate_impact_analytics(donations):
    """Build dashboard totals from SQLite donation records."""
    total_donations = len(donations)
    successful_deliveries = sum(d.status == "Delivered" for d in donations)
    quantity_total = sum(parse_quantity_number(d.quantity) for d in donations)
    status_breakdown = {}
    providers = set()
    for donation in donations:
        status_breakdown[donation.status] = status_breakdown.get(donation.status, 0) + 1
        providers.add(donation.provider_id)
    return {
        "total_donations": total_donations,
        "quantity_total": quantity_total,
        "successful_deliveries": successful_deliveries,
        "active_providers": len(providers),
        "status_breakdown": status_breakdown,
    }


def validate_uploaded_image(file_storage, max_bytes=2 * 1024 * 1024):
    """Validate image type, size and actual decoded image content."""
    if file_storage is None or not getattr(file_storage, "filename", ""):
        return None, "A food image is required."

    filename = secure_filename(file_storage.filename)
    extension = filename.rsplit(".", 1)[-1].lower() if "." in filename else ""
    if extension not in {"jpg", "jpeg", "png", "webp"}:
        return None, "Use a JPG, PNG or WebP image."

    stream = getattr(file_storage, "stream", file_storage)
    stream.seek(0, 2)
    size = stream.tell()
    stream.seek(0)
    if size <= 0:
        return None, "The uploaded image is empty."
    if size > max_bytes:
        return None, "The food image must be 2 MB or smaller."

    try:
        image = Image.open(BytesIO(stream.read()))
        image.verify()
        detected_format = image.format.lower()
        stream.seek(0)
    except Exception:
        return None, "The uploaded file is not a valid image."

    format_mimes = {"jpeg": "image/jpeg", "png": "image/png", "webp": "image/webp"}
    if detected_format not in format_mimes:
        return None, "Use a JPG, PNG or WebP image."
    return {
        "filename": filename,
        "mime_type": format_mimes[detected_format],
    }, None


def seed_demo_recipients(app):
    """Insert the original prototype recipient list once."""
    recipients = [
        ("Community Kitchen", "Melmanambedu Main Road", "1.2km away", "Can receive 50+ meals", "Available"),
        ("City Shelter", "Poonamallee Bus Stand Area", "3.5km away", "Can receive 100+ meals", "High Demand"),
        ("Local Food Bank", "Kolappancheri", "5.1km away", "Can receive 200+ meals", "Available"),
        ("Panimalar Engineering College", "Thirumazhisai Road", "2.8km away", "Can receive 75+ meals", "Medium Demand"),
        ("D-Mart Community Center", "Kattupakkam", "4.3km away", "Can receive 60+ meals", "Available"),
        ("Capgemini Cares", "Sipcot IT Park", "6.2km away", "Can receive 150+ meals", "Available"),
    ]

    with app.app_context():
        if Recipient.query.first() is not None:
            return 0

        for name, address, distance, capacity, status in recipients:
            db.session.add(Recipient(
                name=name,
                address=address,
                distance=distance,
                capacity=capacity,
                status=status,
            ))
        db.session.commit()
        return len(recipients)


def main():
    app = create_app()
    app.run(debug=os.environ.get("FLASK_DEBUG", "0") == "1")


if __name__ == "__main__":
    main()
