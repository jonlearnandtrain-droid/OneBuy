# OneBuy – requirements for version 2

Jon's list of what to change or add, based on using the MVP.
Fill this in, then hand it back to Claude to plan and build.

**Priority key (MoSCoW)**
- **Must:** needed for the 15:00 demo
- **Should:** important, do next
- **Could:** nice to have
- **Won't (for now):** agreed not to do yet

**Size key** (Claude's estimate): **S** < 30 min · **M** 30–60 min · **L** > 1 hour.
⚠️ marks a change to the approval rules or the data model, which ripples
through the app, its tests and the CSV.

---

## Summary

Priorities marked *(suggested)* are Claude's suggestions for Jon to confirm.

| # | Requirement | Priority | Size |
|---|---|---|---|
| R1 | Multiple lines per request | ✅ Done | L ⚠️ |
| R2 | Stop self-approval | ✅ Done | S |
| R3 | Send back for changes | ✅ Done | M ⚠️ |
| R4 | Live approval route preview | ✅ Done | S–M |
| R5 | Move the cost centre field | ✅ Done | S |
| R6 | Charge to several cost centres | ❌ Dropped: raise one request per cost centre | M–L ⚠️ |
| R7 | Attach the supplier quote | ✅ Done | M |
| R8 | Attach a receipt / proof of delivery | ✅ Done | S (after R7) |
| R9 | PO number field for procurement | ✅ Done | S |
| R10 | Show prices ex VAT, VAT and total | ✅ Done | M ⚠️ |
| R11 | Auto-fill lines from a quote (AI) | ⏸️ On hold: needs paid API access | XL |
| R12 | Look and feel inspired by u.cisco.com | ✅ Done | M |
| R13 | Metrics page: what's being bought | ✅ Done | M |
| R14 | Spot possible fraud, alert Deputy Director | ✅ Done | L |

---

## R1 – Multiple lines per purchase request ⚠️

**User story**
As a requester, I want to add several items (lines) to one purchase request,
so that I can raise everything I need for one piece of work in one go,
and it's approved once.

**What it means (draft – suggestion, please correct)**
- A request has a **header**: requester, cost centre, justification, and
  maybe a title (e.g. "Server room refresh").
- A request has **one or more lines**. Each line has: line type, item name,
  SKU/part number, description, price per unit, quantity, line total.
- The **request total** is the sum of all line totals.
- On the form you can **add** and **remove** lines before submitting, and
  the request total updates as you type.

**Acceptance criteria (how we'll know it works)**
- [x] I can add at least 10 lines to a request and remove any of them before submitting.
- [x] Each line shows its own total, and the request total is the sum of the lines.
- [x] A request can't be submitted with no lines, or with a line missing item, price or quantity.
- [x] The request page shows all lines in a table with the request total.
- [x] The approval route is worked out from the request total (same limits as now).
- [x] The CSV export includes the lines (see question 6).
- [x] Existing tests still pass, and new tests cover a multi-line request.

**Questions for Jon** (your answers change how this is built)
1. **Line types:** which types exist? *Suggestion:* Hardware, Software,
   Services, Consumables, Other. Do you need any others?
2. **Approval:** is approval based on the **request total**? *Assumed yes.*
   Or do some types need different or extra approvers (e.g. software needs IT
   security sign-off)?
3. **Who buys it:** can one request mix routes? For example, a £50 cable
   bought locally and a £40k server through procurement in the same request.
   Or is the £1,000 rule applied to the **request total**? *Assumed:
   request total.*
4. **Ordering and delivery:** are lines ordered and delivered **together**
   (simplest), or can each line have its own supplier, order reference and
   delivery? *Suggestion for now: together.*
5. **Cost centre:** one per request (as now), or per line?
6. **CSV:** one row per **line** (better for finance analysis) or one row per
   **request** with the lines squashed together? *Suggestion: one row per line.*
7. **Supplier:** should each line (or the request) have a preferred supplier field?
8. **Old requests:** fine to reset the demo data? *Assumed yes. It's
   only test data.*

**Notes on size** ⚠️
- New `request_lines` table; price, quantity and SKU move off `requests`.
- The form needs "add line" and "remove line" (htmx handles this nicely).
- The request page, home lists, CSV and tests all change.
- If question 2, 3 or 4 is answered "per line", this grows from **L** to
  **XL**. Keep it per request for the 15:00 demo.

**Priority:** ? **Size:** L

---

## R2 – Stop self-approval

**User story**
As the business, I want nobody to approve their own request, so that every
purchase is checked by someone else.

**Acceptance criteria**
- [x] If the requester would be an approver on their own request, the next
      eligible person approves instead (e.g. a Senior Engineer's own request
      goes to their line manager or the next role up).
- [x] Nobody can approve the same request twice (line manager and business
      unit approver must be different people).
- [x] The app refuses an approval from the requester even if they try a
      direct link.
- [x] Tests cover each of the above.

**Questions**
- If the requester is a Senior Engineer raising £5k (within their own
  limit), who approves: their line manager, or the next role up? *Suggested:
  their line manager.*

**Priority:** Must *(suggested)* · **Size:** S

---

## R3 – Send back for changes ⚠️

**User story**
As an approver, I want to send a request back to the requester with a
comment, so that small problems can be fixed without rejecting it.

**Acceptance criteria**
- [x] Approvers get a third button, **Send back**, which needs a comment.
- [x] The request goes to a new status, **Returned for changes**, and the
      requester is notified with the comment.
- [x] The requester can edit the request and resubmit it.
- [x] On resubmission the approval route is worked out again (the total may
      have changed), and previous approvals are cleared.
- [x] The timeline shows the send-back and the resubmission.

**Questions**
- After resubmitting, should approval start again from the line manager?
  *Suggested: yes, as the request may have changed.*

**Priority:** Should *(suggested)* · **Size:** M (needs an edit form)

---

## R4 – Live approval route preview

**User story**
As a requester, I want to see who will need to approve my request while I
fill it in, so that I know how long it might take and who to chase.

**Acceptance criteria**
- [x] As the total changes, the form shows the route, e.g.
      "Sam Senior → Chris Chief → Leo Finance → procurement".
- [x] It shows whether it will be self-purchase (under £1,000) or procurement.
- [x] It updates within a second of typing, with no page reload (htmx).

**Questions**
- None. Builds on R1 (the total will come from all the lines).

**Priority:** Should *(suggested)* · **Size:** S–M · **Do after R1**

---

## R5 – Move the cost centre field

**User story**
As a requester, I want the form fields in a logical order, so that the
form is quick and natural to fill in.

**Acceptance criteria**
- [x] Cost centre is no longer between SKU and description.
- [x] *Suggested layout:* request details first (title, cost centre,
      justification), then the item lines, then the totals.

**Questions**
- Is the suggested layout OK? It fits with R1, where cost centre and
  justification belong to the whole request, not each line.

**Priority:** Must *(suggested)* · **Size:** S · **Do as part of R1**

---

## R6 – Charge to several cost centres ❌ Dropped

> **Decision (Jon, 2 Dec):** not doing this. Each cost centre would need its
> own finance approver, which makes approvals much more complicated. It's
> simpler to **raise a separate request for each cost centre**. A per-line
> version was built and tried, then removed (git tag `before-r6` marks the
> point before it; commit "Add per-line cost centres (R6)" has the code if
> it's ever wanted again).

**User story**
As a requester, I want one request to be charged to several cost centres
(e.g. several customers), so that I can buy in bulk and get better supplier
discounts.

**Acceptance criteria (draft)**
- [ ] Each line can have its own cost centre, **or** the request total can
      be split across cost centres by percentage or amount.
- [ ] The request page and CSV show how much is charged to each cost centre.
- [ ] The split must add up to 100% of the total.

**Questions**
1. Per line, or split the whole request by percentage? *Suggested: per line
   (simplest, and matches R1).*
2. Does each cost centre's budget holder need to approve their share? This
   would change the approval rules a lot. *Suggested: not for now. One
   route based on the total.*
3. Should cost centres be a pick list (with names, e.g. "INF-001 –
   Customer A")? *Suggested: yes.*

**Priority:** Dropped · **Size:** M (per line), L+ (if each budget holder approves)

---

## R7 – Attach the supplier quote

**User story**
As a requester, I want to attach the supplier's quote, so that procurement
knows exactly what to buy and at what price.

**Acceptance criteria**
- [x] The form accepts one or more files (PDF, image, Word, Excel).
- [x] Attachments show on the request page and can be downloaded.
- [x] Files are limited in size (e.g. 10 MB) and type.

**Questions**
- Required for procurement-route requests, or optional? *Built as optional (suggested), to be confirmed.*

**Notes:** files are saved in a folder (ignored by Git). Accepting uploads
is a security risk to note for the secure-by-design pass (file types, size,
malware scanning).

**Priority:** Should *(suggested)* · **Size:** M

---

## R8 – Attach a receipt or proof of delivery

**User story**
As a requester, I want to attach a receipt when I buy something myself, or
proof of delivery when it arrives, so that there's evidence for finance and
audit.

**Acceptance criteria**
- [x] The "Mark as bought and received" step (under £1,000) asks for a
      receipt.
- [x] The "Confirm I've received it" step allows a delivery note to be
      attached.
- [x] Attachments show on the request page with who added them and when.

**Questions**
- Is the receipt **required** for self-purchases? *Built as required (suggested), to be confirmed.*

**Priority:** Could *(suggested)* · **Size:** S (re-uses R7)

---

## R9 – PO number for procurement

**User story**
As a requester, I want to see the purchase order (PO) number once
procurement has ordered my item, so that I can track it with the supplier.

**Acceptance criteria**
- [x] When procurement marks a request as ordered, they enter the **PO
      number** (and optionally the supplier name and expected delivery date).
- [x] The PO number shows clearly on the request page, in My requests and
      in the CSV.

**Notes:** the MVP already asks procurement for a "Supplier order reference"
and shows it on the request page. This is mainly renaming it to **PO
number** and adding supplier and expected delivery date.

**Priority:** Must *(suggested)* · **Size:** S

---

## R10 – Prices ex VAT, VAT and total ⚠️

**User story**
As a requester and finance, I want prices entered ex VAT and the totals to
show ex VAT, VAT (20%) and total, so that costs are clear and correct.

**Acceptance criteria**
- [x] Prices per unit are entered and shown **ex VAT**.
- [x] The request shows **Subtotal (ex VAT)**, **VAT @ 20%** and
      **Total (inc VAT)**.
- [x] The VAT rate is in `config.py` so it can be changed.
- [x] The CSV includes all three figures.

**Questions** (these matter)
1. **Do the approval limits apply ex VAT or inc VAT?** ✅ **Inc VAT** (Jon's decision).
2. Does the £1,000 self-purchase threshold apply ex VAT or inc VAT?
   ✅ **Inc VAT** (Jon's decision).
3. Are some items zero-rated or exempt (e.g. some services, training)? If
   so, VAT would be set per line. *Suggested: 20% on everything for now.*

**Priority:** Should *(suggested)* · **Size:** M

---

## R11 – Auto-fill lines from a quote (stretch goal)

**User story**
As a requester, I want to upload a supplier's quote and have the lines
filled in for me, so that I don't have to type everything out.

**Acceptance criteria (draft)**
- [ ] I upload a PDF or image quote, and the form fills in each line (item,
      SKU, quantity, price ex VAT).
- [ ] I can check and correct everything before submitting.

**Notes**
- Needs an AI service (e.g. the Claude API) and an API key, which costs
  money and needs setting up.
- Quotes may hold commercially sensitive information. Check whether it's
  OK to send them to an AI service.
- Depends on R1 (lines) and R7 (attachments).

**Status: ⏸️ On hold (2 Dec 2026). Blocked on paid API access.**

**Blocker (for the playback)**
- **This can be built, but it needs paid access to the Claude API.** A Claude
  Pro subscription covers the Claude app and Claude Code, not the API. The
  API is billed separately (console.anthropic.com, prepaid credit, pay per
  use). Estimated cost: roughly 1–3p per one-page quote.
- **Data approval is still needed.** Quotes would be sent to Anthropic's API
  to be read. Fine for demo quotes; real supplier quotes need a check with
  the data protection / security team first.
- **Technical note:** the app runs on Python 3.7, so it would use the last SDK
  version that supports it (`anthropic` 0.38.0), or an upgrade to a newer
  Python first.

**How it would work once unblocked**
- A "Fill in lines from quote" button next to the quote upload.
- The quote (PDF or image) is sent to Claude, which returns each line as
  structured data (type, item, SKU, quantity, unit price ex VAT).
- The lines appear in the form for the requester to check and correct before
  submitting. Nothing is submitted automatically.
- The API key is kept in a private settings file that Git ignores. Without a
  key, the button explains what's needed and the rest of the app still works.
- Test file ready: `test-files/Quote BNQ-26-04417 Brackenfield Networks.pdf`
  (10 lines, £280,608 inc VAT).

**Priority:** On hold *(stretch)* · **Size:** XL

---

## R12 – Look and feel inspired by u.cisco.com

**User story**
As a user, I want the app to look modern and professional, in a style
similar to u.cisco.com, so that it feels familiar and polished.

**Notes (important)**
- I can take **inspiration** from its general style (layout, spacing,
  colours, fonts, card design), but I shouldn't copy Cisco's logo, name,
  images or other brand assets. That would make OneBuy look like a Cisco
  product.
- I'll need to look at the site. If it needs a login, a screenshot from you
  would help.

**Questions**
- What do you like about it in particular: the colours, the layout, the
  navigation, the cards? *Not answered yet; built from the general style.*

**What was built (2 Dec 2026)** - style only, no Cisco name, logo, images
or font:
- Dark navy top band, clean white header with a light/bold "OneBuy." wordmark.
- Inter font (free, similar feel); large, light, tightly spaced headings.
- Bright blue accent and pill-shaped buttons; outlined inputs with a blue
  focus ring.
- Softer, rounder cards and a near-black hero card on the home page.
- The theme lives in one place, so it's easy to change or swap for a
  company style later.

**Second theme: "Minimal" (inspired by apple.com)** - Jon asked to try it.
Light grey background, near-black text, the device's own system font,
frosted see-through header, big semi-bold headlines with grey subtitles,
blue pill buttons, borderless rounded cards and a light centred hero. No
Apple name, logo, images or downloaded fonts.

**Switching:** Setup → "Look and feel" switches between Modern and Minimal
(saved in a cookie, so it only changes that browser). Each theme is one
file in `templates/themes/`; adding another means adding one file.

**Priority:** Could *(suggested)* · **Size:** M

---

## R13 – Metrics page: what's being bought

**User story**
As a manager or finance, I want a page showing what's being purchased, so
that I can see spending patterns at a glance.

**Acceptance criteria (draft)**
- [x] Totals: number of requests and total spend, by status.
- [x] Spend by cost centre, by line type (needs R1) and by month.
- [x] Average time from raised to approved, and from approved to delivered.
- [x] Top requested items or suppliers.

**Questions**
- Who should see it: everyone, or only managers and finance? *Built as
  everyone (there's no real login yet). To be confirmed.*
- Which 3–4 numbers matter most to you? *Built with: approved spend, value
  waiting for approval, average time to approve, average time to deliver.
  To be confirmed.*

**Priority:** Could *(suggested)* · **Size:** M

---

## R14 – Spot possible fraud and alert a Deputy Director

**User story**
As the business, I want unusual purchasing patterns flagged to a Deputy
Director, so that possible fraud or misuse is caught early.

**Acceptance criteria (draft)**
- [x] Rules check each request when it's submitted. *Suggested starter rules:*
  - **Split purchases:** several requests by the same person for similar
    items, just under a limit, within a short time.
  - **Just under a limit:** totals within e.g. 5% under an approval limit.
  - **Repeat self-purchases:** many self-purchases under £1,000 by one person
    in a month.
  - **Self-approval attempts:** blocked by R2, but logged.
- [x] Flagged requests show a warning to approvers and notify the Deputy
      Director with the reason.
- [x] A list of flagged requests is visible to Deputy Directors.

**Questions**
- Which rules matter most to your organisation? Are there any I've missed?
  *Built all four starter rules; the numbers are in `config.py` (5% under a
  limit, same item within 14 days, 4 self-purchases in 30 days).*
- Should a flag **pause** the request, or just warn? *Built as warn only.
  To be confirmed.*
- *Decided while building:* the requester never sees the flag (so they
  aren't tipped off), and both Deputy Directors (business and finance) are
  alerted. "Split purchase" means the same item name (ignoring capitals).

**Notes:** rule-based checks are realistic for an MVP. "AI fraud detection"
is a much bigger job.

**Priority:** Could *(suggested)* · **Size:** L

---

## Walk-through checklist

Use the app as each person in turn. Write down anything that's missing,
confusing, slow or ugly. A quick note is enough, e.g. "R4: can't cancel my
own request".

**As a requester (Alex Engineer)**
- [ ] New request form: right fields? Right order? Is anything missing
      (e.g. supplier, needed-by date, attachments or quotes, delivery address)?
- [ ] Cost centre is free text. Should it be a pick list?
- [ ] After submitting: is it clear what happens next and who's next?
- [ ] Can I **edit** or **cancel** a request I've raised? (Not at the moment.)
- [ ] If it's rejected, what do I want to do? (At the moment it's final. Should it be "send back for changes"?)
- [ ] My requests: can I find things easily? Do I need search or filters?

**As an approver (Sam, Chris, Sian…)**
- [ ] Do I have enough information on the request page to decide?
- [ ] Is "Waiting for me" clear? Does the order make sense (oldest first, highest value…)?
- [ ] Do I want to see who else has approved, and what's still to come? (The route shows this. Is it clear?)
- [ ] Should I be able to ask a question without rejecting?
- [ ] Should anyone be stopped from approving their own or their team's request? (Not at the moment.)

**As procurement / goods-in (Priya, Gus)**
- [ ] Do I need more than a supplier reference (e.g. supplier name, expected delivery date, cost actually paid)?
- [ ] What if only part of an order arrives?
- [ ] Do I need a list of everything awaiting order, or delivery, across all requests?

**Everyone**
- [ ] Notifications: right people? Right wording? Too many or too few?
- [ ] CSV: are the columns the ones finance actually needs?
- [ ] Wording and labels: do the status names match how your organisation talks?
- [ ] Layout: anything cramped, hidden or hard to read (including on a laptop screen at the demo)?
- [ ] Home page: is anything missing, such as a dashboard (spend by cost centre, number of open requests)?

---

## Answers / decisions log

Record decisions here as you make them, so nothing is lost if the AI
session gets summarised.

| Date / time | Decision |
|---|---|
| 2 Dec, lunch | Jon listed R2–R14. Claude drafted user stories, checks and suggested priorities. Jon to confirm the priorities and answer the questions. |
| 2 Dec, lunch | Jon accepted Claude's suggested answers for batch 1: line types Hardware/Software/Services/Consumables/Other; approval and £1,000 rule use the request total; lines ordered and delivered together with one PO; one cost centre per request; CSV one row per line; demo data reset. |
| 2 Dec, lunch | **Built batch 1: R1 (multi-line), R5 (form layout), R2 (no self-approval), R9 (PO number, supplier, expected delivery).** 30 tests passing. Every demo user now has a line manager so anyone can raise a request. |
| 2 Dec, lunch | Added Load sample data button (8 requests, one at each stage) for demos. |
| 2 Dec, lunch | **Built R4 (live approval route preview)** on the new request form. 34 tests passing. |
| 2 Dec, lunch | **Built R3 (send back for changes).** Approvers can send back with a comment; the requester edits and resubmits; the route is worked out again and approval restarts from the line manager; timeline keeps the history. Added a 'sent back' sample request (9 samples). 38 tests passing. |
| 2 Dec, afternoon | **R10 decision (Jon):** approval limits and approver selection use the total **including VAT**. |
| 2 Dec, afternoon | **Built R10 (VAT).** Prices entered ex VAT; form, request page and preview show subtotal, VAT @ 20% and total inc VAT; lists show total inc VAT; CSV has all three. Limits **and the £1,000 threshold** use the total inc VAT. 43 tests passing. |
| 2 Dec, afternoon | **Threshold decision (Jon):** the £1,000 self-purchase threshold also uses the total **including VAT**. |
| 2 Dec, afternoon | **Built R7 (attach supplier quote).** Optional; PDF, PNG, JPG, Word or Excel; up to 10 MB each and 5 per request (in `config.py`). The file's contents are checked, not just its name; files are stored under random names in `uploads/` (ignored by Git) and always downloaded, never opened as a web page. Quotes can be added or removed when editing a sent-back request. Two samples have a quote. Still to do for secure-by-design: virus scanning. 54 tests passing. |
| 2 Dec, afternoon | **R11 paused (Jon).** Buildable, but needs paid Claude API access (Pro subscription doesn't cover the API; about 1–3p per quote) and data approval for real quotes. Moved the regroup to 15:30. |
| 2 Dec, afternoon | **Built R8 (receipts and delivery notes).** A receipt is required to mark a self-purchase as bought; a delivery note is optional when confirming delivery. Same file checks as R7; up to 5 files of each kind. The request page now lists all files with a label (quote, receipt, delivery note), who added them and when. Delivered sample OB-0003 has a delivery note. 61 tests passing. |
| 2 Dec, afternoon | **Built R13 (metrics page).** New Metrics link: approved spend, value waiting for approval, average time to approve and to deliver; charts by status, month, cost centre, line type, top items and suppliers. Request totals inc VAT; line figures ex VAT (VAT is only worked out per request). Sample data is now spread over the past few months so the charts and timings look realistic. 69 tests passing. |
| 2 Dec, afternoon | **Built R14 (fraud checks).** Four rules: just under a limit, split purchase, repeat self-purchases, self-approval attempts. Flags warn approvers on the request page, notify both Deputy Directors and appear on a Flags page only they can see. Warn only, never shown to the requester. Two new sample laptops (OB-0010, OB-0011) show a flagged split purchase. 82 tests passing. |
| 2 Dec, afternoon | **Built R12 (look and feel).** Restyled from u.cisco.com's general style (inspiration only, no brand assets): navy top band, Inter font, light large headings, blue pill buttons, rounder cards, dark hero on the home page. Theme set in one place in `base.html`. |
| 2 Dec, afternoon | **Added a second theme, "Minimal" (apple.com-inspired), and a theme switch on Setup** so the team can compare both looks. |
| 2 Dec, afternoon | **Reviewed the app against Apple's 8 design principles** (Purpose, Agency, Responsibility, Familiarity, Flexibility, Simplicity, Craft, Delight). Built 3 quick wins: success messages after every action saying what happened and who's next (Familiarity: clear feedback); friendly dates like "Today, 3:08pm" (Craft); "Are you sure?" before rejecting (Agency: avoid mistakes). Ideas for later: withdraw a request, dark mode, hide optional fields, accessibility check. 85 tests passing. |
| 2 Dec, afternoon | **R6 dropped (Jon).** Built per-line cost centres, then decided against it: each cost centre would need its own finance approval contact, which is too complicated. Instead, raise a separate request per cost centre (one cost centre per request, as before). The R6 code was removed with git revert, so it can be brought back from history if needed. 85 tests passing. |
| 2 Dec, afternoon | **Built 3 more Apple-principle quick wins.** Responsibility: a "What happens next" box under the live approval route (who's notified, what happens after approval, and that anyone using OneBuy can see the request). Simplicity: SKU and description are tucked behind "+ More details" on each item (opens by itself if already filled in). Delight: friendlier empty states with a next step (e.g. "Raise your first request"), and a tick that draws itself when you approve (stays still for people who turn off motion). Still for later: withdraw a request, dark mode, accessibility check. 87 tests passing. |
| 2 Dec, afternoon | **Built "Withdraw a request" (Apple: Agency).** The requester can withdraw their own request, with an optional reason, until it's ordered or bought (after that it needs cancelling with the supplier). New final status **Withdrawn**. Anyone who has approved it, the approver who was next, and procurement (if it was waiting to be ordered) are told; nobody else is. Withdrawn requests are left out of spend figures and fraud checks. *Allowed until ordered/bought: suggested, to be confirmed.* 93 tests passing. |
| 2 Dec, afternoon | **Accessibility check (Apple: Flexibility).** Checked every page in both themes against the main WCAG 2.2 AA points (contrast, labels, keyboard, titles, announcements). Fixed: low-contrast buttons, badges and grey text; 3 unlabelled fields; added a skip link, current-page marker, screen-reader text for counts, live announcements for the route preview and errors, and page titles. Details and known gaps in `ACCESSIBILITY.md`. Not yet tested with a real screen reader. |
| 2 Dec, afternoon | **Built dark mode (Apple: Flexibility).** Setup → Light or dark: **Automatic** (default, follows the computer), Light or Dark; works with both styles and is saved per browser. Every page checked in both themes: all text passes WCAG AA contrast. Also fixed text box edges that were too faint (invisible in the Minimal theme). This completes the Apple design review ideas. 94 tests passing. |
| 2 Dec, afternoon | **Built search and filters.** A "Find requests" bar on the home page filters My requests and All requests by search text (reference, title, item, SKU, person, cost centre, PO, supplier), status (open, closed or an exact status), cost centre and date raised. Shows "Showing X of Y". Filters are kept in the web address so a view can be bookmarked or shared, and the CSV downloads follow them. 100 tests passing. |
| 2 Dec, afternoon | **Built questions and comments.** Anyone can ask a question or add a note on a request without changing its status (an approver no longer has to reject or send back just to ask something). Comments show in a "Questions and comments" section and notify everyone involved: the requester, approvers who have decided, whoever is next, the next delivery team and earlier commenters. Up to 2,000 characters. People who can see a fraud flag are reminded not to mention it, as the requester can read comments. *A comment does not pause the request: suggested, to be confirmed.* Part deliveries left for the playback as a new requirement. 104 tests passing. |
| 2 Dec, evening | **Security review (secure by design).** Ran Claude Code's `/security-review` on the whole app, with each finding double-checked for false alarms. One Medium finding confirmed and fixed: fraud alerts could reach a Deputy Director about their own request (alert, Flags page and badge). Now the requester is never told, their own requests are hidden from their Flags page and badge, and the Director is told instead. Two candidates dropped as intended demo design (Acting as; Setup reset). Results and deployment blockers in `SECURITY.md`. 107 tests passing. |
| 2 Dec, evening | **Built real sign-in (secure by design).** Replaced "Acting as" with email and password sign-in: hashed passwords (at least 12 characters), server-side sessions that end after 8 hours or on sign out, every page needs sign-in, and CSRF protection on every form. An administrator sets passwords with `python -m app.set_password`. **Decision: a "demo mode" switch** (`ONEBUY_DEMO=1`) keeps one-click "sign in as" and the Setup reset/sample buttons for playbacks; it's off by default. Company single sign-on and lockout after wrong passwords are left for later (`SECURITY.md`). 121 tests passing. |
| 2 Dec, evening | **Built need-to-know access (secure by design).** Jon asked whether everyone should see every request. **Decision:** no. People see their own requests, their direct reports' requests and any they're approving; procurement and goods-in see requests once they reach their stage; finance partners, Deputy Directors and the Director see everything. Everyone else gets "Not found", even by changing the number in the address, and that includes attached files, comments and the "All requests" CSV. **The Metrics page (R13) is now for the oversight roles only.** Home shows "Shared with you" instead of "All requests" for most people. To confirm with the business: whether line managers should see their whole reporting line, and whether finance partners should be limited to their own cost centres. 129 tests passing. |
| 2 Dec, evening | **Reviewed against the NCSC Secure design principles (secure by design).** All 33 principles in 5 categories checked against the code and running app: 7 met, 14 partly met, 7 not met, 5 not yet applicable (hosting). Strong on keeping the wrong people out and stopping fraud; weak on detecting attacks, staying up and recovering. Six quick wins identified (close the API pages, log security events, slow down password guessing, separation of duties for procurement and goods-in, security headers, host scripts locally) plus blockers before real use. Details in `NCSC-REVIEW.md`. |
| 2 Dec, evening | **Built the six NCSC quick wins (secure by design).** Closed FastAPI's open API pages; added a security event log (`onebuy-security.log`: sign-ins, failures, blocked views, password changes); sign-in for an email pauses for 15 minutes after 5 wrong passwords; **decision: Procurement and Goods-in can't order or receive their own requests** (someone else in the team must); security headers; Tailwind, htmx and the font now served by the app instead of public CDNs. NCSC ratings now 10 met, 13 partly, 5 not met, 5 depend on hosting (was 7, 14, 7, 5). 138 tests passing. |
| 2 Dec, evening | **Built sign-out after inactivity (secure by design).** **Decision: 30 minutes** without any activity signs you out (`IDLE_MINUTES` in `config.py`); every page, form or live update restarts the clock. The 8-hour limit still applies. The sign-in page explains why you were signed out and takes you back to the page you were on (anything typed but not saved is lost). Recorded in the security log. 145 tests passing. |
| 2 Dec, evening | **Second `/security-review`.** No high-confidence vulnerabilities after sign-in, need-to-know, the NCSC quick wins and the inactivity sign-out. Three low-impact points fixed anyway: comments no longer notify people who've lost access after a resubmit; the split-purchase warning doesn't show approvers the references of requests they can't open; the CSV formula guard also covers tab and carriage return. Details in `SECURITY.md`. 148 tests passing. |
