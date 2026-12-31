"""Report endpoints (read-only summaries built with SQL)."""

from core.response import success_response
from core.utils import parse_int


def register_report_routes(app, service):
    @app.get("/reports/inventory-by-category")
    def inventory_by_category(request):
        return success_response(
            service.inventory_by_category(),
            message="Inventory report fetched successfully.",
        )

    @app.get("/reports/low-stock")
    def low_stock(request):
        threshold = parse_int(
            request.query.get("threshold", 10), "threshold", 0, 1000000
        )
        return success_response(
            service.low_stock(threshold),
            message="Low stock report fetched successfully.",
            threshold=threshold,
        )

    @app.get("/reports/price-summary")
    def price_summary(request):
        return success_response(
            service.price_summary(), message="Price summary fetched successfully."
        )
