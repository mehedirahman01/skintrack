# Step 1: Requirements

## Goal

I already analyse my face with ChatGPT. SkinTrack is my own app that does that analysis
the same way every time, saves every result, links it to the products I used, and tells me
how my skin is changing and why.

## Why not just ChatGPT

| ChatGPT | SkinTrack |
| --- | --- |
| Forgets earlier chats | Keeps every photo and analysis |
| Words answers differently each time | Same questions, same format, comparable over weeks |
| Doesn't know my routine | Knows which products I used on which day |

## Design principle: the AI is the expert, I just take photos

I'm a regular user, not a skincare expert. I shouldn't need to know skin types, ingredient
names or ratings. The AI does the expert work; I take photos and answer simple questions.

- Face: I take a selfie, the AI analyses it.
- Products: I type the product name (or scan its barcode). The app finds the ingredient list
  online; if it can't, I photograph the label and the AI reads it.
- Questions to me are plain and quick ("Did anything sting or break you out lately? yes/no").
- Everything is explained in simple words, no jargon.
- I can always correct the AI.

Behind the scenes, the AI's answers are checked against a reference table of known ingredient
ratings and clashes, so a wrong AI answer gets caught instead of shown.

## Finding a product's ingredients (F2)

Tried in this order; the first one that works wins, and the app saves where the list came from:

1. Already known: another product lookup found it before (saved in the database, no new search).
2. Open product database: Open Beauty Facts, a free, open database of cosmetics with an API
   (search by name or barcode). Coverage of skincare is patchy, so it won't find everything.
3. AI web search: the AI searches the web for the product's official ingredient list and returns
   it with the source link.
4. Label photo: I photograph the back of the product, the AI reads it. Most reliable, since
   formulas change between countries and years, so the app asks for this if 2 or 3 look doubtful.

Websites are only used in ways their terms allow (APIs, normal search), not scraped in bulk.

## Questions the app must answer

1. How is my skin today? (one analysis per photo, per concern)
2. Is each concern getting better or worse over the weeks?
3. Did anything change after I started or stopped a product?
4. Do any products in my routine clash? (ingredients that shouldn't be used together)
5. Which ingredients seem to make my skin worse? (my personal avoid list, learned from my data)

## Features

| # | Feature | Answers question | Built on |
| --- | --- | --- | --- |
| F0 | AI skin profile: built from my first photos plus a few quick questions, updated as new photos come in | 1, 5 | Day 2 |
| F1 | Upload a selfie and get an analysis | 1 | Day 2 |
| F2 | Add a product by name or barcode (ingredients looked up online), or by label photo; tick products used each day | 3, 4, 5 | Day 3 |
| F3 | Trends per concern over time | 2, 3 | Day 4 |
| F4 | Warnings about ingredient clashes | 4 | Day 4 |
| F5 | Personal "ingredients to avoid" list | 5 | Day 4, later |
| F6 | Web page showing all of the above | all | Day 6 |

Web version first; a phone app later reads the same data.

## Skin profile (F0)

The AI looks at my first 3 or so photos and suggests a profile; I confirm or correct it.

- From photos: skin type (oily / dry / combination / normal), main concerns and how strong they are
  (texture, pore visibility, clogged pores, redness, ...), where on the face they show up.
- From me, through 3 to 5 simple questions the AI asks (a photo can't show these): does anything
  sting or break me out, what I'd most like to improve, which products I use (photos of them are enough).
- From my data over time: personal triggers ("pores worse after product X").

Every change to the profile is saved as a new version, never overwritten, so I can see how my
skin type and concerns changed over months.

## Open questions (to fill in)

- [ ] My usual ChatGPT prompt:
- [ ] An example of what ChatGPT tells me back:
- [ ] How often I check my skin: daily / a few times a week / weekly
- [x] Concerns I care about most: **texture** ("orange peel" look: visible, enlarged pores and uneven
      surface) and **clogged pores** (blackheads, small bumps). The app checks every condition below
      on every photo, not just these.

## Conditions the AI checks on every photo

Each gets a score (0 = none, 5 = very visible), where on the face it shows, and a short note.

| Group | Conditions |
| --- | --- |
| Pores and texture | enlarged pores, uneven texture ("orange peel"), blackheads, whiteheads / small bumps, milia |
| Breakouts | inflamed spots (papules, pustules), deep bumps (nodules, cysts) |
| Marks and tone | dark spots / hyperpigmentation, post-acne marks (red or brown), uneven tone, patchy darker areas |
| Redness | general redness, redness around nose and cheeks, visible small veins |
| Oil and hydration | oiliness / shine, dryness / flaking |
| Scarring | acne scars (pitted or raised) |
| Ageing and eyes | fine lines, wrinkles, dark circles, puffiness |

The list lives in the prompt and in a reference table, so conditions can be added later without
changing the database: the AI's answer is stored as JSON.

The app describes what it can see ("redness on both cheeks, score 3"). Some patterns can look
like named conditions (rosacea, melasma, eczema); the app may say a pattern "looks similar to"
one, but a photo alone can't confirm it.
- [ ] Products I use now, with ingredient lists:
- [x] Ingredients I already know my skin doesn't like: **comedogenic (pore-clogging) ingredients**.
      The app should flag any product that contains them.

## Notes on comedogenic ingredients

- "Comedogenic" means likely to clog pores. Ingredients get a rating from 0 (won't clog) to 5 (very likely).
- The ratings are rough guides: they come from old tests, and the amount in a product and the
  rest of the formula matter. So the app flags them with the rating; it doesn't ban them.
- Often-flagged examples: coconut oil, cocoa butter, isopropyl myristate, isopropyl palmitate,
  wheat germ oil, lauric acid, laureth-4, some algae extracts.
- My own data decides in the end: if a flagged product doesn't make my pores worse, it's fine for me.

## Done looks like

I upload a selfie, tick the products I used, and the next day the web page shows how each
concern changed, any ingredient clashes in my routine, and a plain-language explanation.
