"""Application ORM models registered with the app-schema metadata."""

from krishinetra_api.db.base import Base
from krishinetra_api.models.crop import Crop, CropVariety
from krishinetra_api.models.farmer import FarmerProfile
from krishinetra_api.models.prediction import Prediction
from krishinetra_api.models.report import Report
from krishinetra_api.models.user import RoleAssignment, User

__all__ = [
    "Base",
    "Crop",
    "CropVariety",
    "FarmerProfile",
    "Prediction",
    "Report",
    "RoleAssignment",
    "User",
]
