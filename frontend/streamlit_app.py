import streamlit as st
import requests
import time
import networkx as nx
import matplotlib.pyplot as plt
from io import BytesIO
from threading import Event

API_BASE = "http://backend:8000"

st.set_page_config(page_title="AS Path Explorer", layout="wide")
st.title("🌐 AS Path Explorer")

popular_prefixes = [
    "1.1.1.0/24",       # Cloudflare
    "8.8.8.0/24",       # Google DNS
    "9.9.9.0/24",       # Quad9
    "208.67.222.0/24",  # OpenDNS
]

selected_prefix = st.selectbox("Select a popular prefix or enter custom:", options=popular_prefixes + ["Custom"])

if selected_prefix == "Custom":
    prefix = st.text_input("Enter custom destination prefix (e.g., 123.123.123.0/24):")
else:
    prefix = selected_prefix

if prefix:
    if st.button("Start Live Collection"):
        try:
            res = requests.post(f"{API_BASE}/start", params={"prefix": prefix})
            if res.status_code == 200:
                st.success(f"Subscription started for prefix {prefix}")
            else:
                st.error(f"Error from backend: {res.text}")
        except Exception as e:
            st.error(f"Could not connect to backend: {e}")

    # Session state to manage cancel event
    if "cancel_poll" not in st.session_state:
        st.session_state.cancel_poll = False

    col1, col2 = st.columns([1,1])
    fetch_button = col1.button("Fetch AS Paths (wait until available)")
    cancel_button = col2.button("Cancel Fetching")

    if cancel_button:
        st.session_state.cancel_poll = True
        st.warning("Polling cancelled by user.")

    if fetch_button:
        st.session_state.cancel_poll = False  # reset cancel flag
        max_wait = 60  # seconds
        poll_interval = 3  # seconds
        max_attempts = max_wait // poll_interval

        progress_bar = st.progress(0)
        status_text = st.empty()

        paths_data = None

        for attempt in range(max_attempts):
            if st.session_state.cancel_poll:
                status_text.text("Polling cancelled.")
                break

            status_text.text(f"Attempt {attempt + 1}/{max_attempts}: Checking for AS paths...")
            try:
                r = requests.get(f"{API_BASE}/paths", params={"prefix": prefix})
                data = r.json()
                if data.get("paths"):
                    paths_data = data["paths"]
                    break
            except Exception as e:
                st.error(f"Backend error: {e}")
                break

            time.sleep(poll_interval)
            progress_bar.progress((attempt + 1) / max_attempts)

        if not paths_data and not st.session_state.cancel_poll:
            st.warning(
                f"❌ No AS paths found for **{prefix}** after waiting {max_wait} seconds.\n"
                "Try using a globally visible prefix like 1.1.1.0/24, 8.8.8.0/24, or 9.9.9.0/24."
            )
        elif paths_data:
            st.success(f"Found {len(paths_data)} AS paths for {prefix}")

            G = nx.DiGraph()
            for record in paths_data:
                path = record["as_path"]
                for a, b in zip(path, path[1:]):
                    G.add_edge(a, b)

            pos = nx.spring_layout(G)
            plt.figure(figsize=(10, 7))
            nx.draw(G, pos, with_labels=True, node_size=700, node_color="#add8e6", font_size=12, arrowsize=15)
            st.pyplot(plt)

            buf = BytesIO()
            plt.savefig(buf, format="svg")
            st.download_button("⬇️ Download AS Path Graph (SVG)", buf.getvalue(), file_name=f"{prefix}_as_path.svg")
