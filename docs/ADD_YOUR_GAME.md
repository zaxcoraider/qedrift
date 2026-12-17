# Add your own game to the Qedrift engine

Qedrift is a level engine for turn-based puzzles **where a checker can prove a puzzle is valid, solvable, and how hard it is**. You bring the rules and the checker; the engine brings the loop.

Six games already run on it: Ice Push, Quick Math, Lights Out, Mini Sudoku 4×4, Ice Slide Maze and Word Ladders. Each one is one small Python module in `engine/qedrift/`:

| Game | Module | Checker does |
|---|---|---|
| Ice Push | `solver.py` + `rules.py` | push-based search; proves solvability, counts pushes and ice slides |
| Quick Math | `mathq.py` | exact arithmetic over fractions; measures operations, brackets, negatives |
| Lights Out | `lightsout.py` | GF(2) Gaussian elimination; minimum taps and where they are |
| Mini Sudoku 4×4 | `minisudoku.py` | backtracking; exactly one solution or rejected |
| Ice Slide Maze | `slidemaze.py` | BFS over slide stops; fewest slides |
| Word Ladders | `wordladder.py` | BFS over the word graph; shortest ladder |

## The contract

A game is a module with these names:

```python
LEVELS      = ["easy", "medium", "hard"]        # easiest first
SKILLS_FOR  = {"easy": (...), "medium": (...), "hard": (...)}   # what a plan can ask to practise
SYSTEM      = """..."""                         # tells the model your format; "reply with only a ``` block"
def request_text(difficulty, focus) -> str      # the user prompt, e.g. "Write a hard puzzle. Skill: corners."
def check(text_or_value) -> Check               # .valid, .error, .difficulty, .skills, .trivial, .features()
def answer_text(check) -> str                   # how a proven puzzle is written in an example / model reply
def score(text, difficulty, focus) -> (float, dict)   # 0 broken, 0.4 valid, +0.3 difficulty band, +0.2 skill, +0.1 not trivial
def sample_for(rng, difficulty, focus) -> Check | None  # checker-backed generator (training data + fallback)
```

`check` is the whole game. It must return `valid=False` with a short `error` for anything broken, and for a valid puzzle fill in `difficulty` (from your own measure, e.g. fewest moves), `skills` (from the proof), `trivial` and `features()` (the proof itself, returned to the player).

## How the engine uses it

```
player log ──► plan (easier / hold / harder + skill)          reader.py / games_engine.plan_game
                  │
                  ▼
      drafts in progressive batches (4 at a time, up to n)     games_engine.next_puzzle
      from the model; stop at the first proven on-target draft
                  │
                  ▼
      check() judges every draft: valid? difficulty? skill?    your module
                  │
                  ▼
      keep proven drafts that fit the plan, fill gaps with
      sample_for(), return the best one WITH its proof
```

Nothing reaches a player unless `check` proved it. The same `score` is used to pick the puzzle and to build training data. If every model call fails, the generator still fills the gap, so a request never comes back empty. A game maker who wants one specific level can call `next_puzzle("mygame", plan=Plan("hard", "skill", "reason", {}))` to skip the player reading, and `scripts/games_engine_eval.py` measures the product loop for every game × difficulty × skill.

## Steps to add a game

1. Copy the closest module (e.g. `slidemaze.py` for a grid game) to `engine/qedrift/mygame.py` and change `SYSTEM`, `request_text`, `check`, `score`, `sample_for`.
2. Register it: `GAMES["mygame"] = mygame` in `engine/qedrift/games_engine.py`. It is now on `POST /api/next {"game": "mygame", "log": {...}}`, `POST /api/check {"game": "mygame", "level": ...}` and `GET /api/games`.
3. Write tests: valid examples, broken examples, every (difficulty, skill) pair producible by `sample_for`.
4. Training data (checked by your checker, no model calls):
   `uv run python scripts/build_games_dataset.py 60 ../data/generated/mygame.jsonl`
   Mix it with the other games' rows and run one SFT job on Fireworks (free tier for GLM 5.3 Flash; see the cookbook). One model learns all games; the prompt's first line says which format.
5. Without training it already works: `next_puzzle` uses the base model for drafts and fills gaps from `sample_for`, so every puzzle is still proven.

## Options: let makers create variants of your game

A module can declare a small `CONFIG` and accept a `config` dict — then anyone can create a named, coloured variant of your game on **https://www.qedrift.xyz/#/create** (or with `POST /api/next {"game": "mygame", "config": {...}, "log": {...}}`). Lights Out has `{"size": 4 | 5 | 6}`, Ice Slide Maze has `{"size": "small" | "medium" | "large"}`, Quick Math has `{"max_number": 20 | 100 | 1000}`.

```python
CONFIG = {"size": {"label": "Board size", "options": [4, 5, 6], "default": 0}}

def request_text(difficulty, focus, config=None): ...   # mention the option in the prompt
def score(text, difficulty, focus, config=None): ...    # reject drafts that do not match the option
def sample_for(rng, difficulty, focus, tries=4000, config=None): ...  # generate within the option
```

`next_puzzle(game, config={...})` validates the options against `CONFIG` (unknown key or value → `ValueError` → HTTP 500 with the message), passes `config` to the functions that accept it, and returns it in the response. `GET /api/games` lists every game's `config` so the Create page can build the form automatically. `POST /api/next` also accepts `"n": 0` (generator only, instant, no model calls) and `"k"` (how many puzzles to return).

## Checking puzzles from your own code or terminal

```bash
curl -X POST https://www.qedrift.xyz/api/check -H 'Content-Type: application/json' \
  -d '{"game": "lights", "level": "1100\n1000\n0000\n0000"}'
# {"valid": true, "n": 4, "min_taps": 1, "taps": [[0,0]], "difficulty": "easy", "skills": ["corners", "edges"]}
```

`GET https://www.qedrift.xyz/api/games` lists every game with its levels, skills and formats.

## Honest limits

- The checker must be exact and fast (milliseconds to a few hundred ms). If your game has no checker, Qedrift cannot prove its puzzles.
- `sample_for` should cover every (difficulty, skill) pair, or that pair can only come from the model (and may miss).
- The trained model's single-draw aim is imperfect; the engine's selection loop (n drafts + checker) is what makes it reliable.
- Word Ladders is beta: the word list is 4,345 four-letter words from the system dictionary, so it accepts some uncommon words.
