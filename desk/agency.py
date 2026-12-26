"""Everything that is different for each agency. Kite Harbour is made up."""
from datetime import datetime, timedelta, timezone

NAME = "Kite Harbour Study Abroad"
ZONE = timezone(timedelta(hours=5))          # Pakistan time, no daylight saving
OPEN, CLOSE = 10, 19                         # counsellors call back 10:00 to 19:00
CLOSED_DAYS = {6}                            # Sunday
FACTS = """
- Countries we help with: United Kingdom, Canada, Australia, Germany, Italy, Malaysia.
- Levels: bachelor's, master's, foundation year, language course.
- The first talk with a counsellor is free, by phone or in the office, about 30 minutes.
- Office: 2nd floor, Lantern Plaza, Lahore. Open Monday to Saturday, 10 am to 7 pm. Closed on Sunday.
- To bring: passport, mark sheets, English test result if there is one.
- We do not lend money and do not sell admissions, bank statements or test results.
"""


def now():
    return datetime.now(ZONE)
