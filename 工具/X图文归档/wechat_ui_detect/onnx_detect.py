"""
onnxruntime 推理 YOLO11 微信界面识别模型 (脱离 ultralytics/torch, 轻量部署)

目标机器只需安装:  pip install onnxruntime pillow numpy
不需要: ultralytics, torch

用法:
  CLI单张: python scripts/onnx_detect.py 图片.png [-o 输出目录]
  CLI批量: python scripts/onnx_detect.py 目录/
  SDK:     from scripts.onnx_detect import detect_onnx
           img, result = detect_onnx("截图.png")
输出:
  <out>/<名>_annotated.png  带识别框的图
  <out>/<名>.json           识别坐标
"""
import argparse
import json
from pathlib import Path

import numpy as np
import onnxruntime as ort
from PIL import Image, ImageDraw, ImageFont

_here = Path(__file__).resolve().parent
MODEL_NAME = "wechat_v7.onnx"
ONNX = None
for _p in (
    _here / "models" / MODEL_NAME,
    _here / "model" / MODEL_NAME,
    _here / "weights" / MODEL_NAME,
):
    if _p.exists():
        ONNX = _p
        break
if ONNX is None:
    ONNX = _here / "models" / MODEL_NAME
IMGSZ = 960
CONF = 0.25
IOU = 0.45

# 类别名 (id 顺序, 必须与训练时 data.yaml 的 names 顺序一致)
CLASS_NAMES = [
    "msg_other", "msg_self", "time_tip", "system_msg", "msg_image_other",
    "msg_image_self", "msg_emoji", "msg_transfer", "msg_mini_program",
    "msg_voice", "customer_name",
]
CLASS_ZH = {
    "msg_other": "对方消息", "msg_self": "自己消息", "time_tip": "时间提示",
    "system_msg": "系统消息", "msg_image_other": "对方图片", "msg_image_self": "自己图片",
    "msg_emoji": "表情", "msg_transfer": "转账", "msg_mini_program": "小程序",
    "msg_voice": "语音条", "customer_name": "客户名",
}
COLORS = {
    "msg_other": "#3B82F6", "msg_self": "#10B981", "time_tip": "#9CA3AF",
    "system_msg": "#F59E0B", "msg_image_other": "#8B5CF6", "msg_image_self": "#EC4899",
    "msg_emoji": "#EF4444", "msg_transfer": "#14B8A6", "msg_mini_program": "#F97316",
    "msg_voice": "#06B6D4", "customer_name": "#A855F7",
}
FONT_CANDIDATES = [
    "/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc",
    "/usr/share/fonts/truetype/wqy/wqy-zenhei.ttc",
    "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
]

_sess = None
_font_cache = {}


def get_session():
    global _sess
    if _sess is None:
        _sess = ort.InferenceSession(str(ONNX), providers=["CPUExecutionProvider"])
    return _sess


def get_font(size):
    if size not in _font_cache:
        font = None
        for p in FONT_CANDIDATES:
            if Path(p).exists():
                try:
                    font = ImageFont.truetype(p, size)
                    break
                except Exception:
                    continue
        if font is None:
            font = ImageFont.load_default()
        _font_cache[size] = font
    return _font_cache[size]


def letterbox(img, size):
    """等比缩放到 size + 灰边填充. 返回 (新图, 缩放比, x偏移, y偏移)"""
    W, H = img.size
    scale = min(size / W, size / H)
    nw, nh = round(W * scale), round(H * scale)
    img2 = img.resize((nw, nh), Image.BILINEAR)
    canvas = Image.new("RGB", (size, size), (114, 114, 114))
    dx, dy = (size - nw) // 2, (size - nh) // 2
    canvas.paste(img2, (dx, dy))
    return canvas, scale, dx, dy


def compute_iou(box, boxes):
    x1 = np.maximum(box[0], boxes[:, 0])
    y1 = np.maximum(box[1], boxes[:, 1])
    x2 = np.minimum(box[2], boxes[:, 2])
    y2 = np.minimum(box[3], boxes[:, 3])
    inter = np.maximum(0, x2 - x1) * np.maximum(0, y2 - y1)
    area_b = (box[2] - box[0]) * (box[3] - box[1])
    area_bs = (boxes[:, 2] - boxes[:, 0]) * (boxes[:, 3] - boxes[:, 1])
    union = area_b + area_bs - inter
    return inter / np.maximum(union, 1e-6)


def nms(boxes, scores, iou_thr):
    order = scores.argsort()[::-1]
    keep = []
    while order.size > 0:
        i = order[0]
        keep.append(i)
        if order.size == 1:
            break
        ious = compute_iou(boxes[i], boxes[order[1:]])
        order = order[1:][ious < iou_thr]
    return keep


def detect_onnx(img_path, conf=CONF, iou=IOU, model_path=None):
    """识别一张图, 返回 (带框 PIL 图, 结果 dict)"""
    sess = get_session() if model_path is None else ort.InferenceSession(
        str(model_path), providers=["CPUExecutionProvider"])
    img = Image.open(img_path).convert("RGB")
    W, H = img.size

    canvas, scale, dx, dy = letterbox(img, IMGSZ)
    arr = np.asarray(canvas).astype(np.float32) / 255.0
    arr = arr.transpose(2, 0, 1)[None]  # HWC -> NCHW

    input_name = sess.get_inputs()[0].name
    out = sess.run(None, {input_name: arr})[0]  # [1, 4+nc, 8400]
    out = out[0].T  # [8400, 4+nc]
    boxes_xywh, cls_scores = out[:, :4], out[:, 4:]
    cls_ids = cls_scores.argmax(axis=1)
    confs = cls_scores[np.arange(len(cls_ids)), cls_ids]
    mask = confs > conf
    boxes_xywh, confs, cls_ids = boxes_xywh[mask], confs[mask], cls_ids[mask]

    if len(boxes_xywh) > 0:
        x1 = boxes_xywh[:, 0] - boxes_xywh[:, 2] / 2
        y1 = boxes_xywh[:, 1] - boxes_xywh[:, 3] / 2
        x2 = boxes_xywh[:, 0] + boxes_xywh[:, 2] / 2
        y2 = boxes_xywh[:, 1] + boxes_xywh[:, 3] / 2
        boxes = np.stack([x1, y1, x2, y2], axis=1)
        keep_all = []
        for c in np.unique(cls_ids):
            m = np.where(cls_ids == c)[0]
            keep = nms(boxes[m], confs[m], iou)
            keep_all.extend(m[keep])
    else:
        keep_all = []
        boxes = np.zeros((0, 4))

    dets = []
    for i in keep_all:
        bx1 = float(max(0.0, (boxes[i][0] - dx) / scale))
        by1 = float(max(0.0, (boxes[i][1] - dy) / scale))
        bx2 = float(min(float(W), (boxes[i][2] - dx) / scale))
        by2 = float(min(float(H), (boxes[i][3] - dy) / scale))
        name = CLASS_NAMES[int(cls_ids[i])]
        dets.append({
            "class": name,
            "class_zh": CLASS_ZH.get(name, name),
            "confidence": round(float(confs[i]), 3),
            "bbox": [round(bx1, 1), round(by1, 1), round(bx2, 1), round(by2, 1)],
            "bbox_norm": [
                round((bx1 + bx2) / 2 / W, 4), round((by1 + by2) / 2 / H, 4),
                round((bx2 - bx1) / W, 4), round((by2 - by1) / H, 4),
            ],
        })

    draw = ImageDraw.Draw(img)
    lw = max(2, W // 500)
    fs = max(14, W // 60)
    font = get_font(fs)
    for d in dets:
        x1, y1, x2, y2 = d["bbox"]
        color = COLORS.get(d["class"], "#ffffff")
        draw.rectangle([x1, y1, x2, y2], outline=color, width=lw)
        label = f"{d['class_zh']} {d['confidence']}"
        bbox = draw.textbbox((0, 0), label, font=font)
        tw, th = bbox[2] - bbox[0], bbox[3] - bbox[1]
        ty = max(0, y1 - th - 8)
        draw.rectangle([x1, ty, x1 + tw + 12, ty + th + 8], fill=color)
        draw.text((x1 + 6, ty + 4), label, fill="#ffffff", font=font)

    result = {"image": str(img_path), "size": [W, H], "detections": dets}
    return img, result


def main():
    ap = argparse.ArgumentParser(description="onnx 截屏识别 -> 带框图 + 坐标JSON")
    ap.add_argument("source", help="图片文件或目录")
    ap.add_argument("-o", "--out", default=None)
    ap.add_argument("--conf", type=float, default=CONF)
    ap.add_argument("--iou", type=float, default=IOU)
    ap.add_argument("--model", default=None, help="onnx 模型路径 (默认 weights/wechat_v6_gpu_best.onnx)")
    args = ap.parse_args()

    src = Path(args.source)
    exts = {".jpg", ".jpeg", ".png", ".bmp", ".webp"}
    imgs = [src] if src.is_file() else sorted(p for p in src.iterdir() if p.suffix.lower() in exts)
    if not imgs:
        raise SystemExit(f"未找到图片: {src}")
    out = Path(args.out) if args.out else (src.parent / "out" if src.is_file() else src / "out")
    out.mkdir(parents=True, exist_ok=True)

    for img_path in imgs:
        img, result = detect_onnx(img_path, args.conf, args.iou, args.model)
        stem = img_path.stem
        img.save(out / f"{stem}_annotated.png")
        (out / f"{stem}.json").write_text(
            json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")
        print(f"[OK] {img_path.name}: {len(result['detections'])} 个目标")
    print(f"\n完成 {len(imgs)} 张, 输出: {out}")


if __name__ == "__main__":
    main()
