from datetime import date

import pytest

from technic_hub.seasons import AUTUMN, SPRING, SUMMER, WINTER, current_season


@pytest.mark.parametrize(
    ("day", "season"),
    [
        (date(2026, 12, 1), WINTER),
        (date(2026, 2, 28), WINTER),
        (date(2026, 3, 1), SPRING),
        (date(2026, 6, 1), SUMMER),
        (date(2026, 8, 31), SUMMER),
        (date(2026, 9, 1), AUTUMN),
        (date(2026, 11, 30), AUTUMN),
    ],
)
def test_current_season_by_month(day, season):
    assert current_season(day) == season
