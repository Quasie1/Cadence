"""Streamlit demo for Cadence.

Run with: streamlit run app.py

This is the demo a reviewer can click through in 30 seconds:
1. Pick a brand voice config from the dropdown
2. Pick a platform
3. Click generate
4. See real-looking output

Defaults to mock mode if no API key is set, so reviewers can play with it
without configuring credentials.
"""
from __future__ import annotations

import os
from pathlib import Path

import streamlit as st
from dotenv import load_dotenv

from cadence import __version__
from cadence.config import list_configs, load_config
from cadence.generator import DEFAULT_MODEL, GenerationRequest, Generator
from cadence.platforms import PLATFORMS, available_platforms

load_dotenv()

st.set_page_config(
    page_title="Cadence — brand-voice social content",
    page_icon="🎵",
    layout="wide",
)

st.title("Cadence")
st.caption(
    "A brand-voice-aware social content generator for small marketing agencies."
)

# ---- Sidebar configuration ------------------------------------------------

with st.sidebar:
    st.header("Configuration")

    config_dir = Path("configs")
    available = list_configs(config_dir)
    if not available:
        st.error(f"No configs found in `{config_dir}`. Add a `.yaml` to get started.")
        st.stop()

    config_choice = st.selectbox(
        "Brand voice config",
        options=[p.name for p in available],
        help="Each config defines one client's brand voice, audience, and content pillars.",
    )
    config_path = config_dir / config_choice
    brand = load_config(config_path)

    platform_choice = st.selectbox(
        "Platform",
        options=available_platforms(),
        format_func=lambda k: PLATFORMS[k].name,
    )
    platform = PLATFORMS[platform_choice]

    count = st.slider("Number of posts", min_value=1, max_value=20, value=5)

    has_api_key = bool(os.getenv("ANTHROPIC_API_KEY"))
    default_mock = not has_api_key
    use_mock = st.toggle(
        "Mock mode (no API key required)",
        value=default_mock,
        help=(
            "On: returns canned responses for demo purposes. "
            "Off: calls the Anthropic API (requires ANTHROPIC_API_KEY)."
        ),
    )

    if not has_api_key and not use_mock:
        st.warning("ANTHROPIC_API_KEY not set — staying in mock mode.")
        use_mock = True

    model = st.text_input(
        "Model",
        value=DEFAULT_MODEL,
        help="Ignored in mock mode.",
        disabled=use_mock,
    )

    st.divider()
    st.caption(f"Cadence v{__version__}")

# ---- Main panel: brand summary -------------------------------------------

with st.expander(f"Brand voice summary — {brand.client.name}", expanded=False):
    col_a, col_b = st.columns(2)
    with col_a:
        st.markdown(f"**Industry:** {brand.client.industry}")
        if brand.client.location:
            st.markdown(f"**Location:** {brand.client.location}")
        st.markdown(f"**Voice attributes:** {', '.join(brand.voice.attributes)}")
        st.markdown(f"**Primary audience:** {brand.audience.primary}")
    with col_b:
        st.markdown("**Content pillars:**")
        for p in brand.pillars:
            st.markdown(f"- `{p.name}` ({int(p.weight * 100)}%) — {p.description}")

# ---- Generation ----------------------------------------------------------

st.subheader(f"Generate {count} {platform.name} posts")

if st.button("Generate", type="primary", use_container_width=True):
    try:
        gen = Generator(mock=use_mock)
    except Exception as exc:
        st.error(f"Could not initialize generator: {exc}")
        st.stop()

    request = GenerationRequest(
        brand=brand, platform=platform, count=count, model=model or DEFAULT_MODEL
    )

    with st.spinner(f"Generating {count} {platform.name} posts..."):
        try:
            posts = gen.generate(request)
        except Exception as exc:
            st.error(f"Generation failed: {exc}")
            st.stop()

    if use_mock:
        st.info(
            "Showing mock output. Set `ANTHROPIC_API_KEY` and toggle mock mode off "
            "to generate with the real model."
        )

    st.success(f"Generated {len(posts)} posts.")

    for i, post in enumerate(posts, 1):
        with st.container(border=True):
            header_cols = st.columns([3, 1])
            with header_cols[0]:
                st.markdown(f"**Post {i}** — pillar: `{post.pillar}`")
            with header_cols[1]:
                st.caption(f"{platform.name}")

            st.write(post.caption)

            hashtag_str = " ".join(f"#{h}" for h in post.hashtags)
            if hashtag_str:
                st.caption(hashtag_str)

            with st.expander("Image prompt & reviewer notes"):
                st.markdown(f"**Image prompt:** {post.image_prompt}")
                st.markdown(f"**Why this fits:** {post.reasoning}")

    # ---- Export buttons ---------------------------------------------------
    import csv
    import io
    import json

    json_buffer = json.dumps([p.to_dict() for p in posts], indent=2)
    csv_buffer = io.StringIO()
    writer = csv.writer(csv_buffer, quoting=csv.QUOTE_ALL)
    writer.writerow(["platform", "pillar", "caption", "hashtags", "image_prompt"])
    for p in posts:
        writer.writerow([
            p.platform,
            p.pillar,
            p.caption,
            " ".join(f"#{h}" for h in p.hashtags),
            p.image_prompt,
        ])

    st.divider()
    dl_cols = st.columns(2)
    with dl_cols[0]:
        st.download_button(
            "Download CSV",
            data=csv_buffer.getvalue(),
            file_name=f"{brand.client.name.replace(' ', '_').lower()}_{platform_choice}.csv",
            mime="text/csv",
            use_container_width=True,
        )
    with dl_cols[1]:
        st.download_button(
            "Download JSON",
            data=json_buffer,
            file_name=f"{brand.client.name.replace(' ', '_').lower()}_{platform_choice}.json",
            mime="application/json",
            use_container_width=True,
        )
