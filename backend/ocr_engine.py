"""
Pipeline OCR 100 % local pour les ordonnances (OpenCV + EasyOCR / TrOCR).
Chargement paresseux (lazy loading) pour un démarrage instantané du serveur FastAPI.
"""

from __future__ import annotations

import cv2
import numpy as np
from typing import List

from bl_ocr_extractor import _get_reader


def preprocess_and_segment(image_bytes: bytes) -> List[np.ndarray]:
    """
    Utilise OpenCV pour nettoyer l'ordonnance et segmenter les lignes de texte.
    """
    nparr = np.frombuffer(image_bytes, np.uint8)
    img = cv2.imdecode(nparr, cv2.IMREAD_COLOR)
    if img is None:
        return []

    gray = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY)
    _, thresh = cv2.threshold(gray, 0, 255, cv2.THRESH_BINARY_INV + cv2.THRESH_OTSU)

    kernel = cv2.getStructuringElement(cv2.MORPH_RECT, (50, 5))
    dilated = cv2.dilate(thresh, kernel, iterations=1)
    contours, _ = cv2.findContours(dilated, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)

    bounding_boxes = sorted((cv2.boundingRect(c) for c in contours), key=lambda b: b[1])

    line_images = []
    for x, y, w, h in bounding_boxes:
        if w > 50 and h > 15:
            margin = 10
            y1 = max(0, y - margin)
            y2 = min(img.shape[0], y + h + margin)
            x1 = max(0, x - margin)
            x2 = min(img.shape[1], x + w + margin)
            line_images.append(img[y1:y2, x1:x2])

    return line_images


def process_prescription(image_bytes: bytes) -> List[str]:
    """
    Extrait les lignes de texte d'une ordonnance 100 % localement via OpenCV + EasyOCR.
    """
    nparr = np.frombuffer(image_bytes, np.uint8)
    img = cv2.imdecode(nparr, cv2.IMREAD_COLOR)
    if img is None:
        return []

    gray = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY)
    clahe = cv2.createCLAHE(clipLimit=2.0, tileGridSize=(8, 8)).apply(gray)

    reader = _get_reader()
    results = reader.readtext(clahe, paragraph=False)
    extracted = [text.strip() for _, text, conf in results if text.strip() and len(text.strip()) >= 3 and conf >= 0.15]
    return extracted
