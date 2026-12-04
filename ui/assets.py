"""Reusable cached image asset loader for ClanPly Royale UI."""
from __future__ import annotations

from pathlib import Path
from typing import Any

from PIL import Image, ImageDraw, ImageTk

ASSETS_ROOT = Path(__file__).resolve().parents[1] / "assets" / "ui"


class AssetLibrary:
    """Loads and caches resized PhotoImage assets so animations never reallocate."""

    def __init__(self, root_dir: Path = ASSETS_ROOT) -> None:
        self.root_dir = root_dir
        self._cache: dict[tuple[str, int, int], ImageTk.PhotoImage] = {}

    def get(self, rel_path: str, width: int, height: int) -> ImageTk.PhotoImage | None:
        key = (rel_path, width, height)
        if key in self._cache:
            return self._cache[key]
        path = self.root_dir / rel_path
        if not path.exists():
            return None
        try:
            with Image.open(path) as img:
                resized = img.convert("RGBA").resize((width, height), Image.Resampling.LANCZOS)
            photo = ImageTk.PhotoImage(resized)
            self._cache[key] = photo
            return photo
        except Exception:
            return None

    def get_card(self, card_name: str, size: int = 44) -> ImageTk.PhotoImage | None:
        slug = card_name.casefold().strip().replace(" ", "_").replace(".", "")
        photo = self.get(f"cards/{slug}.png", size, size)
        if photo is not None:
            return photo
        # Fallback: generate and cache a clean royal badge with card initial
        key = (f"_fallback_card_{slug}", size, size)
        if key in self._cache:
            return self._cache[key]
        im = Image.new("RGBA", (size, size), (0, 0, 0, 0))
        d = ImageDraw.Draw(im)
        d.rounded_rectangle((1, 1, size - 2, size - 2), radius=10, fill=(24, 52, 114, 255), outline=(245, 184, 46, 255), width=2)
        letter = (card_name[:2] or "?").upper()
        d.text((size // 2 - 7, size // 2 - 6), letter, fill=(255, 224, 116, 255))
        photo = ImageTk.PhotoImage(im)
        self._cache[key] = photo
        return photo

    def get_location(self, location: str, width: int = 44, height: int = 32) -> ImageTk.PhotoImage | None:
        slug = location.casefold().strip().replace(" ", "_")
        aliases = {
            "center": "middle",
            "right_bridge": "right_bridge",
            "left_bridge": "left_bridge",
            "right_tower": "right_tower",
            "left_lane": "left_lane",
            "right_lane": "right_lane",
            "back_left": "left_lane",
            "back_right": "right_lane",
            "middle": "middle",
        }
        target = aliases.get(slug, "middle")
        return self.get(f"locations/{target}.png", width, height)

    def get_elixir_badge(self, cost: int | str, size: int = 20) -> ImageTk.PhotoImage:
        key = (f"_elixir_{cost}", size, size)
        if key in self._cache:
            return self._cache[key]
        s2 = size * 2
        im = Image.new("RGBA", (s2, s2), (0, 0, 0, 0))
        d = ImageDraw.Draw(im)
        # Teardrop elixir shape
        d.polygon([(s2 // 2, 2), (s2 - 5, s2 // 2), (s2 // 2, s2 - 3), (5, s2 // 2)], fill=(217, 70, 239, 255))
        d.ellipse((5, s2 // 2 - 4, s2 - 5, s2 - 3), fill=(192, 38, 211, 255), outline=(245, 208, 254, 255), width=2)
        d.ellipse((s2 // 3, s2 // 3, s2 // 3 + 6, s2 // 3 + 6), fill=(255, 255, 255, 180))
        resized = im.resize((size, size), Image.Resampling.LANCZOS)
        photo = ImageTk.PhotoImage(resized)
        self._cache[key] = photo
        return photo
