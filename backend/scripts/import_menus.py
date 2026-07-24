"""Import food-stall menus from supplied Excel workbooks or CSV files.

Usage:
    python -m backend.scripts.import_menus --file C:\\download\\Food database csv.csv --dry-run
    python -m backend.scripts.import_menus --file C:\\download\\Food database csv.csv
"""

import argparse
import asyncio
import csv
import hashlib
import re
from collections.abc import Iterable
from dataclasses import dataclass
from decimal import Decimal, InvalidOperation
from pathlib import Path
from typing import Any

from openpyxl import load_workbook
from sqlalchemy import delete, inspect, select, text
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from backend.config.settings import get_settings
from backend.database.base import Base
from backend.models.menu_item import MenuItem
from backend.models.vendor import Vendor


@dataclass(frozen=True)
class MenuRow:
    """A validated menu item extracted from one worksheet."""

    item_name: str
    category: str
    price: Decimal


@dataclass(frozen=True)
class VendorMenu:
    """A named vendor and the rows belonging to its menu."""

    stall_name: str
    area: str
    block: str | None
    rows: list[MenuRow]


def clean_text(value: Any) -> str:
    """Return a compact string value suitable for a database text field."""
    return re.sub(r"\s+", " ", str(value or "").replace("_", " ")).strip()


def normalize_header(value: Any) -> str:
    """Normalize a spreadsheet label before matching it against known headers."""
    return re.sub(r"[^a-z0-9]+", " ", clean_text(value).lower()).strip()


def parse_price(value: Any) -> Decimal | None:
    """Extract the first valid positive price from a worksheet cell."""
    if value is None or isinstance(value, bool):
        return None
    text = str(value).replace(",", "")
    match = re.search(r"\d+(?:\.\d{1,2})?", text)
    if not match:
        return None
    try:
        price = Decimal(match.group())
    except InvalidOperation:
        return None
    return price if price > 0 else None


def header_positions(row: Iterable[Any]) -> tuple[int | None, list[int], int | None]:
    """Find item, price, and optional category columns in a header row."""
    labels = [normalize_header(cell) for cell in row]
    item_index = next(
        (
            index
            for index, label in enumerate(labels)
            if label
            in {
                "item",
                "dish",
                "name",
                "name of dish",
                "menu item",
                "item name",
                "flavor item",
                "flavor item name",
                "menu",
            }
        ),
        None,
    )
    price_indexes = [
        index
        for index, label in enumerate(labels)
        if "price" in label
        or label
        in {
            "rate",
            "mrp",
            "regular",
            "medium",
            "large",
            "extra large",
            "half",
            "full",
            "single",
            "double",
            "shake",
            "sundae",
        }
    ]
    category_index = next((index for index, label in enumerate(labels) if label in {"category", "type", "section"}), None)
    return item_index, price_indexes, category_index


def find_header(rows: list[tuple[Any, ...]]) -> tuple[int, int, list[int], int | None] | None:
    """Locate the first row that looks like a tabular item/price header."""
    for index, row in enumerate(rows[:12]):
        item_index, price_indexes, category_index = header_positions(row)
        if item_index is not None and price_indexes:
            return index, item_index, price_indexes, category_index
    return None


def extract_menu_rows(rows: list[tuple[Any, ...]]) -> list[MenuRow]:
    """Read a worksheet whose title and headers may be inconsistently formatted."""
    header = find_header(rows)
    if header is None:
        return []
    header_row, item_index, price_indexes, category_index = header
    category = "Other"
    result: list[MenuRow] = []
    seen: set[tuple[str, str, Decimal]] = set()

    for row in rows[header_row + 1 :]:
        item = clean_text(row[item_index] if item_index < len(row) else None)
        prices = [parse_price(row[index] if index < len(row) else None) for index in price_indexes]
        prices = [price for price in prices if price is not None]

        if category_index is not None:
            candidate = clean_text(row[category_index] if category_index < len(row) else None)
            if candidate:
                category = candidate[:80]
        elif item and not prices and len(item) <= 80:
            # Sheets without a category column commonly use a single text row as a section title.
            category = item[:80]
            continue

        if not item or not prices or item.lower() in {"item", "name", "name of dish"}:
            continue
        key = (item.lower(), category.lower(), prices[0])
        if key not in seen:
            seen.add(key)
            result.append(MenuRow(item_name=item[:120], category=category, price=prices[0]))
    return result


def stall_name(sheet_name: str) -> str:
    """Convert a worksheet title into a readable, unique stall name."""
    return clean_text(sheet_name)[:120]


def placeholder_phone(name: str) -> str:
    """Create a stable unique placeholder required by the current Vendor model."""
    return f"import-{hashlib.sha1(name.encode()).hexdigest()[:12]}"


def csv_stall_name(restaurant: str, block: str) -> str:
    """Create a stable distinct stall name when a restaurant occurs in many blocks."""
    return f"{restaurant} ({block})"[:120] if block else restaurant[:120]


def read_csv_menus(file_path: Path) -> list[VendorMenu]:
    """Read the standard Area, Block, Restaurant, Category, Item, Variant, Price CSV layout."""
    grouped: dict[tuple[str, str, str], list[MenuRow]] = {}
    with file_path.open(encoding="utf-8-sig", newline="") as file:
        reader = csv.DictReader(file)
        required = {"Area", "Restaurant", "Item", "Price"}
        if reader.fieldnames is None or not required.issubset(reader.fieldnames):
            raise ValueError("CSV must contain Restaurant, Item, and Price columns")
        for row in reader:
            area = clean_text(row.get("Area"))
            restaurant = clean_text(row.get("Restaurant"))
            item = clean_text(row.get("Item"))
            price = parse_price(row.get("Price"))
            if not area or not restaurant or not item or price is None:
                continue
            variant = clean_text(row.get("Variant"))
            item_name = f"{item} - {variant}"[:120] if variant else item[:120]
            category = clean_text(row.get("Category"))[:80] or "Other"
            block = clean_text(row.get("Block"))
            stall = csv_stall_name(restaurant, block)
            grouped.setdefault((area, block, stall), []).append(MenuRow(item_name=item_name, category=category, price=price))
    return [VendorMenu(stall_name=stall, area=area, block=block or None, rows=rows) for (area, block, stall), rows in grouped.items()]


async def find_or_create_vendor(session: AsyncSession, menu: VendorMenu) -> Vendor:
    """Return an existing imported vendor or create one for a worksheet."""
    vendor = await session.scalar(select(Vendor).where(Vendor.stall_name == menu.stall_name))
    if vendor is None:
        vendor = Vendor(
            name=f"Imported owner: {menu.stall_name}"[:120], stall_name=menu.stall_name,
            area=menu.area, block=menu.block, phone=placeholder_phone(menu.stall_name),
        )
        session.add(vendor)
        await session.flush()
    else:
        vendor.area = menu.area
        vendor.block = menu.block
    return vendor


async def ensure_vendor_location_columns(engine: Any) -> None:
    """Add location columns to existing databases created before area filtering existed."""
    async with engine.begin() as connection:
        columns = await connection.run_sync(lambda sync_connection: {
            column["name"] for column in inspect(sync_connection).get_columns("vendors")
        })
        if "area" not in columns:
            await connection.execute(text("ALTER TABLE vendors ADD COLUMN area VARCHAR(120) NOT NULL DEFAULT 'Other'"))
        if "block" not in columns:
            await connection.execute(text("ALTER TABLE vendors ADD COLUMN block VARCHAR(120)"))


async def save_menus(menus: list[VendorMenu], dry_run: bool, replace: bool = False) -> tuple[int, int, int]:
    """Persist extracted menus and return (vendors, inserted items, skipped menus)."""
    engine = create_async_engine(get_settings().database_url, pool_pre_ping=True)
    session_factory = async_sessionmaker(engine, expire_on_commit=False)
    vendors = inserted = skipped_sheets = 0
    try:
        async with engine.begin() as connection:
            await connection.run_sync(Base.metadata.create_all)
        await ensure_vendor_location_columns(engine)
        async with session_factory() as session:
            if replace:
                await session.execute(delete(MenuItem))
                await session.execute(delete(Vendor).where(Vendor.phone.like("import-%")))
            for menu in menus:
                items = menu.rows
                if not items:
                    skipped_sheets += 1
                    print(f"Skipped '{menu.stall_name}': no usable item/price header found.")
                    continue
                vendor = await find_or_create_vendor(session, menu)
                vendors += 1
                existing = {
                    (item.item_name.lower(), item.category.lower(), item.price)
                    for item in (await session.scalars(select(MenuItem).where(MenuItem.vendor_id == vendor.id))).all()
                }
                for item in items:
                    key = (item.item_name.lower(), item.category.lower(), item.price)
                    if key in existing:
                        continue
                    session.add(MenuItem(vendor_id=vendor.id, stall_name=vendor.stall_name, item_name=item.item_name, category=item.category, price=item.price, preparation_time=15, available=True))
                    existing.add(key)
                    inserted += 1
            if dry_run:
                await session.rollback()
            else:
                await session.commit()
    finally:
        await engine.dispose()
    return vendors, inserted, skipped_sheets


async def import_file(file_path: Path, dry_run: bool, replace: bool = False) -> tuple[int, int, int]:
    """Extract a supported file and save its menus."""
    if file_path.suffix.lower() == ".csv":
        return await save_menus(read_csv_menus(file_path), dry_run, replace)
    if file_path.suffix.lower() not in {".xlsx", ".xlsm"}:
        raise ValueError("Supported file types are .csv, .xlsx, and .xlsm")
    workbook = load_workbook(file_path, read_only=True, data_only=True)
    try:
        menus = [VendorMenu(stall_name=stall_name(sheet.title), area="Other", block=None, rows=extract_menu_rows(list(sheet.iter_rows(values_only=True)))) for sheet in workbook.worksheets]
        return await save_menus(menus, dry_run, replace)
    finally:
        workbook.close()


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Import stall menus from a CSV or Excel workbook.")
    parser.add_argument("--file", type=Path, required=True, help="Path to the .csv, .xlsx, or .xlsm file")
    parser.add_argument("--dry-run", action="store_true", help="Validate extraction without saving to MySQL")
    parser.add_argument("--replace", action="store_true", help="Replace existing imported menu data before importing")
    return parser.parse_args()


async def main() -> None:
    args = parse_args()
    if not args.file.is_file():
        raise SystemExit(f"File not found: {args.file}")
    vendors, inserted, skipped = await import_file(args.file, args.dry_run, args.replace)
    mode = "Dry run complete" if args.dry_run else "Import complete"
    print(f"{mode}: {vendors} vendor menus processed, {inserted} menu items added, {skipped} menus skipped.")


if __name__ == "__main__":
    asyncio.run(main())
