# IWSR - Immunoinformatics Workbench for Students and Researchers

Flask web application for exploring immunoinformatics. Registered users can
analyze protein sequences, estimate antigen-receptor compatibility, and keep
a private history of saved analyses. Educational and research use only.

## Features
- Antigen analysis: composition, hydrophobicity, candidate antigenic regions
- Sequence comparison: BLOSUM62 alignment (global or local), shuffle-based significance,
  and conservation of predicted antigenic regions (makes no binding claim)
- Case simulator: teaching simulation with fictional cases (not a diagnosis tool)
- Accounts: registration, login, per-user saved analyses, account deletion
- Security: password hashing, CSRF protection, rate limiting, input limits
- Export: PDF report and CSV files for each saved antigen analysis
- On-screen guide with optional read-aloud
- Optional AI question box on the results page (off unless configured, daily limits,
  receives computed numbers only, refuses diagnosis questions)
- Privacy notice and consent at registration

## Tech stack
Python, Flask, Flask-SQLAlchemy, Flask-Login, Flask-WTF, Flask-Limiter, Biopython,
ReportLab, SQLite, HTML/CSS/JavaScript (neumorphic theme)

## Run locally
    py -m pip install -r requirements.txt
    py app.py

Then open http://127.0.0.1:5000

## Optional AI question box
Copy `.env.example` to `.env` (never commit it) and set `LLM_API_KEY` and `LLM_MODEL`.
Any OpenAI-compatible chat endpoint works; set `LLM_BASE_URL` for a provider other than
OpenRouter. Without both values the box does not appear. Only numbers computed by the
site and the typed question are sent, never the sequence or the email. The privacy
notice describes this to users and must match the provider you configure.

## Tests
    py -m pip install -r requirements-dev.txt
    py -m pytest -q

## Status
Working locally. Antigen analysis uses a classical published baseline (Kolaskar and
Tongaonkar) and is described honestly against 2020-onward evaluations. Next: benchmark the
antigen method against known epitope data, then deploy.

## Disclaimer
Not a medical device and not a source of diagnosis or medical advice. Do not
enter real patient data. The Case Simulator uses educational heuristics, not a
validated method.

## Author
Poosith Kanna S, B.Tech Computer Science and Bioscience, SIMATS