#!/usr/bin/env python3
"""
NARA Miner v2 - Grok Edition (xAI API) + Auto Wallet Creator
============================================================

Fitur lengkap:
- Auto create wallet (bisa dipanggil langsung via CLI)
- Poll quest setiap 1 detik
- Grok (xAI) answer SEKALI per round
- Submit SERENTAK ke semua wallet
- Auto skip staked/expired/slots=0
- Auto transfer ke main wallet
- Notifikasi Telegram
- Semua dalam SATU FILE saja

Siap di-upload ke GitHub!
"""

import asyncio
import argparse
import json
import os
import re
import time
import urllib.request
from datetime import datetime, timezone

# ══════════════════════════════════════════
# CONFIG - EDIT SESUAI KEBUTUHAN
# ══════════════════════════════════════════

# xAI Grok API Key (dapatkan di https://console.x.ai)
XAI_API_KEY = os.environ.get("XAI_API_KEY", "")

# Wallet utama (untuk auto transfer)
MAIN_WALLET = "GANTI_DENGAN_MAIN_WALLET_LO"

# Jumlah wallet yang mau digunakan/dibuat
NUM_WALLETS = 10

# Folder wallet (otomatis dibuat jika belum ada)
WALLET_DIR = os.path.expanduser("~/.config/nara/wallets")

# Path naracli (sesuaikan dengan instalasi Node kamu)
NARACLI = os.path.expanduser("~/.nvm/versions/node/v22.22.1/bin/naracli")

# Setting lain
DETECTOR_INTERVAL = 1.0   # detik
MIN_TIME_SECS     = 10    # skip kalau sisa < 10 detik
AUTO_TRANSFER     = 0.5   # transfer otomatis kalau >= 0.5 NARA

# Telegram (kosongkan kalau tidak pakai)
TELEGRAM_TOKEN    = "GANTI_BOT_TOKEN"
TELEGRAM_CHAT_ID  = "GANTI_CHAT_ID"

# Grok model (bisa diganti sesuai yang tersedia di xAI)
GROK_MODEL        = "grok-4-0709"

# ══════════════════════════════════════════

def ts():
    return datetime.now(timezone.utc).strftime("%H:%M:%S")

def notify(msg: str):
    if not TELEGRAM_TOKEN or not TELEGRAM_CHAT_ID:
        return
    try:
        url = f"https://api.telegram.org/bot{TELEGRAM_TOKEN}/sendMessage"
        data = json.dumps({
            "chat_id": TELEGRAM_CHAT_ID,
            "text": msg,
            "parse_mode": "HTML"
        }).encode()
        req = urllib.request.Request(url, data=data, headers={"Content-Type": "application/json"})
        urllib.request.urlopen(req, timeout=5)
    except:
        pass

async def naracli_cmd(args: list, wallet_path: str = None, timeout: int = 20):
    cmd = [NARACLI]
    if wallet_path:
        cmd += ["-w", wallet_path]
    cmd += args
    try:
        proc = await asyncio.create_subprocess_exec(
            *cmd,
            stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.PIPE,
            env={**os.environ, "XAI_API_KEY": XAI_API_KEY}
        )
        stdout, _ = await asyncio.wait_for(proc.communicate(), timeout=timeout)
        return stdout.decode().strip()
    except Exception:
        return ""

def get_wallet_paths():
    """Generate list wallet paths + buat folder jika belum ada"""
    os.makedirs(WALLET_DIR, exist_ok=True)
    return [os.path.join(WALLET_DIR, f"wallet-{i}.json") for i in range(1, NUM_WALLETS + 1)]

async def create_wallets(count: int):
    """Auto create wallet baru (dipanggil via CLI --create-wallets)"""
    os.makedirs(WALLET_DIR, exist_ok=True)
    created = 0
    for i in range(1, count + 1):
        path = os.path.join(WALLET_DIR, f"wallet-{i}.json")
        if os.path.exists(path):
            print(f"[{ts()}] ⏭️  Wallet {i} sudah ada, skip")
            continue

        print(f"[{ts()}] 🛠️  Creating wallet-{i}.json ...")
        result = await naracli_cmd(["wallet", "create", "-o", path], timeout=15)
        if "created" in result.lower() or os.path.exists(path):
            print(f"[{ts()}] ✅ Wallet {i} berhasil dibuat")
            created += 1
        else:
            print(f"[{ts()}] ❌ Gagal create wallet {i}: {result[:100]}")
    print(f"[{ts()}] 🎉 Selesai! {created} wallet baru dibuat.")
    return created

def parse_seconds(time_str: str) -> int:
    secs = 0
    m = re.search(r'(\d+)m', time_str)
    s = re.search(r'(\d+)s', time_str)
    if m: secs += int(m.group(1)) * 60
    if s: secs += int(s.group(1))
    return secs

async def get_grok_answer(question: str) -> str:
    def _call():
        payload = {
            "model": GROK_MODEL,
            "max_tokens": 80,
            "temperature": 0,
            "messages": [{
                "role": "user",
                "content": (
                    "Answer this trivia question. Rules:\n"
                    "- If multiple choice (A/B/C/D or listed options), reply ONLY the letter or exact option text\n"
                    "- If open question, reply ONLY the exact answer\n"
                    "- NO explanation, NO punctuation, NO extra words\n"
                    "- Full exact proper noun spelling\n\n"
                    f"Question: {question}"
                )
            }]
        }
        req = urllib.request.Request(
            "https://api.x.ai/v1/chat/completions",
            data=json.dumps(payload).encode(),
            headers={
                "Authorization": f"Bearer {XAI_API_KEY}",
                "Content-Type": "application/json"
            }
        )
        with urllib.request.urlopen(req, timeout=15) as resp:
            data = json.loads(resp.read())
            return data["choices"][0]["message"]["content"].strip()

    try:
        loop = asyncio.get_event_loop()
        return await asyncio.wait_for(loop.run_in_executor(None, _call), timeout=18)
    except Exception as e:
        print(f"[{ts()}] ⚠️ Grok API error: {e}")
        return ""

async def get_balance(wallet_path: str = None) -> float:
    if wallet_path:
        out = await naracli_cmd(["balance"], wallet_path=wallet_path, timeout=10)
    else:
        out = await naracli_cmd(["balance", MAIN_WALLET], timeout=10)
    try:
        for line in out.splitlines():
            if "Balance:" in line:
                return float(line.split("Balance:")[1].strip().split()[0])
        return float(out.strip().split()[0])
    except:
        return 0.0

async def auto_transfer(wallet_num: int, wallet_path: str):
    bal = await get_balance(wallet_path)
    if bal >= AUTO_TRANSFER:
        amount = round(bal - 0.001, 6)
        if amount <= 0:
            return
        print(f"[{ts()}][W{wallet_num:02d}] 💸 Transfer {amount:.4f} NARA → main")
        await naracli_cmd(["transfer", MAIN_WALLET, str(amount)], wallet_path=wallet_path, timeout=30)
        main_bal = await get_balance()
        notify(f"💸 Auto Transfer W{wallet_num}\n+{amount:.4f} NARA → Main\n🏦 Main: {main_bal:.4f} NARA\n⏰ {ts()} UTC")

async def submit_wallet(wallet_num: int, answer: str, round_id: str, question: str):
    wallet_paths = get_wallet_paths()
    wallet_path = wallet_paths[wallet_num - 1]
    t0 = time.monotonic()
    result = await naracli_cmd(["quest", "submit", answer], wallet_path=wallet_path, timeout=25)
    elapsed = int((time.monotonic() - t0) * 1000)

    if "orrect" in result and "In" not in result:
        print(f"[{ts()}][W{wallet_num:02d}] ✅ Correct! ({elapsed}ms)")
        bal = await get_balance(wallet_path)
        notify(f"⛏️ Quest Berhasil! W{wallet_num}\n💡 Q: {question[:60]}...\n✅ Jawaban: {answer}\n👛 W{wallet_num}: {bal:.4f} NARA\n⏰ {ts()} UTC")
        await auto_transfer(wallet_num, wallet_path)
    elif "ncorrect" in result or "wrong" in result.lower():
        print(f"[{ts()}][W{wallet_num:02d}] ❌ Incorrect ({elapsed}ms)")
    else:
        print(f"[{ts()}][W{wallet_num:02d}] ⚠️ {result[:80]} ({elapsed}ms)")

async def submit_all(answer: str, round_id: str, question: str):
    tasks = [submit_wallet(i + 1, answer, round_id, question) for i in range(NUM_WALLETS)]
    await asyncio.gather(*tasks)

async def quest_detector():
    wallet_paths = get_wallet_paths()
    reference_wallet = wallet_paths[0]
    last_round_id = None

    print(f"[{ts()}] 🔍 Quest Detector started | Poll: {DETECTOR_INTERVAL}s | Wallets: {NUM_WALLETS}")

    while True:
        try:
            raw = await naracli_cmd(["quest", "get", "--json"], wallet_path=reference_wallet, timeout=8)
            if not raw:
                await asyncio.sleep(DETECTOR_INTERVAL)
                continue

            quest = json.loads(raw)
            round_id = str(quest.get("round", ""))
            expired = quest.get("expired", True)
            stake_req = quest.get("stakeRequired", True)
            slots = quest.get("remainingRewardSlots", 0)
            time_rem = quest.get("timeRemaining", "0s")
            question = quest.get("question", "")
            reward = quest.get("rewardPerWinner", "?")

            secs = parse_seconds(time_rem)

            if expired or stake_req or slots == 0 or secs < MIN_TIME_SECS:
                await asyncio.sleep(DETECTOR_INTERVAL)
                continue

            if round_id != last_round_id:
                last_round_id = round_id
                print(f"\n[{ts()}] 🆕 ROUND {round_id} | {time_rem} | 💰 {reward} | Slots: {slots}")
                print(f"[{ts()}] ❓ {question}")

                t0 = time.monotonic()
                print(f"[{ts()}] 🤖 Asking Grok...")
                answer = await get_grok_answer(question)
                ai_ms = int((time.monotonic() - t0) * 1000)

                if not answer:
                    print(f"[{ts()}] ⚠️ No answer from Grok, skip")
                    await asyncio.sleep(DETECTOR_INTERVAL)
                    continue

                print(f"[{ts()}] 💡 Answer: '{answer}' ({ai_ms}ms)")
                print(f"[{ts()}] ⚡ Submit {NUM_WALLETS} wallets serentak...")
                await submit_all(answer, round_id, question)

        except json.JSONDecodeError:
            pass
        except Exception as e:
            print(f"[{ts()}] ⚠️ Error: {e}")

        await asyncio.sleep(DETECTOR_INTERVAL)

async def main():
    print("=" * 65)
    print("⛏️  NARA Miner v2 — Grok Edition (xAI) + Auto Wallet Creator")
    print(f"   Wallets     : {NUM_WALLETS}")
    print(f"   Poll        : {DETECTOR_INTERVAL}s")
    print(f"   Min time    : {MIN_TIME_SECS}s")
    print(f"   Auto transfer: >= {AUTO_TRANSFER} NARA")
    print(f"   Grok Model  : {GROK_MODEL}")
    print("=" * 65)

    if not XAI_API_KEY:
        print("❌ XAI_API_KEY belum di-set! Jalankan:")
        print("   export XAI_API_KEY=sk-...")
        return

    await quest_detector()

if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="NARA Miner v2 - Grok Edition")
    parser.add_argument("--create-wallets", type=int, metavar="N",
                        help="Auto create N wallet baru (contoh: --create-wallets 20)")
    args = parser.parse_args()

    if args.create_wallets:
        asyncio.run(create_wallets(args.create_wallets))
    else:
        asyncio.run(main())
