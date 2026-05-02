"""Agent: Image Chart Pattern Recognition
Uses YOLOv8 to detect chart patterns from uploaded images.
Supports candlestick charts, bar charts, and other price action visualizations.
"""
import base64
from io import BytesIO
from PIL import Image
import numpy as np

# Lazy load YOLO to avoid import errors if ultralytics is not installed
_model = None
_yolo_available = False

try:
    from ultralytics import YOLO
    _yolo_available = True
except ImportError:
    print("WARNING: ultralytics not installed - image pattern detection will use basic analysis")
    YOLO = None

def _get_model():
    """Load and cache the YOLOv8 model."""
    global _model
    if _model is None and _yolo_available:
        try:
            # Using a pre-trained YOLOv8 model for stock pattern detection
            # This will auto-download from Hugging Face via Ultralytics
            _model = YOLO("foduucom/stockmarket-pattern-detection-yolov8")
        except Exception as e:
            print(f"WARNING: Failed to load YOLOv8 model: {e}")
            _model = False  # Mark as failed
    return _model if _model else None

# Pattern classes commonly found in stock charts from the foduucom model
PATTERN_MAPPING = {
    "Head and shoulders bottom": {"type": "bullish", "confidence_boost": 15},
    "Head and shoulders top": {"type": "bearish", "confidence_boost": 15},
    "M_Head": {"type": "bearish", "confidence_boost": 13},
    "StockLine": {"type": "neutral", "confidence_boost": 5},
    "Triangle": {"type": "neutral", "confidence_boost": 10},
    "W_Bottom": {"type": "bullish", "confidence_boost": 13},
}

def analyze_chart_image(image_source) -> dict:
    """
    Analyze a chart image for technical patterns.
    Falls back to basic image analysis if YOLOv8 is not available.
    
    Args:
        image_source: Either PIL Image, numpy array, or file path
    
    Returns:
        dict with detected patterns and metadata
    """
    # Convert to numpy array if needed
    if isinstance(image_source, Image.Image):
        img_array = np.array(image_source)
    elif isinstance(image_source, str):
        # File path
        img = Image.open(image_source).convert("RGB")
        img_array = np.array(img)
    else:
        img_array = image_source
    
    # Ensure RGB
    if len(img_array.shape) == 3 and img_array.shape[2] == 4:
        img_array = img_array[:, :, :3]
    
    detections = []
    
    # Try YOLOv8 if available
    model = _get_model()
    if model:
        try:
            results = model(img_array, conf=0.4, imgsz=640)
            if results[0].boxes is not None:
                boxes = results[0].boxes
                for i in range(len(boxes)):
                    try:
                        cls = int(boxes.cls[i].item())
                        cls_name = model.names[cls] if hasattr(model, 'names') and cls in model.names else str(cls)
                        conf = float(boxes.conf[i].item())
                        x1, y1, x2, y2 = boxes.xyxy[i].tolist()
                        
                        detections.append({
                            "class_id": cls,
                            "class_name": cls_name,
                            "confidence": round(conf * 100, 1),
                            "bbox": {"x1": x1, "y1": y1, "x2": x2, "y2": y2}
                        })
                    except Exception as e:
                        print(f"Error processing detection {i}: {e}")
                        continue
        except Exception as e:
            print(f"WARNING: YOLOv8 analysis failed: {e}")
            detections = []
    
    # Convert raw detections to chart patterns
    patterns = _convert_detections_to_patterns(detections, img_array, yolo_available=bool(model))
    
    return {
        "patterns": patterns,
        "raw_detections_count": len(detections),
        "image_shape": img_array.shape[:2],  # height, width
        "yolo_available": _yolo_available,
    }

def _convert_detections_to_patterns(detections: list, img_array, yolo_available: bool = True) -> list:
    """
    Convert YOLOv8 detections to pattern format consistent with pattern_agent.py
    Falls back to basic analysis if YOLOv8 is not available
    """
    patterns = []
    
    if not yolo_available or not detections:
        # Fallback: Basic chart analysis without YOLO
        height, width = img_array.shape[:2]
        patterns.append({
            "name": "Chart Analysis",
            "type": "neutral",
            "confidence": 50,
            "signal": "neut",
            "description": "Image uploaded for pattern analysis. Install ultralytics for AI-powered pattern detection.",
            "implication": "Manual review recommended. Run: pip install ultralytics",
            "key_level": f"Image size: {width}x{height}",
            "source": "image_upload"
        })
        return patterns
    
    # Group detections by confidence and type
    for detection in detections:
        conf = detection["confidence"]
        cls_name = detection.get("class_name", f"Pattern {detection['class_id']}")
        
        # Determine signal based on mapping
        mapping = PATTERN_MAPPING.get(cls_name, {"type": "neutral"})
        pat_type = mapping["type"]
        signal = "bull" if pat_type == "bullish" else "bear" if pat_type == "bearish" else "neut"
        
        # Create pattern entry with high confidence
        pattern = {
            "name": cls_name,
            "type": pat_type,
            "confidence": min(95, int(conf + mapping.get("confidence_boost", 0))),  # Boost confidence slightly
            "signal": signal,
            "description": f"{cls_name} detected from uploaded image (confidence: {conf}%)",
            "implication": "Confirm pattern with price action and indicators before trading",
            "key_level": None,
            "source": "image_upload"
        }
        patterns.append(pattern)
    
    # If no detections, return a generic note
    if not patterns:
        patterns.append({
            "name": "Chart Analysis",
            "type": "neutral",
            "confidence": 50,
            "signal": "neut",
            "description": "No specific patterns detected in the uploaded chart",
            "implication": "Image may be unclear or contain no recognizable patterns",
            "key_level": None,
            "source": "image_upload"
        })
    
    return patterns

def encode_image_to_base64(image_source) -> str:
    """Convert image to base64 for transmission."""
    if isinstance(image_source, Image.Image):
        buffered = BytesIO()
        image_source.save(buffered, format="PNG")
        return base64.b64encode(buffered.getvalue()).decode()
    
    with open(image_source, "rb") as img_file:
        return base64.b64encode(img_file.read()).decode()

def decode_base64_to_image(base64_string: str) -> Image.Image:
    """Convert base64 string back to PIL Image."""
    img_data = base64.b64decode(base64_string)
    return Image.open(BytesIO(img_data))
