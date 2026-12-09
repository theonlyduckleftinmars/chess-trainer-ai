import sys

from app.worker import start
from stack_tests.saved_answers import SavedSpawnWorker, SavedWorker

if __name__ == "__main__":
    start(
        "sync",
        lambda environment: (
            SavedSpawnWorker if sys.platform == "darwin" else SavedWorker
        ),
    )
