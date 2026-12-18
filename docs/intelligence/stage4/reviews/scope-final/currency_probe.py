"""Non-acceptance probe of currency key classification on an already disclosed case."""
from decimal import Decimal
import json
from pathlib import Path
import sys

sys.path.insert(0, str(Path(sys.argv[1]).resolve() / "backend"))
from app.research.measurement_frame import field_measurement  # noqa: E402
from app.research.graph import Observations  # noqa: E402

product = "Orris Beacon hand blender"
field = field_measurement(product, "price", ("USD", Decimal(32)))
output = {}
for amount in ("$38", "USD 38", "38 USD", "CAD 38", "32 USD"):
    rows = {"observation": {"quote": f"The {product} costs {amount}.", "kind": "quote", "source_id": "s"}}
    output[amount] = Observations(rows).contrary_measurement(field)
print(json.dumps(output, sort_keys=True, indent=2))
