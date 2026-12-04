# YOLO Models Directory

Store trained YOLO11 weights here. The flight uses the file named by `yolo_weights_path`
in `src/uas_earthen_inspection/config/inspection_params.yaml` (30 Nov 2026: `yolo_saada_ft1.pt`,
detection model, classes crack/leakage/abscission/corrosion/bulge). `yolo_earthen_v11.pt` is kept
for comparison only (mAP50 0.0021 on the Saada test buildings).
Trained using `scripts/train_yolov11.py`.
Weights files (*.pt, *.onnx) are ignored by git.
