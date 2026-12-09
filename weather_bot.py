"""Bot de vreme pentru Anina, Caras-Severin.

Posteaza (sau actualizeaza) un embed in canalul #vreme la fiecare 10 minute.
Nu are nevoie de API key: foloseste Open-Meteo (gratuit).

Rulare o singura data (posteaza / actualizeaza acum):
    py -3.12 weather_bot.py

Rulare in bucla, local (cat timp PC-ul e pornit):
    py -3.12 weather_bot.py --loop

Pe GitHub Actions ruleaza fara --loop; workflow-ul il cheama la 10 minute.
"""

from __future__ import annotations

import json
import os
import sys
import time
import urllib.parse
import urllib.request
from datetime import datetime, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

# ---------------------------------------------------------------------------
# CONFIG
# ---------------------------------------------------------------------------

LAT = 45.0889
LON = 21.8522
LOCATIE = "Anina, Caraș-Severin"
TZ = "Europe/Bucharest"
INTERVAL_SECUNDE = 10 * 60

API = "https://discord.com/api/v10"

ROOT = Path(__file__).resolve().parent


def load_env() -> None:
    """Citeste .env simplu, fara dependinte (pentru rulare locala)."""
    path = ROOT / ".env"
    if not path.exists():
        return
    for raw in path.read_text(encoding="utf-8").splitlines():
        line = raw.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, _, value = line.partition("=")
        key = key.strip()
        value = value.strip().strip('"').strip("'")
        if key and key not in os.environ:
            os.environ[key] = value


load_env()

TOKEN = os.getenv("DISCORD_TOKEN", "").strip()
CHANNEL_ID = os.getenv("WEATHER_CHANNEL_ID", "").strip()

# ---------------------------------------------------------------------------
# VREMEA
# ---------------------------------------------------------------------------

# cod WMO -> (emoji, descriere)
WMO: dict[int, tuple[str, str]] = {
    0: ("☀️", "senin"),
    1: ("🌤️", "mai mult senin"),
    2: ("⛅", "parțial noros"),
    3: ("☁️", "noros"),
    45: ("🌫️", "ceață"),
    48: ("🌫️", "ceață cu chiciură"),
    51: ("🌦️", "burniță slabă"),
    53: ("🌦️", "burniță"),
    55: ("🌧️", "burniță densă"),
    56: ("🌧️", "burniță înghețată"),
    57: ("🌧️", "burniță înghețată densă"),
    61: ("🌧️", "ploaie slabă"),
    63: ("🌧️", "ploaie"),
    65: ("🌧️", "ploaie puternică"),
    66: ("🌧️", "ploaie înghețată"),
    67: ("🌧️", "ploaie înghețată puternică"),
    71: ("🌨️", "ninsoare slabă"),
    73: ("🌨️", "ninsoare"),
    75: ("🌨️", "ninsoare puternică"),
    77: ("🌨️", "granule de zăpadă"),
    80: ("🌦️", "averse slabe"),
    81: ("🌦️", "averse"),
    82: ("⛈️", "averse puternice"),
    85: ("🌨️", "averse de zăpadă"),
    86: ("🌨️", "averse de zăpadă puternice"),
    95: ("⛈️", "furtună"),
    96: ("⛈️", "furtună cu grindină"),
    99: ("⛈️", "furtună puternică cu grindină"),
}

TZINFO = ZoneInfo(TZ)

# coduri care inseamna ninsoare / precipitatii
SNOW_CODES = {71, 73, 75, 77, 85, 86}
PRECIP_CODES = {
    51, 53, 55, 56, 57,
    61, 63, 65, 66, 67,
    71, 73, 75, 77,
    80, 81, 82, 85, 86,
    95, 96, 99,
}

COLOR_SUN = 0xF1C40F
COLOR_CLOUD = 0x95A5A6
COLOR_RAIN = 0x3498DB
COLOR_SNOW = 0xAED6F1
COLOR_STORM = 0x9B59B6
COLOR_FOG = 0x7F8C8D


def cod_info(code: int) -> tuple[str, str]:
    return WMO.get(code, ("🌡️", "vreme necunoscută"))


def culoare(code: int) -> int:
    if code == 0 or code == 1:
        return COLOR_SUN
    if code in (2, 3):
        return COLOR_CLOUD
    if code in (45, 48):
        return COLOR_FOG
    if code in (71, 73, 75, 77, 85, 86):
        return COLOR_SNOW
    if code in (95, 96, 99):
        return COLOR_STORM
    return COLOR_RAIN


def directie(grade: float) -> str:
    nume = ["N", "NE", "E", "SE", "S", "SV", "V", "NV"]
    idx = int((grade % 360) / 45 + 0.5) % 8
    return nume[idx]


def get_json(url: str) -> dict:
    req = urllib.request.Request(url, headers={"User-Agent": "weather-bot/1.0"})
    with urllib.request.urlopen(req, timeout=25) as resp:
        return json.loads(resp.read().decode("utf-8"))


def fetch_weather() -> dict:
    params = {
        "latitude": LAT,
        "longitude": LON,
        "current": ",".join(
            [
                "temperature_2m",
                "relative_humidity_2m",
                "apparent_temperature",
                "is_day",
                "precipitation",
                "weather_code",
                "wind_speed_10m",
                "wind_direction_10m",
            ]
        ),
        "daily": ",".join(
            [
                "temperature_2m_max",
                "temperature_2m_min",
                "sunrise",
                "sunset",
            ]
        ),
        "hourly": ",".join(
            [
                "temperature_2m",
                "precipitation",
                "snowfall",
                "weather_code",
            ]
        ),
        "timezone": TZ,
        "forecast_days": "2",
    }
    url = "https://api.open-meteo.com/v1/forecast?" + urllib.parse.urlencode(params)
    return get_json(url)


def ora_iso(val: str) -> str:
    """'2026-12-09T07:59' -> '07:59'."""
    try:
        return datetime.fromisoformat(val).strftime("%H:%M")
    except ValueError:
        return val


def cand_iso(val: str) -> str:
    """'2026-12-10T03:00' -> 'mâine la <t:...:t> (<t:...:R>)'."""
    try:
        dt = datetime.fromisoformat(val).replace(tzinfo=TZINFO)
    except ValueError:
        return val
    zile = (dt.date() - datetime.now(TZINFO).date()).days
    if zile == 0:
        zi = "azi"
    elif zile == 1:
        zi = "mâine"
    elif zile == 2:
        zi = "poimâine"
    else:
        zi = dt.strftime("%d.%m")
    ts = int(dt.timestamp())
    return f"{zi} la <t:{ts}:t> (<t:{ts}:R>)"


def urmatorul(hourly: dict, fel: str) -> tuple[str, float, int] | None:
    """Prima ora din urmatoarele 48h cu ninsoare / precipitatii."""
    times = hourly.get("time") or []
    temps = hourly.get("temperature_2m") or []
    precip = hourly.get("precipitation") or []
    snow = hourly.get("snowfall") or []
    codes = hourly.get("weather_code") or []

    limita = datetime.now(TZINFO) - timedelta(hours=1)
    for i, t in enumerate(times):
        try:
            dt = datetime.fromisoformat(t).replace(tzinfo=TZINFO)
        except ValueError:
            continue
        if dt < limita:
            continue
        code = int(codes[i]) if i < len(codes) and codes[i] is not None else -1
        if fel == "snow":
            are = (i < len(snow) and (snow[i] or 0) > 0) or code in SNOW_CODES
        else:
            are = (i < len(precip) and (precip[i] or 0) > 0) or code in PRECIP_CODES
        if are:
            temp = float(temps[i]) if i < len(temps) and temps[i] is not None else 0.0
            return t, temp, code
    return None


def build_embed(data: dict) -> dict:
    cur = data["current"]
    day = data["daily"]

    temp = round(cur["temperature_2m"])
    feels = round(cur["apparent_temperature"])
    code = int(cur["weather_code"])
    emoji, desc = cod_info(code)
    wind = round(cur["wind_speed_10m"])
    wind_dir = directie(float(cur["wind_direction_10m"]))
    humidity = round(cur["relative_humidity_2m"])
    precip = cur["precipitation"]
    tmax = round(day["temperature_2m_max"][0])
    tmin = round(day["temperature_2m_min"][0])
    sunrise = ora_iso(day["sunrise"][0])
    sunset = ora_iso(day["sunset"][0])

    hourly = data.get("hourly") or {}
    next_snow = urmatorul(hourly, "snow")
    next_precip = urmatorul(hourly, "precip")

    if code in SNOW_CODES:
        text_ninsoare = f"❄️ **acum ninge** · {desc}"
    elif next_snow is None:
        text_ninsoare = "nimic anunțat în următoarele 48h"
    else:
        t_snow, temp_snow, code_snow = next_snow
        text_ninsoare = f"{cand_iso(t_snow)} · **{round(temp_snow)}°C** · {cod_info(code_snow)[1]}"

    if code in PRECIP_CODES or (cur.get("precipitation") or 0) > 0:
        text_precip = f"🌧️ **acum** · {desc}"
    elif next_precip is None:
        text_precip = "nimic anunțat în următoarele 48h"
    else:
        t_p, temp_p, code_p = next_precip
        text_precip = f"{cand_iso(t_p)} · **{round(temp_p)}°C** · {cod_info(code_p)[1]}"

    return {
        "title": f"{emoji}  Vremea în Anina",
        "description": f"**{temp}°C** · {desc}\nresimțit **{feels}°C**",
        "color": culoare(code),
        "fields": [
            {"name": "🌡️ Max / Min", "value": f"**{tmax}°C** / **{tmin}°C**", "inline": True},
            {"name": "💧 Umezeală", "value": f"**{humidity}%**", "inline": True},
            {"name": "🌬️ Vânt", "value": f"**{wind} km/h** din {wind_dir}", "inline": True},
            {"name": "🌧️ Precipitații", "value": f"**{precip} mm**", "inline": True},
            {"name": "🌅 Răsărit", "value": f"**{sunrise}**", "inline": True},
            {"name": "🌇 Apus", "value": f"**{sunset}**", "inline": True},
            {"name": "❄️ Următoarea ninsoare", "value": text_ninsoare, "inline": False},
            {"name": "☔ Următoarele precipitații", "value": text_precip, "inline": False},
        ],
        "footer": {"text": "Open-Meteo · se actualizează la 10 minute"},
        "timestamp": datetime.now().astimezone().isoformat(),
    }


# ---------------------------------------------------------------------------
# DISCORD
# ---------------------------------------------------------------------------


def discord(method: str, path: str, body: dict | None = None) -> dict:
    headers = {
        "Authorization": f"Bot {TOKEN}",
        "User-Agent": "DiscordBot (weather-bot, 1.0)",
    }
    data = None
    if body is not None:
        data = json.dumps(body).encode("utf-8")
        headers["Content-Type"] = "application/json"
    req = urllib.request.Request(API + path, data=data, headers=headers, method=method)
    with urllib.request.urlopen(req, timeout=25) as resp:
        raw = resp.read().decode("utf-8")
        return json.loads(raw) if raw else {}


def my_id() -> str:
    return discord("GET", "/users/@me")["id"]


def find_my_message(channel_id: str, bot_id: str) -> str | None:
    """Ultimul mesaj al botului din canal (ca sa il editam, nu sa spamam)."""
    try:
        msgs = discord("GET", f"/channels/{channel_id}/messages?limit=20")
    except Exception:
        return None
    for msg in msgs:
        if msg.get("author", {}).get("id") == bot_id:
            return msg["id"]
    return None


def publish() -> None:
    data = fetch_weather()
    embed = build_embed(data)

    if not os.getenv("DISCORD_TOKEN") or not CHANNEL_ID:
        print("Lipseste DISCORD_TOKEN sau WEATHER_CHANNEL_ID in .env", flush=True)
        sys.exit(1)

    bot_id = my_id()
    msg_id = find_my_message(CHANNEL_ID, bot_id)

    if msg_id:
        discord("PATCH", f"/channels/{CHANNEL_ID}/messages/{msg_id}", {"embeds": [embed]})
        print(f"Actualizat mesajul {msg_id} in #vreme.", flush=True)
    else:
        sent = discord("POST", f"/channels/{CHANNEL_ID}/messages", {"embeds": [embed]})
        print(f"Postat mesaj nou {sent.get('id')} in #vreme.", flush=True)

    print(
        f"  {embed['description'].splitlines()[0]} | {LOCATIE}",
        flush=True,
    )


def log(msg: str) -> None:
    """Scrie intr-un fisier, ca sa avem urma si cand ruleaza fara consola."""
    try:
        with open(ROOT / "weather.log", "a", encoding="utf-8") as fh:
            fh.write(f"{datetime.now():%Y-%m-%d %H:%M:%S}  {msg}\n")
    except OSError:
        pass


def main() -> None:
    loop = "--loop" in sys.argv
    while True:
        try:
            publish()
            log("ok")
        except Exception as exc:  # noqa: BLE001
            msg = f"EROARE: {type(exc).__name__}: {exc}"
            print(msg, flush=True)
            log(msg)
        if not loop:
            break
        print(f"  urmatoarea actualizare in {INTERVAL_SECUNDE // 3600}h...", flush=True)
        time.sleep(INTERVAL_SECUNDE)


if __name__ == "__main__":
    main()
