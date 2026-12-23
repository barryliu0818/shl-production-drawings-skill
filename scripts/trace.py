"""Offline evidence completeness screen. No release decision."""
import json
import sys
from pathlib import Path


def gaps(rows):
    if not isinstance(rows, list) or not rows:
        raise ValueError("Expected a non-empty array")
    unknown = {"", "none", "—", "-", "待核", "待確認", "待確認中", "待确认", "tbd", "unknown", "null", "n/a", "?"}
    for i, row in enumerate(rows, 1):
        if not isinstance(row, dict):
            raise ValueError(f"Row {i} is not an object")
        keys = "part revision item source phase requirement operation method frequency record reaction status".split()
        missing = [key for key in ("changed", "special") if type(row.get(key)) is not bool]
        if row.get("special"):
            keys += ["symbol", "pfmea", "control_plan"]
        if row.get("changed"):
            keys += ["change_id", "verification", "approval"]
        missing.extend(k for k in keys if not isinstance(row.get(k), str)
                       or row[k].strip().lower() in unknown)
        if row.get("status") != "checked" or missing:
            yield {"line": i, "item": row.get("item"), "status": row.get("status"), "missing": missing}


if __name__ == "__main__":
    data = json.loads(Path(sys.argv[1]).read_text(encoding="utf-8-sig"))
    print(json.dumps(list(gaps(data)), ensure_ascii=False, indent=2))
