from collector.embedding_builder import embed_sections, split_into_sections

SKILL_WEIGHT = 0.7      # starting weights from the 1A design
SEMANTIC_WEIGHT = 0.3


def semantic_score(resume_vectors, job_vectors):
    # Best cosine similarity over every (resume section, job section) pair.
    # Vectors are normalized, so the dot product equals the cosine. Negatives count as 0.
    if len(job_vectors) == 0:
        return 0.0
    return max(0.0, float((resume_vectors @ job_vectors.T).max()))


MIN_JOB_SKILLS = 3   # a posting listing fewer skills than this is scored as if it listed 3
def skill_score(resume_skills, job_skills):
    # shared skills / distinct skills in the posting; no skills found -> 0 and uncertain
    job_set = set(job_skills)
    if not job_set:
        return 0.0, [], [], True
    matched = sorted(job_set & set(resume_skills))
    missing = sorted(job_set - set(resume_skills))
    return len(matched) / max(len(job_set), MIN_JOB_SKILLS), matched, missing, False


def rank_jobs(profile, jobs, top_n=20):
    resume_vectors = embed_sections(split_into_sections(profile["text"]))
    results = []
    for job in jobs:
        s_skill, matched, missing, no_skills = skill_score(profile["skills"], job["skills"])
        s_sem = semantic_score(resume_vectors, job["vectors"])
        flags = list(job["flags"]) + (["no_skills_listed"] if no_skills else [])
        results.append({
            "company": job["company"], "title": job["title"], "location": job["location"],
            "url": job["url"], "last_checked": job["last_checked"], "flags": flags,
            "skill_score": s_skill, "semantic_score": s_sem,
            "final_score": SKILL_WEIGHT * s_skill + SEMANTIC_WEIGHT * s_sem,
            "matched_skills": matched, "missing_skills": missing,
        })
    results.sort(key=lambda r: r["final_score"], reverse=True)
    return results[:top_n]