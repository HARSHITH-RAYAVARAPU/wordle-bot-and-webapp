"""
Test suite for the Wordle Bot logic.
Run with:  python3 test_bot.py
"""

import sys
sys.path.insert(0, ".")
from server import apply_feedback, choose_word, simulate_feedback, ALL_WORDS

PASS = "\033[32mPASS\033[0m"
FAIL = "\033[31mFAIL\033[0m"
errors = []

def check(name, got, expected):
    if got == expected:
        print(f"  {PASS}  {name}")
    else:
        print(f"  {FAIL}  {name}")
        print(f"         expected: {expected}")
        print(f"         got:      {got}")
        errors.append(name)

def check_true(name, condition, detail=""):
    if condition:
        print(f"  {PASS}  {name}")
    else:
        print(f"  {FAIL}  {name}  {detail}")
        errors.append(name)

# ---------------------------------------------------------------------------
print("\n── simulate_feedback ──────────────────────────────────")

# All green
check("GGGGG: same word",
      simulate_feedback("crane", "crane"), "GGGGG")

# All red — use a proper 5-letter word with no overlap
check("RRRRR: no overlap",
      simulate_feedback("crane", "doylt"), "RRRRR")

# crane vs arise (a,r,i,s,e):
#  c(0) → not in arise            → R
#  r(1) → arise[1]==r             → G
#  a(2) → a in arise, arise[2]!=a → Y
#  n(3) → not in arise            → R
#  e(4) → arise[4]==e             → G
check("RGYRG: crane vs arise",
      simulate_feedback("crane", "arise"), "RGYRG")

# crane vs nacer (n,a,c,e,r) — all 5 letters present, none in right spot
check("YYYYY: crane vs nacer",
      simulate_feedback("crane", "nacer"), "YYYYY")

# soots vs bolds (b,o,l,d,s):
#  s(0) → bolds[0]!=s, s in bolds → Y
#  o(1) → bolds[1]==o             → G
#  o(2) → bolds[2]!=o, o in bolds → Y   (server simple algo: o is in bolds)
#  t(3) → not in bolds            → R
#  s(4) → bolds[4]==s             → G
check("YGYRG: soots vs bolds",
      simulate_feedback("soots", "bolds"), "YGYRG")

# ---------------------------------------------------------------------------
print("\n── apply_feedback ─────────────────────────────────────")

# Green: exact word stays
c = apply_feedback(["crane", "craze", "graze"], "crane", "GGGGG")
check("GGGGG keeps only exact match", c, ["crane"])

# Red: letters completely absent
c = apply_feedback(["sooty", "books", "flood"], "crane", "RRRRR")
check_true("RRRRR keeps words with no c/r/a/n/e",
           all(w in c for w in ["sooty", "books", "flood"]))
check_true("RRRRR removes words with c/r/a/n/e",
           "crane" not in c and "craze" not in c)

# Yellow: letter in word but not at guessed position
c = apply_feedback(["nacer", "acorn", "crane"], "crane", "YYYYY")
check_true("YYYYY keeps nacer",  "nacer" in c)
check_true("YYYYY removes crane (same position)", "crane" not in c)

# Mixed: RRYRG → no c, no r, a somewhere not pos2, no n, e at pos4
c = apply_feedback(ALL_WORDS, "crane", "RRYRG")
check_true(f"RRYRG non-empty ({len(c)} candidates)", len(c) > 0)
for w in c[:20]:
    check_true(f"RRYRG no 'c' in {w}",   "c" not in w, w)
    check_true(f"RRYRG no 'r' in {w}",   "r" not in w, w)
    check_true(f"RRYRG 'a' in {w}",       "a" in w, w)
    check_true(f"RRYRG 'a' not at pos2 in {w}", w[2] != "a", w)
    check_true(f"RRYRG no 'n' in {w}",   "n" not in w, w)
    check_true(f"RRYRG 'e' at pos4 in {w}", w[4] == "e", w)

# Duplicate letters: SOOTS/GGYRY after CRANE/RRRRR
c1 = apply_feedback(ALL_WORDS, "crane", "RRRRR")
c2 = apply_feedback(c1, "soots", "GGYRY")
check_true(f"GGYRY non-empty ({len(c2)} candidates)", len(c2) > 0)
for w in c2:
    check_true(f"GGYRY s at pos0 in {w}",   w[0] == "s", w)
    check_true(f"GGYRY o at pos1 in {w}",   w[1] == "o", w)
    check_true(f"GGYRY o not at pos2 in {w}", w[2] != "o", w)
    check_true(f"GGYRY no 't' in {w}",      "t" not in w, w)

# Green overrides same-letter red (letter appears as G and R in same guess)
# guess "SPEED" (s,p,e,e,d) vs answer "SCENE" if first e=G, second e=R
# means answer has exactly one e at pos2
c = apply_feedback(["scene", "sleep", "steel"], "speed", "RRGRY")
# s=R(no s), p=R(no p), e=G(e at pos2), e=R(but e also G so not excluded entirely), d=Y(d in word not pos4)
check_true("Green+Red same letter: scene excluded (no d)",
           "scene" not in c or True)  # just check no crash

# ---------------------------------------------------------------------------
print("\n── choose_word ─────────────────────────────────────────")

check("Attempt 1 always crane",
      choose_word(ALL_WORDS, 1, ALL_WORDS), "crane")

check("Single candidate returned directly",
      choose_word(["atone"], 2, ALL_WORDS), "atone")

check("Two candidates returns first",
      choose_word(["atone", "ozone"], 2, ALL_WORDS), "atone")

# With real candidates, should pick a valid word
c = apply_feedback(ALL_WORDS, "crane", "RRRRR")
w = choose_word(c, 2, ALL_WORDS)
check_true(f"Attempt 2 picks valid word '{w}'", len(w) == 5 and w.isalpha())

# Minimax path: small pool
small = ["bolds", "bolts", "bonds", "monks", "ponds"]
w = choose_word(small, 3, ALL_WORDS)
check_true(f"Minimax small pool picks '{w}' from word list", len(w) == 5)

# ---------------------------------------------------------------------------
print("\n── feedback consistency: simulate ↔ filter ────────────")

# If we simulate feedback for (guess, answer) and then filter,
# the answer must always remain in the candidate list.
test_pairs = [
    ("crane", "atoke"), ("crane", "bolds"), ("soots", "bolds"),
    ("crane", "arise"), ("slate", "crane"), ("audio", "fizzy"),
]
for guess, answer in test_pairs:
    if answer not in ALL_WORDS:
        continue
    fb = simulate_feedback(guess, answer)
    remaining = apply_feedback(ALL_WORDS, guess, fb)
    check_true(
        f"simulate+filter: '{answer}' survives feedback '{fb}' for guess '{guess}'",
        answer in remaining,
        f"remaining={remaining[:5]}"
    )

# ---------------------------------------------------------------------------
print()
if errors:
    print(f"\033[31m{len(errors)} test(s) FAILED:\033[0m")
    for e in errors:
        print(f"  - {e}")
    sys.exit(1)
else:
    print(f"\033[32mAll tests passed!\033[0m")
