# Worker handoff evaluation

This study used independent operator and storage fault controls. The candidate only owns the final authority boundary and stale checkpoint saves. Positive criterion substitution in an otherwise approved claim belongs to a separate verifier receipt change.

## Revisions

- Initial Stage 4 integration 18d23d9b786c69de1093ca932056ae10d40c5a8d
- Immediate parent d9cc4efcb76f195a739fe181d6a8b82918f67fd1 includes the shared lease and startup repairs
- Worker publication candidate 956e8cd274c735722ced5e15ae92fa621b26abb2

The comparison incorporates the related lease changes. It does not isolate a single function. The unmodified independent harnesses came from coordination4. Their frozen hashes appear in every paired report. The runner's planning, independent review, checkpoint and worker transactions are real. Browser observations and verifier callbacks are synthetic. No real inference, paid tokens or external site access occurred. Runs used Python 3.12.14 and disposable SQLite 3.53.1 or PostgreSQL 17.12 fixtures upgraded to schema 3143c02248f8. The PostgreSQL launcher uses only the preinstalled pgvector image with a temporary data volume and loopback port.

| Scope | Baseline | Candidate |
|---|---:|---:|
| Final handoff | 4/14 | 13/14 |
| Approval cancellation races | 0/2 | 2/2 |
| Pause plus explicit resume or cancellation | 0/4 | 4/4 |
| All controls on SQLite | 4/20 | 19/20 |
| All controls on PostgreSQL | 4/20 | 19/20 |

The two environments replay the same controls. These are repeated synthetic conditions, not distinct intelligence objectives. The worker replay includes paused proposals that are eventually cancelled by the fixture timeout. The dedicated pause replay adds explicit resume, cancellation and duplicate-delivery checks. The single remaining failure in both environments was different_verifier. The verifier accepted a substituted objective criterion after the review. This candidate alone must not be treated as resolving that issue.

The direct architecture4 checkpoint profile recorded 500 initial steps, a durable change to 2 steps and an InterruptedError preserving the 2-step limit. The pre-correction failure in authority-prepare-before.log demonstrated publication after the stale overwrite. The profile also records 10 samples per directory size and change condition. With 1,500 records and a changed plan, each save still writes about 908 kB. This guard does not address the cost of rewriting full working memory.

## Replay

Use a clean checkout of the named candidate and the frozen study directory here. The baseline archive under 18d23d9b contains only tracked backend files from that revision. The paired runner shares only module symbols initialized against the same disposable fixture and executes the original review functions sequentially. Keep generated operational logs local.

```bash
source /workspace/stage4/env.sh
unset ADBOT_GROQ_API_KEY
dir="$ROOT/review/authority-integrated"
tree="$ROOT/authority-integrated"
cd "$tree"
git archive 18d23d9b786c69de1093ca932056ae10d40c5a8d backend | tar -xf - -C "$dir/18d23d9b"
cd "$dir"
for db in sqlite postgres
do
  python -B paired.py "$dir/18d23d9b" 18d23d9b786c69de1093ca932056ae10d40c5a8d "$db"
  python -B paired.py "$tree" 956e8cd274c735722ced5e15ae92fa621b26abb2 "$db"
done
python -IB "$ROOT/review/architecture4/checkpoint_profile.py" "$tree" > 956e8cd2-profile.json
cd "$tree/backend"
python -m pytest tests/test_{publication_authority,stage4_lease_coordination,durable_review,review_coordination,agent,agent_robustness,automation,automation_review,execution_orchestration,objective_outcomes,enumeration_history,effect_receipts,planning,qualification_report,execution_intelligence}.py tests/test_{stage4_assignment_recovery,reviewed_skills,complete_review,stage4_skill_mapping,stage4_skill_transfer}.py -m "not browser" -q --tb=short
ruff check app/{worker,agent/publication,agent/runner}.py tests/test_publication_authority.py
```

Each paired JSON file records the exact revision, schema, final status, event names and publication state. Wall time includes deliberately blocked/cancelled operations, so comparing it as application latency would be misleading. No confidence claim about live environments follows from these controls.
