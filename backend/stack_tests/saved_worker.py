import sys

from app.worker import start
from stack_tests.saved_answers import SavedSpawnWorker, SavedWorker

if __name__ == "__main__":
    start(SavedSpawnWorker if sys.platform == "darwin" else SavedWorker, "sync")
