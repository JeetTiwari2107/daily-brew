AI NOTES

ChatGPT wrote and ran the code under the rules in AGENTS.md. I used Claude as a second reviewer: I pasted ChatGPT's output into it and sent corrections back. I ran the improved runs and the git checks in my own PowerShell, and I marked the answers by hand. The logs are in ai-logs.

THREE PLACES THE AI GOT SOMETHING WRONG

1. The 503 that the timeout fix missed
   - What happened: the baseline kept failing on slow replies. The first fix only retried timeouts. Then a run failed with an HTTP 503, a server error the fix did not cover.
   - How I caught it: I ran the baseline and read the error. By then four runs had failed (3 read timeouts and 1 HTTP 503), and the run with the fix failed too.
   - How I fixed it: I retry on 500, 502, 503 and 504 as well, with the same limit of 3 tries and 5 seconds between them. Every answer saves how many tries it took and how long it waited, so a retried answer cannot distort the latency numbers. The final baseline run finished with no retries.
   - Evidence: commits cec45ee and aff2b94. results_baseline.json has attempts and retry_wait_s on every row. The README states the retry facts.
   - What I learned: a fix handles the failure you showed it, not the whole kind of failure. After a fix, run it again and ask what else can fail the same way.

2. Retrieval version 1 and the trigger list bug
   - What happened: my first retrieval version treated every word equally, so common words like "is" and "use" decided the ranking. It returned an entry with a score of zero for the laptop question. It missed kb-004 for "My order hasn't arrived" and split "hasn't" into two pieces. It did not match "coupon" to "coupons", and it missed kb-007 for an instant coffee question. In version 2, the medical and order trigger lists were not stemmed while the words in the question were, so "diabetes" would never have forced the doctor warning.
   - How I caught it: my retrieval-only mode prints the entry ids and scores for every question without calling the API, so I read the printout before paying for any answers. For the trigger lists, my follow-up prompt asked ChatGPT to check whether they survive stemming and to run a check on every word.
   - How I fixed it: I removed stopwords and apostrophes, stripped a trailing s, dropped zero-score entries, forced kb-004 for order-status wording, and capped the result at 3 entries. I put the trigger lists through the same stemming function as the question. I added no word from my test questions, because that would be tuning to the test set. After the fix, by my reading of the printout, the needed entry came back for all 13 answerable questions and all 7 held-out questions.
   - Evidence: commit b232b17. The first version was never committed (ChatGPT skipped the checkpoint), so its printout is in ai-logs.
   - What I learned: make the system show what it chose before you pay for answers, and fix the mechanics rather than the individual test question.

3. COLLATE NOCASE and the index
   - What happened: the first order search used COLLATE NOCASE for order ID and AWB lookups. It returned the right rows, and the first tests passed.
   - How I caught it: while reviewing the code with Claude, I learned that a different collation can stop SQLite from using an index. I asked ChatGPT for tests that read EXPLAIN QUERY PLAN.
   - How I fixed it: the search text is uppercased in Python and compared with a plain equals sign. The tests now check that the order ID, AWB and phone lookups all say SEARCH using an index, not SCAN. The plans are printed in the README.
   - Evidence: commit 4b1cecf and the test test_query_plans_search_using_indexes.
   - What I learned: passing tests do not mean it is fast. My answer about 1 lakh orders is only true because the plans show the indexes in use.

A DECISION I MADE AGAINST THE AI

1. Test only where it matters
   - What the AI suggested: the loop prompt I gave ChatGPT asked for one small step, a test with pasted output, and my approval at every step.
   - What I decided: I test only where it uses API quota or where a failure could go unnoticed. That means the baseline run, the retrieval printout, the improved runs, the Part C tests, and git checks before commits.
   - Why: the task has a 12 to 15 hour budget, and testing every file edit took too much time. I kept the checks that protect the numbers. The expected answers were committed before any result, the retrieval printout comes before paid runs, and I checked git status and file hashes before committing.
   - What it cost: some problems showed up later than they would have with a test at every step.