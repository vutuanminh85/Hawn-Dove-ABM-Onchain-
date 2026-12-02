"""
Agent-Based Model (Mesa 3.x) for Evolutionary Price War Dynamics (Hawk-Dove)
on a 20x20 Moore Torus Grid calibrated from Olist Cosmetics & Beauty data.
"""

from __future__ import annotations

import mesa
from mesa.datacollection import DataCollector
from mesa.space import MultiGrid
import numpy as np
import pandas as pd


TIER_CODE_MAP = {
    "Small_Bottom25": 1,
    "Mid_50": 2,
    "Large_Top25": 3,
}


class RetailFirmAgent(mesa.Agent):
    """Retail seller competing locally on a 20x20 torus grid."""

    def __init__(
        self,
        model: "PriceWarModel",
        agent_id: int,
        seller_tier: str,
        strategy: str,
        capital: float,
    ) -> None:
        super().__init__(model)
        self.agent_id: int = int(agent_id)
        self.initial_tier: str = str(seller_tier)
        self.seller_tier: str = str(seller_tier)
        self.strategy: str = str(strategy)
        self.next_strategy: str = str(strategy)
        self.capital: float = float(capital)

        # Per-step tracked state
        self._neighbors: list["RetailFirmAgent"] = []
        self.step_tier: str = str(seller_tier)
        self.lag_capital: float = float(capital)
        self.current_strategy_hawk: int = 1 if self.strategy == "H" else 0
        self.next_strategy_hawk: int = self.current_strategy_hawk
        self.neighbor_hawk_share: float = 0.0
        self.payoff: float = 0.0
        self.bankrupt: int = 0

    def cache_neighbors(self) -> None:
        """Cache static 8 Moore neighbors on the torus MultiGrid after placement."""
        self._neighbors = self.model.grid.get_neighbors(
            self.pos, moore=True, include_center=False
        )

    def step_payoff(self) -> None:
        """Phase 1: Record pre-step state and compute average payoff over 8 Moore neighbors."""
        self.step_tier = self.seller_tier
        self.lag_capital = self.capital
        self.current_strategy_hawk = 1 if self.strategy == "H" else 0

        neighbors = self._neighbors
        n_count = len(neighbors)
        hawk_count = sum(1 for nbr in neighbors if nbr.strategy == "H")
        self.neighbor_hawk_share = hawk_count / n_count if n_count > 0 else 0.0

        total_u = sum(self.model.payoff_u(self.strategy, nbr.strategy) for nbr in neighbors)
        self.payoff = total_u / n_count if n_count > 0 else 0.0

    def step_imitate(self) -> None:
        """Phase 2: Proportional imitation of a random Moore neighbor + mutation."""
        neighbors = self._neighbors
        next_strat = self.strategy
        if neighbors:
            other = self.random.choice(neighbors)
            if other.payoff > self.payoff:
                prob = min(1.0, self.model.lam * (other.payoff - self.payoff) / self.model.C)
                if self.random.random() < prob:
                    next_strat = other.strategy

        if self.random.random() < self.model.mu:
            next_strat = "D" if next_strat == "H" else "H"

        self.next_strategy = next_strat
        self.next_strategy_hawk = 1 if next_strat == "H" else 0

    def step_capital_and_reentry(self) -> None:
        """Phase 3: Accumulate capital; if K <= 0, mark bankruptcy and draw bootstrap entrant."""
        self.capital += self.payoff
        if self.capital <= 0.0:
            self.bankrupt = 1
            self.model.record_bankruptcy(self.seller_tier)
            entrant = self.model.draw_bootstrap_entrant()
            self.capital = float(entrant["Initial_Capital_K0"]) * self.model.capital_scale
            self.seller_tier = "Small_Bottom25"
            entrant_strat = "H" if int(entrant[self.model.strategy_col]) == 1 else "D"
            self.next_strategy = entrant_strat
            self.next_strategy_hawk = 1 if entrant_strat == "H" else 0
        else:
            self.bankrupt = 0

    def apply_next_strategy(self) -> None:
        """Phase 4b: Simultaneously commit next_strategy for period t+1."""
        self.strategy = self.next_strategy


class PriceWarModel(mesa.Model):
    """Spatial Evolutionary Hawk-Dove ABM on a 20x20 MultiGrid (torus=True)."""

    def __init__(
        self,
        sellers_df: pd.DataFrame,
        bootstrap_df: pd.DataFrame,
        V: float = 1.0,
        C: float = 2.6316,
        lam: float = 0.50,
        mu: float = 0.01,
        capital_scale: float = 1.0,
        strategy_col: str = "Strategy_Hawk",
        width: int = 20,
        height: int = 20,
        seed: int | None = None,
        collect_agent_data: bool = False,
    ) -> None:
        super().__init__(rng=seed)
        self.V = float(V)
        self.C = float(C)
        self.lam = float(lam)
        self.mu = float(mu)
        self.capital_scale = float(capital_scale)
        self.strategy_col = strategy_col
        self.width = width
        self.height = height
        self.collect_agent_data = collect_agent_data

        # Payoff lookup table
        self._payoff_table = {
            ("H", "H"): (self.V - self.C) / 2.0,
            ("H", "D"): self.V,
            ("D", "H"): 0.0,
            ("D", "D"): self.V / 2.0,
        }

        # Bootstrap pool records for Mechanism 3 re-entry
        self.bootstrap_records = bootstrap_df.to_dict("records")

        # Space: 20x20 torus grid
        self.grid = MultiGrid(width=self.width, height=self.height, torus=True)

        # Permute grid coordinates randomly at the start of each run
        coords = [(x, y) for x in range(self.width) for y in range(self.height)]
        self.random.shuffle(coords)

        if len(sellers_df) != len(coords):
            raise ValueError(
                f"Expected {len(coords)} sellers for {width}x{height} grid, got {len(sellers_df)}."
            )

        # Instantiate 400 agents
        for idx, row in enumerate(sellers_df.itertuples(index=False)):
            strat = "H" if int(getattr(row, strategy_col)) == 1 else "D"
            k0 = float(row.Initial_Capital_K0) * self.capital_scale
            agent = RetailFirmAgent(
                model=self,
                agent_id=int(row.Agent_ID),
                seller_tier=str(row.Seller_Tier),
                strategy=strat,
                capital=k0,
            )
            self.grid.place_agent(agent, coords[idx])

        # Cache static Moore neighbors once all 400 agents are placed
        self.agents.do("cache_neighbors")

        # Cumulative bankruptcy counters by tier (during current step and cumulative)
        self.step_bankruptcies_by_tier = {
            "Small_Bottom25": 0,
            "Mid_50": 0,
            "Large_Top25": 0,
        }
        self.cum_bankruptcies_by_tier = {
            "Small_Bottom25": 0,
            "Mid_50": 0,
            "Large_Top25": 0,
        }
        self.current_step_num = 0

        model_reporters = {
            "Step": lambda m: m.current_step_num,
            "Hawk_Share": lambda m: sum(a.current_strategy_hawk for a in m.agents) / len(m.agents),
            "Mean_Payoff": lambda m: sum(a.payoff for a in m.agents) / len(m.agents),
            "Bankrupt_Total": lambda m: sum(m.step_bankruptcies_by_tier.values()),
            "Bankrupt_Small": lambda m: m.step_bankruptcies_by_tier["Small_Bottom25"],
            "Bankrupt_Mid": lambda m: m.step_bankruptcies_by_tier["Mid_50"],
            "Bankrupt_Large": lambda m: m.step_bankruptcies_by_tier["Large_Top25"],
            "Cum_Bankrupt_Small": lambda m: m.cum_bankruptcies_by_tier["Small_Bottom25"],
            "Cum_Bankrupt_Mid": lambda m: m.cum_bankruptcies_by_tier["Mid_50"],
            "Cum_Bankrupt_Large": lambda m: m.cum_bankruptcies_by_tier["Large_Top25"],
            "Mean_Cap_Small": lambda m: m.mean_capital_initial_tier("Small_Bottom25"),
            "Mean_Cap_Mid": lambda m: m.mean_capital_initial_tier("Mid_50"),
            "Mean_Cap_Large": lambda m: m.mean_capital_initial_tier("Large_Top25"),
        }

        agent_reporters = None
        if self.collect_agent_data:
            agent_reporters = {
                "agent_id": "agent_id",
                "initial_tier": "initial_tier",
                "seller_tier": "step_tier",
                "current_strategy_hawk": "current_strategy_hawk",
                "next_strategy_hawk": "next_strategy_hawk",
                "neighbor_hawk_share": "neighbor_hawk_share",
                "lag_capital": "lag_capital",
                "capital_end": "capital",
                "payoff": "payoff",
                "bankrupt": "bankrupt",
            }

        self.datacollector = DataCollector(
            model_reporters=model_reporters,
            agent_reporters=agent_reporters,
        )

    def payoff_u(self, s_i: str, s_j: str) -> float:
        """Pairwise Hawk-Dove payoff."""
        return self._payoff_table[(s_i, s_j)]

    def record_bankruptcy(self, tier: str) -> None:
        """Increment step and cumulative bankruptcy counters for the failing firm's tier."""
        self.step_bankruptcies_by_tier[tier] += 1
        self.cum_bankruptcies_by_tier[tier] += 1

    def draw_bootstrap_entrant(self) -> dict:
        """Empirical bootstrap draw with replacement from Mechanism3_Bootstrap_Pool."""
        return self.random.choice(self.bootstrap_records)

    def mean_capital_initial_tier(self, tier: str) -> float:
        """Average current capital grouped by initial (t=0) Seller_Tier."""
        vals = [a.capital for a in self.agents if a.initial_tier == tier]
        return float(np.mean(vals)) if vals else 0.0

    def same_strategy_neighbor_pair_share(self) -> float:
        """Fraction of Moore neighbor pairs choosing the same strategy."""
        same = 0
        total = 0
        for a in self.agents:
            nbrs = self.grid.get_neighbors(a.pos, moore=True, include_center=False)
            for n in nbrs:
                total += 1
                if a.strategy == n.strategy:
                    same += 1
        return same / total if total > 0 else 0.0

    def large_tier_hawk_share(self) -> float:
        """Fraction of initial Large_Top25 firms currently playing Hawk."""
        large_agents = [a for a in self.agents if a.initial_tier == "Large_Top25"]
        return sum(1 for a in large_agents if a.strategy == "H") / len(large_agents)

    def get_grid_snapshot(self) -> tuple[np.ndarray, np.ndarray]:
        """Return (strategy_grid [H=1, D=0], large_tier_mask) of shape (height, width)."""
        strat_grid = np.zeros((self.height, self.width), dtype=int)
        large_mask = np.zeros((self.height, self.width), dtype=bool)
        for a in self.agents:
            x, y = a.pos
            strat_grid[y, x] = 1 if a.strategy == "H" else 0
            large_mask[y, x] = a.initial_tier == "Large_Top25"
        return strat_grid, large_mask

    def step(self) -> None:
        """Execute one simultaneous 4-phase cycle."""
        self.current_step_num += 1
        for k in self.step_bankruptcies_by_tier:
            self.step_bankruptcies_by_tier[k] = 0

        # Phase 1: Payoffs
        self.agents.do("step_payoff")
        # Phase 2: Imitation + Mutation
        self.agents.do("step_imitate")
        # Phase 3: Capital accumulation + Bankruptcy & Bootstrap Re-entry
        self.agents.do("step_capital_and_reentry")
        # Phase 4a: Collect BEFORE committing next_strategy
        self.datacollector.collect(self)
        # Phase 4b: Commit next_strategy for period t+1
        self.agents.do("apply_next_strategy")
