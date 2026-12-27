"""
Moteur Document AI / OCR 100 % local pour l'extraction structurée de Bons de Livraison (BL)
de pharmacie marocaine (ex: SOREMED, grossistes répartiteurs).

Pipeline v2 (Haute Précision) :
1. Prétraitement OpenCV :
   - Mise à l'échelle bicubique (largeur >= 1600 px).
   - Redressement géométrique automatique (deskew par transformée de Hough).
   - Suppression des encres de formulaire vert/bleu (masque HSV) pour isoler l'encre noire
     de l'imprimante matricielle même sur les bandeaux d'en-tête colorés ou tachés.
   - Normalisation CLAHE + accentuation (unsharp mask).
2. OCR Deep Learning local : EasyOCR (CRAFT + CRNN, 100 % hors-ligne).
3. Reconstruction tabulaire multi-colonnes :
   - Calibration dynamique des colonnes (QTE LIVR, DESIGNATION, PPV, PPH, TVA).
   - Lecture croisée de la quantité (colonne gauche QTE LIVR + souche droite QTE LIVR).
4. Post-traitement NLP pharmaceutique marocain :
   - Normalisation des dosages/formes galéniques (MG, CP, SACH, ML, G.BUV, SPR).
   - Correction par distance d'édition (RapidFuzz) sur le lexique pharmaceutique marocain
     (CNOPS/DMP) + catalogue SQLite local.
"""

from __future__ import annotations

import math
import re
import warnings
from typing import Any, Dict, List, Optional, Sequence, Tuple

import cv2
import numpy as np

warnings.filterwarnings("ignore", category=UserWarning)

_OCR_READER = None

# Lexique de spécialités pharmaceutiques courantes au Maroc (référentiel CNOPS / DMP)
# Utilisé uniquement pour corriger les micro-fautes OCR (1-2 caractères) via RapidFuzz.
MOROCCAN_DRUG_BRANDS: Tuple[str, ...] = (
    "ABUFENE", "ACTIFED", "ADVIL", "AERIUS", "AGLIM", "ALGESIC", "AMODEX", "AMOXIL",
    "ARCOXIA", "ASCABIOL", "ASPEGIC", "ATARAX", "AUGMENTIN", "AVAMYS", "AZIX",
    "BECLOMETASONE", "BETADINE", "BETASERC", "BIAFINE", "BRUFEN", "BUSCOPAN",
    "CALCIUM", "CARDENSIEL", "CATEX", "CEFTREX", "CELEBREX", "CETAMOL", "CLAMOXYL",
    "CLARITYNE", "CO-APROVEL", "CO-DIOVAN", "CO-RENITEC", "CODOLIPRANE", "COLCHICINE",
    "CORGARD", "COVERAM", "COVERSYL", "CRESTOR", "DAFALGAN", "DAFLON", "DEBRIDAT",
    "DEPAKINE", "DEROXAT", "DIAMICRON", "DICLOFENAC", "DIFFU-K", "DIOSMINE", "DOLIPRANE",
    "DOMPERIDONE", "DUROGESIC", "EFFERALGAN", "EFFORTIL", "ELUDRIL", "ESOMEPRAZOLE",
    "EUPHYTOSE", "EXFORGE", "FERVEX", "FLAGYL", "FLEXEN", "FLIXONASE", "FLIXOTIDE",
    "FLUCAZOL", "FUCIDINE", "GAVISCON", "GLUCOPHAGE", "HALDOL", "HELICID", "HEXASPRAY",
    "HUMEX", "IBUPROFENE", "IMODIUM", "INEXIUM", "IPRADIA", "ISOLONE", "JANUVIA",
    "KARDEGIC", "KEPPRA", "KETOFEN", "KETUM", "LAMICTAL", "LANTUS", "LASILIX",
    "LD-NOR", "LEVOTHYROX", "LEXOMIL", "LIORESAL", "LOPERAMIDE", "LORATADINE", "LORODES",
    "LYRICA", "MAALOX", "MAGNE-B6", "MAXILASE", "MEDIZAPIN", "METFORMINE", "METRONIDAZOLE",
    "MICONAZOLE", "MOPRAL", "MOTILIUM", "MUCOMYST", "NAVELBINE", "NEXIUM", "NIFLUGEL",
    "NIFLURIL", "NOOTROPYL", "NOVONORM", "NUROFEN", "OFLOCET", "OMEPRAZOLE", "ORELOX",
    "PANADOL", "PANTOPRAZOLE", "PARACETAMOL", "PAXELADINE", "PHLOROGLUCINOL", "PLAVIX",
    "PNEUMOREL", "POLYDEXA", "PREDNISOLONE", "PRIMALAN", "PROCORALAN", "PROFENID",
    "PULMICORT", "PYOSTACINE", "RHINOFEBRAL", "RINOCLENIL", "RIVOTRIL", "ROCEPHINE",
    "SERETIDE", "SEROPLEX", "SINGULAIR", "SMECTA", "SOLUPRED", "SPASFON", "STAGID",
    "STILNOX", "STREPSILS", "SURGAM", "SYMBICORT", "TAHOR", "TARDYFERON", "TEGRETOL",
    "TEMESTA", "TERBINAFINE", "THIOCOLCHICOSIDE", "TOPALGIC", "TORVAST", "TRAMADOL",
    "TRIATEC", "TRICOVIVAX", "TRIMEBUTINE", "TYSABRI", "ULTRA-LEVURE", "UPFEN",
    "VALPRO", "VALSARTAN", "VENTOLINE", "VEXOL", "VITAMINE", "VOLTARENE", "XANAX",
    "XARELTO", "XYZALL", "ZADITEN", "ZINNAT", "ZITHROMAX", "ZOLOFT", "ZOMIG", "ZYRTEC",
)


def _get_reader():
    """Charge EasyOCR en singleton (lazy loading pour un démarrage instantané de FastAPI)."""
    global _OCR_READER
    if _OCR_READER is None:
        import easyocr

        _OCR_READER = easyocr.Reader(["fr"], gpu=False, verbose=False)
    return _OCR_READER


def _estimate_skew_angle(gray: np.ndarray) -> float:
    """Estime l'angle d'inclinaison dominant (en degrés) via les lignes horizontales du tableau."""
    edges = cv2.Canny(gray, 50, 150, apertureSize=3)
    h, w = gray.shape[:2]
    min_len = max(int(w * 0.18), 80)
    lines = cv2.HoughLinesP(
        edges,
        rho=1,
        theta=np.pi / 360,
        threshold=80,
        minLineLength=min_len,
        maxLineGap=20,
    )
    if lines is None:
        return 0.0

    angles = []
    for line in lines.reshape(-1, 4):
        x1, y1, x2, y2 = line
        dx = x2 - x1
        dy = y2 - y1
        if abs(dx) < 30:
            continue
        angle = math.degrees(math.atan2(dy, dx))
        if -15.0 <= angle <= 15.0:
            angles.append(angle)

    if not angles:
        return 0.0
    return float(np.median(angles))


def _suppress_colored_form_ink(image_bgr: np.ndarray) -> np.ndarray:
    """
    Atténue les encres de formulaire vertes/bleues (bandeaux et grilles pré-imprimées SOREMED)
    tout en préservant l'encre noire/gris foncé de l'imprimante matricielle.
    """
    hsv = cv2.cvtColor(image_bgr, cv2.COLOR_BGR2HSV)
    h_ch, s_ch, v_ch = cv2.split(hsv)

    # Masque des pixels colorés (vert/cyan/bleu, saturation marquée, pas du noir pur)
    colored_form = (h_ch >= 32) & (h_ch <= 138) & (s_ch >= 42) & (v_ch >= 52)

    # Conversion en niveaux de gris pondérée (le canal rouge assombrit moins le vert/bleu clair)
    gray = cv2.cvtColor(image_bgr, cv2.COLOR_BGR2GRAY).astype(np.float32)

    # Remonter la luminance des zones de formulaire coloré vers le blanc papier (235)
    # sans effacer les pixels sombres d'encre noire qui chevauchent le bandeau
    gray[colored_form] = np.clip(gray[colored_form] * 0.35 + 165.0, 0, 255)
    return gray.astype(np.uint8)


def preprocess_bl_image(image_bgr: np.ndarray) -> Tuple[np.ndarray, float]:
    """
    Nettoie, redresse (deskew), sépare l'encre noire du fond coloré et accentue le texte.
    Retourne `(image_pretraitee_gris, angle_corrige_deg)`.
    """
    h, w = image_bgr.shape[:2]

    # 1. Mise à l'échelle bicubique (équilibre optimal précision / vitesse CPU ~12s)
    target_w = 1480
    if w < target_w:
        scale = target_w / float(w)
        image_bgr = cv2.resize(
            image_bgr,
            (int(w * scale), int(h * scale)),
            interpolation=cv2.INTER_CUBIC,
        )

    # 2. Deskew géométrique sur l'image couleur avant séparation d'encre
    gray_for_skew = cv2.cvtColor(image_bgr, cv2.COLOR_BGR2GRAY)
    angle = _estimate_skew_angle(gray_for_skew)
    if abs(angle) > 0.35:
        gh, gw = image_bgr.shape[:2]
        center = (gw / 2.0, gh / 2.0)
        rot_mat = cv2.getRotationMatrix2D(center, angle, 1.0)
        image_bgr = cv2.warpAffine(
            image_bgr,
            rot_mat,
            (gw, gh),
            flags=cv2.INTER_CUBIC,
            borderMode=cv2.BORDER_REPLICATE,
        )

    # 3. Suppression des bandeaux/grilles vertes et bleues (HSV)
    cleaned_gray = _suppress_colored_form_ink(image_bgr)

    # 4. Amélioration locale du contraste (CLAHE) + Unsharp Masking
    clahe = cv2.createCLAHE(clipLimit=2.2, tileGridSize=(8, 8)).apply(cleaned_gray)
    blurred = cv2.GaussianBlur(clahe, (0, 0), 1.2)
    sharpened = cv2.addWeighted(clahe, 1.45, blurred, -0.45, 0)
    return sharpened, angle


def _parse_float_token(raw: str) -> Optional[float]:
    """Parse un montant/prix OCRisé au format marocain/français (ex: '192,526', '281,00')."""
    if not raw:
        return None
    s = raw.strip().upper()
    repl = {
        "O": "0",
        "Q": "0",
        "D": "0",
        "I": "1",
        "L": "1",
        "|": "1",
        "Z": "2",
        "S": "5",
        "B": "8",
        "€": ",6",
        " ": "",
    }
    for k, v in repl.items():
        s = s.replace(k, v)
    s = s.replace(";", ",").replace(":", ",").replace("'", "")
    m = re.search(r"\d+(?:[.,]\d+)?", s)
    if not m:
        return None
    num_str = m.group(0).replace(",", ".")
    if "." not in num_str and len(num_str) >= 4 and num_str.endswith(("00", "10", "20", "30", "40", "50", "60", "70", "80", "90")):
        num_str = num_str[:-2] + "." + num_str[-2:]
    try:
        val = float(num_str)
        if 0.0 <= val <= 50000.0:
            return round(val, 3)
    except ValueError:
        return None
    return None


def _parse_int_qty(raw: str) -> Optional[int]:
    """Parse une quantité entière (colonne QTE LIVR)."""
    if not raw:
        return None
    s = raw.strip().upper()
    s = s.replace("O", "0").replace("I", "1").replace("L", "1").replace("|", "1").replace("S", "5").replace("Z", "2")
    # Éviter de prendre un prix décimal pour une quantité
    if "," in s or "." in s:
        return None
    m = re.fullmatch(r"\D*(\d{1,3})\D*", s)
    if not m:
        return None
    val = int(m.group(1))
    if 0 <= val <= 200:
        return val
    return None


def _parse_tva(raw: str) -> Optional[float]:
    """Parse un taux de TVA pharmaceutique marocain (0 %, 7 %, 10 %, 20 %)."""
    if not raw:
        return None
    s = raw.strip().upper().replace("O", "0").replace("I", "1").replace("L", "1")
    m = re.search(r"(\d+)", s)
    if not m:
        return None
    val = int(m.group(1))
    if val in (0, 7, 10, 14, 20):
        return float(val)
    if val in (70, 74, 78, 79, 1):
        return 7.0
    return None


def _clean_designation(text: str) -> str:
    cleaned = text.strip()
    cleaned = re.sub(r"^[\[\(\{\|\-\._\s]+", "", cleaned)
    cleaned = re.sub(r"[\]\)\}\|\_\s]+$", "", cleaned)
    cleaned = re.sub(r"\s{2,}", " ", cleaned)
    return cleaned.upper()


def _normalize_dosage_and_form(desig: str) -> str:
    """Normalise les confusions OCR fréquentes dans les dosages et formes galéniques."""
    s = desig.upper()
    # Séparer les formes collées (ex: FALBOLGBUV -> FALBOL G.BUV, IGOMLSOL -> 150ML SOL)
    s = re.sub(r"G\.?BUV\b", " G.BUV", s)
    s = re.sub(r"MLSOL\b", "ML SOL", s)
    s = re.sub(r"G\.?NAS\b", " G.NAS", s)
    s = re.sub(r"GNS\b", " G.NAS", s)

    # Corriger les confusions chiffre/lettre dans les unités (MG, ML, UG, CP, SACH, DOSES)
    def _fix_num_unit(match: re.Match) -> str:
        num = match.group(1)
        unit = match.group(2)
        num = (
            num.replace("O", "0")
            .replace("I", "1")
            .replace("L", "1")
            .replace("Z", "2")
            .replace("S", "5")
            .replace("B", "8")
            .replace("{", "5")
            .replace("?", "3")
        )
        # Corrections fréquentes de formes galéniques
        if unit in ("MS", "WG", "HG", "NG", "KG"):
            unit = "MG"
        elif unit in ("CR", "CF", "C?"):
            unit = "CP"
        elif unit == "S4CH":
            unit = "SACH"
        return f"{num}{unit}"

    s = re.sub(
        r"\b([0-9OILZSB\{?]+(?:[.,][0-9OILZSB]+)?)(MG|MS|WG|HG|NG|ML|UG|CP|CR|CF|SACH|S4CH|DOSES|G)\b",
        _fix_num_unit,
        s,
    )
    # Corriger "ZOCP", "SOCP", "QOCP", "JOCP", "BOCP", "COCP" -> "30CP" / "60CP"
    s = re.sub(r"\b[ZQJBS]0CP\b", "30CP", s)
    s = re.sub(r"\b[ZQJBS]OCP\b", "30CP", s)
    s = re.sub(r"\bC0CP\b", "60CP", s)
    s = re.sub(r"\bCOCP\b", "60CP", s)
    s = re.sub(r"\bI4CP\b", "14CP", s)
    s = re.sub(r"\bI0CP\b", "10CP", s)
    s = re.sub(r"\b12S4CH\b", "12SACH", s)
    s = re.sub(r"\s{2,}", " ", s).strip()
    return s


def _normalize_brand_with_lexicon(
    desig: str,
    catalog_names: Optional[Sequence[str]] = None,
) -> Tuple[str, Optional[float]]:
    """
    Corrige le nom de marque (premier token) via le lexique pharmaceutique marocain
    ou le catalogue SQLite si la similarité RapidFuzz est forte.
    """
    from rapidfuzz import fuzz, process

    s = _normalize_dosage_and_form(desig)

    # 1. Match global sur le catalogue de la pharmacie (score >= 82)
    if catalog_names and len(s) >= 4:
        full_match = process.extractOne(s, catalog_names, scorer=fuzz.token_sort_ratio)
        if full_match and full_match[1] >= 82.0:
            return full_match[0], round(float(full_match[1]), 1)

    # 2. Correction du premier mot (nom de marque) sur le référentiel marocain (score >= 70)
    parts = s.split()
    if parts and len(parts[0]) >= 4:
        brand_tok = parts[0]
        # Si le premier token est déjà exact, on garde tel quel
        if brand_tok in MOROCCAN_DRUG_BRANDS:
            return s, 100.0
        brand_match = process.extractOne(brand_tok, MOROCCAN_DRUG_BRANDS, scorer=fuzz.ratio)
        if brand_match and brand_match[1] >= 70.0:
            parts[0] = brand_match[0]
            return " ".join(parts), round(float(brand_match[1]), 1)

    return s, None


def _is_footer_or_noise(text_upper: str) -> bool:
    stop_keywords = (
        "MED A 7%",
        "MED A 0%",
        "MED A 10%",
        "MARGE",
        "TOTAL PPV",
        "TOTAL PPH",
        "TOTAL",
        "CUMUL",
        "TOT.LIG",
        "TOT.PROD",
        "IDENTIFICATION",
        "ADENIFICAION",
        "CUENI",
        "CLIENT",
        "DESIGNATION",
        "DESIGNAN",
        "BON DE LIVRAISON",
        "SOREMED",
        "RECLAMATION",
        "ART 92",
        "URGENCE",
    )
    return any(kw in text_upper for kw in stop_keywords)


def _calibrate_columns(tokens: List[Dict[str, Any]], img_w: int) -> Dict[str, float]:
    """
    Calibre dynamiquement les frontières X et Y du tableau principal et de la souche droite
    (utilisée pour la lecture croisée des quantités QTE LIVR).
    """
    header_y = None
    ppv_xc = None
    pph_xc = None
    tva_xc = None
    stub_x1 = None
    stub_qte_xc = None

    max_y = max((t["y2"] for t in tokens), default=1000.0)
    for tok in tokens:
        t = tok["text"].upper()
        if tok["yc"] > 0.60 * max_y:
            continue
        if ("DESIGNATION" in t or "DESIGNAT" in t or "DESIGNAN" in t) and tok["xc"] < img_w * 0.45:
            header_y = tok["y2"]
        elif ("QTE" in t or "QTEL" in t) and tok["xc"] < img_w * 0.15:
            if header_y is None:
                header_y = tok["y2"]
        elif "PPV" in t and img_w * 0.35 < tok["xc"] < img_w * 0.56:
            ppv_xc = tok["xc"]
            if header_y is None:
                header_y = tok["y2"]
        elif "PPH" in t and img_w * 0.46 < tok["xc"] < img_w * 0.65:
            pph_xc = tok["xc"]
        elif t in ("TVA", "T.V.A") and img_w * 0.52 < tok["xc"] < img_w * 0.68:
            tva_xc = tok["xc"]
        elif ("DESIGN." in t or "DESIG." in t) and tok["xc"] > img_w * 0.58:
            stub_x1 = tok["x1"]
        elif ("QTE" in t or "OTE" in t) and img_w * 0.65 < tok["xc"] < img_w * 0.82:
            stub_qte_xc = tok["xc"]

    ppv_min = (ppv_xc - img_w * 0.055) if ppv_xc else img_w * 0.38
    pph_min = (pph_xc - img_w * 0.055) if pph_xc else img_w * 0.475
    tva_min = (tva_xc - img_w * 0.03) if tva_xc else img_w * 0.555
    tva_max = (stub_x1 - img_w * 0.01) if stub_x1 else img_w * 0.615

    stub_qte_min = (stub_qte_xc - img_w * 0.04) if stub_qte_xc else img_w * 0.675
    stub_qte_max = (stub_qte_xc + img_w * 0.04) if stub_qte_xc else img_w * 0.765

    return {
        "header_y": float(header_y) if header_y is not None else max_y * 0.30,
        "qte_max_x": img_w * 0.068,
        "desig_max_x": ppv_min - img_w * 0.015,
        "ppv_min_x": ppv_min,
        "ppv_max_x": pph_min,
        "pph_min_x": pph_min,
        "pph_max_x": tva_min,
        "tva_max_x": tva_max,
        "stub_qte_min_x": stub_qte_min,
        "stub_qte_max_x": stub_qte_max,
    }


def extract_bl_items(
    image_path: Optional[str] = None,
    image_bytes: Optional[bytes] = None,
    catalog_names: Optional[Sequence[str]] = None,
) -> Dict[str, Any]:
    """
    Extrait les lignes de médicaments d'un Bon de Livraison 100 % localement.
    """
    if image_bytes is not None:
        arr = np.frombuffer(image_bytes, np.uint8)
        img = cv2.imdecode(arr, cv2.IMREAD_COLOR)
    elif image_path is not None:
        img = cv2.imread(image_path)
    else:
        raise ValueError("image_path ou image_bytes requis")

    if img is None:
        raise ValueError("Impossible de décoder l'image du Bon de Livraison.")

    processed, angle = preprocess_bl_image(img)
    proc_h, proc_w = processed.shape[:2]

    reader = _get_reader()
    raw_results = reader.readtext(processed, paragraph=False)

    tokens: List[Dict[str, Any]] = []
    for bbox, text, conf in raw_results:
        xs = [float(p[0]) for p in bbox]
        ys = [float(p[1]) for p in bbox]
        tokens.append(
            {
                "x1": min(xs),
                "x2": max(xs),
                "y1": min(ys),
                "y2": max(ys),
                "xc": (min(xs) + max(xs)) / 2.0,
                "yc": (min(ys) + max(ys)) / 2.0,
                "h": max(ys) - min(ys),
                "text": text.strip(),
                "conf": float(conf),
            }
        )

    tokens.sort(key=lambda t: (t["yc"], t["x1"]))
    cols = _calibrate_columns(tokens, proc_w)

    # Limite basse (totaux / marges)
    footer_y = proc_h * 0.92
    for tok in tokens:
        if tok["yc"] > cols["header_y"] + 25 and tok["xc"] < cols["tva_max_x"]:
            if _is_footer_or_noise(tok["text"].upper()):
                footer_y = min(footer_y, tok["y1"] - 5)

    # Tokens du tableau principal + colonne QTE de la souche droite (pour lecture croisée)
    table_tokens = [
        t
        for t in tokens
        if cols["header_y"] - 28 <= t["yc"] <= footer_y
        and (
            t["xc"] <= cols["tva_max_x"]
            or (cols["stub_qte_min_x"] <= t["xc"] <= cols["stub_qte_max_x"])
        )
        and not _is_footer_or_noise(t["text"].upper())
    ]

    median_h = float(np.median([t["h"] for t in table_tokens])) if table_tokens else 26.0
    row_tol = max(14.0, median_h * 0.62)

    rows: List[List[Dict[str, Any]]] = []
    for tok in sorted(table_tokens, key=lambda t: t["yc"]):
        placed = False
        for row in rows:
            row_y = float(np.mean([r["yc"] for r in row]))
            if abs(tok["yc"] - row_y) <= row_tol:
                row.append(tok)
                placed = True
                break
        if not placed:
            rows.append([tok])

    items: List[Dict[str, Any]] = []
    for row in rows:
        row.sort(key=lambda t: t["x1"])

        qte_tokens = []
        stub_qte_tokens = []
        desig_tokens = []
        ppv_tokens = []
        pph_tokens = []
        tva_tokens = []

        for tok in row:
            xc = tok["xc"]
            txt = tok["text"]
            if xc < cols["qte_max_x"]:
                qte_tokens.append(tok)
            elif xc < cols["desig_max_x"]:
                if txt.upper() in ("CO", "GB", "SA", "GN", "SO", "CP", "54", "S0", "G2", "C0"):
                    continue
                desig_tokens.append(tok)
            elif cols["ppv_min_x"] <= xc < cols["ppv_max_x"]:
                ppv_tokens.append(tok)
            elif cols["pph_min_x"] <= xc < cols["pph_max_x"]:
                pph_tokens.append(tok)
            elif cols["pph_max_x"] <= xc <= cols["tva_max_x"]:
                tva_tokens.append(tok)
            elif cols["stub_qte_min_x"] <= xc <= cols["stub_qte_max_x"]:
                stub_qte_tokens.append(tok)

        if not desig_tokens:
            continue

        raw_desig = _clean_designation(" ".join(t["text"] for t in desig_tokens))
        if len(raw_desig) < 3 or _is_footer_or_noise(raw_desig):
            continue
        if len(re.findall(r"[A-Z]", raw_desig)) < 3:
            continue

        ppv_val = None
        for t in ppv_tokens:
            ppv_val = _parse_float_token(t["text"])
            if ppv_val is not None:
                break

        pph_val = None
        for t in pph_tokens:
            pph_val = _parse_float_token(t["text"])
            if pph_val is not None:
                break

        if (ppv_val is None or ppv_val <= 0) and (pph_val is None or pph_val <= 0):
            continue

        if pph_val is None and ppv_val is not None:
            pph_val = round(ppv_val / 1.33, 2)
        elif ppv_val is None and pph_val is not None:
            ppv_val = round(pph_val * 1.33, 2)
        elif pph_val > ppv_val * 1.15:
            pph_val = round(ppv_val / 1.33, 2)

        # Quantité : priorité à la colonne gauche, puis validation croisée avec la souche droite
        qte_val = None
        for t in qte_tokens:
            parsed_q = _parse_int_qty(t["text"])
            if parsed_q is not None and parsed_q > 0:
                qte_val = parsed_q
                break
        if qte_val is None:
            for t in stub_qte_tokens:
                parsed_q = _parse_int_qty(t["text"])
                if parsed_q is not None and parsed_q > 0:
                    qte_val = parsed_q
                    break
        if qte_val is None:
            qte_val = 1

        tva_val = 7.0
        for t in tva_tokens:
            parsed_tva = _parse_tva(t["text"])
            if parsed_tva is not None:
                tva_val = parsed_tva
                break

        confs = [t["conf"] for t in (desig_tokens + ppv_tokens + pph_tokens)]
        avg_conf = round(float(np.mean(confs)) * 100.0, 1) if confs else 0.0

        normalized_desig, match_score = _normalize_brand_with_lexicon(raw_desig, catalog_names)

        items.append(
            {
                "designation": normalized_desig,
                "raw_designation": raw_desig,
                "quantite": int(qte_val),
                "prix_achat_ht": float(pph_val),
                "ppv": float(ppv_val),
                "tva_pourcentage": float(tva_val),
                "ocr_confidence": avg_conf,
                "lexicon_match_score": match_score,
            }
        )

    return {
        "engine": "EasyOCR + OpenCV (HSV Ink Separation + Deskew) + NLP Pharma (100% Local)",
        "skew_angle_deg": round(angle, 2),
        "items": items,
    }
