#!/usr/bin/env python3
"""
detection_node.py
Core AI Defect Detection ROS2 Node with 4-bit Quantized Qwen2.5-VL, YOLOv11, and Strict Grounding Parsing.

Author: Person 1 (AI / VLM Lead)
Description:
    ROS2 Node wrapping the verified inspection detector backends (`raw_vlm`, `rag_vlm`, `yolo`).
    Subscribes strictly to `/inspection/captured_frame` (decoupled per-waypoint frame capture),
    enforces strict lazy loading (instantiating ONLY the selected backend), parses structured JSON
    or spatial grounding outputs, and publishes `vision_msgs/msg/Detection2DArray` messages
    to `/inspection/detections` preserving input ROS header timestamp and frame_id.
"""

import rclpy
from rclpy.node import Node
from sensor_msgs.msg import Image
from vision_msgs.msg import Detection2DArray, Detection2D, ObjectHypothesisWithPose
from cv_bridge import CvBridge, CvBridgeError
from uas_earthen_inspection.detection_utils import set_detection_hypothesis
from uas_earthen_inspection.frame_validation import InspectionFrameGate, stamp_seconds
import cv2
import numpy as np
import os
import json
import re
import time
import math
from collections import deque
from std_msgs.msg import String
from rclpy.clock import Clock, ClockType
from PIL import Image as PILImage
from abc import ABC, abstractmethod
from typing import List, Dict, Any

# Import RAG Knowledge Base helper module
from uas_earthen_inspection.rag_knowledge_base import RAGKnowledgeBase, resolve_project_path


class BaseDetector(ABC):
    """Abstract Base Interface for Defect Detectors."""

    @abstractmethod
    def detect(self, cv_image: np.ndarray) -> List[Dict[str, Any]]:
        """
        Runs detection on an OpenCV RGB image.
        Returns:
            list of dicts: [{
                'bbox': [xmin, ymin, xmax, ymax],
                'class_id': str,
                'confidence': float  # 0.0 to 1.0
            }]
        """
        pass


class Qwen25VLDetector(BaseDetector):
    """
    Qwen2.5-VL 4-Bit Quantized Vision-Language Model Detector with Lazy Loading & Structured JSON Output Parsing.
    """

    MODEL_ID = "Qwen/Qwen2.5-VL-3B-Instruct"

    def __init__(self, mode: str = "rag_vlm", rag_kb: RAGKnowledgeBase = None):
        self.mode = mode  # 'raw_vlm' or 'rag_vlm'
        self.rag_kb = rag_kb
        self.device = "cuda" if (os.environ.get('FORCE_CPU') != '1' and torch_cuda_is_available()) else "cpu"

        print(f"[Qwen25VLDetector] Initializing {self.MODEL_ID} in mode: [{self.mode.upper()}] on {self.device}")

        self.model = None
        self.processor = None
        self._load_quantized_model()

    def _load_quantized_model(self):
        """Loads Qwen2.5-VL-3B-Instruct with 4-bit BitsAndBytes quantization & accelerate auto-mapping."""
        try:
            import torch
            from transformers import BitsAndBytesConfig, AutoProcessor

            quantization_config = BitsAndBytesConfig(
                load_in_4bit=True,
                bnb_4bit_compute_dtype=torch.float16,
                bnb_4bit_quant_type="nf4",
                bnb_4bit_use_double_quant=True
            )

            try:
                from transformers import Qwen2_5_VLForConditionalGeneration
                model_cls = Qwen2_5_VLForConditionalGeneration
            except ImportError:
                from transformers import AutoModelForCausalLM
                model_cls = AutoModelForCausalLM

            print(f"[Qwen25VLDetector] Loading 4-bit model weights...")
            self.model = model_cls.from_pretrained(
                self.MODEL_ID,
                quantization_config=quantization_config,
                device_map="auto",
                torch_dtype=torch.float16,
                trust_remote_code=True
            )

            self.processor = AutoProcessor.from_pretrained(
                self.MODEL_ID,
                trust_remote_code=True
            )
            print(f"[Qwen25VLDetector] Successfully loaded 4-bit quantized {self.MODEL_ID}.")

        except Exception as e:
            print(f"[ERROR] [Qwen25VLDetector] Failed to load 4-bit model ({e}). VLM inference unavailable.")
            self.model = None
            self.processor = None

    def construct_prompt(self, cv_image: np.ndarray) -> str:
        """Constructs prompt requesting structured JSON output format."""
        if self.mode == "rag_vlm" and self.rag_kb is not None:
            top_k_defects = self.rag_kb.retrieve_context(cv_image, top_k=1)
            if top_k_defects:
                top_d = top_k_defects[0]
                retrieved_context = f"{top_d['name']}: {top_d['description']}"
            else:
                retrieved_context = "Structural Crack: Linear structural crack fracture on earthen wall."

            prompt = (
                f"Context from Earthen Architecture Knowledge Base: {retrieved_context}.\n\n"
                f"Analyze the image using this context. Output strictly as a JSON object in this format:\n"
                f'{{"detections": [{{"class_id": "<class_name>", "bbox_xyxy": [xmin, ymin, xmax, ymax], "confidence": <float_score>}}]}}'
            )
        else:
            prompt = (
                f"Inspect this earthen heritage wall for defects (structural_crack, surface_erosion, moisture_stain).\n"
                f"Output strictly as a JSON object in this format:\n"
                f'{{"detections": [{{"class_id": "<class_name>", "bbox_xyxy": [xmin, ymin, xmax, ymax], "confidence": <float_score>}}]}}'
            )
        return prompt

    def detect(self, cv_image: np.ndarray) -> List[Dict[str, Any]]:
        h, w, _ = cv_image.shape
        prompt = self.construct_prompt(cv_image)

        if self.model is None or self.processor is None:
            print("[ERROR] [Qwen25VLDetector] Model not initialized. Returning empty detection list.")
            return []

        try:
            import torch
            pil_img = PILImage.fromarray(cv_image[:, :, ::-1])  # BGR to RGB
            messages = [
                {
                    "role": "user",
                    "content": [
                        {"type": "image", "image": pil_img},
                        {"type": "text", "text": prompt}
                    ]
                }
            ]
            text_input = self.processor.apply_chat_template(messages, tokenize=False, add_generation_prompt=True)
            inputs = self.processor(text=[text_input], images=[pil_img], return_tensors="pt").to(self.device)

            with torch.no_grad():
                generated_ids = self.model.generate(**inputs, max_new_tokens=256)
                output_text = self.processor.batch_decode(generated_ids, skip_special_tokens=True)[0]

            return self.parse_vlm_response(output_text, w, h)

        except Exception as e:
            print(f"[ERROR] [Qwen25VLDetector] Inference failed: {e}")
            return []

    def parse_vlm_response(self, text: str, img_w: int, img_h: int) -> List[Dict[str, Any]]:
        """
        Parses model response into unified detection structure:
        {"bbox": [xmin, ymin, xmax, ymax], "class_id": str, "confidence": float}
        Supports structured JSON first, with spatial regex as fallback.
        Returns [] if parsing fails.
        """
        # 1. Try JSON parsing
        try:
            json_match = re.search(r"\{.*\"detections\".*\}", text, re.DOTALL)
            if json_match:
                data = json.loads(json_match.group(0))
                raw_dets = data.get("detections", [])
                parsed_list = []
                for d in raw_dets:
                    bbox = d.get("bbox_xyxy", d.get("bbox", [0, 0, img_w, img_h]))
                    cls_id = str(d.get("class_id", "defect")).strip("{}")
                    # A missing or unparseable confidence is malformed output: drop the
                    # detection rather than substituting a plausible constant, which
                    # would silently corrupt the ambiguity-band revisit logic
                    if d.get("confidence") is None:
                        print(f"[WARN] [Qwen25VLDetector] Dropping detection '{cls_id}': no confidence field in JSON response.")
                        continue
                    try:
                        conf = float(d["confidence"])
                    except (TypeError, ValueError):
                        print(f"[WARN] [Qwen25VLDetector] Dropping detection '{cls_id}': unparseable confidence '{d.get('confidence')}'.")
                        continue
                    parsed_list.append({
                        "bbox": [int(bbox[0]), int(bbox[1]), int(bbox[2]), int(bbox[3])],
                        "class_id": cls_id,
                        "confidence": min(1.0, max(0.0, conf))
                    })
                if parsed_list:
                    return parsed_list
        except Exception:
            pass

        # 2. Fallback spatial regex parsing: [ymin, xmin, ymax, xmax] {class_name} Confidence: {score}
        box_pattern = r"(?:<box>)?\s*\[\s*(\d+)\s*,\s*(\d+)\s*,\s*(\d+)\s*,\s*(\d+)\s*\](?:\s*</box>)?\s*(?:\{([^}]+)\}|([^{\n]+))\s*(?:Confidence:?\s*([\d.]+))?"
        matches = re.findall(box_pattern, text, re.DOTALL | re.IGNORECASE)

        if matches:
            parsed_list = []
            for match in matches:
                ymin_raw, xmin_raw, ymax_raw, xmax_raw, label_braced, label_unbraced, conf_raw = match
                ymin = max(0, min(img_h, int(ymin_raw)))
                xmin = max(0, min(img_w, int(xmin_raw)))
                ymax = max(0, min(img_h, int(ymax_raw)))
                xmax = max(0, min(img_w, int(xmax_raw)))

                raw_label = label_braced if label_braced else label_unbraced
                clean_label = raw_label.strip()

                # Same rule as the JSON path: no confidence in the response means the
                # detection is malformed and must be dropped, not assigned a default
                if not conf_raw:
                    print(f"[WARN] [Qwen25VLDetector] Dropping detection '{clean_label}': no confidence score in response.")
                    continue
                try:
                    conf = float(conf_raw)
                except ValueError:
                    print(f"[WARN] [Qwen25VLDetector] Dropping detection '{clean_label}': unparseable confidence '{conf_raw}'.")
                    continue

                parsed_list.append({
                    "bbox": [xmin, ymin, xmax, ymax],
                    "class_id": clean_label,
                    "confidence": min(1.0, max(0.0, conf))
                })
            return parsed_list

        print(f"[ERROR] [Qwen25VLDetector] Failed to parse VLM response: '{text.strip()}'")
        return []


class YOLOv11Detector(BaseDetector):
    """
    Supervised YOLOv11 Detector Backend.
    Lazy loaded: Does NOT import or load Transformers, CLIP, or Qwen models into VRAM.
    """

    def __init__(self, weights_path: str, device: str = "cuda:0", gpu_name: str = "RTX 4060"):
        import torch
        self.device = device
        from uas_earthen_inspection.gpu_runtime import require_rtx
        require_rtx(torch, device, gpu_name)
        self.confidence = .5
        self.iou = .45
        self.image_size = 640
        resolved_weights = resolve_project_path(weights_path)
        self.weights_path = resolved_weights
        self.model = None
        print(f"[YOLOv11Detector] Initializing YOLOv11 backend from: '{resolved_weights}'")

        if os.path.exists(resolved_weights):
            try:
                from ultralytics import YOLO
                model = YOLO(resolved_weights)
                model.to(self.device)
                if next(model.model.parameters()).device.type != "cuda":
                    raise RuntimeError("YOLO weights are not on CUDA")
                self.model = model
                print(f"[YOLO] Classes: {model.names}", flush=True)
                print('[YOLO] model classes:',flush=True)
                for index,name in model.names.items():
                    print(f'[YOLO] {index}: {name}',flush=True)
                manifest = resolve_project_path('data/earthen_defects.yaml')
                if os.path.isfile(manifest):
                    import yaml
                    with open(manifest) as stream:
                        names = yaml.safe_load(stream).get('names', [])
                    expected = list(names.values()) if isinstance(names, dict) else names
                    actual = list(model.names.values()) if isinstance(model.names, dict) else model.names
                    if set(expected) != set(actual):
                        print(f'[YOLO] WARNING: weight classes {actual} differ from dataset manifest {expected}; '
                              'preserving weight labels, no class remapping applied', flush=True)
                print(f"[YOLOv11Detector] Successfully loaded YOLOv11 model weights.")
            except Exception as e:
                raise RuntimeError(f"Failed to load YOLO weights: {e}") from e
        else:
            raise FileNotFoundError(f"Weights file not found: {resolved_weights}")

    def detect(self, cv_image: np.ndarray) -> List[Dict[str, Any]]:
        h, w, _ = cv_image.shape
        if self.model is None:
            raise RuntimeError("YOLO model not initialized")

        try:
            if cv_image.dtype != np.uint8 or cv_image.ndim != 3 or cv_image.shape[2] != 3:
                raise ValueError('YOLO input must be original-size BGR uint8')
            predict_started = time.perf_counter()
            results = self.model.predict(cv_image, device='cuda:0', conf=min(.05,self.confidence),
                                         iou=self.iou, imgsz=self.image_size, verbose=False)[0]
            if tuple(results.orig_shape) != (h, w):
                raise RuntimeError('YOLO result coordinates do not match original image')
            if results.boxes.data.device.type != 'cuda':
                raise RuntimeError('YOLO returned CPU tensors; CUDA inference is mandatory')
            detections = []
            self.last_statistics = dict(raw_boxes=len(results.boxes),confidence_floor=min(.05,self.confidence),
                classes=[self.model.names[int(b.cls[0])] for b in results.boxes],
                confidences=[float(b.conf[0]) for b in results.boxes])
            for box in results.boxes:
                xyxy = box.xyxy[0].cpu().numpy().tolist()
                conf = float(box.conf[0].cpu().numpy())
                if conf < self.confidence:
                    continue
                cls_id = int(box.cls[0].cpu().numpy())
                cls_name = self.model.names[cls_id]
                detections.append({
                    "bbox": [max(0., min(float(w), xyxy[0])), max(0., min(float(h), xyxy[1])),
                             max(0., min(float(w), xyxy[2])), max(0., min(float(h), xyxy[3]))],
                    "class_id": cls_name,
                    "confidence": conf
                })
            self.last_statistics['predict_and_transfer_ms'] = 1000*(time.perf_counter()-predict_started)
            return detections
        except Exception as e:
            raise RuntimeError(f"YOLO inference failed: {e}") from e


def torch_cuda_is_available() -> bool:
    """Safely check if CUDA is available without throwing exception if PyTorch is uninstalled."""
    try:
        import torch
        return torch.cuda.is_available()
    except ImportError:
        return False


class DetectionNode(Node):
    """
    ROS2 Node for AI Defect Detection wrapping RAG-VLM / Raw-VLM / YOLO backends.
    Subscribes strictly to `/inspection/captured_frame` (decoupled per-waypoint frame capture)
    and publishes `vision_msgs/msg/Detection2DArray` to `/inspection/detections`.
    """

    def __init__(self):
        super().__init__('detection_node')

        # Declare parameters
        self.declare_parameter('detector_backend', 'rag_vlm')  # 'raw_vlm' | 'rag_vlm' | 'yolo'
        self.declare_parameter('captured_frame_topic', '/inspection/captured_frame')
        self.declare_parameter('detections_topic', '/inspection/detections')
        self.declare_parameter('ontology_json_path', 'knowledge_base/defect_ontology.json')
        self.declare_parameter('clip_embeddings_path', 'models/embeddings/clip_kb_embeddings.pt')
        self.declare_parameter('yolo_weights_path', 'models/yolo/yolo_earthen_v11.pt')

        # Retrieve parameter values
        self.backend_type = self.get_parameter('detector_backend').value
        self.frame_topic = self.get_parameter('captured_frame_topic').value
        self.detections_topic = self.get_parameter('detections_topic').value

        self.bridge = CvBridge()
        self.frame_gate = InspectionFrameGate(self)
        self.depth_frames = deque(maxlen=20)
        self.pending_frames = deque()
        self.declare_parameter("capture_pair_wait_s", 5.0)
        self.capture_pair_wait_s = float(self.get_parameter("capture_pair_wait_s").value)
        self.declare_parameter("captured_depth_topic", "/inspection/captured_depth")
        self.create_subscription(Image, self.get_parameter("captured_depth_topic").value,
            self._captured_depth_callback, 10)
        self.inference_result_pub = self.create_publisher(String, '/inspection/inference_result', 10)
        self.frame_number = 0
        self.declare_parameter('yolo_confidence', .5)
        self.declare_parameter('yolo_iou', .45)
        self.declare_parameter('yolo_image_size', 640)
        self.detector = None

        self.get_logger().info(f"[DetectionNode] Initializing active backend ONLY: [{self.backend_type.upper()}]")

        # Strict Backend Separation & Lazy Loading
        if self.backend_type == 'raw_vlm':
            self.detector = Qwen25VLDetector(mode='raw_vlm', rag_kb=None)
        elif self.backend_type == 'rag_vlm':
            ontology_path = resolve_project_path(self.get_parameter('ontology_json_path').value)
            embeddings_path = resolve_project_path(self.get_parameter('clip_embeddings_path').value)
            rag_kb = RAGKnowledgeBase(ontology_path, embeddings_path)
            self.detector = Qwen25VLDetector(mode='rag_vlm', rag_kb=rag_kb)
        elif self.backend_type == 'yolo':
            weights_path = resolve_project_path(self.get_parameter('yolo_weights_path').value)
            self.declare_parameter('yolo_device', 'cuda:0')
            self.declare_parameter('yolo_gpu_name', 'RTX 4060')
            self.detector = YOLOv11Detector(
                weights_path, self.get_parameter('yolo_device').value,
                self.get_parameter('yolo_gpu_name').value)
        else:
            raise ValueError(f"Unknown detector backend: {self.backend_type}")

        if self.backend_type == 'yolo':
            self.detector.confidence = float(self.get_parameter('yolo_confidence').value)
            self.detector.iou = float(self.get_parameter('yolo_iou').value)
            self.detector.image_size = int(self.get_parameter('yolo_image_size').value)
            if not 0 < self.detector.confidence < 1 or not 0 < self.detector.iou < 1:
                raise ValueError('YOLO confidence and IoU must be in (0,1)')

        # Subscriptions & Publishers
        self.sub_frame = self.create_subscription(
            Image, self.frame_topic, self.frame_callback, 10
        )
        self.pub_detections = self.create_publisher(
            Detection2DArray, self.detections_topic, 10
        )

        self.create_timer(.05, self._drain_pending_frames, clock=Clock(clock_type=ClockType.STEADY_TIME))

        self.get_logger().info(f"[DetectionNode] Subscribed to captured frame topic: '{self.frame_topic}'")
        self.get_logger().info(f"[DetectionNode] Publishing detections to: '{self.detections_topic}'")

    def frame_callback(self, msg: Image):
        """
        Callback processing captured camera frame into vision_msgs/msg/Detection2DArray.
        Preserves original ROS header timestamp and frame_id.
        """
        reason = self.frame_gate.flight_rejection_reason(msg.header)
        if reason:
            self.get_logger().warning(f'[INFERENCE SKIPPED] {reason}')
            rejected = Detection2DArray()
            rejected.header = msg.header
            self._publish_inference_result(msg, False, reason)
            self.pub_detections.publish(rejected)
            return
        self.pending_frames.append((msg, time.monotonic()))
        self._drain_pending_frames()

    def _captured_depth_callback(self, msg):
        self.get_logger().debug(f"[FRAME SYNC] Depth stamp={stamp_seconds(msg.header):.6f}")
        self.depth_frames.append(msg)
        self._drain_pending_frames()

    def _drain_pending_frames(self):
        # DDS guarantees order within a topic, not between RGB and depth.
        # Wait for the matching exposure instead of using the previous depth.
        while self.pending_frames:
            msg, received = self.pending_frames[0]
            depth = min(self.depth_frames,
                key=lambda d: abs(stamp_seconds(d.header)-stamp_seconds(msg.header)), default=None)
            matched = (depth is not None and
                abs(stamp_seconds(depth.header)-stamp_seconds(msg.header)) <= self.frame_gate.max_capture_depth_skew_s+1e-6)
            if not matched:
                if time.monotonic()-received < self.capture_pair_wait_s:
                    return
                self.pending_frames.popleft()
                self.get_logger().warning(f'[INFERENCE SKIPPED] matching depth did not arrive before timeout; RGB={stamp_seconds(msg.header):.6f}, nearest_depth={stamp_seconds(depth.header) if depth is not None else None}')
                rejected = Detection2DArray()
                rejected.header = msg.header
                self._publish_inference_result(msg, False, 'matching depth timeout')
                self.pub_detections.publish(rejected)
                continue
            self.pending_frames.popleft()
            self._process_frame(msg, depth)

    def _process_frame(self, msg, depth):
        # Flight state and freshness were checked when RGB arrived. Waiting
        # for its paired exposure must not turn a valid capture into a stale one.
        reason, cv_img = self.frame_gate.rgbd_rejection_reason(msg, depth, self.bridge)
        if reason:
            self.get_logger().warning(f'[INFERENCE SKIPPED] {reason}')
            rejected = Detection2DArray()
            rejected.header = msg.header
            self._publish_inference_result(msg, False, reason)
            self.pub_detections.publish(rejected)
            return

        self.frame_number += 1
        mean_depth = None
        try:
            values = self.bridge.imgmsg_to_cv2(depth,desired_encoding='passthrough').astype(float)
            if depth.encoding == '16UC1':
                values /= 1000.
            values = values[np.isfinite(values) & (values > 0)]
            mean_depth = float(np.mean(values)) if values.size else None
        except (AttributeError,TypeError,ValueError):
            pass
        self.get_logger().info(f'[VISION] frame={self.frame_number} resolution={cv_img.shape[1]}x{cv_img.shape[0]} '
            f'mean_depth={mean_depth} valid_for_detection=true')
        self.get_logger().info(f'[YOLO] frame={self.frame_number} stamp={stamp_seconds(msg.header):.6f} resolution={cv_img.shape[1]}x{cv_img.shape[0]} encoding=BGR8')
        raw_detections = self.detector.detect(cv_img)
        statistics = getattr(self.detector,'last_statistics',dict(raw_boxes=len(raw_detections)))
        self._last_inference_counts = dict(raw_boxes=statistics['raw_boxes'], after_confidence=len(raw_detections),
                                          frame_number=self.frame_number,
                                          predict_and_transfer_ms=statistics.get('predict_and_transfer_ms'))
        self.get_logger().info('[YOLO_TIMING] '+json.dumps(self._last_inference_counts))
        self.get_logger().info(f'[YOLO] raw boxes={statistics["raw_boxes"]} (post-NMS at confidence_floor={statistics.get("confidence_floor","backend")}) '
            f'after confidence filter={len(raw_detections)} classes={statistics.get("classes",[])} confidences={statistics.get("confidences",[])}')
        self.get_logger().info(f'[YOLO] detections_raw={statistics["raw_boxes"]} detections_after_confidence={len(raw_detections)} confidence={getattr(self.detector, "confidence", "backend")} iou={getattr(self.detector, "iou", "backend")}')
        self.get_logger().info(f"[{self.backend_type.upper()}] Detected {len(raw_detections)} defect(s) in captured frame.")

        detection_array_msg = Detection2DArray()
        # Preserve original ROS header timestamp and frame_id from captured_frame
        detection_array_msg.header = msg.header

        for det in raw_detections:
            d2d = Detection2D()
            d2d.header = msg.header

            xmin, ymin, xmax, ymax = det['bbox']
            if (not all(math.isfinite(v) for v in (xmin,ymin,xmax,ymax))
                    or not 0 <= xmin < xmax <= cv_img.shape[1]
                    or not 0 <= ymin < ymax <= cv_img.shape[0]):
                self.get_logger().warning('[DETECTION] Rejected invalid original-image bounding box')
                continue
            d2d.bbox.center.position.x = float((xmin + xmax) / 2.0)
            d2d.bbox.center.position.y = float((ymin + ymax) / 2.0)
            d2d.bbox.size_x = float(abs(xmax - xmin))
            d2d.bbox.size_y = float(abs(ymax - ymin))

            hyp = ObjectHypothesisWithPose()
            cls_id = det.get('class_id', det.get('class_name', 'defect'))
            if not set_detection_hypothesis(hyp, cls_id, det.get("confidence")):
                self.get_logger().warning("[DETECTION] Rejected malformed hypothesis")
                continue
            d2d.results.append(hyp)

            detection_array_msg.detections.append(d2d)

            self.get_logger().info(
                f"[DETECTION] class={cls_id} confidence={det['confidence']:.2f} -> Defect Class: '{cls_id}' | Conf C: {det['confidence']:.2f} | BBox Center: ({d2d.bbox.center.position.x:.1f}, {d2d.bbox.center.position.y:.1f}), Size: ({d2d.bbox.size_x:.1f}x{d2d.bbox.size_y:.1f})"
            )

        self.get_logger().info(f'[YOLO] detections_after_filter={len(detection_array_msg.detections)}')
        valid = len(detection_array_msg.detections) == len(raw_detections)
        self._publish_inference_result(msg, valid, '' if valid else 'malformed detector output; negative confirmation unavailable')
        self.pub_detections.publish(detection_array_msg)

    def _publish_inference_result(self, msg, valid, reason):
        self.inference_result_pub.publish(String(data=json.dumps(dict(
            stamp=msg.header.stamp.sec*1000000000+msg.header.stamp.nanosec,
            valid=valid, reason=reason, **(getattr(self,'_last_inference_counts',{}) if valid else {})))))


def main(args=None):
    rclpy.init(args=args)
    node = DetectionNode()
    try:
        rclpy.spin(node)
    except KeyboardInterrupt:
        node.get_logger().info("Shutting down DetectionNode.")
    finally:
        node.destroy_node()
        if rclpy.ok():
            rclpy.shutdown()


if __name__ == '__main__':
    main()
