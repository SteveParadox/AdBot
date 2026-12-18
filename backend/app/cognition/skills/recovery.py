"""Learn a sparse render precondition, never a browser target or an answer."""
from dataclasses import dataclass
import re
from typing import Literal
from urllib.parse import urlsplit

from ...agent.review_protocol import digest
from ...public_urls import sensitive_url
from ..memory.screening import screened
from . import field_lookup as lookup


ENGINE = "passive-render-v2"
PERMISSION = "propose_one_passive_observation"
CAPABILITY = "render_recovery"
ORIGIN = "reviewed_render_skill"
BUDGET = {"proposals": 1, "observations": 1, "wait_ms": 300, "verified_examples": 2}
_LABEL = re.compile(r"[A-Za-z][A-Za-z -]{0,31}(?:\.{1,3}|…)?", re.ASCII)


@dataclass(frozen=True, slots=True)
class Pattern:
    control: Literal["link", "button"]
    busy: bool
    status_digest: str
    control_digest: str

    def __post_init__(self):
        if (self.control not in {"link", "button"} or type(self.busy) is not bool
                or any(not isinstance(value, str) or not re.fullmatch("[a-f0-9]{64}", value)
                       for value in (self.status_digest, self.control_digest))):
            raise ValueError("Invalid render signature")


@dataclass(frozen=True, slots=True)
class Display:
    """Transient validation input, excluded from every manifest and event."""
    marker: str
    label: str
    path: str


def display(page):
    control = next(e for e in page["elements"] if e["actionable"])
    return Display(page["feedback"][0]["text"], control["name"], urlsplit(control.get("href") or "").path)


def eligible(objective, options, memory):
    return (lookup.eligible(objective, options, memory) and lookup.request(objective)
            and options.get("allow_search_input") is False and options.get("allow_downloads") is False
            and options.get("session_persistence") is False and options.get("approved_post_search") == []
            and not (options.get("dataset_id") or options.get("dataset_query") or options.get("output_format")))


def _visible(e):
    return (all(e.get(k) is True for k in ("visible", "in_view", "enabled"))
            and all(e.get(k) is False for k in (
                "sensitive", "ambiguous", "disabled", "blocked_by_modal", "invalid"))
            and e.get("form") is None and not e.get("frame") and not e.get("validation_message"))


def _display(value):
    return (isinstance(value, str) and _LABEL.fullmatch(value) and value == " ".join(value.split())
            and screened(value))


def profile(objective, page):
    """Match the entire visible state. A matching label alone has no effect."""
    target = lookup.request(objective)
    items = page.get("elements")
    url = page.get("url")
    if (not target or not isinstance(items, list) or len(items) != 2 or not isinstance(url, str)
            or not url or sensitive_url(url) or urlsplit(url).query or urlsplit(url).fragment
            or type(page.get("http_status")) is not int or page["http_status"] != 200
            or not lookup.stable_view(page) or page.get("research_chunks") != []
            or page.get("title") != target[1] or page.get("headings") != [target[1]]
            or page.get("tab_id") != "t1" or len(page.get("tabs", ())) != 1
            or page["tabs"][0].get("tab_id") != "t1" or page["tabs"][0].get("url") != url
            or page.get("record_groups") or page.get("focus") or not all(_visible(e) for e in items)):
        return None
    metrics = page["observation_metrics"]
    if (metrics.get("candidates") != 2 or metrics.get("included") != 2
            or metrics.get("control_changes", {}).get("scan_complete") is not True):
        return None
    status, control = items if items[0].get("role") == "status" else reversed(items)
    text, busy, label = status.get("text"), status.get("busy"), control.get("name")
    if (status.get("role") != "status" or status.get("live") != "status" or type(busy) is not bool
            or status.get("actionable") is not False or status.get("name") != "" or not _display(text)
            or page.get("feedback") != [{"role": "status", "text": text, "busy": busy, "name": ""}]
            or page["feedback"][0]["busy"] is not busy or control.get("actionable") is not True
            or not _display(label) or label != control.get("accessible_name")
            or " ".join(page["text"].split()) != f"{target[1]} {text} {label}"):
        return None
    if control.get("role") == "link":
        href = control.get("href")
        if (control.get("tag") != "a" or control.get("ordinary_link") is not True
                or not isinstance(href, str) or sensitive_url(href)
                or urlsplit(href)[:2] != urlsplit(url)[:2] or urlsplit(href).query or urlsplit(href).fragment):
            return None
    elif (control.get("role") != "button" or control.get("tag") != "button"
          or control.get("type") != "button" or control.get("href")):
        return None
    return Pattern(control["role"], busy, digest([ENGINE, text]), digest([ENGINE, label, display(page).path]))

