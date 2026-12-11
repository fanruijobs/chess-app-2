"""One-off: list training sets and how many Dvoretsky items each contains."""

from training.models import TrainingSet

for training_set in TrainingSet.objects.select_related("owner").order_by("id"):
    dvoretsky = training_set.items.filter(puzzle__book__slug="dvoretsky").count()
    print(
        training_set.pk,
        training_set.owner.username,
        "items=%d" % training_set.items.count(),
        "dvoretsky=%d" % dvoretsky,
        repr(training_set.name),
    )
