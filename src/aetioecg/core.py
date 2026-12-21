"""The whole core: the `EcgSource` port and the three contract endpoints, `list_options`, `get_ecg` and `check_ecg`.

CLI and MCP are driving adapters over these functions; PTB-XL retrieval (`ptbxl.py`) is one
driven adapter behind `EcgSource`. A parametric synthesizer would be a second one: it only has to
produce a `Recording`, rendering and validation stay here.
"""

import random
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from typing import Protocol

from aetioecg.render import render_svg, svg_to_png
from aetioecg.v1.ecg_pb2 import Attribution, Ecg, EcgCheck, EcgOptions, EcgRequest, ImageFormat, Statement

LEADS = ("I", "II", "III", "aVR", "aVL", "aVF", "V1", "V2", "V3", "V4", "V5", "V6")


@dataclass(frozen=True)
class Recording:
    """A 12-lead ECG as a source produces it, before rendering."""

    leads: Mapping[str, Sequence[float]]  # every name in LEADS -> samples in mV
    rate: int  # samples per second
    statements: list[str]  # SCP-ECG codes the recording shows, all listed in the source's options
    sex: int  # Sex enum value
    age: int | None
    heart_rate: int | None  # ventricular rate in bpm
    attribution: Attribution


class EcgSource(Protocol):
    def options(self) -> EcgOptions:
        """Every statement `retrieve` can be asked for."""
        ...

    def retrieve(self, request: EcgRequest, rng: random.Random) -> Recording:
        """A recording showing every statement in `request.statements` (already validated); all randomness from `rng`.
        Raises ValueError when no recording fits."""
        ...

    def check(self, request: EcgRequest) -> str | None:
        """None when `retrieve` would find a recording for `request` (already validated), else the reason it would not.
        Cheap: reads no signal."""
        ...


def list_options(source: EcgSource) -> EcgOptions:
    return source.options()


def _validate(source: EcgSource, request: EcgRequest) -> dict[str, Statement]:
    """The source's statements by code; raises ValueError for an empty or unknown statement list."""
    known = {s.code: s for s in source.options().statements}
    if not request.statements:
        raise ValueError("statements: give at least one SCP-ECG code, e.g. NORM")
    unknown = [code for code in request.statements if code not in known]
    if unknown:
        raise ValueError(f"unknown statements {unknown}; list_options names every valid code")
    return known


def check_ecg(source: EcgSource, request: EcgRequest) -> EcgCheck:
    """Whether `get_ecg` would serve `request`, without retrieving or rendering. An unservable request is an answer."""
    try:
        _validate(source, request)
    except ValueError as e:
        return EcgCheck(available=False, reason=str(e))
    reason = source.check(request)
    return EcgCheck(available=reason is None, reason=reason or "")


def get_ecg(source: EcgSource, request: EcgRequest) -> Ecg:
    """Validate the request against the source's options, retrieve a recording and render it as SVG,
    or as PNG when `request.format` asks for it. Same request and seed give the same ECG."""
    known = _validate(source, request)
    seed = request.seed if request.HasField("seed") else random.randrange(2**32)
    rec = source.retrieve(request, random.Random(seed))
    image, mime_type = render_svg(rec.leads, rec.rate), "image/svg+xml"
    if request.format == ImageFormat.IMAGE_FORMAT_PNG:
        image, mime_type = svg_to_png(image), "image/png"
    return Ecg(
        mime_type=mime_type,
        image=image,
        statements=[known[code] for code in rec.statements],
        sex=rec.sex,  # pyright: ignore[reportArgumentType]  # protobuf enums are ints at runtime
        age=rec.age,
        heart_rate=rec.heart_rate,
        seed=seed,
        attribution=rec.attribution,
    )
