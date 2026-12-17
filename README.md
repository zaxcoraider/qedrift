<p align="center"><img src="web/logo-wordmark.svg" alt="Qedrift" width="380"></p>

# Qedrift

**An engine that invents puzzle levels made for each player — and proves every one is solvable before they play.**
Plus a box-pushing game on ice that runs on it.

**Play it live:** https://www.qedrift.xyz — **Engine Lab** (watch the loop on a real request): https://www.qedrift.xyz/#/lab — API: `POST /api/level` and `/api/check`.

Procedural levels have two old problems: they can be impossible, and they ignore the person playing.
Qedrift fixes both in one loop:

```
play log ──► Rune reads the player ──► plan (easier / same / harder + skill to practise)
                                         │
                                         ▼
              trained level model writes 8 drafts in parallel
                                         │
                                         ▼
              solver checks every draft ──► keeps only proven-solvable ones
                                         │
                                         ▼
              best fit for the plan ──► level + full solution (the proof)
```

- **Proof, not hope.** A level only reaches the player after a search-based solver has found a full solution. The solution ships with the level.
- **Made for the player.** [Rune](https://fireworks.ai) (Fireworks' decision model) reads the play log — undos, restarts, crates slid on ice, crates jammed in corners, pauses — and returns probabilities: frustrated, about to quit, what they're struggling with. Plain facts catch "too easy".
- **A small model trained for the job.** The level designer is GLM 5.3 Flash fine-tuned on Fireworks, with the solver as the teacher (reward = solvable + right difficulty + uses the requested skill).

## The game

Push every crate onto a ring. Crates **slide on ice** until a wall or another crate stops them. You don't slide.
Arrows / WASD to move, `Z` undo, `R` restart, **Skip** if a level is too hard, **Show proof** to watch the solver's solution.
The side panel shows what the engine read, why it chose the next level, and the drafts the solver rejected.

## For game makers: the API

**Six games run on one engine:** Ice Push, Quick Math, Lights Out, Mini Sudoku 4×4, Ice Slide Maze and Word Ladders (beta). `GET /api/games` lists them with levels, skills and formats. Want your own game on it? See [docs/ADD_YOUR_GAME.md](docs/ADD_YOUR_GAME.md) — you bring rules + a checker, the engine brings the loop and the training recipe.

Any game, one endpoint: `POST /api/next` with `{"game": "lights" | "sudoku" | "maze" | "ladder", "log": {...}}` (or `{}` for the first puzzle) returns the next puzzle with its checker proof. `POST /api/check` with `{"game": ..., "level": ...}` checks any puzzle. The ice puzzle keeps its own endpoint:

One endpoint gives you the next level for a player. Send what happened on the last level:

```bash
curl -X POST https://www.qedrift.xyz/api/level -H 'Content-Type: application/json' -d '{
  "log": {"difficulty": "medium", "par_moves": 18, "moves": 61, "seconds": 142,
          "undos": 14, "undos_after_slide": 6, "restarts": 3, "dead_corners": 2,
          "solved": false, "gave_up": true,
          "recent": ["push right (crate slid 2 on ice)", "undo", "undo", "restart"]}
}'
```

Response (shortened):

```json
{
  "level": ["#######", "#o....#", "#.PB.##", "#....##", "#######"],
  "proof": {"moves": "ulll...", "pushes": 3},
  "plan": {"difficulty": "easy", "focus": "ice slides", "reason": "struggling: step down, practise ice slides",
           "reading": {"frustrated": 0.92, "about_to_quit": 0.47, "trouble": "ice"}},
  "source": "trained-model",
  "tally": {"solvable": 5, "unsolvable": 1, "invalid": 2},
  "drafts": [ ... all 8 drafts with the solver's verdict ... ]
}
```

Send `{}` for a player's first level. Already have your own levels? Check them with the same solver:

```bash
curl -X POST https://www.qedrift.xyz/api/check -d '{"level": ["#######", "#.PB~o#", "#######"]}'
# {"valid": true, "status": "solved", "proof": {"moves": "r", "pushes": 1}, "features": {...}}
```

Level format: `#` wall · `.` floor · `~` ice · `o` target · `P` player · `B` crate · `*` crate on target · `+` player on target · `p`/`b` player/crate on ice.

## Use it for your own puzzle game

The ice puzzle is game #1. The same loop works for any turn-based puzzle where a **checker** can say "this level is valid and solvable, here is the solution". You bring the rules; Qedrift brings the loop.

**You provide:**
1. A level format and a checker (a function that takes a draft and returns `valid`, `solvable`, a solution, and a few facts such as minimum moves and which mechanics the solution uses). In this repo that is `engine/qedrift/rules.py` + `solver.py`.
2. A short prompt that tells the model the level format, plus 1–3 example levels.
3. One training run on Fireworks (free tier works) with the reward from `engine/qedrift/reward.py`, re-written for your checker.

**Qedrift gives you:**
- The engine loop (`engine/qedrift/engine.py`): ask the model for N drafts in parallel → check each one → keep only proven ones → pick the best fit for the plan → fall back to a generator if all drafts fail.
- The player reader (`engine/qedrift/reader.py`): Rune plus plain log facts → easier / same / harder + a skill to practise. The log fields are generic (undos, restarts, time, solved, gave up, recent actions).
- The training recipe: **checker = teacher**. Reward = valid + solvable + right difficulty band + uses the requested skill. The pilot result below shows why this matters: supervised copying alone teaches the look of a level, not solvability.
- A small HTTP API (`/api/level`, `/api/check`) and a scoring script (`engine/scripts/scoreboard.py`) to compare your model against the base model and a random generator.

**What it does not do yet:** it is not a drop-in library for arbitrary games. The prompt, reward and fallback generator are written for the ice puzzle and need adapting; only the ice puzzle has been trained and measured end to end.

## Run it

```bash
cp .env.example .env          # then put your Fireworks API key in .env (never commit it)
cd engine
uv sync
uv run pytest                 # rules, solver, reader, reward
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
| Engine loop (drafts → solver → pick) | `engine/qedrift/engine.py` |
| RL reward (solver as teacher) | `engine/qedrift/reward.py`, training script `engine/rl/train_rl.py` |
| Training data (solver-proven levels) | `engine/qedrift/generate.py`, `engine/scripts/build_dataset.py` |

## Results so far

Same 50 requests, every answer checked by the solver:

| Model | Solvable | On target | Avg reward | Time / level | Tokens / level |
|---|---|---|---|---|---|
| Random generator (no AI) | 100% | **20%** | 0.77 | — | — |
| GLM 5.3 Flash (base, thinking) | 54% | 18% | 0.46 | 8.2 s | ~1,260 |
| Pilot fine-tune (200 examples) | 30% | 4% | 0.27 | 2.5 s | ~32 |
| SFT v1 (2,400 examples) | **62%** | 14% | 0.52 | 4.0 s (median 1.0 s) | ~32 |
| SFT v2 (+388 solver-filtered examples) | 56% | 14% | 0.49 | 1.0 s | ~33 |
| Combined SFT v2 (one model: 5,289 examples, all 6 games + math) | 62% | 8% | 0.51 | 1.0 s | ~31 |
| **Engine loop (combined SFT v2, progressive drafts → solver → pick best fit)** | **100%** | **92%** | **0.99** | **4.8 s** | ~260 |

*On target* = solvable + difficulty inside the requested band + uses the requested skill + not trivial (reward 1.0).

How to read this: a single draw from any model is still weak at aiming (8–18% on target). The product does not use a single draw — it asks for drafts in parallel, the solver throws away the broken and unsolvable ones, and the engine picks the proven draft that best fits the plan. That loop is what reaches **100% solvable / 92% on target** on the same 50 requests, against 20% for the random generator. SFT v2 (trained with rejection-sampled on-target levels) did not beat v1, so v1 stayed the ice designer until the combined run. Free-tier RL was attempted and stalled on the shared pool (constant 500/429); the rejection-sampling data was the working alternative.

### One trained model for every game (combined SFT v2)

One fine-tune trained on all games at once (ice 2,788 rows, math 981, lights 530, maze 360, ladder 360, sudoku 270) — measured on the same fixed requests, single draw per request unless noted:

| Game | Base GLM 5.3 Flash (valid / on target) | Combined SFT v2 (valid / on target) | Default designer |
|---|---|---|---|
| Quick Math (60 requests) | 77% / 38% (reward 0.71) | **100% / 85%** (reward 0.98) | combined SFT v2 |
| Word Ladders (240 requests) | 92% / 17% (reward 0.76) | **94% / 50%** (reward 0.87) | combined SFT v2 |
| Lights Out (240 requests) | **79% / 32%** (reward 0.70) | 29% / 4% (reward 0.24) | base GLM |
| Mini Sudoku 4×4 (240 requests) | **47% / 15%** (reward 0.42) | 35% / 18% (reward 0.32) | base GLM |
| Ice Slide Maze (240 requests) | **60% / 27%** (reward 0.54) | 42% / 2% (reward 0.29) | base GLM |

Honest read: the combined model is a big win on math and Word Ladders and matches SFT v1 on ice, but training on all games at once made it *worse* at Lights Out, Mini Sudoku and Ice Slide Maze (the base model already handles those better). So each game uses whichever model measured better, and the engine's checker + generator fill the gaps either way. `QD_GAME_DESIGNER` overrides all four new games at once.

**The product loop on the four newer games** (`scripts/games_engine_eval.py`, 90 requests: every game × difficulty × skill, 3 each; progressive batches of 4 drafts, stop at the first proven on-target draft, checker generator fills any gap):

| Game | On target | Chosen puzzle written by the model | Avg time / puzzle |
|---|---|---|---|
| Lights Out | 100% | 85% | 5.5 s |
| Mini Sudoku 4×4 | 100% | 81% | 13.0 s |
| Ice Slide Maze | 100% | 56% | 21.2 s |
| Word Ladders | 100% | 67% | 1.6 s |

Every puzzle the player receives is proven by the game's checker — 0 empty responses even when every model call fails (the checker's generator still returns a proven, on-target puzzle). The slow averages are the base thinking model on the three games that are not fine-tuned yet.

With 8 drafts per request the engine still returns a proven level every time (and falls back to the solver-backed generator if all 8 fail).
The pilot is honest evidence of the problem: copying examples teaches the *look* of a level, not whether it can be solved — which is why the engine's selection and the training reward both use the solver as the judge.

## Built with

- [Fireworks AI](https://fireworks.ai): serverless training (free tier) for GLM 5.3 Flash, Specialized Model Inference for the fine-tuned adapter, Rune for reading players.
- RL and SFT loops from the [Fireworks Training Cookbook](https://github.com/fw-ai-external/cookbook) (Apache 2.0); `engine/rl/train_rl.py` adapts its DeepMath serverless GRPO example.
- Code written with AI assistance (Claude Code routed through Fireworks Nexus).
- The puzzle is box-pushing with an ice twist; the level format and rules here are original to this project.

## License

MIT — see [LICENSE](LICENSE).
