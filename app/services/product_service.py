"""Product business rules: the category must exist, bulk create is all-or-nothing."""

from core.errors import NotFound, ValidationError


class ProductService:
    def __init__(self, product_repo, category_repo):
        self.product_repo = product_repo
        self.category_repo = category_repo

    def list_products(self, options):
        """options comes from validate_list_query(). Returns (products, total)."""
        return self.product_repo.find_all(
            options["filters"],
            options["sort"],
            options["order"],
            options["limit"],
            options["offset"],
        )

    def get_product(self, product_id):
        product = self.product_repo.find_by_id(product_id)
        if product is None:
            raise NotFound("Product %d not found" % product_id)
        return product

    def create_product(self, clean):
        self._check_category(clean["category_id"])
        return self.product_repo.create(clean)

    def create_products_bulk(self, clean_items):
        # Check every item first, then insert them together.
        errors = {}
        known_categories = {}  # category_id -> True/False, avoids asking twice
        index = 0
        for clean in clean_items:
            category_id = clean["category_id"]
            if category_id is not None:
                if category_id not in known_categories:
                    known_categories[category_id] = (
                        self.category_repo.find_by_id(category_id) is not None
                    )
                if not known_categories[category_id]:
                    errors["items[%d]" % index] = {
                        "category_id": "category does not exist"
                    }
            index += 1
        if errors:
            raise ValidationError("Validation failed", errors)
        return self.product_repo.create_many(clean_items)

    def update_product(self, product_id, clean):
        """Used for both PUT (full dict) and PATCH (partial dict)."""
        if clean.get("category_id") is not None:
            self._check_category(clean["category_id"])
        product = self.product_repo.update(product_id, clean)
        if product is None:
            raise NotFound("Product %d not found" % product_id)
        return product

    def delete_product(self, product_id):
        deleted = self.product_repo.delete(product_id)
        if not deleted:
            raise NotFound("Product %d not found" % product_id)

    def _check_category(self, category_id):
        if category_id is None:
            return
        if self.category_repo.find_by_id(category_id) is None:
            raise ValidationError(
                "Validation failed", {"category_id": "category does not exist"}
            )
