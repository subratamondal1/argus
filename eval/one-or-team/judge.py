import asyncio
import json
import random
import sys

import run
from pydantic import BaseModel
from run import LLM, D


class Item(BaseModel):
    n: int
    verdict: str


class Out(BaseModel):
    items: list[Item]


S = (
    "You check an answer against a numbered list of facts. For each fact return one verdict: 'stated' if the answer states it, "
    "in any wording, including equivalent numbers; 'wrong' if the answer states something that contradicts it; 'missing' otherwise. "
    "Every specific in the fact must be there: if a fact has two parts and only one is present, it is 'missing'. Judge only what the answer says. Return every fact once."
)
J = sys.argv[1] if len(sys.argv) > 1 else "minimax/minimax-m4"
OUT = D / (sys.argv[2] if len(sys.argv) > 2 else "scores.jsonl")
SAMPLE = int(sys.argv[3]) if len(sys.argv) > 3 else 0


async def main():
    Q = {x["id"]: x for x in json.loads((D / "questions.json").read_text())}
    R = [
        r
        for r in map(json.loads, (D / "answers.jsonl").read_text().splitlines())
        if not r.get("error")
    ]
    done = (
        {tuple(json.loads(line)["key"]) for line in OUT.read_text().splitlines()}
        if OUT.exists()
        else set()
    )
    random.Random(7).shuffle(R)
    sem = asyncio.Semaphore(12)
    if SAMPLE:
        R = R[:SAMPLE]

    async def j(r):
        k = (r["model"], r["arm"], r["id"], r["rep"])
        if k in done:
            return
        F = Q[r["id"]]["facts"]
        async with sem:
            llm = LLM(J, "judge", effort="low", max_tokens=4000)
            msg = [
                {"role": "system", "content": S},
                {
                    "role": "user",
                    "content": "FACTS:\n"
                    + "\n".join(f"{i + 1}. {f}" for i, f in enumerate(F))
                    + "\n\nANSWER:\n"
                    + r["answer"],
                },
            ]
            for _ in range(3):
                try:
                    o = await llm.complete_structured(msg, Out)
                except run.CapHit:
                    return
                except Exception as e:
                    print("judge error", k, str(e)[:120])
                    return
                v = {i.n: i.verdict.strip().lower() for i in o.items}
                if set(v) == set(range(1, len(F) + 1)) and set(v.values()) <= {
                    "stated",
                    "wrong",
                    "missing",
                }:
                    break
            else:
                print("bad verdicts", k)
                return
        with OUT.open("a") as f:
            f.write(json.dumps({"key": k, "v": [v[i + 1] for i in range(len(F))]}) + "\n")

    await asyncio.gather(*(j(r) for r in R))
    print("spent", round(run.spent, 4))


asyncio.run(main())
