"""Turn loose model output into typed values. Models return "85", "85/100", 85.0 or null for the same field."""
import re
from typing import Any, List


def to_int(value: Any, default: int = 0) -> int:
    if isinstance(value, bool):
        return default
    if isinstance(value, (int, float)):
        return int(value)
    m = re.search(r"-?\d+", str(value or ""))
    return int(m.group()) if m else default


def to_str_list(value: Any) -> List[str]:
    if isinstance(value, list):
        return [str(v).strip() for v in value if v and str(v).strip()]
    if isinstance(value, str) and value.strip():
        return [value.strip()]
    return []


def clamp_score(value: Any) -> int:
    return max(0, min(100, to_int(value)))
