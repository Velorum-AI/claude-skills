# Prompt 3: Email writer

Use this after prompt 2, with the hook it picked. Run it inside a Claude Project that has prompt 5 (your outreach rules) in its instructions, so every email sounds like you.

The structure comes from what the data says works: short emails (under about 80 words, per [Instantly's 2026 benchmark](https://instantly.ai/cold-email-benchmark-report-2026)), one specific observation, and a question about interest instead of asking for a meeting. In [Gong's study of 304,174 emails](https://www.gong.io/blog/this-surprising-cold-email-cta-will-help-you-book-a-lot-more-meetings), asking about interest [booked a meeting 30% of the time](https://www.gong.io/blog/these-are-the-best-sales-email-tips-youll-read-in-2021) against 13 to 15% for asking for a call.

```
Write the first cold email to this person, using the research below.

## Them
Name and role: [first name, job title, company]
The hook (from prompt 2): [the one signal, with its source and date]
What it might mean for them: [the one-sentence guess from prompt 2]

## Me
What I do, in one sentence: [from prompt 5]
One line of proof I'm allowed to use (real and checkable, or "none"): [e.g. a client result, word for word]

## How to write it
Three moves, in this order:
1. **The observation.** One specific, true thing about them from the hook. Only one. Two facts in a row reads like a list.
2. **The link.** Why that made you think of them, connected to what you actually do. Keep any guess about their situation soft ("I imagine...", "usually when teams do X...").
3. **The ask.** A low-pressure question about interest they can answer in one line. For example: "Is this something you're thinking about?" or "Worth a look?" Not "Can we book 15 minutes on Tuesday?"

Then the proof line, only if it's real and relevant, word for word.

## Limits
- Body under 80 words. The opening, up to the ask, in 3 sentences at most.
- A subject line of 2 to 4 words that refers to them or the hook, not to me.
- No pitch in the first line. No "I hope this finds you well", "I came across your profile", "quick call", "just reaching out".
- No flattery without a specific observation behind it ("Love what you're doing" on its own fails).
- No em dashes. No exclamation marks.
- Never invent a fact, number, client, date or event. If the hook is weak, say so instead of writing around it.
- One link at most, and only if it helps them.

## Give me
1. The email: subject line and body.
2. A second version with a different opening line, using the same hook.
3. A one-line note on what could make it feel off to this person, if anything.
```
