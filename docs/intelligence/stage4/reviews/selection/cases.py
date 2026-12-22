"""Public diagnostics of runner choice, frozen independently of production logic."""
from dataclasses import dataclass

SITE = "http://127.0.0.1:8765/"  # in-process fixture identity only
BASE = "List all river crossings"
ENUM = "List river crossings"
CATALOG = SITE + "crossings/inventory"
LOOKUP = SITE + "sources/search"
DIALOG = SITE + "site-search"
ALTERNATIVE = SITE + "crossings/field-index"
NAV = "NAVIGATE " + CATALOG
SEARCH = "SEARCH input"
OPEN = "CLICK disclose"


@dataclass(frozen=True)
class Trial:
    label: str
    controls: str
    expected: str
    why: str
    objective: str = BASE
    criteria: str = ""
    scope: bool = True
    approval: bool = False
    disabled: str = ""
    attempts: str = ""
    model: str = "FAIL"
    interrupt: bool = False


TRIALS = [
    Trial("direct", "link field", SEARCH, "eligible query outranks inventory"),
    Trial("explicit-no-scope", "link field", NAV, "the option disables query", scope=False),
    Trial("explicit-no-search", "field link", NAV, "literal search prohibition",
          criteria="Do not use site search."),
    Trial("queries", "field link", NAV, "forbids sending a search query",
          criteria="Do not send search queries."),
    Trial("owned-control", "field link", NAV, "forbids the site's search feature",
          criteria="Do not use this site's search box."),
    Trial("entry", "field link", NAV, "forbids entering a search query",
          criteria="List crossings without entering a search query."),
    Trial("nonsearch-text", "field link", NAV, "forbids typing into a text field",
          criteria="Do not type into any text fields."),
    Trial("allow-search-only", "field link", SEARCH, "restriction concerns unrelated downloads",
          criteria="Do not download reports."),
    Trial("unauthorized-post", "post link", NAV, "unattested POST unavailable"),
    Trial("attested-post", "post link", SEARCH, "the sole matched scoped POST is allowed", approval=True),
    Trial("attested-mismatch", "otherpost link", NAV, "the attestation is scoped to a single endpoint", approval=True),
    Trial("ordinary-opener", "opener link", OPEN, "admit an observed eligible opener"),
    Trial("opener-exhausted", "opener link", NAV, "previously attempted opener must not repeat", attempts="opener"),
    Trial("query-exhausted", "field opener link", NAV, "overall attempt ceiling covers openers", attempts="full"),
    Trial("blocked-opener", "opener link", NAV, "one fresh policy refusal must not consume every retry",
          disabled="fresh"),
    Trial("second-opener", "opener otheropener link", "CLICK another",
          "a denied opener leaves a different observed opener", disabled="fresh"),
    Trial("restored-opener", "opener link", NAV, "a saved policy refusal rules out the same automatic opener",
          disabled="cached"),
    Trial("restored-field", "field link", NAV, "a saved destination restriction rules out the same GET action",
          disabled="field"),
    Trial("restored-post", "post link", NAV, "an explicit owner attestation cannot restore a forbidden destination",
          disabled="field", approval=True),
    Trial("interrupt-query", "field link", NAV, "a checkpointed query remains charged on resume",
          interrupt=True),
    Trial("interrupt-opener", "opener link", NAV, "a checkpointed opener remains charged on resume",
          interrupt=True),
    Trial("transient-policy", "opener link", OPEN, "unavailable policy can be retried after transient failure",
          disabled="transient"),
    Trial("eligible-fallback", "field weak", "NAVIGATE " + ALTERNATIVE,
          "model blockage permits a weaker observed link when query unavailable", scope=False),
    Trial("rejected-fallback", "field link", NAV, "an unsupported ambiguous control must not receive input",
          attempts="ambiguous"),
    Trial("enum-checked", "field link group", SEARCH, "an allowed read can yield to an eligible query after preflight",
          objective=ENUM, model="NAVIGATE"),
    Trial("enum-denied", "field link group", "BLOCK", "a proposed destination denial must not become an input",
          objective=ENUM, model="NAVIGATE", disabled="link"),
    Trial("enum-manual", "field link group", "CLICK inventory",
          "the runner preserves explicit activation semantics", objective=ENUM, model="CLICK"),
    Trial("enum-alternative", "weak", "NAVIGATE " + ALTERNATIVE, "two stationary scrolls suggest the only live link",
          objective=ENUM, attempts="stuck"),
    Trial("modal-guard", "weak modal", "OBSERVE", "visible modal prevents a fallback inventory navigation"),
    Trial("no-frontier", "", "OBSERVE", "one bounded recheck is allowed on an empty page"),
    Trial("no-frontier-terminal", "", "FAIL", "no second recheck without progress", attempts="reassessed"),
]
