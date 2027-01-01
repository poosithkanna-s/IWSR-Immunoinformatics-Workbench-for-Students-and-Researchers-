# Update notes

## 1. Evidence now cites 2020-onward studies
The antigen page, the PDF report, the guide's last step and the code comments cite
Galanis 2021, Cia 2023 and Clifford 2022 for prediction performance. The 1990 and 1982
papers stay in a "Methods implemented" list because they define the formulas in the code.

## 2. Sequence Comparison replaces the Interaction score
- New: `comparison.py`, `tests/test_comparison.py`
- Changed: the /interaction route (URL kept), `templates/interaction.html`, menu and home text
- BLOSUM62 global or local alignment, shuffle-based significance, conservation of predicted
  antigenic regions. Makes no binding claim. Nothing is saved.

## 3. The AI question box was removed completely
The on-screen guide is scripted and explains the algorithm with the user's own numbers.
There is no AI service, no API key, no outside connection and no .env file needed.

Delete these files from your project if they are still there:
    llm.py  check_llm.py  .env.example  static/explain.js  tests/test_explain.py

Optional clean-up of your local test database (the table is no longer used):
    py -c "import sqlite3; c=sqlite3.connect('instance/immunology.db'); c.execute('DROP TABLE IF EXISTS explain_call'); c.commit()"
