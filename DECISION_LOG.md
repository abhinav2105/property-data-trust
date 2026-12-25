# Decision Log

## The user and the problem, in my own words

This is for a real estate team that gets the same property from several sources. Employees clean it by hand. Success means they only spend time on records that need a decision, and can see why a value changed.

## Five decisions I made

1. **Decision (product):** "Same house, not sure which address." / **Options:** make the reviewer pick, leave the pair alone, or join now and ask later. / **Why:** Records can't always show which one is the typo, so the reviewer confirms with the agent later. I'm proudest of this one.
2. **Decision (product):** A person settles price conflicts before the house is exported. / **Options:** trust county records, newest, majority or average. / **Why:** A wrong price can lead to a bad deal. Missing beds, baths, ZIP or sqft only warn.
3. **Decision (data):** Match houses by address, city and state. / **Options:** the file's ID, or matching details. / **Why:** One ID is on five houses, and details would turn 120 houses into 30.
4. **Decision (technical):** A person's answer outranks later imports. / **Options:** newest file wins, or lock the value. / **Why:** New evidence reopens the question but never overwrites it.
5. **Decision (hosting):** Vercel and Neon. / **Options:** Render or Railway. / **Why:** Render's free apps take about a minute to wake. Neon keeps data through a redeploy.

## Assumptions

- Same address, city and state means the same house. Without unit numbers, two apartments would be joined.
- A blank is better than a guess. If a team disagrees, gaps should block the export.

## What I cut

- **Login.** Typed names aren't verified. In production, employees would sign in with company credentials and that name would be recorded.
- **Automatic ZIP lookup.** The US Census lookup matched 0 of 7 streets, because the addresses are made up.
- **Letting AI decide.** Its answers are advice and can change with the model.

## What broke

- **The AI refused every request**, though all tests passed. They used a stand-in that accepted a wrong setting. Running the real Gemini showed it.
- **Good files were refused** for a "List Price" column or "Colorado". Testing 36 bad files and requests showed it. Both problems are fixed and tested.

## Hosting and cost

Vercel, Neon and Gemini, all free, so $0 a month. With 1,000 people, the free AI limit breaks first, so I'd need to buy Gemini API credits.

## If I had one more week

1. **Official address and ZIP lookup**, to answer the most questions.
2. **Daily imports**, with an alert when a source gets worse.
3. **Undo for joined houses**, because a wrong merge can't be reversed.
