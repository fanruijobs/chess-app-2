"""Tests for removing one book's items from training sets."""

import pytest
from django.core.management import call_command

from books.models import Book, PageImage, Puzzle
from training.models import TrainingSet, TrainingSetItem

pytestmark = pytest.mark.django_db

FEN = "r1bqkbnr/pppp1ppp/2n5/4p3/4P3/5N2/PPPP1PPP/RNBQKB1R w KQkq - 2 3"


@pytest.fixture
def mixed_set(owner):
    book = Book.objects.create(title="Dvoretsky", slug="dvoretsky")
    other = Book.objects.create(title="Other", slug="other")
    page = PageImage.objects.create(book=book, page_number=19, image="x.png")
    other_page = PageImage.objects.create(book=other, page_number=1, image="y.png")
    training_set = TrainingSet.objects.create(
        name="18/25 woodpecker-1 att. 4", owner=owner
    )
    items = []
    for index, (source, label) in enumerate(
        [
            (other, "1"),
            (book, "1-1"),
            (other, "2"),
            (book, "1-2"),
        ],
        start=1,
    ):
        puzzle = Puzzle.objects.create(
            book=source,
            page=page if source == book else other_page,
            diagram_index=index,
            number=label,
            fen=FEN,
            status=Puzzle.Status.VERIFIED,
            confidence=1.0,
        )
        items.append(
            TrainingSetItem.objects.create(
                training_set=training_set,
                puzzle=puzzle,
                fen=FEN,
                label=label,
                order=index,
            )
        )
    return training_set, items, book, other


def test_dry_run_does_not_delete(mixed_set):
    training_set, items, _, _ = mixed_set
    call_command(
        "remove_book_items_from_sets",
        "--book",
        "dvoretsky",
        "--name",
        "woodpecker-1 att.4",
        "--owner",
        training_set.owner.username,
    )
    assert training_set.items.count() == 4


def test_apply_deletes_only_book_items_and_renumbers(mixed_set):
    training_set, items, book, other = mixed_set
    call_command(
        "remove_book_items_from_sets",
        "--book",
        "dvoretsky",
        "--name",
        "woodpecker-1 att.4",
        "--owner",
        training_set.owner.username,
        "--apply",
    )
    remaining = list(training_set.items.order_by("order", "id"))
    assert [item.label for item in remaining] == ["1", "2"]
    assert [item.order for item in remaining] == [1, 2]
    assert training_set.items.filter(puzzle__book=book).count() == 0
    assert training_set.items.filter(puzzle__book=other).count() == 2


def test_owner_filter(mixed_set, django_user_model):
    training_set, _, _, _ = mixed_set
    other_user = django_user_model.objects.create_user("someone", password="pw")
    call_command(
        "remove_book_items_from_sets",
        "--book",
        "dvoretsky",
        "--name",
        "woodpecker-1 att.4",
        "--owner",
        other_user.username,
        "--apply",
    )
    assert training_set.items.count() == 4
