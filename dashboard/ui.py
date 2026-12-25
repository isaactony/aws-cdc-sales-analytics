"""Colours, number formats and the few pieces every page is made of."""

from collections.abc import Callable

import pandas as pd
import plotly.graph_objects as go
import streamlit as st

# One light theme, set in .streamlit/config.toml. The order and steps come from a palette checked for colour blindness
COLOURS = {
    "surface": "#ffffff", "ink": "#191919", "muted": "#666666", "grid": "#e7e7e7", "axis": "#c2c2c2",
    "main": "#257de0", "context": "#b9b9b9", "critical": "#dc3c3d",
    "ramp": ["#cce3fd", "#84b9f3", "#338ced", "#2370cd", "#0e3d7e"],
}  # fmt: skip


def compact(value: float) -> str:
    size = abs(value)
    for limit, letter in ((1e9, "B"), (1e6, "M"), (1e4, "K")):
        if size >= limit:
            number = value / (1e3 if letter == "K" else limit)
            return f"{number:,.1f}{letter}"
    return f"{value:,.0f}"


def kes(value: float | None) -> str:
    if value is None or pd.isna(value):
        return "n/a"
    return f"{'-' if value < 0 else ''}KES {compact(abs(value))}"


def count(value: float | None) -> str:
    return "n/a" if value is None or pd.isna(value) else f"{value:,.0f}"


def percent(value: float | None) -> str:
    return "n/a" if value is None or pd.isna(value) else f"{value:.1%}"


def change(now: float | None, before: float | None, points: bool = False) -> str | None:
    if now is None or before is None or pd.isna(now) or pd.isna(before) or (not points and not before):
        return None
    return f"{(now - before) * 100:+.1f} points" if points else f"{now / before - 1:+.1%}"


def tiles(specs: list[tuple], now: dict, before: dict | None) -> None:
    """specs: (label, key, format, good direction up/down/none, help)"""
    for column, (label, key, show, good, note) in zip(st.columns(len(specs)), specs, strict=True):
        delta = change(now[key], before[key], points=show is percent) if before else None
        colour = {"up": "normal", "down": "inverse", "none": "off"}[good]
        column.metric(label, show(now[key]), delta, delta_color=colour, help=note, border=True)


def empty(frame: pd.DataFrame, what: str) -> bool:
    if len(frame):
        return False
    st.info(f"No {what} for these filters. Try a longer period, or clear a filter.", icon=":material/search_off:")
    return True


def style(figure: go.Figure, height: int) -> go.Figure:
    c = COLOURS
    figure.update_layout(
        height=height, margin={"l": 8, "r": 24, "t": 8, "b": 8}, bargap=0.35, barcornerradius=4,
        paper_bgcolor="rgba(0,0,0,0)", plot_bgcolor="rgba(0,0,0,0)", hoverlabel={"bgcolor": c["surface"]},
        font={"family": "system-ui, -apple-system, Segoe UI, sans-serif", "size": 13, "color": c["muted"]},
        legend={"orientation": "h", "y": 1.02, "yanchor": "bottom", "x": 0, "title": None},
    )  # fmt: skip
    for bar in figure.select_traces({"type": "bar", "orientation": "h"}):
        bar.width = min(0.6, 24 * max(1, len(bar.y)) / height)  # never thicker than about 24 pixels
    axis = {"gridcolor": c["grid"], "linecolor": c["axis"], "zeroline": False, "automargin": True}
    figure.update_xaxes(**axis)
    figure.update_yaxes(**axis)
    return figure


def chart(title: str, note: str, figure: go.Figure, table: pd.DataFrame, height: int = 320) -> None:
    """A titled chart, with the same numbers as a table underneath for anybody who can't use the picture."""
    style(figure, height)
    with st.container(border=True):
        st.markdown(f"**{title}**")
        st.caption(note)
        st.plotly_chart(figure, width="stretch", theme=None, key=title, config={"displayModeBar": False})
        with st.expander("Show as a table"):
            st.dataframe(table, hide_index=True, width="stretch")


def bars(frame: pd.DataFrame, name: str, value: str, show: Callable, colour: str | None = None) -> go.Figure:
    """Horizontal bars in the order given, first row on top, with the value at the tip."""
    c = COLOURS
    figure = go.Figure(
        go.Bar(
            x=frame[value], y=frame[name], orientation="h", marker_color=colour or c["main"], width=0.6,
            text=[show(v) for v in frame[value]], textposition="outside", cliponaxis=False,
            textfont_color=c["ink"], hovertemplate="%{y}<br>%{text}<extra></extra>",
        )
    )  # fmt: skip
    top = max(0, frame[value].max()) if len(frame) else 1
    low = min(0, frame[value].min()) if len(frame) else 0
    # Leave room for the value beside the longest bar, on both sides when some values are below zero
    room = ((top - low) or 1) * 0.28
    figure.update_xaxes(showticklabels=False, showgrid=False, range=[low - room * 1.6 if low < 0 else 0, top + room])
    figure.update_yaxes(autorange="reversed", showgrid=False)
    return figure


def by_time(frame: pd.DataFrame, columns: list[str], start: pd.Timestamp, end: pd.Timestamp) -> tuple:
    """Daily totals, or weekly ones when the period is long. Only whole weeks, so the ends don't look like drops."""
    days = pd.date_range(start, end)
    daily = frame.groupby("day")[columns].sum().reindex(days, fill_value=0).astype(float)
    if len(days) <= 92:
        return daily, "day"
    whole = daily.iloc[len(days) % 7 :]
    return whole.groupby((whole.index - whole.index[0]).days // 7).sum().set_index(whole.index[::7]), "week"


def trend(now: pd.Series, before: pd.Series | None, show: Callable) -> go.Figure:
    """This period in colour. The one before it in grey, laid over the same dates."""
    c = COLOURS
    figure = go.Figure()
    if before is not None and len(before) == len(now):
        figure.add_scatter(
            x=now.index, y=before.values, name="Period before", mode="lines", line={"color": c["context"], "width": 2},
            text=[show(v) for v in before], hovertemplate="Before: %{text}<extra></extra>",
        )  # fmt: skip
    figure.add_scatter(
        x=now.index, y=now.values, name="This period", mode="lines", line={"color": c["main"], "width": 2},
        text=[show(v) for v in now], hovertemplate="%{text}<extra></extra>",
    )  # fmt: skip
    figure.update_layout(hovermode="x unified", showlegend=len(figure.data) > 1)
    figure.update_xaxes(showgrid=False, tickformat="%-d %b<br>%Y" if len(now) > 60 else "%-d %b")
    figure.update_yaxes(rangemode="tozero", tickformat="~s", nticks=5)
    return figure
