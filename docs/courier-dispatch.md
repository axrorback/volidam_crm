# Courier dispatch

Code: `backend/apps/dispatch/` (`engine.py`, `services.py`, `routing.py`, `tasks.py`). All tunables live in `SystemSettings` (Admin → Settings → Dispatch) and take effect within 30 s.

## When dispatch runs

* An order enters `READY_FOR_DISPATCH` (automatically after confirmation when `auto_ready_for_dispatch` is on, or when staff marks it ready). Click orders are not dispatched before payment unless `allow_dispatch_before_click_payment` is enabled.
* `dispatch_sweep` every 10 s: expires overdue offers and retries undispatched orders.
* After a rejection, expiry, courier release, or courier going offline (policy `REASSIGN`).

`run_dispatch(order_id)` locks the order (`SELECT … FOR UPDATE SKIP LOCKED`), skips it if it already has a courier or a pending offer, and is safe to call repeatedly.

## Candidate selection

For each radius in `dispatch_radii_km` (default `[1, 2, 5]` km), in ascending order, couriers must be:

* `is_online`, `is_authorized`, user active;
* with a location fresher than `courier_location_stale_seconds` (default 180 s) within the radius (PostGIS `dwithin` on the delivery point);
* not previously rejected/expired for this order;
* below `max_active_orders` and with free capacity (`vehicle_capacity_liters` − volume of active orders) ≥ order volume.

The first radius that yields candidates wins. Candidates are ranked by

```
score = score_weight_distance × distance_km + score_weight_workload × active_orders   (lower is better)
```

The top `offer_fanout` couriers (default 3) receive an offer that expires after `offer_ttl_seconds` (default 30 s). If nobody qualifies, admins get one `admin.alert` / push ("no courier") per order.

## Batching (neighbourhood orders)

For the best candidate only, `plan_batch` greedily adds other unassigned `READY_FOR_DISPATCH` orders from the same warehouse when **all** hold:

| Constraint | Setting (default) |
|---|---|
| Within distance of the first order | `batch_max_point_distance_km` (1 km) |
| Batch size | `batch_max_size` (3) |
| Total volume fits the courier's free capacity | vehicle capacity |
| Same general direction from origin | `batch_max_bearing_deviation_deg` (60°) |
| Extra route time vs. single delivery | `batch_max_additional_minutes` (10 min) at `batch_average_speed_kmh` (20 km/h) |

Stops are ordered with a nearest-neighbour heuristic (`routing.plan`), passing through the warehouse first when it `requires_pickup`. Distances are straight-line (haversine); there is no road-network routing.

## Accepting an offer (race safety)

`POST /courier/offers/{id}/accept/` runs in one transaction:

1. lock the offer and the courier profile; check authorised, online, not expired;
2. lock **all** orders in the offer (ordered by PK to avoid deadlocks) and check each is still `READY_FOR_DISPATCH` with no courier;
3. check capacity, assign, transition to `ACCEPTED`, emit `courier.accepted`;
4. withdraw every other pending offer for those orders (`offer.withdrawn`).

If another courier won, the offer becomes `SUPERSEDED` and the API returns `409 ORDER_ALREADY_ASSIGNED`. Expired → `409 OFFER_EXPIRED`.

## Admin override

`POST /admin/orders/{id}/assign/` assigns or reassigns a specific courier (even outside the radius). This creates an `ASSIGNMENT` offer; the order is `ASSIGNED` until the courier accepts (`accept-assignment`) or rejects (`reject-assignment`) within `assignment_accept_timeout_seconds`. Every override is audited.

## Courier lifecycle effects

* **Go offline**: pending offers expire; active orders follow `offline_active_order_policy` — `KEEP` (default) or `REASSIGN` (orders not yet picked up go back to dispatch).
* **Release**: `POST /courier/orders/{id}/release/` with a reason, before pickup only; order returns to dispatch.
* **Inactive**: `check_inactive_couriers` alerts admins when an online courier with active orders sends no location for `courier_inactive_alert_minutes`.
* **Revoked**: sessions revoked, offers withdrawn, cannot log in.

## Order statuses

```mermaid
stateDiagram-v2
  [*] --> PENDING_PAYMENT: Click checkout
  [*] --> CONFIRMED: Cash checkout
  PENDING_PAYMENT --> CONFIRMED: payment.click event
  PENDING_PAYMENT --> CANCELLED
  CONFIRMED --> PREPARING
  CONFIRMED --> READY_FOR_DISPATCH
  PREPARING --> READY_FOR_DISPATCH
  READY_FOR_DISPATCH --> ACCEPTED: offer accepted
  READY_FOR_DISPATCH --> ASSIGNED: admin assigns
  ASSIGNED --> ACCEPTED
  ASSIGNED --> READY_FOR_DISPATCH: rejected / timeout
  ACCEPTED --> READY_FOR_DISPATCH: released
  ACCEPTED --> PICKED_UP
  PICKED_UP --> ON_THE_WAY
  ON_THE_WAY --> DELIVERED: proof accepted
  PICKED_UP --> FAILED_DELIVERY
  ON_THE_WAY --> FAILED_DELIVERY
  FAILED_DELIVERY --> RETURNED
  CONFIRMED --> CANCELLED
  PREPARING --> CANCELLED
  READY_FOR_DISPATCH --> CANCELLED
  ASSIGNED --> CANCELLED
  ACCEPTED --> CANCELLED: admin only
```

Transitions are enforced centrally in `apps/orders/state_machine.py`; anything else returns `409 INVALID_STATUS_TRANSITION`. Every transition writes `OrderStatusHistory` (actor, comment, timestamp).
