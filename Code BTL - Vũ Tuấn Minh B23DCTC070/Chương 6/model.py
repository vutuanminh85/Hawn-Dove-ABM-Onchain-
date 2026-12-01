"""Mesa 3.x Agent-Based Model for Chapter 6:
Evolutionary Dynamics in Retail Price & Advertising Wars (Olist Calibrated).
"""

from __future__ import annotations

from pathlib import Path
from typing import Dict, Tuple

import mesa
import numpy as np
import pandas as pd

DEFAULT_EXCEL_PATH = "Data_Olist_CosmeticsBeauty_400_Clean2.xlsx"
TIER_ORDER = ("Small_Bottom25", "Mid_50", "Large_Top25")

_DATA_CACHE: Dict[str, Tuple[pd.DataFrame, pd.DataFrame]] = {}


def load_olist_market_data(
    excel_path: str | Path = DEFAULT_EXCEL_PATH,
) -> Tuple[pd.DataFrame, pd.DataFrame]:
    """Load Clean_400_Sellers and Mechanism 3 bootstrap pool from the Olist workbook."""
    resolved = str(Path(excel_path).resolve())
    if resolved in _DATA_CACHE:
        return _DATA_CACHE[resolved]

    with pd.ExcelFile(excel_path) as xf:
        sheet_names = xf.sheet_names
        if "Clean_400_Sellers" not in sheet_names:
            raise ValueError(
                f"Sheet 'Clean_400_Sellers' not found in {excel_path}. Found: {sheet_names}"
            )
        sellers_df = pd.read_excel(xf, sheet_name="Clean_400_Sellers").copy()

        if "Mechanism3_Bootstrap_Pool" in sheet_names:
            pool_df = pd.read_excel(xf, sheet_name="Mechanism3_Bootstrap_Pool").copy()
            required_cols = [
                "Initial_Capital_K0",
                "Strategy_Hawk",
                "Strategy_Hawk_30",
                "Sampling_Weight",
            ]
            missing = [c for c in required_cols if c not in pool_df.columns]
            if missing:
                raise ValueError(
                    f"Missing columns in Mechanism3_Bootstrap_Pool: {missing}"
                )
        else:
            pool_df = sellers_df.loc[
                sellers_df["Seller_Tier"] == "Small_Bottom25",
                ["Agent_ID", "Initial_Capital_K0", "Strategy_Hawk", "Strategy_Hawk_30"],
            ].copy()
            pool_df["Sampling_Weight"] = 1.0 / len(pool_df)

    weights = pool_df["Sampling_Weight"].to_numpy(dtype=float)
    pool_df["Sampling_Weight"] = weights / weights.sum()

    _DATA_CACHE[resolved] = (sellers_df, pool_df)
    return sellers_df, pool_df


class RetailFirmAgent(mesa.Agent):
    """Retail seller agent competing on a 20x20 torus grid via Hawk-Dove strategies."""

    def __init__(
        self,
        model: "RetailFirmMarketModel",
        agent_id: int,
        tier: str,
        strategy: int,
        capital: float,
    ) -> None:
        super().__init__(model)
        self.agent_id: int = int(agent_id)
        self.tier: str = str(tier)
        self.strategy: int = int(strategy)
        self.capital: float = float(capital)

        # State tracking for simultaneous 3-phase update & micro panel export
        self.lag_strategy: int = self.strategy
        self.lag_capital: float = self.capital
        self.lag_tier: str = self.tier
        self.neighbor_hawk_share: float = 0.0
        self.profit: float = 0.0
        self.bankrupt: int = 0

        self._next_strategy: int = self.strategy
        self._next_capital: float = self.capital
        self._next_tier: str = self.tier
        self.neighbors: list["RetailFirmAgent"] = []

    def cache_neighbors(self) -> None:
        """Cache the 8 Moore neighbors once grid placement is complete."""
        self.neighbors = self.model.grid.get_neighbors(
            self.pos, moore=True, include_center=False
        )

    def stage_payoff(self) -> None:
        """Phase 1: Save lag states and compute average payoff against 8 Moore neighbors."""
        self.lag_strategy = self.strategy
        self.lag_capital = self.capital
        self.lag_tier = self.tier

        n_hawks = 0
        for nbr in self.neighbors:
            n_hawks += nbr.strategy

        self.neighbor_hawk_share = n_hawks / 8.0

        if self.strategy == 1:
            total_payoff = n_hawks * self.model.u_hh + (8 - n_hawks) * self.model.u_hd
        else:
            total_payoff = n_hawks * self.model.u_dh + (8 - n_hawks) * self.model.u_dd

        self.profit = total_payoff / 8.0

    def stage_decide(self) -> None:
        """Phase 2: Solvency check, imitation learning, mutation, and Mechanism 3 re-entry."""
        cand_capital = self.capital + self.profit
        self.bankrupt = 1 if cand_capital <= 0.0 else 0

        if self.bankrupt == 1:
            # Mechanism 3: Empirical Bootstrap from the 100 Small_Bottom25 firms
            u = self.model.rng.random()
            idx = int(np.searchsorted(self.model.pool_cdf, u, side="right"))
            if idx >= self.model.pool_size:
                idx = self.model.pool_size - 1
            self._next_capital = (
                float(self.model.pool_k0[idx]) * self.model.capital_multiplier
            )
            self._next_strategy = int(self.model.pool_strategy[idx])
            self._next_tier = "Small_Bottom25"
            return

        # Surviving firm: imitation learning from 1 random Moore neighbor
        nbr_idx = int(self.model.rng.integers(0, 8))
        rival = self.neighbors[nbr_idx]
        next_s = self.strategy
        if rival.profit > self.profit:
            prob_imitate = min(
                1.0,
                self.model.lambda_rate * (rival.profit - self.profit) / self.model.C,
            )
            if self.model.rng.random() < prob_imitate:
                next_s = rival.strategy

        # Price experimentation (mutation)
        if self.model.rng.random() < self.model.mu_rate:
            next_s = 1 - next_s

        self._next_strategy = next_s
        self._next_capital = cand_capital
        self._next_tier = self.tier

    def stage_advance(self) -> None:
        """Phase 3: Apply next-period states simultaneously across all 400 agents."""
        self.strategy = self._next_strategy
        self.capital = self._next_capital
        self.tier = self._next_tier

        if self.bankrupt == 1:
            self.model.step_bankruptcies += 1
            self.model.cumulative_bankruptcies += 1
            self.model.bankrupt_by_tier[self.lag_tier] += 1


class RetailFirmMarketModel(mesa.Model):
    """Spatial Hawk-Dove ABM calibrated on 400 Olist Cosmetics & Beauty sellers."""

    def __init__(
        self,
        cutoff_mode: str = "p25",
        lambda_rate: float = 0.50,
        mu_rate: float = 0.01,
        capital_multiplier: float = 1.0,
        excel_path: str = DEFAULT_EXCEL_PATH,
        seed: int | None = None,
    ) -> None:
        super().__init__(seed=seed)

        if cutoff_mode not in ("p25", "p30"):
            raise ValueError(f"cutoff_mode must be 'p25' or 'p30', got {cutoff_mode!r}")

        self.cutoff_mode = cutoff_mode
        self.lambda_rate = float(lambda_rate)
        self.mu_rate = float(mu_rate)
        self.capital_multiplier = float(capital_multiplier)
        self.excel_path = excel_path

        sellers_df, pool_df = load_olist_market_data(excel_path)
        if len(sellers_df) != 400:
            raise ValueError(f"Expected 400 sellers, got {len(sellers_df)}")

        strategy_col = "Strategy_Hawk" if cutoff_mode == "p25" else "Strategy_Hawk_30"

        # Calibrate Hawk-Dove payoff matrix from empirical Olist data
        self.V = 1.0000
        self.p_emp = float(sellers_df[strategy_col].mean())
        self.C = self.V / self.p_emp
        self.u_hh = (self.V - self.C) / 2.0
        self.u_hd = self.V
        self.u_dh = 0.0
        self.u_dd = self.V / 2.0

        # Precompute Mechanism 3 bootstrap arrays for fast O(log n) weighted draws
        self.pool_k0 = pool_df["Initial_Capital_K0"].to_numpy(dtype=float)
        self.pool_strategy = pool_df[strategy_col].to_numpy(dtype=int)
        weights = pool_df["Sampling_Weight"].to_numpy(dtype=float)
        self.pool_cdf = np.cumsum(weights / weights.sum())
        self.pool_cdf[-1] = 1.0
        self.pool_size = len(pool_df)

        # Initialize 20x20 torus grid and shuffle seller positions deterministically by seed
        self.width = 20
        self.height = 20
        self.grid = mesa.space.MultiGrid(width=self.width, height=self.height, torus=True)

        coords = [(x, y) for x in range(self.width) for y in range(self.height)]
        perm = self.rng.permutation(len(coords))

        self.ordered_agents: list[RetailFirmAgent] = []
        for i, row in enumerate(sellers_df.itertuples(index=False)):
            agent = RetailFirmAgent(
                model=self,
                agent_id=int(row.Agent_ID),
                tier=str(row.Seller_Tier),
                strategy=int(getattr(row, strategy_col)),
                capital=float(row.Initial_Capital_K0) * self.capital_multiplier,
            )
            self.grid.place_agent(agent, coords[int(perm[i])])
            self.ordered_agents.append(agent)

        for agent in self.ordered_agents:
            agent.cache_neighbors()

        # Macro counters
        self.step_bankruptcies: int = 0
        self.cumulative_bankruptcies: int = 0
        self.bankrupt_by_tier: Dict[str, int] = {tier: 0 for tier in TIER_ORDER}

        self.datacollector = mesa.DataCollector(
            model_reporters={
                "Hawk_Share": lambda m: sum(a.strategy for a in m.ordered_agents)
                / len(m.ordered_agents),
                "Mean_Profit": lambda m: sum(a.profit for a in m.ordered_agents)
                / len(m.ordered_agents),
                "Mean_Capital": lambda m: sum(a.capital for a in m.ordered_agents)
                / len(m.ordered_agents),
                "Step_Bankruptcies": lambda m: m.step_bankruptcies,
                "Cumulative_Bankruptcies": lambda m: m.cumulative_bankruptcies,
                "Bankrupt_Small_Bottom25": lambda m: m.bankrupt_by_tier[
                    "Small_Bottom25"
                ],
                "Bankrupt_Mid_50": lambda m: m.bankrupt_by_tier["Mid_50"],
                "Bankrupt_Large_Top25": lambda m: m.bankrupt_by_tier["Large_Top25"],
            }
        )

    def get_spatial_matrices(self) -> Tuple[np.ndarray, np.ndarray]:
        """Return 20x20 matrices of strategy (0/1) and Seller_Tier code (0=Small, 1=Mid, 2=Large)."""
        tier_map = {"Small_Bottom25": 0, "Mid_50": 1, "Large_Top25": 2}
        strat_mat = np.zeros((self.height, self.width), dtype=np.int8)
        tier_mat = np.zeros((self.height, self.width), dtype=np.int8)
        for agent in self.ordered_agents:
            x, y = agent.pos
            strat_mat[y, x] = agent.strategy
            tier_mat[y, x] = tier_map[agent.tier]
        return strat_mat, tier_mat

    def step(self) -> None:
        """Advance model by 1 step with simultaneous 3-phase updates."""
        self.step_bankruptcies = 0
        self.agents.do("stage_payoff")
        self.agents.do("stage_decide")
        self.agents.do("stage_advance")
        self.datacollector.collect(self)
