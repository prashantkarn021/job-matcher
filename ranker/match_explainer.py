"""Match Explainer: writes the short reason for each job from text templates (no AI)."""

FLAG_TEXT = {
    "location_unclear": "The location is unclear (remote, country not stated).",
    "graduation_year_differs": "The posting mentions graduation years that don't include yours.",
    "no_skills_listed": "No known skills were found in this posting, so this match is based on meaning only.",
    "advanced_degree_mentioned": "The posting mentions a Master's or PhD degree, so check whether you qualify.",
}


class MatchExplainer:
    def __init__(self, flag_text=None):
        self._flag_text = FLAG_TEXT if flag_text is None else flag_text

    def explain(self, result):
        if result["matched_skills"]:
            parts = ["Skills asked for in the posting and found on your resume: "
                     + ", ".join(result["matched_skills"]) + "."]
        else:
            parts = ["None of the skills I look for in this posting were found on your resume."]
        if result["missing_skills"]:
            parts.append("Asked for in the posting but not found on your resume: "
                         + ", ".join(result["missing_skills"]) + ".")
        parts.append(f"Similarity in meaning to your resume: {result['semantic_score']:.2f}.")
        parts += [self._flag_text[f] for f in result["flags"] if f in self._flag_text]
        return " ".join(parts)

    def explain_all(self, results, top_n=5):
        """Add an "explanation" to the first top_n results and return them."""
        top = results[:top_n]
        for r in top:
            r["explanation"] = self.explain(r)
        return top
