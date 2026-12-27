"""Offline syntactic control, one frozen public instruction per call. No application writes."""
import argparse
import json
from pathlib import Path
import time

import httpx

from .local import local_server
from .trial import HERE, parse, digest, canonical, RULES
from .grade import ROLES, roles, ratio

PROMPT=(
    "Segment the English request. For each role return literal non-overlapping spans copied exactly "
    "from the request without trailing punctuation. Preserve negation and modifiers. Mandatory is the "
    "target noun phrase followed by one span per eligibility requirement, keeping each disjunction "
    "or conditional together. Optional contains each preference including its modality. Fields are "
    "values to return per result, not selection criteria. Coverage is a count or an explicit "
    "exhaustiveness quantifier. Empty arrays for absent roles. No invented text. Return JSON only."
)
SCHEMA=dict(type="object",properties={role:dict(type="array",items={"type":"string"},maxItems=32)
                                     for role in ROLES},required=list(ROLES),additionalProperties=False)


def request(client,q):
    messages=[{"role":"system","content":PROMPT},{"role":"user","content":q}]
    body=dict(model="local",temperature=0,seed=RULES["seed"],max_tokens=220,messages=messages,
              response_format=dict(type="json_schema",json_schema=dict(name="roles",schema=SCHEMA,strict=True)))
    result=client.post("/v1/chat/completions",json=body).raise_for_status().json()
    item=dict(usage={k:result["usage"][k] for k in ("prompt_tokens","completion_tokens")})
    try:
        if result["choices"][0]["finish_reason"]!="stop":
            raise ValueError()
        obj=parse(result["choices"][0]["message"]["content"].encode())
        if set(obj)!=set(ROLES) or any(not isinstance(v,list) or len(v)>32 for v in obj.values()):
            raise ValueError()
        item["roles"]={k:[s for s in v if type(s) is str and s.strip() and s in q] for k,v in obj.items()}
        item["unaligned"]=sum(len(obj[k])-len(item["roles"][k]) for k in ROLES)
    except (ValueError,KeyError,TypeError,AttributeError):
        item["error"]="invalid"
    return item


def data(split):
    folder=HERE/"public"/split
    manifest=parse((folder/"manifest.json").read_bytes())
    raw=(folder/"inputs.jsonl").read_bytes()
    if digest(raw)!=manifest["files"]["inputs.jsonl"]["sha256"]:
        raise ValueError("Input data mismatch")
    seen=set()
    unique={}
    for row in map(parse,raw.splitlines()):
        if row["objective"] not in seen:
            seen.add(row["objective"])
            unique[row["id"]]=row["objective"]
    return unique,manifest


def report(path):
    meta,*predictions=map(parse,path.read_bytes().splitlines())
    qs,m=data(meta["split"])
    raw=(HERE/"public"/meta["split"]/"keys.jsonl").read_bytes()
    if digest(raw)!=m["files"]["keys.jsonl"]["sha256"] or meta["inputs"]!=m["files"]["inputs.jsonl"]["sha256"]:
        raise ValueError("Committed files changed")
    y={r["id"]:r for r in map(parse,raw.splitlines())}
    if list(qs)!=[r["id"] for r in predictions]:
        raise ValueError("Missing predictions")
    metrics={k:{"got":0,"expected":0,"reported":0,"missed":0} for k in ROLES}
    exact=0
    for r in predictions:
        test=roles({"objective":qs[r["id"]]},y[r["id"]],r)
        for k,t in test.items():
            metrics[k]["got"]+=t["right"]
            metrics[k]["expected"]+=t["expected"]
            metrics[k]["reported"]+=t["reported"]
            metrics[k]["missed"]+=len(t["missed"])
        exact+=int(not r.get("unaligned") and not r.get("error")
                   and not any(t["missed"] or t["invented"] for t in test.values()))
    return dict(meta=meta,metrics=metrics,exact=ratio(exact,len(qs)),calls=len(predictions),
                unaligned=sum(bool(r.get("unaligned")) for r in predictions),
                failed=sum(bool(r.get("error"))for r in predictions),
                usage={k:sum(r.get("usage",{}).get(k,0)for r in predictions)
                       for k in ("prompt_tokens","completion_tokens")})


if __name__=="__main__":
    cli=argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--model", type=Path)
    cli.add_argument("--server", type=Path)
    cli.add_argument("--out", type=Path,required=True)
    cli.add_argument("--report",action="store_true")
    args=cli.parse_args()
    if args.report:
        print(canonical(report(args.out)).decode())
    else:
        qs,manifest=data("language")
        with args.out.open("x") as out, local_server(args.server,args.model) as (client,meta):
            print(json.dumps(dict(**meta,code=digest(Path(__file__).read_bytes()),seed=RULES["seed"],
                                  inputs=manifest["files"]["inputs.jsonl"]["sha256"],split="language")),file=out,flush=True)
            for identifier,q in qs.items():
                start=time.monotonic_ns()
                try:
                    result=request(client,q)
                except httpx.HTTPError as exc:
                    result={"error":type(exc).__name__}
                print(json.dumps(dict(id=identifier,**result,elapsed_us=(time.monotonic_ns()-start)//1000)),file=out,flush=True)
