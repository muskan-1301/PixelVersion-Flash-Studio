# PixelVersion Flash Studio

**Live demo** · [Open PixelVersion Flash Studio](https://pixelversion-flash-muskan.streamlit.app/)

A fresh photo editor for Muskan Dawar’s Saras project. It preserves originals and provides a private session library, before-and-after previews, editable captions, AI caption search, version history, and full-resolution PNG export.

## Try it

1. Load the included demo or upload a JPG, PNG, WebP, or HEIC photo.
2. For **Gemini Guided**, enter a Google AI Studio API key in the sidebar and use a Flash Lite model with active free quota in that project.
3. Try **Oil painting**, **Black and white**, or a prompt such as “Brighten by 15% and rotate right 90 degrees.”
4. Save a new version or download the result. Versions and keys are session-only. Download the outputs you want to retain.

Flash Lite receives a scaled copy of the photo and returns text or an adjustment plan. Pillow applies the validated plan to the original pixels. Gemini Guided supports whole-image looks, brightness, contrast, and rotation. It does not generate replacement backgrounds or objects. Manual edit works without a key. Caption search sends filenames and captions to Gemini; it does not send photos. Google Search and Maps grounding are not enabled.

## Run locally

```sh
python -m pip install -r requirements.txt
python -m streamlit run app.py
```

Demo image reused from the sample library in [PixelVersion Studio](https://github.com/muskan-1301/PixelVersion-Studio). The app does not use a shared key. Google applies quotas to the project that owns the supplied key.
