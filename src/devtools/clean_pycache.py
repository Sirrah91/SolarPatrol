import os
import shutil


def clean_pycache(src_dir: str) -> None:
    print("Cleaning __pycache__...")
    for root, dirs, _ in os.walk(src_dir):
        for d in dirs:
            if d == "__pycache__":
                shutil.rmtree(os.path.join(root, d), ignore_errors=True)
