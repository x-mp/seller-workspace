#!/usr/bin/env python3
"""Validate, list and run reviewed seller tools without invoking a shell."""

from __future__ import annotations

import argparse
import json
import os
import shutil
import subprocess
import sys
import uuid
from datetime import UTC, datetime
from pathlib import Path

import yaml
from jsonschema import ValidationError, validate


ROOT = Path(__file__).resolve().parents[1]
TOOLS_ROOT = ROOT / "tools"
REGISTRY_PATH = TOOLS_ROOT / "registry.yaml"
REQUIRED_MANIFEST_KEYS = {
    "schema_version",
    "id",
    "name",
    "version",
    "status",
    "purpose",
    "kind",
    "image",
    "runtime",
    "permissions",
    "contracts",
    "schedule",
}


class ToolConfigError(ValueError):
    pass


def load_yaml(path: Path) -> dict:
    try:
        value = yaml.safe_load(path.read_text(encoding="utf-8"))
    except (OSError, yaml.YAMLError) as exc:
        raise ToolConfigError(f"{path}: {exc}") from exc
    if not isinstance(value, dict):
        raise ToolConfigError(f"{path}: expected a YAML mapping")
    return value


def load_registry() -> list[dict]:
    registry = load_yaml(REGISTRY_PATH)
    if registry.get("schema_version") != 1:
        raise ToolConfigError("registry.yaml: schema_version must be 1")
    tools = registry.get("tools")
    if not isinstance(tools, list):
        raise ToolConfigError("registry.yaml: tools must be a list")
    return tools


def resolve_tool_dir(relative_path: object) -> Path:
    if not isinstance(relative_path, str) or not relative_path:
        raise ToolConfigError("tool path must be a non-empty string")
    resolved = (TOOLS_ROOT / relative_path).resolve()
    if TOOLS_ROOT.resolve() not in resolved.parents:
        raise ToolConfigError(f"tool path escapes tools directory: {relative_path}")
    return resolved


def validate_manifest(entry: dict) -> tuple[Path, dict]:
    if not isinstance(entry, dict):
        raise ToolConfigError("each registry item must be a mapping")
    tool_id = entry.get("id")
    if not isinstance(tool_id, str) or not tool_id:
        raise ToolConfigError("registry tool id must be a non-empty string")
    tool_dir = resolve_tool_dir(entry.get("path"))
    manifest_path = tool_dir / "tool.yaml"
    manifest = load_yaml(manifest_path)
    missing = sorted(REQUIRED_MANIFEST_KEYS - manifest.keys())
    if missing:
        raise ToolConfigError(f"{manifest_path}: missing {', '.join(missing)}")
    if manifest.get("id") != tool_id:
        raise ToolConfigError(f"{manifest_path}: id differs from registry")
    if manifest.get("schema_version") != 1:
        raise ToolConfigError(f"{manifest_path}: schema_version must be 1")
    if manifest.get("kind") not in {"cli", "job", "service"}:
        raise ToolConfigError(f"{manifest_path}: unsupported kind")
    image = manifest.get("image")
    dockerfile = image.get("dockerfile") if isinstance(image, dict) else None
    if not isinstance(dockerfile, str) or not dockerfile:
        raise ToolConfigError(f"{manifest_path}: image.dockerfile is required")
    if not (tool_dir / dockerfile).is_file():
        raise ToolConfigError(f"{manifest_path}: Dockerfile does not exist")
    runtime = manifest.get("runtime")
    timeout = runtime.get("timeout_seconds") if isinstance(runtime, dict) else None
    if not isinstance(timeout, int) or not 1 <= timeout <= 3600:
        raise ToolConfigError(f"{manifest_path}: timeout_seconds must be 1..3600")
    for key in ("memory_mb", "pids_limit"):
        if not isinstance(runtime.get(key), int) or runtime[key] < 1:
            raise ToolConfigError(f"{manifest_path}: runtime.{key} must be positive")
    if not isinstance(runtime.get("cpus"), (int, float)) or runtime["cpus"] <= 0:
        raise ToolConfigError(f"{manifest_path}: runtime.cpus must be positive")
    permissions = manifest.get("permissions")
    if not isinstance(permissions, dict):
        raise ToolConfigError(f"{manifest_path}: permissions must be a mapping")
    if permissions.get("cabinet_write") is not False:
        raise ToolConfigError(
            f"{manifest_path}: cabinet_write tools require a separate action executor"
        )
    for key in (
        "network_hosts",
        "data_platform_api",
        "filesystem_read",
        "filesystem_write",
        "environment_names",
        "secret_env_names",
    ):
        if not isinstance(permissions.get(key), list):
            raise ToolConfigError(f"{manifest_path}: permissions.{key} must be a list")
    contracts = manifest.get("contracts")
    if not isinstance(contracts, dict):
        raise ToolConfigError(f"{manifest_path}: contracts must be a mapping")
    for key in ("input_schema", "output_schema"):
        relative_contract = contracts.get(key)
        if not isinstance(relative_contract, str) or not (tool_dir / relative_contract).is_file():
            raise ToolConfigError(f"{manifest_path}: contracts.{key} must reference a file")
    return tool_dir, manifest


def validated_tools() -> list[tuple[dict, Path, dict]]:
    tools = load_registry()
    seen: set[str] = set()
    result = []
    for entry in tools:
        tool_id = entry.get("id") if isinstance(entry, dict) else None
        if tool_id in seen:
            raise ToolConfigError(f"duplicate tool id: {tool_id}")
        seen.add(tool_id)
        tool_dir, manifest = validate_manifest(entry)
        result.append((entry, tool_dir, manifest))
    return result


def command_list() -> int:
    tools = validated_tools()
    if not tools:
        print("No tools installed. See tools/README.md.")
        return 0
    for entry, _, manifest in tools:
        state = "enabled" if entry.get("enabled") is True else "disabled"
        print(f"{manifest['id']}\t{state}\t{manifest['kind']}\t{manifest['version']}")
    return 0


def command_check() -> int:
    tools = validated_tools()
    print(f"Tool registry is valid: {len(tools)} tool(s).")
    return 0


def docker_run(tool_dir: Path, manifest: dict, input_path: Path) -> tuple[int, Path]:
    if shutil.which("docker") is None:
        raise ToolConfigError("docker is not installed")
    if manifest["permissions"]["network_hosts"]:
        raise ToolConfigError("network-enabled tools need a reviewed runtime profile")
    if not input_path.is_file():
        raise ToolConfigError(f"input file does not exist: {input_path}")
    try:
        input_value = json.loads(input_path.read_text(encoding="utf-8"))
        input_schema = json.loads(
            (tool_dir / manifest["contracts"]["input_schema"]).read_text(encoding="utf-8")
        )
        validate(instance=input_value, schema=input_schema)
    except (OSError, json.JSONDecodeError, ValidationError) as exc:
        raise ToolConfigError(f"input does not match its JSON contract: {exc}") from exc

    tool_id = manifest["id"]
    version = manifest["version"]
    image_name = f"seller-tool-{tool_id}:{version}"
    dockerfile = manifest["image"]["dockerfile"]
    subprocess.run(
        ["docker", "build", "--quiet", "--tag", image_name, "--file", dockerfile, "."],
        cwd=tool_dir,
        check=True,
        timeout=600,
    )

    run_id = datetime.now(UTC).strftime("%Y%m%dT%H%M%SZ") + "-" + uuid.uuid4().hex[:8]
    run_dir = ROOT / "runtime-data" / "tool-runs" / tool_id / run_id
    output_dir = run_dir / "output"
    state_dir = ROOT / "runtime-data" / "tool-state" / tool_id
    output_dir.mkdir(parents=True)
    state_dir.mkdir(parents=True, exist_ok=True)
    container_uid = os.getuid() if os.getuid() != 0 else 65532
    container_gid = os.getgid() if os.getuid() != 0 else 65532
    if os.getuid() == 0:
        for writable_path in (output_dir, state_dir, *state_dir.rglob("*")):
            os.chown(writable_path, container_uid, container_gid)
    stored_input = run_dir / "input.json"
    shutil.copyfile(input_path, stored_input)

    runtime = manifest["runtime"]
    command = [
        "docker", "run", "--rm",
        "--network", "none",
        "--read-only",
        "--cap-drop", "ALL",
        "--security-opt", "no-new-privileges",
        "--pids-limit", str(runtime["pids_limit"]),
        "--memory", f"{runtime['memory_mb']}m",
        "--cpus", str(runtime["cpus"]),
        "--user", f"{container_uid}:{container_gid}",
        "--tmpfs", "/tmp:rw,noexec,nosuid,size=64m",
        "--mount", f"type=bind,src={stored_input},dst=/run/input/input.json,readonly",
        "--mount", f"type=bind,src={output_dir},dst=/run/output",
        "--mount", f"type=bind,src={state_dir},dst=/state",
    ]
    for name in [
        *manifest["permissions"]["environment_names"],
        *manifest["permissions"]["secret_env_names"],
    ]:
        if name in os.environ:
            command.extend(["--env", name])
    command.append(image_name)
    completed = subprocess.run(
        command,
        timeout=runtime["timeout_seconds"],
        check=False,
    )
    result_path = output_dir / "result.json"
    if completed.returncode == 0 and not result_path.is_file():
        raise ToolConfigError(f"tool did not create {result_path}")
    if completed.returncode == 0:
        try:
            output_value = json.loads(result_path.read_text(encoding="utf-8"))
            output_schema = json.loads(
                (tool_dir / manifest["contracts"]["output_schema"]).read_text(
                    encoding="utf-8"
                )
            )
            validate(instance=output_value, schema=output_schema)
        except (OSError, json.JSONDecodeError, ValidationError) as exc:
            raise ToolConfigError(f"output does not match its JSON contract: {exc}") from exc
    print(f"run_id={run_id}")
    print(f"result={result_path}")
    return completed.returncode, result_path


def command_run(tool_id: str, input_path: Path) -> int:
    for entry, tool_dir, manifest in validated_tools():
        if manifest["id"] != tool_id:
            continue
        if entry.get("enabled") is not True:
            raise ToolConfigError(f"tool is disabled: {tool_id}")
        if manifest["kind"] == "service":
            raise ToolConfigError("services require a dedicated lifecycle runner")
        return docker_run(tool_dir, manifest, input_path.resolve())[0]
    raise ToolConfigError(f"unknown tool: {tool_id}")


def command_smoke() -> int:
    tool_dir, manifest = validate_manifest(
        {"id": "runtime-smoke", "path": "_runtime-smoke", "enabled": True}
    )
    smoke_input = ROOT / "runtime-data" / "smoke-input.json"
    smoke_input.parent.mkdir(parents=True, exist_ok=True)
    smoke_input.write_text('{"message":"docker runtime smoke"}\n', encoding="utf-8")
    return docker_run(tool_dir, manifest, smoke_input)[0]


def main() -> int:
    parser = argparse.ArgumentParser()
    subparsers = parser.add_subparsers(dest="command", required=True)
    subparsers.add_parser("list")
    subparsers.add_parser("check")
    subparsers.add_parser("smoke")
    run_parser = subparsers.add_parser("run")
    run_parser.add_argument("tool_id")
    run_parser.add_argument("--input", type=Path, required=True)
    args = parser.parse_args()
    try:
        if args.command == "list":
            return command_list()
        if args.command == "check":
            return command_check()
        if args.command == "smoke":
            return command_smoke()
        return command_run(args.tool_id, args.input)
    except (ToolConfigError, subprocess.CalledProcessError, subprocess.TimeoutExpired) as exc:
        print(f"tools: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
