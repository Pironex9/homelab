# kozos-ut

Settles the cost of a shared commute between two people with one car each.
Spec: `docs/superpowers/specs/2026-12-30-kozos-ut-design.md`.

One FastAPI container serving server-rendered Jinja templates over a single
SQLite file in WAL mode. Host port 3012 on LXC 100. No service worker and no
offline mode: a day can be filled in later from the month page.

## How the price comes out

```
day price = shared km (one way) x (energy cent/km + wear cent/km)
```

A round trip is twice the shared leg and the passenger pays half of it. The
petrol car's energy is measured from full tank to full tank and taken from the
latest earlier month that has a counted interval; before that, from the starting
values in Settings. The electric car's comes from two numbers in Settings. An
unpaid month is always computed live, a paid one is stored whole and never moves.

Balances are signed everywhere in the code: positive means the electric user
owes the petrol user.

## First install on a new host

The container runs as uid 1000 and Docker creates a missing bind mount source
as `root:root`. Without this the app cannot create its database and
crash-loops on `sqlite3.OperationalError: unable to open database file`:

    mkdir -p /srv/docker-data/kozos-ut
    chown 1000:1000 /srv/docker-data/kozos-ut

## Run

Deployed by Komodo from this repo. Two secrets live in the Komodo Stack
Environment, never in git. Generate each with:

    python -c "import secrets;print(secrets.token_urlsafe(48))"

| Variable | What it is |
|---|---|
| `KOZOS_UT_SECRET_KEY` | signs the session cookies |
| `KOZOS_UT_API_TOKEN` | bearer token of `/api/*`, used by Home Assistant |
| `KOZOS_UT_HTTPS_ONLY` | 1 by default; 0 only for plain http on the LAN |
| `KOZOS_UT_START_DATE` | first shared day; an empty weekday before it is never reported |

An empty secret is refused as well as an unset one, so a half-filled
environment stops the deploy.

    docker compose up -d
    curl -s 192.168.0.110:3012/health      # ok

`KOZOS_UT_HTTPS_ONLY=1` stamps the session cookie `Secure`. A browser drops
such a cookie on an http origin, and the login form then just reloads.

## Users

    docker compose exec kozos-ut python -m app.cli create-user <username> "<Name>" --car petrol
    docker compose exec kozos-ut python -m app.cli create-user <username> "<Name>" --car electric

One user per car. The password is asked for twice and is at least 8 characters.
There is no mail server, so a forgotten one is reset here, which also logs out
every device of that user:

    docker compose exec kozos-ut python -m app.cli reset-password <username>

Only the petrol user sees fill-ups, odometer readings and total distance.

## Reverse proxy

Public route through Pangolin as `kozos-ut.example` (placeholder; the real
subdomain stays out of the docs), target `192.168.0.110:3012`. Resource rules,
in this order:

1. **Block, path `/api/*`**
2. Bypass, country SK
3. Bypass, country HU
4. everything else: Pangolin SSO

The block comes first: rules are read in order, and a country bypass above it
would let `/api/*` through. Home Assistant uses the LAN address.

After creating the resource, verify from outside (mobile data, not the LAN):

- log in, record a day, clear it. A bare `403` with the text `forbidden` is the
  app's CSRF guard and means Pangolin is not passing the original host through.
- `https://kozos-ut.example/api/today` must not answer with the app's
  `{"detail":"Unauthorized"}`.

## Reminder from Home Assistant

`GET /api/today` returns `{"date": "2027-01-15", "remind": true}` while the day
is unrecorded, from `KOZOS_UT_START_DATE` on. The automation also notifies, with
another text, when the app does not answer, so a dead container is noticed the
same day. The first `rest_command` in `configuration.yaml` needs a Home Assistant
restart, later edits only `rest_command.reload`.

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
      - variables:
          ok: >-
            {{ r is defined and r.status == 200 and r.content is mapping
            and r.content.date == now().date() | string }}
      - condition: template
        value_template: "{{ not ok or r.content.remind is not false }}"
      - action: notify.mobile_app_<device>
        data:
          title: Közös út
          message: >-
            {{ 'Kinek az autójával mentetek ma?' if ok
            else 'Az app nem válaszol, nézd meg a kozos-ut konténert.' }}
          data: {clickAction: "https://kozos-ut.example/", url: "https://kozos-ut.example/"}
```

It stays silent only on a clear "no" for today; anything else, a wrong page or
an old answer included, notifies. Run on Home Assistant 2026.12.3 on 2026-12-30:
a `remind: true` answer asks, `remind: false` is silent, a stopped container and
a frozen one (`docker pause`, so `rest_command` times out) both report the app.

## Backup

The app snapshots itself into `/data/backup` using SQLite's online backup,
once at start and then every 24 hours, keeping seven `daily-*.sqlite` copies,
and again before every schema migration, keeping five of those. A live WAL
database must never be copied with `cp`.

Off the container, the whole of LXC 100 is in the nightly Proxmox vzdump at
02:00 to `/mnt/storage/backup/proxmox`. Both copies live on the same machine.

## Restore

Look at the copy first. The host has no `sqlite3`, so the app does it, in a
container of its own because the broken one may not stay up. It prints `ok` with
the number of recorded days and the last one; an empty or broken file is an
error.

    docker run --rm -v /srv/docker-data/kozos-ut:/data -e KOZOS_UT_DATA=/data \
      -e KOZOS_UT_SECRET_KEY=x -e KOZOS_UT_API_TOKEN=x \
      "$(docker inspect -f '{{.Image}}' kozos-ut)" \
      python -m app.cli check-backup daily-<stamp>.sqlite

Then, as root on the host. The parentheses belong to it: with them `set -e`
stops at the first error without closing the shell.

    (
      set -e
      cd /srv/docker-data/kozos-ut
      cp backup/daily-<stamp>.sqlite restored.sqlite
      docker stop kozos-ut
      aside=aside-$(date +%Y%m%d-%H%M%S)
      mkdir "$aside"
      mv db.sqlite* "$aside"/
      mv restored.sqlite db.sqlite
      chown 1000:1000 db.sqlite
      docker start kozos-ut
    )

The first `mv` takes `db.sqlite-wal` and `db.sqlite-shm` along and is not
optional: SQLite replays any WAL it finds onto the `db.sqlite` next to it, the
restored one included. To undo the restore, bring the files of that directory
back the same way:

    (
      set -e
      cd /srv/docker-data/kozos-ut
      ls aside-<time>/db.sqlite
      docker stop kozos-ut
      aside=aside-$(date +%Y%m%d-%H%M%S)
      mkdir "$aside"
      mv db.sqlite* "$aside"/
      cp aside-<time>/db.sqlite* .
      chown 1000:1000 db.sqlite*
      docker start kozos-ut
    )

Nothing is overwritten or used up either way. Delete the `aside-*` directories
once the app looks right.

## Rollback a bad deploy

Redeploy the previous commit in Komodo. If a migration itself went wrong,
restore the `pre-migration-*` copy from `backup/` as above.

## Tests

The image carries no tests (`.dockerignore`), so they run on the host, from
this directory:

    uv run --no-project --python 3.13 --with-requirements requirements.txt \
      python -m pytest -q -p no:cacheprovider

`scripts/shot.mjs` takes pictures of a running throwaway instance,
`scripts/icons.mjs` redraws the icons. Never point either at the real data.
