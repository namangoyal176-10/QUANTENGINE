"""Bounded, reproducible chronological strategy optimization."""

import itertools

import optuna

from engines.backtesting import run


def optimize(rows, strategy, config, trials):
    cutoff = int(len(rows) * 0.75)
    edges = [int(cutoff * value) for value in (0.42, 0.62, 0.81, 1)]
    study = optuna.create_study(direction="maximize", sampler=optuna.samplers.TPESampler(seed=1729))

    def evaluate(candidate):
        results = [
            run(rows, strategy, candidate, start=start, end=end) for start, end in itertools.pairwise(edges)
        ]
        return sum(
            (result["net_return"] - result["max_drawdown"]) if result["trade_count"] >= 3 else -1
            for result in results
        ) / len(results)

    def objective(trial):
        config_new = config.model_copy(
            update={
                "lookback": trial.suggest_int("lookback", 10, 40, step=5),
                "stop_pct": trial.suggest_int("stop_pct", 2, 6),
                "target_pct": trial.suggest_int("target_pct", 4, 10),
            }
        )
        return evaluate(config_new)

    study.optimize(objective, n_trials=trials, show_progress_bar=False)
    params = study.best_params
    selected = config.model_copy(update=params)
    holdout = run(rows, strategy, selected, start=cutoff)
    base = run(rows, strategy, config, start=cutoff)
    high_cost = run(rows, strategy, selected.model_copy(update={"fee_bps": config.fee_bps * 2}), start=cutoff)
    nearby = {**params, "stop_pct": min(7, params["stop_pct"] + 1)}
    return {
        "seed": 1729,
        "parameters": params,
        "trials": [{"params": trial.params, "score": trial.value} for trial in study.trials],
        "validation_score": study.best_value,
        "nearby_stop_validation_score": evaluate(config.model_copy(update=nearby)),
        "holdout_start": rows[cutoff].date,
        "holdout": holdout,
        "default_holdout": base,
        "double_fee_holdout": high_cost,
        "classification": "RESEARCH ONLY",
        "note": "Final 25% excluded from optimization. Repeated runs after viewing this holdout reduce its independence.",
    }
