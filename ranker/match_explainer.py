FLAG_TEXT = {
    "location_unclear": "The location is unclear (remote, country not stated).",
    "graduation_year_differs": "The posting mentions graduation years that don't include yours.",
    "no_skills_listed": "No known skills were found in this posting, so this match is based on meaning only.",
    "advanced_degree_mentioned": "The posting mentions a Master's or PhD degree, so check whether you qualify.",
}


def explain(result):
    if result["matched_skills"]:
        parts = ["Skills asked for in the posting and found on your resume: "
                 + ", ".join(result["matched_skills"]) + "."]
    else:
        parts = ["None of the skills I look for in this posting were found on your resume."]
    if result["missing_skills"]:
        parts.append("Asked for in the posting but not found on your resume: "
                     + ", ".join(result["missing_skills"]) + ".")
    parts.append(f"Similarity in meaning to your resume: {result['semantic_score']:.2f}.")
    parts += [FLAG_TEXT[f] for f in result["flags"] if f in FLAG_TEXT]
    return " ".join(parts)


def explain_all(results, top_n=5):
    top = results[:top_n]
    for r in top:
        r["explanation"] = explain(r)
    return top