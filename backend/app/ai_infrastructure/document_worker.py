"""Bounded structural extraction in isolated Python; no macros or formulas."""
import csv
import io
import json
import re
import sys
import zipfile
from html.parser import HTMLParser
from xml.etree import ElementTree as ET

MAX_INPUT, MAX_TEXT, MAX_OUTPUT, MAX_XML = 8000000, 180000, 1100000, 8000000


def restrict():
    if sys.platform.startswith('linux'):
        import resource
        resource.setrlimit(resource.RLIMIT_AS, (512*1024**2, 512*1024**2))
        resource.setrlimit(resource.RLIMIT_CPU, (8, 9))
        resource.setrlimit(resource.RLIMIT_CORE, (0, 0))
        resource.setrlimit(resource.RLIMIT_NOFILE, (64, 64))


def xml(data):
    if len(data) > MAX_XML or re.search(br'<!\s*(?:DOCTYPE|ENTITY)', data, re.I):
        raise ValueError('External entities and DTDs are forbidden')
    return ET.fromstring(data)


def tag(element):
    return element.tag.rsplit('}', 1)[-1]


def text(element):
    return ' '.join(node.text or '' for node in element.iter() if tag(node) in {'t', 'v'})


class HTML(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.values, self.blocked = [], 0

    def handle_starttag(self, name, attrs):
        if name in {'script', 'style', 'noscript', 'iframe', 'object'}:
            self.blocked += 1
        if not self.blocked and name in {'p', 'tr', 'h1', 'h2', 'h3', 'section', 'div', 'li', 'br'}:
            self.values.append('\n')
        if name in {'td', 'th'} and not self.blocked:
            self.values.append(' | ')

    def handle_endtag(self, name):
        if name in {'script', 'style', 'noscript', 'iframe', 'object'} and self.blocked:
            self.blocked -= 1

    def handle_data(self, value):
        if not self.blocked:
            self.values.append(value)


def parse(body, suffix):
    if not body or len(body) > MAX_INPUT:
        raise ValueError('Empty or oversized document')
    pages, truncated = [], False
    if suffix in {'docx', 'xlsx', 'pptx'}:
        if not body.startswith(b'PK'):
            raise ValueError('Office signature mismatch')
        with zipfile.ZipFile(io.BytesIO(body)) as archive:
            infos = archive.infolist()
            if (len(infos) > 2048 or sum(i.file_size for i in infos) > 30000000
                    or any(i.flag_bits & 1 or i.file_size > MAX_XML
                           or i.file_size > 100*max(1, i.compress_size) for i in infos)
                    or any('..' in i.filename.split('/') or i.filename.startswith('/')
                           or re.search(r'(?i)vbaProject|activeX|embeddings/', i.filename) for i in infos)):
                raise ValueError('Unsafe archive or expansion limit')
            def part(name):
                return xml(archive.read(name))
            if suffix == 'docx':
                root = part('word/document.xml')
                values = [text(node) for node in root.iter() if tag(node) == 'p']
                tables = []
                for table_number, table in enumerate((n for n in root.iter() if tag(n) == 'tbl'), 1):
                    for number, row in enumerate((n for n in table if tag(n) == 'tr'), 1):
                        cells = [text(cell) for cell in row if tag(cell) == 'tc']
                        if len(tables) >= 100 or len(cells) > 24 or any(len(c) > 1000 for c in cells):
                            truncated = True
                            continue
                        tables.append({'table': table_number, 'row': str(number), 'cells': cells})
                pages = [{'page': 1, 'text': '\n'.join(values), 'tables': tables}]
            elif suffix == 'pptx':
                names = sorted((i.filename for i in infos if re.fullmatch(r'ppt/slides/slide\d+\.xml', i.filename)),
                               key=lambda n: int(re.search(r'slide(\d+)', n).group(1)))
                for number, name in enumerate(names[:40], 1):
                    root = part(name)
                    pages.append({'page': number, 'text': '\n'.join(text(n) for n in root.iter() if tag(n) == 'p'), 'tables': []})
                truncated = len(names) > 40
            else:
                strings = []
                if 'xl/sharedStrings.xml' in archive.namelist():
                    strings = [text(n) for n in part('xl/sharedStrings.xml') if tag(n) == 'si']
                names = sorted(i.filename for i in infos if re.fullmatch(r'xl/worksheets/sheet\d+\.xml', i.filename))
                for number, name in enumerate(names[:40], 1):
                    rows, records = [], []
                    for row in (n for n in part(name).iter() if tag(n) == 'row'):
                        cells = []
                        for cell in list(row)[:24]:
                            if any(tag(n) == 'f' for n in cell):
                                cells.append('[formula not evaluated]')
                                continue
                            value = text(cell)
                            if cell.get('t') == 's':
                                index = int(value)
                                value = strings[index] if 0 <= index < len(strings) else ''
                            cells.append(cell.get('r', '')+': '+value)
                        truncated |= len(cells) < len(row)
                        if len(rows) >= 2000:
                            truncated = True
                            break
                        rows.append(' | '.join(cells))
                        if len(records) < 100 and all(len(c) <= 1000 for c in cells):
                            records.append({'row': row.get('r', str(len(rows))), 'cells': cells})
                    pages.append({'page': number, 'text': '\n'.join(rows), 'tables': records})
                truncated |= len(names) > 40
    elif suffix in {'png', 'jpg', 'jpeg', 'webp', 'tif', 'tiff'}:
        from PIL import Image
        Image.MAX_IMAGE_PIXELS = 20000000
        with Image.open(io.BytesIO(body)) as picture:
            picture.verify()
        raise ValueError('OCR adapter required for images')
    else:
        value = body.decode('utf-8-sig', errors='strict')
        tables = []
        if '\x00' in value:
            raise ValueError('Binary input is not plain text')
        if suffix == 'json':
            value = json.dumps(json.loads(value), ensure_ascii=False, indent=2, allow_nan=False)
        elif suffix == 'xml':
            root = xml(body)
            value = '\n'.join(f'{tag(n)}: {n.text.strip()}' for n in root.iter() if n.text and n.text.strip())
        elif suffix in {'html', 'htm'}:
            parser = HTML()
            parser.feed(value)
            value = ''.join(parser.values)
        elif suffix == 'csv':
            lines = []
            for number, cells in enumerate(csv.reader(io.StringIO(value)), 1):
                if number > 2000:
                    truncated = True
                    break
                if len(cells) > 24 or any(len(c) > 4000 for c in cells):
                    raise ValueError('CSV row exceeds limit')
                lines.append(f'Row {number}: '+' | '.join(cells))
                if number <= 100:
                    tables.append({'row': str(number), 'cells': cells})
            value = '\n'.join(lines)
        elif suffix not in {'txt', 'md', 'markdown'}:
            raise ValueError('Unsupported document type')
        pages = [{'page': 1, 'text': value, 'tables': tables}]
    remaining = MAX_TEXT
    for page in pages:
        limit = min(12000, remaining)
        truncated |= len(page['text']) > limit
        page['text'] = page['text'][:limit]
        remaining -= len(page['text'])
        truncated |= remaining == 0
    if not any(page['text'].strip() for page in pages):
        raise ValueError('No extractable text; OCR may be required')
    return {'pages': pages, 'page_count': len(pages), 'truncated': truncated,
            'location_kind': 'slide' if suffix == 'pptx' else 'sheet' if suffix == 'xlsx' else 'logical_section',
            'extractor': 'adbot-structural-v1'}


def main():
    try:
        restrict()
        result = parse(sys.stdin.buffer.read(MAX_INPUT+1), sys.argv[1])
        data = json.dumps(result, ensure_ascii=True, allow_nan=False).encode()
        if len(data) > MAX_OUTPUT:
            return 1
        sys.stdout.buffer.write(data)
        return 0
    except Exception:
        return 1


if __name__ == '__main__':
    sys.exit(main())
