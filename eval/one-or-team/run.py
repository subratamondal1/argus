import asyncio
import collections
import json
import logging
import math
import os
import pathlib
import re
import sys
import time

import httpx
import structlog

from argus.agent import orchestrator as O
from argus.agent.budget import Budget
from argus.agent.loop import AgentLoop
from argus.agent.prompts import _ISOLATION, reflection_messages
from argus.llm import LLMResponse, ToolCallRequest
from argus.rag.chunking import chunk_markdown
from argus.rag.retriever import RetrievedChunk
from argus.tools.rag_search import RagSearchArgs, RagSearchResult
from argus.tools.registry import Permission, ToolRegistry

structlog.configure(wrapper_class=structlog.make_filtering_bound_logger(logging.ERROR))
A = pathlib.Path(os.environ["ARGUS_DIR"])
D = pathlib.Path(__file__).parent
MAX_TOKENS = int(os.environ.get("MAXTOK", "9000"))
KEY = os.environ["ORK"]
CAP = float(os.environ.get("CAPUSD", "4.80"))
LEDGER = D / "ledger.jsonl"
spent = (
    sum(json.loads(line)["cost"] for line in LEDGER.read_text().splitlines())
    if LEDGER.exists()
    else 0.0
)
PROMPT = (
    "You answer strictly from a document corpus, using ONLY the rag_search tool. Do not use outside or prior "
    "knowledge and do not guess. Search as many times as you need, then answer completely: cover every part of the "
    "question and state the specific numbers and names the documents give. If the documents do not cover something, say so."
    + _ISOLATION
)
CH = [
    (f.name, c)
    for f in sorted((A / "eval/corpus").glob("0*.md"))
    for c in chunk_markdown(f.read_text())
]


def tok(s):
    return re.findall(r"[a-z0-9_\-\.]+", s.lower())


DOCS = [collections.Counter(tok(c)) for _, c in CH]
LEN = [sum(d.values()) for d in DOCS]
AV = sum(LEN) / len(LEN)
DF = collections.Counter(t for d in DOCS for t in d)


def bm25(q, k):
    s = []
    for i, d in enumerate(DOCS):
        v = 0.0
        for t in set(tok(q)):
            if t in d:
                v += (
                    math.log(1 + (len(DOCS) - DF[t] + 0.5) / (DF[t] + 0.5))
                    * d[t]
                    * 2.2
                    / (d[t] + 1.2 * (0.25 + 0.75 * LEN[i] / AV))
                )
        s.append((v, i))
    return [
        RetrievedChunk(content=CH[i][1], source_uri=CH[i][0], score=round(v, 3))
        for v, i in sorted(s, reverse=True)[:k]
        if v > 0
    ]


def registry():
    r = ToolRegistry()

    @r.tool(permission=Permission.ALLOW)
    async def rag_search(args: RagSearchArgs) -> RagSearchResult:
        """Search the document corpus. Each result carries its source_uri so you can cite it."""
        return RagSearchResult(query=args.query, chunks=bm25(args.query, args.top_k))

    return r


class CapHit(Exception): ...


def strict(s):
    if isinstance(s, dict):
        if s.get("type") == "object":
            s["additionalProperties"] = False
            s["required"] = list(s.get("properties", {}))
        s.pop("default", None)
        for v in s.values():
            strict(v)
    elif isinstance(s, list):
        for v in s:
            strict(v)
    return s


class LLM:
    def __init__(self, model, tag, effort="medium", max_tokens=MAX_TOKENS):
        self.m, self.tag, self.eff, self.mt = model, tag, effort, max_tokens
        self.cost = 0.0
        self.inp = self.out = self.calls = 0

    async def _post(self, body):
        global spent
        body = {
            "model": self.m,
            "max_tokens": self.mt,
            "usage": {"include": True},
            **({"reasoning": {"effort": self.eff}} if self.eff else {}),
            **body,
        }
        for a in range(4):
            if spent >= CAP:
                raise CapHit()
            try:
                async with httpx.AsyncClient(timeout=300) as c:
                    r = await c.post(
                        "https://openrouter.ai/api/v1/chat/completions",
                        json=body,
                        headers={"Authorization": "Bearer " + KEY},
                    )
                j = r.json()
            except (httpx.HTTPError, ValueError):
                await asyncio.sleep(3 * (a + 1))
                continue
            if r.status_code == 200 and j.get("choices"):
                u = j.get("usage") or {}
                k = float(u.get("cost") or 0)
                spent += k
                self.cost += k
                self.calls += 1
                self.inp += u.get("prompt_tokens", 0)
                self.out += u.get("completion_tokens", 0)
                with LEDGER.open("a") as f:
                    f.write(
                        json.dumps(
                            {
                                "t": time.time(),
                                "tag": self.tag,
                                "model": self.m,
                                "cost": k,
                                "in": u.get("prompt_tokens"),
                                "out": u.get("completion_tokens"),
                                "finish": j["choices"][0].get("finish_reason"),
                                "provider": j.get("provider"),
                            }
                        )
                        + "\n"
                    )
                return j["choices"][0]["message"], u, k
            err = json.dumps(j)[:300]
            if r.status_code in (400, 401, 402, 403, 404):
                raise RuntimeError(f"{r.status_code} {err}")
            await asyncio.sleep(4 * (a + 1))
        raise RuntimeError("retries exhausted")

    async def complete(self, messages, tools=None, *, on_token=None):
        m, u, k = await self._post({"messages": messages, **({"tools": tools} if tools else {})})
        return LLMResponse(
            content=m.get("content"),
            tool_calls=[
                ToolCallRequest(
                    id=c["id"], name=c["function"]["name"], arguments=c["function"]["arguments"]
                )
                for c in (m.get("tool_calls") or [])
            ],
            prompt_tokens=u.get("prompt_tokens", 0),
            completion_tokens=u.get("completion_tokens", 0),
            cost_usd=k,
        )

    async def complete_structured(self, messages, schema):
        last = None
        for _ in range(3):
            m, _, _ = await self._post(
                {
                    "messages": messages,
                    "response_format": {
                        "type": "json_schema",
                        "json_schema": {
                            "name": schema.__name__,
                            "strict": True,
                            "schema": strict(schema.model_json_schema()),
                        },
                    },
                }
            )
            t = (m.get("content") or "").strip()
            t = t[t.find("{") : t.rfind("}") + 1]
            try:
                return schema.model_validate_json(t)
            except Exception as e:
                last = e
        raise RuntimeError(f"structured output failed: {last}")


B = Budget(max_turns=8, max_tokens=120_000, max_wallclock_s=600, max_cost_usd=0.50)
O.research_system_prompt = lambda *_a, **_k: PROMPT  # ty: ignore[invalid-assignment]


async def one(llm, q):
    r = await AgentLoop(registry=registry(), llm=llm, budget=B, system_prompt=PROMPT).run(q)
    return r.answer, {"stop": r.stop_reason, "turns": r.turns}


async def one_check(llm, q):
    a, m = await one(llm, q)
    ref = await llm.complete_structured(reflection_messages(q, a), O.Reflection)
    m["complete"] = ref.is_complete
    if not ref.is_complete and ref.missing:
        a2, m2 = await one(
            llm,
            f"{q}\n\nYour earlier draft:\n{a}\n\nA review found these gaps:\n- "
            + "\n- ".join(ref.missing[:4])
            + "\n\nSearch to close the gaps, then write the full, final answer.",
        )
        if not a2.startswith("[stopped"):
            a = a2
        m["second"] = m2
    return a, m


async def team(llm, q):
    r = await O.Orchestrator(llm=llm, registry=registry(), searcher_budget=B).run(q)
    return r.answer, {
        "rounds": r.rounds,
        "searchers": len(r.findings),
        "findings": [{"q": f.sub_question, "a": f.answer} for f in r.findings],
    }


ARMS = {"one": one, "one+check": one_check, "team": team}


async def main(models, arms, ids, rep, conc):
    Q = {x["id"]: x for x in json.loads((D / "questions.json").read_text())}
    out = D / "answers.jsonl"
    done = (
        {
            (r["model"], r["arm"], r["id"], r["rep"])
            for r in map(json.loads, out.read_text().splitlines())
            if not r.get("error")
        }
        if out.exists()
        else set()
    )
    sem = asyncio.Semaphore(conc)

    async def job(m, a, i, r):
        if (m, a, i, r) in done:
            return
        async with sem:
            if spent >= CAP:
                return
            llm = LLM(m, f"{a}/{i}/{r}")
            t = time.time()
            rec = {"model": m, "arm": a, "id": i, "rep": r}
            try:
                rec["answer"], rec["meta"] = await ARMS[a](llm, Q[i]["q"])
            except CapHit:
                return
            except Exception as e:
                rec["error"] = f"{type(e).__name__}: {e}"[:300]
            rec |= {
                "cost": round(llm.cost, 6),
                "in": llm.inp,
                "out": llm.out,
                "calls": llm.calls,
                "secs": round(time.time() - t, 1),
            }
            with out.open("a") as f:
                f.write(json.dumps(rec) + "\n")
            print(
                f"{m.split('/')[1]:28s}{a:10s}{i} r{r} ${rec['cost']:.4f} in {rec['in']} out {rec['out']} calls {rec['calls']} {rec['secs']}s {rec.get('meta')} {rec.get('error', '')}",
                flush=True,
            )

    await asyncio.gather(
        *(job(m, a, i, r) for r in range(rep) for i in ids for m in models for a in arms)
    )
    print("total spent", round(spent, 4))


if __name__ == "__main__":
    m, a, i, r, c = sys.argv[1:]
    asyncio.run(main(m.split(","), a.split(","), i.split(","), int(r), int(c)))
