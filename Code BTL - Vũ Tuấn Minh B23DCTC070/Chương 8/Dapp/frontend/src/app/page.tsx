"use client";

import React, { useCallback, useEffect, useMemo, useState } from "react";
import { ethers } from "ethers";
import HeaderWalletBar from "@/components/HeaderWalletBar";
import DefiLlamaParamsPanel from "@/components/DefiLlamaParamsPanel";
import SpatialGrid3x3 from "@/components/SpatialGrid3x3";
import PhaseControlAndLogs from "@/components/PhaseControlAndLogs";
import {
  ARENA_ABI,
  ARENA_ADDRESS,
  MOCK_USDC_ABI,
  MOCK_USDC_ADDRESS,
  OnchainEventLog,
  TARGET_CHAIN_HEX,
  TARGET_CHAIN_ID,
  TARGET_RPC_URL,
  SlotInfo,
  TIER_OPTIONS,
  formatUSDC,
  getCommitStorageKey,
  makeCommitHash,
  shortenAddress,
} from "@/lib/contracts";

declare global {
  interface Window {
    ethereum?: ethers.Eip1193Provider & {
      on?: (event: string, cb: (...args: unknown[]) => void) => void;
      removeListener?: (event: string, cb: (...args: unknown[]) => void) => void;
    };
  }
}

export default function HomePage() {
  const readProvider = useMemo(
    () => new ethers.JsonRpcProvider(TARGET_RPC_URL),
    []
  );

  const [account, setAccount] = useState<string | null>(null);
  const [chainId, setChainId] = useState<number | null>(null);
  const [ethBalance, setEthBalance] = useState<string>("0");
  const [usdcBalance, setUsdcBalance] = useState<bigint>(0n);

  const [round, setRound] = useState<bigint>(1n);
  const [effectivePhase, setEffectivePhase] = useState<number>(0);
  const [commitDeadline, setCommitDeadline] = useState<number>(0);
  const [revealDeadline, setRevealDeadline] = useState<number>(0);
  const [chainTimeOffset, setChainTimeOffset] = useState<number>(0);

  const [slots, setSlots] = useState<SlotInfo[]>(() =>
    Array.from({ length: 9 }, (_, i) => ({
      slotId: i,
      player: ethers.ZeroAddress,
      tier: 0,
      capital: 0n,
      bankrupt: false,
      committed: false,
      revealed: false,
      strategy: 0,
    }))
  );
  const [eventLogs, setEventLogs] = useState<OnchainEventLog[]>([]);
  const [isBusy, setIsBusy] = useState<boolean>(false);
  const [statusMsg, setStatusMsg] = useState<string | null>(null);
  const [errorMsg, setErrorMsg] = useState<string | null>(null);

  const fetchOnchainState = useCallback(async () => {
    try {
      const arenaRead = new ethers.Contract(ARENA_ADDRESS, ARENA_ABI, readProvider);
      const usdcRead = new ethers.Contract(MOCK_USDC_ADDRESS, MOCK_USDC_ABI, readProvider);

      const [r, phaseVal, cDead, rDead, latestBlock] = await Promise.all([
        arenaRead.round() as Promise<bigint>,
        arenaRead.currentPhase() as Promise<bigint>,
        arenaRead.commitDeadline() as Promise<bigint>,
        arenaRead.revealDeadline() as Promise<bigint>,
        readProvider.getBlock("latest"),
      ]);

      setRound(r);
      setEffectivePhase(Number(phaseVal));
      setCommitDeadline(Number(cDead));
      setRevealDeadline(Number(rDead));
      if (latestBlock) {
        setChainTimeOffset(
          Number(latestBlock.timestamp) - Math.floor(Date.now() / 1000)
        );
      }

      const slotPromises = Array.from({ length: 9 }, (_, i) =>
        Promise.all([arenaRead.slots(i), arenaRead.roundMoves(r, i)])
      );
      const slotResults = await Promise.all(slotPromises);

      const parsedSlots: SlotInfo[] = slotResults.map(([s, m], i) => ({
        slotId: i,
        player: s.player,
        tier: Number(s.tier),
        capital: BigInt(s.capital),
        bankrupt: Boolean(s.bankrupt),
        committed: Boolean(m.committed),
        revealed: Boolean(m.revealed),
        strategy: Number(m.strategy),
      }));
      setSlots(parsedSlots);

      if (account) {
        const [ethBal, tokenBal] = await Promise.all([
          readProvider.getBalance(account),
          usdcRead.balanceOf(account) as Promise<bigint>,
        ]);
        setEthBalance(ethers.formatEther(ethBal));
        setUsdcBalance(tokenBal);
      }

      if (latestBlock) {
        const fromBlock = Math.max(0, latestBlock.number - 4500);
        const eventNames = [
          "SlotJoined",
          "StrategyCommitted",
          "StrategyRevealed",
          "RoundSettled",
          "FirmBankrupt",
          "CapitalWithdrawn",
        ];
        const logBatches = await Promise.all(
          eventNames.map((name) =>
            arenaRead.queryFilter(arenaRead.filters[name](), fromBlock, latestBlock.number)
          )
        );

        const combined: OnchainEventLog[] = [];
        for (const batch of logBatches) {
          for (const ev of batch) {
            if (!("fragment" in ev)) continue;
            const name = ev.fragment.name;
            const args = ev.args;
            let summary = "";
            if (name === "SlotJoined") {
              summary = `Slot #${args.slotId} · ${shortenAddress(args.player)} (Tier ${args.tier})`;
            } else if (name === "StrategyCommitted") {
              summary = `Vòng #${args.round} · Slot #${args.slotId} · ${shortenAddress(args.player)}`;
            } else if (name === "StrategyRevealed") {
              const sName = Number(args.strategy) === 1 ? "Diều hâu (H)" : "Bồ câu (D)";
              summary = `Vòng #${args.round} · Slot #${args.slotId} → ${sName}`;
            } else if (name === "RoundSettled") {
              summary = `Vòng #${args.round} · H=${args.hawkCount}, D=${args.doveCount}, Phá sản=${args.bankruptCount}`;
            } else if (name === "FirmBankrupt") {
              summary = `Vòng #${args.round} · Slot #${args.slotId} (${formatUSDC(BigInt(args.finalCapital))})`;
            } else if (name === "CapitalWithdrawn") {
              summary = `Slot #${args.slotId} · Rút ${formatUSDC(BigInt(args.amount))}`;
            }

            combined.push({
              id: `${ev.transactionHash}-${ev.index}`,
              eventName: name,
              blockNumber: ev.blockNumber,
              txHash: ev.transactionHash,
              summary,
            });
          }
        }
        combined.sort((a, b) => b.blockNumber - a.blockNumber);
        setEventLogs(combined.slice(0, 40));
      }
    } catch (err) {
      console.error("Failed to fetch state:", err);
    }
  }, [account, readProvider]);

  useEffect(() => {
    fetchOnchainState();
    const id = setInterval(fetchOnchainState, 5000);
    return () => clearInterval(id);
  }, [fetchOnchainState]);

  const switchToTargetNetwork = useCallback(async () => {
    if (!window.ethereum) return;
    try {
      await window.ethereum.request({
        method: "wallet_switchEthereumChain",
        params: [{ chainId: TARGET_CHAIN_HEX }],
      });
    } catch (err: unknown) {
      const code = (err as { code?: number })?.code;
      if (code === 4902) {
        await window.ethereum.request({
          method: "wallet_addEthereumChain",
          params: [
            {
              chainId: TARGET_CHAIN_HEX,
              chainName: "Base Sepolia",
              nativeCurrency: { name: "ETH", symbol: "ETH", decimals: 18 },
              rpcUrls: [TARGET_RPC_URL],
              blockExplorerUrls: ["https://sepolia.basescan.org"],
            },
          ],
        });
      }
    }
  }, []);

  const connectWallet = useCallback(async () => {
    setErrorMsg(null);
    if (!window.ethereum) {
      setErrorMsg("Chưa phát hiện MetaMask trên trình duyệt.");
      return;
    }
    try {
      const provider = new ethers.BrowserProvider(window.ethereum);
      await provider.send("eth_requestAccounts", []);
      await switchToTargetNetwork();
      const network = await provider.getNetwork();
      const signer = await provider.getSigner();
      setAccount(await signer.getAddress());
      setChainId(Number(network.chainId));
    } catch (err: unknown) {
      setErrorMsg((err as Error)?.message || "Không thể kết nối MetaMask.");
    }
  }, [switchToTargetNetwork]);

  useEffect(() => {
    if (!window.ethereum?.on) return;
    const handleAccounts = (accs: unknown) => {
      const arr = accs as string[];
      setAccount(arr[0] || null);
    };
    const handleChain = (hex: unknown) => {
      setChainId(parseInt(String(hex), 16));
    };
    window.ethereum.on("accountsChanged", handleAccounts);
    window.ethereum.on("chainChanged", handleChain);
    return () => {
      window.ethereum?.removeListener?.("accountsChanged", handleAccounts);
      window.ethereum?.removeListener?.("chainChanged", handleChain);
    };
  }, []);

  const getSignerContracts = async () => {
    if (!window.ethereum) throw new Error("Vui lòng cài MetaMask.");
    const provider = new ethers.BrowserProvider(window.ethereum);
    const network = await provider.getNetwork();
    if (Number(network.chainId) !== TARGET_CHAIN_ID) {
      await switchToTargetNetwork();
    }
    const signer = await provider.getSigner();
    const signerAddr = await signer.getAddress();
    const usdc = new ethers.Contract(MOCK_USDC_ADDRESS, MOCK_USDC_ABI, signer);
    const arena = new ethers.Contract(ARENA_ADDRESS, ARENA_ABI, signer);
    return { signerAddr, usdc, arena };
  };

  const runTx = async (label: string, fn: () => Promise<void>) => {
    setErrorMsg(null);
    setStatusMsg(`${label}...`);
    setIsBusy(true);
    try {
      await fn();
      await fetchOnchainState();
      setStatusMsg(`${label} thành công!`);
    } catch (err: unknown) {
      const msg = (err as { shortMessage?: string; message?: string })?.shortMessage ||
        (err as Error)?.message ||
        "Giao dịch thất bại";
      setErrorMsg(msg);
      setStatusMsg(null);
    } finally {
      setIsBusy(false);
    }
  };

  const handleClaimFaucet = () =>
    runTx("Claim 1,000,000 mUSDC Faucet", async () => {
      const { signerAddr, usdc } = await getSignerContracts();
      const tx = await usdc.mint(signerAddr, 1_000_000n * 1_000_000n);
      await tx.wait();
    });

  const handleJoinSlot = (slotId: number, tier: number) =>
    runTx(`Gia nhập Slot #${slotId}`, async () => {
      const { signerAddr, usdc, arena } = await getSignerContracts();
      const tierInfo = TIER_OPTIONS[tier];
      const allowance = (await usdc.allowance(signerAddr, ARENA_ADDRESS)) as bigint;
      if (allowance < tierInfo.units) {
        setStatusMsg("Bước 1/2: Approve mUSDC cho HawkDoveArena...");
        const appTx = await usdc.approve(ARENA_ADDRESS, ethers.MaxUint256);
        await appTx.wait();
      }
      setStatusMsg(`Bước 2/2: Gửi joinSlot(${slotId}, ${tierInfo.label})...`);
      const joinTx = await arena.joinSlot(slotId, tier);
      await joinTx.wait();
    });

  const handleCommit = (slotId: number, strategy: 0 | 1) =>
    runTx(`Commit chiến lược tại Slot #${slotId}`, async () => {
      const { signerAddr, arena } = await getSignerContracts();
      const activeRound = (await arena.round()) as bigint;
      const salt = ethers.hexlify(ethers.randomBytes(32));
      const commitHash = makeCommitHash(strategy, salt, signerAddr, activeRound);

      window.localStorage.setItem(
        getCommitStorageKey(activeRound, slotId, signerAddr),
        JSON.stringify({ strategy, salt, round: activeRound.toString(), slotId })
      );

      const tx = await arena.commitStrategy(slotId, commitHash);
      await tx.wait();
    });

  const handleReveal = (
    slotId: number,
    manualStrategy?: 0 | 1,
    manualSalt?: string
  ) =>
    runTx(`Reveal chiến lược tại Slot #${slotId}`, async () => {
      const { signerAddr, arena } = await getSignerContracts();
      const activeRound = (await arena.round()) as bigint;
      let strategy = manualStrategy;
      let salt = manualSalt;

      const raw = window.localStorage.getItem(
        getCommitStorageKey(activeRound, slotId, signerAddr)
      );
      if (raw) {
        const parsed = JSON.parse(raw) as { strategy: 0 | 1; salt: string };
        strategy = parsed.strategy;
        salt = parsed.salt;
      }

      if (strategy === undefined || !salt) {
        throw new Error("Không tìm thấy (strategy, salt) trong localStorage cho vòng này.");
      }

      const tx = await arena.revealStrategy(slotId, strategy, salt);
      await tx.wait();
    });

  const handleSettleRound = () =>
    runTx("Chốt vòng settleRound()", async () => {
      const { arena } = await getSignerContracts();
      const tx = await arena.settleRound();
      await tx.wait();
    });

  const handleWithdrawCapital = (slotId: number) =>
    runTx(`Rút vốn từ Slot #${slotId}`, async () => {
      const { arena } = await getSignerContracts();
      const tx = await arena.withdrawCapital(slotId);
      await tx.wait();
    });

  const userSlots = useMemo(() => {
    if (!account) return [];
    return slots.filter((s) => s.player.toLowerCase() === account.toLowerCase());
  }, [slots, account]);

  return (
    <div className="min-h-screen bg-slate-950 pb-12">
      <HeaderWalletBar
        account={account}
        chainId={chainId}
        ethBalance={ethBalance}
        usdcBalance={usdcBalance}
        isBusy={isBusy}
        onConnect={connectWallet}
        onClaimFaucet={handleClaimFaucet}
        onRefresh={fetchOnchainState}
      />

      <main className="mx-auto mt-6 flex max-w-7xl flex-col gap-5 px-4">
        {statusMsg && (
          <div className="rounded-lg border border-indigo-500/40 bg-indigo-950/50 px-4 py-2.5 text-xs font-medium text-indigo-200">
            {statusMsg}
          </div>
        )}
        {errorMsg && (
          <div className="rounded-lg border border-rose-500/40 bg-rose-950/50 px-4 py-2.5 text-xs font-medium text-rose-200">
            Lỗi: {errorMsg}
          </div>
        )}

        <DefiLlamaParamsPanel />

        <SpatialGrid3x3
          slots={slots}
          account={account}
          isBusy={isBusy}
          onJoinSlot={handleJoinSlot}
        />

        <PhaseControlAndLogs
          round={round}
          effectivePhase={effectivePhase}
          commitDeadline={commitDeadline}
          revealDeadline={revealDeadline}
          chainTimeOffset={chainTimeOffset}
          account={account}
          userSlots={userSlots}
          eventLogs={eventLogs}
          isBusy={isBusy}
          onCommit={handleCommit}
          onReveal={handleReveal}
          onRefreshPhase={fetchOnchainState}
          onSettleRound={handleSettleRound}
          onWithdrawCapital={handleWithdrawCapital}
        />
      </main>
    </div>
  );
}
