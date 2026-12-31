"""Entry point: python -m app.main

This file wires everything together by hand (dependency injection):
repositories -> services -> routes.
"""

import logging
import sys

from app.config import load_settings
from app.db import DatabaseConnectionError, check_db, create_pool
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
    pool = create_pool(settings)
    category_repo = PgCategoryRepository(pool)
    product_repo = PgProductRepository(pool)
    report_repo = PgReportRepository(pool)

    def db_check():
        return check_db(pool)

    category_service = CategoryService(category_repo, product_repo)
    product_service = ProductService(product_repo, category_repo)
    report_service = ReportService(report_repo)

    app = App()
    register_health_routes(app, db_check)
    register_category_routes(app, category_service)
    register_product_routes(app, product_service)
    register_report_routes(app, report_service)

    def cleanup():
        pool.close()

    return app, cleanup


def main():
    load_env_file(".env")
    try:
        settings = load_settings()
    except ValueError as error:
        print("Configuration error: %s" % error)
        sys.exit(1)
    setup_logging(settings.log_level)
    logger = logging.getLogger("app.main")
    logger.info("Starting on %s:%d", settings.host, settings.port)
    try:
        app, cleanup = create_app(settings)
    except DatabaseConnectionError as error:
        # A clear message and exit code 1 instead of a long traceback.
        logger.error("%s", error)
        sys.exit(1)
    try:
        app.run(settings.host, settings.port)
    finally:
        cleanup()


if __name__ == "__main__":
    main()
