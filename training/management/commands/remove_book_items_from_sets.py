"""Remove all items sourced from one book from matching training sets.

Example (dry run):
  manage.py remove_book_items_from_sets --book dvoretsky \
      --name "woodpecker-1 att.4" --owner fanrui89

Add --apply to delete the matching items. Remaining items keep their order and
are renumbered contiguously; training attempts for the deleted items cascade.
Set names are matched case-insensitively with spaces/punctuation ignored, so
"woodpecker-1 att.4", "woodpecker-1 att. 4" and
"18/25 woodpecker-1 att.4" all match the same token.
"""

import re

from django.core.management.base import BaseCommand, CommandError
from django.db import transaction

from training.models import TrainingSet, TrainingSetItem


def normalize(value: str) -> str:
    return re.sub(r"[^a-z0-9]+", "", (value or "").lower())


class Command(BaseCommand):
    help = "Remove all items from one book from training sets matching a name."

    def add_arguments(self, parser):
        parser.add_argument("--book", required=True, help="book slug")
        parser.add_argument(
            "--name",
            action="append",
            required=True,
            help="set-name token; may be repeated (any match counts)",
        )
        parser.add_argument("--owner", help="limit to this username")
        parser.add_argument(
            "--apply",
            action="store_true",
            help="delete the matching items (default: dry run)",
        )

    def handle(self, *args, **options):
        book_slug = options["book"].strip()
        targets = [normalize(name) for name in options["name"] if normalize(name)]
        if not targets:
            raise CommandError("--name must contain at least one letter or digit")

        sets = TrainingSet.objects.all()
        if options["owner"]:
            sets = sets.filter(owner__username=options["owner"])

        matched = [
            training_set
            for training_set in sets.select_related("owner").order_by("id")
            if any(target in normalize(training_set.name) for target in targets)
        ]
        if not matched:
            self.stdout.write(
                self.style.WARNING(
                    f"no training sets match {options['name']!r} "
                    f"(owner={options['owner'] or 'any'})"
                )
            )
            return

        total_deleted = 0
        for training_set in matched:
            items = training_set.items.filter(puzzle__book__slug=book_slug)
            labels = list(items.order_by("order", "id").values_list("label", flat=True))
            total = training_set.items.count()
            self.stdout.write(
                f"set {training_set.pk} {training_set.name!r} "
                f"owner={training_set.owner.username} items={total} "
                f"{book_slug}={len(labels)}"
            )
            if not labels:
                continue

            if not options["apply"]:
                self.stdout.write(
                    "  would delete: " + ", ".join(label or "(blank)" for label in labels)
                )
                continue

            with transaction.atomic():
                deleted, _ = items.delete()
                remaining = list(
                    training_set.items.order_by("order", "id").only("pk", "order")
                )
                for index, item in enumerate(remaining, start=1):
                    if item.order != index:
                        item.order = index
                TrainingSetItem.objects.bulk_update(remaining, ["order"])
            total_deleted += deleted
            self.stdout.write(
                f"  deleted {deleted} item(s); remaining={training_set.items.count()}"
            )

        if options["apply"]:
            self.stdout.write(
                self.style.SUCCESS(
                    f"done: {len(matched)} set(s), deleted={total_deleted}"
                )
            )
        else:
            self.stdout.write("dry run only (pass --apply to delete)")
