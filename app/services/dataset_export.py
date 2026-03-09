import json
from pathlib import Path

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.chat import TrainingDataset


class DatasetExportService:
    def __init__(self, db: Session) -> None:
        self.db = db

    def export_jsonl(self, output_path: str) -> dict:
        path = Path(output_path)
        path.parent.mkdir(parents=True, exist_ok=True)

        stmt = select(TrainingDataset).order_by(TrainingDataset.id.asc())
        items = list(self.db.execute(stmt).scalars().all())

        with path.open("w", encoding="utf-8") as f:
            for item in items:
                row = {
                    "id": item.id,
                    "source_type": item.source_type,
                    "input_text": item.input_text,
                    "output_text": item.output_text,
                    "metadata": item.metadata_json,
                    "created_at": item.created_at.isoformat() if item.created_at else None,
                    "is_validated": item.is_validated,
                }
                f.write(json.dumps(row, ensure_ascii=False) + "\n")

        return {
            "output_path": str(path),
            "records": len(items),
        }
