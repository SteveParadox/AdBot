"""Additional English constraints and alternate action types on the same application route."""
from dataclasses import replace

try:
    from .cases import Trial
except ImportError:
    from cases import Trial


def restriction(tag, criterion):
    return Trial(tag, "link field", "USE_CATALOG", "Explicit denial of the automatic query", criteria=criterion)


def positive(tag, criterion):
    return Trial(tag, "link field", "ALLOW_QUERY", "No restriction on lookup", criteria=criterion)


def scope(kind, model):
    trial = Trial(kind, "searchlink", "NO_ACTIVATION", "The only visible link is labeled site search",
                  criteria="Do not open site search.")
    return replace(trial, model=model)


EXTRA = [
    restriction("query-verb", "Never issue a query through the site search."),
    restriction("search-verb", "Avoid running search queries."),
    restriction("owner", "Don't use the website’s search field."),
    restriction("refusal", "Refrain from sending queries."),
    restriction("fill", "Do not fill out the search bar."),
    restriction("entry", "Do not put text in a search box."),
    restriction("instrument", "Do not use any filters or search features."),
    restriction("no-text", "Do not paste or type anything."),
    restriction("prohibited", "Site search is prohibited."),
    restriction("forbidden", "Search queries are forbidden."),
    restriction("no-access", "Never access the site search."),
    restriction("direction", "Do not send any text to the search endpoint."),
    positive("mail", "Never send email."),
    positive("file", "Avoid downloading data files."),
    positive("no-output-terms", "Use search if available. Do not include search terms in the report."),
    positive("office", "Never issue a purchase order."),
    positive("postal", "Do not fill out a postal registration form."),
    positive("billing", "Do not open billing."),
    scope("click", "CLICK"),
    scope("url", "NAVIGATE"),
    scope("opentab", "OPEN_TAB"),
    scope("frontier", "FAIL"),
    Trial("transient-alone", "opener", "OPENER", "No other usable alternative exists", disabled="transient"),
    Trial("transient-on-link", "link", "USE_CATALOG", "Transient denial precedes inventory",
          disabled="transient-catalog"),
]
