# Change log: differences from my Project 1A design

Format for each item: what 1A said, what the code does now, and why.

## Collecting jobs

**1. Posting Cleaner does more than 1A said**
- 1A: only checks required fields, turns HTML into text, and spots new or existing postings.
- Now: it also keeps only student-type titles (intern, new grad, early career...) in the US or with an unclear location. It also removes company sections (benefits, legal, "about us") and long lines that repeat in many postings of one company.
- Why: the 8 boards gave about 8,000 postings and most were not student jobs. Embedding all of them would be slow. Also "computer vision" showed up in all 64 Anduril jobs only because of one company paragraph, which would have given fake skill matches.

**2. "New or changed" check moved**
- 1A: the Posting Cleaner decides if a posting is new or existing using board and job ID.
- Now: the Collection Coordinator compares the stored `updated_at` with the one from Greenhouse. The database uses board + job ID as the key.
- Why: this needs the database, and the Coordinator already talks to the database.

**3. Jobs that only say "Remote" are kept**
- 1A: unclear eligibility stays "uncertain".
- Now: a job whose location is only "Remote" (no country) is kept and marked "location unclear".
- Why: remote work can be done from anywhere, but I do not know which countries they hire from, so I mark it instead of hiding it.

**4. Extra file: `config_loader.py`**
- 1A: the Collection Coordinator reads the company list.
- Now: a small separate file reads and checks `companies.json`.
- Why: it keeps the Coordinator shorter. It stops with a clear error if the file is missing or wrong.

**5. Only 8 companies**
- 1A: up to 30 companies.
- Now: 8 (Stripe, Coinbase, Airbnb, DoorDash, SpaceX, Anduril, Figma, Databricks).
- Why: time. More can be added in `companies.json` with no code change.

## Reading the resume

**6. Resume Reader returns text and skills only**
- 1A: also finds job titles and dates on the resume.
- Now: only the text and the skills list.
- Why: the dates were only needed for the work-duration math, which I dropped (see 8).

**7. Limits on the PDF**
- 1A: limits on file size, page count, and processing time.
- Now: 5 MB, 6 pages, and a minimum amount of text (so scanned PDFs get a clear error). No processing-time limit.
- Why: size and pages were easy and cover the main risk. I did not have time for a timer.

## Matching

**8. Eligibility Filter works differently**
- 1A: checks location, experience level, and graduation date, and uses resume dates to estimate years worked.
- Now: it checks location, the years of experience written in the posting (3 or more years is removed), and graduation year (only a warning). Job level words like "senior" are removed earlier, during collection.
- Why: estimating years from resume dates was too hard to do reliably in the time I had.

**9. New input: degree level**
- 1A: the student gives locations, remote preference, and graduation date.
- Now: the form also asks for degree (Bachelor's, Master's, PhD). A job with "PhD" or "Master's" in the title is removed for a lower degree, and a job that mentions a Master's or PhD in its text gets a warning.
- Why: in a test, a "PhD Data Scientist, Intern" job showed up in my top 5 for a bachelor's student.

**10. The resume goes to the Ranker, not the Filter**
- 1A: the Resume Reader sends its result to the Eligibility Filter.
- Now: the Filter only uses the form choices. The Web Interface (`app.py`) passes the resume text and skills straight to the Ranker.
- Why: the Filter no longer needs anything from the resume (see 8).

**11. Skill score has a floor**
- 1A: skill score = shared skills divided by skills in the posting.
- Now: divided by whichever is bigger, the posting's skill count or 3.
- Why: a job that only lists 1 or 2 skills could get a perfect score. A Coinbase job with only "llm" was ranked #5.

**12. Top 5 shown, slider and skill-gap box added**
- 1A: the Ranker sends up to 20 results to the Explainer.
- Now: the Ranker and Explainer still handle 20. The page shows the top 5 and has a slider that changes the skills-vs-meaning weights and re-sorts those 20 in the browser. A box lists skills missing from the resume across the 20.
- Why: the assignment asks for the top 5, and I wanted the page to be interactive. Limit: the 20 were chosen at 70/30, so extreme slider settings can miss jobs outside them.

**13. Ranker is one file, with no separate Input Checker**
- 1A: Input Checker, Resume Vector Builder, Skill Comparator, Semantic Scorer, and Result Builder as separate parts.
- Now: they are functions in `hybrid_ranker.py` (`skill_score`, `semantic_score`, `rank_jobs`). There is no separate input checker. A job with no vectors gets a meaning score of 0.
- Why: simpler to read and explain. The Resume Reader is also one file with one function per 1A part.

## Storing and updating

**14. No scheduler**
- 1A: APScheduler collects every 6 hours and on startup if overdue.
- Now: collection is a command I run. `--if-needed` collects only when data is older than 6 hours.
- Why: collection takes minutes, and I did not want it starting by itself during a live demo or while the app is also using the database.

**15. Jobs that disappear are hidden, not flagged**
- 1A: show "availability unconfirmed" on the result.
- Now: the database marks them unavailable, and the page does not show them at all.
- Why: less to build. Each result still shows when the job was last checked.

**16. Only the model name is saved per job**
- 1A: save the model version and the skills-list version.
- Now: only the model name. After changing `skills.json` I run the collector with `--full`.
- Why: simpler.

**17. Config errors stop the program**
- 1A: a missing or invalid `skills.json` or `companies.json` gives a message to the web page or is recorded.
- Now: the program stops and prints the error in the terminal.
- Why: simpler to build.

## Decisions

- **Greenhouse instead of Adzuna.** Adzuna only gives a cut-off description and needs an API key. My matching needs the full text, and Greenhouse gives it with no key.
- **Kept from 1A:** Greenhouse as the source, SQLite with vectors stored in it (WAL mode, one transaction per board), the all-MiniLM-L6-v2 model running locally, the 70/30 weights, template explanations (no LLM), and the resume never being saved.