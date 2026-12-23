import io
import zipfile
import streamlit as st
from PIL import Image, ImageOps

st.set_page_config(page_title="图片压缩", page_icon="🗜️")

st.title("🗜️ 图片压缩")
st.caption("按目标文件大小压缩图片，自动调整质量与尺寸，适合抖店主图 3MB / 5MB 限制。")


# ===== 核心压缩函数 =====
def compress_image_bytes(file_bytes: bytes, filename: str, target_bytes: int, min_edge: int = 600):
    try:
        img = Image.open(io.BytesIO(file_bytes))
        img = ImageOps.exif_transpose(img)
    except Exception as e:
        raise RuntimeError(f"无法读取图片 {filename}: {e}") from e

    # 透明图垫白底
    if img.mode in ("RGBA", "P", "LA"):
        bg = Image.new("RGB", img.size, (255, 255, 255))
        rgba = img.convert("RGBA")
        bg.paste(rgba, mask=rgba.split()[-1])
        img = bg
    else:
        img = img.convert("RGB")

    w, h = img.size
    if min(w, h) < min_edge:
        raise RuntimeError(f"原图尺寸过小 ({w}x{h})，低于最小边 {min_edge}")

    def encode_jpeg(im: Image.Image, q: int) -> bytes:
        buf = io.BytesIO()
        im.save(buf, format="JPEG", quality=q, optimize=True, progressive=True)
        return buf.getvalue()

    # 阶段 1：只降质量（二分 1~95）
    lo, hi, best = 1, 95, None
    while lo <= hi:
        mid = (lo + hi) // 2
        data = encode_jpeg(img, mid)
        if len(data) <= target_bytes:
            best = (data, mid)
            lo = mid + 1
        else:
            hi = mid - 1

    # 如果质量 >= 60 就达标，直接用
    if best and best[1] >= 60:
        return best[0], ".jpg", (w, h)

    # 阶段 2：缩尺寸 + 二分质量
    scale = 0.9
    while True:
        nw, nh = int(w * scale), int(h * scale)
        if min(nw, nh) < min_edge:
            break
        resized = img.resize((nw, nh), Image.LANCZOS)
        lo, hi, best_q = 1, 85, None
        while lo <= hi:
            mid = (lo + hi) // 2
            data = encode_jpeg(resized, mid)
            if len(data) <= target_bytes:
                best_q = (data, mid)
                lo = mid + 1
            else:
                hi = mid - 1
        if best_q and best_q[1] >= 60:
            return best_q[0], ".jpg", (nw, nh)
        if scale <= 0.11:
            break
        scale -= 0.1

    # 兜底：哪怕质量略低，也用阶段 1 结果
    if best:
        return best[0], ".jpg", (w, h)

    raise RuntimeError(f"无法在保证最小边 {min_edge} 的前提下压到目标大小")


# ===== 设置区（主界面，确保可见） =====
col1, col2, col3 = st.columns(3)

with col1:
    target_mb = st.number_input(
        "目标大小 (MB)",
        min_value=0.1,
        max_value=10.0,
        value=3.0,
        step=0.5,
        help="抖店主图一般选 3MB 或 5MB",
    )

with col2:
    min_edge = st.number_input(
        "最小边长 (px)",
        min_value=200,
        max_value=2000,
        value=600,
        step=100,
        help="缩小尺寸时的下限，抖店主图最低 600",
    )

with col3:
    max_files = st.number_input(
        "单次最多处理张数",
        min_value=1,
        max_value=50,
        value=20,
        step=1,
    )

# ===== 上传区 =====
uploaded_files = st.file_uploader(
    "上传图片（支持 JPG / PNG，可多选或点 + 继续添加）",
    type=["jpg", "jpeg", "png"],
    accept_multiple_files=True,
    help=f"按住 Ctrl / Shift 多选，一次最多 {max_files} 张",
)

if uploaded_files and len(uploaded_files) > max_files:
    st.warning(f"一次最多处理 {max_files} 张，已自动截取前 {max_files} 张。")
    uploaded_files = uploaded_files[:max_files]

# ===== 压缩执行 =====
if uploaded_files:
    if st.button("开始压缩", type="primary"):
        target_bytes = int(target_mb * 1024 * 1024)
        results = []
        progress = st.progress(0.0, text="处理中...")

        for i, f in enumerate(uploaded_files, 1):
            try:
                raw = f.getvalue()
                data, ext, (w, h) = compress_image_bytes(
                    raw, f.name, target_bytes, int(min_edge)
                )
                out_name = f"{f.name.rsplit('.', 1)[0]}_compressed{ext}"
                ratio = (1 - len(data) / len(raw)) * 100 if len(raw) > 0 else 0
                results.append({
                    "name": out_name,
                    "data": data,
                    "orig_kb": len(raw) / 1024,
                    "new_kb": len(data) / 1024,
                    "ratio": ratio,
                    "size": f"{w}x{h}",
                    "ok": True,
                })
            except Exception as e:
                results.append({
                    "name": f.name,
                    "ok": False,
                    "err": str(e),
                })
            progress.progress(
                i / len(uploaded_files),
                text=f"已处理 {i}/{len(uploaded_files)}",
            )

        progress.empty()
        st.session_state["compress_results"] = results

# ===== 结果展示 =====
results = st.session_state.get("compress_results")
if results:
    ok_list = [r for r in results if r["ok"]]
    fail_list = [r for r in results if not r["ok"]]

    if fail_list:
        st.error("以下文件处理失败：")
        for r in fail_list:
            st.write(f"- {r['name']}: {r['err']}")

    if ok_list:
        st.success(f"成功压缩 {len(ok_list)} 张")
        st.dataframe(
            [
                {
                    "文件": r["name"],
                    "原大小(KB)": round(r["orig_kb"], 1),
                    "压缩后(KB)": round(r["new_kb"], 1),
                    "压缩率": f"{r['ratio']:.1f}%",
                    "尺寸": r["size"],
                }
                for r in ok_list
            ],
            use_container_width=True,
        )

        if len(ok_list) == 1:
            r = ok_list[0]
            st.download_button(
                "下载压缩后的图片",
                data=r["data"],
                file_name=r["name"],
                mime="image/jpeg",
                type="primary",
            )
        else:
            zip_buf = io.BytesIO()
            with zipfile.ZipFile(zip_buf, "w", zipfile.ZIP_DEFLATED) as zf:
                for r in ok_list:
                    zf.writestr(r["name"], r["data"])
            st.download_button(
                "打包下载全部结果 (ZIP)",
                data=zip_buf.getvalue(),
                file_name="compressed_images.zip",
                mime="application/zip",
                type="primary",
            )