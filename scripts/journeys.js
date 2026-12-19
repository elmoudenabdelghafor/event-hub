import http from "k6/http";
import { sleep } from "k6";
import exec from "k6/execution";
import { Trend, Rate } from "k6/metrics";

const booking = new Trend("booking_ms");
const paid = new Trend("payment_ms");
const holds = new Rate("booking_ok");
const payments = new Rate("payment_ok");
function scenario(vus, iterations) {
  return { executor: "shared-iterations", vus, iterations, maxDuration: "4m" };
}
export const options = { scenarios: {
  A: flash ? scenario(6, 30) : scenario(1, 10),
  B: scenario(1, 10),
} };

export default function () {
  const tenant = exec.scenario.name;
  const {token, hold} = fixture[tenant];
  const opts = {headers: {Authorization: "Bearer " + token, "Content-Type":"application/json"}, timeout:"12s"};
  const base = "http://gateway:8000/api/";
  let start = Date.now();
  const r = http.post(base+"holds", JSON.stringify(hold), opts);
  booking.add(Date.now()-start, {tenant});
  holds.add(r.status === 201, {tenant});
  if (r.status !== 201) return;
  const url = base+"orders/"+r.json("order_id");
  start = Date.now();
  const p = http.post(url+"/pay", '{"mode":"success"}', opts);
  let state = "";
  while (p.status === 202 && Date.now()-start < 30000) {
    sleep(0.35);
    const status = http.get(url, opts);
    if (status.status !== 200) break;
    state = status.json("status");
    if (["Failed","Expired","Refunded","TicketsIssued","Cancelled"].includes(state)) break;
  }
  paid.add(Date.now()-start, {tenant});
  // This workload sends only the success mode. No user declines are generated.
  payments.add(state === "TicketsIssued", {tenant});
}
