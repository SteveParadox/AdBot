"""Offline controlled study. Never loads remote code, dispatches requests or updates an application."""
import argparse
from collections import Counter
from hashlib import sha256
import json
import math
import os
from pathlib import Path
import random
import resource
import time

import torch
from safetensors.torch import load_file, save_file
from tokenizers import Tokenizer
from transformers import DebertaV2Config, DebertaV2ForSequenceClassification

from pairs import EXTENDED, FILES, HERE, LABELS, REVISION, partitions, selection, stamp

SEED = 196207
EPOCHS = 4
BATCH = 16
MAX_LENGTH = 160
SUPPLEMENT = "32bd6176fb8254fc59f52867009b998b077ae59f4a1a2cd3e0c2564414df3ff3"


def verify(path, expected):
    from hashlib import file_digest
    with path.open("rb") as stream:
        assert file_digest(stream, "sha256").hexdigest() == expected, path.name


def encoder(root):
    for name, expected in FILES.items():
        verify(root / name, expected)
    tok = Tokenizer.from_file(str(root / "tokenizer.json"))
    tok.no_padding()
    tok.no_truncation()
    cfg = DebertaV2Config.from_json_file(str(root / "config.json"))
    assert cfg.id2label == {0: "contradiction", 1: "entailment", 2: "neutral"}
    assert cfg.pad_token_id == tok.token_to_id("[PAD]") == 0
    model = DebertaV2ForSequenceClassification(cfg)
    state = load_file(root / "model.safetensors")
    # This release serialized a buffer now computed by the library at construction.
    positions = state.pop("deberta.embeddings.position_ids")
    assert torch.equal(positions, model.deberta.embeddings.position_ids)
    model.load_state_dict(state, strict=True)
    model.deberta.embeddings.requires_grad_(False)
    return model, tok


def batches(keys, tokens, *, epoch=None):
    # Shuffle batches, keeping similar sequence lengths together.
    groups = sorted((k for k in keys if len(tokens[k]) <= MAX_LENGTH), key=lambda k: len(tokens[k]))
    if epoch is not None:
        rng = random.Random(SEED + epoch)
        for i in range(0, len(groups), BATCH * 4):
            section = groups[i:i + BATCH * 4]
            rng.shuffle(section)
            groups[i:i + BATCH * 4] = section
    pieces = [groups[i:i + BATCH] for i in range(0, len(groups), BATCH)]
    if epoch is not None:
        rng.shuffle(pieces)
    for ids in pieces:
        length = max(len(tokens[k]) for k in ids)
        assert length <= MAX_LENGTH
        x = torch.tensor([tokens[k] + [0] * (length - len(tokens[k])) for k in ids])
        yield ids, x, (x != 0).long()


@torch.inference_mode()
def estimate(model, tokens, indices):
    model.eval()
    res, costs = {}, []
    for keys, x, mask in batches(indices, tokens):
        start, cpu = time.monotonic_ns(), time.process_time_ns()
        scores = model(input_ids=x, attention_mask=mask).logits
        assert scores.shape == (len(keys), len(LABELS)) and torch.isfinite(scores).all()
        res.update(zip(keys, scores.tolist(), strict=True))
        costs.append([len(keys), int(mask.sum()), x.numel(), (time.monotonic_ns() - start) // 1000,
                      (time.process_time_ns() - cpu) // 1000])
    logits = [res.get(i) for i in indices]
    predictions = [max(range(3), key=p.__getitem__) if p else LABELS.index("unknown") for p in logits]
    return {"usage": costs, "scores": logits, "unavailable": logits.count(None)}, predictions


def run(asset, output, mode, smoke):
    assert os.environ["HF_HUB_OFFLINE"] == os.environ["TRANSFORMERS_OFFLINE"] == "1"
    assert os.environ["ADBOT_AI_PROVIDER"] == os.environ["ADBOT_AI_FALLBACK_PROVIDER"] == "disabled"
    started, cpu = time.monotonic_ns(), time.process_time_ns()
    torch.set_num_threads(1)
    torch.set_num_interop_threads(1)
    torch.use_deterministic_algorithms(True)
    torch.manual_seed(SEED)
    verify(HERE.parent / "relations-training/training.jsonl", SUPPLEMENT)
    examples, split, purged = partitions(mode)
    fit = 3405 if mode in EXTENDED else 1503
    assert {k: len(v) for k, v in split.items()} == {"fit": fit, "validation": 567, "long": 390, "controls": 232}
    assert not purged
    model, tok = encoder(asset)
    texts = [(x.pair.premise, x.pair.hypothesis) for x in examples]
    tokens = [tok.encode(*pair).ids for pair in texts]
    parameters = [p for p in model.parameters() if p.requires_grad]
    ids = {k: [examples[i].key for i in indices] for k, indices in split.items()}
    receipt = {"revision": REVISION, "mode": mode, "seed": SEED, "batch": BATCH, "labels": LABELS,
               "inputs": stamp(texts), "ids": ids, "torch": str(torch.__version__),
               "trainable": sum(p.numel() for p in parameters), "purged": purged}
    print("start", mode, receipt["inputs"], len(tokens), receipt["trainable"], flush=True)
    history = []
    out = output / f"{mode}.json"
    checkpoint = output / f"{mode}.safetensors"
    if not smoke:
        output.mkdir(exist_ok=True)
        assert not out.exists() and not checkpoint.exists()
        for part in ("validation", "long", "controls"):
            receipt["initial_" + part] = estimate(model, tokens, split[part])[0]
            print("initial", part, flush=True)
    optimizer = torch.optim.AdamW(parameters, lr=2e-5, weight_decay=.01, foreach=False)
    trainable = [i for i in split["fit"] if len(tokens[i]) <= MAX_LENGTH]
    receipt["over_limit_training"] = len(split["fit"]) - len(trainable)
    counts = Counter(examples[k].label for k in trainable)
    weight = torch.tensor([math.sqrt(len(trainable) / counts[i]) for i in range(len(LABELS))])
    total = EPOCHS * math.ceil(len(trainable) / BATCH)
    assert total <= (860 if mode in EXTENDED else 400)
    warm = math.ceil(total * .08)
    step, best = 0, (-1., 0)

    def resources():
        return {"cpu_s": (time.process_time_ns() - cpu) / 1e9, "wall_s": (time.monotonic_ns() - started) / 1e9,
                "maxrss_kib": resource.getrusage(resource.RUSAGE_SELF).ru_maxrss}

    for epoch in range(EPOCHS):
        model.train()
        trace = []
        for keys, x, mask in batches(split["fit"], tokens, epoch=epoch):
            assert resources()["wall_s"] < 21600
            step += 1
            rate = 2e-5 * min(1., step / warm, (total + 1 - step) / (total + 1 - warm))
            optimizer.param_groups[0]["lr"] = rate
            optimizer.zero_grad(set_to_none=True)
            scores = model(input_ids=x, attention_mask=mask).logits
            y = torch.tensor([examples[i].label for i in keys])
            loss = torch.nn.functional.cross_entropy(scores, y, weight=weight)
            loss.backward()
            norm = torch.nn.utils.clip_grad_norm_(parameters, 1., error_if_nonfinite=True)
            optimizer.step()
            trace.append([step, len(keys), int(mask.sum()), x.numel(), rate, loss.item(), float(norm)])
            if step % 25 == 1 or smoke:
                print("step", step, resources(), flush=True)
            if smoke and step == 2:
                return
        validation, answers = estimate(model, tokens, split["validation"])
        quality = selection(examples, split["validation"], answers)
        if quality > best:
            best = quality
            receipt["selected_epoch"] = epoch + 1
            values = {k: v.detach().contiguous() for k, v in model.named_parameters() if v.requires_grad}
            save_file(values, checkpoint)
        history.append({"epoch": epoch + 1, "training": trace, "validation": validation,
                        "validation_key": quality, **resources()})
        print("validation", epoch + 1, quality, resources(), flush=True)
    assert step == total
    state = model.load_state_dict(load_file(checkpoint), strict=False)
    assert not state.unexpected_keys and all(k.startswith("deberta.embeddings.") for k in state.missing_keys)
    receipt.update(history=history, checkpoint=sha256(checkpoint.read_bytes()).hexdigest())
    for part in ("long", "controls"):
        receipt[part] = estimate(model, tokens, split[part])[0]
    receipt.update(resources())
    with out.open("x") as fp:
        json.dump(receipt, fp, separators=(",", ":"), allow_nan=False)
        fp.write("\n")
    print("selected", receipt["selected_epoch"], best, resources(), flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("asset", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("mode", choices=("role", "objective", *EXTENDED))
    parser.add_argument("--smoke", action="store_true")
    args = parser.parse_args()
    run(args.asset, args.output, args.mode, args.smoke)
