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
| 0:15–2:40 | Journey script (4 themes) | Spoken, no slides |
| 2:40–4:40 | Live demo | Start the tests first, come back to them at the end |
| 4:40–5:00 | One-line takeaway | Hand over to questions |

If you run over, drop the architecture docs step in the demo first, then
shorten the styling sentence in theme one.

## Script (about 390 words)

> Two days ago I had a blank page and the same brief you all had. I'm an
> infrastructure engineer, not a developer, so rather than show you
> features, I want to share what surprised me.
>
> **First, speed and cost.** Blank page to what you'll see in about eight to
> ten hours. And the whole build used about a quarter of one week's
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
> through all 33 and gave me a prioritised list. Separate security reviews
> found real problems. Fraud alerts were being sent to the person under
> suspicion. And any signed-in user could see every request just by
> changing the number in the address bar. Both are fixed, and both now have
> tests.
>
> **Which brings me to trust.** I've ended up trusting Claude to write the
> code, but that trust was earned, not assumed. The tests, the reviews and
> my own eyes all caught things. I spotted an icon showing a raw code
> instead of an arrow. My job shifted from writing code to deciding what I
> wanted, asking good questions and checking the answers. At one point I
> built charging one request to several cost centres. When I realised each
> one would need its own finance approver, I reverted it in minutes, and the
> reason is written down as a decision record.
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

Not needed, because the demo is the visual. If you want something on screen
while you talk, use one static slide with four figures:

**8–10 hours · 27% of a week's Pro allowance · 148 tests · 33 NCSC principles reviewed**

## Where the figures come from

| Figure | Source |
|---|---|
| 8–10 hours | Jon's estimate, from a blank page to the current app |
| 27% of a week's allowance | The Claude Pro usage card. The week reset at 06:00 on 2 Dec, before the build started. It may include a little other use of Claude. |
| About 670,000 tokens written by Claude | The session logs for this project |
| 148 tests | `tests/` (see the file table in the README) |
| 33 NCSC principles | [NCSC-REVIEW.md](NCSC-REVIEW.md) |
| Issues found and fixed | [SECURITY.md](SECURITY.md), [ACCESSIBILITY.md](ACCESSIBILITY.md) and the git history |

## About the audience (inferred)

Everyone has built the same brief, so they'll be listening for how my
approach differed. Theme three (security) and theme four (trust that was
earned through checks) are probably the most distinctive points.
