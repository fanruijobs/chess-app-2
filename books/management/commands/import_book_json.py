"""Import or update one book export (book + profile + pages + puzzles).

Export format (see deploy/book_exports/dvoretsky.json):
  {
    "book": {"slug", "title", "description", "calibration_status"},
    "profile": {...CalibrationProfile.data...},
    "pages": [{"page_number", "source_file", "width", "height", "image",
               "thumbnail", "status", "error"}],
    "puzzles": [{"page", "diagram_index", "number", "fen", "status",
                 "confidence", "diagram_bbox", "piece_cells",
                 "extraction_notes"}]
  }

The import is idempotent and never deletes rows: it creates the book/profile,
creates missing pages and puzzles, and leaves existing rows untouched unless
--force is passed. Training counters (attempts/solved/failed) are never
touched. Page-image files are not part of the export; their stored paths are
imported so a separate media sync can fill them in.
"""

import json
from pathlib import Path

from django.core.management.base import BaseCommand, CommandError
from django.db import IntegrityError, transaction
from django.utils import timezone

from books.models import Book, CalibrationProfile, PageImage, Puzzle


class Command(BaseCommand):
    help = "Import/update a book export JSON (book, pages, puzzles)."

    def add_arguments(self, parser):
        parser.add_argument("path", help="path to the book export JSON")
        parser.add_argument(
            "--force",
            action="store_true",
            help="overwrite existing pages/puzzles/profile data too",
        )

    def handle(self, *args, **options):
        path = Path(options["path"])
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
        except FileNotFoundError as exc:
            raise CommandError(f"no such file: {path}") from exc
        except json.JSONDecodeError as exc:
            raise CommandError(f"invalid JSON in {path}: {exc}") from exc

        book_data = data.get("book") or {}
        slug = str(book_data.get("slug") or "").strip()
        if not slug:
            raise CommandError("book export has no book.slug")
        pages_data = data.get("pages") or []
        puzzles_data = data.get("puzzles") or []
        if not puzzles_data:
            raise CommandError("book export has no puzzles")

        previous_slugs = [
            str(value).strip()
            for value in (book_data.get("previous_slugs") or [])
            if str(value).strip()
        ]
        force = options["force"]
        with transaction.atomic():
            book = Book.objects.filter(slug=slug).first()
            book_created = False
            renamed_from = ""
            if book is not None:
                conflicts = Book.objects.filter(slug__in=previous_slugs).exclude(pk=book.pk)
                if conflicts.exists():
                    raise CommandError(
                        f"both {slug!r} and previous slug(s) "
                        f"{list(conflicts.values_list('slug', flat=True))} exist"
                    )
            else:
                for old_slug in previous_slugs:
                    candidate = Book.objects.filter(slug=old_slug).first()
                    if candidate is None:
                        continue
                    if Book.objects.filter(slug=slug).exists():
                        raise CommandError(
                            f"cannot rename {old_slug!r} to {slug!r}: slug already exists"
                        )
                    candidate.slug = slug
                    candidate.save(update_fields=["slug"])
                    book = candidate
                    renamed_from = old_slug
                    break
            if book is None:
                book = Book.objects.create(
                    slug=slug,
                    title=book_data.get("title", slug),
                    description=book_data.get("description", ""),
                    calibration_status=book_data.get(
                        "calibration_status", Book.Calibration.READY
                    ),
                )
                book_created = True
            else:
                book.title = book_data.get("title", book.title)
                book.description = book_data.get("description", book.description)
                book.calibration_status = book_data.get(
                    "calibration_status", book.calibration_status
                )
                book.save()

            profile_data = data.get("profile") or {}
            profile, profile_created = CalibrationProfile.objects.get_or_create(book=book)
            if profile_data and (profile_created or force):
                profile.data = profile_data
                profile.save(update_fields=["data", "updated_at"])

            page_by_number = {}
            pages_created = pages_updated = 0
            for page_data in pages_data:
                page_number = page_data.get("page_number")
                if page_number is None:
                    raise CommandError("page has no page_number")
                defaults = {
                    "source_file": page_data.get("source_file", ""),
                    "width": page_data.get("width"),
                    "height": page_data.get("height"),
                    "image": page_data.get("image", ""),
                    "thumbnail": page_data.get("thumbnail", ""),
                    "status": page_data.get("status", PageImage.Status.PROCESSED),
                    "error": page_data.get("error", ""),
                    "extracted_at": timezone.now(),
                }
                page, page_created = PageImage.objects.get_or_create(
                    book=book, page_number=page_number, defaults=defaults
                )
                if page_created:
                    pages_created += 1
                elif force:
                    for key, value in defaults.items():
                        setattr(page, key, value)
                    page.save()
                    pages_updated += 1
                page_by_number[page_number] = page

            puzzles_created = puzzles_updated = puzzles_skipped = 0
            for puzzle_data in puzzles_data:
                page_number = puzzle_data.get("page")
                slot = puzzle_data.get("diagram_index")
                page = page_by_number.get(page_number) if page_number is not None else None
                if page_number is not None and page is None:
                    raise CommandError(
                        f"puzzle {puzzle_data.get('number')!r} references "
                        f"unknown page {page_number!r}"
                    )
                if slot is None:
                    raise CommandError(
                        f"puzzle {puzzle_data.get('number')!r} has no diagram_index"
                    )
                defaults = {
                    "number": str(puzzle_data.get("number") or ""),
                    "fen": puzzle_data.get("fen") or "",
                    "status": puzzle_data.get("status", Puzzle.Status.EXTRACTED),
                    "confidence": puzzle_data.get("confidence"),
                    "diagram_bbox": puzzle_data.get("diagram_bbox"),
                    "piece_cells": puzzle_data.get("piece_cells") or [],
                    "extraction_notes": puzzle_data.get("extraction_notes", ""),
                }
                try:
                    puzzle, puzzle_created = Puzzle.objects.get_or_create(
                        book=book, page=page, diagram_index=slot, defaults=defaults
                    )
                except IntegrityError as exc:
                    raise CommandError(
                        f"cannot create puzzle {puzzle_data.get('number')!r}: {exc}"
                    ) from exc
                if puzzle_created:
                    puzzles_created += 1
                elif force:
                    for key, value in defaults.items():
                        setattr(puzzle, key, value)
                    puzzle.save(update_fields=list(defaults) + ["updated_at"])
                    puzzles_updated += 1
                else:
                    puzzles_skipped += 1

        self.stdout.write(
            self.style.SUCCESS(
                f"book={book.slug} book_created={book_created} "
                f"renamed_from={renamed_from or '-'} "
                f"profile_created={profile_created} "
                f"pages created={pages_created} updated={pages_updated} "
                f"puzzles created={puzzles_created} updated={puzzles_updated} "
                f"skipped={puzzles_skipped}"
            )
        )
