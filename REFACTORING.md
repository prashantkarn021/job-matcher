# REFACTORING.md

This file explains what I changed in my Project 1 job matcher for Project 2, and why.
Project 1 worked, but it was hard to test and hard to change. In Project 2 I did not add features.
I changed how the code is built, and I checked that it still behaves the same.

## 1. Which SOLID principles I chose

| Principle | Chosen? | The problem it solved in Project 1 |
|---|---|---|
| **D** Dependency Inversion | Yes (main one) | The coordinator called the internet, the AI model and the database directly, so it could not be tested without all three |
| **S** Single Responsibility | Yes | `clean_job()` and the web page function `index()` each did five different jobs |
| **O** Open/Closed | Yes | To add a new eligibility rule or a new job source I had to edit working code |
| **I** Interface Segregation | Yes | The website only reads jobs, but it depended on the same module the collector uses to write them |
| **L** Liskov Substitution | Yes (shown by tests) | There was no stand-in for the AI model or the database, so nothing could be swapped |

The assignment asks for at least two. I did all five, but D, S and O are the main ones.

## 2. The technical debt in Project 1

1. `collect_board()` was wired directly to `fetch_board()` (internet), `embed_sections()` (AI model) and `save_board()` (database).
2. The AI model was a hidden global variable (`_model`) in `embedding_builder.py`. It could not be swapped or faked.
3. `clean_job()` mixed HTML cleaning, company-text removal, the student check, the location check and validation.
4. `index()` in `web/app.py` read the form, opened the database, filtered, ranked, explained and counted skill gaps.
5. `filter_jobs()` had every rule written inside it.
6. One repository module did reading and writing, and settings like the database path were hard-coded.

## 3. Before and after

### D: Dependency Inversion Principle

**Before** (`collector/collection_coordinator.py`): the function calls the real tools directly.

```python
def collect_board(conn, token, patterns, full=False):
    raw_jobs = fetch_board(token)                       # the internet
    ...
        record, reason = clean_job(token, raw, repeated)
        ...
        record["skills"] = find_skills(text, patterns)
        sections = split_into_sections(text)
        vectors = embed_sections(sections)              # the AI model
    ...
    save_board(conn, token, prepared, unchanged_ids, checked_at, MODEL_NAME)   # the database
```

**After**: the coordinator only knows interfaces (`core/interfaces.py`). The real tools are handed in through the constructor.

```python
class JobSource(ABC):
    @abstractmethod
    def fetch_jobs(self, board): ...

class CollectionCoordinator:
    def __init__(self, source, cleaner, skills, splitter, embedder, writer, clock=utc_now,
                 sleep=time.sleep, pause_seconds=1, report=print):
        self._source = source      # JobSource
        self._embedder = embedder  # Embedder
        self._writer = writer      # JobWriter
        ...
    def collect_board(self, board, full=False):
        raw_jobs = self._source.fetch_jobs(board)
        ...
        vectors = self._embedder.embed(sections)
        ...
        self._writer.save_board(board, prepared, unchanged_ids, checked_at, self._embedder.model_name)
```

Only one file chooses the real tools: `bootstrap.py` (the "composition root").

```python
coordinator = CollectionCoordinator(
    source=GreenhouseJobSource(), cleaner=PostingCleaner(), skills=build_skill_identifier(),
    splitter=SectionSplitter(embedder), embedder=embedder, writer=repository)
```

**What this gave me:** the tests give the coordinator fakes (`MockJobSource`, `MockEmbedder`, `InMemoryJobRepository`), so they need no internet, no AI model and no database file.

```python
coordinator = CollectionCoordinator(source=MockJobSource({"acme": jobs}), cleaner=PostingCleaner(),
                                    skills=skills, splitter=SectionSplitter(embedder),
                                    embedder=MockEmbedder(), writer=InMemoryJobRepository())
assert coordinator.collect_board("acme") == {"new_or_changed": 1, "unchanged": 0}
```

### S: Single Responsibility Principle

**Before** (`collector/posting_cleaner.py`): one function with many reasons to change.

```python
def clean_job(token, raw, repeated_lines=frozenset()):
    text = html_to_text(raw.get("content"))                                        # HTML
    text = "\n".join(line for line in text.split("\n") if line not in repeated_lines)  # company text
    description = strip_boilerplate(text)
    if not (job_id and title and url and description): return None, "invalid"      # validation
    if not is_student_role(title): return None, "not_student"                      # student check
    status = location_status(location_name)                                        # location check
    ...
```

**After**: each job is its own small class. `PostingCleaner` only runs them in order.

```python
class PostingCleaner:
    def __init__(self, extractor=None, boilerplate=None, roles=None, locations=None): ...
    def clean(self, board, raw, repeated_lines=frozenset()):
        text = self._extractor.to_text(content)                       # HtmlTextExtractor
        text = self._boilerplate.remove_lines(text, repeated_lines)   # BoilerplateRemover
        description = self._boilerplate.strip_sections(text)
        if not self._roles.is_student_role(title): ...                # StudentRoleClassifier
        status = self._locations.classify(location_name)              # LocationClassifier
```

**Before** (`web/app.py`): the page function did everything.

```python
def index():
    profile = read_resume(file.read(), PATTERNS)
    ...parse the form...
    conn = connect(); jobs = load_available_jobs(conn); conn.close()
    suitable = filter_jobs(jobs, preferences)
    results = explain_all(rank_jobs(profile, suitable), top_n=20)
    gaps = Counter(s for r in results for s in r["missing_skills"]).most_common(5)
```

**After**: the page only reads the form and shows a page. The logic is in `services/matching_service.py`.

```python
class MatchingService:
    def search(self, pdf_bytes, preferences):
        profile = self._resume_reader.read(pdf_bytes)
        jobs = self._job_reader.load_available_jobs()
        suitable = self._filter.filter(jobs, preferences)
        if not suitable:
            return SearchOutcome(results=[], suitable_count=0, skill_gaps=[])
        ranked = self._ranker.rank(profile, suitable, top_n=self._ranked_jobs)
        results = self._explainer.explain_all(ranked, top_n=self._ranked_jobs)
        gaps = Counter(s for r in results for s in r["missing_skills"]).most_common(5)
        return SearchOutcome(results=results, suitable_count=len(suitable), skill_gaps=gaps)
```

### O: Open/Closed Principle

**Before** (`ranker/eligibility_filter.py`): every rule is inside one function. A new rule means editing it.

```python
def filter_jobs(jobs, preferences):
    for job in jobs:
        if not location_ok(job, wanted, remote_ok): continue
        if years_required(job["description"]) >= YEARS_LIMIT: continue
        if title_needs_advanced_degree(job["title"]): continue
        flags = []
        if job["location_status"] == UNCERTAIN: flags.append("location_unclear")
        ...
```

**After**: each rule is a class. The filter loops over a list and never changes.

```python
class EligibilityRule(ABC):
    @abstractmethod
    def evaluate(self, job, preferences): ...      # returns RuleResult: ok, drop or warn

class ExperienceYearsRule(EligibilityRule):
    def evaluate(self, job, preferences):
        if years_required(job["description"]) >= self._limit:
            return RuleResult.drop()
        return RuleResult.ok()

def default_rules():
    return [LocationRule(), ExperienceYearsRule(), GraduationYearRule(), AdvancedDegreeRule()]
```

**Proof that it is open for extension:** `tests/test_eligibility_filter.py` defines a brand new rule (`NoShortTitlesRule`) and adds it to the list. `EligibilityFilter` was not edited.

The same idea works for job sources. `GreenhouseJobSource` and `JsonFileJobSource` both implement `JobSource`. Adding another source (for example Adzuna) means writing one new class. `CollectionCoordinator` does not change.

### I: Interface Segregation Principle

**Before**: the collector and the website used the same repository module, and the website only needed to read. The splitter needed the whole AI model just to count word pieces.

**After**: small interfaces, so each client only depends on what it uses.

```python
class JobReader(ABC):      # the website needs only this
    def load_available_jobs(self): ...

class JobWriter(ABC):      # the collector needs only this
    def get_existing(self, board): ...
    def save_board(self, board, prepared, unchanged_ids, checked_at, model_name): ...
    def last_success_times(self): ...

class SqliteJobRepository(JobReader, JobWriter): ...

class TokenCounter(ABC):   # SectionSplitter only needs this
    def count_tokens(self, text): ...
class MiniLMEmbedder(Embedder, TokenCounter): ...
```

### L: Liskov Substitution Principle

`MockEmbedder` can stand in for `MiniLMEmbedder`, and `InMemoryJobRepository` for `SqliteJobRepository`, anywhere the interface is expected. I did not just assume this. **Contract tests** run the same checks on the real and the fake version:

- `tests/test_contract_repositories.py` runs every test twice (SQLite and the in-memory fake).
- `tests/test_embedder_contract.py` checks the shape, the length of the vectors and that similar texts are closer, for the fake and for the real model.

## 4. How I made sure nothing broke

- I ran the old Project 1 code and the new code on the same fake jobs and resumes (cleaner, locations, skills, filter, ranker, explanations, resume errors, and the database over four collection runs) and compared the results. They were **identical**.
- `tests/test_end_to_end.py` is a regression test with realistic data and a fixed expected ranking.
- I ran the real collector twice on the new code. The second run showed every job as `unchanged`, so the new code reads the old database.

## 5. Security problems I found and fixed

I tried the code with hostile input and found weaknesses that were already in Project 1. They are fixed and have tests.

| Problem | Fix |
|---|---|
| The "years of experience" pattern got extremely slow when a posting had a digit followed by thousands of spaces (200 spaces took 0.5 s and every doubling was about 10 times slower) | At most 3 spaces allowed in the pattern |
| `javascript:` and `file:` links were accepted as apply links | Only `http://` and `https://` |
| A posting with a wrong data type (a number as the title, for example) crashed the cleaner and lost the whole company's collection | The bad posting is `invalid`, the others continue |
| The company name was put into a web address without a check | Only letters, digits, `-` and `_` |
| No browser safety headers; unlimited form input | `nosniff`, frame, referrer and no-store headers; at most 10 places of 80 characters |

## 6. Tests

374 tests, about 97% line and branch coverage. Run them with `python -m pytest`.

| Kind | What it checks |
|---|---|
| Unit tests with fakes | every class alone, without internet, AI model or database file |
| Mocking | `MockJobSource`, `MockEmbedder`, `InMemoryJobRepository`, `unittest.mock.Mock` for the web call and the service |
| Boundary tests | the exact edge of each limit |
| Contract tests | the fakes behave like the real database and model |
| Security tests | script injection, SQL injection, bad uploads, privacy of the resume, slow patterns |
| Property-based tests | random inputs against rules that must always be true |
| End-to-end test | realistic data, real SQLite file, whole web page |
| Policy tests | no secrets in code, Docker runs as a normal user, private files are ignored |

To check that the tests are good (and not only that they run), I used **mutation testing**: I broke the code on purpose in 62 ways and checked that a test fails. My first test suite missed 12 of 48 deliberate bugs. After adding the missing tests, 61 of 62 are caught (the last one changes nothing in practice).

## 7. Docker and CI

- `Dockerfile` builds the app and the AI model into one image (`prkarn/job-matcher`), runs as a normal user, and starts the website.
- `.github/workflows/ci.yml` runs all tests with coverage on every push and pull request.

## 8. What I did not change

The behavior, the scoring formula (70% skills and 30% meaning), the database format and the web pages are the same as in Project 1. The command to collect jobs changed to `python -m collector.cli`.
