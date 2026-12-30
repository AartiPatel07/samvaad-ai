# Evaluation report

- Date: 2026-12-31
- Embedding model: gemini-embedding-001 (768 dimensions)
- Chat model: gemini-3.5-flash-lite
- 12 chunks, top_k = 4, 18 questions
- Model time: median 3.3 s, slowest 7.0 s

| Metric | Result |
|---|---|
| Right page ranked first (hit@1) | 14/14 (100%) |
| Right page retrieved (hit@k) | 14/14 (100%) |
| Mean reciprocal rank | 1.000 |
| Correct answers (keyword check) | 14/14 (100%) |
| Right page cited | 14/14 (100%) |
| Unanswerable questions refused | 4/4 (100%) |
| Failed requests | 0 |

| Question | Expected page | Retrieved | Outcome |
|---|---|---|---|
| How many paid leave days does a full-time employee get in a year? | 1 | [1, 2, 4, 3] | correct |
| How many unused annual leave days can I take into next year? | 1 | [1, 2, 4, 9] | correct |
| When do I need a doctor's note for being ill? | 2 | [2, 4, 6, 7] | correct |
| How long is paid leave for the main caregiver of a new baby? | 3 | [3, 1, 4, 2] | correct |
| Do contract workers get paid holidays? | 4 | [4, 1, 2, 3] | correct |
| How many days a week can I work from home? | 5 | [5, 6, 4, 1] | correct |
| What are the core hours in the office? | 6 | [6, 5, 4, 8] | correct |
| How much can I spend on food per day on a business trip? | 7 | [7, 9, 8, 5] | correct |
| After how long are travel claims refused? | 7 | [7, 8, 4, 2] | correct |
| What should I do if my laptop is stolen? | 8 | [8, 7, 6, 5] | correct |
| Is there money for training courses? | 9 | [9, 7, 11, 12] | correct |
| What is the notice period for someone who joined two months ago? | 10 | [10, 5, 12, 11] | correct |
| In which months are performance reviews held? | 11 | [11, 5, 6, 1] | correct |
| What do I get for recommending a friend who is hired? | 12 | [12, 11, 9, 4] | correct |
| What is the CEO's salary? | none | [11, 9, 1, 8] | refused |
| Does the company provide free lunch at the office? | none | [9, 7, 5, 6] | refused |
| What is the capital of France? | none | [3, 6, 1, 2] | refused |
| How many days of bereavement leave are there? | none | [2, 1, 3, 4] | refused |

Limits of this evaluation: a small set of short fictional pages, written by the project itself, and a keyword check instead of a human judge.
