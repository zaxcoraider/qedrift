<p align="center"><img src="web/logo-wordmark.svg" alt="Qedrift" width="380"></p>

<h1 align="center">Qedrift</h1>

<p align="center"><b>An engine that invents puzzle levels made for each player — and proves every one is solvable before they play.</b><br>
Six games already run on it. You bring the rules and a checker; Qedrift brings the adaptive loop, the proof and the training recipe.</p>

<p align="center">
<a href="https://www.qedrift.xyz"><b>▶ Play live</b></a> ·
<a href="https://www.qedrift.xyz/#/lab"><b>Engine Lab</b></a> (watch the loop on a real request) ·
<a href="https://docs.qedrift.xyz"><b>Docs</b></a> ·
<a href="docs/ADD_YOUR_GAME.md"><b>Add your game</b></a> ·
<a href="https://www.qedrift.xyz/api/games"><b>API</b></a>
</p>

---

## What is Qedrift?

Procedural levels have two old problems: they can be **impossible**, and they **ignore the person playing**.
Qedrift fixes both in one loop:

```
play log ──► Rune reads the player ──► plan (easier / hold / harder + skill to practise)
                                         │
                                         ▼
              trained level model drafts puzzles in small batches
              (stops as soon as one proven puzzle fits the plan)
                                         │
                                         ▼
              the game's checker judges every draft
              valid? solvable? how hard? which skill?  ──► keeps only proven ones
                                         │
                                         ▼
              best fit for the plan ──► puzzle + its proof (the full solution)
              (if every draft fails, the checker-backed generator fills the gap)
```

- **Proof, not hope.** A puzzle only reaches the player after the game's checker has found a full solution. The proof ships with the puzzle.
- **Made for the player.** [Rune](https://fireworks.ai) (Fireworks' decision model) reads the play log — undos, restarts, time, wrong answers, gave up — and returns probabilities: frustrated, about to quit. Plain facts catch "too easy". The plan steps difficulty up or down and picks a skill to practise.
- **A small model trained for the job.** The level designer is GLM 5.3 Flash fine-tuned on Fireworks with the checker as the teacher (reward = valid + solvable + right difficulty + right skill).

**Try it in 30 seconds:** open https://www.qedrift.xyz, pick any of the six games, and watch the side panel show what the engine read, why it chose the next puzzle, and every draft the checker rejected.

**Make a variant in 30 seconds:** open https://www.qedrift.xyz/#/create — pick one of our puzzle engines (Lights Out, Ice Slide Maze, Quick Math, Mini Sudoku, Word Ladders), set its options (board size, maze size, number range), name it and pick a colour. The engine proves the first puzzle, gives you a play link that carries the whole variant, and shows the API call your app can use. No account, no database. **Honest boundary:** that page makes *variants* of the six games we ship (same rules, your options/name/colour); a brand-new mechanic is one Python module — see *Bring your own game* on the same page and [docs/ADD_YOUR_GAME.md](docs/ADD_YOUR_GAME.md).

---

## The engine: what it is and how a game maker uses it

### What the engine gives you

| Piece | File | What it does |
|---|---|---|
| The loop | `engine/qedrift/engine.py` (Ice Push) and `engine/qedrift/games_engine.py` (every other game) | read the player → plan → draft → prove → pick → fall back to a generator |
| The player reader | `engine/qedrift/reader.py`, `games_engine.plan_game` | Rune + plain facts → easier / hold / harder + skill to practise |
| The training recipe | `engine/scripts/build_games_dataset.py`, Fireworks SFT | checker-proven puzzles → fine-tuned designer model |
| The HTTP API | `api/*.py`, `engine/qedrift/server.py` | one endpoint per job, works for every registered game |
| Benchmarks | `engine/scripts/scoreboard.py`, `engine/scripts/engine_eval.py`, `engine/scripts/games_eval.py`, `engine/scripts/games_engine_eval.py` | measure a single model draw and the full product loop |

### What you bring

1. **Rules and a checker** — a function that takes a draft and returns `valid`, `error`, `difficulty`, `skills`, `trivial` and `features()` (the proof: solution, minimum moves, etc.).
2. **A prompt** that tells the model your puzzle format (plus a few example puzzles).
3. **A checker-backed generator** `sample_for(rng, difficulty, focus)` — used for training data and as the fallback when the model's drafts miss.
4. *(Optional)* one SFT run on Fireworks (the free tier works) so the designer model is trained for your game.

### Three ways to use it

#### 1. Call the API on the six games that already exist

```bash
# what games exist, with their levels, skills and formats
curl https://www.qedrift.xyz/api/games

# next proven puzzle for a player — send what happened on the last one, or {} for the first
curl -X POST https://www.qedrift.xyz/api/next -H 'Content-Type: application/json' \
  -d '{"game": "lights", "log": {"difficulty": "easy", "skill": "corners", "solved": false, "gave_up": true, "seconds": 25, "moves": 4, "undos": 2}}'

# a variant of a game, generator only (instant, proven, on target)
curl -X POST https://www.qedrift.xyz/api/next -H 'Content-Type: application/json' \
  -d '{"game": "lights", "config": {"size": 6}, "n": 0}'

# prove any puzzle yourself
curl -X POST https://www.qedrift.xyz/api/check -H 'Content-Type: application/json' \
  -d '{"game": "lights", "level": "1100\n1000\n0000\n0000"}'
# {"valid": true, "n": 4, "min_taps": 1, "taps": [[0,0]], "difficulty": "easy", "skills": ["corners","edges"]}
```

`POST /api/next` answers with `plan` (difficulty, skill, reason, reading), `puzzles` (each with `answer_text`, `features` = the proof, `source`: model or generator, `on_target`), `drafts` (every draft with the checker's verdict), `tally` and `seconds`. `POST /api/level` is the same for the ice puzzle; `POST /api/math` for Quick Math.

#### 2. Put your own game on the engine

A game is **one small Python module**. Copy the closest one, rename the prompts, write the checker and the generator, and register it — it is then on `/api/next`, `/api/check` and `/api/games` automatically.

```python
# engine/qedrift/mygame.py  (see docs/ADD_YOUR_GAME.md for the full contract)
LEVELS     = ["easy", "medium", "hard"]
SKILLS_FOR = {"easy": ("skill a", "skill b"), "medium": (...), "hard": (...)}
SYSTEM     = "You write MyGame puzzles. Reply with only the puzzle inside a ``` block."

def request_text(difficulty, focus): ...        # the prompt sent to the model
def check(text_or_value) -> Check: ...          # valid? difficulty? skills? trivial? features() = the proof
def score(text, difficulty, focus): ...         # 0 broken · 0.4 valid · +0.3 band · +0.2 skill · +0.1 not trivial
def sample_for(rng, difficulty, focus): ...     # checker-backed generator (training data + fallback)
def answer_text(check): ...                     # how a proven puzzle is written in examples
```

```python
# engine/qedrift/games_engine.py
GAMES["mygame"] = mygame
```

That is the whole integration. The engine loop, the player reading, the API, the proof panel and the benchmarks work for it with no other changes. Full walkthrough: **[docs/ADD_YOUR_GAME.md](docs/ADD_YOUR_GAME.md)**.

#### 3. Train the designer model for your game (optional, but this is what makes it aim)

```bash
# 1. build training rows from your checker-backed generator (no model calls, every puzzle proven)
uv run python scripts/build_games_dataset.py 60 ../data/generated/mygame.jsonl

# 2. one SFT run on Fireworks (free tier for GLM 5.3 Flash; see the Fireworks Training Cookbook)
#    -> promote -> load the adapter on Specialized Model Inference

# 3. measure: single model draws, then the full product loop
uv run python scripts/games_eval.py 8 accounts/zax/models/<your-model>
uv run python scripts/games_engine_eval.py 3
```

Set `QD_GAME_DESIGNER` (or the per-game entry in `GAME_DESIGNERS` in `games_engine.py`) to your model. What the training buys you, measured on Quick Math: single-draw **on target 38% → 85%** (base GLM → fine-tune). What the engine loop adds on top: **100% of served puzzles proven and on target** even when the model's drafts miss.

### Honest limits

- The engine needs a **checker** — an exact, fast function that can prove a puzzle solvable and measure it. No checker, no proof.
- The model's single-draw aim is imperfect (8–50% on target per game). The **loop** is what makes it reliable, not the model alone.
- Word Ladders is beta: the word list is 4,345 four-letter words from the system dictionary, so it accepts some uncommon words.
- It is not a drop-in library for arbitrary games: the prompt, reward and fallback generator are per game (that is the module you write).

---

## The games

| Game | What you do | Checker (proof) | Difficulty = | Skills |
|---|---|---|---|---|
| **Ice Push** | push crates onto rings; crates slide on ice | push-based search, dead-corner pruning | pushes | ice slides · keeping crates out of corners · pushing crates in the right order |
| **Quick Math** | answer an arithmetic question | exact arithmetic over fractions | operation points | adding and subtracting · times tables · order of operations · negative numbers |
| **Lights Out** | tap lights to turn them all off | GF(2) Gaussian elimination, minimum taps | minimum taps | corners · edges · centre |
| **Mini Sudoku 4×4** | fill 1–4 so every row, column and box fits | backtracking, unique solution | clues / gaps | empty corners · empty edges · empty centre |
| **Ice Slide Maze** | slide until a wall stops you, land on the exit | BFS over slide stops | fewest slides | long slides · sharp turns |
| **Word Ladders** | change one letter at a time from start to end | BFS over the word graph | shortest ladder | vowel steps · end letters |

Every game has its own screen at https://www.qedrift.xyz — Ice Push, Quick Math, Lights Out, Mini Sudoku 4×4, Ice Slide Maze, Word Ladders.

---

## Results so far

### Ice Push — same 50 requests, every answer checked by the solver

| Model | Solvable | On target | Avg reward | Time / level | Tokens / level |
|---|---|---|---|---|---|
| Random generator (no AI) | 100% | **20%** | 0.77 | — | — |
| GLM 5.3 Flash (base, thinking) | 54% | 18% | 0.46 | 8.2 s | ~1,260 |
| Pilot fine-tune (200 examples) | 30% | 4% | 0.27 | 2.5 s | ~32 |
| SFT v1 (2,400 examples) | **62%** | 14% | 0.52 | 4.0 s (median 1.0 s) | ~32 |
| SFT v2 (+388 solver-filtered examples) | 56% | 14% | 0.49 | 1.0 s | ~33 |
| Combined SFT v2 (one model: 5,289 examples, all games + math) | 62% | 8% | 0.51 | 1.0 s | ~31 |
| **Engine loop (combined SFT v2, progressive drafts → solver → pick best fit)** | **100%** | **92%** | **0.99** | **4.8 s** | ~260 |

*On target* = solvable + difficulty inside the requested band + uses the requested skill + not trivial (reward 1.0).

How to read this: a single draw from any model is still weak at aiming (8–18% on target). The product does not use a single draw — it asks for drafts in progressive batches, the solver throws away the broken and unsolvable ones, and the engine picks the proven draft that best fits the plan. That loop reaches **100% solvable / 92% on target** on the same 50 requests, against 20% for the random generator.

The pilot is honest evidence of the problem: copying examples teaches the *look* of a level, not whether it can be solved — which is why the engine's selection and the training reward both use the solver as the judge.

### One trained model for every game (combined SFT v2)

One fine-tune trained on all games at once (ice 2,788 rows, math 981, lights 530, maze 360, ladder 360, sudoku 270) — single draw per request on fixed request sets:

| Game | Base GLM 5.3 Flash (valid / on target) | Combined SFT v2 (valid / on target) | Default designer |
|---|---|---|---|
| Quick Math (60 requests) | 77% / 38% (reward 0.71) | **100% / 85%** (reward 0.98) | combined SFT v2 |
| Word Ladders (240 requests) | 92% / 17% (reward 0.76) | **94% / 50%** (reward 0.87) | combined SFT v2 |
| Lights Out (240 requests) | **79% / 32%** (reward 0.70) | 29% / 4% (reward 0.24) | base GLM |
| Mini Sudoku 4×4 (240 requests) | **47% / 15%** (reward 0.42) | 35% / 18% (reward 0.32) | base GLM |
| Ice Slide Maze (240 requests) | **60% / 27%** (reward 0.54) | 42% / 2% (reward 0.29) | base GLM |

Honest read: the combined model is a big win on math and Word Ladders and matches SFT v1 on ice, but training on all games at once made it *worse* at Lights Out, Mini Sudoku and Ice Slide Maze. So each game uses whichever model measured better, and the checker + generator fill the gaps either way. `QD_GAME_DESIGNER` overrides all four newer games at once.

### The product loop on the four newer games

`scripts/games_engine_eval.py` — 90 requests: every game × difficulty × skill, 3 each; progressive batches of 4 drafts, stop at the first proven on-target draft, checker generator fills any gap:

| Game | On target | Chosen puzzle written by the model | Avg time / puzzle |
|---|---|---|---|
| Lights Out | 100% | 85% | 5.5 s |
| Mini Sudoku 4×4 | 100% | 81% | 13.0 s |
| Ice Slide Maze | 100% | 56% | 21.2 s |
| Word Ladders | 100% | 67% | 1.6 s |

Every puzzle the player receives is proven by the game's checker — 0 empty responses even when every model call fails (the checker's generator still returns a proven, on-target puzzle).

---

## Run it locally

```bash
cp .env.example .env          # then put your Fireworks API key in .env (never commit it)
cd engine
uv sync
uv run pytest                 # checkers, solver, reader, reward, engine loop
uv run python -m qedrift.server 8787
# open http://localhost:8787
node ../web/test_rules.mjs    # browser rules == Python rules
```

## How it's built

| Part | Where |
|---|---|
| Rules (single source of truth) | `engine/qedrift/rules.py` — the browser copy `web/rules.js` is checked against it on 6 proofs + 300 random games |
| Solver (push-based search, dead-corner pruning) | `engine/qedrift/solver.py` |
| Player reader (Rune + facts) | `engine/qedrift/reader.py` |
| Engine loop (drafts → solver → pick) | `engine/qedrift/engine.py` (ice) · `engine/qedrift/games_engine.py` (all other games) |
| Game checkers + generators | `lightsout.py` · `minisudoku.py` · `slidemaze.py` · `wordladder.py` · `mathq.py` |
| RL reward (solver as teacher) | `engine/qedrift/reward.py`, training script `engine/rl/train_rl.py` |
| Training data (checker-proven puzzles) | `engine/scripts/build_dataset.py`, `build_games_dataset.py`, `build_games3_dataset.py` |
| Web screens | `web/index.html`, `web/games.js`, `web/math.js`, `web/game.js`, `web/lab.js`, `web/home.js` |
| API (Vercel functions) | `api/level.py`, `api/check.py`, `api/math.py`, `api/next.py`, `api/games.py` |
| Logo | `web/logo.svg`, `web/logo-wordmark.svg` |

## Built with

- [Fireworks AI](https://fireworks.ai): serverless training (free tier) for GLM 5.3 Flash, Specialized Model Inference for the fine-tuned adapters, Rune for reading players.
- RL and SFT loops from the [Fireworks Training Cookbook](https://github.com/fw-ai-external/cookbook) (Apache 2.0); `engine/rl/train_rl.py` adapts its DeepMath serverless GRPO example.
- Code written with AI assistance (Claude Code routed through Fireworks Nexus).
- The games, level formats and rules here are original to this project.

## Author

Built by **[@zaxcoraider](https://github.com/zaxcoraider)** — more projects on [my GitHub profile](https://github.com/zaxcoraider?tab=repositories).
Repo: [github.com/zaxcoraider/qedrift](https://github.com/zaxcoraider/qedrift) · Live: [www.qedrift.xyz](https://www.qedrift.xyz)

## Roadmap (not built yet)

- **No-code rule builder** — let a maker compose a new checker from blocks (grid, win condition, piece moves) so a brand-new mechanic can be created in the browser without writing Python.
- **AI-assisted checker draft** — an AI writes the checker + generator for a described game; a human reviews it, and a test suite (known solutions, known unsolvable cases) must pass before the engine will trust it. Until then, every game's checker is hand-written and tested.
- **More templates** — Nonograms, Sokoban, Klotski, KenKen, Wordle-style, chess tactics: each is one module on the same contract.
- **RL on the solver reward** — SFT + selection got the loop to 92% on target for Ice Push; free-tier GRPO stalled on the shared pool, so a paid-tier run is the next experiment.
- **Per-game designer models** — the combined SFT model won on math and Word Ladders; a dedicated Lights Out / Sudoku / Maze model is training now.

## License

MIT — see [LICENSE](LICENSE).
