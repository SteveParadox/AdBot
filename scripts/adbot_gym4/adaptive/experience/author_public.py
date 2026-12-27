"""Create the public commissioning cohorts only. Keep the host annotations out of every application call."""

import argparse
import hashlib
import json
import random
import decimal
import collections
from datetime import datetime, timezone, timedelta
from pathlib import Path

NAMES = ("acquisition", "calibration", "validation", "query", "shift")
VIEWS = {"support": ("acquisition", "calibration", "validation"), "query": ("query",), "shift": ("shift",)}
FULL = (14, 3, 3, 25, 10)
SMOKE = (2, 1, 1, 2, 1)


def parts(s):
    return tuple(t.strip() for t in s.split("|") if t.strip())


def req(fragment, field, operator, target, unit, alternatives, high, low):
    if operator == "in":
        target = list(parts(target))
    assert operator in {"eq", "ne", "in", "ge", "gt", "le", "lt"}
    assert len(parts(high)) == len(parts(low)) == 4
    assert len(parts(alternatives)) in {0, 3, 4, 5}
    return (
        dict(request=fragment, field=field, operator=operator, target=target, unit=unit),
        parts(alternatives),
        parts(high),
        parts(low),
    )


def cohort(domain, objective, topics, *rules):
    assert len(parts(topics)) == 4
    assert all(objective.count(c["request"]) == 1 for c, _, _, _ in rules), domain
    assert len(set(c["field"] for c, *_ in rules)) == len(rules)
    return domain, objective, parts(topics), rules


def development(split):
    if split == "smoke":
        return [
            cohort(
                "optical printing",
                "Find print houses using cotton paper that can bind at least 32 sheets per volume.",
                "cotton paper catalogue|hand folding|binding tables|subscriber edition",
                req(
                    "using cotton paper",
                    "paper stock",
                    "eq",
                    "cotton",
                    "",
                    "linen|wood pulp|recycled rayon",
                    "tactile|fibrous|deckle|archival",
                    "glossy|digital|laminated|throwaway",
                ),
                req(
                    "at least 32 sheets per volume",
                    "binding capacity",
                    "ge",
                    "32",
                    "sheets",
                    "",
                    "omnibus|folio|section|ledger",
                    "brochure|pamphlet|leaflet|ticket",
                ),
            ),
            cohort(
                "microcinemas",
                "List screening rooms with magnetic sound and at least 55 seats.",
                "magnetic sound check|screening program|seating map|volunteer week",
                req(
                    "with magnetic sound",
                    "sound track",
                    "eq",
                    "magnetic",
                    "",
                    "optical|digital|silent",
                    "reel|splicer|tape|analogue",
                    "server|streaming|disc|caption",
                ),
                req(
                    "at least 55 seats",
                    "capacity",
                    "ge",
                    "55",
                    "seats",
                    "",
                    "balcony|auditorium|vestibule|pit",
                    "loft|annex|salon|booth",
                ),
            ),
            cohort(
                "soil mixes",
                "Show blends sold in sacks under 18 kg which contain no perlite.",
                "sample sack|perlite index|potting guide|freight notes",
                req(
                    "under 18 kg",
                    "sack mass",
                    "lt",
                    "18",
                    "kg",
                    "",
                    "windowsill|planter|indoor|balcony",
                    "orchard|tractor|bulk|nursery",
                ),
                req(
                    "contain no perlite",
                    "perlite",
                    "eq",
                    "absent",
                    "",
                    "trace|present|included",
                    "coir|grain|bark|pumice",
                    "air|volcanic|drainage|lightweight",
                ),
            ),
            cohort(
                "tour audio",
                "Collect audio tours shorter than 40 minutes with no narration in French.",
                "French introductions|garden walk|accessible route|tour length",
                req(
                    "shorter than 40 minutes",
                    "duration",
                    "lt",
                    "40",
                    "min",
                    "",
                    "stroll|express|intro|teaser",
                    "exploration|immersion|suite|journey",
                ),
                req(
                    "no narration in French",
                    "French narration",
                    "eq",
                    "absent",
                    "",
                    "partial|full|optional",
                    "local|audio|mono|guide",
                    "tourism|international|dub|overseas",
                ),
            ),
        ]
    if split == "phase5":
        return [
            cohort(
                "sewing supplies",
                "List thread spools that are silk and longer than 140 metres.",
                "silk reference samples|replacement spools|length chart|dye lots",
                req(
                    "are silk",
                    "fibre",
                    "eq",
                    "silk",
                    "",
                    "nylon|cotton|wool",
                    "reeled|filament|cocoon|lustre",
                    "stretch|staple|fleece|combed",
                ),
                req(
                    "longer than 140 metres",
                    "usable length",
                    "gt",
                    "140",
                    "m",
                    "",
                    "wholesale|loom|factory|uniform",
                    "sampler|detail|hobby|kit",
                ),
            ),
            cohort(
                "directional signage",
                "Identify signs made of enamel measuring over 200 millimetres in width.",
                "enamel care|layout concepts|building edge|access lane",
                req(
                    "made of enamel",
                    "surface",
                    "eq",
                    "enamel",
                    "",
                    "composite|vinyl|metal foil",
                    "firing|kiln|vitreous|glaze",
                    "adhesive|overlay|foil|ink",
                ),
                req(
                    "over 200 millimetres in width",
                    "width",
                    "gt",
                    "200",
                    "mm",
                    "",
                    "exterior|avenue|parking|terminus",
                    "cubicle|locker|desk|door",
                ),
            ),
            cohort(
                "fishing nets",
                "Locate nylon or hemp nets with a mesh size no greater than 20 mm, excluding dyed nets.",
                "dye sample swatch|mesh inspection|hemp and nylon samples|waterside fittings",
                req(
                    "nylon or hemp",
                    "fibre",
                    "in",
                    "nylon|hemp",
                    "",
                    "cotton|flax|polypropylene",
                    "rope|herring|tackle|coastal",
                    "line|basket|reeds|shore",
                ),
                req(
                    "no greater than 20 mm",
                    "opening",
                    "le",
                    "20",
                    "mm",
                    "",
                    "fry|shrimp|minnow|fines",
                    "haul|trawl|tuna|shark",
                ),
                req(
                    "excluding dyed nets",
                    "dye",
                    "ne",
                    "dyed",
                    "",
                    "bleached|raw|clear",
                    "natural|low-impact|plain|traditional",
                    "visibility|colour|camouflage|pattern",
                ),
            ),
            cohort(
                "library bags",
                "Find bags of canvas or jute that cost at most 15 credits and have no internal zip.",
                "canvas or jute history|inner zip fitting|credits schedule|size options",
                req(
                    "canvas or jute",
                    "body",
                    "in",
                    "canvas|jute",
                    "",
                    "plastic|leather|satin",
                    "mill|rustic|loom|grain",
                    "formal|shiny|luxury|tech",
                ),
                req(
                    "at most 15 credits",
                    "unit price",
                    "le",
                    "15",
                    "credits",
                    "",
                    "student|community|standard|bulk",
                    "bespoke|special|advanced|executive",
                ),
                req(
                    "no internal zip",
                    "inner closure",
                    "ne",
                    "zip",
                    "",
                    "snap|loop|open",
                    "soft|easy|flexible|wash",
                    "travel|luggage|security|fitted",
                ),
            ),
        ]
    if split == "phase6":
        return [
            cohort(
                "heritage recipes",
                "Which recipe cards make six or more servings and include a trial date?",
                "trial date labels|serving sizes|recipe project|family set",
                req(
                    "six or more servings",
                    "yield",
                    "ge",
                    "6",
                    "servings",
                    "",
                    "banquet|family|festive|gathering",
                    "cup|portable|single|private",
                ),
                req(
                    "include a trial date",
                    "trial date",
                    "eq",
                    "recorded",
                    "",
                    "absent|undated|no date entered",
                    "archivist|fieldwork|notebook|ledger",
                    "recollection|draft|oral|index",
                ),
            ),
            cohort(
                "woodwind reeds",
                "Show reed lots containing at least eight pieces, each lot marked with its maker.",
                "maker portraits|lot inspection|counted boxes|shipment summary",
                req(
                    "at least eight pieces",
                    "pieces",
                    "ge",
                    "8",
                    "pieces",
                    "",
                    "classroom|orchestra|supply|dealer",
                    "sampler|solo|recital|practice",
                ),
                req(
                    "marked with its maker",
                    "maker mark",
                    "eq",
                    "recorded",
                    "",
                    "absent|blank|erased",
                    "signature|craft|lineage|tradition",
                    "economy|trial|replacement|plain",
                ),
            ),
            cohort(
                "training playgrounds",
                "Find sites costing under 50 credits per hour with a sandpit and a shade canopy.",
                "hourly rate table|sandpit assembly|shade canopy quote|play inspection",
                req(
                    "under 50 credits per hour",
                    "hourly total",
                    "lt",
                    "50",
                    "credits/h",
                    "",
                    "public|club|sponsor|common",
                    "private|exclusive|executive|invite",
                ),
                req(
                    "with a sandpit",
                    "sandpit",
                    "eq",
                    "present",
                    "",
                    "absent|removed|planned",
                    "grain|pail|toddler|shovel",
                    "pavement|sports|rubber|track",
                ),
                req(
                    "a shade canopy",
                    "shade canopy",
                    "eq",
                    "present",
                    "",
                    "absent|removed|planned",
                    "fabric|sail|sun|shelter",
                    "open|sky|natural|wind",
                ),
            ),
            cohort(
                "mobile audio recorders",
                "List recorders weighing less than 420 grams with stereo input and onboard storage.",
                "stereo input notes|storage options|weight class|field kit",
                req(
                    "less than 420 grams",
                    "mass",
                    "lt",
                    "420",
                    "g",
                    "",
                    "portable|pocket|miniature|clip",
                    "desktop|rack|studio|console",
                ),
                req(
                    "stereo input",
                    "audio input",
                    "eq",
                    "stereo",
                    "",
                    "mono|absent|output only",
                    "pair|dual|channel|microphone",
                    "memo|voice|speech|playback",
                ),
                req(
                    "onboard storage",
                    "onboard storage",
                    "eq",
                    "present",
                    "",
                    "absent|external|optional",
                    "memory|playback|archive|offline",
                    "stream|network|receiver|host",
                ),
            ),
        ]
    raise ValueError(split)


VOC = dict(
    smoke=(
        "Page|File|List|Reference|Display|Cross-index|Review",
        "group study|staff notes|winter file|poster show|annual set|spring edition|internal copy",
    ),
    phase5=(
        "Field record|Projection|Legacy index|Notebook|Exhibit|Report|Backlist|Gifts|Work order|Exchange|Travel set|Distribution|Postcard|Edition",
        "trade visitor|furniture room|summer work|contract log|city exhibition|network day|sample collection|launch party",
    ),
    phase6=(
        "Local history|Print edition|Yearbook|Newsletter|Cards|Study group|Station log|Award|Retrospective|Feature|Booklet|Program|Short read|Press file",
        "theme catalog|recording booth|office visit|taster day|donor roundup|reader followup|open house|special sale",
    ),
)


def page_development(split, style, name, place, topic, cues, ref, year, origin):
    nouns, frames = map(parts, VOC[split])
    head = nouns[style % len(nouns)]
    tag = frames[style // len(nouns)]
    if split == "smoke":
        return f"{head} {ref} — {name}. Notes on {topic} ({year}) in a {tag}. Shelf terms include {cues}."
    if split == "phase5":
        return f"{name}, {head.lower()} {ref} ({place}). Prior {tag} • {year} • {topic}. See also {cues} at {origin}."
    return f"{head} at {origin}, {name}. From a {tag} in {year}. Archive links for {topic} and index tags {cues}. Catalog {ref} • {place}."


SPELLINGS = """ab ad al am an ar as at au av aw ax be bo bu by ca ce co cu cy da de do dr du ea ed ef el em en er es et ev ex fa fe fi fo ga ge gi go gu ha he hi ho ia ib ic id ie il im in ir is iv ja je jo ju ka ke ko ky la le li lo lu ly ma me mi mo na ne ni no nu ny oa od ol on or os ou ov pa pe pi po pr pu ra re ri ro ru ry sa se si so su ta te ti to tu ua ub ul um un ur us ve vi vo wa we wi wo xe ya ye za ze zo""".split()
SUFFIXES = """ale alla ar aton ath berg bo bourne bridge brook burg by card dale den el en ette field ford gate glen ham hill ia il ing io land lea ley lo mead mill mont moor ne nett on or ore ot pool port ridge row sea son stead stone ton vale van ville way west wick wood worth yard""".split()


def name(r):
    return (r.choice(SPELLINGS) + r.choice(SPELLINGS) + r.choice(SUFFIXES)).title()


def stable_id(r):
    return f"{r.getrandbits(80):020x}"


def canonical(value):
    return json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False, allow_nan=False).encode()


def stamp(value):
    return hashlib.sha256(canonical(value)).hexdigest()


def iso(day, hour, seconds=0):
    return (
        (datetime(2026, 10, day, hour, tzinfo=timezone.utc) + timedelta(seconds=seconds))
        .isoformat()
        .replace("+00:00", "Z")
    )


def compare(op, value, target):
    if value is None:
        return "unknown"
    if op in ("ge", "gt", "le", "lt"):
        a, b = map(decimal.Decimal, (value, target))
        ok = {"ge": a >= b, "gt": a > b, "le": a <= b, "lt": a < b}[op]
    elif op == "in":
        ok = value in target
    elif op == "ne":
        ok = value != target
    else:
        assert op == "eq"
        ok = value == target
    return "supported" if ok else "contradicted"


def state(spec, alts, wanted, r):
    op, t = spec["operator"], spec["target"]
    if op in ("lt", "le", "gt", "ge"):
        k = int(t)
        sign = 1 if (op in ("gt", "ge")) == wanted else -1
        include_edge = (op in ("ge", "le")) == wanted
        offset = r.randint(1, max(1, k // 2))
        if include_edge and r.random() < 0.35:
            offset = 0
        return str(k + sign * offset)
    if op == "in":
        return r.choice(t if wanted else alts)
    return t if (op == "eq") == wanted else r.choice(alts)


def passage(r, addr, entity, text, at):
    return dict(id=stable_id(r), source=addr, subject=entity, text=text, observed_at=at)


def packet(r, split, idx, c, group, origin, place, domain, topic_lex, rules, style, seq, used):
    part = NAMES[idx]
    day = 1 + idx
    entity = name(r) + " " + name(r)
    while entity.casefold() in used:
        entity = name(r) + " " + name(r)
    used.add(entity.casefold())
    record_id = stable_id(r)
    tag = stable_id(r)
    at = iso(day, 9, seq)
    depth = len(rules)
    # Prior on the summary's descriptors. Every descriptor is compatible with either actual result.
    base = {2: 0.57, 3: 0.64, 4: 0.53}[depth]
    origins = [r.random() < base for _ in rules]
    cues = [r.choice(high if bit else low) for bit, (_, _, high, low) in zip(origins, rules)]
    # The index may also contain an incidental related heading, independent of the submitted state.
    if r.random() < 0.3:
        _, _, hi, lo = r.choice(rules)
        cues.append(r.choice(hi + lo))
    cues = list(dict.fromkeys(cues))
    r.shuffle(cues)
    topic_index = r.randrange(len(topic_lex))
    topic = topic_lex[topic_index]
    formatter = page_development
    text = formatter(split, style, entity, place, topic, ", ".join(cues), tag[:6], r.randint(1995, 2023), origin)
    base_url = f"https://{group}.invalid"
    summary = passage(r, base_url + "/i/" + tag, entity, text, at)
    inp = dict(id=record_id, group=group, entity=entity, observed_at=at, partition=part, passages=[summary])
    # Independently sampled registry state follows the summary. It may contradict every index cue.
    submitted = iso(day, 12)
    verified = iso(day, 13)
    flips = (0.14, 0.21, 0.12, 0.17)[c % 4] if idx < 4 else (0.67, 0.72, 0.50, 0.59)[c % 4]
    decisions = [b != (r.random() < flips) for b in origins]
    missing = 0.23 if idx >= 3 else 0
    fields = []
    basis = []
    for (rule, alts, *_), decision in zip(rules, decisions):
        value = state(rule, alts, decision, r) if r.random() >= missing else None
        fields.append(dict(field=rule["field"], unit=rule["unit"], value=value))
        verdict = compare(rule["operator"], value, rule["target"])
        assert value is None or (verdict == "supported") == decision
        basis.append({k: v for k, v in rule.items() if k != "request"} | dict(value=value, verdict=verdict))
    r.shuffle(fields)
    observables = dict(subject=entity, revision=stable_id(r), observed_at=submitted, facts=fields)
    record = passage(r, base_url + "/r/" + tag, entity, canonical(observables).decode(), submitted)
    rel = collections.Counter(x["verdict"] for x in basis)
    label = "nonmatch" if rel["contradicted"] else ("unknown" if rel["unknown"] else "match")
    flags = []
    if rel["contradicted"] == 1 and not rel["unknown"]:
        flags.append("one_miss")
    if label == "nonmatch" and all(origins):
        flags.append("false_friend")
    if label == "match" and not any(origins):
        flags.append("hidden_positive")
    if label == "unknown":
        flags.append("incomplete")
    if idx == 4:
        flags.append("shift")
    key = dict(
        id=record_id,
        group=group,
        observed_at=at,
        partition=part,
        label=label,
        verified_at=verified,
        evidence=[record],
        basis=basis,
        flags=flags,
        provenance="synthetic-registry-v1",
    )
    return inp, key


def prepare(split, cohorts, r, used):
    size = SMOKE if split == "smoke" else FULL
    assert len(cohorts) % 4 == 0
    ids = [stable_id(r) for _ in cohorts]
    result = {}
    for c, (domain, objective, topics, rules) in enumerate(cohorts):
        hdr = dict(id=ids[c], objective=objective, prior=ids[c ^ 1], irrelevant=ids[(c + 2) % len(ids)])
        verify = dict(id=hdr["id"], domain=domain, requirements=[item[0] for item in rules])
        pairs = []
        for idx, count in enumerate(size):
            for g in range(count):
                style = sum(size[:idx]) + g
                group = stable_id(r)
                origin = name(r)
                place = name(r)
                for i in range(8):
                    obs, key = packet(
                        r, split, idx, c, group, origin, place, domain, topics, rules, style, 8 * g + i, used
                    )
                    key["receipt"] = stamp([hdr["id"], objective, obs, key["evidence"], key["verified_at"]])
                    pairs.append((obs, key))
        for view, partitions in VIEWS.items():
            for index, form, meta in ((0, "inputs", hdr), (1, "keys", verify)):
                results = [pair[index] for pair in pairs if pair[index]["partition"] in partitions]
                result.setdefault(view + "." + form + ".jsonl", []).append(meta | dict(records=results))
    return {k: b"".join(canonical(row) + b"\n" for row in lines) for k, lines in result.items()}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory", type=Path)
    args = parser.parse_args()
    rng = random.Random(700419)
    used = set()
    for split in ("smoke", "phase5", "phase6"):
        files = prepare(split, development(split), rng, used)
        root = args.directory / split
        root.mkdir(parents=True, exist_ok=True)
        for name, data in files.items():
            with (root / name).open("xb") as output:
                output.write(data)


if __name__ == "__main__":
    main()
