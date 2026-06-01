# Habit Tracker

A terminal-based Habit Tracker written in Python. Tracks habits with per-day entries, notes, streaks, heatmap visualization, reminders, categories, difficulty and exports.

Features
- Per-day history with optional notes
- Completion percentage, progress bar and goals
- Streak tracking (current and longest)
- 30-day heatmap view (terminal)
- Habit categories and difficulty (1-5)
- Daily reminders (optional backends: `plyer`, `win10toast`)
- CSV export/import
- Simple dashboard and search/sort utilities

Quickstart
1. Create a virtual environment and install dependencies:

```bash
python -m venv .venv
.venv\Scripts\activate    # Windows
pip install -r requirements.txt
```

2. Run the app:

```bash
python Main.py
```

3. Run tests:

```bash
python -m unittest discover -v
```

Files
- `Main.py` — main application
- `habits.json` — user data (ignored by default)
- `tests/` — unit tests

Contributing
- Fork the repo, make changes on a branch, open a PR.

License
- This project is licensed under the MIT License. See `LICENSE`.

Screenshots & Demo
![Habit Tracker dashboard](Screenshots/Menu.png)
![Habit Tracker dashboard](Screenshots/Check_Habits.png)
![Habit Tracker dashboard](Screenshots/Heatmap.png)
![Habit Tracker dashboard](Screenshots/Sats.png)
![Habit Tracker dashboard](Screenshots/Calender.png)
![Habit Tracker dashboard](Screenshots/Search.png)

Contact
rrishit.goyal@gmail.com
