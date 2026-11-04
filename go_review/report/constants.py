"""Shared constants: thresholds, labels, colors, lookup tables."""

import os


HERE = os.path.dirname(os.path.abspath(__file__))


GTP_COLS = "ABCDEFGHJKLMNOPQRST"


PHASES = ["overall", "opening", "middlegame", "endgame"]


PHASE_LABEL = {"overall": "Overall", "opening": "Fuseki",
               "middlegame": "Middlegame", "endgame": "Yose"}


PHASE_COLOR = {"overall": "#1a202c", "opening": "#2b6cb0",
               "middlegame": "#d69e2e", "endgame": "#c53030"}


PTS_BLUNDER = 6.0      # points-lost threshold for a "blunder"


WR_BLUNDER = 0.15      # win-rate-drop threshold (15%)


HOSHI = {3, 9, 15}


# ---- blunder notes (structured, saved to <report>/notes.json) --------------

NOTE_CATS = ["Wrong direction / missed the big point", "Slow middlegame move (local loss)",
             "Yose mistake", "Middlegame misread (fight read wrong)",
             "Shape / local technique", "Slow fuseki move", "Other"]


NOTE_CAUSES = ["Misread (life-and-death / ko count)", "Wrong direction",
               "Overplay / greed", "Slack / backing down", "Life and death unsettled",
               "Sente-gote / order of play", "Shape", "Joseki misremembered",
               "Careless / mental state", "Other"]


# Curated maxims -- tick instead of retype.  Ordered by how often they
# tend to matter; the user's own recurring maxims get merged in on top.

NOTE_MAXIMS = ["Play the vital point, not the dead stones",
               "Take absolute sente moves while they last",
               "Take sente endgame plays first",
               "When ahead, simplify and close the game out",
               "Keep lone stones connected",
               "Read basic life and death to the end -- no wishful thinking",
               "A big point beats a small endgame play",
               "Decide the direction first, then the exact move",
               "Work on judging endgame values",
               "Give up stones lightly -- do not cling to lone stones",
               "Thickness is for attacking, not for enclosing territory"]


# type id -> (label, css-class, is_problem, insight-or-None)

TRAJ_TYPES = [
    ("wire_win", "Led throughout · solid win", "t-win", False, None),
    ("comeback", "Comeback win · behind then ahead", "t-come", False,
     "The curve was behind for part of a game you won. Review the turning "
     "positions to see which decisions helped recover the lead."),
    ("seesaw_win", "Seesaw · narrow win", "t-win", False, None),
    ("wire_loss", "Behind throughout", "t-loss", True,
     "The curve was rarely ahead. Review the earliest large losses before "
     "choosing an opening or middlegame training priority."),
    ("blew_lead", "Lead thrown away", "t-bad", True,
     "The curve shows an advantage before a loss. Inspect the turning moves "
     "for reading errors, missed threats, or choices about simplification; "
     "the curve alone cannot tell which caused the loss."),
    ("collapse", "Endgame collapse · one step short", "t-crash", True,
     "The curve was ahead late in a game you lost. Check whether the decisive "
     "error was an endgame choice or an unresolved fight before selecting drills."),
    ("narrow_loss", "Seesaw · narrow loss", "t-loss", True, None),
]


TRAJ_LABEL = {t[0]: t[1] for t in TRAJ_TYPES}


TRAJ_CLASS = {t[0]: t[2] for t in TRAJ_TYPES}


LEAD_TH = 0.90   # win rate that counts as a "real, game-winning lead" for lead conversion


BEHIND_TH = 0.10   # win-rate that counts as "basically lost" (symmetric to 0.90)
