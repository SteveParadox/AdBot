# Observation representations and budgets

The control registry retains private handles, node identity, locators and live
authorization metadata. Full sanitized observations remain available internally
and in existing step storage. Model observations use `compact_page()` and the
existing token/context-aware `bounded_request_text()` serializer. Evidence uses
literal research chunks independently of either control or prompt truncation.

The content scan excludes navigation, headers, footers, hidden content, dialogs,
inputs and link-dominated boilerplate. Bounded overlapping text windows retain
late relevant content. Paragraphs, lists, definition lists, table rows, simple
cards and open shadow roots are scanned. JSON-LD is parsed as bounded untrusted
data; its location and method differ from rendered content. Closed shadow roots,
canvas content and inaccessible frames are not claimed as extracted.

Cache keys include document generation, URL, objective and MutationObserver
revision; a 750ms expiry also bounds changes outside ordinary DOM mutations.
Controls are always freshly resolved. Cache rows are copied before ranking.
Document replacement disconnects observers and clears the scan cache. Delta
metadata reports added/removed content fingerprints, never synthetic facts.
Stateless model requests retain sufficient current excerpts rather than replacing
essential content with references to unavailable previous model context.

The existing model serializer retains task constraints, relevant controls and
exact evidence, suppresses locator internals/repeated ARIA and bounds histories.
Its context overflow path reports component sizes, retries smaller requests and
fails closed when required material cannot fit. Larger configured tasks retain
their existing budgets. Selective additional inspection uses existing OBSERVE,
scroll, navigation, extraction and model escalation actions.

Telemetry distinguishes full observation characters, compact page characters,
cache hits and final serialized request characters. Compression ratios of page
representations must not be interpreted as provider token savings without actual
wire usage. Broad observation-control processing remains a latency bottleneck;
full browser-state caching was deliberately not introduced.
