# Resume-to-Job Matcher (Project 1B)

This is a small web app. You upload your resume (a PDF) and it shows the 5 internships or
entry-level jobs that fit you best. Each result has a short reason and a list of skills the
job asks for that are not on your resume.

## How it works (the simple version)

1. **Collect jobs (a command I run).** The program downloads job postings from the Greenhouse
   Job Board API for 8 companies, keeps the US student-type jobs, finds the skills written in
   each posting, turns the text into numbers that capture its meaning (embeddings), and saves
   everything in a SQLite database.
2. **Upload a resume (the web page).** The app reads the PDF in memory and finds the skills
   written on it. The resume is never saved.
3. **Match.** Jobs that do not fit your choices (location, years of experience, degree) are
   removed. Every other job gets a skill score and a meaning score. These are mixed
   (70% skills, 30% meaning at first) and the best ones are shown.

## Folders

- `app.py` - the web page (Flask)
- `templates/` - the HTML pages
- `collector/` - collects and stores jobs (fetcher, cleaner, skill finder, embedding builder, database code, coordinator)
- `resume/` - reads the resume PDF
- `ranker/` - eligibility filter, scoring, explanations
- `config/` - `companies.json` (the 8 company boards) and `skills.json` (skills and their other names)
- `docs/` - diagrams and screenshots
- `data/` - `jobs.db` is created here automatically (not in Git)

## Install

You need Python 3.10 or newer. Open a terminal in the project folder, then:

```
python -m venv myenv
myenv\Scripts\Activate.ps1
pip install -r requirements.txt
```

On Mac or Linux, use `source myenv/bin/activate` for the second line. The install takes a few
minutes because it includes PyTorch.

## Step 1: collect the jobs

```
python -m collector.collection_coordinator
```

The first run takes several minutes because it turns every job into numbers. It also downloads
the embedding model (about 90 MB) once. Later runs only process new or changed jobs, so they
are fast. Two options:

- `--full` processes every job again (use it after changing `skills.json`)
- `--if-needed` only collects if the data is older than 6 hours

No API key is needed, because Greenhouse job boards are public.

## Step 2: run the app

```
python app.py
```

Open http://127.0.0.1:5000 in a browser. Choose a text-based PDF, fill in the form, and press
**Find matches**. Leave locations blank to search anywhere in the US.

## Reading the results

- **Skills score:** how many of the skills the job asks for are on your resume.
- **Meaning score:** how similar your resume and the job are in meaning (0 to 1).
- **Slider:** changes how much each score counts. The page re-sorts the best 20 jobs and shows the top 5.
- **Skills to consider learning:** skills that the top 20 jobs ask for and your resume does not have.
- **Warnings:** for example, the job mentions a Master's degree or a different graduation year.

## Sample run

![Sample run](docs/sample_run.png)

## Privacy

- The resume is only kept in memory while one search runs. It is not saved to a file, the
  database, or logs.
- The embedding model runs on my own computer, so nothing is sent to a cloud service.
- The app only runs on localhost.
- `.gitignore` keeps PDFs, the database, and my test files out of the repository.

## Known limits

- Only 8 companies (add more in `config/companies.json`).
- The "is this a student job" check only looks at the job title.
- The skills list is made by hand, so a skill that is not in `skills.json` is not found.
- Scanned PDFs do not work (no OCR). English resumes and US jobs only.
- A job that lists very few skills is treated as if it listed 3, so it cannot get a perfect skill score easily.

## Design changes from my 1A

See `CHANGELOG.md`. The diagrams are in `docs/`.