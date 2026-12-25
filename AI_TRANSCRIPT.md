# Property Data Trust — Claude Conversation Transcript

**Participants:** Abhinav and Claude  
**Project:** New Western Software Development Intern Build Challenge — Track 3: Messy Property Data  
**Source:** Edited and condensed from the supplied 66-page Claude conversation export.

**Editorial note:** This document is presented as a conversation rather than a project handoff or summary. Spelling, grammar, and punctuation have been corrected for readability. Repeated setup instructions, routine command output, and very basic one-off questions have been omitted or shortened. The important questions, decisions, disagreements, AI mistakes, corrections, and development discussions have been retained. The wording is lightly edited and this is not a verbatim export.

---

## 1. Choosing the challenge

**Abhinav:**  
I’m applying for a Software Development Intern position at New Western. The application requires completing one of three build challenges from their GitHub repository. I’m thinking of choosing Track 3, Messy Property Data. Please review the challenge, explain what I need to build, identify all the deliverables, and give me a solid plan before we start.

**Claude:**  
Track 3 is a good choice. The problem is not simply to clean a CSV file. It is to build an application that determines which data can be corrected safely, which records need human review, and why a particular change was made.

The sample contains 187 rows representing approximately 120 distinct houses. It includes duplicate records, unreliable IDs, similar-looking but different properties, missing or shortened ZIP codes, impossible prices and square-footage values, inconsistent dates, and conflicting prices.

A few important points stood out:

- Property IDs cannot be trusted as unique identifiers.
- Matching should rely on normalized address, city, and state rather than source IDs or property characteristics.
- Similar property details do not prove that two addresses represent the same house.
- Missing or ambiguous ZIP codes should not be guessed.
- Price conflicts should be reviewed by a person.
- Original records should be preserved, and imports should be staged before trusted data is changed.

I recommended building CSV import and preview, a data-quality report, a human review queue, property history, and CSV export. AI could provide suggestions for difficult cases, but a person should make the final decision.

**Abhinav:**  
I’m concerned that Render’s free service can go to sleep and that data might disappear after redeployment. What about Vercel? I also want to understand how redeployment affects the application and how we can make sure reviewers’ approvals are not lost.

**Claude:**  
Vercel with Neon Postgres is a good option. The important thing is to store persistent information in the database, not in local files or application memory. When a reviewer approves a value, the backend should save the property update, review decision, and history entry to Neon. A redeployment replaces application code, not database records.

We should also avoid startup scripts that reset tables, protect human decisions from later imports, and keep preview and production databases separate.

**Abhinav:**  
So, if a reviewer approves something, what exactly prevents that approval from being lost after a redeployment?

**Claude:**  
The approval should be saved to Neon as soon as the reviewer clicks the button. The backend should update the property, mark the review item as approved, and add a history record in one database transaction. The interface should only show success after the save completes. Every page load should retrieve the review queue from Neon.

We also need to make sure that a later import does not overwrite an approved value and that the production app is connected to the correct database.

---

## 2. Agreeing on the data rules

**Claude:**  
Before coding, I recommend agreeing on the rules for automatic corrections, warnings, human review, and rejected records.

For example, formatting differences and known city misspellings can be corrected automatically. Price conflicts, impossible values, and uncertain ZIP codes should be flagged. A row without a usable address or a file missing required columns should be rejected, but the reason should be retained.

**Abhinav:**  
That makes sense. I agree that price conflicts should go to a person instead of automatically choosing the majority. I also think properties with missing beds or baths should still be exportable with a warning, rather than blocking the whole property.

For ZIP codes, I don’t want the system to guess the missing digit. If another record for the same house has the complete ZIP code, we can use that. Otherwise, it should stay flagged.

**Claude:**  
Agreed. I also recommend these rules:

- Standardize casing, spaces, address abbreviations, known city misspellings, currency formatting, square-footage text, and dates.
- Fill missing fields only when another record for the same property provides reliable information.
- Keep impossible prices and square-footage values for human review.
- Do not merge different addresses just because the property details look alike.
- Preserve rejected rows and explain why they were rejected.

There are also four future listing dates and 29 groups of lookalike houses. I recommend flagging future dates and never automatically merging lookalikes.

**Abhinav:**  
Yes, I agree with those rules. Different addresses could be different properties even if they have the same year built, lot size, and estimates. We should not merge them.

I also want to understand `days_listed`. I think it means how many days a property has been listed on a portal. Isn’t that different from the listing date?

**Claude:**  
You’re right. They represent different things:

- `listed_date` is the date the property was listed.
- `days_listed` is how long it has been on the market.

I checked the actual data and initially found that the values appeared inconsistent in almost every row. However, I had compared them against the current date without knowing when each source collected its data. That was too broad a conclusion.

After checking the records more carefully, 23 rows were demonstrably inconsistent. I recommend keeping both fields separate and adding a note only when the two values cannot both be true. They should not block export or automatically enter the review queue.

**Abhinav:**  
That’s what I was thinking. `days_listed` is not the same as the listing date. I’m okay with keeping both fields, but I don’t want to change the price tie-breaker based on this. Let’s keep the original tie-breaker.

Also, is the initial deployment step really necessary? I don’t want to spend too much time on something that doesn’t add features.

**Claude:**  
We should keep a small deployment and persistence check because the challenge requires a working live application. It is better to discover hosting or database problems early. We can keep it simple: deploy a basic app, save one row to Neon, redeploy, and confirm the row remains. Then we build the actual application on top of it.

**Abhinav:**  
Okay. We’ll keep the original tie-breaker and do the initial deployment check. We can work on the AI features only if time permits.

---

## 3. Setting up the project and starting development

**Abhinav:**  
I’ve created the project folder at `~/github_prj/property-data-trust`. I already have GitHub and Python, but Node and npm were not installed. I installed Node, and then we found that my Python version was 3.11.

**Claude:**  
The project needs Python 3.12 or newer. We tried installing Python 3.13 through pyenv, but the build failed at the final stage. Rather than spend time debugging the source build, we used Homebrew to install Python 3.13 and created a virtual environment for this project.

**Abhinav:**  
Python 3.13 is working now. I also noticed that my Git name and email commands did not return anything. Why do we need to set those? Is there another way?

**Claude:**  
Git records an author name and email with each commit. They help identify who made the changes and allow GitHub to associate commits with your profile. We can set them globally or only for this project. You chose to configure them globally.

**Abhinav:**  
That’s done. I also created the Vercel and Neon accounts. We can start.

**Claude:**  
Great. We’ll use Python and FastAPI for the backend, React and TypeScript for the frontend, Neon Postgres for persistent data, and Vercel for deployment. The first step is to confirm that the application can connect to Neon and that data survives a redeployment.

**Abhinav:**  
I’ve completed the initial setup and deployment checks. Let’s move on to the actual application.

**Claude:**  
The basic application is deployed and connected to Neon. The database structure is in place for imports, raw rows, findings, properties, review items, and change history. We can now build the cleaning and matching rules.

---

## 4. Building the cleaning and matching logic

**Claude:**  
I’ve added the initial cleaning rules and tests. They cover address formatting, city spelling corrections, prices, square footage, dates, ZIP codes, and missing values. The original imported data is preserved so that changes can be traced.

I also checked the rules against the clean reference file to make sure the cleaning logic was not creating unnecessary warnings on known-good data.

**Abhinav:**  
The proposed price and square-footage limits look reasonable. We can use those.

**Claude:**  
The next part is duplicate matching. The application will compare normalized address, city, and state. It will not rely on property IDs or matching characteristics. Missing values can be filled from another record only when the records are confidently identified as the same property.

After matching, the 187 source rows represent 120 houses. The initial results show 68 houses ready to export, 44 with warnings, and 8 blocked.

**Abhinav:**  
I haven’t run the Step 4 commands yet. Also, I don’t remember writing Python code. Are you writing it on your end? Did you already download the source file?

**Claude:**  
Yes. I’ve been generating and testing the code, then placing the project files in your local project folder. You are directing the product decisions, setting up the environment and accounts, running the commands, deploying the application, and testing it.

The challenge allows AI-generated code, but you should understand the main parts and be able to explain the application honestly. The challenge’s messy sample file and clean reference file have also been downloaded. The clean file is used only for independent verification, not to create the cleaning rules.

---

## 5. Import workflow and improving the interface

**Claude:**  
The import workflow is now designed to stage a CSV, validate it, and show a preview before the user chooses to add it to trusted data. Database changes are transactional, so a failed import should not leave partially updated trusted data.

**Abhinav:**  
Will there be a separate page where a reviewer can see which records need attention? Also, the report looks basic. Can we make it more attractive? I would prefer house icons instead of plain square blocks, better colors, and a stronger headline.

**Claude:**  
Yes. The review queue will be a separate page. For the report, I suggest using a small street of houses:

- Green houses for properties ready to export.
- Amber houses for properties that can be used with warnings.
- Red houses for properties blocked until someone makes a decision.

I’ll also organize the report into three sections: “What We Found,” “Before and After,” and “Quality by Source.”

**Abhinav:**  
Please give those three sections separate borders. Use suitable background colors too, but make sure the data remains easy to read. I also want the upload page to look more polished.

**Claude:**  
I’ve added separate bordered panels with subtle background colors and checked the text contrast. The upload page now has a clearer layout, a house illustration, three steps—Check, Preview, Decide—and a “Try the sample file” button.

**Abhinav:**  
I’ve run the commands, pushed the changes, and tested the live application. The new layout looks better.

---

## 6. Review queue, history, and login

**Claude:**  
The review queue is now available. Blocked properties appear first. Reviewers can compare source values, see a recommendation and its reason, approve a suggested value, enter a different value, or reject it. Each decision is saved with a name, timestamp, and reason.

There is also a property history page showing previous changes and decisions.

**Abhinav:**  
I noticed that the review page says “59 questions” and “52 houses,” with “8 blocked.” Doesn’t that add up to 60?

**Claude:**  
Those numbers describe different things. There are 59 review questions across 52 houses because some houses have more than one question. The 8 blocked houses are included in those 52, not additional houses.

**Abhinav:**  
Then the wording should make that clearer. Please use: “They’re about 52 houses, because some houses have more than one decision to review. 8 of those 52 can’t be exported until the price is settled, so they appear first.”

**Claude:**  
I’ve updated the wording to make the distinction clear.

**Abhinav:**  
What about adding a login page? At the moment, anyone can type any name, so there isn’t much accountability. If we add login, should we provide demo credentials for reviewers?

**Claude:**  
I recommend skipping login for this challenge. A shared demo account would not establish individual accountability, while a proper login system would require separate accounts, password handling, sessions, and protected routes. It would also add friction for someone evaluating the application.

**Abhinav:**  
Let’s skip login for now. Make sure the decision log says that in production, employees would use company credentials and their names would be captured from those accounts. I also want to work on the AI features.

**Claude:**  
Agreed. We’ll document the login decision and finish the export workflow before adding AI features.

---

## 7. Export workflow

**Claude:**  
The export page now includes search and filters. The regular CSV export includes the 68 complete houses and the 44 houses with warnings, for 112 houses in total. The 8 houses with unresolved price conflicts are excluded. There is also an option to export only the 68 complete houses.

**Abhinav:**  
If the 44 records with missing information are approved or rejected in the review page, will they become downloadable? Does Download CSV include both the 68 and the 44? Also, “Houses” doesn’t make sense as a menu label when the other pages are called Import and Review.

**Claude:**  
The regular export already includes the 44 houses with warnings. If a missing value is filled, its warning is removed. Rejecting a question without providing a value does not make the missing information disappear. The 8 houses with unresolved prices remain excluded.

I’ve also renamed the menu item from “Houses” to “Export,” so the navigation is now Import, Review, and Export.

**Abhinav:**  
I tested the live site. In the Export section, are we looking at one selected file from Past Imports, or all imported files together?

**Claude:**  
The export represents the combined trusted property list. Selecting an older import opens that import’s report; it does not change the export dataset. A newly uploaded file affects trusted data only after the user chooses “Add to trusted data.” New properties are added, and existing properties are updated according to the agreed rules.

---

## 8. Adding AI features

**Abhinav:**  
For the AI features, I like the idea of an AI review assistant and an AI duplicate finder. But don’t we already match addresses with typos?

**Claude:**  
The existing deterministic rules handle formatting differences such as capitalization, spacing, and common abbreviations. They do not handle arbitrary misspellings, such as “Hickry” instead of “Hickory.”

The AI duplicate finder can identify possible matches that the deterministic rules miss. The review assistant can provide a second opinion on difficult cases. In both cases, AI should make recommendations, not final decisions.

**Abhinav:**  
I have a Claude subscription. Would that work, or is there another way to use AI in the application?

**Claude:**  
A Claude chat subscription is separate from API access. An application needs an API key and API billing or available credits. For this project, we can use Gemini through its API. We’ll store the key in environment variables and never put it in the public repository.

**Claude:**  
The AI features have been added to review possible address duplicates and provide second opinions on difficult review cases. The application should continue to work if the AI service is unavailable.

The first tests used scripted stand-in responses. Those tests passed, but they did not confirm that the real Gemini API request was correct.

**Abhinav:**  
I ran the AI check, but Gemini returned HTTP 400 errors.

**Claude:**  
I investigated the request format and found that the code used the wrong spelling and casing for the JSON response format value. The test stand-in had accepted the incorrect value, so the automated tests did not catch it. I’ve corrected the request.

**Abhinav:**  
I ran it again. One Gemini model returned a 503 error because of high demand. The backup model ran, but then the checking script crashed with a `KeyError`.

**Claude:**  
That is a separate issue in the checking script. It was comparing an address that had been normalized with another address that had not been normalized in the same way. I’ve fixed the script and added tests.

**Abhinav:**  
The next run gave me 8 correct results out of 9 address pairs. But it marked 4518 Mesquite Ave and 4581 Mesquite Ave as different houses with high confidence, even though they are the same house with two digits swapped. The second-opinion request was unavailable because both models were busy.

**Claude:**  
That is an important finding. The model gave a confident but incorrect answer. It shows why AI confidence should not be treated as proof. The application should make it clear that AI suggestions are advisory and that a person must confirm a merge.

---

## 9. Handling uncertain addresses

**Abhinav:**  
On the live site, AI later said 4518 and 4581 Mesquite Ave were probably the same house. But if they are the same property and one address is a typo, how do we know which address is correct?

**Claude:**  
The available data does not establish which address is correct. The two addresses come from different sources, and neither source provides enough evidence to be treated as definitive.

I suggest adding an option called “Same house, not sure which address.” This would allow the records to be grouped as one property without pretending that we know the correct address. The review queue would show both candidate addresses and their sources. A reviewer could select one, enter another address, or defer the decision.

The address would remain flagged until it is resolved, and the decision would be recorded in the property history. In a real-world workflow, the team could contact the listing agent to confirm the correct address.

**Abhinav:**  
That makes sense. What do you think about showing AI confidence labels?

**Claude:**  
I initially recommended removing confidence labels because Gemini marked even an incorrect answer as high confidence.

**Abhinav:**  
Let’s keep the confidence labels. We can explain in the AI log that AI answers are advice and may change depending on the model. Go ahead with the “not sure which address” option.

**Claude:**  
The new option has been implemented. The two records can be grouped as one property without guessing which address is correct. A question is added to the review queue, and the reviewer can resolve it later. The confidence labels remain in the interface.

---

## 10. Robustness testing and corrections

**Abhinav:**  
Let’s continue with the robustness work. You can ignore the 24-hour deadline for now, but keep track of the time spent.

**Claude:**  
I tested the application with malformed files, unexpected column names, different delimiters and encodings, invalid state formats, hidden characters, repeated clicks, and larger files.

The testing uncovered several issues:

- “List Price” was not accepted as an alternative column name.
- Semicolon-delimited, tab-delimited, and Excel Unicode files were not accepted.
- Full state names and state abbreviations were not handled consistently.
- A search containing a hidden character could crash.
- Very large files could overload the review page.

I added a file-size limit and clearer error messages. I also tested repeated imports and clicks to make sure duplicate records were not accidentally created.

**Claude:**  
The test suite reached 199 passing tests at this stage. I also checked the application against the challenge’s clean reference data, which was kept separate from the cleaning rules.

---

## 11. Documentation and submission preparation

**Claude:**  
The remaining work is the README, AI log, decision log, AI interaction history, and a 3–5 minute video walkthrough. The README should explain the problem, what the application does, how to run it, its architecture, key decisions, and known limitations.

**Abhinav:**  
For the AI log, I want to make sure it talks about AI use in teams generally, not just this application. Mention that results should always be verified. For example, if we prepare a report, it is useful to check the numbers against a reliable historical source before sharing it.

**Claude:**  
That makes sense. The AI log will say that AI should not have the final word on a team. Its results should always be verified. For a report, figures should be checked against a reliable historical source before they are shared.

**Abhinav:**  
For the decision log, I want to highlight the “Same house, not sure which address” decision. Also mention that the listing agent could be contacted later to confirm the address.

For the “What I did without AI” section, I want to explain that I made the product and design decisions: how the pages should look, which buttons and features to include, and the difficult data decisions. I also want to mention that I kept the original price tie-breaker and the AI confidence labels even though you suggested changing them.

**Claude:**  
I can describe your contribution accurately: you directed the interface and product experience, chose the features and buttons, made the important data decisions, challenged assumptions, tested the live application, and decided which recommendations to accept. I should not say that you independently wrote the generated code. The transcript shows that I generated much of the code based on your direction.

**Abhinav:**  
That’s fine. For the README, I want the problem section to be short, no more than about four lines. I also want the key decisions section to include a place for the decision log link. Remove limitations that are not necessary to highlight, but keep the important ones.

**Claude:**  
I shortened the problem section and revised the README. The suggested problem statement is:

> One house can reach a real estate team from several sources, with two prices and a misspelled address. Today, employees clean that by hand and decide which records match and which price to believe. Property Data Trust does the cleaning and matching, then shows people only the records that need a decision, with the evidence side by side.

The README explains the workflow and architecture. The local development address is an instruction for running the application on a developer’s computer, not a public link. The deployed application URL is the one reviewers should use.

**Abhinav:**  
The decision log looks good. For hosting and cost, mention that if 1,000 people use the application, we would need to buy Gemini API credits.

**Claude:**  
Added. The decision log now explains that the free AI limit would be the first constraint at that scale, so Gemini API credits would be needed.

**Claude:**  
I’ve also drafted the AI log. It includes the tools used, three important prompts, examples of where AI was wrong, how the work was verified, what you directed without AI, and the full-history references.

**Abhinav:**  
One more thing: the AI log should say that verification is important generally. If a team is preparing a report, they should check the results against a reliable historical source before sharing it.

**Claude:**  
Agreed. I updated the final section to say that AI should not have the final word on a team. Its results should always be verified; for example, report figures should be checked against a reliable historical source before being shared.

---

