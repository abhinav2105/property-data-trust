# Build notes

Time spent building, by session:
- Session 1: 40 min
- Session 2: 20 min
- Session 3: 2 h 30 min
- Session 4: in progress

## Planning before the clock
- Dec 23: read the brief, analyzed the data and set the rules with Claude. No product code written.

## AI mistakes I caught
- Claude said days_listed was wrong in almost every row. I questioned it, we checked, and only 23 rows are provably inconsistent.

## What broke and how I fixed it
- Tried 36 bad files and odd requests, 6 clicks on "add" at once, and files of up to 30,000 rows. Trusted data was never damaged, but five things needed fixing: "List Price" was refused as a column name, semicolon and tab files were refused, full state names like Colorado got rows rejected, a search with a hidden character crashed, and very large files would have overloaded the review page (now limited to 5,000 rows per file).
- Dec 24, 1:18 AM: the real AI check failed with error 400 on both models, even though every test passed. Claude had sent "application/json" where Google expects APPLICATION_JSON, and the tests used a stand-in that accepted anything. Fixed the value, added a test for it, and made refused requests say why instead of "busy".

## Decisions for the log
- Hosting: Vercel + Neon. A reviewer's first click shouldn't take a minute, and data must survive a redeploy.
- Technical: each approval saves the value, the decision and the history in one transaction.
- Product: a person's decision outranks later imports. New evidence reopens the question instead of overwriting it.
- Data: match houses by address + city + state, because the file's IDs repeat across different houses.
- Product: a price conflict goes to a person with a suggestion, and blocks the export. Missing beds, baths, ZIP or sqft only warn.
- Cut: login. Reviewers type their name, so it isn't verified. In production, employees would sign in with their company credentials and that name would be recorded.
- AI: AI answers are advice and may change depending on the model. In our check, gemini-3.5-flash-lite got 8 of 9 known pairs right. It called 4518 / 4581 Mesquite Ave different houses with "high" confidence, then said probably the same house on the live site. So a person makes every merge.
- Product: added "Same house, not sure which address" after I asked how a reviewer would know which address is right. The records can't prove it, so the houses are joined and a question stays open.
