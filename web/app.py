import logging

from flask import Flask, render_template, request

from collector.job_repository import connect, load_available_jobs
from collector.skill_identifier import build_patterns, load_skills
from collector.embedding_builder import get_model
from ranker.eligibility_filter import filter_jobs
from ranker.hybrid_ranker import rank_jobs
from ranker.match_explainer import explain_all
from resume.resume_reader import ResumeError, read_resume
from collections import Counter

logging.getLogger("pypdf").setLevel(logging.ERROR)

app = Flask(__name__)
@app.errorhandler(413)
def too_large(_err):
    return render_template(
        "index.html", error="TOO_LARGE: That file is too big. Please upload a PDF under 5 MB."
    ), 413

app.config["MAX_CONTENT_LENGTH"] = 5 * 1024 * 1024   # reject uploads over 5 MB

PATTERNS = build_patterns(load_skills())   # built once at startup
get_model()   # load the embedding model now, not during the first search


@app.route("/", methods=["GET", "POST"])
def index():
    if request.method == "GET":
        return render_template("index.html")

    file = request.files.get("resume")
    if not file or not file.filename:
        return render_template("index.html", error="Please choose a PDF resume.")

    try:
        profile = read_resume(file.read(), PATTERNS)
    except ResumeError as err:
        return render_template("index.html", error=f"{err.code}: {err.message}")

    locations = [p.strip() for p in request.form.get("locations", "").split(",") if p.strip()]
    grad = request.form.get("graduation_year", "").strip()
    if grad and not (grad.isdigit() and len(grad) == 4):
        return render_template("index.html", error="Please enter the graduation year as 4 digits, like 2028.")
    preferences = {
        "locations": locations,
        "remote": request.form.get("remote") == "on",
        "graduation_year": int(grad) if grad.isdigit() else None,
        "degree": request.form.get("degree", "bachelors"),
    }

    try:
        conn = connect()
        try:
            jobs = load_available_jobs(conn)
        finally:
            conn.close()
        suitable = filter_jobs(jobs, preferences)
        if not suitable:
            return render_template("index.html", error="No suitable jobs found.")
        results = explain_all(rank_jobs(profile, suitable), top_n=20)
    except Exception as err:
        logging.error("matching failed: %s", type(err).__name__)   # no resume text in the log
        return render_template("index.html", error="PROCESSING_ERROR: Something went wrong while matching. Please try again.")
    gaps = Counter(s for r in results for s in r["missing_skills"]).most_common(5)
    return render_template("results.html", results=results, count=len(suitable), gaps=gaps, total=len(results))


if __name__ == "__main__":
    app.run(debug=False)