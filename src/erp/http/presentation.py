from datetime import datetime
from decimal import Decimal
from pathlib import Path
from zoneinfo import ZoneInfo

from fastapi.templating import Jinja2Templates

templates = Jinja2Templates(directory=str(Path(__file__).parents[1] / "templates"))


def humanize(value):
    return value.replace("_id", "").replace("_cents", " (cents)").replace("_", " ").capitalize()


def display(value, field="", labels=None, timezone="UTC"):
    if value is None:
        return "—"
    if labels and isinstance(value, str) and value in labels:
        return labels[value]
    if isinstance(value, datetime):
        return value.astimezone(ZoneInfo(timezone)).strftime("%d %b %Y, %H:%M %Z")
    if field.endswith("_cents"):
        return f"${Decimal(value) / 100:,.2f}"
    if isinstance(value, dict):
        return ", ".join(f"{humanize(k)}: {v}" for k, v in value.items()) or "—"
    if field in {"role", "status", "from_status", "to_status"}:
        return str(value).replace("_", " ").capitalize()
    return str(value)


templates.env.filters["humanize"] = humanize
templates.env.globals["display"] = display
