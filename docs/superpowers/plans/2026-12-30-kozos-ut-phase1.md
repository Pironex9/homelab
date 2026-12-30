# Kozos ut Phase 1 Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** A deployed web app where two colleagues record whose car they took each day, and which says who owes whom how much, priced from real refuels.

**Architecture:** A cut-down copy of Haztartas: one FastAPI container, SQLite in WAL mode, server-rendered Jinja, numbered SQL migrations. All arithmetic lives in one pure module (`services/pricing.py`); every route goes through services. Plain HTML forms with a redirect after each POST: no htmx, no service worker, about 30 lines of JavaScript.

**Tech Stack:** Python 3.13, FastAPI, SQLAlchemy 2.0, Jinja2, argon2-cffi, pytest. The pinned `requirements.txt` of Haztartas, nothing added.

**Spec:** `docs/superpowers/specs/2026-12-30-kozos-ut-design.md`

**Deadline:** live by 2027-01-15 (Friday). Late is survivable: missed days are filled in from the month view. If time runs short, deploy after Task 6; paying (Task 7) is first needed on 2027-02-01.

## Global Constraints

- Directory `compose/proxmox-lxc-100/kozos-ut/`, service, container and data directory `kozos-ut`, **host port 3012**.
- Env prefix `KOZOS_UT_`: `DATA` (default `/data`), `SECRET_KEY` (required, non-empty), `API_TOKEN` (required, non-empty), `HTTPS_ONLY` (default `1`), `START_DATE` (default `2027-01-15`, the first shared day; an unrecorded weekday before it is never reported).
- **Two users, one car each.** `user.car` is `petrol` or `electric`, unique. "The petrol user" is the spec's owner. There is no separate car or role.
- **Money is integer cents** (`_minor`), volume integer millilitres, distance integer km. Rates are `Decimal`, stored as TEXT, in natural units: km, cent/km, l/100 km, EUR/l, kWh/100 km, EUR/kWh. No floats.
- l/100 km x EUR/l is numerically cent/km. Energy cost is always carried as an unrounded `Decimal` cent/km; the only rounding is the day price, half up.
- **Balances are signed: positive means the electric user owes the petrol user.** Templates turn the sign into words; no raw negative balance is shown.
- Dates are local calendar dates in `Europe/Bratislava` from `app.clock.today()`, never `date.today()`. Months are `YYYY-MM`.
- A paid month is read-only everywhere and is shown from its stored figures.
- The colleague never sees fill-ups, odometer or total distance: not in a page, not in an error message.
- **The repo is public.** The shared distance is not seeded, committed or used in a test; tests use 20 km. No names, places or real subdomain. Everything committed is English; UI copy is Hungarian. No em dashes, no AI trailers.
- Copy Haztartas modules, do not import them.

## Review Focus

1. **A phone left open overnight.** The today card still shows Thursday, the tap on Friday morning would overwrite Thursday. Expected: nothing is written, the page reloads with today's date. Task 4 `test_stale_today_card_writes_nothing`.
2. **Two taps, or both people tapping the same car.** Expected: the day is recorded, not cleared by the second tap. Task 3 `test_same_choice_twice_keeps_the_day`.
3. **The balance changes between looking and paying** (the other person adds a day meanwhile). Expected: the month is not closed at an amount nobody saw. Task 7 `test_settle_refuses_a_changed_amount`.
4. **A refuel form sent twice.** The same three digits a second time would mean +1000 km. Expected: one fill-up. Task 5 `test_same_form_twice_is_one_refuel`.
5. **A missing setting on day one.** Expected: days can still be recorded, the page says what to fill in, and no amount is shown. Task 4 `test_home_without_shared_km_asks_for_setup`.

## File Structure

```
compose/proxmox-lxc-100/kozos-ut/
  Dockerfile docker-compose.yml .env.example .dockerignore requirements.txt README.md
  app/
    config.py db.py migrate.py backup.py security.py clock.py   copied, trimmed
    money.py          parse_amount, fmt_eur (copied), parse_decimal (new)
    models.py cli.py main.py
    migrations/001_schema.sql
    services/pricing.py    pure arithmetic, no database
    services/rates.py      settings with a start month
    services/days.py       days and other items
    services/months.py     month state, open balance, settling
    services/refuels.py    odometer completion, add, edit, delete
    routers/auth.py home.py month.py refuels.py settings.py api.py
    strings/hu.py          only strings raised from Python; page copy lives in templates
    templates/  static/ (tokens.css app.css app.js manifest.webmanifest icons)
  scripts/shot.mjs         copied
  tests/
```

---

### Task 1: Skeleton, schema, login

**Files:**
- Create: everything marked "copied" above, `app/models.py`, `app/cli.py`, `app/main.py`, `app/routers/auth.py`, `app/migrations/001_schema.sql`, `tests/conftest.py`
- Test: `tests/test_config.py test_migrate.py test_backup.py test_clock.py test_money.py test_security.py test_auth_routes.py test_cli.py` (copied from Haztartas and trimmed)

**Interfaces:**
- Produces: `config.load() -> Settings` (`data_dir, secret_key, api_token, https_only, start_date, db_path, backup_dir`); `Database(db_path).session()`; `clock.today()`, `clock.now_utc()`; `security.require_user`, `security.require_petrol` (403 otherwise); `money.parse_amount(text) -> int`, `money.fmt_eur(minor) -> str` ("3,36 €"), `money.parse_decimal(text, *, allow_zero=False) -> Decimal`; ORM classes `User, Rate, Day, Extra, Refuel, Settlement`; fixtures `client, users, petrol, electric` (two logged-in clients, users "Anna" petrol, "Bela" electric).

- [ ] **Step 1: Copy** the listed files from `compose/proxmox-lxc-100/haztartas/` and rename the prefix, user and container. Leave out `fold`, `media_dir`, `require_adult`, `require_user_json`, `scheduled_day`, `fmt_eur_short`, HUF and all fx, capture and recurring code. Keep every load-bearing comment (`pull_policy: build`, the uid 1000 bind mount, `BEGIN IMMEDIATE`, `origin_guard`, the login timing branches). Add `KOZOS_UT_API_TOKEN` with the same `:?` guard in compose and `_required` in `config.py`.

- [ ] **Step 2: Write `001_schema.sql`** (schema of record; models mirror it):

```sql
CREATE TABLE user (
  id INTEGER PRIMARY KEY, name TEXT NOT NULL, username TEXT NOT NULL UNIQUE,
  car TEXT NOT NULL UNIQUE CHECK (car IN ('petrol','electric')),
  password_hash TEXT NOT NULL, failed_logins INTEGER NOT NULL DEFAULT 0, locked_until TEXT);
CREATE TABLE rate (
  key TEXT NOT NULL CHECK (key IN ('shared_km','wear','petrol_use','petrol_price',
                                   'electric_use','electric_price')),
  from_month TEXT NOT NULL, value TEXT NOT NULL,
  set_by INTEGER NOT NULL REFERENCES user(id), set_at TEXT NOT NULL,
  PRIMARY KEY (key, from_month));
CREATE TABLE day (
  date TEXT PRIMARY KEY,
  car TEXT NOT NULL CHECK (car IN ('petrol','electric','none')),   -- none = separately
  updated_by INTEGER NOT NULL REFERENCES user(id), updated_at TEXT NOT NULL);
CREATE TABLE extra (
  id INTEGER PRIMARY KEY, form_id TEXT NOT NULL UNIQUE, date TEXT NOT NULL,
  amount_minor INTEGER NOT NULL CHECK (amount_minor > 0),
  owed_by INTEGER NOT NULL REFERENCES user(id), note TEXT NOT NULL,
  created_by INTEGER NOT NULL REFERENCES user(id), created_at TEXT NOT NULL, deleted_at TEXT);
CREATE TABLE refuel (
  id INTEGER PRIMARY KEY, form_id TEXT NOT NULL UNIQUE, date TEXT NOT NULL,
  odometer INTEGER NOT NULL, millilitres INTEGER NOT NULL CHECK (millilitres > 0),
  total_minor INTEGER NOT NULL CHECK (total_minor > 0),
  is_full INTEGER NOT NULL DEFAULT 1, skip INTEGER NOT NULL DEFAULT 0,
  created_at TEXT NOT NULL, deleted_at TEXT);
CREATE TABLE settlement (
  month TEXT PRIMARY KEY, balance_minor INTEGER NOT NULL,
  petrol_days INTEGER NOT NULL, petrol_day_minor INTEGER NOT NULL,
  electric_days INTEGER NOT NULL, electric_day_minor INTEGER NOT NULL,
  extras_minor INTEGER NOT NULL,
  prices_json TEXT NOT NULL,          -- everything the breakdown page shows, as of paying
  paid_by INTEGER NOT NULL REFERENCES user(id), paid_at TEXT NOT NULL);
```

- [ ] **Step 3: Write the failing tests** that are new here:

```python
def test_parse_decimal():
    assert parse_decimal("41,40") == Decimal("41.40")
    assert parse_decimal(" 0.395 ") == Decimal("0.395")
    assert parse_decimal("0", allow_zero=True) == 0
    for bad in ("", "abc", "-1", "0", "1,2345", "1 200", "1e3", "NaN"):
        with pytest.raises(ValueError):
            parse_decimal(bad)

def test_second_user_with_the_same_car_is_refused(...):   # cli, exits with a message
def test_require_petrol_403_for_electric(petrol, electric):
def test_missing_api_token_stops_the_start():
```

- [ ] **Step 4: Run** `uv run --no-project --python 3.13 --with-requirements requirements.txt python -m pytest -q -p no:cacheprovider` from the app directory. Expected: the new tests FAIL.
- [ ] **Step 5: Implement.** `parse_decimal`: up to three decimals, comma or dot, no thousands separator. CLI: `create-user <username> "<name>" --car petrol|electric`, `reset-password <username>`.
- [ ] **Step 6: Run the tests.** Expected: PASS. **Commit** `feat(kozos-ut): skeleton, schema and login`.

---

### Task 2: The price

**Files:** Create `app/services/pricing.py`, `app/services/rates.py`; Test `tests/test_pricing.py`, `tests/test_rates.py`

**Interfaces:**
- Consumes: `Refuel`, `Rate`, `User` from Task 1.
- Produces:

```python
# pricing.py, no database access
@dataclass(frozen=True)
class Fill: date: str; odometer: int; millilitres: int; total_minor: int; is_full: bool; skip: bool
@dataclass(frozen=True)
class Interval: closed_on: str; km: int; millilitres: int; total_minor: int; skipped: bool
    # property use_per_100 -> Decimal
@dataclass(frozen=True)
class Energy: cents_per_km: Decimal; use_per_100: Decimal; unit_price: Decimal; measured_month: str | None
def intervals(fills: Iterable[Fill]) -> list[Interval]
def petrol_energy(month: str, closed: list[Interval], start_use: Decimal, start_price: Decimal) -> Energy
def electric_energy(use: Decimal, price: Decimal) -> Energy
def day_price(shared_km: Decimal, energy: Decimal, wear: Decimal) -> int

# rates.py
KEYS = ("shared_km", "wear", "petrol_use", "petrol_price", "electric_use", "electric_price")
class NotAllowed(Exception)
class Missing(Exception)                                      # carries the missing keys
def get(s, month: str) -> dict[str, Decimal]                  # raises Missing
def missing(s) -> list[str]                                   # keys with no row at all
def set_rate(s, user: User, key: str, value: Decimal, month: str, only: bool = False) -> None
    # only=True corrects that one month: the next month keeps the value it had
```

- [ ] **Step 1: Write the failing tests.** Fixture fills, all full: 2026-11-30 at 84000 km; 2026-12-14 at 84655, 40.60 l, 70.93 EUR; 2026-12-27 at 85323, 41.40 l, 71.99 EUR.

```python
def test_worked_example():            # January: 14292 / 1323 cent/km
    assert day_price(D(20), petrol_energy("2027-01", intervals(DEC), D("6.2"), D("1.75")).cents_per_km, D(6)) == 336
def test_partial_fill_joins_the_interval():
    # full 10000; partial 10300, 20.00 l, 35.00; full 10600, 17.20 l, 30.10
    # -> one interval: 600 km, 37200 ml, 6510, use 6.2
def test_skipped_interval_is_left_out():
    # DEC plus 2026-12-30 at 86223, 63.00 l, 110.25: 348 when counted, 336 with skip=True
def test_skip_on_a_partial_fill_drops_the_whole_interval():
def test_month_without_a_closed_interval_uses_the_latest_earlier_one():   # March 2027 -> 336, measured_month "2026-12"
def test_a_month_never_uses_its_own_refuels():        # December 2026 -> start values
def test_no_refuels_uses_the_start_values():          # 337, measured_month None
def test_electric():                                  # 19.4 kWh, 0.39, 20 km, wear 6 -> 271
def test_day_price_rounds_half_up():                  # day_price(D(1), D("0.5"), D(0)) == 1
def test_first_value_applies_to_every_month():        # set with from_month "2027-01", read for "2026-12"
def test_rate_from_february_leaves_january_alone():
def test_correcting_only_january_leaves_february_alone():   # wear 6; only January -> 8: Jan 8, Feb 6
def test_correcting_a_month_keeps_a_later_row():            # a February row already set stays as it is
def test_who_may_set_what():
    # petrol user: shared_km, wear, petrol_*, and electric_* only while it has no row
    # electric user: electric_* only; anything else raises NotAllowed
```

- [ ] **Step 2: Run.** Expected: FAIL, module not found.
- [ ] **Step 3: Implement.** Intervals follow the odometer order. The first full fill only opens the chain; its own litres and skip flag count for nothing. `petrol_energy` sums cost and km over the chosen month's unskipped intervals, it does not average averages. The first row of a key is stored with `from_month` `"0000-00"`, whatever month was asked for. With `only=True`, a row for the following month holding the old effective value is written first, unless one exists.
- [ ] **Step 4: Run.** Expected: PASS. **Commit** `feat(kozos-ut): price from refuels`.

---

### Task 3: Days, other items, month state

**Files:** Create `app/services/days.py`, `app/services/months.py`; Test `tests/test_days.py`, `tests/test_months.py`

**Interfaces:**
- Consumes: `pricing.*`, `rates.get`, `rates.missing`.
- Produces:

```python
# days.py
class PaidMonth(Exception); class FutureDate(Exception)
def set_day(s, user, date: str, car: str | None, today: str) -> None     # None clears
def add_extra(s, user, form_id, date, amount_minor, owed_by: int, note, today) -> Extra
def delete_extra(s, user, extra_id: int) -> None

# months.py
@dataclass(frozen=True)
class MonthState:
    month: str; paid: bool; ended: bool
    petrol_days: int; petrol_day_minor: int; electric_days: int; electric_day_minor: int
    extras_minor: int; balance_minor: int; paid_at: str | None
def state(s, month: str, today: str) -> MonthState     # rates.Missing passes through
def open_months(s, today: str) -> list[MonthState]     # unpaid with any day or item, oldest first
def open_balance(s, today: str) -> int
```

- [ ] **Step 1: Write the failing tests** (January 2027, DEC fills, 20 km, wear 6, electric 19.4 / 0.39):

```python
def test_balance():                       # 3 petrol, 2 electric, 1 separately -> 3*336 - 2*271 == 466
def test_extras_are_signed():             # 2.00 owed by electric -> 666; then 5.00 owed by petrol -> 166
def test_balance_can_turn_negative():     # 1 petrol, 2 electric -> -206
def test_same_choice_twice_keeps_the_day():
def test_none_clears_the_day():
def test_the_last_writer_is_recorded():
def test_future_day_is_refused():
def test_paid_month_refuses_days_and_items():
def test_correcting_a_refuel_moves_an_unpaid_month():
def test_open_balance_adds_unpaid_months():
def test_same_item_form_twice_is_one_item():
```

- [ ] **Step 2: Run.** Expected: FAIL.
- [ ] **Step 3: Implement.** `set_day` is an upsert, never a toggle: the template decides whether a button sends the car or the clear. A paid month returns the `settlement` row's figures and reads nothing else.
- [ ] **Step 4: Run.** Expected: PASS. **Commit** `feat(kozos-ut): days, items and month balance`.

---

### Task 4: Home, settings and the reminder endpoint (screenshot loop) - CHECKPOINT

**Files:** Create `app/routers/home.py settings.py api.py`, `templates/base.html home.html settings.html`, `static/*`; Test `tests/test_home_routes.py test_settings_routes.py test_api.py`

**Interfaces:**
- Consumes: `days.set_day`, `months.*`, `rates.*`.
- Produces: `GET /`; `POST /today` (`date`, `car` in petrol, electric, none, clear); `GET` and `POST /settings` (one key per form: `key`, `value`, `from` in next, this, or `only:YYYY-MM` for an ended unpaid month); `GET /api/today`; `base.html` blocks `title`, `body`; Jinja filter `eur`; macro `choice_card(date, day, me, other, prices, action)` in `templates/partials/choice.html`, reused by Task 6.

- [ ] **Step 1: Write the failing tests.**

```python
def test_one_tap_records_and_redirects(petrol):
def test_stale_today_card_writes_nothing(petrol):
    # POST /today with yesterday's date -> 303 to /?stale=1, no row for either date
def test_selected_button_sends_clear(petrol):
def test_both_see_the_same_debt_in_their_own_words(petrol, electric):
    # 3 petrol days, 2 electric: petrol sees "Bela eddig 4,66 €-val tartozik.",
    # electric sees "Eddig 4,66 €-val tartozol."
def test_zero_balance_says_so(petrol):                    # "Nincs tartozás."
def test_home_without_shared_km_asks_for_setup(petrol, electric):
    # petrol: link to /settings naming what is missing; electric: "Még nincs beállítva."; no amount on either,
    # and POST /today still records
def test_paid_older_month_line(petrol):                   # an ended unpaid month has its own line
def test_settings_from_this_or_next_month(petrol):
def test_settings_offers_ended_unpaid_months_only(petrol):   # a paid month posted by hand -> 409
def test_electric_cannot_set_wear(electric):              # 403
def test_api_today_needs_the_token(client):               # 401 with none and with a wrong one
def test_api_today_remind(petrol, client):
    # true before recording; false after any choice, "none" included; true after clear;
    # false on a date before START_DATE
```

- [ ] **Step 2: Run.** Expected: FAIL.
- [ ] **Step 3: Implement the routes.** `/api/today` returns `{"date": "2027-01-15", "remind": true}`; the bearer token is compared with `hmac.compare_digest`. `app.js` reloads the home page when it becomes visible again (`visibilitychange`), so a phone in a pocket shows neither yesterday nor the other person's missing tap.
- [ ] **Step 4: Run.** Expected: PASS.
- [ ] **Step 5: Screens.** Copy `tokens.css` and only the parts of `app.css` in use. Layout from spec section 4; petrol user moss `#2e6b4f`, electric user slate `#3c5a9a`. Own car first for both users. Before recording, none of the three buttons may look chosen; after it, the chosen one is ink with a check mark and a line "Rögzítve: Anna, 7:42". Three most recent recorded days under the card. Manifest with `name`, `start_url`, `display: standalone`, 192 and 512 px icons. Use `impeccable`, then `scripts/shot.mjs` at 390 px for: not recorded, recorded, setup missing, an unpaid older month, the electric user's view. Look at every image.
- [ ] **Step 6: Commit** `feat(kozos-ut): today card, settings, reminder endpoint`.
- [ ] **Step 7: CHECKPOINT.** Show the owner the screenshots and wait for a yes. The unrecorded state differs from the approved mockup, where the first button was already black: point that out.

---

### Task 5: Refuels

**Files:** Create `app/services/refuels.py`, `app/routers/refuels.py`, `templates/refuels.html refuel_form.html`; Test `tests/test_refuels.py test_refuel_routes.py`

**Interfaces:**
- Consumes: `pricing.intervals`, `security.require_petrol`, `money.parse_amount`, `money.parse_decimal`.
- Produces:

```python
class BadOdometer(ValueError); class LooksWrong(Exception)      # carries km, use_per_100, reference
def complete_odometer(previous: int | None, typed: str) -> int
def add(s, user, form_id, date, typed_odometer, millilitres, total_minor, is_full, skip, today, confirmed=False) -> Refuel
def update(s, refuel_id, ..., confirmed=False) -> Refuel         # same fields, whole odometer number
def delete(s, refuel_id) -> None
```
Routes, all behind `require_petrol`: `GET` and `POST /refuels`, `GET` and `POST /refuels/{id}`, `POST /refuels/{id}/delete`.

- [ ] **Step 1: Write the failing tests.**

```python
@pytest.mark.parametrize("prev, typed, full", [
    (84655, "323", 85323), (85982, "565", 86565), (85398, "398", 86398),
    (85398, "005", 86005), (85398, "85 500", 85500), (None, "84000", 84000)])
def test_complete_odometer(prev, typed, full):
@pytest.mark.parametrize("prev, typed", [
    (None, "398"), (85398, "98"), (85398, "85000"), (85398, "abc"), (85398, "")])
def test_complete_odometer_refuses(prev, typed):
def test_same_form_twice_is_one_refuel():
def test_a_late_entry_must_fit_between_its_neighbours():
def test_more_than_25_percent_off_asks_first():       # reference 6.2; 7.75 passes, 7.76 asks; confirmed=True saves
def test_the_reference_is_the_previous_counted_interval_or_the_start_value():
def test_partial_fill_never_asks():
def test_missed_fill_button_saves_with_skip(petrol):
def test_electric_gets_403_on_every_refuel_route(electric):
```

- [ ] **Step 2: Run.** Expected: FAIL.
- [ ] **Step 3: Implement.** Three digits complete to the smallest number above the previous reading; four or more are the whole number; "previous" is by date. `LooksWrong` shows the form again, filled in, with "Ez 3,1 l/100 km, az előző 6,2 volt. Kimaradt egy tankolás, vagy elírtad a km-órát?" and two buttons: "Mentés így" and "Kimaradt egy tankolás" (sets skip). Under the odometer field: "Csak a fogyasztáshoz kell, a kolléga nem ezek után a km-ek után fizet." `app.js` previews the completed number and the distance while typing; the server decides.
- [ ] **Step 4: Run.** Expected: PASS.
- [ ] **Step 5: Screenshot loop:** empty form, the question, the list.
- [ ] **Step 6: Commit** `feat(kozos-ut): refuels`.

---

### Task 6: Month, breakdown, other items

**Files:** Create `app/routers/month.py`, `templates/month.html day.html price.html extra.html`; Modify `app/services/months.py`; Test `tests/test_month_routes.py`

**Interfaces:**
- Consumes: `MonthState`, `choice_card`, `days.*`, `pricing.Energy`.
- Produces: `months.breakdown(s, month) -> dict` with keys `petrol` and `electric`, each `{shared_km, use_per_100, unit_price, energy_minor, wear, wear_minor, total_minor, half_minor, measured_month}`, plain strings and integers only, so Task 7 can store it as JSON. Routes: `GET /month/{ym}`; `GET` and `POST /day/{date}`; `GET /price/{ym}`; `GET` and `POST /extras`, `POST /extras/{id}/delete`.

- [ ] **Step 1: Write the failing tests.**

```python
def test_forgotten_day_is_filled_in_from_the_month(electric):
def test_breakdown_half_equals_the_day_price():    # both cars, DEC fills: 336 and 271
def test_breakdown_hides_fill_ups_from_electric(petrol, electric):
    # both see l/100 km and EUR/l; no odometer reading, fill date or total km in either page
def test_bad_month_or_date_is_404(petrol):         # /month/2027-13, /day/2027-02-30
```

- [ ] **Step 2: Run.** Expected: FAIL.
- [ ] **Step 3: Implement.** Breakdown for each car: shared km, energy, wear, total, half; under the petrol one the source, "a decemberi tankolásokból" or "kezdőérték".
- [ ] **Step 4: Run.** Expected: PASS.
- [ ] **Step 5: Screenshot loop** at 390 px: month with all three day kinds and an unrecorded one, day page, breakdown, item form. Weekend columns appear only if a weekend day is recorded.
- [ ] **Step 6: Commit** `feat(kozos-ut): month view, breakdown, other items`.

---

### Task 7: Paying

**Files:** Modify `app/services/months.py`, `app/routers/month.py`, `templates/month.html price.html`; Create `templates/settle.html`; Test `tests/test_settle.py`

**Interfaces:**
- Consumes: `months.state`, `months.breakdown`, `Settings.start_date`.
- Produces:

```python
class NotCreditor(Exception); class NotEnded(Exception); class AmountChanged(Exception)
def unrecorded_weekdays(s, month: str, start_date: str) -> list[str]
def settle(s, user, month: str, expected_minor: int, today: str) -> Settlement
def unsettle(s, user, month: str) -> None
```
Routes: `GET` and `POST /month/{ym}/settle`; `POST /month/{ym}/unsettle`.

- [ ] **Step 1: Write the failing tests.**

```python
def test_only_the_person_owed_can_settle():        # the debtor -> NotCreditor; at zero either may
def test_settle_refuses_a_changed_amount():        # expected 466, a day added -> AmountChanged, still open
def test_running_month_cannot_be_settled():
def test_a_paid_month_never_moves():               # then edit a refuel, the wear, the distance -> same figures
def test_paid_breakdown_still_adds_up_to_the_paid_price():   # same edits, /price/2027-01 still says 3,36 €
def test_unsettle_makes_it_live_again():           # only by the one who settled
def test_unrecorded_weekdays_start_at_the_start_date():
    # start 2027-01-15, only 18 and 19 recorded -> 15, 20, 21, 22, 25 .. 29; nothing before the 15th
def test_settle_page_lists_the_empty_weekdays(petrol):
```

- [ ] **Step 2: Run.** Expected: FAIL.
- [ ] **Step 3: Implement.** The settle page shows the amount, the empty weekdays ("3 munkanap üres: 20., 21., 22. Így jó?") and one "Kifizetve" button carrying `expected_minor`; `AmountChanged` shows the page again with the new amount and a sentence saying it changed. `settle` stores `breakdown()` in `prices_json`; the price page of a paid month reads only that.
- [ ] **Step 4: Run.** Expected: PASS. **Step 5: Screenshot loop:** settle page, paid month.
- [ ] **Step 6: Commit** `feat(kozos-ut): paying`.

---

### Task 8: Review, deploy, reminder, docs

Outward-facing. **Each of steps 3 to 5 needs the owner's yes first** (push, public route, Home Assistant change).

- [ ] **Step 1: README.md** in the shape of Haztartas's: first install (`mkdir` and `chown 1000:1000`), environment, users, Pangolin rules (bypass SK and HU, SSO elsewhere, **block `/api/*`**), backup, restore with the `rm` of the WAL before the copy, rollback, tests, and the Home Assistant snippet below. Placeholder domain `kozos-ut.example`.
- [ ] **Step 2: `/astra-review`** on the whole branch; fix what holds up, run all tests again.
- [ ] **Step 3: Merge and push**, create the Komodo stack with both secrets in its Environment, create the data directory. Check: `curl -s 192.168.0.110:3012/health` prints `ok`. Create both users with the CLI; the owner types the passwords.
- [ ] **Step 4: Pangolin resource.** From mobile data: log in, record a day, clear it. `https://<domain>/api/today` must not reach the app.
- [ ] **Step 5: Home Assistant.** `rest_command` returns `status`, `content`, `headers` in `response_variable` (documented). **Not documented:** what a timeout does, so test it with the container stopped.

```yaml
rest_command:
  kozos_ut_today:
    url: http://192.168.0.110:3012/api/today
    headers:
      authorization: !secret kozos_ut_auth     # "Bearer <token>"

automation:
  - alias: Kozos ut reminder
    triggers: [{trigger: time, at: "18:00:00"}]
    conditions: [{condition: time, weekday: [mon, tue, wed, thu, fri]}]
    actions:
      - action: rest_command.kozos_ut_today
        response_variable: r
        continue_on_error: true
      - condition: template
        value_template: >-
          {{ not (r is defined and r.status == 200 and r.content is mapping
          and r.content.date == now().date() | string and r.content.remind is false) }}
      - action: notify.mobile_app_<device>
        data:
          title: Közös út
          message: Kinek az autójával mentetek ma?
          data: {clickAction: "https://kozos-ut.example/", url: "https://kozos-ut.example/"}
```

  Three checks: unrecorded day notifies, recorded day is silent, stopped container notifies.
- [ ] **Step 6: Docs.** Rows in both tables of `docs/hosts/docker-host.md`, a tile in the Homepage config, stack count in `CLAUDE.md`, status lines in the spec. **Commit** `docs(kozos-ut): deployed`.
- [ ] **Step 7: Owner's first-day list.** Shared km, wear, start consumption and price in Settings; the colleague's two numbers; the next full tank with its odometer reading.
