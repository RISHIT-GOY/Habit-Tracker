import csv
import json
import os
import shutil
import threading
from datetime import datetime, timedelta

try:
    from plyer import notification
    NOTIFICATION_BACKEND = "plyer"
except ImportError:
    notification = None
    NOTIFICATION_BACKEND = None

try:
    from win10toast import ToastNotifier
    toaster = ToastNotifier()
    if NOTIFICATION_BACKEND is None:
        NOTIFICATION_BACKEND = "win10toast"
except ImportError:
    toaster = None
    if NOTIFICATION_BACKEND is None:
        NOTIFICATION_BACKEND = None

HABITS_FILE = "habits.json"
BACKUP_FILE = "habits_backup.json"


def format_date(date_obj):
    return date_obj.strftime("%Y-%m-%d")


class StorageManager:
    def __init__(self, path=HABITS_FILE, backup=BACKUP_FILE):
        self.path = path
        self.backup = backup

    def load(self):
        if os.path.exists(self.path):
            try:
                with open(self.path, "r", encoding="utf-8") as f:
                    return json.load(f)
            except json.JSONDecodeError:
                return {}
        return {}

    def backup_file(self):
        if os.path.exists(self.path):
            try:
                shutil.copy2(self.path, self.backup)
            except OSError:
                pass

    def save(self, data):
        self.backup_file()
        try:
            with open(self.path, "w", encoding="utf-8") as f:
                json.dump(data, f, indent=2)
        except IOError as error:
            print(f"Error saving habits: {error}")


class ReminderManager:
    def __init__(self, notify_callback):
        self.timers = {}
        self.notify = notify_callback

    def schedule(self, habit_name, reminder_time):
        self.cancel(habit_name)
        if not reminder_time:
            return
        try:
            hour, minute = map(int, reminder_time.split(":"))
        except ValueError:
            return
        now = datetime.now()
        target = datetime(now.year, now.month, now.day, hour, minute)
        if target <= now:
            target += timedelta(days=1)
        delay = (target - now).total_seconds()
        timer = threading.Timer(delay, lambda: self.notify(habit_name))
        timer.daemon = True
        self.timers[habit_name] = timer
        timer.start()

    def cancel(self, habit_name):
        timer = self.timers.pop(habit_name, None)
        if timer:
            timer.cancel()

    def schedule_all(self, habits):
        for habit_name, habit in habits.items():
            self.schedule(habit_name, habit.reminder_time)


class Habit:
    def __init__(
        self,
        name,
        goal=None,
        daily_goal=None,
        category="General",
        status="Not started",
        days_completed=0,
        last_logged=None,
        history=None,
        missed_days=0,
        reminder_time=None,
        difficulty=None,
    ):
        self.name = name
        self.goal = goal
        self.daily_goal = daily_goal
        self.category = category or "General"
        self.status = status or "Not started"
        self.days_completed = days_completed or 0
        self.last_logged = last_logged
        self.history = history or {}
        self.missed_days = missed_days or 0
        self.reminder_time = reminder_time
        self.difficulty = difficulty

    @classmethod
    def from_dict(cls, name, data):
        # Normalize history entries: booleans -> {"completed": bool}
        raw_history = data.get("history", {}) or {}
        history = {}
        for k, v in raw_history.items():
            if isinstance(v, dict):
                history[k] = v
            else:
                history[k] = {"completed": bool(v)}

        return cls(
            name=name,
            goal=data.get("goal"),
            daily_goal=data.get("daily_goal"),
            category=data.get("category", "General"),
            status=data.get("status", "Not started"),
            days_completed=data.get("days_completed", 0),
            last_logged=data.get("last_logged"),
            history=history,
            missed_days=data.get("missed_days", 0),
            reminder_time=data.get("reminder_time"),
            difficulty=data.get("difficulty"),
        )

    def to_dict(self):
        return {
            "goal": self.goal,
            "daily_goal": self.daily_goal,
            "category": self.category,
            "status": self.status,
            "days_completed": self.days_completed,
            "last_logged": self.last_logged,
            # Ensure history is saved in normalized form {date: {"completed": bool, "note": str}}
            "history": {
                d: (v if isinstance(v, dict) else {"completed": bool(v)})
                for d, v in self.history.items()
            },
            "missed_days": self.missed_days,
            "reminder_time": self.reminder_time,
            "difficulty": self.difficulty,
        }

    def history_items(self):
        """Yield (date_str, completed, note) for history entries, handling legacy booleans."""
        for date_str, entry in self.history.items():
            if isinstance(entry, dict):
                completed = bool(entry.get("completed"))
                note = entry.get("note")
            else:
                completed = bool(entry)
                note = None
            yield date_str, completed, note

    def get_last_n_days(self, n=30):
        """Return list of (date_obj, completed, note) for last `n` days (oldest first)."""
        today = datetime.now().date()
        start = today - timedelta(days=n - 1)
        result = []
        for i in range(n):
            d = start + timedelta(days=i)
            ds = format_date(d)
            entry = self.history.get(ds)
            if isinstance(entry, dict):
                completed = bool(entry.get("completed"))
                note = entry.get("note")
            else:
                completed = bool(entry)
                note = None
            result.append((d, completed, note))
        return result

    def longest_inactive_period(self):
        """Return the longest number of consecutive days with no completed entries."""
        completed_dates = []
        for date_str, completed, _ in self.history_items():
            if completed:
                try:
                    completed_dates.append(datetime.strptime(date_str, "%Y-%m-%d").date())
                except ValueError:
                    continue
        if not completed_dates:
            return None
        completed_dates = sorted(set(completed_dates))
        max_gap = 0
        prev = completed_dates[0]
        for d in completed_dates[1:]:
            gap = (d - prev).days - 1
            if gap > max_gap:
                max_gap = gap
            prev = d

        # Consider gap from last completion until today
        last = completed_dates[-1]
        today = datetime.now().date()
        tail_gap = (today - last).days
        if tail_gap > max_gap:
            max_gap = tail_gap
        return max_gap

    def completion_percentage(self):
        if not self.goal:
            return 0
        try:
            return min(int((self.days_completed / self.goal) * 100), 100)
        except (TypeError, ZeroDivisionError):
            return 0

    def progress_bar(self, length=10):
        percentage = self.completion_percentage()
        filled = "█" * int((percentage / 100) * length)
        empty = "░" * (length - len(filled))
        return f"[{filled}{empty}] {percentage}%"

    def compute_streaks(self):
        completed_dates = []
        for date_str, completed, _ in self.history_items():
            if completed:
                try:
                    completed_dates.append(datetime.strptime(date_str, "%Y-%m-%d").date())
                except ValueError:
                    continue
        if not completed_dates:
            return 0, 0

        completed_dates = sorted(set(completed_dates))
        today = datetime.now().date()
        if today in completed_dates:
            check_date = today
        else:
            check_date = today - timedelta(days=1)

        current_streak = 0
        while check_date in completed_dates:
            current_streak += 1
            check_date -= timedelta(days=1)

        longest_streak = 0
        streak = 0
        previous_date = None
        for date_obj in completed_dates:
            if previous_date and date_obj == previous_date + timedelta(days=1):
                streak += 1
            else:
                streak = 1
            longest_streak = max(longest_streak, streak)
            previous_date = date_obj

        return current_streak, longest_streak

    def compute_missed_days(self):
        if not self.history:
            return 0

        completed_dates = []
        for date_str, _, _ in self.history_items():
            try:
                completed_dates.append(datetime.strptime(date_str, "%Y-%m-%d").date())
            except ValueError:
                continue
        if not completed_dates:
            return 0

        first_date = min(completed_dates)
        yesterday = datetime.now().date() - timedelta(days=1)
        missed = 0
        current = first_date
        while current <= yesterday:
            date_str = format_date(current)
            entry = self.history.get(date_str)
            completed = False
            if isinstance(entry, dict):
                completed = bool(entry.get("completed"))
            else:
                completed = bool(entry)
            if not completed:
                missed += 1
            current += timedelta(days=1)
        return missed

    def refresh_missed_days(self):
        self.missed_days = self.compute_missed_days()

    def achievements(self):
        ach = []
        current_streak, longest_streak = self.compute_streaks()
        if current_streak >= 7:
            ach.append("7 day streak")
        if longest_streak >= 30:
            ach.append("30 day streak")
        if self.days_completed >= 100:
            ach.append("100 days completed")
        if self.status == "Completed":
            ach.append("First habit completed")
        return ach

    def monthly_success(self):
        today = datetime.now().date()
        month_start = today.replace(day=1)
        completed = 0
        for day_offset in range((today - month_start).days + 1):
            date_str = format_date(month_start + timedelta(days=day_offset))
            entry = self.history.get(date_str)
            if isinstance(entry, dict):
                ok = bool(entry.get("completed"))
            else:
                ok = bool(entry)
            if ok:
                completed += 1
        total = (today - month_start).days + 1
        return completed, total

    def record_day(self, completed, note=None):
        today_str = format_date(datetime.now().date())
        previous_entry = self.history.get(today_str)
        prev_completed = False
        if isinstance(previous_entry, dict):
            prev_completed = bool(previous_entry.get("completed"))
        else:
            prev_completed = bool(previous_entry)

        # Store normalized entry
        entry = {"completed": bool(completed)}
        if note:
            entry["note"] = note
        self.history[today_str] = entry

        if completed and not prev_completed:
            self.days_completed += 1
        elif (not completed) and prev_completed:
            self.days_completed = max(0, self.days_completed - 1)

        self.last_logged = today_str
        if self.goal and self.days_completed >= self.goal:
            self.status = "Completed"
        elif completed:
            self.status = "In progress"
        elif self.status != "Completed":
            self.status = "Not started"

        self.refresh_missed_days()
        return previous_entry


class HabitTracker:
    def __init__(self):
        self.habits = {}
        self.reminder_timers = {}
        self.storage = StorageManager()
        self.reminder_manager = ReminderManager(self.notify_reminder)
        self.load_habits()

    def load_habits(self):
        self.habits = {}
        raw = self.storage.load()

        for name, data in raw.items():
            normalized_name = self.normalize_name(name)
            habit = Habit.from_dict(normalized_name, data)
            habit.refresh_missed_days()
            self.habits[normalized_name] = habit
        self.reminder_manager.schedule_all(self.habits)

    def backup_habits(self):
        self.storage.backup_file()

    def save_habits(self):
        self.storage.save({name: habit.to_dict() for name, habit in self.habits.items()})

    def send_notification(self, title, message):
        if NOTIFICATION_BACKEND == "plyer" and notification:
            notification.notify(title=title, message=message, timeout=10)
        elif NOTIFICATION_BACKEND == "win10toast" and toaster:
            toaster.show_toast(title, message, duration=10)
        else:
            print(f"[Reminder] {title}: {message}")

    def notify_reminder(self, habit_name):
        habit = self.habits.get(habit_name)
        if not habit:
            return
        message = f"Time to check your habit: {habit_name}."
        if habit.daily_goal:
            message += f" Daily goal: {habit.daily_goal}"
        self.send_notification("Habit Reminder", message)
        self.schedule_reminder(habit_name)

    def schedule_reminder(self, habit_name):
        # Delegate to reminder manager
        habit = self.habits.get(habit_name)
        if not habit:
            return
        self.reminder_manager.schedule(habit_name, habit.reminder_time)

    def cancel_reminder(self, habit_name):
        self.reminder_manager.cancel(habit_name)

    def schedule_all_reminders(self):
        self.reminder_manager.schedule_all(self.habits)

    def normalize_name(self, name):
        return name.strip().title()

    def select_habit(self, prompt="Choose a habit by number or name: "):
        if not self.habits:
            return None
        sorted_names = sorted(self.habits.keys())
        for index, name in enumerate(sorted_names, 1):
            print(f"{index}. {name}")
        choice = input(prompt).strip()
        if choice.isdigit():
            index = int(choice) - 1
            if 0 <= index < len(sorted_names):
                return self.habits[sorted_names[index]]
            print("Invalid number.")
            return None
        return self.habits.get(self.normalize_name(choice))

    def list_habits_by_category(self):
        categories = {}
        for habit in self.habits.values():
            categories.setdefault(habit.category, []).append(habit)
        return categories

    def check_habits(self):
        if not self.habits:
            print("No habits added yet.")
            return

        print("\n--- Your Habits ---")
        sort_choice = input("Sort by: (1) Name (default), (2) Current streak, (3) Longest streak, (4) Category, (5) Completion %, (6) Difficulty: ").strip()

        if sort_choice == "4":
            categories = self.list_habits_by_category()
            for category, habits in sorted(categories.items()):
                print(f"{category}:")
                for habit in habits:
                    percentage = habit.completion_percentage()
                    current_streak, longest_streak = habit.compute_streaks()
                    line = f"  - {habit.name}"
                    if habit.goal:
                        line += f" (Goal: {habit.goal} days)"
                    line += f" | Days: {habit.days_completed}"
                    line += f" | Status: {habit.status}"
                    if habit.difficulty:
                        line += f" | Difficulty: {habit.difficulty}"
                    print(line)
                    if habit.goal:
                        print(f"    {habit.progress_bar()}")
                    if habit.daily_goal:
                        print(f"    Daily goal: {habit.daily_goal}")
                    print(f"    Last logged: {habit.last_logged or 'Never'}")
                    print(f"    Current streak: {current_streak} days | Longest streak: {longest_streak} days")
                    if habit.goal:
                        print(f"    Completion: {percentage}%")
                    month_completed, month_total = habit.monthly_success()
                    print(f"    Month: {month_completed}/{month_total} days")
                    ach = habit.achievements()
                    if ach:
                        print(f"    Achievements: {', '.join(ach)}")
                print()
        else:
            # Determine key
            if sort_choice == "2":
                keyfn = lambda h: h.compute_streaks()[0]
                rev = True
            elif sort_choice == "3":
                keyfn = lambda h: h.compute_streaks()[1]
                rev = True
            elif sort_choice == "5":
                keyfn = lambda h: h.completion_percentage()
                rev = True
            elif sort_choice == "6":
                keyfn = lambda h: (h.difficulty or 0)
                rev = False
            else:
                keyfn = lambda h: h.name.lower()
                rev = False

            sorted_habits = sorted(self.habits.values(), key=keyfn, reverse=rev)
            for habit in sorted_habits:
                percentage = habit.completion_percentage()
                current_streak, longest_streak = habit.compute_streaks()
                line = f"- {habit.name}"
                if habit.goal:
                    line += f" (Goal: {habit.goal} days)"
                line += f" | Days: {habit.days_completed}"
                line += f" | Status: {habit.status}"
                if habit.difficulty:
                    line += f" | Difficulty: {habit.difficulty}"
                if habit.goal:
                    line += f" | {percentage}%"
                print(line)
                if habit.goal:
                    print(f"    {habit.progress_bar()}")
                if habit.daily_goal:
                    print(f"    Daily goal: {habit.daily_goal}")
                print(f"    Last logged: {habit.last_logged or 'Never'}")
                print(f"    Current streak: {current_streak} days | Longest streak: {longest_streak} days")
                month_completed, month_total = habit.monthly_success()
                print(f"    Month: {month_completed}/{month_total} days")
                ach = habit.achievements()
                if ach:
                    print(f"    Achievements: {', '.join(ach)}")
            print()

        if input("Do you want to update the status of any habit? (y/n): ").strip().lower() == "y":
            habit = self.select_habit("Choose the habit to update by number or name: ")
            if habit:
                habit.status = input(f"Enter the new status for '{habit.name}': ").strip() or habit.status
                self.save_habits()
                print(f"Status of '{habit.name}' has been updated to '{habit.status}'.")
            else:
                print("Habit not found.")

    def add_habit(self):
        while True:
            habit_name = input("Enter the habit you want to add: ").strip()
            habit_name = self.normalize_name(habit_name)
            if not habit_name:
                print("Habit name cannot be empty.")
                continue
            if habit_name in self.habits:
                print(f"Habit '{habit_name}' already exists.")
                continue

            gbool = input("Do you want to set a days goal for this habit? (y/n): ").strip().lower()
            category = input("Enter a category for this habit (or press Enter for General): ").strip() or "General"
            daily_goal = input("Enter a daily goal description for this habit (or press Enter to skip): ").strip() or None

            goal = None
            if gbool == "y":
                try:
                    goal = int(input("Enter your days goal for this habit: "))
                    if goal <= 0:
                        print("Goal must be greater than zero.")
                        continue
                except ValueError:
                    print("Please enter a valid number for the goal.")
                    continue

            difficulty = None
            diff_input = input("Optional: set difficulty (1-5, 1=easy,5=hard) or press Enter to skip: ").strip()
            if diff_input:
                try:
                    dval = int(diff_input)
                    if 1 <= dval <= 5:
                        difficulty = dval
                    else:
                        print("Difficulty must be between 1 and 5. Skipping.")
                except ValueError:
                    print("Invalid difficulty input. Skipping.")

            self.habits[habit_name] = Habit(
                name=habit_name,
                goal=goal,
                daily_goal=daily_goal,
                category=category,
                difficulty=difficulty,
            )
            self.save_habits()
            print(f"Habit '{habit_name}' has been added to category '{category}'.")

            if input("Do you want to add another habit? (y/n): ").strip().lower() != "y":
                break

    def log_day(self):
        if not self.habits:
            print("No habits to log.")
            return

        print("\n--- Your Habits ---")
        for habit in self.habits.values():
            percentage = habit.completion_percentage()
            line = f"- {habit.name} | Days completed: {habit.days_completed} | Status: {habit.status}"
            if habit.goal:
                line += f" | {percentage}%"
            print(line)
        print()

        habit = self.select_habit("Choose a habit to log by number or name: ")
        if not habit:
            print("Habit not found.")
            return

        today_str = format_date(datetime.now().date())
        if today_str == habit.last_logged:
            if input("You already logged this habit today. Overwrite? (y/n): ").strip().lower() != "y":
                return
        completed = input("Did you complete today's goal for this habit? (y/n): ").strip().lower() == "y"
        note = input("Optional: add a note about today's entry (press Enter to skip): ").strip() or None
        habit.record_day(completed, note=note)
        self.save_habits()
        print(f"Day logged for '{habit.name}'. Total days completed: {habit.days_completed}")
        if habit.goal and habit.days_completed >= habit.goal:
            print(f"🎉 Congratulations! You've reached your goal of {habit.goal} days!")

    def delete_habit(self):
        if not self.habits:
            print("No habits to delete.")
            return

        print("\n--- Your Habits ---")
        for habit_name in self.habits:
            print(f"- {habit_name}")
        print()

        habit = self.select_habit("Choose a habit to delete by number or name: ")
        if habit:
            del self.habits[habit.name]
            self.cancel_reminder(habit.name)
            self.save_habits()
            print(f"{habit.name} has been deleted.")
        else:
            print("Habit not found in habits.")

    def edit_habit_name(self):
        if not self.habits:
            print("No habits to edit.")
            return

        print("\n--- Your Habits ---")
        for habit_name in self.habits:
            print(f"- {habit_name}")
        print()

        habit = self.select_habit("Choose the habit to rename by number or name: ")
        if not habit:
            print("Habit not found.")
            return
        old_name = habit.name

        new_name = input("Enter the new habit name: ").strip()
        new_name = self.normalize_name(new_name)
        if not new_name:
            print("New habit name cannot be empty.")
            return
        if new_name in self.habits:
            print(f"Habit '{new_name}' already exists.")
            return
        if new_name == old_name:
            print("Habit name is already set to that.")
            return

        self.habits[new_name] = self.habits.pop(old_name)
        self.habits[new_name].name = new_name
        if old_name in self.reminder_timers:
            self.cancel_reminder(old_name)
            self.schedule_reminder(new_name)
        self.save_habits()
        print(f"Habit '{old_name}' has been renamed to '{new_name}'.")

    def edit_habit_category(self):
        if not self.habits:
            print("No habits to edit.")
            return

        print("\n--- Your Habits ---")
        for habit in self.habits.values():
            print(f"- {habit.name} [Category: {habit.category}]")
        print()

        habit = self.select_habit("Choose the habit to recategorize by number or name: ")
        if not habit:
            print("Habit not found.")
            return

        category = input("Enter the new category name: ").strip()
        if not category:
            print("Category name cannot be empty.")
            return

        habit.category = category
        self.save_habits()
        print(f"Habit '{habit.name}' is now in category '{category}'.")

    def set_habit_reminder(self):
        if not self.habits:
            print("No habits to set reminders for.")
            return

        print("\n--- Reminders ---")
        for habit in self.habits.values():
            print(f"- {habit.name} - Reminder: {habit.reminder_time or 'None'}")
        print()

        habit = self.select_habit("Choose the habit to set a reminder for by number or name: ")
        if not habit:
            print("Habit not found.")
            return

        new_time = input("Enter a daily reminder time in HH:MM format (leave blank to remove): ").strip()
        if new_time:
            try:
                hour, minute = map(int, new_time.split(":"))
                if not (0 <= hour < 24 and 0 <= minute < 60):
                    raise ValueError
            except ValueError:
                print("Please enter a valid time in HH:MM format.")
                return
            habit.reminder_time = f"{hour:02d}:{minute:02d}"
            self.schedule_reminder(habit.name)
            print(f"Reminder set for '{habit.name}' at {habit.reminder_time} daily.")
        else:
            habit.reminder_time = None
            self.cancel_reminder(habit.name)
            print(f"Reminder removed for '{habit.name}'.")
        self.save_habits()

    def show_calendar(self):
        if not self.habits:
            print("No habits to display.")
            return

        habit = self.select_habit("Choose a habit for calendar view by number or name: ")
        if not habit:
            print("Habit not found.")
            return

        print(f"\n--- Calendar for {habit.name} ---")
        today = datetime.now().date()
        for offset in range(6, -1, -1):
            date_value = today - timedelta(days=offset)
            date_str = format_date(date_value)
            entry = habit.history.get(date_str)
            completed = False
            note = None
            if isinstance(entry, dict):
                completed = bool(entry.get("completed"))
                note = entry.get("note")
            else:
                completed = bool(entry)
            mark = "✓" if completed else "✗"
            line = f"{date_value.strftime('%b %d')} {mark}"
            if note:
                line += f" - Note: {note}"
            print(line)

    def show_heatmap(self):
        if not self.habits:
            print("No habits to display.")
            return

        habit = self.select_habit("Choose a habit for heatmap view by number or name: ")
        if not habit:
            print("Habit not found.")
            return

        print(f"\n--- 30-Day Heatmap for {habit.name} ---")
        days = habit.get_last_n_days(30)
        start_date = days[0][0]
        end_date = days[-1][0]

        # Map dates
        days_map = {format_date(d): completed for d, completed, _ in days}

        # Start from the Monday of the first week for alignment
        first_monday = start_date - timedelta(days=start_date.weekday())
        current = first_monday
        weeks = []
        while current <= end_date:
            week = []
            for i in range(7):
                d = current + timedelta(days=i)
                if start_date <= d <= end_date:
                    completed = days_map.get(format_date(d), False)
                    week.append('█' if completed else '·')
                else:
                    week.append(' ')
            weeks.append(week)
            current += timedelta(days=7)

        days_of_week = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"]
        print(f"Range: {start_date} to {end_date}")
        # Print rows for each weekday
        for wd_idx in range(7):
            row = [weeks[w][wd_idx] for w in range(len(weeks))]
            print(f"{days_of_week[wd_idx]} {' '.join(row)}")

    def search_habits(self):
        if not self.habits:
            print("No habits to search.")
            return

        query = input("Enter search term (name or category): ").strip().lower()
        if not query:
            print("Empty search.")
            return

        matches = [h for h in self.habits.values() if query in h.name.lower() or query in (h.category or "").lower()]
        if not matches:
            print("No matches found.")
            return

        print(f"Found {len(matches)} match(es):")
        for idx, habit in enumerate(matches, 1):
            print(f"{idx}. {habit.name} | Category: {habit.category} | Days: {habit.days_completed} | Difficulty: {habit.difficulty or 'N/A'}")

        # Allow quick selection to view details
        choice = input("Enter a number to view details, or press Enter to return: ").strip()
        if choice.isdigit():
            i = int(choice) - 1
            if 0 <= i < len(matches):
                h = matches[i]
                print(f"\n-- {h.name} --")
                print(json.dumps(h.to_dict(), indent=2))
            else:
                print("Invalid selection.")

    def show_dashboard(self):
        print("\n=== Dashboard ===")
        total = len(self.habits)
        print(f"Total habits: {total}")
        if not self.habits:
            return

        by_completion = sorted(self.habits.values(), key=lambda h: h.completion_percentage(), reverse=True)
        by_current = sorted(self.habits.values(), key=lambda h: h.compute_streaks()[0], reverse=True)

        print("Top by completion:")
        for h in by_completion[:3]:
            print(f" - {h.name}: {h.completion_percentage()}% ({h.days_completed} days)")

        print("Top current streaks:")
        for h in by_current[:3]:
            print(f" - {h.name}: {h.compute_streaks()[0]} days")
        print("=== End Dashboard ===\n")

    def show_statistics(self):
        if not self.habits:
            print("No habit statistics available.")
            return

        best_habit = None
        best_rate = -1
        longest_streak_habit = None
        longest_streak_value = 0
        best_current_streak_habit = None
        overall_best_current = 0

        print("\n--- Habit Statistics ---")
        for habit in self.habits.values():
            completed_days = sum(1 for _, completed, _ in habit.history_items() if completed)
            total_days = len(habit.history)
            consistency_rate = int((completed_days / total_days) * 100) if total_days else 0
            current_streak, longest_streak = habit.compute_streaks()
            month_completed, month_total = habit.monthly_success()
            monthly_rate = int((month_completed / month_total) * 100) if month_total else 0
            long_inactive = habit.longest_inactive_period()

            if consistency_rate > best_rate:
                best_rate = consistency_rate
                best_habit = habit.name
            if longest_streak > longest_streak_value:
                longest_streak_value = longest_streak
                longest_streak_habit = habit.name
            if current_streak > overall_best_current:
                overall_best_current = current_streak
                best_current_streak_habit = habit.name

            print(f"{habit.name}:")
            print(f"  Completed: {completed_days} | Missed: {habit.missed_days}")
            print(f"  Monthly: {month_completed}/{month_total} days ({monthly_rate}%)")
            if long_inactive is not None:
                print(f"  Longest inactive period: {long_inactive} days")
            print(f"  Current streak: {current_streak} | Longest streak: {longest_streak}")
            print(f"  Consistency: {consistency_rate}%")
            print()

        print("--- Leaderboard ---")
        if best_habit:
            print(f"🏆 Most consistent: {best_habit} ({best_rate}%)")
        if longest_streak_habit:
            print(f"🔥 Longest streak: {longest_streak_habit} ({longest_streak_value} days)")
        if best_current_streak_habit:
            print(f"📈 Best current streak: {best_current_streak_habit} ({overall_best_current} days)")
        print(f"Total habits: {len(self.habits)}")

    def export_progress_to_csv(self):
        if not self.habits:
            print("No habits to export.")
            return

        summary_file = "habit_summary.csv"
        history_file = "habit_history.csv"

        try:
            with open(summary_file, "w", newline="", encoding="utf-8") as summary_csv:
                writer = csv.writer(summary_csv)
                writer.writerow([
                    "Habit",
                    "Category",
                    "Goal",
                    "Daily Goal",
                    "Status",
                    "Difficulty",
                    "Days Completed",
                    "Missed Days",
                    "Current Streak",
                    "Longest Streak",
                    "Completion %",
                    "Reminder Time",
                ])
                for habit in self.habits.values():
                    current_streak, longest_streak = habit.compute_streaks()
                    writer.writerow([
                        habit.name,
                        habit.category,
                        habit.goal,
                        habit.daily_goal or "",
                        habit.status,
                        habit.difficulty or "",
                        habit.days_completed,
                        habit.missed_days,
                        current_streak,
                        longest_streak,
                        habit.completion_percentage(),
                        habit.reminder_time or "",
                    ])

            with open(history_file, "w", newline="", encoding="utf-8") as history_csv:
                writer = csv.writer(history_csv)
                writer.writerow(["Habit", "Date", "Completed", "Note"])
                for habit in self.habits.values():
                    # Sort by date string (ISO format) for chronological order
                    entries = []
                    for date_str, completed, note in habit.history_items():
                        entries.append((date_str, completed, note))
                    for date_str, completed, note in sorted(entries, key=lambda x: x[0]):
                        writer.writerow([habit.name, date_str, "Yes" if completed else "No", note or ""])

            print(f"Exported habit summary to {summary_file} and history to {history_file}.")
        except IOError as error:
            print(f"Error exporting CSV: {error}")

    def import_habits(self, file_path):
        """Import habits from a JSON file and merge into current data."""
        if not os.path.exists(file_path):
            print("Import file not found.")
            return
        try:
            with open(file_path, "r", encoding="utf-8") as f:
                raw = json.load(f)
        except Exception as e:
            print(f"Error reading import file: {e}")
            return

        for name, data in raw.items():
            norm = self.normalize_name(name)
            incoming = Habit.from_dict(norm, data)
            if norm in self.habits:
                # Merge history
                existing = self.habits[norm]
                for d, completed, note in incoming.history_items():
                    if d not in existing.history:
                        entry = {"completed": completed}
                        if note:
                            entry["note"] = note
                        existing.history[d] = entry
                # Recompute days_completed and last_logged
                existing.days_completed = sum(1 for _, c, _ in existing.history_items() if c)
                dates = [datetime.strptime(d, "%Y-%m-%d").date() for d, _, _ in existing.history_items()]
                if dates:
                    existing.last_logged = format_date(max(dates))
                existing.refresh_missed_days()
            else:
                self.habits[norm] = incoming
        self.save_habits()
        print("Import complete.")

    def main_page(self):
        # Dashboard shown once at startup
        self.show_dashboard()
        while True:
            print()
            print("-----Welcome to the Habit Tracker!-----")
            print()
            print("Please select an option:")
            print("1: Check Habits")
            print("2: Add Habit")
            print("3: Delete Habit")
            print("4: Log Day")
            print("5: Edit Habit Name")
            print("6: Edit Habit Category")
            print("7: Set Habit Reminder")
            print("8: Show Habit Calendar")
            print("9: Show Habit Statistics")
            print("10: Export Progress to CSV")
            print("12: Show Heatmap")
            print("13: Search Habits")
            print("11: Exit")
            print()
            choice = input("Enter your choice(1-11): ").strip()

            if choice == "1":
                self.check_habits()
            elif choice == "2":
                self.add_habit()
            elif choice == "3":
                self.delete_habit()
            elif choice == "4":
                self.log_day()
            elif choice == "5":
                self.edit_habit_name()
            elif choice == "6":
                self.edit_habit_category()
            elif choice == "7":
                self.set_habit_reminder()
            elif choice == "8":
                self.show_calendar()
            elif choice == "9":
                self.show_statistics()
            elif choice == "10":
                self.export_progress_to_csv()
            elif choice == "12":
                self.show_heatmap()
            elif choice == "13":
                self.search_habits()
            elif choice == "11":
                self.save_habits()
                print("Exiting the program. Goodbye!")
                break
            else:
                print("Invalid choice. Please try again.")


if __name__ == "__main__":
    tracker = HabitTracker()
    tracker.main_page()
