# One agent or a team: plan, written before any model call (2026-12-28)

**Question.** With the same model, tools and questions, does a planner plus parallel searchers plus writer give better answers than one agent, and at what cost?

**Setups (Argus code, commit 19faf14).**
1. one: a single AgentLoop.
2. one+check: the same loop, then Argus's own reflection step; if it finds gaps, the loop runs again once with the draft and the gaps.
3. team: Argus's Orchestrator (up to 4 searchers, up to 2 rounds).

Same system prompt for the single agent and each searcher. Same budget per loop: 8 turns, 120,000 tokens.

**Search tool.** Argus's rag_search interface over Argus's nine eval documents, split with Argus's chunker and ranked by BM25 in memory instead of Postgres. Same for every setup.

**Questions.** 6 narrow (one document) from Argus's golden set, 6 broad (several documents) written for this test. Each has a checklist of facts taken from the documents, 78 facts in total.

**Score.** Share of checklist facts stated correctly, judged by a model that is not a contestant and does not know the setup. A sample is checked by hand.

**Cost.** The amount OpenRouter bills for each call. Judge cost is reported separately.

**Predictions.**
- P1 narrow: all three within 5 points; team costs at least 3x one.
- P2 broad: team beats one by at least 10 points on the cheaper models.
- P3 one+check closes at least half of that gap.
- P4 a stronger model with one agent beats a cheaper model with a team on broad questions, at similar or higher cost.

**Rule.** "A team is worth it" only if it beats one+check by at least 5 points on broad questions for that model. Every result is reported, including the predictions that fail. Small sample: differences are described, not called significant.

**Limit.** Hard stop at $4.80 across all calls, including pilot and judge.

## Addendum, after the pilot and before any scoring (2026-12-28)
- Correction: the checklist holds 80 facts (21 narrow, 59 broad), not 78.
- The pilot (one narrow and one broad question, three models, $0.18) only checked that the code runs and what it costs. Its answers count as repeat 0.
- Matrix: DeepSeek V4.1 Flash, Kimi K3.2 Flash and GLM 5.4 in all three setups, narrow once and broad twice. Claude Sonnet 5.6 in all three setups, once. GPT-6.3 Astra as one agent on broad questions, once, for P4.
- Reasoning effort: medium for every model. Judge: MiniMax M4.

## Deviation, before scoring (2026-12-28)
The cheap-model matrix cost $3.28, more than the pilot suggested, because GLM teams often ran a second round. The larger models are cut to fit the limit; which questions they get is decided by order (b1, b2, b3...), not by results.

## Judge problem and fix (2026-12-28)
Reading the misses by hand showed MiniMax M4 marking facts "wrong" or "missing" that the answer clearly states, more often against the team. Its scores are not used alone. A second judge (Claude Haiku 5.5) scores every answer; every disagreement, and every fact both call missing, is settled by reading the answer.

## Test 2, written before running it (2026-12-28)
Reason: test 1 had no headroom (one agent was near 100%).
Task: look up one number for each of N invented stations, one document per station, 120 documents. N = 8, 32, 96. Each document holds similar decoy numbers. Scored by exact match, no judge.
Setups: one (8 turns, 120,000 tokens), one-big (32 turns, 480,000 tokens, the budget of four searchers), team (as before).
Models: DeepSeek V4.1 Flash three times, Kimi K3.2 Flash once.
P5: at N = 8 all setups are within 5 points. At N = 96 the team beats "one" by at least 10 points.
P6: at N = 96 "one-big" is within 5 points of the team. If so, the budget explains the gain, not the teamwork.

## Model change at the owner's request (2026-12-28, before these runs)
GPT-6.3 Astra is dropped, so P4 is not tested as planned. Added: GPT-6 Luna (the newest Luna on OpenRouter; there is no 6.3 Luna) in all setups of both tests, once. Claude Sonnet 5.6 runs one and team as matched pairs on broad questions in the order b1, b2, b3... until the limit, so no question is picked by its result.

## Closing runs, written before them (2026-12-28)
- DeepSeek test 2 repeats 2 and 3, as first planned, now saving sub-questions and findings to see where values are lost.
- GPT-6.3 Astra (added back by the owner): one agent on b1 only, matched with Sonnet. A team run would cost about $0.86 and does not fit. One question cannot rank the two models.
- Hard stop raised from $4.80 to $4.95 to finish scoring; the owner's limit is $5.
- GPT-6.2 Sol, same token price as Sonnet 5.6: one and team on b1, once, matched with the Sonnet pair. Stop at $4.93.
