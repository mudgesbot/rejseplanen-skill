# Rejseplanen Skill

Query Danish public transport (DSB, Metro, buses) via the Rejseplanen API.

## Commands

### Check departures from a station
```bash
python3 {baseDir}/rejseplanen.py departures "Viby Sjælland" --trains
python3 {baseDir}/rejseplanen.py departures "København H"
python3 {baseDir}/rejseplanen.py departures "Viby Sjælland" --to "København"
```

### Check arrivals
```bash
python3 {baseDir}/rejseplanen.py arrivals "København H"
```

### Plan a trip
```bash
python3 {baseDir}/rejseplanen.py trip "Viby Sjælland" "København H"
python3 {baseDir}/rejseplanen.py trip "Viby Sjælland" "København H" --time 07:00
python3 {baseDir}/rejseplanen.py trip "Viby Sjælland" "København H" --date 2026-01-30 --time 07:00
```

### Search for stations
```bash
python3 {baseDir}/rejseplanen.py search "Viby"
```

## Options

- `--trains` - Show only trains (S-tog, regional, IC, ICL)
- `--buses` - Show only buses
- `--to DESTINATION` - Filter departures by destination (partial match)
- `--from ORIGIN` - Filter arrivals by origin (partial match)
- `--time HH:MM` - Specify departure/arrival time
- `--date YYYY-MM-DD` - Specify date (default: today)
- `--json` - Output in JSON format

## Notes

- Station names are fuzzy-matched (e.g., "Viby" works for "Viby Sjælland St.")
- Times are in 24h format
- The API provides real-time data including delays
