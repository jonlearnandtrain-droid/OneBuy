# Accessibility check (2 Dec 2026)

Apple's "Flexibility" principle: design for everyone. OneBuy was checked
against the main **WCAG 2.2 level AA** points that can be tested quickly.
This is a quick check, not a full audit by an accessibility specialist.

## How it was checked

- Every page, in **both themes** (Modern and Minimal), as a requester, an
  approver, procurement and a Deputy Director.
- A script in the browser measured the **colour contrast** of every piece of
  text and looked for **form fields without a label**.
- **Keyboard only**: Tab through the pages, use the skip link, open "More
  details", submit forms.
- Templates were read for page titles, headings, live updates and error
  messages.

## What was fixed

| Problem | Fix |
|---|---|
| White text on some coloured buttons and badges was too faint (2.2–4.1 : 1; the minimum is 4.5 : 1) | Darker green, blue, orange, red and amber, all now 4.5 : 1 or better |
| Some small grey text was too light (dates on Flags, "(optional)" hints, "Demo only" note in the Minimal theme) | Darker grey |
| Three fields had no label: approver comment, fulfilment note, quote file picker | Visible labels added (and a label for the file picker) |
| Unread and flag counts read out as just a number ("4") | Screen readers now hear "4 unread" and "1 flagged" |
| No way to skip the menus | "Skip to main content" link, shown on the first Tab |
| Screen readers weren't told which menu item is the current page | `aria-current="page"` on the current menu link |
| The live approval route changed silently | Screen readers now announce it when it updates (`aria-live`) |
| Error messages weren't announced | Error boxes are announced straight away (`role="alert"`) |
| Required fields only marked with a * | Also marked as required for screen readers (`aria-required`) |
| Requests, Metrics and Setup pages all had the title "OneBuy" | Each page has its own title |
| Minimal theme focus ring disappeared in Windows high-contrast mode | Keeps a real outline as well as the glow |
| Text box edges were too faint to see (and in the Minimal theme, invisible on white cards) | Darker edges, at least 3 : 1 against the card (WCAG 1.4.11) |

Already good: the page language is set to English (UK); every status has a
word, not just a colour; the approval tick doesn't move for people who turn
off animation; charts always show the numbers as text.

## Dark mode

Dark mode (Setup → Light or dark) was checked the same way: every page, both
themes, as each kind of user. All text is at least 4.5 : 1 and text box
edges at least 3 : 1.

## Known gaps (for later)

- **"Acting as" switches user as soon as you pick a name.** Fine for a demo
  control, but a real login replaces it.
- **Links inside sentences** are shown by colour (underline on hover). An
  underline all the time would be safer for people who can't see colour.
- **Not yet tested with a real screen reader** (VoiceOver on Mac, NVDA on
  Windows) or at 200% zoom.
