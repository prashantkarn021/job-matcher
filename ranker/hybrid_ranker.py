"""Hybrid Ranker: gives every job a skills score and a meaning score, then mixes them.

SkillScorer    - exact skills: shared skills / skills in the posting (at least 3)
SemanticScorer - meaning: best cosine similarity between resume sections and job sections
HybridRanker   - final = 0.7 x skills + 0.3 x meaning, sorted high to low
"""
from typing import NamedTuple

SKILL_WEIGHT = 0.7      # starting weights from the 1A design
SEMANTIC_WEIGHT = 0.3
MIN_JOB_SKILLS = 3      # a posting listing fewer skills than this is scored as if it listed 3


class SkillScore(NamedTuple):
    score: float
    matched: list
    missing: list
    no_skills: bool


class SkillScorer:
    def __init__(self, min_job_skills=MIN_JOB_SKILLS):
        self._min_job_skills = min_job_skills

    def score(self, resume_skills, job_skills):
        """shared skills / distinct skills in the posting; no skills found -> 0 and uncertain."""
        job_set = set(job_skills)
        if not job_set:
            return SkillScore(0.0, [], [], True)
        matched = sorted(job_set & set(resume_skills))
        missing = sorted(job_set - set(resume_skills))
        return SkillScore(len(matched) / max(len(job_set), self._min_job_skills),
                          matched, missing, False)


class SemanticScorer:
    def __init__(self, embedder, splitter):
        self._embedder = embedder      # Embedder
        self._splitter = splitter      # SectionSplitter

    def embed_resume(self, text):
        """One vector per resume section."""
        return self._embedder.embed(self._splitter.split(text))

    @staticmethod
    def score(resume_vectors, job_vectors):
        """Best cosine similarity over every (resume section, job section) pair.
        Vectors are normalized, so the dot product equals the cosine. Negatives count as 0."""
        if len(job_vectors) == 0:
            return 0.0
        return max(0.0, float((resume_vectors @ job_vectors.T).max()))


class HybridRanker:
    def __init__(self, skill_scorer, semantic_scorer,
                 skill_weight=SKILL_WEIGHT, semantic_weight=SEMANTIC_WEIGHT):
        self._skills = skill_scorer
        self._semantic = semantic_scorer
        self._skill_weight = skill_weight
        self._semantic_weight = semantic_weight

    def rank(self, profile, jobs, top_n=20):
        resume_vectors = self._semantic.embed_resume(profile.text)
        results = []
        for job in jobs:
            skill = self._skills.score(profile.skills, job["skills"])
            s_sem = self._semantic.score(resume_vectors, job["vectors"])
            flags = list(job["flags"]) + (["no_skills_listed"] if skill.no_skills else [])
            results.append({
                "company": job["company"], "title": job["title"], "location": job["location"],
                "url": job["url"], "last_checked": job["last_checked"], "flags": flags,
                "skill_score": skill.score, "semantic_score": s_sem,
                "final_score": self._skill_weight * skill.score + self._semantic_weight * s_sem,
                "matched_skills": skill.matched, "missing_skills": skill.missing,
            })
        results.sort(key=lambda r: r["final_score"], reverse=True)
        return results[:top_n]
