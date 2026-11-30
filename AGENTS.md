# Repository Guidelines

## Project structure

NurseVoice turns visit transcripts into clinical records for review and handover. FastAPI starts in `app/main.py`. Keep HTTP handlers in `app/routes/`, Pydantic request and response types in `app/schemas/`, and SQLAlchemy entities in `app/models/`. Put extraction rules, verification helpers, handover logic, and PDF generation in `app/services/`.

Edit page markup in `app/templates/` and browser behavior and styling in `app/static/`. Regression tests live in `tests/`. Look in `scripts/` for database seeding and browser verification, and in `docs/` for QA reports, screenshots, and a sample clinical summary.

## Local development

Run these commands from the repository root with a Python 3.11 virtual environment active.

- `python -m pip install -r requirements.txt` installs the pinned dependencies.
- `python -m uvicorn app.main:app --reload` serves the application locally on port 8000. Visit `/health` to check readiness.
- `docker compose up --build` builds and starts the container, with SQLite data persisted in `instance/`.

Use `.env.example` as the configuration reference. Keep API keys, Wispr OAuth credentials, and local patient databases out of commits.

## Coding style

Use four spaces for Python indentation, `snake_case` for modules and functions, and `PascalCase` for model and schema classes. Follow the corresponding route, schema, and service files when extending a workflow.

## Testing

Run `python -m pytest` for the default suite. Pytest excludes tests marked `live` by default. With Gemini credentials and network access, run `python -m pytest -m live` to select those tests.

Name test modules `test_<workflow>.py` and functions `test_<behavior>`. For extraction changes, include a transcript with missing evidence and check that the corresponding clinical value stays unset. For verification changes, cover the conditions that allow or block finalization.

## Commits and pull requests

Recent commits commonly use a scoped imperative subject, such as `fix(phase-4): persist vital verifications`. In a pull request, describe the affected clinical workflow, link any related issue, and list the tests run. Include a screenshot for template changes or a sample PDF with synthetic data for report changes.
