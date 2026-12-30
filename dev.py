import os
import sys


def main():
    os.chdir("backend")
    os.environ.pop("VIRTUAL_ENV", None)
    flags = ["--env-file", ".env"] if os.path.isfile(".env") else []
    os.execvp("uv", ["uv", "run", *flags, "uvicorn", "main:app", "--reload", *sys.argv[1:]])
