"""GRPO on Fireworks serverless training, with the Qedrift solver as the reward.

Adapted from the Fireworks cookbook example examples/rl/deepmath/train_deepmath_serverless.py
(same recipe, our task + reward). Run with the cookbook venv:

  PYTHONPATH=engine:vendor/cookbook vendor/cookbook/training/.venv/bin/python engine/rl/train_rl.py \
      --dataset data/generated/rl-prompts.jsonl --run-dir runs/rl-v1 --training-tier free [--init-from-checkpoint ...]
"""
from __future__ import annotations

import asyncio
import functools
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from qedrift.reward import score  # noqa: E402

from training.examples.rl.deepmath import train_deepmath_serverless as base  # noqa: E402
from training.renderer import get_text_content  # noqa: E402
from training.utils import build_renderer  # noqa: E402
from training.utils.rl.rollout import single_turn_renderer_rollout  # noqa: E402
from training.utils.data import prepare_sampling_messages  # noqa: E402


def make_rollout_fn(setup, *, renderer_name: str = ""):
    renderer = build_renderer(setup.tokenizer, setup.tokenizer_id, renderer_name, load_image_processor=False)
    sampler = setup.sampler

    async def grade(row: dict, message, _ok: bool) -> float:
        r, _ = await asyncio.to_thread(score, get_text_content(message), row["difficulty"], row["focus"])
        return r

    async def rollout_fn(row: dict):
        return await single_turn_renderer_rollout(
            row, renderer=renderer, sample_with_prompt_tokens=sampler.sample_with_prompt_tokens,
            message_builder=lambda r: prepare_sampling_messages(r.get("messages", [])),
            reward_fn=grade, sample_kwargs=setup.sample_kwargs, tokenizer=setup.tokenizer)

    return rollout_fn


def eval_metrics(_rows, runs):
    expected = sum(len(rr) for rr in runs)
    rewards = [run.segments[0].reward for rr in runs for run in rr if run is not None]
    return {"eval/reward": sum(rewards) / expected if expected else 0.0,
            "eval/solvable": sum(r >= 0.4 for r in rewards) / expected if expected else 0.0,
            "eval/samples": len(rewards)}


if __name__ == "__main__":
    # Reuse the cookbook's CLI, loop and progress display; swap in our task.
    base.make_rollout_fn = make_rollout_fn
    base.deepmath_eval_metrics = eval_metrics
    argv = sys.argv[1:]
    defaults = {"--base-model": "accounts/fireworks/models/glm-5p3-flash", "--tokenizer-model": "zai-org/GLM-5.3-Flash",
                "--renderer-name": "glm53_flash", "--eval-rows": "32", "--max-rows": "384",
                "--prompt-groups-per-step": "16", "--completions-per-prompt": "8",
                "--max-completion-tokens": "600", "--max-seq-len": "2048", "--lora-rank": "16",
                "--lora-alpha": "32", "--evaluation-interval": "4", "--snapshot-prefix": "qedrift-rl",
                "--run-dir": f"runs/rl-{int(time.time())}"}
    for k, v in defaults.items():
        if k not in argv:
            argv += [k, v]
    base.main(argv)
