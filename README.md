# Cricket Trump Cards — ICC Rankings Multiplayer

Play **Cricket Trump Cards** with friends on different phones or laptops over your **local Wi-Fi** — zero extra installs required (uses Python's built-in standard library).

## Features
- **3 Switchable ICC Format Decks**: **ODI (109 players)**, **T20I (113 players)**, and **Test (104 players)** — **326 cards** across 241 unique international cricketers (batters, bowlers, and all-rounders)
- **Player Portraits**: Real cricketer portraits cached locally in `public/images/` (141/230 unique players fetched, with stylized country-colored initials fallbacks for the rest)
- **Stats Compared** (matching ICC Dec 2026 rankings):
  - **ICC Rank** ↓ *Lower wins* (e.g. `#1` beats `#2`)
  - **Runs** ↑ *Higher wins*
  - **Average** ↑ *Higher wins*
  - **Wickets** ↑ *Higher wins*
  - **Economy** ↓ *Lower wins* (non-bowlers showing `—` lose Economy to players with a real economy rate)
- **Local Wi-Fi Room Multiplayer** (2–6 players):
  - Create a room with a **4-letter code**
  - Hidden hands (anti-cheat: opponents' cards stay secret until showdown!)
  - **Tie / Clash Pot**: tied rounds pool cards until the next winner sweeps them all
  - **+ Add Bot** option in the lobby to test solo or fill an odd seat
- **Deck Album**: browse, filter by role (`All / Bat / Bowl / AR`), and search all 100+ players per format right from the top bar

## Play With Friends Anywhere (Without Same Wi-Fi!)

### Option 1: Instant Public HTTPS Link (Fastest — Free, No Signup)
1. Double-click **`share_online.bat`**.
2. A window opens and prints a public **`https://....lhr.life`** link (works on mobile data, other cities, anywhere!).
3. Open that link yourself and share it with friends — keep both windows open while playing.

### Option 2: Host 24/7 For Free on Render (PC can be off)
This repo includes **`render.yaml`** and **`Procfile`** (zero external Python dependencies):
1. Push this folder to a GitHub repository.
2. Go to [render.com](https://render.com) → **New → Blueprint** (or **Web Service**), connect your repo, and deploy — Render reads `render.yaml` automatically.
3. Share your permanent `https://cricket-trump-cards.onrender.com` link with friends!

## Play on Same Wi-Fi (Local Network)
1. Double-click **`start.bat`** (or run `python server.py` in this folder).
2. The server prints your Wi-Fi URL, for example:
   ```
   http://192.168.1.42:8000
   ```
3. On your PC, open `http://localhost:8000` (or the Wi-Fi URL) and tap **Create Game Room**.
4. Friends on the **same Wi-Fi** open the printed Wi-Fi URL in their phone/laptop browser, enter their name, and type your **4-letter room code**.
5. Pick **ODI**, **T20I**, or **Test** and deck size (**12**, **24**, **50**, or **100**), then press **Start Match**!

> **Windows Firewall tip:** If a friend's phone on Wi-Fi can't reach the URL, allow Python through Windows Defender Firewall on **Private** networks when prompted.

## Refreshing Rankings & Player Portraits
To rebuild the 100+ player decks from live ICC rankings + Wikipedia/ESPNcricinfo stats, then refresh portraits:
```bash
python scripts/build_full_deck.py
python scripts/fetch_images.py
```
