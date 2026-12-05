from __future__ import annotations

# Refresh periodically from the GitHub Dependabot options reference.
SEMVER_SUPPORTED = frozenset('apm bun bundler cargo composer conda deno dotnet-sdk elm gomod gradle julia maven mix npm nuget pip pub rust-toolchain sbt swift uv'.split())
SEMVER_UNSUPPORTED = frozenset('bazel devcontainers docker docker-compose github-actions gitsubmodule helm nix opentofu pre-commit terraform vcpkg'.split())
ECOSYSTEMS = SEMVER_SUPPORTED | SEMVER_UNSUPPORTED
DEPENDENCY_TYPE_ECOSYSTEMS = frozenset('bundler composer maven mix npm pip'.split())
ROOT_ECOSYSTEMS = frozenset(('devcontainers', 'github-actions'))
PLACEHOLDER_KINDS = {
    'prefix': ('solo', 'grouped', 'multi'), 'package_manager': ('solo', 'grouped'),
    'directory': ('solo', 'grouped'), 'target_branch': ('solo', 'grouped', 'multi'),
    'dependency': ('solo',), 'version': ('solo',), 'group_name': ('grouped', 'multi'),
    'name': ('solo', 'grouped', 'multi'),
}
