import os
from datetime import date, timedelta
from pathlib import Path

import pandas as pd
import requests
import streamlit as st

BASE_URL = "https://v3.football.api-sports.io"
APP_DIR = Path(__file__).parent

# Same starter competition list as Penalty Watch. Add more league IDs in the sidebar
# by editing this dictionary; API-Football coverage varies by competition and season.
LEAGUES = {
    "England - Premier League": 39,
    "England - Championship": 40,
    "England - League One": 41,
    "England - League Two": 42,
    "Spain - La Liga": 140,
    "Spain - Segunda División": 141,
    "Germany - Bundesliga": 78,
    "Germany - 2. Bundesliga": 79,
    "Italy - Serie A": 135,
    "Italy - Serie B": 136,
    "France - Ligue 1": 61,
    "France - Ligue 2": 62,
    "Netherlands - Eredivisie": 88,
    "Netherlands - Eerste Divisie": 89,
    "Portugal - Primeira Liga": 94,
    "Belgium - Pro League": 144,
    "Turkey - Süper Lig": 203,
    "Turkey - 1. Lig": 204,
    "UEFA - Champions League": 2,
    "UEFA - Europa League": 3,
    "UEFA - Conference League": 848,
}


def api_get(path, params, api_key):
    response = requests.get(
        f"{BASE_URL}/{path}",
        headers={"x-apisports-key": api_key},
        params=params,
        timeout=35,
    )
    response.raise_for_status()
    payload = response.json()
    if payload.get("errors"):
        raise RuntimeError(str(payload["errors"]))
    return payload.get("response", [])


def season_for(day):
    return day.year if day.month >= 7 else day.year - 1


def minute_label(event):
    t = event.get("time") or {}
    minute, extra = t.get("elapsed"), t.get("extra")
    if minute is None:
        return "Unknown"
    return f"{minute}+{extra}'" if extra else f"{minute}'"


def penalty_kind(event):
    """Return scored/missed for an in-match penalty event; otherwise None."""
    event_type = str(event.get("type") or "").strip().lower()
    detail = str(event.get("detail") or "").strip().lower()
    combined = f"{event_type} {detail}"
    if "shootout" in combined or "penalty shootout" in combined:
        return None
    if "missed penalty" in combined:
        return "Missed"
    # API-Football normally records a converted penalty as type=Goal, detail=Penalty.
    if event_type == "goal" and detail == "penalty":
        return "Scored"
    # Some provider responses may include the word penalty in a goal detail.
    if event_type == "goal" and "penalty" in detail:
        return "Scored"
    return None


def scan_period(api_key, selected_leagues, start_day, end_day, minimum, progress):
    matches, errors = [], []
    days = [start_day + timedelta(days=i) for i in range((end_day - start_day).days + 1)]
    total = max(1, len(days) * len(selected_leagues))
    done = 0

    for league_name in selected_leagues:
        league_id = LEAGUES[league_name]
        for day in days:
            try:
                fixtures = api_get(
                    "fixtures",
                    {
                        "date": day.isoformat(),
                        "league": league_id,
                        "season": season_for(day),
                        "timezone": "Europe/London",
                    },
                    api_key,
                )
                for fixture in fixtures:
                    status = (fixture.get("fixture", {}).get("status") or {}).get("short", "")
                    if status in {"NS", "TBD", "PST", "CANC", "ABD", "AWD", "WO"}:
                        continue
                    fixture_id = fixture["fixture"]["id"]
                    events = api_get("fixtures/events", {"fixture": fixture_id}, api_key)

                    penalty_events = []
                    for event in events:
                        kind = penalty_kind(event)
                        if kind:
                            player = (event.get("player") or {}).get("name") or "Unknown"
                            team = (event.get("team") or {}).get("name") or "Unknown"
                            penalty_events.append({
                                "minute": minute_label(event),
                                "outcome": kind,
                                "player": player,
                                "team": team,
                            })

                    if len(penalty_events) < minimum:
                        continue

                    teams = fixture.get("teams") or {}
                    home = (teams.get("home") or {}).get("name", "Home")
                    away = (teams.get("away") or {}).get("name", "Away")
                    goals = fixture.get("goals") or {}
                    score = f"{goals.get('home', 0)}-{goals.get('away', 0)}"
                    penalty_events.sort(key=lambda x: (
                        int(x["minute"].split("+")[0].replace("'", "")) if x["minute"] != "Unknown" else 999,
                        x["outcome"]
                    ))
                    matches.append({
                        "Date": day.isoformat(),
                        "Competition": league_name,
                        "Match": f"{home} vs {away}",
                        "Score": score,
                        "Penalties": len(penalty_events),
                        "Scored": sum(x["outcome"] == "Scored" for x in penalty_events),
                        "Missed": sum(x["outcome"] == "Missed" for x in penalty_events),
                        "Penalty details": " | ".join(
                            f'{x["minute"]} {x["outcome"]}: {x["player"]} ({x["team"]})'
                            for x in penalty_events
                        ),
                        "Fixture ID": fixture_id,
                    })
            except Exception as exc:
                errors.append(f"{league_name} | {day.isoformat()}: {exc}")
            done += 1
            progress.progress(done / total)

    return matches, errors


st.set_page_config(page_title="Multi-Penalty Watch", page_icon="⚽", layout="wide")
st.title("⚽ Multi-Penalty Watch")
st.caption("Find completed or live men's matches with two or more in-match penalty events.")

with st.sidebar:
    st.header("Settings")
    default_key = ""
    try:
        default_key = st.secrets.get("API_FOOTBALL_KEY", "")
    except Exception:
        pass
    api_key = st.text_input(
        "API-Football key",
        value=default_key or os.getenv("API_FOOTBALL_KEY", ""),
        type="password",
        help="Keep your API key in Streamlit Secrets or an environment variable. Never commit it to GitHub.",
    )
    default_names = [
        "England - Premier League", "England - Championship",
        "England - League One", "England - League Two",
        "Spain - La Liga", "Germany - Bundesliga", "Italy - Serie A",
        "France - Ligue 1", "UEFA - Champions League",
        "UEFA - Europa League", "UEFA - Conference League",
    ]
    selected = st.multiselect(
        "Competitions to monitor",
        list(LEAGUES.keys()),
        default=default_names,
    )
    minimum = st.number_input("Minimum penalties in a match", min_value=2, max_value=10, value=2)
    period = st.radio("Report period", ["Today", "Last 7 days", "Last 30 days", "Custom"])
    today = date.today()
    if period == "Today":
        start_day = end_day = today
    elif period == "Last 7 days":
        start_day, end_day = today - timedelta(days=6), today
    elif period == "Last 30 days":
        start_day, end_day = today - timedelta(days=29), today
    else:
        start_day = st.date_input("From", today - timedelta(days=6))
        end_day = st.date_input("To", today)
    scan = st.button("Scan / refresh matches", type="primary", use_container_width=True)

if start_day > end_day:
    st.error("The start date must be on or before the end date.")
    st.stop()

if scan:
    if not api_key:
        st.error("Add your API-Football key in the sidebar.")
    elif not selected:
        st.error("Select at least one competition.")
    else:
        bar = st.progress(0)
        with st.spinner("Checking fixtures and penalty events..."):
            records, errors = scan_period(
                api_key, selected, start_day, end_day, int(minimum), bar
            )
        st.session_state["multi_penalty_results"] = records
        st.session_state["multi_penalty_errors"] = errors
        st.session_state["multi_penalty_range"] = (start_day.isoformat(), end_day.isoformat())
        st.success(f"Scan complete. Found {len(records)} match(es) with at least {minimum} penalties.")

records = st.session_state.get("multi_penalty_results", [])
saved_range = st.session_state.get("multi_penalty_range")
if saved_range and saved_range != (start_day.isoformat(), end_day.isoformat()):
    st.info("The displayed results are from the last scan. Press Scan / refresh matches to update this date range.")

df = pd.DataFrame(records)
if not df.empty:
    c1, c2, c3, c4 = st.columns(4)
    c1.metric("Qualifying matches", len(df))
    c2.metric("Penalty attempts", int(df["Penalties"].sum()))
    c3.metric("Scored", int(df["Scored"].sum()))
    c4.metric("Missed", int(df["Missed"].sum()))

st.subheader("Matches with multiple penalties")
if df.empty:
    st.info("No results are displayed yet. Select competitions and press Scan / refresh matches.")
else:
    st.dataframe(
        df[["Date", "Competition", "Match", "Score", "Penalties", "Scored", "Missed", "Penalty details"]],
        use_container_width=True,
        hide_index=True,
    )
    st.download_button(
        "Download results as CSV",
        df.to_csv(index=False).encode("utf-8"),
        file_name=f"multi_penalty_matches_{start_day}_{end_day}.csv",
        mime="text/csv",
    )
    st.subheader("Competition breakdown")
    breakdown = (
        df.groupby("Competition")
        .agg(Matches=("Match", "count"), Penalties=("Penalties", "sum"),
             Scored=("Scored", "sum"), Missed=("Missed", "sum"))
        .reset_index()
        .sort_values(["Matches", "Penalties"], ascending=False)
    )
    st.dataframe(breakdown, use_container_width=True, hide_index=True)

if st.session_state.get("multi_penalty_errors"):
    with st.expander("Scan warnings"):
        st.write("Some competition/date requests failed. This may reflect API plan coverage or temporary provider errors.")
        for error in st.session_state["multi_penalty_errors"]:
            st.write(f"- {error}")

st.caption(
    "Counts are based on API-Football fixture events: converted penalties are normally "
    "Goal events with detail 'Penalty', and missed attempts are 'Missed Penalty'. "
    "Penalty shootouts are excluded. Provider event coverage and labels can vary, so "
    "verify important matches against an official match report. This is a historical/live "
    "match-event scanner, not a prediction of future penalty counts."
)
