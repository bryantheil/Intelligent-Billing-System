from typing import List

from ..schemas import KvRow


def rows_to_payload(rows: List[KvRow]) -> List[dict]:
    return [row.model_dump() if hasattr(row, "model_dump") else row.dict() for row in rows]
