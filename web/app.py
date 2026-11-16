import logging

from flask import Flask, render_template, request

from collector.job_repository import connect, load_available_jobs
from collector.skill_identifier import build_patterns, load_skills
from ranker.eligibility_filter import filter_jobs
from ranker.hybrid_ranker import rank_jobs
from ranker.match_explainer import explain_all
from resume.resume_reader import ResumeError, read_resume

logging.getLogger("pypdf").setLevel(logging.ERROR)

app = Flask(__name__)
app.config["MAX_CONTENT_LENGTH"] = 5 * 1024 * 1024   # reject uploads over 5 MB

PATTERNS = build_patterns(load_skills())   # built once at startup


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
    preferences = {
        "locations": locations,
        "remote": request.form.get("remote") == "on",
        "graduation_year": int(grad) if grad.isdigit() else None,
        "degree": request.form.get("degree", "bachelors"),
    }

    jobs = load_available_jobs(connect())
    suitable = filter_jobs(jobs, preferences)
    if not suitable:
        return render_template("index.html", error="No suitable jobs found.")

    results = explain_all(rank_jobs(profile, suitable), top_n=5)
    return render_template("results.html", results=results, count=len(suitable))


if __name__ == "__main__":
    app.run(debug=True)