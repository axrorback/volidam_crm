# Database schema

PostgreSQL 17 + PostGIS. Generated from the Django models (`apps.*.models`). Points are SRID 4326. Primary keys are UUIDs unless noted. All timestamps are timezone-aware (UTC). Relationships: [er-diagram.md](er-diagram.md).

Regenerate after model changes: `cd backend && PYTHONPATH=. uv run python tools/gen_schema_doc.py /tmp/schema.md`.


## common


### SystemSettings (`common_systemsettings`)

| Field | Type | Notes |
|---|---|---|
| `id` | PositiveSmallIntegerField | PK |
| `currency` | CharField |  |
| `delivery_fee` | DecimalField |  |
| `free_delivery_threshold` | DecimalField |  |
| `min_order_amount` | DecimalField |  |
| `unpaid_order_ttl_minutes` | PositiveIntegerField |  |
| `allow_dispatch_before_click_payment` | BooleanField |  |
| `auto_ready_for_dispatch` | BooleanField |  |
| `dispatch_radii_km` | JSONField |  |
| `offer_ttl_seconds` | PositiveIntegerField |  |
| `offer_fanout` | PositiveSmallIntegerField |  |
| `assignment_accept_timeout_seconds` | PositiveIntegerField |  |
| `courier_location_stale_seconds` | PositiveIntegerField |  |
| `courier_default_capacity_liters` | PositiveIntegerField |  |
| `courier_max_active_orders` | PositiveSmallIntegerField |  |
| `score_weight_distance` | FloatField |  |
| `score_weight_workload` | FloatField |  |
| `offline_active_order_policy` | CharField | choices: KEEP, REASSIGN |
| `batching_enabled` | BooleanField |  |
| `batch_max_size` | PositiveSmallIntegerField |  |
| `batch_max_point_distance_km` | FloatField |  |
| `batch_max_additional_minutes` | FloatField |  |
| `batch_max_bearing_deviation_deg` | FloatField |  |
| `batch_average_speed_kmh` | FloatField |  |
| `delivery_normal_threshold_m` | PositiveIntegerField |  |
| `delivery_warning_threshold_m` | PositiveIntegerField |  |
| `delivery_critical_requires_review` | BooleanField |  |
| `delivery_poor_accuracy_m` | PositiveIntegerField |  |
| `delivery_photo_required` | BooleanField |  |
| `delivery_location_required` | BooleanField |  |
| `delivery_photo_max_age_seconds` | PositiveIntegerField |  |
| `location_min_interval_seconds` | PositiveIntegerField |  |
| `location_persist_interval_seconds` | PositiveIntegerField |  |
| `location_max_accuracy_m` | PositiveIntegerField |  |
| `location_retention_days` | PositiveIntegerField |  |
| `courier_inactive_alert_minutes` | PositiveIntegerField |  |
| `default_low_stock_threshold` | PositiveIntegerField |  |
| `support_phone` | CharField |  |
| `updated_at` | DateTimeField |  |

### IdempotencyRecord (`common_idempotencyrecord`)

| Field | Type | Notes |
|---|---|---|
| `id` | BigAutoField | PK |
| `user` | ForeignKey | → User; indexed |
| `scope` | CharField |  |
| `key` | CharField |  |
| `request_hash` | CharField |  |
| `response_status` | PositiveSmallIntegerField | nullable |
| `response_body` | JSONField | nullable |
| `created_at` | DateTimeField |  |

Constraints: `uniq_idempotency_key`

## accounts


### User (`accounts_user`)

| Field | Type | Notes |
|---|---|---|
| `password` | CharField |  |
| `last_login` | DateTimeField | nullable |
| `is_superuser` | BooleanField |  |
| `id` | UUIDField | PK |
| `phone` | CharField | unique |
| `full_name` | CharField |  |
| `role` | CharField | indexed; choices: CUSTOMER, COURIER, OPERATOR, ADMIN, SUPERADMIN |
| `avatar` | FileField | nullable |
| `is_active` | BooleanField |  |
| `date_joined` | DateTimeField | indexed |
| `groups` | ManyToManyField | → Group |
| `user_permissions` | ManyToManyField | → Permission |

Indexes: `accounts_us_role_2b136f_idx`

## telegram_accounts


### TelegramAccount (`telegram_accounts_telegramaccount`)

| Field | Type | Notes |
|---|---|---|
| `created_at` | DateTimeField | indexed |
| `updated_at` | DateTimeField |  |
| `id` | UUIDField | PK |
| `user` | ForeignKey | → User; indexed |
| `bot` | CharField | choices: customer, courier |
| `telegram_id` | BigIntegerField |  |
| `username` | CharField |  |
| `is_blocked` | BooleanField |  |

Constraints: `uniq_telegram_per_bot`, `uniq_user_per_bot`

### TelegramDelivery (`telegram_accounts_telegramdelivery`)

| Field | Type | Notes |
|---|---|---|
| `created_at` | DateTimeField | indexed |
| `updated_at` | DateTimeField |  |
| `id` | BigAutoField | PK |
| `notification` | OneToOneField | → Notification; unique |
| `status` | CharField | indexed; choices: PENDING, SENT, SKIPPED, FAILED |
| `message_id` | BigIntegerField | nullable |
| `error` | CharField |  |

### TelegramOfferMessage (`telegram_accounts_telegramoffermessage`)

| Field | Type | Notes |
|---|---|---|
| `created_at` | DateTimeField | indexed |
| `updated_at` | DateTimeField |  |
| `id` | BigAutoField | PK |
| `offer` | OneToOneField | → DispatchOffer; unique |
| `chat_id` | BigIntegerField |  |
| `message_id` | BigIntegerField |  |
| `closed_at` | DateTimeField | nullable |

## authentication


### OTPChallenge (`authentication_otpchallenge`)

| Field | Type | Notes |
|---|---|---|
| `id` | UUIDField | PK |
| `phone` | CharField | indexed |
| `app` | CharField | choices: customer, courier |
| `code_hash` | CharField |  |
| `expires_at` | DateTimeField |  |
| `attempts` | PositiveSmallIntegerField |  |
| `max_attempts` | PositiveSmallIntegerField |  |
| `consumed_at` | DateTimeField | nullable |
| `deliverable` | BooleanField |  |
| `ip_address` | GenericIPAddressField | nullable |
| `created_at` | DateTimeField | indexed |

Indexes: `authenticat_phone_818405_idx`

### RegistrationChallenge (`authentication_registrationchallenge`)

| Field | Type | Notes |
|---|---|---|
| `id` | UUIDField | PK |
| `phone` | CharField |  |
| `token_hash` | CharField | unique |
| `expires_at` | DateTimeField |  |
| `used_at` | DateTimeField | nullable |
| `created_at` | DateTimeField |  |

### UserSession (`authentication_usersession`)

| Field | Type | Notes |
|---|---|---|
| `id` | UUIDField | PK |
| `user` | ForeignKey | → User; indexed |
| `app` | CharField |  |
| `device_id` | CharField |  |
| `platform` | CharField |  |
| `user_agent` | CharField |  |
| `ip_address` | GenericIPAddressField | nullable |
| `current_jti` | CharField |  |
| `created_at` | DateTimeField |  |
| `last_used_at` | DateTimeField |  |
| `revoked_at` | DateTimeField | nullable |
| `revoke_reason` | CharField |  |

Indexes: `authenticat_user_id_179fa0_idx`

### SMSLog (`authentication_smslog`)

| Field | Type | Notes |
|---|---|---|
| `id` | BigAutoField | PK |
| `phone_masked` | CharField |  |
| `provider` | CharField |  |
| `purpose` | CharField |  |
| `status` | CharField | choices: QUEUED, SENT, FAILED, DELIVERED |
| `provider_message_id` | CharField |  |
| `error` | CharField |  |
| `created_at` | DateTimeField | indexed |
| `updated_at` | DateTimeField |  |

## addresses


### Address (`addresses_address`)

| Field | Type | Notes |
|---|---|---|
| `created_at` | DateTimeField | indexed |
| `updated_at` | DateTimeField |  |
| `id` | UUIDField | PK |
| `customer` | ForeignKey | → User; indexed |
| `title` | CharField | choices: HOME, WORK, OTHER |
| `label` | CharField |  |
| `location` | PointField |  |
| `gps_accuracy` | FloatField | nullable |
| `full_address` | CharField |  |
| `entrance` | CharField |  |
| `floor` | CharField |  |
| `apartment` | CharField |  |
| `instructions` | CharField |  |
| `is_default` | BooleanField |  |
| `is_deleted` | BooleanField |  |

Constraints: `one_default_address`

## catalog


### Category (`catalog_category`)

| Field | Type | Notes |
|---|---|---|
| `created_at` | DateTimeField | indexed |
| `updated_at` | DateTimeField |  |
| `id` | UUIDField | PK |
| `name` | CharField |  |
| `slug` | SlugField | unique |
| `description` | TextField |  |
| `image` | FileField | nullable |
| `sort_order` | IntegerField | indexed |
| `is_active` | BooleanField | indexed |

### Product (`catalog_product`)

| Field | Type | Notes |
|---|---|---|
| `created_at` | DateTimeField | indexed |
| `updated_at` | DateTimeField |  |
| `id` | UUIDField | PK |
| `name` | CharField |  |
| `slug` | SlugField | unique |
| `description` | TextField |  |
| `category` | ForeignKey | → Category; indexed |
| `volume_liters` | DecimalField |  |
| `weight_kg` | DecimalField | nullable |
| `price` | DecimalField |  |
| `discount_price` | DecimalField | nullable |
| `currency` | CharField |  |
| `image` | FileField | nullable |
| `sku` | CharField | unique |
| `is_active` | BooleanField | indexed |
| `is_featured` | BooleanField | indexed |
| `sort_order` | IntegerField |  |

Constraints: `discount_below_price`, `price_non_negative`

Indexes: `catalog_pro_categor_891fe8_idx`, `catalog_pro_volume__414dc8_idx`

### ProductImage (`catalog_productimage`)

| Field | Type | Notes |
|---|---|---|
| `created_at` | DateTimeField | indexed |
| `updated_at` | DateTimeField |  |
| `id` | UUIDField | PK |
| `product` | ForeignKey | → Product; indexed |
| `image` | FileField |  |
| `alt_text` | CharField |  |
| `sort_order` | IntegerField |  |

## inventory


### Warehouse (`inventory_warehouse`)

| Field | Type | Notes |
|---|---|---|
| `created_at` | DateTimeField | indexed |
| `updated_at` | DateTimeField |  |
| `id` | UUIDField | PK |
| `name` | CharField |  |
| `code` | CharField | unique |
| `address` | CharField |  |
| `location` | PointField |  |
| `phone` | CharField |  |
| `is_active` | BooleanField |  |
| `requires_pickup` | BooleanField |  |

### Stock (`inventory_stock`)

| Field | Type | Notes |
|---|---|---|
| `created_at` | DateTimeField | indexed |
| `updated_at` | DateTimeField |  |
| `id` | UUIDField | PK |
| `warehouse` | ForeignKey | → Warehouse; indexed |
| `product` | ForeignKey | → Product; indexed |
| `quantity` | IntegerField |  |
| `reserved` | IntegerField |  |
| `low_stock_threshold` | PositiveIntegerField | nullable |

Constraints: `uniq_stock_per_warehouse`, `stock_quantity_non_negative`, `stock_reserved_non_negative`, `stock_reserved_lte_quantity`

### StockMovement (`inventory_stockmovement`)

| Field | Type | Notes |
|---|---|---|
| `id` | BigAutoField | PK |
| `stock` | ForeignKey | → Stock; indexed |
| `movement_type` | CharField | indexed; choices: RECEIVE, ISSUE, ADJUST, DAMAGE, RETURN, RESERVE, RELEASE, MANUAL_ISSUE |
| `quantity_delta` | IntegerField |  |
| `reserved_delta` | IntegerField |  |
| `quantity_after` | IntegerField |  |
| `reserved_after` | IntegerField |  |
| `order` | ForeignKey | → Order; nullable; indexed |
| `actor` | ForeignKey | → User; nullable; indexed |
| `note` | CharField |  |
| `created_at` | DateTimeField | indexed |

## cart


### Cart (`cart_cart`)

| Field | Type | Notes |
|---|---|---|
| `created_at` | DateTimeField | indexed |
| `updated_at` | DateTimeField |  |
| `id` | UUIDField | PK |
| `user` | OneToOneField | → User; unique |

### CartItem (`cart_cartitem`)

| Field | Type | Notes |
|---|---|---|
| `created_at` | DateTimeField | indexed |
| `updated_at` | DateTimeField |  |
| `id` | UUIDField | PK |
| `cart` | ForeignKey | → Cart; indexed |
| `product` | ForeignKey | → Product; indexed |
| `quantity` | PositiveIntegerField |  |

Constraints: `uniq_cart_product`

## orders


### OrderNumberSequence (`orders_ordernumbersequence`)

| Field | Type | Notes |
|---|---|---|
| `period` | CharField | PK |
| `last_value` | PositiveIntegerField |  |

### Order (`orders_order`)

| Field | Type | Notes |
|---|---|---|
| `created_at` | DateTimeField | indexed |
| `updated_at` | DateTimeField |  |
| `id` | UUIDField | PK |
| `order_number` | CharField | unique |
| `customer` | ForeignKey | → User; indexed |
| `courier` | ForeignKey | → User; nullable; indexed |
| `warehouse` | ForeignKey | → Warehouse; nullable; indexed |
| `delivery_address` | JSONField |  |
| `delivery_location` | PointField |  |
| `address_confirmed_at` | DateTimeField |  |
| `checkout_location` | PointField | nullable |
| `checkout_distance_m` | FloatField | nullable |
| `subtotal` | DecimalField |  |
| `discount` | DecimalField |  |
| `delivery_fee` | DecimalField |  |
| `total_amount` | DecimalField |  |
| `currency` | CharField |  |
| `total_volume_liters` | DecimalField |  |
| `payment_method` | CharField | choices: CASH, CLICK |
| `payment_status` | CharField | choices: UNPAID, PENDING, PAID, FAILED, CANCELLED, REFUND_PENDING, REFUNDED |
| `status` | CharField | indexed; choices: PENDING_PAYMENT, CONFIRMED, PREPARING, READY_FOR_DISPATCH, ASSIGNED, ACCEPTED, PICKED_UP, ON_THE_WAY, DELIVERED, CANCELLE |
| `notes` | CharField |  |
| `assigned_at` | DateTimeField | nullable |
| `accepted_at` | DateTimeField | nullable |
| `picked_up_at` | DateTimeField | nullable |
| `delivered_at` | DateTimeField | nullable |
| `cancelled_at` | DateTimeField | nullable |
| `cancel_reason` | CharField |  |
| `failure_reason` | CharField |  |
| `delivery_review` | CharField | choices: NONE, PENDING, APPROVED, REJECTED |
| `is_flagged` | BooleanField | indexed |
| `dispatch_attempts` | PositiveIntegerField |  |
| `last_dispatch_at` | DateTimeField | nullable |
| `no_courier_alerted_at` | DateTimeField | nullable |

Constraints: `order_total_non_negative`, `courier_required_for_courier_statuses`

Indexes: `orders_orde_custome_413d7d_idx`, `orders_orde_courier_968f4e_idx`, `orders_orde_status_25e057_idx`, `orders_orde_payment_7a00e5_idx`

### OrderItem (`orders_orderitem`)

| Field | Type | Notes |
|---|---|---|
| `id` | BigAutoField | PK |
| `order` | ForeignKey | → Order; indexed |
| `product` | ForeignKey | → Product; nullable; indexed |
| `product_name` | CharField |  |
| `sku` | CharField |  |
| `volume_liters` | DecimalField |  |
| `unit_price` | DecimalField |  |
| `original_unit_price` | DecimalField |  |
| `quantity` | PositiveIntegerField |  |
| `total_price` | DecimalField |  |

### OrderStatusHistory (`orders_orderstatushistory`)

| Field | Type | Notes |
|---|---|---|
| `id` | BigAutoField | PK |
| `order` | ForeignKey | → Order; indexed |
| `previous_status` | CharField |  |
| `new_status` | CharField |  |
| `actor` | ForeignKey | → User; nullable; indexed |
| `actor_role` | CharField |  |
| `comment` | CharField |  |
| `created_at` | DateTimeField |  |

## payments


### Payment (`payments_payment`)

| Field | Type | Notes |
|---|---|---|
| `created_at` | DateTimeField | indexed |
| `updated_at` | DateTimeField |  |
| `id` | UUIDField | PK |
| `order` | ForeignKey | → Order; indexed |
| `method` | CharField | choices: CASH, CLICK |
| `status` | CharField | indexed; choices: UNPAID, PENDING, PAID, FAILED, CANCELLED, REFUND_PENDING, REFUNDED |
| `amount` | DecimalField |  |
| `currency` | CharField |  |
| `external_service_id` | CharField |  |
| `provider_order_id` | CharField | unique; nullable |
| `payment_url` | CharField |  |
| `provider_response` | JSONField |  |
| `paid_at` | DateTimeField | nullable |
| `collected_by` | ForeignKey | → User; nullable; indexed |
| `collected_amount` | DecimalField | nullable |
| `refunded_at` | DateTimeField | nullable |
| `refund_amount` | DecimalField | nullable |
| `failure_reason` | CharField |  |
| `is_active` | BooleanField |  |

Constraints: `one_active_payment_per_order`

### PaymentEvent (`payments_paymentevent`)

| Field | Type | Notes |
|---|---|---|
| `id` | BigAutoField | PK |
| `payment` | ForeignKey | → Payment; indexed |
| `event` | CharField |  |
| `previous_status` | CharField |  |
| `new_status` | CharField |  |
| `actor` | ForeignKey | → User; nullable; indexed |
| `data` | JSONField |  |
| `created_at` | DateTimeField |  |

### BalanceEntry (`payments_balanceentry`)

| Field | Type | Notes |
|---|---|---|
| `created_at` | DateTimeField | indexed |
| `updated_at` | DateTimeField |  |
| `id` | UUIDField | PK |
| `customer` | ForeignKey | → User; indexed |
| `order` | ForeignKey | → Order; nullable; indexed |
| `kind` | CharField | choices: ORDER, REFUND, MANUAL |
| `amount` | DecimalField |  |
| `actor` | ForeignKey | → User; nullable; indexed |
| `comment` | CharField |  |

Constraints: `one_balance_entry_per_order_and_kind`

## couriers


### CourierProfile (`couriers_courierprofile`)

| Field | Type | Notes |
|---|---|---|
| `created_at` | DateTimeField | indexed |
| `updated_at` | DateTimeField |  |
| `id` | UUIDField | PK |
| `user` | OneToOneField | → User; unique |
| `is_authorized` | BooleanField |  |
| `authorized_by` | ForeignKey | → User; nullable; indexed |
| `working_since` | DateField | nullable |
| `vehicle_type` | CharField |  |
| `vehicle_capacity_liters` | PositiveIntegerField | nullable |
| `max_active_orders` | PositiveSmallIntegerField | nullable |
| `is_online` | BooleanField | indexed |
| `last_online_at` | DateTimeField | nullable |
| `last_location` | PointField | nullable |
| `last_location_accuracy` | FloatField | nullable |
| `last_location_at` | DateTimeField | nullable |
| `last_persisted_location_at` | DateTimeField | nullable |
| `total_delivered` | PositiveIntegerField |  |
| `total_failed` | PositiveIntegerField |  |
| `total_cancelled` | PositiveIntegerField |  |
| `total_delivery_seconds` | PositiveBigIntegerField |  |
| `rating` | DecimalField | nullable |
| `inactive_alerted_at` | DateTimeField | nullable |

### CourierShift (`couriers_couriershift`)

| Field | Type | Notes |
|---|---|---|
| `created_at` | DateTimeField | indexed |
| `updated_at` | DateTimeField |  |
| `id` | UUIDField | PK |
| `courier` | ForeignKey | → CourierProfile; indexed |
| `started_at` | DateTimeField |  |
| `ended_at` | DateTimeField | nullable |
| `end_reason` | CharField |  |

Constraints: `one_open_shift_per_courier`

### CourierLocation (`couriers_courierlocation`)

| Field | Type | Notes |
|---|---|---|
| `id` | BigAutoField | PK |
| `courier` | ForeignKey | → CourierProfile; indexed |
| `shift` | ForeignKey | → CourierShift; nullable; indexed |
| `location` | PointField |  |
| `accuracy` | FloatField | nullable |
| `speed` | FloatField | nullable |
| `heading` | FloatField | nullable |
| `recorded_at` | DateTimeField |  |
| `received_at` | DateTimeField | indexed |

Indexes: `couriers_co_courier_3d06e9_idx`

## dispatch


### DispatchOffer (`dispatch_dispatchoffer`)

| Field | Type | Notes |
|---|---|---|
| `created_at` | DateTimeField | indexed |
| `updated_at` | DateTimeField |  |
| `id` | UUIDField | PK |
| `courier` | ForeignKey | → User; indexed |
| `kind` | CharField | choices: OFFER, ASSIGNMENT |
| `status` | CharField | indexed; choices: PENDING, ACCEPTED, REJECTED, EXPIRED, SUPERSEDED |
| `is_batch` | BooleanField |  |
| `score` | FloatField | nullable |
| `distance_m` | FloatField | nullable |
| `route_km` | FloatField | nullable |
| `estimated_minutes` | FloatField | nullable |
| `radius_km` | FloatField | nullable |
| `expires_at` | DateTimeField | indexed |
| `responded_at` | DateTimeField | nullable |
| `reject_reason` | CharField |  |
| `created_by` | ForeignKey | → User; nullable; indexed |
| `orders` | ManyToManyField | → Order |

Indexes: `dispatch_di_courier_32a89d_idx`

### DispatchOfferOrder (`dispatch_dispatchofferorder`)

| Field | Type | Notes |
|---|---|---|
| `id` | BigAutoField | PK |
| `offer` | ForeignKey | → DispatchOffer; indexed |
| `order` | ForeignKey | → Order; indexed |
| `sequence` | PositiveSmallIntegerField |  |

Constraints: `uniq_offer_order`

## delivery


### DeliveryProof (`delivery_deliveryproof`)

| Field | Type | Notes |
|---|---|---|
| `created_at` | DateTimeField | indexed |
| `updated_at` | DateTimeField |  |
| `id` | UUIDField | PK |
| `order` | ForeignKey | → Order; indexed |
| `courier` | ForeignKey | → User; indexed |
| `photo` | FileField |  |
| `captured_location` | PointField | nullable |
| `gps_accuracy` | FloatField | nullable |
| `captured_at` | DateTimeField |  |
| `server_received_at` | DateTimeField |  |
| `distance_m` | FloatField | nullable |
| `result` | CharField | indexed; choices: VERIFIED, WARNING, CRITICAL, NOT_CHECKED, LOW_ACCURACY |
| `review_status` | CharField | indexed; choices: NOT_REQUIRED, PENDING, APPROVED, REJECTED |
| `reviewed_by` | ForeignKey | → User; nullable; indexed |
| `reviewed_at` | DateTimeField | nullable |
| `review_comment` | CharField |  |
| `courier_note` | CharField |  |
| `capture_source` | CharField |  |
| `device_info` | JSONField |  |
| `photo_sha256` | CharField | indexed |

## ratings


### Rating (`ratings_rating`)

| Field | Type | Notes |
|---|---|---|
| `created_at` | DateTimeField | indexed |
| `updated_at` | DateTimeField |  |
| `id` | UUIDField | PK |
| `order` | OneToOneField | → Order; unique |
| `customer` | ForeignKey | → User; indexed |
| `courier` | ForeignKey | → User; indexed |
| `stars` | PositiveSmallIntegerField |  |
| `comment` | CharField |  |

Constraints: `rating_stars_1_to_5`

## notifications


### Device (`notifications_device`)

| Field | Type | Notes |
|---|---|---|
| `created_at` | DateTimeField | indexed |
| `updated_at` | DateTimeField |  |
| `id` | UUIDField | PK |
| `user` | ForeignKey | → User; indexed |
| `fcm_token` | CharField | unique |
| `platform` | CharField | choices: ios, android, web |
| `app` | CharField |  |
| `device_id` | CharField |  |
| `is_active` | BooleanField | indexed |
| `last_seen_at` | DateTimeField |  |

Indexes: `notificatio_user_id_124c2d_idx`

### Notification (`notifications_notification`)

| Field | Type | Notes |
|---|---|---|
| `created_at` | DateTimeField | indexed |
| `updated_at` | DateTimeField |  |
| `id` | UUIDField | PK |
| `user` | ForeignKey | → User; indexed |
| `type` | CharField | indexed |
| `title` | CharField |  |
| `body` | CharField |  |
| `data` | JSONField |  |
| `image_url` | CharField |  |
| `read_at` | DateTimeField | nullable |
| `broadcast` | ForeignKey | → Broadcast; nullable; indexed |

Indexes: `notificatio_user_id_47e85c_idx`, `notificatio_user_id_05b4bc_idx`

### PushLog (`notifications_pushlog`)

| Field | Type | Notes |
|---|---|---|
| `id` | BigAutoField | PK |
| `device` | ForeignKey | → Device; nullable; indexed |
| `notification` | ForeignKey | → Notification; nullable; indexed |
| `broadcast` | ForeignKey | → Broadcast; nullable; indexed |
| `success` | BooleanField |  |
| `error` | CharField |  |
| `provider_message_id` | CharField |  |
| `created_at` | DateTimeField | indexed |

### Broadcast (`notifications_broadcast`)

| Field | Type | Notes |
|---|---|---|
| `created_at` | DateTimeField | indexed |
| `updated_at` | DateTimeField |  |
| `id` | UUIDField | PK |
| `title` | CharField |  |
| `message` | CharField |  |
| `image` | FileField | nullable |
| `deep_link` | CharField |  |
| `audience` | CharField | choices: CUSTOMERS, COURIERS, EVERYONE, SELECTED |
| `scheduled_at` | DateTimeField | nullable |
| `status` | CharField | indexed; choices: DRAFT, SCHEDULED, SENDING, SENT, FAILED, CANCELLED |
| `created_by` | ForeignKey | → User; nullable; indexed |
| `recipient_count` | PositiveIntegerField |  |
| `attempt_count` | PositiveIntegerField |  |
| `success_count` | PositiveIntegerField |  |
| `failure_count` | PositiveIntegerField |  |
| `started_at` | DateTimeField | nullable |
| `finished_at` | DateTimeField | nullable |
| `selected_users` | ManyToManyField | → User |

## advertisements


### Advertisement (`advertisements_advertisement`)

| Field | Type | Notes |
|---|---|---|
| `created_at` | DateTimeField | indexed |
| `updated_at` | DateTimeField |  |
| `id` | UUIDField | PK |
| `title` | CharField |  |
| `description` | TextField |  |
| `image` | FileField |  |
| `target_type` | CharField | choices: NONE, URL, SCREEN, PRODUCT, CATEGORY |
| `target_value` | CharField |  |
| `starts_at` | DateTimeField |  |
| `ends_at` | DateTimeField |  |
| `audience` | CharField | choices: ALL_CUSTOMERS, SELECTED_CUSTOMERS, ALL_COURIERS, SELECTED_COURIERS, EVERYONE |
| `is_active` | BooleanField |  |
| `priority` | IntegerField |  |
| `impressions` | PositiveIntegerField |  |
| `clicks` | PositiveIntegerField |  |
| `selected_users` | ManyToManyField | → User |

Constraints: `ad_ends_after_start`

## support


### Conversation (`support_conversation`)

| Field | Type | Notes |
|---|---|---|
| `created_at` | DateTimeField | indexed |
| `updated_at` | DateTimeField |  |
| `id` | UUIDField | PK |
| `requester` | ForeignKey | → User; indexed |
| `requester_role` | CharField |  |
| `subject` | CharField |  |
| `topic` | CharField | choices: ORDER, PAYMENT, DELIVERY, ACCOUNT, OTHER |
| `order` | ForeignKey | → Order; nullable; indexed |
| `status` | CharField | indexed; choices: OPEN, ASSIGNED, RESOLVED, CLOSED |
| `assigned_operator` | ForeignKey | → User; nullable; indexed |
| `last_message_at` | DateTimeField | nullable; indexed |
| `last_message_preview` | CharField |  |
| `requester_unread` | PositiveIntegerField |  |
| `operator_unread` | PositiveIntegerField |  |
| `first_response_at` | DateTimeField | nullable |
| `resolved_at` | DateTimeField | nullable |
| `rating` | PositiveSmallIntegerField | nullable |

Indexes: `support_con_status_7021a0_idx`, `support_con_assigne_2ef29d_idx`

### Message (`support_message`)

| Field | Type | Notes |
|---|---|---|
| `id` | BigAutoField | PK |
| `conversation` | ForeignKey | → Conversation; indexed |
| `sender` | ForeignKey | → User; nullable; indexed |
| `sender_role` | CharField |  |
| `kind` | CharField | choices: TEXT, IMAGE, SYSTEM |
| `body` | TextField |  |
| `attachment` | FileField | nullable |
| `client_id` | CharField |  |
| `created_at` | DateTimeField | indexed |

Constraints: `uniq_support_client_id`

## audit


### AuditLog (`audit_auditlog`)

| Field | Type | Notes |
|---|---|---|
| `id` | BigAutoField | PK |
| `actor` | ForeignKey | → User; nullable; indexed |
| `actor_role` | CharField |  |
| `action` | CharField | indexed |
| `target_type` | CharField |  |
| `target_id` | CharField | indexed |
| `metadata` | JSONField |  |
| `ip_address` | GenericIPAddressField | nullable |
| `request_id` | CharField |  |
| `created_at` | DateTimeField | indexed |

## events


### OutboxEvent (`events_outboxevent`)

| Field | Type | Notes |
|---|---|---|
| `id` | UUIDField | PK |
| `event_type` | CharField | indexed |
| `topic` | CharField |  |
| `aggregate_type` | CharField |  |
| `aggregate_id` | CharField | indexed |
| `schema_version` | PositiveSmallIntegerField |  |
| `payload` | JSONField |  |
| `status` | CharField | choices: PENDING, PUBLISHED, FAILED, DEAD |
| `retry_count` | PositiveIntegerField |  |
| `last_error` | TextField |  |
| `created_at` | DateTimeField |  |
| `published_at` | DateTimeField | nullable |
| `next_attempt_at` | DateTimeField | nullable |

Indexes: `events_outb_status_1831f4_idx`

### ProcessedEvent (`events_processedevent`)

| Field | Type | Notes |
|---|---|---|
| `id` | BigAutoField | PK |
| `consumer` | CharField |  |
| `event_id` | UUIDField |  |
| `processed_at` | DateTimeField |  |

Constraints: `uniq_processed_event`

### DeadLetterEvent (`events_deadletterevent`)

| Field | Type | Notes |
|---|---|---|
| `id` | BigAutoField | PK |
| `consumer` | CharField |  |
| `event_id` | UUIDField | nullable |
| `event_type` | CharField |  |
| `envelope` | JSONField |  |
| `error` | TextField |  |
| `resolved_at` | DateTimeField | nullable; indexed |
| `created_at` | DateTimeField |  |
