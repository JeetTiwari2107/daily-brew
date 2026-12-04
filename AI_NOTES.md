AI NOTES

ChatGPT wrote and ran the code under the rules in AGENTS.md. I used Claude as a second reviewer. I ran the improved runs and the git checks in my own PowerShell, and I marked the answers by hand. The logs are in ai-logs.

PLACES THE AI GOT SOMETHING WRONG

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

4. The first baseline draft would have lost data on a bad run
   - What happened: ChatGPT's first draft of baseline.py set output_tokens to None for the whole row whenever the API left out the thinking-token count. It also wrote results_baseline.json at the end of a run even after a failure, so one bad question could replace a good set of results with an empty file.
   - How I caught it: I reviewed the draft before saving it, with Claude, against the rules in AGENTS.md. I did not catch it by running the code.
   - How I fixed it: missing thinking tokens now count as zero, and a failed run writes only results_baseline.partial.json, prints the failed question and exits with an error. The real results file is never overwritten by a failed run.
   - Evidence: baseline.py in commit 67284fa, the draft and my corrections in ai-logs, and results_baseline.partial.json in .gitignore.
   - What I learned: read AI code for what happens when something goes wrong, not only for the case where everything works.

5. The review tool made wrong findings
   - What happened: Antigravity's read-only review said three things that were not true. It said the assignment requires temperature 0, that load_api_key in baseline.py was unused and should be deleted, and that the Dubai paragraph was missing from the README.
   - How I caught it: I checked each claim against the source. The PDF text never mentions temperature, since that rule is only in my own AGENTS.md. call_llm_details calls load_api_key. The Dubai section was already in the README.
   - How I fixed it: I changed nothing. I kept baseline.py as it was, with the hash 683aaeb31b662d4ca7a58dfd88ecd05c567bdfe1 matching the commit the results came from, and I logged the temperature choice in DECISIONS.md.
   - Evidence: DECISIONS.md items 22 and 23, and the baseline.py hash.
   - What I learned: an AI reviewer can be confidently wrong. Check each finding against the real file, because acting on a wrong one could have broken the baseline.

6. ChatGPT committed after a failing test run
   - What happened: the storefront test suite had two failures. ChatGPT changed the two assertions, ran only those two tests, and committed (2b48f4f) without rerunning the full suite. Its own report then said it should have stopped at the commit gate.
   - How I caught it: I read its final report, which listed the failures and the single-test reruns.
   - How I fixed it: I asked for a clean rerun of the full storefront suite, the order-tool suite and the Node banner test before anything else was committed. The final counts were 16, 32 and 5 passing.
   - Evidence: commit 2b48f4f, the report in ai-logs and the later test output.
   - What I learned: a gate only works if it is checked every time. I now need to see the full suite output, not a summary.

7. The first storefront server served the whole folder
   - What happened: the storefront server served every file in its folder. Anyone could read server.py or a directory listing. It also skipped the Host check on GET requests, even though POST had one, and an overload reply could fail on Windows with a connection reset.
   - How I caught it: Antigravity's review listed the gaps. I confirmed them by reading storefront/server.py.
   - How I fixed it: the server now serves a fixed allowlist of files and returns 404 for everything else. It checks the Host header on GET and POST, and the overload reply reads the request before answering. The chat script handles empty responses and times out after 25 seconds.
   - Evidence: commit 2b48f4f and the tests for blocked files, wrong Host and overload.
   - What I learned: a second reviewer finds things the builder misses.

8. The log scrub missed one spelling of my username
   - What happened: after ChatGPT replaced my folder paths in ai-logs, my own scan still found one line with a different spelling of my username.
   - How I caught it: I ran the path scan myself and traced the hit to line 2690, where a markdown escape had put a backslash into the short folder name.
   - How I fixed it: I replaced that spelling by hand in ai-logs only and ran the scan again.
   - Evidence: the scan output, which was empty after the fix.
   - What I learned: do not rely on a replacement list. Scan again afterwards, and check the result yourself.



A DECISION I MADE AGAINST THE AI

1. Test only where it matters
   - What the AI suggested: the loop prompt I gave ChatGPT asked for one small step, a test with pasted output, and my approval at every step.
   - What I decided: I test only where it uses API quota or where a failure could go unnoticed. That means the baseline run, the retrieval printout, the improved runs, the Part C tests, and git checks before commits.
   - Why: the task has a 12 to 15 hour budget, and testing every file edit took too much time. I kept the checks that protect the numbers. The expected answers were committed before any result, the retrieval printout comes before paid runs, and I checked git status and file hashes before committing.
   - What it cost: some problems showed up later than they would have with a test at every step.

2. Building the storefront and customer chat anyway
   - What the AI suggested: Claude advised skipping the customer chat page, because the assignment does not ask for it and it adds a server that calls the API with my key.
   - What I decided: I built Part A and the chat page as extras, with a rule: cut the chat if it was not fully tested. I kept it after the fixes, the passing tests and my own live test and 375 px check.
   - Why: I wanted the product page to link to the same assistant customers would use, and it showed the data-driven template working end to end.
   - What it cost: more code to explain, and review time near the deadline. Part C stays my chosen part.

3. Not deleting code the review tool called unused
   - What the AI suggested: Antigravity said load_api_key should be deleted, and listed duplicated helpers and a leftover partial results file for cleanup.
   - What I decided: I left all of it in place.
   - Why: load_api_key is called by the shared Gemini function, and baseline.py is the file my committed results and my hash check depend on. Changing it after producing results adds risk without a benefit.
   - What it cost: a little duplicated code remains. I list it in DECISIONS.md.

4. A fixed rupee rate instead of the RBI rate
   - What the AI suggested: Claude suggested using the RBI reference rate on the day of the final run.
   - What I decided: I used Rs 92 per USD and labelled it in the README as my own assumption, with the dollar figures shown beside it.
   - Why: it is simple, and anyone can redo the maths from the dollar figures.
   - What it cost: the rupee column may differ slightly from an official rate on another day.