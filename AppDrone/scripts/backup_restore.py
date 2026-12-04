"""Coordinated local backup and isolated restoration. Never restores over the main project.

No credentials or private record contents are printed. SECRET_KEY must be retained separately.
"""

import argparse
from datetime import datetime, timezone
import hashlib
import json
import os
from pathlib import Path
import re
import subprocess
import tarfile
import tempfile

ROOT = Path(__file__).resolve().parents[1]


def compose(args, project, restore=False):
    result = [
        "docker",
        "compose",
        "--env-file",
        str(Path(args.env_file).resolve()),
        "-p",
        project,
        "-f",
        str(ROOT / "docker-compose.yml"),
    ]
    if restore:
        result += ["-f", str(ROOT / "docker-compose.test.yml")]
    return result


def run(command, **kwargs):
    result = subprocess.run(command, check=False, stderr=subprocess.PIPE, **kwargs)
    if result.returncode:
        # Native diagnostics can contain DSNs. Print only a bounded operation label.
        raise RuntimeError(
            f"Échec de l’opération {command[0]} (code {result.returncode}). Vérifiez les journaux locaux sans publier vos secrets."
        )
    return result


def sql(prefix, query, env=None):
    command = prefix + [
        "exec",
        "-T",
        "db",
        "sh",
        "-c",
        'exec psql -U "$POSTGRES_USER" -d "$POSTGRES_DB" -At -v ON_ERROR_STOP=1 -c "$1"',
        "psql",
        query,
    ]
    return run(command, stdout=subprocess.PIPE, env=env).stdout.decode().strip()


def counts(prefix, env=None):
    names = sql(
        prefix,
        "SELECT tablename FROM pg_tables WHERE schemaname='public' ORDER BY tablename",
        env,
    ).splitlines()
    if not names:
        return {}
    if any(not re.fullmatch(r"[A-Za-z_][A-Za-z_0-9]*", n) for n in names):
        raise RuntimeError("Nom de table inattendu.")
    query = " UNION ALL ".join(
        f"SELECT '{n}', count(*) FROM public.\"{n}\"" for n in names
    )
    return {
        row.split("|")[0]: int(row.split("|")[1])
        for row in sql(prefix, query, env).splitlines()
    }


def sha(path):
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for part in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(part)
    return digest.hexdigest()


def inventory(path):
    files = {}
    with tarfile.open(path, "r:*") as archive:
        for member in archive:
            name = Path(member.name)
            if (
                name.is_absolute()
                or ".." in name.parts
                or member.issym()
                or member.islnk()
            ):
                raise RuntimeError("Archive de fichiers non sûre.")
            if member.isdir():
                continue
            if not member.isfile():
                raise RuntimeError(
                    "Type de fichier non pris en charge dans la sauvegarde."
                )
            stream = archive.extractfile(member)
            digest = hashlib.sha256()
            for part in iter(lambda: stream.read(1024 * 1024), b""):
                digest.update(part)
            files[str(name)] = digest.hexdigest()
    return files


def capture_files(prefix, destination, env=None):
    with destination.open("wb") as stream:
        run(
            prefix
            + [
                "run",
                "--rm",
                "-T",
                "--no-deps",
                "--entrypoint",
                "tar",
                "api",
                "-C",
                "/app/data",
                "-czf",
                "-",
                ".",
            ],
            stdout=stream,
            env=env,
        )


def backup(args):
    destination = Path(args.directory).resolve()
    destination.mkdir(parents=True, exist_ok=False, mode=0o700)
    prefix = compose(args, args.project, restore=args.shared_images)
    running = bool(
        run(
            prefix + ["ps", "--status", "running", "-q", "api"], stdout=subprocess.PIPE
        ).stdout.strip()
    )
    try:
        if running:
            run(prefix + ["stop", "api"], stdout=subprocess.PIPE)
        manifest = {
            "format_version": 1,
            "created_at": datetime.now(timezone.utc).isoformat(),
            "source_project": args.project,
            "counts": counts(prefix),
        }
        with (destination / "database.dump").open("wb") as stream:
            run(
                prefix
                + [
                    "exec",
                    "-T",
                    "db",
                    "sh",
                    "-c",
                    'exec pg_dump -U "$POSTGRES_USER" -d "$POSTGRES_DB" -Fc',
                ],
                stdout=stream,
            )
        capture_files(prefix, destination / "files.tar.gz")
        manifest["private_files"] = inventory(destination / "files.tar.gz")
        manifest["sha256"] = {
            n: sha(destination / n) for n in ("database.dump", "files.tar.gz")
        }
        (destination / "manifest.json").write_text(json.dumps(manifest, indent=2))
        for p in destination.iterdir():
            p.chmod(0o600)
        print(f"Sauvegarde coordonnée créée : {destination}")
        print(
            f"Tables : {len(manifest['counts'])} ; fichiers privés : {len(manifest['private_files'])}."
        )
    finally:
        if running:
            run(prefix + ["start", "api"], stdout=subprocess.PIPE)


def verify(args):
    directory = Path(args.directory).resolve()
    manifest = json.loads((directory / "manifest.json").read_text())
    if manifest.get("format_version") != 1:
        raise RuntimeError("Format de sauvegarde inconnu.")
    for name in ("database.dump", "files.tar.gz"):
        if manifest["sha256"].get(name) != sha(directory / name):
            raise RuntimeError(f"Empreinte invalide : {name}.")
    if inventory(directory / "files.tar.gz") != manifest["private_files"]:
        raise RuntimeError("Inventaire privé différent du manifeste.")
    return directory, manifest


def restore(args):
    if not args.project.startswith("residia-restore-") or args.project == "residia":
        raise RuntimeError(
            "La restauration exige un projet distinct nommé residia-restore-*. Aucun écrasement de la base principale n’est permis."
        )
    directory, manifest = verify(args)
    prefix = compose(args, args.project, restore=True)
    env = {
        **os.environ,
        "WEB_PORT": str(args.web_port),
        "API_PORT": str(args.api_port),
        "FRONTEND_URL": f"http://localhost:{args.web_port}",
        "DEMO_SEED": "false",
        "ENVIRONMENT": "development",
        "SMTP_HOST": "",
    }
    if run(
        prefix + ["ps", "--status", "running", "-q", "api"],
        stdout=subprocess.PIPE,
        env=env,
    ).stdout.strip():
        raise RuntimeError(
            "L’API cible est déjà démarrée. Utilisez un nouveau projet de restauration."
        )
    run(
        prefix + ["up", "-d", "--wait", "--wait-timeout", "60", "db"],
        stdout=subprocess.PIPE,
        env=env,
    )
    if counts(prefix, env):
        raise RuntimeError(
            "La base cible contient déjà des tables. Choisissez un projet neuf ; aucune donnée n’a été remplacée."
        )
    with tempfile.TemporaryDirectory(prefix="residia-restore-empty-") as temp:
        existing = Path(temp) / "files.tar.gz"
        capture_files(prefix, existing, env)
        if inventory(existing):
            raise RuntimeError(
                "Le volume de fichiers cible n’est pas vide. Choisissez un projet neuf."
            )
    with (directory / "database.dump").open("rb") as stream:
        run(
            prefix
            + [
                "exec",
                "-T",
                "db",
                "sh",
                "-c",
                'exec pg_restore --single-transaction --exit-on-error --no-owner -U "$POSTGRES_USER" -d "$POSTGRES_DB"',
            ],
            stdin=stream,
            stdout=subprocess.PIPE,
            env=env,
        )
    if counts(prefix, env) != manifest["counts"]:
        raise RuntimeError(
            "Les nombres de lignes restaurés ne correspondent pas à la sauvegarde."
        )
    with (directory / "files.tar.gz").open("rb") as stream:
        run(
            prefix
            + [
                "run",
                "--rm",
                "-T",
                "--no-deps",
                "--entrypoint",
                "tar",
                "api",
                "-C",
                "/app/data",
                "-xzf",
                "-",
            ],
            stdin=stream,
            stdout=subprocess.PIPE,
            env=env,
        )
    with tempfile.TemporaryDirectory(prefix="residia-restore-verify-") as temp:
        captured = Path(temp) / "files.tar.gz"
        capture_files(prefix, captured, env)
        if inventory(captured) != manifest["private_files"]:
            raise RuntimeError(
                "Les fichiers restaurés ne correspondent pas aux empreintes sauvegardées."
            )
    run(
        prefix + ["up", "-d", "--no-build", "--wait", "--wait-timeout", "60"],
        stdout=subprocess.PIPE,
        env=env,
    )
    after = counts(prefix, env)
    for name, count in manifest["counts"].items():
        if name != "alembic_version" and after.get(name, 0) < count:
            raise RuntimeError(f"Perte de lignes détectée dans {name}.")
    result = {
        "restored_at": datetime.now(timezone.utc).isoformat(),
        "target_project": args.project,
        "source_counts": manifest["counts"],
        "restored_counts": after,
        "files_verified": len(manifest["private_files"]),
        "health": "docker_healthchecks_passed",
    }
    (directory / f"restore-check-{args.project}.json").write_text(
        json.dumps(result, indent=2)
    )
    print(
        f"Restauration vérifiée sur {args.project} : lignes préservées, empreintes des fichiers identiques et services sains."
    )
    print(f"Instance isolée : http://localhost:{args.web_port}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(
        description="Sauvegarde coordonnée PostgreSQL/fichiers et restauration isolée."
    )
    parser.add_argument("operation", choices=["backup", "verify", "restore"])
    parser.add_argument("--directory", required=True)
    parser.add_argument("--project", default="residia")
    parser.add_argument("--env-file", default=str(ROOT / ".env"))
    parser.add_argument(
        "--shared-images",
        action="store_true",
        help="Utiliser les images residia-api/web pour une sauvegarde d’instance isolée.",
    )
    parser.add_argument("--web-port", type=int, default=8082)
    parser.add_argument("--api-port", type=int, default=8002)
    args = parser.parse_args()
    try:
        if args.operation == "backup":
            backup(args)
        elif args.operation == "restore":
            restore(args)
        else:
            _, manifest = verify(args)
            print(
                f"Intégrité vérifiée : {len(manifest['counts'])} tables, {len(manifest['private_files'])} fichiers."
            )
    except (RuntimeError, OSError, ValueError) as exc:
        raise SystemExit(str(exc))
