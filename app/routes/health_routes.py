"""GET /health: used by load balancers and humans to see if the service is alive."""
import logging

from core.response import json_response

logger = logging.getLogger("app.health")


def register_health_routes(app, storage_name, db_check=None):
    # db_check is a function that returns latency in ms or raises. None in JSON mode.
    @app.get("/health")
    def health(request):
        body = {"status": "ok", "storage": storage_name}
        if db_check is None:
            return json_response(body)
        try:
            latency_ms = db_check()
        except Exception:
            logger.exception("Database health check failed")
            body["status"] = "error"
            body["database"] = {"ok": False}
            return json_response(body, 503)
        body["database"] = {"ok": True, "latency_ms": latency_ms}
        return json_response(body)
