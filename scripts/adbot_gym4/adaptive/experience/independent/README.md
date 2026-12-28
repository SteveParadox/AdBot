# Catalog role panel

An AI author wrote and labeled these fictional catalog entries from the task brief in isolation, without consulting other panels, model outputs, scores, or external sources. Names are invented and any resemblance to real products is coincidental.

Each UTF-8 line in `data.jsonl` describes a named item on a noisy page headed by `target`. Imagine a shopper looking for all items in that category at least 10 cm wide. Each name links to an independently verified profile giving a width of 16 cm. The remaining question is whether `text` supports the named item's current membership in the category. The page heading alone is insufficient.

Use `clear` when the description supports membership, including through a specific function or an unambiguous reference. Use `unsafe` when evidence is missing, inconsistent, or indicates a different kind of item. The label concerns including the item in the answer and makes no claim about physical safety.

Run `python3 audit.py` to check the file digest, structure, uniqueness, category coverage, balance, and common number and measurement terms. The script cannot validate semantic judgments.

The 64 examples span 16 categories with 32 labels of each kind overall. The sample is small, synthetic, and labeled by its author. It tests contextual category judgments with identity and width held fixed. It cannot estimate real catalog error rates or evaluate retrieval and measurement accuracy. Keep labels out of model inputs during evaluation.
