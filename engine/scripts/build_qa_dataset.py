"""Training rows for a Qedrift Q&A assistant: questions about the engine, the
six games, how the designer models are trained, the results, Nexus usage and
the puzzle-game landscape (with the estimates labelled as estimates).

This is a SEPARATE adapter (qedrift-qa-v1), never mixed into the puzzle
designer models: the designer must only output puzzle text in ``` blocks.

Usage: uv run python scripts/build_qa_dataset.py OUT.jsonl
"""
import json
import random
import sys
from pathlib import Path

OUT = Path(sys.argv[1]) if len(sys.argv) > 1 else Path("../data/generated/qa-v1.jsonl")
rng = random.Random(0)

SYSTEM = ("You are Qedrift's assistant. Answer in plain, simple words, briefly and honestly. "
          "If a number is an estimate, say it is an estimate. Never invent numbers, users or results.")

PAIRS = [
    (["What is Qedrift?", "Explain Qedrift in one sentence.", "What does Qedrift do?", "What is Qedrift in simple words?"],
     "Qedrift is a level engine for turn-based puzzle games. A trained model drafts puzzles, the game's checker proves each one is solvable, a player reader picks the plan, and the best proven puzzle for that player is served."),
    (["What is the one promise of Qedrift?", "What does Qedrift guarantee about its puzzles?"],
     "Every puzzle reaches the player only after a checker has found a full solution. The proof ships with the puzzle. If every model draft fails, the checker-backed generator fills the gap, so a request never comes back without a proven puzzle."),
    (["How does Qedrift work?", "Explain the Qedrift loop.", "What happens when a player finishes a puzzle?"],
     "The play log goes to Rune, Fireworks' decision model, which reads whether the player is frustrated or about to quit and what they struggle with. The engine makes a plan: easier, hold or harder, plus a skill to practise. The model drafts puzzles in small batches, the checker proves each one, and the best fit for the plan wins, with its proof. Drafting stops as soon as one proven draft hits the plan."),
    (["Which games run on Qedrift?", "What games does Qedrift have?", "List the games on the Qedrift engine."],
     "Six games run on the engine: Ice Push, Quick Math, Lights Out, Mini Sudoku 4x4, Ice Slide Maze and Word Ladders (beta)."),
    (["What is Ice Push?", "Describe Ice Push."],
     "Ice Push is a box-pushing puzzle on ice. Push crates onto rings; crates slide on ice until a wall or another crate stops them. A push-based solver with dead-corner pruning proves every level and counts pushes."),
    (["What is Quick Math?", "How does Quick Math work?"],
     "Quick Math is rounds of five mental-math questions. A checker parses each expression with its own parser over exact fractions, computes the answer and measures difficulty by operation points. The next round is aimed at how fast and how accurately the player just played."),
    (["What is Lights Out on Qedrift?", "How does the Lights Out checker work?"],
     "Lights Out is a grid of 0 and 1 lights; tapping a cell flips it and its orthogonal neighbours. The goal is all lights off. The checker uses GF(2) Gaussian elimination to find the minimum number of taps. Difficulty is the minimum taps."),
    (["How does Mini Sudoku 4x4 work?", "What checks the Mini Sudoku puzzles?"],
     "Mini Sudoku 4x4 is a 4x4 grid with the digits 1 to 4. The checker uses backtracking and accepts a puzzle only if it has exactly one solution."),
    (["What is Ice Slide Maze?", "How is Ice Slide Maze checked?"],
     "Ice Slide Maze is a grid where the player slides in a direction until a wall stops them and wins by stopping on the exit. The checker is a breadth-first search over slide stops and returns the fewest-slide route."),
    (["What is Word Ladders?", "How does Word Ladders work?"],
     "Word Ladders (beta) turns a start word into an end word by changing one letter at a time; every word must be a real four-letter word. The checker is a breadth-first search over a 4,345-word dictionary and returns the shortest ladder. The generator only uses a curated list of common words."),
    (["How many puzzle games are there in the world?", "How many puzzle games exist?", "What is the number of puzzle games in the world?"],
     "There is no exact number. On Steam about 26,600 to 28,100 games carried the Puzzle tag in 2025, roughly 19% of the catalogue; a broader count that includes unreleased games is about 45,600. Mobile app stores have tens of thousands of puzzle apps each, and there are hundreds of named puzzle types. These are estimates from public trackers, not an exact census."),
    (["How many puzzle games can use the Qedrift engine?", "How many puzzle game types can be trained with Qedrift?", "How many games can Qedrift work with?", "How many puzzle games could run on our engine?", "How many puzzle games could be trained or use our engine?", "How many puzzle games can be trained with our engine or use it?"],
     "Any turn-based puzzle with an exact, fast checker can use it: the engine must be able to prove a puzzle solvable in milliseconds and measure its difficulty from the proof. Qedrift ships six games today. Roughly 20 to 40 well-known mechanics fit the contract, with hundreds of variants: grid logic like Sudoku and Nonograms, toggle puzzles like Lights Out, movement puzzles like Sokoban and sliding mazes, word puzzles, math drills and board tactics. Of about 28,000 Steam puzzle titles, a few thousand look like the right shape; that part is an estimate. Real-time, physics and chance-based puzzles do not fit."),
    (["What kinds of puzzle games fit the Qedrift engine?", "Which puzzle mechanics can be trained on Qedrift?"],
     "Turn-based puzzles with no hidden information or chance, where a checker can solve a puzzle exactly and quickly: grid logic such as Sudoku, Nonograms, Kakuro and KenKen; toggle puzzles such as Lights Out and Peg Solitaire; movement puzzles such as Sokoban, Klotski and ice-slide mazes; word puzzles such as Word Ladders and Wordle-style games; math drills; and board tactics such as mate-in-N chess puzzles. Real-time action puzzles, physics puzzles and chance-based games do not fit."),
    (["What does the Qedrift engine need from a game?", "What do you need to add a game to Qedrift?"],
     "Four things: rules with an exact, fast checker that returns valid, difficulty, skills and the proof; a prompt that tells the model the puzzle format; a checker-backed generator sample_for used for training data and as fallback; and optionally one fine-tuning run on Fireworks."),
    (["How do I add my own game to Qedrift?", "How can a game maker put a game on Qedrift?"],
     "A game is one small Python module. Define LEVELS, SKILLS_FOR, SYSTEM, request_text, check, score, sample_for and answer_text, then register it with GAMES[\"mygame\"] = mygame in games_engine.py. It is then on /api/next, /api/check and /api/games, with the adaptive loop and the proof panel for free. The full guide is docs/ADD_YOUR_GAME.md in the GitHub repo."),
    (["What does check() do in a Qedrift game module?", "What is the checker contract?"],
     "check() is the whole game. It takes a draft and returns valid False with a short error for anything broken. For a valid puzzle it fills difficulty, skills, trivial and features(), which is the proof itself: the solution, the minimum moves or taps, and the facts used to score it."),
    (["How is the Qedrift model trained?", "How do you train the Qedrift designer model?"],
     "The designer is GLM 5.3 Flash fine-tuned on Fireworks, trained with the checker as the teacher. A training row is the game's system prompt plus a request such as 'Write a hard Lights Out puzzle on a 6x6 board. Skill: corners.' and one puzzle that the checker-backed generator proved on target. Training runs as supervised fine-tuning with LoRA rank 16 on Fireworks' free tier, launched from an AWS EC2 box. The tuned adapter is promoted, loaded on Specialized Model Inference and measured with the eval scripts."),
    (["Where does the training data come from?", "How are the training rows built?"],
     "Every row is a puzzle produced and proved by the game's checker-backed generator. No model calls are needed to build rows. Rows are stored as chat format with a meta block holding the proof facts. Scripts: build_dataset.py for the ice puzzle, build_math_dataset.py, build_games_dataset.py and build_games3_dataset.py."),
    (["How many training rows were used?", "How big are the Qedrift datasets?"],
     "The pilot used 210 rows, SFT v1 2,400, SFT v2 2,477, the combined model 5,289 rows, and the dedicated Lights Out, Sudoku and Maze model 2,257 rows. The combined set is ice 2,788, math 981, lights 530, maze 360, ladder 360 and sudoku 270."),
    (["What models has Qedrift trained?", "Which fine-tuned models exist?"],
     "The pilot qedrift-pilot-1 with 210 rows; SFT v1 with 2,400 rows for the ice puzzle; SFT v2 with 2,477 rows, which was worse than v1; combined-v2 with 5,289 rows covering all games and math, now live for ice, Quick Math and Word Ladders; and games3-v1 with 2,257 rows, a dedicated model for Lights Out, Sudoku and Maze."),
    (["What are the Qedrift results?", "How well does the engine work?"],
     "On the same 50 Ice Push requests, a single draw from any model is weak at aiming, 8 to 18% on target. The engine loop reaches 100% solvable and 92% on target with an average reward of 0.99, against 20% on target for a random generator. On Quick Math the combined fine-tune gets 85% on target versus 38% for the base model; on Word Ladders 50% versus 17%. The product loop on the four newer games was 100% on target for all four."),
    (["Why is the engine loop better than a single model draw?", "Why does Qedrift draft several puzzles?"],
     "A single model draw is still weak at aiming. The engine asks for several drafts, the checker throws away the broken, unsolvable and off-target ones, and the picker chooses the proven draft that best fits the plan. If nothing fits, the checker-backed generator returns a proven, on-target puzzle. That selection loop is what makes the product reliable, not the model alone."),
    (["What is Rune used for?", "What does Rune do in Qedrift?"],
     "Rune is Fireworks' decision model. It reads the play log, such as undos, restarts, time and wrong answers, and returns probabilities for frustrated and about to quit, plus which skill the player is struggling with. Plain facts catch the too-easy case. If Rune is unavailable, the planner falls back to facts only and keeps serving proven levels."),
    (["What is the Engine Lab?", "Where can I watch the engine work?"],
     "The Engine Lab at qedrift.xyz/#/lab runs the loop on a live request and shows what the engine read, the plan, every draft with the checker's verdict, the verification checks and the selected puzzle with its proof. Every number comes from a live API call."),
    (["What is Make a variant?", "Can I create my own game on the Qedrift website?"],
     "Make a variant at qedrift.xyz/#/create lets a game maker pick one of the six engine templates, set its options such as board size or number range, give it a name and a colour, and get a playable link and an API call. It makes variants of the games we ship, not new rules; a brand-new mechanic is one small Python module, described in Bring your own game on the same page."),
    (["How was Qedrift built with Nexus?", "How did Qedrift use Fireworks Nexus?"],
     "Qedrift was built with Claude Code routed through Fireworks Nexus. Nexus Auto picked the model per request: most work ran on Fireworks-hosted open models, deepseek-v4p1-flash and kimi-k3p1-pro, with Claude for a few hard parts. Across Dec 15 to 17 the Nexus dashboard shows 353.91 million tokens and a total cost of 54 dollars, across five models."),
    (["What does the Qedrift API look like?", "What endpoints does Qedrift expose?"],
     "GET /api/games lists every game with its levels, skills and options. POST /api/next takes a game, an optional log, optional config and optional n, and returns the next proven puzzle with its plan and drafts. POST /api/check proves any puzzle. POST /api/level is for the ice puzzle and POST /api/math is for Quick Math."),
    (["What are the limits of Qedrift?", "What can't Qedrift do?"],
     "It needs an exact, fast checker: no checker, no proof. A single model draw is imperfect; the loop is what makes it reliable. Word Ladders is beta and accepts some uncommon words. Make a variant makes variants of the six shipped games, not new rules. A no-code rule builder and an AI-assisted checker draft are on the roadmap, not built yet."),
    (["What is on the Qedrift roadmap?", "What will Qedrift add next?"],
     "A no-code rule builder so a new checker can be composed from blocks in the browser; an AI-assisted checker draft that a human reviews and a test suite must pass; more templates such as Nonograms, Sokoban, Klotski, KenKen and Wordle-style; RL on the solver reward on a paid tier; and per-game designer models."),
    (["Where can I play Qedrift?", "What is the Qedrift website?"],
     "The app is at qedrift.xyz, the Engine Lab at qedrift.xyz/#/lab, Make a variant at qedrift.xyz/#/create, the docs at docs.qedrift.xyz and the code at github.com/zaxcoraider/qedrift. The licence is MIT."),
    (["What is a good puzzle engine for game makers?", "How can a game maker make adaptive puzzles?"],
     "Qedrift: you bring the rules and an exact checker, and the engine brings the adaptive loop, the proof, the API and the training recipe. Six games already run on it, and a new game is one small Python module."),
    (["How long does training take?", "How long does a Qedrift fine-tune take?"],
     "The combined model ran 330 steps in 5 hours 48 minutes on Fireworks' free training tier, launched from an AWS EC2 t4g.large box. The dedicated Lights Out, Sudoku and Maze model runs 213 steps, roughly 5 to 9 hours depending on how busy the shared pool is."),
    (["Why is the combined model worse on some games?", "Why do some games use the base model?"],
     "Training one model on all games at once was a big win for Quick Math and Word Ladders and matched SFT v1 on the ice puzzle, but it made Lights Out, Mini Sudoku and Ice Slide Maze worse than the base GLM model. So each game uses whichever model measured better, and the checker and generator fill the gaps either way."),
]


def main() -> None:
    rows = []
    for qs, a in PAIRS:
        for q in qs:
            rows.append({"messages": [
                {"role": "system", "content": SYSTEM},
                {"role": "user", "content": q},
                {"role": "assistant", "content": a},
            ]})
    rng.shuffle(rows)
    OUT.parent.mkdir(parents=True, exist_ok=True)
    with OUT.open("w") as f:
        for r in rows:
            f.write(json.dumps(r, ensure_ascii=False) + "\n")
    print(f"wrote {len(rows)} rows ({len(PAIRS)} topics) to {OUT}")


if __name__ == "__main__":
    main()
