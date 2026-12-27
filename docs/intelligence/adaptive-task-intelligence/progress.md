# Checkpoint log

Start with `git log --reverse --format='%H %s' f59cdf3ba6bd71792080c83c6219ed299bcbaf94..HEAD` on `feature/adaptive-task-intelligence`. A checkpoint's parent is the previous rollback point. Document its full object ID at the next checkpoint to avoid self-referencing a commit. Never downgrade an unresolved transaction without following the migration procedure. The study's separate custodian archives, weights and raw runtime logs stay outside source control.

## 0 · Preimplementation comparison · 2026-12-27 UTC

* Base and first rollback point `f59cdf3ba6bd71792080c83c6219ed299bcbaf94`. Independent #62 and #63 remain unmerged. See [baseline](baseline.md) and [commands](reproduction.md). All 6,209 backend tests including services and browsers passed, 274 Gym4 checks, 136 frontend and 43 end-to-end. Original Gym1 48+26 each. Gym4 222/252 versus 233/252. Original graders intact.
* Registered budgets, splits, controls, margins, new public data and blinded commitments before changing the backend. Dedicated custodians keep keys separate. The 112 primary and 26 paired browser cases received a second, input-first review. Semantic and transaction referees are evaluating the committed drafts separately. Only application-independent label adjudication is permissible.
* Confirmed material errors in objective truncation, misleading tags, unsupported exclusions and no-route abstention. Both comparators missed all eight new public workflows. Reproduced prior CPU coefficient files and the 164/401 wrong matches. Further real CPU diagnostic runs are isolated from the product.
* Last checks `python -m pytest -q scripts/adbot_gym4/adaptive/tests` and the public transaction data validator. Next run a failing phase 1 evaluator integration test, implement and verify the first scope-preserving checkpoint. Nothing in this checkpoint changes application behavior.
