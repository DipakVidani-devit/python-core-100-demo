"""Product input validation.

Each _check_x function returns (clean_value, error_message). Exactly one of them is None.
All field errors are collected and raised together as one 422.
"""

from decimal import Decimal, InvalidOperation

from core.errors import ValidationError
from core.utils import parse_int, parse_pagination

MAX_NAME = 200
MAX_DESCRIPTION = 2000
MAX_PRICE = Decimal("99999999.99")  # NUMERIC(10,2)
MAX_STOCK = 2147483647  # PostgreSQL INT
MAX_BULK_ITEMS = 100

SORT_FIELDS = ("name", "price", "created_at")
SORT_ORDERS = ("asc", "desc")
DEFAULTS = {"description": None, "stock": 0, "category_id": None}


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


def _check_price(value):
    # bool is a subclass of int in Python, so True would pass as 1. Reject it.
    if isinstance(value, bool) or not isinstance(value, (int, float, str)):
        return None, "must be a number"
    try:
        price = Decimal(str(value).strip())
    except InvalidOperation:
        return None, "must be a number"
    if not price.is_finite():
        return None, "must be a number"
    if price < 0:
        return None, "must be >= 0"
    if price > MAX_PRICE:
        return None, "must be <= %s" % MAX_PRICE
    if price.as_tuple().exponent < -2:
        return None, "must have at most 2 decimal places"
    return price, None


def _check_stock(value):
    if isinstance(value, bool) or not isinstance(value, int):
        return None, "must be an integer"
    if value < 0:
        return None, "must be >= 0"
    if value > MAX_STOCK:
        return None, "must be <= %d" % MAX_STOCK
    return value, None


def _check_category_id(value):
    if value is None:
        return None, None
    if isinstance(value, bool) or not isinstance(value, int):
        return None, "must be an integer or null"
    if value < 1:
        return None, "must be >= 1"
    return value, None


CHECKERS = {
    "name": _check_name,
    "description": _check_description,
    "price": _check_price,
    "stock": _check_stock,
    "category_id": _check_category_id,
}
REQUIRED_FIELDS = ("name", "price")


def _validate_fields(data, partial):
    if not isinstance(data, dict):
        raise ValidationError("Validation failed", {"body": "must be a JSON object"})
    errors = {}
    clean = {}
    for key in data:
        if key not in CHECKERS:
            errors[key] = "unknown field"

    for field, checker in CHECKERS.items():
        if field in data:
            value, error = checker(data[field])
            if error:
                errors[field] = error
            else:
                clean[field] = value
        elif not partial:
            if field in REQUIRED_FIELDS:
                errors[field] = "is required"
            else:
                clean[field] = DEFAULTS[field]

    if partial and len(data) == 0:
        errors["body"] = "at least one field is required"
    if errors:
        raise ValidationError("Validation failed", errors)
    return clean


def validate_create(data):
    """POST: name and price required, others get defaults."""
    return _validate_fields(data, partial=False)


def validate_update(data):
    """PUT: replaces the whole product, so same rules as create."""
    return _validate_fields(data, partial=False)


def validate_patch(data):
    """PATCH: only the fields that are sent are validated and returned."""
    return _validate_fields(data, partial=True)


def validate_bulk(data):
    """Body must be a JSON array of products. Returns a list of clean dicts."""
    if not isinstance(data, list):
        raise ValidationError(
            "Validation failed", {"body": "must be a JSON array of products"}
        )
    if len(data) == 0:
        raise ValidationError(
            "Validation failed", {"body": "must contain at least one product"}
        )
    if len(data) > MAX_BULK_ITEMS:
        raise ValidationError(
            "Validation failed",
            {"body": "must contain at most %d products" % MAX_BULK_ITEMS},
        )
    errors = {}
    clean_items = []
    index = 0
    for item in data:
        try:
            clean_items.append(validate_create(item))
        except ValidationError as error:
            errors["items[%d]" % index] = error.details
        index += 1
    if errors:
        raise ValidationError("Validation failed", errors)
    return clean_items


def _parse_bool(text):
    lowered = text.strip().lower()
    if lowered in ("true", "1"):
        return True, None
    if lowered in ("false", "0"):
        return False, None
    return None, "must be true or false"


def _parse_price_param(text):
    price, error = _check_price(text)
    return price, error


def _parse_category_param(text):
    try:
        return parse_int(text, "category_id", 1), None
    except ValidationError as error:
        return None, error.details["category_id"]


def validate_list_query(query):
    """Check ?category_id&min_price&max_price&in_stock&search&sort&order&page&per_page.

    Returns {"filters", "sort", "order", "page", "per_page", "limit", "offset"}.
    """
    page, per_page, offset = parse_pagination(query)  # raises 422 by itself
    errors = {}
    filters = {}

    if "category_id" in query:
        value, error = _parse_category_param(query["category_id"])
        if error:
            errors["category_id"] = error
        else:
            filters["category_id"] = value
    for name in ("min_price", "max_price"):
        if name in query:
            value, error = _parse_price_param(query[name])
            if error:
                errors[name] = error
            else:
                filters[name] = value
    if "min_price" in filters and "max_price" in filters:
        if filters["min_price"] > filters["max_price"]:
            errors["max_price"] = "must be >= min_price"
    if "in_stock" in query:
        value, error = _parse_bool(query["in_stock"])
        if error:
            errors["in_stock"] = error
        else:
            filters["in_stock"] = value
    if "search" in query:
        text = query["search"].strip()
        if text != "":
            filters["search"] = text

    sort = query.get("sort", "created_at")
    if sort not in SORT_FIELDS:
        errors["sort"] = "must be one of: " + ", ".join(SORT_FIELDS)
    order = query.get("order", "asc")
    if order not in SORT_ORDERS:
        errors["order"] = "must be one of: " + ", ".join(SORT_ORDERS)

    if errors:
        raise ValidationError("Invalid query parameters", errors)
    return {
        "filters": filters,
        "sort": sort,
        "order": order,
        "page": page,
        "per_page": per_page,
        "limit": per_page,
        "offset": offset,
    }
