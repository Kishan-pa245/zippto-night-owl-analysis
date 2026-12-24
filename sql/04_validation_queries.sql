USE zippto_night_owl;

-- Raw/cleaned fact row counts and status
SELECT COUNT(*) AS order_rows, COUNT(DISTINCT order_id) AS distinct_order_ids
FROM orders;

-- Orders must not contain test or cancelled rows
SELECT COUNT(*) AS invalid_status_rows
FROM orders
WHERE is_test=TRUE OR status='CANCELLED';

-- Refunded rows must carry negative GMV
SELECT COUNT(*) AS invalid_refund_rows
FROM orders
WHERE status='REFUNDED' AND gmv >= 0;

-- Orphan relationship checks
SELECT COUNT(*) AS orphan_customer_rows
FROM orders o LEFT JOIN customers c ON c.customer_id=o.customer_id
WHERE c.customer_id IS NULL;

SELECT COUNT(*) AS orphan_store_rows
FROM orders o LEFT JOIN stores s ON s.store_id=o.store_id
WHERE s.store_id IS NULL;

SELECT COUNT(*) AS orphan_rider_rows
FROM orders o LEFT JOIN riders r ON r.rider_id=o.rider_id
WHERE r.rider_id IS NULL;

SELECT COUNT(*) AS invalid_timestamp_rows
FROM orders
WHERE created_at_ist IS NULL;
