"""Stream public development observations without passing the answers to the classifier."""
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PANELS = {"development": "released-v1/development", "retired": "released-v1/blind",
          "reserve1": "released-reserve1/reserve"}
FIELDS = ("id", "operation", "subject", "objective", "name", "description", "label", "tags", "target_type", "record_type")


def panels():
    return {panel: [row for row in json.loads((ROOT / (file + ".json")).read_text())
                    if row["operation"] == "semantic"] for panel, file in PANELS.items()}


if __name__ == "__main__":
    print(json.dumps([{key: row[key] for key in FIELDS if key in row}
                      for rows in panels().values() for row in rows]))
