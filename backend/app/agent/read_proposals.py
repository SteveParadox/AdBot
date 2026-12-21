"""Rank read candidates for one step. Only the runner can admit or execute them."""

from collections.abc import Callable, Sequence
from dataclasses import dataclass

from ..security import Policy
from .contracts import Decision
from .discovery import MAX_SEARCH_ATTEMPTS, frontier_candidate, search_candidate, search_opener, unchanged_scrolls


def enumeration_destination(decision: Decision, page: dict) -> str | None:
    """Only automatic link activations with no click-specific expectation can be replaced."""
    if decision.decision == "NAVIGATE":
        return decision.url
    if (decision.decision == "CLICK" and decision.input_method == "auto" and not decision.expected_text
            and decision.target and any(
                e["element_id"] == decision.target.element_id and e.get("href") and not e.get("form")
                and e.get("role") == "link" for e in page.get("elements", [])
            )):
        return next((e.get("href") for e in page["elements"] if e["element_id"] == decision.target.element_id), None)
    return None


# An opener key travels with the chosen click until the runner charges the attempt.
Proposal = tuple[Decision | None, list | None]


@dataclass(frozen=True, slots=True, kw_only=True, repr=False)
class ReadProposals:
    """Search and discovery priority from the current plan and attempt history.

    Resolve recovery links lazily. The runner can refresh the observation and
    its frontier after the directory scan. Never retain a page between calls.
    """

    objective: str
    policy: Policy
    read_search: bool
    auto_search: bool
    title_lookup: bool
    approved_posts: Sequence[dict]
    attempts: Sequence[str]
    openers: Sequence[list]
    alternative: Callable[[dict], Decision | None]
    restrictions: frozenset[str] = frozenset()

    def _query(self, page, *, short_title=False):
        if not self.read_search:
            return None
        return search_candidate(page, self.objective, self.policy, self.attempts, self.approved_posts,
                                short_title=short_title, restrictions=self.restrictions)

    def _discover_search(self, page) -> Proposal:
        if not self.read_search or len(self.attempts) >= MAX_SEARCH_ATTEMPTS:
            return None, None
        decision = self._query(page, short_title=self.title_lookup)
        if decision is not None or len(self.openers) >= MAX_SEARCH_ATTEMPTS:
            return decision, None
        return search_opener(page, self.policy, self.openers, restrictions=self.restrictions)

    def general(self, page, frontier, exclusions: Callable[[], set]) -> Proposal:
        decision, key = self._discover_search(page)
        if decision is not None:
            return decision, key
        return frontier_candidate(frontier, page, self.policy, exclusions(), minimum=15), None

    def after_research(self, page, *, final, complex_plan, has_evidence) -> Proposal:
        if final and not complex_plan and not page.get("dialogs"):
            # No further observation can enter verification in this step.
            return Decision(
                decision="FAIL", text="Insufficient evidence to complete the requested answer",
                observation="No supported answer from the final evidence set",
                reason="Insufficient evidence to complete the requested answer",
                expected_result="Retain verified partial work", confidence=1,
            ), None
        if self.auto_search and not has_evidence:
            return self._discover_search(page)
        return None, None

    def after_structure(self, page, *, groups, research_has_evidence, track_scroll, recent_actions) -> Decision | None:
        if groups:
            return None
        if self.auto_search and not research_has_evidence:
            decision = self._query(page)
            if decision is not None:
                return decision
        if track_scroll and unchanged_scrolls(page, recent_actions) >= 2:
            return self.alternative(page)
        return None

    def blocked(self, page) -> Proposal:
        if self.auto_search:
            decision, key = self._discover_search(page)
            if decision is not None:
                return decision, key
        return self.alternative(page), None

    def after_preflight(self, page, decision, *, repeated, captured) -> Decision:
        """Consider substitutes only after the original destination passed policy."""
        if repeated:
            alternative = self._query(page) or self.alternative(page)
            if alternative:
                return alternative
            raise ValueError(
                "No unexplored relevant destination is available; inspect another observed record group or search"
            )
        if not captured:
            return self._query(page) or decision
        return decision
