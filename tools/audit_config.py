#!/usr/bin/env python3
"""Формирует проверяемый снимок состава конфигурации 1С в формате EDT."""

from __future__ import annotations

import argparse
import json
import re
import subprocess
import xml.etree.ElementTree as ET
from pathlib import Path


OBJECT_TYPES = {
    "Catalogs": "catalogs",
    "Documents": "documents",
    "Constants": "constants",
    "Enums": "enums",
    "CommonModules": "common_modules",
    "DataProcessors": "data_processors",
    "Reports": "reports",
    "Subsystems": "subsystems",
    "AccumulationRegisters": "accumulation_registers",
    "InformationRegisters": "information_registers",
    "Roles": "roles",
    "BusinessProcesses": "business_processes",
    "Tasks": "tasks",
}

SOURCE_PATTERN = re.compile(
    r"\b(Справочник|Документ|РегистрСведений|РегистрНакопления|"
    r"Перечисление|Константа)\.([A-Za-zА-Яа-яЁё0-9_]+)",
    re.IGNORECASE,
)


def local_name(tag: str) -> str:
    return tag.rsplit("}", 1)[-1]


def direct_child_text(root: ET.Element, name: str, default: str = "") -> str:
    for child in root:
        if local_name(child.tag) == name:
            return child.text or default
    return default


def read_xml(path: Path) -> ET.Element:
    return ET.parse(path).getroot()


def object_mdo_files(src: Path, directory: str) -> list[Path]:
    folder = src / directory
    if not folder.exists():
        return []
    return sorted(folder.glob("*/*.mdo"), key=lambda path: str(path).lower())


def object_name(path: Path) -> str:
    return direct_child_text(read_xml(path), "name", path.stem)


def query_sources(report_folder: Path) -> tuple[list[str], list[str]]:
    queries: list[str] = []
    sources: set[str] = set()
    for template in report_folder.rglob("*.dcs"):
        root = read_xml(template)
        for element in root.iter():
            if local_name(element.tag) == "query" and element.text:
                query = element.text
                queries.append(query)
                for object_type, name in SOURCE_PATTERN.findall(query):
                    sources.add(f"{object_type}.{name}")
    return queries, sorted(sources)


def relative_files(folder: Path, root: Path, pattern: str) -> list[str]:
    return sorted(path.relative_to(root).as_posix() for path in folder.rglob(pattern))


def git_commit_count(root: Path) -> int:
    result = subprocess.run(
        ["git", "rev-list", "--count", "HEAD"],
        cwd=root,
        check=True,
        capture_output=True,
        text=True,
        encoding="utf-8",
    )
    return int(result.stdout.strip())


def build_audit(root: Path) -> dict:
    src = root / "VKR_Startap" / "src"
    configuration_path = src / "Configuration" / "Configuration.mdo"
    configuration_name = direct_child_text(read_xml(configuration_path), "name")

    objects: dict[str, list[str]] = {}
    for directory, key in OBJECT_TYPES.items():
        objects[key] = [object_name(path) for path in object_mdo_files(src, directory)]

    hierarchical_catalogs = []
    for path in object_mdo_files(src, "Catalogs"):
        xml_root = read_xml(path)
        if direct_child_text(xml_root, "hierarchical").lower() == "true":
            hierarchical_catalogs.append(object_name(path))

    documents = []
    for path in object_mdo_files(src, "Documents"):
        folder = path.parent
        documents.append(
            {
                "name": object_name(path),
                "object_module": (folder / "ObjectModule.bsl").is_file(),
                "posting": direct_child_text(read_xml(path), "posting", "not_specified"),
            }
        )

    data_processors = []
    for path in object_mdo_files(src, "DataProcessors"):
        folder = path.parent
        data_processors.append(
            {
                "name": object_name(path),
                "bsl_files": relative_files(folder, root, "*.bsl"),
                "form_files": relative_files(folder, root, "*.form"),
            }
        )

    reports = []
    for path in object_mdo_files(src, "Reports"):
        folder = path.parent
        queries, sources = query_sources(folder)
        bsl_files = relative_files(folder, root, "*.bsl")
        mxl_files = relative_files(folder, root, "*.mxl")
        reports.append(
            {
                "name": object_name(path),
                "source_objects": sources,
                "source_object_count": len(sources),
                "complex_by_three_sources": len(sources) >= 3,
                "query_count": len(queries),
                "bsl_files": bsl_files,
                "mxl_templates": mxl_files,
                "custom_print_evidence": bool(bsl_files or mxl_files),
            }
        )

    roles = []
    for path in object_mdo_files(src, "Roles"):
        folder = path.parent
        roles.append(
            {
                "name": object_name(path),
                "rights_file": (folder / "Rights.rights").is_file(),
            }
        )

    return {
        "configuration_name": configuration_name,
        "source_root": src.relative_to(root).as_posix(),
        "git_commits_at_audit": git_commit_count(root),
        "object_counts": {key: len(names) for key, names in objects.items()},
        "objects": objects,
        "hierarchical_catalogs": hierarchical_catalogs,
        "hierarchical_catalog_count": len(hierarchical_catalogs),
        "documents": documents,
        "data_processors": data_processors,
        "reports": reports,
        "complex_report_count": sum(
            report["complex_by_three_sources"] for report in reports
        ),
        "roles": roles,
        "test_data_note": (
            "Количество записей проверяется в восстановленной базе DT; "
            "по исходникам EDT оно не определяется."
        ),
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, help="Путь к JSON-отчёту")
    args = parser.parse_args()

    root = Path(__file__).resolve().parents[1]
    audit = build_audit(root)
    text = json.dumps(audit, ensure_ascii=False, indent=2) + "\n"
    if args.output:
        output = args.output
        if not output.is_absolute():
            output = root / output
        output.parent.mkdir(parents=True, exist_ok=True)
        output.write_text(text, encoding="utf-8")
    else:
        print(text, end="")


if __name__ == "__main__":
    main()
