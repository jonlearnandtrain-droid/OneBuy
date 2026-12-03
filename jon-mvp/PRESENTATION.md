# OneBuy: presenter notes

A 5-minute playback for the course group and trainer: about 2.5 minutes on
the learning journey, then a 2-minute live demo. The focus is what I learned,
not a tour of the app.

## Before you start

- [ ] Start the app in demo mode:
      `cd ~/OneBuy/jon-mvp && ONEBUY_DEMO=1 .venv/bin/uvicorn app.main:app --reload`
- [ ] In the app, go to **Setup** and choose **Load sample data**.
- [ ] Open a second terminal tab and run `cd ~/OneBuy/jon-mvp`, ready for the tests (the command fails from `~/OneBuy`).
- [ ] Open the GitHub repo in a browser tab (this is the backup if the app fails).
- [ ] Have screenshots of each demo step, or a recording, ready to show.
- [ ] Rehearse once with a timer.

## Run sheet

| Time | What | Notes |
|---|---|---|
| 0:00–0:15 | Opening line | App already running, sample data loaded |
| 0:15–2:40 | Journey script (4 themes) | Slides 1–6, see the Slides table |
| 2:40–4:40 | Live demo | Start the tests first, come back to them at the end |
| 4:40–5:00 | One-line takeaway | Hand over to questions |

If you run over, drop the architecture docs step in the demo first, then
shorten the styling sentence in theme one.

## Script (about 390 words)

> Two days ago I had a blank page and the same brief you all had. I'm an
> infrastructure engineer, not a developer, so rather than show you
> features, I want to share what surprised me.
>
> **First, speed and cost.** Blank page to what you'll see in about seven hours of hands-on time,
> spread across one day. And the whole build used about a quarter of one week's
> allowance on a standard Pro plan. I'd assumed something this size would
> burn through far more. That speed changed what I was willing to try. I
> pointed Claude at a website whose look I liked and said "make it feel like
> this". I got a new theme, inspired by it, with no brand assets copied.
>
> **Second, quality wasn't a phase at the end.** Every time a piece was
> built, tests were written and run there and then. I watched them pass
> before we moved on, and there are now 148 of them. Accessibility was the
> same. I asked for a WCAG check, and it found low-contrast text, form
> fields without labels and no skip link, then fixed them.
>
> **Third, security came from asking the right question.** I asked how the
> app measured up against the NCSC's Secure by Design principles. It worked
> through all 33 and gave me a prioritised list. A security review found
> fraud alerts were being sent to the person under suspicion. And when I
> asked "should Alex really be able to see everyone's requests?", the
> answer was no: anyone could see every request just by changing the number
> in the address bar. Both are fixed, and both now have tests.
>
> **Which brings me to trust.** I've ended up trusting Claude to write the
> code, but that trust was earned, not assumed. The tests, the reviews and
> my own eyes all caught things. I spotted an icon showing a raw code
> instead of an arrow. My job shifted from writing code to deciding what I
> wanted, asking good questions and checking the answers. I sent 112
> prompts in total. Half were two- or three-word go-aheads like "Push now".
> The ones that mattered were the questions and the business detail:
> approval limits, who approves what, and "is this too complicated?"
>
> So my takeaway: the skill isn't coding any more. It's asking and
> checking. Let me show you.

## Demo click path (2 minutes)

| Time | Do | Say |
|---|---|---|
| 0:00 | In the terminal, run `cd ~/OneBuy/jon-mvp && .venv/bin/python -m unittest` (it takes about 65 seconds) | "That's all 148 tests running. We'll come back to it." |
| 0:10 | One-click sign in as **Alex Engineer** | "Alex only sees his own requests. That was a security fix, not part of the original brief." |
| 0:25 | **New request**: add an item at £900 and watch the route preview, then raise the quantity | "The approval route updates as I type. Once the total including VAT passes £1,000, it goes to procurement and gains approvers." |
| 0:55 | Sign out, one-click sign in as **Drew Director** | "Same app, different view. Oversight roles see everything, including Metrics." |
| 1:15 | Open **OB-0009** (the sent-back sample request) | "This is the icon bug I spotted. Small, but it shows checking still matters." |
| 1:30 | Show `NCSC-REVIEW.md` or the HLD on GitHub | "Every principle is rated with evidence, and the architecture docs were written from the code." |
| 1:50 | Back to the terminal | "148 tests, all passing." |

## Backup plan

- **If the app won't start:** show the GitHub repo instead. The README, the
  NCSC review and the HLD diagrams all display there without the app running.
- **If the demo goes wrong part-way:** switch to the screenshots of each step.
- **Safest option:** record the 2-minute demo beforehand (Cmd+Shift+5 on the
  Mac) and play the recording.

## Slides

Six slides, one per part of the script. The script for each slide is in its
speaker notes. The deck is a private claude.ai artifact ("OneBuy playback"),
which can be downloaded as PowerPoint or PDF.

| Slide | Show it when you say | Time |
|---|---|---|
| 1. Blank page to a secured, tested app in a day | "Two days ago I had a blank page…" | 0:00 |
| 2. Faster and cheaper than I expected (about 7 hours, 27%) | "First, speed and cost…" | 0:15 |
| 3. Quality wasn't a phase at the end (148 tests, WCAG 2.2 AA) | "Second, quality wasn't a phase…" | 0:50 |
| 4. Security: ask the right question (33 principles, two catches) | "Third, security came from asking…" | 1:15 |
| 5. Trust was earned, not assumed (what caught things, prompts by type) | "Which brings me to trust…" | 1:50 |
| 6. The skill isn't coding any more. It's asking and checking. | "So my takeaway…", then switch to the app | 2:30 |

Leave slide 6 on screen while you start the tests, then switch to the app.

## Where the figures come from

| Figure | Source |
|---|---|
| About 7 hours | This session's logs: about 6¾ hours of active time building the app, 10:30–23:03 on 2 Dec, counting gaps over 15 minutes as breaks (about 9 hours if only gaps over 30 minutes count). Docs and presentation took about another 1 hour 10 minutes. |
| 27% of a week's allowance | The Claude Pro usage card. The week reset at 06:00 on 2 Dec, before the build started. It may include a little other use of Claude. |
| About 670,000 tokens written by Claude | The session logs for this project |
| 148 tests | `tests/` (see the file table in the README) |
| 33 NCSC principles | [NCSC-REVIEW.md](NCSC-REVIEW.md) |
| 112 prompts | `jon's prompts.md` (kept out of git): 112 typed by Jon, not counting automatic entries such as agent reports |
| Issues found and fixed | [SECURITY.md](SECURITY.md), [ACCESSIBILITY.md](ACCESSIBILITY.md) and the git history |

## The prompts I used

From `jon's prompts.md`: 112 prompts typed by me between 10:27 on 2 Dec and
00:18 on 3 Dec. Automatic entries such as agent reports and terminal output
are left out. The file itself stays out of git.

| Type | Count | Examples |
|---|---|---|
| Go-aheads ("Push now", "Commit and start 5", "Yes, build it", "run it as is") | 55 | "Push now" alone: 19 times |
| Questions to learn or decide | 19 | "what is autocompact?", "is it best practice to commit now?", "does the app log you out after a period of inactivity?" |
| New features and requirements | 16 | The R2–R14 list, "lets build real logins now", Apple-style theme |
| Business context and decisions | 12 | Approval limits and roles, "limit is after VAT", dropping per-line cost centres |
| Security and review requests | 5 | "/security-review", NCSC principles, "should all users see all requests?" |
| Bugs I spotted | 2 | The OB-0009 icon, the test command failing from the wrong folder |
| Documentation and presentation | 3 | Architecture docs, these notes |

I used my /sharpen skill 4 times, for the biggest asks: the first MVP plan,
the R2–R14 requirements, the architecture docs and this presentation.

The counts are my own grouping, so treat them as approximate.

## About the audience (inferred)

Everyone has built the same brief, so they'll be listening for how my
approach differed. Theme three (security) and theme four (trust that was
earned through checks) are probably the most distinctive points.
