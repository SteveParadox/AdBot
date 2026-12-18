# Activity vocabulary

Derived from [Open English Wordnet 2026](https://github.com/globalwordnet/english-wordnet/releases/tag/2026-edition), developed by the Open English Wordnet team from Princeton WordNet. The [WordNet license and CC BY 4.0](LICENSE.md) apply to this derived index. Neither project endorses AdBot. See McCrae, Rademaker, Bond, Rudnicka and Fellbaum, [English WordNet 2019 – An Open-Source WordNet for English](https://aclanthology.org/2019.gwc-1.31/), GWC 2019.

The index is a normalized subset of action nouns, verb synsets, derivational relations and participant nouns. It includes unambiguous verb forms from gerunds in the first affirmative definition of an activity. No text or classifications from an AdBot task or benchmark are inputs. The only use is to check a missing modifier after membership review of a coordinated request. One function must have direct lexical support. The other can be corroborated by a participant, an action from the same family and all explicitly requested qualifiers within one short affirmative observation. This is lexical evidence, subject to polysemy and limited English morphology. It cannot establish category membership, negate a denial or grant permission to act.

The checked-in 71,812-byte index covers 1,211 nominal forms and 806 verb families. It is loaded at most once per process under normal serial use, with a fixed read limit and SHA-256 check. A missing or modified file disables that corroboration. No model, download or runtime installation is required. Reproduce it with Python 3.12 from the repository root.

```sh
curl -fL https://github.com/globalwordnet/english-wordnet/releases/download/2026-edition/english-wordnet-2026-json.zip -o /tmp/oewn-2026.zip
python -IB scripts/build_action_index.py /tmp/oewn-2026.zip --check
```

The builder requires the exact 9,392,609-byte archive, SHA-256 `126d271824ccfb57a991bbdfdf4d73b2662bda54b461a010b1aed83eb2a04597`, before opening any member. The derived index SHA-256 is `36b7d7499823a59dc5ff63722a107515f5a58ab84b665d619a8ae7ce4dd2159f`. Omit `--check` to regenerate it.
