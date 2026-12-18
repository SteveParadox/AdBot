# Independent offer dashboard review

**Follow-up passed on UI `7db08c8484c63d83675c5802f510c57bc7c291a0`.** The repaired production build reproduced all 27 selected row sets and all six dispute lookups. It marked the conditional fee unverified and handled all 12 damaged records without a page error, selection or verified subtotal. The standalone price floor also passed on backend `8a16d42`. These results apply to the revisions and test cases below.

## Scope

The initial candidate UI was `9131f412f94238cdbb0f64dc6d62d4c7fce058d4`. The review used five separate local backend snapshots from Git.

| Revision | Purpose |
| --- | --- |
| `83d5aba569e7e406b62c943bee197e00e7570f70` | Purchase constraints, disputed observations and delivery charges |
| `e547b6aefffbe287afe3dd887a5760416913f36d` | UI branch point |
| `89dd73f62a86f7abc2b57f9a792ddc3734bfbfcd` | Older receipt with only price conflicts |
| `ac0ff7d103a2ae221943b474de895ac1f92a3f36` | Older product records without a shopping receipt |
| `8a16d4267222ad6ce6565302556acd045cf863aa` | Follow-up for standalone lower price bounds |

The source documents are synthetic public test inputs. Each engine parsed the observations, produced its own result and passed its publication checks. The oldest snapshot used a later test helper to construct HTML. Each case was persisted in an isolated in-memory database. The dashboard read the conversation and evidence returned by the actual route functions. Only the history index and provider status were stubbed. Chromium used a production build with every request intercepted, without any running web server.

## Findings

Chromium 141 displayed the correct selected row IDs, unit labels and source links for all 27 service results, including 11 complete and 16 partial results. It loaded no evidence before user interaction. Each of six dispute checks retrieved the expected passages in one request. Both the [initial output](ui-9131f41.txt) and the [repaired output](ui-7db08c8.txt) use zero-based product row indexes. Layout measurements give viewport width, document width, visible and scrollable table widths, first-column width and position, horizontal movement and retained focus. The rows after the real request count are 12 separate client resilience probes.

### Request wording changes the count before rendering

At both `83d5aba` and `e547b6a`, “Find two fountains above €30.01 and under €45 each.” returned zero qualifying products for distinct models priced €30.01, €30.010001 and €44.999999. The last two rows had cost status `met`. Adding “priced” before “above” produced the correct count of two. See `current_interval` and `current_priced`. The dashboard reflected the returned selection in both cases. This was reported to the backend author.

**Resolved in backend `8a16d42`.** Both original questions returned `verified_complete` and exactly the two qualifying model IDs, R81 and R93. Each result passed publication. The strict lower edge excluded R28.

### Restricted delivery label in the expanded card

On `83d5aba`, ask “Find two fountains in the UK under £45 each with free shipping.” The first offer has a confirmed zero fee. The second lists a £39.17 product with “Free shipping” conditional on a £100 order. The backend reports an unknown fee for that offer. The table excludes the row and labels the cost unverified. The expanded card in `frontend/src/Research.tsx` renders “Shipping Free shipping” without the restriction or the uncertainty. A shopper reading the card alone can mistake a promotional label for applicable delivery terms. The probe is `restricted_free`.

**Resolved in UI `7db08c8`.** The same expanded card now says “Delivery fee unverified” alongside “Listed price GBP 39.17”. The qualifying offer retained its verified zero fee.

### Client handling of inconsistent stored records

The probes below start with a published £69.99 two-product result, then change a single aspect of the browser payload. These are simulations of malformed history. They do not show that the worker can publish such records.

| Case | Observed on `9131f41` |
| --- | --- |
| A selected offer changed to “Sold out” | Two selected rows and a selected subtotal |
| Reviewed count changed to zero in `evidence_graph.objective_checks.shopping` only | Two selected rows and a selected subtotal |
| Null offer timestamps and matching null source time | Two selected rows and a selected subtotal |
| Null conflict evidence or null product variant | Render failed with a TypeError in both cases |
| Nonnumeric cost, duplicate product, missing receipt, expired flag, inconsistent subtotal, wrong mode or cancelled job | Table withheld the selection in all seven cases. The raw service note above the table retained its verified subtotal. |

The original `frontend/src/offerReview.ts` checked arithmetic and source equality. It accepted equal missing timestamps and omitted checks for a conflicting receipt or an explicit sold-out status. `Research.tsx` also displayed raw summary notes independently of the rendered receipt.

**Resolved for all 12 probes in UI `7db08c8`.** Unverified selections now suppress saved summary notes when a shopping receipt is present. This also hides unrelated notes from that result. The comparison now renders in both cases that previously caused a TypeError. Arbitrary malformed data outside these probes remains untested.

## Evidence and limitations

- The service probes use zero model calls and zero search requests, enforced with assertions. The owner of each saved conversation can read its task, sources and evidence. A second synthetic owner receives 404 from all four route functions. This checks query scoping directly, without live authentication, middleware or a deployed server.
- A separate browser check delayed one quotation request, switched conversations, then supplied the second task’s quotations in two simulated pages. The dashboard requested offsets 0 and 1 and showed only the second task’s evidence. A simulated workspace expiry event cleared the articles. The test dispatches the event locally and does not establish how a live authentication failure is reported.
- Delivery test cases include £69.99 just under the £70 combined limit, exactly £70 excluded, and an unknown fee. A distinct-seller basket costs €44. Legacy records cover a price dispute and an older response with no shopping receipt. Identical models from two retailers produce one product, two offers or two sellers according to the question.
- Each disputed field maps to the structured observation and opposing text. The evidence check includes an uncited contradiction, the legacy price map, and cited stock, condition and price disagreements. It compares the exact blockquote text returned by the evidence route and checks that reopening does not request evidence twice. Source anchors resolve to the corresponding reviewed URL and use `noopener` and `noreferrer`. The probes do not navigate to retailers.
- Chromium used viewport widths of 320, 390, 768 and 1280 pixels with ordinary and long retailer names. No measured page overflow occurred. The table remained keyboard-focusable and scrolled with ArrowRight where needed. The product column was sticky at 390 pixels and wider. At 320 pixels the header scrolls out of view. Keyboard checks include Enter and Space on disclosures. Coverage excludes physical devices, screen readers, other browser engines and real network latency.
- The lazy Research JavaScript chunk grew from 195,101 to 196,905 bytes. At gzip level 6 this was 59,968 to 60,574 bytes, an increase of 606 bytes. The 6,328-byte Research stylesheet was unchanged. These are local build sizes, without a network performance measurement.
- The scripts print only synthetic observations and diagnostics. The temporary files contain public, generated fixtures and the local build. No real workspace records or provider logs were used. The browser assertions test the rendering contract. `compare.py` checks the two transcripts for identical results and the specific repairs.

## Local replay

Use a checkout containing these review files and the frontend from `7db08c8`, local Git objects for the backend snapshots, preinstalled frontend dependencies, Python 3.12 with the backend test dependencies and Playwright Chromium. Run from the repository root in a clean local test environment. No package installs or network services are required for the replay.

```bash
review=docs/intelligence/stage4/reviews/offer-dashboard
scratch=$(mktemp -d)
for sample in current basis price legacy control
do
  nice -n 12 python "$review/receipts.py" "$sample" "$scratch/$sample.json"
done
(
  cd frontend
  nice -n 12 node node_modules/vite/bin/vite.js build --outDir "$scratch/assets" --configLoader runner
)
nice -n 12 python "$review/browser.py" "$scratch" > "$scratch/replay.txt"
python "$review/compare.py" "$scratch/replay.txt"
```

For a quick check of the archived results, run `python docs/intelligence/stage4/reviews/offer-dashboard/compare.py docs/intelligence/stage4/reviews/offer-dashboard/ui-7db08c8.txt`. The initial UI output can be regenerated by building `9131f41` against the same saved fixtures. The comparison expects the repair, so the initial output should fail it.
