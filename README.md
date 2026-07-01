# AI Loan Default Detector

A Flask web app that predicts loan default risk using a trained ML model, with per-bank admin dashboards and user-facing loan applications.

## Structure
- `app.py` — Flask app (routes, auth, admin dashboards)
- `train_model.py` — model training script
- `model/loan_model.pkl` — trained model (**excluded from git**, see below)
- `dataset/Loan_default.csv` — training dataset
- `templates/` — Jinja2 HTML templates
- `static/` — CSS assets

## Important: model file not included
`model/loan_model.pkl` is ~317MB, which exceeds GitHub's 100MB per-file limit, so it's excluded via `.gitignore`. Options:
- Regenerate it locally: `python train_model.py`
- Or track it with [Git LFS](https://git-lfs.com/): `git lfs track "*.pkl"` before committing it

## Security note
`app.py` currently has hardcoded admin passwords and a fallback `SECRET_KEY` in source. Before making this repo public (or deploying it), move these to environment variables, e.g.:
```python
app.secret_key = os.environ.get('SECRET_KEY')  # no hardcoded fallback
```
and load admin credentials from a `.env` file (add `.env` to `.gitignore`, which is already done here).

## Running
```bash
python -m venv venv
source venv/bin/activate  # or venv\Scripts\activate on Windows
pip install -r requirements.txt  # create this from your venv if not present
python app.py
```
