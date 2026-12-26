"""Export per-method CSVs for the two transfer studies and reconstruct Figs. 2-4."""
import csv
import json
import math
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parent
POOLS = [f"gas{i}" for i in range(4, 11)] + ["har"]
DATASETS = [(159,"MAGIC"), (372,"HTRU2"), (146,"Landsat"), (80,"Optical digits"),
            (59,"Letter"), (81,"Pen digits"), (325,"Drive")]


def read(name):
    return json.loads((ROOT / name).read_bytes())


def save(dest, name, rows):
    path = dest / name
    path.parent.mkdir(exist_ok=True, parents=True)
    with path.open("x", encoding="utf-8", newline="") as fp:
        writer = csv.DictWriter(fp, list(rows[0]), lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)


def text_rows():
    rows = []
    for fold in read("text/transfer.json"):
        methods, simulations = fold["methods"], fold["mc"]
        for m in dict.fromkeys([*methods, *simulations]):
            sim = simulations.get(m, {})
            exact = methods.get(m, {})
            mse = exact.get("pair_mse", sim.get("pair_mse"))
            se = sim.get("MSE_se")
            rows.append(dict(target=fold["domain"], train=fold["train"], pool=fold["test"],
                             disagreements=fold["n"], B=fold["B"], method=m, analytic=int(m in methods),
                             pair_mse=mse, guarded_over_method=methods["guarded"]["pair_mse"] / mse,
                             simulated_pair_mse=sim.get("pair_mse"),
                             simulated_pair_se=None if se is None else se/(2*fold["test"]**2),
                             reps=fold["mc_reps"] if sim else None,
                             hit=sim.get("hit"), regret=sim.get("regret")))
    return rows


def shift_rows(pools):
    rows = []
    for pool in POOLS:
        d = pools[pool]
        for r in d["records"]:
            for name, v in r["scores"].items():
                b = r["bounds"].get(name, [None, None])
                rows.append(dict(pool=pool, train=d["train"], N=d["N"], n=d["n"], B=d["B"],
                                 temp=r["temp"], rho=r["rho"], method=name, analytic=int("se" not in v),
                                 pair_mse=v["mse"], pair_se=v["se"]/(2*d["N"]**2) if "se" in v else None,
                                 reps=v.get("reps"), L=r["L"], P=v.get("P"), R=v["R"], W=v.get("W"),
                                 lower=b[0], upper=b[1], **r["cal"]))
    return rows


def figure_values(data):
    with (ROOT/"results/by_dataset.csv").open(encoding="utf8", newline="") as fp:
        ratios = {(int(r["id"]), r["method"]):float(r["guarded_over_method"])
                  for r in csv.DictReader(fp) if r["state"] == "clean"}
    original = [dict(label=name, values=[ratios[uid,m] for m in ("difference","ppi","no_offset")])
                for uid,name in DATASETS]
    pools = data["pools"]
    curves, cases = {}, []
    for name, keys in [("Gas",POOLS[:-1]), ("HAR",POOLS[-1:])]:
        curves[name] = []
        for i in range(5):
            rec = [pools[k]["records"][i] for k in keys]
            scores = [r["scores"] for r in rec]
            def relative(m, field):
                vals = [s[m][field]/s["fsr"][field] for s in scores]
                return math.exp(sum(map(math.log,vals))/len(vals))
            curves[name].append([rec[0]["rho"], relative("full","mse"), relative("single","mse"),
                                 relative("full","P"), relative("single","P")])
    for name in POOLS:
        s = pools[name]["records"][0]["scores"]
        cases.append(dict(name=name, B=pools[name]["B"],
                          ratios=[[s[m][v]/s["center_mix"][v] for v in ("P","R")] for m in ("single","full")]))
    return dict(seal=data["seal"], original=original, curves=curves, cases=cases)


def export(dest):
    data = read("shift/results/plans-scored.json")
    save(dest, "text/by_domain.csv", text_rows())
    save(dest, "shift/by_pool.csv", shift_rows(data["pools"]))
    path = dest/"figures/values.json"
    path.parent.mkdir(exist_ok=True, parents=True)
    with path.open("x", encoding="utf8", newline="\n") as f:
        json.dump(figure_values(data), f, indent=1, allow_nan=False)
        f.write("\n")


if __name__ == "__main__":
    if len(sys.argv) != 2:
        raise SystemExit("Usage: python -B tables.py NEW_OUTPUT_DIRECTORY")
    export(Path(sys.argv[1]))
