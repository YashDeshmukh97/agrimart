import re

INDIAN_PHONE_REGEX = re.compile(r"^[6-9]\d{9}$")


def normalize_indian_phone(phone: str) -> str:
    """Normalize and validate a 10-digit Indian mobile number."""
    cleaned = re.sub(r"[\s\-()]", "", phone.strip())
    if cleaned.startswith("+91"):
        cleaned = cleaned[3:]
    elif cleaned.startswith("91") and len(cleaned) == 12:
        cleaned = cleaned[2:]

    if not INDIAN_PHONE_REGEX.match(cleaned):
        raise ValueError("Phone number must be a valid 10-digit Indian mobile number.")
    return cleaned
