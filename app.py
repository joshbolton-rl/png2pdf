import io
import re
from uuid import uuid4
from typing import List
from PIL import Image, ImageOps
import streamlit as st
from streamlit_sortables import sort_items

st.set_page_config(page_title="PNG → PDF", layout="centered")

# ---------- helpers ----------
LEADING_NUM_RE = re.compile(r"^\s*\d+[\.\-\)]\s*")  # e.g., "01. ", "1- ", "3) "

def clean_display_name(name: str) -> str:
    """Remove leading numbering so our own index is clear."""
    return LEADING_NUM_RE.sub("", name).strip()

def ensure_rgb(im: Image.Image) -> Image.Image:
    if im.mode in ("RGBA", "LA"):
        bg = Image.new("RGB", im.size, "white")
        bg.paste(im, mask=im.split()[-1])
        return bg
    if im.mode != "RGB":
        return im.convert("RGB")
    return im

def make_thumb(img_bytes: bytes, max_px=320) -> bytes:
    with Image.open(io.BytesIO(img_bytes)) as im:
        im = ImageOps.exif_transpose(im)
        im.thumbnail((max_px, max_px), Image.LANCZOS)
        if im.mode != "RGB":
            im = im.convert("RGB")
        out = io.BytesIO()
        im.save(out, format="PNG")
        return out.getvalue()

# ---------- state ----------
if "files" not in st.session_state:
    # each entry: {"id": str, "name": str, "bytes": bytes}
    st.session_state.files = []
if "uploader_key" not in st.session_state:
    st.session_state.uploader_key = "uploader_1"

def reset_all():
    st.session_state.files = []
    st.session_state.uploader_key = f"uploader_{uuid4()}"

# ---------- UI ----------
st.title("PNG → PDF (drag to reorder)")
st.caption("Drag filenames to reorder. Each image becomes one PDF page at its original size.")

# Hide Streamlit's paginated file list under the uploader
st.markdown(
    """
    <style>
      [data-testid="stFileUploadDropzone"] + div { display: none !important; }
    </style>
    """,
    unsafe_allow_html=True,
)

top = st.columns([1, 3])
with top[0]:
    if st.button("Clear all", use_container_width=True, disabled=len(st.session_state.files) == 0):
        reset_all()
with top[1]:
    output_name = st.text_input("Output filename", value="output.pdf")

uploaded = st.file_uploader(
    "Drag & drop PNG/JPG files here (or click to browse)",
    type=["png", "jpg", "jpeg"],
    accept_multiple_files=True,
    key=st.session_state.uploader_key,
)

# Add to state (avoid duplicates by name+size)
if uploaded:
    existing = {(f["name"], len(f["bytes"])) for f in st.session_state.files}
    for f in uploaded:
        k = (f.name, f.size)
        if k not in existing:
            st.session_state.files.append({"id": str(uuid4()), "name": f.name, "bytes": f.read()})

# ---------- drag list ----------
if st.session_state.files:
    st.subheader("Order (drag the filenames below)")
    # Build labels with our own dynamic numbering + cleaned filename
    labels = [
        f"{i+1}. {clean_display_name(it['name'])}##{it['id']}"
        for i, it in enumerate(st.session_state.files)
    ]

    new_order = sort_items(
        labels,
        direction="vertical",
        key="drag_sort_files",
    )

    # Apply reordering
    if new_order and len(new_order) == len(st.session_state.files):
        ids = [s.rsplit("##", 1)[1] for s in new_order]
        id_map = {it["id"]: it for it in st.session_state.files}
        st.session_state.files = [id_map[i] for i in ids]

    # ---------- grid preview (mirrors current order) ----------
    st.subheader("Preview (current order)")
    NUM_COLS = 3  # change to 4 if you want tighter grid
    cols = st.columns(NUM_COLS)
    for idx, it in enumerate(st.session_state.files):
        c = cols[idx % NUM_COLS]
        with c:
            st.markdown(f"**{idx+1}. {clean_display_name(it['name'])}**")
            thumb = make_thumb(it["bytes"], max_px=420 if NUM_COLS == 2 else 320)
            st.image(thumb, use_container_width=True)

# ---------- build PDF ----------
make_btn_disabled = len(st.session_state.files) == 0 or not output_name.strip().lower().endswith(".pdf")
if st.button("Generate PDF", type="primary", disabled=make_btn_disabled, use_container_width=True):
    try:
        pages: List[Image.Image] = []
        for it in st.session_state.files:
            with Image.open(io.BytesIO(it["bytes"])) as im:
                im = ImageOps.exif_transpose(im)
                im = ensure_rgb(im)
                pages.append(im.copy())

        buf = io.BytesIO()
        pages[0].save(buf, format="PDF", save_all=True, append_images=pages[1:])
        buf.seek(0)

        st.success("PDF generated!")
        st.download_button(
            "Download PDF",
            data=buf,
            file_name=output_name.strip(),
            mime="application/pdf",
            use_container_width=True,
            type="primary",
        )
    except Exception as e:
        st.error(f"Failed to generate PDF: {e}")
