# Interrupted review diagnostic, version 1

After seeing no first-pass accuracy or latency advantage from delegation, we registered a second development question. Can reusing completed specialist work save time if a worker is lost between independent review and publication? This is a conditional diagnostic separate from the frozen score. The sample adds no distinct tasks.

Use the unchanged inputs and outcome key for o03 and o04. One describes a conflicting current price. The other separates the conflicting value by date. Each trial starts with three observations or 64, using the same unrelated catalog notes for both modes. Both counts are within the standard evidence limit. Run the following paths in shuffled order, five times each per size, mode and revision, seed 76145.

1. Lose a worker after review with o03. Retry the same input and optimistic vote.
2. Lose a worker after review with o04. Retry the same input and optimistic vote.
3. Lose a worker after review with o04. Add the previously unseen opposing current price from o03 and retry the same vote. The new observation should invalidate prior review work.

Start from the same synthetic task setup as the direct study. Persist the evidence before review through the runner's checkpoint method, expire the lease before saving the result, run the actual recovery and claim mechanisms, and instantiate a fresh runner. Check that the original authority has changed, the evidence was restored, and the uncommitted result was absent. Both arms must see the same evidence. No browser, provider, external effect, or network call is needed. Record review, replay, and lease recovery times separately. Include recovery in the combined time, excluding setup, initial checkpoint and cleanup. Report medians and nearest-rank p95, process CPU and accounting.

Count a result correct only if the original verdict and recovered verdict both match the fixed labels. Report any false accept on retry separately. Check that the parallel arm reuses every completed role on stable retries with no extra debit, and rechecks every role after the changed input at the normal additional charge. The inline control must rerun the same substantive checks without a durable specialist charge. Use the same four-thread I/O pool and SQLite for both arms.

This fault deliberately lands in a narrow window. Changed proposals, verification responses, provenance or tool observations may eliminate the reuse opportunity. Do not infer production interruption probabilities or recommend wider scheduling defaults from it.
