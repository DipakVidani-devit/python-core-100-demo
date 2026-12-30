"""Reports need SQL (JOIN, GROUP BY), so the repository does the work."""


class ReportService:
    def __init__(self, report_repo):
        self.report_repo = report_repo

    def inventory_by_category(self):
        return self.report_repo.inventory_by_category()

    def low_stock(self, threshold):
        return self.report_repo.low_stock(threshold)

    def price_summary(self):
        return self.report_repo.price_summary()
