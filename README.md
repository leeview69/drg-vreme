# DRG — vremea în Anina

Actualizează automat mesajul din canalul `#vreme` (Anina, Caraș-Severin) la
fiecare 10 minute, cu [Open-Meteo](https://open-meteo.com) (gratuit, fără API key).

Rulează pe **GitHub Actions** — non-stop, fără PC pornit.

## Fișiere

| Fișier | Rol |
|---|---|
| `weather_bot.py` | ia vremea și editează mesajul din `#vreme` |
| `.github/workflows/vreme.yml` | rulează scriptul din 10 în 10 minute |
| `.github/workflows/keepalive.yml` | commit lunar, ca GitHub să nu oprească workflow-ul |

## Secret necesar

`DISCORD_TOKEN` — tokenul botului (Settings → Secrets and variables → Actions).

## Rulare locală

```powershell
py -3.12 weather_bot.py          # o actualizare
py -3.12 weather_bot.py --loop   # buclă locală
```

Local, tokenul se ia din `.env` (`DISCORD_TOKEN=...`, `WEATHER_CHANNEL_ID=...`).
