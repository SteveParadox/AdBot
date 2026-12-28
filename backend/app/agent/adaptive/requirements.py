"""Compile the original instruction to an inspectable, closed evidence contract."""

from __future__ import annotations

from collections import defaultdict

from .language import (
    AUXILIARY,
    COMMA,
    CONDITIONAL,
    DETERMINER,
    LOCATION,
    NEGATIVE,
    RELATIVE,
    TIME,
    UNIVERSAL,
    boundary,
    choices,
    conjunctions,
    independent,
    is_negative,
    negative_word,
    omit,
    operands,
    possible_prohibition,
    predicative,
    prefix,
    segments,
    soft,
    tags,
    tokenize,
)
from .logic import Evaluator, Node, Parent, Problem, fingerprint
from .quantities import bounds, cardinal, interval


def _nominal_group(words):
    """Parallel unembedded noun phrases can share an action."""
    return bool(words) and all(
        w.value in DETERMINER | {"neither", "either", "no", "any"}
        or tags(w.value)[:1] in (["JJ"], ["NN"], ["NNS"], ["NNP"])
        for w in words[:-1]
    )


class Compiler:
    def __init__(self, instruction, criteria, parent):
        if (
            not isinstance(instruction, str)
            or len(instruction) > 4000
            or not instruction.strip()
            or len(criteria) > 20
            or any(not isinstance(c, str) or not c.strip() or len(c) > 4000 for c in criteria)
        ):
            raise ValueError("Unusable or unbounded request")
        self.documents = (instruction, *criteria)
        self.parent = parent
        self.nodes = []
        self.mandatory = []
        self.issues = []
        self.minimum = None
        self.maximum = None
        self.exhaustive = False
        self.source = 0

    def note(self, code, node=None, question=""):
        issue = Problem(code=code, node=node, ask=question)
        if issue not in self.issues:
            if len(self.issues) >= 32:
                raise ValueError("Split this objective before resolving more uncertainties")
            self.issues.append(issue)

    def add(self, words, role, kind, *, op="atom", children=(), origin="explicit"):
        if not words or len(self.nodes) >= 127:
            raise ValueError("Missing requirement or too many clauses")
        start, end = words[0].start, words[-1].end
        text = self.documents[self.source][start:end]
        atom = op == "atom" and role in {"mandatory", "operand"}
        measures = bounds(text, start) if atom else ()
        negative = is_negative(words) if atom else False
        if negative and kind not in ("target", "time", "location"):
            kind = "exclusion"
        elif measures and kind == "property":
            kind = "measure"
        node = Node(
            source=self.source,
            start=start,
            end=end,
            text=text,
            kind=kind,
            role=role,
            op=op,
            negative=negative,
            bounds=measures,
            children=tuple(children),
            origin=origin,
        )
        i = len(self.nodes)
        self.nodes.append(node)
        if any(b.unit in {"$", "¥", "£"} for b in measures):
            self.note("currency", i, "Which currency code applies to this amount?")
        if role == "mandatory":
            if len(self.mandatory) >= 32:
                raise ValueError("At most 32 top-level requirements are supported")
            self.mandatory.append(i)
        return i

    def issue(self, words, text):
        node = self.add(words, "unresolved", "unclear", origin="hypothesis")
        self.note("scope", node, text + " “" + self.nodes[node].text[:170] + "”")

    def logic(self, words, kind="property", role="mandatory", depth=1):
        if not words or depth > 7:
            raise ValueError("Missing operand or too many dependencies")
        outer = words
        while (
            words[0].value == "(" and words[-1].value == ")" and not list(independent(words, {w.value for w in words}))
        ):
            words = words[1:-1]
            if not words:
                raise ValueError("Empty logical group")
        branch, parts, chosen = None, [], kind
        values = [w.value for w in words]
        conditions = list(independent(words, CONDITIONAL))
        alternatives = list(choices(words))
        conjunction = list(conjunctions(words))
        if kind == "target" and alternatives and not conjunction:
            # An attributive disjunction may share a noun (and vice versa).
            # Keep the complete phrase while its attachment is unresolved.
            for i in alternatives:
                if (
                    i
                    and i + 1 < len(words)
                    and (
                        len(words[:i]) != len(words[i + 1 :])
                        or "JJ" in tags(values[i - 1])
                        and "JJ" in tags(values[i + 1])
                    )
                ):
                    self.note("ambiguous_target", None, "Which complete entity name does each alternative refer to?")
                    return self.add(outer, role, kind)
        # A single negated auxiliary can govern a complete coordinated
        # phrase. "not have (X or Y)" is different from "(not X) or Y".
        # A fresh predicate after the connector has its own polarity.
        if alternatives and not conditions and not conjunction and kind == "property":
            for j, word in enumerate(values[: alternatives[0]]):
                if word not in {"have", "has", "be"} or not is_negative(words[:j]):
                    continue
                if not all(w in AUXILIARY or w == "not" or w.endswith("n't") for w in values[:j]):
                    continue
                terms = omit(words[j + 1 :], {"either"})
                if not terms:
                    continue
                parts = list(operands(terms, list(choices(terms))))
                if not all(_nominal_group(term) and term[0].value not in AUXILIARY | NEGATIVE for term in parts):
                    continue
                choices_node = self.logic(terms, kind, "operand", depth + 1)
                return self.add(outer, role, "exclusion", op="not", children=(choices_node,))
        if conditions:
            head = conditions[0]
            branch, chosen = ("unless" if values[head] == "unless" else "if"), "condition"
            if head == 0:
                boundary = next(independent(words, {",", "then"}), None)
                if boundary is None:
                    self.issue(words, "Which part is conditional?")
                    if role == "operand":
                        return self.add(words, role, kind)
                    return
                parts = [words[1:boundary], omit(words[boundary + 1 :], {"then"})]
            elif values[head] == "if" and values[head - 1] == "only":
                parts = [words[: head - 1], words[head + 1 :]]
            else:
                parts = [words[head + 1 :], words[:head]]
        elif values[0] in NEGATIVE and len(words) > 1 and values[1] == "(" and not alternatives and not conjunction:
            branch, parts, chosen = "not", [words[1:]], "exclusion"
        elif (
            alternatives
            and values[0] in {"neither", "no", "without", "except", "excluding"}
            and (
                values[0] == "neither"
                or (
                    values[1] != "("
                    and all(
                        i + 1 < len(words) and values[i + 1] not in NEGATIVE | {"with", "having"} for i in alternatives
                    )
                )
            )
        ):
            choices_node = self.logic(words[1:], kind, "operand", depth + 1)
            return self.add(outer, role, "exclusion", op="not", children=(choices_node,))
        elif alternatives and conjunction:
            self.note(
                "ambiguous_grouping", None, "Which alternatives belong together? Use parentheses around each group."
            )
            branch, parts = "all", list(operands(words, conjunction))
        elif alternatives:
            branch, parts = "any", list(operands(words, alternatives))
        elif conjunction:
            branch, parts = "all", list(operands(words, conjunction))
        if branch:
            if not all(parts) or (len(parts) < 2 and branch != "not"):
                raise ValueError("Every connector needs its operands")
            children = [self.logic(part, kind, "operand", depth + 1) for part in parts]
            return self.add(
                outer,
                role,
                chosen if chosen in {"target", "condition", "exclusion"} else "logic",
                op=branch,
                children=children,
            )
        return self.add(outer, role, chosen)

    def exact_coverage(self, number):
        if not 1 <= number <= 1_000_000:
            raise ValueError("Supply a positive count within the supported range")
        if (self.maximum is not None and self.maximum < number) or (self.minimum is not None and self.minimum > number):
            self.note("count_scope", None, "What total should the listing contain?")
            return
        self.minimum = self.maximum = number

    def count(self, words):
        words = omit(words, {"only"})
        if not words:
            raise ValueError("Missing quantified entity")
        if words[0].value in UNIVERSAL:
            self.exhaustive = True
            self.add(words[:1], "coverage", "quantity")
            if words[0].value == "both":
                if any(w.value == "and" for w in words[1 : 1 + boundary(words[1:])]):
                    self.note("group_count", None, "Does both mean two items or two groups?")
                else:
                    self.exact_coverage(2)
            elif words[0].value == "all" and len(words) > 2 and cardinal(words[1].value) is not None:
                self.add(words[1:2], "coverage", "quantity")
                if words[2].value in {"-", "–", "or", "to"} or len(words[1].value) == 4 and words[1].value.isdigit():
                    self.note("ambiguous_count", None, "Is this a quantity or a modifier of the target?")
                else:
                    self.exact_coverage(cardinal(words[1].value))
                return words[2:]
            if len(words) > 3 and words[1].value == "list" and words[2].value == "of":
                self.add(words[1:3], "intent", "request")
                return words[3:]
            return words[1:]
        values = [x.value for x in words]
        if values[:2] in (["at", "least"], ["at", "most"], ["up", "to"]):
            lead = 2
        elif values[0] == "between":
            lead = 1
        else:
            lead = int(values[0] == "exactly")
        amount = cardinal(words[lead].value) if len(words) > lead + 1 else None
        if amount is not None:
            if amount == 0 or amount > 1_000_000:
                raise ValueError("Supply a positive count within the supported range")
            if not lead and len(values[0]) == 4 and values[0].isdigit():
                self.note("ambiguous_count", None, "Is this a calendar year or an exact quantity?")
                return words
            if values[lead + 1] in {"to", "–", "-"} or values[0] == "between":
                if (
                    len(values) < lead + 4
                    or values[0] == "between"
                    and values[lead + 1] != "and"
                    or not (upper := cardinal(values[lead + 2]))
                    or upper < amount
                ):
                    raise ValueError("Specify an ordered interval and target")
                self.minimum, self.maximum = amount, upper
                self.add(words[: lead + 3], "coverage", "quantity")
                return words[lead + 3 :]
            if len(values) > lead + 3 and values[lead + 1] == "or" and values[lead + 2] in {"more", "less", "fewer"}:
                if values[lead + 2] == "more":
                    self.minimum = amount
                else:
                    self.maximum = amount
                self.add(words[: lead + 3], "coverage", "quantity")
                return words[lead + 3 :]
            if values[:2] not in (["at", "most"], ["up", "to"]):
                self.minimum = amount
            if values[:2] != ["at", "least"]:
                self.maximum = amount
            self.add(words[: lead + 1], "coverage", "quantity")
            return words[lead + 1 :]
        return words

    def field_or_constraint(self, words):
        values = [w.value for w in words]
        breaks = list(independent(words, {"but"}))
        if breaks and any(soft(p) for p in segments(words, breaks)):
            for part in segments(words, breaks):
                self.field_or_constraint(part)
            return
        breaks = list(conjunctions(words))
        mandatory = {"must", "shall", "required"}
        if breaks and soft(words) and set(values) & mandatory:
            for operand in segments(words, breaks):
                # Keep the directive in the same clause as its requirement.
                if set(w.value for w in operand) & mandatory:
                    at = words.index(operand[0])
                    while at and words[at - 1].value in {",", "and", "&", "but"}:
                        at -= 1
                    if at:
                        self.field_or_constraint(words[:at])
                        self.field_or_constraint(omit(words[at:], {",", "and", "&", "but"}))
                        return
                    break
            self.issue(words, "Which requirements are mandatory and which are preferences?")
            return
        if soft(words):
            self.add(words, "optional", "property", origin="preference")
            return
        first = prefix(words)
        unquoted = {values[i] for i in independent(words, set(values))}
        if (
            self.source
            and not first
            or any(negative_word(w) for w in unquoted)
            or unquoted & (CONDITIONAL | {"must", "only", "required", "shall"})
            or values[0] in {"it", "they"}
        ):
            self.requirements(words)
            return
        rest = words[first:]
        if values[-1] in UNIVERSAL and all(w.value in {"them", "these", "it", "those"} for w in rest[:-1]):
            self.exhaustive = True
            if values[-1] == "both":
                self.exact_coverage(2)
            self.add(words[-1:], "coverage", "quantity")
            if len(words) > 1:
                self.add(words[:-1], "intent", "request")
            return
        if not first:
            self.issue(words, "Is this a condition or a field to return?")
            return
        self.add(words[:first], "intent", "request")
        rest = omit(rest, {"each", "one's", "their", "the", "its"})
        end = next(
            (
                i
                for i, w in enumerate(rest)
                if w.value in {"where", "when"}
                or (w.value == "for" and i + 1 < len(rest) and rest[i + 1].value == "each")
            ),
            len(rest),
        )
        if end < len(rest):
            self.add(rest[end:], "intent", "request")
        fields = rest[:end]
        if not fields or any(w.value in {"or", "then"} for w in fields):
            self.issue(rest or words, "What fields must be returned for each verified result?")
            return
        for item in segments(fields, independent(fields, {"and", ",", "&"})):
            self.add(omit(item, DETERMINER), "fields", "field")

    def requirements(self, words, *, linked=False):
        words = omit(words, (RELATIVE - {"whose", "where"}) | COMMA | {"and", "but", "&"})
        if not words:
            raise ValueError("Missing requested condition")
        if words[0].value in CONDITIONAL:
            self.logic(words)
            return
        cuts = list(conjunctions(words))
        alternatives = list(choices(words))
        if alternatives and cuts and not any(w.value in {"either", "neither"} for w in words):
            self.note(
                "ambiguous_grouping", None, "Which alternatives belong together? Use parentheses around each group."
            )
        if words[-1].value in {"and", "then", "&", "or", "nor", "but", "without", "with"}:
            raise ValueError("Complete the final requirement")
        if soft(words) and not list(independent(words, {"but", "required", "must"})) and soft(words[:1]):
            self.add(words, "optional", "property", origin="preference")
            return
        for clause in operands(words, cuts):
            if soft(clause):
                self.add(clause, "optional", "property", origin="preference")
                continue
            term = omit(clause, {"that", "which", "who", "whose", ","})
            kind = "property"
            if not linked and term and term[0].value in {"with", "having", "have", "has"}:
                term = term[1:]
            if not term:
                raise ValueError("An empty condition cannot be applied")
            if term[0].value in CONDITIONAL:
                self.logic(term)
                continue
            if term[0].value in LOCATION:
                kind = "location"
            elif term[0].value in TIME:
                kind = "time"
            elif term[0].value in {"by", "from", "for", "of"}:
                kind = "relationship"
            # A relative clause attached to an argument is not a
            # predicate about the original entity. Preserve the object
            # together with its relative clause or prepositional modifier.
            breaks = {"excluding", "except", "without"}
            if predicative(term[0].value):
                for i in independent(term, {"with"}):
                    if i and all(w.value in TIME for w in term[1:i]):
                        breaks.add("with")
                        break
            if kind in {"location", "time", "relationship"}:
                breaks |= {"that", "who", "which", "with"}
            marker = [
                i
                for i in independent(term, breaks)
                if i > 0 and term[i - 1].value not in {"not", "is", "or"} and not is_negative(term[:i])
            ]
            if kind == "location":
                marker += [
                    i
                    for i in range(2, len(term))
                    if term[i].value in AUXILIARY
                    or (term[i - 1].raw.istitle() and term[i].raw.islower() and term[i].value not in LOCATION)
                ]
            for i in range(1, len(term) - 1):
                if (
                    term[i - 1].value.isdigit()
                    and term[i].value.endswith("ed")
                    and term[i + 1].value in TIME | {"by", "in", "on"}
                ):
                    marker.append(i)
                # A capitalized complement does not detach a preposition
                # from the action. A separate scalar bound can stand alone.
                if term[i].value == "for" and [w.value for w in term[i + 1 : i + 3]] in (
                    ["at", "least"],
                    ["at", "most"],
                ):
                    marker.append(i)
            if (
                marker
                and not any(w.value in CONDITIONAL for w in term)
                and not any(j + 1 in marker for j in choices(term))
            ):
                point = min(marker)
                if point + 1 == len(term):
                    self.logic(term, kind)
                    continue
                self.logic(term[:point], kind)
                next_part = term[point:]
                if next_part[0].value == "for":
                    next_part = next_part[1:]
                self.requirements(next_part, linked=next_part[0].value == "with")
                continue
            self.logic(term, kind)

    def first(self, words):
        from .inquiry import polar

        if polar(words, self.documents[0][words[-1].end :].lstrip().startswith("?")):
            # Keep the entire question together. No implied collection,
            # entity class, authorization or dropped parts of a predicate.
            index = self.add(words, "mandatory", "target")
            self.note("polar_inquiry", index)
            return
        if words[0].value in LOCATION | TIME | {"on", "from", "of", "for", "at"}:
            pivot = next(independent(words, {","}), None)
            if pivot and pivot + 1 < len(words) and prefix(words[pivot + 1 :]):
                self.logic(words[:pivot], "relationship")
                self.first(words[pivot + 1 :])
                return
        for boundary_index in independent(words, {"and", "then", "&"}):
            tail = words[boundary_index + 1 :]
            # Inside a restrictive relative clause the second verb may
            # take its own possessive object. It must remain testable.
            possessive = (
                len(tail) > 2
                and tail[1].value in {"its", "their"}
                and "VB" in tags(tail[0].value)
                and (
                    words[boundary_index].value == "then"
                    or not any(w.value in RELATIVE for w in words[:boundary_index])
                )
            )
            if tail and (soft(tail[:1]) or possessive):
                self.first(words[:boundary_index])
                self.field_or_constraint(tail)
                return
        i = prefix(words)
        if i:
            self.add(words[:i], "intent", "request")
        # A projection of record identities precedes the quantifier.
        # Keep the literal field and quantifier in distinct source spans.
        if (
            i and len(words) >= i + 4 and words[i].value in {"name", "names"} and words[i+1].value == "of"
            and (words[i+2].value in UNIVERSAL | {"exactly"} or cardinal(words[i+2].value) is not None)
        ):
            self.add(words[i:i+1], "fields", "field")
            i += 2
        body = self.count(words[i:])
        body = omit(body, {"the"})
        if not body:
            raise ValueError("A target is required")
        split = boundary(body, question=words[0].value in {"which", "what", "who"})
        if split < len(body) and body[split - 1].value in {"or", "and"}:
            self.note("ambiguous_target", None, "Where does the requested entity description end?")
            split -= 1
        self.logic(body[:split], "target")
        if split < len(body):
            self.requirements(body[split:])

    def counted_objects(self, i, j):
        """Distinct count nouns can share one transitive predicate, never a physical dimension."""
        from .quantities import is_count_unit
        from .predicates import Question

        a, b = self.nodes[i], self.nodes[j]
        if not (
            a.kind == b.kind == "measure"
            and len(a.bounds) == len(b.bounds) == 1
            and a.end == a.bounds[0].end
            and (b.start, b.end) == (b.bounds[0].start, b.bounds[0].end)
            and a.source == b.source
            and self.documents[a.source][a.end : b.start].strip().casefold() in {"and", "or"}
            and all(
                is_count_unit(v.unit) and v.value.isdigit() and v.unit.endswith("s") for v in (a.bounds[0], b.bounds[0])
            )
        ):
            return False
        head = Question.from_node(a)
        return (
            len(head.wanted) == 1
            and head.wanted[0][0] == 0
            and set(tags(head.words[0].value)) & {"VB", "VBP", "VBZ"}
            and head.words[1].start == head.amounts[0].start
        )

    def shared_arguments(self):
        """Link parallel objects to an overt governor in the same user clause.

        Use only immediate shared-verb constructions. A compound denial
        applies across the alternatives. Different verbs, measures, new
        clauses and uncertain groupings must retain separate scope.
        """
        from .predicates import Question, governor

        for index, group in enumerate(self.nodes):
            if group.op not in ("any", "all"):
                continue
            for a, b in zip(group.children, group.children[1:]):
                preceding, node = self.nodes[a], self.nodes[b]
                if preceding.governed_by is None and self.counted_objects(a, b):
                    self.nodes[b] = node.model_copy(update={"governed_by": a})
                    continue
                if group.op == "any" and preceding.negative and node.bounds and not node.negative:
                    self.note("negative_scope", b, "Does the exclusion also apply to this amount?")
                if (
                    not preceding.predicate
                    or not node.predicate
                    or preceding.source != node.source
                    or preceding.kind == "target"
                    or node.kind != "property"
                    or preceding.bounds
                    or node.bounds
                    or node.negative
                ):
                    continue
                source = self.documents[preceding.source]
                bridge = source[preceding.end : node.start].strip().casefold()
                if bridge not in {"and", "or", "nor"}:
                    continue
                owner = preceding.governed_by if preceding.governed_by is not None else a
                lead = Question.from_node(self.nodes[owner])
                tail = Question.from_node(node)
                if (
                    len(lead.wanted) < 2
                    or not tail.wanted
                    or lead.qualifiers
                    or tail.qualifiers
                    or lead.words[0].value in DETERMINER
                    or tail.wanted[-1][0] != len(tail.words) - 1
                    or lead.wanted[-1][0] != len(lead.words) - 1
                    or not _nominal_group(lead.words[lead.wanted[0][0] + len(governor(lead)) :])
                    or not _nominal_group(tail.words)
                ):
                    continue
                at = lead.wanted[0][0]
                verb = lead.words[at].value
                # An overt object and recipient can bind an unfamiliar predicate.
                if not set(tags(verb)) & {"VB", "VBP", "VBZ", "VBG"} and (tags(verb) or len(governor(lead)) == 1):
                    continue
                if len(tail.words) == 1 and tags(tail.words[0].value)[:1] in (["VB"], ["VBP"], ["VBZ"]):
                    self.note("ambiguous_predicate", b, "Is this a second action or an object of the preceding action?")
                    continue
                if preceding.negative:
                    if bridge == "and" or (group.op == "any" and len(group.children) != 2):
                        self.note("negative_scope", b, "Which coordinated conditions are excluded?")
                        continue
                    if group.op == "any":
                        self.nodes[index] = group.model_copy(update={"op": "all"})
                self.nodes[b] = node.model_copy(update={"negative": preceding.negative, "governed_by": owner})

    def inspect(self):
        # Only compare constraints in the same mandatory conjunction. A contradiction
        # on an alternative is local to that path and must not reject its sibling.
        predicates = {}
        ranges = defaultdict(list)

        def together(indices):
            for i in indices:
                if self.nodes[i].op == "all":
                    yield from together(self.nodes[i].children)
                elif self.nodes[i].op == "atom":
                    yield i

        prior = ()
        for i in together(self.mandatory):
            node = self.nodes[i]
            if node.kind == "target":
                continue
            words = tokenize(node.text)
            key = tuple(w.value for w in words if w.value not in AUXILIARY | DETERMINER and not negative_word(w.value))
            if key in predicates:
                if node.negative == predicates[key]:
                    self.note("redundancy", i)
                else:
                    self.note("contradiction", i, f"Should this condition be required or excluded? “{node.text[:150]}”")
            predicates[key] = node.negative
            scope = tuple(
                w.value
                for w in words
                if not any(b.start <= node.start + w.start < b.end for b in node.bounds)
                and w.value not in AUXILIARY | DETERMINER | {"and", "to", "–"}
            )
            if not scope and node.bounds and prior and self.nodes[prior[0]].source == node.source:
                scope = (*prior[1], node.bounds[0].unit) if self.counted_objects(prior[0], i) else prior[1]
            prior = (i, scope) if node.bounds else ()
            for bound in node.bounds:
                if len(node.bounds) > 1 and not (
                    len(node.bounds) == 2 and [b.comparison for b in node.bounds] == ["ge", "le"]
                ):
                    continue
                family, low, high = interval(bound)
                for previous, minimum, maximum in ranges[scope]:
                    if previous != family:
                        if scope:
                            self.note("incompatible_units", i, f"Which units apply to “{node.text[:150]}”?")
                    elif high < minimum or low > maximum:
                        self.note("empty_range", i, f"Which limit should apply to “{node.text[:150]}”?")
                ranges[scope].append((family, low, high))

    def build(self):
        for source, text in enumerate(self.documents):
            if source and text == self.documents[0]:
                continue
            self.source = source
            words = tokenize(text)
            if not words:
                raise ValueError("Missing request")
            phrases = list(segments(words, independent(words, {".", "!", "?", ";", "\n"})))
            if not phrases or len(phrases) > 32:
                raise ValueError("Use between one and 32 instruction clauses")
            for i, phrase in enumerate(phrases):
                if possible_prohibition(phrase) or (
                    not source and not i and phrase[0].value in {"no", "not", "without", "only", "never"}
                ):
                    self.issue(
                        phrase, "Which reads and task records are permitted? Clarify the restriction before proceeding."
                    )
                    if i or source:
                        continue
                if any(
                    phrase[j].value in {"csv", "json"} and (j == 0 or phrase[j - 1].value in {"as", "in", "a", "to"})
                    for j in independent(phrase, {"csv", "json"})
                ):
                    self.note(
                        "delivery", None, "This route only returns a cited answer. Is that deliverable sufficient?"
                    )
                if not i and not source:
                    self.first(phrase)
                else:
                    self.field_or_constraint(phrase)
        self.inspect()
        root = len(self.nodes)
        self.nodes.append(
            Node(
                source=0,
                start=0,
                end=len(self.documents[0]),
                text=self.documents[0],
                role="eligibility",
                kind="logic",
                op="all",
                origin="necessary",
                children=tuple(self.mandatory),
            )
        )
        self.shared_arguments()
        # Validate work limits before the preview can be accepted.
        from .predicates import Question

        for node in self.nodes:
            if node.predicate:
                Question.from_node(node)
        return Evaluator(
            instruction=self.documents[0],
            criteria=self.documents[1:],
            parent=self.parent,
            revision=self.parent.revision + 1 if self.parent else 1,
            nodes=tuple(self.nodes),
            root=root,
            issues=tuple(self.issues),
            minimum=self.minimum,
            maximum=self.maximum,
            exhaustive=self.exhaustive,
            syntax="grammar-1",
        )


def compile_request(instruction, criteria=(), *, parent=None):
    if isinstance(parent, dict):
        parent = Parent.model_validate(parent)
    return Compiler(instruction, tuple(criteria), parent).build()


def check_proposal(expected: Evaluator, proposal):
    """A caller cannot make an invented predicate necessary by setting a provenance tag.

    Exact replay is intentionally stronger than trusting a digest inside the candidate.
    Alternate parses may be offered for clarification. Only the user can revise the request.
    """
    baseline = expected.serialize() if isinstance(expected, Evaluator) else expected
    if not isinstance(proposal, dict):
        return ("invalid_evaluator",)
    roles = proposal.get("roles", {})
    reasons = []
    if isinstance(roles, dict):
        for role, values in baseline["roles"].items():
            observed = roles.get(role)
            if not isinstance(observed, list) or any(not isinstance(v, str) for v in observed):
                reasons.append("invalid_roles")
                continue
            if set(values) - set(observed):
                reasons.append("omitted_" + role)
            if set(observed) - set(values):
                reasons.append("unsupported_" + role)
    if baseline["nodes"] != proposal.get("nodes"):
        reasons.append("changed_logic_or_dependency")
    if fingerprint(proposal) != fingerprint(baseline):
        reasons.append("changed_evaluator")
    return tuple(dict.fromkeys(reasons))
