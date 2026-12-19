<p align="center"><img src="web/logo-wordmark.svg" alt="Qedrift" width="380"></p>

<h1 align="center">Qedrift</h1>

<p align="center"><b>A level engine for turn-based puzzle games: a trained model drafts a puzzle for the player, a checker proves it is solvable, and the best proven fit is served.</b><br>
Eight playable games already run on it — and any game maker can put their own puzzle on it.</p>

<p align="center">
<a href="https://www.qedrift.xyz"><b>▶ Play the games</b></a> ·
<a href="https://www.qedrift.xyz/#/lab"><b>Engine Lab</b></a> ·
<a href="https://www.qedrift.xyz/#/create"><b>Make a variant</b></a> ·
<a href="https://docs.qedrift.xyz"><b>Docs</b></a> ·
<a href="https://www.qedrift.xyz/api/games"><b>API</b></a>
</p>

<p align="center"><img src="web/docs/img/engine-lab.jpg" alt="Qedrift Engine Lab: a live run showing drafts, verification, the selected puzzle and its proof" width="820"></p>
<p align="center"><sub><b>Engine Lab</b> (qedrift.xyz/#/lab) — a real run: 4 drafts, 4 proven, 1 selected, every proof check passed. Every number comes from a live API call.</sub></p>

---

## What is Qedrift? (in plain words)

Procedural levels have two old problems: they can be **impossible**, and they **ignore the person playing**. Qedrift fixes both.

**Qedrift is two things:**

1. **A live product** — eight puzzle games on https://www.qedrift.xyz (Ice Push, Quick Math, Lights Out, Mini Sudoku 4×4, Ice Slide Maze, Word Ladders, Mitosis Grid, Vialfall). Play any of them: the side panel shows what the engine read from your play, why it chose your next puzzle, and every draft its checker rejected.
2. **An engine for game makers** — the same loop behind all eight games, packaged so you can put your own puzzle game on it: you bring the rules and a **checker** (a function that can prove a puzzle solvable and measure its difficulty); Qedrift brings the adaptive loop, the proof, the API and the training recipe.

**How a level is made (the whole idea in five lines):**

```
your play log ──► Rune reads how you played ──► plan: easier / hold / harder + a skill to practise
                                                        │
                     trained level model drafts puzzles in small batches (stops at the first good one)
                                                        │
                     the game's checker judges every draft: valid? solvable? how hard? which skill?
                                                        │
                     best proven fit for the plan ──► puzzle + its full solution (the proof)
                     (if every draft fails, a checker-backed generator returns a proven puzzle)
```

- **Proof, not hope.** No puzzle reaches a player unless the checker found a full solution. The proof ships with the puzzle.
- **Made for the player.** [Rune](https://fireworks.ai) (Fireworks' decision model) turns the play log — undos, restarts, time, wrong answers, gave up — into probabilities (frustrated, about to quit) and the skill to practise. Plain facts catch "too easy".
- **A small model trained for the job.** The level designer is GLM 5.3 Flash fine-tuned on Fireworks, with the checker as the teacher.

### Try it in 30 seconds

| Click | What you see |
|---|---|
| [Play a game](https://www.qedrift.xyz) | Pick any of the eight games. After a puzzle the side panel shows the reading, the plan, the proof, and the drafts the checker rejected. |
| [Engine Lab](https://www.qedrift.xyz/#/lab) | Watch the loop run on a live request: presets of player logs → drafts → solver verification → selected puzzle + proof replay. |
| [Make a variant](https://www.qedrift.xyz/#/create) | Pick one of the engines, set its options (board size, maze size, number range), name it, pick a colour → a proven first puzzle, a play link and the API call. |
| [Docs](https://docs.qedrift.xyz) | How the engine works, how the models are trained, the datasets, the results and the Nexus usage. |

---

## The eight games on the engine

| Game | What you do | Checker (the proof) | Difficulty = | Skills it practises |
|---|---|---|---|---|
| **Ice Push** | push crates onto rings; crates slide on ice | push-based search with dead-corner pruning | pushes | ice slides · corners · pushing order |
| **Quick Math** | answer an arithmetic question | exact arithmetic over fractions (own parser) | operation points | adding/subtracting · times tables · order of operations · negative numbers |
| **Lights Out** | tap lights to turn them all off | GF(2) Gaussian elimination, minimum taps | minimum taps | corners · edges · centre |
| **Mini Sudoku 4×4** | fill 1–4 so every row, column and box fits | backtracking, exactly one solution | clues / gaps | empty corners · empty edges · empty centre |
| **Ice Slide Maze** | slide until a wall stops you, land on the exit | BFS over slide stops | fewest slides | long slides · sharp turns |
| **Word Ladders** *(beta)* | change one letter at a time, start word → end word | BFS over the word graph (4,345 words) | shortest ladder | vowel steps · end letters |
| **Mitosis Grid** | flip 1–2 cells, then the board runs Conway's Game of Life for 1–4 steps — match the target | exact: every flip set of size ≤ 2 is simulated (bitmask Life) | steps + minimum flips | growth · decay · corners · edges · centre |
| **Vialfall** *(new)* | pour glowing liquid between tubes — same colour or empty only; make every tube one colour | exact BFS over tube states, minimum moves | colours (3 / 4 / 5) | stacking · scattered · clean |

---

## Results (every answer checked by the game's checker)

**Headline — Ice Push, the same 50 requests:**

| Model | Solvable | On target | Avg reward | Time / level |
|---|---|---|---|---|
| Random generator (no AI) | 100% | **20%** | 0.77 | — |
| GLM 5.3 Flash (base) | 54% | 18% | 0.46 | 8.2 s |
| SFT v1 (2,400 examples) | 62% | 14% | 0.52 | 4.0 s |
| Combined SFT v2 (5,289 examples, all games) | 62% | 8% | 0.51 | 1.0 s |
| **Engine loop (progressive drafts → solver → pick best fit)** | **100%** | **92%** | **0.99** | **4.8 s** |

*On target* = solvable + difficulty inside the requested band + uses the requested skill + not trivial (reward 1.0). A single model draw is weak at aiming (8–18%); the **loop** is what makes the product reliable.

**Which fine-tune is best per game** (single draw per request on fixed request sets):

| Game | Base GLM (valid / on target) | Combined SFT v2 (valid / on target) | Dedicated games3-v1 (valid / on target) | Designer used |
|---|---|---|---|---|
| Quick Math (60 requests) | 77% / 38% | **100% / 85%** | — | combined-v2 |
| Word Ladders (240 requests) | 92% / 17% | **94% / 50%** | — | combined-v2 |
| Lights Out (240 requests) | **79% / 32%** | 29% / 4% | 26% / 18% | base GLM |
| Mini Sudoku 4×4 (240 requests) | 47% / 15% | 35% / 18% | **54% / 29%** | games3-v1 |
| Ice Slide Maze (240 requests) | **60% / 27%** | 42% / 2% | 48% / 12% | base GLM |

**The product loop on the four grid games** (90 requests — every game × difficulty × skill, 3 each):

| Game | On target | Chosen puzzle written by the model | Avg time / puzzle |
|---|---|---|---|
| Lights Out | 100% | 96% | 5.5 s |
| Mini Sudoku 4×4 | 100% | 93% | 1.3 s |
| Ice Slide Maze | 100% | 56% | 19.9 s |
| Word Ladders | 100% | 89% | 1.8 s |

Every puzzle a player receives is proven by the game's checker — **0 empty responses even when every model call fails** (the checker's generator returns a proven, on-target puzzle). Each game uses whichever designer model measured better: combined-v2 for math and Word Ladders, games3-v1 for Mini Sudoku, base GLM for Lights Out and Ice Slide Maze. **Mitosis Grid** (7th game) and **Vialfall** (8th, new) run on the engine loop with the base GLM for now — their drafts are mostly invalid, so the checker's generator fills.

**Variants — dedicated games4-v1 model** (trained on 1,445 generator-proven rows for 6×6 Lights Out and small/large mazes; 138 steps):

| Variant (product loop, 14 requests each) | On target | Model-made: base GLM → games4-v1 | Avg time: base → games4-v1 |
|---|---|---|---|
| Lights Out 6×6 | 100% | 72% → **78%** | 5.6 s → **1.5 s** |
| Ice Slide Maze small | 100% | 25% → **58%** | 31.4 s → **1.9 s** |
| Ice Slide Maze large | 100% | 0% → **75%** | 24.7 s → **1.9 s** |

Single draws on the same variants: Lights Out 6×6 **100% valid / 43% on target** (base 69% / 17%), maze small **61% / 19%** (base 6% / 0%), maze large **31% / 11%** (base 0% / 0%). The same model is worse than base on the default 5×5 Lights Out (24% / 10%) and default maze (48% / 12%) — so the engine uses games4-v1 **only** for those variant configs (`VARIANT_DESIGNERS` in `games_engine.py`), and base GLM everywhere else. A `mitosis-v1` fine-tune (640 rows) was also trained and measured: 5% valid / 2% on target single draw and ~0% model-made in the loop, so it is not deployed.

---

## For game makers: how to use the engine

**You bring:** rules + a **checker** (valid? difficulty? skills? the proof), a prompt that tells the model your puzzle format, and a checker-backed generator `sample_for` (training data + fallback). **Qedrift gives you:** the adaptive loop, the player reader, the proof panel, the API, the benchmarks and the training recipe.

### 1 · Call the API on the eight existing games

```bash
# what games exist: levels, skills, options, formats
curl https://www.qedrift.xyz/api/games

# next proven puzzle for a player — send what happened on the last one, or {} for the first
curl -X POST https://www.qedrift.xyz/api/next -H 'Content-Type: application/json' \
  -d '{"game": "lights", "log": {"difficulty": "easy", "skill": "corners", "solved": false, "gave_up": true, "seconds": 25, "moves": 4, "undos": 2}}'

# a variant (6×6 board), generator only — instant, proven, on target
curl -X POST https://www.qedrift.xyz/api/next -H 'Content-Type: application/json' \
  -d '{"game": "lights", "config": {"size": 6}, "n": 0}'

# prove any puzzle yourself
curl -X POST https://www.qedrift.xyz/api/check -H 'Content-Type: application/json' \
  -d '{"game": "lights", "level": "1100\n1000\n0000\n0000"}'
# {"valid": true, "n": 4, "min_taps": 1, "taps": [[0,0]], "difficulty": "easy", "skills": ["corners","edges"]}
```

`POST /api/next` returns `plan` (difficulty, skill, reason, reading), `puzzles` (each with `answer_text`, `features` = the proof, `source`: model or generator, `on_target`), `drafts` (every draft with the checker's verdict), `tally` and `seconds`. `POST /api/level` does the same for Ice Push; `POST /api/math` for Quick Math.

### 2 · Put your own game on the engine

A game is **one small Python module**. Copy the closest one, write the prompt, the checker and the generator, and register it — it is then on `/api/next`, `/api/check` and `/api/games` automatically.

```python
# engine/qedrift/mygame.py   (full contract: docs/ADD_YOUR_GAME.md)
LEVELS     = ["easy", "medium", "hard"]
SKILLS_FOR = {"easy": ("skill a", "skill b"), "medium": (...), "hard": (...)}
SYSTEM     = "You write MyGame puzzles. Reply with only the puzzle inside a ``` block."

def request_text(difficulty, focus): ...        # the prompt sent to the model
def check(text_or_value) -> Check: ...          # valid? difficulty? skills? trivial? features() = the proof
def score(text, difficulty, focus): ...         # 0 broken · 0.4 valid · +0.3 band · +0.2 skill · +0.1 not trivial
def sample_for(rng, difficulty, focus): ...     # checker-backed generator (training data + fallback)
def answer_text(check): ...                     # how a proven puzzle is written in examples

# engine/qedrift/games_engine.py
GAMES["mygame"] = mygame
```

That is the whole integration — the loop, player reading, API, proof panel and benchmarks work for it with no other changes. Full walkthrough: **[docs/ADD_YOUR_GAME.md](docs/ADD_YOUR_GAME.md)**.

### 3 · Train the designer model for your game (optional, but this is what makes it aim)

```bash
# 1. build training rows from your checker-backed generator (no model calls, every puzzle proven)
uv run python scripts/build_games_dataset.py 60 ../data/generated/mygame.jsonl
# 2. one SFT run on Fireworks (free tier for GLM 5.3 Flash) -> promote -> load on SMI
# 3. measure: single model draws, then the full product loop
uv run python scripts/games_eval.py 8 accounts/zax/models/<your-model>
uv run python scripts/games_engine_eval.py 3
```

Set `QD_GAME_DESIGNER` (or the per-game entry in `GAME_DESIGNERS`) to your model. What training buys, measured on Quick Math: single-draw **on target 38% → 85%** (base GLM → fine-tune). What the loop adds on top: **100% of served puzzles proven and on target** even when the model's drafts miss.

**Honest limits:** the engine needs a **checker** — an exact, fast function that proves a puzzle solvable and measures it (no checker, no proof). A single model draw is imperfect; the loop makes it reliable. Word Ladders is beta (accepts some uncommon words). *Make a variant* makes variants of the eight shipped games, not new rules — a new mechanic is a module. It is not a drop-in library for arbitrary games: the prompt, reward and generator are per game.

---

## Built with Fireworks & Nexus

- **Fireworks training** — GLM 5.3 Flash fine-tuned with serverless SFT on the free tier (LoRA rank 16): pilot 210 rows → SFT v1 2,400 → SFT v2 2,477 → **combined-v2 5,289 rows** (330 steps, 5h 48m, live for ice, math, Word Ladders) → **games3-v1 2,257 rows** (dedicated Lights Out / Sudoku / Maze model, 213 steps, live for Mini Sudoku) → **games4-v1 1,445 rows** (6×6 Lights Out + small/large maze variants, 138 steps, live for variants) → **mitosis-v1 640 rows** (trained, did not beat the generator fill, not deployed) → **qa-v1 75 rows** (Q&A assistant, trained, not deployed yet).
- **Fireworks Specialized Model Inference** — the fine-tuned adapters are served on SMI (pay per token, $0 idle). The live site calls them through an **Inference-user service account**.
- **Rune** — Fireworks' decision model reads every play log into probabilities.
- **Fireworks Nexus** — Qedrift was built with Claude Code routed through Nexus (`nexus claude`, Nexus Auto). Most of the work ran on Fireworks-hosted open models (deepseek-v4p1-flash, kimi-k3p1-pro, glm-5p3-flash), with Claude Opus 5.5 and a little Haiku 4.5 for a few hard parts. Nexus dashboard, Dec 15–19: **494.50M tokens across six models**, **$143 saved (93%)** vs Claude Opus 5.5 — see [docs.qedrift.xyz](https://docs.qedrift.xyz#nexus).
- RL/SFT loops from the [Fireworks Training Cookbook](https://github.com/fw-ai-external/cookbook) (Apache 2.0); `engine/rl/train_rl.py` adapts its DeepMath serverless GRPO example (free-tier RL stalled on the shared pool — SFT + selection is what shipped).
- Code written with AI assistance (Claude Code through Fireworks Nexus). The games, level formats and rules are original to this project.

---

## Run it locally

```bash
cp .env.example .env          # then put your Fireworks API key in .env (never commit it)
cd engine
uv sync
uv run pytest                 # 67 tests: checkers, solver, reader, reward, engine loop, variants
uv run python -m qedrift.server 8787
# open http://localhost:8787
node ../web/test_rules.mjs    # browser rules == Python rules
```

## Where things live

| Part | Where |
|---|---|
| Engine loop (ice) · generic loop (every other game) | `engine/qedrift/engine.py` · `engine/qedrift/games_engine.py` |
| Player reader (Rune + facts) · reward | `engine/qedrift/reader.py` · `engine/qedrift/reward.py` |
| Game checkers + generators | `lightsout.py` · `minisudoku.py` · `slidemaze.py` · `wordladder.py` · `mitosis.py` · `vialfall.py` · `mathq.py` · `rules.py` + `solver.py` (ice) |
| Training data builders · benchmarks | `engine/scripts/build_*.py` · `scoreboard.py`, `engine_eval.py`, `games_eval.py`, `games_engine_eval.py` |
| API (Vercel functions) | `api/level.py`, `api/check.py`, `api/math.py`, `api/next.py`, `api/games.py` |
| Web app | `web/index.html`, `game.js`, `games.js`, `vialfall.js`, `math.js`, `lab.js`, `create.js`, `home.js`, `style.css` |
| Docs site | `web/docs/` → https://docs.qedrift.xyz |
| Logo | `web/logo.svg`, `web/logo-wordmark.svg` |

## Roadmap (not built yet — full version on [docs.qedrift.xyz](https://docs.qedrift.xyz#roadmap))

**Next — weeks**

- **Q&A assistant live** — a chat endpoint that answers questions about the engine, training and the puzzle-game landscape using `qedrift-qa-v1` (trained on 75 curated Q&A rows; needs an SMI slot, an endpoint + chat box).
- **Mitosis Grid designer model** — build a generator-proven dataset for the 7th game and run a free SFT (`qedrift-mitosis-v1`); today base GLM drafts are mostly invalid and the generator fills.
- **Vialfall designer model** — same recipe for the 8th game (liquid pouring): dataset builder + free SFT.
- **More per-game designer models** — train one model per game (recipe: `scripts/build_games_dataset.py` + one SFT run); so far only Mini Sudoku has a dedicated model that beats the base.
- **Player feedback round** — put real players on the eight games and tune difficulty bands + the Rune plan from what they say.
- **Hosted API keys & quotas** — API keys, per-key rate limits and usage counts for game makers (today: a small in-memory demo limit).

**Later — months**

- **No-code rule builder** — compose a new checker from blocks (grid, win condition, piece moves) so a brand-new mechanic can be made in the browser without Python.
- **AI-assisted checker draft** — an AI writes the checker + generator for a described game; a human reviews it and a test suite (known solutions, known unsolvable cases) must pass before the engine trusts it.
- **More templates** — Nonograms, Sokoban, Klotski, KenKen, Wordle-style, chess tactics: one module each on the same contract.
- **RL on the solver reward** — free-tier GRPO stalled on the shared pool; a paid-tier run is the next experiment.
- **Player profiles** — remember a player across sessions instead of only the last play log.

## Author

Built by **[@zaxcoraider](https://github.com/zaxcoraider)** — more projects on [my GitHub profile](https://github.com/zaxcoraider?tab=repositories).
Repo: [github.com/zaxcoraider/qedrift](https://github.com/zaxcoraider/qedrift) · Live: [www.qedrift.xyz](https://www.qedrift.xyz) · Docs: [docs.qedrift.xyz](https://docs.qedrift.xyz)

## License

MIT — see [LICENSE](LICENSE).
