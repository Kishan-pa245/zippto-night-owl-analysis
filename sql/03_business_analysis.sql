-- 1. Delivered orders after cleaning across all 16 weeks
SELECT COUNT(*) AS delivered_orders
FROM orders
WHERE status = 'DELIVERED';

-- 2. Net GMV by city since launch, ranked descending
WITH city_gmv AS (
  SELECT city,
         SUM(CASE WHEN status='DELIVERED' THEN gmv
                  WHEN status='REFUNDED' THEN gmv ELSE 0 END) AS net_gmv
  FROM orders
  WHERE created_at_ist >= '2026-09-28 00:00:00'
  GROUP BY city
)
SELECT city, ROUND(net_gmv,2) AS net_gmv,
       RANK() OVER (ORDER BY net_gmv DESC) AS city_rank
FROM city_gmv
ORDER BY city_rank;

-- 3. Night order share since launch
WITH period AS (
  SELECT COUNT(*) AS total_orders,
         SUM(CASE WHEN HOUR(created_at_ist) < 4 THEN 1 ELSE 0 END) AS night_orders
  FROM orders
  WHERE status='DELIVERED'
    AND created_at_ist >= '2026-09-28 00:00:00'
)
SELECT ROUND(100.0 * night_orders / NULLIF(total_orders,0),2) AS night_order_pct
FROM period;

-- 4. Average GMV by night and day since launch
SELECT CASE WHEN HOUR(created_at_ist) < 4 THEN 'night' ELSE 'day' END AS period,
       ROUND(AVG(gmv),2) AS average_gmv
FROM orders
WHERE status='DELIVERED'
  AND created_at_ist >= '2026-09-28 00:00:00'
GROUP BY CASE WHEN HOUR(created_at_ist) < 4 THEN 'night' ELSE 'day' END;

-- 5. On-time percentage by night and day since launch
SELECT CASE WHEN HOUR(created_at_ist) < 4 THEN 'night' ELSE 'day' END AS period,
       ROUND(100.0 * SUM(CASE WHEN delivered_minutes <= promised_minutes THEN 1 ELSE 0 END)
             / COUNT(*),2) AS on_time_pct
FROM orders
WHERE status='DELIVERED'
  AND delivered_minutes IS NOT NULL
  AND created_at_ist >= '2026-09-28 00:00:00'
GROUP BY CASE WHEN HOUR(created_at_ist) < 4 THEN 'night' ELSE 'day' END;

-- 6. Contribution margin per order by night/day including night store costs
WITH RECURSIVE cost AS (SELECT * FROM cost_sheet LIMIT 1),
calendar AS (
  SELECT DATE('2026-09-28') AS store_night
  UNION ALL
  SELECT DATE_ADD(store_night, INTERVAL 1 DAY)
  FROM calendar
  CROSS JOIN (SELECT DATE(MAX(created_at_ist)) AS max_date FROM orders) bounds
  WHERE store_night < bounds.max_date
),
night_store_nights AS (
  SELECT COUNT(*) * (SELECT night_store_cost_per_store_per_night_inr FROM cost_sheet LIMIT 1) AS cost
  FROM stores s
  CROSS JOIN calendar c
  WHERE s.night_enabled=TRUE
),
order_values AS (
  SELECT o.*, HOUR(o.created_at_ist) < 4 AS is_night,
         c.gross_margin_on_goods*(o.gmv-o.discount)+o.delivery_fee AS net_revenue,
         cr.rider_cost_per_order AS rider_cost
  FROM orders o
  JOIN cost c ON 1=1
  JOIN cost_rider_by_hour cr ON cr.hour=HOUR(o.created_at_ist)
  WHERE o.status='DELIVERED'
    AND o.created_at_ist >= '2026-09-28 00:00:00'
)
SELECT CASE WHEN is_night THEN 'night' ELSE 'day' END AS period,
       ROUND((SUM(net_revenue-rider_cost-(SELECT packaging_cost_per_order FROM cost LIMIT 1))
              - CASE WHEN is_night THEN (SELECT cost FROM night_store_nights) ELSE 0 END)
             / COUNT(*),2) AS contribution_margin_per_order
FROM order_values
GROUP BY is_night;

-- 7. City with the most negative contribution margin per night order
WITH RECURSIVE cost AS (SELECT * FROM cost_sheet LIMIT 1),
calendar AS (
  SELECT DATE('2026-09-28') AS store_night
  UNION ALL
  SELECT DATE_ADD(store_night, INTERVAL 1 DAY)
  FROM calendar
  CROSS JOIN (SELECT DATE(MAX(created_at_ist)) AS max_date FROM orders) bounds
  WHERE store_night < bounds.max_date
),
night_store_nights AS (
  SELECT s.city, COUNT(*)*(SELECT night_store_cost_per_store_per_night_inr FROM cost_sheet LIMIT 1) AS store_cost
  FROM stores s
  CROSS JOIN calendar c
  WHERE s.night_enabled=TRUE
  GROUP BY s.city
),
night_values AS (
  SELECT o.city,
         c.gross_margin_on_goods*(o.gmv-o.discount)+o.delivery_fee-cr.rider_cost_per_order-(SELECT packaging_cost_per_order FROM cost LIMIT 1) AS contribution
  FROM orders o
  JOIN cost c ON 1=1
  JOIN cost_rider_by_hour cr ON cr.hour=HOUR(o.created_at_ist)
  WHERE o.status='DELIVERED'
    AND HOUR(o.created_at_ist)<4
    AND o.created_at_ist >= '2026-09-28 00:00:00'
)
SELECT nv.city,
       ROUND((SUM(nv.contribution)-COALESCE(s.store_cost,0))/COUNT(*),2) AS cm_per_night_order
FROM night_values nv
LEFT JOIN night_store_nights s ON s.city=nv.city
GROUP BY nv.city,s.store_cost
ORDER BY cm_per_night_order ASC;

-- 8. Night repeat customer rate
WITH customer_nights AS (
  SELECT customer_id, COUNT(*) AS night_order_count
  FROM orders
  WHERE status='DELIVERED'
    AND HOUR(created_at_ist)<4
    AND created_at_ist >= '2026-09-28 00:00:00'
  GROUP BY customer_id
)
SELECT COUNT(*) AS customers_with_night_orders,
       SUM(CASE WHEN night_order_count>=2 THEN 1 ELSE 0 END) AS repeat_customers,
       ROUND(100.0*SUM(CASE WHEN night_order_count>=2 THEN 1 ELSE 0 END)/COUNT(*),2) AS repeat_rate_pct
FROM customer_nights;

-- 9. Refund rate for night and day since launch
WITH metrics AS (
  SELECT CASE WHEN HOUR(created_at_ist)<4 THEN 'night' ELSE 'day' END AS period,
         SUM(CASE WHEN status='DELIVERED' THEN gmv ELSE 0 END) AS gmv,
         SUM(CASE WHEN status='REFUNDED' THEN ABS(gmv) ELSE 0 END) AS refunded_gmv
  FROM orders
  WHERE created_at_ist >= '2026-09-28 00:00:00'
    AND status IN ('DELIVERED','REFUNDED')
  GROUP BY CASE WHEN HOUR(created_at_ist)<4 THEN 'night' ELSE 'day' END
)
SELECT period, ROUND(100.0*refunded_gmv/NULLIF(gmv,0),2) AS refund_rate_pct
FROM metrics;

-- 10. Duplicate order rows removed
SELECT metric_value AS duplicate_order_rows_removed
FROM data_quality_audit
WHERE metric='duplicate_order_rows_removed';

-- 11. Raw rows stamped in UTC
SELECT metric_value AS raw_utc_timestamp_rows
FROM data_quality_audit
WHERE metric='raw_utc_timestamps';

-- 12. Night orders per assigned user and experiment lift
WITH assigned AS (
  SELECT ea.experiment_group, ea.customer_id,
         COUNT(o.order_id) AS night_orders
  FROM experiment_assignment ea
  LEFT JOIN orders o
    ON o.customer_id=ea.customer_id
   AND o.status='DELIVERED'
   AND HOUR(o.created_at_ist)<4
   AND o.created_at_ist >= '2026-09-28 00:00:00'
  GROUP BY ea.experiment_group, ea.customer_id
),
grouped AS (
  SELECT experiment_group,
         COUNT(*) AS assigned_users,
         SUM(night_orders) AS night_orders,
         ROUND(AVG(night_orders),6) AS night_orders_per_assigned_user
  FROM assigned
  GROUP BY experiment_group
)
SELECT *, ROUND(100.0*(MAX(CASE WHEN experiment_group='free_delivery' THEN night_orders_per_assigned_user END)
 OVER () /
 NULLIF(MAX(CASE WHEN experiment_group='control' THEN night_orders_per_assigned_user END) OVER (),0)-1),2) AS lift_pct
FROM grouped;
