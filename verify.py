"""Recompute the tables from aggregate records, offline and without third-party packages."""
import argparse
import contextlib
import csv
import hashlib
import io
import json
import math
from pathlib import Path
import sys
import tempfile

import report
import tables
import verify_tables
from diagnostics import summarize as diagnostic
from diagnostics import verify_blend
from shift import summary as transfer

ROOT = Path(__file__).resolve().parent


def check(ok, context):
    if not ok:
        raise ValueError(context)


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def validate_manifest():
    files = (ROOT/"SHA256SUMS").read_text(encoding="utf8").splitlines()
    for entry in files:
        digest, name = entry.split("  ", 1)
        check(sha(ROOT/name) == digest, "Content mismatch in "+name)
    print(f"Verified {len(files)} SHA-256 digests.")


def restore(group, dest):
    base = ROOT/"records"/group
    index = json.loads((base/"index.json").read_bytes())
    data = index["metadata"]
    check(data["items"] == [] and data["mode"] == group, group+" metadata")
    splits = set()
    for uid in index["ids"]:
        rows = json.loads((base/f"{uid}.json").read_bytes())
        for item in rows:
            d = item["desc"]
            k = d["id"],d["seed"]
            check(d["id"]==uid and k not in splits, "Duplicate or misplaced split")
            splits.add(k)
        data["items"].extend(rows)
    check(len(splits) == {"dev":9,"test":35}[group], "Split count")
    path = dest/group/"results.json"
    path.parent.mkdir(parents=True)
    path.write_bytes(json.dumps(data, allow_nan=False).encode("utf8"))
    check(sha(path)==index["sha256"], group+" aggregate digest")
    return data


def compare(x, y, where):
    if isinstance(x,dict) and isinstance(y,dict):
        check(x.keys()==y.keys(), where+" keys")
        for k in x:
            compare(x[k],y[k],where+"/"+str(k))
    elif isinstance(x,list) and isinstance(y,list):
        check(len(x)==len(y), where+" length")
        for j,(a,b) in enumerate(zip(x,y)):
            compare(a,b,where+"/"+str(j))
    elif x != y:
        try:
            if math.isclose(float(x), float(y), abs_tol=1e-13, rel_tol=1e-10):
                return
        except (ValueError,TypeError):
            pass
        raise ValueError(f"{where} differs: {x!r} vs {y!r}")


def compare_file(dest, name):
    def read(p):
        if p.suffix==".json":
            return json.loads(p.read_bytes())
        with p.open(encoding="utf8",newline="") as f:
            return list(csv.reader(f))
    compare(read(dest/name), read(ROOT/name), name)


def check_shift(dest):
    root = ROOT/"shift/results/plans"
    seal = tables.read("shift/results/plans/seal.json")
    data = tables.read("shift/results/plans-scored.json")
    check(sha(root/"seal.json")==data["seal"], "Plan manifest digest")
    keys = set(tables.POOLS)
    pools = data["pools"]
    check(set(pools)==keys, "Transfer pool coverage")
    for name in ["pools.json", *[f"{k}.json" for k in keys]]:
        check(sha(root/name)==seal["files"][name], name+" digest")
    for k in keys:
        plans = json.loads((root/f"{k}.json").read_bytes())
        pool = pools[k]
        check(len(pool["records"])==len(plans)==7, k+" conditions")
        for rec,plan in zip(pool["records"],plans):
            for key in ("temp","rho","L","bounds"):
                compare(rec[key],plan[key],k+" "+key)
            for name,s in rec["scores"].items():
                compare(s["mse"],s["R"]/(2*pool["N"]**2),k+" "+name+" units")
                if "se" in s:
                    check(s["reps"]==4096 and s["se"]>=0, k+" simulation")
                    continue
                components = plan["methods"][name]
                check(all(sum(d["take"])==pool["B"] and w>=0 for w,d in components),k+" quotas")
                compare(sum(w for w,d in components),1,k+" probabilities")
                for field in ("W","P"):
                    compare(sum(w*d[field] for w,d in components),s[field],k+" "+name+" "+field)
    result = transfer.summarize()
    (dest/"shift").mkdir(exist_ok=True)
    (dest/"shift/summary.json").write_text(json.dumps(result,indent=1,allow_nan=False),encoding="utf8")
    compare_file(dest,"shift/summary.json")
    print("Transfer study, single / full at native temperature and 1.10 risk factor")
    for family,rows in result["family"].items():
        print(f'  {family} {rows[0]["single_over"]["full"]:.6f}')
    print("Both sources within the 5% margin:",result["gates"]["full"])


def verify(dest):
    validate_manifest()
    for group in ("dev","test"):
        restore(group,dest)
    with contextlib.redirect_stdout(io.StringIO()):
        report.summarize(dest/"test",dest/"results")
    for f in ("risk","bounds","by_dataset","mc","pools","sensitivity","performance"):
        compare_file(dest,"results/"+f+".csv")
    compare_file(dest,"results/summary.json")
    audit = verify_tables.main(dest/"test",ROOT/"results")
    print(f'Main study: {audit["splits"]} splits, {audit["records"]} settings, {audit["primary"]} primary settings')
    for row in audit["tests"]:
        print(f'  {row["state"]} / {row["method"]}: geometric mean {row["gm"]:.6f}, Holm p {row["holm"]:.6f}')
    with (ROOT/"results/bounds.csv").open(newline="",encoding="utf8") as f:
        breaches = [int(r["exceeds_minimax_factor"]) for r in csv.DictReader(f)
                    if r["state"]=="clean" and r["method"]=="ppi"]
    print(f'Ordinary fixed stratified residual comparator, certified violations: {sum(breaches)} of {len(breaches)}')
    folder = dest/"diagnostics/tables"
    folder.mkdir(parents=True)
    combined = diagnostic.extract(dest/"test",ROOT/"text")
    diagnostic.blends(combined,folder)
    diagnostic.sensitivity(combined,ROOT/"diagnostics",folder)
    with contextlib.redirect_stdout(io.StringIO()):
        verify_blend.main(dest/"test", ROOT/"text",folder)
    for name in ("blend_records","blends","local_records","local_summary"):
        compare_file(dest,"diagnostics/tables/"+name+".csv")
    check_shift(dest)
    tables.export(dest)
    for name in ("shift/by_pool.csv","text/by_domain.csv","figures/values.json"):
        compare_file(dest,name)
    print("PASS. Tables, aggregate transfer results, diagnostics and figure data agree.")


if __name__ == "__main__":
    if not __debug__:
        sys.exit("Please leave assertions enabled.")
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out",type=Path, help="Keep reconstructed records and tables in a new directory.")
    args = parser.parse_args()
    if args.out:
        args.out.mkdir(parents=True,exist_ok=False)
        verify(args.out)
    else:
        with tempfile.TemporaryDirectory() as folder:
            verify(Path(folder))
