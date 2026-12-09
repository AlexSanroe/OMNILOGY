"""Chart helpers using the OMNILOGY visual system."""
from __future__ import annotations

import plotly.graph_objects as go
from config.theme import COLORS

PALETTE = [COLORS["accent"], "#D9A36C", "#9A8F7D", "#7A8EA3", "#8BA48C", "#B0A28F", "#6F7279"]


def apply_layout(fig: go.Figure, *, height: int = 360, title: str = "") -> go.Figure:
    fig.update_layout(
        title={"text": title, "font": {"size": 14, "color": COLORS["text"]}} if title else None,
        paper_bgcolor="rgba(0,0,0,0)",
        plot_bgcolor="rgba(0,0,0,0)",
        font={"family": "Inter, Segoe UI, sans-serif", "color": COLORS["text"], "size": 11},
        margin={"l": 18, "r": 18, "t": 42 if title else 16, "b": 28},
        height=height,
        hoverlabel={"bgcolor": COLORS["surface_2"], "font_color": COLORS["text"]},
        legend={"orientation": "h", "y": -0.16, "font": {"size": 10}},
        xaxis={"gridcolor": "#29292D", "zeroline": False, "linecolor": "#303035",
               "tickfont": {"color": COLORS["muted"]}},
        yaxis={"gridcolor": "#29292D", "zeroline": False, "linecolor": "#303035",
               "tickfont": {"color": COLORS["muted"]}},
        barcornerradius=3,
    )
    return fig


def donut(labels, values, title: str = "", height: int = 340) -> go.Figure:
    fig = go.Figure(go.Pie(
        labels=list(labels), values=list(values), hole=.63,
        marker={"colors": PALETTE, "line": {"color": COLORS["bg"], "width": 2}},
        textinfo="percent", textfont={"size": 10, "color": COLORS["text"]},
        hovertemplate="<b>%{label}</b><br>%{value} records<extra></extra>",
    ))
    fig.update_layout(annotations=[{
        "text": f"<b>{sum(values):,}</b><br><span style='font-size:10px'>records</span>",
        "x": .5, "y": .5, "showarrow": False, "font": {"color": COLORS["text"], "size": 18},
    }])
    return apply_layout(fig, height=height, title=title)


def horizontal_bar(labels, values, title: str = "", height: int = 340) -> go.Figure:
    fig = go.Figure(go.Bar(
        x=list(values), y=list(labels), orientation="h",
        marker={"color": COLORS["accent"], "line": {"width": 0}},
        text=[f"{v}" for v in values], textposition="outside",
        textfont={"color": COLORS["muted"], "size": 10},
        hovertemplate="<b>%{y}</b><br>%{x}<extra></extra>",
    ))
    fig.update_layout(yaxis={"autorange": "reversed", "gridcolor": "rgba(0,0,0,0)"})
    return apply_layout(fig, height=height, title=title)


def line_chart(x, y, name: str = "Records", title: str = "", height: int = 330) -> go.Figure:
    fig = go.Figure(go.Scatter(
        x=list(x), y=list(y), mode="lines+markers", name=name,
        line={"color": COLORS["accent"], "width": 2.4, "shape": "spline", "smoothing": .5},
        marker={"size": 5, "color": COLORS["accent"], "line": {"color": COLORS["bg"], "width": 1}},
        fill="tozeroy", fillcolor="rgba(244,119,33,.08)",
        hovertemplate="%{x}<br>%{y} " + name.lower() + "<extra></extra>",
    ))
    return apply_layout(fig, height=height, title=title)


def stacked_trend(x, real, demo, title: str = "", height: int = 330) -> go.Figure:
    fig = go.Figure()
    fig.add_trace(go.Bar(x=list(x), y=list(real), name="Real records",
                         marker_color=COLORS["accent"]))
    fig.add_trace(go.Bar(x=list(x), y=list(demo), name="Demonstration",
                         marker_color="#5F5F66"))
    fig.update_layout(barmode="stack")
    return apply_layout(fig, height=height, title=title)
