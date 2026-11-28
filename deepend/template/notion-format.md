# Format for Notion pages, review.md, and progress.md

`deepend notion render` produces these layouts. Edit `deepend/tools.py` to change them, not the pages by hand.
Write for a reader with limited time and attention. Each page must show, in 5 seconds: what to do next, and how far along the learner is.
Use the same layout every time, so the learner always knows where to look. Follow `style.md` for the wording.

## Rules for every page

1. Start with a callout block: "Next: <one action that takes less than 2 minutes>".
2. Use H2 headings only. No H3. Maximum 3 headings on a page.
3. One idea per bullet. Maximum 12 words per bullet.
4. Bold only the key word of a line, one bold item per line.
5. Maximum 5 visible items in a list. Put the rest in a toggle named "Later (<count>)".
6. Use the same status icons everywhere: ✅ done · 🔨 in progress · ⏳ not started · 🔁 review · ⏭️ skipped.
7. Write dates as YYYY-MM-DD. No times.
8. Links: put the lesson title and the time as the link text, for example [Web search, 3:49](url). Never show a lecture ID.
9. No paragraphs. No tables wider than 4 columns.
10. Rewrite the page in place. Do not append a log to the bottom.

## Page "deepend progress"

```
> Next: <one action, less than 2 minutes>

## <course title>
▓▓▓░░░░░░░  3 of 10 projects · capstone ⏳
**Now:** 🔨 p04 <title> — <status> — about <minutes> min left

## Projects
| # | Project | Status | Concepts |
|---|---|---|---|
| p01 | <short title> | ✅ | <2 or 3 concept names> |
| p02 | <short title> | 🔨 | ... |
(Show at most 5 rows: the current one, the 2 before it, the 2 after it. Put the others in "Later (<count>)".)

## Concepts
✅ **<count> mastered** · 🔁 **<count> to review**
```

Progress bar: 10 characters. Filled blocks = round(10 × done ÷ total).

## Page "deepend review"

```
> Next: review **<first open concept>** (<minutes> min)

## Do now
- [ ] 🔁 **<concept>** — <why, max 8 words> — [<lesson title>, <time>](url)
(Maximum 5 open items, oldest first.)

## Later (<count>)
(toggle with the other open items)

## Done
(toggle with checked items, newest first, maximum 10; delete older ones)
```

When the learner shows that a concept is mastered, check its box and move it to "Done". Do not delete it at once.

## Knowledge base files (kb/*.md)

Keep each section to 3 bullets or fewer. Put the "How it fails" section before long text. A learner reads this file when something breaks.

## Page "Lesson N: <title>"

The reading page of a module. `deepend lesson` writes the text one time. The HTML reading page and this Notion
page use the same Markdown, so the two never differ. This page is the one exception to rules 2 and 9: it has
one H2 heading for each part, and it has paragraphs.

```
> **Read:** about <minutes> minutes. **Then you build:** <the mini build>

## The idea in 3 lines
## <part 1> ... <part 5>      (each ends with: Source: course video "<title>", mm:ss)
## Check yourself             (2 questions, each with its answer)
## Now build
```

