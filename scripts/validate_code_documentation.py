"""
Validates file-level and function-level documentation coverage across Lucid.
Uses Python AST parsing for .py files and syntax-aware checks for TS/JS/CSS/SQL/SH/PS1/YAML/INI files.
"""

from __future__ import annotations

import argparse
import ast
import json
import re
import subprocess
import sys
from collections import Counter
from pathlib import Path
from typing import Any, Dict, List, Tuple

REPO_ROOT = Path(__file__).resolve().parent.parent
CATALOG_PATH = REPO_ROOT / "docs" / "CODEBASE_FILE_CATALOG.md"

TS_JS_EXTS = {".ts", ".tsx", ".js", ".jsx", ".mjs", ".cjs"}
OTHER_COMMENTABLE_EXTS = {".css", ".scss", ".sql", ".sh", ".ps1", ".yml", ".yaml", ".toml", ".ini"}
EXCLUDED_EXTS = {
    ".png", ".jpg", ".jpeg", ".ico", ".svg", ".pdf", ".xlsx", ".zip", ".gz",
    ".aux", ".lot", ".out", ".toc", ".log", ".nav", ".snm", ".pyc", ".mmd",
    ".tex", ".bib", ".mako", ".html", ".txt", ".npmrc",
}
NON_COMMENTABLE_JSON_EXTS = {".json"}
MARKDOWN_EXTS = {".md"}
SKIP_PREFIXES = ("node_modules/", ".next/", ".venv/", "venv/", "__pycache__/", ".git/")

MEANINGLESS_PATTERNS = (
    r"^this function is a function",
    r"^todo\b",
    r"^tbd\b",
    r"^fixme\b",
    r"^\.\.\.$",
)


def _git_tracked_files() -> List[str]:
    """Returns the sorted list of Git-tracked file paths relative to repo root."""
    out = subprocess.check_output(["git", "ls-files"], cwd=REPO_ROOT, text=True)
    return [line.strip() for line in out.splitlines() if line.strip()]


def _is_meaningful_doc(text: str) -> bool:
    """Checks that a comment or docstring contains real explanation rather than a placeholder."""
    cleaned = re.sub(r"[\s/*#\-]+", " ", text).strip()
    if len(cleaned) < 10:
        return False
    low = cleaned.lower()
    for pat in MEANINGLESS_PATTERNS:
        if re.match(pat, low):
            return False
    return True


def _check_python_file(path: Path, rel: str) -> Dict[str, Any]:
    """Inspects a Python file using AST to verify module and function/method docstrings."""
    src = path.read_text(encoding="utf-8", errors="ignore")
    tree = ast.parse(src, filename=rel)
    mod_doc = ast.get_docstring(tree) or ""
    has_header = _is_meaningful_doc(mod_doc)

    # Fallback: accept non-empty file-purpose leading comments on tiny __init__.py if truly empty
    if not has_header and not src.strip():
        has_header = True

    documented_funcs: List[str] = []
    undocumented_funcs: List[Dict[str, Any]] = []

    def _visit(nodes: List[ast.stmt], prefix: str = "") -> None:
        """Walks statements recursively to collect functions, methods, and nested helpers."""
        for node in nodes:
            if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
                fqname = f"{prefix}{node.name}"
                doc = ast.get_docstring(node) or ""
                if _is_meaningful_doc(doc):
                    documented_funcs.append(fqname)
                else:
                    undocumented_funcs.append({"name": fqname, "line": node.lineno})
                _visit(node.body, prefix=f"{fqname}.")
            elif isinstance(node, ast.ClassDef):
                fqname = f"{prefix}{node.name}"
                doc = ast.get_docstring(node) or ""
                if _is_meaningful_doc(doc):
                    documented_funcs.append(fqname)
                else:
                    undocumented_funcs.append({"name": fqname, "line": node.lineno})
                _visit(node.body, prefix=f"{fqname}.")

    _visit(tree.body)
    return {
        "path": rel,
        "language": "python",
        "has_file_doc": has_header,
        "documented_functions": len(documented_funcs),
        "undocumented_functions": undocumented_funcs,
        "total_functions": len(documented_funcs) + len(undocumented_funcs),
    }


def _strip_leading_directives(lines: List[str]) -> int:
    """Finds the first non-blank line after optional 'use client' / shebang directives."""
    idx = 0
    while idx < len(lines):
        s = lines[idx].strip()
        if not s or s in ("'use client';", '"use client";', "'use server';", '"use server";') or s.startswith("#!"):
            idx += 1
            continue
        break
    return idx


def _has_ts_file_doc(lines: List[str]) -> bool:
    """Checks whether a TS/JS file opens with a meaningful JSDoc or block/line header comment."""
    idx = 0
    buf: List[str] = []
    seen_code = False
    while idx < min(len(lines), 30):
        s = lines[idx].strip()
        if not s or s in ("'use client';", '"use client";', "'use server';", '"use server";') or s.startswith("#!"):
            idx += 1
            continue
        if s.startswith("/*"):
            buf.append(s)
            while "*/" not in s and idx + 1 < len(lines):
                idx += 1
                s = lines[idx].strip()
                buf.append(s)
            return _is_meaningful_doc(" ".join(buf))
        if s.startswith("//"):
            while idx < len(lines) and lines[idx].strip().startswith("//"):
                buf.append(lines[idx].strip())
                idx += 1
            return _is_meaningful_doc(" ".join(buf))
        seen_code = True
        break
    return False if seen_code else False


def _has_preceding_jsdoc(lines: List[str], line_idx: int) -> bool:
    """Checks whether the lines immediately preceding a TS/JS declaration hold a meaningful comment."""
    i = line_idx - 1
    while i >= 0 and not lines[i].strip():
        i -= 1
    if i < 0:
        return False
    s = lines[i].strip()
    # Allow single-line JSDoc or block comment ending at line i
    if "*/" in s:
        buf = [s]
        j = i
        while "/*" not in lines[j] and j > 0 and (i - j) < 35:
            j -= 1
            buf.append(lines[j].strip())
        if "/*" in lines[j]:
            return _is_meaningful_doc(" ".join(reversed(buf)))
        return False
    if s.startswith("//"):
        buf = []
        j = i
        while j >= 0 and lines[j].strip().startswith("//") and (i - j) < 15:
            buf.append(lines[j].strip())
            j -= 1
        return _is_meaningful_doc(" ".join(reversed(buf)))
    return False


TS_DECL_PATTERNS = [
    # export [default] [async] function Name(
    re.compile(r"^\s*(?:export\s+(?:default\s+)?)?(?:async\s+)?function\s+([A-Za-z_$][\w$]*)\s*[<(]"),
    # [export] const Name = [async] (...) => / function( / React.memo( / React.forwardRef(
    re.compile(
        r"^\s*(?:export\s+)?const\s+([A-Za-z_$][\w$]*)\s*(?::[^=]+)?=\s*(?:async\s+)?(?:\([^)]*\)|[A-Za-z_$][\w$]*)\s*(?::[^=]+)?=>"
    ),
    re.compile(
        r"^\s*(?:export\s+)?const\s+([A-Za-z_$][\w$]*)\s*(?::[^=]+)?=\s*(?:async\s+)?function\s*\("
    ),
    re.compile(
        r"^\s*(?:export\s+)?const\s+([A-Za-z_$][\w$]*)\s*(?::[^=]+)?=\s*(?:React\.)?(?:memo|forwardRef)\s*\("
    ),
]


def _check_ts_js_file(path: Path, rel: str) -> Dict[str, Any]:
    """Scans a TypeScript or JavaScript file for header comments and function/component JSDoc."""
    src = path.read_text(encoding="utf-8", errors="ignore")
    lines = src.splitlines()
    has_header = _has_ts_file_doc(lines)

    documented_funcs: List[str] = []
    undocumented_funcs: List[Dict[str, Any]] = []
    in_block_comment = False

    for idx, line in enumerate(lines):
        stripped = line.strip()
        if in_block_comment:
            if "*/" in stripped:
                in_block_comment = False
            continue
        if stripped.startswith("/*"):
            if "*/" not in stripped:
                in_block_comment = True
            continue
        if stripped.startswith("//"):
            continue

        matched_name = None
        for pat in TS_DECL_PATTERNS:
            m = pat.match(line)
            if m:
                matched_name = m.group(1)
                break
        if matched_name:
            if _has_preceding_jsdoc(lines, idx):
                documented_funcs.append(matched_name)
            else:
                undocumented_funcs.append({"name": matched_name, "line": idx + 1})

    return {
        "path": rel,
        "language": path.suffix.lstrip("."),
        "has_file_doc": has_header,
        "documented_functions": len(documented_funcs),
        "undocumented_functions": undocumented_funcs,
        "total_functions": len(documented_funcs) + len(undocumented_funcs),
    }


def _check_other_commentable_file(path: Path, rel: str) -> Dict[str, Any]:
    """Verifies header comments and shell/PowerShell function comments for CSS/SQL/SH/PS1/YAML/INI."""
    src = path.read_text(encoding="utf-8", errors="ignore")
    lines = src.splitlines()
    ext = path.suffix.lower()

    header_buf: List[str] = []
    for line in lines[:20]:
        s = line.strip()
        if not s or s.startswith("#!") or s.startswith("set -"):
            continue
        if ext in (".css", ".scss") and s.startswith("/*"):
            header_buf.append(s)
            if "*/" in s:
                break
            continue
        if ext == ".sql" and (s.startswith("--") or s.startswith("/*")):
            header_buf.append(s)
            continue
        if ext in (".sh", ".ps1", ".yml", ".yaml", ".toml", ".ini", ".example") and (s.startswith("#") or s.startswith("<#")):
            header_buf.append(s)
            continue
        if header_buf:
            break
        break

    has_header = _is_meaningful_doc(" ".join(header_buf))

    documented_funcs = 0
    undocumented_funcs: List[Dict[str, Any]] = []
    if ext == ".sh":
        fn_pat = re.compile(r"^\s*(?:function\s+)?([A-Za-z_][\w-]*)\s*\(\s*\)\s*\{?")
        for idx, line in enumerate(lines):
            if line.strip().startswith("#"):
                continue
            m = fn_pat.match(line)
            if m and not m.group(1) in ("if", "for", "while", "case"):
                if _has_preceding_jsdoc(lines, idx) or (idx > 0 and _is_meaningful_doc(lines[idx - 1])):
                    documented_funcs += 1
                else:
                    undocumented_funcs.append({"name": m.group(1), "line": idx + 1})
    elif ext == ".ps1":
        fn_pat = re.compile(r"^\s*function\s+([A-Za-z_][\w-]*)", re.IGNORECASE)
        for idx, line in enumerate(lines):
            if line.strip().startswith("#"):
                continue
            m = fn_pat.match(line)
            if m:
                prev_block = "\n".join(lines[max(0, idx - 6):idx])
                if any(l.strip().startswith("#") for l in lines[max(0, idx - 3):idx]) and _is_meaningful_doc(prev_block):
                    documented_funcs += 1
                else:
                    undocumented_funcs.append({"name": m.group(1), "line": idx + 1})

    return {
        "path": rel,
        "language": ext.lstrip("."),
        "has_file_doc": has_header,
        "documented_functions": documented_funcs,
        "undocumented_functions": undocumented_funcs,
        "total_functions": documented_funcs + len(undocumented_funcs),
    }


def _count_catalog_entries() -> Tuple[int, List[str]]:
    """Counts table entries recorded in docs/CODEBASE_FILE_CATALOG.md."""
    if not CATALOG_PATH.exists():
        return 0, []
    entries: List[str] = []
    for line in CATALOG_PATH.read_text(encoding="utf-8", errors="ignore").splitlines():
        if line.startswith("| `"):
            path_part = line.split("`")[1].strip()
            entries.append(path_part)
    return len(entries), entries


def run_audit() -> Dict[str, Any]:
    """Runs repository-wide documentation coverage checks and returns structured metrics."""
    tracked = _git_tracked_files()
    file_results: List[Dict[str, Any]] = []
    markdown_files: List[str] = []
    json_files: List[str] = []
    excluded_files: List[str] = []

    for rel in tracked:
        if any(rel.startswith(pref) for pref in SKIP_PREFIXES):
            excluded_files.append(rel)
            continue
        p = REPO_ROOT / rel
        if not p.exists() or not p.is_file():
            continue
        ext = p.suffix.lower()
        name = p.name

        if ext == ".py":
            file_results.append(_check_python_file(p, rel))
        elif ext in TS_JS_EXTS:
            file_results.append(_check_ts_js_file(p, rel))
        elif ext in OTHER_COMMENTABLE_EXTS or name == ".env.example":
            file_results.append(_check_other_commentable_file(p, rel))
        elif ext in NON_COMMENTABLE_JSON_EXTS:
            json_files.append(rel)
        elif ext in MARKDOWN_EXTS:
            markdown_files.append(rel)
        else:
            excluded_files.append(rel)

    total_commentable = len(file_results)
    files_with_header = sum(1 for r in file_results if r["has_file_doc"])
    files_missing_header = [r["path"] for r in file_results if not r["has_file_doc"]]
    total_funcs = sum(r["total_functions"] for r in file_results)
    doc_funcs = sum(r["documented_functions"] for r in file_results)
    undoc_funcs_by_file = [
        {"path": r["path"], "missing": r["undocumented_functions"]}
        for r in file_results
        if r["undocumented_functions"]
    ]
    undoc_func_count = total_funcs - doc_funcs

    catalog_count, catalog_paths = _count_catalog_entries()
    missing_json_in_catalog = [jf for jf in json_files if jf not in catalog_paths]

    file_pct = round((files_with_header / total_commentable * 100.0), 2) if total_commentable else 100.0
    func_pct = round((doc_funcs / total_funcs * 100.0), 2) if total_funcs else 100.0
    overall_pct = round(((files_with_header + doc_funcs) / (total_commentable + total_funcs) * 100.0), 2) if (total_commentable + total_funcs) else 100.0

    by_lang = Counter(r["language"] for r in file_results)

    return {
        "total_tracked_files": len(tracked),
        "commentable_files": total_commentable,
        "commentable_by_language": dict(by_lang),
        "files_with_header": files_with_header,
        "files_missing_header": files_missing_header,
        "total_functions": total_funcs,
        "documented_functions": doc_funcs,
        "undocumented_function_count": undoc_func_count,
        "undocumented_functions_by_file": undoc_funcs_by_file,
        "markdown_files_count": len(markdown_files),
        "json_files_count": len(json_files),
        "missing_json_in_catalog": missing_json_in_catalog,
        "excluded_files_count": len(excluded_files),
        "catalog_entry_count": catalog_count,
        "file_header_coverage_pct": file_pct,
        "function_coverage_pct": func_pct,
        "overall_coverage_pct": overall_pct,
    }


def main() -> int:
    """CLI entry point for validating Lucid code documentation coverage."""
    parser = argparse.ArgumentParser(description="Validate Lucid code documentation coverage (read-only).")
    parser.add_argument("--json", action="store_true", help="Output structured JSON report.")
    parser.add_argument("--strict", action="store_true", help="Exit non-zero if any file or function lacks docs.")
    args = parser.parse_args()

    report = run_audit()
    if args.json:
        print(json.dumps(report, indent=2))
    else:
        print("=" * 70)
        print("  LUCID CODE DOCUMENTATION COVERAGE VALIDATOR")
        print("=" * 70)
        print(f"Total tracked files            : {report['total_tracked_files']}")
        print(f"Commentable source/cfg files   : {report['commentable_files']} {report['commentable_by_language']}")
        print(f"Files with header descriptions : {report['files_with_header']} / {report['commentable_files']} ({report['file_header_coverage_pct']}%)")
        print(f"Documented funcs/classes/meths : {report['documented_functions']} / {report['total_functions']} ({report['function_coverage_pct']}%)")
        print(f"Overall doc coverage           : {report['overall_coverage_pct']}%")
        print(f"Markdown docs (self-desc)      : {report['markdown_files_count']}")
        print(f"Non-commentable JSON files     : {report['json_files_count']} (missing in catalog: {len(report['missing_json_in_catalog'])})")
        print(f"Excluded binary/asset/gen      : {report['excluded_files_count']}")
        print(f"Catalog entries                : {report['catalog_entry_count']}")
        if report["files_missing_header"]:
            print(f"\nFiles missing header ({len(report['files_missing_header'])}):")
            for p in report["files_missing_header"]:
                print(f"  - {p}")
        if report["undocumented_functions_by_file"]:
            print(f"\nFiles with undocumented functions ({len(report['undocumented_functions_by_file'])} files, {report['undocumented_function_count']} items):")
            for item in report["undocumented_functions_by_file"]:
                names = ", ".join(f"{m['name']}@L{m['line']}" for m in item["missing"][:10])
                extra = f" (+{len(item['missing'])-10} more)" if len(item["missing"]) > 10 else ""
                print(f"  - {item['path']}: {names}{extra}")
        if report["missing_json_in_catalog"]:
            print(f"\nJSON files missing from catalog ({len(report['missing_json_in_catalog'])}):")
            for jp in report["missing_json_in_catalog"]:
                print(f"  - {jp}")

    if args.strict and (
        report["files_missing_header"]
        or report["undocumented_function_count"] > 0
        or report["missing_json_in_catalog"]
    ):
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
