# Property Data Trust

For real estate teams that receive the same property from several sources: it cleans what the data can prove, asks a person about the rest, and keeps a record of every change.

**Live URL:** https://property-data-trust.vercel.app<br>
**Track:** 3. Messy Property Data<br>
**Video demonstration:** https://drive.google.com/file/d/12lYJkFuLZry39fhTyB4dLFfLfvJWcwoN/view?usp=share_link

## The problem

One house can reach a real estate team from several sources, with two prices and a misspelled address. Today, employees clean that by hand and decide which records match and which price to believe. Property Data Trust does the cleaning and matching, then shows people only the records that need a decision, with the evidence side by side.

## What I built

Here's the full path from a messy file to clean data. No login is needed.

1. **Import.** Click **Try the sample file**. The app checks 187 messy records and shows a report. Nothing is added yet.
2. **Read the report.** The 187 records are 120 real houses: 68 are ready, 44 have a gap, and 8 are held back because the price isn't settled. Each source gets a quality score, compared with its last import.
3. **Click Add to trusted data.** Either the whole file is added or none of it.
4. **Review.** Open **4347 Ash Ave**. Two sources disagree on the price. You see both records side by side, what our rule suggests and why, and you can ask AI for a second opinion. A person always decides.
5. **See the history.** Every house page shows what changed, from what, to what, who or what changed it, and why.
6. **Export.** Download one clean CSV. Gaps are named in a `warnings` column, and houses without a settled price are left out.

To see possible duplicates, click **Try one with address typos**, add it, then open **Review → Possible duplicates**.

If someone has already added a sample, the report will say so. Adding it again is safe and changes nothing.

## Key decisions

**Decision log:** [DECISION_LOG.md](DECISION_LOG.md)

The top three:

1. **"Same house, not sure which address."** When two addresses look like one house, the records often can't show which address is the typo. A reviewer can join them now and confirm the address with the agent later, instead of guessing.
2. **A wrong price blocks the export, and a gap only warns.** A wrong price can lead to a bad deal. A missing bed count is incomplete but honest.
3. **A person's decision outranks later imports.** If a new file says something different, the question opens again. It never overwrites the answer.

## Architecture

| Part | Choice | Why |
|---|---|---|
| Rules and API | Python, FastAPI | The rules are plain functions that are easy to test and explain |
| Screens | TypeScript, React | Typed, and served by the same app, so there is one thing to deploy |
| Database | Postgres on Neon | Changes to a house, its review and its history save together or not at all |
| Hosting | Vercel | Quick first click, and it deploys on every push |
| AI | Gemini, with a lighter backup model | Optional. Everything else works without it |

How a file moves through the app:

```
CSV → raw rows (kept as they arrived)
    → cleaning rules        app/cleaning.py
    → match by address      app/matching.py
    → preview, then add     app/imports.py, app/reconcile.py
    → trusted houses + review questions + history
    → people decide         app/reviews.py, app/duplicates.py
    → clean CSV             app/houses.py
```

**Cost:** $0 a month at this scale, on the free plans of Vercel, Neon and Gemini.

## Running locally

You need Python 3.13, Node 22 or newer, and a Postgres database (a free Neon one works).

```
git clone https://github.com/abhinav2105/property-data-trust.git
cd property-data-trust
python3.13 -m venv .venv
source .venv/bin/activate
python -m pip install -e '.[dev]'
cp .env.example .env
```

Fill in `.env`:

| Variable | Needed? | What it is |
|---|---|---|
| `DATABASE_URL` | Yes | Postgres connection string. On Neon, use the pooled one |
| `GEMINI_API_KEY` | No | Turns on the AI buttons |

Then create the tables, build the screens and start the app:

```
python scripts/migrate.py
cd frontend && npm ci && npm run build && cd ..
python -m uvicorn app.main:app --env-file .env
```

While that command is running, open `http://127.0.0.1:8000` in a browser on the same computer. Two sample files are in `tests/data/`.

To deploy your own copy, import the repo in Vercel, add the same variables, and run `scripts/migrate.py` once against that database.

## Tests

```
python -m pytest
```

This runs 115 tests of the cleaning, matching and price suggestion rules. Another 84 need a database and are skipped without one. They cover imports, reviews, history, merging and the AI checks.

To run all 199, create an empty database **with "test" in its name**, because the tests wipe it:

```
TEST_DATABASE_URL=postgresql://user:password@host/property_test python -m pytest
```

One test compares our answers with the challenge's clean file, `properties.csv`. The rules never read that file.

`python scripts/check_ai.py` tests the real AI on 9 address pairs with known answers. The last run got 8 of 9 right.

## AI usage

See the [AI log](AI_LOG.md) and the [AI interaction transcript](AI_TRANSCRIPT.md).

Inside the app, AI only gives advice. Code refuses any answer that picks a value or quotes a figure that isn't in the records, and only a person can change data. Its answers can change from one model or run to the next.

## Known limitations

- **Everyone shares the same data.** Anyone with the link can import, decide and export.
- **Missing ZIP codes need a person.** A test of the US Census address lookup returned similar streets with the wrong ZIP, or nothing, because the challenge's addresses are made up. With real addresses, it could fill many of these when the street matches exactly.
- **Joining two houses can't be undone** in the app.
- **Files are limited** to 5,000 rows and 4 MB.
- **The free AI limit is low.** When it's reached, the AI buttons say so and people can carry on without them.
