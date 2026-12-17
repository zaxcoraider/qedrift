"""Word Ladders: game #6 on the Qedrift engine (beta).

Change the start word into the end word one letter at a time; every word must
be a real 4-letter English word. Checker: breadth-first search over the word
graph, returns the shortest ladder as the proof. Difficulty = fewest steps:
easy 2-3, medium 4-5, hard 6+.
Skills (from the proof): "vowel steps" (some step changes a vowel), "end
letters" (some step changes the first or last letter).

The player's words are checked against the full 4-letter dictionary
(qedrift/data/words4.txt, 4,345 words from the system word list). Generated
ladders use a curated list of common words only.
"""
from __future__ import annotations

import random
import re
from collections import deque
from dataclasses import dataclass, field
from functools import lru_cache
from pathlib import Path

LEVELS = ["easy", "medium", "hard"]
FOCI = ("vowel steps", "end letters")
SKILLS_FOR = {"easy": FOCI, "medium": FOCI, "hard": FOCI}
VOWELS = set("aeiou")

SYSTEM = """You write word ladder puzzles.
A word ladder changes one 4-letter English word into another by changing exactly one letter at a time, and every word must be a real English word.
Reply with only the start word and end word like this inside a ``` block: cold -> warm
Nothing else."""


def request_text(difficulty: str, focus: str) -> str:
    return f"Write a {difficulty} word ladder puzzle (4-letter words). Skill to practise: {focus}."


_BLOCK = re.compile(r"```[a-z]*\n?(.*?)```", re.S)
_LINE = re.compile(r"([a-z]{4})\s*(?:->|→|to)\s*([a-z]{4})")

COMMON = """able ache acid acre aged aide airy also area army arts atom aunt auto
baby back bake bald ball band bank bare bark barn base bath bear beat been beer
bell belt bend bent best bike bill bind bird bite blow blue blur boat body boil
bold bolt bone book boom boot bore born both bowl brag brim brow bulb bulk bull
bump burn bush busy buzz cafe cage cake calf call calm came camp cane cape card
care cart case cash cast cave cell cent chat chef chew chin chip chop city clad
clam clan clap claw clay clip club clue coal coat code coil coin cold colt comb
come cone cope copy cord core cork corn cost cozy crab crew crop crow cube cult
curb cure curl cute damp dare dark dart dash data date dawn dead deal dear debt
deck deed deep deer desk dial dice diet dime dine dire dirt disc dish disk dive
dock does doll dome done doom door dose down doze drag draw drew drip drop drum
dual duck duel dull dump dusk dust duty each earn ease east easy echo edge edit
else emit envy even ever evil exam exit face fact fade fail fair fake fall fame
fare farm fast fate fear feat feed feel feet fell felt fern file fill film find
fine fire firm fish fist five flag flap flat flaw flea fled flee flew flex flip
flow foam foil fold folk fond font food fool foot ford fork form fort foul four
fowl fray free frog from fuel full fume fund fuse gain gale game gang gate gave
gaze gear gene germ gift girl give glad glee glow glue goal goat gold golf gone
good gown grab gram gray grew grid grim grin grip grit grow gulf guru gust hair
half hall hand hang hard hare harm harp hate haul have hawk haze head heal heap
heat heel held helm help herb herd here hero hide high hike hill hint hire hive
hold hole holy home hood hook hope horn hose host hour howl huge hull hunt hurt
husk hymn icon idea idle inch into iron isle item jade jail jazz jean jest join
joke jolt jump jury just keen keep kept kick kind king kiss kite knee knew knit
knob knot know lace lack lady laid lake lamb lame lamp land lane last late lava
lawn lazy lead leaf leak lean leap left lend lens lent less liar lick life lift
like lily limb lime line link lion list live load loaf loan lock loft lone long
look loop loot lord lose loss lost loud love luck lump lung lure made mail main
make male mall mane many mare mark mask mass mast mate maze meal mean meat meet
melt memo mend menu mere mesh mess mile milk mill mind mine mint miss mist mite
mode mold mole monk mood moon moor more moss most moth move much mule muse must
mute myth nail name navy near neat neck need nest news next nice nick nine node
none noon norm nose note noun obey odds okay omit once only onto open oral oven
over pace pack pact page paid pail pain pair pale palm pane pant park part pass
past path pave pawn peak pear peel peer pest pick pier pile pill pine pink pint
pipe plan play plea plod plot plow plug plum plus poem poet pole poll pond pony
pool poor pope pore pork port pose post pour pray prey pull pulp pump pure push
quit quiz race rack rage raid rail rain rake ramp rang rank rare rash rate read
real rear reed reef reel rein rely rent rest rice rich ride ring riot ripe rise
risk road roam roar robe rock rode role roll roof room root rope rose rosy rout
ruby rude ruin rule rung rush rust sack safe sage said sail sale salt same sand
sane sang sank save scan scar seal seam seat seed seek seem seen self sell send
sent shed shin ship shoe shop shot show shut sick side sign silk sink site size
skid skin skip slab slam slap sled slim slip slot slow slug snap snow soap soar
sock soda sofa soft soil sold sole some song soon sore sort soul soup sour span
spar spin spot spun star stay stem step stew stir stop stub stud such suit sung
sunk sure surf swam swan swap sway swim tack tail take tale talk tall tame tank
tape tart task taxi team tear tell tend tent term test than that thaw them then
thin this tide tidy tied tile till tilt time tiny tire toad told toll tomb tone
took tool torn toss tour town trap tray tree trek trim trip trod true tube tuck
tuna tune turn twin type ugly undo unit upon urge used user vain vale vary vase
vast veil vein vent verb very vest veto view vine visa void vote wage wail wait
wake walk wall wand want ward warm warn warp wash wasp wave wavy weak wear weed
week weep weld well went wept were west what when whip whom wide wife wild will
wind wine wing wink wipe wire wise wish with woke wolf wood wool word wore work
worm worn wrap yard yarn yawn year yell your zero zinc zone zoom""".split()

_DATA = Path(__file__).resolve().parent / "data" / "words4.txt"


@lru_cache(maxsize=1)
def dictionary() -> frozenset:
    words = set(COMMON)
    try:
        words |= {w.strip() for w in _DATA.read_text().split() if re.fullmatch(r"[a-z]{4}", w.strip())}
    except OSError:
        pass
    return frozenset(words)


def _neighbours(word: str, words) -> list[str]:
    out = []
    for i in range(4):
        for ch in "abcdefghijklmnopqrstuvwxyz":
            if ch != word[i]:
                w = word[:i] + ch + word[i + 1:]
                if w in words:
                    out.append(w)
    return out


@lru_cache(maxsize=1)
def _graph():
    words = dictionary()
    return {w: _neighbours(w, words) for w in words}


def _bfs(start: str, goal: str, graph) -> list[str] | None:
    if start not in graph or goal not in graph:
        return None
    prev = {start: None}
    q = deque([start])
    while q:
        w = q.popleft()
        if w == goal:
            path = []
            while w is not None:
                path.append(w)
                w = prev[w]
            return list(reversed(path))
        for n in graph[w]:
            if n not in prev:
                prev[n] = w
                q.append(n)
    return None


@lru_cache(maxsize=1)
def _common_graph():
    common = set(COMMON) & dictionary()
    return {w: [n for n in _neighbours(w, common)] for w in common}


@dataclass
class Check:
    valid: bool
    start: str = ""
    goal: str = ""
    error: str = ""
    ladder: tuple = ()
    steps: int = 0
    difficulty: str = ""
    skills: tuple = ()
    trivial: bool = False

    def features(self) -> dict:
        return {"start": self.start, "goal": self.goal, "ladder": list(self.ladder), "steps": self.steps,
                "difficulty": self.difficulty, "skills": list(self.skills)}


def extract(text: str) -> str | None:
    m = _BLOCK.findall(text or "")
    body = (m[-1] if m else (text or "")).strip()
    for ln in body.splitlines():
        mm = _LINE.search(ln.lower())
        if mm:
            return f"{mm.group(1)} -> {mm.group(2)}"
    return None


def _skills(ladder) -> tuple:
    out = []
    if any(any(a[i] in VOWELS and b[i] in VOWELS for i in range(4)) for a, b in zip(ladder, ladder[1:])):
        out.append("vowel steps")
    if any(a[0] != b[0] or a[3] != b[3] for a, b in zip(ladder, ladder[1:])):
        out.append("end letters")
    return tuple(out)


def check(text_or_pair) -> Check:
    pair = text_or_pair if isinstance(text_or_pair, tuple) else None
    if pair is None:
        t = extract(text_or_pair)
        if not t:
            return Check(False, error="write it like: cold -> warm")
        pair = tuple(t.split(" -> "))
    a, b = pair
    words = dictionary()
    if a not in words:
        return Check(False, error=f"'{a}' is not a word we know")
    if b not in words:
        return Check(False, error=f"'{b}' is not a word we know")
    if a == b:
        return Check(False, error="start and end are the same word")
    ladder = _bfs(a, b, _graph())
    if not ladder:
        return Check(False, error="no ladder connects these words")
    # Show the proof with everyday words when one exists at the same length
    # (e.g. five -> dive -> dine -> done rather than five -> dive -> dove -> done).
    common_ladder = _bfs(a, b, _common_graph())
    if common_ladder and len(common_ladder) <= len(ladder):
        ladder = common_ladder
    steps = len(ladder) - 1
    diff = "easy" if steps <= 3 else "medium" if steps <= 5 else "hard"
    return Check(True, a, b, "", tuple(ladder), steps, diff, _skills(ladder), trivial=(steps <= 1))


def score(text: str, difficulty: str, focus: str) -> tuple[float, dict]:
    c = check(text)
    if not c.valid:
        return 0.0, {"stage": "invalid", "why": c.error}
    if not set(c.ladder) <= set(COMMON):
        return 0.0, {"stage": "invalid", "why": "shortest ladder needs rare words"}
    r = 0.4
    gap = abs(LEVELS.index(c.difficulty) - LEVELS.index(difficulty))
    r += 0.3 if gap == 0 else 0.15 if gap == 1 else 0.0
    r += 0.2 if focus in c.skills else 0.0
    r += 0.1 if not c.trivial else 0.0
    return round(r, 4), {"stage": "valid", **c.features()}


def sample_for(rng: random.Random, difficulty: str, focus: str, tries: int = 4000) -> Check | None:
    cg, fg = _common_graph(), _graph()
    common = sorted(cg)
    for _ in range(tries):
        a = rng.choice(common)
        # BFS over common words, collect candidates at each distance
        prev = {a: None}
        q = deque([a])
        by_d = {}
        while q:
            w = q.popleft()
            d = 0
            x = w
            while prev[x] is not None:
                x = prev[x]; d += 1
            for n in cg[w]:
                if n not in prev:
                    prev[n] = w; q.append(n)
                    by_d.setdefault(d + 1, []).append(n)
        lo, hi = (2, 3) if difficulty == "easy" else (4, 5) if difficulty == "medium" else (6, 7)
        cands = [w for d in range(lo, hi + 1) for w in by_d.get(d, [])]
        if not cands:
            continue
        b = rng.choice(cands)
        c = check((a, b))
        if not c.valid or c.difficulty != difficulty or focus not in c.skills or c.trivial:
            continue
        if not set(c.ladder) <= set(cg):          # proof must stay in common words
            continue
        if _bfs(a, b, fg) and len(_bfs(a, b, fg)) < len(c.ladder):   # a shorter obscure ladder exists
            continue
        return c
    return None

def answer_text(c: Check) -> str:
    return f"```\n{c.start} -> {c.goal}\n```"
