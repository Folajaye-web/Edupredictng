## Model Architecture & Pipeline

EduPredict frames student early-warning detection as a supervised binary classification task (`at_risk`: `1` = At Risk, `0` = On Track) tailored to Nigerian secondary schools (`SS1–SS3`).

1. **Data Ingestion & Cleaning (`src/preprocess.py`):**
   - Validates and cleans attendance rate, continuous assessment scores (`CA1`, `CA2` out of 20), WAEC/mock English & Mathematics scores, core subject averages, weekly study hours, school type, and parental engagement.
   - Enforces domain bounds and strips inconsistent text formatting.
2. **Leak-Free Feature Pipeline (`ColumnTransformer`):**
   - **Numeric Features (`7`):** Median imputation (`SimpleImputer`) + `StandardScaler`.
   - **Categorical Features (`4`):** Most-frequent imputation + `OneHotEncoder(handle_unknown="ignore")`.
3. **Model Benchmarking (`src/train.py`):**
   - Compares a **Logistic Regression** baseline (`class_weight="balanced"`) against a **Random Forest Classifier** (`n_estimators=200`, `max_depth=6`, `class_weight="balanced"`) using **5-fold Stratified Cross-Validation**.
   - Selects the highest-performing pipeline by F1-Score (tie-breaker: ROC-AUC) and serializes the end-to-end pipeline with `joblib`.

---

## Validation Metrics (5-Fold Stratified Cross-Validation)

> Run `python src/train.py` locally and update the bracketed values below with your exact terminal output.

| Model | Accuracy | F1-Score | ROC-AUC |
| :--- | :---: | :---: | :---: |
| Logistic Regression (Baseline) | `[XX.X%]` | `[0.XX]` | `[0.XX]` |
| Random Forest Classifier | `[XX.X%]` | `[0.XX]` | `[0.XX]` |

---

## Local Setup & Quickstart

### 1. Clone the repository & create a virtual environment
```bash
git clone https://github.com/<your-username>/Edupredict.git
cd Edupredict
python -m venv .venv
source .venv/bin/activate   # On Windows: .venv\Scripts\activate
