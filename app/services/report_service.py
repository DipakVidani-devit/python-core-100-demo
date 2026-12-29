"""Reports need SQL (JOIN, GROUP BY), so they only exist in PostgreSQL mode."""
from core.errors import NotImplementedYet


class ReportService:
    def __init__(self, report_repo):
        # report_repo is None when STORAGE=json
        self.report_repo = report_repo

    def _repo(self):
        if self.report_repo is None:
            raise NotImplementedYet("Reports need STORAGE=postgres; they are not available with STORAGE=json")
        return self.report_repo

    def inventory_by_category(self):
        return self._repo().inventory_by_category()

    def low_stock(self, threshold):
        return self._repo().low_stock(threshold)

    def price_summary(self):
        return self._repo().price_summary()
