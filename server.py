"""Zero-dependency local Wi-Fi multiplayer server for Cricket Trump Cards.

Run:
    python server.py
Then open the printed URL (e.g. http://192.168.1.25:8000) on phones/laptops
connected to the same Wi-Fi network.
"""

from __future__ import annotations

import json
import mimetypes
import os
import random
import secrets
import socket
import string
import sys
import threading
import time
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any
from urllib.parse import parse_qs, urlparse

ROOT = Path(__file__).resolve().parent
PUBLIC_DIR = ROOT / "public"
DATA_FILE = ROOT / "data" / "players.json"
MANIFEST_FILE = PUBLIC_DIR / "images" / "manifest.json"

STAT_RULES = {
    "iccRank": {"label": "ICC Rank", "higherWins": False},
    "runs": {"label": "Runs", "higherWins": True},
    "average": {"label": "Average", "higherWins": True},
    "wickets": {"label": "Wickets", "higherWins": True},
    "economy": {"label": "Economy", "higherWins": False},
}

BOT_NAMES = ["Virat Bot", "Dhoni Bot", "Ponting Bot", "Steyn Bot", "Bumrah Bot", "Root Bot"]
AVATAR_COLORS = ["#f59e0b", "#38bdf8", "#10b981", "#f43f5e", "#a855f7", "#eab308", "#06b6d4", "#fb923c"]

PORT_DEFAULT = int(os.environ.get("PORT", "8000"))
ROOM_TTL_SECONDS = 60 * 60 * 4  # 4 hours


def load_game_data() -> dict[str, Any]:
    raw = json.loads(DATA_FILE.read_text(encoding="utf-8"))
    manifest: dict[str, str] = {}
    if MANIFEST_FILE.exists():
        try:
            manifest = json.loads(MANIFEST_FILE.read_text(encoding="utf-8"))
        except Exception:
            manifest = {}

    for fmt_data in raw["formats"].values():
        for p in fmt_data["players"]:
            p["image"] = manifest.get(p["id"])
    return raw


def get_lan_ip() -> str:
    try:
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
            s.connect(("8.8.8.8", 80))
            ip = s.getsockname()[0]
            if ip and not ip.startswith("127."):
                return ip
    except Exception:
        pass
    try:
        ip = socket.gethostbyname(socket.gethostname())
        if ip and not ip.startswith("127."):
            return ip
    except Exception:
        pass
    return "127.0.0.1"


def compare_cards(stat: str, card_a: dict[str, Any], card_b: dict[str, Any]) -> int:
    """Return >0 if card_a beats card_b, <0 if card_b beats card_a, 0 if tie."""
    val_a = card_a.get(stat)
    val_b = card_b.get(stat)

    # Special cricket rule: for Economy (lower wins), null / non-bowler always loses
    # to a player who actually has a bowling economy.
    if stat == "economy":
        if val_a is None and val_b is None:
            return 0
        if val_a is None:
            return -1
        if val_b is None:
            return 1

    if val_a is None and val_b is None:
        return 0
    if val_a is None:
        return -1
    if val_b is None:
        return 1

    if val_a == val_b:
        return 0

    higher_wins = STAT_RULES[stat]["higherWins"]
    if higher_wins:
        return 1 if val_a > val_b else -1
    return 1 if val_a < val_b else -1


def pick_bot_stat(card: dict[str, Any], fmt: str) -> str:
    """Pick a reasonably smart stat for an AI bot."""
    scores: dict[str, float] = {}

    # Lower rank is better
    rank = card.get("iccRank", 10)
    scores["iccRank"] = max(0.0, (12 - rank) / 11.0)

    if fmt == "TEST":
        scores["runs"] = min(1.0, (card.get("runs") or 0) / 11000.0)
        scores["average"] = min(1.0, (card.get("average") or 0) / 55.0)
        scores["wickets"] = min(1.0, (card.get("wickets") or 0) / 360.0)
        econ = card.get("economy")
        scores["economy"] = max(0.0, (4.2 - econ) / 1.8) if econ is not None else -1.0
    elif fmt == "ODI":
        scores["runs"] = min(1.0, (card.get("runs") or 0) / 8000.0)
        scores["average"] = min(1.0, (card.get("average") or 0) / 58.0)
        scores["wickets"] = min(1.0, (card.get("wickets") or 0) / 180.0)
        econ = card.get("economy")
        scores["economy"] = max(0.0, (6.2 - econ) / 2.6) if econ is not None else -1.0
    else:  # T20I
        scores["runs"] = min(1.0, (card.get("runs") or 0) / 3200.0)
        scores["average"] = min(1.0, (card.get("average") or 0) / 36.0)
        scores["wickets"] = min(1.0, (card.get("wickets") or 0) / 160.0)
        econ = card.get("economy")
        scores["economy"] = max(0.0, (8.8 - econ) / 2.9) if econ is not None else -1.0

    # Slight randomness so bots feel fun & human
    weighted = [(k, v + random.uniform(-0.1, 0.14)) for k, v in scores.items() if v >= 0]
    weighted.sort(key=lambda item: item[1], reverse=True)
    return weighted[0][0] if weighted else "runs"


class PlayerState:
    def __init__(self, pid: str, name: str, token: str, color: str, is_bot: bool = False):
        self.id = pid
        self.name = name
        self.token = token
        self.color = color
        self.is_bot = is_bot
        self.hand: list[dict[str, Any]] = []
        self.rounds_won = 0
        self.connected_at = time.time()

    def public_summary(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "name": self.name,
            "color": self.color,
            "isBot": self.is_bot,
            "cardCount": len(self.hand),
            "roundsWon": self.rounds_won,
            "eliminated": len(self.hand) == 0,
        }


VALID_DECK_SIZES = (12, 24, 50, 100)


class Room:
    def __init__(self, code: str, host: PlayerState, fmt: str = "ODI", deck_size: int = 24):
        self.code = code
        self.host_id = host.id
        self.format = fmt if fmt in GAME_DATA["formats"] else "ODI"
        self.deck_size = deck_size if deck_size in VALID_DECK_SIZES else 24
        self.players: list[PlayerState] = [host]
        self.phase = "lobby"  # lobby | playing | reveal | finished
        self.turn_player_id: str | None = None
        self.pot: list[dict[str, Any]] = []
        self.round_number = 0
        self.last_reveal: dict[str, Any] | None = None
        self.winner_id: str | None = None
        self.version = 1
        self.updated_at = time.time()
        self.cond = threading.Condition()
        self.bot_timer: threading.Timer | None = None

    def touch(self) -> None:
        self.version += 1
        self.updated_at = time.time()
        self.cond.notify_all()

    def cancel_bot_timer(self) -> None:
        if self.bot_timer is not None:
            self.bot_timer.cancel()
            self.bot_timer = None

    def find_player(self, pid: str) -> PlayerState | None:
        for p in self.players:
            if p.id == pid:
                return p
        return None

    def find_by_token(self, token: str) -> PlayerState | None:
        for p in self.players:
            if secrets.compare_digest(p.token, token):
                return p
        return None

    def active_players(self) -> list[PlayerState]:
        return [p for p in self.players if len(p.hand) > 0]

    def schedule_bot_action(self, delay: float = 1.6) -> None:
        self.cancel_bot_timer()
        if self.phase == "playing" and self.turn_player_id:
            turn_p = self.find_player(self.turn_player_id)
            if turn_p and turn_p.is_bot and len(turn_p.hand) > 0:
                self.bot_timer = threading.Timer(delay, self._run_bot_turn)
                self.bot_timer.daemon = True
                self.bot_timer.start()
        elif self.phase == "reveal":
            # Auto-advance if all remaining active players are bots (or after long pause? No, let humans tap Next!)
            active = self.active_players()
            if active and all(p.is_bot for p in active):
                self.bot_timer = threading.Timer(2.0, self._run_bot_advance)
                self.bot_timer.daemon = True
                self.bot_timer.start()

    def _run_bot_turn(self) -> None:
        with self.cond:
            if self.phase != "playing" or not self.turn_player_id:
                return
            turn_p = self.find_player(self.turn_player_id)
            if not turn_p or not turn_p.is_bot or not turn_p.hand:
                return
            stat = pick_bot_stat(turn_p.hand[0], self.format)
            self._resolve_play(turn_p, stat)

    def _run_bot_advance(self) -> None:
        with self.cond:
            if self.phase == "reveal":
                self._advance_after_reveal()

    def start_game(self) -> tuple[bool, str]:
        if len(self.players) < 2:
            return False, "Need at least 2 players (or add a Bot) to start!"

        fmt_players = GAME_DATA["formats"][self.format]["players"]
        pool = [dict(c) for c in fmt_players]
        random.shuffle(pool)

        # Ensure fair equal hands for every player
        target_total = min(self.deck_size, len(pool))
        cards_each = target_total // len(self.players)
        if cards_each < 2:
            cards_each = len(pool) // len(self.players)
        deal_count = cards_each * len(self.players)
        deal_pool = pool[:deal_count]

        for idx, p in enumerate(self.players):
            p.hand = deal_pool[idx * cards_each : (idx + 1) * cards_each]
            p.rounds_won = 0

        self.pot = []
        self.round_number = 1
        self.last_reveal = None
        self.winner_id = None
        self.phase = "playing"
        starter = random.choice(self.players)
        self.turn_player_id = starter.id
        self.touch()
        self.schedule_bot_action(1.5)
        return True, "Game started"

    def play_stat(self, actor: PlayerState, stat: str) -> tuple[bool, str]:
        if self.phase != "playing":
            return False, "Round is not waiting for a stat choice."
        if actor.id != self.turn_player_id:
            return False, "It is not your turn."
        if stat not in STAT_RULES:
            return False, "Invalid stat selected."
        if not actor.hand:
            return False, "You have no cards left."
        self._resolve_play(actor, stat)
        return True, "Played"

    def _resolve_play(self, caller: PlayerState, stat: str) -> None:
        contenders = [p for p in self.players if len(p.hand) > 0]
        if len(contenders) < 2:
            self._finish_game()
            return

        shown_cards: list[dict[str, Any]] = []
        drawn_map: dict[str, dict[str, Any]] = {}
        for p in contenders:
            card = p.hand.pop(0)
            drawn_map[p.id] = card
            shown_cards.append(
                {
                    "playerId": p.id,
                    "playerName": p.name,
                    "playerColor": p.color,
                    "isBot": p.is_bot,
                    "card": card,
                    "value": card.get(stat),
                }
            )

        # Find best card(s)
        best_players: list[PlayerState] = [contenders[0]]
        for p in contenders[1:]:
            cmp_val = compare_cards(stat, drawn_map[p.id], drawn_map[best_players[0].id])
            if cmp_val > 0:
                best_players = [p]
            elif cmp_val == 0:
                best_players.append(p)

        round_cards = list(drawn_map.values())
        random.shuffle(round_cards)

        is_tie = len(best_players) > 1
        winner_id = None
        winner_name = None
        cards_awarded = 0

        if is_tie:
            self.pot.extend(round_cards)
            # Keep the same caller if they still have cards; else pick first tied player with cards
            tied_with_cards = [p for p in best_players if len(p.hand) > 0]
            if caller.hand:
                next_turn = caller.id
            elif tied_with_cards:
                next_turn = tied_with_cards[0].id
            else:
                remaining = self.active_players()
                next_turn = remaining[0].id if remaining else caller.id
            self.turn_player_id = next_turn
        else:
            winner = best_players[0]
            won_stack = self.pot + round_cards
            cards_awarded = len(won_stack)
            self.pot = []
            winner.hand.extend(won_stack)
            winner.rounds_won += 1
            winner_id = winner.id
            winner_name = winner.name
            self.turn_player_id = winner.id

        self.last_reveal = {
            "roundNumber": self.round_number,
            "callerId": caller.id,
            "callerName": caller.name,
            "stat": stat,
            "statLabel": STAT_RULES[stat]["label"],
            "higherWins": STAT_RULES[stat]["higherWins"],
            "isTie": is_tie,
            "tiedPlayerIds": [p.id for p in best_players] if is_tie else [],
            "winnerId": winner_id,
            "winnerName": winner_name,
            "cardsAwarded": cards_awarded,
            "potSizeAfter": len(self.pot),
            "entries": shown_cards,
        }

        # Check if game ended right after this round
        active_after = self.active_players()
        self.phase = "reveal"
        self.touch()

        if len(active_after) <= 1:
            # Stay on reveal briefly so everyone sees the final winning showdown;
            # clicking Next Round transitions to the champion celebration!
            self.winner_id = active_after[0].id if active_after else winner_id
        self.schedule_bot_action(2.2)

    def advance_round(self) -> tuple[bool, str]:
        if self.phase != "reveal":
            return False, "Not in reveal state."
        self._advance_after_reveal()
        return True, "Advanced"

    def _advance_after_reveal(self) -> None:
        active = self.active_players()
        if len(active) <= 1:
            self._finish_game()
            return

        # Make sure turn player still has cards
        turn_p = self.find_player(self.turn_player_id or "")
        if not turn_p or len(turn_p.hand) == 0:
            self.turn_player_id = active[0].id

        self.round_number += 1
        self.phase = "playing"
        self.touch()
        self.schedule_bot_action(1.5)

    def _finish_game(self) -> None:
        self.cancel_bot_timer()
        active = self.active_players()
        if active:
            self.winner_id = active[0].id
        elif self.players:
            # Edge case: everyone emptied into pot simultaneously -> most rounds won
            top = max(self.players, key=lambda p: p.rounds_won)
            self.winner_id = top.id
        self.phase = "finished"
        self.touch()

    def serialize_for(self, viewer: PlayerState) -> dict[str, Any]:
        my_top_card = viewer.hand[0] if viewer.hand and self.phase == "playing" else None
        return {
            "version": self.version,
            "code": self.code,
            "hostId": self.host_id,
            "meId": viewer.id,
            "format": self.format,
            "formatInfo": {
                "label": GAME_DATA["formats"][self.format]["label"],
                "fullName": GAME_DATA["formats"][self.format]["fullName"],
                "updated": GAME_DATA["formats"][self.format]["updated"],
            },
            "deckSize": self.deck_size,
            "availableCards": len(GAME_DATA["formats"][self.format]["players"]),
            "phase": self.phase,
            "roundNumber": self.round_number,
            "potSize": len(self.pot),
            "turnPlayerId": self.turn_player_id,
            "winnerId": self.winner_id,
            "players": [p.public_summary() for p in self.players],
            "myCardCount": len(viewer.hand),
            "myTopCard": my_top_card,
            "lastReveal": self.last_reveal,
            "serverInfo": SERVER_INFO,
        }


GAME_DATA = load_game_data()
ROOMS: dict[str, Room] = {}
ROOMS_LOCK = threading.Lock()
SERVER_INFO: dict[str, Any] = {"lanIp": "127.0.0.1", "port": PORT_DEFAULT, "joinUrl": f"http://127.0.0.1:{PORT_DEFAULT}"}


def cleanup_old_rooms() -> None:
    now = time.time()
    with ROOMS_LOCK:
        stale = [code for code, r in ROOMS.items() if now - r.updated_at > ROOM_TTL_SECONDS]
        for code in stale:
            ROOMS[code].cancel_bot_timer()
            del ROOMS[code]


def make_room_code() -> str:
    alphabet = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789"
    for _ in range(100):
        code = "".join(random.choices(alphabet, k=4))
        if code not in ROOMS:
            return code
    return "".join(random.choices(string.ascii_uppercase, k=5))


def clean_name(raw: Any, fallback: str = "Player") -> str:
    s = str(raw or "").strip()
    s = " ".join(s.split())
    return s[:20] if s else fallback


class RequestHandler(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"

    def log_message(self, format: str, *args: Any) -> None:
        # Suppress noisy poll logs; only print important errors or startup banner
        return

    def _send_json(self, payload: dict[str, Any], status: int = 200) -> None:
        body = json.dumps(payload).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Cache-Control", "no-store")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def _read_json(self) -> dict[str, Any]:
        length = int(self.headers.get("Content-Length", "0") or 0)
        if length <= 0:
            return {}
        raw = self.rfile.read(min(length, 65536))
        try:
            return json.loads(raw.decode("utf-8"))
        except Exception:
            return {}

    def _serve_static(self, rel_path: str) -> None:
        if rel_path in ("", "/"):
            rel_path = "/index.html"
        safe_path = Path(rel_path.lstrip("/"))
        full_path = (PUBLIC_DIR / safe_path).resolve()
        if not str(full_path).startswith(str(PUBLIC_DIR.resolve())) or not full_path.is_file():
            self._send_json({"error": "Not found"}, status=404)
            return

        ctype, _ = mimetypes.guess_type(str(full_path))
        if not ctype:
            ctype = "application/octet-stream"
        data = full_path.read_bytes()
        self.send_response(200)
        self.send_header("Content-Type", ctype)
        if rel_path.startswith("/images/"):
            self.send_header("Cache-Control", "public, max-age=86400")
        else:
            self.send_header("Cache-Control", "no-cache")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def do_HEAD(self) -> None:
        parsed = urlparse(self.path)
        path = parsed.path
        if path in ("/healthz", "/api/info", "/api/cards"):
            self.send_response(200)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.end_headers()
            return
        if path in ("", "/"):
            path = "/index.html"
        full_path = (PUBLIC_DIR / path.lstrip("/")).resolve()
        if str(full_path).startswith(str(PUBLIC_DIR.resolve())) and full_path.is_file():
            ctype, _ = mimetypes.guess_type(str(full_path))
            self.send_response(200)
            self.send_header("Content-Type", ctype or "application/octet-stream")
            self.send_header("Content-Length", str(full_path.stat().st_size))
            self.end_headers()
            return
        self.send_response(404)
        self.end_headers()

    def do_GET(self) -> None:
        parsed = urlparse(self.path)
        path = parsed.path
        qs = parse_qs(parsed.query)

        if path == "/healthz":
            self._send_json({"ok": True})
            return

        if path == "/api/info":
            self._send_json(
                {
                    "server": SERVER_INFO,
                    "meta": GAME_DATA["meta"],
                    "formats": {
                        k: {
                            "label": v["label"],
                            "fullName": v["fullName"],
                            "updated": v["updated"],
                            "count": len(v["players"]),
                        }
                        for k, v in GAME_DATA["formats"].items()
                    },
                }
            )
            return

        if path == "/api/cards":
            fmt = (qs.get("format", ["ODI"])[0] or "ODI").upper()
            if fmt not in GAME_DATA["formats"]:
                fmt = "ODI"
            self._send_json(
                {
                    "format": fmt,
                    "meta": GAME_DATA["meta"],
                    "info": GAME_DATA["formats"][fmt],
                }
            )
            return

        if path.startswith("/api/room/") and path.endswith("/state"):
            parts = path.split("/")
            code = parts[3].upper() if len(parts) >= 5 else ""
            token = (qs.get("token", [""])[0] or "").strip()
            try:
                since = int(qs.get("since", ["0"])[0] or 0)
            except ValueError:
                since = 0

            with ROOMS_LOCK:
                room = ROOMS.get(code)
            if not room:
                self._send_json({"error": "Room not found"}, status=404)
                return

            with room.cond:
                viewer = room.find_by_token(token)
                if not viewer:
                    self._send_json({"error": "Invalid player session"}, status=403)
                    return
                viewer.connected_at = time.time()
                if since > 0 and room.version <= since:
                    room.cond.wait(timeout=12.0)
                state = room.serialize_for(viewer)
            self._send_json(state)
            return

        self._serve_static(path)

    def do_POST(self) -> None:
        cleanup_old_rooms()
        parsed = urlparse(self.path)
        path = parsed.path
        body = self._read_json()

        if path == "/api/room/create":
            name = clean_name(body.get("name"), "Host")
            fmt = str(body.get("format", "ODI")).upper()
            try:
                deck_size = int(body.get("deckSize", 24))
            except Exception:
                deck_size = 24

            pid = secrets.token_hex(6)
            token = secrets.token_urlsafe(18)
            color = AVATAR_COLORS[0]
            host = PlayerState(pid, name, token, color, is_bot=False)

            with ROOMS_LOCK:
                code = make_room_code()
                room = Room(code, host, fmt=fmt, deck_size=deck_size)
                ROOMS[code] = room

            with room.cond:
                state = room.serialize_for(host)
            self._send_json({"roomCode": code, "token": token, "playerId": pid, "state": state})
            return

        if path == "/api/room/join":
            code = str(body.get("code", "")).strip().upper()
            name = clean_name(body.get("name"), "Player")
            with ROOMS_LOCK:
                room = ROOMS.get(code)
            if not room:
                self._send_json({"error": f"Room '{code}' not found. Check the 4-letter code."}, status=404)
                return

            with room.cond:
                if room.phase != "lobby":
                    self._send_json({"error": "That game has already started!"}, status=400)
                    return
                if len(room.players) >= 6:
                    self._send_json({"error": "Room is full (max 6 players)."}, status=400)
                    return

                used_names = {p.name.lower() for p in room.players}
                if name.lower() in used_names:
                    name = f"{name} {len(room.players) + 1}"[:20]

                pid = secrets.token_hex(6)
                token = secrets.token_urlsafe(18)
                color = AVATAR_COLORS[len(room.players) % len(AVATAR_COLORS)]
                player = PlayerState(pid, name, token, color, is_bot=False)
                room.players.append(player)
                room.touch()
                state = room.serialize_for(player)

            self._send_json({"roomCode": code, "token": token, "playerId": pid, "state": state})
            return

        if path.startswith("/api/room/"):
            parts = path.split("/")
            if len(parts) < 5:
                self._send_json({"error": "Invalid endpoint"}, status=400)
                return
            code = parts[3].upper()
            action = parts[4]
            token = str(body.get("token", "")).strip()

            with ROOMS_LOCK:
                room = ROOMS.get(code)
            if not room:
                self._send_json({"error": "Room not found"}, status=404)
                return

            with room.cond:
                actor = room.find_by_token(token)
                if not actor:
                    self._send_json({"error": "Invalid player session"}, status=403)
                    return

                if action == "settings":
                    if actor.id != room.host_id:
                        self._send_json({"error": "Only the host can change settings."}, status=403)
                        return
                    if room.phase not in ("lobby", "finished"):
                        self._send_json({"error": "Cannot change settings mid-game."}, status=400)
                        return
                    fmt = str(body.get("format", room.format)).upper()
                    if fmt in GAME_DATA["formats"]:
                        room.format = fmt
                    if "deckSize" in body:
                        try:
                            ds = int(body["deckSize"])
                            if ds in VALID_DECK_SIZES:
                                room.deck_size = ds
                        except Exception:
                            pass
                    room.touch()
                    self._send_json({"ok": True, "state": room.serialize_for(actor)})
                    return

                if action == "add-bot":
                    if actor.id != room.host_id:
                        self._send_json({"error": "Only the host can add bots."}, status=403)
                        return
                    if room.phase != "lobby":
                        self._send_json({"error": "Can only add bots in the lobby."}, status=400)
                        return
                    if len(room.players) >= 6:
                        self._send_json({"error": "Room is full (max 6 players)."}, status=400)
                        return
                    used = {p.name for p in room.players}
                    bot_name = next((b for b in BOT_NAMES if b not in used), f"Bot {len(room.players) + 1}")
                    pid = secrets.token_hex(6)
                    btoken = secrets.token_urlsafe(12)
                    color = AVATAR_COLORS[len(room.players) % len(AVATAR_COLORS)]
                    room.players.append(PlayerState(pid, bot_name, btoken, color, is_bot=True))
                    room.touch()
                    self._send_json({"ok": True, "state": room.serialize_for(actor)})
                    return

                if action == "kick":
                    if actor.id != room.host_id:
                        self._send_json({"error": "Only the host can remove players."}, status=403)
                        return
                    target_id = str(body.get("playerId", ""))
                    if target_id == room.host_id:
                        self._send_json({"error": "Host cannot kick themselves."}, status=400)
                        return
                    room.players = [p for p in room.players if p.id != target_id]
                    room.touch()
                    self._send_json({"ok": True, "state": room.serialize_for(actor)})
                    return

                if action == "start":
                    if actor.id != room.host_id:
                        self._send_json({"error": "Only the host can start the game."}, status=403)
                        return
                    ok, msg = room.start_game()
                    if not ok:
                        self._send_json({"error": msg}, status=400)
                        return
                    self._send_json({"ok": True, "state": room.serialize_for(actor)})
                    return

                if action == "play":
                    stat = str(body.get("stat", ""))
                    ok, msg = room.play_stat(actor, stat)
                    if not ok:
                        self._send_json({"error": msg}, status=400)
                        return
                    self._send_json({"ok": True, "state": room.serialize_for(actor)})
                    return

                if action == "next":
                    ok, msg = room.advance_round()
                    if not ok:
                        self._send_json({"error": msg}, status=400)
                        return
                    self._send_json({"ok": True, "state": room.serialize_for(actor)})
                    return

                if action == "rematch":
                    if actor.id != room.host_id:
                        self._send_json({"error": "Only the host can return to the lobby."}, status=403)
                        return
                    room.cancel_bot_timer()
                    if "format" in body and str(body["format"]).upper() in GAME_DATA["formats"]:
                        room.format = str(body["format"]).upper()
                    room.phase = "lobby"
                    room.pot = []
                    room.round_number = 0
                    room.last_reveal = None
                    room.winner_id = None
                    for p in room.players:
                        p.hand = []
                        p.rounds_won = 0
                    room.touch()
                    self._send_json({"ok": True, "state": room.serialize_for(actor)})
                    return

                if action == "leave":
                    room.cancel_bot_timer()
                    was_host = actor.id == room.host_id
                    room.players = [p for p in room.players if p.id != actor.id]
                    if not any(not p.is_bot for p in room.players):
                        with ROOMS_LOCK:
                            ROOMS.pop(code, None)
                    else:
                        if was_host:
                            new_host = next((p for p in room.players if not p.is_bot), room.players[0])
                            room.host_id = new_host.id
                        if room.phase in ("playing", "reveal"):
                            active = room.active_players()
                            if len(active) <= 1:
                                room._finish_game()
                            elif room.turn_player_id == actor.id and active:
                                room.turn_player_id = active[0].id
                        room.touch()
                        room.schedule_bot_action(1.2)
                    self._send_json({"ok": True})
                    return

            self._send_json({"error": "Unknown action"}, status=404)
            return

        self._send_json({"error": "Not found"}, status=404)


def main() -> int:
    global SERVER_INFO
    lan_ip = get_lan_ip()
    port = PORT_DEFAULT
    httpd = None
    for candidate in range(port, port + 10):
        try:
            httpd = ThreadingHTTPServer(("0.0.0.0", candidate), RequestHandler)
            port = candidate
            break
        except OSError:
            continue
    if httpd is None:
        print("Error: could not bind to any port.")
        return 1

    public_url = os.environ.get("PUBLIC_URL", "").strip().rstrip("/")
    SERVER_INFO = {
        "lanIp": lan_ip,
        "port": port,
        "joinUrl": public_url or f"http://{lan_ip}:{port}",
        "localUrl": f"http://localhost:{port}",
        "publicUrl": public_url or None,
    }

    print("=" * 56, flush=True)
    print("  CRICKET TRUMP CARDS - Multiplayer Server", flush=True)
    print("=" * 56, flush=True)
    print(f"  Listening on:   0.0.0.0:{port}", flush=True)
    print(f"  This PC:        {SERVER_INFO['localUrl']}", flush=True)
    print(f"  Friends Wi-Fi:  {SERVER_INFO['joinUrl']}", flush=True)
    print("-" * 56, flush=True)
    print("  Keep this window open while playing. Press Ctrl+C to stop.", flush=True)
    print("=" * 56, flush=True)

    try:
        httpd.serve_forever()
    except KeyboardInterrupt:
        print("\nServer stopped.")
    finally:
        httpd.server_close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
