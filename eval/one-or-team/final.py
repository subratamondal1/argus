import collections
import json
import pathlib

D = str(pathlib.Path(__file__).resolve().parent) + "/"


def L(f):
    return {
        tuple(json.loads(line)["key"]): json.loads(line)["v"]
        for line in pathlib.Path(D + f).read_text().splitlines()
    }


S, T = L("scores.jsonl"), L("scores_b.jsonl")
A = {
    (r["model"], r["arm"], r["id"], r["rep"]): r
    for r in map(json.loads, pathlib.Path(D + "answers.jsonl").read_text().splitlines())
    if not r.get("error")
}
F = {
    k: ["stated" if "stated" in p else "missing" for p in zip(S[k], T[k], strict=False)] for k in S
}
pathlib.Path(D + "final_scores.json").write_text(json.dumps([[list(k), v] for k, v in F.items()]))
ORDER = ["one", "one+check", "team"]
G = collections.defaultdict(list)
for k, v in F.items():
    G[("broad" if k[2][0] == "b" else "narrow", k[0], k[1])].append(
        (v.count("stated"), len(v), A[k])
    )
print("TEST 1")
for g in sorted(G, key=lambda g: (g[0], g[1], ORDER.index(g[2]))):
    X = G[g]
    s = sum(x[0] for x in X)
    n = sum(x[1] for x in X)
    m = len(X)
    print(
        f"{g[0]:7}{g[1].split('/')[1]:27}{g[2]:10} answers {m:2} {s}/{n} {100 * s / n:5.1f}%  ${sum(x[2]['cost'] for x in X) / m:.4f} {sum(x[2]['secs'] for x in X) / m:5.1f}s in {sum(x[2]['in'] for x in X) // m}"
    )
print("misses:")
for k, v in sorted(F.items()):
    if v.count("missing") >= 3:
        print("  ", k, v.count("missing"), "of", len(v), A[k]["meta"])
print("TEST 2")
H = collections.defaultdict(list)
for r in map(json.loads, pathlib.Path(D + "answers2.jsonl").read_text().splitlines()):
    if not r.get("error"):
        H[(r["model"], r["n"], r["arm"])].append(r)
for g in sorted(H, key=lambda g: (g[0], g[1], g[2])):
    X = H[g]
    print(
        f"{g[0].split('/')[1]:27}N={g[1]:<3}{g[2]:8} {[x['ok'] for x in X]} wrong {sum(x['wrong'] for x in X)} ${sum(x['cost'] for x in X) / len(X):.4f} {sum(x['secs'] for x in X) / len(X):.1f}s"
    )
