# 🚀 NARA Miner v2 - Grok Edition (xAI)

**Miner otomatis untuk NARA Quest** dengan fitur:
- **Auto Create Wallet** (bisa buat puluhan wallet sekaligus)
- Grok (xAI) sebagai AI answer (lebih cepat & akurat)
- Submit **serentak** ke semua wallet → win rate jauh lebih tinggi
- Auto skip round buruk (staked / expired / slots habis)
- Auto transfer saldo ke main wallet
- Notifikasi Telegram real-time

Semua dalam **1 file Python saja** — tinggal copy-paste!

## ✨ Fitur Terbaru
- `--create-wallets N` → buat N wallet otomatis
- Pakai Grok API (xAI) bukan OpenAI
- Wallet di-generate di `~/.config/nara/wallets/`
- Support unlimited wallet (tinggal ubah `NUM_WALLETS`)

## 📋 Cara Pakai

### 1. Install Prerequisites
```bash
# Pastikan naracli sudah terinstall
npm install -g naracli   # atau ikuti instruksi resmi NARA

# Buat folder wallet (otomatis juga)
mkdir -p ~/.config/nara/wallets
