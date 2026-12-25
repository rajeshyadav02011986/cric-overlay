import subprocess
import time

CHECK_EVERY_SEC = 30
FILES_TO_SYNC = ["score.txt"]

def has_changes():
    res = subprocess.run(["git", "status", "--porcelain"] + FILES_TO_SYNC, capture_output=True, text=True)
    return bool(res.stdout.strip())

def push_update():
    subprocess.run(["git", "add"] + FILES_TO_SYNC, check=False)
    subprocess.run(["git", "commit", "-m", "Update live score"], check=False)
    subprocess.run(["git", "push"], check=False)

print("Watching score.txt to auto-push to GitHub...")
while True:
    if has_changes():
        print("Score changed — pushing to GitHub...")
        push_update()
    time.sleep(CHECK_EVERY_SEC)
