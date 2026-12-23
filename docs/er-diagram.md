# ER diagram

Main entities and relationships. Full field lists: [database-schema.md](database-schema.md).

```mermaid
erDiagram
  User ||--o| CourierProfile : "courier_profile"
  User ||--o{ Address : owns
  User ||--o{ UserSession : "device sessions"
  User ||--o| Cart : has
  Cart ||--o{ CartItem : contains
  CartItem }o--|| Product : references
  Category ||--o{ Category : parent
  Category ||--o{ Product : groups
  Product ||--o{ ProductImage : images
  Warehouse ||--o{ Stock : holds
  Product ||--o{ Stock : stocked
  Stock ||--o{ StockMovement : history
  User ||--o{ Order : "customer"
  User ||--o{ Order : "courier"
  Warehouse ||--o{ Order : fulfils
  Order ||--o{ OrderItem : lines
  Order ||--o{ OrderStatusHistory : history
  Order ||--o{ Payment : payments
  Payment ||--o{ PaymentEvent : events
  User ||--o{ BalanceEntry : "debts and overpayments"
  Order ||--o{ BalanceEntry : "cash difference"
  Order ||--o{ DispatchOfferOrder : offered
  DispatchOffer ||--o{ DispatchOfferOrder : includes
  User ||--o{ DispatchOffer : "courier"
  Order ||--o{ DeliveryProof : proofs
  Order ||--o| Rating : "customer rating"
  User ||--o{ TelegramAccount : "one per bot"
  User ||--o{ CourierShift : shifts
  User ||--o{ CourierLocation : "location history"
  User ||--o{ Device : "push devices"
  User ||--o{ Notification : receives
  Broadcast ||--o{ PushLog : results
  User ||--o{ Conversation : "requester"
  User ||--o{ Conversation : "assigned operator"
  Conversation }o--o| Order : about
  Conversation ||--o{ Message : messages
  User ||--o{ AuditLog : actor
  OutboxEvent ||..o{ ProcessedEvent : "consumed (by event_id)"
```

Notes

* `SystemSettings` is a single-row table (id = 1) cached in Redis for 30 s.
* `Order.delivery_address` is a JSON snapshot so editing an address never rewrites history; `delivery_location` is a PostGIS point.
* `DispatchOffer` ↔ `Order` is many-to-many through `DispatchOfferOrder` (batched offers carry a stop sequence).
* `IdempotencyRecord` stores the response of idempotent endpoints per user + key.
