"""Local-only validation of the public diagnostic and optional independent read.

No application, candidate, model, or third-party library required. Output omits
all case details except when --private-diff explicitly requests a scratch file.
"""
from __future__ import annotations

import argparse
from collections import Counter,defaultdict
from hashlib import sha256
import json
from pathlib import Path
from urllib.parse import urlsplit

ROOT = Path(__file__).resolve().parent
LABELS = ("match", "nonmatch", "unknown")
DIFFICULTY = ("simple", "context", "compound")


def require(ok, message):
    if not ok:
        raise ValueError(message)


def read_json(line):
    def parse(pairs):
        value = dict(pairs)
        require(len(value) == len(pairs), "Duplicate JSON keys")
        return value
    return json.loads(line, object_pairs_hook=parse)


def data(path):
    return [read_json(line) for line in path.read_bytes().splitlines()]


def index(path, axis):
    rows = data(path)
    by_id = {r[axis]: r for r in rows}
    require(len(rows) == len(by_id), "Repeated row")
    return by_id


def signature(path):
    return sha256(path.read_bytes()).hexdigest()


def matched(left,right):
    require(left.keys()==right.keys(), "Different identifier sets")


def check(base):
    manifest=read_json((base/"manifest.json").read_bytes())["routing_pairs"]
    for stem in ("inputs", "keys"):
        require(signature(base/f"{stem}.jsonl")==manifest[stem], "Commitment mismatch")
    samples=index(base/"inputs.jsonl","id")
    keys=index(base/"keys.jsonl","id")
    matched(samples,keys)
    require(manifest["count"]==len(samples)==120,"Panel size changed")
    unique=set()
    refs=set()
    groups=defaultdict(list)
    ranks=defaultdict(Counter)
    summary=defaultdict(Counter)
    for uid,sample in samples.items():
        key=keys[uid]
        require(set(sample)=={"id","entity","objective","passages"}, "Unexpected public fields")
        require(8<=len(sample["objective"])<=4000 and bool(sample["entity"].strip()),"Bad objective")
        parts=sample["passages"]
        require(1<=len(parts)<=32 and sum(len(p["text"]) for p in parts)<=16000,"Size")
        view=(sample["objective"],sample["entity"],tuple((p["text"],p["subject"]) for p in parts))
        require(view not in unique,"Duplicate input")
        unique.add(view)
        for p in parts:
            require(set(p)=={"id","text","subject","source"}, "Unexpected passage fields")
            require(p["id"] not in refs and p["text"].strip() and p["subject"].strip(), "Irregular passage")
            refs.add(p["id"])
            url=urlsplit(p["source"])
            require(url.scheme=="https" and url.hostname.endswith(".invalid"), "Non-fixture source")
        cites=key["evidence"]
        require(len(cites)==len(set(cites)) and set(cites)<={p["id"] for p in parts}, "Citations not localized")
        require(key["difficulty"] in DIFFICULTY and key["label"] in LABELS, "Unknown annotation")
        require(bool(cites) or key["label"]=="unknown", "Unjustified decision")
        require(bool(key["reason"].strip()), "Missing annotation")
        require(type(key["contradiction"]) is bool,"Bad adverse status")
        flags=key["flags"]
        require(len(flags)==len(set(flags)), "Repeated annotation")
        require((key["label"]=="unknown")==("ambiguous" in flags), "Unknown flag mismatch")
        require(("conflict" in flags)==(key["label"]=="unknown" and key["contradiction"]), "Conflict mismatch")
        require(("multi_passage" in flags)==(len(parts)>1), "Passage flag mismatch")
        if key["label"]!="unknown":
            require(key["contradiction"]==(key["label"]=="nonmatch"), "Contradiction mismatch")
        elif key["contradiction"]:
            require(len(cites)>=2, "Missing half of a conflict")
        require(bool(key["counterfactual"])!=bool(key["paraphrase"]), "Ambiguous group membership")
        family="counterfactual" if key["counterfactual"] else "paraphrase"
        groups[family,key[family]].append((sample,key))
        ranks[key["domain"]][key["difficulty"]]+=1
        summary[key["difficulty"]][key["label"]]+=1
        summary["classes"][key["label"]]+=1
        summary["members"][family]+=1
        summary["flags"].update(flags)
        summary["citations"][str(len(cites))]+=1
    require(len(groups)==60 and len(ranks)==20,"Group count")
    require(all(r==Counter(simple=2,context=2,compound=2) for r in ranks.values()), "Unexpected strata")
    for (family,_),pair in groups.items():
        require(len(pair)==2, "Broken pair")
        (a,ka),(b,kb)=pair
        require(a["entity"]==b["entity"] and ka["difficulty"]==kb["difficulty"] and ka["domain"]==kb["domain"],"Pair identity")
        if family=="counterfactual":
            require(ka["label"]!=kb["label"] and a["objective"]==b["objective"], "Wrong direction")
        else:
            require(ka["label"]==kb["label"] and a["objective"]!=b["objective"], "Wrong invariant")
    return samples,keys,dict(cases=len(samples),domains=len(ranks),pairs=len(groups),
        objectives=len({r["objective"] for r in samples.values()}),passages=len(refs),**summary)


def projection(base,samples):
    mapping=index(base/"mapping.jsonl","token")
    blind=index(base/"projected.jsonl","token")
    matched(mapping,blind)
    require(len(blind)==len(samples) and {v["id"] for v in mapping.values()}==samples.keys(),"Mapping cardinality")
    for token,row in blind.items():
        original=samples[mapping[token]["id"]]
        require(token not in samples and set(row)=={"token","entity","objective","passages"}, "Invalid masking")
        require(row["objective"]==original["objective"] and row["entity"]==original["entity"], "Different target")
        expected=[{k:p[k] for k in ("subject","source","text")} for p in original["passages"]]
        require(row["passages"]==expected, "Different evidence")
    return {token:row["id"] for token,row in mapping.items()}


def join(base,attempt,diff=None):
    samples,keys,output=check(base)
    mapping=projection(base,samples)
    review=index(attempt,"token")
    matched(mapping,review)
    fields=Counter()
    table={name:{other:0 for other in LABELS} for name in LABELS}
    anomalies=[]
    for token,r in review.items():
        uid=mapping[token]
        k=keys[uid]
        passages=samples[uid]["passages"]
        require(r["label"] in LABELS and type(r["contradiction"]) is bool, "Malformed decision")
        cited=r["evidence"]
        require(isinstance(cited,list) and len(cited)==len(set(cited)) and all(
            type(i) is int and 0<=i<len(passages) for i in cited), "Bad evidence")
        references={passages[i]["id"] for i in cited}
        same_label=r["label"]==k["label"]
        same_evidence=references==set(k["evidence"])
        same_binary=r["contradiction"]==k["contradiction"]
        exact=same_label and same_evidence and same_binary
        table[k["label"]][r["label"]]+=1
        fields.update(label=int(same_label),citations=int(same_evidence),contradiction=int(same_binary),
                      label_and_citations=int(same_label and same_evidence),all=int(exact))
        if not exact:
            author=dict(label=k["label"],evidence=[i for i,p in enumerate(passages) if p["id"] in k["evidence"]],
                        contradiction=k["contradiction"],reason=k["reason"])
            anomalies.append(dict(token=token,initial=author,review=r))
    if diff is not None:
        with diff.open("x",encoding="utf8") as handle:
            for obj in anomalies:
                handle.write(json.dumps(obj,ensure_ascii=False)+"\n")
    n=len(review)
    expected=sum(sum(table[k].values())*sum(table[t][k] for t in LABELS) for k in LABELS)/n**2
    kappa=(fields["label"]/n-expected)/(1-expected)
    output["review"]={"sha256":signature(attempt),"n":n,"agreement":fields,"class_matrix":table,"kappa":round(kappa,6)}
    return output


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--folder",type=Path,default=ROOT)
    parser.add_argument("--review",type=Path)
    parser.add_argument("--private-diff",type=Path)
    args=parser.parse_args()
    if args.review:
        output=join(args.folder,args.review,args.private_diff)
    else:
        output=check(args.folder)[2]
    print(json.dumps(output,indent=2,sort_keys=True))

if __name__=="__main__":
    main()
