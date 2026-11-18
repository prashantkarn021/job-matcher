# Job-Matching-Pipeline


## What is this?

This is a python job-matching pipeline that runs on your computer, after doing the setups as given in below sections. You give it your resume (a PDF file) and
it shows you the 5 internships or entry-level jobs that fit your resume the best. For every job
it also tells you why it matched and which skills the job asks for that your resume does not show.

I made it for college students who are looking for internships, co-ops and first jobs in tech
in the United States. It is a school project, so it is a prototype and not a finished product.

[What the web page looks like](docs/webpage.png)

[What the result of web page look like after attaching the needed docs](docs/webpage-result.png)

## How does it work? (the big picture)

```mermaid
graph TD
    subgraph External Datasets
        skills["skills.json"]
        companies["companies.json"]
    end

    subgraph Database
        db[(SQLite data/jobs.db)]
    end

    actor["Student"]

    web["Web Interface app.py"]
    collector["Job Collector<br>run from the command line"]
    reader["Resume Reader"]
    filter["Eligibility Filter"]
    ranker["Hybrid Ranker"]
    explainer["Match Explainer"]
    api["Greenhouse Job Board API"]

    skills -->|skills and synonyms| collector
    skills -->|skills and synonyms| reader
    companies -->|board tokens| collector

    collector -->|board token, content=true| api
    api -->|job postings| collector
    collector -->|jobs, skills, vectors, check times| db

    actor -->|PDF, locations, remote choice,<br>graduation year| web
    web -->|resume PDF bytes| reader
    reader -->|resume text and skills, or error| web

    db -->|available jobs, skills, vectors| filter
    web -->|form choices| filter
    filter -->|suitable jobs with warnings| ranker

    web -->|resume text and skills| ranker
    ranker -->|top 20 jobs with scores| explainer
    explainer -->|top 20 with explanations| web
    web -->|top 5 results or error message| actor
```
[Big picture diagram](docs/diagrams/Level-1-System-Overview.jpg)

In simple words, there are two parts:

1. **Getting the jobs.** A program that I run by hand goes to Greenhouse (a website that
   companies use to post their jobs). It downloads the jobs from 8 companies(for now), throws away the
   ones that are not for students, finds the skills written in each job, and saves everything
   in a small database file on your computer.
2. **Matching.** When you upload your resume on the website, the website reads it and finds the
   skills written on it. It removes the jobs that do not fit your choices. Then it gives every
   job a skills score and a meaning score, mixes the two, and shows the 5 best jobs.

## What you need before you start

- A computer with Windows, Mac or Linux, and an internet connection
- About 3 GB of free space and about 15 to 30 minutes for the first setup
- **Miniconda** (a free program that sets up Python for this project). Step 1 below shows how.
- A resume saved as a **text-based PDF**. This means a PDF made from Word or Google Docs. A photo
  or a scan of paper will not work.
- This project folder on your computer (download it as a ZIP from GitHub and unzip it)

## Setup, step by step

You only do Steps 1 to 5 one time.

### Step 1: Install Miniconda

1. Go to https://docs.anaconda.com/miniconda/ and download the installer for your computer.
2. Open the installer and click **Next** with the normal choices until it finishes.
3. **Windows:** You can use the program called **Anaconda Prompt** or you can even use the terminal in your vs code. Press the Windows key,
   type `Anaconda`, and open "Anaconda Prompt". **Mac or Linux:** open the **Terminal** program.

This opens a window where you type commands. Every command below is typed there, and then you
press Enter.

### Step 2: Go to the project folder

Type `cd` and a space, then the path of the project folder, and press Enter. For example:

```
cd C:\Users\YourName\Downloads\job-matcher
```

Tip: you can type `cd ` and then drag the folder into the window, and it fills in the path.
Every command in this README must be typed while you are inside this folder (the one that has
the file `app.py`).

### Step 3: Create a separate space for this project

```
conda create -n jobmatcher python=3.11 -y
conda activate jobmatcher
```

The first line makes a clean space with Python in it. The second line turns it on. You will know
it worked when the line starts with `(jobmatcher)`.

### Step 4: Install the libraries the project needs

```
pip install -r requirements.txt
```

This downloads a lot of files (including PyTorch, which the AI part needs), so it takes several
minutes. Wait until it stops and the line is ready for typing again. If it ends with red
"ERROR" text, see "**Troubleshooting (If something goes wrong)**" at the bottom.

### Step 5: Download the jobs

```
python -m collector.collection_coordinator
```

This is the "getting the jobs" part. The first time it takes several minutes, because it also
downloads a small AI model (about 90 MB) one time. When it works, you will see one line for each
company, and a last line like this:

```
stripe {'new_or_changed': 10, 'unchanged': 0}
coinbase {'new_or_changed': 23, 'unchanged': 0}
...
available jobs in database: 166
```

The numbers will be different for you, because companies add and remove jobs all the time. A
warning about `HF_TOKEN` or "unauthenticated requests" is normal. Ignore it.

This step creates a file called `data/jobs.db`. That is the database. It is not included in GitHub repo, so
everyone has to make their own with this step.

## Start the website

```
python app.py
```

Then open a web browser (Chrome, Edge, Firefox) and go to:

```
http://127.0.0.1:5000
```

Keep the command window open while you use the website. To stop the website, click on the
command window and press `Ctrl + C`.

## How to use the website

1. Click **Choose file** and pick your resume in PDF.
2. **Locations:** type states or cities, separated by commas, like `California, New York`. Leave
   it empty to search anywhere in the US.
3. **Include remote jobs:** keep it checked if you want jobs that say "Remote".
4. **Graduation year:** for example `2028`.
5. Click **Find matches**. The first search is a little slow because the AI model has to load.

## How to read the results

Each job shows its title, company, location, a link to apply, and these:

- **Final score:** from 0 to 1. Higher is a better match.
- **Skills score:** how many of the skills the job asks for are written on your resume.
  (If a job asks for 5 skills and your resume has 4 of them, this is 0.80.)
- **Meaning score:** how close your whole resume is to the whole job description in meaning,
  even if the words are different. It also goes from 0 to 1.
- **Explanation:** the skills that matched, and the skills the job asks for that your resume
  does not show.
- **Warnings:** for example, the job mentions a Master's degree or a different graduation year,
  or the location is not clear.
- **Last checked:** when I last downloaded this job.

At the top there is a **slider**. It decides how much each score counts. At the start it is
70% skills and 30% meaning. Move it and the best jobs re-sort right away. The two numbers
always add up to 100.

There is also a box called **Skills to consider learning**. It lists skills that many of your top
jobs ask for but your resume does not show.

### What the website removes from your list

- Jobs that ask for 3 or more years of experience
- Jobs whose title asks for a Master's or PhD (for example "PhD Intern"), because this project is made for bachelor's students
- Jobs outside the places you typed (unless they are remote and you kept the box checked)
- Jobs that only say "Remote" with no country are always kept and get a "location unclear" warning.

## The next time you want to use it

Open Anaconda Prompt (or Terminal) and type:

```
cd <the project folder>
conda activate jobmatcher
python -m collector.collection_coordinator --if-needed
python app.py
```

The third line only downloads jobs again if the data is older than 6 hours.

## Changing things

| I want to... | Do this |
|---|---|
| Download the newest jobs | `python -m collector.collection_coordinator` |
| Only download if the data is old | add `--if-needed` at the end |
| Redo every job from scratch | add `--full` at the end (do this after changing `skills.json`) |
| Add or remove a company | edit `config/companies.json` (a list of Greenhouse board names) |
| Add a skill the program should look for | edit `config/skills.json` (a skill name and its other spellings), then use `--full` |

## What is in each file and folder

| File or folder | What it does |
|---|---|
| `web/app.py` | The rendering backend for webpage. It receives the resume and the form, and calls everything else |
| `templates/index.html` | The upload page |
| `templates/results.html` | The results page (with the slider) |
| `collector/api_fetcher.py` | Asks Greenhouse for a company's jobs and tries again if it fails |
| `collector/config_loader.py` | Reads the company list from `config/companies.json` |
| `collector/posting_cleaner.py` | Cleans the job text and drops jobs that are not for students in the US |
| `collector/skill_identifier.py` | Finds known skills in a text |
| `collector/embedding_builder.py` | Cuts text into pieces and turns each piece into numbers that stand for its meaning |
| `collector/job_repository.py` | All the code that saves jobs in, and reads jobs from, the database |
| `collector/collection_coordinator.py` | The manager: for each company it fetches, cleans, finds skills, makes the numbers, and saves |
| `resume/resume_reader.py` | Checks the PDF, pulls out the text, finds the skills |
| `ranker/eligibility_filter.py` | Removes jobs that do not fit your choices |
| `ranker/hybrid_ranker.py` | Calculates the skills score, the meaning score and the final score |
| `ranker/match_explainer.py` | Writes the short explanation for each job |
| `config/companies.json` | The 8 companies: stripe, coinbase, airbnb, doordashusa, spacex, andurilindustries, figma, databricks |
| `config/skills.json` | The skills I look for, with their other names (for example "ML" and "machine learning") |
| `requirements.txt` | The list of libraries to install |
| `data/jobs.db` | The database (made in Step 5, not in GitHub) |
| `docs/` | The level diagrams and screenshots of the webpage and results  |
| `CHANGELOG.md` | What I changed from my Project 1A design, and why |

## Privacy

- Your resume is only kept in the computer's memory while one search runs. It is never saved to
  a file, to the database, or to a log.
- The AI model runs on your computer. Nothing from your resume is sent to the internet.
- The website only opens on your computer (`127.0.0.1`).
- The jobs belong to the companies. It only keep them on the computer for this school project, and
  every result links back to the company's own page.
- GitHub repo does not contain any resume or database.

## What this project cannot do

- It only knows 8 companies. (Add more in `config/companies.json`.)
- It decides if a job is for students by reading only the job title.
- It only finds skills that are in the list (`config/skills.json`), so a skill that is not there is missed.
- It does not read scanned PDFs or photos. It only works for English text based pdf resumes and jobs in the US.
- A job that lists very few skills is counted as if it listed 3, so a short list cannot give a perfect score easily.
- It is made for bachelor's students. It hides jobs that ask for a Master's or PhD, and it warns you when a job's text mentions one.

## Troubleshooting (If something goes wrong)

| What you see | What to do |
|---|---|
| `conda is not recognized` | On Windows, open **Anaconda Prompt** instead of a normal window |
| `ModuleNotFoundError` | You forgot `conda activate jobmatcher`, or Step 4 did not finish. Do them again |
| `No such table: jobs`, or "No module named collector" | You are in the wrong folder. Use `cd` to go to the folder with `app.py` |
| The page says "No suitable jobs found" | Leave **Locations** empty, and make sure you finished Step 5 |
| `NOT_PDF` | The file is not a real PDF. Save your resume as a PDF from Word or Google Docs |
| `UNREADABLE_PDF` | The PDF is a scan, a photo, or has a password. Use a text-based PDF |
| `TOO_LARGE` or `TOO_MANY_PAGES` | The PDF is over 5 MB or over 6 pages |
| "Address already in use (you won't see usually)" | The website is already running in another window. Close it first |
| The first search is slow | Normal. The AI model is loading |
| `An Application Control policy has blocked this file` (Windows) | Windows is blocking a library file. See "Windows blocks a file" just below |

### Windows blocks a file ("Application Control policy")

**What it means:** Windows 11 has a security feature called Smart App Control. It blocks
programs and files that Microsoft does not recognize. On my laptop it blocked a file inside one
of the libraries (scikit-learn), so the AI part could not start. The error showed up when the AI
part started (Step 5, and when the website starts).

**When to turn it off:** only if you see this exact message, only on your own computer, and only
if you are the administrator. If the computer belongs to a school or a job, do not change it.
Ask the person who manages it, or use another computer.

**How I turned it off:**
1. Open **Windows Security** (Go to Settings, and then privacy and security).
2. Click **App & browser control**.
3. Click **Smart App Control settings**, choose **Off**, and confirm.
4. Close the command window, open a new one, and run the command again.

**Good to know:** turning it off makes Windows less careful about unknown programs, so only do
it if you trust what you are running. On newer versions of Windows 11 it can be turned back on
in the same place. On older versions, turning it back on means resetting Windows.

## Design changes and decisions

- Everything I changed from my Project 1A design is in `CHANGELOG.md`.
- **Jobs that only say "Remote":** I keep them and mark them "location unclear". Remote work can
  be done from anywhere, but I do not know which countries the company hires from.
- **8 companies:** my 1A allowed up to 30. I started with 8 to finish on time.
- **What I kept from 1A:** Greenhouse as the source, SQLite with the vectors stored inside it,
  one saved batch per company, the all-MiniLM-L6-v2 model running on my computer, the 70/30
  starting weights, explanations made from text templates, and never
  saving the resume.

## Diagrams

All in the `docs/` folder. The code for each one is in `docs/diagrams.md`.

- `Level-1-System-Overview.jpg` - the whole system
- `Level-2-Job-Collector.jpg`, `Level-2-Resume-Reader.jpg`, `Level-2-Matching (Filter, Ranker, Explainer).jpg` - inside each big part
- `Level-3-Posting-Cleaner.jpg`, `Level-3-Eligibility-Filter.jpg` - inside two small parts
- `webpage.png` and `webpage-result.png` - the results page for a test resume (a made-up resume)

