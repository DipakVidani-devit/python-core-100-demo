"""Category input validation. Collects all field errors, then raises one 422."""

from core.errors import ValidationError

MAX_NAME = 100
MAX_DESCRIPTION = 500
ALLOWED_FIELDS = ("name", "description")


def _check_name(value):
    if not isinstance(value, str):
        return None, "must be a string"
    value = value.strip()
    if value == "":
        return None, "must not be empty"
    if len(value) > MAX_NAME:
        return None, "must be at most %d characters" % MAX_NAME
    return value, None


def _check_description(value):
    if value is None:
        return None, None
    if not isinstance(value, str):
        return None, "must be a string or null"
    value = value.strip()
    if len(value) > MAX_DESCRIPTION:
        return None, "must be at most %d characters" % MAX_DESCRIPTION
    if value == "":
        return None, None
    return value, None


def validate_create(data):
    """Return a clean dict with name and description, or raise ValidationError."""
    if not isinstance(data, dict):
        raise ValidationError("Validation failed", {"body": "must be a JSON object"})
    errors = {}
    clean = {}
    for key in data:
        if key not in ALLOWED_FIELDS:
            errors[key] = "unknown field"

    if "name" not in data:
        errors["name"] = "is required"
    else:
        value, error = _check_name(data["name"])
        if error:
            errors["name"] = error
        else:
            clean["name"] = value

    value, error = _check_description(data.get("description"))
    if error:
        errors["description"] = error
    else:
        clean["description"] = value

    if errors:
        raise ValidationError("Validation failed", errors)
    return clean


def validate_update(data):
    # PUT replaces the whole category, so the rules are the same as create.
    return validate_create(data)
