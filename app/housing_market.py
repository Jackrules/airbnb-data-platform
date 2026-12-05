"""
Housing market page: a US map of metro home values and a New York vs peer-city comparison.

Context for the Airbnb analysis: what owning a home costs in New York compared with other
large US metros, and how tight the New York for-sale market is. Data: Zillow Research
(see scripts/prepare_zillow.py).

    python scripts/prepare_zillow.py
    streamlit run app/housing_market.py

The page only needs the two functions below, so the dashboard can import render() as one tab
or page of the main app.
"""
import sys
from pathlib import Path

import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
import streamlit as st

sys.path.insert(0, str(Path(__file__).resolve().parent))
import theme  # noqa: E402
from housing_data import MEASURES, NYC, US, comparison_table, load, snapshot  # noqa: E402

# Categorical slots (fixed order; a metro keeps its colour while it stays selected).
SERIES = ["#0d9488", "#f47230", "#257de0", "#f2a600", "#ee7fac", "#008a17", "#6a4ce2", "#ec4647"]
US_GRAY = "#8a8a8a"
# Sequential (one hue, light -> dark) and diverging (red <- gray -> blue) scales.
SEQUENTIAL = ["#d5f2ee", "#a7e1d9", "#6fc9bd", "#36ab9f", "#0d9488", "#0b766d", "#0a524d"]
DIVERGING = [[0, "#a52a2b"], [0.25, "#ec4647"], [0.42, "#f6b0b0"], [0.5, "#e4e4e4"],
             [0.58, "#9dc8f7"], [0.75, "#338ced"], [1, "#0f4a96"]]
DEFAULT_PEERS = [NYC, "Los Angeles, CA", "Chicago, IL", "Miami, FL", "Boston, MA",
                 "San Francisco, CA", "Washington, DC"]
TOP_N = {"Largest 50 metros": 50, "Largest 100": 100, "Largest 300": 300, "All metros": 10_000}


def fmt(value, unit: str) -> str:
    if value is None or pd.isna(value):
        return "n/a"
    if unit == "usd":
        return f"${value / 1e6:,.2f}M" if value >= 1e6 else f"${value / 1e3:,.0f}K"
    if unit == "pct":
        return f"{value:+.1f}%"
    if unit == "months":
        return f"{value:.1f} mo"
    return f"{value:,.0f}"


def hover_value(unit: str) -> str:
    return {"usd": "$%{customdata[1]:,.0f}", "pct": "%{customdata[1]:+.1f}%",
            "months": "%{customdata[1]:.1f} months"}.get(unit, "%{customdata[1]:,.0f}")


@st.cache_data(show_spinner="Loading Zillow metro data")
def get_data():
    return load()


# ---------------------------------------------------------------- map
def map_tab(dim: pd.DataFrame, fact: pd.DataFrame) -> None:
    c1, c2, c3 = st.columns([2, 3, 2])
    measure = c1.selectbox("Measure", list(MEASURES), format_func=lambda k: MEASURES[k][0], key="map_measure")
    label, unit, note = MEASURES[measure]
    months = sorted(fact.loc[fact[measure].notna(), "month"].unique())
    month = c2.select_slider("Month", options=months, value=months[-1],
                             format_func=lambda m: pd.Timestamp(m).strftime("%b %Y"), key="map_month")
    top_label = c3.selectbox("Metros shown", list(TOP_N), index=2, key="map_top")

    snap = snapshot(dim, fact, pd.Timestamp(month))
    us_row = snap[snap.metro == US]
    metros = snap[(snap.region_type == "msa") & (snap.size_rank <= TOP_N[top_label])
                  & snap[measure].notna() & snap.lat.notna()].copy()
    if metros.empty:
        st.info("No metros have this measure for the selected month.")
        return
    metros["rank"] = metros[measure].rank(ascending=False, method="min").astype(int)
    ny = metros[metros.metro == NYC]

    k1, k2, k3, k4 = st.columns(4)
    k1.metric(f"New York: {label.lower()}", fmt(ny[measure].iloc[0], unit) if len(ny) else "n/a")
    k2.metric(f"United States: {label.lower()}", fmt(us_row[measure].iloc[0], unit) if len(us_row) else "n/a")
    k3.metric("New York rank", f"{ny['rank'].iloc[0]} of {len(metros)}" if len(ny) else "n/a",
              help="1 = highest value among the metros shown")
    k4.metric("Median of metros shown", fmt(metros[measure].median(), unit))

    # Bubble size = market size (homes for sale, else a constant); colour = selected measure.
    size_src = metros["for_sale_inventory"].astype(float)
    metros["bubble"] = size_src.fillna(size_src.median()).clip(lower=200) ** 0.5
    if unit == "pct":
        lim = float(metros[measure].abs().quantile(0.98))
        color_kw = dict(color_continuous_scale=DIVERGING, range_color=(-lim, lim))
    else:
        lo, hi = metros[measure].quantile([0.02, 0.98])
        color_kw = dict(color_continuous_scale=SEQUENTIAL, range_color=(float(lo), float(hi)))

    metros = metros.sort_values("bubble", ascending=False)  # small bubbles drawn on top
    fig = px.scatter_geo(metros, lat="lat", lon="lon", color=measure, size="bubble", size_max=28,
                         scope="usa", custom_data=["metro", measure, "rank", "for_sale_inventory"],
                         **color_kw)
    fig.update_traces(marker=dict(line=dict(width=1, color="white"), opacity=0.9),
                      hovertemplate="<b>%{customdata[0]}</b><br>" + label + ": " + hover_value(unit)
                      + "<br>Rank %{customdata[2]} of " + str(len(metros))
                      + "<br>Homes for sale: %{customdata[3]:,.0f}<extra></extra>")
    if len(ny):
        fig.add_trace(go.Scattergeo(lat=ny.lat, lon=ny.lon, mode="markers+text", text=["New York"],
                                    textposition="middle right", textfont=dict(size=13),
                                    marker=dict(size=34, color="rgba(0,0,0,0)", line=dict(width=2, color="#191919")),
                                    hoverinfo="skip", showlegend=False))
    fig.update_layout(height=560, margin=dict(l=0, r=0, t=10, b=0),
                      coloraxis_colorbar=dict(title=label, thickness=12,
                                              tickformat="$,.0s" if unit == "usd" else None,
                                              ticksuffix="%" if unit == "pct" else None),
                      geo=dict(bgcolor="rgba(0,0,0,0)", lakecolor="rgba(0,0,0,0)", landcolor="#f3f3f3",
                               subunitcolor="#cfcfcf", showlakes=False))
    st.plotly_chart(fig, width="stretch")
    st.caption(f"{note} Bubble size: homes for sale. Each metro is placed at its principal city. "
               f"Colour scale clipped at the 2nd and 98th percentiles.")

    # Ranking: top 15 by the measure, New York always included and highlighted.
    top = metros.nsmallest(15, "rank")
    if len(ny) and NYC not in set(top.metro):
        top = pd.concat([top, ny.assign(**{"rank": ny["rank"]})])
    top = top.sort_values(measure)
    colors = ["#172d40" if m == NYC else theme.TEAL for m in top.metro]
    bar = go.Figure(go.Bar(x=top[measure], y=[f"{m}  (#{r})" for m, r in zip(top.metro, top["rank"])],
                           orientation="h", marker=dict(color=colors, cornerradius=4),
                           customdata=top[["metro", measure]].values,
                           hovertemplate="<b>%{customdata[0]}</b><br>" + hover_value(unit) + "<extra></extra>"))
    if len(us_row) and pd.notna(us_row[measure].iloc[0]):
        bar.add_vline(x=float(us_row[measure].iloc[0]), line_dash="dash", line_color=US_GRAY,
                      annotation_text="US", annotation_position="bottom right")
    bar.update_layout(height=40 + 26 * len(top), margin=dict(l=0, r=10, t=30, b=0), bargap=0.25,
                      title=dict(text=f"Highest {label.lower()}, {pd.Timestamp(month):%b %Y}", font=dict(size=15)),
                      xaxis=dict(tickformat="$,.0f" if unit == "usd" else None,
                                 ticksuffix="%" if unit == "pct" else None, gridcolor="#e6e6e6"))
    st.plotly_chart(bar, width="stretch")

    with st.expander("Table view"):
        cols = ["rank", "metro", measure, "home_value_usd", "home_value_yoy_pct", "for_sale_inventory",
                "sales_count", "months_of_supply"]
        cols = list(dict.fromkeys(cols))
        st.dataframe(metros.sort_values("rank")[cols], hide_index=True, width="stretch")


# ---------------------------------------------------------------- city comparison
def stable_colors(selected: list[str]) -> dict:
    """Keep each metro's colour while it stays selected; new metros take the first free slot."""
    held = {m: c for m, c in st.session_state.get("metro_colors", {}).items() if m in selected}
    for m in selected:
        if m not in held:
            held[m] = next(c for c in SERIES if c not in held.values())
    st.session_state["metro_colors"] = held
    return held


def line_chart(series: pd.DataFrame, measure: str, title: str, colors: dict, unit: str,
               indexed: bool = False, height: int = 360) -> go.Figure:
    fig = go.Figure()
    for metro, g in series.groupby("metro", sort=False):
        is_us, is_ny = metro == US, metro == NYC
        fig.add_trace(go.Scatter(
            x=g.month, y=g[measure], name=metro, mode="lines",
            line=dict(width=3 if is_ny else 1.6, color=US_GRAY if is_us else colors[metro],
                      dash="dash" if is_us else None),
            hovertemplate="%{y:" + (",.1f" if indexed else {"usd": "$,.0f", "pct": "+.1f", "months": ".1f"}.get(unit, ",.0f"))
            + "}" + ("%" if unit == "pct" and not indexed else "") + "<extra>" + metro + "</extra>"))
        last = g.dropna(subset=[measure]).tail(1)
        if len(last) and is_ny:  # direct label on New York only; the legend names the rest
            fig.add_annotation(x=last.month.iloc[0], y=last[measure].iloc[0], text="New York",
                               showarrow=False, xanchor="left", xshift=6, font=dict(size=12))
    if unit == "pct" and not indexed:
        fig.add_hline(y=0, line_color="#bdbdbd", line_width=1)
    fig.update_layout(title=dict(text=title, font=dict(size=15)), height=height, hovermode="x unified",
                      margin=dict(l=0, r=70, t=40, b=0), legend=dict(orientation="h", y=-0.15),
                      yaxis=dict(gridcolor="#e6e6e6",
                                 tickformat="$,.0f" if unit == "usd" and not indexed else None,
                                 ticksuffix="%" if unit == "pct" else None),
                      xaxis=dict(showgrid=False, range=[series.month.min(), series.month.max()]))
    return fig


def comparison_tab(dim: pd.DataFrame, fact: pd.DataFrame) -> None:
    options = dim[dim.region_type == "msa"].sort_values("size_rank").metro.tolist()
    c1, c2, c3 = st.columns([5, 2, 2])
    selected = c1.multiselect("Metros (up to 8)", options, default=[m for m in DEFAULT_PEERS if m in options],
                              max_selections=8, key="cmp_metros")
    start_year = c2.selectbox("From", list(range(2000, 2026)), index=list(range(2000, 2026)).index(2015),
                              key="cmp_start")
    show_us = c3.toggle("Show US average", value=True, key="cmp_us")
    if not selected:
        st.info("Pick at least one metro.")
        return
    colors = stable_colors(selected)

    table, latest = comparison_table(dim, fact, selected)
    if not show_us:
        table = table[table.Metro != US]
    st.markdown(f"**Scorecard, {latest:%B %Y}**")
    st.dataframe(
        table, hide_index=True, width="stretch",
        column_config={
            "Typical home value": st.column_config.NumberColumn(format="dollar"),
            "1-year change %": st.column_config.NumberColumn(format="%+.1f%%"),
            "5-year change %": st.column_config.NumberColumn(format="%+.1f%%"),
            "Homes for sale": st.column_config.NumberColumn(format="localized"),
            "Sold per month": st.column_config.NumberColumn(format="localized"),
            "Months of supply": st.column_config.NumberColumn(format="%.1f"),
            "Value vs US": st.column_config.NumberColumn(format="%.2fx", help="Typical home value / US value"),
        })

    names = ([US] if show_us else []) + selected
    series = fact.merge(dim[["region_id", "metro"]], on="region_id")
    series = series[series.metro.isin(names) & (series.month.dt.year >= start_year)].copy()
    series["metro"] = pd.Categorical(series.metro, categories=names, ordered=True)
    series = series.sort_values(["metro", "month"])
    series["metro"] = series.metro.astype(str)

    indexed = st.radio("Home value as", ["Dollars", f"Index ({start_year} = 100)"], horizontal=True,
                       key="cmp_index") != "Dollars"
    value = series[["metro", "month", "home_value_usd"]].dropna().copy()
    if indexed:
        base = value.groupby("metro").home_value_usd.transform("first")
        value["home_value_usd"] = 100 * value.home_value_usd / base
    left, right = st.columns(2)
    left.plotly_chart(line_chart(value, "home_value_usd",
                                 f"Typical home value{' (indexed)' if indexed else ''}", colors,
                                 "usd", indexed), width="stretch")
    right.plotly_chart(line_chart(series.dropna(subset=["home_value_yoy_pct"]), "home_value_yoy_pct",
                                  "1-year change in home value", colors, "pct"), width="stretch")

    left, right = st.columns(2)
    supply = series[series.month >= "2018-03-31"].dropna(subset=["months_of_supply"])
    left.plotly_chart(line_chart(supply, "months_of_supply", "Months of supply (below 4 = seller's market)",
                                 colors, "months"), width="stretch")
    # Inventory differs 50x across metros, so compare it indexed to its first month.
    inv = series[series.month >= "2018-03-31"].dropna(subset=["for_sale_inventory"]).copy()
    inv["for_sale_inventory"] = inv.for_sale_inventory.astype(float)
    inv["inv_index"] = 100 * inv.for_sale_inventory / inv.groupby("metro").for_sale_inventory.transform("first")
    right.plotly_chart(line_chart(inv, "inv_index", f"Homes for sale (index, {inv.month.min():%b %Y} = 100)",
                                  colors, "count", indexed=True), width="stretch")
    missing = [m for m in selected if m not in set(supply.metro)]
    if missing:
        st.caption("No sales counts (so no months of supply) for: " + ", ".join(missing)
                   + ". Zillow publishes sales for the largest 300 metros only.")
    with st.expander("Table view (monthly data)"):
        st.dataframe(series[["metro", "month", "home_value_usd", "home_value_yoy_pct", "for_sale_inventory",
                             "sales_count", "months_of_supply"]], hide_index=True, width="stretch")


def render() -> None:
    theme.apply()
    try:
        dim, fact = get_data()
    except FileNotFoundError as exc:
        # Same behaviour as the other pages: say what is missing instead of showing a traceback.
        st.error(f"The Zillow housing data is not available. {exc}")
        return
    except Exception as exc:  # for example HOUSING_SOURCE=mysql and the warehouse cannot be reached
        st.error(f"The housing data could not be loaded ({type(exc).__name__}). Run "
                 "`python scripts/prepare_zillow.py`, or check the MySQL settings when HOUSING_SOURCE=mysql.")
        return
    theme.hero("NEW YORK METRO  /  HOUSING MARKET CONTEXT",
               "How expensive is New York to own?",
               "Typical home values, price growth and for-sale supply in the New York metro area against "
               "other US metros: the ownership backdrop to the city's Airbnb prices.",
               f"ZILLOW RESEARCH  •  SINGLE-FAMILY AND CONDO  •  THROUGH {fact.month.max():%B %Y}".upper())
    st.caption("Zillow covers the whole New York metro area (NYC, Long Island, northern New Jersey, Hudson "
               "Valley); the Airbnb data covers New York City only, so the two are compared, not joined.")
    tab_map, tab_cmp = st.tabs(["Housing price map", "City comparison"])
    with tab_map:
        map_tab(dim, fact)
    with tab_cmp:
        comparison_tab(dim, fact)


if __name__ == "__main__":
    st.set_page_config(page_title="Housing market", layout="wide")
    render()
