"""PixelVersion Flash Studio, a session-private photo editor."""
from io import BytesIO
from pathlib import Path
from uuid import uuid4

import streamlit as st
from PIL import Image, ImageChops

from filters import LOOKS, ROTATIONS, adjust, encoded, open_photo
from gemini import (MODELS, EditPlan, GeminiError, caption_photo, check_key, clean_key,
                    plan_edit, search_captions)

st.set_page_config(page_title="PixelVersion Flash Studio", page_icon="◈", layout="wide")
st.markdown("""
<style>
.stApp { background: #101715; color: #f0eae0; }
[data-testid="stSidebar"] { background: #17231f; }
[data-testid="stAppHeader"] { background: #101715; }
.block-container { max-width: 1280px; padding-top: 2.8rem; }
h1, h2, h3 { letter-spacing: -0.035em; }
[data-testid="stImageCaption"] { opacity: 0.88; }
</style>
""", unsafe_allow_html=True)

state = st.session_state
photos = state.setdefault("photos", {})
storage_limit = 120 * 1024 * 1024


def library_bytes():
    return sum(len(item["original"]) + sum(len(v["png"]) for v in item["versions"]) for item in photos.values())


def add_photo(data, name):
    open_photo(data, name)
    if len(photos) >= 12 or library_bytes() + len(data) > storage_limit:
        raise ValueError("The session library is full. Download your work before starting a fresh session.")
    photo_id = uuid4().hex
    photos[photo_id] = {"name": name, "original": data, "caption": "", "versions": []}
    state["active_photo"] = photo_id
    state.pop("flash_preview", None)


def load_source(photo, version_index):
    if version_index == 0:
        return open_photo(photo["original"], photo["name"])
    with Image.open(BytesIO(photo["versions"][version_index - 1]["png"])) as saved:
        return saved.convert("RGB")


def display_photo(image):
    canvas = image.copy()
    canvas.thumbnail((1100, 820), Image.Resampling.LANCZOS)
    return canvas


def display_bytes(photo_bytes):
    with Image.open(BytesIO(photo_bytes)) as image:
        return display_photo(image.convert("RGB"))


with st.sidebar:
    st.subheader("Gemini connection")
    chosen_model = st.selectbox("Model", list(MODELS), help="Choose a model with free quota in your Google AI Studio project.")
    model = MODELS[chosen_model]
    if state.get("studio_key"):
        st.caption("API key saved for this session")
        if st.button("Change API key"):
            state.pop("studio_key", None)
            state.pop("flash_preview", None)
            st.rerun()
    else:
        with st.form("gemini_setup", clear_on_submit=True):
            key_input = st.text_input("Gemini API key", type="password", placeholder="Paste your Google AI Studio key")
            if st.form_submit_button("Use this key", width="stretch"):
                if cleaned := clean_key(key_input):
                    try:
                        with st.spinner("Checking the key…"):
                            check_key(cleaned, model)
                    except GeminiError as error:
                        st.error(str(error))
                    else:
                        state["studio_key"] = cleaned
                        st.rerun()
                else:
                    st.warning("Paste your Gemini API key first.")
        st.caption("Create or copy a key from [Google AI Studio](https://aistudio.google.com/apikey).")
    st.divider()
    st.caption("Session library · Download anything you want to keep before closing the app.")

key = state.get("studio_key", "")
st.title("PixelVersion Flash Studio")
st.caption("Photo editing with Gemini guidance and version history")

upload_column, sample_column = st.columns([4, 1], vertical_alignment="bottom")
with upload_column:
    uploaded = st.file_uploader("Add a photo", type=["jpg", "jpeg", "png", "webp", "heic", "heif"],
                                help="Upload JPG, PNG, WebP, or HEIC. Up to 20 MB and 40 megapixels.")
    if st.button("Open uploaded photo", disabled=uploaded is None, type="primary"):
        try:
            add_photo(uploaded.getvalue(), uploaded.name)
        except ValueError as error:
            st.error(str(error))
with sample_column:
    if st.button("Load demo photo", width="stretch"):
        try:
            if demo_id := state.get("demo_id"):
                state["active_photo"] = demo_id
            else:
                add_photo(Path(__file__).with_name("demo.jpg").read_bytes(), "Demo photo.jpg")
                state["demo_id"] = state["active_photo"]
        except (OSError, ValueError) as error:
            st.error(str(error))

if not photos:
    st.info("Upload a photo or load the demo to start editing.")
    st.stop()

editor, library = st.tabs(["Photo editor", "Photo library"])
with library:
    query = st.text_input("Search filenames and captions", max_chars=160)
    results = [photo_id for photo_id, item in photos.items()
               if query.casefold() in (item["name"] + " " + item["caption"]).casefold()]
    search_scope = (model, query, tuple((i, p["name"], p["caption"]) for i, p in photos.items()))
    if st.button("Search with Gemini", disabled=not (key and query.strip())):
        state.pop("search_matches", None)
        try:
            descriptions = [f"{p['name']} — {p['caption']}" for p in photos.values()]
            with st.spinner("Searching photo descriptions…"):
                indices = search_captions(key, model, query.strip(), descriptions)
            ids = list(photos)
            state["search_matches"] = (search_scope, [ids[index] for index in indices])
        except GeminiError as error:
            st.error(str(error))
    if (matches := state.get("search_matches")) and matches[0] == search_scope:
        results = matches[1]
        st.caption("Gemini matches based on filenames and captions")
    if not results:
        st.info("No photos match this search.")
    for photo_id in results:
        item = photos[photo_id]
        preview, details = st.columns([1, 3], vertical_alignment="center")
        with preview:
            st.image(load_source(item, 0), width=160)
        with details:
            st.write(item["name"])
            st.caption(item["caption"] or "No caption")
            st.caption(f"{len(item['versions'])} saved versions")

with editor:
    ids = list(photos)
    selected = state.get("active_photo", ids[0])
    photo_id = st.selectbox("Photo", ids, index=ids.index(selected),
                            format_func=lambda entry: photos[entry]["name"])
    state["active_photo"] = photo_id
    photo = photos[photo_id]
    controls, workspace = st.columns([1, 2.75], gap="large")
    with controls:
        with st.container(border=True):
            st.subheader("Adjustments")
            version_index = st.selectbox(
                "Start from", range(len(photo["versions"]) + 1),
                format_func=lambda num: f"Version {num:02d}" if num else "Original",
                key=f"source-{photo_id}",
            )
            mode = st.radio("Editing mode", ["Gemini Guided", "Manual edit"], horizontal=True)
            source = load_source(photo, version_index)
            current_png = None
            current_summary = None
            if mode == "Gemini Guided":
                presets = {
                    "Oil painting": "Render the whole photo as an oil painting.",
                    "High-contrast black and white": "Convert the photo to black and white. Increase contrast by 20%.",
                    "Brighter photo": "Increase brightness by 15%.",
                    "Rotate right": "Rotate the photo clockwise by 90 degrees.",
                    "Custom instruction": "",
                }
                preset = st.selectbox("Prompt preset", list(presets))
                prompt = st.text_area("Edit instruction", value=presets[preset], max_chars=500,
                                      key=f"instruction-{preset}", height=100)
                signature = (photo_id, version_index, model, prompt.strip())
                if st.button("Generate preview", type="primary", width="stretch",
                             disabled=not (key and prompt.strip())):
                    state.pop("flash_preview", None)
                    try:
                        with st.spinner("Gemini is planning the edit…"):
                            plan = plan_edit(key, model, source, prompt.strip())
                            edited = adjust(source, *plan.settings)
                            if edited.size == source.size and not ImageChops.difference(edited, source).getbbox():
                                raise GeminiError("This instruction produced no visible change. Try a stronger adjustment.")
                            state["flash_preview"] = (signature, encoded(edited, "PNG"), plan.summary)
                    except GeminiError as error:
                        st.error(str(error))
                if not key:
                    st.caption("Add an API key in the sidebar to use this mode.")
                if (saved := state.get("flash_preview")) and saved[0] == signature:
                    _, current_png, current_summary = saved
                st.caption("Gemini plans whole-photo looks, brightness, contrast, and rotation.")
            else:
                look = st.selectbox("Look", LOOKS)
                brightness = st.slider("Brightness", 50, 150, 100, format="%d%%")
                contrast = st.slider("Contrast", 50, 150, 100, format="%d%%")
                rotation = st.selectbox("Rotate clockwise", ROTATIONS, format_func=lambda angle: f"{angle}°")
                current_plan = EditPlan(look, brightness, contrast, rotation)
                prompt = "Manual edit"
                if current_plan.settings != ("Original", 100, 100, 0):
                    current_png = encoded(adjust(source, *current_plan.settings), "PNG")
                    current_summary = current_plan.summary

    with workspace:
        original_col, preview_col = st.columns(2)
        with original_col:
            st.subheader("Before")
            st.image(display_photo(source), width="stretch")
        with preview_col:
            st.subheader("Preview")
            if current_png:
                st.image(display_bytes(current_png), width="stretch")
            else:
                st.info("Your edited photo will appear here.")
        if current_png:
            st.caption(current_summary)
            save_column, download_column = st.columns(2)
            if save_column.button("Save as new version", type="primary", width="stretch"):
                if len(photo["versions"]) >= 12 or library_bytes() + len(current_png) > storage_limit:
                    st.error("This session’s version storage is full. Download the preview to keep it.")
                else:
                    photo["versions"].append({"png": current_png, "summary": current_summary,
                                              "mode": chosen_model if mode == "Gemini Guided" else "Manual",
                                              "prompt": prompt.strip(), "source": version_index})
                    st.success(f"Saved version {len(photo['versions']):02d}.")
            download_column.download_button("Download preview", current_png,
                                            f"{Path(photo['name']).stem}-preview.png", "image/png",
                                            width="stretch")

        st.subheader("Version history")
        if not photo["versions"]:
            st.caption("Saved edits will appear here. The original stays in the library.")
        for index in range(len(photo["versions"]), 0, -1):
            version = photo["versions"][index - 1]
            origin = f"Version {version['source']:02d}" if version["source"] else "Original"
            with st.expander(f"Version {index:02d} · {version['mode']}"):
                st.caption(f"From {origin} · {version['summary']}")
                st.write(version["prompt"])
                st.image(display_bytes(version["png"]), width=240)
                st.download_button(f"Download version {index:02d}", version["png"],
                                   f"{Path(photo['name']).stem}-v{index:02d}.png", "image/png",
                                   key=f"download-{photo_id}-{index}")

        with st.expander("Photo caption"):
            if st.button("Generate caption with Gemini", disabled=not key, key=f"caption-ai-{photo_id}"):
                try:
                    photo["caption"] = caption_photo(key, model, load_source(photo, 0))
                    state[f"caption-{photo_id}"] = photo["caption"]
                except GeminiError as error:
                    st.error(str(error))
            caption = st.text_area("Caption", value=photo["caption"], key=f"caption-{photo_id}", max_chars=420)
            if st.button("Save caption", key=f"caption-save-{photo_id}"):
                photo["caption"] = caption.strip()
                st.success("Caption saved.")
