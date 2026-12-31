"""Report endpoints (read-only summaries built with SQL)."""

from core.response import json_response
from core.utils import parse_int


def register_report_routes(app, service):
    @app.get("/reports/inventory-by-category")
    def inventory_by_category(request):
        return json_response({"data": service.inventory_by_category()})

    @app.get("/reports/low-stock")
    def low_stock(request):
        threshold = parse_int(
            request.query.get("threshold", 10), "threshold", 0, 1000000
        )
        return json_response(
            {"threshold": threshold, "data": service.low_stock(threshold)}
        )

    @app.get("/reports/price-summary")
    def price_summary(request):
        return json_response(service.price_summary())
