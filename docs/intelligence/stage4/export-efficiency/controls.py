"""Exercise the offline regrader against altered copies of real observations."""
import json
from pathlib import Path
import sys
import tempfile

sys.path.insert(0, str(Path(__file__).resolve().parent))


def main():
    import audit

    if not __debug__:
        raise SystemExit("Run with Python assertions enabled")
    sys.path.insert(0, str(audit.HERE.parent / "throughput"))
    pairs = []
    for tag in audit.VARIANTS:
        cases = {
            "paired": (lambda: audit.direct(tag + "-paired"), [
                ("omission", lambda rows: rows.pop()),
                ("wrong_order", lambda rows: rows[3]["data"][4].update(ordered=False)),
                ("partial", lambda rows: rows[3]["data"][7].update(returned=1999)),
                ("unverified", lambda rows: rows[3]["data"][1].update(receipt=False)),
                ("wrong_workspace", lambda rows: rows[3]["data"][2].update(other=200)),
                ("duplicate", lambda rows: rows[3]["data"][3].update(unique=99)),
            ]),
            "interruptions": (lambda: audit.loss(tag), [
                ("early_exposure", lambda rows: rows[1]["data"].update(before_http=200)),
                ("stale_scratch", lambda rows: rows[2]["data"]["scratch"]["late"].update(retained=True)),
                ("repeated_receipt", lambda rows: rows[5]["data"].update(same_file=False)),
            ]),
            "queues": (lambda: audit.queues(tag), [
                ("write", lambda rows: rows[2].update(writes=1)),
                ("lost_job", lambda rows: rows[2]["jobs"].pop("file00")),
            ]),
        }
        for group, (check, mutations) in cases.items():
            filename = tag + "-" + group + ".jsonl"
            original = (audit.HERE / filename).read_text()
            with tempfile.TemporaryDirectory() as tmp:
                audit.DATA = Path(tmp)
                copy = audit.DATA / filename
                copy.write_text(original)
                check()
                for label, mutate in mutations:
                    rows = [json.loads(line) for line in original.splitlines()]
                    mutate(rows)
                    copy.write_text("\n".join(map(json.dumps, rows)))
                    try:
                        check()
                    except AssertionError:
                        pairs.append([tag, group, label])
                    else:
                        raise RuntimeError(f"Accepted {tag} {group} {label}")
    print(json.dumps(dict(rejected=pairs), indent=2))


if __name__ == "__main__":
    main()
