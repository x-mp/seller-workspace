#!/usr/bin/env python3
"""Validate, list and run reviewed seller tools without invoking a shell."""

from __future__ import annotations

import argparse
import os
import shlex
import subprocess
import sys
from pathlib import Path

import yaml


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
    "entrypoint",
    "runtime",
    "permissions",
    "contracts",
    "commands",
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
    entrypoint = manifest.get("entrypoint")
    if not isinstance(entrypoint, list) or not entrypoint or not all(
        isinstance(item, str) and item for item in entrypoint
    ):
        raise ToolConfigError(f"{manifest_path}: entrypoint must be a string list")
    runtime = manifest.get("runtime")
    timeout = runtime.get("timeout_seconds") if isinstance(runtime, dict) else None
    if not isinstance(timeout, int) or not 1 <= timeout <= 3600:
        raise ToolConfigError(f"{manifest_path}: timeout_seconds must be 1..3600")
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


def command_run(tool_id: str, raw_args: str) -> int:
    for entry, tool_dir, manifest in validated_tools():
        if manifest["id"] != tool_id:
            continue
        if entry.get("enabled") is not True:
            raise ToolConfigError(f"tool is disabled: {tool_id}")
        if manifest["kind"] == "service":
            raise ToolConfigError("services require a dedicated lifecycle runner")
        command = [*manifest["entrypoint"], *shlex.split(raw_args)]
        timeout = manifest["runtime"]["timeout_seconds"]
        allowed_env = {"PATH", "LANG", "LC_ALL", "TZ"}
        allowed_env.update(manifest["permissions"]["environment_names"])
        allowed_env.update(manifest["permissions"]["secret_env_names"])
        child_env = {key: value for key, value in os.environ.items() if key in allowed_env}
        completed = subprocess.run(
            command,
            cwd=tool_dir,
            env=child_env,
            timeout=timeout,
            check=False,
        )
        return completed.returncode
    raise ToolConfigError(f"unknown tool: {tool_id}")


def main() -> int:
    parser = argparse.ArgumentParser()
    subparsers = parser.add_subparsers(dest="command", required=True)
    subparsers.add_parser("list")
    subparsers.add_parser("check")
    run_parser = subparsers.add_parser("run")
    run_parser.add_argument("tool_id")
    run_parser.add_argument("--args", default="")
    args = parser.parse_args()
    try:
        if args.command == "list":
            return command_list()
        if args.command == "check":
            return command_check()
        return command_run(args.tool_id, args.args)
    except (ToolConfigError, subprocess.TimeoutExpired) as exc:
        print(f"tools: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
