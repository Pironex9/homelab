# Kozos ut: commute cost sharing for two - design

**Date:** 2026-12-30
**Status:** approved design (2026-12-30, after a grilling pass). Phase 1 is built and runs on
LXC 100 since 2026-12-30, public through Pangolin and with the
Home Assistant reminder since the same day.
**Needed by:** 2027-01-15 (Friday), the first shared day. Phase 1 has to be live by
then; if it is late, missed days are filled in from the month view.
**Name:** `kozos-ut` - directory, container, database and URL

Real distances, names and places are settings in the database and stay out of
this file (the repo is public). The figures below use an invented 20 km shared
leg.

## 1. What it does

Two colleagues share the drive to work. The owner starts further out, the
colleague gets in partway. Most days they take the owner's petrol car; some
days the owner leaves it at the colleague's and they take the colleague's
electric car; some days they go separately. The app records which of the three
happened and says who owes whom how much.

Not a bill splitter for groups, not a trip logger, no GPS, no profit: the
price covers half of the real running cost of the shared leg and nothing else.

## 2. Decisions

| Decision | By |
|---|---|
| One choice per day; out and back always count together | owner |
| The daily price comes from refuels, not from a fixed rate | owner |
| Refuel receipts are photographed once, in Haztartas; only the fuel line comes here | owner |
| Main screen: today card. Month calendar and price breakdown one tap behind it | owner |
| Every km between two fill-ups counts in the average; a "do not count" switch leaves out a holiday tank | proposed, no objection |
| Passenger pays half of the shared leg: energy plus wear | owner |
| Both have a login and either may record a day; each edits only their own car's numbers | owner |
| Wear per km is adjustable; starts at 6 cent/km, which is a guess | owner |
| Weekday reminder at 18:00 on the owner's phone through Home Assistant, only if the day is not recorded | owner |
| Separate app and login; the colleague never reaches Haztartas | proposed, no objection |
| Only the owner refuels the petrol car. The household's second car is out of scope | owner |

## 3. The price

```
day price = shared km (one way) x (energy EUR/km + wear EUR/km)
```

A round trip is twice the shared leg and the passenger pays half of it, so the
one-way distance is the multiplier. Same formula for both cars. The leg the
owner drives alone, insurance, tax and purchase price stay with each car's
owner. Rounded to the cent per day; a month is days x day price.

**Petrol car, full tank to full tank.** Between two full fill-ups, distance is
the odometer difference, cost is everything filled after the first one up to and
including the second. Partial fills just add to the running interval.

- An interval belongs to the month in which it closes.
- A month's energy price is total cost / total km of the intervals closed in
  the **previous** month. None there: the latest earlier month that has one.
  None at all: the starting consumption and unit price from settings.
- An interval is left out if any fill in it is marked "do not count". One
  switch covers a holiday trip and a missed receipt.

Family trips are therefore never billed to the colleague. They can only move the
average consumption, and every fill-up has to be recorded for it to be right.

Worked example, also the first test:

| Interval closed | km | litres | paid |
|---|---|---|---|
| Dec 14 | 655 | 40.60 | 70.93 EUR |
| Dec 27 | 668 | 41.40 | 71.99 EUR |

142.92 / 1323 = 0.1080 EUR/km (6.2 l/100 km). January day price:
20 x (0.1080 + 0.06) = **3.36 EUR**.

**Electric car.** Two numbers the colleague edits when they change: kWh/100 km
and EUR/kWh. At 19.4 kWh and 0.39 EUR: 20 x (0.0757 + 0.06) = **2.71 EUR**. No
charging log: full-to-full does not work for a car charged to varying levels.

**When a price changes.** An unpaid month is always computed live, so a
corrected refuel typo fixes it. Marking a month paid stores its prices and
amount, and nothing edited later changes it.

**Rates have a start month.** Shared km, wear and the electric car's two numbers
are saved with "from next month" (default) or "from this month" (to fix a typo).
Earlier months keep the old rate, so raising the wear in February never
rewrites an unpaid January. A mistake found after the month ended can be
corrected for that one unpaid month only.

## 4. Screens

Hungarian, phone first, the Haztartas tokens (`DESIGN.md` there), one colour per
person. Texts are from the viewer's side: "A te autod" is the petrol car for the
owner and the electric one for the colleague.

**Today (home)**

```
A kollega eddig 4,66 EUR-val tartozik.

Ma, januar 14., csutortok
Kinek az autojaval mentek?
[ A te autod                +3,36 ]
[ Kollega autoja            -2,71 ]
[ Kulon megyunk              0,00 ]

szerda   Kollega autoja     -2,71
kedd     kulon mentetek      0,00
hetfo    A te autod         +3,36
```

- One tap records the day, no save button. Another tap on a different button
  changes it, a tap on the selected one clears it. Either person may do it; the
  last one wins, and the row shows who.
- The balance is every unpaid month together. A finished unpaid month gets its
  own line with a "Kifizetve" button.
- A refuel waiting for its odometer reading appears above the card (phase 2).

**Month** (from the menu): weekday calendar, coloured by whose car it was, with
totals under it. A tap on a day opens the same three choices, which is how a
forgotten day is filled in. An unrecorded day costs nothing and is simply empty;
no holiday calendar. A weekend day can be recorded from the today card and then
shows up too.

**Price breakdown** (tap on any amount): shared km, energy, wear, total, half.
For the petrol car it shows average consumption and average price per litre.
The colleague does not see the owner's fill-ups, odometer or total distance.

**Refuel** (owner only): date, litres, amount paid, odometer, "Tele tank / Nem
tele", "Ne szamitson bele". Only the last three odometer digits are typed: the
app takes the smallest number above the previous reading that ends in them and
shows it in full with the distance; the leading digits can be edited. If the
consumption is more than 25% off the previous interval, it asks whether a
fill-up is missing before saving. The field says that the odometer is only used
for consumption.

**Other item**: date, amount, who owes it, note. Covers a one-way day, parking,
a toll. No splitting logic; the amount typed is the amount owed.

**Settings**: shared km and wear (both can see, owner edits), each person's own
car numbers.

## 5. Paying

Settled once a month (owner). Once a month has ended, the person who is owed taps
"Kifizetve". The app first lists that month's unrecorded weekdays, from the
configured start date (2027-01-15) on, and asks whether they are really empty; no
holiday calendar, a holiday is just one of them. Then it freezes the month: the
amount, both day prices and the whole price breakdown are stored, and its days and
items become read-only. Undo deletes the frozen record and the month is live again.
Money moves outside the app, cash or transfer; no payment QR.

## 6. Reminder

`GET /api/today` answers `{"date", "remind"}`, with the bearer token from
section 7 and reachable on the LAN only. A Home Assistant automation calls it on
weekdays at 18:00 and, if `remind` is true, notifies the owner's phone; a tap
opens the today card. No push code in the app. If the call fails, it notifies
anyway: a needless reminder is cheaper than a silent gap.

## 7. Haztartas link (phase 2)

**Haztartas is the client in both directions.** Kozos ut is the app an outsider
can log in to, so it holds no credential for the family's data. It exposes a
small `/api/*` with one bearer token, blocked in Pangolin, like Pedikur's.

- `POST /api/refuels` - `{external_id, date, litres, total}` for a confirmed
  fuel line. Arrives as a draft; the owner adds the odometer or taps "Nem ez az
  auto" (the household has a second car whose receipts also land in Haztartas). `external_id` is unique, so a retry never doubles it and a dismissed
  one does not come back. Nothing else from the receipt is sent.
- `GET /api/settlements` - paid months. Haztartas turns each into a draft
  income (or expense, if the owner owed), the same mechanism as the planned
  Pedikur income draft.

Depends on Haztartas phase 2, which is not deployed: it still needs real eKasa
receipts and a paid Gemini key. **Unverified:** that an eKasa fuel line carries
litres in `quantity`. The field exists (seen in the open source
`HuroMizvar/blocky`); one real fuel receipt decides it. If it does not, the
draft arrives without litres and that field is typed too.

Manual refuel entry stays for good, as the fallback for a lost receipt.

## 8. Build

Same shape as Haztartas: FastAPI, SQLite in WAL mode, Jinja with plain forms (no
htmx, no service worker), one container on LXC 100, Komodo deploy. Port 3012
(unused in the repo and closed on the host on 2026-12-30).

Copied from Haztartas phase 1: login, sessions, lockout, CSRF guard, migrations,
nightly backup, money helpers, user CLI. Not copied: roles, wallets, currencies,
offline queue, extraction.

- `user(id, name, username, car petrol|electric UNIQUE, password_hash, failed_logins, locked_until)` -
  two users, one car each, so there is no car table
- `rate(key, from_month, value)` - shared km, wear, each car's consumption and
  unit price (for the petrol car only the starting values); the latest row not
  after the month applies
- `day(date PK, car petrol|electric|none, updated_by, updated_at)`
- `extra(id, form_id, date, amount_minor, owed_by, note, created_by, deleted_at)`
- `refuel(id, form_id, date, odometer, millilitres, total_minor, is_full, skip, deleted_at)`
- `settlement(month PK, balance_minor, day counts and prices, extras_minor, prices_json, paid_by, paid_at)`
- phase 2 adds `refuel_draft(external_id UNIQUE, ...)` for what Haztartas sends

Money is integer cents. EUR/km is computed, never stored rounded.

**Access.** The colleague is not on the tailnet, so it is public through
Pangolin with its own login, with the same rules as Haztartas (SK and HU bypass,
SSO elsewhere, `/api/*` blocked). Docs use a placeholder domain.

**Backup.** Nightly SQLite snapshot plus the LXC 100 vzdump, as Haztartas. No
offsite copy.

## 9. Tests

Where a wrong answer is silent:

- the worked example in section 3, a partial fill, a skipped interval, a month
  with no closed interval, no refuels at all
- odometer from three digits, including a rollover (85 982 then 565 is 86 565)
- balance over unpaid months, both directions, with other items
- the unrecorded weekday list before closing
- a paid month does not move when a refuel, the wear or the distance changes
- a rate set from February leaves an unpaid January alone
- `GET /api/today` before and after recording, and for "separately"
- the colleague gets 403 on every refuel route; `/api/*` without the token is 401

## 10. Phases

1. Everything except section 7, with the reminder. Usable alone, three numbers
   typed per refuel. Live by 2027-01-15.
2. The Haztartas link, once Haztartas phase 2 is live.

Later, only if missed: a reminder for the colleague too, a "saved this year"
line, offline recording, a second passenger.

## 11. Open

- The colleague's charging price (EUR/kWh) - a setting, blocks nothing.
- The 6 cent/km wear. For scale: the Slovak 2026 business-travel rate is
  0.313 EUR/km without fuel, but that covers the whole car, not only wear.
- How Slovak tax treats a colleague's contribution: not found, unverified. The
  price stays at shared cost, which is also the rule BlaBlaCar sets.
