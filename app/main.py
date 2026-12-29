"""Entry point: python -m app.main

This file wires everything together by hand (dependency injection):
repositories -> services -> routes. Only here do we choose json or postgres.
"""
import logging

from app.config import load_settings
from app.db import check_db, create_pool
from app.repositories.json_category_repository import JsonCategoryRepository
from app.repositories.json_product_repository import JsonProductRepository
from app.repositories.pg_category_repository import PgCategoryRepository
from app.repositories.pg_product_repository import PgProductRepository
from app.repositories.pg_report_repository import PgReportRepository
from app.routes.category_routes import register_category_routes
from app.routes.health_routes import register_health_routes
from app.routes.product_routes import register_product_routes
from app.routes.report_routes import register_report_routes
from app.services.category_service import CategoryService
from app.services.product_service import ProductService
from app.services.report_service import ReportService
from core import App, load_env_file, setup_logging


def create_app(settings):
    """Build the App for the given settings. Returns (app, cleanup).
    Call cleanup() when finished (it closes the DB pool)."""
    pool = None
    db_check = None
    if settings.storage == "postgres":
        pool = create_pool(settings)
        category_repo = PgCategoryRepository(pool)
        product_repo = PgProductRepository(pool)
        report_repo = PgReportRepository(pool)

        def db_check():
            return check_db(pool)
    else:
        category_repo = JsonCategoryRepository(settings.json_data_dir)
        product_repo = JsonProductRepository(settings.json_data_dir)
        report_repo = None  # reports answer 501 in JSON mode

    category_service = CategoryService(category_repo, product_repo)
    product_service = ProductService(product_repo, category_repo)
    report_service = ReportService(report_repo)

    app = App()
    register_health_routes(app, settings.storage, db_check)
    register_category_routes(app, category_service)
    register_product_routes(app, product_service)
    register_report_routes(app, report_service)

    def cleanup():
        if pool is not None:
            pool.close()

    return app, cleanup


def main():
    load_env_file(".env")
    settings = load_settings()
    setup_logging(settings.log_level)
    logging.getLogger("app.main").info("Starting with STORAGE=%s", settings.storage)
    app, cleanup = create_app(settings)
    try:
        app.run(settings.host, settings.port)
    finally:
        cleanup()


if __name__ == "__main__":
    main()
