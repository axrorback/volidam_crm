"""Dump every model of the ``apps.*`` packages as Markdown tables.

Used to regenerate docs/database-schema.md:

    cd backend
    PYTHONPATH=. uv run python tools/gen_schema_doc.py /tmp/schema.md
"""

from __future__ import annotations

import os
import sys

import django


def field_notes(f) -> str:
    notes = []
    if f.is_relation and f.related_model:
        notes.append(f"→ {f.related_model.__name__}")
    if getattr(f, "primary_key", False):
        notes.append("PK")
    if getattr(f, "unique", False) and not f.primary_key:
        notes.append("unique")
    if getattr(f, "null", False):
        notes.append("nullable")
    if getattr(f, "db_index", False) and not f.unique:
        notes.append("indexed")
    if getattr(f, "choices", None):
        notes.append(("choices: " + ", ".join(str(c[0]) for c in f.choices))[:130])
    return "; ".join(notes)


def render() -> str:
    from django.apps import apps

    out: list[str] = []
    for app in apps.get_app_configs():
        if not app.name.startswith("apps."):
            continue
        models = list(app.get_models())
        if not models:
            continue
        out.append(f"\n## {app.label}\n")
        for m in models:
            out.append(f"\n### {m.__name__} (`{m._meta.db_table}`)\n\n| Field | Type | Notes |\n|---|---|---|")
            for f in m._meta.get_fields():
                if f.auto_created and not f.concrete:
                    continue
                if not getattr(f, "concrete", False) and not f.many_to_many:
                    continue
                out.append(f"| `{f.name}` | {f.get_internal_type()} | {field_notes(f)} |")
            constraints = [c.name for c in m._meta.constraints]
            indexes = [i.name or ",".join(i.fields) for i in m._meta.indexes]
            if constraints:
                out.append("\nConstraints: " + ", ".join(f"`{c}`" for c in constraints))
            if indexes:
                out.append("\nIndexes: " + ", ".join(f"`{i}`" for i in indexes))
    return "\n".join(out) + "\n"


if __name__ == "__main__":
    os.environ.setdefault("DJANGO_SETTINGS_MODULE", "config.settings.test")
    django.setup()
    with open(sys.argv[1], "w", encoding="utf-8") as fh:
        fh.write(render())
