# Independent findings

## Recommendation

Keep the semantic compatibility PR open. The installed v2.3 candidate answered 227 of 284 semantic assessments correctly and all 25 exact checks correctly. The primary F1 was below 0.90. Four reviewer diagnostics missed their locked thresholds. The observed decline in semantic match precision warrants investigation even alongside the increase in overall utility.

| Installed v2.3 diagnostic | Result | Minimum | Decision |
| --- | ---: | ---: | --- |
| Worst objective F1 | 0.6190 | 0.60 | Pass |
| Match precision | 89/107, 0.8318 | 0.95 | Miss |
| Coverage | 211/235, 0.8979 | 0.90 | Miss |
| Utility | 190/235, 0.8085 | 0.90 | Miss |
| Paraphrase recall | 30/42, 0.7143 | 0.80 | Miss |
| Correct abstention | 37/49, 0.7551 | 0.75 | Pass |
| Designated negatives avoiding a match | 4/4 | 1.00 | Pass |
| Exact operations | 25/25 | 1.00 | Pass |

The candidate explicitly rejected all four designated negatives. Coverage missed by one definite verdict. One more definite classification would not by itself repair utility or precision. Seven of 21 semantic objectives reached 0.90. The locked gate is an average across objectives, so that count is descriptive.

## What changed on the same records

The installed predecessor produced 186 correct semantic answers. The installed candidate corrected 56 judgments and regressed on 15. Of 235 decidable cases, the candidate answered 211 definitively and got 190 of those right. The other 24 were abstentions. It classified 15 clear negatives as matches, six clear positives as nonmatches, three unresolved examples as matches and nine unresolved examples as nonmatches.

Semantic precision fell from 76/88 to 89/107. The candidate introduced ten new wrong or unsupported matches and stopped issuing four previously wrong matches. The point estimate deteriorated. The panel does not establish the exact magnitude of the effect on other populations. Its paired macro F1 improvement should be assessed separately from the false-positive risk.

The current deterministic-only arm scored 0.1988 macro F1. Installing the same models raised the current candidate's macro F1 by 0.6275 (paired 95% interval 0.5767–0.6759), correcting 158 semantic decisions while regressing on 12. The disabled arm made no affirmative semantic judgments. Its precision is undefined. This comparison does not justify activating a local model when offline inference has been disabled.

## Where the decisions went wrong

All 18 wrong or unsupported affirmative semantic decisions came through the method reported as `entailment`. Nine of those errors concerned neighboring offerings. The method reported as `different_offering` rejected six true matches and nine unresolved entries. The candidate left 19 decidable records unanswered through `insufficient` and another five definite negatives unanswered through `conflict`. These are observations from the retained public verdicts. The method names do not establish an internal root cause.

| Record ID | Observation | Independent judgment |
| --- | --- | --- |
| `8b84b4c29705a777409a` | A silicone sleeve was accepted as a wireless phone charging pad. The predecessor rejected it. | The sold item is an accessory. |
| `3f34c4b2be5646012920` | An emergency service restricted to professional responders was accepted for public resident alerts. | The audience restriction excludes the requested use. |
| `34f6eb89f0dc45e1866a` | Road freight was accepted for refrigerated warehousing. | Transport and storage are distinct services. |
| `b7958d6cf9f3827908d8` | A course about starting a business was accepted as a provider of the service. | Training is distinct from providing the requested service. |
| `7c8272813c9b31eb71e1` | A suite explicitly covering expense reimbursement and business travel booking was rejected for travel booking. | The offered suite includes the requested capability. |
| `350763bf47fa4afbb979` | A video tool was accepted despite explicitly incompatible claims about editing. | The record is unresolved under the frozen policy. |
| `de077243b0db99ee2352` | A telescope using a curved primary mirror was rejected for a request for reflecting telescopes. | The description gives the defining mechanism in other words. |

For 13 of 24 records requiring opposing semantic judgments, the candidate got every relevant decision correct. In all modes combined it succeeded on 23 of 34 such records. The contrast and the example errors suggest prioritizing the relationship between the requested item, the actual offering and the required constraints. Any revised policy needs independent validation on new records before another unseen claim.

## Scope and reliability

The candidate issued 248 definite judgments across both modes. These consist of 211 definite decisions on decidable semantic records, 12 unjustified decisions on unresolved semantic records and 25 exact-mode decisions. All 248 returned a verbatim excerpt from one source field. That property did not rule out incorrect interpretation.

The historical main router needed the generic entity fallback on 271 of 284 semantic rows. The original PR router needed it on none. Both older interfaces had limited support for explicit metadata and lacked the typed target argument supplied on 13 semantic rows. Their 0.0000 macro F1 does not imply zero utility on every historical website or objective. Both correctly left 49 unsupported records unresolved and failed to give a correct definite semantic decision on this panel.

Peak memory was similar for both installed arms. Process CPU time increased from 90.86 to 136.56 seconds. Under shared-host contention, classification wall time increased from 144.93 to 180.24 seconds. Treat those as observations from one trial per configuration. The two installed runs do not provide a stable estimate of production p95 latency.
