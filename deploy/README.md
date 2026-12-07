# Deployment

Target: a single EC2 box (Ubuntu 24.04) at `3.107.245.75`, serving on **port 8888**.

```
browser :8888 ──> nginx
                   ├── /app/      → frontend_dist/app/ (React training UI)
                   ├── /api/      → gunicorn 127.0.0.1:8001 → training Django
                   ├── /static/   → /home/ubuntu/chess-app/staticfiles/
                   ├── /media/    → /home/ubuntu/chess-app/media/
                   ├── /train-sets/, /rework/ → redirect to /app/
                   └── /          → gunicorn 127.0.0.1:8000 → legacy Django
                                                       │
Postgres 16 (127.0.0.1:5432, scram-sha-256, role+db `chessapp`) <──┘
```

The two gunicorn services share the same PostgreSQL database and session table:

- `chess-app.service` — legacy: players/games/analysis, books, review/FEN editing,
  bad FENs, admin, auth, static/media.
- `chess-training.service` — training API only (`config.settings_training_deploy`
  + `config.urls_training`); exposes `/api/` and the training PDF endpoint.
- The React training UI is static under `/app/`; the legacy training URLs redirect
  to it.

## Files here

| File | Installed to |
| --- | --- |
| `chess-app.service` | `/etc/systemd/system/chess-app.service` (legacy, `:8000`) |
| `chess-training.service` | `/etc/systemd/system/chess-training.service` (training API, `:8001`) |
| `nginx-chess-app.conf` | `/etc/nginx/sites-available/chess-app` (symlinked into `sites-enabled/`) |

## Two things that are easy to get wrong

**1. The security group must allow TCP 8888.** Until it does, the port times out
from the internet even though everything on the box looks healthy. From inside
the instance `curl http://127.0.0.1:8888/` works regardless — that only proves
nginx is up, not that it is reachable.

**2. `/home/ubuntu` must be traversable by `www-data`.** It ships as mode `750`,
so nginx cannot reach the app directory and every `/static/` request returns
**403** with `open() ... failed (13: Permission denied)` in
`/var/log/nginx/error.log`. Fix with:

```bash
sudo chmod o+x /home/ubuntu   # traverse only — the directory still can't be listed
```

`o+x` without `o+r` lets nginx walk into known paths without being able to list
the directory, and `.env` stays mode `600` so it remains unreadable.

## Settings

- `config/settings_deploy.py` imports the dev settings and overrides only what
  must differ: `DEBUG=False`, the Postgres database, `STATIC_ROOT`, the Linux
  `STOCKFISH_PATH`, and `ALLOWED_HOSTS`/`CSRF_TRUSTED_ORIGINS` for `:8888`.
  `config.settings_training` / `config.settings_training_deploy` use the same
  settings but point `ROOT_URLCONF` at `config.urls_training` (API only).
  Select the production settings with `DJANGO_SETTINGS_MODULE=config.settings_deploy`
  or `config.settings_training_deploy`.

Secrets live in `/home/ubuntu/chess-app/.env` (mode 600, not in the repo).
The deploy settings read `POSTGRES_PASSWORD` and friends from there.

The training-only service uses `config.settings_training_deploy`, which inherits
the deploy settings but changes `ROOT_URLCONF` to `config.urls_training`.

The React app is built in CI into `frontend_dist/app/` and served by nginx;
no Node runtime is needed on the server.

## Redeploying

```bash
# 1. From the dev machine — tracked + uncommitted files, nothing gitignored.
COPYFILE_DISABLE=1 git ls-files -co --exclude-standard -z \
  | COPYFILE_DISABLE=1 tar --null -T - -czf /tmp/chess-app-src.tgz
scp -i ~/Downloads/r-ec2.pem /tmp/chess-app-src.tgz ubuntu@3.107.245.75:/tmp/

# 2. On the instance.
cd /home/ubuntu/chess-app
tar xzf /tmp/chess-app-src.tgz          # .env and chessdata-fixture.json are preserved
.venv/bin/pip install -r requirements-deploy.txt
DJANGO_SETTINGS_MODULE=config.settings_deploy .venv/bin/python manage.py migrate
DJANGO_SETTINGS_MODULE=config.settings_deploy .venv/bin/python manage.py collectstatic --noinput
sudo install -m 0644 deploy/chess-training.service /etc/systemd/system/chess-training.service
sudo systemctl daemon-reload
sudo systemctl enable --now chess-training
sudo systemctl restart chess-app
sudo install -m 0644 deploy/nginx-chess-app.conf /etc/nginx/sites-available/chess-app
sudo nginx -t && sudo systemctl reload nginx
```

`COPYFILE_DISABLE=1` matters: without it macOS `bsdtar` embeds `._*` AppleDouble
resource-fork members that GNU tar then unpacks as thousands of junk files.

## Refreshing data from a local SQLite database

```bash
# Local. Exclude the tables migrations rebuild, and sessions/log entries.
python manage.py dumpdata --natural-foreign --natural-primary \
  -e contenttypes -e auth.permission -e sessions -e admin.logentry \
  -o /tmp/chessdata.json
scp -i ~/Downloads/r-ec2.pem /tmp/chessdata.json ubuntu@3.107.245.75:/tmp/

# Remote. loaddata does NOT advance Postgres sequences — reset them or the
# next INSERT collides on the primary key.
cd /home/ubuntu/chess-app
.venv/bin/python manage.py flush --noinput    # destructive: wipes current rows
.venv/bin/python manage.py loaddata /tmp/chessdata.json
.venv/bin/python manage.py shell -c "
from django.core.management import call_command
from django.db import connection
sql = call_command('sqlsequencereset', 'auth','chessdata','books','training','analysis')
with connection.cursor() as c: c.execute(sql)"
```

## Pulling training data back from the instance

Training marks are made on the box, so deploy is the source of truth for
them; the local SQLite copy can be refreshed without touching the other
apps. The two databases do **not** share `auth.User` PKs (fanrui89 is 1 on
the instance, 2 locally), so dump with natural foreign keys or every set
lands on the wrong owner:

```bash
# On the instance.
cd /home/ubuntu/chess-app
DJANGO_SETTINGS_MODULE=config.settings_deploy .venv/bin/python manage.py \
  dumpdata --natural-foreign --indent 1 training -o /tmp/training_sync.json
# scp it down; locally, back up db.sqlite3 first, delete all training rows
# (TrainingSet / TrainingSetItem / TrainingAttempt), then:
.venv/bin/python manage.py loaddata /tmp/training_sync.json
```

Only `owner` needs a natural key — `books.Puzzle` / `analysis.TurningPoint`
have none, so they stay PKs, and those PKs do align between the two
databases. The JSON fixture truncates datetimes to milliseconds (harmless);
SQLite needs no sequence reset afterwards. `Puzzle.attempts/solved/failed`
counters are bumped by marking and are **not** part of this dump.

## Not deployed

`media/` (4.8 GB of scanned book pages) and `uploaded-books/` are gitignored and
were deliberately not copied, so the 1,828 `books.PageImage` rows point at files
that are not present — page images will 404 in the books app. Everything else
(games, puzzles, training sets, analysis) is intact. To populate later:

```bash
rsync -avz --progress -e "ssh -i ~/Downloads/r-ec2.pem" media/ ubuntu@3.107.245.75:/home/ubuntu/chess-app/media/
```

## Disk maintenance

The instance has a **6.8 GB root volume**, which is tight. A full disk causes
Postgres to panic (`No space left on device`) and the app to return 500s. The
deploy workflow purges the pip cache after installing dependencies. The server
also has a weekly cleanup job at `/etc/cron.weekly/chess-app-cleanup` that runs
`apt-get clean`, vacuums the journal to 100 MB, and removes
`/home/ubuntu/.cache/pip`.

Check space with:

```bash
ssh -i ~/Downloads/r-ec2.pem ubuntu@3.107.245.75 "df -h /; sudo du -x -h -d1 / | sort -h | tail"
```

For a permanent fix, grow the EBS root volume (e.g. 20 GB) and extend the
filesystem; the current 6.8 GB volume will keep needing cleanup.

