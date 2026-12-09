import { execFileSync } from "node:child_process";

const SWEEP = `
import os
from redis import Redis

redis = Redis.from_url(os.environ["REDIS_URL"])
for pattern in ("rl:*", "rq:*"):
    for key in redis.scan_iter(pattern):
        redis.delete(key)
`;

export function sweepRedis() {
  execFileSync("uv", ["run", "--env-file", "../.env", "python", "-c", SWEEP], {
    cwd: "../backend",
    encoding: "utf8",
    stdio: ["ignore", "pipe", "inherit"],
  });
}
