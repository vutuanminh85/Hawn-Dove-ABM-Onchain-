import json
import os
import random
import secrets
import time
from pathlib import Path

from dotenv import load_dotenv
from eth_account import Account
from web3 import Web3

# ==============================================================================
# CẤU HÌNH KẾT NỐI BASE SEPOLIA & HỢP ĐỒNG ĐÃ TRIỂN KHAI
# ==============================================================================
BASE_DIR = Path(__file__).resolve().parent.parent
BOT_DIR = Path(__file__).resolve().parent

load_dotenv(BASE_DIR / ".env")

BASE_SEPOLIA_CHAIN_ID = 84532
RPC_URL = os.getenv("BASE_SEPOLIA_RPC_URL", "https://sepolia.base.org")
DEPLOYER_PRIVATE_KEY = os.getenv("PRIVATE_KEY", "")

MOCK_USDC_ADDRESS = Web3.to_checksum_address(
    os.getenv("MOCK_USDC_ADDRESS", "0xCF2bb46D7167D92e70230B57e232Cf5ae75530B6")
)
ARENA_ADDRESS = Web3.to_checksum_address(
    os.getenv("ARENA_ADDRESS", "0x31A0e2a86445a98DBFD05cE8393d16518C87dd96")
)

USDC_ARTIFACT = BASE_DIR / "artifacts" / "contracts" / "MockUSDC.sol" / "MockUSDC.json"
ARENA_ARTIFACT = BASE_DIR / "artifacts" / "contracts" / "HawkDoveArena.sol" / "HawkDoveArena.json"

BOT_WALLETS_FILE = BOT_DIR / "bot_wallets.json"
BOT_SECRETS_FILE = BOT_DIR / "bot_secrets.json"
ROUND_LOGS_FILE = BASE_DIR / "deployments" / "round_logs.json"

MAX_BOTS = 8
PREFERRED_SLOTS = [1, 2, 3, 4, 5, 6, 7, 8, 0]  # Chừa Slot #0 cho người chơi thật trước
BOT_TIER_PLAN = [0, 1, 1, 2, 0, 1, 1, 2]         # 2 Small, 4 Mid, 2 Large

GAS_TOPUP_THRESHOLD_WEI = Web3.to_wei("0.0015", "ether")
GAS_TARGET_WEI = Web3.to_wei("0.003", "ether")

LAMBDA_IMITATION = 0.50
MU_MUTATION = 0.01
P_HAWK_ROUND1 = 0.45
COMMIT_SAFETY_BUFFER_SEC = 15
POLL_INTERVAL_SEC = 5

# Payoff theo đúng tham số đã deploy trên contract (6 decimals)
U_HH = -8_408_320_583
U_HD = 3_052_733_333
U_DH = 0
U_DD = 1_526_366_667


def load_json(path: Path, default):
    if path.exists():
        with open(path, "r", encoding="utf-8") as f:
            return json.load(f)
    return default


def save_json(path: Path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w", encoding="utf-8") as f:
        json.dump(data, f, indent=2, ensure_ascii=False)


def get_moore_neighbors(slot_id: int) -> list[int]:
    r, c = divmod(slot_id, 3)
    nbrs = []
    for dr in (-1, 0, 1):
        for dc in (-1, 0, 1):
            if dr == 0 and dc == 0:
                continue
            nr = (r + dr) % 3
            nc = (c + dc) % 3
            nbrs.append(nr * 3 + nc)
    return nbrs


def sign_and_send(w3: Web3, account, tx_builder, gas_multiplier: float = 1.2) -> tuple[str, dict]:
    nonce = w3.eth.get_transaction_count(account.address, "pending")
    tx = tx_builder.build_transaction({
        "from": account.address,
        "nonce": nonce,
        "chainId": BASE_SEPOLIA_CHAIN_ID,
    })
    if "gas" not in tx or tx["gas"] == 0:
        est_gas = w3.eth.estimate_gas(tx)
        tx["gas"] = int(est_gas * gas_multiplier)

    latest_block = w3.eth.get_block("latest")
    base_fee = latest_block.get("baseFeePerGas", Web3.to_wei("1", "gwei"))
    max_priority = Web3.to_wei("1", "gwei")
    tx["maxPriorityFeePerGas"] = max_priority
    tx["maxFeePerGas"] = base_fee * 2 + max_priority

    signed = account.sign_transaction(tx)
    raw_tx = getattr(signed, "raw_transaction", None) or signed.rawTransaction
    tx_hash = w3.eth.send_raw_transaction(raw_tx)
    receipt = w3.eth.wait_for_transaction_receipt(tx_hash, timeout=180)
    if receipt["status"] != 1:
        raise RuntimeError(f"Giao dịch bị revert: {tx_hash.hex()}")
    return tx_hash.hex(), dict(receipt)


def send_eth(w3: Web3, sender_account, to_addr: str, amount_wei: int) -> str:
    nonce = w3.eth.get_transaction_count(sender_account.address, "pending")
    latest_block = w3.eth.get_block("latest")
    base_fee = latest_block.get("baseFeePerGas", Web3.to_wei("1", "gwei"))
    max_priority = Web3.to_wei("1", "gwei")
    tx_for_estimate = {
        "from": sender_account.address,
        "to": Web3.to_checksum_address(to_addr),
        "value": amount_wei,
    }
    est_gas = w3.eth.estimate_gas(tx_for_estimate)
    tx = {
        "to": Web3.to_checksum_address(to_addr),
        "value": amount_wei,
        "gas": max(21000, int(est_gas * 1.2)),
        "maxPriorityFeePerGas": max_priority,
        "maxFeePerGas": base_fee * 2 + max_priority,
        "nonce": nonce,
        "chainId": BASE_SEPOLIA_CHAIN_ID,
    }
    signed = sender_account.sign_transaction(tx)
    raw_tx = getattr(signed, "raw_transaction", None) or signed.rawTransaction
    tx_hash = w3.eth.send_raw_transaction(raw_tx)
    receipt = w3.eth.wait_for_transaction_receipt(tx_hash, timeout=180)
    if receipt["status"] != 1:
        raise RuntimeError(f"Chuyển ETH cấp gas thất bại (Out of gas / Revert): {tx_hash.hex()}")
    return tx_hash.hex()


def ensure_bot_wallets() -> list[dict]:
    wallets = load_json(BOT_WALLETS_FILE, [])
    changed = False
    while len(wallets) < MAX_BOTS:
        idx = len(wallets)
        acct = Account.create()
        wallets.append({
            "name": f"Bot-DEX-{idx + 1}",
            "address": acct.address,
            "private_key": acct.key.hex(),
            "tier": BOT_TIER_PLAN[idx],
        })
        changed = True
    if changed:
        save_json(BOT_WALLETS_FILE, wallets)
        print(f"[INIT] Đã tạo {len(wallets)} ví Bot AI tại {BOT_WALLETS_FILE}")
    else:
        print(f"[INIT] Đã nạp {len(wallets)} ví Bot AI từ {BOT_WALLETS_FILE}")
    return wallets


def compute_round_payoffs(round_moves: list[dict]) -> dict[int, int]:
    """Tính payoff vòng trước theo công thức 8 hàng xóm Moore để phục vụ luật bắt chước."""
    active = [i for i, m in enumerate(round_moves) if m["committed"]]
    payoffs: dict[int, int] = {}
    for i in active:
        mi = round_moves[i]
        if not mi["revealed"]:
            payoffs[i] = U_HH
            continue
        si = mi["strategy"]
        nbrs = [j for j in get_moore_neighbors(i) if round_moves[j]["committed"]]
        if not nbrs:
            payoffs[i] = 0
            continue
        n_hawks = sum(
            1 for j in nbrs if (not round_moves[j]["revealed"] or round_moves[j]["strategy"] == 1)
        )
        n_doves = len(nbrs) - n_hawks
        if si == 1:
            payoffs[i] = (n_hawks * U_HH + n_doves * U_HD) // len(nbrs)
        else:
            payoffs[i] = (n_hawks * U_DH + n_doves * U_DD) // len(nbrs)
    return payoffs


def choose_strategy_moore(
    w3: Web3, arena, slot_id: int, current_round: int
) -> int:
    if current_round <= 1:
        return 1 if random.random() < P_HAWK_ROUND1 else 0

    prev_round = current_round - 1
    prev_moves = []
    for i in range(9):
        c_hash, committed, revealed, strat = arena.functions.roundMoves(prev_round, i).call()
        prev_moves.append({
            "committed": bool(committed),
            "revealed": bool(revealed),
            "strategy": int(strat),
        })

    if not prev_moves[slot_id]["committed"]:
        return 1 if random.random() < P_HAWK_ROUND1 else 0

    self_strat = prev_moves[slot_id]["strategy"] if prev_moves[slot_id]["revealed"] else 1
    if random.random() < MU_MUTATION:
        return 1 - self_strat

    if random.random() < LAMBDA_IMITATION:
        prev_payoffs = compute_round_payoffs(prev_moves)
        self_payoff = prev_payoffs.get(slot_id, 0)
        nbrs = [j for j in get_moore_neighbors(slot_id) if j in prev_payoffs]
        if nbrs:
            best_nbr = max(nbrs, key=lambda j: prev_payoffs[j])
            if prev_payoffs[best_nbr] > self_payoff:
                best_strat = prev_moves[best_nbr]["strategy"] if prev_moves[best_nbr]["revealed"] else 1
                return best_strat

    return self_strat


def fund_bots_if_needed(w3: Web3, deployer, usdc, arena, wallets: list[dict], tier_capitals: dict[int, int]):
    deployer_eth = w3.eth.get_balance(deployer.address)
    print(f"[FUND] Deployer {deployer.address} | Base Sepolia ETH = {Web3.from_wei(deployer_eth, 'ether'):.6f}")

    for bot in wallets:
        addr = Web3.to_checksum_address(bot["address"])
        bal_wei = w3.eth.get_balance(addr)
        if bal_wei < GAS_TOPUP_THRESHOLD_WEI:
            topup = GAS_TARGET_WEI - bal_wei
            if w3.eth.get_balance(deployer.address) > topup + Web3.to_wei("0.0005", "ether"):
                tx_h = send_eth(w3, deployer, addr, topup)
                print(f"  + Chuyển {Web3.from_wei(topup, 'ether'):.4f} ETH gas cho {bot['name']} ({addr}): {tx_h}")
            else:
                print(f"  ! Deployer không đủ Base Sepolia ETH để cấp gas cho {bot['name']}")

        needed_usdc = tier_capitals[bot["tier"]]
        usdc_bal = usdc.functions.balanceOf(addr).call()
        if usdc_bal < needed_usdc:
            mint_amt = needed_usdc - usdc_bal
            tx_h, _ = sign_and_send(w3, deployer, usdc.functions.mint(addr, mint_amt))
            print(f"  + Mint {mint_amt / 1e6:,.2f} mUSDC cho {bot['name']} ({addr}): {tx_h}")


def run_bot_loop():
    if not DEPLOYER_PRIVATE_KEY:
        raise RuntimeError("Thiếu PRIVATE_KEY trong tệp .env để cấp gas và mint mUSDC cho Bot AI.")

    w3 = Web3(Web3.HTTPProvider(RPC_URL))
    if not w3.is_connected():
        raise RuntimeError(f"Không thể kết nối tới RPC: {RPC_URL}")

    chain_id = w3.eth.chain_id
    if chain_id != BASE_SEPOLIA_CHAIN_ID:
        raise RuntimeError(f"Sai chainId: nhận {chain_id}, yêu cầu {BASE_SEPOLIA_CHAIN_ID} (Base Sepolia).")

    usdc_abi = load_json(USDC_ARTIFACT, {})["abi"]
    arena_abi = load_json(ARENA_ARTIFACT, {})["abi"]

    usdc = w3.eth.contract(address=MOCK_USDC_ADDRESS, abi=usdc_abi)
    arena = w3.eth.contract(address=ARENA_ADDRESS, abi=arena_abi)

    deployer = Account.from_key(DEPLOYER_PRIVATE_KEY)
    wallets = ensure_bot_wallets()
    secrets_store = load_json(BOT_SECRETS_FILE, {})
    round_logs = load_json(ROUND_LOGS_FILE, [])

    tier_capitals = {
        0: arena.functions.getTierCapital(0).call(),
        1: arena.functions.getTierCapital(1).call(),
        2: arena.functions.getTierCapital(2).call(),
    }

    fund_bots_if_needed(w3, deployer, usdc, arena, wallets, tier_capitals)

    bot_accounts = {
        Web3.to_checksum_address(b["address"]): (b, Account.from_key(b["private_key"]))
        for b in wallets
    }

    # Lưu tx hash theo từng vòng để ghi vào deployments/round_logs.json
    round_tx_tracker: dict[int, dict] = {}
    last_logged_phase: tuple[int, int] | None = None

    print(f"\n[BOT SERVICE] Đang lắng nghe HawkDoveArena tại {ARENA_ADDRESS} (Base Sepolia)...\n")

    while True:
        try:
            current_round = int(arena.functions.round().call())
            effective_phase = int(arena.functions.currentPhase().call())  # 0=COMMIT, 1=REVEAL, 2=SETTLED
            commit_deadline = int(arena.functions.commitDeadline().call())
            reveal_deadline = int(arena.functions.revealDeadline().call())
            chain_now = int(w3.eth.get_block("latest")["timestamp"])

            tracker = round_tx_tracker.setdefault(
                current_round, {"commits": [], "reveals": [], "joins": [], "settle_tx": None}
            )

            slots_state = []
            occupied_by_bot: dict[str, int] = {}
            empty_slots: list[int] = []

            for slot_id in range(9):
                player, tier, capital, bankrupt = arena.functions.slots(slot_id).call()
                player = Web3.to_checksum_address(player)
                slots_state.append({
                    "slotId": slot_id,
                    "player": player,
                    "tier": int(tier),
                    "capital": int(capital),
                    "bankrupt": bool(bankrupt),
                })
                if player == "0x0000000000000000000000000000000000000000":
                    empty_slots.append(slot_id)
                elif player in bot_accounts:
                    occupied_by_bot[player] = slot_id

            # 1) Tự động cho các bot còn rảnh gia nhập ô trống (ưu tiên slot 1..8, giữ slot 0 cho người chơi thật)
            ordered_empty = [s for s in PREFERRED_SLOTS if s in empty_slots]
            for bot_addr, (bot_meta, bot_acct) in bot_accounts.items():
                if bot_addr in occupied_by_bot:
                    continue
                if not ordered_empty:
                    break
                target_slot = ordered_empty.pop(0)
                tier = int(bot_meta["tier"])
                k0 = tier_capitals[tier]
                bal_usdc = usdc.functions.balanceOf(bot_addr).call()
                if bal_usdc < k0:
                    mint_tx, _ = sign_and_send(w3, deployer, usdc.functions.mint(bot_addr, k0 - bal_usdc))
                    print(f"[JOIN] Mint bổ sung mUSDC cho {bot_meta['name']}: {mint_tx}")

                allowance = usdc.functions.allowance(bot_addr, ARENA_ADDRESS).call()
                if allowance < k0:
                    app_tx, _ = sign_and_send(
                        w3, bot_acct, usdc.functions.approve(ARENA_ADDRESS, 2**256 - 1)
                    )
                    print(f"[JOIN] {bot_meta['name']} approve mUSDC: {app_tx}")

                join_tx, _ = sign_and_send(w3, bot_acct, arena.functions.joinSlot(target_slot, tier))
                tracker["joins"].append({"bot": bot_meta["name"], "slotId": target_slot, "txHash": join_tx})
                occupied_by_bot[bot_addr] = target_slot
                print(f"[JOIN] {bot_meta['name']} đã vào Slot #{target_slot} (Tier {tier}): {join_tx}")

            if last_logged_phase != (current_round, effective_phase):
                phase_name = {0: "COMMIT", 1: "REVEAL", 2: "SETTLED"}.get(effective_phase, str(effective_phase))
                print(
                    f"[ROUND {current_round}] Pha: {phase_name} | commitDeadline={commit_deadline} | "
                    f"revealDeadline={reveal_deadline} | chainNow={chain_now}"
                )
                last_logged_phase = (current_round, effective_phase)

            # 2) Pha COMMIT: gửi commitStrategy nếu còn > 15s trước commitDeadline
            if effective_phase == 0 and (commit_deadline - chain_now) > COMMIT_SAFETY_BUFFER_SEC:
                for bot_addr, slot_id in occupied_by_bot.items():
                    s_info = slots_state[slot_id]
                    if s_info["bankrupt"]:
                        continue
                    _, committed, _, _ = arena.functions.roundMoves(current_round, slot_id).call()
                    if committed:
                        continue

                    bot_meta, bot_acct = bot_accounts[bot_addr]
                    strategy = choose_strategy_moore(w3, arena, slot_id, current_round)
                    salt_bytes = secrets.token_bytes(32)
                    salt_hex = "0x" + salt_bytes.hex()
                    commit_hash = Web3.solidity_keccak(
                        ["uint8", "bytes32", "address", "uint256"],
                        [strategy, salt_bytes, bot_addr, current_round],
                    )

                    secret_key = f"{current_round}:{slot_id}"
                    secrets_store[secret_key] = {
                        "round": current_round,
                        "slotId": slot_id,
                        "bot": bot_meta["name"],
                        "address": bot_addr,
                        "strategy": strategy,
                        "salt": salt_hex,
                        "commitHash": "0x" + commit_hash.hex(),
                    }
                    save_json(BOT_SECRETS_FILE, secrets_store)

                    tx_h, _ = sign_and_send(
                        w3, bot_acct, arena.functions.commitStrategy(slot_id, commit_hash)
                    )
                    tracker["commits"].append({
                        "bot": bot_meta["name"], "slotId": slot_id, "strategy": strategy, "txHash": tx_h
                    })
                    strat_label = "HAWK(1)" if strategy == 1 else "DOVE(0)"
                    print(f"[COMMIT][R{current_round}] {bot_meta['name']} (Slot #{slot_id}) -> {strat_label}: {tx_h}")

            # 3) Pha REVEAL (contract tự chuyển sang REVEAL ngay khi block.timestamp > commitDeadline)
            elif effective_phase == 1 and chain_now <= reveal_deadline:
                for bot_addr, slot_id in occupied_by_bot.items():
                    s_info = slots_state[slot_id]
                    if s_info["bankrupt"]:
                        continue
                    _, committed, revealed, _ = arena.functions.roundMoves(current_round, slot_id).call()
                    if not committed or revealed:
                        continue

                    bot_meta, bot_acct = bot_accounts[bot_addr]
                    secret_key = f"{current_round}:{slot_id}"
                    secret = secrets_store.get(secret_key)
                    if not secret:
                        print(f"[WARN] Thiếu secret cho {secret_key} trong {BOT_SECRETS_FILE}")
                        continue

                    tx_h, _ = sign_and_send(
                        w3,
                        bot_acct,
                        arena.functions.revealStrategy(
                            slot_id, int(secret["strategy"]), bytes.fromhex(secret["salt"][2:])
                        ),
                    )
                    tracker["reveals"].append({
                        "bot": bot_meta["name"], "slotId": slot_id, "strategy": secret["strategy"], "txHash": tx_h
                    })
                    print(f"[REVEAL][R{current_round}] {bot_meta['name']} (Slot #{slot_id}): {tx_h}")

            # 4) Hết hạn REVEAL -> gọi settleRound() và xuất log nghiên cứu
            elif chain_now > reveal_deadline:
                settle_tx, receipt = sign_and_send(w3, deployer, arena.functions.settleRound())
                tracker["settle_tx"] = settle_tx

                settled_events = arena.events.RoundSettled().process_receipt(receipt)
                bankrupt_events = arena.events.FirmBankrupt().process_receipt(receipt)

                summary_ev = settled_events[0]["args"] if settled_events else {}
                post_slots = []
                for sid in range(9):
                    pl, tr, cap, bk = arena.functions.slots(sid).call()
                    post_slots.append({
                        "slotId": sid,
                        "player": pl,
                        "tier": int(tr),
                        "capitalUSD": round(int(cap) / 1e6, 6),
                        "bankrupt": bool(bk),
                    })

                log_entry = {
                    "round": current_round,
                    "timestamp": int(time.time()),
                    "settleTxHash": settle_tx,
                    "gasUsed": int(receipt.get("gasUsed", 0)),
                    "hawkCount": int(summary_ev.get("hawkCount", 0)),
                    "doveCount": int(summary_ev.get("doveCount", 0)),
                    "bankruptCount": int(summary_ev.get("bankruptCount", 0)),
                    "bankruptEvents": [
                        {
                            "slotId": int(ev["args"]["slotId"]),
                            "player": ev["args"]["player"],
                            "finalCapitalUSD": round(int(ev["args"]["finalCapital"]) / 1e6, 6),
                        }
                        for ev in bankrupt_events
                    ],
                    "transactions": tracker,
                    "slotsAfterRound": post_slots,
                }
                round_logs.append(log_entry)
                save_json(ROUND_LOGS_FILE, round_logs)
                print(
                    f"[SETTLE][R{current_round}] Hoàn tất! Hawks={log_entry['hawkCount']} | "
                    f"Doves={log_entry['doveCount']} | Bankrupt={log_entry['bankruptCount']} | Tx: {settle_tx}"
                )
                print(f"  -> Đã lưu log vào {ROUND_LOGS_FILE}")

        except KeyboardInterrupt:
            print("\n[BOT SERVICE] Đã dừng theo yêu cầu người dùng.")
            break
        except Exception as exc:
            print(f"[ERROR] Lỗi trong vòng lặp bot: {exc}")

        time.sleep(POLL_INTERVAL_SEC)


if __name__ == "__main__":
    run_bot_loop()
