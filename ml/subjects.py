"""The subject list, and how a CLIP vector earns a place in one.

A picture belongs to a subject when it looks much more like that subject's words than like any of
the plain "just a snapshot" words. One picture can be in several subjects.
"""
from __future__ import annotations

import numpy as np

NEUTRAL = ["a photo", "a snapshot", "a photo of a person", "a photo of people", "a photo of a room",
           "a photo taken outside", "a photo of an object", "a picture"]
SCALE = 100.0  # CLIP's own softmax temperature
SURE = 0.90
LEAST_ALBUM = 3  # one lone hit is usually a mistake
GRAPHIC = 0.20  # this paper-like is enough to keep a picture out of the other albums

# name: (words that describe it, how sure the picture has to be)
SUBJECTS: dict[str, tuple[list[str], float]] = {
    "Christmas": (["a Christmas tree with lights", "opening presents on Christmas morning", "Christmas decorations"], SURE),
    "Birthdays and cake": (["a birthday cake with candles", "a birthday party", "blowing out birthday candles"], SURE),
    "Weddings": (["a wedding ceremony", "a bride in a white wedding dress", "a wedding reception"], SURE),
    "Babies": (["a photo of a newborn baby", "a baby lying down", "someone holding a baby"], SURE),
    "Kids playing": (["children playing", "a young child having fun", "kids on a playground"], SURE),
    "Group pictures": (["a group photo of many people posing together", "a family portrait"], SURE),
    "Dogs": (["a photo of a dog", "a puppy"], SURE),
    "Cats": (["a photo of a cat", "a kitten"], SURE),
    "Horses and farm animals": (["a horse", "cows on a farm", "farm animals"], SURE),
    "Wildlife": (["a wild animal outdoors", "a bird in nature", "animals at the zoo"], SURE),
    "Beach and ocean": (["a sandy beach", "the ocean with waves", "people at the beach"], SURE),
    "Lakes and rivers": (["a lake surrounded by trees", "a river", "swimming in a lake"], SURE),
    "Boats": (["a boat on the water", "people on a boat"], SURE),
    "Fishing": (["a person holding a fish they caught", "people fishing with fishing rods"], 0.97),
    "Pools and swimming": (["a swimming pool", "kids swimming in a pool"], SURE),
    "Snow and winter": (["a snowy landscape", "playing in the snow"], SURE),
    "Mountains and hiking": (["a mountain landscape", "hiking on a trail in the mountains"], SURE),
    "Sunsets and sky": (["a beautiful sunset", "a colorful sky with clouds"], SURE),
    "Flowers and gardens": (["a close-up of flowers", "a flower garden"], SURE),
    "Food and meals": (["a plate of food", "a family eating dinner at a table", "a buffet of food"], SURE),
    "Houses and property": (["a real estate listing photo of a house exterior", "an empty room in a house for sale",
                             "a real estate listing photo of a kitchen", "an empty bathroom",
                             "a house under construction", "a construction site with a bare lot",
                             "a property survey map of land lots", "an aerial view of houses and yards"], SURE),
    "Cars and trucks": (["a photo of a car", "a truck parked", "a motorcycle"], SURE),
    "Sports": (["a youth sports game", "playing baseball or soccer", "a sports team in uniform"], SURE),
    "School and graduation": (["a graduation ceremony in cap and gown", "a school picture", "a school event"], SURE),
    "Dance and performances": (["a performance on a stage", "a dance recital", "a band playing music"], SURE),
    "Halloween": (["people in Halloween costumes", "carved pumpkins"], SURE),
    "Easter": (["children on an Easter egg hunt", "colorful painted Easter eggs", "a person in an Easter bunny costume"], 0.97),
    "City trips": (["a city street with tall buildings", "sightseeing at a famous landmark"], SURE),
    "Camping and campfires": (["a campfire at night", "a tent at a campsite"], SURE),
    "Papers and screenshots": (["a scanned document with text", "a screenshot of a computer screen",
                                   "a receipt or a form", "a vaccination record card with handwriting", "a photo of an identity card or medical document",
                                "a graphic design flyer with text", "a company logo or clip art",
                                "an invitation card with printed words", "a drawing or illustration on a plain background",
                                "a product mockup of a printed t-shirt", "a certificate or award graphic"], 0.80),
}


def margins(images: np.ndarray, subject: np.ndarray, neutral: np.ndarray) -> np.ndarray:
    """How much more each image is like the subject than like the closest plain snapshot (unit vectors)."""
    return images @ subject - (images @ neutral.T).max(axis=1)


def needed(sure: float) -> float:
    """The margin that means this probability."""
    return float(np.log(sure / (1 - sure)) / SCALE)


def best_first(score: np.ndarray, floor: float, limit: int = 0) -> np.ndarray:
    """Row numbers scoring at least the floor, best first."""
    hit = np.flatnonzero(score >= floor)
    hit = hit[np.argsort(-score[hit], kind="stable")]
    return hit[:limit] if limit else hit


def text_vectors(model, tokenizer, device: str, prompts: list[str]) -> np.ndarray:
    import torch

    with torch.no_grad():
        v = model.encode_text(tokenizer(prompts).to(device))
        v = v / v.norm(dim=-1, keepdim=True)
    return v.cpu().numpy().astype(np.float32)


NOT = {  # what each must also look more like than; "playing" alone also matches a band
    "Kids playing": ["a brass band playing in the street", "adult musicians playing instruments", "grown-ups at a party"],
}


def score_all(images: np.ndarray, encode) -> dict[str, np.ndarray]:
    """subject -> margin per image. `encode` turns a list of prompts into unit vectors."""
    neutral = encode(NEUTRAL)
    out = {}
    for name, (prompts, _) in SUBJECTS.items():
        v = encode(prompts).mean(axis=0)
        out[name] = margins(images, v / np.linalg.norm(v), neutral)
        if name in NOT:
            beats = (images @ encode(prompts).T).max(axis=1) - (images @ encode(NOT[name]).T).max(axis=1)
            out[name] = np.where(beats > 0, out[name], -1.0)
    return out


def slug(name: str) -> str:
    """The stable id the viewer knows a subject by."""
    fixed = {"Papers and screenshots": "papers", "Houses and property": "houses"}
    return fixed[name] if name in fixed else "-".join(name.lower().split())


def albums(margin_of: dict[str, np.ndarray], shas: list[str], with_faces: frozenset = frozenset()) -> list[dict]:
    """The subject albums, best picture first. A paper or graphic is filed as one and nowhere else: a flyer
    with a horse on it is not a picture of a horse. A picture with a clear face in it is never a house
    listing: they can hide houses, and that must not hide the family."""
    paper = "Papers and screenshots"
    is_paper = np.zeros(len(shas), bool)
    if paper in margin_of:
        is_paper = margin_of[paper] >= needed(GRAPHIC)
    out = []
    for name, m in margin_of.items():
        score = m if name == paper else np.where(is_paper, -1.0, m)
        if name == "Houses and property":
            score = np.where([s in with_faces for s in shas], -1.0, score)
        hit = best_first(score, needed(SUBJECTS[name][1]))
        if len(hit):
            out.append({"id": slug(name), "name": name, "shas": [shas[i] for i in hit]})
    return sorted(out, key=lambda a: -len(a["shas"]))


def worth_showing(found: list[dict], least: int = LEAST_ALBUM) -> list[dict]:
    """Drop albums too small to trust. Papers and houses stay at any size: the viewer hides what is in them."""
    return [a for a in found if a["id"] in ("papers", "houses") or len(a["shas"]) >= least]
