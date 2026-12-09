"""Explainable, rule-assisted research classification.

This is deliberately a transparent keyword-evidence scorer, not a trained
scientific classifier. It reports supporting terms and a heuristic relevance
score so users can verify or override every suggestion.
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field

from sqlalchemy import select
from sqlalchemy.orm import Session

from database.models import Repository, ResearchContribution, ResearchDocument

# Domain vocabulary. Terms are evidence, not definitions.
DOMAIN_KEYWORDS: dict[str, list[str]] = {
    "Anthropology": [
        "anthropology", "ethnography", "ethnographic", "culture", "cultural practice", "kinship",
        "ritual", "oral history", "informant", "fieldwork", "social organization", "folklore",
        "indigenous knowledge", "community study", "ceremony", "language documentation",
    ],
    "Archaeology": [
        "archaeology", "archaeological", "excavation", "stratigraphy", "trench", "sherd", "pottery",
        "artifact", "artefact", "settlement", "survey", "midden", "burial", "habitation", "lithic",
        "contextual archaeology", "archaeological site", "dating", "radiocarbon", "cultural layer",
    ],
    "History": [
        "history", "historical", "archive", "chronicle", "colonial", "administration", "correspondence",
        "manuscript", "treaty", "dynasty", "reign", "inscription", "census", "historical record",
        "documentary", "testimony", "diary", "gazetteer", "historiography",
    ],
    "Human Evolution": [
        "human evolution", "hominin", "hominid", "paleoanthropology", "palaeoanthropology",
        "australopithecus", "homo erectus", "homo sapiens", "neanderthal", "denisovan", "stone tool",
        "bipedalism", "cranium", "paleolithic", "palaeolithic", "ancient dna", "mitochondrial dna",
    ],
    "Human Civilizations": [
        "civilization", "civilisation", "urbanism", "city state", "irrigation", "bronze age",
        "iron age", "calendar", "writing system", "cuneiform", "hieroglyph", "empire", "kingdom",
        "metallurgy", "trade network", "ancient city", "city planning", "public architecture",
    ],
    "Zoology": [
        "zoology", "animal", "fauna", "mammal", "bird", "avian", "reptile", "amphibian", "fish",
        "insect", "species", "taxonomy", "morphology", "animal behaviour", "animal behavior",
        "nest", "habitat use", "camera trap", "population", "endemic", "vertebrate", "invertebrate",
    ],
    "Animal Science & Wildlife": [
        "wildlife", "conservation", "endangered", "protected area", "wildlife management",
        "species monitoring", "population estimate", "migration", "tracking", "radio collar",
        "human-wildlife conflict", "captive breeding", "animal welfare", "livestock", "veterinary",
    ],
    "Botany": [
        "botany", "plant", "flora", "herbarium", "taxonomy", "species", "leaf", "flower", "fruit",
        "seed", "vascular", "angiosperm", "gymnosperm", "fern", "moss", "ethnobotany", "vegetation",
        "plant collection", "botanical", "phytogeography",
    ],
    "Plant Science": [
        "plant physiology", "photosynthesis", "plant genetics", "crop", "cultivar", "germplasm",
        "agriculture", "domestication", "soil", "nutrient", "plant growth", "horticulture",
        "seeds", "pollen", "phytopathology", "plant breeding", "ethnobotany",
    ],
    "Paleontology": [
        "paleontology", "palaeontology", "fossil", "fossiliferous", "dinosaur", "ammonite",
        "trilobite", "extinct", "extinction", "bone bed", "skeleton", "paleobiology",
        "palaeobiology", "trace fossil", "coprolite", "paleogene", "cretaceous", "jurassic",
        "permian", "fossil preparation", "taphonomy",
    ],
    "Geology": [
        "geology", "geological", "rock", "mineral", "sediment", "sedimentary", "strata", "stratigraphy",
        "fault", "tectonic", "basalt", "granite", "limestone", "sandstone", "erosion", "deposition",
        "geological map", "outcrop", "quaternary", "geochemistry", "volcanic",
    ],
    "Geography": [
        "geography", "geographic", "cartography", "map", "mapping", "land use", "terrain",
        "watershed", "river basin", "coastal", "settlement pattern", "spatial", "gis",
        "topography", "climate region", "region", "borderland", "landscape",
    ],
    "Mountains & Landscapes": [
        "mountain", "highland", "alpine", "himalaya", "himalayan", "glacier", "glacial valley",
        "ridge", "elevation", "summit", "foothill", "landscape", "montane", "trek", "massif",
        "pass", "plateau", "high-altitude", "high altitude",
    ],
    "Natural History": [
        "natural history", "specimen", "collection", "museum collection", "field notes", "observation",
        "biodiversity", "naturalist", "catalog", "catalogue", "taxidermy", "herbarium sheet",
        "cabinet", "expedition", "species record", "occurrence", "field journal",
    ],
    "Biodiversity": [
        "biodiversity", "species richness", "endemism", "ecosystem", "habitat", "survey",
        "species diversity", "conservation", "ecological community", "abundance", "distribution",
        "threatened species", "protected species", "biogeography", "sampling", "transect",
    ],
    "Museums & Cultural Heritage": [
        "museum", "curation", "curator", "collection care", "provenance", "exhibition", "heritage",
        "cultural heritage", "conservation", "restoration", "accession", "catalogue", "display",
        "intangible heritage", "collection management", "public history",
    ],
    "Ancient Cultures & Civilizations": [
        "ancient", "tamilakam", "sangam", "tamil", "chola", "chera", "pandya", "mesopotamia",
        "sumerian", "babylonian", "egypt", "egyptian", "indus valley", "harappa", "mohenjo-daro",
        "mycenaean", "minoan", "olmec", "maya", "inca", "nubian", "aksum", "ancient civilization",
        "early historic", "classical antiquity", "archaic period", "temple inscription",
    ],
    "Historical Architecture": [
        "architecture", "architectural", "monument", "temple", "church", "mosque", "palace",
        "fortification", "fort", "facade", "vault", "column", "dome", "vernacular", "building",
        "masonry", "conservation", "historic structure", "urban heritage", "townscape",
    ],
    "Environmental & Ecological History": [
        "environmental history", "ecological history", "climate history", "paleoclimate",
        "palaeoclimate", "deforestation", "land use history", "agricultural expansion", "drought",
        "flood", "erosion history", "environmental change", "historical ecology", "carbon",
        "ecosystem change", "resource extraction", "pollution history",
    ],
}

STOPWORDS = {
    "the", "and", "for", "with", "from", "that", "this", "were", "was", "are", "has", "have",
    "into", "their", "there", "also", "which", "research", "study", "data", "record", "records",
    "analysis", "report", "using", "within", "between", "about", "during", "these", "those",
}

TERM_RE = re.compile(r"[a-zA-Z][a-zA-Z\-']+")


@dataclass
class ClassificationResult:
    suggested_domain: str | None
    confidence: float
    supporting_terms: list[str] = field(default_factory=list)
    alternatives: list[tuple[str, float]] = field(default_factory=list)
    method: str = "transparent keyword-evidence scoring"
    note: str = (
        "Heuristic suggestion only. It reflects term evidence in this record, not verified "
        "scientific accuracy. A researcher should confirm or correct the domain."
    )


def _normalise(text: str) -> str:
    return re.sub(r"\s+", " ", (text or "").lower())


def _term_count(text: str, term: str) -> int:
    term = _normalise(term)
    if not term:
        return 0
    if " " in term or "-" in term:
        return text.count(term)
    return len(re.findall(rf"\b{re.escape(term)}\b", text))


def classify_text(text: str) -> ClassificationResult:
    corpus = _normalise(text)[:200_000]
    scores: dict[str, tuple[float, list[str]]] = {}
    for domain, terms in DOMAIN_KEYWORDS.items():
        weighted = 0.0
        hits: list[tuple[str, int]] = []
        for term in terms:
            count = _term_count(corpus, term)
            if count:
                weight = 1.4 if (" " in term or "-" in term) else 1.0
                weighted += min(count, 12) * weight
                hits.append((term, count))
        hits.sort(key=lambda pair: pair[1], reverse=True)
        if weighted:
            scores[domain] = (weighted, [term for term, _ in hits[:8]])
    if not scores:
        return ClassificationResult(None, 0.0, [], [], note="No domain vocabulary evidence was found. "
                                  "The record remains unclassified until a researcher chooses a domain.")
    ordered = sorted(scores.items(), key=lambda item: item[1][0], reverse=True)
    top_domain, (top_score, terms) = ordered[0]
    total = sum(score for _, (score, _) in ordered[:3]) + 1.0
    confidence = round(min(top_score / total, 0.98), 3)
    alternatives = [(name, round(score / total, 3)) for name, (score, _) in ordered[1:4]]
    return ClassificationResult(top_domain, confidence, terms, alternatives)


def classify_repository(session: Session, repository: Repository) -> ClassificationResult:
    parts = [
        repository.title, repository.description, repository.domain, repository.subcategory,
        repository.location_name, " ".join(tag.name for tag in repository.tags),
    ]
    contributions = session.scalars(select(ResearchContribution).where(
        ResearchContribution.repository_id == repository.id).limit(20)).all()
    for item in contributions:
        parts.extend([item.title, item.description, item.sources, item.provenance])
    docs = session.scalars(select(ResearchDocument).where(
        ResearchDocument.repository_id == repository.id,
        ResearchDocument.is_current.is_(True),
    ).limit(20)).all()
    for doc in docs:
        if doc.extraction and doc.extraction.text:
            parts.append(doc.extraction.text[:40_000])
    return classify_text("\n".join(parts))


def extract_keywords(text: str, limit: int = 12) -> list[str]:
    counts: dict[str, int] = {}
    for token in TERM_RE.findall((text or "").lower()):
        if len(token) < 4 or token in STOPWORDS:
            continue
        counts[token] = counts.get(token, 0) + 1
    ranked = sorted(counts.items(), key=lambda item: (item[1], len(item[0])), reverse=True)
    return [word for word, _ in ranked[:limit]]
