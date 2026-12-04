# Daily Brew: Brew Buddy and order support

## What this is

Daily Brew is a fictional direct-to-consumer coffee brand. This project compares a full knowledge-base prompt with retrieval-based Brew Buddy and includes a local order-support tool using fictional data.

## Quick start

Run commands from the project root in Windows PowerShell. The target is Python 3.10.11 and the project uses the standard library. Set UTF-8 for the terminal session. Create `.env` only if it does not exist, put `GEMINI_API_KEY` in it, and never commit or print the key.

```powershell
py -3.10 -m venv .venv
. .\.venv\Scripts\Activate.ps1
$env:PYTHONUTF8 = "1"
if (-not (Test-Path .env)) { Copy-Item .env.example .env }
```

If PowerShell blocks activation, allow scripts only in this process, then activate again:

```powershell
Set-ExecutionPolicy -Scope Process -ExecutionPolicy Bypass
. .\.venv\Scripts\Activate.ps1
```

| What | Command | URL |
| --- | --- | --- |
| Local demo: storefront, customer chat and orders | `python local_server.py` | `http://127.0.0.1:8000/`<br>`http://127.0.0.1:8000/support.html`<br>`http://127.0.0.1:8000/orders` |
| Part B baseline (15 Gemini calls) | `python baseline.py` | — |
| Part B improved (15 Gemini calls) | `python brewbuddy.py` | — |
| One improved question (1 Gemini call) | `python brewbuddy.py --one "question"` | — |
| Improved held-out run (7 Gemini calls) | `python brewbuddy.py --heldout` | — |
| Part B results after hand marking | `python aggregate.py` | — |
| Generate deterministic Part C data | `python orders_tool\gen_orders.py` | — |
| Standalone order tool (alternative) | `python orders_tool\server.py --today 2026-11-28 --port 8000` | `http://127.0.0.1:8000/` |
| Standalone storefront and chat (alternative) | `python storefront\server.py` | `http://127.0.0.1:8001/` |
| Offline suites | `python -m unittest discover -s storefront -v`; `python -m unittest discover -s orders_tool -v`; `python -m unittest -v test_local_server`; `node --test storefront/test_banner.js` | — |

The Part B commands use Gemini. The three full-run commands overwrite `results_baseline.json`, `results_mine.json`, and `results_mine_heldout.json`, respectively. The results below are from committed runs `169ab39` (baseline) and `f800a01` (improved). `python aggregate.py` needs score sheets marked `good` or `bad`; use `python aggregate.py --skip-marks` to omit marks.

The order server keeps running until Ctrl+C. Its default demo date is `2026-11-28`; `--today YYYY-MM-DD` changes it. The storefront can select a product with `?product=coffee-beans` and preview the offer with `?today=2026-12-10`. Invalid `today` values are ignored. If tests fail with HTTP 400 on localhost behind a proxy, set `NO_PROXY=127.0.0.1,localhost`. If python opens the Microsoft Store, use `py -3.10`.

## Part B setup

The model is `gemini-3.1-flash-lite` on the Gemini free tier. Both versions use `maxOutputTokens` 1024, leave temperature unset, and import the same prompt from `baseline.py`. Output token counts add candidate and thinking tokens as reported by the API.

The KB has 16 entries. `kb-001` to `kb-005` were given verbatim; I wrote `kb-006` to `kb-016`. The eval set has 15 questions and 7 held-out questions (4 plus 3). `heldout2` was written and committed before retrieval v2. Expected answers were committed before optimisation in `f510f76`. I mark answers by hand in the baseline, improved, and held-out score sheets.

## Part B results

| Run | Avg input tokens | Avg output tokens | Cost / 1,000 (USD) | Cost / 1,000 (Rs) | Mean latency (s) | Median latency (s) | Mean latency, one attempt (s) | Rows with attempts > 1 | Retry wait (s) | Cached tokens | Good answers / 15 |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | --- | ---: |
| baseline | 817.67 | 34.67 | $0.256417 | Rs 23.5903 | 2.16 | 1.25 | 2.16 | 0 | 0.00 | 0 (all null) | 15/15 |
| improved | 201.33 | 35.47 | $0.103533 | Rs 9.5251 | 8.80 | 2.46 | 3.88 | 2 | 70.20 | 0 (all null) | 15/15 |

Cost per 1,000 questions is `((avg input tokens / 1,000,000 × input price) + (avg output tokens / 1,000,000 × output price)) × 1,000`. The Google pricing page lists Standard `gemini-3.1-flash-lite` at $0.25 per million input tokens and $1.50 per million output tokens (including thinking tokens); source: https://ai.google.dev/gemini-api/docs/pricing, retrieved 2026-12-04. The conversion is Rs 92 per USD, my own assumption set on 2026-12-02, not an official rate.

No cached-token values were reported in these runs, so caching did not apply in this measurement. The improved run's mean latency was 8.80 seconds, versus 2.16 seconds for baseline; its median was 2.46 seconds, versus 1.25. Without retried improved rows, its mean was 3.88 seconds. Latency did not improve in this run. Different run times and service or network variation may explain this, but that is not proven.

Before retry logic existed, 4 baseline runs failed (3 read timeouts and 1 HTTP 503). The final baseline run had no retries. The improved run needed one retry on 2 of its 22 calls (rows 1 and 6 of the 15-question run) and none in the held-out run.

## Why retrieval

I chose retrieval because the baseline sends the whole knowledge base with each question, so input cost grows as entries are added. Input was almost all of its tokens (about 818 input against about 35 output per question). Retrieval reduces input while keeping the model, prompt, and answer length unchanged. I can also inspect which entries each question received.

### How it works

The improved version uses a short standard-library BM25 search. It removes stopwords and strips one trailing `s` from tokens longer than three characters. A small Hinglish synonym map adds English search terms. A whole-token medical trigger forces in `kb-003`; order-status wording with `order` forces in `kb-004`. Retrieval returns at most three entries and returns none only when no score is above zero and no trigger fires.

## Where retrieval fails

The payment-method question retrieved `kb-011`, `kb-008`, and `kb-006`, which are unrelated matches. The word `use` appears to contribute and was left as-is to avoid tuning to the test set. Hinglish `kitne` and `kaise` map to `how`, a stopword, so those mappings add no search term. Stemming only removes a trailing `s`; there is no abstain gate. I marked the answers myself and not blind, so the 15/15 figures are a rough check, not a measured quality score. I first marked question 13 (cancel before shipping) bad in both versions, then changed both to good after re-reading my expected line. It only forbids promising cancellation after shipping; neither answer does that. Since both versions score 15/15, this set cannot show a quality difference smaller than one question. It supports no obvious loss in quality, not identical quality.

The 7 held-out questions were run on the improved version only; I marked all 7 good. There is no baseline comparison. The first four held-out questions were seen before retrieval v2; only `heldout2` was written before the rerun. The KB has 16 entries, so savings can grow with KB size. Fifteen questions with one run each is a small sample. Baseline and improved runs were on different days, so latency was not measured under identical conditions. The Hinglish products held-out question also retrieved `kb-003` through word overlap alone.

## Storefront and customer chat

Run `python storefront\server.py` from the project root and open `http://127.0.0.1:8001/`. The product page loads its catalog and offer from JSON files; choose another product with `?product=coffee-beans`. Use `?today=2026-12-10` to preview the offer on a date inside its configured range. The date control accepts only real `YYYY-MM-DD` dates. The customer page is at `http://127.0.0.1:8001/support.html` and reuses the Part B retrieval and Gemini call. It does not look up orders. Do not enter personal details in this fictional demo.

The server binds to loopback and serves a fixed list of page, style, script, and JSON paths. It allows at most 24 active HTTP requests, with up to 4 Gemini calls at once and a backlog of 32. When the Gemini slots are full, chat returns 429 and `Retry-After`; when request workers are full, the server returns 503 and `Retry-After`. The browser shows a pending state, prevents duplicate submissions, and stops waiting after 25 seconds. If the browser gives up mid-request, the server's Gemini call continues and can hold one of the 4 slots for up to about 100 seconds. These are configured safeguards; no load test was run and they are not a public capacity guarantee.

## Part C: order support

The local support tool searches a customer's orders by phone, order ID, or AWB. It shows open tickets and editable reply drafts; drafts are not sent. Generate the fictional CSVs with `python orders_tool\gen_orders.py`, then start the order server using the Quick start table.

A shipped order is flagged when its `created_at` date is more than seven days before the selected demo date. `created_at` is used as the ship-date proxy because there is no ship date. Exactly seven days is not flagged. The demo date is `2026-11-28` because the sample data ends on `2026-11-26`, and that date makes DB10231 overdue. Phone numbers with spaces, dashes, `+91`, or a leading `0` are cleaned; order IDs and AWBs match in any case.

The storefront suite has 16 Python tests, the Node banner-date suite has 5 tests, the order-tool suite has 32 tests, and the single-server suite has 12 tests. Run the commands in Quick start. Tests print query plans showing indexed search by order ID, AWB, and customer phone. The phone query uses a small temporary sort for the `order_id` tie-break. SQLite has an order ID primary key, an AWB index, and a composite `(customer_phone, created_at)` index. `shipped_overdue` has no `(status, created_at)` index and would scan at 1 lakh orders. Suggested replies and the overdue list are recomputed per request; precompute them at scale.

## Limitations

Reply drafts are not sent or saved. The shipped draft uses the same wording for overdue orders. The customer storefront and order page are local only. The demo data and offer need review before any live use.

## What I would do with another week

Measure an abstain gate separately. Test an order-status shortcut that makes no LLM call. Run back-to-back latency comparisons. Treat an LLM judge as a bonus, not the primary score. Add more held-out questions, a `(status, created_at)` index, and per-market configuration.

## Dubai

Use a per-market config for currency (AED), language (English and Arabic), and delivery times. Keep one shared base KB with a per-market overlay for entries that differ: delivery in `kb-004`, prices in `kb-016`, and offers in `kb-011`. Read delivery SLAs and prices from config, not from the model. Add Arabic and right-to-left test questions. Project files already use UTF-8. No Dubai delivery time or price is specified here.

## Google terms, pricing, and limits

The following provider statements were checked against the linked official pages on 2026-12-04. Quotes are limited to the relevant wording.

- Rate limits: Google says, “Rate limits are applied per project, not per API key.” Source: https://ai.google.dev/gemini-api/docs/rate-limits (retrieved 2026-12-04). The page says actual limits vary by model and tier and can be viewed in AI Studio. No claim is made that another key adds quota.
- Unpaid-service data use: the terms say Google uses submitted content and generated responses to “provide, improve, and develop Google products and services and machine learning technologies.” Source: https://ai.google.dev/gemini-api/terms (retrieved 2026-12-04). The terms warn, “Do not submit sensitive, confidential, or personal information to the Unpaid Services.”
- Medical and age restrictions: the terms say “18 years of age or older to use the APIs” and restrict clients “likely to be accessed by individuals under the age of 18.” They also prohibit use “to provide medical advice.” Source: https://ai.google.dev/gemini-api/terms (retrieved 2026-12-04). These terms apply to this provider integration; Brew Buddy's safety routing does not change them.
- Pricing: the Standard `gemini-3.1-flash-lite` table lists input at $0.25 and output at $1.50 per million tokens, with thinking tokens included in output. Source: https://ai.google.dev/gemini-api/docs/pricing (retrieved 2026-12-04). Prices and model access can change; current account-specific limits remain unverified here.

## How I used AI

I used two AI tools in separate roles.

1. ChatGPT (the Codex app, which can edit files and run commands on my PC) wrote the code and the README, and drafted the KB entries and test questions, under the rules in AGENTS.md. Those rules set the order of work one phase at a time, said to ask before installing anything or touching files outside the project, and kept secrets, AI_NOTES.md and the logs out of its hands. I approved the KB entries before they were saved.
2. Claude was my reviewer. I pasted ChatGPT's code and output into Claude. It checked them against AGENTS.md and the assignment, and I sent one corrected prompt back at a time.
3. ChatGPT ran the baseline that produced the saved baseline results. I ran the improved runs, the results table with my marks, and the git checks in my own PowerShell.
4. I marked every answer by hand. Neither AI scored answers.
5. To check the AI's work I committed the expected answers before any result (`f510f76`), printed the retrieved entries before paying for answers, named exact files in every commit, and compared the PDF, the data and git hashes myself when ChatGPT's claims did not match.

I also used Antigravity for a read-only review of the finished repo (tests, secret scan, README check). The storefront and customer chat were built after the main work as extras; Part C is my chosen part.

Included in ai-logs: the Codex session chatgpt-setup-and-baseline.txt and the Claude review session claude-prompting.txt. Antigravity's review session is not included. Local folder paths were replaced with `<user>`. The Claude log was copied from my chat shortly before the push, so its last messages may be missing. The mistakes I caught are in AI_NOTES.md and the decisions I made are in DECISIONS.md.
