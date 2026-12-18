import datetime as dt
import hashlib
import json
import sys
import time
from pathlib import Path
from urllib.parse import urljoin, urlsplit

import httpx
import lxml.html as lh


def now():
    return dt.datetime.now(dt.timezone.utc).isoformat(timespec="milliseconds")


def digest(data):
    return hashlib.sha256(data).hexdigest()


def clean(x):
    return " ".join(x.split())


def get(url):
    assert (
        urlsplit(url).netloc in ("books.toscrape.com", "quotes.toscrape.com")
        and urlsplit(url).scheme == "https"
    )
    start = time.perf_counter()
    r = httpx.get(url, timeout=20).raise_for_status()
    info = dict(
        url=url,
        status=r.status_code,
        at=now(),
        sha256=digest(r.content),
        http_s=round(time.perf_counter() - start, 3),
    )
    return lh.fromstring(r.content.decode("utf-8")), info


data = {}
for target, url in [
    (
        "books",
        "https://books.toscrape.com/catalogue/category/books/mystery_3/index.html",
    ),
    ("quotes", "https://quotes.toscrape.com/tag/love/"),
]:
    pages = []
    rows = []
    while url and len(pages) < 4:
        root, info = get(url)
        count = len(rows)
        if target == "books":
            for item in root.xpath("//ol/li/article"):
                link = item.xpath(".//h3/a")[0]
                rows.append(
                    dict(
                        title=clean(link.get("title")),
                        product_url=urljoin(url, link.get("href")),
                        price=clean(
                            item.xpath('string(.//p[@class="price_color"])')
                        ).removeprefix("£"),
                        stock=clean(
                            item.xpath('string(.//p[contains(@class,"availability")])')
                        ),
                        rating=item.xpath(
                            './/p[contains(@class,"star-rating")]/@class'
                        )[0],
                    )
                )
        else:
            for item in root.xpath('//div[@itemtype and contains(@class,"quote")]'):
                rows.append(
                    dict(
                        quote=clean(item.xpath('string(.//*[@itemprop="text"])')),
                        author=clean(item.xpath('string(.//*[@itemprop="author"])')),
                        profile=urljoin(
                            url,
                            item.xpath('.//a[starts-with(@href,"/author/")]/@href')[0],
                        ),
                    )
                )
        info["records"] = len(rows) - count
        assert info["records"] > 0 and all(all(row.values()) for row in rows)
        print(target, info, flush=True)
        pages.append(info)
        nxt = root.xpath('//ul[@class="pager"]/li[@class="next"]/a/@href')
        url = urljoin(url, nxt[0]) if nxt else None
        if url:
            time.sleep(2)
    assert not url
    data[target] = dict(pages=pages, records=rows)
for target, url in [
    (
        "book",
        "https://books.toscrape.com/catalogue/a-light-in-the-attic_1000/index.html",
    ),
    ("einstein", "https://quotes.toscrape.com/author/Albert-Einstein/"),
    ("home", "https://quotes.toscrape.com/"),
]:
    root, info = get(url)
    if target == "book":
        info["facts"] = {
            clean(t.xpath("string(th)")): clean(t.xpath("string(td)"))
            for t in root.xpath("//table/tr")
        }
    elif target == "einstein":
        info["facts"] = [
            clean(root.xpath('string(//*[@class="author-born-' + s + '"])'))
            for s in ["date", "location"]
        ]
    else:
        info["link"] = root.xpath('//a[contains(@href,"Einstein")]/@href')[0]
    print(info, flush=True)
    info["content"] = clean(root.xpath("string(//body)"))
    data[target] = info
    time.sleep(2)
Path("source" + sys.argv[1] + ".json").write_text(
    json.dumps(data, ensure_ascii=False, indent=2)
)
