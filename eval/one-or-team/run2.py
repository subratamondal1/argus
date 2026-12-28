import asyncio
import collections
import json
import random
import re
import sys
import time

import run
from run import LLM, PROMPT, AgentLoop, Budget, D

R = random.Random(41)
A1 = [
    "Alder",
    "Birch",
    "Cinder",
    "Dunmore",
    "Eskdale",
    "Farrow",
    "Granby",
    "Hollin",
    "Ivel",
    "Jarrow",
    "Kelso",
    "Larne",
    "Merrow",
    "Norham",
    "Orton",
    "Penrith",
    "Quarley",
    "Ruswarp",
    "Selby",
    "Thirsk",
    "Ulver",
    "Varley",
    "Wansford",
    "Yarrow",
]
A2 = ["Reach", "Point", "Hollow", "Bank", "Cross"]
names = [f"{a} {b}" for a in A1 for b in A2]
R.shuffle(names)
docs, truth = [], {}
for i, n in enumerate(names):
    v = R.sample(range(21, 400), 4)
    truth[n] = v[0]
    docs.append(
        (
            f"station_{i:03d}.md",
            f"# {n} pumping station\n\nThe {n} station was commissioned in {R.randint(1961, 2009)} and serves the {R.choice(['northern', 'southern', 'eastern', 'western'])} district. "
            f"It runs {R.randint(2, 9)} pumps with a combined rating of {R.randint(110, 990)} kilowatts. The filter service interval at {n} was {v[1]} days until the last review. After the review the current filter service interval was set to {v[0]} days. "
            f"The valve service interval is {v[2]} days, and the backup generator is tested every {v[3]} days. Access is through the {R.choice(['main gate', 'river road', 'service lane'])}, and the duty engineer is reached on extension {R.randint(1000, 9999)}.",
        )
    )
run.CH[:] = docs
run.DOCS[:] = [collections.Counter(run.tok(c)) for _, c in docs]
run.LEN[:] = [sum(d.values()) for d in run.DOCS]
run.AV = sum(run.LEN) / len(run.LEN)
run.DF.clear()
run.DF.update(t for d in run.DOCS for t in d)


def q(n, rep):
    S = random.Random(100 * n + rep).sample(names, n)
    return (
        S,
        f"What is the current filter service interval, in days, at each of these {n} pumping stations? Answer with one line per station in the form 'Station: number'.\n"
        + "\n".join(S),
    )


def score(ans, S):
    ok = wrong = 0
    for s in S:
        L = [line for line in ans.splitlines() if s.lower() in line.lower()]
        x = [
            int(m)
            for line in L
            for m in re.findall(
                r"(?<![\w\[])\d{2,3}(?![\w\]])",
                re.sub(r"\[\d+\]", "", line.lower().split(s.lower(), 1)[1]),
            )
        ]
        if truth[s] in x[:1]:
            ok += 1
        elif x:
            wrong += 1
    return ok, wrong


BIG = Budget(max_turns=32, max_tokens=480_000, max_wallclock_s=1200, max_cost_usd=0.50)


async def one(llm, t, b):
    r = await AgentLoop(registry=run.registry(), llm=llm, budget=b, system_prompt=PROMPT).run(t)
    return r.answer, {"stop": r.stop_reason, "turns": r.turns}


ARMS = {
    "one": lambda llm, t: one(llm, t, run.B),
    "one-big": lambda llm, t: one(llm, t, BIG),
    "team": run.team,
}


async def main(models, sizes, reps):
    out = D / "answers2.jsonl"
    done = (
        {
            (r["model"], r["arm"], r["n"], r["rep"])
            for r in map(json.loads, out.read_text().splitlines())
            if not r.get("error")
        }
        if out.exists()
        else set()
    )
    sem = asyncio.Semaphore(9)

    async def job(m, a, n, r):
        if (m, a, n, r) in done:
            return
        async with sem:
            S, t = q(n, r)
            llm = LLM(m, f"t2/{a}/{n}/{r}")
            t0 = time.time()
            rec = {"model": m, "arm": a, "n": n, "rep": r}
            try:
                rec["answer"], rec["meta"] = await ARMS[a](llm, t)
                rec["ok"], rec["wrong"] = score(rec["answer"], S)
            except run.CapHit:
                return
            except Exception as e:
                rec["error"] = f"{type(e).__name__}: {e}"[:300]
            rec |= {
                "cost": round(llm.cost, 6),
                "in": llm.inp,
                "out": llm.out,
                "calls": llm.calls,
                "secs": round(time.time() - t0, 1),
            }
            with out.open("a") as f:
                f.write(json.dumps(rec) + "\n")
            print(
                f"{m.split('/')[1]:26s}{a:8s} N={n:<3d}r{r} ok {rec.get('ok')}/{n} wrong {rec.get('wrong')} ${rec['cost']:.4f} in {rec['in']} calls {rec['calls']} {rec['secs']}s {rec.get('meta')} {rec.get('error', '')}",
                flush=True,
            )

    await asyncio.gather(
        *(job(m, a, n, r) for r in range(reps) for n in sizes for m in models for a in ARMS)
    )
    print("total spent", round(run.spent, 4))


if __name__ == "__main__":
    asyncio.run(
        main(sys.argv[1].split(","), [int(x) for x in sys.argv[2].split(",")], int(sys.argv[3]))
    )
