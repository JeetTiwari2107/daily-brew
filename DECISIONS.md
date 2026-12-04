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

   (end of item 8)
   - Why: the five given entries must stay word for word, so keywords on only some entries would be uneven. The baseline sends the full file text, so keywords would also change its token count.
   - How I caught it: I read the proposal before approving it.

9. Replaced a held-out question and added a second held-out set (commits f510f76, 988b653)
   - Date: 2026-12-02
   - AI suggestion: ChatGPT's held-out set had a question that repeated Q5's fact (how long after opening).
   - My choice: replace it with the pin-code question. After retrieval v1, write 3 more held-out questions (heldout2) and commit them before v2 ran.
   - Why: once I had seen v1's output, the first 4 held-out questions were no longer unseen.
   - How I caught it: I compared which KB entry each question tests.

10. Rupee rate of Rs 92 per USD
   - Date: 2026-12-02
   - AI suggestion: Claude suggested using the RBI reference rate on the day of the final run.
   - My choice: a fixed Rs 92 per USD, labelled in the README as my own assumption.
   - Why: it is simple, and the README shows the USD figures too, so anyone can redo the maths.
   - How I caught it: not applicable. It was my call, and the README states it.

11. Test only where it matters
   - Date: 2026-12-02
   - AI suggestion: the loop prompt I gave ChatGPT asked for a pasted test after every small step.
   - My choice: test only where it uses API quota or a failure could go unnoticed. That means the baseline run, the retrieval printout, the improved run, the Part C tests and the git checks before commits.
   - Why: the task has a 12 to 15 hour budget, and testing every file edit took too much time.
   - How I caught it: I noticed the loop was slowing me down.

12. created_at as the ship-date proxy
   - Date: 2026-12-02
   - AI suggestion: the data has no ship date, and the loop prompt told ChatGPT to ask me which date to use.
   - My choice: use created_at and say so in the README and in a code comment.
   - Why: it is the only date in the data.
   - How I caught it: I read the data columns.

13. AGENTS.md set to Python 3.10 or newer (commit 67284fa)
   - Date: 2026-12-02
   - AI suggestion: AGENTS.md said Python 3.11 or newer.
   - My choice: change it to 3.10 or newer.
   - Why: my machine runs Python 3.10.11.
   - How I caught it: I checked my Python version.

14. COLLATE NOCASE replaced (commit 4b1cecf)
   - Date: 2026-12-03
   - AI suggestion: the first order search used COLLATE NOCASE for order ID and AWB lookups.
   - My choice: uppercase the search text in Python and use a plain equals sign.
   - Why: a different collation can stop SQLite from using the index, which would make my answer about 1 lakh orders untrue.
   - How I caught it: Claude spotted it when I reviewed the code with it. I then asked for EXPLAIN QUERY PLAN tests, and they now show all three lookups use an index.

15. Reply drafts rewritten (commit 4b1cecf)
   - Date: 2026-12-03
   - AI suggestion: the first reply drafts ended with "contact the support team with your order number".
   - My choice: drafts now state the known status, courier and AWB, and never send the customer back to support.
   - Why: support is the one sending the reply, so telling the customer to contact support makes no sense.
   - How I caught it: I read the draft wording before approving it.

16. T501 message kept in lowercase (commit 4b1cecf)
   - Date: 2026-12-03
   - AI suggestion: ChatGPT said the PDF shows "Where is my order??" with a capital W in ticket T501.
   - My choice: keep "where is my order??" in lowercase.
   - Why: the capital W is in the page heading, not in the CSV block.
   - How I caught it: I checked page 6 of the PDF, both the text and the rendered page. The tests now check the sample rows field by field.

17. Q13 re-marked (commits d78423b, b83bd9c)
   - Date: 2026-12-03
   - AI suggestion: none. This was my own marking.
   - My choice: I first marked Q13 (cancel before shipping) bad in both versions, then changed both to good. I did not edit expected.md.
   - Why: my written line only forbids promising cancellation after shipping, and neither answer does that. The README says I changed it.
   - How I caught it: I compared the answers with the line I had committed before optimising.

18. Built the storefront and customer chat as extras, and kept the chat only after testing it (commit 2b48f4f)
   - Date: 2026-12-03 to 2026-12-04
   - AI suggestion: Claude advised skipping the chat page, because the assignment does not ask for it and it adds a server that calls the API.
   - My choice: I built Part A (product page and offer banner) and a customer chat page anyway, then set a rule: cut the chat if it was not fully tested. I kept it after the fixes, the passing tests and my own live test and 375 px check.
   - Why: I wanted the storefront to link to the same assistant. The cost is more code to explain and review time before the deadline.
   - How I caught it: not applicable. It was a scope call, and Part C stays my chosen part.

19. Offer banner uses BREW10, not the PDF's BREW15
   - Date: 2026-12-03
   - AI suggestion: the assignment's example is "Flat 15% off with code BREW15".
   - My choice: the banner says 10% off with code BREW10, from storefront/data/offer.json.
   - Why: my knowledge base (kb-011) says BREW10 at 10%, so the shop and Brew Buddy must agree.
   - How I caught it: I compared the banner example with kb-011.

20. Dropped the backup-key fallback
   - Date: 2026-12-04
   - AI suggestion: ChatGPT built a fallback to a second Gemini key after a 429.
   - My choice: remove it and restore baseline.py to the committed version, with hash 683aaeb31b662d4ca7a58dfd88ecd05c567bdfe1, unchanged since commit aff2b94.
   - Why: Google's limits are per project, not per key, so a second key only helps from a second project. A forum post I found quotes the API terms against circumventing limits, and I could not confirm the current wording. It also changed the file my results depend on, and its tests were failing.
   - How I caught it: Claude pointed out the per-project limits and the baseline.py risk, and I checked ChatGPT's own note that limits are per project.

21. Security fixes on the storefront server
   - Date: 2026-12-04
   - AI suggestion: ChatGPT's first storefront server served the whole folder, so server.py and directory listings were visible, and GET requests had no Host check.
   - My choice: replace it with a fixed allowlist of files, a Host check on GET and POST, a fix for the Windows overload bug, and a chat script that handles empty responses and times out after 25 seconds.
   - Why: serving source files and listings is a real exposure. The overload bug made one test flaky.
   - How I caught it: Antigravity's read-only review found the gaps. I confirmed them by reading server.py, and the new tests check each one.

22. Checked Antigravity's findings before acting on them
   - Date: 2026-12-04
   - AI suggestion: Antigravity said to delete load_api_key as unused, that the PDF requires temperature 0, and that the Dubai paragraph was missing.
   - My choice: reject all three.
   - Why: load_api_key is called by call_llm_details, and deleting it would break the baseline. The PDF never mentions temperature. The Dubai section was already in the README.
   - How I caught it: I checked each finding against the code, the PDF text and the README.

23. Left temperature unset although my AGENTS.md says 0
   - Date: 2026-12-04
   - AI suggestion: none. This was my own call.
   - My choice: keep it unset in both versions and say so in the README.
   - Why: both versions use identical settings. Changing it would mean re-running both evaluations and re-marking, which would also replace the committed results (169ab39, f800a01), and I did not have time to do that properly.
   - How I caught it: Antigravity raised it, and I checked AGENTS.md and the PDF.

24. Left small duplicate code alone
   - Date: 2026-12-04
   - AI suggestion: Antigravity listed duplicated helpers across the two servers and a leftover results_baseline.partial.json.
   - My choice: change none of it.
   - Why: the duplicates are small and harmless, the partial file is gitignored, and editing code after producing results adds risk without a benefit.
   - How I caught it: I read the list and weighed each item.

25. Removed local paths from the AI logs, and checked secrets myself
   - Date: 2026-12-04
   - AI suggestion: ChatGPT's scrub missed one spelling of my username, and it correctly refused to open .env for the key scan.
   - My choice: replace my folder paths with <user> in ai-logs only, fix the missed spelling by hand, and run the key scan myself over every file, with both keys from .env checked and no hits. I recorded the replacement in ai-logs\README.txt.
   - Why: AGENTS.md says to remove local paths and secrets before pushing, and the AI should not read .env.
   - How I caught it: my path scan still printed a hit, so I traced the spelling.

26. How the README describes the review sessions (write the one that is true)
   - Date: 2026-12-04
   - AI suggestion: none.
   - My choice, version A: add the Claude and Antigravity sessions to ai-logs so the README and the folder agree.
   - My choice, version B: say in the README and in ai-logs\README.txt that those review sessions are not included, and only the Codex sessions are.
   - Why: the README must not claim logs that are not in the folder.
   - How I caught it: I compared the README with the ai-logs folder.