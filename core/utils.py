"""Small helpers for query parameters and pagination."""

from core.errors import ValidationError


def parse_int(value, name, min_value=None, max_value=None):
    """Turn a string like "5" into 5, or raise a 422 that names the parameter."""
    try:
        number = int(value)
    except (TypeError, ValueError):
        raise ValidationError("Invalid parameter", {name: "must be an integer"})
    if min_value is not None and number < min_value:
        raise ValidationError("Invalid parameter", {name: "must be >= %d" % min_value})
    if max_value is not None and number > max_value:
        raise ValidationError("Invalid parameter", {name: "must be <= %d" % max_value})
    return number


def parse_pagination(query, default_per_page=10, max_per_page=100):
    """Return (page, per_page, offset) from ?page=2&per_page=20."""
    page = parse_int(query.get("page", 1), "page", 1)
    per_page = parse_int(
        query.get("per_page", default_per_page), "per_page", 1, max_per_page
    )
    offset = (page - 1) * per_page
    return page, per_page, offset


def build_pagination_meta(page, per_page, total):
    total_pages = (total + per_page - 1) // per_page  # round up
    return {
        "page": page,
        "per_page": per_page,
        "total": total,
        "total_pages": total_pages,
    }


def build_list_body(items, page, per_page, total, message="Success."):
    return {
        "success": True,
        "message": message,
        "data": items,
        "pagination": build_pagination_meta(page, per_page, total),
    }
