# Resume-to-Job Matcher

![CI](https://github.com/prashantkarn021/job-matcher/actions/workflows/ci.yml/badge.svg)

A small web app that reads a student's resume (a text-based PDF) and shows the 5 internships or
entry-level jobs that fit it best. For every job it explains the match and lists the skills
the job asks for that the resume does not show.

It collects jobs from the public Greenhouse Job Board API for 8 companies, keeps the US student-type
jobs, saves them in SQLite together with AI vectors (all-MiniLM-L6-v2, running on your own machine),
and matches them to a resume with two scores: **skills** (exact) and **meaning** (similarity).

This is CS325 Software Engineering project. Project 2 is a **refactoring** of Project 1:
same behavior, better design (SOLID), tests, Docker and CI.
See [REFACTORING.md](REFACTORING.md) for what changed and why.

## Contents

1. [Architecture](#architecture)
2. [Project structure](#project-structure)
3. [Run it with Docker (fastest)](#run-it-with-docker-fastest)
4. [Run it on your computer](#run-it-on-your-computer)
5. [Run the tests](#run-the-tests)
6. [Continuous integration](#continuous-integration)
7. [Configuration](#configuration)
8. [Privacy and security](#privacy-and-security)
9. [Known limits](#known-limits)
10. [Troubleshooting](#troubleshooting)

## Architecture

Two pipelines share one SQLite database. They never call each other.

- **Collect (a command):** Greenhouse → clean and filter → find skills → make vectors → SQLite
- **Match (the website):** resume PDF → skills → filter jobs → score and rank → explain → page

Every class depends on small interfaces (`core/interfaces.py`). The real tools (Greenhouse, MiniLM,
SQLite, pypdf) are chosen in one file, `bootstrap.py`. Tests plug in fakes instead.

![UML class diagram](docs/uml_class_diagram.png)

![UML sequence diagram](docs/uml_sequence_diagram.png)

You can also checkout the mermaid source code of both diagrams in `docs/class_diagram.mmd` and `docs/sequence_diagram.mmd`, if the diagram above not let you zoom-in to view clearly.

## Project structure

```
bootstrap.py                    composition root: builds the real objects
core/                           interfaces and small data classes
collector/                      collecting jobs
    api_fetcher.py                GreenhouseJobSource
    json_file_source.py           JsonFileJobSource (a second source, works offline)
    posting_cleaner.py            PostingCleaner and its helper classes
    skill_identifier.py           SkillIdentifier
    embedding_builder.py          MiniLMEmbedder, SectionSplitter
    job_repository.py             SqliteJobRepository
    collection_coordinator.py     CollectionCoordinator
    cli.py                        command: python -m collector.cli
resume/resume_reader.py         ResumeReader (PDF -> text and skills)
ranker/                         EligibilityFilter + rules, HybridRanker, MatchExplainer
services/matching_service.py    MatchingService: one whole search
web/                            Flask app (app.py) and HTML templates
config/                         companies.json, skills.json
tests/                          374 tests (see below)
docs/                           diagrams and screenshots
Dockerfile, docker/             container image
.github/workflows/ci.yml        GitHub Actions
```

## Run it with Docker (fastest)

You only need [Docker Desktop](https://www.docker.com/products/docker-desktop/) (running).

```bash
docker pull prkarn/job-matcher:latest
docker run --rm -p 5000:5000 prkarn/job-matcher:latest
```

Open **http://localhost:5000**, upload a text-based PDF resume, and press *Find matches*.

The image already contains a snapshot of the jobs and the AI model, so it works without internet.
(A message about "offline mode" at start-up is normal.)

To refresh the jobs inside Docker and keep them, use a volume:

```bash
docker run --rm -v jobmatcher-data:/app/data prkarn/job-matcher:latest collect
docker run --rm -v jobmatcher-data:/app/data -p 5000:5000 prkarn/job-matcher:latest
```

Build the image yourself (the first build takes a while because of PyTorch):

```bash
docker build -t prkarn/job-matcher:latest .
```

## Run it on your computer

You need Python 3.11. Conda is used here, but any virtual environment works.

```bash
conda create -n jobmatcher python=3.11 -y
conda activate jobmatcher
pip install -r requirements.txt
```

1. **Collect the jobs** (the first run takes a few minutes and downloads the AI model once, about 90 MB):

   ```bash
   python -m collector.cli
   ```

   Options: `--full` processes every job again, `--if-needed` only collects when the data is older than 6 hours.
   A second run is fast, because unchanged jobs are skipped.

2. **Start the website:**

   ```bash
   python -m web.app
   ```

   Open **http://127.0.0.1:5000**.

## Run the tests

```bash
pip install -r requirements-dev.txt
python -m pytest
```

You should see about 373 passed and 1 "xfailed". The xfail is a documented known limitation (`DE` can mean
Delaware or Germany). Other useful commands:

```bash
python -m pytest -m "not integration"        # skip the tests that load the real AI model (faster)
python -m pytest --cov=collector --cov=core --cov=ranker --cov=resume --cov=services --cov=web --cov=bootstrap --cov-branch --cov-report=term-missing
```

No test needs the internet. The Greenhouse API, the AI model, the PDF reader and the database are replaced
by fakes (`tests/fakes.py`). The tests marked `integration` use the real model when it is installed and are
skipped automatically when it is not.

## Continuous integration

`.github/workflows/ci.yml` runs on every push and pull request. It installs a light list of libraries
(`requirements-ci.txt`, no PyTorch), runs all tests, prints the coverage and fails if coverage drops below 90%.

## Configuration

| What | Where |
|---|---|
| Companies to collect from (Greenhouse board names) | `config/companies.json` |
| Skills to look for, and their other spellings | `config/skills.json` (run `python -m collector.cli --full` after changing it) |
| Database file | `JOBMATCHER_DB` (default `data/jobs.db`) |
| Web address and port | `HOST` (default `127.0.0.1`) and `PORT` (default `5000`) |

## Privacy and security

- The resume is processed in memory. It is never saved, logged or shown back (there are tests for this).
- The AI model runs locally. Nothing from the resume is sent anywhere.
- Job data from outside is treated as untrusted: wrong types are skipped, only `http(s)` links are accepted,
  board names are checked, and everything shown in a page is escaped.
- The web pages send `nosniff`, `X-Frame-Options`, `Referrer-Policy` and `no-store` headers.
- No secrets are in the code. The Docker image runs as a normal user.

## Known limits

- Only 8 companies, and "student job" is decided from the job title only.
- Only skills listed in `config/skills.json` are found.
- Scanned PDFs are not supported (no OCR). English resumes and US jobs only.
- No login, no CSRF token and no rate limit: it is meant to run on one computer for now.
- The Flask server is the development server, not a production one.

## Troubleshooting

| Problem | What to do |
|---|---|
| `No module named ...` | Activate the environment and run the commands from the project folder |
| "Address already in use" | Another copy is running on port 5000. Stop it first |
| First search or first start is slow | The AI model is loading |
| Windows says "An Application Control policy has blocked this file" | Smart App Control blocked a library file. On your own computer, turn it off in Windows Security > App & browser control > Smart App Control settings |
| Docker says it cannot connect | Start Docker Desktop first |
