"""Tests for the book export importer used by deploys."""

import json

import pytest
from django.core.management import call_command
from django.core.management.base import CommandError

from books.models import Book, PageImage, Puzzle

pytestmark = pytest.mark.django_db

FEN = "r1bqkbnr/pppp1ppp/2n5/4p3/4P3/5N2/PPPP1PPP/RNBQKB1R w KQkq - 2 3"


def export(**overrides):
    payload = {
        "book": {
            "slug": "test-book",
            "title": "Test Book",
            "description": "A deployed book",
            "calibration_status": "ready",
        },
        "profile": {"numbering": {"mode": "printed", "sort": "position"}},
        "pages": [
            {
                "page_number": 10,
                "source_file": "book.pdf#page=10",
                "width": 1144,
                "height": 1753,
                "image": "books/pages/test/p010.png",
                "thumbnail": "books/thumbs/test/p010_thumb.jpg",
                "status": "processed",
                "error": "",
            }
        ],
        "puzzles": [
            {
                "page": 10,
                "diagram_index": 1,
                "number": "1-1",
                "fen": FEN,
                "status": "verified",
                "confidence": 1.0,
                "diagram_bbox": [10, 10, 100, 100],
                "piece_cells": [],
                "extraction_notes": "checked",
            },
            {
                "page": 10,
                "diagram_index": 2,
                "number": "1-2",
                "fen": FEN,
                "status": "verified",
                "confidence": 1.0,
                "diagram_bbox": [200, 10, 100, 100],
                "piece_cells": [],
                "extraction_notes": "checked",
            },
        ],
    }
    payload.update(overrides)
    return payload


def write_export(tmp_path, payload):
    path = tmp_path / "book.json"
    path.write_text(json.dumps(payload), encoding="utf-8")
    return path


def test_import_book_creates_and_is_idempotent(tmp_path):
    path = write_export(tmp_path, export())
    call_command("import_book_json", str(path))

    book = Book.objects.get(slug="test-book")
    assert book.title == "Test Book"
    assert book.calibration_status == Book.Calibration.READY
    assert book.calibration.data["numbering"]["sort"] == "position"
    assert book.pages.count() == 1
    page = PageImage.objects.get(book=book, page_number=10)
    assert page.image.name == "books/pages/test/p010.png"
    assert list(book.puzzles.order_by("number").values_list("number", flat=True)) == [
        "1-1",
        "1-2",
    ]

    # user-facing counters survive a re-import
    puzzle = book.puzzles.get(number="1-1")
    puzzle.attempts = 3
    puzzle.save(update_fields=["attempts"])

    call_command("import_book_json", str(path))
    assert book.puzzles.count() == 2
    puzzle.refresh_from_db()
    assert puzzle.attempts == 3


def test_import_book_does_not_overwrite_without_force(tmp_path):
    path = write_export(tmp_path, export())
    call_command("import_book_json", str(path))
    puzzle = Puzzle.objects.get(book__slug="test-book", number="1-1")
    puzzle.fen = FEN.replace(" w ", " b ")
    puzzle.save(update_fields=["fen"])

    call_command("import_book_json", str(path))
    puzzle.refresh_from_db()
    assert " b " in puzzle.fen

    call_command("import_book_json", str(path), "--force")
    puzzle.refresh_from_db()
    assert " w " in puzzle.fen


def test_import_book_rejects_unknown_page(tmp_path):
    payload = export()
    payload["puzzles"][0]["page"] = 999
    path = write_export(tmp_path, payload)
    with pytest.raises(CommandError, match="unknown page"):
        call_command("import_book_json", str(path))


def test_import_renames_previous_slug(tmp_path):
    old = Book.objects.create(slug="test-book", title="Old title")
    page = PageImage.objects.create(book=old, page_number=1, image="x.png")
    existing = Puzzle.objects.create(
        book=old,
        page=page,
        diagram_index=1,
        number="1",
        fen=FEN,
        status=Puzzle.Status.VERIFIED,
    )

    payload = export()
    payload["book"]["slug"] = "test-book-2"
    payload["book"]["title"] = "New title"
    payload["book"]["previous_slugs"] = ["test-book"]
    path = write_export(tmp_path, payload)

    call_command("import_book_json", str(path))

    assert not Book.objects.filter(slug="test-book").exists()
    book = Book.objects.get(slug="test-book-2")
    assert book.title == "New title"
    assert book.puzzles.count() == 3  # existing page puzzle + two imported ones
    assert book.puzzles.filter(pk=existing.pk).exists()


def test_import_page_less_book(tmp_path):
    payload = export()
    payload["pages"] = []
    for index, puzzle in enumerate(payload["puzzles"], start=1):
        puzzle["page"] = None
        puzzle["diagram_index"] = index
        puzzle["number"] = f"01-{index:02d}"
    path = write_export(tmp_path, payload)

    call_command("import_book_json", str(path))
    book = Book.objects.get(slug="test-book")
    assert book.pages.count() == 0
    assert list(
        book.puzzles.order_by("diagram_index").values_list("number", flat=True)
    ) == ["01-01", "01-02"]
    assert set(book.puzzles.values_list("page_id", flat=True)) == {None}

    call_command("import_book_json", str(path))
    assert book.puzzles.count() == 2
