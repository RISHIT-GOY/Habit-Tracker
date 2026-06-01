import unittest
from datetime import datetime, timedelta
from Main import Habit

class TestHabit(unittest.TestCase):
    def test_record_and_serialize(self):
        h = Habit(name='Test', goal=5)
        # record today
        h.record_day(True, note='Did it')
        self.assertEqual(h.days_completed, 1)
        today = datetime.now().date()
        ds = today.strftime('%Y-%m-%d')
        self.assertIn(ds, h.history)
        entry = h.history[ds]
        self.assertIsInstance(entry, dict)
        self.assertTrue(entry.get('completed'))
        self.assertEqual(entry.get('note'), 'Did it')

    def test_from_to_dict(self):
        h = Habit(name='X', goal=10, difficulty=3)
        h.record_day(True)
        d = h.to_dict()
        h2 = Habit.from_dict('X', d)
        self.assertEqual(h2.goal, 10)
        self.assertEqual(h2.difficulty, 3)
        self.assertEqual(h2.days_completed, h.days_completed)

if __name__ == '__main__':
    unittest.main()
