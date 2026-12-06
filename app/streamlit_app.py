"""Local Streamlit dashboard for the SkinTrack warehouse."""

import os
from datetime import datetime
from html import escape
from pathlib import Path
from urllib.parse import urlparse
from zoneinfo import ZoneInfo

import psycopg
import streamlit as st
from dotenv import load_dotenv

from app.dashboard_data import (
    latest_snapshot,
    read_conflicts,
    read_profile,
    read_routine,
    read_warnings,
    save_photo,
    save_profile,
)
from scripts.lookup_ingredients import connect_database
from scripts.routine_storage import add_product, log_routine

ROOT = Path(__file__).resolve().parents[1]
SESSIONS = {"am": "Morning", "pm": "Evening"}
ANGLES = {"front": "Front", "left": "Left", "right": "Right"}
DIRECTIONS = {
    "improved": "Less pronounced",
    "worsened": "More pronounced",
    "steady": "Steady",
    "insufficient_data": "Too few observations",
}


def pretty(term):
    return term.replace("_", " ").capitalize()


def date_label(day):
    return f"{day:%B} {day.day}, {day.year}"


def print_link(url):
    if url and urlparse(url).scheme == "https" and urlparse(url).netloc:
        st.link_button("Read the source", url)


def uses_demo_data():
    return os.environ.get("POSTGRES_DB", "").startswith(("skintrack_day4_", "skintrack_day5_", "skintrack_day6_"))


def photo_form():
    if uses_demo_data():
        return
    with st.expander("Queue a selfie"):
        st.caption("The file goes to the local inbox. The nightly pipeline processes it when photo scoring is enabled.")
        with st.form("queue_photo", clear_on_submit=True):
            upload = st.file_uploader("Selfie", type=["jpg", "jpeg", "png", "heic", "heif"])
            angle = st.radio("Camera angle", ANGLES, format_func=ANGLES.get, horizontal=True)
            submitted = st.form_submit_button("Save to inbox", type="primary")
        if submitted:
            if upload is None:
                st.warning("Choose a photo first.")
                return
            try:
                written = save_photo(ROOT / "data" / "photos", upload.name, upload.getvalue(), angle)
                st.success("Photo saved to the local inbox." if written else "This photo is already in the inbox.")
            except (OSError, ValueError) as exc:
                st.warning(str(exc) if isinstance(exc, ValueError) else "The local inbox could not be written.")


def overview(connection):
    snapshot = latest_snapshot(connection)
    st.header("Skin overview")
    if snapshot is None:
        st.info("No usable skin observations yet. After the first analysis is imported and dbt runs, it will appear here.")
        photo_form()
        return

    day, concerns, changes, associations, candidates, summary = snapshot
    st.caption(f"Latest analysed photo · {date_label(day)}")
    reading, trends = st.columns([1.13, 1], gap="medium")
    with reading, st.container(border=True):
        st.subheader("Latest observation")
        if summary:
            st.text(summary)
        elif concerns:
            visible = sorted({pretty(item["condition"]).lower() for item in concerns})
            st.text("Recorded observations include " + ", ".join(visible) + ".")
            st.caption("The nightly text summary is pending.")
        else:
            st.text("No visible concerns were recorded in the latest usable photos.")

    with trends, st.container(border=True):
        st.subheader("Recent changes")
        st.caption("Last seven days compared with the previous seven")
        angle_options = [angle for angle in ANGLES if any(row["angle"] == angle for row in changes)]
        if len(angle_options) > 1:
            angle = st.selectbox("Photo angle", angle_options, format_func=ANGLES.get)
        else:
            angle = angle_options[0] if angle_options else None
        rows = [row for row in changes if row["angle"] == angle and row["direction"] != "insufficient_data"]
        if not rows:
            st.text("More comparable photos are needed.")
        for row in sorted(rows, key=lambda row: (row["direction"] == "steady", row["condition"])):
            direction = row["direction"]
            st.html(
                f'<div class="trend-row"><span>{escape(pretty(row["condition"]))}</span>'
                f'<span class="trend-tag {escape(direction)}">{escape(DIRECTIONS[direction])}</span></div>'
            )

    with st.container(border=True):
        st.subheader("Product patterns")
        if associations:
            st.caption("Patterns in logged use and next-day observations. Several products or other factors can contribute.")
            for row in associations:
                st.text(f'{row["product"]} · {pretty(row["condition"])}')
        else:
            st.text("No product pattern met the minimum comparison requirements.")
    with st.expander("Ingredients to explore"):
        if not candidates:
            st.text("No matching ingredient evidence in the current reference list.")
        for item in candidates:
            st.text(f'{pretty(item["ingredient_name"])} · {pretty(item["condition"])}')
            st.caption(item["note"])
            print_link(item["source_url"])
    photo_form()


def routine(connection):
    st.header("Routine journal")
    today = datetime.now(ZoneInfo("Europe/Berlin")).date()
    latest_log = connection.execute("SELECT max(log_date) FROM raw.routine_logs").fetchone()[0] or today
    day = st.date_input("Routine date", value=latest_log if uses_demo_data() else today,
                        max_value=max(latest_log, today))
    entries = read_routine(connection, day)
    for (session, label), column in zip(SESSIONS.items(), st.columns(2), strict=True):
        with column, st.container(border=True):
            st.subheader(label)
            names = [f"{brand or ''} {name}".strip() for period, brand, name in entries if period == session]
            if names:
                for name in names:
                    st.text(name)
            else:
                st.caption("Nothing logged for this session.")

    products = {
        pid: f"{brand or ''} {name}".strip()
        for pid, brand, name in connection.execute(
            "SELECT product_id, brand, name FROM raw.products ORDER BY name, brand, product_id"
        )
    }
    if products:
        with st.form("log_routine", clear_on_submit=True, border=True):
            st.subheader("Log product use")
            session = st.radio("Session", SESSIONS, format_func=SESSIONS.get, horizontal=True)
            selected = st.multiselect("Products used", products.keys(), format_func=products.get)
            if st.form_submit_button("Save routine", type="primary"):
                if not selected:
                    st.warning("Select at least one product.")
                else:
                    feedback = log_routine(connection, day, session, selected)
                    connection.commit()
                    st.session_state["notice"] = feedback
                    st.rerun()

    with st.expander("Add a product", expanded=not products):
        with st.form("add_product", clear_on_submit=True):
            brand = st.text_input("Brand")
            name = st.text_input("Product name")
            barcode = st.text_input("Barcode (optional)")
            if st.form_submit_button("Save product"):
                if not brand.strip() or not name.strip():
                    st.warning("Enter a brand and product name.")
                else:
                    try:
                        add_product(connection, brand.strip(), name.strip(), barcode.strip() or None)
                        connection.commit()
                        st.session_state["notice"] = "Product saved."
                        st.rerun()
                    except ValueError as exc:
                        connection.rollback()
                        st.warning(str(exc))

    with st.container(border=True):
        st.subheader("Same-session ingredient notes")
        conflicts = read_conflicts(connection, day)
        if not conflicts:
            st.text("No matches in the latest built rules for this date.")
        for session, first, second, note, url in conflicts:
            st.text(f"{SESSIONS[session]} · {first} + {second}")
            st.caption(note)
            print_link(url)
        st.caption("New routine entries are checked when the warehouse next runs.")


def profile(connection):
    st.header("Profile & ingredients")
    traits = read_profile(connection)
    skin_type, source = traits.get("skin_type", (None, None))
    sensitivities, _ = traits.get("sensitivities", ([], None))
    sensitivities = [item for item in sensitivities if isinstance(item, str)] if isinstance(sensitivities, list) else []
    origin = {"user_stated": "Your correction", "ai_baseline": "Photo estimate", "learned": "Rolling photo estimate"}

    with st.container(border=True):
        st.subheader("Your skin profile")
        if isinstance(skin_type, str):
            st.text(f"{pretty(skin_type)} · {origin.get(source, 'Saved profile')}")
        else:
            st.caption("No skin type has been recorded yet.")
        with st.form("profile"):
            choice = st.selectbox("Skin type correction", [None, "oily", "dry", "combination", "normal", "unclear"],
                                  format_func=lambda value: pretty(value) if value else "Leave unchanged")
            entered = st.text_input("Ingredients you react to", ", ".join(sensitivities),
                                    help="Separate ingredients with commas. Clear the field to remove the saved list.")
            if st.form_submit_button("Save profile"):
                changes = {"skin_type": choice} if choice else {}
                terms = list(dict.fromkeys(item.strip() for item in entered.split(",") if item.strip()))
                if terms != sensitivities:
                    changes["sensitivities"] = terms
                if changes:
                    save_profile(connection, changes)
                    connection.commit()
                    st.session_state["notice"] = "Profile saved. Ingredient checks refresh after the next warehouse build."
                    st.rerun()
                else:
                    st.info("No changes to save.")

    with st.container(border=True):
        st.subheader("Ingredients to review")
        warnings = read_warnings(connection)
        if not warnings:
            st.text("No matches in the latest built ingredient rules.")
        for name, label, kind, note, url in warnings:
            st.text(f"{name} · {label}")
            st.caption("Matches a reported sensitivity." if kind == "reported_sensitivity" else note)
            print_link(url)


def main():
    st.set_page_config(page_title="SkinTrack", page_icon="🌿", layout="wide")
    load_dotenv(ROOT / ".env")
    st.html(ROOT / "app" / "style.css")
    st.title("SkinTrack")
    if uses_demo_data():
        st.caption("Demo · fictional data")
    view = st.segmented_control("View", ["Overview", "Routine", "Profile"], default="Overview",
                                key="section", label_visibility="collapsed")
    if notice := st.session_state.pop("notice", None):
        st.success(notice)
    try:
        with connect_database() as connection:
            if view == "Routine":
                routine(connection)
            elif view == "Profile":
                profile(connection)
            else:
                overview(connection)
    except psycopg.errors.UndefinedTable:
        st.info("The warehouse is still being set up. Apply the migrations and run dbt before opening the dashboard.")
    except (psycopg.Error, KeyError):
        st.error("Could not read or save data. Check PostgreSQL and the project’s local database settings.")


if __name__ == "__main__":
    main()
