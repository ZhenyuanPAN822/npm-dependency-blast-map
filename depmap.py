from __future__ import annotations

import argparse
import json
from collections import defaultdict, deque
from dataclasses import dataclass, asdict
from pathlib import Path
from typing import Any, Iterable


@dataclass
class Node:
    id: str
    name: str
    version: str
    depth: int
    dev: bool
    optional: bool
    has_install_script: bool
    license: str
    resolved: str


@dataclass
class Edge:
    source: str
    target: str
    requested: str


@dataclass
class Finding:
    severity: str
    category: str
    title: str
    location: str
    confidence: str
    explanation: str
    recommended_fix: str
    false_positive_note: str


def load_json(path: Path) -> dict[str, Any]:
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except FileNotFoundError as exc:
        raise ValueError(f"Missing required file: {path}") from exc
    except json.JSONDecodeError as exc:
        raise ValueError(f"Malformed JSON in {path}: line {exc.lineno}, column {exc.colno}") from exc


def package_name_from_path(path: str, meta: dict[str, Any]) -> str:
    if path == "":
        return meta.get("name") or "(root)"
    parts = path.replace("\\", "/").split("/")
    if "node_modules" not in parts:
        return meta.get("name") or path
    idx = len(parts) - 1
    if parts[idx - 1] == "node_modules":
        return parts[idx]
    if len(parts) >= 2 and parts[idx - 2] == "node_modules" and parts[idx - 1].startswith("@"):
        return f"{parts[idx - 1]}/{parts[idx]}"
    return meta.get("name") or parts[-1]


def depth_from_path(path: str) -> int:
    if not path:
        return 0
    return path.replace("\\", "/").count("node_modules")


def candidate_paths(package_path: str, dep_name: str) -> Iterable[str]:
    parts = package_path.replace("\\", "/").split("/") if package_path else []
    search_roots = []
    while parts:
        search_roots.append("/".join(parts))
        if "node_modules" in parts:
            last_nm = len(parts) - 1 - parts[::-1].index("node_modules")
            parts = parts[:last_nm]
        else:
            break
    search_roots.append("")
    for root in search_roots:
        yield f"{root}/node_modules/{dep_name}".strip("/")


def resolve_dependency(packages: dict[str, Any], package_path: str, dep_name: str) -> str | None:
    for candidate in candidate_paths(package_path, dep_name):
        if candidate in packages:
            return candidate
    return None


def classify_root_deps(package_json: dict[str, Any]) -> dict[str, str]:
    scopes: dict[str, str] = {}
    for field, label in (
        ("dependencies", "prod"),
        ("devDependencies", "dev"),
        ("optionalDependencies", "optional"),
        ("peerDependencies", "peer"),
    ):
        for name in package_json.get(field, {}) or {}:
            scopes[name] = label
    return scopes


def build_graph(lock: dict[str, Any], package_json: dict[str, Any]) -> tuple[dict[str, Node], list[Edge], dict[str, str]]:
    packages = lock.get("packages")
    if not isinstance(packages, dict):
        raise ValueError("package-lock.json must contain a top-level packages object from npm lockfile v2/v3.")
    root_scopes = classify_root_deps(package_json)

    nodes: dict[str, Node] = {}
    for path, meta in packages.items():
        if path == "":
            continue
        name = package_name_from_path(path, meta)
        nodes[path] = Node(
            id=path,
            name=name,
            version=str(meta.get("version", "unknown")),
            depth=depth_from_path(path),
            dev=bool(meta.get("dev", False)),
            optional=bool(meta.get("optional", False)),
            has_install_script=bool(meta.get("hasInstallScript", False)),
            license=str(meta.get("license", "unknown")),
            resolved=str(meta.get("resolved", "")),
        )

    edges: list[Edge] = []
    for path, meta in packages.items():
        if path == "":
            source = "(root)"
        elif path not in nodes:
            continue
        else:
            source = path
        for dep_name, requested in (meta.get("dependencies", {}) or {}).items():
            target = resolve_dependency(packages, path, dep_name)
            if target and target in nodes:
                edges.append(Edge(source=source, target=target, requested=str(requested)))

    existing_root_targets = {edge.target for edge in edges if edge.source == "(root)"}
    for dep_name in root_scopes:
        target = resolve_dependency(packages, "", dep_name)
        if target and target in nodes and target not in existing_root_targets:
            requested = ""
            for field in ("dependencies", "devDependencies", "optionalDependencies", "peerDependencies"):
                requested = str((package_json.get(field, {}) or {}).get(dep_name, requested))
            edges.append(Edge(source="(root)", target=target, requested=requested))

    return nodes, edges, root_scopes


def adjacency(edges: list[Edge]) -> tuple[dict[str, list[str]], dict[str, list[str]]]:
    out: dict[str, list[str]] = defaultdict(list)
    incoming: dict[str, list[str]] = defaultdict(list)
    for edge in edges:
        out[edge.source].append(edge.target)
        incoming[edge.target].append(edge.source)
    return out, incoming


def shortest_paths_from_roots(edges: list[Edge], root_scopes: dict[str, str]) -> dict[str, list[list[str]]]:
    out, _ = adjacency(edges)
    direct_targets = []
    for edge in edges:
        if edge.source == "(root)":
            direct_targets.append(edge.target)
    paths: dict[str, list[list[str]]] = defaultdict(list)
    queue = deque([[target] for target in direct_targets])
    while queue:
        path = queue.popleft()
        node = path[-1]
        if len(paths[node]) < 5:
            paths[node].append(path)
        if len(path) >= 7:
            continue
        for child in out.get(node, []):
            if child not in path:
                queue.append(path + [child])
    return dict(paths)


def transitive_descendant_count(node_id: str, out: dict[str, list[str]]) -> int:
    seen: set[str] = set()
    queue = deque(out.get(node_id, []))
    while queue:
        node = queue.popleft()
        if node in seen:
            continue
        seen.add(node)
        queue.extend(out.get(node, []))
    return len(seen)


def analyze(target: str) -> dict[str, Any]:
    root = Path(target).resolve()
    package_json_path = root / "package.json"
    lock_path = root / "package-lock.json"
    package_json = load_json(package_json_path)
    lock = load_json(lock_path)
    nodes, edges, root_scopes = build_graph(lock, package_json)
    out, incoming = adjacency(edges)
    paths = shortest_paths_from_roots(edges, root_scopes)

    name_versions: dict[str, set[str]] = defaultdict(set)
    name_nodes: dict[str, list[str]] = defaultdict(list)
    for node in nodes.values():
        name_versions[node.name].add(node.version)
        name_nodes[node.name].append(node.id)

    findings: list[Finding] = []

    def add(severity: str, category: str, title: str, location: str, confidence: str, explanation: str, fix: str, fp: str) -> None:
        findings.append(Finding(severity, category, title, location, confidence, explanation, fix, fp))

    for node in nodes.values():
        fan_in = len(incoming.get(node.id, []))
        descendants = transitive_descendant_count(node.id, out)
        path_examples = paths.get(node.id, [])
        path_text = " ; ".join(" -> ".join(p) for p in path_examples[:2]) or node.id
        if node.has_install_script:
            add(
                "high" if fan_in > 1 or node.depth > 1 else "medium",
                "install-script",
                f"{node.name} runs install scripts",
                node.id,
                "HIGH" if node.depth > 1 else "MEDIUM",
                f"{node.name}@{node.version} hasInstallScript=true. Example path: {path_text}. Install scripts execute during npm install and increase supply-chain blast radius.",
                "Review the package, pin/upgrade the parent dependency, or run install in a restricted environment. If possible, replace the parent that introduces it.",
                "Some native packages legitimately need install scripts; verify package purpose before removing it.",
            )
        if fan_in >= 3:
            add(
                "medium",
                "hotspot",
                f"{node.name} is shared by {fan_in} parents",
                node.id,
                "MEDIUM",
                f"{node.name}@{node.version} is depended on by {fan_in} packages and reaches {descendants} descendants. A problem here can affect several dependency paths.",
                "Prioritize this package during audits and upgrades because it sits on multiple paths.",
                "High fan-in is not automatically bad; it is a prioritization signal.",
            )

    for name, versions in sorted(name_versions.items()):
        if len(versions) > 1:
            locations = ", ".join(f"{nodes[node_id].id}@{nodes[node_id].version}" for node_id in name_nodes[name])
            add(
                "medium",
                "duplicate-version",
                f"{name} appears in {len(versions)} versions",
                locations,
                "HIGH",
                f"Multiple versions of {name} increase bundle and audit surface: {', '.join(sorted(versions))}.",
                "Check whether parent dependencies can be upgraded to converge on one version.",
                "Duplicate versions can be normal when parents require incompatible ranges.",
            )

    root_dep_names = set(root_scopes)
    resolved_direct = {nodes[edge.target].name for edge in edges if edge.source == "(root)" and edge.target in nodes}
    missing_direct = sorted(root_dep_names - resolved_direct)
    for name in missing_direct:
        add(
            "low",
            "manifest-lock-mismatch",
            f"{name} is declared but not resolved in lockfile",
            "package.json",
            "MEDIUM",
            f"{name} appears in package.json but no matching package path was resolved from package-lock.json.",
            "Run npm install or npm ci and verify the lockfile is current.",
            "May be a workspace, peer dependency, optional dependency, or lockfile format edge case.",
        )

    severity_score = {"high": 25, "medium": 10, "low": 3}
    risk_score = min(100, sum(severity_score.get(f.severity, 1) for f in findings))
    if risk_score >= 70:
        classification = "HIGH_DEPENDENCY_BLAST_RADIUS"
    elif risk_score >= 35:
        classification = "REVIEW_DEPENDENCY_GRAPH"
    elif risk_score > 0:
        classification = "LOW_TO_MODERATE_DEPENDENCY_RISK"
    else:
        classification = "NO_OBVIOUS_GRAPH_RISK"

    hotspots = []
    for node in nodes.values():
        fan_in = len(incoming.get(node.id, []))
        descendants = transitive_descendant_count(node.id, out)
        score = fan_in * 3 + descendants + (8 if node.has_install_script else 0) + (4 if len(name_versions[node.name]) > 1 else 0)
        hotspots.append({
            "id": node.id,
            "name": node.name,
            "version": node.version,
            "fan_in": fan_in,
            "descendants": descendants,
            "depth": node.depth,
            "has_install_script": node.has_install_script,
            "score": score,
            "paths": paths.get(node.id, [])[:3],
        })
    hotspots.sort(key=lambda item: item["score"], reverse=True)

    return {
        "target": str(root),
        "package": package_json.get("name", root.name),
        "node_count": len(nodes),
        "edge_count": len(edges),
        "direct_dependency_count": len(root_dep_names),
        "finding_count": len(findings),
        "risk_score": risk_score,
        "classification": classification,
        "duplicate_groups": {name: sorted(versions) for name, versions in name_versions.items() if len(versions) > 1},
        "hotspots": hotspots[:12],
        "nodes": [asdict(node) for node in nodes.values()],
        "edges": [asdict(edge) for edge in edges],
        "findings": [asdict(finding) for finding in findings],
    }


def to_markdown(report: dict[str, Any]) -> str:
    lines = [
        "# NPM Dependency Blast Map Report",
        "",
        f"- Target: `{report['target']}`",
        f"- Package: `{report['package']}`",
        f"- Nodes: {report['node_count']}",
        f"- Edges: {report['edge_count']}",
        f"- Direct dependencies: {report['direct_dependency_count']}",
        f"- Findings: {report['finding_count']}",
        f"- Risk score: {report['risk_score']}/100",
        f"- Classification: {report['classification']}",
        "",
        "## Hotspots",
        "",
    ]
    for hotspot in report["hotspots"][:8]:
        paths = "; ".join(" -> ".join(path) for path in hotspot["paths"]) or "no root path"
        lines.extend([
            f"### {hotspot['name']}@{hotspot['version']}",
            "",
            f"- Location: `{hotspot['id']}`",
            f"- Score: {hotspot['score']}",
            f"- Fan-in: {hotspot['fan_in']}",
            f"- Descendants: {hotspot['descendants']}",
            f"- Install script: {hotspot['has_install_script']}",
            f"- Example paths: {paths}",
            "",
        ])
    lines.extend(["## Findings", ""])
    if not report["findings"]:
        lines.append("No obvious graph-level dependency issues were found by the current rules.")
    for finding in report["findings"]:
        lines.extend([
            f"### [{finding['severity'].upper()}] {finding['title']}",
            "",
            f"- Category: {finding['category']}",
            f"- Location: `{finding['location']}`",
            f"- Confidence: {finding['confidence']}",
            f"- Explanation: {finding['explanation']}",
            f"- Recommended fix: {finding['recommended_fix']}",
            f"- False-positive note: {finding['false_positive_note']}",
            "",
        ])
    return "\n".join(lines)


def main(argv: Iterable[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Build an npm lockfile dependency blast-radius map.")
    parser.add_argument("target", help="Directory containing package.json and package-lock.json.")
    parser.add_argument("--json", action="store_true", help="Print JSON instead of Markdown.")
    args = parser.parse_args(list(argv) if argv is not None else None)
    try:
        report = analyze(args.target)
    except ValueError as exc:
        print(str(exc))
        return 2
    print(json.dumps(report, indent=2, ensure_ascii=False) if args.json else to_markdown(report))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
