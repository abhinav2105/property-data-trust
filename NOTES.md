# Build notes

Start time (with timezone): Wed Dec 23, 2026, 5:58 PM ET
End time: (deadline Thu Dec 24, 2026, 5:58 PM ET)
Hours worked:

## Planning before the clock
- Dec 23: read the brief, analyzed the data and set the rules with Claude. No product code written.

## AI mistakes I caught
- Claude said days_listed was wrong in almost every row. I questioned it, we checked, and only 23 rows are provably inconsistent.

## What broke and how I fixed it

## Decisions for the log
- Hosting: Vercel + Neon. A reviewer's first click shouldn't take a minute, and data must survive a redeploy.
- Technical: each approval saves the value, the decision and the history in one transaction.
- Product: a person's decision outranks later imports. New evidence reopens the question instead of overwriting it.
- Data: match houses by address + city + state, because the file's IDs repeat across different houses.
- Product: a price conflict goes to a person with a suggestion, and blocks the export. Missing beds, baths, ZIP or sqft only warn.
- Cut: login. Reviewers type their name, so it isn't verified. In production, employees would sign in with their company credentials and that name would be recorded.
