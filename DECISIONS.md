# Decisions

| date | AI suggestion | my choice | why | how I caught it |

DECISIONS LOG

Each item is a time I rejected, changed or overruled an AI suggestion, or made a call the AI did not make. ChatGPT wrote the code. Claude is the second AI I used to prompt and review ChatGPT's work. Commit hashes are in the git history.

1. Retry only on timeouts, then also on server errors (commits cec45ee, aff2b94)
   - Date: 2026-12-02
   - AI suggestion: the first fix retried timeouts only.
   - My choice: retry timeouts and HTTP 500, 502, 503 and 504, up to 3 attempts, 5 seconds apart, and record attempts and retry_wait_s for each question.
   - Why: the failures came from Google's side. Four early baseline runs failed (3 read timeouts, 1 HTTP 503). Recording the waits keeps the latency numbers honest.
   - How I caught it: I ran the baseline and read the error. The 503 showed the timeout fix wasn't enough.

2. Retrieval v1 needed fixes, so I made only general ones (commit b232b17)
   - Date: 2026-12-02
   - AI suggestion: ChatGPT's first retrieval version, plain BM25 over every word.
   - My choice: fix the mechanics only. Stopwords, strip a trailing s, remove apostrophes, drop entries with a zero score, force kb-004 when "order" appears with a status word, and return at most 3 entries. I added no word taken from my test questions.
   - Why: a fix aimed at one question's wording is tuning to the test set, and it would make the results look better than they are.
   - How I caught it: the retrieval-only mode prints entry ids and scores for every question at no API cost. It showed a zero-score entry for the laptop question, kb-004 missing for "My order hasn't arrived", "coupon" not matching "coupons", and kb-007 missing for the instant coffee held-out question. v1 was never committed, because ChatGPT skipped the checkpoint, so its printout is in ai-logs.

3. Removed three synonym entries (commit b232b17)
   - Date: 2026-12-02
   - AI suggestion: Claude suggested adding kab, nahi and kahan, mapped to when, not and where.
   - My choice: remove them. Keep only der to late and mila to received.
   - Why: the search drops stopwords from the KB text, so a query word mapped to a stopword can never match anything. It only adds noise.
   - How I caught it: I read the synonym list next to the stopword list in ChatGPT's output.

4. Trigger lists had to be stemmed too (commit b232b17)
   - Date: 2026-12-02
   - AI suggestion: ChatGPT kept the medical and order trigger lists as plain words, but stemmed the words in the question.
   - My choice: run the trigger lists through the same stemming function when the module loads, and run a check on every trigger word.
   - Why: "diabetes" becomes "diabete" after stemming, so the doctor warning would never fire for that word. That is a safety hole, not a ranking detail.
   - How I caught it: my follow-up prompt asked ChatGPT to check whether the trigger lists survive stemming and to run the check inline.

5. Left the payment question (Q15) unpatched
   - Date: 2026-12-02
   - AI suggestion: none. This was my own call.
   - My choice: I did not add "use" to the stopwords, even though it makes three unrelated entries come back for that question.
   - Why: adding it would be fitting a fix to one test question. The model still said it was not sure, and I marked Q15 good in both versions. I report the problem in the README instead.
   - How I caught it: the retrieval printout. I wrote it up in the README on 2026-12-03.

6. KB entries I rejected or changed (commit 67284fa)
   - Date: 2026-12-02
   - AI suggestion: ChatGPT proposed placeholder entries for payment methods and support hours ("to be confirmed"). Its kb-016 said "The sample orders imply...". kb-009 said "whole coffee beans". kb-011 said "coffee products only".
   - My choice: no placeholders. kb-016 became a plain sentence for customers. kb-009 says "coffee beans". I dropped the "coffee products only" line.
   - Why: a bot would repeat a placeholder to a customer. Leaving payment methods out turns Q15 into a real "KB can't answer" test. "Whole" and "coffee only" were claims I could not back up.
   - How I caught it: I read every KB proposal before it was saved.

7. Added one sentence to kb-010 (commit 67284fa)
   - Date: 2026-12-02
   - AI suggestion: kb-010 only said to ask for a refund within 7 days of delivery.
   - My choice: add one sentence saying that if the order has not arrived, the customer should contact support with the order number.
   - Why: "7 days from delivery" does not cover an order that never arrived, like ticket T502. I treat the sentence as invented policy.
   - How I caught it: I compared the entries with my test questions and the sample tickets.

8. No keyword lines in the KB files (commit 67284fa)
   - Date: 2026-12-02
   - AI suggestion: ChatGPT proposed keyword lines for kb-006 to kb-010.
   - My choice: no keyword lines. All Hinglish handling sits in one synonym map in the code.
   - Why: the five given entries must stay word for word,