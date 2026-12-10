"""The website (Flask). It only handles the web part: read the form, call the service,
show a page. All the matching logic is in services/matching_service.py.

Run it with:  python -m web.app
"""
import logging
import os

from flask import Flask, render_template, request

from core.models import Preferences
from resume.resume_reader import ResumeError

MAX_UPLOAD_BYTES = 5 * 1024 * 1024   # reject uploads over 5 MB


def parse_preferences(form):
    """Turn the form into Preferences. Raises ValueError with a message for the student."""
    locations = [p.strip() for p in form.get("locations", "").split(",") if p.strip()]
    grad = form.get("graduation_year", "").strip()
    if grad and not (grad.isdigit() and len(grad) == 4):
        raise ValueError("Please enter the graduation year as 4 digits, like 2028.")
    return Preferences(
        locations=locations,
        remote=form.get("remote") == "on",
        graduation_year=int(grad) if grad.isdigit() else None,
    )


def create_app(service):
    """Build the Flask app around a MatchingService (real or fake)."""
    app = Flask(__name__)
    app.config["MAX_CONTENT_LENGTH"] = MAX_UPLOAD_BYTES

    @app.errorhandler(413)
    def too_large(_err):
        return render_template(
            "index.html", error="TOO_LARGE: That file is too big. Please upload a PDF under 5 MB."
        ), 413

    @app.route("/", methods=["GET", "POST"])
    def index():
        if request.method == "GET":
            return render_template("index.html")

        file = request.files.get("resume")
        if not file or not file.filename:
            return render_template("index.html", error="Please choose a PDF resume.")

        try:
            preferences = parse_preferences(request.form)
        except ValueError as err:
            return render_template("index.html", error=str(err))

        try:
            outcome = service.search(file.read(), preferences)
        except ResumeError as err:
            return render_template("index.html", error=f"{err.code}: {err.message}")
        except Exception as err:
            logging.error("matching failed: %s", type(err).__name__)   # no resume text in the log
            return render_template(
                "index.html",
                error="PROCESSING_ERROR: Something went wrong while matching. Please try again.",
            )

        if not outcome.results:
            return render_template("index.html", error="No suitable jobs found.")
        return render_template(
            "results.html", results=outcome.results, count=outcome.suitable_count,
            gaps=outcome.skill_gaps, total=len(outcome.results),
        )

    return app


if __name__ == "__main__":
    from bootstrap import build_matching_service   # the wiring lives there

    host = os.environ.get("HOST", "127.0.0.1")   # a Docker container sets HOST=0.0.0.0
    port = int(os.environ.get("PORT", "5000"))
    create_app(build_matching_service()).run(host=host, port=port, debug=False)
