"""Product endpoints. Each handler: parse request -> call service -> build response."""

from app.validators import product_validator
from core.response import json_response
from core.utils import build_list_body, parse_int


def register_product_routes(app, service):
    @app.get("/products")
    def list_products(request):
        options = product_validator.validate_list_query(request.query)
        products, total = service.list_products(options)
        items = []
        for product in products:
            items.append(product.to_dict())
        return json_response(
            build_list_body(items, options["page"], options["per_page"], total)
        )

    @app.post("/products")
    def create_product(request):
        clean = product_validator.validate_create(request.json())
        product = service.create_product(clean)
        return json_response(product.to_dict(), 201)

    @app.post("/products/bulk")
    def create_products_bulk(request):
        clean_items = product_validator.validate_bulk(request.json())
        products = service.create_products_bulk(clean_items)
        items = []
        for product in products:
            items.append(product.to_dict())
        return json_response({"data": items, "count": len(items)}, 201)

    @app.get("/products/{id}")
    def get_product(request):
        product_id = parse_int(request.params["id"], "id", 1)
        return json_response(service.get_product(product_id).to_dict())

    @app.put("/products/{id}")
    def replace_product(request):
        product_id = parse_int(request.params["id"], "id", 1)
        clean = product_validator.validate_update(request.json())
        return json_response(service.update_product(product_id, clean).to_dict())

    @app.patch("/products/{id}")
    def patch_product(request):
        product_id = parse_int(request.params["id"], "id", 1)
        clean = product_validator.validate_patch(request.json())
        return json_response(service.update_product(product_id, clean).to_dict())

    @app.delete("/products/{id}")
    def delete_product(request):
        product_id = parse_int(request.params["id"], "id", 1)
        service.delete_product(product_id)
        return json_response({"deleted": True, "id": product_id})
