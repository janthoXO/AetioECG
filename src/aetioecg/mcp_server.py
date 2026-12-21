import base64
import json
from typing import Any, Literal

import anyio
from google.protobuf.json_format import MessageToDict, ParseDict
from mcp.server.mcpserver import MCPServer
from mcp_types import BlobResourceContents, CallToolResult, EmbeddedResource, TextContent

from aetioecg.core import EcgSource, check_ecg, get_ecg, list_options
from aetioecg.v1.ecg_pb2 import EcgRequest

OPTIONS_DESCRIPTION = """\
List every SCP-ECG statement code get_ecg accepts, with its description and kind (diagnostic, form, rhythm).
Returns aetioecg.v1.EcgOptions in proto3 JSON."""

GET_DESCRIPTION = """\
Get one real-looking 12-lead ECG that shows all requested SCP-ECG statements, as an SVG on grid paper (25 mm/s, 10 mm/mV);
format IMAGE_FORMAT_PNG returns the same image as PNG.
statements: codes from list_ecg_options, e.g. ["AFIB"], ["IMI"] or ["NORM"] for a normal ECG.
sex, age and heart_rate (ventricular rate, bpm) are preferences, not filters. The same arguments and seed return the same ECG.
Returns the image as an embedded resource and aetioecg.v1.Ecg without the image (actual statements, sex, age, seed, attribution)
in proto3 JSON as structured content; heartRate is the ECG's measured ventricular rate. The ECG may show further statements than requested; they are all listed."""

CHECK_DESCRIPTION = """\
Dry run of get_ecg_svg: whether it would return an ECG for these arguments, without retrieving or rendering one. Cheap.
Call it before get_ecg_svg to avoid an impossible combination of statements; same arguments as get_ecg_svg.
Returns aetioecg.v1.EcgCheck (available, reason when not) in proto3 JSON."""


def build_server(source: EcgSource) -> MCPServer:
    server = MCPServer("aetioecg", instructions="Provides 12-lead ECGs by SCP-ECG statement. Call list_ecg_options first.")

    @server.tool(description=OPTIONS_DESCRIPTION)
    async def list_ecg_options() -> CallToolResult:
        options = MessageToDict(await anyio.to_thread.run_sync(list_options, source))
        return CallToolResult(content=[TextContent(text=json.dumps(options))], structured_content=options)

    # The parameters mirror aetioecg.v1.EcgRequest field by field (a test enforces it).
    @server.tool(description=GET_DESCRIPTION)
    async def get_ecg_svg(
        statements: list[str],
        sex: Literal["SEX_UNSPECIFIED", "SEX_MALE", "SEX_FEMALE"] = "SEX_UNSPECIFIED",
        age: int | None = None,
        seed: int | None = None,
        format: Literal["IMAGE_FORMAT_UNSPECIFIED", "IMAGE_FORMAT_SVG", "IMAGE_FORMAT_PNG"] = "IMAGE_FORMAT_UNSPECIFIED",
        heart_rate: int | None = None,
    ) -> CallToolResult:
        fields: dict[str, Any] = {
            "statements": statements,
            "sex": sex,
            "age": age,
            "seed": seed,
            "format": format,
            "heart_rate": heart_rate,
        }
        request = ParseDict({k: v for k, v in fields.items() if v is not None}, EcgRequest())
        ecg = await anyio.to_thread.run_sync(get_ecg, source, request)
        ext = "png" if ecg.mime_type == "image/png" else "svg"
        image = BlobResourceContents(
            uri=f"ecg://{ecg.attribution.record}.{ext}", mime_type=ecg.mime_type, blob=base64.b64encode(ecg.image).decode()
        )
        ecg.ClearField("image")
        return CallToolResult(content=[EmbeddedResource(resource=image)], structured_content=MessageToDict(ecg))

    # Same parameters as get_ecg_svg.
    @server.tool(name="check_ecg", description=CHECK_DESCRIPTION)
    async def check_ecg_request(
        statements: list[str],
        sex: Literal["SEX_UNSPECIFIED", "SEX_MALE", "SEX_FEMALE"] = "SEX_UNSPECIFIED",
        age: int | None = None,
        seed: int | None = None,
        format: Literal["IMAGE_FORMAT_UNSPECIFIED", "IMAGE_FORMAT_SVG", "IMAGE_FORMAT_PNG"] = "IMAGE_FORMAT_UNSPECIFIED",
        heart_rate: int | None = None,
    ) -> CallToolResult:
        fields: dict[str, Any] = {
            "statements": statements,
            "sex": sex,
            "age": age,
            "seed": seed,
            "format": format,
            "heart_rate": heart_rate,
        }
        request = ParseDict({k: v for k, v in fields.items() if v is not None}, EcgRequest())
        check = MessageToDict(await anyio.to_thread.run_sync(check_ecg, source, request), always_print_fields_with_no_presence=True)
        return CallToolResult(content=[TextContent(text=json.dumps(check))], structured_content=check)

    return server
