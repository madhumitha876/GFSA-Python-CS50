import json
import os


def assess_food_quality(donation):
    """Call Gemini and return a conservative, clearly estimated assessment."""
    api_key = os.environ.get("GEMINI_API_KEY")
    if not api_key:
        return {
            "quality_assessment": "Assessment unavailable",
            "confidence_percentage": 0.0,
            "gfsa_approval": False,
            "responsible_person_info": "Human review required",
            "limitation": "Gemini API key is not configured.",
        }

    try:
        from google import genai
        from google.genai import types

        image_path = donation["image_path"]
        with open(image_path, "rb") as image_file:
            image_bytes = image_file.read()

        prompt = (
            "You are assisting GFSA with a preliminary food-donation quality estimate. "
            "Analyze the photo and supplied details. This is not a food-safety guarantee. "
            "Do not claim that the food is safe merely from an image. "
            "Return conservative JSON with quality_assessment, confidence_percentage "
            "(0-100), gfsa_approval, and responsible_person_info. "
            "Set gfsa_approval to false when there is uncertainty or unsafe appearance.\n"
            f"Food type: {donation['food_type']}\n"
            f"Quantity: {donation['quantity']}\n"
            f"Pickup time: {donation['pickup_time']}\n"
            f"Expiry duration: {donation['expiry_duration']}\n"
            f"Location: {donation['location']}\n"
            f"Notes: {donation.get('additional_notes') or 'None'}"
        )

        client = genai.Client(api_key=api_key)
        response = client.models.generate_content(
            model="gemini-2.0-flash",
            contents=[
                prompt,
                types.Part.from_bytes(data=image_bytes, mime_type=donation["mime_type"]),
            ],
            config=types.GenerateContentConfig(
                response_mime_type="application/json",
                response_schema={
                    "type": "object",
                    "properties": {
                        "quality_assessment": {"type": "string"},
                        "confidence_percentage": {"type": "number"},
                        "gfsa_approval": {"type": "boolean"},
                        "responsible_person_info": {"type": "string"},
                    },
                    "required": [
                        "quality_assessment",
                        "confidence_percentage",
                        "gfsa_approval",
                        "responsible_person_info",
                    ],
                },
            ),
        )
        parsed = json.loads(response.text)
        parsed["gfsa_approval"] = bool(parsed.get("gfsa_approval")) and float(
            parsed.get("confidence_percentage", 0)
        ) >= 80
        parsed["limitation"] = (
            "AI-assisted estimate only. Final approval requires human review."
        )
        return parsed
    except Exception as exc:
        return {
            "quality_assessment": "Assessment unavailable",
            "confidence_percentage": 0.0,
            "gfsa_approval": False,
            "responsible_person_info": "Human review required",
            "limitation": f"Gemini could not complete the estimate: {exc}",
        }
