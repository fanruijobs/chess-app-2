from .settings_deploy import *  # noqa: F401,F403

# Training-only production service: only /api/ is exposed.
ROOT_URLCONF = "config.urls_training"
