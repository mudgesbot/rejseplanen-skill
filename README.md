# Rejseplanen Skill

A Clawdbot/MoltBot skill for querying Danish public transport via the Rejseplanen API 2.0.

## Features

- 🔍 Search for stations
- 🚂 Real-time train departures with delays
- 🚌 Bus departures
- 🗺️ Trip planning between stations
- 📊 JSON output for automation

## Installation

### For Clawdbot
Copy the skill folder to your workspace skills directory:
```bash
cp -r rejseplanen-skill ~/.clawdbot/skills/rejseplanen
# or
cp -r rejseplanen-skill ~/clawd/skills/rejseplanen
```

### Standalone CLI
```bash
python3 rejseplanen.py --help
```

## Usage

### Search for stations
```bash
python3 rejseplanen.py search "Viby Sjælland"
python3 rejseplanen.py search "København"
```

### Get departures
```bash
# All departures
python3 rejseplanen.py departures "Viby Sjælland"

# Trains only
python3 rejseplanen.py departures "Viby Sjælland" --trains

# Filter by destination
python3 rejseplanen.py departures "Viby Sjælland" --trains --to "København"

# At specific time
python3 rejseplanen.py departures "Viby Sjælland" --time 07:00
```

### Get arrivals
```bash
python3 rejseplanen.py arrivals "København H"
python3 rejseplanen.py arrivals "København H" --trains --from "Viby"
```

### Plan a trip
```bash
python3 rejseplanen.py trip "Viby Sjælland" "København H"
python3 rejseplanen.py trip "Viby Sjælland" "København H" --time 07:00
python3 rejseplanen.py trip "Viby Sjælland" "København H" --date 2026-01-30 --time 07:00
```

### JSON output
Add `--json` to any command for machine-readable output:
```bash
python3 rejseplanen.py departures "Viby Sjælland" --trains --json
```

## Options

| Option | Description |
|--------|-------------|
| `--trains` | Show only trains (S-tog, Regional, IC, ICL) |
| `--buses` | Show only buses |
| `--to DEST` | Filter departures by destination |
| `--from ORIG` | Filter arrivals by origin |
| `--time HH:MM` | Specify departure/arrival time |
| `--date YYYY-MM-DD` | Specify date (default: today) |
| `--json` | Output in JSON format |

## API

This skill uses the Rejseplanen HAFAS API 2.0 (mgate format), which replaced the deprecated API 1.0 in December 2024.

## Requirements

- Python 3.10+
- No external dependencies (uses stdlib only)

## License

MIT License - see [LICENSE](LICENSE)

## Author

Created by Mudges 🤘
