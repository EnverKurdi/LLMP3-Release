import json

from flask import request
from pydantic import BaseModel, ConfigDict, ValidationError

from ..errors import APIError


class StrictModel(BaseModel):
    model_config = ConfigDict(strict=True, extra="forbid", hide_input_in_errors=True)


def reject_non_json_constant(_value):
    raise ValueError("Invalid JSON constant")


def enforce_body_limit():
    if request.routing_exception is not None:
        return
    length = request.content_length
    limit = request.max_content_length
    if limit is not None and length is not None and length > limit:
        raise APIError(413)


def validate_json[ModelT: BaseModel](model: type[ModelT]) -> ModelT | None:
    if request.method in {"GET", "OPTIONS"}:
        return None

    if request.mimetype != "application/json":
        raise APIError(415)

    try:
        payload = json.loads(request.get_data().decode("utf-8"), parse_constant=reject_non_json_constant)
    except (ValueError, RecursionError):
        raise APIError(400) from None

    if not isinstance(payload, dict):
        raise APIError(422)
    try:
        return model.model_validate(payload, strict=True, extra="forbid")
    except ValidationError:
        raise APIError(422) from None
