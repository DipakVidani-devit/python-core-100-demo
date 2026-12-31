"""Category business rules. Works with any repository that has the same method names."""

from core.errors import Conflict, NotFound


class CategoryService:
    def __init__(self, category_repo, product_repo):
        # Repositories are passed in (dependency injection), so this class does not
        # know how data is stored and tests can pass in a fake repository.
        self.category_repo = category_repo
        self.product_repo = product_repo

    def list_categories(self, limit, offset):
        return self.category_repo.find_all(limit, offset)

    def get_category(self, category_id):
        category = self.category_repo.find_by_id(category_id)
        if category is None:
            raise NotFound("Category %d not found" % category_id)
        return category

    def create_category(self, clean):
        return self.category_repo.create(clean)

    def update_category(self, category_id, clean):
        category = self.category_repo.update(category_id, clean)
        if category is None:
            raise NotFound("Category %d not found" % category_id)
        return category

    def delete_category(self, category_id):
        self.get_category(category_id)  # 404 if missing
        product_count = self.product_repo.count_by_category(category_id)
        if product_count > 0:
            raise Conflict(
                "Category still has products",
                {"id": category_id, "product_count": product_count},
            )
        # The count above gives a friendly 409. ON DELETE RESTRICT is the backstop
        # if a product is added between the count and the delete.
        self.category_repo.delete(category_id)
