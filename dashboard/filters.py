"""One row of filters above every page, and the slices of data they select."""

from dataclasses import dataclass, field
from datetime import timedelta

import pandas as pd
import streamlit as st

# Whole weeks, so a period and the one before it hold the same weekdays
PERIODS = {"Last 7 days": 7, "Last 28 days": 28, "Last 13 weeks": 91, "Last 52 weeks": 364}
KEYS = ("period", "dates", "region", "channel", "category")


@dataclass
class Slice:
    start: pd.Timestamp
    end: pd.Timestamp
    first_day: pd.Timestamp
    where: dict[str, list[str]] = field(default_factory=dict)

    @property
    def days(self) -> int:
        return (self.end - self.start).days + 1

    @property
    def has_prior(self) -> bool:
        return self.start - timedelta(days=self.days) >= self.first_day

    def _cut(self, frame: pd.DataFrame, start, end) -> pd.DataFrame:
        keep = frame["day"].between(start, end)
        for column, values in self.where.items():
            if values and column in frame:
                keep &= frame[column].isin(values)
        return frame[keep]

    def now(self, frame: pd.DataFrame) -> pd.DataFrame:
        return self._cut(frame, self.start, self.end)

    def before(self, frame: pd.DataFrame) -> pd.DataFrame | None:
        """The period of the same length just before this one, or None if our history doesn't reach that far."""
        if not self.has_prior:
            return None
        return self._cut(frame, self.start - timedelta(days=self.days), self.start - timedelta(days=1))


def remember() -> None:
    """Streamlit forgets a filter when a page doesn't draw it. Touching the value keeps it."""
    for key in KEYS:
        if key in st.session_state:
            st.session_state[key] = st.session_state[key]


def row(days: pd.DataFrame, choices: dict[str, list[str]]) -> Slice:
    complete = days.loc[days["is_complete_day"], "day"]
    first, last = complete.min(), complete.max()
    columns = st.columns([1.2, *[1] * len(choices)])
    with columns[0]:
        st.session_state.setdefault("period", "Last 28 days")
        period = st.selectbox("Period", [*PERIODS, "All history", "Custom"], key="period")
    if period == "Custom":
        with columns[0]:
            st.session_state.setdefault("dates", (last.date() - timedelta(days=27), last.date()))
            picked = st.date_input("Dates", key="dates", min_value=first.date(), max_value=last.date())
        # Only one end is set while the user is still choosing
        start, end = pd.Timestamp(picked[0]), pd.Timestamp(picked[-1])
    elif period == "All history":
        start, end = first, last
    else:
        start, end = max(first, last - timedelta(days=PERIODS[period] - 1)), last
    where = {}
    for column, (name, values) in zip(columns[1:], choices.items(), strict=True):
        with column:
            where[name] = st.multiselect(name.capitalize(), values, key=name, placeholder="All")
    result = Slice(start, end, first, where)
    against = (
        "compared with the same number of days before" if result.has_prior else "no earlier period to compare with"
    )
    st.caption(f"{start:%-d %b %Y} to {end:%-d %b %Y}, {against}. Today is left out until the day is complete.")
    return result
