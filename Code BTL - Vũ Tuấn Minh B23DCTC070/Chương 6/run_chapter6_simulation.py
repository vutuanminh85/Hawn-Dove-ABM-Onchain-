"""Monte Carlo multi-scenario simulation runner for Chapter 6 ABM."""

from __future__ import annotations

import os
import time
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path
from typing import Any, Dict, List, Tuple

import numpy as np
import pandas as pd

from model import DEFAULT_EXCEL_PATH, RetailFirmMarketModel

OUTPUT_DIR = Path("outputs")
N_RUNS = 30
N_STEPS = 200
BASE_SEED = 1001

SCENARIOS: List[Dict[str, Any]] = [
    {
        "Scenario": "Baseline_p25",
        "cutoff_mode": "p25",
        "lambda_rate": 0.50,
        "mu_rate": 0.01,
        "capital_multiplier": 1.0,
    },
    {
        "Scenario": "Cutoff_p30",
        "cutoff_mode": "p30",
        "lambda_rate": 0.50,
        "mu_rate": 0.01,
        "capital_multiplier": 1.0,
    },
    {
        "Scenario": "Thin_Capital_0.3x",
        "cutoff_mode": "p25",
        "lambda_rate": 0.50,
        "mu_rate": 0.01,
        "capital_multiplier": 0.3,
    },
    {
        "Scenario": "Thick_Capital_2.0x",
        "cutoff_mode": "p25",
        "lambda_rate": 0.50,
        "mu_rate": 0.01,
        "capital_multiplier": 2.0,
    },
    {
        "Scenario": "Slow_Learning_lam0.10",
        "cutoff_mode": "p25",
        "lambda_rate": 0.10,
        "mu_rate": 0.01,
        "capital_multiplier": 1.0,
    },
    {
        "Scenario": "Fast_Learning_lam1.00",
        "cutoff_mode": "p25",
        "lambda_rate": 1.00,
        "mu_rate": 0.01,
        "capital_multiplier": 1.0,
    },
]


def _run_single_simulation(
    task: Tuple[str, Dict[str, Any], int, int, bool],
) -> Tuple[str, int, pd.DataFrame, pd.DataFrame | None, Dict[str, np.ndarray] | None]:
    """Execute one independent Monte Carlo run directly on RetailFirmMarketModel."""
    scenario_name, params, run_idx, seed, capture_micro = task
    model = RetailFirmMarketModel(
        cutoff_mode=params["cutoff_mode"],
        lambda_rate=params["lambda_rate"],
        mu_rate=params["mu_rate"],
        capital_multiplier=params["capital_multiplier"],
        excel_path=DEFAULT_EXCEL_PATH,
        seed=seed,
    )

    snapshots: Dict[str, np.ndarray] | None = None
    micro_rows: List[Tuple[int, int, str, int, int, float, float, float, int]] = []

    if capture_micro:
        snapshots = {}
        s0, t0 = model.get_spatial_matrices()
        snapshots["strat_t0"] = s0
        snapshots["tier_t0"] = t0

    for step_idx in range(1, N_STEPS + 1):
        model.step()

        if capture_micro:
            for agent in model.ordered_agents:
                micro_rows.append(
                    (
                        agent.agent_id,
                        step_idx,
                        agent.lag_tier,
                        agent.strategy,
                        agent.lag_strategy,
                        agent.neighbor_hawk_share,
                        agent.profit,
                        agent.lag_capital,
                        agent.bankrupt,
                    )
                )
            if step_idx == 50:
                s50, t50 = model.get_spatial_matrices()
                snapshots["strat_t50"] = s50
                snapshots["tier_t50"] = t50
            elif step_idx == 200:
                s200, t200 = model.get_spatial_matrices()
                snapshots["strat_t200"] = s200
                snapshots["tier_t200"] = t200

    macro_df = model.datacollector.get_model_vars_dataframe().copy()
    macro_df.insert(0, "Step", np.arange(1, N_STEPS + 1))
    macro_df.insert(0, "Run", run_idx)
    macro_df.insert(0, "Scenario", scenario_name)

    micro_df: pd.DataFrame | None = None
    if capture_micro:
        micro_df = pd.DataFrame(
            micro_rows,
            columns=[
                "Agent_ID",
                "Step",
                "Seller_Tier",
                "Strategy_H",
                "Lag_Strategy_H",
                "Neighbor_Hawk_Share",
                "Profit",
                "Lag_Capital",
                "Bankrupt",
            ],
        ).sort_values(["Agent_ID", "Step"], ignore_index=True)

    return scenario_name, run_idx, macro_df, micro_df, snapshots


def run_all_simulations() -> None:
    """Run 30 Monte Carlo replications across 6 scenarios and export CSV/NPZ outputs."""
    t_start = time.perf_counter()
    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)

    tasks: List[Tuple[str, Dict[str, Any], int, int, bool]] = []
    for scen in SCENARIOS:
        scen_name = scen["Scenario"]
        for run_idx in range(1, N_RUNS + 1):
            seed = BASE_SEED + (run_idx - 1)
            capture_micro = scen_name == "Baseline_p25" and run_idx == 1
            tasks.append((scen_name, scen, run_idx, seed, capture_micro))

    max_workers = min(len(tasks), max(1, (os.cpu_count() or 4) - 1))
    print(
        f"Bắt đầu mô phỏng {len(SCENARIOS)} kịch bản x {N_RUNS} runs x {N_STEPS} steps "
        f"({len(tasks)} runs) với {max_workers} tiến trình song song..."
    )

    macro_results: List[pd.DataFrame] = []
    micro_df: pd.DataFrame | None = None
    snapshots: Dict[str, np.ndarray] | None = None

    with ProcessPoolExecutor(max_workers=max_workers) as executor:
        for scen_name, run_idx, m_df, mic_df, snap in executor.map(
            _run_single_simulation, tasks
        ):
            macro_results.append(m_df)
            if mic_df is not None:
                micro_df = mic_df
            if snap is not None:
                snapshots = snap

    scen_order = {s["Scenario"]: idx for idx, s in enumerate(SCENARIOS)}
    all_scenarios_df = pd.concat(macro_results, ignore_index=True)
    all_scenarios_df["_ord"] = all_scenarios_df["Scenario"].map(scen_order)
    all_scenarios_df = (
        all_scenarios_df.sort_values(["_ord", "Run", "Step"], ignore_index=True)
        .drop(columns=["_ord"])
    )

    baseline_macro_df = (
        all_scenarios_df.loc[all_scenarios_df["Scenario"] == "Baseline_p25"]
        .drop(columns=["Scenario"])
        .reset_index(drop=True)
    )

    # Export files
    macro_path = OUTPUT_DIR / "mesa_macro_timeseries.csv"
    micro_path = OUTPUT_DIR / "mesa_micro_panel.csv"
    scenarios_path = OUTPUT_DIR / "mesa_scenarios_timeseries.csv"
    snap_path = OUTPUT_DIR / "spatial_snapshots_run1.npz"

    baseline_macro_df.to_csv(macro_path, index=False)
    assert micro_df is not None and snapshots is not None
    micro_df.to_csv(micro_path, index=False)
    all_scenarios_df.to_csv(scenarios_path, index=False)
    np.savez(snap_path, **snapshots)

    elapsed = time.perf_counter() - t_start
    print(f"Hoàn tất sau {elapsed:.2f}s.")
    print(f"  - {macro_path}: {baseline_macro_df.shape}")
    print(f"  - {micro_path}: {micro_df.shape}")
    print(f"  - {scenarios_path}: {all_scenarios_df.shape}")
    print(f"  - {snap_path}: keys={list(snapshots.keys())}")


if __name__ == "__main__":
    run_all_simulations()
