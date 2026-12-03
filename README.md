# Daily Brew: Brew Buddy and order support

## What this is

Daily Brew is a fictional direct-to-consumer coffee brand. This project compares a full knowledge-base prompt with a retrieval-based Brew Buddy and includes a local order-support tool using fictional data.

## Run it in 5 minutes

Use Windows PowerShell from the project root. Python 3.10 or newer is required. The project uses only the standard library.

### Setup

Copy `.env.example` to `.env`. Put `GEMINI_API_KEY` in `.env`; never commit `.env`.

```powershell
Copy-Item .env.example .env
```

### Part B

These commands use the Gemini free tier. The full baseline, normal Brew Buddy, and held-out runs overwrite `results_baseline.json`, `results_mine.json`, and `results_mine_heldout.json`, respectively. The table below comes from committed run `169ab39` (baseline) and `f800a01` (improved).

Baseline: 15 API calls.

```powershell
python baseline.py
```

Improved version: 15 API calls.

```powershell
python brewbuddy.py
```

One-question run: 1 API call; it prints the result.

```powershell
python brewbuddy.py --one "question"
```

Held-out run: 7 API calls.

```powershell
python brewbuddy.py --heldout
```

### Results

`python aggregate.py` needs the score sheets in `eval\` marked `good` or `bad`. Use `--skip-marks` to print the table before hand marking.

```powershell
python aggregate.py
```

### Part C

The seeded generator regenerates identical CSVs.

```powershell
python orders_tool\gen_orders.py
```

Start the local server. It keeps running until Ctrl+C; then open http://127.0.0.1:8000. The demo date defaults to `2026-11-28`; pass `--today YYYY-MM-DD` to change it.

```powershell
python orders_tool\server.py
```

### Tests

```powershell
python -m unittest discover -s orders_tool -v
```

## Part B setup

The model is `gemini-3.1-flash-lite` on the Gemini free tier. Both versions use `maxOutputTokens` 1024; temperature is unset. They use the same model settings and prompt text, imported from `baseline.py`.

Token counts come from the API usage fields. Output tokens equal candidate tokens plus thinking tokens.

The KB has 16 entries. `kb-001` to `kb-005` were given verbatim; I wrote `kb-006` to `kb-016`. The eval set has 15 questions and 7 held-out questions (4 plus 3). `heldout2` was written and committed before retrieval v2.

Expected answers were committed before optimisation in `f510f76`. I mark answers good or bad by hand in `eval\score_baseline.md`, `eval\score_mine.md`, and `eval\score_heldout.md`.

`baseline.py` differs from the starter by adding the Gemini call over `urllib`, a `.env` reader, retries on timeouts and 5xx errors, extra result fields, and a partial-results file on failure. `load_kb` and `SYSTEM_PROMPT` are unchanged.

## Part B results

These figures come from the saved baseline and improved runs. Good answers are marked by hand against eval\expected.md; my marks are in eval\score_baseline.md and eval\score_mine.md.

| Run | Avg input tokens | Avg output tokens | Cost / 1,000 (USD) | Cost / 1,000 (Rs) | Mean latency (s) | Median latency (s) | Mean latency, one attempt (s) | Rows with attempts > 1 | Retry wait (s) | Cached tokens | Good answers / 15 |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | --- | --- |
| baseline | 817.67 | 34.67 | $0.256417 | Rs 23.5903 | 2.16 | 1.25 | 2.16 | 0 | 0.00 | 0 (all null) | 15/15 |
| mine | 201.33 | 35.47 | $0.103533 | Rs 9.5251 | 8.80 | 2.46 | 3.88 | 2 | 70.20 | 0 (all null) | 15/15 |

Cost per 1,000 questions is `((avg input tokens / 1,000,000 × input price) + (avg output tokens / 1,000,000 × output price)) × 1,000`. Input is $0.25 per million tokens and output is $1.50 per million tokens, from the [Google Gemini API pricing page](https://ai.google.dev/gemini-api/docs/pricing), checked 2026-12-02. The conversion is Rs 92 per USD, my own assumption set on 2026-12-02, not an official rate.

No cached-token values were reported in these saved results. Cache behavior is not measured, and no cached-token discount was applied. The improved run's mean latency was 8.80 seconds, versus 2.16 seconds for baseline; its median was 2.46 seconds, versus 1.25. Even without retried improved rows, its mean was 3.88 seconds. Latency did not improve in this run. Free-tier service or network variation is a possible explanation, but that is not proven.

Before retry logic existed, 4 baseline runs failed (3 read timeouts and 1 HTTP 503). The final baseline run had no retries. The improved run needed one retry on 2 of its 22 calls (rows 1 and 6 of the 15-question run) and none in the held-out run.

## Why retrieval

I chose retrieval because the baseline sends the whole knowledge base with every question, so input cost grows with every entry added, and input was almost all of its tokens (about 818 input against about 35 output per question). Retrieval cuts the input without changing the model, the prompt or the answer length. Model routing would add a second model whose quality on medical and order questions I would have to test, caching only helps repeated questions, and skipping the LLM covers one question type. Retrieval is also easy to check: I can print which entries each question received.

### How it works

The improved version uses a short standard-library BM25 search. It removes stopwords and strips one trailing `s` from tokens longer than three characters. A small Hinglish synonym map adds English search terms. A whole-token medical trigger forces in `kb-003`; order-status wording with `order` forces in `kb-004`. Retrieval returns at most three entries. It returns no entries only when nothing scores above zero and no trigger fires.

## Where retrieval fails

The payment-method question retrieved `kb-011`, `kb-008`, and `kb-006`; the saved scores show three unrelated matches. The common word `use` appears to contribute, and it was left as-is to avoid tuning to the test set. The Hinglish words `kitne` and `kaise` map to `how`, which is a stopword, so those mappings add no search term. Stemming only removes one trailing `s`. There is no abstain gate. I marked the answers myself and not blind, so the 15/15 figures are a rough check, not a measured quality score. I first marked question 13 (cancel before shipping) bad in both versions, then changed both to good after re-reading my written expected line, which only forbids promising cancellation after shipping; neither answer does that. Because both versions score 15/15, this set cannot show a quality difference smaller than one question, so it supports no obvious loss in quality, not identical quality.

The 7 held-out questions were run on the improved version only; I marked all 7 good. There is no baseline comparison for them.

The first four held-out questions were seen before retrieval v2. Only `heldout2` was written before the rerun. The KB has 16 entries, so retrieval savings can grow as the KB grows. The baseline and improved comparison has 15 questions with one run each, which is a small sample. The baseline and improved runs were made on different days (commits 169ab39 on 2026-12-02 and f800a01 on 2026-12-03), so latency was not measured under identical conditions. The Hinglish products held-out question also retrieved `kb-003` through word overlap alone.

## Part C: order support

The local support tool searches a customer's orders by phone, order ID, or AWB. It shows open tickets and editable reply drafts; drafts are not sent. Generate the fictional CSV data and start the page with the commands above.

A shipped order is flagged when its `created_at` date is more than seven days before the selected demo date. `created_at` is used as the ship-date proxy because there is no ship date. Exactly seven days is not flagged. The demo date is `2026-11-28` because the sample data ends on `2026-11-26`, and that date makes DB10231 overdue. Phone numbers with spaces, dashes, `+91`, or a leading `0` are cleaned; order IDs and AWBs match exactly in any case. The order-tool suite has 32 tests. Its command is `python -m unittest discover -s orders_tool -v`.

The tests print these query plans:

```text
order_id: SEARCH orders USING INDEX sqlite_autoindex_orders_1 (order_id=?)
awb: SEARCH orders USING INDEX idx_orders_awb (awb=?)
customer_phone newest first: SEARCH orders USING INDEX idx_orders_customer_phone_created_at (customer_phone=?); USE TEMP B-TREE FOR RIGHT PART OF ORDER BY
```

For 1 lakh orders, SQLite has an order ID primary key, an AWB index, and a composite `(customer_phone, created_at)` index. The newest-first phone query uses a small temporary sort for the `order_id` tie-break. `shipped_overdue` has no `(status, created_at)` index and would scan orders at that size. `suggested_replies` and the overdue list are recomputed per request; precompute them at scale.

## Limitations

Reply drafts are not sent or saved. The shipped draft uses the same wording for overdue orders. The page is local only.

## What I would do with another week

Measure an abstain gate separately. Test an order-status shortcut that makes no LLM call. Run a back-to-back latency comparison. Treat an LLM judge as a bonus, not the primary score. Add more held-out questions, add a `(status, created_at)` index, and add per-market configuration.

## How I used AI

I used two AI tools in separate roles.

1. ChatGPT (the Codex app, which can edit files and run commands on my PC) wrote the code and the README, and drafted the KB entries and test questions, under the rules in AGENTS.md. Those rules set the order of work one phase at a time, said to ask before installing anything or touching files outside the project, and kept secrets, AI_NOTES.md and the logs out of its hands. I approved the KB entries before they were saved.
2. Claude was my reviewer. I pasted ChatGPT's code and output into Claude. It checked them against AGENTS.md and the assignment, and I sent one corrected prompt back at a time.
3. ChatGPT ran the baseline that produced the saved baseline results. I ran the improved runs, the results table with my marks, and the git checks in my own PowerShell.
4. I marked every answer by hand. Neither AI scored answers.
5. To check the AI's work I committed the expected answers before any result (f510f76), printed the retrieved entries before paying for answers, named exact files in every commit, and compared the PDF, the data and git hashes myself when ChatGPT's claims did not match.

The full conversations are in ai-logs\. The mistakes I caught are in AI_NOTES.md and the decisions I made are in DECISIONS.md.

## Dubai

Use a per-market config for currency (AED), language (English and Arabic), and delivery times. Keep a shared base KB with a per-market overlay for the entries that differ: delivery in `kb-004`, prices in `kb-016`, and offers in `kb-011`. Read delivery SLAs and prices from config, not from the model. Add Arabic and right-to-left test questions to the eval set. Project files already use UTF-8.
