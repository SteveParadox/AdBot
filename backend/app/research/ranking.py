"""Explainable relevance, source signals, and conservative independence groups.

Scores are retrieval heuristics, not probabilities of factual correctness.
No external reputation service or additional model dependency is required.
"""

import hashlib
import math
import re
from collections import Counter
from urllib.parse import unquote, urlsplit

from courlan import extract_domain

from .policy import PublicPolicy, canonical_key

STOP = set("what which where about latest for from with this that those more have find will when were would your best the and of to in is are a an on by how".split())
TOKEN = re.compile(r"[^\W_]+", re.UNICODE)
GOVERNMENT = re.compile(r"(?:^|\.)(?:gov|gouv)(?:\.[a-z]{2})?$")
ACADEMIC = re.compile(r"(?:^|\.)(?:edu|ac)(?:\.[a-z]{2})?$")


def tokens(text):
    return [word for word in TOKEN.findall(str(text).casefold()[:24000])
            if word not in STOP and (len(word) >= 2 or word.isdigit())]


def domain_group(url):
    return extract_domain(url, fast=False, blacklist=None) or urlsplit(url).hostname or ""


def origin_id(url):
    """An identity hint only. Never fetch a link or make it a citation here."""
    try:
        normalized = canonical_key(PublicPolicy().check(url))
        if urlsplit(normalized).path in {"", "/"}:
            return None
    except (ValueError, AttributeError, TypeError):
        return None
    return hashlib.sha256(normalized.encode()).hexdigest()


def source_signals(url, metadata=None, technical=False):
    """Only observable signals. A self-declared publisher is not verified identity."""
    metadata = metadata or {}
    parsed = urlsplit(url)
    host = (parsed.hostname or "").lower()
    path = unquote(parsed.path).casefold()
    signals = []
    score = 0.0
    role = "unclassified"
    if GOVERNMENT.search(host):
        signals.append("government namespace")
        role, score = "government_namespace", 0.12
    elif ACADEMIC.search(host):
        signals.append("academic namespace")
        role, score = "academic_namespace", 0.09
    elif technical and (host.startswith("docs.") or re.search(r"/(?:docs|documentation|reference)(?:/|$)", path)):
        signals.append("documentation path or hostname")
        role, score = "documentation_candidate", 0.06
    elif technical and host == "github.com":
        signals.append("repository hosting platform")
        role, score = "repository_candidate", 0.04
    if metadata.get("author"):
        signals.append("publisher-declared byline")
        score += 0.015
    if metadata.get("published_date_observed"):
        signals.append("publisher-declared publication date")
        score += 0.015
    if metadata.get("document_type") == "pdf":
        signals.append("document with page provenance")
    if metadata.get("extraction_truncated"):
        signals.append("incomplete extraction")
        score -= 0.03
    if metadata.get("sponsored_marker"):
        signals.append("publisher-declared commercial content")
        score -= 0.12
    return {"role_hint": role, "signals": signals, "ranking_adjustment": round(score, 3),
            "assessment": "heuristic_not_verified"}


def lexical_scores(objective, texts):
    """Bounded BM25-style scoring with query coverage and phrase proximity."""
    query = list(dict.fromkeys(tokens(objective)))[:80]
    documents = [tokens(text) for text in texts]
    if not query or not documents:
        return [0.0] * len(documents)
    counts = [Counter(doc) for doc in documents]
    n = len(documents)
    average = max(1.0, sum(map(len, documents)) / n)
    df = Counter(word for counter in counts for word in query if word in counter)
    weights = {word: math.log(1 + (n - df[word] + .5) / (df[word] + .5)) for word in query}
    total_weight = sum(weights.values()) or 1
    result = []
    for doc, counter in zip(documents, counts):
        normalizer = 1.2 * (.25 + .75 * len(doc) / average)
        bm = sum(weights[w] * counter[w] * 2.2 / (counter[w] + normalizer)
                 for w in query if counter[w]) / (2.2 * total_weight)
        coverage = sum(weights[w] for w in query if counter[w]) / total_weight
        bigrams = set(zip(doc, doc[1:]))
        pairs = list(zip(query, query[1:]))
        proximity = sum(pair in bigrams for pair in pairs) / max(1, len(pairs))
        result.append(.55 * bm + .35 * coverage + .10 * proximity)
    return result


def fingerprint(blocks):
    # Keep numeric tokens and stopwords: changing a statistic or negation
    # must not be mistaken for exact identity. Ignore short shared boilerplate.
    text = " ".join(blocks)[:48000].casefold()
    words = TOKEN.findall(text)[:8000]
    if len(words) < 80:
        return None
    # Deterministic bounded shingle sketches are also safe to checkpoint:
    # no raw document text needs to be persisted for duplicate detection.
    shingles = frozenset(sorted({
        hashlib.sha256(" ".join(words[i:i + 5]).encode()).hexdigest()[:16]
        for i in range(len(words) - 4)
    })[:1024])
    if len(shingles) < 40:
        return None
    return shingles


def near_copy(left, right):
    if not left or not right:
        return False
    common = len(left & right)
    # Both substantial overlap and coverage of the smaller document are
    # needed. Short quotations and shared topic vocabulary alone do not count.
    return common >= 40 and common / len(left | right) >= .76 and common / min(len(left), len(right)) >= .90


class Independence:
    """Task-local union-find. Same registrable domain or substantial copied text.

    Group names remain stable for ordinary domain groups; merging is transitive.
    Distinct groups are potential independence, not confirmed editorial ownership.
    """

    def __init__(self):
        self.parents = {}
        self.fingerprints = {}
        self.domains = {}

    def root(self, value):
        self.parents.setdefault(value, value)
        while self.parents[value] != value:
            self.parents[value] = self.parents[self.parents[value]]
            value = self.parents[value]
        return value

    def union(self, a, b):
        a, b = self.root(a), self.root(b)
        if a != b:
            first, second = sorted((a, b))
            self.parents[second] = first

    def add(self, source, blocks, *, compare_content=True):
        self._index(source, fingerprint(blocks) if compare_content else None)

    def _index(self, source, current):
        identifier = source["id"]
        domain = domain_group(source["url"])
        self.domains[identifier] = domain
        self.root(domain)
        if current:
            for other, prior in self.fingerprints.items():
                if near_copy(current, prior):
                    self.union(domain, self.domains[other])
            self.fingerprints[identifier] = current

    def rebuild(self, sources):
        # Revisit prior joins and new grouping rules without refetching
        # documents. A saved positive independence label is never authority.
        known, sketches = self.domains, self.fingerprints
        self.domains, self.fingerprints = {}, {}
        for identifier, source in sources.items():
            self._index(source, sketches.get(identifier))
            if identifier in known and known[identifier] != self.domains[identifier]:
                raise ValueError("Research source no longer matches its recorded domain")
        return self.apply(sources)

    def apply(self, sources):
        # Matching bylines and publisher declarations are evidence AGAINST
        # independence only. Recompute from records so recovery behaves the
        # same as uninterrupted ingestion. A generic byline is uninformative.
        origins = {}
        declarations = any(row.get("metadata", {}).get("declared_origin_digest") for row in sources.values())
        for source in sources.values():
            if source["id"] not in self.domains:
                continue
            domain = self.domains[source["id"]]
            # A syndicator's canonical link can only reduce the number of
            # possible origins. It cannot modify the actual address or confer
            # publisher authority. Persist only a digest, never the new URL.
            if declarations:
                declared = source.get("metadata", {}).get("declared_origin_digest")
                for digest in (declared, origin_id(source["url"])):
                    if digest:
                        self.union(domain, origins.setdefault(("canonical", digest), domain))
            for field in ("author", "og:site_name"):
                name = " ".join(TOKEN.findall(source.get("metadata", {}).get(field, "").casefold()))
                if len(name) < 6 or name in {"editor", "news desk", "admin", "staff", "editorial team", "staff writer"}:
                    continue
                key = (field, name)
                self.union(domain, origins.setdefault(key, domain))
        counts = Counter(self.root(domain) for domain in set(self.domains.values()))
        for source in sources.values():
            identifier = source["id"]
            if identifier not in self.domains:
                continue
            domain = self.domains[identifier]
            group = self.root(domain)
            source["independence_group"] = group
            source["independence_assessment"] = {
                "registrable_domain": domain,
                "possible_shared_origin": counts[group] > 1,
                "method": "domain_text_and_declared_origin",
            }
        return sum(bool(row.get("independence_assessment", {}).get("possible_shared_origin"))
                   for row in sources.values())


_REFERENCE = re.compile(r"""https?://[^\s<>"']{1,1024}""", re.I)


def _origin_markers(text):
    words = TOKEN.findall(text.casefold())
    for i in range(max(1, len(words) - 11)):
        span = tuple(words[i:i + 12])
        if span:
            yield ("span", span)
    # A short release with new framing or articles changed has no shared
    # twelve-word shingle. Retain numbers and negation in shorter matches.
    for sentence in re.split(r"(?<=[.!?])\s+", text.casefold()):
        words = TOKEN.findall(sentence)
        # For a short statement require verbatim words including articles.
        # Extra framing around a copied sentence is not new corroboration.
        if 4 <= len(words) <= 11 and len(set(words) - STOP) >= 3:
            yield ("span", tuple(words))
        parts = tuple(word for word in words if word not in {"a", "an", "the"})
        if 7 <= len(parts) <= 32 and len(set(parts) - STOP) >= 4:
            yield ("sentence", parts)
    # A reused non-root source link is counterevidence to independence.
    # Never follow or expose an embedded link as a verified citation.
    for index, match in enumerate(_REFERENCE.finditer(text)):
        if index >= 8:
            break
        if digest := origin_id(match.group().rstrip(").,;!?]")):
            yield ("reference", digest)


def supporting_lineages(ids, evidence, sources):
    """Map observations to potential origins, including syndicated excerpts.

    A shared 12-word span survives a changed introduction or footer. A
    shorter verbatim passage cannot establish independent confirmation
    either. Exclude structured offers, where identical fields are expected.
    """
    union = Independence()
    groups, seen, documents = {}, {}, {}
    referenced = False
    for identifier in ids:
        row = evidence[identifier]
        source = sources[row["source_id"]]
        group = source["independence_group"]
        groups[identifier] = group
        if row.get("kind") == "structured" and '"cells"' not in row["quote"]:
            continue
        documents[row["source_id"]] = group
        for marker in _origin_markers(row["quote"]):
            referenced |= marker[0] == "reference"
            union.union(group, seen.setdefault(marker, group))
    # Only cited URLs can connect a source's own address to a passage.
    # Avoid repeating URL validation on every witness of a link-free claim.
    if referenced:
        for source_id, group in documents.items():
            if digest := origin_id(sources[source_id].get("url")):
                union.union(group, seen.setdefault(("reference", digest), group))
    return {identifier: union.root(group) for identifier, group in groups.items()}


def supporting_groups(ids, evidence, sources):
    return set(supporting_lineages(ids, evidence, sources).values())
