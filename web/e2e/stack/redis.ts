import { execFileSync } from "node:child_process";
import type { Page } from "@playwright/test";
import { storedUser } from "../signedIn";

const SWEEP = `
import os
import time

from redis import Redis
from rq import Queue

redis = Redis.from_url(os.environ["REDIS_URL"])
queues = [Queue(name, connection=redis) for name in ("sync", "analysis")]
for queue in queues:
    queue.empty()
deadline = time.monotonic() + 60
while time.monotonic() < deadline and any(q.started_job_registry.count for q in queues):
    time.sleep(0.5)
for pattern in ("rl:*", "rq:*"):
    for key in redis.scan_iter(pattern):
        redis.delete(key)
`;

const LEAVE_REVIEWS = `
import os
import sys
from datetime import UTC, datetime
from uuid import UUID

from redis import Redis

from app.limits import REVIEWS_PER_DAY
from app.reviews import day_key, seconds_left

now = datetime.now(UTC)
Redis.from_url(os.environ["REDIS_URL"]).set(
    day_key(UUID(sys.argv[1]), now),
    REVIEWS_PER_DAY - int(sys.argv[2]),
    ex=seconds_left(now),
)
`;

function runPython(code: string, ...args: string[]) {
  execFileSync(
    "uv",
    ["run", "--env-file", "../.env", "python", "-c", code, ...args],
    {
      cwd: "../backend",
      encoding: "utf8",
      stdio: ["ignore", "pipe", "inherit"],
    },
  );
}

export function sweepRedis() {
  runPython(SWEEP);
}

export async function leaveReviews(page: Page, left: number) {
  const user = await storedUser(page);
  if (user === null) throw new Error("Nobody is signed in on this page");
  runPython(LEAVE_REVIEWS, user, String(left));
}
