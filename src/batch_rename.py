import argparse
import os
import re
import sys
import json
import shutil
from datetime import datetime
from pathlib import Path

LOG_FILE = Path.home() / ".batch_rename_log.json"


def parse_args():
    parser = argparse.ArgumentParser(
        description="Batch rename files/directories using patterns"
    )
    parser.add_argument("pattern", nargs="?", help="Pattern to match")
    parser.add_argument("replacement", nargs="?", help="Replacement string")
    parser.add_argument("files", nargs="*", help="Files/directories to process")
    parser.add_argument("--regex", action="store_true", help="Use regex pattern")
    parser.add_argument("--dry-run", action="store_true", help="Preview only, no execution")
    parser.add_argument("--recursive", action="store_true", help="Recursive into directories")
    parser.add_argument("--case-insensitive", action="store_true", help="Case insensitive matching")
    parser.add_argument("--undo", action="store_true", help="Undo last rename operation")
    parser.add_argument("--overwrite", action="store_true", help="Overwrite existing files")
    parser.add_argument("--rename-conflict", action="store_true", help="Auto-rename conflicting files")
    return parser.parse_args()


def collect_files(paths, recursive=False):
    all_files = []
    for path in paths:
        p = Path(path)
        if p.is_file():
            all_files.append(p)
        elif p.is_dir():
            if recursive:
                for root, dirs, files in os.walk(p):
                    for f in files:
                        all_files.append(Path(root) / f)
                    for d in dirs:
                        all_files.append(Path(root) / d)
            else:
                for item in p.iterdir():
                    all_files.append(item)
    return all_files


def apply_builtin_vars(new_name, file_path, index, total):
    file_path = Path(file_path)
    vars_dict = {
        "n": str(index + 1).zfill(len(str(total))),
        "ext": file_path.suffix[1:] if file_path.suffix else "",
        "base": file_path.stem,
        "date": datetime.fromtimestamp(file_path.stat().st_mtime).strftime("%Y%m%d"),
    }
    def replace_var(match):
        key = match.group(1)
        return vars_dict.get(key, match.group(0))
    return re.sub(r"\{(\w+)\}", replace_var, new_name)


def convert_backrefs(replacement):
    return re.sub(r'\$(\d+)', r'\\\1', replacement)


def generate_new_name(file_path, pattern, replacement, use_regex, case_insensitive, index, total):
    file_path = Path(file_path)
    old_name = file_path.name
    has_builtin_vars = re.search(r"\{(\w+)\}", replacement) is not None
    if use_regex:
        flags = re.IGNORECASE if case_insensitive else 0
        py_replacement = convert_backrefs(replacement)
        if has_builtin_vars:
            if re.search(pattern, old_name, flags=flags):
                new_name = re.sub(pattern, py_replacement, old_name, flags=flags)
                new_name = apply_builtin_vars(new_name, file_path, index, total)
            else:
                new_name = old_name
        else:
            new_name = re.sub(pattern, py_replacement, old_name, flags=flags)
    else:
        if has_builtin_vars:
            if case_insensitive:
                matches = pattern.lower() in old_name.lower()
            else:
                matches = pattern in old_name
            if matches:
                new_name = apply_builtin_vars(replacement, file_path, index, total)
            else:
                new_name = old_name
        else:
            if case_insensitive:
                pattern_lower = pattern.lower()
                new_name = ""
                i = 0
                while i < len(old_name):
                    if old_name[i:i+len(pattern)].lower() == pattern_lower:
                        new_name += replacement
                        i += len(pattern)
                    else:
                        new_name += old_name[i]
                        i += 1
            else:
                new_name = old_name.replace(pattern, replacement)
    return new_name


def detect_conflicts(rename_pairs, overwrite, rename_conflict):
    target_map = {}
    conflicts = []
    for old_path, new_name in rename_pairs:
        new_path = old_path.parent / new_name
        target_key = str(new_path.resolve())
        if target_key in target_map:
            conflicts.append((old_path, new_name, "duplicate target"))
        else:
            target_map[target_key] = old_path
    resolved_pairs = []
    for old_path, new_name in rename_pairs:
        new_path = old_path.parent / new_name
        if new_path.exists() and old_path.resolve() != new_path.resolve():
            if overwrite:
                resolved_pairs.append((old_path, new_name))
            elif rename_conflict:
                counter = 1
                base = new_path.stem
                ext = new_path.suffix
                while True:
                    new_name_conflict = f"{base}_{counter}{ext}"
                    new_path_conflict = old_path.parent / new_name_conflict
                    if not new_path_conflict.exists():
                        resolved_pairs.append((old_path, new_name_conflict))
                        break
                    counter += 1
            else:
                conflicts.append((old_path, new_name, "target exists"))
        else:
            resolved_pairs.append((old_path, new_name))
    return resolved_pairs, conflicts


def save_rename_log(rename_pairs):
    log_data = []
    for old_path, new_name in rename_pairs:
        new_path = old_path.parent / new_name
        log_data.append({
            "old": str(old_path.resolve()),
            "new": str(new_path.resolve()),
        })
    LOG_FILE.parent.mkdir(parents=True, exist_ok=True)
    with open(LOG_FILE, "w") as f:
        json.dump(log_data, f, indent=2)


def load_rename_log():
    if LOG_FILE.exists():
        with open(LOG_FILE, "r") as f:
            return json.load(f)
    return None


def perform_rename(rename_pairs, dry_run, overwrite=False):
    results = []
    for old_path, new_name in rename_pairs:
        new_path = old_path.parent / new_name
        if not dry_run:
            if overwrite and new_path.exists():
                if new_path.is_dir():
                    shutil.rmtree(new_path)
                else:
                    new_path.unlink()
            if sys.platform == "win32" and overwrite:
                os.replace(str(old_path), str(new_path))
            else:
                old_path.rename(new_path)
        results.append((str(old_path), str(new_path)))
    return results


def undo_rename(dry_run):
    log_data = load_rename_log()
    if not log_data:
        print("No rename log found.", file=sys.stderr)
        return []
    results = []
    for entry in reversed(log_data):
        new_path = Path(entry["new"])
        old_path = Path(entry["old"])
        if new_path.exists():
            if not dry_run:
                if old_path.exists():
                    if old_path.is_dir():
                        shutil.rmtree(old_path)
                    else:
                        old_path.unlink()
                if sys.platform == "win32":
                    os.replace(str(new_path), str(old_path))
                else:
                    new_path.rename(old_path)
            results.append((str(new_path), str(old_path)))
    if not dry_run:
        LOG_FILE.unlink(missing_ok=True)
    return results


def main():
    args = parse_args()
    if args.undo:
        results = undo_rename(args.dry_run)
        prefix = "[DRY-RUN] " if args.dry_run else ""
        for old, new in results:
            print(f"{prefix}{old} -> {new}")
        return
    if not args.pattern or not args.replacement:
        print("Error: pattern and replacement are required", file=sys.stderr)
        sys.exit(1)
    if not args.files:
        args.files = ["."]
    all_files = collect_files(args.files, args.recursive)
    matching_files = []
    for file_path in all_files:
        new_name = generate_new_name(
            file_path, args.pattern, args.replacement,
            args.regex, args.case_insensitive,
            0, 1
        )
        if new_name != file_path.name:
            matching_files.append(file_path)
    total = len(matching_files)
    rename_pairs = []
    for i, file_path in enumerate(matching_files):
        new_name = generate_new_name(
            file_path, args.pattern, args.replacement,
            args.regex, args.case_insensitive,
            i, total
        )
        rename_pairs.append((file_path, new_name))
    resolved_pairs, conflicts = detect_conflicts(
        rename_pairs, args.overwrite, args.rename_conflict)
    if conflicts:
        print("Conflicts detected:", file=sys.stderr)
        for old_path, new_name, reason in conflicts:
            print(f"  {old_path} -> {new_name}: {reason}", file=sys.stderr)
        sys.exit(1)
    if not resolved_pairs:
        print("No files to rename.")
        return
    prefix = "[DRY-RUN] " if args.dry_run else ""
    for old_path, new_name in resolved_pairs:
        new_path = old_path.parent / new_name
        print(f"{prefix}{old_path} -> {new_path}")
    if not args.dry_run:
        perform_rename(resolved_pairs, args.dry_run, args.overwrite)
        save_rename_log(resolved_pairs)


if __name__ == "__main__":
    main()
