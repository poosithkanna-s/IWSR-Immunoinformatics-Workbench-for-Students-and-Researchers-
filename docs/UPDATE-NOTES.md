# Update: AI question box, 2020-onward references

## New files
- `llm.py`                 assistant logic (limits, refusal, prompt, provider call)
- `static/explain.js`      the ask box in the browser (shows answers as plain text only)
- `.env.example`           template for settings (copy to `.env`, never commit `.env`)
- `tests/test_explain.py`  45 tests, the provider is always mocked

## Changed files
`app.py`, `models.py`, `conftest.py`, `requirements.txt`, `templates/antigen.html`,
`templates/privacy.html`, `static/style.css`, `static/guide.js`, `reports.py`,
`analysis.py`, `tests/test_export.py`, `README.md`, `docs/sample-report.pdf`

## Set up
1. `py -m pip install -r requirements.txt -r requirements-dev.txt`
2. Add to your existing `.env` (keep your key line as it is):
       LLM_MODEL=<a small, low-cost model name from your provider's list>
   Optional: LLM_BASE_URL, LLM_PROVIDER_NAME, LLM_DAILY_LIMIT, LLM_GLOBAL_DAILY_LIMIT
3. `py -m pytest -q`   (expected: 112 passed)
4. `py app.py`, analyze a sequence, use "Ask about these results".

The box stays hidden until both LLM_API_KEY and LLM_MODEL are set.
A new table (explaincall) is created automatically on first start. No migration needed.


# Update 2: Sequence Comparison replaces the Interaction score

## New files
- `comparison.py`            BLOSUM62 alignment, shuffle significance, region conservation
- `tests/test_comparison.py` 27 tests, scores checked by hand against BLOSUM62

## Changed files
`app.py` (the /interaction route), `templates/interaction.html`, `templates/base.html`,
`templates/index.html`, `templates/_brand.html`, `static/style.css`, `README.md`,
`tests/test_app.py`

## Notes
- The URL stays /interaction, so old links still work. The menu now says "Compare Sequences".
- Form fields were renamed (antigen/receptor became seq_a/seq_b). Nothing is saved.
- Each sequence must be 10 to 2000 residues. Expected test result: 139 passed.

