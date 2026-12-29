"""Report queries (PostgreSQL only). Results are plain dicts."""


class PgReportRepository:
    def __init__(self, pool):
        self.pool = pool

    def inventory_by_category(self):
        # LEFT JOIN keeps categories that have no products (count 0).
        # Products without a category are not part of this report.
        sql = (
            "SELECT c.id AS category_id, c.name AS category_name, "
            "COUNT(p.id) AS product_count, "
            "COALESCE(SUM(p.stock), 0) AS total_stock, "
            "COALESCE(SUM(p.price * p.stock), 0) AS inventory_value, "
            "COALESCE(ROUND(AVG(p.price), 2), 0) AS avg_price "
            "FROM categories c LEFT JOIN products p ON p.category_id = c.id "
            "GROUP BY c.id, c.name ORDER BY c.name"
        )
        with self.pool.connection() as conn:
            return conn.execute(sql).fetchall()

    def low_stock(self, threshold):
        sql = (
            "SELECT p.id, p.name, p.stock, p.price, c.name AS category_name "
            "FROM products p LEFT JOIN categories c ON c.id = p.category_id "
            "WHERE p.stock <= %s ORDER BY p.stock ASC, p.id ASC"
        )
        with self.pool.connection() as conn:
            return conn.execute(sql, (threshold,)).fetchall()

    def price_summary(self):
        sql = (
            "SELECT COUNT(*) AS product_count, MIN(price) AS min_price, "
            "MAX(price) AS max_price, ROUND(AVG(price), 2) AS avg_price "
            "FROM products"
        )
        with self.pool.connection() as conn:
            return conn.execute(sql).fetchone()
