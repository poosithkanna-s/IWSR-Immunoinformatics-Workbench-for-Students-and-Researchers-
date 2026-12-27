# IWSR - Immunoinformatics Workbench for Students and Researchers

Flask web application for exploring immunoinformatics. Registered users can
analyze protein sequences, estimate antigen-receptor compatibility, and keep
a private history of saved analyses. Educational and research use only.

## Features
- Antigen analysis: composition, hydrophobicity, candidate antigenic regions
- Interaction estimate: sequence-based antigen-receptor compatibility
- Case simulator: teaching simulation with fictional cases (not a diagnosis tool)
- Accounts: registration, login, per-user saved analyses, account deletion
- Security: password hashing, CSRF protection, rate limiting, input limits
- Privacy notice and consent at registration

## Tech stack
Python, Flask, Flask-SQLAlchemy, Flask-Login, Flask-WTF, Flask-Limiter,
SQLite, HTML/CSS (neumorphic theme)

## Run locally
    py -m pip install -r requirements.txt
    py app.py

Then open http://127.0.0.1:5000

## Status
Working locally. Next: deployment, then replacing the educational heuristics
with published, benchmarked methods.

## Disclaimer
Not a medical device and not a source of diagnosis or medical advice. Do not
enter real patient data. Scoring methods are educational heuristics.

## Author
Poosith Kanna S, B.Tech Computer Science and Bioscience, SIMATS