"""Small JSON formatter for application stdout/stderr collection."""

import json
import logging
from datetime import datetime, timezone


class JsonLogFormatter(logging.Formatter):
    SAFE_FIELDS = (
        "ai_flow", "ai_provider", "ai_model", "ai_duration_ms", "ai_outcome",
        "ai_error_type", "ai_input_tokens", "ai_output_tokens", "request_id",
        "ai_prompt_version", "ai_credential_id",
    )

    def format(self, record: logging.LogRecord) -> str:
        payload = {
            "timestamp": datetime.now(timezone.utc).isoformat(),
            "level": record.levelname,
            "logger": record.name,
            "event": record.getMessage(),
        }
        for field in self.SAFE_FIELDS:
            value = getattr(record, field, None)
            if value is not None:
                payload[field] = value
        if record.exc_info:
            payload["exception_type"] = record.exc_info[0].__name__ if record.exc_info[0] else "Error"
        return json.dumps(payload, ensure_ascii=False, separators=(",", ":"))
