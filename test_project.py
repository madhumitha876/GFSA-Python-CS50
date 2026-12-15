import pytest
from io import BytesIO
from PIL import Image

from app import create_app
from app.extensions import db
from app.models import (
    Donation,
    DonationRequest,
    DonationStatusHistory,
    Feedback,
    Notification,
    QualityAssessment,
    Recipient,
    User,
)
from project import (
    calculate_impact_analytics,
    normalize_email,
    parse_quantity_number,
    seed_demo_recipients,
    validate_password,
    validate_uploaded_image,
)


@pytest.fixture
def app():
    app = create_app({
        "TESTING": True,
        "SQLALCHEMY_DATABASE_URI": "sqlite:///:memory:",
    })
    yield app


def test_normalize_email():
    assert normalize_email("  USER@Example.COM  ") == "user@example.com"
    assert normalize_email("not-an-email") is None
    assert normalize_email(None) is None


def test_validate_password():
    assert validate_password("longpassword")
    assert not validate_password("short")
    assert not validate_password(None)


def test_seed_demo_recipients(app):
    assert seed_demo_recipients(app) == 6
    assert seed_demo_recipients(app) == 0


def test_user_password_hash(app):
    with app.app_context():
        user = User(full_name="Test User", email="test@example.com", role="provider")
        user.set_password("securepass")

        assert user.password_hash != "securepass"
        assert user.check_password("securepass")
        assert not user.check_password("wrongpass")

        db.session.add(user)
        db.session.commit()
        assert User.query.filter_by(email="test@example.com").one()


def csrf_for(client):
    with client.session_transaction() as session:
        session.setdefault("csrf_token", "test-csrf-token")
        return session["csrf_token"]


def test_registration_login_logout(app):
    client = app.test_client()

    response = client.post("/signup", data={
        "csrf_token": csrf_for(client),
        "full_name": "Provider User",
        "email": "provider@example.com",
        "password": "provider123",
        "confirm_password": "provider123",
        "role": "provider",
    })
    assert response.status_code == 302
    assert response.headers["Location"].endswith("/dashboard")

    with app.app_context():
        user = User.query.filter_by(email="provider@example.com").one()
        assert user.role == "provider"
        assert user.check_password("provider123")
        assert not user.check_password("wrong-password")

    logout = client.post("/logout", data={"csrf_token": csrf_for(client)})
    assert logout.status_code == 302

    login = client.post("/login", data={
        "csrf_token": csrf_for(client),
        "email": "PROVIDER@example.com",
        "password": "provider123",
    })
    assert login.status_code == 302
    assert login.headers["Location"].endswith("/dashboard")


def test_duplicate_email_registration(app):
    client = app.test_client()

    registration = {
        "full_name": "First User",
        "email": "duplicate@example.com",
        "password": "password123",
        "confirm_password": "password123",
        "role": "receiver",
    }

    first = client.post("/signup", data={
        "csrf_token": csrf_for(client),
        **registration,
    })
    assert first.status_code == 302

    logout = client.post("/logout", data={"csrf_token": csrf_for(client)})
    assert logout.status_code == 302

    second = client.post("/signup", data={
        "csrf_token": csrf_for(client),
        "full_name": "Second User",
        "email": "DUPLICATE@example.com",
        "password": "password123",
        "confirm_password": "password123",
        "role": "provider",
    })
    assert second.status_code == 200
    assert b"already exists" in second.data

    with app.app_context():
        assert User.query.filter_by(email="duplicate@example.com").count() == 1


def test_invalid_login_and_registration(app):
    client = app.test_client()

    invalid_login = client.post("/login", data={
        "csrf_token": csrf_for(client),
        "email": "missing@example.com",
        "password": "password123",
    })
    assert invalid_login.status_code == 200
    assert b"Invalid email or password" in invalid_login.data

    mismatched = client.post("/signup", data={
        "csrf_token": csrf_for(client),
        "full_name": "Mismatch User",
        "email": "mismatch@example.com",
        "password": "password123",
        "confirm_password": "different123",
        "role": "receiver",
    })
    assert mismatched.status_code == 200
    assert b"do not match" in mismatched.data


def test_role_permissions(app):
    client = app.test_client()

    client.post("/signup", data={
        "csrf_token": csrf_for(client),
        "full_name": "Receiver User",
        "email": "receiver@example.com",
        "password": "receiver123",
        "confirm_password": "receiver123",
        "role": "receiver",
    })

    forbidden = client.get("/provider/upload")
    assert forbidden.status_code == 403

    dashboard = client.get("/dashboard")
    assert dashboard.status_code == 200
    assert b"Ready to find a meal" in dashboard.data


def make_test_image():
    output = BytesIO()
    image = Image.new("RGB", (20, 20), color=(32, 201, 151))
    image.save(output, format="PNG")
    output.seek(0)
    return output


def register_and_login(client, role="provider", email="provider-phase3@example.com"):
    response = client.post("/signup", data={
        "csrf_token": csrf_for(client),
        "full_name": "Phase Three User",
        "email": email,
        "password": "provider123",
        "confirm_password": "provider123",
        "role": role,
    })
    assert response.status_code == 302
    return response


def test_validate_uploaded_image():
    image = make_test_image()
    image.filename = "food.png"

    result, error = validate_uploaded_image(image)
    assert error is None
    assert result["filename"] == "food.png"
    assert result["mime_type"] == "image/png"


def test_upload_validation_rejects_wrong_type(app):
    client = app.test_client()
    register_and_login(client)

    response = client.post("/provider/upload", data={
        "csrf_token": csrf_for(client),
        "food_type": "Vegetarian rice",
        "quantity": "10 meals",
        "pickup_time": "Today 5 PM",
        "expiry_duration": "4 hours",
        "location": "Chennai",
        "food_image": (BytesIO(b"not an image"), "food.txt"),
    }, content_type="multipart/form-data")

    assert response.status_code == 400
    assert b"JPG, PNG or WebP" in response.data


def test_provider_donation_creation_with_mock_gemini(app):
    app.config["QUALITY_CHECK_SERVICE"] = lambda donation: {
        "quality_assessment": "Appears suitable for review",
        "confidence_percentage": 92.0,
        "gfsa_approval": True,
        "responsible_person_info": "Human reviewer",
        "limitation": "AI-assisted estimate only.",
    }
    client = app.test_client()
    register_and_login(client)

    response = client.post("/provider/upload", data={
        "csrf_token": csrf_for(client),
        "food_type": "Vegetarian rice",
        "quantity": "10 meals",
        "pickup_time": "Today 5 PM",
        "expiry_duration": "4 hours",
        "location": "Chennai",
        "additional_notes": "Keep refrigerated",
        "food_image": (make_test_image(), "food.png"),
    }, content_type="multipart/form-data")

    assert response.status_code == 302
    assert "/quality-check" in response.headers["Location"]

    with app.app_context():
        donation = Donation.query.one()
        assessment = QualityAssessment.query.one()
        assert donation.provider_id == donation.provider.id
        assert donation.food_type == "Vegetarian rice"
        assert donation.status == "quality_check"
        assert assessment.gfsa_approval is True
        assert assessment.confidence_percentage == 92.0

    quality_page = client.get(response.headers["Location"])
    assert quality_page.status_code == 200
    assert b"AI-assisted estimate" in quality_page.data

    with app.app_context():
        donation = Donation.query.one()
        donation_id = donation.id

    confirmed = client.post(
        f"/donations/{donation_id}/confirm",
        data={"csrf_token": csrf_for(client)},
    )
    assert confirmed.status_code == 302
    assert "/confirmation" in confirmed.headers["Location"]

    with app.app_context():
        assert db.session.get(Donation, donation_id).status == "Available"


def test_receiver_cannot_upload(app):
    client = app.test_client()
    register_and_login(client, role="receiver", email="receiver-phase3@example.com")

    response = client.get("/provider/upload")
    assert response.status_code == 403


def test_unapproved_quality_cannot_be_confirmed(app):
    app.config["QUALITY_CHECK_SERVICE"] = lambda donation: {
        "quality_assessment": "Quality concerns",
        "confidence_percentage": 45.0,
        "gfsa_approval": False,
        "responsible_person_info": "Human review required",
        "limitation": "AI-assisted estimate only.",
    }
    client = app.test_client()
    register_and_login(client)

    upload = client.post("/provider/upload", data={
        "csrf_token": csrf_for(client),
        "food_type": "Uncertain food",
        "quantity": "5 meals",
        "pickup_time": "Tomorrow",
        "expiry_duration": "Unknown",
        "location": "Chennai",
        "food_image": (make_test_image(), "food.png"),
    }, content_type="multipart/form-data")

    assert upload.status_code == 302
    with app.app_context():
        donation = Donation.query.one()
        donation_id = donation.id

    confirmation = client.post(
        f"/donations/{donation_id}/confirm",
        data={"csrf_token": csrf_for(client)},
    )
    assert confirmation.status_code == 302
    assert "/quality-check" in confirmation.headers["Location"]

    with app.app_context():
        donation = db.session.get(Donation, donation_id)
        assert donation.status == "quality_check"
        assert donation.quality_assessment.gfsa_approval is False


def create_available_donation(app, provider_id):
    with app.app_context():
        donation = Donation(
            provider_id=provider_id,
            food_type="Vegetarian Rice",
            quantity="12 meals",
            pickup_time="Today 6 PM",
            expiry_duration="5 hours",
            location="Chennai",
            status="Available",
        )
        db.session.add(donation)
        db.session.flush()
        db.session.add(QualityAssessment(
            donation_id=donation.id,
            quality_assessment="Appears suitable for review",
            confidence_percentage=90,
            gfsa_approval=True,
            responsible_person_info="Human reviewer",
        ))
        db.session.add(DonationStatusHistory(
            donation_id=donation.id,
            status="Available",
            changed_by_id=provider_id,
        ))
        db.session.commit()
        return donation.id


def test_recipient_search(app):
    client = app.test_client()
    register_and_login(client, role="receiver", email="recipient-search@example.com")

    with app.app_context():
        db.session.add(Recipient(
            name="Test Community Kitchen",
            address="Chennai Main Road",
            distance="1 km",
            capacity="Can receive 50 meals",
            status="Available",
        ))
        db.session.commit()

    response = client.get("/recipients?q=Community&status=Available")
    assert response.status_code == 200
    assert b"Test Community Kitchen" in response.data
    assert b"Chennai Main Road" in response.data

    no_match = client.get("/recipients?q=Unknown")
    assert no_match.status_code == 200
    assert b"Test Community Kitchen" not in no_match.data


def test_receiver_requests_donation_and_tracks_status(app):
    provider_client = app.test_client()
    provider_client.post("/signup", data={
        "csrf_token": csrf_for(provider_client),
        "full_name": "Tracking Provider",
        "email": "tracking-provider@example.com",
        "password": "provider123",
        "confirm_password": "provider123",
        "role": "provider",
    })

    receiver_client = app.test_client()
    receiver_client.post("/signup", data={
        "csrf_token": csrf_for(receiver_client),
        "full_name": "Tracking Receiver",
        "email": "tracking-receiver@example.com",
        "password": "receiver123",
        "confirm_password": "receiver123",
        "role": "receiver",
    })

    with app.app_context():
        provider = User.query.filter_by(email="tracking-provider@example.com").one()
        donation_id = create_available_donation(app, provider.id)

    available = receiver_client.get("/donations/available")
    assert available.status_code == 200
    assert b"Vegetarian Rice" in available.data

    requested = receiver_client.post(
        f"/donations/{donation_id}/request",
        data={"csrf_token": csrf_for(receiver_client)},
    )
    assert requested.status_code == 302

    with app.app_context():
        donation = db.session.get(Donation, donation_id)
        donation_request = DonationRequest.query.filter_by(donation_id=donation_id).one()
        assert donation.status == "Requested"
        assert donation_request.status == "Requested"
        assert DonationStatusHistory.query.filter_by(donation_id=donation_id).count() >= 2

    tracking = receiver_client.get(f"/donations/{donation_id}/tracking")
    assert tracking.status_code == 200
    assert b"Requested" in tracking.data

    accepted = provider_client.post(
        f"/donations/{donation_id}/status/Accepted",
        data={"csrf_token": csrf_for(provider_client)},
    )
    assert accepted.status_code == 302

    with app.app_context():
        donation = db.session.get(Donation, donation_id)
        assert donation.status == "Accepted"
        assert donation.requests[0].status == "Accepted"

    picked_up = provider_client.post(
        f"/donations/{donation_id}/status/Picked Up",
        data={"csrf_token": csrf_for(provider_client)},
    )
    assert picked_up.status_code == 302

    with app.app_context():
        assert db.session.get(Donation, donation_id).status == "Picked Up"

    delivered = provider_client.post(
        f"/donations/{donation_id}/status/Delivered",
        data={"csrf_token": csrf_for(provider_client)},
    )
    assert delivered.status_code == 302

    with app.app_context():
        donation = db.session.get(Donation, donation_id)
        assert donation.status == "Delivered"
        assert DonationStatusHistory.query.filter_by(donation_id=donation_id).count() >= 5


def test_status_routes_enforce_ownership(app):
    provider_client = app.test_client()
    provider_client.post("/signup", data={
        "csrf_token": csrf_for(provider_client),
        "full_name": "Owner Provider",
        "email": "owner-provider@example.com",
        "password": "provider123",
        "confirm_password": "provider123",
        "role": "provider",
    })

    other_client = app.test_client()
    other_client.post("/signup", data={
        "csrf_token": csrf_for(other_client),
        "full_name": "Other Provider",
        "email": "other-provider@example.com",
        "password": "provider123",
        "confirm_password": "provider123",
        "role": "provider",
    })

    with app.app_context():
        provider = User.query.filter_by(email="owner-provider@example.com").one()
        donation_id = create_available_donation(app, provider.id)

    forbidden = other_client.post(
        f"/donations/{donation_id}/status/Cancelled",
        data={"csrf_token": csrf_for(other_client)},
    )
    assert forbidden.status_code == 403

    unauthorized_request = provider_client.post(
        f"/donations/{donation_id}/request",
        data={"csrf_token": csrf_for(provider_client)},
    )
    assert unauthorized_request.status_code == 403


def test_project_analytics_helpers(app):
    assert parse_quantity_number("12 meals") == 12.0
    assert parse_quantity_number("Unknown") == 0

    with app.app_context():
        provider = User(full_name="Analytics Provider", email="analytics-provider@example.com", role="provider")
        provider.set_password("provider123")
        db.session.add(provider)
        db.session.flush()

        donation = Donation(
            provider_id=provider.id,
            food_type="Rice",
            quantity="15 meals",
            pickup_time="Today",
            expiry_duration="6 hours",
            location="Chennai",
            status="Delivered",
        )
        db.session.add(donation)
        db.session.commit()

        result = calculate_impact_analytics(Donation.query.all())
        assert result["total_donations"] == 1
        assert result["quantity_total"] == 15.0
        assert result["successful_deliveries"] == 1
        assert result["active_providers"] == 1
        assert result["status_breakdown"]["Delivered"] == 1


def test_feedback_and_private_access(app):
    provider_client = app.test_client()
    provider_client.post("/signup", data={
        "csrf_token": csrf_for(provider_client),
        "full_name": "Feedback Provider",
        "email": "feedback-provider@example.com",
        "password": "provider123",
        "confirm_password": "provider123",
        "role": "provider",
    })

    receiver_client = app.test_client()
    receiver_client.post("/signup", data={
        "csrf_token": csrf_for(receiver_client),
        "full_name": "Feedback Receiver",
        "email": "feedback-receiver@example.com",
        "password": "receiver123",
        "confirm_password": "receiver123",
        "role": "receiver",
    })

    with app.app_context():
        provider = User.query.filter_by(email="feedback-provider@example.com").one()
        donation_id = create_available_donation(app, provider.id)

    # Receiver owns a request record so feedback and tracking access are valid.
    receiver_client.post(
        f"/donations/{donation_id}/request",
        data={"csrf_token": csrf_for(receiver_client)},
    )
    provider_client.post(
        f"/donations/{donation_id}/status/Accepted",
        data={"csrf_token": csrf_for(provider_client)},
    )
    provider_client.post(
        f"/donations/{donation_id}/status/Picked Up",
        data={"csrf_token": csrf_for(provider_client)},
    )
    provider_client.post(
        f"/donations/{donation_id}/status/Delivered",
        data={"csrf_token": csrf_for(provider_client)},
    )

    submitted = receiver_client.post(
        f"/donations/{donation_id}/feedback",
        data={
            "csrf_token": csrf_for(receiver_client),
            "rating": "5",
            "comments": "The food arrived safely.",
        },
    )
    assert submitted.status_code == 302

    invalid = receiver_client.post(
        f"/donations/{donation_id}/feedback",
        data={
            "csrf_token": csrf_for(receiver_client),
            "rating": "7",
            "comments": "Invalid",
        },
    )
    assert invalid.status_code == 400

    with app.app_context():
        feedback = Feedback.query.filter_by(donation_id=donation_id).one()
        receiver = User.query.filter_by(email="feedback-receiver@example.com").one()
        assert feedback.user_id == receiver.id
        assert feedback.rating == 5

    feedback_page = receiver_client.get(f"/donations/{donation_id}/feedback")
    assert feedback_page.status_code == 200
    assert b"The food arrived safely" in feedback_page.data

    private_page = app.test_client().get(f"/donations/{donation_id}/tracking")
    assert private_page.status_code == 302


def test_notification_creation_and_read(app):
    provider_client = app.test_client()
    provider_client.post("/signup", data={
        "csrf_token": csrf_for(provider_client),
        "full_name": "Notification Provider",
        "email": "notification-provider@example.com",
        "password": "provider123",
        "confirm_password": "provider123",
        "role": "provider",
    })

    receiver_client = app.test_client()
    receiver_client.post("/signup", data={
        "csrf_token": csrf_for(receiver_client),
        "full_name": "Notification Receiver",
        "email": "notification-receiver@example.com",
        "password": "receiver123",
        "confirm_password": "receiver123",
        "role": "receiver",
    })

    with app.app_context():
        provider = User.query.filter_by(email="notification-provider@example.com").one()
        donation_id = create_available_donation(app, provider.id)

    receiver_client.post(
        f"/donations/{donation_id}/request",
        data={"csrf_token": csrf_for(receiver_client)},
    )

    with app.app_context():
        notification = Notification.query.filter_by(
            user_id=provider.id,
            title="New donation request",
        ).one()
        notification_id = notification.id
        assert notification.is_read is False

    page = provider_client.get("/notifications")
    assert page.status_code == 200
    assert b"New donation request" in page.data

    read = provider_client.post(
        f"/notifications/{notification_id}/read",
        data={"csrf_token": csrf_for(provider_client)},
    )
    assert read.status_code == 302

    with app.app_context():
        assert db.session.get(Notification, notification_id).is_read is True

    analytics_page = provider_client.get("/analytics")
    assert analytics_page.status_code == 200
    assert b"GFSA Impact Analytics" in analytics_page.data
