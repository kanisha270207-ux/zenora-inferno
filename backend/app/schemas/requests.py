"""Validated request bodies."""

import base64
from datetime import date
from typing import Annotated, Literal

from pydantic import AfterValidator, BaseModel, ConfigDict, Field, StringConstraints, model_validator

Name = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=160)]
Cell = Annotated[int, Field(ge=0, le=63)]
Lat = Annotated[float, Field(ge=-80, le=80)]
Lon = Annotated[float, Field(ge=-180, le=180)]
Strategy = Literal["none", "baseline", "risk_priority", "constraint_aware"]
SelfServiceAccount = Literal[
    "individual", "student", "researcher", "organisation"
]  # administrator is deliberately absent


class Body(BaseModel):
    model_config = ConfigDict(extra="forbid")


class SessionIn(Body):
    id_token: str = Field(min_length=20, max_length=8000)


Email = Annotated[
    str, StringConstraints(strip_whitespace=True, to_lower=True, max_length=320, pattern=r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
]


def strong(password: str) -> str:
    if (
        len(password) < 10
        or not any(c.isalpha() for c in password)
        or all(c.isalpha() or c.isspace() for c in password)
    ):
        raise ValueError("Use at least 10 characters, with a letter and a number or symbol.")
    return password


NewPassword = Annotated[str, Field(max_length=200), AfterValidator(strong)]


class RegisterIn(Body):
    full_name: Name
    email: Email
    password: NewPassword


Role = Literal["administrator", "researcher", "student"]


class LoginIn(Body):
    email: Annotated[str, StringConstraints(strip_whitespace=True, to_lower=True, min_length=1, max_length=320)]
    full_name: Name | None = None
    role: Role | None = None  # used by open sign-in only
    password: str = Field(min_length=1, max_length=200)


class PasswordIn(Body):
    current_password: str = Field(min_length=1, max_length=200)
    new_password: NewPassword


def picture(value: str) -> str:
    """Accepts a small PNG, JPEG or WebP data URL, or an empty string to remove the picture."""
    if not value:
        return ""
    head, _, data = value.partition(",")
    signs = {
        "data:image/png;base64": b"\x89PNG",
        "data:image/jpeg;base64": b"\xff\xd8\xff",
        "data:image/webp;base64": b"RIFF",
    }
    try:
        raw = base64.b64decode(data, validate=True)
    except ValueError:
        raw = b""
    if head not in signs or not raw.startswith(signs[head]):
        raise ValueError("Choose a PNG, JPEG or WebP picture.")
    if len(raw) > 400_000:
        raise ValueError("That picture is too large.")
    return value


class RoleIn(Body):
    role: Role


class ProfileIn(Body):
    photo: Annotated[str, Field(max_length=600000), AfterValidator(picture)] | None = None
    job_title: Annotated[str, StringConstraints(strip_whitespace=True, max_length=120)] | None = None
    institution: Annotated[str, StringConstraints(strip_whitespace=True, max_length=160)] | None = None
    location: Annotated[str, StringConstraints(strip_whitespace=True, max_length=120)] | None = None
    bio: Annotated[str, StringConstraints(strip_whitespace=True, max_length=500)] | None = None
    full_name: Name | None = None
    account_type: SelfServiceAccount | None = None
    organisation_name: Name | None = None


class InviteIn(Body):
    email: Annotated[
        str,
        StringConstraints(strip_whitespace=True, to_lower=True, max_length=320, pattern=r"^[^@\s]+@[^@\s]+\.[^@\s]+$"),
    ]


class AdminUserIn(Body):
    account_type: Literal["individual", "student", "researcher", "organisation", "administrator"] | None = None
    disabled: bool | None = None


class WeatherIn(Body):
    temperature: float = Field(32, ge=-10, le=55)
    relative_humidity: float = Field(25, ge=1, le=100)
    wind_speed: float = Field(18, ge=0, le=100)
    wind_direction: float = Field(315, ge=0, le=360)
    rainfall: float = Field(0, ge=0, le=100)


class LandscapeIn(Body):
    name: Name
    latitude: Lat
    longitude: Lon
    source: Literal["synthetic", "open_data", "raster"] = "synthetic"
    seed: int = Field(42, ge=0, le=2**31 - 1)
    dataset_id: str | None = None

    @model_validator(mode="after")
    def raster_needs_file(self):
        if self.source == "raster" and not self.dataset_id:
            raise ValueError("Choose an elevation raster from your datasets.")
        return self


class ResourceIn(Body):
    name: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=80)]
    kind: Literal["crew", "engine", "dozer", "aircraft"]
    row: Cell
    col: Cell
    capacity: int | None = Field(None, ge=1, le=20)
    speed: float | None = Field(None, ge=0.5, le=60, description="Cells travelled per ten-minute step")
    available: bool = True


class TrainIn(Body):
    dataset_id: str
    name: Name = "Ignition risk"
    n_estimators: int = Field(200, ge=20, le=400)
    max_depth: int = Field(12, ge=2, le=30)
    min_samples_leaf: int = Field(20, ge=1, le=500)
    seed: int = Field(42, ge=0, le=2**31 - 1)


class PredictIn(Body):
    model_id: str
    scope: Literal["landscape", "region"]
    landscape_id: str | None = None
    dataset_id: str | None = None
    on_date: date | None = None
    weather: WeatherIn = WeatherIn()

    @model_validator(mode="after")
    def target(self):
        if self.scope == "landscape" and not self.landscape_id:
            raise ValueError("Choose a landscape.")
        if self.scope == "region" and not self.dataset_id:
            raise ValueError("Choose a dataset.")
        return self


class RunSettings(Body):
    weather: WeatherIn = WeatherIn()
    strategy: Strategy = "none"
    response_delay: int = Field(9, ge=0, le=72, description="Steps before the first dispatch")
    resource_ids: list[str] | None = Field(None, max_length=40, description="Omit to use every available resource")


class SimulationIn(RunSettings):
    landscape_id: str
    name: Name = "Simulation"
    ignitions: list[tuple[Cell, Cell]] = Field(min_length=1, max_length=10)
    seed: int = Field(42, ge=0, le=2**31 - 1)
    max_steps: int = Field(72, ge=6, le=144)
    base_probability: float = Field(0.30, gt=0, le=1)
    prediction_id: str | None = None


class ScenarioIn(RunSettings):
    name: Name


class ExperimentIn(Body):
    landscape_id: str
    name: Name
    notes: str = Field("", max_length=4000)
    ignitions: list[tuple[Cell, Cell]] = Field(min_length=1, max_length=10)
    first_seed: int = Field(1, ge=0, le=2**30)
    runs: int = Field(20, ge=5, le=50)
    max_steps: int = Field(72, ge=6, le=144)
    base_probability: float = Field(0.30, gt=0, le=1)
    scenarios: list[ScenarioIn] = Field(min_length=2, max_length=5)
    prediction_id: str | None = None

    @model_validator(mode="after")
    def distinct_names(self):
        if len({s.name.lower() for s in self.scenarios}) != len(self.scenarios):
            raise ValueError("Give each scenario a different name.")
        return self


class ShareIn(Body):
    shared: bool


class ReportIn(Body):
    subject: Literal["simulation", "experiment", "model"]
    subject_id: str


class FirmsIn(Body):
    south: Lat
    west: Lon
    north: Lat
    east: Lon
    product: Literal["VIIRS_SNPP_SP", "VIIRS_SNPP_NRT", "VIIRS_NOAA20_NRT", "MODIS_SP", "MODIS_NRT"] = "VIIRS_SNPP_NRT"
    start: date
    days: int = Field(5, ge=1, le=5)

    @model_validator(mode="after")
    def box(self):
        if self.south >= self.north or self.west >= self.east:
            raise ValueError("South must be below north, and west must be left of east.")
        return self


class WeatherJoinIn(Body):
    dataset_id: str
    fires: int = Field(150, ge=30, le=1000)
    seed: int = Field(42, ge=0, le=2**31 - 1)


class PipelineIn(Body):
    dataset_id: str
    landscape_id: str
    seed: int = Field(42, ge=0, le=2**31 - 1)


class AskIn(Body):
    question: Annotated[str, StringConstraints(strip_whitespace=True, min_length=2, max_length=2000)]
    conversation_id: str | None = None
    simulation_id: str | None = None
    experiment_id: str | None = None
    prediction_id: str | None = None
