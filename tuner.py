"""Coordinate-descent tuner against the exact kit evaluator (grade-local).

Each variant is the shipped main.py with named constants rewritten by regex,
graded by the kit CLI on the dev window (process driver, worktree). The
objective is dev net PnL in SOL with penalties for drawdown above 0.30 and
for fill coverage below the pace the final window needs (400 fills over the
24h dev window is ~100 per 6h). A change is adopted only if it improves the
objective by more than 0.02 SOL, to avoid chasing single-coin noise; dev
score is not evidence of final-window edge, so the grid stays coarse and
near the proven family shapes. Writes TUNING_RESULTS.md; never edits main.py
(the builder applies the adopted constants and re-verifies).
"""

import concurrent.futures
import json
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
KIT = Path(os.environ.get(
    "MAKEFUN_KIT",
    str(Path.home() / "workspace/makefun-kit-pump-sprint"
        / "u-bryanphan-pump-fun-6h-paper-sprint-free-entry-e919cc81-kit")))
GRID = {
    "SURGE_MIN_RQ_MILLI": [38000, 42000, 45000],
    "SURGE_MAX_RQ_MILLI": [46000, 49000, 54000],
    "SURGE_MAX_AGE_SLOTS": [400, 550, 800],
    "DIP_MIN_RQ_MILLI": [30000, 34000, 40000],
    "DIP_MIN_DD_BPS": [2200, 2700, 3200],
    "DIP_MAX_DD_BPS": [4200, 4700, 5500],
    "SURGE_SL_BPS": [1400, 1800, 2400],
    "DIP_SL_BPS": [900, 1200, 1600],
    "SURGE_TP_BPS": [6000, 9500, 14000],
    "FLOW_EXIT_MILLI": [300, 500, 1000],
    "LAUNCH_STAKE_MILLI": [50, 80, 120],
    "FILL_PACE_SLOTS": [550, 650, 800],
}
MIN_GAIN_SOL = 0.02


def render(src, params):
    for name, value in params.items():
        src, n = re.subn(rf"^({name} = )-?[0-9]+$", rf"\g<1>{value}",
                         src, flags=re.M)
        if n != 1:
            raise SystemExit(f"constant {name} not found exactly once")
    return src


def objective(m):
    net = int(m["net_pnl_lamports"]) / 1e9
    dd = float(m["max_drawdown"])
    penalty = max(0.0, dd - 0.30) * 5.0
    penalty += max(0, 400 - m["fills"]) * 0.001
    penalty += max(0, 84 - m["distinct_mints"]) * 0.005
    return net - penalty


def evaluate(src, params, tag):
    work = HERE / ".tune-variant" / tag
    if work.exists():
        shutil.rmtree(work)
    (work / "vendor").mkdir(parents=True)
    (work / ".makefun").mkdir()
    (work / "main.py").write_text(render(src, params))
    shutil.copy(HERE / "vendor/makefun_bot.py", work / "vendor/makefun_bot.py")
    shutil.copy(HERE / "LICENSE", work / "LICENSE")
    shutil.copy(HERE / ".makefun/owner.json", work / ".makefun/owner.json")
    env = dict(os.environ)
    env["PATH"] = str(Path.home() / "python3.13-standalone/python/bin") \
        + ":" + env["PATH"]
    proc = subprocess.run(
        ["node", str(KIT / "cli/makefun.mjs"), "grade-local", "--kit", str(KIT),
         "--bot", str(work), "--driver", "process", "--worktree", "--json"],
        capture_output=True, text=True, timeout=900, env=env)
    if proc.returncode != 0:
        raise RuntimeError(f"grade-local failed for {tag}: {proc.stderr[-400:]}")
    m = json.loads(proc.stdout)["result"]["performance"]["metrics"]
    return {
        "params": dict(params),
        "net_sol": int(m["net_pnl_lamports"]) / 1e9,
        "fills": m["fills"], "mints": m["distinct_mints"],
        "dd": float(m["max_drawdown"]), "win": float(m["win_rate"]),
        "objective": objective(m),
    }


def main():
    src = (HERE / "main.py").read_text()
    current = {}
    for name in GRID:
        current[name] = int(re.search(rf"^{name} = (-?[0-9]+)$", src, re.M).group(1))
    rows = []
    best = evaluate(src, current, "base")
    rows.append(("base", best))
    print(f"base objective {best['objective']:.3f} net {best['net_sol']:.3f} "
          f"fills {best['fills']} mints {best['mints']} dd {best['dd']:.3f}",
          flush=True)
    for name, values in GRID.items():
        trials = []
        for value in values:
            if value == current[name]:
                continue
            trials.append((value, {**current, name: value}))
        with concurrent.futures.ThreadPoolExecutor(max_workers=3) as pool:
            results = list(pool.map(
                lambda t: evaluate(src, t[1], f"{name}-{t[0]}"), trials))
        for (value, _params), res in zip(trials, results):
            rows.append((f"{name}={value}", res))
            print(f"{name}={value} objective {res['objective']:.3f} "
                  f"net {res['net_sol']:.3f} fills {res['fills']} "
                  f"mints {res['mints']} dd {res['dd']:.3f}", flush=True)
            if res["objective"] > best["objective"] + MIN_GAIN_SOL:
                best = res
                current = dict(res["params"])
                print(f"  adopt {name}={value}", flush=True)
    shutil.rmtree(HERE / ".tune-variant", ignore_errors=True)
    lines = ["# Tuning results", "",
             "Evaluator: kit grade-local (dev window, process driver). "
             "Objective: net SOL - 5*max(0, DD-0.30) - coverage penalties. "
             f"Adopt gate: > +{MIN_GAIN_SOL} SOL objective. Dev score is not "
             "evidence of final-window edge; grid is coarse by design.", "",
             "| variant | objective | net SOL | fills | mints | DD | win |",
             "|---|---|---|---|---|---|---|"]
    for label, r in rows:
        lines.append(f"| {label} | {r['objective']:.3f} | {r['net_sol']:.3f} "
                     f"| {r['fills']} | {r['mints']} | {r['dd']:.3f} "
                     f"| {r['win']:.3f} |")
    lines += ["", f"Adopted constants: `{json.dumps(current, sort_keys=True)}`",
              f"Best objective {best['objective']:.3f}, net {best['net_sol']:.3f} SOL, "
              f"fills {best['fills']}, mints {best['mints']}, DD {best['dd']:.3f}.",
              "Builder applies adopted constants to main.py and re-verifies "
              "with grade-local + stress; tuner never edits main.py."]
    (HERE / "TUNING_RESULTS.md").write_text("\n".join(lines) + "\n")
    print("\n".join(lines[-3:]))
    return 0


if __name__ == "__main__":
    sys.exit(main())
