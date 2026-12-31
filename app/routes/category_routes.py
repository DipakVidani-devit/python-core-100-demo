"""Category endpoints. Each handler: parse request -> call service -> build response."""

from app.validators import category_validator
from core.response import json_response, success_response
from core.utils import build_list_body, parse_int, parse_pagination


def register_category_routes(app, service):
    @app.get("/categories")
    def list_categories(request):
        page, per_page, offset = parse_pagination(request.query)
        categories, total = service.list_categories(per_page, offset)
        items = []
        for category in categories:
            items.append(category.to_dict())
        return json_response(
            build_list_body(
                items, page, per_page, total, "Categories fetched successfully."
            )
        )

    @app.post("/categories")
    def create_category(request):
        clean = category_validator.validate_create(request.json())
        category = service.create_category(clean)
        return success_response(
            category.to_dict(), 201, "Category created successfully."
        )

    @app.get("/categories/{id}")
    def get_category(request):
        category_id = parse_int(request.params["id"], "id", 1)
        return success_response(
            service.get_category(category_id).to_dict(),
            message="Category fetched successfully.",
        )

    @app.put("/categories/{id}")
    def update_category(request):
        category_id = parse_int(request.params["id"], "id", 1)
        clean = category_validator.validate_update(request.json())
        return success_response(
            service.update_category(category_id, clean).to_dict(),
            message="Category updated successfully.",
        )

    @app.delete("/categories/{id}")
    def delete_category(request):
        category_id = parse_int(request.params["id"], "id", 1)
        service.delete_category(category_id)
        return success_response(
            {"deleted": True, "id": category_id},
            message="Category deleted successfully.",
        )
