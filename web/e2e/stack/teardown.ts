import { sweepRedis } from "./redis";

export default function teardown() {
  sweepRedis();
}
