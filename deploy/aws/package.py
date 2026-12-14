"""Create an Elastic Beanstalk source ZIP using Git and the Python standard library."""

from hashlib import sha256
from pathlib import Path, PurePosixPath
import subprocess
from zipfile import ZipFile, ZipInfo, ZIP_DEFLATED

ROOT = Path(__file__).resolve().parents[2]
BUNDLE = ROOT / "output/workwell-aws.zip"
# Keep development environments, credentials, results, and unrelated research out.
INPUTS = (
    "deploy/aws/docker-compose.yml",
    "deploy/aws/.ebextensions/01-deployment.config",
    "deploy/aws/.platform/hooks/postdeploy/01-verify.sh",
    ".dockerignore",
    "backend/*.py", "backend/requirements*.txt", "backend/tests/*.py",
    "backend-php/Dockerfile", "backend-php/composer.json", "backend-php/composer.lock",
    "backend-php/apache.conf", "backend-php/workwell.ini", "backend-php/export.py",
    "backend-php/public/index.php", "backend-php/src/*.php", "backend-php/tests/*.php",
    "frontend/Dockerfile", "frontend/.dockerignore", "frontend/nginx.conf",
    "frontend/index.html", "frontend/package.json", "frontend/package-lock.json",
    "frontend/tsconfig.json", "frontend/vite.config.ts",
    "frontend/src/*.ts", "frontend/src/*.tsx", "frontend/src/*.css",
    "data/demo/workplace_research.json", "data/datasets/mental_health_burnout_tech_2026.csv",
    "data/models/turnover_pipeline.pkl", "data/notebooks/Mental_burnut_and_turn_over_latest.ipynb",
    "doc/research/*.pdf", "doc/media/*.mp4",
)


def package():
    tracked = subprocess.check_output(["git", "ls-files", "-z"], cwd=ROOT).decode().split("\0")
    paths = [PurePosixPath(name) for name in tracked if name]
    files = {}
    for pattern in INPUTS:
        matches = [p for p in paths if len(p.parts) == len(PurePosixPath(pattern).parts) and p.match(pattern)]
        if not matches:
            raise ValueError(f"No tracked files for {pattern}")
        for path in matches:
            source = ROOT / path
            if not source.is_file() or source.resolve() != source:
                raise ValueError(f"Missing file or symlink: {path}")
            name = str(path).removeprefix("deploy/aws/")
            if name in files:
                raise ValueError(f"Duplicate archive path: {name}")
            files[name] = source

    BUNDLE.parent.mkdir(exist_ok=True)
    with ZipFile(BUNDLE, "w") as archive:
        for name, source in sorted(files.items()):
            content = source.read_bytes()
            if content.startswith(b"version https://git-lfs.github.com/spec/"):
                raise ValueError(f"Missing Git LFS content for {name}")
            if source.suffix not in {".pkl", ".pdf", ".mp4", ".csv", ".ipynb"}:
                content = content.replace(b"\r\n", b"\n")
            entry = ZipInfo(name)
            entry.create_system = 3
            entry.external_attr = (0o100755 if name.endswith(".sh") else 0o100644) << 16
            archive.writestr(entry, content, compress_type=ZIP_DEFLATED, compresslevel=6)

    if BUNDLE.stat().st_size > 500_000_000:
        raise ValueError("Elastic Beanstalk source bundle exceeds 500 MB")
    with ZipFile(BUNDLE) as archive:
        if archive.testzip() or set(archive.namelist()) != set(files):
            raise ValueError("Failed to verify the source bundle")
    print(f"{len(files)} files, {BUNDLE.stat().st_size:,} bytes")
    print(f"{sha256(BUNDLE.read_bytes()).hexdigest()}  {BUNDLE.name}")


if __name__ == "__main__":
    package()
