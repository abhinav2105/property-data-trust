# AI Log

## Tools I used

- **Claude:** planning, analyzing the data, writing the code and tests, and drafting these documents.
- **Gemini 3.8 Flash**, with 3.5 Flash-Lite as backup: inside the app, for second opinions and possible duplicates.

## Three prompts that mattered

1. **"What suggestion will we give when it's a 1:1 tie?"** I wanted a fair rule for price conflicts. It became a tie-breaker that shows its evidence, says when it's weak, and leaves the choice to a person.
2. **"How do we decide if 4518 is the correct address or 4581?"** I noticed reviewers had to guess. It became the "Same house, not sure which address" button.
3. **"Can we keep a home icon instead of that?"** The report used plain squares. It became a street of houses whose windows show what is ready, missing or blocked.

## Where the AI was wrong

- **Code that never worked.** Every test passed, but the real Gemini refused every request. Claude had sent the wrong format name, and its tests used a stand-in that accepted anything. I caught it by running the real check. We fixed it and added a test.
- **A wrong claim about the data.** Claude said `days_listed` was wrong in almost every row. I asked if it meant something different from the listing date. We checked, and only 23 of 187 rows can't be true.
- **Wrong but confident.** Gemini called 4518 and 4581 Mesquite Ave different houses with high confidence. Later it said they were probably the same.

## How I verified the work

- 199 automated tests cover the cleaning, matching, review and AI rules.
- Merged houses were compared with the challenge's clean file, which the rules never read.
- Gemini was tested on 9 address pairs with known answers. It got 8 right.
- I tested the live site myself, including a redeploy to check that saved data was still there.

## What I did without AI

I decided how the app should look and what it should do: the house icons, the colored sections, the upload page, the menu, which buttons and features to include, and the difficult data rules. Claude built it from my direction. I also went against its advice twice, keeping a simpler tie-breaker and the AI confidence labels.

On a team, I wouldn't trust AI to have the final word. Its results should always be verified. For a report, for example, I'd check the numbers against a reliable historical source before sharing it.

## Full history

- Claude: [AI interaction transcript](AI_TRANSCRIPT.md), condensed and lightly edited from the full chat export.
- Gemini: it only runs inside the app. Its instructions are in `app/opinions.py` and `app/duplicates.py`.
