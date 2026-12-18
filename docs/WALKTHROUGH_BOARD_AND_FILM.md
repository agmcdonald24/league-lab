# Walkthrough: ranking the prospect board and adding film (for Andrew)

Written 2026-12-17 for the owner of isuckatfantasy.io, assuming no database or Google Cloud background. It covers
DataGrip → Neon, ranking `prospects.board`, the two ways of putting YouTube film on a prospect, a checklist and
troubleshooting. The source of truth stays `docs/HOSTING.md` § 1, § "The prospect board" and § "The film library";
if this page and HOSTING disagree, HOSTING wins (and this page should be fixed).

**Before you start, here is what has not been built or checked yet:**

* Parts 1–3 (DataGrip, ranking, Way A) work on the live site today.
* Part 4 (Way B, the automated feed) is task **DY-8**. It lives on branch `claude/quirky-knuth-hyccxi` and is **not
  merged to main**. Until it is merged and one nightly has run, the `film` schema does not exist on Neon.
* The scan (`scripts/film_scan.py`) has **never called YouTube for real**. It has only run against test doubles. The
  first real run may turn up problems.
* The film shows on the **prospect sheet** (`/prospects`) only. The NFL player cards (PlayerPane, GameLog) are
  **DY-8b and not built**.
* Menu names in DataGrip, Neon and Google Cloud are written from general knowledge, not from this repository. **The
  labels may differ in your version.** Where that is likely, this page says so.

---

## Part 1 — Connect DataGrip to the hosted database (Neon)

### What you are connecting to

The site reads a Postgres database hosted at Neon. That database has two logins (Postgres calls them "roles"):

| Role | Who uses it | Can it edit? |
|---|---|---|
| **owner** (`neondb_owner`) | the nightly (GitHub Actions) and you, in DataGrip | yes, everything |
| **app** (`league_lab_app`) | the website itself | **no**. It is read-only and can only *read* `prospects.board` (and, after DY-8, `film.published_prospect`) |

To edit the board you **must** use the owner role. The app role refuses every write with "permission denied". That
is deliberate: the website can never change your ranks.

The owner role can also delete or overwrite anything. Only touch the tables this page names.

### Steps

1. **Install DataGrip.** Download it from JetBrains' website and install it. It needs a licence (paid, or a free
   trial). The first launch may ask about themes and plugins: the defaults are fine.
2. **Get the owner connection string from Neon.**
   1. Sign in at neon.tech and open the project (HOSTING names it `league-lab`).
   2. On the project dashboard, find the **Connect** / **Connection string** panel. The label may differ by version.
   3. Choose the role **`neondb_owner`** and the database (HOSTING's example uses `neondb`).
   4. Turn **connection pooling off** if there is a toggle, so the host is the **direct** one. A pooled host has
      `-pooler` in its name; the direct host does not. HOSTING § 1 says to use the direct host for the sync.
   5. Copy the string. It looks like
      `postgresql://neondb_owner:<password>@<direct-host>/<database>?sslmode=require`.
      The password is inside it. **Do not paste it into any document, chat, issue or commit.** Neon can show it again
      or reset it.
   6. The same string is stored as the GitHub secret `LEAGUE_LAB_HOSTED_ADMIN_URL`. GitHub never shows a secret's
      value again, so get it from Neon, not from GitHub.
3. **Create the data source in DataGrip.**
   1. Open the **Database Explorer** (the label may differ by version) → **+** → **Data Source** → **PostgreSQL**.
   2. If DataGrip offers to download a driver, accept.
   3. Fill in the fields from your string `postgresql://<user>:<password>@<host>/<database>?sslmode=require`:

      | Field | Value |
      |---|---|
      | Host | `<direct-host>` (the part after `@` and before `/`) |
      | Port | `5432` (Postgres's default; the string usually has no port, which means 5432) |
      | Database | `<database>` (the part after the `/`, before `?`) |
      | User | `neondb_owner` |
      | Password | the password from the string (let DataGrip store it) |

      Some versions let you paste the whole URL into a **URL** field instead. That works too.
   4. **SSL mode: require.** Neon refuses connections without SSL. Look for an **SSH/SSL** tab (or **Advanced** →
      `sslmode`) and set the mode to `require`. The label may differ by version.
   5. Give it a name you will recognise, e.g. `Neon (owner) — CAN EDIT`.
4. **Test the connection.** Click **Test Connection**. Success shows a green tick and the server version (Postgres 18
   per HOSTING). Then click **OK**.
5. **Find the `prospects` schema.** In the explorer, expand the data source. DataGrip often shows only some schemas
   at first: open the schema selector (often a "N of M" link beside the database) and tick **`prospects`** (and, once
   DY-8 is merged and has run, **`film`**). Expand `prospects` → `tables` → `board`.

### How to tell it worked

Open a query console on the data source (right-click → **New** → **Query Console**; the label may differ) and run:

```sql
select count(*) from prospects.board;
```

You should get a number in the low thousands (the handoff puts it at about 1,950 rows; it changes as the nightly
re-seeds). Also try this, which tells you which role you are using:

```sql
select current_user;   -- must say neondb_owner
```

### Common errors

| What you see | What it means | Fix |
|---|---|---|
| something about SSL / "connection requires encryption" / "no pg_hba.conf entry … no encryption" | SSL is off | set SSL mode to `require` (step 3.4) |
| "password authentication failed" | wrong password, or a password Neon has reset | copy the string from Neon again |
| `permission denied for table board` (or `for schema prospects`) on an **edit** | you connected as the **app** role (`league_lab_app`) | make a separate data source with `neondb_owner` |
| `relation "prospects.board" does not exist` | wrong database, or the schema is not ticked | check the Database field; tick `prospects` in the schema selector |
| errors about prepared statements, or odd behaviour on a host with `-pooler` in its name | you used the **pooled** host | use the direct host (no `-pooler`); HOSTING § 1 recommends it |
| the first connection hangs for a few seconds | Neon's compute was asleep and is waking up | wait and retry |
| `relation "film.inbox" does not exist` | DY-8 is not merged, or no nightly has run since | see Part 4 |

---

## Part 2 — Rank the prospects

### What you may edit and what you must never edit

`prospects.board` has two kinds of column.

**Yours (the hand columns).** The nightly never touches these:

| Column | What it does |
|---|---|
| `our_rank` | our order, 1 = first. **Ties are allowed** (equal ranks show in seed order). Empty (null) = not ranked yet: shown after the ranked rows, in seed order |
| `tier` | a short word or number, at most 24 characters (`1`, `A`, `day two`). Shown as "tier 1" beside the name |
| `notes` | what we think, in plain words, at most 2,000 characters. Shown on the page |
| `hidden` | `true` takes him off the page; the row stays |
| `fp_id` | his FantasyPros id (digits only), when the rookie page has him. Typed by hand, never guessed from a name |
| `sleeper_id` | his Sleeper id (digits only), after the NFL draft. Typed by hand, never guessed |
| `highlight_url` | a YouTube link to his tape (Part 3) |

**The nightly's (the seed columns). Never edit these:** `name`, `first_name`, `last_name`, `position`, `school`,
`conference`, `level`, `year`, `year_word`, `eligible`, `height_in`, `weight_lb`, `headshot_url`, `season`, the stat
columns (`games` … `rec_td`), `points`, `ppg`, `seed_rank`, `seed_pos_rank`, `seeded_at`. They are rewritten every
night, so anything you type there is lost at the next sync. Never edit `class_year` or `athlete_id` either: they are
the row's key.

`updated_at` and `updated_by` fill themselves in when you change a hand column.

### A good view to work in

1. Double-click `prospects.board` to open it as a grid.
2. In the grid's filter box (often a `WHERE` field above the grid), type:
   `class_year = 2027 and not hidden`
   (2027 is the class HOSTING names. Check `select max(class_year) from prospects.board;` if unsure.)
3. In the sort box (often `ORDER BY`), type: `our_rank, seed_rank`
4. Optional: hide columns you do not need so `name`, `position`, `school`, `seed_rank`, `our_rank`, `tier`, `notes`
   fit on screen.

**Start small.** Rank a **top 25–50** first, not all ~1,950 rows. Unranked players still show, in seed order, under
the ranked ones. The top 50 by `our_rank` also become film targets automatically in Way B.

### Saving your edits (commit)

DataGrip does not always write an edit to the database the moment you type it:

1. Edit cells in the grid. Changed cells are highlighted, and nothing has been sent yet.
2. Press **Submit** (a toolbar button, often a green arrow or tick; the shortcut is usually Ctrl+Enter, or ⌘+Enter on
   a Mac). The label may differ by version.
3. If the toolbar shows a transaction mode of **Manual** (often a "Tx: Manual" dropdown), you must also press
   **Commit**. Until then nobody else sees the change, and closing DataGrip may roll it back. In **Auto** mode, Submit
   is enough.
   Recommendation: use **Manual** while learning. You can **Rollback** a mistake before you commit it.
4. To confirm the save, re-run the query from "How to tell it worked", or reopen the table.

**When the site shows it:** the site re-reads the board about every **5 minutes** (a memo in the API). Reload
`/prospects` after about five minutes.

### Copy-paste SQL

These go in a query console on the **owner** data source. Replace `<athlete id>` with the player's `athlete_id` (the
ESPN id: digits, as text). Find it with a lookup like the one below. Searching by name is fine for **finding** a row;
the edit itself always uses the id.

```sql
-- find a player's id (look; do not edit by name)
select athlete_id, name, position, school, seed_rank, our_rank
  from prospects.board
 where class_year = 2027 and name ilike '%smith%';

-- set a rank
update prospects.board set our_rank = 1
 where class_year = 2027 and athlete_id = '<athlete id>';

-- set a tier and a note
update prospects.board set tier = '1', notes = 'Separates at all three levels; the hands are the question.'
 where class_year = 2027 and athlete_id = '<athlete id>';

-- hide a row (it stays in the table; set false to bring him back)
update prospects.board set hidden = true
 where class_year = 2027 and athlete_id = '<athlete id>';

-- clear a rank
update prospects.board set our_rank = null
 where class_year = 2027 and athlete_id = '<athlete id>';
```

Every `update` here has a `where … athlete_id = …` line. **An `update` with no `where` changes every row.** If
DataGrip warns you about that, stop. In Manual mode, check that the reported row count is `1` before you press Commit.

---

## Part 3 — Way A: add a YouTube video by hand (works today on the live site)

1. Find the video on YouTube and copy its link.
2. Put it in that player's `highlight_url`, in the grid or with SQL:

   ```sql
   update prospects.board set highlight_url = 'https://www.youtube.com/watch?v=<11-char-id>'
    where class_year = 2027 and athlete_id = '<athlete id>';
   ```
3. Submit (and Commit if in Manual mode).

**Accepted shapes** (YouTube only, at most 200 characters):

* `https://www.youtube.com/watch?v=<id>` (also `https://m.youtube.com/...` and `https://youtube.com/...`)
* `https://youtu.be/<id>`
* `https://www.youtube.com/shorts/<id>`, `/embed/<id>`, `/live/<id>`
* the bare **11-character id** on its own, e.g. `<11-char-id>`

Anything not on YouTube (Vimeo, X, Hudl, an `http://` link) is **refused** by the table: the save fails with a
`board_highlight` check error. The table's check only looks at the start of the link, so a YouTube link with no video
in it (a channel or playlist page) may save but **will not play**. Stick to the shapes above.

**Check it:** after about 5 minutes, open `https://isuckatfantasy.io/prospects?player=<athlete id>`. The player's
sheet should open with the video embedded (from youtube-nocookie.com, loaded only when the sheet opens). His row on
the list shows "▶ tape".

**Remove it:**

```sql
update prospects.board set highlight_url = null
 where class_year = 2027 and athlete_id = '<athlete id>';
```

If the uploader later deletes the video or makes it private, the page cannot know until Way B is running. With
Way B, `film.broken_pins` lists it (Part 4e). Your `highlight_url` is never changed for you.

---

## Part 4 — Way B: the automated YouTube feed

> **Not available yet.** Way B needs (1) the DY-8 pull request **merged to main**, then (2) **one nightly run**, which
> creates the `film` schema on Neon. Until then the `insert into film.…` statements below fail with
> `schema "film" does not exist`. Also, the scan has **never called YouTube for real**: the first real nightly is
> the first real test. Steps a–c (Google Cloud and the GitHub secret) can be done before the merge.

How it works: each night the scan reads the newest uploads of a few channels **you** chose, and proposes the ones
whose **title** names a player on a short list. **Nothing plays until you approve it** in `film.inbox`. A title match
is only a guess. You decide.

### a) Google Cloud: an API key

1. Go to console.cloud.google.com and sign in with a Google account.
2. **Create a project** (the project picker at the top → **New project**). Any name, e.g. `isaf-film`.
3. **Enable the API:** **APIs & Services** → **Library** → search **YouTube Data API v3** → **Enable**.
4. **Create a key:** **APIs & Services** → **Credentials** → **Create credentials** → **API key**. Copy it.
5. **Restrict it:** open the new key → **API restrictions** → **Restrict key** → tick only **YouTube Data API v3** →
   **Save**. (Application restrictions such as an IP address do not fit GitHub's runners, which have no fixed address.
   Leave them as "None" unless you know otherwise.)
6. **Keep it secret.** It is an API key, not a sign-in (it only reads public YouTube data), but anyone holding it can
   spend your quota. Do not put it in a document, a chat or the repository. If it leaks, delete it in Credentials and
   make a new one.

Menu names in Google Cloud change often, so the labels may differ by version.

### b) Give the key to the nightly

1. GitHub → the `league-lab` repository → **Settings** → **Secrets and variables** → **Actions** → **New repository
   secret**.
2. Name: **`LEAGUE_LAB_YOUTUBE_API_KEY`**. Value: the key. **Add secret**.

Only the nightly's pipeline step receives it. The key is sent to googleapis.com only and never printed. Without it the
scan is skipped and the log says so, and nothing else fails.

### c) Choose the providers (channels)

A source is a YouTube channel (or a single playlist). You choose them. The scan never searches YouTube for new ones.

**Candidates only.** The handoff names four channels: **DF Cutups, JustTheTape, STACKED Fantasy, Curtain Call
Replays**. None has been checked, and **listing them does not mean any of them gave permission**, or that their
uploads may be embedded. Verify each by hand, and decide for yourself whether you are comfortable showing their film.
PROJECT_PLAN also lists "a review of YouTube's API terms before anything is published without a human" as open.

**Find a channel's handle or id:**

1. Open the channel on YouTube. Its page address is usually `youtube.com/@SomeHandle`. The **@handle** is what you
   need, `@` included.
2. Alternatively, the channel id starts with `UC` and is 24 characters long. You may find it under the channel's
   **About** / **Share channel** → **Copy channel ID** (the label may differ). A single playlist's id starts with
   `PL` (from `youtube.com/playlist?list=PL…`).

**Check it against one of its uploads (`verified_video`):** open one video you can see on that channel's page, confirm
that the channel name under the video is the channel you mean (copycat channels exist), and copy the video's
11-character id (the part after `watch?v=`). That goes in `verified_video`. It records that you looked.

**Add the sources** (owner data source, after the merge and a nightly):

```sql
insert into film.source (ref, label, level, verified_video)
values ('@<handle>', 'DF Cutups', 'college', '<11-char-id>');
```

* `ref` is the `@handle`, a `UC…` channel id or a `PL…` playlist id. Anything else is refused.
* `level` is `college`, `nfl` or `both`. Use `college` for now: the NFL slice (DY-8b) is not built.

**Add the short list (targets)**, the players the scan looks for:

```sql
insert into film.target (class_year, athlete_id) values (2027, '<athlete id>');

-- optional: other names he is posted under
insert into film.target (class_year, athlete_id, aliases)
values (2027, '<athlete id>', array['<Name Jr.>', '<nickname>']);
```

Once you have set `our_rank`, your **top 50 join the targets automatically**, so you may not need many inserts.

### d) Optional: a private dry run from a terminal

This lets you see what the scan would propose before any nightly, without writing anything. It needs the repository
on your Mac with `uv` set up (`make sync`). With `--source` and `--name` it needs **no database**:

```bash
read -s LEAGUE_LAB_YOUTUBE_API_KEY && export LEAGUE_LAB_YOUTUBE_API_KEY   # paste the key; it is not echoed
uv run python scripts/film_scan.py --dry-run --source @<handle> --name "<Player Name>"
```

It prints the uploads it would propose. Each run spends a few units of the day's quota (at most `--max-units`, default
500). Close the terminal afterwards so the key does not linger. If this is the first real call to YouTube, expect
surprises, and tell Claude what it printed.

### e) After the nightly: review

The nightly runs around **07:37 ET**. Its log has a line like
`film: N sources, N pending, N approved, N playing, N broken pins`.

**1. Open `film.inbox`** (schema `film` → views → `inbox`). Each row is one proposed upload for one player:

* the player: `player`, `position`, `school`, `our_rank`
* the upload: `title`, `channel_title`, `uploaded`, `length`, `watch` (a link: watch it), `playback`
  (`ok` / `link only` / `no embed` / `unavailable` / `not checked`), `description`
* why it was proposed: `matched_on`
* **the hints**, which are the uploader's own words and not facts: `hint_season`, `hint_scope`, `hint_coverage`

**2. Decide.** Set `decision` to `approved` or `rejected`, then Submit/Commit.

* An approval needs a `season`, a `scope` and a `coverage`. If you leave one empty, the hint is used. If there is no
  hint either, the save is **refused**, so type it yourself.
  * `scope`: `game`, `season` or `multi_game`
  * `coverage`: `highlights`, `every_target`, `every_catch`, `every_carry`, `every_touch`, `every_dropback` or `other`
  * `phase` (optional): `regular`, `post` or `pre`
* Optional columns: `opponent`, `reason` (≤ 500 characters, your note on why).
* If DataGrip will not let you edit the view, use SQL (this goes through the same rules):

  ```sql
  update film.inbox set decision = 'approved', coverage = 'every_target'
   where review_id = <review id>;
  update film.inbox set decision = 'rejected', reason = 'not him'
   where review_id = <review id>;
  ```

  Editing `film.review` directly also works, but there the hints are **not** filled in for you. You must type
  `season`, `scope` and `coverage` yourself or the approval is refused.

**3. Correcting the player.** If the title named the wrong person (two players share a name, say), set `athlete_id`
(and `class_year` if needed) to the **right player's id**, found with the lookup in Part 2. Never trust a name alone.

**4. `coverage_verified`.** Set it to `true` **only after you watched** the video and it really is what the
coverage says (every target, for example). Until then the page says "as the uploader describes it".

**5. `featured_priority`.** `1` is shown first, then `2`, and so on. Empty means after the featured ones, newest
first.

**6. Markers (jump points)** inside an approved video. Take the `review_id` from the inbox. `start_s` is seconds from
the start (3:51 = 231):

```sql
insert into film.marker (review_id, start_s, label) values (<review id>, 231, 'TD catch');
```

**7. `film.broken_pins`** lists Way A tapes (`highlight_url`) that no longer play, with the reason (`not found`,
`private`, `not embeddable`). Fix or clear them by hand (Part 3). Nothing is changed for you.

**8. Shutting a source off** (nothing is deleted, and you can turn it back on):

```sql
update film.source set enabled = false where ref = '@<handle>';
```

Good to know:

* A rescan never proposes the same upload for the same player twice, and never changes your decisions.
* An approved video that later breaks comes back into the inbox (`playback` = `unavailable` or `not checked`) for a
  second look.
* A hidden prospect's film disappears from the page with him.
* YouTube's rules make the site forget cached video details after 30 days. The nightly refreshes what is in use.

### f) What it costs

From HOSTING: the YouTube Data API v3 gives **10,000 units a day** by default. A nightly over about four channels
uses **about a dozen units**: one `channels.list` per source, then `playlistItems.list` (50 uploads a page, at most 3
pages) and `videos.list` in batches of 50. The scan never uses `search.list` (100 units per call). Each run is capped
at 500 units (`--max-units`). The repository does not record a money price. Check your Google Cloud project's
**Billing** page yourself rather than assuming it is free.

---

## Part 5 — Checklist, in order

| # | Step | Who |
|---|---|---|
| 1 | Install DataGrip; create the **owner** data source to Neon (direct host, SSL require) | Andrew |
| 2 | Check: `select count(*) from prospects.board;` and `select current_user;` → `neondb_owner` | Andrew |
| 3 | Rank a top 25–50: `our_rank`, `tier`, `notes`; Submit / Commit | Andrew |
| 4 | Check `/prospects` after ~5 minutes | Andrew |
| 5 | Way A: paste `highlight_url` for a few players; check `/prospects?player=<athlete id>` | Andrew |
| 6 | Google Cloud: project, enable YouTube Data API v3, API key, restrict it | Andrew |
| 7 | GitHub secret `LEAGUE_LAB_YOUTUBE_API_KEY` | Andrew |
| 8 | **Merge the DY-8 pull request** (branch `claude/quirky-knuth-hyccxi`) to main. Prerequisite for everything below | Andrew (review and merge); Claude can prepare or rebase it on request |
| 9 | One nightly run creates the `film` schema on Neon (wait for the next morning, or run it by hand: HOSTING § 5 "Run it by hand") | the nightly |
| 10 | Verify each channel by hand; insert `film.source` rows with `verified_video` | Andrew |
| 11 | Insert `film.target` rows (or rely on the top 50 of `our_rank`) | Andrew |
| 12 | Optional: a private dry run from a terminal | Andrew (Claude can help read the output) |
| 13 | The first real scan: proposals land in `film.inbox` | the nightly |
| 14 | Check the nightly log's `film:` line, and look for a `WARNING: scripts/film_scan.py failed` | Andrew, or Claude on request |
| 15 | Review `film.inbox`: approve / reject; `coverage_verified` only after watching | Andrew |
| 16 | Check a prospect's sheet on the live site; check `film.broken_pins` now and then | Andrew |
| later | DY-8b: film on the NFL player cards (not built) | Claude, when assigned |

---

## Part 6 — Troubleshooting

| Problem | Check |
|---|---|
| My edit does not show on the site | Did you Submit **and** (in Manual mode) Commit? Did you wait 5 minutes? Is `hidden` false? Is the row's `class_year` the class the page shows? |
| My edit vanished the next morning | You typed into a **seed** column. Only the hand columns survive the nightly (Part 2) |
| `permission denied` | You are on the app role. Use `neondb_owner` |
| `new row … violates check constraint "board_highlight"` | Not a YouTube link, or longer than 200 characters (Part 3) |
| `… "board_tier_len"` / `"board_notes_len"` | tier > 24 or notes > 2,000 characters |
| `… "board_fp_id"` / `"board_sleeper_id"` | digits only |
| `… "board_our_rank"` | rank must be 1 or more (or empty) |
| The tape does not play | Is it a video link (not a channel or playlist)? Did the uploader turn embedding off, or make it private? With Way B running, see `film.broken_pins` |
| `schema "film" does not exist` | DY-8 not merged, or no nightly since. Checklist steps 8–9 |
| `film.source` insert refused (`source_ref`) | `ref` must be `@handle` (3–30 characters), `UC` + 22 characters, or a `PL…` playlist id |
| An approval is refused (`review_approved`) | `season`, `scope` or `coverage` is empty and there was no hint. Type them. On `film.review` directly, hints are not used |
| The inbox stays empty after a nightly | Look at the nightly log's `film:` line. "the scan is off" means no key, or `LEAGUE_LAB_FILM_SCAN=0`. Are sources `enabled`? Do targets exist? Only **titles** are matched, so an upload without the name in its title is not proposed. `film.source.last_error` holds the last failure in words |
| Quota errors (HTTP 403 `quotaExceeded`) | Something used up the day's 10,000 units, probably repeated dry runs or a large `--backfill`. It resets daily (Google's schedule) |
| Anything else in the film scan | It has never run against real YouTube. Save the log line and ask Claude. A scan failure never breaks the board or the rest of the site |
