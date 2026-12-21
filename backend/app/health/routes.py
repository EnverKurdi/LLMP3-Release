from flask import Blueprint, jsonify

from ..security.access import public_endpoint

health_bp = Blueprint("health", __name__)


@health_bp.get("/health")
@public_endpoint
def health():
    return jsonify(status="ok"), 200
