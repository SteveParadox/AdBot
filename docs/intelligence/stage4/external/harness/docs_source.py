import datetime as dt
import hashlib
import json
import sys
import time
from pathlib import Path

import httpx
import lxml.html as lh


def clean(x):
    return " ".join(x.split())


url = "https://docs.python.org/3/library/statistics.html"
t = time.monotonic()
r = httpx.get(url, timeout=15).raise_for_status()
p = dict(
    url=url,
    at=dt.datetime.now(dt.timezone.utc).isoformat(timespec="milliseconds"),
    status=r.status_code,
    sha256=hashlib.sha256(r.content).hexdigest(),
    http_s=round(time.monotonic() - t, 3),
)
root = lh.fromstring(r.content.decode("utf8"))
rows = [
    dict(
        identifier=tr.xpath("string(td[1]//a/@title)"),
        display=clean(tr.xpath("string(td[1])")),
        description=clean(tr.xpath("string(td[2])")),
    )
    for tr in root.xpath("//table//tbody/tr")
]
assert all(all(r.values()) for r in rows)
p["records"] = len(rows)
print(p, [r for r in rows if "median" in r["identifier"]])
Path("docs" + sys.argv[1] + ".json").write_text(
    json.dumps(
        dict(pages=[p], records=rows, content=clean(root.xpath("string(//body)"))),
        ensure_ascii=False,
        indent=2,
    )
)
