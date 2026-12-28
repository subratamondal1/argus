# One agent or a team: experiment files

Run on 28 December 2026 with Argus at commit `19faf14`. Total model spend: $4.93, of which $0.44 was judging.

| File | What it holds |
|---|---|
| `PLAN.md` | Plan and predictions written before the first model call, then dated additions |
| `FROZEN.sha256` | Checksums of the plan, questions and second test, taken before the runs they cover |
| `questions.json` | Test 1: 12 questions and 80 checklist facts |
| `run.py`, `answers.jsonl` | Test 1: the runner and its 202 answers with cost, tokens and time |
| `run2.py`, `answers2.jsonl` | Test 2: the generated lookup corpus, the runner and its 45 answers |
| `judge.py`, `scores.jsonl`, `scores_b.jsonl` | The judge and the verdicts of the two judge models |
| `adjudicate_index.json`, `final_scores.json` | Facts read by hand, and the final verdicts |
| `final.py` | Prints every result table from the saved files; makes no model calls |
| `ledger.jsonl` | Every billed call |

Print the results: `python3 final.py`. Rerunning the models costs money: set `ARGUS_DIR` to an Argus checkout, `ORK` to an OpenRouter key and `CAPUSD` to a spend limit.

GPT-6.2 Sol has one answer that was read by hand and is not in `final_scores.json`; its team run stopped at the spend limit. The path to the Argus checkout was made configurable after the runs, and the scripts were formatted to this repository's style, so `run2.py` no longer matches its recorded checksum. The questions, prompts, limits and scoring did not change: the formatted code gives the same result for all 45 saved lookup answers and prints the same tables.
