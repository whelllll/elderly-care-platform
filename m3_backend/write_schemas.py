"""HTTP-only write models. No identity/time/fence input is accepted."""
from .schemas import Model, Area

class CheckBody(Model):
    # Null is not approved for the current strict business CheckRequest.
    location: Area
