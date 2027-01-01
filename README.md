# IWSR - Immunoinformatics Workbench for Students and Researchers

Flask web application for exploring immunoinformatics. Registered users can
analyze protein sequences, compare sequences, and keep a private history of
saved analyses. Educational and research use only.

## Features
- Antigen analysis: composition, hydrophobicity, candidate antigenic regions
- Sequence comparison: BLOSUM62 alignment (global or local), shuffle-based significance,
  and conservation of predicted antigenic regions (makes no binding claim)
- Case simulator: teaching simulation with fictional cases (not a diagnosis tool)
- Accounts: registration, login, per-user saved analyses, account deletion
- Security: password hashing, CSRF protection, rate limiting, input limits
- Export: PDF report and CSV files for each saved antigen analysis
- On-screen step-by-step guide that explains the antigen algorithm with the user's own
  numbers, with optional read-aloud (scripted, no AI service, nothing leaves the browser)
- Privacy notice and consent at registration

## Tech stack
Python, Flask, Flask-SQLAlchemy, Flask-Login, Flask-WTF, Flask-Limiter, Biopython,
ReportLab, SQLite, HTML/CSS/JavaScript (neumorphic theme)

## Run locally
    py -m pip install -r requirements.txt
    py app.py

Then open http://127.0.0.1:5000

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