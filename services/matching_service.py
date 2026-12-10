"""Matching Service: the business logic of ONE search, with no Flask code in it.

The web page (controller) only turns the form into Preferences and shows the outcome.
Everything else (read resume, load jobs, filter, rank, explain, count skill gaps) is here.
All its helpers are handed in through the constructor.
"""
from collections import Counter

from core.models import SearchOutcome

RANKED_JOBS = 20   # how many ranked jobs are kept (the page shows the top 5)


class MatchingService:
    def __init__(self, job_reader, resume_reader, eligibility_filter, ranker, explainer,
                 ranked_jobs=RANKED_JOBS):
        self._job_reader = job_reader                  # JobReader
        self._resume_reader = resume_reader            # ResumeReader
        self._filter = eligibility_filter              # EligibilityFilter
        self._ranker = ranker                          # HybridRanker
        self._explainer = explainer                    # MatchExplainer
        self._ranked_jobs = ranked_jobs

    def search(self, pdf_bytes, preferences):
        """Return a SearchOutcome. Raises ResumeError if the resume cannot be read."""
        profile = self._resume_reader.read(pdf_bytes)
        jobs = self._job_reader.load_available_jobs()
        suitable = self._filter.filter(jobs, preferences)
        if not suitable:
            return SearchOutcome(results=[], suitable_count=0, skill_gaps=[])

        ranked = self._ranker.rank(profile, suitable, top_n=self._ranked_jobs)
        results = self._explainer.explain_all(ranked, top_n=self._ranked_jobs)
        gaps = Counter(s for r in results for s in r["missing_skills"]).most_common(5)
        return SearchOutcome(results=results, suitable_count=len(suitable), skill_gaps=gaps)
