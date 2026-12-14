# Go Review — analyze your games with KataGo (via ikatago)

This tool reads your saved SGF games, asks your **ikatago** cloud KataGo to
evaluate every position, finds your biggest mistakes, and writes an HTML report
with per-game graphs and an overall "what to work on" summary.

It must run **on your Mac** (the same machine where Lizzie logs into ikatago),
because ikatago needs your account and a normal internet connection.

## Run it

Open Terminal and run:

```bash
cd "/Users/chenxianwang/Desktop/ClaudeCode-Go/go_review"
python3 run_review.py --selfcheck     # 1) instant sanity check, no cloud
python3 run_review.py                  # 2) the real analysis + report
```

Step 1 lists the games it picked and which color it thinks you played — no
engine is started, so it's instant and free. If the list looks right, run step 2.

When it finishes, open:

```
/Users/chenxianwang/Desktop/ClaudeCode-Go/go_review/output/review_report.html
```

## Endgame Study

Launch the web dashboard with `一目弈镜.command` or `python3 web_app.py`.
Endgame Study reads the 108 SGFs in `../108 endgames(9x9 board)/`.
Each filename gives Black's final lead. A suffix of `0` or `平` means a draw.
The first SGF variation is used for replay. Progress stays in this browser.

Enter Black and White totals at each step, or leave both fields empty and
enter the margin directly. The review compares your estimate and final count
for each side, including errors that cancel out in the margin. Side totals
are inferred from territory and prisoners. Games 013, 044, 069 and 094
have no reliable breakdown, so only their margins can be checked.

**Accuracy graphs** opens on **Latest result by game**. Each game contributes
its latest absolute error once to the average. Completing a retry highlights
that game and compares its errors with the previous result. Switch between
margin, Black and White. Missing side totals leave gaps and are excluded
from the average.
Use **Sort by** to put the largest estimation or final count errors first.
Both charts share the same order, scale and page. Missing values sort last.
Page through longer histories or select **Attempt order** in the attempts
view to restore the rolling average. Hover or use the arrows to inspect each error. Click a point or select
**Open review** to see that attempt's final board, territory and answers
without leaving your current exercise. The preview compares all saved results
for that game, newest first. Select an attempt number to inspect its answers
or switch between margin and available side errors. **Earlier games** plots the older
absolute margin errors by game number. Those records lack play order,
original answers and side totals. Switch to **Attempts over time** to see
all tracked attempts in chronological order with a rolling average of up to
six available results. The study plan and review queue still
use each game's latest margin errors.

Select **Study move value** under the board to choose a replay move or a
move from your trial line. Switch between the two first plays and step
through their continuations. The local swing compares Black minus White
when Black plays first with the same margin when White plays first.
Only differing territory and prisoners within the highlighted radius count.
Game 009 has built-in readings for moves 1, 3, 4 and 7.

For other moves, **Estimate with iKataGo** searches after the selected move
and lets the opponent choose a first play within the radius from the same
starting position. Later moves can go anywhere. The first player to leave
the area indicates who retains the initiative in that line. If neither
leaves, initiative is unclear. The radius, search depth and unsettled groups
can affect these estimates. Change the radius and rerun to check the boundary.

Select **Try moves · KataGo** at the setup or any replay position. Click the
board to explore locally. **Analyze** sends the setup and move history to
the configured iKataGo service using Japanese territory scoring and zero
komi. Click a numbered suggestion to play it. The comparison uses separate
searches before and after the last move, so small differences can be search
noise. The filename remains the grading key.

Hover a suggestion on the board or in the list to see up to ten moves
of its principal variation. Scroll up to step back or down to advance
through all returned moves, including passes and captures. **Pin** keeps
the preview at the selected move when you move away. Press Escape to
dismiss it. Previewing reuses the search results and makes no cloud requests.

The first choice is compared with the second. Other choices are compared
with the first. Small squares mark up to four of the largest changes in
expected control (at least 0.4 on the −1 to +1 ownership scale). Their
colors show the direction of the change. These estimates apply to the
whole line, even when stepping through just the first few moves.
The under-30-visit warning is a study aid. Visits do not guarantee accuracy.

**Back to exercise** discards trial moves and restores the exercise.
The server caches up to 128 position evaluations in memory and closes an
idle study engine connection after 90 seconds.

## Settings (`config.json`)

Open **⚙️ Setting → iKataGo account** to change your login. Leave Password
blank to keep the current password. **Save account** stores edited values in
`ikatago_credentials` in the local, gitignored `config.json`. The next engine
session uses them in place of the corresponding environment variables.

| key | meaning |
|-----|---------|
| `ikatago_command` | the exact command Lizzie uses to start ikatago (path + your username/password). Already filled in from your Lizzie config. |
| `games_dirs` | folders to scan for `.sgf` files (searched recursively). |
| `user_names` | how you appear in the SGF — your yikeweiqi name, `cxw1990` on Fox. |
| `num_games` | how many of your most recent games to analyse (default 30). |
| `max_visits` | KataGo strength per move. Higher = more accurate but slower. 300 is a good review setting; raise to 800–1000 for deeper checks. |
| `max_time_per_move` | safety cap in seconds per position. |
| `max_moves_per_game` | set to e.g. `60` for a quick test run, `0` = whole game. |
| `mistake_threshold` / `blunder_threshold` | points-lost cutoffs for flagging a move. |
| `whisper_model` | path to a local [faster-whisper](https://github.com/SYSTRAN/faster-whisper) model, used to transcribe voice notes. Needs `pip install faster-whisper`. Leave blank to disable the record button. |
| `whisper_language` | force a language (`en`, `zh`, ...), or leave blank to auto-detect. Set to `en` by default. |
| `voice_audio_dir` | the **English Coach library** recordings are filed into. Defaults to `~/Desktop/English Coach/VideoAudioFiles`, deliberately outside the report folders so that project can consume them. Set to `""` to discard audio after transcription (the old behaviour). You do not have to edit this by hand — **📁 Save to…** in the voice panel writes it for you. |
| `deepseek_api_key` | DeepSeek API key for the **Review summary** page. Kept local (in gitignored `config.json`); leave blank to disable. |
| `deepseek_base_url` / `deepseek_model` | default `https://api.deepseek.com` / `deepseek-v4-flash`. Must be `deepseek-v4-pro` or `deepseek-v4-flash`. |

### Filtering the Blunder Set

Cards are in **move order**, grouped by game with the oldest game first, so you can
read them the way the game happened and they line up with the win-rate curve below.
(They used to be biggest-blunder-first; the **Points lost** row still gets you that
in one click.)

The rows above the cards narrow the set down: **Phase**, **Type**, **Points lost**,
**Win-rate drop**, **Status** (to review / mastered) and **Opponent**. They combine,
so "middlegame misreads of 10+ points against one player" is three clicks.

**Opponent is the one row you can pick several of** — click as many chips as you
like and they add up, which is what you want when several of them play the same
way. Clicking **All** clears the selection, and so does turning off the last chip
you had chosen. A report with a single game gets no row, since there would be
nothing to choose.

**One chip is one game, not one opponent.** Two games against the same person are
two different games — you may have been crushed in one and comfortable in the
other — and merging them meant the row could not say so: it had to sum their
blunders and give up on colouring a mixed record. Where a name repeats, the chips
are numbered `#1`, `#2` in the order you played them, so `波波哥哥 #1` is the same
game tomorrow as it is today.

Games are listed **most recently played first**, matching Game by game and
Trajectory, so the one you want after an evening's Go is at the left end. The
order goes down to the minute, not just the day — the clock time comes out of the
SGF filename (LizzieYZY writes a timestamp, Fox a game id that opens with one),
because the date recorded inside the game is only ever a day and you often play
several in one. The blunder count is still printed on every chip.

**The chips are coloured by how the game went** — green you won it, red you lost
it — so the row answers "where do I actually come unstuck" as well as "where did
I blunder most". The colour is repeated as a `W` or `L`, because a colour alone
is not readable by everyone, or in a screenshot. Hovering a chip gives the
opponent, the date and which meeting it was.

**A game you played clean gets a blue chip and stays on the row.** It has no
blunder cards, so it never used to appear at all — which quietly turned "ten
games analysed" into nine, and hid the one result worth being pleased about. It
is blue rather than a third green because it is picked for the opposite reason to
every other chip: there is nothing in it to review. Selecting it shows the game's
win-rate curve and says so in words, instead of an empty strip that reads as a
bug. Note that a game whose blunders you have *deleted* is not the same thing and
is not blue — it keeps its win/loss colour and simply counts 0.

**Once the filters leave you with a single game, its win-rate curve appears above
the cards** — the context a cropped diagram cannot give you, which is whether a
blunder threw the game or merely dented a position you had already won. Each
blunder still showing below is marked in red on the curve, so narrowing to
"≥ 15 points" leaves only those marks; click one to jump to its card. Any route
to one game works, including the date range at the top of the report.

When a combination of filters matches nothing, the section says which one to
widen rather than leaving a blank space.

### Voice review & the review summary

At the top of the **Blunder Set** press **🎤 Start voice review** and just talk while
you scroll through your blunders — one continuous recording covers as many positions
as you like (a floating "Recording" pill stays on screen). Press **Stop & transcribe**
and the whole batch is transcribed on your Mac by the local whisper model (nothing
leaves the machine).

Each take is filed into the English Coach library using that project's own
`<stem>/<stem>.{webm,txt}` convention:

```
~/Desktop/English Coach/VideoAudioFiles/
  Recording 20260726-224624 yehu_3d_r2/
    Recording 20260726-224624 yehu_3d_r2.webm     <- the audio
    Recording 20260726-224624 yehu_3d_r2.txt      <- the plain transcript
```

The `Recording <date>-<time>` prefix keeps it sorting with your other takes, and
the report suffix records which Go project it came from. Because English Coach
derives its stem from the audio filename, running one of these through that app
writes `.result.json` / `.polished.txt` **into the same folder** instead of making
a duplicate.

The transcript is *also* appended to `<report>/review_voice.md` (that is what the
review summary reads), under a header naming the folder:
`[7/26/2026, 10:46:47 PM]  recording: Recording 20260726-224624 yehu_3d_r2`.

The audio is written *before* transcription runs, so even if whisper fails or the
model is missing, the take is never lost — the status line tells you which folder
it landed in. The text box below the button is editable and saves automatically.

**Choosing where takes go.** The button next to the timer shows the folder in
force — **📁 Save to: VideoAudioFiles** — and opens a browser for picking another
one, with a path box, **Create folder**, and **Save here**. Nothing changes until
you press Save here; browsing is just browsing.

It is a *server-side* picker rather than the native macOS dialog, and that is not
a shortcut: a web page cannot hand a **server** a folder you picked natively.
`showDirectoryPicker()` returns a handle only the browser can write through, and
`<input webkitdirectory>` returns file names, not a location — while Python is
what actually writes the `.webm`. So the listing comes from the app itself.

Folders that are *themselves* recordings are counted, not listed ("2 recordings
already in this folder"). Descending into a take and saving inside it would break
the flat `<stem>/<stem>.webm` pairing the English Coach library reads. Ordinary
sub-folders are navigable as usual.

Each report has its own **Review summary** section (in the report's own nav, next to
the blunder set), and there's also a **📓 Review summary · diagnostic profile** page in
the sidebar. Either one sends that transcript — plus the report's lead conversion and
comeback rate, blunder stats, and a
reference list of its worst moves — to DeepSeek, which **discovers your weakness
categories from the notes themselves** (not a fixed taxonomy) and returns one
**concise** holistic summary: overall verdict, a "weakness profile" naming each
emergent theme (root cause, a representative move or two, whether it's an ability
gap or a habit), the principles you keep repeating to yourself, and a prioritized
list of concrete drills — no long per-move table, no batch/comparison framing.
New recordings just add to the pool.

**Nothing is overwritten.** The latest diagnosis is cached to
`<report>/review_summary.md`, and *every* version is also kept as its own file in
`<report>/summaries/<date>_<time>.md`. The Review summary view shows the newest in
full with **Previous summaries** collapsed underneath, and **⇩ Export all versions**
downloads the whole history of that project as one Markdown file — handy for handing
to an AI at the end of a project and asking for a comprehensive summary.

### Changing the prompt

**⚙️ Setting** in the sidebar shows the system prompt behind that
diagnosis and lets you edit it — ask for shorter summaries, a different tone, more
attention to a phase you're working on. The same page previews the report data
that gets sent with it, for any report you pick, so you can see exactly what the
model is being asked about.

The shipped prompt stays in the code and your edit is an **override**, saved to
`prompts/review_summary_system.md` (gitignored — it is your preference, not
everyone's). So **Restore built-in default** is simply a delete: there is no
half-edited default to get stuck in, and improvements to the shipped prompt still
reach you as long as you have never saved one of your own. A **Customised** badge
appears when yours is in force. Clearing the box and pressing **Save prompt** will
not wipe it; only Restore does that.

## Quick test before the long run

Analysing 30 full games over the cloud takes a while. To prove the pipeline
end-to-end on one short game first, temporarily set in `config.json`:

```json
"num_games": 1,
"max_moves_per_game": 40
```

run `python3 run_review.py`, confirm the report opens, then restore the values.

## How "points lost" works

For each of your moves, KataGo's evaluation of its own best move is compared with
its evaluation of the move you actually played. The difference, in points of
score, is how much that move cost you. Averages are broken down by game phase
(fuseki / middlegame / yose) so you can see where your points leak.

## Files

Two entry points, and the two big pieces are packages rather than single files —
`report.py` and `web_app.py` grew past the point where one file was readable and
were split. `web_app.py` is still there as a 35-line launcher so the old command
keeps working.

- `run_review.py` — command-line entry point (`--selfcheck`, then the real run).
- `web_app.py` → `webapp/` — the local web app: `server.py` and `handler.py` (routes),
  `pages_misc.py` (the settings pages, including the review prompt), `voice.py`
  (recording, whisper, the save-to folder picker), `summary_engine.py` (DeepSeek),
  `jobs.py` / `config_jobs.py` (background runs), `assets.py` + `shell.py` (the
  sidebar and its CSS/JS), `static_export.py` (the offline `index.html`).
- `report/` — builds `review_report.html`: `core.py` (assembly), `charts.py` (hand-written
  SVG), `pages.py`, `board.py`, `trends.py`, `summary.py`, `assets.py` (the report's own
  CSS/JS, voice panel included).
- `analyze.py` — selects games, drives ikatago, writes per-game JSON.
- `gtp_engine.py` — launches ikatago and runs `kata-analyze`.
- `import_lizzie.py` — reads LizzieYZY's already-analysed SGF, no engine needed.
- `pipeline.py` — download → config → analyse → report, in order.
- `sgfparse.py` — SGF reader (main line only). `estimate_score.py` — final territory.
- `appconfig.py` — config loading with `${ENV}` and `~` expansion.
- `config.json` — your settings (gitignored). `prompts/` — the prompt texts, plus your
  saved override if you edit one.
- `output/` — JSON results + the HTML report (created on first run).

`CLAUDE.md` in this folder goes module by module, and lists the traps — chiefly that
`webapp/*.py` edits need a **server restart** while `report/*.py` edits need a
**report rebuild**, because reports are static files read from disk.

## Note on credentials

`config.json` contains your ikatago username and password in plain text, the same
way Lizzie's `config.txt` already stores them on this machine. Keep the folder
private; don't share `config.json`.
