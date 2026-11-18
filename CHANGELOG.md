# Change Log: what I changed from my Project 1A design

This file lists everything that is different between my Project 1A design and the code I built
for Project 1B, and why. Anything that is not listed here is built the way my 1A says.
"Part" numbers are the parts of my 1A document.

## A. Tools and setup

**1. Conda instead of venv**
- 1A said (Part 4): use venv and pip to set up the Python space for the project.
- Now: I use a conda environment. I still use pip to install the libraries from `requirements.txt`.
- Why: we learned conda in CS325 and I wanted to practice it. Because of this, the README tells
  people to install Miniconda first.

**2. JavaScript added to the web page**
- 1A said (Part 4): the pages use HTML, CSS and Jinja only.
- Now: the results page has a small amount of JavaScript for the slider (see change 19).
- Why: the slider has to re-sort the jobs inside the browser, and that needs JavaScript.

## B. Collecting and storing jobs

**3. The Posting Cleaner does more**
- 1A said (Part 6): the cleaner checks the needed fields, turns HTML into text, and spots new or old jobs.
- Now: it also keeps only jobs with student-type titles (intern, new grad, early career...) in the
  US or with an unclear location. It also removes company sections (benefits, legal, "about us")
  and long paragraphs that repeat in many jobs of the same company.
- Why: the 8 companies gave about 8,000 jobs and only around 170 were for students. Making AI
  numbers for all of them would be slow. Also, "computer vision" showed up in all 64 Anduril jobs
  only because of one company paragraph, which would have given fake skill matches.

**4. The "new or changed" check moved**
- 1A said (Part 6 and 8): the Posting Cleaner decides if a job is new or already stored.
- Now: the Collection Coordinator compares the saved `updated_at` date with the one Greenhouse
  sends. If they match, the job is not processed again.
- Why: this check needs the database, and the Coordinator is the part that already talks to it.

**5. Duplicates are found by job ID only**
- 1A said (Part 8): the cleaner also compares application links, company, title and location to
  catch duplicate postings.
- Now: a job is identified only by its company board and job ID.
- Why: the same title and location with different job IDs are often separate openings (for
  example, several Stripe "Account Executive" jobs), so removing them would hide real jobs.

**6. One extra file: `config_loader.py`**
- 1A said (Part 6): the Collection Coordinator reads the company list.
- Now: a small separate file reads and checks `companies.json`.
- Why: it keeps the Coordinator shorter and easier to explain.

**7. No 6-hour timer (no APScheduler)**
- 1A said (Part 3 and 4): collect jobs every 6 hours with APScheduler, and also at startup if
  the data is old.
- Now: collection is a command I run (`python -m collector.collection_coordinator`). The option
  `--if-needed` collects only if the data is older than 6 hours.
- Why: the first collection takes several minutes. I did not want it to start by itself in the
  middle of a demo, or while the website is reading the same database.

**8. Jobs that disappear are hidden, not flagged**
- 1A said (Part 3 and 7): a job that is no longer listed is marked "availability unconfirmed"
  and the result shows that warning.
- Now: the database marks it as not available, and the website does not show it.
- Why: less to build. Every result still shows when it was last checked.

**9. Only the model name is saved with each job**
- 1A said (Part 8): save the model version and the skills-list version with each job.
- Now: only the model name is saved. After I change `skills.json`, I run the collector with `--full`
  to redo all the jobs.
- Why: simpler, and `--full` does the same job.

**10. Broken config files stop the program with a message in the window**
- 1A said (Part 6): if `companies.json` or `skills.json` is missing or wrong, the problem is
  recorded or shown on the web page.
- Now: the program stops and prints the problem in the command window.
- Why: simpler to build.

## C. Reading the resume

**11. The Resume Reader returns the text and the skills only**
- 1A said (Part 6 and 7): it also finds job titles and dates on the resume.
- Now: it only returns the cleaned text and the list of skills.
- Why: I only needed the dates to work out how many years someone worked, and I dropped that (see change 14).

**12. Limits on the PDF**
- 1A said (Part 10): limit the file size, the page count and the processing time.
- Now: 5 MB, 6 pages, and a minimum amount of text (so a scan gives a clear error). There is no
  time limit.
- Why: size and pages cover the main risk and were easy. I did not have time to build a timer.

## D. Matching

**13. The resume goes to the Ranker, not to the Filter**
- 1A said (Part 5 and 7): the Resume Reader sends its result to the Eligibility Filter.
- Now: the Filter only uses the choices from the form. The website (`app.py`) hands the resume
  text and skills directly to the Ranker.
- Why: after change 14, the Filter does not need anything from the resume.

**14. The Eligibility Filter works differently**
- 1A said (Part 6 and 9): the Filter checks location, job level and graduation date, and uses
  the work dates on the resume to count how long the student has worked.
- Now: it checks location, the years of experience written in the job (3 or more years is
  removed), and graduation year (only a warning). Words like "senior" are removed earlier, when
  the jobs are collected.
- Why: counting years from the resume dates was too hard to do correctly in the time I had.

**15. Jobs that ask for a Master's or PhD are removed**
- 1A said (Part 1 and 6): the project is for college students, and the Filter checks location, job level and graduation date.
- Now: the Filter also removes jobs whose title asks for a Master's or PhD, and warns when a job's text mentions one. There is no degree question on the form, because I built the project only for bachelor's students specifically, but you can still apply as a master's student, coz you already have qualified degree.
- Why: in a test, there was not enough jobs related specifically to master's student and as we're ignoring the advanced or high level degree in our matching semantics, I removed it coz of more extra works to fix all that.

**16. The skills score has a minimum of 3**
- 1A said (Part 6): skills score = shared skills divided by the skills in the job.
- Now: I divide by the bigger of two numbers: the skills in the job, or 3.
- Why: a job that lists only 1 or 2 skills could get a perfect score. A Coinbase job that
  only listed "llm" was ranked #5.

**17. The Ranker is one file, and it has no separate Input Checker**
- 1A said (Part 6): separate parts for Input Checker, Resume Vector Builder, Skill Comparator,
  Semantic Scorer and Result Builder. A job with bad vectors is skipped.
- Now: they are functions inside `hybrid_ranker.py`. There is no separate input checker. A job
  with no vectors gets a meaning score of 0 instead of being skipped. The Resume Reader is also
  one file with one function for each part.
- Why: easier to read and explain.

**18. Top 5 is shown, and the Ranker keeps 20**
- 1A said (Part 6): the Ranker sends up to 20 results on.
- Now: the Ranker and the explanations still handle 20, and the page shows the top 5.
- Why: the assignment asks for the top 5.

**19. A slider and a "Skills to consider learning" box were added**
- 1A said: the results are a fixed ranked list.
- Now: a slider changes the 70/30 weights and re-sorts the 20 jobs in the browser. A box lists
  skills missing from the resume across those 20 jobs.
- Why: to make the page more interactive and more useful. One limit: the 20 jobs were picked at
  70/30, so at extreme slider settings a job outside these 20 might deserve a place.

## E. Left out

**20. "Nice to have" features were not built**
- 1A said (Part 2): filter results by date posted, and download the results.
- Now: not built.
- Why: they were marked "nice to have", and I used the time on the main goals.