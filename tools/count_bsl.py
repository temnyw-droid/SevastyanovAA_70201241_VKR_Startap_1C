#!/usr/bin/env python3
"""Подсчитывает физические и логические строки собственного BSL-кода."""

from __future__ import annotations

import argparse
import json
from pathlib import Path


CONTROL_CHARACTERS = frozenset(";{}()[]")
MINIMUM_LOGICAL_LINES = 500


def classify_line(line: str) -> str:
    """Возвращает одну из категорий: blank, comment, directive, control, logical."""
    stripped = line.strip()
    if not stripped:
        return "blank"
    if stripped.startswith("//"):
        return "comment"
    if stripped.startswith("#"):
        return "directive"
    compact = "".join(stripped.split())
    if all(character in CONTROL_CHARACTERS for character in compact):
        return "control"
    return "logical"


def count_text(text: str) -> dict[str, int]:
    counters = {
        "physical": 0,
        "blank": 0,
        "comment": 0,
        "directive": 0,
        "control": 0,
        "logical": 0,
    }
    for line in text.splitlines():
        counters["physical"] += 1
        counters[classify_line(line)] += 1
    return counters


def load_exclusions(path: Path, root: Path) -> set[str]:
    if not path.exists():
        return set()
    exclusions = set()
    for line in path.read_text(encoding="utf-8-sig").splitlines():
        value = line.strip()
        if not value or value.startswith("#"):
            continue
        normalized = Path(value).as_posix().lstrip("./")
        exclusions.add(normalized)
    return exclusions


def collect_metrics(root: Path, exclusions_path: Path) -> dict:
    source_root = root / "VKR_Startap" / "src"
    exclusions = load_exclusions(exclusions_path, root)
    files = []
    totals = count_text("")
    excluded_files = []

    for path in sorted(source_root.rglob("*.bsl"), key=lambda item: str(item).lower()):
        relative = path.relative_to(root).as_posix()
        if relative in exclusions:
            excluded_files.append(relative)
            continue
        metrics = count_text(path.read_text(encoding="utf-8-sig"))
        metrics["file"] = relative
        files.append(metrics)
        for key in totals:
            totals[key] += metrics[key]

    totals["meets_500"] = totals["logical"] >= MINIMUM_LOGICAL_LINES
    return {
        "source_root": source_root.relative_to(root).as_posix(),
        "minimum_logical_lines": MINIMUM_LOGICAL_LINES,
        "totals": totals,
        "files": files,
        "excluded_files": excluded_files,
        "method": {
            "blank": "Строка без символов после удаления пробельных символов.",
            "comment": "Строка, первые непробельные символы которой — //.",
            "directive": "Строка, первый непробельный символ которой — #.",
            "control": "Строка, содержащая только символы ; { } ( ) [ ] и пробелы.",
            "logical": "Все остальные строки, включая объявления, ветвления, запросы и концы блоков.",
            "generated": (
                "Автоматически созданные файлы исключаются только после ручной проверки "
                "и явного перечисления в tools/code-count-exclusions.txt."
            ),
        },
    }


def render_markdown(metrics: dict) -> str:
    totals = metrics["totals"]
    lines = [
        "# Объём собственного программного кода BSL",
        "",
        "Подсчёт выполняется из корня репозитория командой:",
        "",
        "```bash",
        "python3 tools/count_bsl.py --json docs/code-metrics.json --markdown docs/code-metrics.md",
        "```",
        "",
        "## Итог",
        "",
        "| Показатель | Строк |",
        "|---|---:|",
        f"| Физические строки | {totals['physical']} |",
        f"| Пустые | {totals['blank']} |",
        f"| Комментарии | {totals['comment']} |",
        f"| Директивы препроцессора | {totals['directive']} |",
        f"| Только управляющие символы | {totals['control']} |",
        f"| **Логические строки** | **{totals['logical']}** |",
        "",
        f"Минимум по заданию: {metrics['minimum_logical_lines']}.",
        f"Требование выполнено: {'да' if totals['meets_500'] else 'нет'}.",
        "",
        "## Правило подсчёта",
        "",
    ]
    for key in ("blank", "comment", "directive", "control", "logical", "generated"):
        lines.append(f"- **{key}**: {metrics['method'][key]}")
    lines.extend(
        [
            "",
            "Правило является явным и воспроизводимым критерием аудита. Строки запросов, "
            "объявления процедур, ветвления и завершения блоков учитываются как логические, "
            "поскольку содержат исполняемую или структурную конструкцию языка. Автоматически "
            "созданный платформой код не включается после ручного подтверждения и занесения "
            "файла в список исключений.",
            "",
            "## Расшифровка по файлам",
            "",
            "| Файл | Физические | Пустые | Комментарии | Директивы | Управляющие | Логические |",
            "|---|---:|---:|---:|---:|---:|---:|",
        ]
    )
    for item in metrics["files"]:
        lines.append(
            f"| `{item['file']}` | {item['physical']} | {item['blank']} | "
            f"{item['comment']} | {item['directive']} | {item['control']} | {item['logical']} |"
        )
    lines.extend(
        [
            "",
            "## Исключённые файлы",
            "",
        ]
    )
    if metrics["excluded_files"]:
        lines.extend(f"- `{path}`" for path in metrics["excluded_files"])
    else:
        lines.append("Исключений нет; весь найденный BSL-код прошёл подсчёт.")
    lines.append("")
    return "\n".join(lines)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--json", type=Path, help="Путь к JSON-отчёту")
    parser.add_argument("--markdown", type=Path, help="Путь к Markdown-отчёту")
    parser.add_argument(
        "--exclusions",
        type=Path,
        default=Path("tools/code-count-exclusions.txt"),
        help="Список вручную подтверждённых автоматически созданных файлов",
    )
    args = parser.parse_args()

    root = Path(__file__).resolve().parents[1]
    exclusions_path = args.exclusions
    if not exclusions_path.is_absolute():
        exclusions_path = root / exclusions_path
    metrics = collect_metrics(root, exclusions_path)

    json_text = json.dumps(metrics, ensure_ascii=False, indent=2) + "\n"
    markdown_text = render_markdown(metrics)

    if args.json:
        output = args.json if args.json.is_absolute() else root / args.json
        output.parent.mkdir(parents=True, exist_ok=True)
        output.write_text(json_text, encoding="utf-8")
    if args.markdown:
        output = args.markdown if args.markdown.is_absolute() else root / args.markdown
        output.parent.mkdir(parents=True, exist_ok=True)
        output.write_text(markdown_text, encoding="utf-8")
    if not args.json and not args.markdown:
        print(json_text, end="")
    else:
        totals = metrics["totals"]
        print(
            f"Физических: {totals['physical']}; логических: {totals['logical']}; "
            f"минимум 500 выполнен: {'да' if totals['meets_500'] else 'нет'}"
        )


if __name__ == "__main__":
    main()
