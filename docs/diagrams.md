# Level 1: System Overview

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

# Level 2: Job Collector

```mermaid
graph TD
    cmd["Command line"] -->|start, with --full or --if-needed| coord["Collection Coordinator"]

    subgraph Config & Data
        skills["skills.json"]
        companies["companies.json"]
        db[(SQLite jobs.db)]
    end

    companies -->|board tokens| loader["Config Loader"]
    loader -->|list of tokens| coord

    skills -->|skills and synonyms| coord

    coord -->|board token| api["API Fetcher"]
    api -->|request with content=true| gbAPI["Greenhouse Job Board API"]
    gbAPI -->|JSON job postings| api
    api -->|raw postings, or nothing if it failed| coord

    coord -->|raw postings| cleaner["Posting Cleaner"]
    cleaner -->|clean student jobs in the US| coord

    coord -->|new or changed jobs| skillsId["Skill Identifier"]
    skillsId -->|jobs with skills| embed["Job Embedding Builder"]
    embed -->|text sections and vectors| repo["Job Repository"]

    coord -->|stored job ids and updated_at| repo
    repo -->|unchanged job ids and check time| coord

    coord -->|one transaction per board| repo
    repo --> db
    db -->|existing records| repo
```

# Level 2: Matching (Filter, Ranker, Explainer)

```mermaid
graph TD
    db[(SQLite jobs.db)] -->|available jobs, skills, vectors| filter["Eligibility Filter<br>location, years, degree,<br>graduation warning"]
    web["Web Interface"] -->|form choices| filter
    web -->|resume text| rankerHybrid["Hybrid Ranker"]

    filter -->|suitable jobs with warnings| rankerHybrid

    subgraph rankerHybrid ["Hybrid Ranker"]
        vecBuilder["Resume Vector Builder"]
        vecBuilder -->|resume vectors| meaningScore["Meaning Score<br>best cosine similarity"]

        skillScore["Skill Score<br>shared skills / posting skills,<br>at least 3"]

        filter -->|suitable jobs with warnings| skillScore
        filter -->|suitable jobs with warnings| meaningScore

        skillScore -->|skill score, matched and missing skills| finalScore["Final Score and Sort<br>0.7 x skills + 0.3 x meaning"]
        meaningScore -->|meaning score| finalScore
    end

    finalScore -->|top 20 ranked jobs| explainer["Match Explainer<br>text templates"]
    explainer -->|top 20 with explanations| web

    web -->|slider re-sorts, top 5 shown| student["Student"]
```

# Level 2: Resume Reader

```mermaid
graph TD
    web["Web Interface"] -->|PDF bytes| reader["Resume Reader"]

    subgraph readerSub ["Resume Reader"]
        validator["Input Validator<br>is it a PDF, under 5 MB?"]
        extractor["PDF Text Extractor<br>pypdf, in memory"]
        cleaner["Text Cleaner"]
        finder["Skill Finder"]
        builder["Output Builder"]

        validator -->|accepted PDF| extractor
        validator -->|NO_FILE, TOO_LARGE, NOT_PDF| builder

        extractor -->|raw text| cleaner
        extractor -->|UNREADABLE_PDF, TOO_MANY_PAGES| builder

        cleaner -->|clean text| finder
        cleaner -->|too little text: UNREADABLE_PDF| builder

        skills["skills.json"] -->|skills and synonyms| finder
        finder -->|list of skills| builder
    end

    builder -->|resume text and skills, or error message| web
```

# Level 3: Eligibility Filter

```mermaid
graph TD
    db["Available jobs from SQLite"] --> checkLoc{"Location matches, or<br>unclear,<br>or remote is allowed?"}
    forms["Form choices:<br>locations, remote,<br>graduation year"] --> checkLoc

    checkLoc -->|no| removed["Job removed"]
    checkLoc -->|yes| checkYears{"Posting asks for<br>3 or more years?"}

    checkYears -->|yes| removed
    checkYears -->|no| checkDegree{"Title needs a higher degree<br>than the student has?"}

    checkDegree -->|yes| removed
    checkDegree -->|no| addWarnings["Add warnings:<br>location unclear, graduation<br>year differs,<br>Master's or PhD?"]

    addWarnings --> suitable["Suitable jobs with warnings"]
```

# Level 3: Posting Cleaner

```mermaid
graph TD
    rawPosting["One raw posting<br>(escaped HTML)"] --> htmlToText["html_to_text<br>unescape, remove tags, one<br>line per row"]
    allPostings["All raw postings of one<br>company"] --> findLines["find_repeated_lines<br>long lines seen in 30<br>percent or more<br>of that company's postings"]

    htmlToText --> removeLines["Remove the repeated<br>company lines"]
    findLines -->|set of repeated lines| removeLines

    removeLines --> stripBoi["strip_boilerplate<br>skip sections under<br>headings like<br>Benefits, Pay Range, About"]

    stripBoi -->|clean description| checkFields{"Has id, title,<br>link and description?"}

    checkFields -->|no| dropInvalid["Dropped: invalid"]
    checkFields -->|yes| checkTitle{"Title has a student word<br>and no senior word?"}

    checkTitle -->|no| dropNotStudent["Dropped: not_student"]
    checkTitle -->|yes| checkLoc{"Location is US,<br>unclear, or not US?"}

    checkLoc -->|not US| dropNotUs["Dropped: not_us"]
    checkLoc -->|US or unclear| kept["Kept: clean job record"]
```
