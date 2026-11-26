"""Filesystem tools: read, write, edit, list, search, metadata, manage, archive."""

from __future__ import annotations

import hashlib
import os
import re
import shutil
import tarfile
import zipfile
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from termux_agent.tools.base import Tool, ToolContext


def _human_size(num_bytes: int) -> str:
    size = float(num_bytes)
    for unit in ("B", "KB", "MB", "GB", "TB"):
        if size < 1024 or unit == "TB":
            return f"{size:.1f} {unit}" if unit != "B" else f"{int(size)} B"
        size /= 1024
    return f"{num_bytes} B"


def _read_file(args: dict[str, Any], ctx: ToolContext) -> str:
    path_str = str(args.get("path", "")).strip()
    if not path_str:
        return "Ошибка: параметр `path` обязателен."
    path = ctx.security.check_path(path_str, ctx.workspace)
    if not path.is_file():
        return f"Файл не найден: {path}"
    start_line = max(1, int(args.get("start_line") or 1))
    end_line = int(args.get("end_line") or 0)
    text = path.read_text(encoding="utf-8", errors="replace")
    lines = text.splitlines()
    if end_line <= 0:
        end_line = min(len(lines), start_line + 299)
    selected = lines[start_line - 1 : end_line]
    numbered = [f"{idx}: {line}" for idx, line in enumerate(selected, start=start_line)]
    header = f"Файл: {path} (строки {start_line}-{min(end_line, len(lines))} из {len(lines)})\n"
    return header + "\n".join(numbered)


def _write_file(args: dict[str, Any], ctx: ToolContext) -> str:
    path_str = str(args.get("path", "")).strip()
    content = str(args.get("content", ""))
    append = bool(args.get("append", False))
    if not path_str:
        return "Ошибка: параметр `path` обязателен."
    path = ctx.security.check_path(path_str, ctx.workspace)
    path.parent.mkdir(parents=True, exist_ok=True)
    mode = "a" if append else "w"
    with path.open(mode, encoding="utf-8") as fh:
        fh.write(content)
    action = "Дописано в файл" if append else "Записано в файл"
    return f"{action}: {path} ({_human_size(len(content.encode('utf-8')))})"


def _edit_file(args: dict[str, Any], ctx: ToolContext) -> str:
    path_str = str(args.get("path", "")).strip()
    old_text = str(args.get("old_text", ""))
    new_text = str(args.get("new_text", ""))
    replace_all = bool(args.get("replace_all", False))
    if not path_str or not old_text:
        return "Ошибка: параметры `path` и `old_text` обязательны."
    path = ctx.security.check_path(path_str, ctx.workspace)
    if not path.is_file():
        return f"Файл не найден: {path}"
    content = path.read_text(encoding="utf-8")
    count = content.count(old_text)
    if count == 0:
        return f"Фрагмент `old_text` не найден в {path}."
    updated = content.replace(old_text, new_text) if replace_all else content.replace(old_text, new_text, 1)
    path.write_text(updated, encoding="utf-8")
    replaced = count if replace_all else 1
    return f"Обновлён файл {path}: выполнено замен — {replaced}."


def _list_dir(args: dict[str, Any], ctx: ToolContext) -> str:
    path_str = str(args.get("path") or ".").strip()
    show_hidden = bool(args.get("show_hidden", False))
    max_entries = max(1, min(int(args.get("max_entries") or 100), 500))
    path = ctx.security.check_path(path_str, ctx.workspace)
    if not path.exists():
        return f"Путь не найден: {path}"
    if not path.is_dir():
        return f"Это не директория: {path}"

    entries = sorted(path.iterdir(), key=lambda p: (not p.is_dir(), p.name.lower()))
    lines = [f"Содержимое {path}:"]
    shown = 0
    for item in entries:
        if not show_hidden and item.name.startswith("."):
            continue
        if shown >= max_entries:
            lines.append(f"... и ещё {len(entries) - shown} элементов")
            break
        if item.is_dir():
            lines.append(f"  [DIR]  {item.name}/")
        else:
            try:
                sz = _human_size(item.stat().st_size)
            except OSError:
                sz = "?"
            lines.append(f"  [FILE] {item.name} ({sz})")
        shown += 1
    if shown == 0:
        lines.append("  (пусто)")
    return "\n".join(lines)


def _search_files(args: dict[str, Any], ctx: ToolContext) -> str:
    root_str = str(args.get("path") or ".").strip()
    name_glob = str(args.get("glob") or "*").strip()
    text_query = str(args.get("text") or "").strip()
    max_results = max(1, min(int(args.get("max_results") or 50), 200))

    root = ctx.security.check_path(root_str, ctx.workspace)
    if not root.is_dir():
        return f"Директория не найдена: {root}"

    rx = re.compile(text_query, re.IGNORECASE) if text_query else None
    results: list[str] = []
    skip_dirs = {".git", "__pycache__", "node_modules", ".venv", "venv"}

    for dirpath, dirnames, filenames in os.walk(root):
        dirnames[:] = [d for d in dirnames if d not in skip_dirs]
        for fname in filenames:
            fpath = Path(dirpath) / fname
            if name_glob != "*" and not fpath.match(name_glob):
                continue
            rel = fpath.relative_to(root)
            if rx is None:
                results.append(str(rel))
            else:
                try:
                    if fpath.stat().st_size > 2 * 1024 * 1024:
                        continue
                    data = fpath.read_text(encoding="utf-8", errors="ignore")
                except OSError:
                    continue
                for lineno, line in enumerate(data.splitlines(), start=1):
                    if rx.search(line):
                        results.append(f"{rel}:{lineno}: {line.strip()[:160]}")
                        if len(results) >= max_results:
                            break
            if len(results) >= max_results:
                break
        if len(results) >= max_results:
            break

    if not results:
        return f"Совпадений в {root} не найдено."
    return "\n".join(results)


def _file_info(args: dict[str, Any], ctx: ToolContext) -> str:
    path_str = str(args.get("path", "")).strip()
    if not path_str:
        return "Ошибка: параметр `path` обязателен."
    path = ctx.security.check_path(path_str, ctx.workspace)
    if not path.exists():
        return f"Путь не найден: {path}"
    st = path.stat()
    mtime = datetime.fromtimestamp(st.st_mtime, tz=timezone.utc).isoformat(timespec="seconds")
    kind = "directory" if path.is_dir() else "file"
    lines = [
        f"Путь: {path}",
        f"Тип: {kind}",
        f"Размер: {_human_size(st.st_size)} ({st.st_size} B)",
        f"Изменён (UTC): {mtime}",
    ]
    if path.is_file() and st.st_size <= 50 * 1024 * 1024:
        sha256 = hashlib.sha256()
        md5 = hashlib.md5()
        with path.open("rb") as fh:
            for chunk in iter(lambda: fh.read(65536), b""):
                sha256.update(chunk)
                md5.update(chunk)
        lines.append(f"SHA256: {sha256.hexdigest()}")
        lines.append(f"MD5: {md5.hexdigest()}")
    return "\n".join(lines)


async def _manage_file(args: dict[str, Any], ctx: ToolContext) -> str:
    action = str(args.get("action", "")).strip().lower()
    src_str = str(args.get("source", "")).strip()
    dst_str = str(args.get("destination", "")).strip()
    if action not in ("copy", "move", "delete") or not src_str:
        return "Ошибка: укажите `action` (`copy` | `move` | `delete`) и `source`."

    src = ctx.security.check_path(src_str, ctx.workspace)
    if not src.exists():
        return f"Исходный путь не найден: {src}"

    if action == "delete":
        approved = await ctx.request_confirmation("delete", f"Удалить `{src}`")
        if not approved:
            return f"Удаление `{src}` отклонено политикой безопасности или пользователем."
        if src.is_dir():
            shutil.rmtree(src)
        else:
            src.unlink()
        return f"Удалено: {src}"

    if not dst_str:
        return f"Ошибка: для операции `{action}` требуется параметр `destination`."
    dst = ctx.security.check_path(dst_str, ctx.workspace)
    dst.parent.mkdir(parents=True, exist_ok=True)

    if action == "copy":
        if src.is_dir():
            shutil.copytree(src, dst, dirs_exist_ok=True)
        else:
            shutil.copy2(src, dst)
        return f"Скопировано: {src} -> {dst}"

    shutil.move(str(src), str(dst))
    return f"Перемещено: {src} -> {dst}"


def _archive_files(args: dict[str, Any], ctx: ToolContext) -> str:
    action = str(args.get("action", "")).strip().lower()
    archive_str = str(args.get("archive_path", "")).strip()
    target_str = str(args.get("target_path", "")).strip()
    if action not in ("create", "extract") or not archive_str or not target_str:
        return "Ошибка: укажите `action` (`create`|`extract`), `archive_path` и `target_path`."

    archive_path = ctx.security.check_path(archive_str, ctx.workspace)
    target_path = ctx.security.check_path(target_str, ctx.workspace)
    lower_name = archive_path.name.lower()

    if action == "create":
        if not target_path.exists():
            return f"Источник не найден: {target_path}"
        archive_path.parent.mkdir(parents=True, exist_ok=True)
        if lower_name.endswith(".zip"):
            with zipfile.ZipFile(archive_path, "w", compression=zipfile.ZIP_DEFLATED) as zf:
                if target_path.is_dir():
                    for f in target_path.rglob("*"):
                        if f.is_file():
                            zf.write(f, f.relative_to(target_path.parent))
                else:
                    zf.write(target_path, target_path.name)
            return f"Создан ZIP-архив: {archive_path}"
        if lower_name.endswith((".tar.gz", ".tgz")):
            with tarfile.open(archive_path, "w:gz") as tf:
                tf.add(target_path, arcname=target_path.name)
            return f"Создан TAR.GZ-архив: {archive_path}"
        return "Поддерживаются форматы `.zip` и `.tar.gz` / `.tgz`."

    if not archive_path.is_file():
        return f"Архив не найден: {archive_path}"
    target_path.mkdir(parents=True, exist_ok=True)
    if lower_name.endswith(".zip"):
        with zipfile.ZipFile(archive_path, "r") as zf:
            for member in zf.namelist():
                resolved_member = (target_path / member).resolve()
                resolved_member.relative_to(target_path.resolve())
            zf.extractall(target_path)
        return f"Распаковано в {target_path}"
    if lower_name.endswith((".tar.gz", ".tgz", ".tar")):
        with tarfile.open(archive_path, "r:*") as tf:
            tf.extractall(target_path, filter="data")
        return f"Распаковано в {target_path}"
    return "Поддерживаются форматы `.zip`, `.tar.gz`, `.tgz`, `.tar`."


def build_filesystem_tools() -> list[Tool]:
    return [
        Tool(
            name="read_file",
            category="filesystem",
            description="Прочитать текстовый файл с нумерацией строк (поддерживает диапазон start_line..end_line).",
            parameters={
                "type": "object",
                "properties": {
                    "path": {"type": "string", "description": "Путь к файлу"},
                    "start_line": {"type": "integer", "description": "Начальная строка (с 1)"},
                    "end_line": {"type": "integer", "description": "Конечная строка (включительно)"},
                },
                "required": ["path"],
            },
            handler=_read_file,
        ),
        Tool(
            name="write_file",
            category="filesystem",
            description="Создать, перезаписать или дописать текстовый файл.",
            parameters={
                "type": "object",
                "properties": {
                    "path": {"type": "string", "description": "Путь к файлу"},
                    "content": {"type": "string", "description": "Содержимое файла"},
                    "append": {"type": "boolean", "description": "Дописать в конец вместо перезаписи"},
                },
                "required": ["path", "content"],
            },
            handler=_write_file,
        ),
        Tool(
            name="edit_file",
            category="filesystem",
            description="Точечно заменить фрагмент текста `old_text` на `new_text` в файле.",
            parameters={
                "type": "object",
                "properties": {
                    "path": {"type": "string", "description": "Путь к файлу"},
                    "old_text": {"type": "string", "description": "Точный исходный фрагмент"},
                    "new_text": {"type": "string", "description": "Новый фрагмент"},
                    "replace_all": {"type": "boolean", "description": "Заменить все вхождения"},
                },
                "required": ["path", "old_text", "new_text"],
            },
            handler=_edit_file,
        ),
        Tool(
            name="list_dir",
            category="filesystem",
            description="Показать список файлов и папок в директории.",
            parameters={
                "type": "object",
                "properties": {
                    "path": {"type": "string", "description": "Директория (по умолчанию текущая)"},
                    "show_hidden": {"type": "boolean", "description": "Показывать скрытые файлы"},
                    "max_entries": {"type": "integer", "description": "Максимум элементов"},
                },
            },
            handler=_list_dir,
        ),
        Tool(
            name="search_files",
            category="filesystem",
            description="Найти файлы по шаблону имени (`glob`) и/или по регулярному выражению в содержимом (`text`).",
            parameters={
                "type": "object",
                "properties": {
                    "path": {"type": "string", "description": "Корневая директория поиска"},
                    "glob": {"type": "string", "description": "Шаблон имени, например *.py"},
                    "text": {"type": "string", "description": "Регулярное выражение для поиска внутри файлов"},
                    "max_results": {"type": "integer", "description": "Максимум результатов"},
                },
            },
            handler=_search_files,
        ),
        Tool(
            name="file_info",
            category="filesystem",
            description="Получить метаданные файла или директории: размер, дату изменения, SHA256 и MD5.",
            parameters={
                "type": "object",
                "properties": {
                    "path": {"type": "string", "description": "Путь к файлу или папке"},
                },
                "required": ["path"],
            },
            handler=_file_info,
        ),
        Tool(
            name="manage_file",
            category="filesystem",
            description="Копировать (`copy`), переместить (`move`) или удалить (`delete`) файл/папку.",
            parameters={
                "type": "object",
                "properties": {
                    "action": {"type": "string", "enum": ["copy", "move", "delete"]},
                    "source": {"type": "string", "description": "Исходный путь"},
                    "destination": {"type": "string", "description": "Целевой путь (для copy/move)"},
                },
                "required": ["action", "source"],
            },
            handler=_manage_file,
        ),
        Tool(
            name="archive_files",
            category="filesystem",
            description="Создать (`create`) или распаковать (`extract`) архив ZIP / TAR.GZ.",
            parameters={
                "type": "object",
                "properties": {
                    "action": {"type": "string", "enum": ["create", "extract"]},
                    "archive_path": {"type": "string", "description": "Путь к архиву (.zip / .tar.gz)"},
                    "target_path": {"type": "string", "description": "Исходный файл/папка (create) или папка назначения (extract)"},
                },
                "required": ["action", "archive_path", "target_path"],
            },
            handler=_archive_files,
        ),
    ]
