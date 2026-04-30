# India Medicine API

REST API serving 149,413 Indian medicines — search, salt lookup, category filter,
and generic substitute finder. Built with FastAPI + SQLite FTS5.

## Endpoints

| Method | Path | Description |
|--------|------|-------------|
| GET | `/search?q=atorvastatin` | Full-text search |
| GET | `/medicine/{id}` | Full details for one medicine |
| GET | `/salt/{salt_name}` | All brands containing a salt |
| GET | `/substitute/{product_name}` | Generic substitutes |
| GET | `/category` | List all therapeutic categories |
| GET | `/category/{name}` | Medicines in a category |
| GET | `/dosage-forms` | Dosage form breakdown |
| GET | `/stats` | Dataset statistics |
| GET | `/docs` | Interactive Swagger UI |

## Query parameters (on /search)

| Param | Type | Description |
|-------|------|-------------|
| `q` | string | Search term (required, min 2 chars) |
| `form` | string | Filter by dosage form e.g. `Tablet` |
| `rx` | bool | `true` = Rx only, `false` = OTC |
| `combo` | bool | `true` = combination drugs only |
| `min_quality` | int | Minimum quality score (0–100) |
| `page` | int | Page number (default 1) |
| `limit` | int | Results per page (max 100, default 20) |

## Setup — local

```bash
# 1. Clone and enter folder
cd medicine-api

# 2. Place your dataset in the folder
cp /path/to/1mg_enriched_final.csv .

# 3. Install dependencies
pip install -r requirements.txt

# 4. Start the API
uvicorn main:app --reload --port 8000
```

First run builds the SQLite DB (~60 seconds for 149k rows).
Every subsequent start is instant — DB is reused.

Open http://localhost:8000/docs for interactive docs.

## Setup — Railway (free hosting)

```bash
# Install Railway CLI
npm install -g @railway/cli

# Login
railway login

# Create new project
railway new

# Link this folder
railway link

# Deploy (CSV must be in the folder — Railway includes it in the image)
railway up
```

Set env vars in Railway dashboard:
- `CSV_PATH` = `/app/1mg_enriched_final.csv`
- `DB_PATH`  = `/app/medicine.db`

## Setup — RapidAPI listing

1. Deploy to Railway → get your public URL
2. Go to rapidapi.com → "Add new API"
3. Base URL = your Railway URL
4. Add each endpoint from the table above
5. Set pricing tiers:
   - Free: 100 requests/day
   - Basic (₹499/mo): 10,000 requests/day
   - Pro (₹1,999/mo): unlimited

## Example responses

### GET /search?q=metformin&form=Tablet&limit=3

```json
{
  "total": 6360,
  "page": 1,
  "limit": 3,
  "pages": 2120,
  "results": [
    {
      "id": 1042,
      "product_name": "Glucophage 500mg Tablet",
      "salt_composition": "Metformin (500mg)",
      "dosage_form": "Tablet",
      "therapeutic_category": "Endocrine / Biguanide Antidiabetic",
      "salt_1_name": "Metformin",
      "salt_1_dose": "500",
      "salt_1_unit": "mg",
      "is_combination": false,
      "salt_count": 1,
      "row_quality_score": 85
    }
  ]
}
```

### GET /substitute/Aztor 10 Tablet

```json
{
  "query_product": "Aztor 10 Tablet",
  "matched_salt": "Atorvastatin",
  "total_substitutes": 182,
  "results": [...]
}
```

### GET /category/Cardiovascular / Statin?limit=2

```json
{
  "total": 3060,
  "page": 1,
  "limit": 2,
  "pages": 1530,
  "results": [...]
}
```

## Project structure

```
medicine-api/
├── main.py          ← FastAPI app + all routes
├── database.py      ← SQLite setup + FTS5 indexing
├── models.py        ← Pydantic response schemas
├── requirements.txt
├── Dockerfile
├── railway.json
└── README.md
```
