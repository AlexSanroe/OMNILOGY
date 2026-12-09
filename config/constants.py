"""Shared vocabulary for OMNILOGY.

These lists are deliberately explicit: they drive validation, filters, forms and
classification. Keep display labels and machine values aligned.
"""
from __future__ import annotations

from typing import Final

APP_NAME: Final = "OMNILOGY"
APP_TAGLINE: Final = "One World. Infinite Discoveries."
APP_DESCRIPTION: Final = (
    "A global research knowledge repository for non-technical disciplines — bringing humanity, "
    "history, life and the natural world into one shared environment."
)

DOMAINS: Final[list[str]] = [
    "Anthropology",
    "Archaeology",
    "History",
    "Human Evolution",
    "Human Civilizations",
    "Sociology",
    "Zoology",
    "Animal Science & Wildlife",
    "Botany",
    "Plant Science",
    "Paleontology",
    "Geology",
    "Geography",
    "Mountains & Landscapes",
    "Natural History",
    "Biodiversity",
    "Museums & Cultural Heritage",
    "Ancient Cultures & Civilizations",
    "Historical Architecture",
    "Environmental & Ecological History",
    "Environmental Studies",
]

DOMAIN_SUBCATEGORIES: Final[dict[str, list[str]]] = {
    "Anthropology": ["Cultural Anthropology", "Biological Anthropology", "Ethnography", "Oral History"],
    "Archaeology": ["Field Archaeology", "Excavation Reports", "Artifact Studies", "Archaeological Survey", "Settlement Studies"],
    "History": ["Political History", "Social History", "Economic History", "Local History", "Historiography"],
    "Sociology": ["Social Theory", "Community Studies", "Cultural Sociology", "Migration Studies"],
    "Human Evolution": ["Hominin Evolution", "Paleoanthropology", "Ancient DNA", "Stone Tool Traditions"],
    "Human Civilizations": ["River Valley Civilizations", "Classical Civilizations", "Maritime Civilizations", "Urban History"],
    "Zoology": ["Mammalogy", "Ornithology", "Herpetology", "Entomology", "Marine Zoology", "Animal Behaviour"],
    "Animal Science & Wildlife": ["Wildlife Ecology", "Conservation", "Species Monitoring", "Animal Welfare"],
    "Botany": ["Taxonomy", "Ethnobotany", "Plant Ecology", "Palaeobotany", "Herbarium Studies"],
    "Plant Science": ["Plant Physiology", "Plant Genetics", "Ethnobotany", "Crop Origins"],
    "Paleontology": ["Vertebrate Palaeontology", "Invertebrate Palaeontology", "Palaeobotany", "Trace Fossils", "Fossil Preparation"],
    "Geology": ["Stratigraphy", "Mineralogy", "Sedimentology", "Tectonics", "Geological Mapping"],
    "Geography": ["Cartography", "Human Geography", "Physical Geography", "Historical Geography"],
    "Mountains & Landscapes": ["Mountain Ecology", "Landscape History", "Glacial Landscapes", "Highland Communities"],
    "Natural History": ["Natural History Collections", "Taxonomy & Systematics", "Species Records", "Field Notes"],
    "Biodiversity": ["Species Richness", "Habitat Surveys", "Conservation Genetics", "Ecosystem Monitoring"],
    "Museums & Cultural Heritage": ["Collections Care", "Provenance Research", "Exhibition Research", "Curation"],
    "Ancient Cultures & Civilizations": ["Sangam Studies", "Mesopotamia", "Egyptology", "Indus Studies", "Andean Civilizations"],
    "Historical Architecture": ["Vernacular Architecture", "Monument Studies", "Conservation", "Urban Heritage"],
    "Environmental & Ecological History": ["Climate History", "Land Use History", "Environmental Change", "Historical Ecology"],
    "Environmental Studies": ["Conservation Studies", "Human-Environment Interaction", "Environmental Change", "Sustainability"],
}

ROLES: Final[list[str]] = [
    "visitor",
    "researcher",
    "contributor",
    "moderator",
    "administrator",
]

ROLE_LABELS: Final[dict[str, str]] = {
    "visitor": "Visitor",
    "researcher": "Registered Researcher",
    "contributor": "Contributor",
    "moderator": "Moderator",
    "administrator": "Administrator",
}

REPOSITORY_VISIBILITIES: Final[list[str]] = ["Public", "Private"]
PUBLICATION_STATUSES: Final[list[str]] = ["Draft", "Published", "Archived"]

CONTRIBUTION_TYPES: Final[list[str]] = [
    "Research Paper",
    "Thesis",
    "Book or Chapter",
    "Research Report",
    "Field Observation",
    "Archaeological Record",
    "Artifact Documentation",
    "Fossil Documentation",
    "Plant Record",
    "Animal Observation",
    "Historical Document",
    "Photograph",
    "Video",
    "Map",
    "Scanned Document",
    "Dataset",
    "Specimen Documentation",
    "Museum Collection Record",
    "Oral-History Documentation",
    "Other Supporting Evidence",
]

REVIEW_STATUSES: Final[list[str]] = ["Unverified", "Community Reviewed", "Editor Verified", "Disputed"]

ORGANIZATION_TYPES: Final[list[str]] = [
    "University",
    "Museum",
    "Research Institute",
    "Archaeological Institution",
    "Natural History Institution",
    "Independent Research Group",
]

PROPOSAL_TYPES: Final[list[str]] = [
    "Additional Evidence",
    "Correction",
    "Updated Document",
    "New Observation",
    "New Reference",
    "Metadata Change",
]

PROPOSAL_STATUSES: Final[list[str]] = ["Open", "Changes Requested", "Accepted", "Rejected"]

DISCUSSION_STATUSES: Final[list[str]] = ["Open", "Answered", "Closed"]

ENTITY_TYPES: Final[list[str]] = [
    "Person",
    "Researcher",
    "Civilization",
    "Historical Event",
    "Archaeological Site",
    "Artifact",
    "Species",
    "Fossil",
    "Plant",
    "Geographic Place",
    "Research Publication",
    "Discovery",
    "Organization",
]

RELATIONSHIP_TYPES: Final[list[str]] = [
    "Discovered at",
    "Located in",
    "Associated with",
    "Studied by",
    "Published in",
    "Belongs to",
    "Related to",
]

LICENSES: Final[list[str]] = [
    "CC BY 4.0",
    "CC BY-SA 4.0",
    "CC BY-NC 4.0",
    "CC0 / Public Domain",
    "All Rights Reserved",
    "Custom / See record",
]

MUSEUM_OBJECT_CATEGORIES: Final[list[str]] = [
    "Artifact",
    "Fossil",
    "Specimen",
    "Historical Object",
    "Manuscript",
    "Collection Record",
    "Cultural Heritage Object",
    "Natural History Specimen",
    "Other",
]

LOCATION_TYPES: Final[list[str]] = [
    "Archaeological Site",
    "Historical Place",
    "Geographic Feature",
    "Habitat",
    "Collection Location",
    "Other",
]

ALLOWED_EXTENSIONS: Final[dict[str, tuple[str, ...]]] = {
    "pdf": ("application/pdf",),
    "docx": ("application/vnd.openxmlformats-officedocument.wordprocessingml.document",),
    "txt": ("text/plain",),
    "csv": ("text/csv", "text/plain", "application/vnd.ms-excel"),
    "md": ("text/markdown", "text/plain"),
    "png": ("image/png",),
    "jpg": ("image/jpeg",),
    "jpeg": ("image/jpeg",),
    "gif": ("image/gif",),
    "webp": ("image/webp",),
    "tif": ("image/tiff",),
    "tiff": ("image/tiff",),
    "mp4": ("video/mp4",),
    "webm": ("video/webm",),
    "geojson": ("application/geo+json", "application/json", "text/plain"),
    "glb": ("model/gltf-binary", "application/octet-stream"),
    "gltf": ("model/gltf+json", "application/json", "text/plain"),
}

TEXT_EXTRACTABLE: Final[set[str]] = {"pdf", "docx", "txt", "csv", "md"}
PREVIEWABLE_IMAGES: Final[set[str]] = {"png", "jpg", "jpeg", "gif", "webp", "tif", "tiff"}
MAX_TITLE = 220
MAX_DESCRIPTION = 20000
MAX_COMMENT = 8000
